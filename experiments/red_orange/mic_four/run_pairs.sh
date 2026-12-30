#!/usr/bin/env bash
set -euo pipefail
package="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$package")"
cd "$root"
test -s mic_four/fail2_model.json
test -s mic_four/yolo640.pt
python_bin="${MIC_PYTHON:-python3}"
"$python_bin" -c 'import PIL, numpy, scipy'
mkdir -p results
out="$(mktemp -d results/mic_pairs_XXXXXX)"
"$python_bin" mic_four/side_test.py --model mic_four/fail2_model.json --out "$out/side"
sudo docker run --rm --pull=never --runtime=nvidia --ipc=host \
  -e YOLO_CONFIG_DIR=/tmp/addvance-yolo \
  -v "$root:/workspace" -w /workspace \
  ultralytics/ultralytics:latest-jetson-jetpack5 \
  python3 mic_four/top_test.py --model mic_four/yolo640.pt --out "$out/top" --a-profile "${A_PROFILE:-red,orange,orange,yellow}"
"$python_bin" mic_four/pair_report.py "$out"
if command -v xdg-open >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  xdg-open "$out/pair_report.html" || true
fi
