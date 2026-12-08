"""paho-mqtt subscriber and publisher wrapper for ESP32 devices."""

from __future__ import annotations

import json
import logging
from typing import Any

import paho.mqtt.client as mqtt

from app.storage import TelemetryStore

logger = logging.getLogger(__name__)


def extract_device_id(topic: str, payload: dict[str, Any]) -> str:
    """Resolve device_id from MQTT topic `devices/{id}/telemetry` or payload."""
    parts = [p for p in topic.split("/") if p]
    if len(parts) >= 3 and parts[0] == "devices":
        return parts[1]
    return str(payload.get("device_id") or "unknown-device")


class MqttBridge:
    """Manages an async paho-mqtt background loop wired to TelemetryStore."""

    def __init__(
        self,
        store: TelemetryStore,
        broker_host: str = "test.mosquitto.org",
        broker_port: int = 1883,
        topic_filter: str = "devices/+/telemetry",
        client_factory: Any = None,
    ) -> None:
        self.store = store
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic_filter = topic_filter
        self.connected = False

        if client_factory is not None:
            self._client = client_factory()
        else:
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    def _on_connect(self, client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        self.connected = True
        client.subscribe(self.topic_filter, qos=1)
        logger.info("MQTT connected (%s:%s), subscribed to %s", self.broker_host, self.broker_port, self.topic_filter)

    def _on_disconnect(self, client: Any, userdata: Any, disconnect_flags: Any = None, reason_code: Any = None, properties: Any = None) -> None:
        self.connected = False
        logger.warning("MQTT disconnected (reason=%s)", reason_code)

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        try:
            decoded = msg.payload.decode("utf-8", errors="replace")
            payload = json.loads(decoded)
            if not isinstance(payload, dict):
                payload = {"value": payload}
        except json.JSONDecodeError:
            payload = {"raw": msg.payload.decode("utf-8", errors="replace")}

        device_id = extract_device_id(getattr(msg, "topic", ""), payload)
        self.store.insert_telemetry(device_id=device_id, payload=payload, topic=getattr(msg, "topic", ""))

    def start(self) -> None:
        """Connect non-blockingly and start the MQTT network loop thread."""
        self._client.connect_async(self.broker_host, self.broker_port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        """Stop the background MQTT network loop cleanly."""
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except Exception:
            pass
        self.connected = False

    def publish_command(self, device_id: str, command: str, params: dict[str, Any] | None = None) -> str:
        """Publish a command payload to `devices/{device_id}/commands`."""
        topic = f"devices/{device_id}/commands"
        body = json.dumps({"command": command, "params": params or {}}, ensure_ascii=False)
        info = self._client.publish(topic, body, qos=1)
        rc = getattr(info, "rc", 0)
        if rc != 0:
            raise RuntimeError(f"MQTT publish failed with code {rc}")
        return topic
