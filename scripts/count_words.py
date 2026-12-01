#!/usr/bin/env python3
"""기록에 쓰인 평가 표현을 실제로 센다.

  python3 count_words.py 기록.xlsx [기록2.txt ...] [--words 낱말 ...] [--min 2]

xlsx는 첫 줄(제목 줄)의 칸 이름을 구역으로 삼아 구역별 횟수를 낸다. 글 파일(txt, md)은 파일 하나가 한 구역이다.
--words를 주면 기본 목록에 더해 센다.
"""
import argparse, os, sys

DEFAULT = ["분석", "주도", "융합", "돋보", "비판적", "리더십", "책임감", "실행력", "창의", "논리", "적극", "성실", "배려",
           "우수", "뛰어", "탁월", "꾸준", "능동", "열정", "협력", "소통", "공감", "문제 해결", "문제해결", "역량", "심화", "확장", "성장", "인상적"]


STUDENT_FIELDS = {
    "이름": "이름", "성명": "이름", "학생명": "이름", "학생이름": "이름", "학생성명": "이름",
    "학번": "학번", "학생학번": "학번", "학생번호": "학생 번호",
    "학생": "학생", "학생구분값": "구분값", "구분값": "구분값",
}


class StudentCheck(ValueError):
    pass


def sections(path, one_student=False):
    if path.lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            sys.exit("openpyxl이 없습니다. pip install openpyxl 뒤에 다시 실행합니다.")
        out, identities, groups = {}, {}, []
        multiple_rows = False
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            for ws in workbook:
                rows = (r for r in ws.iter_rows(values_only=True) if any(c not in (None, "") for c in r))
                head = next(rows, ())
                fields = {i: STUDENT_FIELDS[k] for i, value in enumerate(head)
                          if (k := "".join(str(value).split())) in STUDENT_FIELDS}
                sheet_fields = set()
                count = 0
                for r in rows:
                    count += 1
                    for i, c in enumerate(r):
                        if c in (None, ""):
                            continue
                        if i in fields:
                            kind = fields[i]
                            value = "".join(str(c).split())
                            if value:
                                if identities.setdefault(kind, value) != value:
                                    raise StudentCheck(f"'{kind}' 값이 서로 다릅니다. 한 학생의 기록만 남긴 파일을 다시 받습니다.")
                                sheet_fields.add(kind)
                        name = str(head[i]).strip() if i < len(head) and head[i] else f"{i + 1}번째 칸"
                        out[name] = out.get(name, "") + "\n" + str(c)
                if count:
                    multiple_rows |= count > 1
                    # 같은 식별 항목을 공유하는 시트끼리 잇는다. 식별 항목이 없는 시트는 따로 확인한다.
                    separate = []
                    for group in groups:
                        if sheet_fields & group:
                            sheet_fields |= group
                        else:
                            separate.append(group)
                    groups = separate + [sheet_fields]
        finally:
            workbook.close()
        if not one_student and (multiple_rows or len(groups) > 1):
            raise StudentCheck("여러 내용 줄이 있거나 시트들이 같은 학생의 것인지 확인되지 않습니다. "
                               "담임에게 확인한 뒤 한 학생의 자료이면 --one-student로 다시 읽습니다. "
                               "여러 학생이면 한 학생의 기록만 남긴 파일을 다시 받습니다.")
        return out
    with open(path, encoding="utf-8-sig") as f:
        return {os.path.splitext(os.path.basename(path))[0]: f.read()}


def report(secs, extra=(), minimum=2):
    words = list(dict.fromkeys(DEFAULT + list(extra)))
    rows = []
    for w in words:
        per = {k: v.count(w) for k, v in secs.items()}
        total = sum(per.values())
        if total >= minimum:
            rows.append((total, w, ", ".join(f"{k} {n}회" for k, n in per.items() if n)))
    print("\n----- 평가 표현 횟수 (words에 그대로 쓴다) -----")
    for total, w, detail in sorted(rows, reverse=True):
        print(f"{w}\t{total}회\t{detail}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--words", nargs="*", default=[])
    p.add_argument("--min", type=int, default=2)
    p.add_argument("--one-student", action="store_true")
    a = p.parse_args()
    secs = {}
    for f in a.files:
        try:
            content = sections(f, a.one_student)
        except StudentCheck as e:
            p.exit(1, f"확인: {e}\n")
        for k, v in content.items():
            secs[k] = secs.get(k, "") + "\n" + v
    print("구역: " + ", ".join(f"{k}({len(v)}자)" for k, v in secs.items()))
    report(secs, a.words, a.min)


if __name__ == "__main__":
    main()
