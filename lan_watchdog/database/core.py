import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from config import Config


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


def parse_timestamp(value):
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class DatabaseCore:
    def __init__(self, path=None, devices=None):
        self.path = path or Config.DATABASE_PATH
        self.devices = devices if devices is not None else Config.DEVICES
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    ip TEXT NOT NULL,
                    current_status TEXT NOT NULL DEFAULT 'UNKNOWN'
                        CHECK (current_status IN ('UP', 'DOWN', 'UNKNOWN')),
                    latency_ms REAL,
                    packet_loss REAL NOT NULL DEFAULT 0,
                    last_check TEXT,
                    last_success TEXT,
                    consecutive_failures INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT
                );
                CREATE TABLE IF NOT EXISTS measurements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL REFERENCES devices(id),
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('UP', 'DOWN', 'UNKNOWN')),
                    latency_ms REAL,
                    packet_loss REAL NOT NULL,
                    success INTEGER NOT NULL CHECK (success IN (0, 1))
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL REFERENCES devices(id),
                    event_type TEXT NOT NULL CHECK (event_type IN ('DOWN', 'UP')),
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    duration_seconds REAL
                );
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_measurements_device_time
                    ON measurements(device_id, timestamp);
                CREATE INDEX IF NOT EXISTS idx_measurements_device_id
                    ON measurements(device_id, id DESC);
                CREATE INDEX IF NOT EXISTS idx_events_started
                    ON events(started_at DESC, id DESC);
                CREATE INDEX IF NOT EXISTS idx_events_device_started
                    ON events(device_id, started_at DESC);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_events_one_open_down
                    ON events(device_id)
                    WHERE event_type = 'DOWN' AND ended_at IS NULL;
                """
            )
            connection.execute(
                """
                INSERT INTO app_settings (key, value)
                VALUES ('notification_position', 'right')
                ON CONFLICT(key) DO NOTHING
                """
            )
            connection.executemany(
                """
                INSERT INTO devices (id, name, ip)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name = excluded.name, ip = excluded.ip
                """,
                [(d["id"], d["name"], d["ip"]) for d in self.devices],
            )

    def get_notification_position(self):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = 'notification_position'"
            ).fetchone()
            return row["value"] if row is not None else "right"

    def set_notification_position(self, position):
        if position not in ("left", "right"):
            raise ValueError("Notification position must be 'left' or 'right'")
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO app_settings (key, value)
                VALUES ('notification_position', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (position,),
            )

    def get_devices(self):
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id, name, ip, current_status, latency_ms, packet_loss, "
                "last_check, last_success, consecutive_failures "
                "FROM devices ORDER BY rowid"
            ).fetchall()
            rows_by_id = {row["id"]: dict(row) for row in rows}
            result = []
            for device in self.devices:
                item = rows_by_id.get(
                    device["id"],
                    {
                        "id": device["id"],
                        "name": device["name"],
                        "ip": device["ip"],
                        "current_status": "UNKNOWN",
                        "latency_ms": None,
                        "packet_loss": 0,
                        "last_check": None,
                        "last_success": None,
                        "consecutive_failures": 0,
                    },
                )
                item["name"] = device["name"]
                item["ip"] = device["ip"]
                item["category"] = device.get("category", "generico")
                result.append(item)
            return result

    def prune_measurements(self, device_id, keep_checks):
        if keep_checks < 1:
            raise ValueError("keep_checks must be at least one")
        with self.connect() as connection:
            connection.execute(
                """
                DELETE FROM measurements
                WHERE device_id = ? AND id < (
                    SELECT id FROM measurements WHERE device_id = ?
                    ORDER BY id DESC LIMIT 1 OFFSET ?
                )
                """,
                (device_id, device_id, keep_checks - 1),
            )

    def prune_events(self, retention_days):
        if retention_days < 1:
            raise ValueError("retention_days must be at least one")
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        cutoff_iso = cutoff.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        with self.connect() as connection:
            result = connection.execute(
                """
                DELETE FROM events
                WHERE ended_at IS NOT NULL AND started_at < ?
                """,
                (cutoff_iso,),
            )
            return result.rowcount
