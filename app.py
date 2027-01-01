import csv
import ipaddress
import io
import json
import logging
import os
import re
import signal
import time
from datetime import datetime, timedelta, timezone

from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from waitress import create_server
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from lan_watchdog.database import Database
from lan_watchdog.diagnostics import diagnose
from lan_watchdog.device_info import get_neighbor_info
from lan_watchdog.link_test import run_link_test
from lan_watchdog.monitor import NetworkMonitor
from lan_watchdog.network_info import get_network_snapshot
from lan_watchdog.traceroute import TracerouteUnavailable, run_traceroute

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
app.secret_key = database.get_session_secret()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("LAN_WATCHDOG_COOKIE_SECURE") == "1",
)
monitor = NetworkMonitor(database)

HISTORY_RANGES = {"1h": 3600, "6h": 21600, "24h": 86400}
EVENT_PERIODS = {"24h": 86400, "7d": 604800, "30d": 2592000}


def _json_error(message, code):
    return jsonify({"error": message}), code


@app.before_request
def require_login_for_api():
    if not request.path.startswith("/api/") or request.endpoint in {
        "api_auth",
        "api_setup",
        "api_login",
    }:
        return None
    try:
        if database.user_count() == 0:
            return _json_error("Completa la configurazione iniziale.", 401)
    except Exception:
        LOGGER.exception("Unable to verify application users")
        return _json_error("Impossibile verificare l'autenticazione.", 500)
    if "user_id" not in session:
        return _json_error("Accesso richiesto.", 401)
    try:
        user = database.get_user_by_id(session["user_id"])
    except Exception:
        LOGGER.exception("Unable to verify the current user")
        return _json_error("Impossibile verificare l'autenticazione.", 500)
    if user is None:
        session.clear()
        return _json_error("Accesso richiesto.", 401)
    session["username"] = user["username"]
    session["is_admin"] = bool(user["is_admin"])
    return None


@app.get("/api/auth")
def api_auth():
    try:
        configured = database.user_count() > 0
        if not configured:
            return jsonify(
                {"configured": False, "authenticated": False, "user": None}
            )
        current_user = (
            database.get_user_by_id(session["user_id"])
            if "user_id" in session
            else None
        )
        if current_user is None:
            session.clear()
        return jsonify(
            {
                "configured": True,
                "authenticated": current_user is not None,
                "user": current_user["username"] if current_user else None,
                "is_admin": bool(current_user["is_admin"]) if current_user else False,
            }
        )
    except Exception:
        LOGGER.exception("Unable to read authentication state")
        return _json_error("Impossibile verificare l'autenticazione.", 500)


@app.post("/api/auth/setup")
def api_setup():
    if database.user_count():
        return _json_error("La configurazione iniziale è già stata completata.", 409)
    data = request.get_json(silent=True)
    username, password, error = _credentials_from_request(data)
    if error:
        return _json_error(error, 400)
    try:
        user_id, _ = database.create_user(
            username, generate_password_hash(password), is_admin=True
        )
        session.clear()
        session.permanent = True
        session.update(user_id=user_id, username=username, is_admin=True)
        return jsonify({"authenticated": True, "user": username, "is_admin": True})
    except Exception:
        LOGGER.exception("Unable to create the initial administrator")
        return _json_error("Impossibile completare la configurazione iniziale.", 500)


@app.post("/api/auth/login")
def api_login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _json_error("Credenziali non valide.", 400)
    username = data.get("username")
    password = data.get("password")
    if (
        not isinstance(username, str)
        or not isinstance(password, str)
    ):
        return _json_error("Credenziali non valide.", 400)
    try:
        user = database.get_user_by_username(username.strip())
        if not user or not check_password_hash(user["password_hash"], password):
            return _json_error("Nome utente o password non corretti.", 401)
        session.clear()
        session.permanent = True
        session.update(
            user_id=user["id"],
            username=user["username"],
            is_admin=bool(user["is_admin"]),
        )
        return jsonify(
            {
                "authenticated": True,
                "user": user["username"],
                "is_admin": bool(user["is_admin"]),
            }
        )
    except Exception:
        LOGGER.exception("Unable to authenticate user")
        return _json_error("Impossibile effettuare l'accesso.", 500)


