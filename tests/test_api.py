import json
import os
import tempfile
import unittest
from unittest.mock import patch

from config import Config
from werkzeug.security import generate_password_hash

_APP_IMPORT_TEMP = tempfile.TemporaryDirectory()
Config.DATABASE_PATH = os.path.join(_APP_IMPORT_TEMP.name, "app-import.db")

import app as application
from lan_watchdog.database import Database
from lan_watchdog.monitor import NetworkMonitor
from lan_watchdog.traceroute import TracerouteUnavailable


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Database(
            os.path.join(self.temp_dir.name, "api.db"), Config.DEVICES
        )
        self.original_database = application.database
        self.original_monitor = application.monitor
        application.database = self.database
        application.monitor = NetworkMonitor(self.database, Config.DEVICES)
        self.database.create_user(
            "admin", generate_password_hash("test-password-123"), is_admin=True
        )
        self.client = application.app.test_client()
        login = self.client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "test-password-123"},
        )
        self.assertEqual(login.status_code, 200)

    def tearDown(self):
        application.database = self.original_database
        application.monitor = self.original_monitor
        self.temp_dir.cleanup()

    def test_required_api_endpoints_return_json(self):
        for path in (
            "/api/status",
            "/api/network",
            "/api/settings",
            "/api/history",
            "/api/events",
            "/api/summary",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "application/json")

        status = self.client.get("/api/status").get_json()
        self.assertEqual(status["notification_position"], "right")

    def test_device_details_runs_traceroute_for_configured_device(self):
        device = self.database.get_device_configs()[0]
        trace = {
            "command": "traceroute",
            "protocol": "udp",
            "output": "1  192.168.1.1  1.2 ms",
            "duration_seconds": 0.1,
            "timed_out": False,
            "exit_code": 0,
        }
        neighbor = {
            "mac_address": "AA:BB:CC:DD:EE:FF",
            "interface": "eth0",
            "state": "REACHABLE",
            "note": None,
        }
        with patch("app.run_traceroute", return_value=trace) as run_trace, patch(
            "app.get_neighbor_info", return_value=neighbor
        ) as get_neighbor:
            response = self.client.post(
                f"/api/devices/{device['id']}/details", json={"protocol": "udp"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["device"]["ip"], device["ip"])
        self.assertEqual(response.get_json()["neighbor"], neighbor)
        self.assertEqual(response.get_json()["traceroute"], trace)
        run_trace.assert_called_once_with(device["ip"], "udp")
        get_neighbor.assert_called_once_with(device["ip"])

    def test_device_details_rejects_unknown_device_without_running_traceroute(self):
        with patch("app.run_traceroute") as run_trace:
            response = self.client.post(
                "/api/devices/not-configured/details", json={"protocol": "udp"}
            )

        self.assertEqual(response.status_code, 404)
        run_trace.assert_not_called()

    def test_device_details_reports_unavailable_traceroute_command(self):
        device = self.database.get_device_configs()[0]
        with patch(
            "app.run_traceroute",
            side_effect=TracerouteUnavailable("Traceroute non disponibile."),
        ):
            response = self.client.post(
                f"/api/devices/{device['id']}/details", json={"protocol": "udp"}
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error"], "Traceroute non disponibile."
        )

    def test_device_details_requires_a_supported_protocol(self):
        device = self.database.get_device_configs()[0]
        with patch("app.run_traceroute") as run_trace:
            response = self.client.post(
                f"/api/devices/{device['id']}/details",
                json={"protocol": "-T; unexpected"},
            )

        self.assertEqual(response.status_code, 400)
        run_trace.assert_not_called()

    def test_device_details_forwards_icmp_and_tcp_modes(self):
        device = self.database.get_device_configs()[0]
        trace = {
            "command": "traceroute",
            "protocol": "icmp",
            "output": "",
            "duration_seconds": 0.1,
            "timed_out": False,
            "exit_code": 0,
        }
        for protocol in ("icmp", "tcp"):
            with self.subTest(protocol=protocol):
                trace["protocol"] = protocol
                with patch(
                    "app.run_traceroute", return_value=trace
                ) as run_trace, patch(
                    "app.get_neighbor_info",
                    return_value={
                        "mac_address": None,
                        "interface": None,
                        "state": None,
                        "note": "non disponibile",
                    },
                ):
                    response = self.client.post(
                        f"/api/devices/{device['id']}/details",
                        json={"protocol": protocol},
                    )

                self.assertEqual(response.status_code, 200)
                run_trace.assert_called_once_with(device["ip"], protocol)

    def test_device_link_test_uses_only_configured_device_ip(self):
        device = self.database.get_device_configs()[0]
        result = {
            "packet_loss": {"available": True},
        }
        with patch("app.run_link_test", return_value=result) as link_test:
            response = self.client.post(
                f"/api/devices/{device['id']}/link-test"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), result)
        link_test.assert_called_once_with(device["ip"])

    def test_device_link_test_rejects_unknown_device(self):
        with patch("app.run_link_test") as link_test:
            response = self.client.post("/api/devices/not-configured/link-test")

        self.assertEqual(response.status_code, 404)
        link_test.assert_not_called()

    def test_homepage_references_a_served_favicon(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/static/favicon.svg", response.data)
        self.assertIn(b'name="icon-root"', response.data)
        self.assertIn(b'<div id="root"></div>', response.data)
        self.assertIn(b"/static/react/assets/index-", response.data)

        favicon = self.client.get("/static/favicon.svg")
        self.assertEqual(favicon.status_code, 200)
        self.assertEqual(favicon.mimetype, "image/svg+xml")
        favicon.close()

    def test_settings_page_is_separate_from_dashboard(self):
        response = self.client.get("/settings")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="settings-root" content="/settings"', response.data)

    def test_network_page_and_local_network_api_are_available(self):
        page = self.client.get("/network")
        self.assertEqual(page.status_code, 200)

        configured_device = self.database.get_device_configs()[0]
        snapshot = {
            "interfaces": [
                {
                    "name": "eth0",
                    "address": "192.168.1.10",
                    "network": "192.168.1.0/24",
                    "gateway": "192.168.1.1",
                }
            ],
            "neighbors": [
                {
                    "ip": configured_device["ip"],
                    "mac_address": "AA:BB:CC:DD:EE:FF",
                    "interface": "eth0",
                    "state": "REACHABLE",
                }
            ],
            "notes": [],
        }
        with patch("app.get_network_snapshot", return_value=snapshot):
            response = self.client.get("/api/network")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["default_gateway"], "192.168.1.1")
        self.assertIsNotNone(payload["generated_at"])
        self.assertEqual(
            payload["neighbors"][0]["device_name"],
            configured_device["name"],
        )

    def test_homepage_serves_built_react_entrypoint(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        script_path = html.split(
            'type="module" src="', 1
        )[1].split('"', 1)[0]
        style_path = html.split(
            'rel="stylesheet" href="', 1
        )[1].split('"', 1)[0]

        script = self.client.get(script_path)
        style = self.client.get(style_path)

        self.assertEqual(script.status_code, 200)
        self.assertIn("javascript", script.mimetype)
        self.assertEqual(style.status_code, 200)
        self.assertEqual(style.mimetype, "text/css")
        script.close()
        style.close()

    def test_device_category_icons_are_served(self):
        for category in (
            "router",
            "access-point",
            "pc",
            "server",
            "laptop",
            "pc-fisso",
            "cellulare",
            "generico",
        ):
            with self.subTest(category=category):
                response = self.client.get(f"/static/icons/{category}.svg")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "image/svg+xml")
                response.close()

    def test_homepage_links_preserve_mounted_application_prefix(self):
        response = self.client.get("/", headers={"X-Forwarded-Prefix": "/tests"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="app-root" content="/tests/"', response.data)
        self.assertIn(b'content="/tests/api"', response.data)
        self.assertIn(b'href="/tests/manifest.webmanifest"', response.data)
        self.assertIn(b'href="/tests/static/pwa/icon-192.png"', response.data)
        self.assertIn(b'src="/tests/static/react/assets/index-', response.data)
        self.assertIn(b'href="/tests/static/react/assets/index-', response.data)

    def test_pwa_manifest_and_icons_follow_the_mounted_prefix(self):
        response = self.client.get(
            "/manifest.webmanifest",
            headers={"X-Forwarded-Prefix": "/tests"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/manifest+json")
        manifest = response.get_json()
        response.close()
        self.assertEqual(manifest["start_url"], "/tests/")
        self.assertEqual(manifest["scope"], "/tests/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(
            [icon["sizes"] for icon in manifest["icons"]],
            ["192x192", "512x512"],
        )
        for icon in manifest["icons"]:
            with self.subTest(icon=icon["sizes"]):
                icon_response = self.client.get(
                    icon["src"],
                    headers={"X-Forwarded-Prefix": "/tests"},
                )
                self.assertEqual(icon_response.status_code, 200)
                self.assertEqual(icon_response.mimetype, "image/png")
                self.assertEqual(icon_response.data[:8], b"\x89PNG\r\n\x1a\n")
                size = int(icon["sizes"].split("x")[0])
                self.assertEqual(int.from_bytes(icon_response.data[16:20], "big"), size)
                self.assertEqual(int.from_bytes(icon_response.data[20:24], "big"), size)
                icon_response.close()

    def test_service_worker_is_served_at_the_application_root(self):
        response = self.client.get(
            "/service-worker.js",
            headers={"X-Forwarded-Prefix": "/tests"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/javascript")
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        self.assertIn(b"lan-watchdog-pwa-", response.data)
        response.close()

    def test_prefixed_static_asset_is_served_when_proxy_preserves_uri(self):
        manifest_path = os.path.join(
            application.app.static_folder, "react", "manifest.json"
        )
        with open(manifest_path, encoding="utf-8") as manifest_file:
            css_asset = json.load(manifest_file)["index.html"]["css"][0]

        response = self.client.get(
            f"/tests/static/react/{css_asset}",
            headers={"X-Forwarded-Prefix": "/tests"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/css")
        response.close()

    def test_csv_export_returns_csv_with_configured_device_data(self):
        device_id = Config.DEVICES[0]["id"]
        self.database.record_check(device_id, False, None, 2, 2)

        response = self.client.get("/api/export/csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(b"Dispositivo,IP,Tipo evento", response.data)
        self.assertIn(Config.DEVICES[0]["name"].encode(), response.data)
        response.close()

    def test_api_errors_are_json_and_parameters_are_validated(self):
        response = self.client.get("/api/history?range=invalid")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.mimetype, "application/json")
        self.assertIn("error", response.get_json())

        response = self.client.get("/api/events?per_page=100000")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.mimetype, "application/json")

    def test_monitoring_setting_can_pause_and_resume_ping_checks(self):
        response = self.client.post("/api/settings/monitoring", json={"enabled": False})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["enabled"])
        self.assertFalse(response.get_json()["monitoring"])
        self.assertFalse(application.monitor.enabled)

        response = self.client.post("/api/settings/monitoring", json={"enabled": True})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["enabled"])
        self.assertFalse(response.get_json()["monitoring"])
        self.assertTrue(application.monitor.enabled)

    def test_monitoring_setting_rejects_invalid_values(self):
        response = self.client.post(
            "/api/settings/monitoring", json={"enabled": "false"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(application.monitor.enabled)

    def test_notification_position_setting_persists_and_validates(self):
        response = self.client.get("/api/settings")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["notification_position"], "right")

        response = self.client.put(
            "/api/settings", json={"notification_position": "left"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["notification_position"], "left")
        self.assertEqual(self.database.get_notification_position(), "left")

        response = self.client.put(
            "/api/settings", json={"notification_position": "top"}
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.put(
            "/api/settings", json={"notification_position": []}
        )
        self.assertEqual(response.status_code, 400)

    def test_api_requires_login_and_first_run_setup_creates_admin(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            unconfigured = Database(
                os.path.join(temp_dir, "fresh.db"), Config.DEVICES
            )
            application.database = unconfigured
            application.monitor = NetworkMonitor(unconfigured, Config.DEVICES)
            guest = application.app.test_client()
            self.assertEqual(guest.get("/api/status").status_code, 401)
            self.assertFalse(guest.get("/api/auth").get_json()["configured"])
            setup_client = application.app.test_client()
            created = setup_client.post(
                "/api/auth/setup",
                json={"username": "owner", "password": ""},
            )
            self.assertEqual(created.status_code, 200)
            self.assertTrue(created.get_json()["is_admin"])
            self.assertEqual(
                setup_client.post(
                    "/api/auth/setup",
                    json={"username": "other", "password": ""},
                ).status_code,
                409,
            )
            self.assertEqual(setup_client.get("/api/status").status_code, 200)
            setup_client.post("/api/auth/logout")
            self.assertEqual(
                setup_client.post(
                    "/api/auth/login",
                    json={"username": "owner", "password": ""},
                ).status_code,
                200,
            )
            self.assertEqual(
                setup_client.post(
                    "/api/auth/login",
                    json={"username": "owner", "password": "x"},
                ).status_code,
                401,
            )
            application.database = self.database
            application.monitor = NetworkMonitor(self.database, Config.DEVICES)

    def test_devices_can_be_added_updated_and_removed_from_database(self):
        invalid = self.client.post(
            "/api/devices",
            json={"name": "Office PC", "ip": "not-an-ip", "category": "pc"},
        )
        self.assertEqual(invalid.status_code, 400)

        created = self.client.post(
            "/api/devices",
            json={"name": "Office PC", "ip": "192.168.1.25", "category": "pc"},
        )
        self.assertEqual(created.status_code, 201)
        device_id = created.get_json()["device"]["id"]
        self.assertEqual(device_id, "office-pc")

        updated = self.client.put(
            f"/api/devices/{device_id}",
            json={"name": "Office desktop", "ip": "192.168.1.26", "category": "pc-fisso"},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            next(d for d in self.database.get_device_configs() if d["id"] == device_id)["ip"],
            "192.168.1.26",
        )
        self.assertEqual(self.client.delete(f"/api/devices/{device_id}").status_code, 200)
        self.assertNotIn(device_id, {d["id"] for d in self.database.get_device_configs()})

    def test_device_order_api_updates_settings_and_dashboard_order(self):
        self.database.save_device("order-a", "Order A", "192.0.2.210", "pc")
        self.database.save_device("order-b", "Order B", "192.0.2.211", "pc")
        original_ids = [
            item["id"]
            for item in self.database.get_device_configs(include_inactive=True)
        ]
        ordered_ids = original_ids[1:] + original_ids[:1]

        response = self.client.put(
            "/api/devices/order", json={"device_ids": ordered_ids}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.get_json()["devices"]],
            ordered_ids,
        )
        self.assertEqual(
            [item["id"] for item in self.client.get("/api/devices").get_json()["devices"]],
            ordered_ids,
        )
        self.assertEqual(
            [
                item["id"]
                for item in self.client.get("/api/status").get_json()["devices"]
            ],
            ordered_ids,
        )

    def test_device_order_api_rejects_incomplete_or_duplicate_orders(self):
        ids = [
            item["id"]
            for item in self.database.get_device_configs(include_inactive=True)
        ]
        original = list(ids)
        for invalid_order in (ids[:-1], [ids[0], ids[0]]):
            with self.subTest(invalid_order=invalid_order):
                response = self.client.put(
                    "/api/devices/order",
                    json={"device_ids": invalid_order},
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    [
                        item["id"]
                        for item in self.database.get_device_configs(
                            include_inactive=True
                        )
                    ],
                    original,
                )

    def test_device_ping_schedule_and_notifications_are_configurable(self):
        device_id = Config.DEVICES[0]["id"]
        response = self.client.put(
            f"/api/devices/{device_id}",
            json={
                "name": "Target PC",
                "ip": "192.0.2.10",
                "category": "pc",
                "active": True,
                "ping_enabled": False,
                "ping_interval_seconds": 90,
                "notifications_enabled": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        device = next(
            item
            for item in self.database.get_device_configs()
            if item["id"] == device_id
        )
        self.assertFalse(device["ping_enabled"])
        self.assertEqual(device["ping_interval_seconds"], 90)
        self.assertFalse(device["notifications_enabled"])

        invalid = self.client.put(
            f"/api/devices/{device_id}",
            json={
                "name": "Target PC",
                "ip": "192.0.2.10",
                "category": "pc",
                "active": True,
                "ping_enabled": True,
                "ping_interval_seconds": 0,
                "notifications_enabled": True,
            },
        )
        self.assertEqual(invalid.status_code, 400)

    def test_device_api_does_not_allow_disabling_the_last_active_host(self):
        configured = self.database.get_device_configs()
        for item in configured[1:]:
            self.database.disable_device(item["id"])
        only_device = configured[0]

        response = self.client.put(
            f"/api/devices/{only_device['id']}",
            json={
                "name": only_device["name"],
                "ip": only_device["ip"],
                "category": only_device["category"],
                "active": False,
                "ping_enabled": only_device["ping_enabled"],
                "ping_interval_seconds": only_device["ping_interval_seconds"],
                "notifications_enabled": only_device["notifications_enabled"],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(self.database.get_device_configs()), 1)

    def test_configuration_export_import_restores_devices_without_users(self):
        self.database.set_notification_position("left")
        self.database.save_device(
            "retired-host",
            "Retired host",
            "192.0.2.200",
            "server",
            active=False,
            ping_enabled=False,
            ping_interval_seconds=45,
            notifications_enabled=False,
        )
        exported = self.client.get("/api/config/export")
        self.assertEqual(exported.status_code, 200)
        payload = exported.get_json()
        self.assertEqual(payload["format"], "lan-watchdog-config")
        self.assertNotIn("users", payload)
        self.assertIn("retired-host", {item["id"] for item in payload["devices"]})

        self.database.save_device(
            "temporary-host", "Temporary host", "192.0.2.201", "pc"
        )
        restored = self.client.post("/api/config/import", json=payload)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(self.database.get_notification_position(), "left")
        imported_devices = self.database.get_device_configs(include_inactive=True)
        self.assertEqual(
            {item["id"] for item in imported_devices},
            {item["id"] for item in payload["devices"]} | {"temporary-host"},
        )
        self.assertEqual(
            [item["id"] for item in imported_devices],
            [item["id"] for item in payload["devices"]] + ["temporary-host"],
        )
        self.assertFalse(
            next(item for item in imported_devices if item["id"] == "temporary-host")[
                "active"
            ]
        )
        retired = next(item for item in imported_devices if item["id"] == "retired-host")
        self.assertFalse(retired["active"])
        self.assertFalse(retired["ping_enabled"])
        self.assertEqual(retired["ping_interval_seconds"], 45)
        self.assertEqual(self.database.user_count(), 1)

    def test_admin_can_add_users_but_regular_users_cannot_manage_users(self):
        added = self.client.post(
            "/api/users",
            json={"username": "viewer", "password": "another-password-123"},
        )
        self.assertEqual(added.status_code, 201)
        self.client.post("/api/auth/logout")
        login = self.client.post(
            "/api/auth/login",
            json={"username": "viewer", "password": "another-password-123"},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.get("/api/users").status_code, 403)
        self.assertEqual(self.client.get("/api/status").status_code, 200)

    def test_users_can_change_their_password_and_admin_can_reset_others(self):
        wrong_password = self.client.put(
            "/api/auth/password",
            json={
                "current_password": "incorrect",
                "new_password": "new-password",
            },
        )
        self.assertEqual(wrong_password.status_code, 401)

        changed = self.client.put(
            "/api/auth/password",
            json={
                "current_password": "test-password-123",
                "new_password": "",
            },
        )
        self.assertEqual(changed.status_code, 200)
        self.client.post("/api/auth/logout")
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"username": "admin", "password": ""},
            ).status_code,
            200,
        )

        added = self.client.post(
            "/api/users",
            json={"username": "resettable", "password": "initial"},
        )
        self.assertEqual(added.status_code, 201)
        user_id = added.get_json()["user"]["id"]
        reset = self.client.put(
            f"/api/users/{user_id}/password",
            json={"password": ""},
        )
        self.assertEqual(reset.status_code, 200)
        other_client = application.app.test_client()
        self.assertEqual(
            other_client.post(
                "/api/auth/login",
                json={"username": "resettable", "password": ""},
            ).status_code,
            200,
        )

    def test_removed_user_sessions_are_rejected(self):
        added = self.client.post(
            "/api/users",
            json={"username": "temporary", "password": "another-password-123"},
        )
        self.assertEqual(added.status_code, 201)
        user_id = added.get_json()["user"]["id"]
        other_client = application.app.test_client()
        self.assertEqual(
            other_client.post(
                "/api/auth/login",
                json={"username": "temporary", "password": "another-password-123"},
            ).status_code,
            200,
        )

        self.assertEqual(self.client.delete(f"/api/users/{user_id}").status_code, 200)
        self.assertEqual(other_client.get("/api/status").status_code, 401)

    def test_application_import_and_api_use_temporary_database(self):
        self.assertEqual(application.database.path, self.database.path)
        self.assertTrue(
            application.database.path.startswith(os.path.dirname(self.database.path))
        )


if __name__ == "__main__":
    unittest.main()
