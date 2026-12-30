#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project="$(dirname "$here")"
cd "$project"
python="$project/.venv/bin/python"
test_zip="$project/ADDvance_test_ABC_20261119.zip"
weights="$project/runs/mix37_colors_v2/yolo26n_200e/weights/best.pt"
seating="$project/runs/fail2_pilot/model.json"
if [[ ! -x "$python" || ! -s "$seating" || ! -s "$test_zip" ]]; then
  echo "프로젝트 가상환경, 체결 모델, A/B/C 테스트 ZIP 경로를 확인하세요." >&2
  exit 1
fi
mkdir -p checks
run="$(mktemp -d "$project/checks/server_adaptive_XXXXXX")"
echo "Run: $run"
"$python" -m zipfile -e "$test_zip" "$run/dataset_ABC"
"$python" -u "$here/inspect_adaptive.py" --base "$run" --output "$run" \
  --weights "$weights" --seat-model "$seating" "$@" 2>&1 | tee "$run/run.log"
