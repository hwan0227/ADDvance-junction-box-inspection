"""Send six ADDvance test inspections from a Windows PC to WISE."""

import argparse
import getpass
import importlib
import json
import re
import ssl
import subprocess
import sys
import threading
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from edgesync360edgehubedgesdk.Common import Constants, Converter
from edgesync360edgehubedgesdk.Model.Edge import (
    AnalogTagConfig, DeviceConfig, DiscreteTagConfig, EdgeAgentOptions,
    EdgeConfig, EdgeData, EdgeTag, MQTTOptions, TextTagConfig,
)

# Import EdgeAgent before the SDK's MQTT adapter to satisfy SDK 1.0.2.1 imports.
agent_module = importlib.import_module("edgesync360edgehubedgesdk.EdgeAgent")
DEVICE = "ADDvance_Inspector"
MIC_HOST = "<DEVICE_USER>@<DEVICE_IP>"
DCCS_URL = "https://api-dccs-ensaas.practice.cloud.advantech.com"
COUNTS = ("totalCount", "passCount", "failCount",
          "defect_missing", "defect_unseated", "defect_wrong")
TEXT_TAGS = ("productId", "spec", "result", "defectType", "dataMode")
STATE_TAGS = ("retest", "systemStatus")
INSPECTIONS = (
    ("Type-A", "-", 0),
    ("Type-B", "FAIL1", 0),
    ("Type-C", "-", 0),
    ("Type-A", "FAIL2", 1),
    ("Type-B", "-", 1),
    ("Type-C", "FAIL3", 0),
)


class TLSMessageClient(agent_module.MqttMessageClient):
    def connect(self):
        # SDK 1.0.2.1 obtains a secure port but does not turn TLS on.
        self.client.tls_set_context(ssl.create_default_context())
        super().connect()

    def subscribe_message(self, topic):
        super().subscribe_message(topic)
        if topic.endswith("/ack"):
            # The pinned SDK defines /cfgack but only subscribes to /ack and /cmd.
            config_topic = topic.removesuffix("/ack") + "/cfgack"
            self.client.subscribe(config_topic, qos=1)
            print("Listening for WISE config replies on /ack and /cfgack.")

    def on_message_internal(self, client, userdata, message):
        if message.topic.endswith(("/ack", "/cfgack")):
            print(f"WISE response received on /{message.topic.rsplit('/', 1)[-1]}.")
        super().on_message_internal(client, userdata, message)

    def publish_message(self, topic, message):
        if not topic.endswith(("/data", "/cfg")):
            return super().publish_message(topic, message)
        # These two topics are sent from the main thread. Wait for broker PUBACK.
        pending = self.client.publish(topic, message, qos=1, retain=False)
        pending.wait_for_publish(timeout=10)
        if not pending.is_published():
            raise RuntimeError("MQTT broker did not acknowledge the publish")


def device_config():
    config = EdgeConfig()
    device = DeviceConfig(id=DEVICE, name=DEVICE, deviceType="Inspector")
    config.node.deviceList.append(device)
    for tag in COUNTS:
        device.analogTagList.append(AnalogTagConfig(
            name=tag, readOnly=True, spanHigh=1000000, integerDisplayFormat=8
        ))
    device.analogTagList.append(AnalogTagConfig(
        name="retestRate", readOnly=True, spanHigh=100,
        engineerUnit="%", integerDisplayFormat=3, fractionDisplayFormat=1
    ))
    for tag in TEXT_TAGS:
        device.textTagList.append(TextTagConfig(name=tag, readOnly=True))
    for tag in STATE_TAGS:
        state0, state1 = ("No", "Yes") if tag == "retest" else ("Offline", "Running")
        device.discreteTagList.append(DiscreteTagConfig(
            name=tag, readOnly=True, state0=state0, state1=state1
        ))
    return config


def test_records():
    totals = dict.fromkeys(COUNTS, 0)
    defects = dict(zip(("FAIL1", "FAIL2", "FAIL3"), COUNTS[3:]))
    retests = 0
    for index, (spec, defect, retest) in enumerate(INSPECTIONS, 1):
        passed = defect == "-"
        totals["totalCount"] += 1
        totals["passCount" if passed else "failCount"] += 1
        if not passed:
            totals[defects[defect]] += 1
        retests += retest
        yield dict(
            totals, retestRate=round(100 * retests / index, 1),
            productId=f"TEST-JB-{index:03d}", spec=spec,
            result="PASS" if passed else "FAIL", defectType=defect,
            retest=retest, dataMode="TEST", systemStatus=1
        )


def edge_data(record):
    data = EdgeData()
    data.timestamp = datetime.now()
    data.tagList.extend(EdgeTag(DEVICE, tag, value) for tag, value in record.items())
    return data


