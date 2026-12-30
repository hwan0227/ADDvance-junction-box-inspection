"""Slot-crop color features and lightweight inference."""
import numpy as np

LABELS = ("fuse_red", "fuse_orange")


def crop_slot(image, box):
    x, y, w, h = box
    width, height = image.size
    edges = ((x-w/2)*width, (y-h/2)*height, (x+w/2)*width, (y+h/2)*height)
    return image.crop(tuple(round(v) for v in edges))


def features(patch):
    hsv = np.asarray(patch.convert("RGB").resize((96, 40)).convert("HSV"))
    hue, sat, light = np.moveaxis(hsv, -1, 0)
    mask = (sat >= 88) & (light >= 65)
    area = float(mask.mean())
    hue = hue[mask]
    histogram = np.histogram(hue, bins=np.arange(0, 257, 8))[0]
    return np.r_[histogram / max(1, hue.size), area]


def classify(patch, model):
    vector = features(patch)
    if vector[-1] < .18:
        return "", 0.0
    logits = np.array(model["weights"]) @ vector + np.array(model["bias"])
    weights = np.exp(logits - logits.max())
    scores = weights / weights.sum()
    index = int(np.argmax(scores))
    label = model["classes"][index]
    return label, float(scores[index])


def guarded_color(yolo_label, color_label, color_score, candidates):
    # A crop can confirm the color of a likely fuse; empty/other classes remain the detector's job.
    if color_label not in LABELS or color_score < .90:
        return yolo_label, ""
    if yolo_label in LABELS:
        if yolo_label != color_label:
            return color_label, "color_model"
        return yolo_label, ""
    if not yolo_label and candidates and set(candidates).issubset(LABELS):
        return color_label, "color_model+YOLO"
    return yolo_label, ""
