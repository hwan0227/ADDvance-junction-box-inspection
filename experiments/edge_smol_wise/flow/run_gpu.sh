#!/usr/bin/env bash
set -euo pipefail
bundle="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project="$(dirname "$bundle")"
cd "$project"
top=checks/red_orange_gpu_7d1Y1j/top
for file in "$top/top_slots.csv" runs/fail2_pilot/model.json ADDvance_MIC_pair_test_v2.zip; do
  if [[ ! -s "$file" ]]; then
    echo "Missing: $file" >&2
    exit 1
  fi
done
out="$(mktemp -d checks/smol_wise_XXXXXX)"
unzip -oq ADDvance_MIC_pair_test_v2.zip -d "$out/photos"
cp -a "$top" "$out/top"
.venv/bin/python "$out/photos/mic_four/side_test.py" \
  --model runs/fail2_pilot/model.json --out "$out/side"
.venv/bin/python "$bundle/finalize.py" "$out" --photos "$out/photos/mic_four" "$@"
