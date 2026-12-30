#!/usr/bin/env bash
set -euo pipefail

cd "$HOME/addvance/sixslot_mic"
top=/dev/v4l/by-id/usb-CN02KX4NLG0004ABK00_USB_Camera_CN02KX4NLG0004ABK00-video-index0
esp_port=/dev/ttyUSB0

[[ -c "$top" ]] || { echo "상단 카메라 A를 찾지 못했습니다." >&2; exit 1; }
[[ -c "$esp_port" ]] || { echo "ESP 포트 $esp_port 를 찾지 못했습니다." >&2; exit 1; }

read -r -p '제품을 놓고 벨트 주변을 비운 뒤 Enter를 누르세요. ' </dev/tty

sudo docker run --rm -i --runtime nvidia --network host \
  --device="$(readlink -f "$top"):/dev/video0" \
  --device="$esp_port:/dev/ttyUSB0" \
  -v "$HOME/addvance:/workspace" -w /workspace/sixslot_mic \
  addvance-yolo:serial python3 -u - <<'PY'
import sys
from pathlib import Path
from time import monotonic, sleep

import cv2

sys.path.insert(0, "/workspace")
from esp_link import ESP

camera = cv2.VideoCapture(0, cv2.CAP_V4L2)
try:
    if not camera.isOpened():
        raise SystemExit("상단 카메라 A를 열지 못했습니다.")

    camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    ok, sample = camera.read()
    if not ok or sample is None or sample.shape[:2] != (480, 640):
        raise SystemExit("이동 전 상단 카메라에서 640x480 프레임을 확인하지 못했습니다.")

    esp = ESP(port="/dev/ttyUSB0", baud=115200)
    try:
        print("[MOVE] ESP 벨트 이동 1회 요청")
        response = esp.step()
        if response is False:
            raise SystemExit("ESP 이동 명령이 실패했습니다.")
    finally:
        esp.ser.close()
    print("[MOVE] ESP.step() 종료, 상단 촬영 시작")
    sleep(0.3)

    frame = None
    deadline = monotonic() + 3
    while monotonic() < deadline:
        ok, sample = camera.read()
        if ok and sample is not None and sample.shape[:2] == (480, 640):
            frame = sample
    if frame is None:
        raise SystemExit("이동 후 상단 카메라 프레임을 읽지 못했습니다.")

    path = Path("camera_pair/A_after_move.jpg")
    path.parent.mkdir(exist_ok=True)
    if not cv2.imwrite(str(path), frame):
        raise SystemExit("상단 사진을 저장하지 못했습니다.")
    print(f"[CAPTURE] A: 640x480 | 저장: {path}")
finally:
    camera.release()
PY
