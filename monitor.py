"""Backward-compatible imports for the monitoring service."""

from lan_watchdog.monitor import NetworkMonitor, PingCommandError, ping_host

__all__ = ["NetworkMonitor", "PingCommandError", "ping_host"]
