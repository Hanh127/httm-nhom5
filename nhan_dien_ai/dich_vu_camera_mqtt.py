"""MQTT + Camera worker that triggers ALPR when a car/truck reaches gate IN or OUT."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime

import cv2
import paho.mqtt.client as mqtt
import requests

from nhan_dien_bien_so import SmartParkingALPR, draw_annotations

MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
SNAPSHOT_DIR = os.getenv("SNAPSHOT_DIR", "snapshots")
CAM_IN_SOURCE = os.getenv("CAM_IN_SOURCE", "0")
CAM_OUT_SOURCE = os.getenv("CAM_OUT_SOURCE", "1")

os.makedirs(SNAPSHOT_DIR, exist_ok=True)


def open_camera(source: str) -> cv2.VideoCapture:
    idx_or_url = int(source) if source.isdigit() else source
    return cv2.VideoCapture(idx_or_url)


class GateAIWorker:
    """Listens to gate sensor events on MQTT and publishes ALPR results."""

    def __init__(self) -> None:
        self.alpr = SmartParkingALPR()
        self.cams = {
            "in": open_camera(CAM_IN_SOURCE),
            "out": open_camera(CAM_OUT_SOURCE),
        }
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smart_parking_ai")
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def _on_connect(self, client: mqtt.Client, userdata, flags, reason_code, properties) -> None:
        print(f"[AI] Connected to MQTT ({reason_code})")
        client.subscribe("parking/gate/+/sensor")

    def _on_message(self, client: mqtt.Client, userdata, msg: mqtt.MQTTMessage) -> None:
        parts = msg.topic.split("/")
        if len(parts) < 4:
            return
        gate = parts[2]  # "in" or "out"
        if gate not in self.cams:
            return

        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except json.JSONDecodeError:
            return

        if payload.get("vehicle_present"):
            self.capture_and_recognize(gate)

    def capture_and_recognize(self, gate: str) -> None:
        cap = self.cams[gate]
        # Grab a couple frames to flush camera buffer
        for _ in range(3):
            cap.grab()
        ok, frame = cap.read()
        if not ok or frame is None:
            print(f"[AI] Failed to read camera for gate '{gate}'")
            return

        result = self.alpr.process_frame(frame)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        img_name = f"{gate}_{ts}_{result.plate_number or 'unknown'}.jpg"
        img_path = os.path.join(SNAPSHOT_DIR, img_name)
        cv2.imwrite(img_path, draw_annotations(frame, result))

        event_payload = {
            "gate": gate,
            "vehicle_type": result.vehicle_type,
            "vehicle_label": result.vehicle_label,
            "plate_number": result.plate_number,
            "plate_raw": result.plate_raw,
            "confidence": round(result.plate_conf, 3),
            "image_path": img_path,
            "timestamp": time.time(),
        }

        self.client.publish(f"parking/gate/{gate}/alpr", json.dumps(event_payload, ensure_ascii=False))
        print(f"[AI] Gate {gate.upper()}: {event_payload}")

        try:
            requests.post(f"{BACKEND_URL}/api/alpr/event", json=event_payload, timeout=2)
        except requests.RequestException as exc:
            print(f"[AI] Backend unreachable: {exc}")

    def run(self) -> None:
        self.client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        print("[AI] Worker running. Waiting for gate triggers...")
        try:
            self.client.loop_forever()
        finally:
            for cap in self.cams.values():
                cap.release()


if __name__ == "__main__":
    GateAIWorker().run()