@app.post("/api/auth/logout")
def api_logout():
    session.clear()
    return jsonify({"authenticated": False})


@app.put("/api/auth/password")
def api_change_own_password():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _json_error("Dati password non validi.", 400)
    current_password = data.get("current_password")
    new_password = data.get("new_password")
    if not isinstance(current_password, str) or not isinstance(new_password, str):
        return _json_error("Le password devono essere stringhe.", 400)
    try:
        user = database.get_user_by_username(session["username"])
        if not user or not check_password_hash(
            user["password_hash"], current_password
        ):
            return _json_error("La password attuale non è corretta.", 401)
        database.update_user_password(
            session["user_id"], generate_password_hash(new_password)
        )
        return jsonify({"updated": True})
    except Exception:
        LOGGER.exception("Unable to update current user's password")
        return _json_error("Impossibile modificare la password.", 500)


def _credentials_from_request(data):
    if not isinstance(data, dict):
        return None, None, "Dati di configurazione non validi."
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]{3,32}", username
    ):
        return None, None, (
            "Il nome utente deve contenere 3-32 caratteri: lettere, numeri, "
            "punto, trattino o underscore."
        )
    return username, password, None


def _is_admin():
    return bool(session.get("is_admin"))


DEVICE_CATEGORIES = {
    "router",
    "access-point",
    "pc",
    "server",
    "laptop",
    "pc-fisso",
    "cellulare",
    "generico",
}


def _validate_device(data):
    if not isinstance(data, dict):
        return None, "Dati dispositivo non validi."
    name = data.get("name")
    ip = data.get("ip")
    category = data.get("category", "generico")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        return None, "Il nome deve contenere da 1 a 80 caratteri."
    if not isinstance(ip, str):
        return None, "Inserisci un indirizzo IP valido."
    try:
        ipaddress.ip_address(ip.strip())
    except ValueError:
        return None, "Inserisci un indirizzo IPv4 o IPv6 valido."
    if not isinstance(category, str) or category not in DEVICE_CATEGORIES:
        return None, "Categoria dispositivo non valida."
    active = data.get("active", True)
    ping_enabled = data.get("ping_enabled", True)
    notifications_enabled = data.get("notifications_enabled", True)
    ping_interval_seconds = data.get(
        "ping_interval_seconds", Config.MONITOR_INTERVAL_SECONDS
    )
    if any(
        not isinstance(value, bool)
        for value in (active, ping_enabled, notifications_enabled)
    ):
        return None, "Le opzioni attivo, ping e notifiche devono essere booleane."
    if (
        type(ping_interval_seconds) is not int
        or not 1 <= ping_interval_seconds <= 86400
    ):
        return None, "L'intervallo ping deve essere tra 1 e 86400 secondi."
    return {
        "name": name.strip(),
        "ip": ip.strip(),
        "category": category,
        "active": active,
        "ping_enabled": ping_enabled,
        "ping_interval_seconds": ping_interval_seconds,
        "notifications_enabled": notifications_enabled,
    }, None


def _validate_config_payload(data):
    if (
        not isinstance(data, dict)
        or data.get("format") != "lan-watchdog-config"
        or type(data.get("version")) is not int
        or data.get("version") != 1
    ):
        return None, None, "File di configurazione non valido o versione non supportata."
    notification_position = data.get("notification_position")
    if notification_position not in ("left", "right"):
        return None, None, "Posizione notifiche non valida nel file."
    devices = data.get("devices")
    if not isinstance(devices, list) or not 1 <= len(devices) <= 500:
        return None, None, "Il file deve contenere da 1 a 500 dispositivi."
    normalized = []
    seen_ids = set()
    active_count = 0
    for item in devices:
        if not isinstance(item, dict):
            return None, None, "Configurazione dispositivo non valida."
        device_id = item.get("id")
        if not isinstance(device_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", device_id
        ):
            return None, None, "ID dispositivo non valido nel file."
        if device_id in seen_ids:
            return None, None, "Il file contiene ID dispositivo duplicati."
        seen_ids.add(device_id)
        device, error = _validate_device(item)
        if error:
            return None, None, error
        if device["active"]:
            active_count += 1
        normalized.append({"id": device_id, **device})
    if active_count == 0:
        return None, None, "È necessario avere almeno un dispositivo attivo."
    return normalized, notification_position, None


