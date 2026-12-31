import subprocess
import unittest
from unittest.mock import patch

from lan_watchdog import device_info


class DeviceInfoTests(unittest.TestCase):
    def test_linux_neighbor_entry_returns_mac_interface_and_state(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=(
                "192.168.1.1 dev eth0 lladdr aa:bb:cc:dd:ee:ff REACHABLE\n"
            ),
            stderr="",
        )
        with patch.object(device_info.os, "name", "posix"), patch.object(
            device_info.shutil, "which", return_value="/usr/sbin/ip"
        ), patch.object(
            device_info.subprocess, "run", return_value=completed
        ) as run:
            result = device_info.get_neighbor_info("192.168.1.1")

        self.assertEqual(
            run.call_args.args[0],
            ["/usr/sbin/ip", "neigh", "show", "to", "192.168.1.1"],
        )
        self.assertEqual(result["mac_address"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(result["interface"], "eth0")
        self.assertEqual(result["state"], "REACHABLE")
        self.assertIsNone(result["note"])

    def test_windows_arp_entry_returns_mac_and_state(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=(
                "Interface: 192.168.1.10 --- 0x7\n"
                "  192.168.1.1          aa-bb-cc-dd-ee-ff     dynamic\n"
            ),
            stderr="",
        )
        with patch.object(device_info.os, "name", "nt"), patch.object(
            device_info.shutil, "which", return_value="C:\\Windows\\System32\\arp.exe"
        ), patch.object(device_info.subprocess, "run", return_value=completed):
            result = device_info.get_neighbor_info("192.168.1.1")

        self.assertEqual(result["mac_address"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(result["state"], "DYNAMIC")

    def test_missing_neighbor_returns_an_explanation(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="",
            stderr="",
        )
        with patch.object(device_info.os, "name", "posix"), patch.object(
            device_info.shutil, "which", return_value="/usr/sbin/ip"
        ), patch.object(device_info.subprocess, "run", return_value=completed):
            result = device_info.get_neighbor_info("192.168.1.20")

        self.assertIsNone(result["mac_address"])
        self.assertIn("cache di rete locale", result["note"])

    def test_missing_system_command_is_reported(self):
        with patch.object(device_info.os, "name", "posix"), patch.object(
            device_info.shutil, "which", return_value=None
        ):
            result = device_info.get_neighbor_info("192.168.1.20")

        self.assertIsNone(result["mac_address"])
        self.assertIn("non è disponibile", result["note"])


if __name__ == "__main__":
    unittest.main()
