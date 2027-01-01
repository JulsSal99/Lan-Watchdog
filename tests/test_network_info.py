import json
import unittest

from lan_watchdog.network_info import (
    _parse_linux_addresses,
    _parse_linux_neighbors,
    _parse_windows_neighbors,
)


class NetworkInfoTests(unittest.TestCase):
    def test_linux_addresses_and_neighbor_cache_are_parsed(self):
        interfaces = _parse_linux_addresses(
            json.dumps(
                [
                    {
                        "ifname": "lo",
                        "addr_info": [
                            {"family": "inet", "local": "127.0.0.1", "prefixlen": 8}
                        ],
                    },
                    {
                        "ifname": "eth0",
                        "addr_info": [
                            {"family": "inet", "local": "192.168.1.10", "prefixlen": 24}
                        ],
                    },
                ]
            )
        )
        neighbors = _parse_linux_neighbors(
            json.dumps(
                [
                    {
                        "dst": "192.168.1.1",
                        "lladdr": "aa:bb:cc:dd:ee:ff",
                        "dev": "eth0",
                        "state": ["REACHABLE"],
                    },
                    {"dst": "192.168.1.2", "state": ["INCOMPLETE"], "dev": "eth0"},
                ]
            )
        )

        self.assertEqual(interfaces[0]["network"], "192.168.1.0/24")
        self.assertEqual(interfaces[0]["name"], "eth0")
        self.assertEqual(len(neighbors), 1)
        self.assertEqual(neighbors[0]["mac_address"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(neighbors[0]["state"], "REACHABLE")

    def test_windows_arp_parser_associates_interface_and_skips_invalid_rows(self):
        neighbors = _parse_windows_neighbors(
            "Interface: 192.168.1.10 --- 0x7\n"
            "  192.168.1.1 aa-bb-cc-dd-ee-ff dynamic\n"
            "  192.168.1.2                 invalid dynamic\n"
        )

        self.assertEqual(len(neighbors), 1)
        self.assertEqual(neighbors[0]["interface"], "192.168.1.10")
        self.assertEqual(neighbors[0]["mac_address"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(neighbors[0]["state"], "DYNAMIC")


if __name__ == "__main__":
    unittest.main()
