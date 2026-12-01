#!/usr/bin/env python3
"""초안의 나이스 바이트 수를 세고 상한을 넘었는지 알려 준다.

  python3 draft_bytes.py 초안.txt           상한을 넘은 초안을 알린다
  python3 draft_bytes.py 초안.txt --full    심층 과정. 목표 분량(자율·진로 1,490, 행특 890 이상)에 못 미친 초안도 알린다
  --sentences를 함께 붙이면 문장마다 바이트도 보여 준다. 어느 문장을 빼거나 되살릴지 정할 때 쓴다

초안 파일은 초안마다 '## 영역' 한 줄로 시작한다. 영역은 자율, 진로, 행특이다. 뒤에 번호를 붙여도 된다(## 자율 1).

  ## 자율
  (초안 글)
  ## 행특
  (초안 글)

상한: 자율 1,500바이트, 진로 1,500바이트, 행특 900바이트.
세는 규칙은 neis_bytes.py와 같다(한글 3, 영문·숫자·공백·문장부호 1, 엔터 1).
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from neis_bytes import neis_bytes  # noqa: E402

LIMITS = {"자율": 1500, "진로": 1500, "행특": 900}
FULL = {"자율": 1490, "진로": 1490, "행특": 890}   # --full: 심층 과정에서 채워야 하는 아래쪽 값


def parse(text):
    out, cur = [], None
    for line in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^##\s*(.+?)\s*$", line)
        if m:
            cur = [m.group(1), []]
            out.append(cur)
        elif cur is not None:
            cur[1].append(line)
    return [(name, "\n".join(lines).strip()) for name, lines in out]


def main():
    full = "--full" in sys.argv[1:]
    each = "--sentences" in sys.argv[1:]
    files = [a for a in sys.argv[1:] if a not in ("--full", "--sentences")]
    if len(files) != 1:
        sys.exit(__doc__)
    with open(files[0], encoding="utf-8-sig") as f:
        drafts = parse(f.read())
    if not drafts:
        sys.exit("'## 영역'으로 시작하는 초안이 없습니다. 예: ## 자율")
    over = unknown = empty = short = 0
    for name, body in drafts:
        area = next((a for a in LIMITS if name.startswith(a)), None)
        b = neis_bytes(body)
        if not body:
            empty += 1
            print(f"{name}: 글이 비어 있습니다.")
            continue
        if area is None:
            unknown += 1
            print(f"{name}: {b:,}바이트 (영역을 알 수 없어 상한과 견주지 못했습니다. 제목을 자율, 진로, 행특으로 시작합니다)")
            continue
        mx = LIMITS[area]
        if b > mx:
            over += 1
            print(f"{name}: {b:,} / {mx:,}바이트  넘음 +{b - mx}바이트 (한글로 {-(-(b - mx) // 3)}자쯤 줄입니다)")
        elif full and b < FULL[area]:
            short += 1
            print(f"{name}: {b:,} / {mx:,}바이트  모자람 -{FULL[area] - b}바이트 (목표 {FULL[area]:,}~{mx:,}. 한글로 {(FULL[area] - b + 2) // 3}자쯤 더 씁니다)")
        else:
            print(f"{name}: {b:,} / {mx:,}바이트" + ("  목표 안" if full else ""))
        if each:
            for i, s in enumerate(re.split(r"(?<=\.)\s+", body), 1):
                print(f"   {i:>2}. {neis_bytes(s):>4}바이트  {s[:24]}…")
    if unknown or empty:
        print(f"상한과 견주지 못한 초안이 {unknown + empty}개 있습니다. 제목 줄을 '## 자율'처럼 고치고 글을 채운 뒤 다시 셉니다."
              + (f" 넘은 초안은 {over}개입니다." if over else ""))
        sys.exit(1)
    if over:
        print(f"넘은 초안 {over}개를 줄여서 다시 셉니다.")
    if short:
        print(f"목표에 못 미친 초안이 {short}개 있습니다. 빼 두었던 대목을 문장으로 되살려 다시 셉니다. 자료를 다 썼으면 늘여 쓰지 말고 모자란 바이트를 초안 위에 알립니다.")
    if not over and not short:
        print("넘은 초안이 없습니다." if not full else "모든 초안이 목표 분량 안에 있습니다.")


if __name__ == "__main__":
    main()
