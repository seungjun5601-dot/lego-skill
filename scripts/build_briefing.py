#!/usr/bin/env python3
"""담임 영역 브리핑 조립기.

분석 내용(JSON)을 고정 양식(assets/briefing_template.html, 1판 분석이면 briefing_template_v1.html)에 넣어 HTML 파일 하나를 만든다.
글꼴(assets/fonts.css)을 파일 안에 넣으므로 인터넷 없이도 같은 모양으로 열린다. 표준 라이브러리만 쓴다.

  read   받은 기록 파일을 보여 준다 (xlsx는 칸 이름별, 활동 기록은 블록 번호별). 평가 표현 횟수를 붙인다.
  new    새 브리핑을 만든다. --keep <저장한 브리핑.html>을 주면 담임이 적어 둔 내용을 옮겨 담는다.
"""
import argparse, html, json, os, re, secrets, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
TEMPLATE = os.path.join(ASSETS, "briefing_template.html")          # 2판
TEMPLATE_V1 = os.path.join(ASSETS, "briefing_template_v1.html")    # 1판 분석(select, polish가 있는 것)
FONTS = os.path.join(ASSETS, "fonts.css")
RULE_LINE = re.compile(r"^\s*[─━—–\-=_*·]{3,}\s*$")
URL_LINE = re.compile(r"^\s*(\S{0,12}\s*[:：]?\s*)?(https?://\S+\s*)+$")
URL_ANY = re.compile(r"https?://[^\s)\]>'\"]+")
URL_GONE = "(주소 지움)"
LEVELS = {"충분", "보강 필요", "부족", "주의"}
VERDICTS = {"연결", "조건부", "독립"}
HKINDS = {"시선", "방식", "씨앗", "한 해"}
VIEWS = {"지금도 매력적", "답이 오면 매력적", "재료가 부족"}
FITS = {"진로", "자율", "둘 다"}
PURPOSES = ["사실 확인", "빈 곳 채우기", "이전 기록과 잇기", "더 풍성하게"]


