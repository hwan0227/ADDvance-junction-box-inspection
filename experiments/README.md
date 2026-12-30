# Experiments

실험 코드 모음입니다. 각 폴더는 검사 파이프라인의 한 부분을 검증한 기록입니다.

| 폴더 | 목적 |
|---|---|
| `MIC_camera44`, `camera44_FAIL2` | 실제 측면 사진 44장으로 미체결(FAIL2) 검출 평가 |
| `VLM_selective_review`, `VLM_full_review` | 보류 슬롯만 VLM 재판정 vs 전체 재판정 비교 |
| `FAIL2_server_compare`, `server_rotation` | 서버 VLM 판정 방식·회전 보정 비교 |
| `sixslot_v1`, `YOLO_upgrade` | 6구 정션박스 확장, YOLO 모델 교체 실험 |
| `fail2_pilot` | 미체결 분류기 파일럿 학습 |
| `color_fix`, `color_train`, `red_orange` | 퓨즈 색상 판정(빨강/주황 구분) 개선 |
| `MIC_pair_pipeline`, `MIC_pair_test_v2`, `MIC_four_photos` | 상부·측면 카메라 쌍 정합 실험 |
| `edge_smol_wise`, `iot_test` | Edge 판정 + SmolVLM + WISE-IoTSuite 연동 |
| `adaptive_inspector`, `addvance_fuse_inspector`, `addvance_slot_profiles` | 적응형 검사·슬롯 프로파일 초기 실험 |
| `roi`, `test_ABC_20261119`, `ABC_pair_report_patch_20261119` | ROI 설정과 A/B/C 비교 테스트 |
| `unity_viewer` | Unity 결과 뷰어 실험 |

일부 실험 파일은 동일 코드의 사본이 폴더별로 남아 있습니다. 결과 수치는 루트 README의 조건 표기를 기준으로 봐주세요.
