"""Run on-device seating inference and build the ADDvance inspection report."""
import argparse
import csv
import json
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import quote

from review_vlm import review
from run_fail2 import run, score, write_csv

HERE = Path(__file__).resolve().parent
LABELS = {"OK": "체결 정상", "FAIL2": "체결 불량", "REVIEW": "재검토"}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def badge(verdict):
    return f'<span class="badge {verdict.lower()}">{LABELS[verdict]}</span>'


def render(out, photos, rows, summary):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["filename"]].append(row)
    stats = summary["scoring"]
    tp = stats["true_positive"]
    partial = tp + stats["false_negative_as_ok"] + stats["review_on_partial"]
    counts = summary["image_predictions"]
    overview = [
        ("검사 사진", str(summary["images"])),
        ("체결 정상", str(counts.get("OK", 0))),
        ("체결 불량", str(counts.get("FAIL2", 0))),
        ("재검토", str(counts.get("REVIEW", 0))),
        ("불량 슬롯 검출", f"{tp} / {partial}" if partial else "—"),
        ("측면 추론 중앙값", f'{summary["median_cpu_predict_ms"]:.2f} ms'),
    ]
    tiles = "".join(f'<div class="tile"><span>{label}</span><strong>{value}</strong></div>'
                    for label, value in overview)
    cards = []
    for photo in photos:
        name = photo["filename"]
        verdict = photo["seating_only"]
        mark = quote("previews/" + Path(name).stem + ".jpg")
        flagged = photo["fail2_slots"].replace("/", " · ") or "—"
        pending = photo["review_slots"].replace("/", " · ") or "—"
        slot_rows = []
        for row in grouped[name]:
            probability = f'{float(row["partial_probability"]):.1%}' if row["partial_probability"] else "—"
            truth = {"0": "정상", "1": "부분 삽입", "x": "채점 제외"}.get(row["truth"], "—")
            vlm = row.get("vlm_verdict")
            if vlm and row.get("vlm_error"):
                suggestion = "호출 실패"
            elif vlm:
                suggestion = LABELS[vlm] + f' · {row["vlm_ms"]} ms'
            else:
                suggestion = "—"
            slot_rows.append(
                f'<tr><th>{row["slot_left_to_right"]}</th><td>{badge(row["prediction"])}</td>'
                f'<td>{probability}</td><td>{truth}</td><td>{suggestion}</td></tr>'
            )
        heading = name[4:21].replace("_", " ", 1).replace("_", ":") if name.startswith("WIN_") else Path(name).stem
        cards.append(f'''<article data-result="{verdict}" data-review="{int(bool(photo["review_slots"]))}">
            <header><h2>{escape(heading)}</h2>{badge(verdict)}</header>
            <a href="{mark}"><img src="{mark}" loading="lazy" alt="{escape(name)} 슬롯 위치"></a>
            <div class="body"><p>불량 슬롯 <strong>{flagged}</strong> · 재검토 슬롯 <strong>{pending}</strong></p>
            <table><thead><tr><th>슬롯</th><th>체결 판정</th><th>부분 삽입 점수</th>
            <th>사진 판독</th><th>VLM 참고</th></tr></thead><tbody>{''.join(slot_rows)}</tbody></table></div></article>''')
    vlm_stats = summary.get("vlm_advisory")
    if vlm_stats:
        trial = vlm_stats["what_if_scoring"]
        foot = (f'<p>VLM 호출 {vlm_stats["attempted"]}건 · 성공 {vlm_stats["successful"]}건 · '
                f'응답 채택 가정 시 불량 슬롯 {trial["true_positive"]}/{partial}, '
                f'정상을 불량으로 표시 {trial["false_positive"]}건, '
                f'불량을 정상으로 표시 {trial["false_negative_as_ok"]}건</p>')
    else:
        foot = ""
    html = f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ADDvance | 측면 체결 검사</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f2f5fa;color:#15233c;font:14px system-ui,sans-serif}}
