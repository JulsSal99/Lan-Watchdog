import math
from datetime import datetime, timezone


class DatabaseEvents:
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
