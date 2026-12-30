"""Run a provisional 4-to-6-slot transfer pilot on ADDvance synthetic v3."""
import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from PIL import Image, ImageDraw


# Surveyed on the 396 x 223 review thumbnails of the shared synthetic scene.
X_RIGHT_TO_LEFT = (291, 255, 218, 181, 145, 108)
VIEW_W, VIEW_H = 396, 223
SPLITS = {"train": 6, "val": 3, "test": 3}
COLORS = {
    "RED": "fuse_red", "ORANGE": "fuse_orange", "YELLOW": "fuse_yellow",
    "BLUE": "fuse_blue", "PINK": "fuse_pink",
}
PILOT_TOP_SIZE = (1672, 941)


def name_for_slot(row, slot):
    presence = row[f"slot{slot}_presence"].strip().lower()
    if presence in {"missing", "empty", "absent"}:
        return "empty_slot"
    return COLORS[row[f"slot{slot}_actual_color"].strip().upper()]


def labels_for_image(row):
    labels = []
    for slot, x in enumerate(X_RIGHT_TO_LEFT, start=1):
        name = name_for_slot(row, slot)
        half_width = 10 if name == "empty_slot" else 8
        labels.append((name, x - half_width, 89, x + half_width, 134))
        labels.append(("terminal_blue", x - 7, 43, x + 7, 68))
        # The lower terminal row shifts a few pixels to the right.
        labels.append(("terminal_blue", x - 6, 154, x + 9, 180))
    return labels


def prepare(source, out, names):
    class_ids = {name: index for index, name in names.items()}
    expected_classes = {"empty_slot", "terminal_blue", "fuse_red", "fuse_orange", "fuse_yellow", "fuse_blue"}
    if not expected_classes <= class_ids.keys():
        raise ValueError(f"Checkpoint missing classes: {expected_classes - class_ids.keys()}")
    dataset = out / "dataset"
    for split in SPLITS:
        (dataset / "images" / split).mkdir(parents=True)
        (dataset / "labels" / split).mkdir(parents=True)
    preview = out / "label_preview"
    preview.mkdir()
    with ZipFile(source) as archive:
        manifests = [p for p in archive.namelist() if p.endswith("/all_samples.csv")]
        if len(manifests) != 1:
            raise ValueError("Expected exactly one all_samples.csv in synthetic v3")
        manifest = PurePosixPath(manifests[0])
        with io.TextIOWrapper(archive.open(str(manifest)), encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        if Counter(row["split"] for row in rows) != SPLITS:
            raise ValueError("Expected synthetic v3 split of 6 train, 3 val, 3 test")
        if len({row["source_group"] for row in rows}) != 1:
            raise ValueError("The fixed boxes apply only to the shared v3 source group")
        if len({row["sample_id"] for row in rows}) != len(rows):
            raise ValueError("Duplicate sample IDs")
        for row in rows:
            split = row["split"]
            source_path = manifest.parent / row["top_file"]
            image_name = source_path.name
            raw = archive.read(str(source_path))
            with Image.open(io.BytesIO(raw)) as image:
                if image.size != PILOT_TOP_SIZE:
                    raise ValueError(f"Unexpected top-image dimensions: {image_name} {image.size}")
                annotated = image.convert("RGB").resize((VIEW_W, VIEW_H))
            draw = ImageDraw.Draw(annotated)
            lines = []
            for name, x1, y1, x2, y2 in labels_for_image(row):
                box = ((x1+x2)/2/VIEW_W, (y1+y2)/2/VIEW_H,
                       (x2-x1)/VIEW_W, (y2-y1)/VIEW_H)
                lines.append(f"{class_ids[name]} " + " ".join(f"{value:.7f}" for value in box))
                draw.rectangle((x1, y1, x2, y2), outline="cyan" if name == "terminal_blue" else "lime", width=1)
            (dataset / "images" / split / image_name).write_bytes(raw)
            label_path = dataset / "labels" / split / (Path(image_name).stem + ".txt")
            label_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            annotated.save(preview / f"{split}_{image_name}")
    # JSON is valid YAML and keeps the IDs in the loaded checkpoint order.
    spec = {"path": str(dataset.resolve()), **{s: f"images/{s}" for s in SPLITS}, "names": names}
    data = dataset / "data.yaml"
    data.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return data


def metrics(model, data, args, name):
    result = model.val(data=str(data), split="test", imgsz=args.imgsz, device=args.device,
                       workers=0, batch=2, project=str(args.out / "eval"), name=name,
                       plots=True, verbose=False)
    return {key: float(value) for key, value in result.results_dict.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--device", default="0")
    parser.add_argument("--imgsz", default=960, type=int)
    parser.add_argument("--epochs", default=40, type=int)
    args = parser.parse_args()
    if not args.model.is_file():
        parser.error(f"Existing checkpoint not found: {args.model}")
    if not args.archive.is_file():
        parser.error(f"Synthetic v3 ZIP not found: {args.archive}")
    if args.out.exists():
        parser.error(f"Use a new output directory: {args.out}")

    from ultralytics import YOLO

    baseline = YOLO(str(args.model))
    names = dict(enumerate(baseline.names)) if isinstance(baseline.names, list) else baseline.names
    names = {int(key): value for key, value in names.items()}
    backbone_layers = len(baseline.model.yaml["backbone"])
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    data = prepare(args.archive, args.out, names)
    base_scores = metrics(baseline, data, args, "baseline_0")
    candidate = YOLO(str(args.model))
    candidate.train(
        data=str(data), device=args.device, imgsz=args.imgsz, epochs=args.epochs,
        freeze=backbone_layers, batch=2, workers=0, patience=10, seed=42,
        optimizer="AdamW", lr0=0.0005, hsv_h=0.0, fliplr=0.0, mosaic=0.0,
        project=str(args.out / "train"), name="finetune_6",
    )
    best = Path(candidate.trainer.best)
    if not best.is_file():
        raise RuntimeError(f"No best checkpoint produced: {best}")
    tuned_scores = metrics(YOLO(str(best)), data, args, "finetune_6")
    result = {
        "scope": "synthetic shared-scene top-view pilot",
        "independent_test": False,
        "train_images": 6,
        "validation_images": 3,
        "evaluation_images": 3,
        "frozen_backbone_layers": backbone_layers,
        "input_size": args.imgsz,
        "baseline_checkpoint": str(args.model),
        "finetuned_checkpoint": str(best),
        "baseline_0": base_scores,
        "finetune_6": tuned_scores,
    }
    payload = json.dumps(result, indent=2)
    (args.out / "summary.json").write_text(payload + "\n", encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
