# ADDvance AIoT 정션박스 검사 시스템

인하대학교 2026 에듀톤 · i-OSS 제출 준비 자료  |  2026년 12월 30일 정리

**수집본의 한계**　실물 검사에 쓰인 MIC 파일 일부가 남아 있지 않아 이 자료만으로 현장 전체를 재현할 수 없다. 특히 `color_reg.py`는 두 줄만 남았고 `inspector.py`는 앞부분이 잘렸다. `result_out.py`와 실물 IoTSuite 전송 모듈의 원문도 확보하지 못했다. 기존 장비의 실행 폴더 위에 이 수집본을 덮어쓰지 않는다.

## 수록 기준

4구 자동차 정션박스의 퓨즈 누락·미체결·오장착을 검사하고, 결과에 따라 ESP32로 제품을 분류하는 프로젝트다. Windows는 시리얼 통신과 SSH 연결을 담당한다. MIC는 상단·측면 영상을 받아 판정한다. Unity는 시뮬레이션과 실물 검사 결과 표시를 지원한다.

| 구분 | 코드 | 설정 | 확인한 범위 |
|---|---:|---:|---|
| `01_MIC` | 7 | 1 | 12월 검사 실행 셸과 판정 본체 2개, 11월 보관 모듈 4개와 좌표 파일 |
| `02_Windows_Unity` | 28 | 8 | Unity 실물 연동 프로젝트의 C#·USS·실행 스크립트와 별도 단일 CMD 실행기 |
| `03_ESP32` | 1 | 1 | 촬영 이동 6,990 ms, 서보 90°·50°·130°·90°가 확인된 PlatformIO 프로젝트 |
| `04_Research` | 72 | 9 | YOLO 학습·평가, VLM 재검사, IoTSuite 시험, 인식 개선 실험 |
| `05_History` | 22 | 4 | 구형 MIC 직결 제어, 이전 Unity·Windows 판본, ESP32 조정 과정 |
| **합계** | **130** | **23** | **코드 17,582행. 실험별 동명 파일과 동일 내용의 사본을 경로별로 센 수치** |

`01`~`03`의 **코드 36개·설정 10개**부터 확인한다. `04`와 `05`는 별도 참고 자료다. `06_Evidence`에는 원문 일부 6건, 변경 내역 1건, 파일명이 없던 벤치마크 입력 2건을 묶었다. 이 9건은 코드 개수에서 제외했다. 원문이 끊긴 곳을 새 코드로 메우지 않았다.

## 어떤 버전인지 확인하는 법

- **MIC**　12월 현장 터미널에서 `cat`으로 출력한 `run_camera_colorreg_test.sh`, `inspect_demo_4slot_auto_v3.py`, `inspect_demo_4slot_v4.py`는 처음부터 끝까지 남아 있다. 터미널의 줄바꿈을 LF로 옮겼다. 11월 보관 파일은 12월 배포본과 바이트 단위로 동일한지 확인되지 않았다.
- **실제 실행 경로**　셸이 `inspector.py`를 호출한다. 남아 있는 서버 코드에서 `color_reg.install()`과 `result_out.install()`로 동작을 바꾼 다음, 촬영 후 `inspect_demo_4slot_auto_v3.py`를 실행한다. 따라서 v4에 적힌 기본 판정 함수만 읽어서는 실물 판정을 완전히 설명할 수 없다.
- **판정과 분류**　`FAIL1`은 누락, `FAIL2`는 미체결, `FAIL3`는 오장착, `REVIEW`는 보류다. 단일 CMD의 `NG_ALIGNMENT`는 정합 신뢰도가 낮다는 뜻이다. 실제 불량 유형은 이 코드만으로 확정할 수 없다.
- **12월 기록**　`JB-20261214-012920`은 측면 4/4 정합과 PASS를 기록했다. IoTSuite 전송 성공 로그 `JB-20261214-004621`은 다른 검사 건이다. 두 기록으로 같은 건의 자동 분류와 Unity·IoTSuite 표시까지 입증할 수는 없다.
- **원본 보존**　개별 파일과 압축 파일 안의 코드는 그대로 보존했다. 개인 PC 경로가 적힌 구형 Unity 설명서 5개와 대응 메타 파일, 원본 터미널 로그, 세션 인증 정보, 빌드 캐시, 대용량 데이터셋은 제외했다. 원본 스크립트에는 실험 당시의 사설 IP, 장치 식별자, 포트와 사용자명이 남아 있다. 공개 전 공개 범위를 확인한다.


## 자료 찾기

경로별 출처·크기·줄 수·SHA-256은 `FILES.csv`에서, 12월 현장 목록과 대조한 결과는 `MIC_INVENTORY.csv`에서 확인한다. `06_Evidence`의 텍스트 파일은 실행 파일로 바꾸지 않는다. 원래 행 번호는 `EVIDENCE.json`에 기록했다. 학번은 이 패키지에 포함하지 않았다.