def _device_id_for_name(name):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "dispositivo"
    candidate = base
    suffix = 2
    configured_ids = {
        item["id"] for item in database.get_device_configs(include_inactive=True)
    }
    while candidate in configured_ids:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


@app.route("/api/devices", methods=["GET", "POST"])
def api_devices():
    if request.method == "GET":
        try:
            return jsonify(
                {"devices": database.get_device_configs(include_inactive=True)}
            )
        except Exception:
            LOGGER.exception("Unable to read configured devices")
            return _json_error("Impossibile leggere i dispositivi.", 500)

    device, error = _validate_device(request.get_json(silent=True))
    if error:
        return _json_error(error, 400)
    try:
        if not device["active"] and not database.get_device_configs():
            return _json_error("È necessario mantenere almeno un dispositivo attivo.", 400)
        device_id = _device_id_for_name(device["name"])
        database.save_device(device_id, **device)
        return jsonify({"device": {"id": device_id, **device}}), 201
    except Exception:
        LOGGER.exception("Unable to save configured device")
        return _json_error("Impossibile salvare il dispositivo.", 500)


@app.put("/api/devices/order")
def api_reorder_devices():
    data = request.get_json(silent=True)
    device_ids = data.get("device_ids") if isinstance(data, dict) else None
    if not isinstance(device_ids, list) or any(
        not isinstance(device_id, str) for device_id in device_ids
    ):
        return _json_error("L'ordine deve contenere una lista di ID dispositivo.", 400)
    try:
        database.reorder_devices(device_ids)
        return jsonify(
            {"devices": database.get_device_configs(include_inactive=True)}
        )
    except ValueError as exc:
        return _json_error(str(exc), 400)
    except Exception:
        LOGGER.exception("Unable to reorder configured devices")
        return _json_error("Impossibile salvare l'ordine dei dispositivi.", 500)


@app.route("/api/devices/<device_id>", methods=["PUT", "DELETE"])
def api_device(device_id):
    devices = database.get_device_configs(include_inactive=True)
    stored_device = next((item for item in devices if item["id"] == device_id), None)
    if stored_device is None:
        return _json_error("Dispositivo non trovato.", 404)
    if request.method == "PUT":
        updated_device, error = _validate_device(request.get_json(silent=True))
        if error:
            return _json_error(error, 400)
        try:
            active_count = sum(item["active"] for item in devices)
            remaining_active = (
                active_count
                - int(stored_device["active"])
                + int(updated_device["active"])
            )
            if remaining_active < 1:
                return _json_error(
                    "È necessario mantenere almeno un dispositivo attivo.", 400
                )
            database.save_device(device_id, **updated_device)
            return jsonify({"device": {"id": device_id, **updated_device}})
        except Exception:
            LOGGER.exception("Unable to update configured device")
            return _json_error("Impossibile aggiornare il dispositivo.", 500)
    active_count = sum(item["active"] for item in devices)
    if stored_device["active"] and active_count <= 1:
        return _json_error("È necessario mantenere almeno un dispositivo.", 400)
    try:
        database.disable_device(device_id)
        return jsonify({"deleted": True})
    except Exception:
        LOGGER.exception("Unable to remove configured device")
        return _json_error("Impossibile rimuovere il dispositivo.", 500)


@app.get("/api/config/export")
def api_export_config():
    try:
        payload = {
            "format": "lan-watchdog-config",
            "version": 1,
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "notification_position": database.get_notification_position(),
            "devices": database.get_device_configs(include_inactive=True),
        }
        return Response(
            json.dumps(payload, ensure_ascii=False, indent=2),
            mimetype="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="lan-watchdog-config.json"'
            },
        )
    except Exception:
        LOGGER.exception("Unable to export application configuration")
        return _json_error("Impossibile esportare la configurazione.", 500)


