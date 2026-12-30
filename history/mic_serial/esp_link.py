import serial, time

# 판정 이름 → ESP32 번호 (OK, PASS 둘 다 0)
SORT_CODES = {"OK": 0, "PASS": 0, "FAIL1": 1, "FAIL2": 2, "FAIL3": 3}

class ESP:
    def __init__(self, port='/dev/ttyUSB0', baud=115200):
        self.ser = serial.Serial(port, baud, timeout=15)
        time.sleep(2)                    # 포트 열면 ESP32 리셋 → 부팅 대기
        self.ser.reset_input_buffer()

    def _send(self, cmd):
        self.ser.write(str(cmd).encode())
        while True:
            line = self.ser.readline().decode(errors='ignore').strip()
            if not line:
                raise TimeoutError('ESP32 응답 없음')
            print('ESP:', line)
            if line.endswith('ONE'):
                return

    def step(self):                      # 첫 박스를 카메라 위치로
        self._send('S')

    def sort(self, verdict):             # "OK"/"FAIL2" 같은 판정을 받아서 분류
        code = SORT_CODES.get(verdict.strip().upper())
        if code is None:                 # REVIEW 등 → 일단 FAIL로 (팀이랑 정하기)
            print('REVIEW: Serial output blocked')
            return False
        self._send(code)
