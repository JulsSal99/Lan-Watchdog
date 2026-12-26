from .core import parse_timestamp, utc_now
from config import Config


class DatabaseChecks:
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
