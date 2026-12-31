import subprocess
import unittest
from unittest.mock import patch

from lan_watchdog import link_test


class LinkTestTests(unittest.TestCase):
    def test_ping_test_returns_bounded_latency_samples_and_loss(self):
        output = "\n".join(
            (
                "64 bytes from 192.168.1.20: icmp_seq=1 ttl=64 time=1.2 ms",
                "64 bytes from 192.168.1.20: icmp_seq=2 ttl=64 time=1.4 ms",
                "64 bytes from 192.168.1.20: icmp_seq=4 ttl=64 time=1.6 ms",
                "64 bytes from 192.168.1.20: icmp_seq=5 ttl=64 time=1.8 ms",
                "64 bytes from 192.168.1.20: icmp_seq=7 ttl=64 time=2.0 ms",
                "64 bytes from 192.168.1.20: icmp_seq=8 ttl=64 time=2.2 ms",
            )
        )
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout=output,
            stderr="",
        )
        with patch.object(link_test.os, "name", "posix"), \
                patch.object(
                    link_test.subprocess, "run", return_value=completed
                ) as run:
            result = link_test.run_packet_loss_test("192.168.1.20")

        self.assertEqual(run.call_args.args[0][:5], ["ping", "-n", "-c", "8", "-i"])
        self.assertEqual(run.call_args.kwargs["timeout"], 7)
        self.assertFalse(run.call_args.kwargs.get("shell", False))
        self.assertEqual(result["sample_count"], 8)
        self.assertEqual(result["received_count"], 6)
        self.assertEqual(result["packet_loss_percent"], 25)
        self.assertEqual(result["average_latency_ms"], 1.7)
        self.assertIsNone(result["samples"][2]["latency_ms"])

    def test_windows_ping_output_is_also_parsed(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout=(
                "Reply from 192.168.1.20: bytes=1024 time=2ms TTL=64\n"
                "Request timed out.\n"
                "Reply from 192.168.1.20: bytes=1024 time<1ms TTL=64\n"
            ),
            stderr="",
        )
        with patch.object(link_test.os, "name", "nt"), \
                patch.object(link_test.subprocess, "run", return_value=completed):
            result = link_test.run_packet_loss_test("192.168.1.20")

        self.assertEqual(result["received_count"], 2)
        self.assertEqual(result["packet_loss_percent"], 75)
        self.assertEqual(result["samples"][1]["latency_ms"], None)

    def test_ping_timeout_returns_partial_samples(self):
        partial_output = (
            b"64 bytes from 192.168.1.20: icmp_seq=1 ttl=64 time=1.2 ms"
        )
        with patch.object(link_test.os, "name", "posix"), \
                patch.object(
                    link_test.subprocess,
                    "run",
                    side_effect=subprocess.TimeoutExpired(
                        ["ping"], 7, output=partial_output
                    ),
                ):
            result = link_test.run_packet_loss_test("192.168.1.20")

        self.assertTrue(result["available"])
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["received_count"], 1)
        self.assertEqual(result["packet_loss_percent"], 87.5)

    def test_single_ping_sample_supports_live_measurements(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="",
        )
        with patch.object(link_test.os, "name", "posix"), patch.object(
            link_test.subprocess, "run", return_value=completed
        ) as run:
            result = link_test.run_packet_loss_test(
                "192.168.1.20", sample_count=1
            )

        self.assertEqual(run.call_args.args[0][:4], ["ping", "-n", "-c", "1"])
        self.assertEqual(run.call_args.kwargs["timeout"], 3)
        self.assertEqual(result["sample_count"], 1)
        self.assertEqual(result["received_count"], 0)
        self.assertEqual(result["packet_loss_percent"], 100)
        self.assertIsNone(result["samples"][0]["latency_ms"])

    def test_link_test_runs_only_ping_statistics(self):
        packet_loss = {
            "available": True,
            "sample_count": 1,
            "received_count": 1,
            "packet_loss_percent": 0.0,
            "average_latency_ms": 1.2,
            "minimum_latency_ms": 1.0,
            "maximum_latency_ms": 1.4,
            "samples": [{"sequence": 1, "latency_ms": 1.2}],
            "timed_out": False,
        }
        with patch.object(
            link_test, "run_packet_loss_test", return_value=packet_loss
        ) as ping_test:
            result = link_test.run_link_test("192.168.1.20")

        self.assertEqual(result, {"packet_loss": packet_loss})
        ping_test.assert_called_once_with("192.168.1.20", sample_count=1)


if __name__ == "__main__":
    unittest.main()