@app.post("/api/config/import")
def api_import_config():
    devices, notification_position, error = _validate_config_payload(
        request.get_json(silent=True)
    )
    if error:
        return _json_error(error, 400)
    try:
        database.replace_device_configs(devices, notification_position)
        return jsonify(
            {
                "imported": len(devices),
                "notification_position": notification_position,
            }
        )
    except Exception:
        LOGGER.exception("Unable to import application configuration")
        return _json_error("Impossibile importare la configurazione.", 500)


@app.route("/api/users", methods=["GET", "POST"])
def api_users():
    if not _is_admin():
        return _json_error("Permessi insufficienti.", 403)
    if request.method == "GET":
        try:
            return jsonify({"users": database.get_users()})
        except Exception:
            LOGGER.exception("Unable to read users")
            return _json_error("Impossibile leggere gli utenti.", 500)
    username, password, error = _credentials_from_request(
        request.get_json(silent=True)
    )
    if error:
        return _json_error(error, 400)
    try:
        user_id, _ = database.create_user(
            username, generate_password_hash(password)
        )
        return jsonify(
            {"user": {"id": user_id, "username": username, "is_admin": False}}
        ), 201
    except Exception as exc:
        if "UNIQUE constraint failed: users.username" in str(exc):
            return _json_error("Esiste già un utente con questo nome.", 409)
        LOGGER.exception("Unable to create user")
        return _json_error("Impossibile creare l'utente.", 500)


@app.put("/api/users/<int:user_id>/password")
def api_reset_user_password(user_id):
    if not _is_admin():
        return _json_error("Permessi insufficienti.", 403)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("password"), str):
        return _json_error("La password deve essere una stringa.", 400)
    try:
        if not database.get_user_by_id(user_id):
            return _json_error("Utente non trovato.", 404)
        database.update_user_password(
            user_id, generate_password_hash(data["password"])
        )
        return jsonify({"updated": True})
    except Exception:
        LOGGER.exception("Unable to reset user password")
        return _json_error("Impossibile modificare la password.", 500)


@app.delete("/api/users/<int:user_id>")
def api_delete_user(user_id):
    if not _is_admin():
        return _json_error("Permessi insufficienti.", 403)
    if user_id == session.get("user_id"):
        return _json_error(
            "Non puoi eliminare l'utente con cui hai effettuato l'accesso.", 400
        )
    try:
        user = next((item for item in database.get_users() if item["id"] == user_id), None)
        if not user:
            return _json_error("Utente non trovato.", 404)
        if user["is_admin"] and sum(
            item["is_admin"] for item in database.get_users()
        ) <= 1:
            return _json_error(
                "È necessario mantenere almeno un amministratore.", 400
            )
        database.delete_user(user_id)
        return jsonify({"deleted": True})
    except Exception:
        LOGGER.exception("Unable to remove user")
        return _json_error("Impossibile eliminare l'utente.", 500)


@app.get("/")
def index():
    return _render_frontend()


@app.get("/settings")
def settings_page():
    return _render_frontend()


@app.get("/network")
def network_page():
    return _render_frontend()


