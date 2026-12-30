"""Join the selected top and side photographs into one inspection per product."""
import argparse
import csv
import json
from html import escape
from pathlib import Path

PAIRINGS = (
    ("set_1", "060306.png", "060312.png", False,
     "상단을 측면 방향으로 뒤집으면 노랑·빨강·주황·빨강인데, 측면은 노랑·주황·빨강·빨강으로 보여 짝을 다시 확인해야 합니다."),
    ("set_2", "060316.png", "060314.png", True,
     "사진의 색 배열을 기준으로 측면 왼쪽 1·2·3·4번을 상단 위쪽 4·3·2·1번에 대응합니다."),
)
SEVERITIES = ("FAIL1", "FAIL2", "FAIL3")


def read_slots(path, number):
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    mapped = {(row["filename"], int(row[number])): row for row in rows}
    if len(mapped) != len(rows):
        raise ValueError(f"Duplicate slot in {path}")
    return mapped


def fuse(top, side):
    if top == "FAIL1" and side == "FAIL2":
        return [], True
    codes = [code for code in SEVERITIES if code in (top, side)]
    return codes, "REVIEW" in (top, side)


def build(root):
    top = read_slots(root / "top/top_slots.csv", "slot_top_to_bottom")
    side = read_slots(root / "side/slots.csv", "slot_left_to_right")
    cases = []
    for case_id, top_name, side_name, paired, explanation in PAIRINGS:
        details = []
        for slot in range(1, 5):
            side_index = 5 - slot
            upper = top[top_name, slot]
            lower = side[side_name, side_index] if paired else None
            failures, review = fuse(upper["A_top_only"], lower["prediction"]) if lower else ([], True)
            details.append({
                "case_id": case_id, "physical_slot": slot, "side_image_slot": side_index if paired else None,
                "A_reference_color": upper["reference_A_color"], "top_detected": upper["prediction"],
                "top_score": upper["score"], "top_verdict": upper["A_top_only"],
                "visual_color": upper.get("visual_color"), "top_candidates": upper.get("candidates"),
                "detection_source": upper.get("source"), "raw_yolo": upper.get("raw_yolo"),
                "color_model": upper.get("color_model"), "color_model_score": upper.get("color_model_score"),
                "seating_score": lower["partial_probability"] if lower else None,
                "side_verdict": lower["prediction"] if lower else None,
                "defects": failures, "review": review,
            })
        fail_codes = [code for code in SEVERITIES if any(code in row["defects"] for row in details)]
        pending = [row["physical_slot"] for row in details if row["review"]] if paired else []
        verdict = "+".join(fail_codes) if fail_codes else ("REVIEW" if pending or not paired else "PASS")
        cases.append({"case_id": case_id, "top": top_name, "side": side_name, "pair_verified_by_visible_colors": paired,
                      "profile": "A", "verdict": verdict, "notes": explanation, "review_slots": pending, "slots": details})
    return cases


def render(cases):
    def esc(value):
        return escape(str(value)) if value is not None and value != "" else "—"

    sections = []
    for case in cases:
        lines = []
        for row in case["slots"]:
            verdict = "+".join(row["defects"]) or ("REVIEW" if row["review"] else "PASS")
            rule = verdict + " · 추가 검토" if row["defects"] and row["review"] else verdict
            values = (row["physical_slot"], row["side_image_slot"], row["A_reference_color"],
                      row["visual_color"], row["raw_yolo"], row["color_model"], row["color_model_score"],
                      row["top_detected"], row["top_verdict"], row["side_verdict"], row["seating_score"], rule)
            candidates = esc(row["top_candidates"])
            if row["top_candidates"]:
                candidates = f'<details><summary>탐지 후보</summary>{candidates}</details>' 
            reviews = []
            for label, key in (("색", "vlm_color"), ("체결", "vlm_seating")):
                if key in row:
                    reply = row[key]
                    reviews.append(f"{label} {reply['status']}" + (f" ({reply['error']})" if reply["error"] else ""))
            lines.append("<tr>" + "".join(f"<td>{esc(value)}</td>" for value in values) +
                         f"<td>{candidates}</td><td>{esc(' · '.join(reviews))}</td></tr>")
        top_path = esc(case["top"])
        side_path = "previews/" + esc(Path(case["side"]).stem) + ".jpg"
        sections.append(f'''<article><h2>{esc(case["case_id"])} <strong class="{esc(case["verdict"].split("+")[0])}">
{esc(case["verdict"])}</strong></h2><p>{esc(case["notes"])}</p>
<div class="photos"><figure><figcaption>상단 · 위에서 아래로 1–4</figcaption>
<a href="top/{top_path}"><img src="top/{top_path}" alt="상단 원본"></a></figure>
<figure><figcaption>측면 · 표시 번호는 화면 왼쪽부터 1–4</figcaption>
<a href="side/{side_path}"><img src="side/{side_path}" alt="측면 체결 판정"></a></figure></div>
<div class="table"><table><thead><tr><th>물리 슬롯</th><th>측면 번호</th><th>A 기준색</th>
<th>사진 판독색</th><th>보완 전 YOLO</th><th>색 보조 모델</th><th>색 점수</th><th>최종 색</th><th>상단 판정</th><th>측면 판정</th><th>부분 삽입 점수</th><th>종합</th><th>YOLO 후보</th><th>SmolVLM</th>
</tr></thead><tbody>{''.join(lines)}</tbody></table></div></article>''')
    return '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ADDvance · 제품 세트 검사</title><style>
body{font:15px system-ui,sans-serif;background:#eef3fa;color:#172840;margin:0}main{max-width:1150px;margin:auto;padding:20px}
article{background:white;border:1px solid #d4dfea;border-radius:16px;padding:18px;margin:16px 0}
h2{display:flex;align-items:center;gap:15px}strong{border-radius:8px;padding:6px 9px;font-size:14px}
.FAIL1,.FAIL2,.FAIL3{background:#ffdfdf;color:#811e30}.REVIEW{background:#fff0c8;color:#765000}.PASS{background:#d6f4e3}
.photos{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr));gap:16px}
figure{margin:0}img{width:100%;display:block;border-radius:8px}figcaption{margin:8px 0}.table{overflow:auto}
table{width:100%;border-collapse:collapse;margin-top:16px;text-align:left}td,th{padding:8px;border-bottom:1px solid #e6edf6;white-space:nowrap}
</style><main><h1>제품 세트 검사 · A 기준</h1>
<p>상단은 색 배열을 검사합니다. 측면은 부분 삽입 점수 0.60 이상을 불량으로 봅니다.</p>''' + "".join(sections) + "</main></html>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    cases = build(args.root)
    (args.root / "pair_report.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.root / "pair_report.html").write_text(render(cases), encoding="utf-8")
    for case in cases:
        failures = [f'{row["physical_slot"]}번 {"+".join(row["defects"])}' for row in case["slots"] if row["defects"]]
        print(case["case_id"], case["verdict"], "|", ", ".join(failures) or case["notes"])
    print("HTML:", args.root / "pair_report.html")


if __name__ == "__main__":
    main()