main{{margin:auto;max-width:1320px;padding:28px 24px 60px}}h1{{font-size:28px;margin:6px 0}}
p{{margin:10px 0;color:#43546e}}.brand{{color:#1d54ac;font-weight:750;letter-spacing:.08em}}
.tiles,.cards{{display:grid;gap:14px}}.tiles{{grid-template-columns:repeat(auto-fit,minmax(130px,1fr));margin:25px 0}}
.tile,article{{border:1px solid #dce4ef;border-radius:15px;background:white;overflow:hidden}}
.tile{{padding:15px;display:grid;gap:8px}}.tile span{{color:#43546e}}.tile strong{{font-size:23px}}
.cards{{grid-template-columns:repeat(auto-fit,minmax(min(100%,435px),1fr))}}.tools{{display:flex;gap:8px;flex-wrap:wrap;margin:18px 0}}
button{{background:#fff;border:1px solid #cbd8ec;border-radius:8px;padding:8px 12px;color:#18345d;cursor:pointer}}
button[aria-pressed=true]{{background:#1c51a6;color:white}}article header{{padding:13px 16px;display:flex;justify-content:space-between;align-items:center}}
h2{{margin:0;font-size:15px}}img{{display:block;width:100%;background:#142035}}.body{{padding:5px 14px 14px}}
.badge{{display:inline-block;border-radius:6px;font-size:12px;white-space:nowrap;padding:4px 7px;font-weight:650}}
.ok{{background:#dcf5e7;color:#135537}}.fail2{{background:#ffe5e5;color:#881b27}}.review{{background:#fff1cc;color:#6e4a00}}
table{{width:100%;border-collapse:collapse;text-align:left;font-size:12px}}th,td{{padding:6px 4px;border-top:1px solid #e8eef6}}
[hidden]{{display:none!important}}@media(max-width:500px){{main{{padding:20px 10px}}}}
</style>
<main><div class="brand">ADDvance</div><h1>측면 체결 검사</h1>
<p>실제 카메라 사진 · 왼쪽부터 슬롯 1–4 · 정상 ≤ {summary["seated_max_score"]:.2f} · 불량 ≥ {summary["partial_min_score"]:.2f}</p>
<p>사진 판독 기준 {stats["labeled_slots"]}개 슬롯 채점 · 정상 오탐 {stats["false_positive"]}건 · 불량에서 재검토 {stats["review_on_partial"]}건</p>
<div class="tiles">{tiles}</div>{foot}
<nav class="tools" aria-label="판정 필터">
<button data-filter="all" aria-pressed="true">전체</button><button data-filter="FAIL2" aria-pressed="false">체결 불량</button>
<button data-filter="pending" aria-pressed="false">재검토 슬롯 포함</button><button data-filter="OK" aria-pressed="false">체결 정상</button>
</nav><div class="cards">{''.join(cards)}</div>
</main><script>
const buttons = document.querySelectorAll('[data-filter]');
const cards = document.querySelectorAll('article');
for (const button of buttons) button.addEventListener('click', () => {{
  for (const item of buttons) item.setAttribute('aria-pressed', item === button);
  const filter = button.dataset.filter;
  for (const card of cards) card.hidden = !(filter === 'all' ||
    (filter === 'pending' ? card.dataset.review === '1' : card.dataset.result === filter));
}});
</script></html>"""
    (out / "report.html").write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--model", type=Path, default=Path("runs/fail2_pilot/model.json"))
    parser.add_argument("--manifest", type=Path, default=HERE / "camera44_visual_truth.csv")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--min-confidence", type=float, default=.80)
    parser.add_argument("--vlm-endpoint")
    parser.add_argument("--vlm-model")
    parser.add_argument("--vlm-limit", type=int, default=44)
    parser.add_argument("--vlm-timeout", type=float, default=20)
    args = parser.parse_args()
    if not 0.5 < args.min_confidence < 1 or args.vlm_timeout <= 0 or args.vlm_limit <= 0:
        parser.error("Invalid threshold, timeout or review limit.")
    if bool(args.vlm_endpoint) != bool(args.vlm_model):
        parser.error("Specify both --vlm-endpoint and --vlm-model.")
    run(args)
    rows = read_csv(args.out / "slots.csv")
    photos = read_csv(args.out / "photos.csv")
    summary_path = args.out / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    render(args.out, photos, rows, summary)
    if args.vlm_endpoint:
        advice = review(args.archive, args.manifest, rows, args.vlm_endpoint, args.vlm_model,
                        args.vlm_timeout, args.vlm_limit)
        simulated = []
        for row in rows:
            extra = advice.get((row["filename"], int(row["slot_left_to_right"])), {})
            row.update({"vlm_verdict": "", "vlm_ms": None, "vlm_error": None, **extra})
            simulated.append(dict(row, prediction=row["vlm_verdict"] or row["prediction"]))
        write_csv(args.out / "slots_with_vlm.csv", rows)
        summary["vlm_advisory"] = {
            "model": args.vlm_model, "attempted": len(advice),
            "successful": sum(not x["vlm_error"] for x in advice.values()),
            "what_if_scoring": score(simulated),
        }
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        render(args.out, photos, rows, summary)
    print(f"HTML: {args.out / 'report.html'}")


if __name__ == "__main__":
    main()