@app.get("/manifest.webmanifest")
def pwa_manifest():
    app_root = url_for("index")
    response = jsonify(
        {
            "id": app_root,
            "name": "LAN Watchdog",
            "short_name": "LAN Watchdog",
            "description": "Monitoraggio della rete locale",
            "lang": "it-IT",
            "start_url": app_root,
            "scope": app_root,
            "display": "standalone",
            "background_color": "#0b1220",
            "theme_color": "#0b1220",
            "icons": [
                {
                    "src": url_for("static", filename="pwa/icon-192.png"),
                    "sizes": "192x192",
                    "type": "image/png",
                },
                {
                    "src": url_for("static", filename="pwa/icon-512.png"),
                    "sizes": "512x512",
                    "type": "image/png",
                    "purpose": "any maskable",
                },
            ],
        }
    )
    response.mimetype = "application/manifest+json"
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/service-worker.js")
def pwa_service_worker():
    response = send_from_directory(
        os.path.join(app.static_folder, "pwa"),
        "service-worker.js",
        mimetype="application/javascript",
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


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
        manifest_url=url_for("pwa_manifest"),
        pwa_icon_url=url_for("static", filename="pwa/icon-192.png"),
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


@app.get("/api/network")
def api_network():
    try:
        snapshot = get_network_snapshot()
        configured_devices = {
            item["ip"]: item["name"]
            for item in database.get_device_configs(include_inactive=True)
        }
        for neighbor in snapshot["neighbors"]:
            neighbor["device_name"] = configured_devices.get(neighbor["ip"])
        snapshot["default_gateway"] = next(
            (
                interface["gateway"]
                for interface in snapshot["interfaces"]
                if interface["gateway"]
            ),
            None,
        )
        snapshot["generated_at"] = datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )
        return jsonify(snapshot)
    except Exception:
        LOGGER.exception("Unable to read local network information")
        return _json_error("Impossibile leggere le informazioni della rete locale.", 500)


@app.post("/api/devices/<device_id>/details")
def api_device_details(device_id):
    data = request.get_json(silent=True)
    protocol = data.get("protocol") if isinstance(data, dict) else None
    if not isinstance(protocol, str) or protocol not in ("udp", "icmp", "tcp"):
        return _json_error(
            "Il protocollo deve essere 'udp', 'icmp' oppure 'tcp'.", 400
        )

    try:
        device = next(
            (
                item
                for item in database.get_device_configs()
                if item["id"] == device_id
            ),
            None,
        )
        if device is None:
            return _json_error("Dispositivo non trovato o non attivo.", 404)

        now = datetime.now(timezone.utc)
        uptime = database.get_uptime(
            device_id, now - timedelta(hours=24), now
        )
        current = next(
            (
                item
                for item in monitor.snapshot()
                if item["id"] == device_id
            ),
            {},
        )
        traceroute = run_traceroute(device["ip"], protocol)
        neighbor = get_neighbor_info(device["ip"])
        return jsonify(
            {
                "device": {
                    "id": device["id"],
                    "name": device["name"],
                    "ip": device["ip"],
                    "current_status": current.get("current_status", "UNKNOWN"),
                    "latency_ms": current.get("latency_ms"),
                    "packet_loss": current.get("packet_loss"),
                    "last_check": current.get("last_check"),
                    "last_success": current.get("last_success"),
                    "consecutive_failures": current.get("consecutive_failures", 0),
                    "daily_uptime_percent": _uptime_percent(uptime),
                },
                "neighbor": neighbor,
                "traceroute": traceroute,
            }
        )
    except TracerouteUnavailable as exc:
        return _json_error(str(exc), 503)
    except Exception:
        LOGGER.exception("Unable to load device diagnostic details")
        return _json_error("Impossibile recuperare i dettagli del dispositivo.", 500)


@app.post("/api/devices/<device_id>/link-test")
def api_device_link_test(device_id):
    try:
        device = next(
            (
                item
                for item in database.get_device_configs()
                if item["id"] == device_id
            ),
            None,
        )
        if device is None:
            return _json_error("Dispositivo non trovato o non attivo.", 404)
        return jsonify(run_link_test(device["ip"]))
    except Exception:
        LOGGER.exception("Unable to run device link test")
        return _json_error("Impossibile eseguire il test del collegamento.", 500)


@app.route("/api/settings", methods=["GET", "PUT"])
def api_settings():
    if request.method == "GET":
        try:
            return jsonify(
                {
                    "notification_position": database.get_notification_position(),
                    "monitoring_enabled": monitor.enabled,
                    "default_ping_interval_seconds": Config.MONITOR_INTERVAL_SECONDS,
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
    if device_id and device_id not in {
        device["id"] for device in database.get_device_configs()
    }:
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
        for device in database.get_device_configs():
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