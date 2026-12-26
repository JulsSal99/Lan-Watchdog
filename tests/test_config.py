import importlib
import os
import unittest


class ConfigTests(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("LAN_WATCHDOG_PROFILE", None)
        config = importlib.import_module("config")
        importlib.reload(config)

    def test_config_loads_release_profile_by_default(self):
        os.environ.pop("LAN_WATCHDOG_PROFILE", None)
        config = importlib.import_module("config")
        config = importlib.reload(config)
        self.assertEqual(config.Config.PROFILE, "release")
        self.assertFalse(config.Config.DEBUG)
        self.assertEqual(config.Config.LOGGING_LEVEL, "INFO")

    def test_config_loads_debug_profile_and_separate_database(self):
        os.environ["LAN_WATCHDOG_PROFILE"] = "debug"
        config = importlib.import_module("config")
        config = importlib.reload(config)
        self.assertEqual(config.Config.PROFILE, "debug")
        self.assertTrue(config.Config.DEBUG)
        self.assertEqual(config.Config.LOGGING_LEVEL, "DEBUG")
        self.assertIn("lan_watchdog-debug.db", config.Config.DATABASE_PATH)

    def test_environment_can_override_server_port(self):
        os.environ["LAN_WATCHDOG_PROFILE"] = "release"
        os.environ["LAN_WATCHDOG_PORT"] = "6000"
        config = importlib.import_module("config")
        config = importlib.reload(config)
        self.assertEqual(config.Config.FLASK_PORT, 6000)
        os.environ.pop("LAN_WATCHDOG_PORT", None)


if __name__ == "__main__":
    unittest.main()
