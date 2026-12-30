"""Run one Windows ESP32 / MIC inspection and publish its status to Unity."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time


INBOX = Path(__file__).resolve().parent / "Inbox"
RESULT_MARKER = b"ADDVANCE_RESULT:"
SORT_COMMANDS = {"PASS": "0", "FAIL1": "1", "FAIL2": "2"}
SORT_RESPONSES = {"0": "SORT PASS", "1": "SORT FAIL-1", "2": "SORT FAIL-2"}

# A PTY keeps the existing capture script's sudo prompt available in the Windows console.
REMOTE_COMMAND = """cd "$HOME/addvance/sixslot_mic" && python3 -u - <<'ADDVANCE_PY'
import base64
import fcntl
import json
import os
from pathlib import Path
import subprocess
import time

result_file = Path("camera_pair/result.json")
with open(".unity-inspection.lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    previous_id = None
    if result_file.exists():
        previous_id = json.loads(result_file.read_text(encoding="utf-8")).get("inspection_id")
    started = time.time_ns()
    with open("/dev/tty", "r") as terminal:
        subprocess.run(["bash", "run_camera_colorreg_test.sh"], stdin=terminal, check=True)
    with result_file.open("rb") as source:
        if os.fstat(source.fileno()).st_mtime_ns < started:
            raise RuntimeError("MIC did not write a fresh result.json")
        data = source.read()
    result = json.loads(data)
    if not result.get("inspection_id") or result["inspection_id"] == previous_id:
        raise RuntimeError("MIC result does not have a new inspection_id")
print("ADDVANCE_RESULT:" + base64.b64encode(data).decode("ascii"), flush=True)
ADDVANCE_PY"""


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for attempt in range(8):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.025)


def send_command(connection, command, expected):
    connection.reset_input_buffer()
    connection.write(command.encode("ascii"))
    acknowledged = False
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        reply = connection.readline().decode("utf-8", errors="replace").strip()
        if not reply:
            continue
        print("ESP:", reply, flush=True)
        if reply == expected:
            acknowledged = True
        elif reply == "DONE":
            if not acknowledged:
                raise RuntimeError(f"ESP sent DONE before {expected}")
            return
    raise TimeoutError(f"ESP did not complete command {command}. Check product position.")


def run_mic(ssh, host):
    print("MIC inspection. Enter the SSH or sudo password in this window if prompted.", flush=True)
    with subprocess.Popen(
        [ssh, "-tt", "-o", "ConnectTimeout=5", host, REMOTE_COMMAND],
        stdout=subprocess.PIPE,
    ) as process:
        markers = []

        def forward_output():
            from codecs import getincrementaldecoder
            decoder = getincrementaldecoder("utf-8")(errors="replace")
            fragment = b""
            while True:
                chunk = process.stdout.read1(4096)
                if not chunk:
                    break
                sys.stdout.write(decoder.decode(chunk))
                sys.stdout.flush()
                *lines, fragment = (fragment + chunk).split(b"\n")
                for line in lines:
                    line = line.strip()
                    if line.startswith(RESULT_MARKER):
                        markers.append(line[len(RESULT_MARKER):])
            sys.stdout.write(decoder.decode(b"", final=True))
            sys.stdout.flush()

        relay = threading.Thread(target=forward_output, daemon=True)
        relay.start()
        try:
            exit_code = process.wait(timeout=180)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            process.kill()
            process.wait()
            raise
        relay.join(timeout=3)
        if exit_code != 0:
            raise RuntimeError(f"MIC inspection failed (SSH exit {exit_code}). See the Windows console.")
        if relay.is_alive() or len(markers) != 1:
            raise RuntimeError("MIC did not return one fresh inspection result.")
        return json.loads(base64.b64decode(markers[0], validate=True))


def sort_command(result):
    if not isinstance(result, dict) or not isinstance(result.get("inspection_id"), str):
        raise ValueError("MIC result has no inspection ID.")
    if not result["inspection_id"].strip():
        raise ValueError("MIC inspection ID is empty.")
    verdict = result.get("result")
    product_code = str(result.get("product_code", "")).strip().upper()
    if verdict == "PASS":
        if result.get("failed_slots") or product_code not in ("", "PASS", "OK"):
            return None
        return SORT_COMMANDS["PASS"]
    if verdict == "FAIL":
        return SORT_COMMANDS.get(product_code) if product_code != "PASS" else None
    if verdict == "REVIEW":
        return None
    raise ValueError("MIC result is not PASS, FAIL, or REVIEW.")


def run_cycle(connection, inspect, publish, save_result):
    publish("MOVING", "Moving to camera")
    send_command(connection, "S", "STEP")
    publish("INSPECTING", "MIC capture and inspection")
    result = inspect()
    command = sort_command(result)
    save_result(result)
    inspection_id = result["inspection_id"]
    if command is None:
        publish("HOLD", "Manual handling required", inspection_id)
        return
    publish("SORTING", "Waiting for ESP sort DONE", inspection_id, command)
    send_command(connection, command, SORT_RESPONSES[command])
    publish("DONE", "ESP sort DONE received", inspection_id, command)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{32}", args.run_id):
        parser.error("Expected a Unity-generated run ID")
    INBOX.mkdir(parents=True, exist_ok=True)
    status_path = INBOX / f"live-{args.run_id}.json"
    result_path = INBOX / "result.json"
    current = {}

    def publish(stage, message, inspection_id=None, command=None):
        current.update(stage=stage, message=message)
        if inspection_id is not None:
            current["inspection_id"] = inspection_id
        if command is not None:
            current["sort_command"] = command
        write_json(status_path, current)
        print(f"{stage}: {message}", flush=True)

    try:
        publish("CONNECTING", "Checking MIC and COM port")
        import serial
        host = os.environ.get("ADDVANCE_MIC_HOST", "<DEVICE_USER>@<DEVICE_IP>")
        port = os.environ.get("ADDVANCE_ESP_PORT", "COM7")
        ssh = shutil.which("ssh")
        if not ssh:
            raise RuntimeError("Windows OpenSSH client (ssh.exe) was not found.")
        with socket.create_connection((host.rsplit("@", 1)[-1], 22), timeout=5):
            pass
        with serial.Serial(port, 115200, timeout=0.25, write_timeout=2) as connection:
            time.sleep(2)
            run_cycle(connection, lambda: run_mic(ssh, host), publish,
                      lambda data: write_json(result_path, data))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        publish("ERROR", str(error) or "Inspection interrupted. Check product position.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