## 원문이 없거나 일부만 남은 파일

기준 경로는 MIC의 `~/addvance/sixslot_mic`이다. 12월 장비의 Python 파일 26개 중 2개는 당시 전문, 6개는 11월 보관본, 1개는 현장과 크기가 다른 구버전, 5개는 일부 행만 남아 있다. 12개는 원문이 없다. ZIP 안의 `MIC_INVENTORY.csv`에 이 26개를 모두 기재했다. 아래에는 관련 셸, 설정, 모델도 함께 정리했다.

| 파일 또는 경로 | 확보 상태 | 판정 근거와 영향 |
|---|---|---|
| `inspector.py` | **앞부분 없음** | 현장 파일 목록에는 20K로 표시된다. 보관한 518행은 첫 줄이 `threading`으로 시작한다. 잘린 상태로 실행하지 않는다. |
| `color_reg.py` | **전문 없음** | 현장 28K 중 원본 51~52행의 상수 두 줄만 확인했다. 측면 정렬·색·체결 구현은 없다. |
| `result_out.py` | **원문 없음** | 결과를 저장하는 모듈이다. 호출 위치와 로그만 확인했다. |
| `side_scale.py` | **12월본 없음** | 12월 목록은 4.8K다. 11월의 1,890바이트·46행 원문은 `05_History/mic_1127`에 분리했다. 자동 검사 진입점이 이 모듈을 import한다. |
| `run_camera_colorreg_test_orig.sh` | **원문 없음** | 셸에서 상시 서버 미가동을 나타내는 반환값 3을 받으면 이 파일을 실행한다. |
| `wise_send.py`, `wise_payload.py`, `add_wise_hook.py` | **원문 없음** | 설치·전송 기록은 있다. 보관된 `addvance_wise_test.py`는 Windows용 별도 시험 도구다. |
| `camera_pair/rig_origin.json`, `camera_pair/seat_baseline.json` | **데이터 없음** | 12월 `--setup` 실행에서 저장된 현장 보정값이다. `layout_4slot_demo.json`은 11월판만 있다. |
| `../models/best.pt`, `../runs/fail2_pilot/model.json` | **실물 파일 없음** | 자동 검사 코드에 경로가 있다. 상단 정렬 성공 시 YOLO를 생성하며, 기본 진입점은 체결 JSON을 읽는다. 다른 실험의 설정으로 대체하지 않았다. |
| `../models/yolo26n_6slot.pt`, VLM 가중치·서버 배포 파일 | **없음** | 6구 전이학습과 서버 재검사 관련 실행 코드만 남아 있다. |
| `color_reg_v4_backup.py`, `color_reg_v6.py`, `color_reg_v6_1.py` | **원문 없음** | 장비에서 파일명만 확인했다. |
| `esp_once.py`, `esp_once_v2.py`, `mic_panel_esp.py`, `focus_sweep.py`, `slot_align_check.py` | **원문 없음** | 현장 제어·초점·위치 점검 도구다. |
| `inspect_demo_4slot_auto.py`, `inspect_demo_4slot_auto_v2.py`, `inspect_demo_4slot_v2.py` | **일부 행만 있음** | 이전 판본의 검색 출력만 남아 있다. 떨어진 구간은 원래 행 번호를 함께 기록했다. |
| `run_camera_hub_test.sh`, `run_camera_hub_move_test.sh` | **전문 없음** | 검색 결과 한 줄과 사용자가 공유한 변경 내역을 보존했다. |
| `run_all_once.sh`, `run_camera_auto_v3.sh`, `run_camera_quality_test.sh`, `run_camera_debug_test.sh` | **완전한 파일 없음** | 실행 기록이나 변경 명령만 남아 있다. |
| `run_camera_fixed_demo_test.sh`, `run_camera_fixed_slots_test.sh`, `run_camera_fixed_slots_v2_test.sh`, `run_camera_fuse_roi_test.sh`, `run_camera_fuse_roi_direct_test.sh`, `run_camera_tracked_roi_test.sh` | **완전한 파일 없음** | 과거 정렬·크롭 시험 스크립트다. |
| `check_mqtt.py`, `tls_test.py`, `connect_test.py`, `run_secure.py`, `send_test.py`, `send_test_backup.py` | **원문 없음** | 구형 Windows IoTSuite 연동 기록에서 언급된 파일이다. |
| `junction_mic_ready.tar.gz`의 `scripts/inspect_front_demo.py` | **원문 없음** | 초기 배포 설명에만 등장한다. |

`camera_pair/A.jpg`, `B.jpg`, `result.json`, `results_log.jsonl`은 검사 중 생성되는 파일이다. Unity의 `Integration/Examples`에는 예시 JSON이 있다. 마지막 현장 검사 결과로 사용하지 않는다.


