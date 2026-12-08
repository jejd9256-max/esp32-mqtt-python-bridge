"""FastAPI application exposing REST endpoints over the ESP32 MQTT bridge."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from app.mqtt_bridge import MqttBridge
from app.storage import TelemetryStore


class TelemetryIn(BaseModel):
    device_id: str = Field(..., min_length=1, max_length=128)
    topic: str = Field(default="http/telemetry")
    payload: dict[str, Any]


class CommandIn(BaseModel):
    command: str = Field(..., min_length=1, max_length=128)
    params: dict[str, Any] = Field(default_factory=dict)


def create_app(
    db_path: str | None = None,
    mqtt_bridge: MqttBridge | None = None,
    enable_mqtt_loop: bool = True,
) -> FastAPI:
    """Application factory enabling isolated unit testing without a live broker."""
    resolved_db = db_path or os.getenv("IOT_BRIDGE_DB", "iot_bridge.db")
    store = TelemetryStore(resolved_db)
    bridge = mqtt_bridge or MqttBridge(
        store=store,
        broker_host=os.getenv("MQTT_BROKER_HOST", "test.mosquitto.org"),
        broker_port=int(os.getenv("MQTT_BROKER_PORT", "1883")),
        topic_filter=os.getenv("MQTT_TOPIC_FILTER", "devices/+/telemetry"),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if enable_mqtt_loop:
            try:
                bridge.start()
            except Exception:
                pass
        yield
        if enable_mqtt_loop:
            bridge.stop()

    application = FastAPI(title="ExecSys ESP32 MQTT Bridge", version="1.0.0", lifespan=lifespan)
    application.state.store = store
    application.state.bridge = bridge

    @application.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "mqtt_connected": bridge.connected,
            "broker": f"{bridge.broker_host}:{bridge.broker_port}",
        }

    @application.post("/telemetry", status_code=201)
    def ingest_telemetry(item: TelemetryIn) -> dict[str, Any]:
        row_id = store.insert_telemetry(
            device_id=item.device_id,
            payload=item.payload,
            topic=item.topic,
        )
        return {"id": row_id, "device_id": item.device_id, "stored": True}

    @application.get("/devices/{device_id}/telemetry")
    def list_device_telemetry(device_id: str, limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        items = store.get_telemetry(device_id=device_id, limit=limit)
        return {"device_id": device_id, "count": len(items), "items": items}

    @application.post("/devices/{device_id}/command")
    def send_device_command(device_id: str, body: CommandIn) -> dict[str, Any]:
        try:
            topic = bridge.publish_command(device_id=device_id, command=body.command, params=body.params)
            cmd_id = store.log_command(device_id, body.command, body.params, status="published")
            return {"id": cmd_id, "device_id": device_id, "topic": topic, "status": "published"}
        except Exception as exc:
            store.log_command(device_id, body.command, body.params, status=f"error: {exc}")
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @application.get("/devices/{device_id}/commands")
    def list_device_commands(device_id: str, limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        items = store.get_commands(device_id=device_id, limit=limit)
        return {"device_id": device_id, "count": len(items), "items": items}

    return application


app = create_app()
