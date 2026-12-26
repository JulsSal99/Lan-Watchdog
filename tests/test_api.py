import os
import tempfile
import unittest

from config import Config

_APP_IMPORT_TEMP = tempfile.TemporaryDirectory()
Config.DATABASE_PATH = os.path.join(_APP_IMPORT_TEMP.name, "app-import.db")

import app as application
from lan_watchdog.database import Database
from lan_watchdog.monitor import NetworkMonitor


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
        self.client = application.app.test_client()

    def tearDown(self):
        application.database = self.original_database
        application.monitor = self.original_monitor
        self.temp_dir.cleanup()

    def test_required_api_endpoints_return_json(self):
        for path in (
            "/api/status",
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
        self.assertIn(b'src="/tests/static/react/assets/index-', response.data)
        self.assertIn(b'href="/tests/static/react/assets/index-', response.data)

    def test_prefixed_static_asset_is_served_when_proxy_preserves_uri(self):
        response = self.client.get(
            "/tests/static/css/style.css",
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

    def test_application_import_and_api_use_temporary_database(self):
        self.assertEqual(application.database.path, self.database.path)
        self.assertTrue(
            application.database.path.startswith(os.path.dirname(self.database.path))
        )


if __name__ == "__main__":
    unittest.main()
