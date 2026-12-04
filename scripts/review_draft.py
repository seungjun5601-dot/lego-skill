"""최종 본문과 작성자가 기록한 독해·출처 점검이 같은 판인지 확인한다."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from draft_bytes import FULL, LIMITS, parse
from neis_bytes import neis_bytes


def load_bodies(path):
    rows = parse(path.read_text(encoding="utf-8-sig"))
    if not rows or any(k not in LIMITS or not body for k, body in rows) or len(dict(rows)) != len(rows):
        raise ValueError("영역별로 ## 자율, ## 진로 제목 아래 최종 본문을 한 번씩 적습니다.")
    return dict(rows)


# 브리핑과 요청 자료를 설명할 때 쓰는 말. 생기부 문장에는 잘 쓰지 않는다.
BRIEFING_WORDS = ("견주", "견줘", "맞대", "되살리", "되살려", "짚어", "짚고", "짚은", "짚는", "짚음")


def ending(quote):
    words = re.sub(r"[.。\s]+$", "", quote).split()
    return words[-1] if words else ""


def fingerprint(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def verify(bodies, reviews, source, full):
    errors = []
    if not isinstance(reviews, dict) or set(bodies) != set(reviews):
        return ["검독 영역과 본문 영역이 다릅니다."]
    for area, body in bodies.items():
        review = reviews[area]
        if not isinstance(review, dict) or review.get("본문판") != fingerprint(body):
            errors.append(f"{area}: 검독 뒤 본문이 달라졌습니다. 최종 본문을 다시 읽으세요.")
            continue
        size = neis_bytes(body)
        if size > LIMITS[area] or (full and size < FULL[area] and not str(review.get("부족한 근거") or "").strip()):
            errors.append(f"{area}: {size}바이트. 상한 초과를 고치거나 목표 미달이면 필요한 근거를 밝히세요.")
        if review.get("남은 문제") != [] or not isinstance(review.get("읽고 남는 학생의 모습"), str) or not review["읽고 남는 학생의 모습"].strip():
            errors.append(f"{area}: 읽고 남는 학생의 모습과 아직 고칠 곳을 확인하세요.")
        scenes = review.get("장면")
        if not isinstance(scenes, list) or not scenes:
            errors.append(f"{area}: 중심 활동별 독해 점검이 비어 있습니다.")
            continue
        found = [w for w in BRIEFING_WORDS if w in body]
        if found:
            errors.append(f"{area}: 브리핑 설명 말투가 본문에 있습니다({', '.join(found)}). 교사들이 실제로 쓰는 말로 바꿉니다.")
        closes = []
        for n, row in enumerate(scenes, 1):
            close = row.get("닫는 대목") if isinstance(row, dict) else None
            if not isinstance(close, str) or not close.strip() or close not in body:
                errors.append(f"{area} 장면 {n}: 이 활동을 닫는 대목을 본문 구절 그대로 적으세요. 없으면 그 활동이 무엇을 보여 주는지 읽히게 본문을 고칩니다.")
            else:
                closes.append(close)
            for field, material in (("상황·계기", body), ("학생의 선택·행동", body), ("받치는 원자료", source)):
                quote = row.get(field) if isinstance(row, dict) else None
                if not isinstance(quote, str) or not quote.strip() or quote not in material:
                    errors.append(f"{area} 장면 {n}: {field} 구절을 해당 본문이나 원자료에서 확인하세요.")
        ends = [ending(c) for c in closes]
        if len(ends) != len(set(ends)):
            errors.append(f"{area}: 활동을 닫는 대목들이 같은 말로 끝납니다({', '.join(e for e in ends if ends.count(e) > 1)}). 장면에서만 나올 말로 다르게 맺습니다.")
        if len(scenes) >= 2:
            links = review.get("잇는 말")
            if not isinstance(links, list) or len(links) < len(scenes) - 1 or any(not isinstance(x, str) or not x.strip() or x not in body for x in links):
                errors.append(f"{area}: 활동이 바뀌는 곳의 잇는 말을 본문 구절 그대로 {len(scenes) - 1}개 적으세요. 한 모습으로 묶이지 않으면 다음 활동을 여는 첫 구절을 적습니다.")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("body", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    bodies = load_bodies(args.body)
    if args.init:
        skeleton = {area: {"본문판": fingerprint(body), "읽고 남는 학생의 모습": "",
                            "장면": [{"상황·계기": "", "학생의 선택·행동": "", "받치는 원자료": "", "닫는 대목": ""}],
                            "잇는 말": [], "남은 문제": [], "부족한 근거": ""} for area, body in bodies.items()}
        args.review.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    if not args.source:
        parser.error("--source에 복사 요청문 또는 가린 원자료 파일을 지정합니다.")
    reviews = json.loads(args.review.read_text(encoding="utf-8-sig"))
    errors = verify(bodies, reviews, args.source.read_text(encoding="utf-8-sig"), args.full)
    if errors:
        raise SystemExit("\n".join(errors))
    print("초안 최종본과 검독 기록의 일치, 근거 구절, 활동을 닫고 잇는 대목, 분량을 확인했습니다.")


if __name__ == "__main__":
    main()
