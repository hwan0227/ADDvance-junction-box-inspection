#!/usr/bin/env bash
set -euo pipefail
root="${ADDVANCE_ROOT:-$HOME/addvance}"
image="ultralytics/ultralytics:latest-jetson-jetpack5"
exec sudo docker run --rm --pull=never --runtime=nvidia --ipc=host \
  -e YOLO_CONFIG_DIR=/tmp/addvance-yolo \
  -v "$root:/workspace" -w /workspace \
  "$image" python3 /workspace/pair_pipeline/inspect_pairs.py --base /workspace "$@"
