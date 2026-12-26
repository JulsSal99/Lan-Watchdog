import os
import tempfile
import unittest

from config import Config

_APP_IMPORT_TEMP = tempfile.TemporaryDirectory()
Config.DATABASE_PATH = os.path.join(_APP_IMPORT_TEMP.name, "app-import.db")

import app as application
from database import Database
from monitor import NetworkMonitor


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
            "/api/history",
            "/api/events",
            "/api/summary",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "application/json")

    def test_homepage_references_a_served_favicon(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/static/favicon.svg", response.data)

        favicon = self.client.get("/static/favicon.svg")
        self.assertEqual(favicon.status_code, 200)
        self.assertEqual(favicon.mimetype, "image/svg+xml")
        favicon.close()

    def test_homepage_links_preserve_mounted_application_prefix(self):
        response = self.client.get("/", headers={"X-Forwarded-Prefix": "/tests"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'href="/tests/"', response.data)
        self.assertIn(b'content="/tests/api"', response.data)
        self.assertIn(b'href="/tests/api/export/csv"', response.data)
        self.assertIn(b'href="/tests/static/css/style.css"', response.data)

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

    def test_application_import_and_api_use_temporary_database(self):
        self.assertEqual(application.database.path, self.database.path)
        self.assertTrue(
            application.database.path.startswith(os.path.dirname(self.database.path))
        )


if __name__ == "__main__":
    unittest.main()
