import json
import os


ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT_DIR, "config.json")
EXAMPLE_CONFIG_PATH = os.path.join(ROOT_DIR, "config.example.json")


def _merge(base, override):
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def _env_int(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _load_settings():
    path = CONFIG_PATH if os.path.exists(CONFIG_PATH) else EXAMPLE_CONFIG_PATH
    with open(path, "r", encoding="utf-8") as config_file:
        settings = json.load(config_file)

    profile = os.environ.get("LAN_WATCHDOG_PROFILE", settings.get("profile", "release"))
    profiles = settings.get("profiles", {})
    if profile not in {"debug", "release"}:
        raise ValueError("LAN_WATCHDOG_PROFILE must be 'debug' or 'release'")
    if profile in profiles:
        settings = _merge(settings, profiles[profile])

    settings["profile"] = profile
    return settings


def _resolve_database_path(path):
    if os.path.isabs(path):
        return path
    return os.path.join(ROOT_DIR, path)


def _validate_devices(devices):
    if not isinstance(devices, list) or not devices:
        raise ValueError("At least one configured device is required")
    ids = set()
    allowed_categories = {
        "router",
        "access-point",
        "pc",
        "server",
        "laptop",
        "pc-fisso",
        "cellulare",
        "generico",
    }
    for device in devices:
        if not isinstance(device, dict):
            raise ValueError("Each device must be a JSON object")
        if not all(device.get(key) for key in ("id", "name", "ip")):
            raise ValueError("Each device requires id, name and ip")
        category = device.get("category", "generico")
        if category not in allowed_categories:
            raise ValueError(
                f"Unsupported category for device {device['id']}: {category}"
            )
        device["category"] = category
        if device["id"] in ids:
            raise ValueError(f"Duplicate device id: {device['id']}")
        ids.add(device["id"])
    return devices


_settings = _load_settings()
_monitor = _settings["monitor"]
_database = _settings["database"]
_server = _settings["server"]
_api = _settings["api"]


class Config:
    """Application settings loaded from config.json with environment overrides."""

    PROFILE = _settings["profile"]
    DEBUG = bool(_settings.get("debug", False))
    LOGGING_LEVEL = str(_settings.get("logging_level", "INFO")).upper()

    DEVICES = _validate_devices(_settings["devices"])

    MONITOR_INTERVAL_SECONDS = _env_int(
        "LAN_WATCHDOG_INTERVAL", _monitor["interval_seconds"]
    )
    PING_TIMEOUT_SECONDS = _env_int(
        "LAN_WATCHDOG_PING_TIMEOUT", _monitor["ping_timeout_seconds"]
    )
    CONSECUTIVE_FAILURES_FOR_DOWN = _monitor["consecutive_failures_for_down"]
    PACKET_LOSS_WINDOW_CHECKS = _monitor["packet_loss_window_checks"]
    HISTORY_RETENTION_CHECKS = _monitor["history_retention_checks"]
    HISTORY_PRUNE_EVERY_CHECKS = _monitor["history_prune_every_checks"]
    EVENT_RETENTION_DAYS = _monitor["event_retention_days"]
    EVENT_PRUNE_EVERY_CHECKS = _monitor["event_prune_every_checks"]
    HISTORY_MAX_POINTS = _monitor["history_max_points"]
    DATABASE_PATH = _resolve_database_path(
        os.environ.get("LAN_WATCHDOG_DATABASE", _database["path"])
    )
    FLASK_HOST = os.environ.get("LAN_WATCHDOG_HOST", _server["host"])
    FLASK_PORT = _env_int("LAN_WATCHDOG_PORT", _server["port"])
    FLASK_THREADS = _env_int("LAN_WATCHDOG_THREADS", _server["threads"])
    EVENT_PAGE_SIZE = _api["event_page_size"]
    EVENT_MAX_PAGE_SIZE = _api["event_max_page_size"]
    EVENT_MAX_PAGE = _api["event_max_page"]