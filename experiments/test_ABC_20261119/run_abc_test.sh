#!/usr/bin/env bash
# Run on the MIC after extracting this ZIP to ~/addvance/dataset_ABC,
# and putting best.pt in ~/addvance/models/best.pt.
set -euo pipefail
BASE="${HOME}/addvance"
DATA="${BASE}/dataset_ABC"
IMAGE="ultralytics/ultralytics:latest-jetson-jetpack5"
[ -s "${BASE}/models/best.pt" ] || { echo "Missing ${BASE}/models/best.pt"; exit 1; }
for group in A B C; do
  echo "=== YOLO inference for ${group} ==="
  sudo docker run --rm --runtime=nvidia --ipc=host \
    -v "${BASE}:/workspace" \
    "$IMAGE" yolo predict \
      model=/workspace/models/best.pt \
      source="/workspace/dataset_ABC/${group}" \
      imgsz=640 batch=1 device=0 \
      project=/workspace/results name="abc_${group}" exist_ok=True \
      save=True save_txt=True save_conf=True
 done
echo "Annotated results: ${BASE}/results/abc_{A,B,C}/"
