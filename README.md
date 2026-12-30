# ADDvance — Edge AI Junction Box Defect Inspection

**Edge AI 기반 소량 데이터 대응형 자동차 정션박스 외관검사 및 자동 분류 시스템**

2026 Advantech AIoT Innoworks (에듀톤) · Team ADDvance (Advantech + Advance)
Inha University — 김시원(해양과학과) · 김예린(인공지능공학과) · 송나영(전기전자공학부) · 이정환(인공지능공학과, 팀장)

자동차 정션박스 퓨즈의 **누락(FAIL1) · 미체결/돌출(FAIL2) · 오장착(색상 불일치, FAIL3)** 을
상부·측면 카메라로 검사하고, 컨베이어와 서보모터 경사면으로 PASS/FAIL 제품을 자동 분류하는 시스템입니다.
양산 초기처럼 불량 데이터가 부족한 환경을 가정해, 소량의 정상 이미지와 조립 사양만으로 검사 기준을 세우는 것이 핵심입니다.

> **참고**: 현장 장비(MIC)에만 있던 판정 코드 일부(`color_reg.py`, `inspector.py` 등)와 모델 가중치는
> 확보하지 못해 이 저장소만으로는 전체 시스템을 단독 실행할 수 없습니다. 확보 범위와 누락 항목은
> `docs/SOURCE_PACKAGE.md`에 명시했습니다.

## Demo

| 시스템 구성 | 실물 분류 + Unity 디지털 트윈 | WISE-IoTSuite 대시보드 |
|---|---|---|
| ![시스템 구성](docs/assets/system-overview.jpg) | ![분류와 디지털 트윈](docs/assets/sorting-digital-twin.jpg) | ![대시보드](docs/assets/dashboard.jpg) |

시연 영상(74초)에서는 컨베이어 이송 → 듀얼 카메라 촬영 → MIC-711D 슬롯별 판정(불확실 시 VLM 재검사)
→ ESP32 빈소팅 → Unity 디지털 트윈·IoTSuite 대시보드 기록까지 전 과정을 확인할 수 있습니다.

## My Contributions — 이정환 (팀장)

소프트웨어 전반을 담당했습니다.

- Edge AI 검사 파이프라인 설계·구현 (슬롯 정렬, 색상·높이 분석, PASS/FAIL1/FAIL2/FAIL3 판정)
- 선택적 VLM 재판정 구조 설계와 성능 평가 (검출률 77.1% → 96.4%, VLM 호출 -94.1%)
- MIC-711D · ESP32 · Windows 스테이션 연동과 자동 분류 제어 소프트웨어
- Unity 디지털 트윈과 WISE-IoTSuite 대시보드 연동

하드웨어 제작(컨베이어·분류 구조물 등)은 팀원들이 담당했습니다.

## Highlights

- **Edge 1차 판정 + 선택적 VLM 재판정**: Advantech MIC-711D(Orin NX)에서 먼저 판정하고, 불확실한 슬롯만 crop해 원격 VLM(SmolVLM2-2.2B)으로 재판정
- **미체결(FAIL2) 검출** (실제 측면 사진 44장, 정답 있는 174슬롯 중 불량 83개): 재현율 Edge 단독 77.1% (64/83, 정상 오탐 0/91) → 보류 슬롯 VLM 재판정 후 **96.4% (80/83, 오탐 1/91)**, +19.3%p
- **VLM 호출 절감** (6구 합성 이미지 3쌍 서버 벤치마크): 전체 재검사 대비 호출 17회 → 1회 (-94.1%), 서버 판정 시간 중앙값 560ms → 120ms (-78.6%, 촬영·이송·분류 제외)
- **6구 확장 파일럿** (동일 장면 합성 이미지, 학습 6·검증 3·평가 3장): 재학습 전 mAP50 0.853. 추가 학습 후 재현율 0.67 → 0.81은 최종 발표자료 수치로, 검증 로그는 저장소에 없음. 독립 평가는 아님
- **자동 분류**: ESP32가 컨베이어·서보모터를 제어해 PASS / FAIL1 / FAIL2로 분류. 촬영·판정 1.2~1.9초 (이동·분류 시간 별도)
- **모니터링**: WISE-IoTSuite 대시보드 + Unity 디지털 트윈에 검사 결과 표시

## Architecture

```
[상부/측면 USB 카메라] → [MIC-711D Edge AI 1차 판정]
                              │ 불확실한 슬롯만 crop
                              ▼
                        [원격 VLM 재판정] ──→ 최종 PASS / FAIL1 / FAIL2 / FAIL3
                              │
              ┌───────────────┼────────────────┐
              ▼               ▼                ▼
      [ESP32 분류 제어]  [WISE-IoTSuite]   [Unity 디지털 트윈]
```

## Repository layout

| 경로 | 내용 |
|---|---|
| `src/mic/` | MIC 검사 본체 — 4구 검사, 6구 학습·벤치마크·VLM 재판정 코드 |
| `src/esp32/` | ESP32 PlatformIO 프로젝트 — 촬영 이동·서보 분류 제어 |
| `src/windows-unity/` | Windows 연동 스크립트와 Unity 디지털 트윈 C# 스크립트 |
| `experiments/` | YOLO 학습·평가, VLM 재검사, IoTSuite 연동, 색상·정합 개선 실험 |
| `history/` | 이전 버전 (ESP32-CAM, 구형 Unity·MIC 판본) |
| `docs/` | 프로젝트 설명, 소스 패키지 목록과 수집 기준 |

## How to run (요약)

1. MIC: `src/mic/addvance/sixslot_mic/`의 실행 셸(`run_camera_colorreg_test.sh`)이 검사 본체를 호출합니다. 현장 파일 일부가 누락돼 있어 장비 원본이 필요합니다.
2. ESP32: `src/esp32/` PlatformIO 프로젝트를 업로드하면 촬영 이동·서보 분류를 제어합니다.
3. Windows·Unity: `src/windows-unity/`의 연동 스크립트와 Unity C# 스크립트(씬·프리팹 제외)로 결과를 표시합니다.
4. Python 의존성은 `requirements.txt` 참고.

## Notes

- 모델 가중치(`best.pt` 등)와 현장 보정 데이터, IoTSuite 인증정보는 저장소에 포함하지 않았습니다.
- 일부 MIC 현장 파일은 원본이 장비에만 남아 있어, 확보된 범위와 누락 항목을 `docs/SOURCE_PACKAGE.md`에 명시했습니다.
- 장치 IP 등 현장 정보는 `<DEVICE_IP>`로 치환했습니다.
