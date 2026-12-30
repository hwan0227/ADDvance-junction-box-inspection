"""Inspect photos of the ADDvance four-slot fuse holder."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage


PROJECT_DIR = Path(__file__).resolve().parent
EXPECTED_FUSES = 4


def count_fuses(path):
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
        image.thumbnail((600, 600))

    red, green, blue = np.asarray(image, dtype=np.int16).transpose(2, 0, 1)

    # Find the dark holder and exclude loose fuses outside it.
    dark = (red < 78) & (green < 78) & (blue < 100)
    dark = ndimage.binary_closing(dark, iterations=6)
    groups, _ = ndimage.label(dark)
    areas = np.bincount(groups.ravel())
    areas[0] = 0
    if areas.max() < dark.size * 0.03:
        return None

    holder = ndimage.binary_fill_holes(groups == areas.argmax())
    holder = ndimage.binary_dilation(holder, iterations=8)

    # Group the red and orange pixels into individual fuse bodies.
    fuse_colors = (red > 65) & (red - green > 37) & (red - blue > 45)
    candidates = ndimage.binary_closing(fuse_colors & holder, iterations=2)
    labels, _ = ndimage.label(candidates)
    return int(np.count_nonzero(np.bincount(labels.ravel())[1:] >= 240))


def inspect(path):
    count = count_fuses(path)
    if count is None:
        result, reason = "REVIEW", "홀더 인식 불가"
    elif count > EXPECTED_FUSES:
        result, reason = "REVIEW", "검출 개수 확인 필요"
    elif count == EXPECTED_FUSES:
        result, reason = "PASS", "해당 없음"
    else:
        result, reason = "FAIL", "퓨즈 누락"

    return {
        "inspection_id": uuid4().hex,
        "result": result,
        "defect_reason": reason,
        "fuse_count": count,
        "image": path.name,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos", nargs="*", type=Path, help="Photos to inspect")
    parser.add_argument("--output", type=Path, default=PROJECT_DIR / "inspection_results.json")
    args = parser.parse_args()

    photos = args.photos or [PROJECT_DIR / name for name in ("normal1.jpg", "missing1.jpg")]
    try:
        records = [inspect(path) for path in photos]
        args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    except OSError as error:
        parser.exit(1, f"{error}\n")

    for record in records:
        print(f"{record['image']}: {record['result']} | {record['defect_reason']} "
              f"| count={record['fuse_count']}")
    print(f"JSON: {args.output}")


if __name__ == "__main__":
    main()
