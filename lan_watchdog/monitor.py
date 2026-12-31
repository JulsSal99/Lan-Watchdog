"""Network probing and monitoring service."""

import logging
import re
import subprocess
import threading
import time

from config import Config

LOGGER = logging.getLogger(__name__)
LATENCY_PATTERN = re.compile(r"time[=<]([\d.]+)\s*ms", re.IGNORECASE)


class PingCommandError(RuntimeError):
    pass


def ping_host(ip, timeout_seconds):
    """Return latency in milliseconds, or None when a single ping fails."""
    try:
        result = subprocess.run(
            ["ping", "-n", "-c", "1", "-W", str(timeout_seconds), ip],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout_seconds + 1,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None
    except OSError as exc:
        raise PingCommandError("Unable to execute the system ping command") from exc

    if result.returncode == 1:
        return None
    if result.returncode != 0:
        raise PingCommandError(
            f"The system ping command failed with exit code {result.returncode}"
        )
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    match = LATENCY_PATTERN.search(output)
    if not match:
        raise PingCommandError("The successful ping response contained no latency")
    try:
        return float(match.group(1))
    except ValueError:
        raise PingCommandError("The ping command returned an invalid latency") from None


class NetworkMonitor:
    def __init__(self, database, devices=None):
        self.database = database
        self._dynamic_devices = devices is None
        self.devices = (
            database.get_device_configs() if devices is None else devices
        )
        self.interval = Config.MONITOR_INTERVAL_SECONDS
        self.timeout = Config.PING_TIMEOUT_SECONDS
        self.down_threshold = Config.CONSECUTIVE_FAILURES_FOR_DOWN
        self._stop = threading.Event()
        self._enabled = threading.Event()
        self._enabled.set()
        self._thread = None
        self._lock = threading.Lock()
        self._ping_lock = threading.Lock()
        self._checks_since_prune = {item["id"]: 0 for item in self.devices}
        self._checks_since_event_prune = 0
        self._command_errors = {}
        self._states = {
            item["id"]: {
                "consecutive_failures": item["consecutive_failures"],
                "status": item["current_status"],
            }
            for item in database.get_devices()
        }

    @property
    def running(self):
        return (
            self._thread is not None
            and self._thread.is_alive()
            and not self._stop.is_set()
            and self._enabled.is_set()
        )

    @property
    def enabled(self):
        return self._enabled.is_set()

    def set_enabled(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean")
        with self._ping_lock:
            if enabled:
                self._enabled.set()
            else:
                self._enabled.clear()
        LOGGER.info("Network monitoring %s", "enabled" if enabled else "paused")
        return self.enabled

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            try:
                self.database.prune_events(Config.EVENT_RETENTION_DAYS)
            except Exception:
                LOGGER.exception("Failed to prune old events")
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run, name="lan-watchdog-monitor", daemon=True
            )
            self._thread.start()

    def stop(self):
        self._stop.set()
        self._enabled.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=self.timeout + 2)

    def snapshot(self):
        return self.database.get_devices()

    def _run(self):
        next_run = time.monotonic()
        next_device_checks = {}
        next_device_intervals = {}
        while not self._stop.is_set():
            if not self._enabled.wait():
                continue
            if self._dynamic_devices:
                try:
                    self.devices = self.database.get_device_configs()
                except Exception:
                    LOGGER.exception("Unable to refresh configured devices")
            cycle_started = time.monotonic()
            now = time.monotonic()
            for device in self.devices:
                if self._stop.is_set() or not self._enabled.is_set():
                    break
                if not device.get("ping_enabled", True):
                    next_device_checks.pop(device["id"], None)
                    next_device_intervals.pop(device["id"], None)
                    continue
                interval = device.get("ping_interval_seconds", self.interval)
                if next_device_intervals.get(device["id"]) != interval:
                    next_device_checks[device["id"]] = now
                    next_device_intervals[device["id"]] = interval
                if now < next_device_checks.get(device["id"], now):
                    continue
                try:
                    self._check_device(device)
                except Exception:
                    LOGGER.exception(
                        "Unexpected monitoring error for device %s", device["id"]
                    )
                next_device_checks[device["id"]] = (
                    time.monotonic() + interval
                )
            active_ids = {
                device["id"]
                for device in self.devices
                if device.get("ping_enabled", True)
            }
            next_device_checks = {
                device_id: due
                for device_id, due in next_device_checks.items()
                if device_id in active_ids
            }
            next_device_intervals = {
                device_id: interval
                for device_id, interval in next_device_intervals.items()
                if device_id in active_ids
            }
            next_due = min(next_device_checks.values(), default=time.monotonic() + 1)
            next_run = min(next_due, time.monotonic() + 1)
            self._stop.wait(max(0.0, next_run - time.monotonic()))
            if time.monotonic() - cycle_started > self.interval * 2:
                LOGGER.warning("A monitoring cycle took longer than expected")

    def _check_device(self, device):
        state = self._states.setdefault(
            device["id"], {"consecutive_failures": 0, "status": "UNKNOWN"}
        )
        try:
            with self._ping_lock:
                if self._stop.is_set() or not self._enabled.is_set():
                    return
                latency = ping_host(device["ip"], self.timeout)
        except PingCommandError as exc:
            message = str(exc)
            if self._command_errors.get(device["id"]) != message:
                LOGGER.error("Ping command error for %s: %s", device["name"], message)
            self._command_errors[device["id"]] = message
            return
        self._command_errors.pop(device["id"], None)
        success = latency is not None
        failures = 0 if success else state["consecutive_failures"] + 1
        try:
            result = self.database.record_check(
                device["id"], success, latency, failures, self.down_threshold
            )
        except Exception:
            LOGGER.exception("Failed to persist a check for device %s", device["id"])
            return
        previous_status = state["status"]
        state["consecutive_failures"] = failures
        state["status"] = result["status"]
        if result["status"] != previous_status:
            if result["status"] == "DOWN":
                LOGGER.warning(
                    "Device %s (%s) is DOWN after %d consecutive failures",
                    device["name"],
                    device["ip"],
                    failures,
                )
            elif previous_status == "DOWN" and result["status"] == "UP":
                LOGGER.info("Device %s (%s) is UP again", device["name"], device["ip"])

        self._checks_since_event_prune += 1
        if self._checks_since_event_prune >= Config.EVENT_PRUNE_EVERY_CHECKS:
            try:
                self.database.prune_events(Config.EVENT_RETENTION_DAYS)
            except Exception:
                LOGGER.exception("Failed to prune old events")
            self._checks_since_event_prune = 0

        self._checks_since_prune[device["id"]] = (
            self._checks_since_prune.get(device["id"], 0) + 1
        )
        if self._checks_since_prune[device["id"]] >= Config.HISTORY_PRUNE_EVERY_CHECKS:
            try:
                self.database.prune_measurements(
                    device["id"], Config.HISTORY_RETENTION_CHECKS
                )
            except Exception:
                LOGGER.exception("Failed to prune history for device %s", device["id"])
            self._checks_since_prune[device["id"]] = 0