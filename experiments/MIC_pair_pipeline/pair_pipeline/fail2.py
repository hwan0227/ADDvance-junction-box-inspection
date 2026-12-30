"""Four-slot side-view fuse seating pilot."""
import argparse
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import find_objects, label


def read_image(source):
    with Image.open(source) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def slot_features(image, roi):
    left, top, right, bottom = roi
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("ROI must satisfy 0 <= left < right <= 1 and 0 <= top < bottom <= 1.")
    pitch = (right - left) / 4
    for slot in range(4):
        start = left + slot * pitch
        x1, y1, x2, y2 = (
            round(start * image.width), round(top * image.height),
            round((start + pitch) * image.width), round(bottom * image.height),
        )
        if min(x2 - x1, y2 - y1) < 12:
            raise ValueError("Each slot ROI must be at least 12 pixels in both dimensions.")
        crop = image.crop((x1, y1, x2, y2)).resize((64, 96))
        hsv = np.asarray(crop.convert("HSV"))
        color = (hsv[:, :, 1] >= 104) & (hsv[:, :, 2] >= 65)
        color[:2] = False
        color[-2:] = False
        color[:, :2] = False
        color[:, -2:] = False
        components, count = label(color)
        if count == 0:
            yield None
            continue
        sizes = np.bincount(components.ravel())
        sizes[0] = 0
        largest = int(sizes.argmax())
        if sizes[largest] < 30:
            yield None
            continue
        ys, xs = find_objects(components)[largest - 1]
        ratio = (y2 - y1) / (x2 - x1)
        height = (ys.stop - ys.start) / 96 * ratio
        width = (xs.stop - xs.start) / 64
        yield (height, height / width)


def roi_from_row(row):
    return tuple(float(row[key]) for key in ("left", "top", "right", "bottom"))


def load_data(path, annotations):
    with annotations.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    with ZipFile(path) as archive:
        members = {}
        for member in archive.namelist():
            if Path(member).suffix.lower() in {".jpg", ".jpeg", ".png"}:
                name = Path(member).name
                if name in members:
                    raise ValueError(f"Duplicate image filename in archive: {name}")
                members[name] = member
        samples = []
        for row in rows:
            name = row["filename"]
            if name not in members:
                raise ValueError(f"Image missing from archive: {name}")
            image = read_image(io.BytesIO(archive.read(members[name])))
            partial = {int(value) for value in row["partial_left_to_right"].split("/") if value}
            if not partial <= {1, 2, 3, 4}:
                raise ValueError(f"Invalid partial-slot index: {name}")
            for index, features in enumerate(slot_features(image, roi_from_row(row)), 1):
                samples.append((name, row["series"], index, features, int(index in partial)))
    return samples


def fit(samples):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    features = [sample[3] for sample in samples]
    truth = [sample[4] for sample in samples]
    return make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced")).fit(features, truth)


def height_cutoff(samples):
    heights = sorted({sample[3][0] for sample in samples})
    candidates = [0.0, *[(a + b) / 2 for a, b in zip(heights, heights[1:])], heights[-1] + 1]
    normal = [sample[3][0] for sample in samples if sample[4] == 0]
    partial = [sample[3][0] for sample in samples if sample[4] == 1]
    return max(candidates, key=lambda v: (
        sum(h < v for h in normal) / len(normal) + sum(h >= v for h in partial) / len(partial)
    ))


def train(args):
    from sklearn.metrics import confusion_matrix

    samples = load_data(args.archive, args.annotations)
    usable = [sample for sample in samples if sample[3] is not None]
    groups = sorted({sample[1] for sample in samples})
    if len(groups) < 2:
        raise ValueError("At least two series are required for held-out evaluation.")
    print(f"Slots: {len(samples)} total, {len(usable)} with visible fuse color")
    out = []
    for group in groups:
        training = [sample for sample in usable if sample[1] != group]
        test = [sample for sample in usable if sample[1] == group]
        if {sample[4] for sample in training} != {0, 1} or not test:
            raise ValueError(f"Series {group}: training requires both classes and holdout must be nonempty.")
        model = fit(training)
        cutoff = height_cutoff(training)
        probabilities = model.predict_proba([sample[3] for sample in test])[:, 1]
        baseline = [int(sample[3][0] >= cutoff) for sample in test]
        truth = [sample[4] for sample in test]
        predictions = (probabilities >= 0.5).astype(int)
        for method, pred in (("height rule", baseline), ("logistic", predictions)):
            tn, fp, fn, tp = confusion_matrix(truth, pred, labels=[0, 1]).ravel()
            cutoff_text = f" cutoff={cutoff:.3f}" if method == "height rule" else ""
            print(f"Holdout {group} | {method}: correct={tn + tp}/{len(truth)} "
                  f"TN={tn} FP={fp} FN={fn} TP={tp}{cutoff_text}")
        for (name, _, index, features, actual), score, rule in zip(test, probabilities, baseline):
            out.append([name, group, index, actual, features[0], score, int(score >= 0.5), rule])
    for name, group, index, features, actual in samples:
        if features is None:
            out.append([name, group, index, actual, "", "", "", ""])
    model = fit(usable)
    scaler, classifier = model.steps[0][1], model.steps[1][1]
    args.out.mkdir(parents=True, exist_ok=True)
    save_json(args.out / "model.json", {
        "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
        "weights": classifier.coef_[0].tolist(), "bias": float(classifier.intercept_[0]),
        "height_cutoff": height_cutoff(usable),
    })
    with (args.out / "heldout_predictions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["filename", "series", "visual_slot", "actual_partial",
                         "height_over_pitch", "partial_probability", "predicted_partial", "height_rule"])
        writer.writerows(sorted(out))
    print(f"Saved: {args.out / 'model.json'} and {args.out / 'heldout_predictions.csv'}")


