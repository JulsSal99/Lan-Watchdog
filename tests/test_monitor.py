import os
import tempfile
import unittest
from unittest.mock import patch

from lan_watchdog.database import Database
from lan_watchdog.monitor import NetworkMonitor


class MonitorTransitionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "monitor.db")
        self.devices = [{"id": "target", "name": "Target", "ip": "192.0.2.1"}]
        self.database = Database(self.database_path, self.devices)
        self.monitor = NetworkMonitor(self.database, self.devices)

    def tearDown(self):
        self.temp_dir.cleanup()

    def check_with_results(self, results):
        with patch("lan_watchdog.monitor.ping_host", side_effect=results):
            for _ in results:
                self.monitor._check_device(self.devices[0])

    def events(self):
        return self.database.get_events(period_seconds=None, per_page=20)["events"]

    def test_unknown_transitions_to_up_after_valid_ping(self):
        self.check_with_results([0.42])
        device = self.database.get_devices()[0]
        self.assertEqual(device["current_status"], "UP")
        self.assertEqual(device["consecutive_failures"], 0)
        self.assertIsNotNone(device["last_success"])
        self.assertEqual(self.events(), [])

    def test_paused_monitor_does_not_send_ping_or_record_check(self):
        self.monitor.set_enabled(False)
        with patch("lan_watchdog.monitor.ping_host") as ping:
            self.monitor._check_device(self.devices[0])

        ping.assert_not_called()
        self.assertIsNone(self.database.get_devices()[0]["last_check"])

    def test_device_with_ping_disabled_is_skipped_by_dynamic_monitor(self):
        self.database.save_device(
            "target",
            "Target",
            "192.0.2.1",
            "pc",
            ping_enabled=False,
        )
        monitor = NetworkMonitor(self.database)
        with patch.object(
            monitor._stop, "wait", side_effect=lambda _delay: monitor._stop.set()
        ), patch.object(monitor, "_check_device") as check_device:
            monitor._run()

        check_device.assert_not_called()

    def test_single_failed_ping_does_not_create_down_event(self):
        self.check_with_results([0.42, None])
        device = self.database.get_devices()[0]
        self.assertEqual(device["current_status"], "UP")
        self.assertEqual(device["consecutive_failures"], 1)
        self.assertFalse(any(event["event_type"] == "DOWN" for event in self.events()))

    def test_two_consecutive_failures_create_only_one_down_event(self):
        self.check_with_results([0.42, None, None, None])
        device = self.database.get_devices()[0]
        down_events = [
            event for event in self.events() if event["event_type"] == "DOWN"
        ]
        self.assertEqual(device["current_status"], "DOWN")
        self.assertEqual(device["consecutive_failures"], 3)
        self.assertEqual(len(down_events), 1)
        self.assertIsNone(down_events[0]["ended_at"])

    def test_persistent_failure_logs_only_the_down_transition(self):
        with self.assertLogs("lan_watchdog.monitor", level="WARNING") as captured:
            self.check_with_results([0.42, None, None, None])

        self.assertEqual(len(captured.records), 1)
        self.assertIn("is DOWN", captured.records[0].getMessage())

    def test_success_after_restart_closes_down_and_records_up(self):
        self.check_with_results([0.42, None, None])
        restarted_database = Database(self.database_path, self.devices)
        restarted_monitor = NetworkMonitor(restarted_database, self.devices)
        with patch("lan_watchdog.monitor.ping_host", return_value=1.25):
            restarted_monitor._check_device(self.devices[0])

        events = restarted_database.get_events(period_seconds=None, per_page=20)[
            "events"
        ]
        down_events = [event for event in events if event["event_type"] == "DOWN"]
        up_events = [event for event in events if event["event_type"] == "UP"]
        self.assertEqual(len(down_events), 1)
        self.assertIsNotNone(down_events[0]["ended_at"])
        self.assertGreaterEqual(down_events[0]["duration_seconds"], 0)
        self.assertEqual(len(up_events), 1)
        self.assertEqual(restarted_database.get_devices()[0]["current_status"], "UP")


if __name__ == "__main__":
    unittest.main()
