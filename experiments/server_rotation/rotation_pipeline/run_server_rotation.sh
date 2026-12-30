#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project="$(pwd)"
python="$project/.venv/bin/python"
test_zip="$project/ADDvance_test_ABC_20261119.zip"
weights="$project/runs/mix37_colors_v2/yolo26n_200e/weights/best.pt"
seat="$project/runs/fail2_pilot/model.json"
profiles="$project/slot_profiles/profiles.json"
for file in "$python" "$test_zip" "$weights" "$seat" "$profiles"; do
  if [[ ! -s "$file" ]]; then
    echo "Missing: $file" >&2
    exit 1
  fi
done
mkdir -p "$project/checks"
run="$(mktemp -d "$project/checks/server_rotation_XXXXXX")"
echo "Run: $run"
"$python" -m zipfile -e "$test_zip" "$run/dataset_ABC"
for angle in 0 90 270; do
  echo "상단 이미지 회전: $angle°"
  "$python" -u "$here/inspect_pairs.py" --base "$run" \
    --weights "$weights" --seat-model "$seat" --profiles "$profiles" \
    --device 0 --top-rotation "$angle" --candidate-min-confidence 0.15 \
    --output-dir "$run/rot_$angle" "$@" 2>&1 | tee "$run/rot_$angle.log"
done
"$python" "$here/compare_rotations.py" "$run"
