"""Run the trained YOLO26n on the two new top-view images."""
import argparse
import csv
import json
from shutil import copy2
from pathlib import Path

from PIL import Image

from fuse_color import classify, crop_slot, guarded_color


HERE = Path(__file__).resolve().parent
VISUAL = {"060306.png": ("red", "orange", "red", "yellow"),
          "060316.png": ("red", "red", "orange", "yellow")}
PROFILE_A = ("red", "orange", "orange", "yellow")
CENTERS = {"060306.png": (.221, .386, .585, .738),
           "060316.png": (.169, .324, .511, .680)}


def candidates(result, name):
    rows = [[] for _ in range(4)]
    if result.boxes is not None:
        for cls, coords, confidence in zip(result.boxes.cls.cpu().tolist(), result.boxes.xywhn.cpu().tolist(),
                                          result.boxes.conf.cpu().tolist()):
            label = result.names[int(cls)]
            x, y, _, _ = coords
            if (not label.startswith("fuse_") and label != "empty_slot") or not .35 <= x <= .65:
                continue
            distances = [abs(y - center) for center in CENTERS[name]]
            slot = min(range(4), key=distances.__getitem__)
            if distances[slot] <= .07:
                rows[slot].append((label, confidence))
    return [dict(sorted(boxes, key=lambda item: item[1])) for boxes in rows]


def inspect(primary, followup, name, profile, image, color_model):
    output = []
    for i, (base, retry) in enumerate(zip(candidates(primary, name), candidates(followup, name))):
        strongest = max(base, key=base.__getitem__) if base else ""
        score = base.get(strongest)
        confirmed = [color for color, confidence in base.items() if confidence >= .50]
        if len(confirmed) == 1:
            label, source = confirmed[0], "960"
        elif not confirmed:
            shared = [color for color, confidence in retry.items()
                      if color.startswith("fuse_") and confidence >= .50 and base.get(color, 0) >= .25]
            if len(shared) == 1 and len([v for v in retry.values() if v >= .50]) == 1:
                label, source = shared[0], "640+960"
                score = retry[label]
            else:
                label, source = "", ""
        else:
            label, source = "", ""
        evidence = " | ".join(str(size) + ": " + ", ".join(
            f"{color} {score:.2f}" for color, score in sorted(items.items(), key=lambda item: -item[1])
        ) for size, items in ((960, base), (640, retry)) if items)
        raw_label, raw_score = label, score if label else None
        crop = crop_slot(image, (.49, CENTERS[name][i], .12, .068))
        color_label, color_score = classify(crop, color_model)
        label, color_source = guarded_color(raw_label, color_label, color_score, set(base) | set(retry))
        if color_source:
            source = color_source
        if label == "empty_slot":
            ruling = "FAIL1"
        elif not label:
            ruling = "REVIEW"
        else:
            ruling = "OK" if label == "fuse_" + profile[i] else "FAIL3"
        output.append({"filename": name, "slot_top_to_bottom": i + 1, "prediction": label,
                       "score": round(raw_score, 4) if raw_score is not None else "",
                       "raw_yolo": raw_label, "color_model": color_label, "color_model_score": round(color_score, 4),
                       "source": source, "candidates": evidence,
                       "visual_color": "fuse_" + VISUAL[name][i], "reference_A_color": "fuse_" + profile[i],
                       "A_top_only": ruling})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--device", default="0")
    parser.add_argument("--a-profile", default=",".join(PROFILE_A))
    args = parser.parse_args()
    profile = args.a_profile.split(",")
    if len(profile) != 4 or any(v not in ("red", "orange", "yellow", "blue", "pink") for v in profile):
        parser.error("--a-profile must contain four comma-separated fuse colors")
    from ultralytics import YOLO
    args.out.mkdir(parents=True, exist_ok=False)
    model = YOLO(args.model)
    rows = []
    color_model = json.loads((HERE / "fuse_color_model.json").read_text(encoding="utf-8"))
    for name in VISUAL:
        path = str(HERE / "top" / name)
        primary = model.predict(source=path, imgsz=960, conf=.15, device=args.device, verbose=False)[0]
        followup = model.predict(source=path, imgsz=640, conf=.15, device=args.device, verbose=False)[0]
        # Show the accepted slot result in the table. Keep the original image clear for visual comparison.
        copy2(path, args.out / name)
        with Image.open(path) as image:
            rows.extend(inspect(primary, followup, name, profile, image, color_model))
    with (args.out / "top_slots.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print("{filename} 슬롯 {slot_top_to_bottom} | 모델 {prediction} {score} | "
              "색 모델 {color_model} {color_model_score} | 사진 {visual_color} | A 상단 {A_top_only}".format(**row))
    print("출력:", args.out)


if __name__ == "__main__":
    main()
