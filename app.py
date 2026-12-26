import csv
import io
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone

from flask import Flask, Response, jsonify, render_template, request, url_for
from waitress import create_server
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from lan_watchdog.database import Database
from lan_watchdog.diagnostics import diagnose
from lan_watchdog.monitor import NetworkMonitor

logging.basicConfig(
    level=getattr(logging, Config.LOGGING_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
LOGGER = logging.getLogger(__name__)


class ScriptNamePathInfoFix:
    def __init__(self, application):
        self.application = application

    def __call__(self, environ, start_response):
        script_name = environ.get("SCRIPT_NAME", "").rstrip("/")
        path_info = environ.get("PATH_INFO", "")
        if script_name and (
            path_info == script_name or path_info.startswith(script_name + "/")
        ):
            environ["PATH_INFO"] = path_info[len(script_name) :] or "/"
        return self.application(environ, start_response)


app = Flask(__name__)
app.debug = Config.DEBUG
app.wsgi_app = ProxyFix(ScriptNamePathInfoFix(app.wsgi_app), x_prefix=1)
database = Database()
monitor = NetworkMonitor(database)

HISTORY_RANGES = {"1h": 3600, "6h": 21600, "24h": 86400}
EVENT_PERIODS = {"24h": 86400, "7d": 604800, "30d": 2592000}


def _json_error(message, code):
    return jsonify({"error": message}), code


@app.get("/")
def index():
    return _render_frontend()


@app.get("/settings")
def settings_page():
    return _render_frontend()


def _render_frontend():
    manifest_path = os.path.join(app.static_folder, "react", "manifest.json")
    try:
        with open(manifest_path, "r", encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
    except (OSError, json.JSONDecodeError):
        LOGGER.exception("Unable to load the React dashboard build manifest")
        return "Dashboard React non compilata. Eseguire npm run build.", 503

    entry = manifest.get("index.html")
    if not entry or "file" not in entry:
        LOGGER.error("React dashboard manifest has no index.html entry")
        return "Build della dashboard React non valido.", 503
    return render_template(
        "index.html",
        api_root=url_for("api_status").rsplit("/", 1)[0],
        app_root=url_for("index"),
        settings_root=url_for("settings_page"),
        icon_root=url_for("static", filename="icons/"),
        script_url=url_for("static", filename=f"react/{entry['file']}"),
        style_urls=[
            url_for("static", filename=f"react/{style}")
            for style in entry.get("css", [])
        ],
    )


@app.get("/api/status")
def api_status():
    devices = monitor.snapshot()
    return jsonify(
        {
            "monitoring": monitor.running,
            "monitoring_enabled": monitor.enabled,
            "notification_position": database.get_notification_position(),
            "server_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "overall_status": (
                "UNKNOWN"
                if not any(device["last_check"] for device in devices)
                else "DOWN"
                if any(device["current_status"] == "DOWN" for device in devices)
                else "UP"
                if all(device["current_status"] == "UP" for device in devices)
                else "WARNING"
            ),
            "diagnosis": diagnose(devices),
            "devices": devices,
        }
    )


@app.route("/api/settings", methods=["GET", "PUT"])
def api_settings():
    if request.method == "GET":
        try:
            return jsonify(
                {
                    "notification_position": database.get_notification_position(),
                    "monitoring_enabled": monitor.enabled,
                }
            )
        except Exception:
            LOGGER.exception("Unable to read application settings")
            return _json_error("Impossibile leggere le impostazioni.", 500)

    data = request.get_json(silent=True)
    position = data.get("notification_position") if isinstance(data, dict) else None
    if not isinstance(position, str) or position not in ("left", "right"):
        return _json_error(
            "notification_position deve essere 'left' oppure 'right'.", 400
        )
    try:
        database.set_notification_position(position)
        return jsonify({"notification_position": position})
    except Exception:
        LOGGER.exception("Unable to save application settings")
        return _json_error("Impossibile salvare le impostazioni.", 500)


@app.post("/api/settings/monitoring")
def api_set_monitoring():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("enabled"), bool):
        return _json_error("Il parametro enabled deve essere true o false.", 400)
    try:
        enabled = monitor.set_enabled(data["enabled"])
        return jsonify({"enabled": enabled, "monitoring": monitor.running})
    except Exception:
        LOGGER.exception("Unable to update monitoring state")
        return _json_error("Impossibile modificare lo stato dei ping.", 500)


@app.get("/api/history")
def api_history():
    selected_range = request.args.get("range", "1h")
    if selected_range not in HISTORY_RANGES:
        return _json_error("Parametro range non valido.", 400)
    try:
        result = database.get_history(
            HISTORY_RANGES[selected_range], Config.HISTORY_MAX_POINTS
        )
        return jsonify(result)
    except Exception:
        LOGGER.exception("Unable to read measurement history")
        return _json_error("Impossibile recuperare lo storico.", 500)


@app.get("/api/events")
def api_events():
    device_id = request.args.get("device", "").strip() or None
    period = request.args.get("period", "30d")
    if period not in EVENT_PERIODS and period != "all":
        return _json_error("Parametro period non valido.", 400)
    if device_id and device_id not in {device["id"] for device in Config.DEVICES}:
        return _json_error("Dispositivo non valido.", 400)
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", str(Config.EVENT_PAGE_SIZE)))
    except ValueError:
        return _json_error("Paginazione non valida.", 400)
    if (
        page < 1
        or page > Config.EVENT_MAX_PAGE
        or per_page < 1
        or per_page > Config.EVENT_MAX_PAGE_SIZE
    ):
        return _json_error("Paginazione fuori dai limiti consentiti.", 400)
    try:
        result = database.get_events(
            device_id=device_id,
            period_seconds=EVENT_PERIODS.get(period),
            page=page,
            per_page=per_page,
        )
        return jsonify(result)
    except Exception:
        LOGGER.exception("Unable to read event history")
        return _json_error("Impossibile recuperare gli eventi.", 500)


@app.get("/api/summary")
def api_summary():
    now_epoch = time.time()
    now = datetime.fromtimestamp(now_epoch, timezone.utc)
    day_start = _local_period_start(now_epoch, month=False)
    month_start = _local_period_start(now_epoch, month=True)
    totals = {
        "daily": {"observed_seconds": 0.0, "up_seconds": 0.0},
        "monthly": {"observed_seconds": 0.0, "up_seconds": 0.0},
    }
    devices = {}
    try:
        for device in Config.DEVICES:
            daily = database.get_uptime(device["id"], day_start, now)
            monthly = database.get_uptime(device["id"], month_start, now)
            devices[device["id"]] = {
                "daily_uptime_percent": _uptime_percent(daily),
                "monthly_uptime_percent": _uptime_percent(monthly),
            }
            for key, value in (("daily", daily), ("monthly", monthly)):
                totals[key]["observed_seconds"] += value["observed_seconds"]
                totals[key]["up_seconds"] += value["up_seconds"]
        return jsonify(
            {
                "daily_uptime_percent": _uptime_percent(totals["daily"]),
                "monthly_uptime_percent": _uptime_percent(totals["monthly"]),
                "daily_disconnections": database.count_down_events(day_start, now),
                "daily_observed_seconds": round(
                    totals["daily"]["observed_seconds"], 1
                ),
                "daily_interruption_seconds": round(
                    max(
                        0.0,
                        totals["daily"]["observed_seconds"]
                        - totals["daily"]["up_seconds"],
                    ),
                    1,
                ),
                "last_event": database.get_last_event(),
                "devices": devices,
            }
        )
    except Exception:
        LOGGER.exception("Unable to calculate monitoring summary")
        return _json_error("Impossibile calcolare il riepilogo.", 500)


def _uptime_percent(values):
    observed = values["observed_seconds"]
    if observed <= 0:
        return None
    return round(values["up_seconds"] * 100.0 / observed, 2)


def _local_period_start(now_epoch, month):
    local_now = time.localtime(now_epoch)
    day = 1 if month else local_now.tm_mday
    start_epoch = time.mktime(
        (local_now.tm_year, local_now.tm_mon, day, 0, 0, 0, 0, 0, -1)
    )
    return datetime.fromtimestamp(start_epoch, timezone.utc)


@app.get("/api/export/csv")
def api_export_csv():
    def generate():
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            ["Dispositivo", "IP", "Tipo evento", "Inizio", "Fine", "Durata (secondi)"]
        )
        yield output.getvalue()
        before_id = 2**63 - 1
        while True:
            rows = database.get_export_batch(before_id)
            if not rows:
                break
            output.seek(0)
            output.truncate(0)
            for row in rows:
                writer.writerow(
                    [
                        row["device_name"],
                        row["ip"],
                        row["event_type"],
                        row["started_at"],
                        row["ended_at"] or "",
                        (
                            ""
                            if row["duration_seconds"] is None
                            else round(row["duration_seconds"], 3)
                        ),
                    ]
                )
            yield output.getvalue()
            before_id = rows[-1]["id"]
            if len(rows) < 500:
                break

    return Response(
        generate(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="lan-watchdog-events.csv"'
        },
    )


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return _json_error("Endpoint non trovato.", 404)
    return "Pagina non trovata.", 404


@app.errorhandler(HTTPException)
def http_error(error):
    if request.path.startswith("/api/"):
        return _json_error(error.name, error.code or 500)
    return error


@app.errorhandler(500)
def internal_error(_error):
    LOGGER.exception("Unhandled application error")
    if request.path.startswith("/api/"):
        return _json_error("Errore interno del server.", 500)
    return "Errore interno del server.", 500


def shutdown(_signum, _frame):
    monitor.stop()
    raise SystemExit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, shutdown)
    server = create_server(
        app,
        host=Config.FLASK_HOST,
        port=Config.FLASK_PORT,
        threads=Config.FLASK_THREADS,
    )
    try:
        monitor.start()
        server.run()
    finally:
        try:
            server.close()
        finally:
            monitor.stop()