def save_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def predict_slots(image, roi, slot_order, model, min_confidence):
    results = []
    for number, features in zip(slot_order, slot_features(image, roi)):
        if features is None:
            results.append({"slot": number, "seated": None, "partial_probability": None})
            continue
        score = np.dot((np.asarray(features) - model["mean"]) / model["scale"], model["weights"]) + model["bias"]
        probability = float(1 / (1 + np.exp(-np.clip(score, -100, 100))))
        seated = None
        if probability >= min_confidence or probability <= 1 - min_confidence:
            seated = probability < 0.5
        results.append({"slot": number, "seated": seated, "partial_probability": round(probability, 4)})
    results.sort(key=lambda row: row["slot"])
    return results


def predict(args):
    if set(args.slot_order) != {1, 2, 3, 4} or not 0.5 < args.min_confidence < 1:
        raise ValueError("Specify each physical slot once and set confidence between 0.5 and 1.")
    if args.roi is None:
        with args.annotations.open(newline="", encoding="utf-8-sig") as file:
            match = next((row for row in csv.DictReader(file) if row["filename"] == args.image.name), None)
        if match is None:
            raise ValueError("New image: supply --roi LEFT TOP RIGHT BOTTOM as normalized coordinates.")
        roi = roi_from_row(match)
    else:
        roi = args.roi
    model = json.loads(args.model.read_text(encoding="utf-8"))
    results = predict_slots(read_image(args.image), roi, args.slot_order, model, args.min_confidence)
    if args.observed:
        if len({args.observed.resolve(), args.out.resolve(), args.merged.resolve()}) != 3:
            raise ValueError("Choose distinct paths for --observed, --out, and --merged.")
        observed = json.loads(args.observed.read_text(encoding="utf-8"))
        entries = observed if isinstance(observed, list) else next(
            (observed[key] for key in ("slots", "observations") if isinstance(observed.get(key), list)), None
        )
        if entries is None:
            raise ValueError("Observations must be a list or contain a slots/observations list.")
        by_slot = {row["slot"]: row["seated"] for row in results}
        for entry in entries:
            if entry.get("state") == "present" and entry.get("slot") in by_slot:
                entry["seated"] = by_slot[entry["slot"]]
        save_json(args.merged, observed)
        print(f"Merged observations: {args.merged}")
    save_json(args.out, results)
    print(f"Partial slots: {[row['slot'] for row in results if row['seated'] is False]}")
    print(f"Review slots: {[row['slot'] for row in results if row['seated'] is None]}")
    print(f"Saved: {args.out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    annotations = Path(__file__).with_name("annotations.csv")
    training = sub.add_parser("train")
    training.add_argument("archive", type=Path)
    training.add_argument("--annotations", type=Path, default=annotations)
    training.add_argument("--out", type=Path, default=Path("runs/fail2_pilot"))
    training.set_defaults(run=train)
    inference = sub.add_parser("predict")
    inference.add_argument("image", type=Path)
    inference.add_argument("--model", type=Path, default=Path("runs/fail2_pilot/model.json"))
    inference.add_argument("--annotations", type=Path, default=annotations)
    inference.add_argument("--roi", type=float, nargs=4)
    inference.add_argument("--slot-order", type=int, nargs=4, required=True)
    inference.add_argument("--min-confidence", type=float, default=0.8)
    inference.add_argument("--observed", type=Path)
    inference.add_argument("--merged", type=Path, default=Path("observed_with_seating.json"))
    inference.add_argument("--out", type=Path, default=Path("seating.json"))
    inference.set_defaults(run=predict)
    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
