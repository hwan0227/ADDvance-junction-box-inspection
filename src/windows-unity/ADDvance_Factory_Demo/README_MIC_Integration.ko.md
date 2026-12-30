# ADDvance Unity와 MIC 실물 검사

## 포함된 것

Unity `6000.6.7f1` 원본 프로젝트, Windows x64 빌드 스크립트, COM7과 MIC를 연결하는 검사 실행기, 검사 결과 패널이 들어 있습니다.

## Unity에서 실물 검사 1회

1. Unity를 실행할 Windows PC에 ESP32를 연결합니다. 기본 설정은 `COM7`, 115200 baud이며, MIC SSH 대상은 `<DEVICE_USER>@<DEVICE_IP>`입니다. 이 PC의 CMD에서 `py -3 -m pip install pyserial`로 통신 패키지를 설치합니다. MIC에서는 기존 `~/addvance/sixslot_mic/run_camera_colorreg_test.sh`가 동작해야 합니다.
2. Unity Editor에서 `Tools → ADDvance → Open Factory Demo → Play`를 실행하거나 Windows 빌드 EXE를 엽니다. 제품을 시작점에 한 개 놓고 벨트와 분류 게이트 주변을 비웁니다.
3. 화면 **오른쪽 위 SIMULATION / SWITCH TO LIVE MIC**를 누른 뒤 **왼쪽 아래 START LIVE**를 한 번 누릅니다. Windows 콘솔에 SSH 또는 sudo 비밀번호 입력이 뜨면 기존 계정 비밀번호를 입력합니다.
4. Unity에서 `MOVING → INSPECTING → SORTING → DONE`을 확인합니다. MIC 파일의 새 검사 ID, 판정과 불량 슬롯이 표시됩니다. `DONE`은 ESP의 분류 종료 응답입니다. 실제로 떨어진 분류통도 확인합니다.

실행기는 ESP에 ASCII 문자 `S`를 한 번 보내고 `STEP → DONE`을 기다립니다. 이후 SSH로 MIC 촬영·판정을 실행하고, 해당 실행 이후에 기록된 새 검사 ID만 사용합니다. `PASS → 0`, `FAIL1 → 1`, `FAIL2 → 2`입니다. `FAIL3`는 현재 0번과 같은 게이트 각도를 사용하므로 `REVIEW`, 복합 불량과 함께 화면에 `HOLD`로 표시합니다. `ERROR`나 `HOLD` 뒤에는 제품 위치를 확인하고 다음 검사를 시작합니다.

실물 검사 중에는 같은 장비에서 다른 검사 버튼이나 ESP 시리얼 모니터를 실행하지 않습니다. COM 포트나 MIC 주소가 달라지면 Unity 또는 EXE를 시작하기 전에 Windows 환경 변수 `ADDVANCE_ESP_PORT`, `ADDVANCE_MIC_HOST`를 지정합니다.

## Windows 실행 폴더 만들기

Unity Hub에서 `6000.6.7f1`과 Windows x64 빌드 지원을 설치합니다. 같은 프로젝트가 에디터에서 열려 있다면 닫습니다. 압축을 푼 뒤 `Assets`가 들어 있는 프로젝트 폴더에서 아래를 실행합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Build-Windows.ps1
```

성공하면 `Builds\ADDvance_Windows_<시각>.zip`이 생깁니다. ZIP 안에는 EXE, Data 폴더, UnityPlayer.dll 등 빌드 전체가 들어갑니다. Unity를 사용자 지정 경로에 설치했다면 스크립트에 `-UnityEditor "C:\설치위치\Unity.exe"`를 추가합니다. 빌드 오류는 `Builds\UnityBuild_<시각>.log`에서 확인합니다.

## 현재 COM7 연결에서 할 수 있는 확인

1. MIC에서 촬영·판정만 실행하거나 기존에 생성된 결과를 확인합니다. 인수인계 기록의 촬영·판정 단독 명령은 다음과 같습니다.

   ```bash
   cd ~/addvance/sixslot_mic
   bash run_camera_colorreg_test.sh
   python3 -m json.tool camera_pair/result.json
   ```

2. Windows에서 프로젝트 폴더 또는 빌드 폴더를 열고 다음을 실행합니다.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\Integration\Fetch-MIC-Result.ps1
   ```

   기본 SSH 대상은 `<DEVICE_USER>@<DEVICE_IP>`이고 기본 원격 파일은 `/home/<DEVICE_USER>/addvance/sixslot_mic/camera_pair/result.json`입니다. 원격 경로가 다르면 스크립트에 `-RemotePath "/실제/경로/result.json"`을 추가합니다. 이 명령은 기존 결과 한 건을 복사합니다. 촬영이나 ESP 동작을 요청하지 않습니다.

