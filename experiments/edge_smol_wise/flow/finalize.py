"""Combine edge inspection, selective SmolVLM review and a WISE integration record."""
import argparse
import base64
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request
from zipfile import ZipFile

from pair_report import SEVERITIES, build, fuse, read_slots, render
from review_full import CODES as SEATING_CODES, OPENER, PROMPTS as SEATING_PROMPTS, ask, get_json
from review_top import CODES as COLOR_CODES, PROMPTS as COLOR_PROMPTS, route


def data_url(name, data):
    mime = "image/png" if name.lower().endswith(".png") else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def check(url, model, image, slot, prompts, codes):
    evidence = {"status": "REVIEW", "answers": [], "error": None}
    if not model:
        evidence["error"] = "VLM unavailable"
        return evidence
    try:
        for prompt in prompts:
            answer = ask(url, model, image, prompt.format(slot=slot), 60, codes)
            evidence["answers"].append(answer)
            if answer == "REVIEW":
                break
        if len(evidence["answers"]) == 2 and evidence["answers"][0] == evidence["answers"][1]:
            evidence["status"] = evidence["answers"][0]
    except (OSError, TypeError, ValueError, LookupError) as error:
        evidence["error"] = type(error).__name__
    return evidence


def apply_top(slot, result):
    color = result["status"]
    if color == "REVIEW":
        slot["top_verdict"] = "REVIEW"
    else:
        slot["top_detected"] = color
        slot["top_verdict"] = "OK" if color == slot["A_reference_color"] else "FAIL3"


def review_cases(root, cases, photos, url, apply):
    tops = read_slots(root / "top/top_slots.csv", "slot_top_to_bottom")
    with ZipFile(photos / "side.zip") as archive:
        model = None
        model_checked = False
        images = {}
        for case in cases:
            case["edge_verdict"] = case["verdict"]
            case["vlm_slots"] = []
            if not case["pair_verified_by_visible_colors"]:
                continue
            for slot in case["slots"]:
                num = slot["physical_slot"]
                top = tops[case["top"], num]
                top_reason = route(top, .60) if top["A_top_only"] != "FAIL1" else ""
                review_side = slot["side_verdict"] == "REVIEW" and slot["top_verdict"] != "FAIL1"
                if not top_reason and not review_side:
                    continue
                case["vlm_slots"].append(num)
                if not model_checked:
                    model_checked = True
                    try:
                        model = get_json(url + "/models", timeout=5)["data"][0]["id"]
                    except (OSError, ValueError, LookupError, TypeError) as error:
                        print(f"VLM unavailable: {type(error).__name__}", flush=True)
                if top_reason:
                    name = case["top"]
                    if model and name not in images:
                        images[name] = data_url(name, (photos / "top" / name).read_bytes())
                    check_top = check(url, model, images.get(name), num, COLOR_PROMPTS, COLOR_CODES)
                    slot["vlm_color"] = {"reason": top_reason, **check_top}
                    if apply:
                        apply_top(slot, check_top)
                if review_side:
                    name = case["side"]
                    if model and name not in images:
                        images[name] = data_url(name, archive.read(name))
                    check_side = check(url, model, images.get(name), slot["side_image_slot"],
                                       SEATING_PROMPTS, SEATING_CODES)
                    slot["vlm_seating"] = check_side
                    if apply:
                        slot["side_verdict"] = check_side["status"]
                slot["defects"], slot["review"] = fuse(slot["top_verdict"], slot["side_verdict"])
                print(f'{case["case_id"]} slot {num} | color {slot.get("vlm_color", {}).get("status", "-")} | '
                      f'seating {slot.get("vlm_seating", {}).get("status", "-")}', flush=True)
            codes = [c for c in SEVERITIES if any(c in s["defects"] for s in case["slots"])]
            case["review_slots"] = [s["physical_slot"] for s in case["slots"] if s["review"]]
            case["verdict"] = "+".join(codes) if codes else ("REVIEW" if case["review_slots"] else "PASS")
        return model


def records(root, cases, model, apply):
    stamp = datetime.now(timezone.utc).isoformat()
    for case in cases:
        defects = {code: [s["physical_slot"] for s in case["slots"] if code in s["defects"]]
                   for code in SEVERITIES}
        pending = [s["physical_slot"] for s in case["slots"] if s["review"]]
        yield {
            "inspection_id": f'{root.name}:{case["case_id"]}', "product_id": case["case_id"],
            "profile": case["profile"], "timestamp_utc": stamp, "verdict": case["verdict"],
            "edge_verdict": case["edge_verdict"], "paired": case["pair_verified_by_visible_colors"],
            "missing_slots": defects["FAIL1"], "seating_slots": defects["FAIL2"],
            "wrong_color_slots": defects["FAIL3"], "review_slots": pending,
            "vlm_slots": case["vlm_slots"], "vlm_model": model,
            "vlm_mode": "apply" if apply else "compare",
        }


def publish(path, url):
    # The configured HTTPS receiver maps these records into the project's WISE device tags.
    token = os.environ.get("WISE_INGEST_TOKEN")
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        headers = {"Content-Type": "application/json", "Idempotency-Key": row["inspection_id"]}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            request = Request(url, data=line.encode("utf-8"), headers=headers, method="POST")
            with OPENER.open(request, timeout=10) as response:
                print(f'WISE relay {row["inspection_id"]}: HTTP {response.status}')
        except (OSError, ValueError) as error:
            raise SystemExit(f'WISE relay failed for {row["inspection_id"]}: {type(error).__name__}. '
                             f'Local record: {path}') from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--photos", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--wise-ingest", help="Project HTTPS relay that accepts an inspection JSON object")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    if args.wise_ingest:
        url = urlsplit(args.wise_ingest)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            parser.error("--wise-ingest requires an HTTPS relay URL without embedded credentials")
    cases = build(args.root)
    model = review_cases(args.root, cases, args.photos, f"http://127.0.0.1:{args.port}/v1", args.apply)
    mode = "VLM 후보 적용" if args.apply else "VLM 비교"
    for case in cases:
        case["notes"] += f' {mode} · 기존 {case["edge_verdict"]} · 재검토 호출 슬롯 {case["vlm_slots"]}'
    (args.root / "pair_report.json").write_text(json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.root / "pair_report.html").write_text(render(cases), encoding="utf-8")
    spool = args.root / "wise_events.jsonl"
    with spool.open("w", encoding="utf-8") as f:
        for row in records(args.root, cases, model, args.apply):
            print(row["product_id"], "|", row["verdict"], "| REVIEW", row["review_slots"])
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Report: {args.root / 'pair_report.html'}")
    print(f"Local WISE records: {spool}")
    if args.wise_ingest:
        publish(spool, args.wise_ingest)


if __name__ == "__main__":
    main()