## 파일 목록

각 경로는 압축을 푼 뒤 생기는 ADDvance 폴더 기준이다. 번호는 파일별 소스 전문 문서의 순서다. Unity 씬과 에셋, 메타 파일, 보조 자료까지 포함한 전체 목록은 ZIP의 `FILES.csv`에 있다.

### 01_MIC · MIC 검사 본체

| 번호 | 파일 | 구분 | 행 |
|---|---|---|---:|
| S001 | `01_MIC/addvance/sixslot_mic/run_camera_colorreg_test.sh` | 코드 | 15 |
| S002 | `01_MIC/addvance/sixslot_mic/inspect_demo_4slot_auto_v3.py` | 코드 | 93 |
| S003 | `01_MIC/addvance/sixslot_mic/inspect_demo_4slot_v4.py` | 코드 | 118 |
| S004 | `01_MIC/addvance/sixslot_mic/benchmark_addvance_6slot.py` | 코드 | 295 |
| S005 | `01_MIC/addvance/sixslot_mic/score_addvance_6slot_v2.py` | 코드 | 323 |
| S006 | `01_MIC/addvance/sixslot_mic/vlm_reference_review.py` | 코드 | 202 |
| S007 | `01_MIC/addvance/sixslot_mic/train_addvance_6slot.py` | 코드 | 157 |
| S008 | `01_MIC/addvance/sixslot_mic/layout_4slot_demo.json` | 설정 | 60 |

### 02_Windows_Unity · Windows 제어와 Unity

