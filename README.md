# ESP32 MQTT Python Bridge (`FastAPI` + `paho-mqtt` + SQLite)

Production-ready Python backend and MicroPython ESP32 reference firmware for bi-directional IoT telemetry ingestion and remote device command dispatch.

```mermaid
flowchart LR
    ESP32["ESP32 (MicroPython)"] -->|"MQTT: devices/{id}/telemetry"| Broker["MQTT Broker"]
    Broker -->|"paho-mqtt subscriber"| Bridge["FastAPI + SQLite Bridge"]
    Bridge -->|"REST API: GET /devices/{id}/telemetry"| Dashboard["Client / Dashboard"]
    Dashboard -->|"POST /devices/{id}/command"| Bridge
    Bridge -->|"MQTT: devices/{id}/commands"| Broker
    Broker -->|"Subscribe"| ESP32
```

## Features
- **Async MQTT Ingestion:** Subscribes to `devices/+/telemetry` via `paho-mqtt` and persists structured sensor readings (`temperature`, `humidity`, custom JSON metrics) into SQLite with automatic indexing.
- **Bi-Directional Command API:** Exposes `POST /devices/{device_id}/command` to publish JSON control payloads (`relay`, `interval_sec`, `reboot`, etc.) directly to `devices/{device_id}/commands` and logs every command status.
- **Direct HTTP Ingest Fallback:** Supports `POST /telemetry` for devices or gateways operating over HTTP/REST instead of MQTT.
- **MicroPython ESP32 Client Included:** Ready-to-flash `esp32/main.py` demonstrating Wi-Fi connect, periodic telemetry publish, and live MQTT command callback handling.

## Quick Start
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export MQTT_BROKER_HOST="test.mosquitto.org"
export MQTT_BROKER_PORT="1883"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## API Endpoints
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service health & MQTT connection status |
| `POST` | `/telemetry` | Ingest telemetry reading directly over HTTP |
| `GET` | `/devices/{device_id}/telemetry?limit=50` | Fetch recent telemetry readings for a device |
| `POST` | `/devices/{device_id}/command` | Publish a remote command via MQTT and audit log it |
| `GET` | `/devices/{device_id}/commands?limit=50` | List command history for a device |

### Example Command Request
```bash
curl -X POST http://localhost:8000/devices/esp32-lab-01/command \
  -H "Content-Type: application/json" \
  -d '{"command": "set_relay", "params": {"channel": 1, "state": "ON"}}'
```

## Running Tests
```bash
python -m unittest discover -s tests -v
```

---
Built by **ExecSys** — Fixed-price Python backends, IoT/MQTT bridges, and automation systems delivered in 24–48 hours.