3. Unity Editor에서는 `Tools → ADDvance → Open Factory Demo → Play`를 누릅니다. Windows 빌드에서는 EXE를 엽니다. 둘 다 오른쪽 위의 **MIC RESULT FILE**에서 복사한 검사 ID·판정·슬롯을 확인합니다. 점검 중인 검사와 같은 `inspection_id`인지 확인합니다. 장비 없이 표시만 확인할 때는 `Integration\Examples\result.fail.json`을 `Integration\Inbox\result.json`으로 복사합니다.

## 기존 MIC 실물 검사 버튼

제공받은 MIC Pilot 코드에서 `mic_panel.py`는 MIC의 `127.0.0.1:8765`에서 실행됩니다. Windows에서는 SSH 터널을 사용합니다.

```powershell
ssh -L 8765:127.0.0.1:8765 <DEVICE_USER>@<DEVICE_IP>
```

MIC에서 패키지 설치와 필요한 설정을 마친 뒤 `mic_panel.py`를 켜면 Windows 브라우저의 `http://127.0.0.1:8765/`에서 패널을 볼 수 있습니다. 버튼은 HTML에서 받은 토큰을 사용해 아래와 같은 요청을 전송합니다. **이 예시는 요청 형식이며 지금 COM7 구성에서 실행할 명령이 아닙니다.**

```http
POST /run HTTP/1.1
Host: 127.0.0.1:8765
Content-Type: application/x-www-form-urlencoded

job=inspect&token=<GET / 화면의 숨은 폼 토큰>
```

MIC는 이 요청으로 `run_all_once.sh`를 실행합니다. 이 스크립트는 **MIC의 `/dev/ttyUSB0`**에서 ESP를 제어하고, Step / DONE 이후 카메라를 촬영해 판정합니다. 새 `inspection_id`와 새 촬영을 확인한 뒤 ESP에 분류를 요청하고, REVIEW만 남으면 분류를 보류합니다. WISE는 별도 백그라운드 전송이며, Unity START의 통신 채널에 포함되지 않습니다. ESP의 DONE은 장비가 돌려준 응답입니다. 실제 배출 통과 WISE 수신은 같은 검사 ID로 각각 확인합니다.

ESP가 Windows COM7에 연결된 구성에서는 위의 Unity 실물 검사 모드를 사용합니다. 불량 유형 `FAIL2`는 미체결이며, 슬롯 번호는 `failed_slots`에 따로 기록됩니다.

## MIC 결과 계약

| 필드 | 의미 |
| --- | --- |
| `inspection_id` | 검사 건을 식별하는 문자열 |
| `result` | `PASS`, `FAIL`, `REVIEW` 중 하나 |
| `product_code` | `PASS`, `FAIL2`, `FAIL2+FAIL3` 등 검사 코드 |
| `failed_slots` | MIC가 기록한 불량 또는 보류 슬롯 번호 배열 |

예제 JSON에는 표시용 네 필드를 넣었습니다. 실제 파일에는 슬롯별 상세 등 다른 필드가 더 들어갈 수 있습니다. `esp_bin`은 MIC의 분류 요약값이고, 실물 배출 확인값은 아닙니다.

Windows 실행 파일 생성, 실제 Unity Play, COM7·MIC 실물 연결은 현장에서 확인해야 합니다.
