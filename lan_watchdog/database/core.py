import os
import secrets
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
                    category TEXT NOT NULL DEFAULT 'generico',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
                    ping_enabled INTEGER NOT NULL DEFAULT 1
                        CHECK (ping_enabled IN (0, 1)),
                    ping_interval_seconds INTEGER NOT NULL DEFAULT 5
                        CHECK (ping_interval_seconds BETWEEN 1 AND 86400),
                    notifications_enabled INTEGER NOT NULL DEFAULT 1
                        CHECK (notifications_enabled IN (0, 1)),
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
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
                    created_at TEXT NOT NULL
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
            device_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(devices)")
            }
            if "category" not in device_columns:
                connection.execute(
                    "ALTER TABLE devices ADD COLUMN category TEXT NOT NULL "
                    "DEFAULT 'generico'"
                )
                connection.executemany(
                    "UPDATE devices SET category = ? WHERE id = ?",
                    [
                        (device.get("category", "generico"), device["id"])
                        for device in self.devices
                    ],
                )
            if "sort_order" not in device_columns:
                connection.execute(
                    "ALTER TABLE devices ADD COLUMN sort_order "
                    "INTEGER NOT NULL DEFAULT 0"
                )
                connection.execute(
                    "UPDATE devices SET sort_order = rowid - 1"
                )
            if "enabled" not in device_columns:
                connection.execute(
                    "ALTER TABLE devices ADD COLUMN enabled INTEGER NOT NULL "
                    "DEFAULT 1 CHECK (enabled IN (0, 1))"
                )
            if "ping_enabled" not in device_columns:
                connection.execute(
                    "ALTER TABLE devices ADD COLUMN ping_enabled INTEGER NOT NULL "
                    "DEFAULT 1 CHECK (ping_enabled IN (0, 1))"
                )
            if "ping_interval_seconds" not in device_columns:
                connection.execute(
                    "ALTER TABLE devices ADD COLUMN ping_interval_seconds "
                    "INTEGER NOT NULL DEFAULT 5 "
                    "CHECK (ping_interval_seconds BETWEEN 1 AND 86400)"
                )
                connection.execute(
                    "UPDATE devices SET ping_interval_seconds = ?",
                    (Config.MONITOR_INTERVAL_SECONDS,),
                )
            if "notifications_enabled" not in device_columns:
                connection.execute(
                    "ALTER TABLE devices ADD COLUMN notifications_enabled "
                    "INTEGER NOT NULL DEFAULT 1 CHECK (notifications_enabled IN (0, 1))"
                )
            connection.execute(
                """
                INSERT INTO app_settings (key, value)
                VALUES ('notification_position', 'right')
                ON CONFLICT(key) DO NOTHING
                """
            )
            has_devices = connection.execute(
                "SELECT 1 FROM devices LIMIT 1"
            ).fetchone()
            if not has_devices:
                connection.executemany(
                    """
                    INSERT INTO devices
                        (id, name, ip, category, ping_interval_seconds, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            d["id"],
                            d["name"],
                            d["ip"],
                            d.get("category", "generico"),
                            Config.MONITOR_INTERVAL_SECONDS,
                            sort_order,
                        )
                        for sort_order, d in enumerate(self.devices)
                    ],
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
                "SELECT id, name, ip, category, ping_enabled, "
                "ping_interval_seconds, notifications_enabled, "
                "CASE WHEN ping_enabled = 1 THEN current_status ELSE 'UNKNOWN' END "
                "AS current_status, latency_ms, packet_loss, last_check, last_success, "
                "consecutive_failures "
                "FROM devices WHERE enabled = 1 ORDER BY sort_order, rowid"
            ).fetchall()
            result = [dict(row) for row in rows]
            for item in result:
                item["ping_enabled"] = bool(item["ping_enabled"])
                item["notifications_enabled"] = bool(item["notifications_enabled"])
            return result

    def get_device_configs(self, include_inactive=False):
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id, name, ip, category, sort_order, enabled, ping_enabled, "
                "ping_interval_seconds, notifications_enabled FROM devices "
                + ("" if include_inactive else "WHERE enabled = 1 ")
                + "ORDER BY sort_order, rowid"
            ).fetchall()
            result = [dict(row) for row in rows]
            for item in result:
                item["active"] = bool(item.pop("enabled"))
                item["ping_enabled"] = bool(item["ping_enabled"])
                item["notifications_enabled"] = bool(item["notifications_enabled"])
            return result

    def save_device(
        self,
        device_id,
        name,
        ip,
        category,
        active=True,
        ping_enabled=True,
        ping_interval_seconds=None,
        notifications_enabled=True,
    ):
        if ping_interval_seconds is None:
            ping_interval_seconds = Config.MONITOR_INTERVAL_SECONDS
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO devices
                    (id, name, ip, category, enabled, ping_enabled,
                    ping_interval_seconds, notifications_enabled, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?,
                COALESCE((SELECT MAX(sort_order) + 1 FROM devices), 0))
                ON CONFLICT(id) DO UPDATE SET name = excluded.name, ip = excluded.ip,
                    category = excluded.category, enabled = excluded.enabled,
                    ping_enabled = excluded.ping_enabled,
                    ping_interval_seconds = excluded.ping_interval_seconds,
                    notifications_enabled = excluded.notifications_enabled
                """,
                (
                    device_id,
                    name,
                    ip,
                    category,
                    int(active),
                    int(ping_enabled),
                    ping_interval_seconds,
                    int(notifications_enabled),
                ),
            )

    def replace_device_configs(self, devices, notification_position):
        if notification_position not in ("left", "right"):
            raise ValueError("Notification position must be 'left' or 'right'")
        with self.connect() as connection:
            existing_ids = [
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM devices ORDER BY sort_order, rowid"
                )
            ]
            connection.execute("UPDATE devices SET enabled = 0")
            for sort_order, device in enumerate(devices):
                connection.execute(
                    """
                    INSERT INTO devices
                        (id, name, ip, category, enabled, ping_enabled,
                        ping_interval_seconds, notifications_enabled, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET name = excluded.name,
                        ip = excluded.ip, category = excluded.category,
                        enabled = excluded.enabled, ping_enabled = excluded.ping_enabled,
                        ping_interval_seconds = excluded.ping_interval_seconds,
                        notifications_enabled = excluded.notifications_enabled,
                        sort_order = excluded.sort_order
                    """,
                    (
                        device["id"],
                        device["name"],
                        device["ip"],
                        device["category"],
                        int(device["active"]),
                        int(device["ping_enabled"]),
                        device["ping_interval_seconds"],
                        int(device["notifications_enabled"]),
                        sort_order,
                    ),
                )
            ordered_ids = [device["id"] for device in devices]
            ordered_id_set = set(ordered_ids)
            ordered_ids.extend(
                device_id
                for device_id in existing_ids
                if device_id not in ordered_id_set
            )
            connection.executemany(
                "UPDATE devices SET sort_order = ? WHERE id = ?",
                [
                    (sort_order, device_id)
                    for sort_order, device_id in enumerate(ordered_ids)
                ],
            )
            connection.execute(
                """
                INSERT INTO app_settings (key, value)
                VALUES ('notification_position', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (notification_position,),
            )

    def reorder_devices(self, device_ids):
        if not isinstance(device_ids, list) or any(
            not isinstance(device_id, str) for device_id in device_ids
        ):
            raise ValueError("Device order must be a list of device IDs")
        if len(device_ids) != len(set(device_ids)):
            raise ValueError("Device order contains duplicate IDs")
        with self.connect() as connection:
            existing_ids = {
                row["id"] for row in connection.execute("SELECT id FROM devices")
            }
            if len(device_ids) != len(existing_ids) or set(device_ids) != existing_ids:
                raise ValueError("Device order must include every configured device")
            connection.executemany(
                "UPDATE devices SET sort_order = ? WHERE id = ?",
                [
                    (sort_order, device_id)
                    for sort_order, device_id in enumerate(device_ids)
                ],
            )

    def disable_device(self, device_id):
        with self.connect() as connection:
            result = connection.execute(
                "UPDATE devices SET enabled = 0 WHERE id = ? AND enabled = 1",
                (device_id,),
            )
            return result.rowcount > 0

    def get_session_secret(self):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = 'session_secret'"
            ).fetchone()
            if row:
                return row["value"]
            secret = secrets.token_hex(32)
            connection.execute(
                "INSERT INTO app_settings (key, value) VALUES ('session_secret', ?)",
                (secret,),
            )
            return secret

    def get_users(self):
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id, username, is_admin, created_at FROM users ORDER BY id"
            ).fetchall()
            return [dict(row) for row in rows]

    def get_user_by_username(self, username):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id, username, password_hash, is_admin FROM users "
                "WHERE username = ? COLLATE NOCASE",
                (username,),
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id, username, is_admin FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def update_user_password(self, user_id, password_hash):
        with self.connect() as connection:
            result = connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )
            return result.rowcount > 0

    def create_user(self, username, password_hash, is_admin=False):
        with self.connect() as connection:
            is_first_user = connection.execute(
                "SELECT 1 FROM users LIMIT 1"
            ).fetchone() is None
            cursor = connection.execute(
                "INSERT INTO users (username, password_hash, is_admin, created_at) "
                "VALUES (?, ?, ?, ?)",
                (username, password_hash, int(is_admin or is_first_user), utc_now()),
            )
            return cursor.lastrowid, is_first_user

    def delete_user(self, user_id):
        with self.connect() as connection:
            result = connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
            return result.rowcount > 0

    def user_count(self):
        with self.connect() as connection:
            return connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]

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
