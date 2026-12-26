import os


class Config:
    """Application settings; override with environment variables where useful."""

    DEVICES = [
        {"id": "dell-ud22", "name": "Dell UD22", "ip": "192.168.1.152"},
        {"id": "router-bridge", "name": "Router bridge", "ip": "192.168.1.2"},
        {"id": "gateway", "name": "Gateway", "ip": "192.168.1.1"},
        {"id": "internet", "name": "Internet", "ip": "1.1.1.1"},
    ]

    MONITOR_INTERVAL_SECONDS = 5
    PING_TIMEOUT_SECONDS = 1
    CONSECUTIVE_FAILURES_FOR_DOWN = 2
    PACKET_LOSS_WINDOW_CHECKS = 12
    HISTORY_RETENTION_CHECKS = 600_000
    HISTORY_PRUNE_EVERY_CHECKS = 1_000
    EVENT_RETENTION_DAYS = 90
    EVENT_PRUNE_EVERY_CHECKS = 1_000
    HISTORY_MAX_POINTS = 240
    DATABASE_PATH = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "instance", "lan_watchdog.db"
    )
    FLASK_HOST = os.environ.get("LAN_WATCHDOG_HOST", "0.0.0.0")
    FLASK_PORT = int(os.environ.get("LAN_WATCHDOG_PORT", "5000"))
    FLASK_THREADS = 4
    EVENT_PAGE_SIZE = 20
    EVENT_MAX_PAGE_SIZE = 100
    EVENT_MAX_PAGE = 1_000_000