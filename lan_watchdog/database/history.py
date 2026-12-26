import math
from datetime import datetime, timezone

from config import Config


class DatabaseHistory:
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