| 번호 | 파일 | 구분 | 행 |
|---|---|---|---:|
| S009 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/live_inspection_station.py` | 코드 | 540 |
| S010 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/Start-Live-Inspection.cmd` | 코드 | 5 |
| S011 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/live_inspection.py` | 코드 | 201 |
| S012 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryMicResult.cs` | 코드 | 209 |
| S013 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryDemo.cs` | 코드 | 474 |
| S014 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/Fetch-MIC-Result.ps1` | 코드 | 22 |
| S015 | `02_Windows_Unity/ADDvance_Factory_Demo/Build-Windows.ps1` | 코드 | 40 |
| S016 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Editor/FactoryDemoBuilder.cs` | 코드 | 135 |
| S017 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Editor/FactoryPortableWindowsBuild.cs` | 코드 | 36 |
| S018 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Editor/FactoryPresentationCapture.cs` | 코드 | 46 |
| S019 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Editor/FactoryPresentationValidation.cs` | 코드 | 88 |
| S020 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Editor/FactoryWindowsBuild.cs` | 코드 | 43 |
| S021 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryDemoSequence.cs` | 코드 | 360 |
| S022 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryFitVision.cs` | 코드 | 64 |
| S023 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryFlow.cs` | 코드 | 142 |
| S024 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryFlowVerification.cs` | 코드 | 41 |
| S025 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryGeometry.cs` | 코드 | 358 |
| S026 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryPlantExpansion.cs` | 코드 | 180 |
| S027 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryStandaloneValidation.cs` | 코드 | 113 |
| S028 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryVehicleFit.cs` | 코드 | 311 |
| S029 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryVehicleRoute.cs` | 코드 | 176 |
| S030 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryVisualReview.cs` | 코드 | 41 |
| S031 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Runtime/FactoryWarehouseVisuals.cs` | 코드 | 106 |
| S032 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/TutorialInfo/Editor/ReadmeEditor.cs` | 코드 | 97 |
| S033 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/TutorialInfo/Readme.cs` | 코드 | 19 |
| S034 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/TutorialInfo/StyleSheets/ReadmeEditor.uss` | 코드 | 73 |
| S035 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/TutorialInfo/StyleSheets/ReadmeEditorDark.uss` | 코드 | 3 |
| S036 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/TutorialInfo/StyleSheets/ReadmeEditorLight.uss` | 코드 | 3 |
| S037 | `02_Windows_Unity/ADDvance_Factory_Demo/Assets/ADDvanceFactory/Resources/ADDvance/ExpandedPlant.json` | 설정 | 1 |
| S038 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/Examples/result.fail.json` | 설정 | 6 |
| S039 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/Examples/result.pass.json` | 설정 | 6 |
| S040 | `02_Windows_Unity/ADDvance_Factory_Demo/Integration/Examples/result.review.json` | 설정 | 6 |
| S041 | `02_Windows_Unity/ADDvance_Factory_Demo/Packages/manifest.json` | 설정 | 46 |
| S042 | `02_Windows_Unity/ADDvance_Factory_Demo/Packages/packages-lock.json` | 설정 | 446 |
| S043 | `02_Windows_Unity/ADDvance_Factory_Demo/ProjectSettings/ProjectVersion.txt` | 설정 | 2 |
| S044 | `02_Windows_Unity/ADDvance_Factory_Demo/ProjectSettings/SceneTemplateSettings.json` | 설정 | 121 |

### 03_ESP32 · ESP32 펌웨어

| 번호 | 파일 | 구분 | 행 |
|---|---|---|---:|
| S045 | `03_ESP32/esp32_test/src/main.cpp` | 코드 | 124 |
| S046 | `03_ESP32/esp32_test/platformio.ini` | 설정 | 19 |

### 04_Research · 학습·검증과 연동 시험

| 번호 | 파일 | 구분 | 행 |
|---|---|---|---:|
| S047 | `04_Research/ABC_pair_report_patch_20261119/build_pair_report.py` | 코드 | 111 |
| S048 | `04_Research/adaptive_inspector/robust_pipeline/fail2.py` | 코드 | 234 |
| S049 | `04_Research/adaptive_inspector/robust_pipeline/inspect_adaptive.py` | 코드 | 201 |
| S050 | `04_Research/adaptive_inspector/robust_pipeline/inspect_pairs.py` | 코드 | 417 |
| S051 | `04_Research/adaptive_inspector/robust_pipeline/inspect_slots.py` | 코드 | 152 |
| S052 | `04_Research/adaptive_inspector/robust_pipeline/run_server.sh` | 코드 | 19 |
| S053 | `04_Research/addvance_fuse_inspector/inspect_fuses.py` | 코드 | 84 |
| S054 | `04_Research/addvance_slot_profiles/inspect_slots.py` | 코드 | 152 |
| S055 | `04_Research/camera44_FAIL2/camera44/fail2.py` | 코드 | 234 |
| S056 | `04_Research/camera44_FAIL2/camera44/run_fail2.py` | 코드 | 135 |
| S057 | `04_Research/color_fix/mic_four/pair_report.py` | 코드 | 116 |
| S058 | `04_Research/color_fix/mic_four/run_pairs.sh` | 코드 | 21 |
| S059 | `04_Research/color_fix/mic_four/top_test.py` | 코드 | 98 |
| S060 | `04_Research/color_train/addvance_color_train.py` | 코드 | 161 |
| S061 | `04_Research/edge_smol_wise/flow/finalize.py` | 코드 | 167 |
| S062 | `04_Research/edge_smol_wise/flow/pair_report.py` | 코드 | 124 |
| S063 | `04_Research/edge_smol_wise/flow/review_full.py` | 코드 | 136 |
| S064 | `04_Research/edge_smol_wise/flow/review_top.py` | 코드 | 111 |
| S065 | `04_Research/edge_smol_wise/flow/run_gpu.sh` | 코드 | 18 |
| S066 | `04_Research/fail2_pilot/fail2.py` | 코드 | 227 |
| S067 | `04_Research/FAIL2_server_compare/server_fail2/compare_server.py` | 코드 | 71 |
| S068 | `04_Research/FAIL2_server_compare/server_fail2/fail2.py` | 코드 | 63 |
| S069 | `04_Research/FAIL2_server_compare/server_fail2/inspect_mic.py` | 코드 | 163 |
| S070 | `04_Research/FAIL2_server_compare/server_fail2/review_vlm.py` | 코드 | 95 |
| S071 | `04_Research/FAIL2_server_compare/server_fail2/run_fail2.py` | 코드 | 144 |
| S072 | `04_Research/iot_test/addvance_wise_test.py` | 코드 | 255 |
| S073 | `04_Research/MIC_camera44/mic_camera44/fail2.py` | 코드 | 62 |
| S074 | `04_Research/MIC_camera44/mic_camera44/inspect_mic.py` | 코드 | 163 |
| S075 | `04_Research/MIC_camera44/mic_camera44/review_vlm.py` | 코드 | 95 |
| S076 | `04_Research/MIC_camera44/mic_camera44/run_fail2.py` | 코드 | 141 |
| S077 | `04_Research/MIC_four_photos/mic_four/fail2.py` | 코드 | 63 |
| S078 | `04_Research/MIC_four_photos/mic_four/inspect_mic.py` | 코드 | 163 |
| S079 | `04_Research/MIC_four_photos/mic_four/review_vlm.py` | 코드 | 95 |
| S080 | `04_Research/MIC_four_photos/mic_four/run_fail2.py` | 코드 | 144 |
| S081 | `04_Research/MIC_four_photos/mic_four/side_test.py` | 코드 | 22 |
| S082 | `04_Research/MIC_four_photos/mic_four/top_test.py` | 코드 | 71 |
| S083 | `04_Research/MIC_pair_pipeline/pair_pipeline/fail2.py` | 코드 | 234 |
| S084 | `04_Research/MIC_pair_pipeline/pair_pipeline/inspect_pairs.py` | 코드 | 385 |
| S085 | `04_Research/MIC_pair_pipeline/pair_pipeline/inspect_slots.py` | 코드 | 152 |
| S086 | `04_Research/MIC_pair_pipeline/pair_pipeline/run_mic_pairs.sh` | 코드 | 8 |
| S087 | `04_Research/MIC_pair_test_v2/mic_four/fail2.py` | 코드 | 63 |
| S088 | `04_Research/MIC_pair_test_v2/mic_four/inspect_mic.py` | 코드 | 163 |
| S089 | `04_Research/MIC_pair_test_v2/mic_four/pair_report.py` | 코드 | 111 |
| S090 | `04_Research/MIC_pair_test_v2/mic_four/review_vlm.py` | 코드 | 95 |
| S091 | `04_Research/MIC_pair_test_v2/mic_four/run_fail2.py` | 코드 | 144 |
| S092 | `04_Research/MIC_pair_test_v2/mic_four/run_pairs.sh` | 코드 | 21 |
| S093 | `04_Research/MIC_pair_test_v2/mic_four/side_test.py` | 코드 | 22 |
| S094 | `04_Research/MIC_pair_test_v2/mic_four/top_test.py` | 코드 | 71 |
| S095 | `04_Research/red_orange/mic_four/fit_fuse_color.py` | 코드 | 53 |
| S096 | `04_Research/red_orange/mic_four/fuse_color.py` | 코드 | 46 |
| S097 | `04_Research/red_orange/mic_four/pair_report.py` | 코드 | 118 |
| S098 | `04_Research/red_orange/mic_four/run_pairs.sh` | 코드 | 21 |
| S099 | `04_Research/red_orange/mic_four/top_test.py` | 코드 | 113 |
| S100 | `04_Research/roi/addvance_roi.html` | 코드 | 91 |
| S101 | `04_Research/server_rotation/rotation_pipeline/audit_training_data.py` | 코드 | 74 |
| S102 | `04_Research/server_rotation/rotation_pipeline/compare_rotations.py` | 코드 | 62 |
| S103 | `04_Research/server_rotation/rotation_pipeline/fail2.py` | 코드 | 234 |
| S104 | `04_Research/server_rotation/rotation_pipeline/inspect_pairs.py` | 코드 | 410 |
| S105 | `04_Research/server_rotation/rotation_pipeline/inspect_slots.py` | 코드 | 152 |
| S106 | `04_Research/server_rotation/rotation_pipeline/run_server_rotation.sh` | 코드 | 27 |
| S107 | `04_Research/sixslot_v1/score_addvance_6slot.py` | 코드 | 240 |
| S108 | `04_Research/test_ABC_20261119/run_abc_test.sh` | 코드 | 20 |
| S109 | `04_Research/unity_viewer/ADDvanceResultViewer.cs` | 코드 | 125 |
| S110 | `04_Research/VLM_full_review/vlm_full/review_full.py` | 코드 | 136 |
| S111 | `04_Research/VLM_selective_review/vlm_both/review_full.py` | 코드 | 136 |
| S112 | `04_Research/VLM_selective_review/vlm_both/review_top.py` | 코드 | 111 |
| S113 | `04_Research/YOLO_upgrade/yolo_upgrade/audit_training_data.py` | 코드 | 74 |
| S114 | `04_Research/YOLO_upgrade/yolo_upgrade/benchmark_slots.py` | 코드 | 135 |
| S115 | `04_Research/YOLO_upgrade/yolo_upgrade/inspect_pairs.py` | 코드 | 417 |
| S116 | `04_Research/YOLO_upgrade/yolo_upgrade/inspect_slots.py` | 코드 | 152 |
| S117 | `04_Research/YOLO_upgrade/yolo_upgrade/run_server.sh` | 코드 | 32 |
| S118 | `04_Research/YOLO_upgrade/yolo_upgrade/train_candidate.py` | 코드 | 187 |
| S119 | `04_Research/adaptive_inspector/robust_pipeline/calibration.json` | 설정 | 392 |
| S120 | `04_Research/adaptive_inspector/robust_pipeline/reference.json` | 설정 | 8 |
| S121 | `04_Research/addvance_slot_profiles/profiles.json` | 설정 | 5 |
| S122 | `04_Research/MIC_pair_pipeline/pair_pipeline/calibration.json` | 설정 | 392 |
| S123 | `04_Research/MIC_pair_pipeline/pair_pipeline/color_ratings.json` | 설정 | 1 |
| S124 | `04_Research/red_orange/mic_four/fuse_color_model.json` | 설정 | 138 |
| S125 | `04_Research/server_rotation/rotation_pipeline/calibration.json` | 설정 | 392 |
| S126 | `04_Research/server_rotation/rotation_pipeline/color_ratings.json` | 설정 | 1 |
| S127 | `04_Research/YOLO_upgrade/yolo_upgrade/calibration.json` | 설정 | 392 |

### 05_History · 이전 판본과 실험 도구

| 번호 | 파일 | 구분 | 행 |
|---|---|---|---:|
| S128 | `05_History/windows_session/live_inspection.py` | 코드 | 329 |
| S129 | `05_History/unity_mic_1211/Assets/ADDvanceFactory/Runtime/FactoryMicResult.cs` | 코드 | 85 |
| S130 | `05_History/unity_1101/Assets/ADDvanceFactory/Runtime/FactoryDemo.cs` | 코드 | 241 |
| S131 | `05_History/unity_mic_1211/Assets/ADDvanceFactory/Runtime/FactoryDemo.cs` | 코드 | 454 |
| S132 | `05_History/unity_mic_1211/Build-Windows.ps1` | 코드 | 38 |
| S133 | `05_History/esp/6180ms/esp32_test/src/main.cpp` | 코드 | 124 |
| S134 | `05_History/esp/6720ms/esp32_test/src/main.cpp` | 코드 | 124 |
| S135 | `05_History/esp/6990ms_75_105/esp32_test/src/main.cpp` | 코드 | 124 |
| S136 | `05_History/esp/original/esp32_test/src/main.cpp` | 코드 | 122 |
| S137 | `05_History/mic_1125/inspect_demo_4slot.py` | 코드 | 76 |
| S138 | `05_History/mic_1125/inspect_demo_4slot_v3.py` | 코드 | 113 |
| S139 | `05_History/mic_1127/side_scale.py` | 코드 | 46 |
| S140 | `05_History/mic_serial/esp_link.py` | 코드 | 30 |
| S141 | `05_History/mic_serial/run_move_top_check.sh` | 코드 | 66 |
| S142 | `05_History/mic_serial/run_top_position_test.sh` | 코드 | 168 |
| S143 | `05_History/unity_1101/Assets/ADDvanceFactory/Editor/FactoryDemoBuilder.cs` | 코드 | 115 |
| S144 | `05_History/unity_1101/Assets/ADDvanceFactory/Editor/FactoryPresentationCapture.cs` | 코드 | 46 |
| S145 | `05_History/unity_1101/Assets/ADDvanceFactory/Editor/FactoryPresentationValidation.cs` | 코드 | 84 |
| S146 | `05_History/unity_1101/Assets/ADDvanceFactory/Editor/FactoryWindowsBuild.cs` | 코드 | 34 |
| S147 | `05_History/unity_1101/Assets/ADDvanceFactory/Runtime/FactoryGeometry.cs` | 코드 | 323 |
| S148 | `05_History/unity_1101/Assets/ADDvanceFactory/Runtime/FactoryStandaloneValidation.cs` | 코드 | 112 |
| S149 | `05_History/unity_1101/Assets/TutorialInfo/Editor/ReadmeEditor.cs` | 코드 | 112 |
| S150 | `05_History/esp/6180ms/esp32_test/platformio.ini` | 설정 | 19 |
| S151 | `05_History/esp/6720ms/esp32_test/platformio.ini` | 설정 | 19 |
| S152 | `05_History/esp/6990ms_75_105/esp32_test/platformio.ini` | 설정 | 19 |
| S153 | `05_History/esp/original/esp32_test/platformio.ini` | 설정 | 19 |

### 06_Evidence · 부분 원문과 실행 기록

| 번호 | 파일 | 구분 | 행 |
|---|---|---|---:|
| S154 | `06_Evidence/partial/inspector.py.part.txt` | 부분 | 518 |
| S155 | `06_Evidence/partial/color_reg.py.part.txt` | 부분 | 2 |
| S156 | `06_Evidence/partial/hub_diff.txt` | 발췌 | 49 |
| S157 | `06_Evidence/partial/inspect_demo_4slot_auto.py.part.txt` | 부분 | 31 |
| S158 | `06_Evidence/partial/inspect_demo_4slot_auto_v2.py.part.txt` | 부분 | 35 |
| S159 | `06_Evidence/partial/inspect_demo_4slot_v2.py.part.txt` | 부분 | 52 |
| S160 | `06_Evidence/partial/run_camera_hub_test.sh.part.txt` | 부분 | 1 |
| S161 | `06_Evidence/stdin/stdin_4_136_169.txt` | 표준입력 | 34 |
| S162 | `06_Evidence/stdin/stdin_7_2_47.txt` | 표준입력 | 46 |


## 실행 방법

### 1. 장비 없이 소스와 Unity 화면 확인

압축을 풀고 `ADDvance` 폴더에서 시작한다. Windows CMD에서 아래 첫 줄은 이 폴더를 현재 위치로 둔 상태에서 입력한다. 원격 접속이나 실물 동작 없이 스테이션의 도움말을 확인할 수 있다.

```cmd
cd /d "02_Windows_Unity\ADDvance_Factory_Demo"
py -3 -u Integration\live_inspection_station.py --help
```

Unity Hub에서 위 폴더를 Unity **6000.6.7f1**로 연다. `Tools → ADDvance → Open Factory Demo`에서 씬을 열고 Play를 누른다. 시뮬레이션 모드에서 `MIC RESULT FILE`은 `Integration\Inbox\result.json`을 읽는다. 새로 압축을 푼 복사본에 예시를 넣을 때는 같은 CMD에서 아래 명령을 사용한다. 실제 결과 파일이 이미 있으면 보존한다.

```cmd
if not exist "Integration\Inbox" mkdir "Integration\Inbox"
if not exist "Integration\Inbox\result.json" copy "Integration\Examples\result.pass.json" "Integration\Inbox\result.json"
```

`RELOAD MIC RESULT`에서 예시 ID `JB-EXAMPLE-002`와 PASS를 확인한다. Windows 빌드는 Windows x64 빌드 지원을 설치한 뒤 에디터를 닫고 같은 위치의 CMD에서 `powershell -NoProfile -File .\Build-Windows.ps1`로 시작한다. 기존 빌드 스크립트는 Unity 전용 실행기를 복사한다. 별도 스테이션 파일은 원본 프로젝트의 Integration 폴더에서 실행한다.

### 2. 현장 MIC의 누락 원본을 먼저 확보

12월 11일 주소는 `<DEVICE_IP>`였고, 12월 14일 장비 기록에서는 `<DEVICE_IP>`였다. 아래는 후자 기준이다. 실제 주소가 다르면 먼저 변경한다. MIC 터미널에서 `hostname -I`로 확인할 수 있다. Windows CMD에서 아래 명령은 원본을 읽어 로컬 임시 압축 파일을 만든다. 벨트를 움직이거나 검사를 요청하지 않는다.

```cmd
set "ADDVANCE_MIC_HOST=<DEVICE_USER>@<DEVICE_IP>"
ssh -T %ADDVANCE_MIC_HOST% "cd ~/addvance && tar -czf - sixslot_mic/*.py sixslot_mic/*.sh sixslot_mic/layout_4slot_demo.json sixslot_mic/camera_pair/rig_origin.json sixslot_mic/camera_pair/seat_baseline.json runs/fail2_pilot/model.json" > "%USERPROFILE%\Downloads\ADDvance_MIC_private.tar.gz" && tar -tf "%USERPROFILE%\Downloads\ADDvance_MIC_private.tar.gz"
```

이 명령은 제출 전 수집을 위한 안내다. SSH나 tar가 오류를 내면 압축 파일이 불완전할 수 있다. 대상 경로에 실제로 존재하는 파일을 대조한다. 학습 가중치는 별도로 관리한다. 전송 모듈에 인증 키가 포함될 수 있어 **개인 보관용 압축 파일을 그대로 공개하지 않는다.** 장비가 없으면 기존 Windows 프로젝트의 `Integration\Inbox\mic-crop-source.json`도 확인한다. 스테이션의 C 촬영 시 당시의 `color_reg.py`와 래퍼 원문이 이 JSON에 저장될 수 있다. 촬영 시점에 따라 버전이 달라질 수 있다.

### 3. 기존 MIC 설치본에서 촬영과 검사

Ubuntu MIC에 카메라 두 대와 기존 컨테이너 환경이 있어야 한다. 실물 측면 기준은 12월 보정 기록상 **화면 오른쪽부터 1번 빨강, 2번 주황, 3번 주황, 4번 노랑**이었다. A와 B는 각각 상단과 측면의 640×480 입력이다. 저장된 코드가 사용하는 주요 패키지는 NumPy, OpenCV, Pillow, SciPy, Ultralytics다. VLM 요청 주소는 MIC 기준 `http://127.0.0.1:9932`다. 상시 검사 서버의 기본 포트는 18777이다.

