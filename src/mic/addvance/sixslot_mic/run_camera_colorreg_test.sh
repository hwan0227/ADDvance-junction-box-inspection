#!/bin/bash
# 빠른 검사: 상시 서버(addvance-inspector)가 켜져 있으면 그걸 쓰고, 없으면 원래 방식으로 실행.
# 원래 스크립트: run_camera_colorreg_test_orig.sh   되돌리기: python3 inspector.py --uninstall
cd "$(dirname "$0")"
python3 inspector.py "$@"
rc=$?
if [ $rc -eq 3 ]; then
  echo "[inspector] 상시 서버 꺼져 있음 -> 기존 방식(docker 새로 실행)으로 검사"
  exec bash run_camera_colorreg_test_orig.sh "$@"
fi
# wise-hook: 검사 성공 시 IoTSuite로 1건 전송 (백그라운드, 검사 속도 영향 없음)
if [ $rc -eq 0 ] && [ -f wise_send.py ]; then
  setsid nohup python3 wise_send.py >> wise_send.log 2>&1 < /dev/null &
fi
exit $rc
