"""Compare VLM color suggestions only on uncertain slots of the top-view inspection."""
import argparse
import base64
import csv
import json
import mimetypes
import time
from collections import Counter
from pathlib import Path

from review_full import ask, get_json

COLORS = ("RED", "ORANGE", "YELLOW", "BLUE", "PINK")
CODES = {c: "fuse_" + c.lower() for c in COLORS}
PROMPTS = (
    "This overhead image shows a single black fuse holder with four horizontal fuse slots "
    "stacked vertically. Count the slots from top to bottom. What is the color of fuse at slot "
    "{slot}? Ignore blue connectors on the sides. If you cannot clearly see the color, answer UNCLEAR. "
    "Answer one word only: RED, ORANGE, YELLOW, BLUE, PINK, or UNCLEAR.",
    "Look only at the colored plastic bar in position {slot} out of four, counted top to bottom "
    "along the center of this fuse holder. Ignore the side connectors. "
    "Output one word: RED, ORANGE, YELLOW, BLUE, PINK, or UNCLEAR. Do not guess."
)


def route(row, threshold):
    fused, raw, color = row["prediction"], row["raw_yolo"], row["color_model"]
    strong = float(row["color_model_score"] or 0) >= .90 and color in CODES.values()
    if not fused or row["A_top_only"] == "REVIEW":
        return "unresolved"
    if strong and raw and raw != color:
        return "model_conflict"
    if row["source"].startswith("color_model"):
        return "color_fallback"
    if fused in CODES.values() and float(row["score"] or 0) < threshold and not (strong and color == fused):
        return "weak_uncorroborated"
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slots_csv", type=Path)
    parser.add_argument("image_dir", type=Path, help="Directory with the original top photographs")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--weak", type=float, default=.60)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.timeout <= 0 or not 0 <= args.weak <= 1:
        parser.error("Check port, timeout, and weak score.")
    with args.slots_csv.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    keys = {(r["filename"], r["slot_top_to_bottom"]) for r in rows}
    if not rows or len(keys) != len(rows):
        parser.error("Missing or duplicate slot records.")
    for row in rows:
        name = row["filename"]
        if Path(name).name != name or row["slot_top_to_bottom"] not in ("1", "2", "3", "4"):
            parser.error("Invalid photo or slot in CSV.")
        row.update(route=route(row, args.weak), first="", second="", vlm_ms="", error="",
                   candidate_color=row["prediction"], candidate_A_top=row["A_top_only"])
    targets = [r for r in rows if r["route"]]
    url = f"http://127.0.0.1:{args.port}/v1"
    try:
        model = get_json(url + "/models", timeout=5)["data"][0]["id"] if targets else None
    except (OSError, ValueError, LookupError) as exc:
        parser.exit(1, f"VLM server not ready on port {args.port}: {exc}\n")
    args.out.mkdir(parents=True, exist_ok=False)
    last_name = None
    for row in targets:
        started = time.perf_counter()
        name = row["filename"]
        try:
            if last_name != name:
                path = args.image_dir / name
                mime = mimetypes.guess_type(name)[0]
                if mime not in ("image/jpeg", "image/png"):
                    raise ValueError("Use an original JPEG or PNG.")
                image_url = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
                last_name = name
            prompt = {"slot": row["slot_top_to_bottom"]}
            first = ask(url, model, image_url, PROMPTS[0].format(**prompt), args.timeout, CODES)
            row["first"] = first
            if first != "REVIEW":
                second = ask(url, model, image_url, PROMPTS[1].format(**prompt), args.timeout, CODES)
                row["second"] = second
                if first == second:
                    row["candidate_color"] = first
                    row["candidate_A_top"] = "OK" if first == row["reference_A_color"] else "FAIL3"
        except (OSError, ValueError, LookupError, TypeError) as exc:
            row["error"] = type(exc).__name__
        row["vlm_ms"] = round((time.perf_counter() - started) * 1000)
        print(f"{name} #{row['slot_top_to_bottom']} {row['route']}: {row['prediction'] or '-'} "
              f"-> {row['candidate_color'] or '-'} [{row['first'] or '-'}/{row['second'] or '-'}]")
    labeled = [r for r in rows if r["visual_color"] in CODES.values()]
    paired = [(r["prediction"] == r["visual_color"], r["candidate_color"] == r["visual_color"]) for r in labeled]
    summary = {"model": model, "slots": len(rows), "labeled": len(labeled), "routed": len(targets),
               "route_reasons": dict(Counter(r["route"] for r in targets)),
               "request_errors": sum(bool(r["error"]) for r in targets),
               "baseline_correct": sum(a for a, b in paired), "candidate_correct": sum(b for a, b in paired),
               "fixed": sum(not a and b for a, b in paired), "regressed": sum(a and not b for a, b in paired)}
    with (args.out / "top_slots_vlm.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
