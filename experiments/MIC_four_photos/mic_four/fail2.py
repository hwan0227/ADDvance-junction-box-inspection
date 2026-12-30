"""Existing FAIL2 inference functions, with training dependencies omitted."""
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


def predict_slots(image, roi, slot_order, model, min_confidence, partial_threshold=None):
    partial_threshold = min_confidence if partial_threshold is None else partial_threshold
    results = []
    for number, features in zip(slot_order, slot_features(image, roi)):
        if features is None:
            results.append({"slot": number, "seated": None, "partial_probability": None})
            continue
        score = np.dot((np.asarray(features) - model["mean"]) / model["scale"], model["weights"]) + model["bias"]
        probability = float(1 / (1 + np.exp(-np.clip(score, -100, 100))))
        seated = None
        if probability >= partial_threshold or probability <= 1 - min_confidence:
            seated = probability < 0.5
        results.append({"slot": number, "seated": seated, "partial_probability": round(probability, 4)})
    results.sort(key=lambda row: row["slot"])
    return results