class Bad(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


# ---------- 활동 기록 나누기 ----------
def split_blocks(text):
    blocks, cur = [], None
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.lstrip().startswith("■"):
            title = line.lstrip().lstrip("■").strip()
            title = re.sub(r"\s*\(\s*\d{4}-\d{1,2}-\d{1,2}.*$", "", title).strip()
            cur = {"title": title, "lines": []}
            blocks.append(cur)
        elif cur is not None:
            cur["lines"].append(line)
    for b in blocks:
        kept = [ln for ln in b["lines"] if not URL_LINE.match(ln)]
        b["dropped"] = len(b["lines"]) - len(kept)
        b["body"] = "\n".join(ln.rstrip() for ln in kept if ln.strip() and not RULE_LINE.match(ln)).strip()
    return blocks


def strip_urls(text):
    lines = [ln for ln in text.split("\n") if not URL_LINE.match(ln)]
    out, _ = URL_ANY.subn(URL_GONE, "\n".join(lines))
    return out.strip()


def masks(src):
    m = src.get("mask") or []
    if not isinstance(m, list) or any(not isinstance(r, list) or len(r) != 2 or not str(r[0]).strip() for r in m):
        raise Bad("mask: [가릴 말, 바꿔 넣을 말] 꼴의 목록이어야 합니다.")
    result = [(str(a), str(b)) for a, b in m]
    for i, (_, rep) in enumerate(result, 1):
        if any(old in rep for old, _ in result):
            raise Bad(f"mask {i}번 대체 표기에 가릴 말이 남아 있습니다.")
    return sorted(result, key=lambda r: -len(r[0]))


def apply_mask(text, mask):
    for old, new in mask:
        text = text.replace(old, new)
    return strip_urls(text)


def find_masked(mask, value, path):
    if isinstance(value, dict):
        for k, v in value.items():
            find_masked(mask, v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            find_masked(mask, v, f"{path}[{i}]")
    elif isinstance(value, str):
        for old, rep in mask:
            if old in value:
                raise Bad(f"{path}에 가릴 말이 남아 있습니다. 대체 표기: {rep or '(삭제)'}")


# ---------- 검사 ----------
def need(cond, msg):
    if not cond:
        raise Bad(msg)


def is_list(v):
    return isinstance(v, list)


def dotted(value, path="분석"):
    """담임이 읽는 문장을 가운데 점( · )으로 이어 붙인 곳을 찾는다(낱말 사이 '진로·자율'은 괜찮다)."""
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            if not str(k).startswith("_"):
                out += dotted(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += dotted(v, f"{path}[{i}]")
    elif isinstance(value, str) and " · " in value:
        out.append(f"{path}: {value[:30]}…")
    return out


def version(d):
    """1판 분석이면 1, 아니면 2."""
    return 1 if ("select" in d or "polish" in d) else 2


def check_v1(d, names):
    need(isinstance(d.get("overview"), dict) and d["overview"].get("verdict") in ("O", "X"),
         "overview.verdict는 O나 X입니다.")
    need(str(d["overview"].get("headline", "")).strip(), "overview.headline(이 학생을 한 문장으로)이 비어 있습니다.")
    for i, f in enumerate(d.get("flows", []), 1):
        need(str(f.get("name", "")).strip() and is_list(f.get("ev")) and f["ev"], f"flows {i}번: 이름과 근거(ev)가 필요합니다.")
        for e in f["ev"]:
            need(isinstance(e, dict) and e.get("src") and e.get("text"), f"flows {i}번 ev: {{src, tag, text}} 꼴입니다.")
    need(is_list(d.get("lenses")) and len(d["lenses"]) == 5, "lenses: 다섯 가지 눈을 모두 적습니다.")
    hyps = d.get("hypotheses", [])
    lo = 1 if (d.get("overview") or {}).get("verdict") == "O" else 0
    need(is_list(hyps) and lo <= len(hyps) <= 3, f"hypotheses: 가설은 {lo}~3개입니다(물줄기가 있으면 1개 이상).")
    for f in d.get("flows", []):
        need(all(str(f.get(k, "")).strip() for k in ("plain", "y1", "look")),
             f"물줄기 {f.get('id')}: plain(무엇이 되풀이되나), y1(1학년 기록), look(2학년 활동에서 볼 것)을 채웁니다.")
    for l in d.get("lenses", []):
        need(str(l.get("see", "")).strip() and is_list(l.get("now")) and l["now"] and str(l.get("look", "")).strip(),
             f"눈 '{l.get('name')}': see, now(과목과 장면을 넣어), look을 채웁니다.")
    for x in hyps:
        srcs = {s[0] for s in x.get("support", [])}
        need(len(srcs) >= 2, f"{x.get('id')}: 근거는 서로 다른 출처 두 곳 이상이어야 합니다.")
        need(str(x.get("counter", "")).strip(), f"{x.get('id')}: 반대 근거 점검 결과(counter)를 적습니다.")
    for a in d["acts"]:
        w = f"활동 '{a['name']}'"
        for k in ("one", "start", "result"):
            need(str(a.get(k, "")).strip(), f"{w}: '{k}'이 비어 있습니다.")
        need(is_list(a.get("did")) and a["did"], f"{w}: '해 본 것(did)'을 적습니다.")
        for e in a.get("eval", []):
            need(e.get("level") in LEVELS, f"{w}: 판정은 {', '.join(sorted(LEVELS))} 가운데 하나입니다.")
            need(str(e.get("std", "")).strip() and is_list(e.get("parts")) and e["parts"] and str(e.get("so", "")).strip(),
                 f"{w} {e.get('item')}: std(대학 기준), parts(요소별 대조), so(그래서)를 채웁니다.")
            for pt in e.get("parts", []):
                need(is_list(pt) and len(pt) == 3 and pt[1] in ("✓", "△", "✗"), f"{w} {e.get('item')}: parts는 [요소, ✓/△/✗, 장면] 꼴입니다.")
        lk = a.get("link", {})
        need(lk.get("verdict") in VERDICTS, f"{w}: link.verdict는 연결, 조건부, 독립 가운데 하나입니다.")
        if lk.get("verdict") == "연결":
            need(all(str(lk.get(k, "")).strip() for k in ("prev", "now", "diff")), f"{w}: '연결'이면 세 칸(prev, now, diff)을 모두 채웁니다.")
    def src_ok(src, where):
        if str(src).startswith("활동:"):
            need(src[3:].strip() in names, f"{where}: 활동 '{src[3:].strip()}'을 찾을 수 없습니다.")
    for b in d.get("bottomUp", []):
        for s in b.get("ev", []):
            src_ok(s[0], "bottomUp")
    sel = d.get("select", {})
    for a in sel.get("areas", []):
        for k in ("main", "sub"):
            v = a.get(k, "")
            need(not v or v in names, f"select.areas {a.get('area')}.{k}: 활동 '{v}'을 찾을 수 없습니다.")
        for v in a.get("alt", []):
            need(v in names, f"select.areas {a.get('area')}.alt: 활동 '{v}'을 찾을 수 없습니다.")
    for u in sel.get("unused", []):
        need(u[0] in names, f"select.unused: 활동 '{u[0]}'을 찾을 수 없습니다.")
    for t in sel.get("htypes", []):
        need(t.get("kind") in HKINDS, "select.htypes.kind는 시선, 방식, 씨앗, 한 해 가운데 하나입니다.")
        for s in t.get("ev", []):
            src_ok(s[0], "select.htypes")
    need(sum(1 for t in sel.get("htypes", []) if t.get("rec")) <= 1, "select.htypes: 추천(rec)은 하나만 둡니다.")
    pol_q = set()
    targets = set()
    for p in d.get("polish", []):
        t = p.get("target")
        need(t in names or t == "행특", f"polish.target '{t}'은 활동 이름이나 '행특'이어야 합니다.")
        need(t not in targets, f"polish.target '{t}'이 두 번 나옵니다.")
        targets.add(t)
        for r in p.get("rows", []):
            need(r.get("kind") in ("다듬기", "더하기"), f"polish '{t}': rows.kind는 다듬기나 더하기입니다.")
            need(bool(r.get("q")) != bool(r.get("task")), f"polish '{t}': 한 줄에는 질문(q)과 보완 과제(task) 가운데 하나만 씁니다.")
            need(str(r.get("gap", "")).strip() or str(r.get("basis", "")).strip(),
                 f"polish '{t}' '{r.get('what','')}': 빠진 것(gap)이 비어 있습니다.")
            if str(r.get("gap", "")).strip():
                need(str(r.get("std", "")).strip(), f"polish '{t}' '{r.get('what','')}': 대학 기준(std)이 비어 있습니다.")
            if r.get("q"):
                need(r["q"] not in pol_q, f"질문이 두 번 나옵니다: {r['q'][:30]}…")
                pol_q.add(r["q"])
    task_texts = {t.get("text") for t in d.get("tasks", [])}
    for p in d.get("polish", []):
        for r in p.get("rows", []):
            if r.get("task"):
                need(r["task"] in task_texts, f"보완 과제 '{r['task'][:24]}…'를 tasks에도 같은 문장으로 넣습니다.")
    need(len(d.get("tasks", [])) <= 5, "tasks: 보완 과제는 학생 전체에서 다섯 개까지입니다.")
    areas = {a.get("area") for a in sel.get("areas", [])}
    for x in d.get("decision", []):
        need(bool(x.get("q")) != bool(x.get("task")), "decision: 질문(q)과 보완 과제(task) 가운데 하나만 씁니다.")
        need(x.get("area") in areas, f"decision: area '{x.get('area')}'가 select.areas에 없습니다.")
        need(str(x.get("ifYes", "")).strip() and str(x.get("ifNo", "")).strip(), "decision: ifYes와 ifNo(답이 없을 때 포함)를 모두 적습니다.")
        if x.get("q"):
            need(x["q"] in pol_q, f"decision 질문은 해당 활동의 polish 질문과 같은 문장이어야 합니다: {x['q'][:24]}…")
        if x.get("task"):
            need(x["task"] in task_texts, f"decision 보완 과제는 tasks에 같은 문장으로 있어야 합니다: {x['task'][:24]}…")
    need(len(d.get("decision", [])) <= 3, "decision: 배정을 가르는 것만 둡니다(영역 전체에서 세 개까지).")
    need(len(d.get("outq", [])) <= 4, "outq: 활동 밖 질문은 네 개까지입니다.")


def check_v2(d, names):
    ov = d.get("overview")
    need(isinstance(ov, dict) and ov.get("verdict") in ("O", "X"), "overview.verdict는 O나 X입니다.")
    need(str(ov.get("headline", "")).strip(), "overview.headline(이 학생을 한 문장으로)이 비어 있습니다.")
    need(is_list(ov.get("flow")) and ov["flow"], "overview.flow: 1학년부터 이어지는 기록을 쉬운 문장으로 적습니다.")
    for i, f in enumerate(d.get("flows", []), 1):
        need(str(f.get("name", "")).strip() and is_list(f.get("ev")) and f["ev"], f"flows {i}번: 이름과 근거(ev)가 필요합니다.")
        for e in f["ev"]:
            need(isinstance(e, dict) and e.get("src") and e.get("text"), f"flows {i}번 ev: {{src, tag, text}} 꼴입니다.")
        need(all(str(f.get(k, "")).strip() for k in ("plain", "y1")), f"flows {f.get('id')}: plain과 y1을 채웁니다.")
    need(is_list(d.get("lenses")) and len(d["lenses"]) == 5, "lenses: 다섯 관점을 모두 적습니다.")
    hyps = d.get("hypotheses", [])
    need(is_list(hyps) and (ov.get("verdict") == "X" or hyps), "hypotheses: 이어지는 기록이 있으면 '올해 기록에 필요한 것'을 하나 이상 적습니다.")
    for x in hyps:
        need(str(x.get("text", "")).strip(), "hypotheses: text가 비어 있습니다.")
        need(len({s[0] for s in x.get("support", [])}) >= 2, f"{x.get('id')}: 근거는 서로 다른 출처 두 곳 이상이어야 합니다.")
        need(str(x.get("counter", "")).strip(), f"{x.get('id')}: 반대 근거 점검 결과(counter)를 적습니다(화면에는 보이지 않습니다).")
    task_texts = {t.get("text") for t in d.get("tasks", [])}
    seen_q = set()
    for a in d["acts"]:
        w = f"활동 '{a['name']}'"
        for k in ("one", "start", "result"):
            need(str(a.get(k, "")).strip(), f"{w}: '{k}'이 비어 있습니다.")
        need(is_list(a.get("did")) and a["did"], f"{w}: '해 본 것(did)'을 적습니다.")
        for e in a.get("eval", []):
            need(e.get("level") in LEVELS, f"{w}: 판정은 {', '.join(sorted(LEVELS))} 가운데 하나입니다.")
            need(str(e.get("std", "")).strip() and is_list(e.get("parts")) and e["parts"] and str(e.get("so", "")).strip(),
                 f"{w} {e.get('item')}: std, parts, so를 채웁니다.")
            for pt in e.get("parts", []):
                need(is_list(pt) and len(pt) == 3 and pt[1] in ("✓", "△", "✗"), f"{w} {e.get('item')}: parts는 [요소, ✓/△/✗, 장면] 꼴입니다.")
        v = a.get("view") or {}
        need(v.get("verdict") in VIEWS and str(v.get("text", "")).strip(),
             f"{w}: view.verdict({', '.join(sorted(VIEWS))})와 view.text(이 활동, 이렇게 보입니다)를 채웁니다.")
        need(a.get("fit") in FITS, f"{w}: fit(어울리는 영역)은 진로, 자율, 둘 다 가운데 하나입니다.")
        lk = a.get("link", {})
        need(lk.get("verdict") in VERDICTS, f"{w}: link.verdict는 연결, 조건부, 독립 가운데 하나입니다.")
        if lk.get("verdict") == "연결":
            need(all(str(lk.get(k, "")).strip() for k in ("prev", "now", "diff")), f"{w}: '연결'이면 prev, now, diff를 모두 채웁니다.")
        if lk.get("verdict") in ("연결", "조건부"):
            need(str(lk.get("plain", "")).strip(), f"{w}: link.plain(이어지는지 쉬운 말로)을 채웁니다.")
        for r in a.get("questions", []):
            need(r.get("purpose") in PURPOSES, f"{w}: 질문 목적(purpose)은 {', '.join(PURPOSES)} 가운데 하나입니다.")
            need(bool(r.get("q")) != bool(r.get("task")), f"{w}: 한 줄에는 질문(q)과 보완 과제(task) 가운데 하나만 씁니다.")
            need(str(r.get("intent", "")).strip(), f"{w}: 질문마다 의도(intent)를 씁니다.")
            need(str(r.get("std", "")).strip(), f"{w}: 질문마다 대학 기준(std)을 씁니다.")
            if r.get("q"):
                need(r["q"] not in seen_q, f"질문이 두 번 나옵니다: {r['q'][:30]}…")
                seen_q.add(r["q"])
            if r.get("task"):
                need(r["task"] in task_texts, f"보완 과제 '{r['task'][:24]}…'를 tasks에도 같은 문장으로 넣습니다.")
    for t in d.get("tasks", []):
        need(str(t.get("text", "")).strip() and t.get("for") in names, "tasks: text와 for(활동 이름)를 채웁니다.")
    def src_ok(src, where):
        if str(src).startswith("활동:"):
            need(src[3:].strip() in names, f"{where}: 활동 '{src[3:].strip()}'을 찾을 수 없습니다.")
    for b in d.get("bottomUp", []):
        for s in b.get("ev", []):
            src_ok(s[0], "bottomUp")
    hr = d.get("homeroom")
    need(isinstance(hr, dict) and str(hr.get("concept", "")).strip(), "homeroom: concept(학생 전체 한 줄)를 채웁니다.")
    fl = hr.get("flow")
    need(isinstance(fl, dict) and all(str(fl.get(k, "")).strip() for k in ("y1", "y2", "now")),
         "homeroom.flow: y1(1학년의 모습), y2(2학년에 달라진 것), now(그래서 지금 어떤 사람인가)를 채웁니다.")
    need(is_list(hr.get("directions")) and hr["directions"], "homeroom.directions: 행특에서 살릴 수 있는 방향을 하나 이상 적습니다.")
    for x in hr.get("directions", []):
        need(str(x.get("name", "")).strip() and str(x.get("why", "")).strip(), "homeroom.directions: name과 why를 채웁니다.")
        arc = x.get("arc")
        need(isinstance(arc, dict) and all(str(arc.get(k, "")).strip() for k in ("y1", "y2")),
             f"homeroom.directions '{x.get('name', '')}': arc의 y1(1학년에는)과 y2(2학년에는)를 채웁니다. 1학년에 없으면 없다고 씁니다.")
        for s in x.get("ev", []):
            src_ok(s[0], "homeroom.directions")



# ---------- 조립 ----------
def js(obj):
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("</", "<\\/").replace("<!--", "\\u003c!--").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def keep_state(path):
    t = read(path)
    m = re.search(r'<script id="init-state" type="application/json">(.*?)</script>', t, re.S)
    if not m:
        raise Bad("--keep 파일에서 담임이 적은 내용을 찾지 못했습니다. 이 스킬이 만든 브리핑 파일인지 확인합니다.")
    k = re.search(r"const KEY = (\"[^\"]*\");", t)
    state = json.loads(m.group(1).replace("<\\/", "</") or "{}")
    return state, (json.loads(k.group(1)) if k else None)


def cmd_read(a):
    sys.path.insert(0, HERE)
    import count_words
    for path in a.files:
        name = os.path.basename(path)
        if path.lower().endswith((".xlsx", ".xlsm")):
            try:
                secs = count_words.sections(path, a.one_student)
            except count_words.StudentCheck as e:
                print(f"===== {name}: 기록을 표시하지 않았습니다 =====\n확인: {e}\n")
                continue
            print(f"===== {name}: 칸 {len(secs)}개 =====")
            for k, v in secs.items():
                print(f"\n----- [{k}] ({len(v.strip())}자) -----\n{v.strip()}")
            count_words.report(secs)
            continue
        text = read(path)
        blocks = split_blocks(text)
        if blocks:
            print(f"===== {name}: 활동 {len(blocks)}개. raw에는 블록 번호를 적는다 =====")
            for i, b in enumerate(blocks, 1):
                print(f"\n----- 블록 {i}. {b['title']} ({len(b['body'])}자) -----\n{b['body']}")
        else:
            print(f"===== {name} ({len(text)}자) =====\n{text.strip()}")
        print()


def cmd_new(a):
    src = json.loads(read(a.analysis))
    label = str(src.get("label", "")).strip()
    need(label, "label(학생 구분값)이 없습니다.")
    mask = masks(src)
    d = src.get("data") or {}
    acts = d.get("acts")
    need(is_list(acts) and acts, "acts: 활동이 하나도 없습니다.")
    names = [x.get("name", "") for x in acts]
    need(all(names) and len(set(names)) == len(names), "활동 이름(name)은 비어 있지 않고 서로 달라야 합니다.")
    blocks = split_blocks(read(a.activities)) if a.activities else None
    raw = {"acts": {}, "records": {}}
    for x in acts:
        r = x.pop("raw", None)
        if isinstance(r, dict) and "block" in r:
            need(blocks is not None, f"활동 '{x['name']}': raw가 블록 번호인데 --activities 파일을 주지 않았습니다.")
            n = r["block"]
            need(isinstance(n, int) and 1 <= n <= len(blocks), f"활동 '{x['name']}': 블록 번호 {n}이 없습니다.")
            text = blocks[n - 1]["body"]
        else:
            need(isinstance(r, str) and r.strip(), f"활동 '{x['name']}': 원문(raw)이 비어 있습니다.")
            text = r
        raw["acts"][x["name"]] = apply_mask(text, mask)
    if a.records:
        sys.path.insert(0, HERE)
        import count_words
        for k, v in count_words.sections(a.records, a.one_student).items():
            raw["records"][k] = apply_mask(v.strip(), mask)
    ver = version(d)
    (check_v1 if ver == 1 else check_v2)(d, set(names))
    dots = dotted(d)
    find_masked(mask, d, "분석")
    crit = os.path.join(ASSETS, "criteria.json")
    if os.path.exists(crit):
        d["_criteria"] = json.loads(read(crit))
    state, key = ({}, None)
    if a.keep:
        state, key = keep_state(a.keep)
    key = key or ("briefing-" + re.sub(r"\s+", "", label) + "-" + secrets.token_hex(4))
    if ver == 1 and not os.path.exists(TEMPLATE_V1):
        raise Bad("1판 형식의 분석입니다. 이 묶음에는 1판 양식이 없으므로, references/analyze.md의 2판 형식(view, fit, questions, homeroom)으로 분석을 다시 적습니다.")
    t = read(TEMPLATE if ver == 2 else TEMPLATE_V1)
    fonts = read(FONTS) if os.path.exists(FONTS) else ""
    for k, v in (("__FONTS__", fonts), ("__LABEL_HTML__", html.escape(label)), ("__LABEL_JSON__", js(label)),
                 ("__KEY_JSON__", js(key)), ("__DATA_JSON__", js(d)), ("__RAW_JSON__", js(raw)), ("__INIT_JSON__", js(state))):
        need(k in t, f"양식 파일에 {k} 자리가 없습니다.")
        t = t.replace(k, v)
    out = a.out or (re.sub(r"\s+", "", label) + "_브리핑.html")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(t)
    print(f"만들었습니다: {out} ({ver}판)")
    if ver == 1:
        qs = sum(1 for p in d.get("polish", []) for r in p.get("rows", []) if r.get("q"))
        print(f"{label}: 물줄기 {d['overview']['verdict']}, 활동 {len(acts)}개, 면담 질문 {qs}개, 보완 과제 {len(d.get('tasks', []))}개")
    else:
        qs = sum(1 for x in acts for r in x.get("questions", []) if r.get("q"))
        print(f"{label}: 이어지는 기록 {d['overview']['verdict']}, 올해 필요한 것 {len(d.get('hypotheses', []))}개, "
              f"활동 {len(acts)}개, 면담 질문 {qs}개, 보완 과제 {len(d.get('tasks', []))}개")
        for x in acts:
            pc = {}
            for r in x.get("questions", []):
                pc[r["purpose"]] = pc.get(r["purpose"], 0) + 1
            print(f"  {x['name']}: {x['view']['verdict']}, 어울리는 영역 {x['fit']}, 연결 {x['link']['verdict']} | "
                  + ", ".join(f"{k} {v}" for k, v in pc.items()))
    if mask:
        print(f"가림: {len(mask)}개 항목. 대체 표기: {', '.join(dict.fromkeys(n or '(삭제)' for _, n in mask))}")
    if a.keep:
        print("담임이 적어 둔 내용을 옮겨 담았습니다.")
    if dots:
        print(f"다듬을 것: 문장을 가운데 점( · )으로 이은 곳이 {len(dots)}군데 있습니다. 문장을 나누거나 칸을 나눠 다시 만듭니다.")
        for x in dots[:8]:
            print("  " + x)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("read"); s.add_argument("files", nargs="+"); s.add_argument("--one-student", action="store_true"); s.set_defaults(fn=cmd_read)
    s = sub.add_parser("new"); s.add_argument("analysis"); s.add_argument("--activities"); s.add_argument("--records")
    s.add_argument("--one-student", action="store_true"); s.add_argument("--keep"); s.add_argument("-o", "--out"); s.set_defaults(fn=cmd_new)
    a = p.parse_args()
    try:
        a.fn(a)
    except Bad as e:
        sys.exit("고칠 것: " + str(e))


if __name__ == "__main__":
    main()
