#include <Arduino.h>
#include <ESP32Servo.h>

// ===== 핀 =====
const int SERVO_PIN = 27;   // 슈트 서보 신호선
const int CONV_IA   = 25;   // L9110S B-1A
const int CONV_IB   = 26;   // L9110S B-2A

// ===== 슈트 각도 (실측해서 바꾸기) =====
// 판정 0 = PASS, 1~3 = FAIL 종류
const int   HOME_ANGLE   = 90;                    // 대기 각도 (가운데)
const int BIN_ANGLE[4] = {90, 75, 105, 90};    // 통 4개 방향
const char* BIN_NAME[4]  = {"PASS", "FAIL-1", "FAIL-2", "FAIL-3"};

// ===== 시간 (실측해서 바꾸기) =====
// 한 칸 = about 38cm, 6V 기준 계산값 5160ms
unsigned long T_STEP    = 5160;  // 분류 이동 시간(ms)
// 기존 환산 380mm / 5160ms로 약 75mm만큼 더 이동하는 초기 보정값.
const unsigned long T_CAMERA_STEP = 6180;  // S: 시작점에서 촬영 위치까지(ms)
unsigned long T_HOME_AT = 7730;  // 출발 후 이 시간이 지나면 슈트 복귀(ms) → 박스가 떨어진 직후로 맞추기
const unsigned long T_SETTLE = 400;   // 슈트가 다 돌 때까지 대기(ms)
const unsigned long T_COAST  = 300;   // 모터 끈 뒤 관성으로 멈출 때까지 대기(ms)

Servo chute;
unsigned long runStart = 0;           // 수동 이동 시간 측정용

// ===== 컨베이어 =====
void convForward() { digitalWrite(CONV_IA, LOW);  digitalWrite(CONV_IB, HIGH); }
void convReverse() { digitalWrite(CONV_IA, HIGH); digitalWrite(CONV_IB, LOW);  }
void convStop()    { digitalWrite(CONV_IA, LOW);  digitalWrite(CONV_IB, LOW);  }

// 지정 시간 이동 + (필요하면) 이동 중에 슈트 복귀
void runStep(unsigned long moveMs, bool returnHome) {
  unsigned long t0 = millis();
  bool convOn = true;
  bool homed  = !returnHome;          // 복귀할 필요 없으면 이미 끝난 걸로

  convForward();

  while (convOn || !homed) {
    unsigned long dt = millis() - t0;

    if (!homed && dt >= T_HOME_AT) {  // 박스가 떨어진 뒤 → 대기 각도로
      chute.write(HOME_ANGLE);
      homed = true;
      Serial.println("HOME");
    }
    if (convOn && dt >= moveMs) {     // 지정한 이동 시간이 지나면 정지
      convStop();
      convOn = false;
    }
    delay(1);
  }

  delay(T_COAST);
}

// ===== 분류 한 사이클 =====
void sortItem(int cls) {
  Serial.print("SORT ");
  Serial.println(BIN_NAME[cls]);

  chute.write(BIN_ANGLE[cls]);  // 1) 슈트를 통 방향으로
  delay(T_SETTLE);

  runStep(T_STEP, true);                // 2) 이동하면서 박스 떨어진 뒤 슈트 복귀

  Serial.println("DONE");       // 3) MIC에게 다음 촬영 OK
}

void setup() {
  Serial.begin(115200);

  pinMode(CONV_IA, OUTPUT);
  pinMode(CONV_IB, OUTPUT);
  convStop();

  chute.setPeriodHertz(50);
  chute.attach(SERVO_PIN, 500, 2400);
  chute.write(HOME_ANGLE);      // 대기 각도에서 시작

  Serial.println("READY");
  Serial.println("0~3: 분류 / S: 촬영 위치로 이동");
  Serial.println("F: 정방향 / R: 역방향 / X: 정지(+걸린 시간 출력)");
}

void loop() {
  if (!Serial.available()) return;

  char c = Serial.read();

  if (c >= '0' && c <= '3') {           // 판정 → 분류
    sortItem(c - '0');
  }
  else if (c == 'S' || c == 's') {      // 첫 박스를 촬영 위치로 이동
    Serial.println("STEP");
    runStep(T_CAMERA_STEP, false);
    Serial.println("DONE");
  }
  else if (c == 'F' || c == 'f') {      // 수동 정방향
    convForward();
    runStart = millis();
    Serial.println("정방향");
    return;
  }
  else if (c == 'R' || c == 'r') {      // 수동 역방향
    convReverse();
    runStart = millis();
    Serial.println("역방향");
    return;
  }
  else if (c == 'X' || c == 'x') {      // 정지 + 걸린 시간 출력
    convStop();
    Serial.print("정지 - 걸린 시간: ");
    Serial.print(millis() - runStart);
    Serial.println(" ms");
    return;
  }
  else {
    return;                             // 줄바꿈 등은 무시
  }

  while (Serial.available()) Serial.read();  // 동작 중에 쌓인 입력 버리기
}