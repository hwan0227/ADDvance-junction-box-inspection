"""Train with the existing labeled photos; the new MIC photos are never loaded here."""
import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageOps
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import LeaveOneGroupOut, cross_val_predict

from fuse_color import crop_slot, features


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    inputs, labels, groups = [], [], []
    with ZipFile(args.images) as images, ZipFile(args.labels) as annotations:
        by_stem = {Path(n).stem: n for n in images.namelist() if Path(n).suffix.lower() in (".jpg", ".png")}
        for member in annotations.namelist():
            if Path(member).suffix != ".txt":
                continue
            stem = Path(member).stem
            with Image.open(io.BytesIO(images.read(by_stem[stem]))) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            for line in annotations.read(member).decode("utf-8-sig").splitlines():
                if not line.strip():
                    continue
                cls, *box = line.split()
                if cls == "3":  # Side connector is not a fuse slot.
                    continue
                inputs.append(features(crop_slot(image, tuple(map(float, box)))))
                labels.append({"0": "fuse_orange", "1": "fuse_red"}.get(cls, "other"))
                groups.append(stem)
    model = LogisticRegression(C=25, class_weight="balanced", max_iter=500)
    predictions = cross_val_predict(model, inputs, labels, groups=groups, cv=LeaveOneGroupOut())
    model.fit(inputs, labels)
    classes = model.classes_.tolist()
    matrix = confusion_matrix(labels, predictions, labels=classes).tolist()
    record = {"classes": classes, "weights": model.coef_.tolist(), "bias": model.intercept_.tolist(),
              "image_count": len(set(groups)), "slot_count": len(labels), "leave_one_image_out_confusion": matrix}
    args.out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print("Classes:", classes)
    print("Photo-group CV (rows true, columns predicted):", matrix)


if __name__ == "__main__":
    main()
