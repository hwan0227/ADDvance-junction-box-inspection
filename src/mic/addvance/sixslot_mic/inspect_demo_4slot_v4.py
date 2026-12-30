"""Run one captured four-slot pair through the ADDvance inspection pipeline."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import label

from benchmark_addvance_6slot import bounds, crop_norm, product_code, read_real_image, real_top
import score_addvance_6slot_v2 as pilot
from vlm_reference_review import ask, request_json

SLOTS = range(1, 5)
COLORS = ("RED", "ORANGE", "YELLOW", "BLUE", "PINK")


def side_color(crop):
    """Identify a coherent colored fuse body inside a calibrated side ROI."""
    hsv = np.asarray(crop.resize((64, 96)).convert("HSV"))
    colored = (hsv[:, :, 1] >= 104) & (hsv[:, :, 2] >= 65)
    colored[:2] = colored[-2:] = False
    colored[:, :2] = colored[:, -2:] = False
    regions, count = label(colored)
    if not count:
        return "REVIEW"
    sizes = np.bincount(regions.ravel())
    sizes[0] = 0
    largest = int(sizes.argmax())
    if sizes[largest] < 75:
        return "REVIEW"
    hue = hsv[:, :, 0][regions == largest]
    fractions = {
        "fuse_red": ((hue <= 9) | (hue >= 237)).mean(),
        "fuse_orange": ((hue >= 15) & (hue <= 33)).mean(),
        "fuse_yellow": ((hue >= 37) & (hue <= 57)).mean(),
    }
    name = max(fractions, key=fractions.get)
    return name if fractions[name] >= .80 else "REVIEW"


def verdict(observed, expected, seat):
    if observed == "REVIEW" and seat == "PARTIAL":
        return "FAIL2+REVIEW"
    return pilot.verdict(observed, expected, seat)


def inspect(top, side, roi, detector, fail2, colors, url):
    if top is None:
        top_votes = {i: ("REVIEW", None) for i in SLOTS}
    else:
        views = []
        for angle, image in (
            (0, top), (90, top.transpose(Image.Transpose.ROTATE_90)),
            (270, top.transpose(Image.Transpose.ROTATE_270)),
        ):
            prediction = detector.predict(image, imgsz=960, conf=.15, device=0, verbose=False)[0]
            view = real_top(prediction, angle, roi["top"])
            views.append({i: view[i] for i in SLOTS})

        top_votes = pilot.vote_top(views)

    rows = []
    model_id = None
    for slot, (top_label, _) in top_votes.items():
        expected = "fuse_" + colors[slot - 1].lower()
        observed = top_label
        seat, answer, source, score = "NA", "-", "top", None
        if observed != "empty_slot":
            crop = crop_norm(side, roi["side"][slot - 1])
            seat, score = pilot.edge_seating(crop, fail2)
            if observed == "REVIEW":
                observed = side_color(crop)
                source = "side_hsv" if observed != "REVIEW" else "-"
        edge = verdict(observed, expected, seat)
        if seat == "REVIEW" and observed.startswith("fuse_"):
            try:
                if model_id is None:
                    model_id = request_json(url, "/v1/models")["data"][0]["id"]
                answer, _, _ = ask(url, model_id, crop, pilot.PROMPT, pilot.VLM_CODES)
                if answer in {"PARTIAL", "SEATED"}:
                    seat = answer
            except (OSError, KeyError, IndexError, TypeError, ValueError) as error:
                answer = f"ERROR: {error}"
        final = verdict(observed, expected, seat)
        rows.append((slot, expected, top_label, observed, source, score, seat, edge, answer, final))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--colors", nargs=4, required=True, choices=COLORS,
                        help="Expected colors in order, A top to bottom / B left to right")
    args = parser.parse_args()
    from ultralytics import YOLO

    layout = json.loads(Path("layout_4slot_demo.json").read_text())
    roi = layout["rig4"]
    for camera in ("top", "side"):
        if len(roi[camera]) != 4:
            raise ValueError(f"{camera}: four slot rectangles required")
        for box in roi[camera]:
            bounds(box)
    top = read_real_image(Path("camera_pair/A.jpg"))
    side = read_real_image(Path("camera_pair/B.jpg"))
    if list(top.size) != layout["image_size"] or list(side.size) != layout["image_size"]:
        raise ValueError("Captured image size differs from this demo layout")
    rows = inspect(top, side, roi, YOLO("../models/best.pt"),
                   json.loads(Path("../runs/fail2_pilot/model.json").read_text()),
                   args.colors, "http://127.0.0.1:9932")
    for slot, expected, top_label, observed, source, score, seat, edge, answer, final in rows:
        print(f"슬롯 {slot} | 기준 {expected} | 상단 {top_label} | 색 {observed} [{source}] "
              f"| 체결 {seat} (엣지 점수 {score}) | 엣지 {edge} | VLM {answer} | 최종 {final}")
    print("제품 최종:", product_code(row[-1] for row in rows))


if __name__ == "__main__":
    main()
