import math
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


class Database:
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
            connection.executemany(
                """
                INSERT INTO devices (id, name, ip)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name = excluded.name, ip = excluded.ip
                """,
                [(d["id"], d["name"], d["ip"]) for d in self.devices],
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

    def record_check(self, device_id, success, latency_ms, failures, down_threshold):
        checked_at = utc_now()
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            device = connection.execute(
                "SELECT current_status FROM devices WHERE id = ?", (device_id,)
            ).fetchone()
            if device is None:
                raise ValueError("Unknown monitored device")

            previous_status = device["current_status"]
            status = previous_status
            if success:
                status = "UP"
            elif failures >= down_threshold:
                status = "DOWN"

            connection.execute(
                """
                INSERT INTO measurements
                    (device_id, timestamp, status, latency_ms, packet_loss, success)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    device_id,
                    checked_at,
                    status,
                    latency_ms if success else None,
                    0.0 if success else 100.0,
                    1 if success else 0,
                ),
            )
            loss_row = connection.execute(
                """
                SELECT AVG(packet_loss) AS loss FROM (
                    SELECT packet_loss FROM measurements
                    WHERE device_id = ? ORDER BY id DESC LIMIT ?
                )
                """,
                (device_id, Config.PACKET_LOSS_WINDOW_CHECKS),
            ).fetchone()
            packet_loss = round(float(loss_row["loss"] or 0.0), 2)

            connection.execute(
                """
                UPDATE devices SET current_status = ?, latency_ms = ?, packet_loss = ?,
                    last_check = ?, last_success = CASE WHEN ? = 1
                        THEN ? ELSE last_success END,
                    consecutive_failures = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    latency_ms if success else None,
                    packet_loss,
                    checked_at,
                    1 if success else 0,
                    checked_at,
                    failures,
                    checked_at,
                    device_id,
                ),
            )

            if status == "DOWN" and previous_status != "DOWN":
                connection.execute(
                    """
                    INSERT INTO events (device_id, event_type, started_at)
                    VALUES (?, 'DOWN', ?)
                    """,
                    (device_id, checked_at),
                )
            elif success and previous_status == "DOWN":
                open_event = connection.execute(
                    """
                    SELECT id, started_at FROM events
                    WHERE device_id = ? AND event_type = 'DOWN' AND ended_at IS NULL
                    """,
                    (device_id,),
                ).fetchone()
                if open_event is not None:
                    duration = max(
                        0.0,
                        (
                            parse_timestamp(checked_at)
                            - parse_timestamp(open_event["started_at"])
                        ).total_seconds(),
                    )
                    connection.execute(
                        "UPDATE events SET ended_at = ?, duration_seconds = ? WHERE id = ?",
                        (checked_at, duration, open_event["id"]),
                    )
                connection.execute(
                    """
                    INSERT INTO events
                        (device_id, event_type, started_at, ended_at, duration_seconds)
                    VALUES (?, 'UP', ?, ?, 0)
                    """,
                    (device_id, checked_at, checked_at),
                )
            return {
                "status": status,
                "packet_loss": packet_loss,
                "last_check": checked_at,
                "last_success": checked_at if success else None,
            }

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
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days))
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

    def get_history(self, range_seconds, max_points):
        end = datetime.now(timezone.utc)
        start = end.timestamp() - range_seconds
        bucket_seconds = max(
            Config.MONITOR_INTERVAL_SECONDS,
            int(math.ceil(range_seconds / max_points)),
        )
        start_iso = datetime.fromtimestamp(start, timezone.utc).isoformat(
            timespec="milliseconds"
        ).replace("+00:00", "Z")
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT device_id,
                    CAST((CAST(strftime('%s', timestamp) AS INTEGER) - ?) / ? AS INTEGER)
                        AS bucket,
                    MIN(timestamp) AS timestamp,
                    AVG(CASE WHEN success = 1 THEN latency_ms END) AS latency_ms,
                    AVG(packet_loss) AS packet_loss,
                    CASE
                        WHEN SUM(CASE WHEN status = 'DOWN' THEN 1 ELSE 0 END) > 0
                            THEN 'DOWN'
                        WHEN SUM(CASE WHEN status = 'UP' THEN 1 ELSE 0 END) > 0
                            THEN 'UP'
                        ELSE 'UNKNOWN'
                    END AS status
                FROM measurements
                WHERE timestamp >= ?
                GROUP BY device_id, bucket
                ORDER BY bucket, device_id
                """,
                (int(start), bucket_seconds, start_iso),
            ).fetchall()
        return {
            "range_seconds": range_seconds,
            "bucket_seconds": bucket_seconds,
            "series": [dict(row) for row in rows],
        }

    def get_events(self, device_id=None, period_seconds=None, page=1, per_page=20):
        conditions = []
        params = []
        if device_id:
            conditions.append("e.device_id = ?")
            params.append(device_id)
        if period_seconds is not None:
            since = datetime.fromtimestamp(
                datetime.now(timezone.utc).timestamp() - period_seconds, timezone.utc
            ).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            conditions.append("e.started_at >= ?")
            params.append(since)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        with self.connect() as connection:
            total = connection.execute(
                "SELECT COUNT(*) FROM events e" + where, params
            ).fetchone()[0]
            rows = connection.execute(
                """
                SELECT e.id, e.device_id, d.name AS device_name, d.ip,
                    e.event_type, e.started_at, e.ended_at, e.duration_seconds
                FROM events e JOIN devices d ON d.id = e.device_id
                """
                + where
                + " ORDER BY e.started_at DESC, e.id DESC LIMIT ? OFFSET ?",
                params + [per_page, (page - 1) * per_page],
            ).fetchall()
        return {
            "events": [dict(row) for row in rows],
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": int(math.ceil(total / per_page)) if total else 0,
        }

    def get_export_batch(self, before_id, limit=500):
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT e.id, d.name AS device_name, d.ip, e.event_type,
                    e.started_at, e.ended_at, e.duration_seconds
                FROM events e JOIN devices d ON d.id = e.device_id
                WHERE e.id < ? ORDER BY e.id DESC LIMIT ?
                """,
                (before_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_last_event(self):
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT e.device_id, d.name AS device_name, e.event_type,
                    e.started_at, e.ended_at, e.duration_seconds
                FROM events e JOIN devices d ON d.id = e.device_id
                ORDER BY e.started_at DESC, e.id DESC LIMIT 1
                """
            ).fetchone()
            return dict(row) if row else None

    def get_uptime(self, device_id, start, end):
        start_iso = start.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        end_iso = end.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        start_epoch = start.timestamp()
        end_epoch = end.timestamp()
        with self.connect() as connection:
            row = connection.execute(
                """
                WITH samples AS (
                    SELECT timestamp, status FROM measurements
                    WHERE device_id = ? AND timestamp >= ? AND timestamp < ?
                    UNION ALL
                    SELECT timestamp, status FROM measurements
                    WHERE id = (
                        SELECT id FROM measurements
                        WHERE device_id = ? AND timestamp < ?
                        ORDER BY timestamp DESC LIMIT 1
                    )
                ),
                segments AS (
                    SELECT timestamp, status,
                        LEAD(timestamp) OVER (ORDER BY timestamp) AS next_timestamp
                    FROM samples
                ),
                durations AS (
                    SELECT status,
                        MAX(0.0,
                            MIN(
                                COALESCE((julianday(next_timestamp) - 2440587.5) * 86400.0, ?),
                                (julianday(timestamp) - 2440587.5) * 86400.0 + ?,
                                ?
                            ) - MAX((julianday(timestamp) - 2440587.5) * 86400.0, ?)
                        ) AS seconds
                    FROM segments
                )
                SELECT COALESCE(
                        SUM(CASE WHEN status IN ('UP', 'DOWN') THEN seconds ELSE 0 END),
                        0
                    ) AS observed_seconds,
                    COALESCE(SUM(CASE WHEN status = 'UP' THEN seconds ELSE 0 END), 0)
                        AS up_seconds
                FROM durations
                """,
                (
                    device_id,
                    start_iso,
                    end_iso,
                    device_id,
                    start_iso,
                    end_epoch,
                    Config.MONITOR_INTERVAL_SECONDS,
                    end_epoch,
                    start_epoch,
                ),
            ).fetchone()
            return {
                "observed_seconds": float(row["observed_seconds"]),
                "up_seconds": float(row["up_seconds"]),
            }

    def count_down_events(self, start, end):
        with self.connect() as connection:
            return connection.execute(
                """
                SELECT COUNT(*) FROM events
                WHERE event_type = 'DOWN' AND started_at >= ? AND started_at < ?
                """,
                (
                    start.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    end.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                ),
            ).fetchone()[0]