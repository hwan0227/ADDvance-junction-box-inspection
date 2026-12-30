# ADDvance — Edge AI Junction Box Defect Inspection

**Edge AI 기반 소량 데이터 대응형 자동차 정션박스 외관검사 및 자동 분류 시스템**

2026 Advantech AIoT Innoworks (에듀톤) · Team ADDvance (Advantech + Advance)
Inha University — 김시원 · 김예린 · 송나영 · 이정환

자동차 정션박스 퓨즈의 **누락(FAIL1) · 미체결/돌출(FAIL2) · 오장착(색상 불일치, FAIL3)** 을
상부·측면 카메라로 검사하고, 컨베이어와 서보모터 경사면으로 PASS/FAIL 제품을 자동 분류하는 시스템입니다.
양산 초기처럼 불량 데이터가 부족한 환경을 가정해, 소량의 정상 이미지와 조립 사양만으로 검사 기준을 세우는 것이 핵심입니다.

## Highlights

- **Edge 1차 판정 + 선택적 VLM 재판정**: Advantech MIC-711D(Orin NX)에서 먼저 판정하고, 불확실한 슬롯만 crop해 원격 VLM(SmolVLM2-2.2B)으로 재판정
- **실측 성능** (실제 측면 사진 44장, 슬롯 176개): 불량 검출률 Edge 단독 77.1% (64/83) → Edge+VLM **96.4% (80/83)**
- **VLM 호출 절감**: 합성 이미지 테스트에서 호출 17회 → 1회, 서버 판정 시간 560ms → 120ms
- **사양 변경 대응**: 6구 정션박스에 재학습 없이 mAP50 0.85, 이미지 6장 추가 학습 시 재현율 0.67 → 0.81
- **자동 분류**: ESP32가 컨베이어·서보모터를 제어해 PASS / FAIL1 / FAIL2로 분류, 검사 1회 1.2~1.9초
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

## Notes

- 모델 가중치(`best.pt` 등)와 현장 보정 데이터, IoTSuite 인증정보는 저장소에 포함하지 않았습니다.
- 일부 MIC 현장 파일은 원본이 장비에만 남아 있어, 확보된 범위와 누락 항목을 `docs/SOURCE_PACKAGE.md`에 명시했습니다.
- 장치 IP 등 현장 정보는 `<DEVICE_IP>`로 치환했습니다.
