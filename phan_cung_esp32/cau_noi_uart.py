"""Cầu nối USB-UART (115200) <-> Backend FastAPI khi chạy offline không dùng Wi-Fi."""

from __future__ import annotations

import argparse
import json
import os
import requests
import serial

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")


def forward_to_backend(msg: dict, ser: serial.Serial) -> None:
    mtype = msg.get("type")
    try:
        if mtype == "slots":
            requests.post(f"{BACKEND_URL}/api/slots/update", json={"slots": msg["slots"]}, timeout=2)
        elif mtype == "lighting":
            requests.post(
                f"{BACKEND_URL}/api/lighting/update",
                json={"lux": msg.get("lux", 0), "pwm_percent": msg.get("pwm_percent", 0), "mode": "auto"},
                timeout=2,
            )
        elif mtype == "rfid":
            resp = requests.post(
                f"{BACKEND_URL}/api/gate/rfid",
                json={"gate": msg["gate"], "rfid_uid": msg["rfid_uid"]},
                timeout=3,
            )
            data = resp.json()
            if resp.ok:
                cmd = {
                    "type": "gate_cmd",
                    "gate": msg["gate"],
                    "open": data.get("action") != "awaiting_cash",
                    "lcd_l1": data.get("plate", "OK")[:16],
                    "lcd_l2": f"PHI: {data.get('fee', 0)}D" if "fee" in data else "MOI XE VAO",
                }
            else:
                cmd = {
                    "type": "gate_cmd",
                    "gate": msg["gate"],
                    "open": False,
                    "lcd_l1": "TU CHOI!",
                    "lcd_l2": str(data.get("detail", "LOI"))[:16],
                }
            ser.write((json.dumps(cmd) + "\n").encode("utf-8"))
        elif mtype == "button" and msg.get("action") == "emergency_open":
            requests.post(f"{BACKEND_URL}/api/gate/manual-open", json={"gate": "in"}, timeout=2)
            requests.post(f"{BACKEND_URL}/api/gate/manual-open", json={"gate": "out"}, timeout=2)
    except requests.RequestException as exc:
        print(f"[UART Bridge] Backend error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="ESP32-S3 USB-UART to FastAPI Bridge")
    parser.add_argument("--port", default="COM3", help="Cổng COM của ESP32-S3 (CH343)")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    with serial.Serial(args.port, args.baud, timeout=1) as ser:
        print(f"[UART Bridge] Listening on {args.port} @ {args.baud}...")
        while True:
            raw = ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw.startswith("{"):
                continue
            try:
                msg = json.loads(raw)
                forward_to_backend(msg, ser)
            except json.JSONDecodeError:
                pass


if __name__ == "__main__":
    main()
