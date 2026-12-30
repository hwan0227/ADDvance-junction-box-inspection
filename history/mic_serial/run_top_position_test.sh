#!/usr/bin/env bash
set -euo pipefail

mode=${1:-check}
case "$mode" in
  teach|check|move|measure) ;;
  *) echo "Usage: bash $0 [teach|check|move|measure]" >&2; exit 2 ;;
esac

cd "$HOME/addvance/sixslot_mic"
top=/dev/v4l/by-id/usb-CN02KX4NLG0004ABK00_USB_Camera_CN02KX4NLG0004ABK00-video-index0
[[ -c "$top" ]] || { echo "상단 카메라 A를 찾지 못했습니다." >&2; exit 1; }
devices=(--device "$(readlink -f "$top"):/dev/video0")
if [[ "$mode" == move || "$mode" == measure ]]; then
    [[ -c /dev/ttyUSB0 ]] || { echo "ESP /dev/ttyUSB0가 없습니다." >&2; exit 1; }
    devices+=(--device /dev/ttyUSB0:/dev/ttyUSB0)
    read -r -p '제품을 시작점에 놓고 벨트 주변을 비운 뒤 Enter: ' </dev/tty
fi

sudo docker run --rm -i --runtime nvidia --network host \
  "${devices[@]}" -v "$HOME/addvance:/workspace" -w /workspace/sixslot_mic \
  addvance-yolo:serial python3 -u - "$mode" <<'PY'
import json
import math
import sys
from pathlib import Path
from time import monotonic, sleep

import cv2
import numpy as np

TOLERANCE_PX = 18
FRAME_SHAPE = (480, 640)
OUTPUT = Path("camera_pair/top_position_test")


def marker_center(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (135, 95, 70), (174, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    count, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    candidates = []
    for index in range(1, count):
        width, height, area = stats[index, 2:5]
        if 45 <= area <= 3500 and 0.45 <= width / height <= 2.2:
            candidates.append(tuple(round(float(value)) for value in centers[index]))
    return candidates[0] if len(candidates) == 1 else None


def capture(camera, seconds):
    frame = None
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        ok, sample = camera.read()
        if ok and sample is not None and sample.shape[:2] == FRAME_SHAPE:
            frame = sample
    if frame is None:
        raise RuntimeError("상단 640x480 프레임을 읽지 못했습니다.")
    return frame


def save_image(name, frame):
    path = OUTPUT / name
    if not cv2.imwrite(str(path), frame):
        raise RuntimeError(f"사진 저장 실패: {path}")
    print(f"[PHOTO] {path}")


def report_position(frame, target):
    position = marker_center(frame)
    preview = frame.copy()
    cv2.circle(preview, target, TOLERANCE_PX, (0, 255, 255), 2)
    if position is None:
        print("[POSITION] 마커를 하나로 확정하지 못했습니다.")
        matched = False
    else:
        cv2.circle(preview, position, 6, (0, 255, 0), 2)
        cv2.arrowedLine(preview, position, target, (0, 180, 255), 2, tipLength=0.2)
        dx, dy = target[0] - position[0], target[1] - position[1]
        matched = math.hypot(dx, dy) <= TOLERANCE_PX
        print(f"[POSITION] {'IN_TARGET' if matched else 'OUTSIDE'} "
              f"| 남은 화면 이동 dx={dx:+d}px dy={dy:+d}px")
    save_image("A_position_overlay.jpg", preview)
    return matched


def move_once():
    sys.path.insert(0, "/workspace")
    from esp_link import ESP

    esp = ESP(port="/dev/ttyUSB0", baud=115200)
    try:
        return esp.step() is not False
    except TimeoutError as error:
        print(f"[ESP] 완료 응답 미확인: {error}")
        return False
    finally:
        esp.ser.close()


def main(mode):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    target_file = OUTPUT / "target.json"
    target = None
    if mode in ("check", "move"):
        if not target_file.is_file():
            raise RuntimeError("제품을 촬영 위치에 놓고 먼저 teach를 실행하세요.")
        target = tuple(json.loads(target_file.read_text())["center_px"])

    camera = cv2.VideoCapture(0, cv2.CAP_V4L2)
    try:
        if not camera.isOpened():
            raise RuntimeError("상단 카메라를 열지 못했습니다.")
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_SHAPE[1])
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_SHAPE[0])

        frame = capture(camera, 2)
        if mode == "teach":
            save_image("A_target.jpg", frame)
            target = marker_center(frame)
            if target is None:
                raise RuntimeError("A_target.jpg에서 분홍 마커가 하나만 보이게 해주세요.")
            temporary = target_file.with_suffix(".tmp")
            temporary.write_text(json.dumps({"center_px": target}) + "\n")
            temporary.replace(target_file)
            print(f"[TARGET] 기준 위치 저장: {target}")
            report_position(frame, target)
            return 0

        if mode == "check":
            save_image("A_position_check.jpg", frame)
            return 0 if report_position(frame, target) else 3

        save_image("A_before_move.jpg", frame)
        if mode == "move":
            print(f"[POSITION] 이동 전 마커={marker_center(frame)}")
        print("[ESP] 이동 명령 S 1회")
        acknowledged = move_once()
        sleep(0.3)
        frame = capture(camera, 2)
        save_image("A_after_move.jpg", frame)
        if mode == "measure":
            if not acknowledged:
                print("[RESULT] 완료 응답 미확인. 사진은 이동 진단용입니다.")
                return 2
            print("[RESULT] ESP 응답 확인. 제품 앞면의 실제 이동 거리를 측정하세요.")
            return 0

        matched = report_position(frame, target)
        if not acknowledged:
            print("[RESULT] 완료 응답 미확인. 사진은 이동 진단용입니다.")
            return 2
        if not matched:
            print("[RESULT] 목표 위치에 들어오지 않았습니다.")
            return 3
        print("[RESULT] ESP 완료 응답 및 상단 촬영 위치 확인")
        return 0
    finally:
        camera.release()


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1]))
    except (RuntimeError, OSError, ValueError) as error:
        sys.exit(str(error))
PY
