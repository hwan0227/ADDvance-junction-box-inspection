"""Build an isolated YOLO dataset and fine-tune from the deployed checkpoint."""
import argparse
import hashlib
import json
import math
import shutil
from collections import Counter
from pathlib import Path

import yaml
from PIL import Image, ImageOps

from audit_training_data import SUFFIXES, split_images

ROTATIONS = {
    90: (Image.Transpose.ROTATE_90, lambda x, y, w, h: (y, 1 - x, h, w)),
    270: (Image.Transpose.ROTATE_270, lambda x, y, w, h: (1 - y, x, h, w)),
}


def load_data(path, datasets_dir):
    path = path.resolve()
    data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    root = path.parent
    if data.get("path"):
        declared = Path(data["path"])
        root = (path.parent / declared).resolve()
        if not root.is_dir() and not declared.is_absolute():
            root = (datasets_dir / declared).resolve()
    names = data["names"]
    names = {int(k): v for k, v in names.items()} if isinstance(names, dict) else dict(enumerate(names))
    if sorted(names) != list(range(len(names))):
        raise ValueError(f"{path}: class IDs must start at 0 and be contiguous")
    return names, {split: sorted(set(p.resolve() for p in split_images(data[split], root)))
                   for split in ("train", "val")}


def pixel_digest(image):
    digest = hashlib.sha256()
    digest.update(f"{image.width}x{image.height}:".encode())
    digest.update(image.tobytes())
    return digest.hexdigest()


def read_labels(path, names):
    parts = path.parts
    index = max(i for i, part in enumerate(parts) if part == "images")
    label = Path(*parts[:index], "labels", *parts[index + 1:]).with_suffix(".txt")
    if not label.is_file():
        raise ValueError(f"Missing annotation or explicit empty label file: {label}")
    rows = []
    for line in label.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        cls, x, y, w, h = line.split()
        coords = tuple(map(float, (x, y, w, h)))
        if int(cls) not in names or not all(math.isfinite(v) and 0 <= v <= 1 for v in coords) or min(coords[2:]) <= 0:
            raise ValueError(f"Invalid box in {label}: {line}")
        rows.append((int(cls), coords))
    return rows


def write_labels(path, rows):
    path.write_text("".join(f"{cls} " + " ".join(f"{v:.8f}" for v in coords) + "\n"
                            for cls, coords in rows), encoding="utf-8")


def orientation_hashes(image):
    # Exact decoded duplicates, including lossless quarter-turn copies.
    return {pixel_digest(image),
            *(pixel_digest(image.transpose(op)) for op in
              (Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_270))}


def prepare(data, holdout, target, names):
    if not all(data[split] for split in ("train", "val")):
        raise ValueError("Both training and validation must contain labeled images.")
    known_holdout = set()
    for path in holdout:
        with Image.open(path) as image:
            known_holdout.update(orientation_hashes(ImageOps.exif_transpose(image).convert("RGB")))
    seen = {}
    train_orientations = set()
    audit = {}
    for split in ("train", "val"):
        images = target / "images" / split
        labels = target / "labels" / split
        images.mkdir(parents=True)
        labels.mkdir(parents=True)
        counts = Counter()
        originals = 0
        for source in data[split]:
            rows = read_labels(source, names)
            with Image.open(source) as frame:
                image = ImageOps.exif_transpose(frame).convert("RGB")
                digest = pixel_digest(image)
                if digest in known_holdout:
                    raise ValueError(f"Exact benchmark duplicate in {split}: {source}")
                if split == "val" and digest in train_orientations:
                    raise ValueError(f"Validation image duplicates training pixels or a quarter turn: {source}")
                if digest in seen:
                    other_split, other_source, other_rows = seen[digest]
                    if other_split != split or sorted(rows) != sorted(other_rows):
                        raise ValueError(f"Split overlap or conflicting labels: {source} and {other_source}")
                    print(f"Same-split exact duplicate skipped: {source}")
                    continue
                seen[digest] = (split, source, rows)
                originals += 1
                basename = f"{originals:04d}"
                shutil.copy2(source, images / (basename + source.suffix.lower()))
                write_labels(labels / (basename + ".txt"), rows)
                counts.update(names[cls] for cls, _ in rows)
                if split == "train":
                    train_orientations.update(orientation_hashes(image))
                    for angle, (transpose, transform) in ROTATIONS.items():
                        stem = f"{basename}_rot{angle}"
                        image.transpose(transpose).save(images / (stem + ".png"))
                        write_labels(labels / (stem + ".txt"), [(cls, transform(*box)) for cls, box in rows])
        audit[split] = {"originals": originals, "effective_images": len(list(images.iterdir())),
                        "original_instance_counts": dict(sorted(counts.items()))}
    config = target / "data.yaml"
    config.write_text(yaml.safe_dump({"path": str(target.resolve()), "train": "images/train",
                                         "val": "images/val", "names": names}, sort_keys=False),
                      encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    for name in names.values():
        if not audit["train"]["original_instance_counts"].get(name):
            print(f"주의: {name}의 원본 학습 라벨 0개")
    (target / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--holdout", required=True, type=Path)
    parser.add_argument("--device", default="0")
    parser.add_argument("--data", type=Path)
    parser.add_argument("--extra-data", type=Path, action="append", default=[])
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--sizes", type=int, nargs="+", default=[640, 960])
    args = parser.parse_args()

    from ultralytics import YOLO, settings

    if args.epochs < 1 or args.batch < 1 or any(s < 320 or s % 32 for s in args.sizes):
        parser.error("epochs and batch must be positive; sizes must be multiples of 32 and at least 320")
    holdout = [p for p in args.holdout.rglob("*") if p.suffix.lower() in SUFFIXES]
    if not holdout:
        parser.error("Benchmark images are required to check for overlap.")
    args.output = args.output.resolve()
    data_path = args.data or Path(yaml.safe_load(
        (args.weights.parent.parent / "args.yaml").read_text(encoding="utf-8"))["data"])
    datasets_dir = Path(settings["datasets_dir"])
    names, data = load_data(data_path, datasets_dir)
    model = YOLO(str(args.weights))
    if dict(model.names) != names:
        parser.error("Checkpoint classes and dataset IDs do not match. Check data.yaml.")
    for extra in args.extra_data:
        extra_names, extra_splits = load_data(extra, datasets_dir)
        if names != extra_names:
            parser.error(f"Class IDs differ in {extra}")
        for split, paths in extra_splits.items():
            data[split] = sorted(set(data[split]) | set(paths))
    config = prepare(data, holdout, args.output / "dataset", names)

    candidates = {}
    for size in dict.fromkeys(args.sizes):
        model = YOLO(str(args.weights))
        model.train(data=str(config), project=str(args.output / "train_runs"), name=f"n_{size}",
                    imgsz=size, epochs=args.epochs, patience=min(25, args.epochs),
                    batch=args.batch, device=args.device, seed=0, deterministic=True,
                    optimizer="AdamW", lr0=0.001,
                    hsv_h=0.0, hsv_s=0.20, hsv_v=0.25, fliplr=0.0, flipud=0.0,
                    degrees=0.0, mosaic=0.30, close_mosaic=min(10, args.epochs),
                    scale=0.30, workers=4, exist_ok=False)
        best = args.output / "train_runs" / f"n_{size}" / "weights" / "best.pt"
        if not best.is_file():
            raise FileNotFoundError(best)
        candidates[f"finetuned_{size}"] = str(best)
        (args.output / "candidates.json").write_text(json.dumps(candidates, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
