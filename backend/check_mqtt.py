"""Loopback test with a disposable amqtt broker and a simulated ESP32."""
import asyncio
import json
import os
from unittest.mock import patch

from amqtt.broker import Broker
import paho.mqtt.client as mqtt
import telemetry


async def main():
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:31883"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
    await broker.start()
    with patch.dict(os.environ, {"MQTT_BROKER": "127.0.0.1", "MQTT_PORT": "31883"}, clear=True):
        client = telemetry.start()
    board = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    board.connect_async("127.0.0.1",31883)
    board.loop_start()
    try:
        payload = dict(entryPresent=True, exitPresent=False, sensorAuto=True, relay=False, distances=[3,4,30,28])
        for _ in range(30):
            await asyncio.sleep(0.1)
            board.publish(telemetry.TOPIC,json.dumps(payload))
            if telemetry.latest()["online"]:
                break
        assert telemetry.latest() == dict(payload, online=True)
        board.publish(telemetry.TOPIC,json.dumps(dict(payload, cmd="open", relay=True)))
        await asyncio.sleep(.3)
        assert not telemetry.latest()["relay"]
        await asyncio.sleep(6)
        assert not telemetry.latest()["online"]
        print("PASS telemetry, invalid message, offline timeout")
    finally:
        for connection in (board, client):
            connection.disconnect()
            connection.loop_stop()
        await broker.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
