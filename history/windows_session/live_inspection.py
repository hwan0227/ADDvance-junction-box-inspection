"""Run one Windows ESP32 / MIC inspection and publish its status to Unity."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
import uuid
import zlib


INBOX = Path(__file__).resolve().parent / "Inbox"
SESSION_FILE = INBOX / "mic-session.json"
DEFAULT_HOST = "<DEVICE_USER>@<DEVICE_IP>"
REMOTE_PORT = 18765
HTTP = build_opener(ProxyHandler({}))
SORT_COMMANDS = {"PASS": "0", "FAIL1": "1", "FAIL2": "2"}
SORT_RESPONSES = {"0": "SORT PASS", "1": "SORT FAIL-1", "2": "SORT FAIL-2"}

# A single authenticated PTY is used for the sudo timestamp and all captures.
MIC_WORKER = r"""
import base64
import fcntl
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time


def refresh_sudo():
    status = subprocess.run(["sudo", "-n", "-v"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, timeout=5)
    if status.returncode:
        raise RuntimeError("MIC sudo session expired. Restart the MIC session.")


def capture():
    result_file = Path("camera_pair/result.json")
    with open(".unity-inspection.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous_id = None
        if result_file.exists():
            previous_id = json.loads(result_file.read_text(encoding="utf-8")).get("inspection_id")
        started = time.time_ns()
        # Convert the existing script's sudo calls to non-interactive calls.
        command = 'sudo() { command sudo -n "$@"; }; export -f sudo; exec bash run_camera_colorreg_test.sh'
        completed = subprocess.run(["bash", "-c", command], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=150)
        log = completed.stdout.decode("utf-8", errors="replace")
        if completed.returncode:
            raise RuntimeError("MIC capture failed:\n" + "\n".join(log.splitlines()[-18:]))
        with result_file.open("rb") as source:
            if os.fstat(source.fileno()).st_mtime_ns < started:
                raise RuntimeError("MIC did not write a fresh result.json")
            result = json.load(source)
        if not result.get("inspection_id") or result["inspection_id"] == previous_id:
            raise RuntimeError("MIC result does not have a new inspection_id")
        side_jpeg = None
        image_path = Path("camera_pair/B.jpg")
        if image_path.is_file():
            with image_path.open("rb") as image:
                stat = os.fstat(image.fileno())
                if stat.st_mtime_ns >= started and 0 < stat.st_size <= 3_000_000:
                    side_jpeg = base64.b64encode(image.read()).decode("ascii")
        return {"result": result, "log": log, "side_jpeg": side_jpeg}


class Inspector(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        response = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        try:
            self.wfile.write(response)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def handle_request(self, expected_path, action):
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        if not secrets.compare_digest(supplied, ("Bearer " + token).encode("ascii")):
            self.send_json(403, {"error": "MIC session authorization failed."})
            return
        if self.path != expected_path:
            self.send_json(404, {"error": "Unknown MIC inspection endpoint."})
            return
        try:
            refresh_sudo()
            result = action()
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.send_json(503, {"error": str(error)})
            return
        self.send_json(200, result)

    def do_GET(self):
        self.handle_request("/ready", lambda: {"ready": True})

    def do_POST(self):
        self.handle_request("/inspect", capture)


class InspectorServer(HTTPServer):
    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.next_refresh = time.monotonic() + 45

    def service_actions(self):
        if time.monotonic() >= self.next_refresh:
            refresh_sudo()
            self.next_refresh = time.monotonic() + 45


port, token = int(sys.argv[1]), sys.argv[2]
if not Path("run_camera_colorreg_test.sh").is_file():
    sys.exit("MIC inspection script was not found.")
subprocess.run(["sudo", "-v"], check=True)
refresh_sudo()
with InspectorServer(("127.0.0.1", port), Inspector) as server:
    print("MIC SESSION READY - keep this window open", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        subprocess.run(["sudo", "-k"], check=False)
"""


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


def session_request(session, route, method, timeout):
    request = Request(f"http://127.0.0.1:{int(session['port'])}/{route}",
                      method=method, headers={"Authorization": "Bearer " + session["token"]})
    try:
        with HTTP.open(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as error:
        details = json.load(error)
        raise RuntimeError(details.get("error", str(error))) from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("MIC session unavailable. Open the --session window and leave it running.") from error


def open_session():
    ssh = shutil.which("ssh")
    if not ssh:
        raise RuntimeError("Windows OpenSSH client (ssh.exe) was not found.")
    host = os.environ.get("ADDVANCE_MIC_HOST", DEFAULT_HOST)
    token = secrets.token_urlsafe(32)
    worker = base64.b64encode(zlib.compress(MIC_WORKER.encode("utf-8"))).decode("ascii")
    bootstrap = f"import base64,zlib;exec(zlib.decompress(base64.b64decode('{worker}')))"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        local_port = probe.getsockname()[1]
    remote_command = (f'cd "$HOME/addvance/sixslot_mic" && python3 -u -c '
                      f'{shlex.quote(bootstrap)} {REMOTE_PORT} {shlex.quote(token)}')
    try:
        with SESSION_FILE.open("x", encoding="utf-8") as file:
            json.dump({"port": local_port, "token": token}, file)
    except FileExistsError as error:
        raise RuntimeError("MIC session file already exists. Close the previous session first.") from error
    try:
        print("Opening MIC session. Enter SSH and sudo passwords if prompted.", flush=True)
        return subprocess.run(
            [ssh, "-tt", "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=5",
             "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2", "-L",
             f"127.0.0.1:{local_port}:127.0.0.1:{REMOTE_PORT}", host, remote_command]
        ).returncode
    finally:
        SESSION_FILE.unlink(missing_ok=True)


def connected_session():
    try:
        session = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise RuntimeError("Start live_inspection.py --session before running the inspection.") from error
    session_request(session, "ready", "GET", timeout=6)
    return session


def decide(result, log):
    if not isinstance(result, dict) or not isinstance(result.get("inspection_id"), str):
        raise ValueError("MIC result has no inspection ID.")
    if not result["inspection_id"].strip():
        raise ValueError("MIC inspection ID is empty.")
    verdict = result.get("result")
    product_code = str(result.get("product_code", "")).strip().upper()
    if verdict not in ("PASS", "FAIL", "REVIEW"):
        raise ValueError("MIC result is not PASS, FAIL, or REVIEW.")

    matching = re.search(r"color_reg:[^\r\n]*맞은 슬롯\s*(\d+)\s*/\s*(\d+)", log)
    if matching:
        matched, total = map(int, matching.groups())
    low_alignment = (not matching or total < 1 or matched * 2 <= total or "정합 신뢰 낮음" in log)
    if low_alignment:
        reason = "NG_ALIGNMENT"
    elif verdict == "REVIEW" or "REVIEW" in product_code:
        reason = "NG_UNCERTAIN"
    elif verdict == "PASS" and (result.get("failed_slots") or product_code not in ("", "PASS", "OK")):
        reason = "NG_UNCERTAIN"
    elif verdict == "PASS":
        return result, SORT_COMMANDS["PASS"]
    else:
        return result, SORT_COMMANDS.get(product_code, SORT_COMMANDS["FAIL1"])

    decision = dict(result, result="FAIL", product_code=reason, esp_bin="NG",
                    mic_raw_result=result, failed_slots=[], slots=[])
    return decision, SORT_COMMANDS["FAIL1"]


def inspect_mic(session):
    response = session_request(session, "inspect", "POST", timeout=170)
    log = response["log"]
    print(log, end="" if log.endswith("\n") else "\n", flush=True)
    result, command = decide(response["result"], log)
    if response.get("side_jpeg"):
        (INBOX / "B.jpg").write_bytes(base64.b64decode(response["side_jpeg"], validate=True))
        print(f"SIDE IMAGE: {INBOX / 'B.jpg'}", flush=True)
    print(f"DECISION: {result['inspection_id']} {result['result']} {result.get('product_code', '')}", flush=True)
    return result, command


def run_cycle(connection, inspect, publish, save_result):
    publish("MOVING", "Moving to camera")
    send_command(connection, "S", "STEP")
    publish("INSPECTING", "MIC capture and inspection")
    result, command = inspect()
    save_result(result)
    inspection_id = result["inspection_id"]
    publish("SORTING", "Waiting for ESP sort DONE", inspection_id, command)
    send_command(connection, command, SORT_RESPONSES[command])
    publish("DONE", "ESP sort DONE received", inspection_id, command)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id", nargs="?")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--session", action="store_true", help="Authenticate once and keep the MIC connection open")
    modes.add_argument("--camera-check", action="store_true", help="Capture and decide without moving the ESP")
    args = parser.parse_args()
    run_id = args.run_id or uuid.uuid4().hex
    if not re.fullmatch(r"[a-f0-9]{32}", run_id):
        parser.error("Expected a Unity-generated run ID")
    INBOX.mkdir(parents=True, exist_ok=True)
    status_path = INBOX / f"live-{run_id}.json"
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
        if args.session:
            return open_session()
        publish("CONNECTING", "Checking MIC session")
        session = connected_session()
        if args.camera_check:
            publish("INSPECTING", "MIC camera check without belt movement")
            result, _ = inspect_mic(session)
            write_json(result_path, result)
            publish("DONE", "Camera check saved", result["inspection_id"])
            return 0
        import serial
        port = os.environ.get("ADDVANCE_ESP_PORT", "COM7")
        with serial.Serial(port, 115200, timeout=0.25, write_timeout=2) as connection:
            time.sleep(2)
            run_cycle(connection, lambda: inspect_mic(session), publish,
                      lambda data: write_json(result_path, data))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        publish("ERROR", str(error) or "Inspection interrupted. Check product position.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
