"""Count the current checkpoint's declared data and annotations by split."""
from collections import Counter
from pathlib import Path

import yaml
from PIL import Image

SUFFIXES = {".bmp", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}


def split_images(spec, root):
    if isinstance(spec, str):
        spec = [spec]
    for item in spec:
        path = (root / item).resolve()
        if path.is_dir():
            yield from (p for p in path.rglob("*") if p.suffix.lower() in SUFFIXES)
        elif path.is_file() and path.suffix == ".txt":
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                entry = line.strip()
                if entry:
                    yield (path.parent / entry).resolve() if entry.startswith("./") else Path(entry).resolve()
        elif path.is_file() and path.suffix.lower() in SUFFIXES:
            yield path
        else:
            raise FileNotFoundError(path)


def main():
    args_path = Path("runs/mix37_colors_v2/yolo26n_200e/args.yaml")
    args = yaml.safe_load(args_path.read_text(encoding="utf-8"))
    data_path = Path(args["data"]).resolve()
    data = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    root = data_path.parent
    if data.get("path"):
        declared = Path(data["path"])
        root = declared if declared.is_absolute() else (data_path.parent / declared)
        if not root.exists() and not declared.is_absolute():
            from ultralytics import settings
            root = Path(settings["datasets_dir"]) / declared
    names = data["names"]
    names = {int(k): v for k, v in names.items()} if isinstance(names, dict) else dict(enumerate(names))
    print("Data YAML:", data_path)
    print("Data root:", root)
    for split in ("train", "val"):
        images = sorted(set(split_images(data[split], root)))
        counts, yellow = Counter(), Counter()
        missing = 0
        for image in images:
            image_parts = image.parts
            if "images" not in image_parts:
                raise ValueError("Expected Ultralytics images/labels layout: {}".format(image))
            index = max(i for i, part in enumerate(image_parts) if part == "images")
            label = Path(*image_parts[:index], "labels", *image_parts[index + 1:]).with_suffix(".txt")
            if not label.is_file():
                missing += 1
                continue
            for line in label.read_text(encoding="utf-8-sig").splitlines():
                values = line.split()
                if not values:
                    continue
                cls = names[int(values[0])]
                counts[cls] += 1
                if cls == "fuse_yellow":
                    with Image.open(image) as im:
                        w, h = im.size
                    box_w, box_h = float(values[3]) * w, float(values[4]) * h
                    yellow["wide" if box_w >= box_h else "tall"] += 1
        print("{} | images={} | missing_label_files={} | labels={} | yellow_box_orientation={}".format(
            split, len(images), missing, dict(sorted(counts.items())), dict(yellow)))


if __name__ == "__main__":
    main()
