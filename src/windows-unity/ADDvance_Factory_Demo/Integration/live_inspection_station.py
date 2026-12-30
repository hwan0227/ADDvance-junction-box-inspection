"""Run one Windows ESP32 / MIC inspection and publish its status to Unity."""

import argparse
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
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
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
import uuid
import zlib


INBOX = Path(__file__).resolve().parent / "Inbox"
SESSION_FILE = INBOX / "mic-session.json"
DEFAULT_HOST = "<DEVICE_USER>@<DEVICE_IP>"
REMOTE_PORT = 18765
STATION_PORT = 18766
HTTP = build_opener(ProxyHandler({}))
SORT_COMMANDS = {"PASS": "0", "FAIL1": "1", "FAIL2": "2"}
SORT_RESPONSES = {"0": "SORT PASS", "1": "SORT FAIL-1", "2": "SORT FAIL-2"}

# A single authenticated PTY is used for the sudo timestamp and all captures.
MIC_CAPTURE = r"""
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


def capture(diagnostics=False):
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
        images = {}
        for name in ("B.jpg", "B_colorreg.jpg", "B_seat.jpg"):
            image_path = Path("camera_pair") / name
            if image_path.is_file():
                with image_path.open("rb") as image:
                    stat = os.fstat(image.fileno())
                    if stat.st_mtime_ns >= started and 0 < stat.st_size <= 3_000_000:
                        images[name] = base64.b64encode(image.read()).decode("ascii")
        payload = {"result": result, "log": log, "images": images}
        if diagnostics:
            payload["source"] = {name: Path(name).read_text(encoding="utf-8") for name in
                                 ("color_reg.py", "run_camera_colorreg_test.sh") if Path(name).is_file()}
        return payload
"""


MIC_WORKER = MIC_CAPTURE + r"""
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


MIC_STATION = MIC_CAPTURE + r"""
import threading
import uuid
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

port, token = int(sys.argv[1]), sys.argv[2]
http = build_opener(ProxyHandler({}))


