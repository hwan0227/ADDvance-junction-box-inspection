"""Run one captured four-slot pair through the ADDvance inspection pipeline."""
import argparse
import json
from pathlib import Path

from PIL import Image

from benchmark_addvance_6slot import bounds, crop_norm, product_code, read_real_image, real_top
import score_addvance_6slot_v2 as pilot
from vlm_reference_review import ask, request_json

SLOTS = range(1, 5)
COLORS = ("RED", "ORANGE", "YELLOW", "BLUE", "PINK")


def inspect(top, side, roi, detector, fail2, colors, url):
    views = []
    for angle, image in (
        (0, top), (90, top.transpose(Image.Transpose.ROTATE_90)),
        (270, top.transpose(Image.Transpose.ROTATE_270)),
    ):
        prediction = detector.predict(image, imgsz=960, conf=.15, device=0, verbose=False)[0]
        view = real_top(prediction, angle, roi["top"])
        views.append({i: view[i] for i in SLOTS})

    rows = []
    model_id = None
    for slot, (observed, _) in pilot.vote_top(views).items():
        expected = "fuse_" + colors[slot - 1].lower()
        seat, answer = "NA", "-"
        if observed.startswith("fuse_"):
            crop = crop_norm(side, roi["side"][slot - 1])
            seat, _ = pilot.edge_seating(crop, fail2)
        edge = pilot.verdict(observed, expected, seat)
        if seat == "REVIEW":
            try:
                if model_id is None:
                    model_id = request_json(url, "/v1/models")["data"][0]["id"]
                answer, _, _ = ask(url, model_id, crop, pilot.PROMPT, pilot.VLM_CODES)
                if answer in {"PARTIAL", "SEATED"}:
                    seat = answer
            except (OSError, KeyError, IndexError, TypeError, ValueError) as error:
                answer = f"ERROR: {error}"
        final = pilot.verdict(observed, expected, seat)
        rows.append((slot, expected, observed, edge, answer, final))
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
    for slot, expected, observed, edge, answer, final in rows:
        print(f"슬롯 {slot} | 기준 {expected} | 탐지 {observed} | 엣지 {edge} | VLM {answer} | 최종 {final}")
    print("제품 최종:", product_code(row[-1] for row in rows))


if __name__ == "__main__":
    main()