아래 명령은 **현장 파일이 갖춰진 MIC 셸**에서만 쓴다. 먼저 상태를 확인하고, 서버가 꺼져 있을 때만 시작한다. 초기 설정값을 다시 쓰는 보정 명령은 자동으로 실행하지 않는다.

```bash
cd ~/addvance/sixslot_mic
python3 inspector.py --status
```

필요할 때만 `python3 inspector.py --start`를 실행한다. 기존 장비에서 검사 1회를 요청하려면 다음 두 줄을 사용한다. 성공 시 현장 셸이 `wise_send.py`를 백그라운드로 호출할 수 있다. 이 단계에서는 새 검사 ID와 실제 결과를 함께 확인한다.

```bash
bash run_camera_colorreg_test.sh
python3 -m json.tool camera_pair/result.json
```

### 4. Windows CMD 한 창에서 검사·이동·분류

ESP32는 Windows PC의 **COM7, 115200 baud**에 연결한다. Windows OpenSSH와 Python 3, pySerial이 필요하다. `ADDvance` 폴더에서 새 CMD를 열고 실제 주소와 포트를 맞춘다.

```cmd
cd /d "02_Windows_Unity\ADDvance_Factory_Demo\Integration"
set "ADDVANCE_MIC_HOST=<DEVICE_USER>@<DEVICE_IP>"
set "ADDVANCE_ESP_PORT=COM7"
py -3 -m pip install pyserial
py -3 -u live_inspection_station.py --station
```

