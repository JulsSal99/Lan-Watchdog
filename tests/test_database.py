import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from lan_watchdog.database import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "test.db")
        self.devices = [{"id": "target", "name": "Target", "ip": "192.0.2.1"}]
        self.database = Database(self.database_path, self.devices)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_initialization_creates_schema_and_unknown_device(self):
        self.assertTrue(self.database.path.startswith(self.temp_dir.name))
        with self.database.connect() as connection:
            tables = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            self.assertTrue({"devices", "measurements", "events"} <= tables)
            self.assertIn("app_settings", tables)

        devices = self.database.get_devices()
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["current_status"], "UNKNOWN")
        self.assertIsNone(devices[0]["last_check"])

    def test_database_creates_missing_parent_directories(self):
        nested_directory = os.path.join(self.temp_dir.name, "not-created", "nested")
        database_path = os.path.join(nested_directory, "watchdog.db")
        self.assertFalse(os.path.exists(nested_directory))

        Database(database_path, self.devices)

        self.assertTrue(os.path.isdir(nested_directory))
        self.assertTrue(os.path.isfile(database_path))

    def test_device_category_is_exposed_by_database(self):
        self.devices[0]["category"] = "laptop"
        database = Database(
            os.path.join(self.temp_dir.name, "category.db"), self.devices
        )

        device = database.get_devices()[0]

        self.assertEqual(device["category"], "laptop")

    def test_notification_position_defaults_and_persists(self):
        self.assertEqual(self.database.get_notification_position(), "right")

        self.database.set_notification_position("left")

        restarted_database = Database(self.database_path, self.devices)
        self.assertEqual(restarted_database.get_notification_position(), "left")

    def test_notification_position_rejects_unknown_values(self):
        with self.assertRaises(ValueError):
            self.database.set_notification_position("top")

    def test_get_devices_returns_only_configured_devices_in_config_order(self):
        devices = [
            {"id": "first", "name": "First", "ip": "192.0.2.1", "category": "pc"},
            {"id": "second", "name": "Second", "ip": "192.0.2.2", "category": "server"},
            {"id": "third", "name": "Third", "ip": "192.0.2.3", "category": "generico"},
        ]
        database = Database(
            os.path.join(self.temp_dir.name, "ordered.db"), devices
        )

        self.assertEqual(
            [device["id"] for device in database.get_devices()],
            ["first", "second", "third"],
        )

    def test_device_order_persists_and_controls_dashboard_and_settings_queries(self):
        devices = [
            {"id": "first", "name": "First", "ip": "192.0.2.1"},
            {"id": "second", "name": "Second", "ip": "192.0.2.2"},
            {"id": "third", "name": "Third", "ip": "192.0.2.3"},
        ]
        path = os.path.join(self.temp_dir.name, "ordered.db")
        database = Database(path, devices)

        database.reorder_devices(["third", "first", "second"])

        expected = ["third", "first", "second"]
        self.assertEqual(
            [device["id"] for device in database.get_devices()], expected
        )
        self.assertEqual(
            [device["id"] for device in database.get_device_configs()],
            expected,
        )
        self.assertEqual(
            [device["sort_order"] for device in database.get_device_configs()],
            [0, 1, 2],
        )
        restarted = Database(path, devices)
        self.assertEqual(
            [device["id"] for device in restarted.get_devices()], expected
        )

    def test_device_order_rejects_missing_or_duplicate_ids(self):
        initial = [device["id"] for device in self.database.get_device_configs()]

        with self.assertRaises(ValueError):
            self.database.reorder_devices(initial[:-1])
        with self.assertRaises(ValueError):
            self.database.reorder_devices([initial[0], initial[0]])

        self.assertEqual(
            [device["id"] for device in self.database.get_device_configs()],
            initial,
        )

    def test_new_devices_append_after_existing_database_order(self):
        self.database.reorder_devices(["target"])
        self.database.save_device("new-host", "New host", "192.0.2.2", "pc")

        devices = self.database.get_device_configs()

        self.assertEqual([device["id"] for device in devices], ["target", "new-host"])
        self.assertEqual([device["sort_order"] for device in devices], [0, 1])

    def test_old_database_migration_preserves_existing_row_order(self):
        path = os.path.join(self.temp_dir.name, "legacy.db")
        with sqlite3.connect(path) as connection:
            connection.execute(
                """
                CREATE TABLE devices (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    ip TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'generico',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    ping_enabled INTEGER NOT NULL DEFAULT 1,
                    ping_interval_seconds INTEGER NOT NULL DEFAULT 5,
                    notifications_enabled INTEGER NOT NULL DEFAULT 1,
                    current_status TEXT NOT NULL DEFAULT 'UNKNOWN',
                    latency_ms REAL,
                    packet_loss REAL NOT NULL DEFAULT 0,
                    last_check TEXT,
                    last_success TEXT,
                    consecutive_failures INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT
                )
                """
            )
            connection.executemany(
                "INSERT INTO devices (id, name, ip) VALUES (?, ?, ?)",
                [
                    ("first", "First", "192.0.2.1"),
                    ("second", "Second", "192.0.2.2"),
                ],
            )
        connection.close()

        migrated = Database(path, [])

        self.assertEqual(
            [device["id"] for device in migrated.get_device_configs()],
            ["first", "second"],
        )
        self.assertEqual(
            [device["sort_order"] for device in migrated.get_device_configs()],
            [0, 1],
        )

    def test_device_settings_survive_reinitialization_without_overwriting_history(self):
        self.database.save_device("target", "Office PC", "192.0.2.9", "pc")

        restarted = Database(
            self.database_path,
            [{"id": "target", "name": "Target", "ip": "192.0.2.1"}],
        )

        self.assertEqual(
            restarted.get_device_configs(),
            [
                {
                    "id": "target",
                    "name": "Office PC",
                    "ip": "192.0.2.9",
                    "category": "pc",
                    "sort_order": 0,
                    "active": True,
                    "ping_enabled": True,
                    "ping_interval_seconds": 5,
                    "notifications_enabled": True,
                }
            ],
        )

    def test_disabling_device_hides_it_but_keeps_historical_events(self):
        self.database.record_check("target", False, None, 2, 2)

        self.assertTrue(self.database.disable_device("target"))

        self.assertEqual(self.database.get_devices(), [])
        self.assertEqual(self.database.get_events()["total"], 1)

    def test_uptime_counts_only_observed_up_and_down_intervals(self):
        start = datetime.now(timezone.utc) - timedelta(minutes=1)
        end = start + timedelta(seconds=20)
        timestamps = [
            start,
            start + timedelta(seconds=5),
            start + timedelta(seconds=10),
            start + timedelta(seconds=15),
        ]
        statuses = ["UP", "DOWN", "UNKNOWN", "UP"]
        with self.database.connect() as connection:
            connection.executemany(
                """
                INSERT INTO measurements
                    (device_id, timestamp, status, latency_ms, packet_loss, success)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        "target",
                        timestamp.isoformat(timespec="milliseconds").replace(
                            "+00:00", "Z"
                        ),
                        status,
                        1.0 if status == "UP" else None,
                        0.0 if status == "UP" else 100.0,
                        1 if status == "UP" else 0,
                    )
                    for timestamp, status in zip(timestamps, statuses)
                ],
            )

        uptime = self.database.get_uptime("target", start, end)
        self.assertAlmostEqual(uptime["observed_seconds"], 15, delta=0.02)
        self.assertAlmostEqual(uptime["up_seconds"], 10, delta=0.02)

    def test_event_pruning_removes_old_closed_events_but_keeps_open_events(self):
        now = datetime.now(timezone.utc)
        old_start = (now - timedelta(days=100)).isoformat().replace("+00:00", "Z")
        old_end = (now - timedelta(days=99)).isoformat().replace("+00:00", "Z")
        recent_start = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
        with self.database.connect() as connection:
            connection.executemany(
                """
                INSERT INTO events
                    (device_id, event_type, started_at, ended_at, duration_seconds)
                VALUES ('target', ?, ?, ?, 60)
                """,
                [
                    ("DOWN", old_start, old_end),
                    ("UP", old_start, old_end),
                    ("DOWN", old_start, None),
                    ("DOWN", recent_start, recent_start),
                ],
            )

        deleted = self.database.prune_events(retention_days=90)

        self.assertEqual(deleted, 2)
        with self.database.connect() as connection:
            remaining = connection.execute(
                "SELECT event_type, started_at, ended_at FROM events ORDER BY id"
            ).fetchall()
        self.assertEqual(len(remaining), 2)
        self.assertIsNone(remaining[0]["ended_at"])
        self.assertEqual(remaining[1]["started_at"], recent_start)


if __name__ == "__main__":
    unittest.main()
