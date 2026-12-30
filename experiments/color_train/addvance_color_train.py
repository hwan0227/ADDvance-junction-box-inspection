"""Label the November 13 photos and prepare the YOLO26n color dataset."""

import argparse
import io
import math
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

CLASSES = (
    "fuse_orange", "fuse_red", "empty_slot", "terminal_blue",
    "fuse_pink", "fuse_yellow", "fuse_blue",
)
PREFIX = "KakaoTalk_20261113_153812485"
TRAIN = ("A.jpg", "B.jpg", *(f"{PREFIX}_{i:02}.jpg"
         for i in range(1, 18) if i not in {9, 11, 12, 13, 14, 15, 16}))
VAL = (f"{PREFIX}_09.jpg", f"{PREFIX}_11.jpg")


def read_images(archive):
    from PIL import Image, ImageOps

    members = {PurePosixPath(name).name: name for name in archive.namelist()}
    images = {}
    for name in (*TRAIN, *VAL):
        with Image.open(io.BytesIO(archive.read(members[name]))) as source:
            images[name] = ImageOps.exif_transpose(source).convert("RGB")
    return images


def label(data, output):
    import cv2
    import numpy as np

    with ZipFile(data) as archive:
        images = read_images(archive)
    work = output.with_suffix(".work")
    work.mkdir(parents=True, exist_ok=True)
    print("Class IDs:", ", ".join(f"{i}={name}" for i, name in enumerate(CLASSES)))
    print("For each class, draw all boxes and press Enter. Press C to go to the next class.")
    print("Label all four slots and each visible blue terminal. Label only verified colors.")
    for index, (name, image) in enumerate(images.items(), 1):
        target = work / Path(name).with_suffix(".txt")
        if target.exists():
            continue
        print(f"[{index}/{len(images)}] {name}", flush=True)
        frame = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        height, width = frame.shape[:2]
        factor = min(1150 / width, 800 / height, 1)
        preview = cv2.resize(frame, (round(width * factor), round(height * factor)))
        ph, pw = preview.shape[:2]
        rows = []
        try:
            for class_id, class_name in enumerate(CLASSES):
                window = f"{index}/{len(images)} - {class_name} | Enter box, C next class"
                while True:
                    x, y, w, h = cv2.selectROI(window, preview, False)
                    if not w or not h:
                        break
                    coords = ((x + w / 2) / pw, (y + h / 2) / ph, w / pw, h / ph)
                    rows.append(f"{class_id} " + " ".join(f"{value:.8f}" for value in coords))
                    cv2.rectangle(preview, (x, y), (x + w, y + h), (0, 230, 0), 1)
                cv2.destroyWindow(window)
        finally:
            cv2.destroyAllWindows()
        slot_count = sum(not row.startswith("3 ") for row in rows)
        if slot_count != 4:
            raise ValueError(f"{name}: expected 4 fuse/empty-slot boxes, got {slot_count}. "
                             "Rerun to redo this photo. Earlier photos were saved.")
        target.write_text("\n".join(rows) + "\n", encoding="utf-8")

    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name in images:
            filename = Path(name).with_suffix(".txt").name
            archive.write(work / filename, filename)
    print(f"Labels saved: {output}")


def check_rows(content, name):
    slot_count = 0
    classes = set()
    for row in content.splitlines():
        class_text, *fields = row.split()
        class_id = int(class_text)
        if class_id not in range(len(CLASSES)) or len(fields) != 4:
            raise ValueError(f"{name}: invalid label {row!r}")
        x, y, w, h = map(float, fields)
        if not all(math.isfinite(v) for v in (x, y, w, h)) or not (
            w > 0 and h > 0 and w / 2 - 1e-6 <= x <= 1 - w / 2 + 1e-6
            and h / 2 - 1e-6 <= y <= 1 - h / 2 + 1e-6
        ):
            raise ValueError(f"{name}: invalid coordinates {row!r}")
        slot_count += class_id != 3
        classes.add(class_id)
    if slot_count != 4:
        raise ValueError(f"{name}: expected 4 fuse/empty-slot boxes, got {slot_count}.")
    return classes


def prepare(data, labels, base, destination):
    if destination.exists():
        raise ValueError(f"Dataset already exists: {destination}. Pick a fresh --dest.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(data) as archive:
        images = read_images(archive)
    with ZipFile(labels) as archive:
        annotations = {name: archive.read(Path(name).with_suffix(".txt").name).decode("utf-8-sig")
                       for name in images}
    train_classes = set()
    for name, content in annotations.items():
        ids = check_rows(content, name)
        if name in TRAIN:
            train_classes.update(ids)
    for class_id in (4, 5, 6):
        if class_id not in train_classes:
            print(f"WARNING: no new training examples for {CLASSES[class_id]}.")

    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        stage = Path(staging) / "dataset"
        shutil.copytree(base, stage, ignore=shutil.ignore_patterns("*.cache"))
        for split, names in (("train", TRAIN), ("val", VAL)):
            image_dir = stage / "images" / split
            label_dir = stage / "labels" / split
            if not image_dir.is_dir() or not label_dir.is_dir():
                raise ValueError(f"Base dataset is missing images/{split} or labels/{split}.")
            for name in names:
                image_path = image_dir / f"nov13_{name}"
                label_path = label_dir / image_path.with_suffix(".txt").name
                if image_path.exists() or label_path.exists():
                    raise ValueError(f"Duplicate destination: {image_path.name}")
                images[name].save(image_path, quality=95)
                label_path.write_text(annotations[name], encoding="utf-8")
        config = (f"path: {destination.resolve().as_posix()}\n"
                  "train: images/train\nval: images/val\nnames:\n")
        config += "".join(f"  {i}: {name}\n" for i, name in enumerate(CLASSES))
        (stage / "data.yaml").write_text(config, encoding="utf-8")
        (stage / "labels.txt").write_text("\n".join(CLASSES) + "\n", encoding="utf-8")
        stage.rename(destination)
    print(f"Added {len(TRAIN)} train and {len(VAL)} val photos: {destination / 'data.yaml'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("label", "prepare"))
    parser.add_argument("--data", type=Path, default=Path("data.zip"))
    parser.add_argument("--labels", type=Path, default=Path("color_labels.zip"))
    parser.add_argument("--base", type=Path, default=Path("data/junction_mix37"))
    parser.add_argument("--dest", type=Path, default=Path("data/junction_mix37_colors_v2"))
    args = parser.parse_args()
    try:
        if args.action == "label":
            label(args.data, args.labels)
        else:
            prepare(args.data, args.labels, args.base, args.dest)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