SSH와 sudo 인증 후 `MIC SESSION READY`가 표시된다. 아래 문자는 스테이션 메뉴에 입력한다.

| 입력 | 동작 |
|---|---|
| `C` | ESP 이동 없이 MIC 촬영·판정. Windows의 `Inbox\camera-check.json`과 수신한 진단 자료를 저장한다. MIC의 전송 훅은 실행될 수 있다. |
| `F` | 실제 벨트 이동과 분류를 수행한다. 시작점에 한 제품을 놓고 주변을 비운 뒤 실행한다. `S` → `STEP` → `DONE` → MIC 검사 → 새 검사 ID 확인 → `Inbox\result.json` → 분류 → `DONE` 순이다. |
| `Q` | 세션을 종료한다. |

Unity의 실물 시작 버튼과 CMD 스테이션을 동시에 실행하지 않는다. Unity의 `START LIVE`는 `Start-Live-Inspection.cmd`를 통해 ZIP에 들어 있던 `live_inspection.py`를 실행한다. 이 판본은 분류 명령을 선택하지 못하면 `HOLD`에서 멈춘다. 별도 CMD 스테이션은 정합 불량·판정 보류를 NG로 기록해 F 단계에서 1번으로 보낸다. `FAIL3`와 복합 불량도 기본적으로 1번으로 보낸다. 1번 배출을 모두 누락 불량으로 집계하지 않는다.

