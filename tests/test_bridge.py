"""Unit tests for ESP32 MQTT FastAPI Bridge."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import create_app
from app.mqtt_bridge import MqttBridge
from app.storage import TelemetryStore


class _FakePublishResult:
    rc = 0


class _FakeMqttClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, str, int]] = []
        self.subscribed: list[str] = []
        self.on_connect = None
        self.on_disconnect = None
        self.on_message = None

    def connect_async(self, host: str, port: int, keepalive: int = 60) -> None:
        if self.on_connect:
            self.on_connect(self, None, None, 0)

    def loop_start(self) -> None:
        pass

    def loop_stop(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def subscribe(self, topic: str, qos: int = 0) -> None:
        self.subscribed.append(topic)

    def publish(self, topic: str, payload: str, qos: int = 0) -> _FakePublishResult:
        self.published.append((topic, payload, qos))
        return _FakePublishResult()


class Esp32BridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_iot.db"
        self.store = TelemetryStore(self.db_path)
        self.fake_mqtt = _FakeMqttClient()
        self.bridge = MqttBridge(store=self.store, client_factory=lambda: self.fake_mqtt)
        self.app = create_app(db_path=str(self.db_path), mqtt_bridge=self.bridge, enable_mqtt_loop=False)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_mqtt_message_ingestion_persists_to_sqlite(self) -> None:
        msg = SimpleNamespace(
            topic="devices/esp32-lab-01/telemetry",
            payload=json.dumps({"temp_c": 24.5, "humidity": 51}).encode(),
        )
        self.bridge._on_message(self.fake_mqtt, None, msg)
        resp = self.client.get("/devices/esp32-lab-01/telemetry")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["items"][0]["payload"]["temp_c"], 24.5)

    def test_http_telemetry_and_command_dispatch(self) -> None:
        post_tel = self.client.post(
            "/telemetry",
            json={"device_id": "esp32-node-7", "payload": {"voltage": 3.31}},
        )
        self.assertEqual(post_tel.status_code, 201)

        cmd_resp = self.client.post(
            "/devices/esp32-node-7/command",
            json={"command": "set_relay", "params": {"state": "ON"}},
        )
        self.assertEqual(cmd_resp.status_code, 200)
        self.assertEqual(cmd_resp.json()["topic"], "devices/esp32-node-7/commands")
        self.assertEqual(len(self.fake_mqtt.published), 1)

        hist = self.client.get("/devices/esp32-node-7/commands")
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(hist.json()["items"][0]["command"], "set_relay")


if __name__ == "__main__":
    unittest.main()
