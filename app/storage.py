"""SQLite persistence layer for ESP32 telemetry readings and command logs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


class TelemetryStore:
    """Thread-safe SQLite repository for IoT telemetry and command history."""

    def __init__(self, db_path: str | Path = "iot_bridge.db") -> None:
        self.db_path = str(db_path)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    received_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_telemetry_device_time
                    ON telemetry (device_id, id DESC);

                CREATE TABLE IF NOT EXISTS commands (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    command TEXT NOT NULL,
                    params_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_commands_device_time
                    ON commands (device_id, id DESC);
                """
            )

    def insert_telemetry(
        self,
        device_id: str,
        payload: dict[str, Any],
        topic: str = "",
        received_at: str | None = None,
    ) -> int:
        """Persist a telemetry payload and return the created row ID."""
        ts = received_at or utc_now_iso()
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO telemetry (device_id, topic, payload_json, received_at)
                VALUES (?, ?, ?, ?)
                """,
                (device_id, topic, json.dumps(payload, ensure_ascii=False), ts),
            )
            return int(cur.lastrowid)

    def get_telemetry(self, device_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Fetch latest telemetry entries for a given device."""
        with closing(self._connect()) as conn, conn:
            rows = conn.execute(
                """
                SELECT id, device_id, topic, payload_json, received_at
                FROM telemetry
                WHERE device_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (device_id, max(1, min(limit, 500))),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "device_id": r["device_id"],
                "topic": r["topic"],
                "payload": json.loads(r["payload_json"]),
                "received_at": r["received_at"],
            }
            for r in rows
        ]

    def log_command(
        self,
        device_id: str,
        command: str,
        params: dict[str, Any],
        status: str,
    ) -> int:
        """Record a dispatched device command and return its row ID."""
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO commands (device_id, command, params_json, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (device_id, command, json.dumps(params, ensure_ascii=False), status, utc_now_iso()),
            )
            return int(cur.lastrowid)

    def get_commands(self, device_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Fetch command history for a device."""
        with closing(self._connect()) as conn, conn:
            rows = conn.execute(
                """
                SELECT id, device_id, command, params_json, status, created_at
                FROM commands
                WHERE device_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (device_id, max(1, min(limit, 500))),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "device_id": r["device_id"],
                "command": r["command"],
                "params": json.loads(r["params_json"]),
                "status": r["status"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