### 5. ESP32 빌드와 실물 설정

`ADDvance`에서 새 CMD를 열고 빌드만 먼저 수행한다. 보드에 올라간 펌웨어는 빌드만으로 바뀌지 않는다.

```cmd
cd /d "03_ESP32\esp32_test"
py -3 -m pip install platformio
py -3 -m platformio run -e esp32dev
```

원본 `platformio.ini`의 포트는 COM11이다. 당시 PC에서 확인한 장치는 COM7이었다. 실제 보드와 핀 연결을 확인하고 펌웨어를 교체할 때만 `py -3 -m platformio run -e esp32dev -t upload --upload-port COM7`을 사용한다. 모터 핀은 GPIO 25·26, 서보 핀은 GPIO 27이다.

| 명령 | 원문 동작 |
|---|---|
| `S` | 카메라까지 6,990 ms 구동 후 300 ms 대기. 대화 기록의 전송부터 DONE까지 실측은 7.29초다. |
| `0` / `1` / `2` / `3` | PASS 90° / FAIL1 50° / FAIL2 130° / FAIL3 90°. 0과 3의 각도가 같다. |
| 분류 단계 | 서보 안정화 400 ms, 이송 5,160 ms, 이송 시작 후 7,730 ms에 HOME 지시. DONE은 펌웨어의 처리 종료 응답이다. |

