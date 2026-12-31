import subprocess
import unittest
from unittest.mock import patch

from lan_watchdog import traceroute


class TracerouteTests(unittest.TestCase):
    def test_linux_command_is_bounded_and_returns_output(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="1  192.168.1.1  1.2 ms",
            stderr="",
        )
        with patch.object(traceroute.os, "name", "posix"), \
                patch.object(
                    traceroute.shutil,
                    "which",
                    return_value="/usr/bin/traceroute",
                ), \
                patch.object(
                    traceroute.subprocess, "run", return_value=completed
                ) as run:
            result = traceroute.run_traceroute("192.168.1.20")

        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/traceroute", "-n", "-q", "1", "-m", "12", "-w", "1", "192.168.1.20"],
        )
        self.assertEqual(run.call_args.kwargs["timeout"], 18)
        self.assertFalse(run.call_args.kwargs.get("shell", False))
        self.assertEqual(result["output"], "1  192.168.1.1  1.2 ms")
        self.assertEqual(result["protocol"], "udp")
        self.assertFalse(result["timed_out"])

    def test_linux_command_selects_icmp_or_tcp_mode(self):
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        for protocol, flag in (("icmp", "-I"), ("tcp", "-T")):
            with self.subTest(protocol=protocol):
                with patch.object(traceroute.os, "name", "posix"), \
                        patch.object(
                            traceroute.shutil,
                            "which",
                            return_value="/usr/bin/traceroute",
                        ), \
                        patch.object(
                            traceroute.subprocess, "run", return_value=completed
                        ) as run:
                    result = traceroute.run_traceroute("192.168.1.20", protocol)

                self.assertEqual(run.call_args.args[0][1], flag)
                self.assertEqual(result["protocol"], protocol)

    def test_timeout_preserves_partial_output(self):
        with patch.object(traceroute.os, "name", "posix"), \
                patch.object(
                traceroute.shutil,
                "which",
                side_effect=["/usr/bin/traceroute"],
                ), \
                patch.object(
                traceroute.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(
                    ["traceroute"], 18, output=b"partial hop", stderr=b"warning"
                ),
                ):
            result = traceroute.run_traceroute("192.168.1.20")

        self.assertTrue(result["timed_out"])
        self.assertEqual(result["output"], "partial hop\nwarning")
        self.assertIsNone(result["exit_code"])

    def test_reports_when_no_traceroute_command_is_available(self):
        with patch.object(traceroute.os, "name", "posix"), \
                patch.object(
                    traceroute.shutil, "which", side_effect=[None, None]
                ):
            with self.assertRaises(traceroute.TracerouteUnavailable):
                traceroute.run_traceroute("192.168.1.20")

    def test_windows_supports_icmp_but_not_udp_or_tcp(self):
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        with patch.object(traceroute.os, "name", "nt"), \
                patch.object(
                    traceroute.shutil,
                    "which",
                    return_value=r"C:\Windows\System32\tracert.exe",
                ), \
                patch.object(
                    traceroute.subprocess, "run", return_value=completed
                ) as run:
            result = traceroute.run_traceroute("192.168.1.20", "icmp")

        self.assertEqual(run.call_args.args[0][0], r"C:\Windows\System32\tracert.exe")
        self.assertEqual(result["protocol"], "icmp")

        for protocol in ("udp", "tcp"):
            with self.subTest(protocol=protocol):
                with patch.object(traceroute.os, "name", "nt"), \
                        patch.object(traceroute.shutil, "which") as which:
                    with self.assertRaises(traceroute.TracerouteUnavailable):
                        traceroute.run_traceroute("192.168.1.20", protocol)
                which.assert_not_called()


if __name__ == "__main__":
    unittest.main()
