# ADDvance 정션박스 출하 전 검사 시연

## Unity에서 실행

1. ZIP을 풀고 Unity Hub에서 `ADDvance_Factory_Demo` 폴더를 엽니다. Unity 버전은 `6000.6.7f1`입니다.
2. `Tools > ADDvance > Open Factory Demo`를 누른 다음 **Play → DEMO SEQUENCE**를 누릅니다. Game 뷰 하단 오른쪽에 버튼이 있습니다.
3. 왼쪽은 라인 시점, 오른쪽 위는 TOP VIEW 및 제품 경로, 오른쪽 아래는 제품 추적 또는 검사 카메라입니다. `PAUSE`, `REPLAY`, `BACK TO CONTROL`을 사용할 수 있습니다. 시연 모드에 진입하거나 나갈 때 라인이 초기화됩니다.
4. 기존 조작 화면은 `BACK TO CONTROL`로 돌아옵니다. `BODY SHOP`은 앞서 추가한 차체 조립 구역을 별도로 보여줍니다.

## 7단계 시퀀스

| 장면 | 관찰 포인트 |
| --- | --- |
| 공장 전경 | 차체 조립 구역, 자재 랙, 정션박스 검사·분류 셀의 위치 |
| 조립품 투입 | 4구·6구 혼류, 개별 제품 ID와 레시피 |
| Edge 비전 검사 | 퓨즈 누락·색상·장착 위치 검사 시뮬레이션 |
| 재검 경로 분기 | 확실한 결과는 직행. UNCERTAIN인 제품은 보조 컨베이어로 분기 |
| VLM 선별 재검 | JB-0007의 4번 슬롯에서 색상 오삽 확인 |
| OK / NG 분류 | OK는 직진. NG는 푸셔를 통해 별도 배출 |
| 이력 | JB-0002는 Edge 직행 NG, JB-0003은 VLM 재검 후 OK, JB-0007은 VLM 재검 후 NG |

단계 전환은 시뮬레이션에서 JB-0007이 검사 셀과 분기점을 통과할 때 일어납니다. 한국어 자막이 붙은 별도 MP4는 Unity 씬의 3D 모델을 렌더링한 편집본입니다. Unity 모드에는 기존 프로젝트의 영문 UI를 사용했습니다. 검사 결과와 분기는 고정 시나리오입니다.

## 참고한 실제 검사 사례

- DISSEM 자동차 정션박스 EOL 장비는 퓨즈 혼입·누락, 색상, 단자 배열을 검사하며 불량 선별과 검사 이력 관리 기능을 제공합니다. [장비 소개](https://dissem.co.kr/en/sub/sub02_01_01.php?cat_no=4&idx=46&mode=view&offset=)
- Newton Labs 사례는 품목 바코드에 맞춰 검사 조건을 자동 설정하고 퓨즈·릴레이의 사양과 조립 위치를 확인합니다. [사례](https://newtonlabs.com/auto_fuse.html)
- KEYENCE 자동차 퓨즈 조립 검사 사례는 색상과 문자로 조립 오류를 확인합니다. [사례](https://www.keyence.com/solutions/application-selecting/?case_id=934)

시연은 조립품 투입 이후의 육안 검사, 선별 재검 및 분류를 다룹니다. 실장비의 전기 검사와 MES 동작은 범위 밖입니다. 새 Unity 모드의 컴파일과 Play Mode는 이 환경에서 실행하지 못했습니다.
