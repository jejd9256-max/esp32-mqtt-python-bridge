"""MicroPython firmware example for ESP32 telemetry & remote MQTT commands."""

import json
import time

import machine  # type: ignore[import-not-found]
import network  # type: ignore[import-not-found]
from umqtt.simple import MQTTClient  # type: ignore[import-not-found]

WIFI_SSID = "YOUR_WIFI_SSID"
WIFI_PASS = "YOUR_WIFI_PASSWORD"
DEVICE_ID = "esp32-lab-01"
MQTT_BROKER = "test.mosquitto.org"

TELEMETRY_TOPIC = f"devices/{DEVICE_ID}/telemetry".encode()
COMMAND_TOPIC = f"devices/{DEVICE_ID}/commands".encode()

relay_pin = machine.Pin(2, machine.Pin.OUT)


def connect_wifi() -> None:
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASS)
        while not wlan.isconnected():
            time.sleep(0.5)


def on_command(topic: bytes, msg: bytes) -> None:
    data = json.loads(msg.decode())
    if data.get("command") == "set_relay":
        state = str(data.get("params", {}).get("state", "OFF")).upper()
        relay_pin.value(1 if state == "ON" else 0)


def run() -> None:
    connect_wifi()
    client = MQTTClient(DEVICE_ID, MQTT_BROKER, keepalive=60)
    client.set_callback(on_command)
    client.connect()
    client.subscribe(COMMAND_TOPIC)

    while True:
        client.check_msg()
        payload = {
            "device_id": DEVICE_ID,
            "relay_state": relay_pin.value(),
            "uptime_ms": time.ticks_ms(),
        }
        client.publish(TELEMETRY_TOPIC, json.dumps(payload).encode())
        time.sleep(5)


if __name__ == "__main__":
    run()
