"""Optional, read-only MQTT sensor feed. Gate commands stay on UART."""
import os
import time
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TOPIC = "parking/hmi/telemetry"
_lock = Lock()
_last = None


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    entryPresent: bool
    exitPresent: bool
    relay: bool
    sensorAuto: bool
    distances: list[float] = Field(min_length=4, max_length=4)


def receive(client, userdata, msg):
    global _last
    if msg.topic != TOPIC or msg.retain or len(msg.payload) > 512:
        return
    try:
        data = Reading.model_validate_json(msg.payload)
    except ValidationError:
        return
    with _lock:
        _last = (time.monotonic(), data.model_dump())


def latest():
    with _lock:
        if not _last or time.monotonic() - _last[0] > 6:
            return {"online": False}
        return {"online": True, **_last[1]}


def start():
    host = os.getenv("MQTT_BROKER")
    if not host:
        return None
    import paho.mqtt.client as mqtt
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if os.getenv("MQTT_USER"):
        client.username_pw_set(os.environ["MQTT_USER"], os.getenv("MQTT_PASSWORD"))
    def connected(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe(TOPIC)
    client.on_connect = connected
    client.on_message = receive
    client.connect_async(host, int(os.getenv("MQTT_PORT", "1883")), keepalive=30)
    client.loop_start()
    return client
