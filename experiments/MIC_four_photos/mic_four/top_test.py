"""Run the trained YOLO26n on the two new top-view images."""
import argparse
import csv
from pathlib import Path

from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
VISUAL = {"060306.png": ("red", "orange", "red", "yellow"),
          "060316.png": ("red", "red", "orange", "yellow")}
PROFILE_A = ("red", "orange", "orange", "yellow")
CENTERS = {"060306.png": (.221, .386, .585, .738),
           "060316.png": (.169, .324, .511, .680)}


def inspect(result, name):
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
    output = []
    for i, detections in enumerate(rows):
        vote = sorted(detections, key=lambda x: x[1], reverse=True)
        label, score = vote[0] if vote else ("", None)
        if label == "empty_slot":
            ruling = "FAIL1"
        elif not label:
            ruling = "REVIEW"
        else:
            ruling = "OK" if label == "fuse_" + PROFILE_A[i] else "FAIL3"
        output.append({"filename": name, "slot_top_to_bottom": i + 1, "prediction": label,
                       "score": round(score, 4) if score is not None else "",
                       "visual_color": "fuse_" + VISUAL[name][i], "reference_A_color": "fuse_" + PROFILE_A[i],
                       "A_top_only": ruling})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--device", default="0")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    model = YOLO(args.model)
    rows = []
    for name in VISUAL:
        result = model.predict(source=str(HERE / "top" / name), imgsz=960, conf=.50, device=args.device,
                               verbose=False)[0]
        result.save(filename=str(args.out / name))
        rows.extend(inspect(result, name))
    with (args.out / "top_slots.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print("{filename} 슬롯 {slot_top_to_bottom} | 모델 {prediction} {score} | "
              "사진 판독 {visual_color} | A 상단 {A_top_only}".format(**row))
    print("출력:", args.out)


if __name__ == "__main__":
    main()