def mqtt_options(key):
    endpoint = f"{DCCS_URL}/v1/serviceCredentials/{quote(key, safe='')}"
    try:
        with urlopen(endpoint, timeout=10) as response:
            credentials = json.load(response)
        mqtt = credentials["credential"]["protocols"]["mqtt+ssl"]
        return MQTTOptions(
            hostName=credentials["serviceHost"], port=mqtt["port"],
            userName=mqtt["username"], password=mqtt["password"]
        )
    except HTTPError as error:
        raise RuntimeError(f"DCCS HTTPS {error.code}. Check the key and endpoint.") from None
    except (OSError, URLError):
        raise RuntimeError("DCCS connection failed. Check internet and HTTPS access.") from None
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("DCCS did not return usable secure MQTT credentials.") from None


def mic_record(output):
    verdicts = re.findall(r"^\s*제품 최종\s*:\s*(\S+)", output, flags=re.MULTILINE)
    if len(verdicts) != 1 or not re.fullmatch(
        r"PASS|REVIEW|FAIL[123](?:\+FAIL[123])*", verdicts[0]
    ):
        raise RuntimeError("Expected one recognized '제품 최종:' verdict from the MIC.")
    verdict = verdicts[0]
    return {
        "productId": datetime.now().strftime("MIC-%Y%m%d-%H%M%S-%f"),
        "result": "FAIL" if verdict.startswith("FAIL") else verdict,
        "defectType": verdict if verdict.startswith("FAIL") else "-",
        "dataMode": "LIVE",
    }


def inspect_mic():
    print(f"Running one camera inspection on {MIC_HOST}.", flush=True)
    try:
        process = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=8", MIC_HOST,
             "cd ~/addvance/sixslot_mic && bash run_camera_auto_v3.sh"],
            stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace"
        )
    except FileNotFoundError:
        raise RuntimeError("Windows OpenSSH client (ssh) was not found.") from None
    print(process.stdout, end="")
    if process.returncode != 0:
        raise RuntimeError(f"MIC inspection command exited with code {process.returncode}.")
    return mic_record(process.stdout)


def send_records(node_id, key, register, records, interval):
    options = EdgeAgentOptions(
        nodeId=node_id, MQTT=mqtt_options(key), dataRecover=False,
        connectType=Constants.ConnectType["DCCS"], useSecure=True
    )
    print("DCCS OK. Connecting to MQTT over TLS.")
    connected = threading.Event()
    config_ack = threading.Event()
    config_accepted = False

    def on_connected(success):
        if success:
            connected.set()

    def on_message(event):
        nonlocal config_accepted
        if event.type == Constants.MessageType["ConfigAck"]:
            config_accepted = event.message.result
            config_ack.set()

    agent_module.MqttMessageClient = TLSMessageClient
    agent = agent_module.EdgeAgent(options)
    agent.on_connected = on_connected
    agent.on_message = on_message
    agent.connect()
    if not connected.wait(timeout=15):
        raise RuntimeError("MQTT connection failed. Check broker access and node ID.")
    try:
        print("MQTT connected.")
        if register:
            sent = agent.uploadConfig(Constants.ActionType["Create"], device_config())
            if not sent:
                raise RuntimeError("Config publish failed. Check the MQTT log above.")
            print("Broker ACK: configuration. Waiting for WISE to confirm registration.")
            if not config_ack.wait(25):
                raise RuntimeError("WISE registration response timed out. Check the device in WISE.")
            if not config_accepted:
                raise RuntimeError("WISE rejected registration. Check for existing device and tags.")
            print("WISE accepted the device and tag configuration.")

        for record in records:
            if not agent.isConnected() or not agent.sendData(edge_data(record)):
                raise RuntimeError(f"Publish failed for {record['productId']}.")
            print(f"Broker ACK: {record['productId']} {record['result']} {record['defectType']}")
            if interval:
                time.sleep(interval)
        print(f"Check WISE for productId={record['productId']} and dataMode={record['dataMode']}.")
    finally:
        agent.disconnect()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", action="store_true",
                        help="Create the device and tags on their first setup")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate local payloads without connecting")
    parser.add_argument("--mic", action="store_true",
                        help="Run one real inspection over SSH and forward the result")
    args = parser.parse_args()
    if args.mic and (args.register or args.dry_run):
        parser.error("--mic runs a real inspection with the existing WISE tags.")
    if args.dry_run:
        for record in test_records():
            valid, _ = Converter.convertData(edge_data(record))
            if not valid:
                raise RuntimeError("SDK rejected the test payload.")
            print(json.dumps(record))
        return

    node_id = input("Device ID (DCCS node ID): ").strip()
    key = getpass.getpass("DCCS KEY: ").strip()
    if not node_id or not key:
        raise RuntimeError("Device ID and DCCS KEY are required.")
    if args.mic:
        send_records(node_id, key, False, [inspect_mic()], interval=0)
    else:
        send_records(node_id, key, args.register, test_records(), interval=5)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"ERROR: {error}")
    except KeyboardInterrupt:
        sys.exit("Stopped.")