ESP에 직접 보내는 `F`는 수동 정방향 구동이다. Windows 스테이션 메뉴의 `F`와 구분한다. 펌웨어는 자동 이동 루프 중 새 시리얼 명령을 처리하지 않는다.

### 6. 연구와 검증 도구

`01_MIC/addvance/sixslot_mic`의 `train_addvance_6slot.py`는 합성 데이터와 시작 가중치를 받고, `benchmark_addvance_6slot.py`는 엣지 단독·전체 VLM·선택적 VLM을 비교한다. 해당 폴더에서 `python3 train_addvance_6slot.py --help`와 `python3 benchmark_addvance_6slot.py --help`로 인수를 확인할 수 있다. `04_Research/iot_test/addvance_wise_test.py`는 Edge SDK 의존성이 설치된 별도의 시험 프로그램이다. `--dry-run`은 로컬 검증용이다. 구형 `--mic`에는 예전 주소와 실행 경로가 남아 있다.

### 검증 범위

보관 코드의 Python 74개를 컴파일 방식으로 검사하고, 셸 12개를 `bash -n`으로 검사했다. JSON 구문과 ZIP 내부 파일의 SHA-256을 대조했다. Windows 제어기의 오프라인 분기 검사는 모의 입력을 썼다. 실제 장비 구동, 모델 성능, Windows 빌드, Unity 플레이 및 ESP 펌웨어 재업로드는 이번 정리에서 재시험하지 않았다.

## 팀원 명단

김시원(해양과학과) · 김예린(인공지능공학과) · 송나영(전기전자공학부) · 이정환(인공지능공학과)
