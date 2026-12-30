#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project="$(dirname "$here")"
cd "$project"
python="$project/.venv/bin/python"
test_zip="$project/ADDvance_test_ABC_20261119.zip"
weights="$project/runs/mix37_colors_v2/yolo26n_200e/weights/best.pt"
if [[ ! -x "$python" || ! -s "$weights" || ! -s "$test_zip" ]]; then
  echo "프로젝트의 .venv, 기존 best.pt, A/B/C 테스트 ZIP을 확인하세요." >&2
  exit 1
fi
mode="${1:-}"
case "$mode" in
  benchmark|train) shift ;;
  *) echo "사용법: bash yolo_upgrade/run_server.sh benchmark|train [학습 옵션]" >&2; exit 2 ;;
esac
mkdir -p checks
run="$(mktemp -d "$project/checks/yolo_upgrade_XXXXXX")"
echo "Run: $run"
"$python" -m zipfile -e "$test_zip" "$run/dataset_ABC"
if [[ "$mode" == benchmark ]]; then
  "$python" -u "$here/benchmark_slots.py" --dataset "$run/dataset_ABC" \
    --baseline "$weights" --output "$run/benchmark" "$@" 2>&1 | tee "$run/benchmark.log"
else
  "$python" -u "$here/train_candidate.py" --weights "$weights" --holdout "$run/dataset_ABC" \
    --output "$run" "$@" 2>&1 | tee "$run/train.log"
  "$python" -u "$here/benchmark_slots.py" --dataset "$run/dataset_ABC" \
    --baseline "$weights" --candidates "$run/candidates.json" \
    --output "$run/benchmark" 2>&1 | tee "$run/benchmark.log"
fi
echo "Summary: $run/benchmark/summary.csv"
