"""Compare SmolVLM on existing REVIEW slots, with and without a seated reference."""
import argparse
import base64
import csv
import io
import json
import re
from collections import Counter
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen
from zipfile import ZipFile

from PIL import Image


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        return reader.fieldnames or [], list(reader)


def column(headers, override, names):
    for name in ([override] if override else names):
        if name in headers:
            return name
    raise SystemExit(f"CSV column missing: {override or names}. Actual columns: {headers}")


def request_json(url, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(url + path, data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def ask(url, model, picture, prompt, codes):
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    started = perf_counter()
    response = request_json(url, "/v1/chat/completions", {
        "model": model, "temperature": 0, "max_tokens": 32,
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}},
            {"type": "text", "text": prompt},
        ]}],
    })
    raw = response["choices"][0]["message"]["content"] or ""
    code = re.sub(r"[.!]+$", "", raw.strip().upper())
    return (code if code in codes else "INVALID"), raw, round(1000 * (perf_counter() - started))


def crop_slot(archive, members, annotation, name, slot):
    with Image.open(io.BytesIO(archive.read(members[name]))) as source:
        width, height = source.size
        left, top, right, bottom = (float(annotation[k]) for k in ("left", "top", "right", "bottom"))
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError(f"Invalid normalized ROI: {name}")
        pitch = (right - left) / 4
        return source.crop((
            round((left + (slot - 1) * pitch) * width),
            round(max(0, top - 0.015) * height),
            round((left + slot * pitch) * width),
            round(min(1, bottom + 0.035) * height),
        )).convert("RGB")


def compare_image(left, right):
    gap = 16
    canvas = Image.new("RGB", (left.width + gap + right.width, max(left.height, right.height)), "#777777")
    canvas.paste(left, (0, 0))
    canvas.paste(right, (left.width + gap, 0))
    return canvas


def outcome_counts(rows, column_name):
    counts = Counter()
    for row in rows:
        truth, verdict = row["truth"], row[column_name]
        if truth not in {"0", "1"}:
            counts["unlabeled"] += 1
        elif verdict == "PARTIAL":
            counts["defects_recovered" if truth == "1" else "normal_as_defect"] += 1
        elif verdict == "SEATED":
            counts["normal_resolved" if truth == "0" else "defect_as_normal"] += 1
        else:
            counts["defects_still_review" if truth == "1" else "normals_still_review"] += 1
    keys = ("defects_recovered", "normal_resolved", "normal_as_defect", "defect_as_normal",
            "defects_still_review", "normals_still_review", "unlabeled")
    return {key: counts[key] for key in keys}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("edge_csv", type=Path)
    parser.add_argument("--truth", type=Path, default=Path("server_fail2/camera44_visual_truth.csv"))
    parser.add_argument("--reference", required=True, help="Known seated image filename in the ZIP")
    parser.add_argument("--port", type=int, default=9932)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--status-column")
    parser.add_argument("--slot-column")
    args = parser.parse_args()

    headers, edge_rows = read_csv(args.edge_csv)
    filename_key = column(headers, None, ["filename", "image", "image_name", "file"])
    slot_key = column(headers, args.slot_column, ["slot_left_to_right", "visual_slot", "slot", "slot_index"])
    status_key = column(headers, args.status_column, [
        "prediction", "status", "slot_prediction", "slot_status", "pred_status", "predicted",
        "prediction_status", "edge_status", "edge_prediction", "decision", "verdict", "result",
    ])
    cases = list(dict.fromkeys(
        (Path(row[filename_key]).name, int(row[slot_key]))
        for row in edge_rows if row[status_key].strip().upper() == "REVIEW"
    ))
    if not cases:
        parser.error(f"No REVIEW rows found in {status_key!r}. CSV columns: {headers}")
    if any(slot not in range(1, 5) for _, slot in cases):
        parser.error("Expected physical side-view slot IDs 1–4, from left to right.")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    total_cases = len(cases)
    cases = cases[:args.limit]
    _, truth_rows = read_csv(args.truth)
    annotations = {Path(row["filename"]).name: row for row in truth_rows}
    reference = Path(args.reference).name
    if any(reference == name for name, _ in cases):
        parser.error("Reference must be a different image from every evaluated target.")
    if reference not in annotations or any(
        annotations[reference][f"truth_{slot}"] != "0" for slot in range(1, 5)
    ):
        parser.error("Reference must have four known fully seated slots in the annotations.")

    url = f"http://127.0.0.1:{args.port}"
    single_prompt = (
        "Inspect the fuse and its black socket from the side. Is the fuse partially inserted "
        "or fully seated? If the seating depth cannot be determined from the photo, say UNCLEAR. "
        "Reply with exactly one word: PARTIAL, SEATED, or UNCLEAR."
    )
    print(f"Selected {len(cases)} of {total_cases} REVIEW slots via {status_key}/{slot_key}", flush=True)
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    counts = {}
    with ZipFile(args.archive) as archive:
        members = {Path(name).name: name for name in archive.namelist()}
        for name in {reference, *(name for name, _ in cases)}:
            if name not in members or name not in annotations:
                parser.error(f"Missing ZIP image or ROI row: {name}")
        model = request_json(url, "/v1/models")["data"][0]["id"]
        refs = {slot: crop_slot(archive, members, annotations[reference], reference, slot)
                for slot in range(1, 5)}
        for name, slot in cases:
            target = crop_slot(archive, members, annotations[name], name, slot)
            ref = refs[slot]
            baseline, baseline_raw, baseline_ms = ask(
                url, model, target, single_prompt, {"PARTIAL", "SEATED", "UNCLEAR"},
            )
            checks = []
            for target_side, pair in (
                ("RIGHT", compare_image(ref, target)),
                ("LEFT", compare_image(target, ref)),
            ):
                prompt = (
                    f"The {target_side} panel is the TEST fuse. The other panel is a known fully seated "
                    "reference. Compare the exposed fuse height above the black socket lip in each panel. "
                    "If the test protrudes visibly more, answer PARTIAL. If the test height clearly matches "
                    "the reference, answer SEATED. If the socket lip is hidden, fuse types appear different, "
                    "or the difference is ambiguous, answer UNCLEAR. "
                    "Output one word only: PARTIAL, SEATED, or UNCLEAR."
                )
                pair.save(args.out / f"{Path(name).stem}_s{slot}_{target_side}.png")
                checks.append(ask(url, model, pair, prompt, {"PARTIAL", "SEATED", "UNCLEAR"}))
            right, left = checks
            paired = right[0] if right[0] == left[0] and right[0] in {"PARTIAL", "SEATED"} else "REVIEW"
            row = {
                "filename": name, "slot": slot, "truth": annotations[name][f"truth_{slot}"].strip(),
                "edge": "REVIEW", "single": baseline, "paired": paired,
                "single_raw": baseline_raw, "test_right_raw": right[1], "test_left_raw": left[1],
                "single_ms": baseline_ms, "paired_ms": right[2] + left[2],
            }
            rows.append(row)
            print(f"{name} s{slot} GT={row['truth'] or '?'} single={baseline} "
                  f"paired={paired} [{right[0]}/{left[0]}]", flush=True)
    with (args.out / "slots.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    counts = {
        "model": model, "reference": reference, "routed": total_cases, "tested": len(rows),
        "edge": outcome_counts(rows, "edge"),
        "single": outcome_counts(rows, "single"),
        "paired": outcome_counts(rows, "paired"),
    }
    summary = json.dumps(counts, indent=2)
    (args.out / "summary.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
