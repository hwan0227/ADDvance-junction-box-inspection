from side_scale import align_side
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

import inspect_demo_4slot_v4 as demo
from benchmark_addvance_6slot import product_code, read_real_image

# 기준 사진에서 확인한 파란 단자 중심. A는 상단, B는 측면.
ANCHORS = {
    "top": [(186,124), (181,204), (178,301), (168,377),
            (512,160), (508,232), (505,321), (500,396)],
    "side": [(263,250), (321,250), (392,246), (447,243)],
}


def align(image, view, boxes):
    if image.size != (640, 480):
        raise ValueError(f"{view}: 기준 해상도는 640×480입니다. 현재 {image.size}")
    hsv = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2HSV)
    mask = cv2.inRange(hsv, (90, 95, 55), (133, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    points = np.array([
        center for (_, _, w, h, area), center in zip(stats[1:], centers[1:])
        if 30 <= area <= 4000 and w >= 5 and h >= 5 and .3 <= w / h <= 4
    ]).reshape(-1, 2)

    anchors = np.asarray(ANCHORS[view])
    required = 7 if view == "top" else 4
    if len(points) < required:
        raise ValueError(f"{view}: 파란 단자를 충분히 찾지 못했습니다.")

    best = None
    for delta in (points[:, None, :] - anchors[None, :, :]).reshape(-1, 2):
        if np.any(np.abs(delta) > 120):
            continue
        dist = np.linalg.norm(anchors[:, None, :] + delta - points[None, :, :], axis=2)
        nearest = dist.argmin(axis=1)
        errors = dist[np.arange(len(anchors)), nearest]
        keep = errors <= 14
        count = len(set(nearest[keep]))
        if count < required:
            continue
        rank = (count, -float(np.median(errors[keep])), -float(np.linalg.norm(delta)))
        if best is None or rank > best[0]:
            best = (rank, np.median(points[nearest[keep]] - anchors[keep], axis=0))

    if best is None:
        raise ValueError(f"{view}: 기준 사진과 단자 배열을 맞추지 못했습니다.")

    dx, dy = best[1]
    shift = np.array([dx / 640, dy / 480] * 2)
    aligned = (np.asarray(boxes) + shift).tolist()
    if any(min(box) < 0 or max(box) > 1 for box in aligned):
        raise ValueError(f"{view}: 이동한 슬롯이 화면 밖에 있습니다.")
    print(f"{view}: 단자 {best[0][0]}/{len(anchors)}, 이동 x={dx:.0f}px y={dy:.0f}px")
    return aligned


parser = argparse.ArgumentParser()
parser.add_argument("--colors", nargs=4, required=True, choices=demo.COLORS)
args = parser.parse_args()

base = json.loads(Path("layout_4slot_demo.json").read_text())["rig4"]
top = read_real_image(Path("camera_pair/A.jpg"))
side = read_real_image(Path("camera_pair/B.jpg"))
try:
    roi = {"side": align_side(side, "side", base["side"])}
except ValueError as error:
    print(f"위치 확인 실패: {error}")
    print("제품 최종: REVIEW")
    raise SystemExit(0)

try:
    roi["top"] = align(top, "top", base["top"])
except ValueError as error:
    print(f"상단 위치 보류: {error} | 측면 검사 계속")
    top = None

rows = demo.inspect(
    top, side, roi, YOLO("../models/best.pt") if top is not None else None,
    json.loads(Path("../runs/fail2_pilot/model.json").read_text()),
    args.colors, "http://127.0.0.1:9932",
)
for slot, expected, top_label, observed, source, score, seat, edge, vlm, final in rows:
    print(f"슬롯 {slot} | 기준 {expected} | 색 {observed} [{source}] "
          f"| 체결 {seat} | VLM {vlm} | 최종 {final}")
print("제품 최종:", product_code(row[-1] for row in rows))