def post(route, payload):
    request = Request(f"http://127.0.0.1:{port}/{route}", data=json.dumps(payload).encode("utf-8"),
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with http.open(request, timeout=45) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(json.load(error).get("error", str(error))) from error


if not Path("run_camera_colorreg_test.sh").is_file():
    sys.exit("MIC inspection script was not found.")
subprocess.run(["sudo", "-v"], check=True)
refresh_sudo()
finished = threading.Event()


def maintain_login():
    while not finished.wait(45):
        try:
            refresh_sudo()
        except (RuntimeError, OSError, subprocess.SubprocessError):
            return


threading.Thread(target=maintain_login, daemon=True).start()
print("MIC SESSION READY", flush=True)
try:
    while True:
        choice = input("\nC: camera only   F: full cycle   Q: quit > ").strip().lower()
        if choice == "q":
            break
        if choice not in ("c", "f"):
            continue
        run_id = uuid.uuid4().hex
        try:
            subprocess.run(["sudo", "-v"], check=True)
            refresh_sudo()
            if choice == "f":
                post("move", {"run_id": run_id})
            payload = capture(diagnostics=choice == "c")
            print(payload["log"], end="", flush=True)
            post("result", {"run_id": run_id, "camera_only": choice == "c", "capture": payload})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as error:
            print("ERROR:", str(error) or "Inspection interrupted.", flush=True)
            if choice == "f":
                try:
                    post("cancel", {"run_id": run_id})
                except (OSError, ValueError, RuntimeError):
                    pass
finally:
    finished.set()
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


def record_capture(response, print_log=True):
    log = response["log"]
    if print_log:
        print(log, end="" if log.endswith("\n") else "\n", flush=True)
    result, command = decide(response["result"], log)
    for name in ("B.jpg", "B_colorreg.jpg", "B_seat.jpg"):
        data = response.get("images", {}).get(name)
        if data:
            (INBOX / name).write_bytes(base64.b64decode(data, validate=True))
            print(f"IMAGE: {INBOX / name}", flush=True)
    if response.get("source"):
        write_json(INBOX / "mic-crop-source.json", response["source"])
    print(f"DECISION: {result['inspection_id']} {result['result']} {result.get('product_code', '')}", flush=True)
    return result, command


def inspect_mic(session):
    return record_capture(session_request(session, "inspect", "POST", timeout=170))


class Station:
    def __init__(self, token):
        self.token = token
        self.connection = None
        self.run_id = None

    def close(self):
        connection, self.connection = self.connection, None
        self.run_id = None
        if connection is not None:
            connection.close()

    def publish(self, run_id, stage, message, **detail):
        status = {"stage": stage, "message": message, **detail}
        write_json(INBOX / f"live-{run_id}.json", status)
        print(f"{stage}: {message}", flush=True)

    def handle(self, route, data):
        run_id = data.get("run_id", "")
        if not isinstance(run_id, str) or not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("Invalid station run ID.")
        if route == "/move":
            if self.connection is not None:
                raise RuntimeError("An inspection is already in progress.")
            import serial
            port = os.environ.get("ADDVANCE_ESP_PORT", "COM7")
            self.connection = serial.Serial(port, 115200, timeout=0.25, write_timeout=2)
            self.run_id = run_id
            try:
                time.sleep(2)
                self.publish(run_id, "MOVING", "Moving to camera")
                send_command(self.connection, "S", "STEP")
                self.publish(run_id, "INSPECTING", "MIC capture and inspection")
            except Exception as error:
                self.close()
                self.publish(run_id, "ERROR", str(error))
                raise
        elif route == "/cancel":
            if run_id == self.run_id:
                self.close()
                self.publish(run_id, "ERROR", "MIC inspection interrupted. Check product position.")
        elif route == "/result":
            camera_only = data.get("camera_only") is True
            if camera_only:
                if self.connection is not None:
                    raise RuntimeError("Full inspection is already in progress.")
            elif run_id != self.run_id or self.connection is None:
                raise RuntimeError("No matching ESP move for this result.")
            try:
                result, command = record_capture(data["capture"], print_log=False)
                path = INBOX / ("camera-check.json" if camera_only else "result.json")
                write_json(path, result)
                if not camera_only:
                    detail = {"inspection_id": result["inspection_id"], "sort_command": command}
                    self.publish(run_id, "SORTING", "Waiting for ESP sort DONE", **detail)
                    send_command(self.connection, command, SORT_RESPONSES[command])
                    self.publish(run_id, "DONE", "ESP sort DONE received", **detail)
            except Exception as error:
                if not camera_only:
                    self.publish(run_id, "ERROR", str(error))
                raise
            finally:
                if not camera_only:
                    self.close()
        else:
            raise ValueError("Unknown station operation.")


class StationHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_POST(self):
        station = self.server.station
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        if not secrets.compare_digest(supplied, ("Bearer " + station.token).encode("ascii")):
            status, data = 403, {"error": "Station authorization failed."}
        else:
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 13_000_000:
                    raise ValueError("Invalid inspection message size.")
                station.handle(self.path, json.loads(self.rfile.read(size)))
                status, data = 200, {"ok": True}
            except Exception as error:
                status, data = 409, {"error": str(error)}
        encoded = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        try:
            self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError):
            pass


def run_station():
    ssh = shutil.which("ssh")
    if not ssh:
        raise RuntimeError("Windows OpenSSH client (ssh.exe) was not found.")
    host = os.environ.get("ADDVANCE_MIC_HOST", DEFAULT_HOST)
    station = Station(secrets.token_urlsafe(32))
    worker = base64.b64encode(zlib.compress(MIC_STATION.encode("utf-8"))).decode("ascii")
    bootstrap = f"import base64,zlib;exec(zlib.decompress(base64.b64decode('{worker}')))"
    command = (f'cd "$HOME/addvance/sixslot_mic" && python3 -u -c '
               f'{shlex.quote(bootstrap)} {STATION_PORT} {shlex.quote(station.token)}')
    with HTTPServer(("127.0.0.1", 0), StationHandler) as server:
        server.station = station
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print("Opening station. Use C for camera only, F for a full cycle, Q to quit.", flush=True)
            return subprocess.run(
                [ssh, "-tt", "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=5",
                 "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2", "-R",
                 f"127.0.0.1:{STATION_PORT}:127.0.0.1:{server.server_port}", host, command]
            ).returncode
        finally:
            server.shutdown()
            thread.join()
            station.close()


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
    modes.add_argument("--station", action="store_true", help="Open one CMD menu for camera check and full cycles")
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
        if args.station:
            return run_station()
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
