"""Evaluate a VLM on original side photographs, only for existing REVIEW slots."""
import argparse
import base64
import csv
import json
import statistics
import time
from collections import Counter
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

CODES = {"PARTIAL": "FAIL2", "SEATED": "OK", "UNCLEAR": "REVIEW"}
PROMPTS = (
    "Side view of four fuse sockets. Count the colored fuses from left to right. "
    "Inspect only fuse {slot}. PARTIAL: its body visibly sticks up above its own black socket rim. "
    "SEATED: only the fuse cap is visible and its body is flush with its socket. "
    "UNCLEAR: the slot, rim, or insertion state is not clearly visible. "
    "Ignore the four blue connectors underneath. Answer with exactly one word: PARTIAL, SEATED, or UNCLEAR.",
    "Judge fuse {slot} of the four upper sockets, numbered left to right. "
    "Look at the join between that fuse and the top edge of its own holder. "
    "If the fuse body protrudes with a clear height gap, answer PARTIAL. "
    "If you can clearly see it seated all the way, answer SEATED. If unsure, answer UNCLEAR. "
    "One word only."
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirect())


def get_json(url, data=None, timeout=60):
    headers = {"Content-Type": "application/json"}
    req = Request(url, data=json.dumps(data).encode() if data is not None else None, headers=headers)
    with OPENER.open(req, timeout=timeout) as response:
        return json.load(response)


def ask(url, model, image_url, prompt, timeout, codes=CODES):
    body = {"model": model, "temperature": 0, "max_tokens": 12, "stream": False, "messages": [
        {"role": "user", "content": [{"type": "text", "text": prompt},
                                     {"type": "image_url", "image_url": {"url": image_url}}]},
    ]}
    response = get_json(url + "/chat/completions", body, timeout)
    answer = response["choices"][0]["message"]["content"]
    return codes.get(answer.strip().upper(), "REVIEW") if isinstance(answer, str) else "REVIEW"


def scores(rows, key, review_only=False):
    known = [r for r in rows if r["truth"] in ("0", "1") and
             (not review_only or r["prediction"] == "REVIEW")]
    counts = Counter((r["truth"], r[key]) for r in known)
    return {"labeled_slots": len(known),
            "defects_detected": counts["1", "FAIL2"], "false_alarms": counts["0", "FAIL2"],
            "miss_as_ok": counts["1", "OK"], "normal_confirmed": counts["0", "OK"],
            "defects_still_review": counts["1", "REVIEW"], "normals_still_review": counts["0", "REVIEW"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("slots_csv", type=Path, help="Existing candidate_060/slots.csv")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--limit", type=int, default=0, help="0 means all REVIEW slots")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.limit < 0 or args.timeout <= 0:
        parser.error("Check port, limit and timeout.")
    with args.slots_csv.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    keys = {(r["filename"], r["slot_left_to_right"]) for r in rows}
    if not rows or len(keys) != len(rows) or any(
            r["slot_left_to_right"] not in ("1", "2", "3", "4")
            or r["prediction"] not in ("FAIL2", "OK", "REVIEW") for r in rows):
        parser.error("Invalid baseline slot CSV.")
    targets = [r for r in rows if r["prediction"] == "REVIEW"]
    if args.limit:
        targets = targets[:args.limit]
    url = f"http://127.0.0.1:{args.port}/v1"
    try:
        model = get_json(url + "/models", timeout=5)["data"][0]["id"] if targets else None
    except (OSError, ValueError, LookupError) as exc:
        parser.exit(1, f"VLM server not ready on port {args.port}: {exc}\n")
    args.out.mkdir(parents=True, exist_ok=False)
    for row in rows:
        row.update(vlm_first="", vlm_second="", vlm_error="", vlm_ms="", candidate=row["prediction"])
    with ZipFile(args.archive) as archive:
        members = [name for name in archive.namelist() if Path(name).suffix.lower() in (".jpg", ".jpeg", ".png")]
        photos = {Path(name).name: name for name in members}
        if len(photos) != len(members) or any(r["filename"] not in photos for r in targets):
            raise ValueError("Missing or duplicate image name in archive.")
        current = None
        for row in targets:
            filename, slot = row["filename"], row["slot_left_to_right"]
            if filename != current:
                mime = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
                image_bytes = archive.read(photos[filename])
                image_url = f"data:{mime};base64," + base64.b64encode(image_bytes).decode("ascii")
                current = filename
            started = time.perf_counter()
            try:
                first = ask(url, model, image_url, PROMPTS[0].format(slot=slot), args.timeout)
                row["vlm_first"] = first
                if first != "REVIEW":
                    second = ask(url, model, image_url, PROMPTS[1].format(slot=slot), args.timeout)
                    row["vlm_second"] = second
                    if first == second:
                        row["candidate"] = first
            except (OSError, ValueError, LookupError, TypeError) as exc:
                row["vlm_error"] = type(exc).__name__
            row["vlm_ms"] = round((time.perf_counter() - started) * 1000)
            print(f"{filename} slot {slot}: {row['vlm_first'] or '-'} / {row['vlm_second'] or '-'} "
                  f"-> {row['candidate']} ({row['vlm_ms']} ms) {row['vlm_error']}", flush=True)
    summary = {
        "model": model, "review_slots": sum(r["prediction"] == "REVIEW" for r in rows),
        "attempted": len(targets), "request_errors": sum(bool(r["vlm_error"]) for r in targets),
        "median_review_ms": statistics.median(r["vlm_ms"] for r in targets) if targets else None,
        "baseline": scores(rows, "prediction"), "with_vlm_if_applied": scores(rows, "candidate"),
        "review_subset_only": scores(rows, "candidate", review_only=True),
    }
    with (args.out / "slots_vlm.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("Results:", args.out)


if __name__ == "__main__":
    main()
