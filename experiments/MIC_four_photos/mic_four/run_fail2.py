"""Evaluate the existing FAIL2 model on the 44 side-view camera photographs."""
import argparse
import csv
import hashlib
import io
import json
import statistics
import time
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import ImageDraw

from fail2 import predict_slots, read_image

SLOTS = (1, 2, 3, 4)
HERE = Path(__file__).resolve().parent


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def preview(image, roi, slots, destination):
    image.thumbnail((900, 600))
    draw = ImageDraw.Draw(image)
    left, top, right, bottom = roi
    pitch = (right - left) / 4
    colors = {"OK": "#56e287", "FAIL2": "#ff5b62", "REVIEW": "#ffcf56"}
    for slot in slots:
        index = slot["slot_left_to_right"]
        x = (left + (index - 1) * pitch) * image.width
        y = top * image.height
        color = colors[slot["prediction"]]
        draw.rectangle((x, y, x + pitch * image.width, bottom * image.height), outline=color, width=2)
        value = slot["partial_probability"]
        score = "-" if value is None else f"{value:.2f}"
        caption = f"{index} {slot['prediction']} {score}"
        draw.rectangle((x, y - 16, x + pitch * image.width, y), fill="#151515")
        draw.text((x + 3, y - 14), caption, fill=color)
    image.save(destination, quality=90)


def score(rows):
    known = [r for r in rows if r["truth"] in ("0", "1")]
    counts = Counter((r["truth"], r["prediction"]) for r in known)
    tp, fn, pending_pos = (counts["1", verdict] for verdict in ("FAIL2", "OK", "REVIEW"))
    fp, tn, pending_neg = (counts["0", verdict] for verdict in ("FAIL2", "OK", "REVIEW"))
    positives = tp + fn + pending_pos
    return {
        "labeled_slots": len(known), "excluded_empty_slots": sum(r["truth"] == "x" for r in rows),
        "unlabeled_slots": sum(not r["truth"] for r in rows),
        "true_positive": tp, "false_positive": fp, "true_negative": tn, "false_negative_as_ok": fn,
        "review_on_partial": pending_pos, "review_on_normal": pending_neg,
        "partial_not_flagged_including_review": fn + pending_pos,
        "partial_recall_including_review": tp / positives if positives else None,
    }


def run(args):
    partial_threshold = getattr(args, "partial_threshold", args.min_confidence)
    model_bytes = args.model.read_bytes()
    model = json.loads(model_bytes)
    for key in ("mean", "scale", "weights"):
        vector = np.asarray(model[key], dtype=float)
        if vector.shape != (2,) or not np.isfinite(vector).all() or (key == "scale" and (vector <= 0).any()):
            raise ValueError(f"Invalid FAIL2 model field: {key}")
    if not np.isfinite(float(model["bias"])):
        raise ValueError("Invalid FAIL2 model bias.")
    with args.manifest.open(newline="", encoding="utf-8-sig") as file:
        cases = list(csv.DictReader(file))
    names = {case["filename"] for case in cases}
    if not cases or len(names) != len(cases):
        raise ValueError("Manifest must contain unique image filenames.")
    with ZipFile(args.archive) as archive:
        photos = [n for n in archive.namelist() if Path(n).suffix.lower() in (".jpg", ".jpeg", ".png")]
        members = {Path(n).name: n for n in photos}
        if len(photos) != len(members) or names != members.keys():
            raise ValueError("ZIP and manifest must contain the same uniquely named photographs.")
        args.out.mkdir(parents=True, exist_ok=False)
        previews = args.out / "previews"
        previews.mkdir()
        photos_out, slots_out = [], []
        for case in cases:
            filename = case["filename"]
            roi = tuple(float(case[key]) for key in ("left", "top", "right", "bottom"))
            image = read_image(io.BytesIO(archive.read(members[filename])))
            slots = []
            start = time.perf_counter()
            observations = predict_slots(image, roi, SLOTS, model, args.min_confidence, partial_threshold)
            predict_ms = round((time.perf_counter() - start) * 1000, 3)
            for observation in observations:
                index = observation["slot"]
                truth = case[f"truth_{index}"].strip().lower()
                if truth not in ("", "0", "1", "x"):
                    raise ValueError(f"{filename}: truth_{index} must be 0, 1, x, or blank")
                seated = observation["seated"]
                slots.append({"filename": filename, "slot_left_to_right": index,
                              "prediction": "REVIEW" if seated is None else ("OK" if seated else "FAIL2"),
                              "partial_probability": observation["partial_probability"], "truth": truth})
            failures = [str(s["slot_left_to_right"]) for s in slots if s["prediction"] == "FAIL2"]
            pending = [str(s["slot_left_to_right"]) for s in slots if s["prediction"] == "REVIEW"]
            verdict = "FAIL2" if failures else ("REVIEW" if pending else "OK")
            slots_out.extend(slots)
            photos_out.append({"filename": filename, "seating_only": verdict, "fail2_slots": "/".join(failures),
                               "review_slots": "/".join(pending), "predict_ms": predict_ms})
            preview(image, roi, slots, previews / (Path(filename).stem + ".jpg"))
            print(f"{filename} {verdict} | FAIL2 {','.join(failures) or '-'} | REVIEW {','.join(pending) or '-'}")
    write_csv(args.out / "photos.csv", photos_out)
    write_csv(args.out / "slots.csv", slots_out)
    summary = {
        "images": len(photos_out), "slots": len(slots_out), "confidence_threshold": args.min_confidence,
        "seated_max_score": round(1 - args.min_confidence, 10),
        "partial_min_score": partial_threshold,
        "scope": "side_view_seating_only_left_to_right",
        "median_cpu_predict_ms": round(statistics.median(r["predict_ms"] for r in photos_out), 3),
        "model_sha256": hashlib.sha256(model_bytes).hexdigest(),
        "image_predictions": dict(Counter(r["seating_only"] for r in photos_out)),
        "slot_predictions": dict(Counter(r["prediction"] for r in slots_out)), "scoring": score(slots_out),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Results: {args.out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--manifest", type=Path, default=HERE / "camera44.csv")
    parser.add_argument("--model", type=Path, default=Path("runs/fail2_pilot/model.json"))
    parser.add_argument("--min-confidence", type=float, default=.80)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if not 0.5 < args.min_confidence < 1:
        parser.error("--min-confidence must be greater than 0.5 and less than 1")
    try:
        run(args)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")
