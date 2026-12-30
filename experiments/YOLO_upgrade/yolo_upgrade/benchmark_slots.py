"""Score top-view fuse classes against the visually checked ABC diagnostic cases."""
import argparse
import csv
import json
import math
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageOps

from inspect_pairs import HERE, assign_top, class_map, read_json, read_manifest, restore_top_box

TRUTH = {
    "A_01": ("red", "orange", "orange", "yellow"),
    "A_02": ("red", "orange", "orange", "yellow"),
    "A_03": ("orange", "red", "orange", "yellow"),
    "B_01": ("yellow", "orange", "blue", "red"),
    "B_02": ("yellow", "orange", "blue", "red"),
    "B_03": ("orange", "yellow", "blue", "red"),
    "C_01": ("yellow", "orange", "red", "red"),
    "C_02": ("yellow", "orange", "red", "red"),
    "C_03": ("empty", "orange", "red", "red"),
    "C_04": ("yellow", "orange", "red", "red"),
}
MODES = ("original", "oriented", "crop_oriented")


def crop_bounds(centers, size):
    points = [(x * size[0], y * size[1]) for x, y in centers]
    pitch = statistics.median(math.dist(a, b) for a, b in zip(points, points[1:]))
    margin = pitch * 0.85
    return (max(0, math.floor(min(x for x, _ in points) - margin)),
            max(0, math.floor(min(y for _, y in points) - margin)),
            min(size[0], math.ceil(max(x for x, _ in points) + margin)),
            min(size[1], math.ceil(max(y for _, y in points) + margin)))


def detect(model, original, config, mode, size, device, names):
    width, height = original.size
    first, last = config["top_centers"][0], config["top_centers"][-1]
    horizontal = abs((last[0] - first[0]) * width) > abs((last[1] - first[1]) * height)
    rotation = 90 if horizontal and mode != "original" else 0
    started = time.perf_counter()
    x0, y0, x1, y1 = (crop_bounds(config["top_centers"], original.size)
                      if mode == "crop_oriented" else (0, 0, width, height))
    image = original.crop((x0, y0, x1, y1)) if mode == "crop_oriented" else original
    if rotation:
        image = image.transpose(Image.Transpose.ROTATE_90)
    boxes = model.predict(source=image, imgsz=size, device=device, conf=0.15, batch=1, verbose=False)[0].boxes
    rows = []
    if boxes is not None:
        for cls, coords, score in zip(boxes.cls.cpu().tolist(), boxes.xywhn.cpu().tolist(), boxes.conf.cpu().tolist()):
            x, y, w, h = restore_top_box(coords, rotation)
            rows.append((names[int(cls)], (x0 + x * (x1 - x0)) / width, (y0 + y * (y1 - y0)) / height,
                         w * (x1 - x0) / width, h * (y1 - y0) / height, score))
    args = SimpleNamespace(top_min_confidence=0.50, empty_min_confidence=0.50)
    found = assign_top(rows, config, original.size, args, verified=True)
    return found, round((time.perf_counter() - started) * 1000, 2), rotation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--device", default="0")
    parser.add_argument("--sizes", type=int, nargs="+", default=[640, 960])
    args = parser.parse_args()

    from ultralytics import YOLO

    checkpoints = {"baseline": str(args.baseline)}
    if args.candidates:
        checkpoints.update(read_json(args.candidates))
    manifest = read_manifest(HERE / "pair_manifest.csv")
    calibration = read_json(HERE / "calibration.json")
    details, summary = [], []
    for name, path in checkpoints.items():
        model = YOLO(path)
        labels = class_map(model.names)
        for size in dict.fromkeys(args.sizes):
            with Image.open(args.dataset / manifest[0]["product_type"] / manifest[0]["top_image"]) as im:
                # Keep model initialization outside the reported per-image timings.
                model.predict(source=ImageOps.exif_transpose(im).convert("RGB"), imgsz=size,
                              device=args.device, conf=0.15, verbose=False)
            for mode in MODES:
                observations, timings = [], []
                for row in manifest:
                    case = row["case_id"]
                    with Image.open(args.dataset / row["product_type"] / row["top_image"]) as im:
                        image = ImageOps.exif_transpose(im).convert("RGB")
                    found, ms, rotation = detect(model, image, calibration[case], mode, size, args.device, labels)
                    timings.append(ms)
                    for slot, color in enumerate(TRUTH[case], 1):
                        expected = "empty_slot" if color == "empty" else f"fuse_{color}"
                        pred = found[slot]
                        observations.append({
                            "checkpoint": name, "imgsz": size, "mode": mode, "rotation": rotation,
                            "case_id": case, "slot": slot, "expected_class": expected,
                            "predicted_class": pred["top_label"], "confidence": pred["top_confidence"],
                            "match": expected == pred["top_label"], "reason": pred["top_reason"],
                        })
                details.extend(observations)
                yellow = [x for x in observations if x["expected_class"] == "fuse_yellow"]
                stats = {
                    "checkpoint": name, "imgsz": size, "mode": mode,
                    "correct": sum(x["match"] for x in observations), "slots": len(observations),
                    "yellow_correct": sum(x["match"] for x in yellow), "yellow_total": len(yellow),
                    "yellow_false_positives": sum(x["predicted_class"] == "fuse_yellow"
                                                 and x["expected_class"] != "fuse_yellow" for x in observations),
                    "false_empty": sum(x["predicted_class"] == "empty_slot"
                                       and x["expected_class"] != "empty_slot" for x in observations),
                    "unknown": sum(x["predicted_class"] is None for x in observations),
                    "median_wall_ms": round(statistics.median(timings), 2),
                }
                summary.append(stats)
                print(f'{name} {size} {mode}: 슬롯 {stats["correct"]}/{stats["slots"]} | '
                      f'노랑 {stats["yellow_correct"]}/{stats["yellow_total"]} '
                      f'오탐 {stats["yellow_false_positives"]} | '
                      f'빈 슬롯 오탐 {stats["false_empty"]} | 미확정 {stats["unknown"]} | '
                      f'{stats["median_wall_ms"]} ms')
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, rows in (("slot_details.csv", details), ("summary.csv", summary)):
        with (args.output / filename).open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
