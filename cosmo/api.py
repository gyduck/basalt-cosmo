"""Core API endpoints: state, settings, heartbeat, session.

These four families form the console's lifeline (CLEANROOM-SPEC.md section 4):
/api/state aggregates engine, settings, machine and model information; 
/api/settings reads and writes the persisted configuration; /api/heartbeat 
receives the UI liveness signal the watchdog consults; /api/session reports
and steers the login state. Later milestones extend the same router with
engine, model, chat, hardware, log and LAN console (/api/web) endpoints.
"""

from __future__ import annotations

import os
import platform
import time

from . import web_access
from .i18n import TRANSLATIONS
from .settings_schema import SettingsValueError
from .webserver import ApiError, RawBytes, CosmoHttpService


def machine_info() -> dict:
    """Static facts about the host, safe to expose to the console."""
    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "cpus": os.cpu_count() or 0,
    }


class CoreApi:
    """Registers the core endpoints on a CosmoHttpService.

    The app object supplies: settings store, session manager, engine status
    holder, heartbeat bookkeeping and the resolved service mode.
    """

    def __init__(self, service: CosmoHttpService, app):
        self.app = app
        service.route("GET", "/api/state", self.get_state)
        service.route("GET", "/api/settings", self.get_settings)
        service.route("POST", "/api/settings", self.post_settings)
        service.route("POST", "/api/heartbeat", self.post_heartbeat)
        service.route("GET", "/api/session", self.get_session)
        service.route("POST", "/api/session", self.post_session)
        service.route("GET", "/api/web", self.get_web)
        service.route("POST", "/api/web", self.post_web)
        service.route("GET", "/i18n-data.js", self.i18n_data)
        service.route("POST", "/api/engine/start", self.engine_start)
        service.route("POST", "/api/engine/stop", self.engine_stop)
        service.route("POST", "/api/engine/restart", self.engine_restart)
        service.route("GET", "/api/engines", self.engines_list)
        service.route("POST", "/api/engines/check", self.engines_check)
        service.route("POST", "/api/engines/download", self.engines_download)
        service.route("POST", "/api/engines/download/status", self.download_status)
        service.route("POST", "/api/engines/download/cancel", self.download_cancel)
        service.route("POST", "/api/engines/activate", self.engines_activate)
        service.route("POST", "/api/engines/remove", self.engines_remove)
        service.route("POST", "/api/engines/import", self.engines_import)
        service.route("POST", "/api/engines/reveal", self.engines_reveal)
        service.route("POST", "/api/engines/repair", self.engines_repair)
        service.route("POST", "/api/fix/run", self.fix_run)
        service.route("GET", "/api/fix/status", self.fix_status)
        service.route("GET", "/api/models", self.models_list)
        service.route("POST", "/api/models/pick", self.models_pick)
        service.route("POST", "/api/models/import", self.models_import)
        service.route("POST", "/api/models/download", self.models_download)
        service.route("POST", "/api/models/download/status",
                      self.models_download_status)
        service.route("POST", "/api/models/download/cancel",
                      self.models_download_cancel)
        service.route("POST", "/api/chat", self.chat_complete)
        service.route("GET", "/api/hw", self.hw_sample)
        service.route("GET", "/api/logs", self.logs_tail)
        service.route("GET", "/api/tools", self.tools_list)
        service.route("POST", "/api/tools/configure", self.tools_configure)

    # ----------------------------------------------------------- /api/state
    def get_state(self, request):
        app = self.app
        store = app.settings
        models = app.list_model_packages()
        hb_age = None
        if app.last_heartbeat is not None:
            hb_age = round(time.monotonic() - app.last_heartbeat, 3)
        return 200, {
            "engine": app.engine_status(),
            "settings": store.public_view(
                extra={"password_set": app.sessions.password_set()}),
            "machine": machine_info(),
            "models": models,
            "console": {
                "mode": app.service_mode,
                "heartbeat_age_seconds": hb_age,
                "load_warnings": list(store.load_warnings),
            },
        }

    # -------------------------------------------------------- /api/settings
    def get_settings(self, request):
        store = self.app.settings
        return 200, {"settings": store.all(),
                     "extras": store.extras(),
                     "warnings": list(store.load_warnings)}

    def post_settings(self, request):
        """Apply a partial update. Protected keys need ?privileged=1."""
        body = request.json()
        store = self.app.settings
        privileged = request.flag("privileged")
        try:
            store.update(body, privileged=privileged)
        except SettingsValueError as exc:
            raise ApiError(400, str(exc))
        return 200, {"ok": True, "changed": sorted(body.keys()),
                     "settings": store.all()}

    # -------------------------------------------------------- /api/heartbeat
    def post_heartbeat(self, request):
        """Record UI liveness. Optional window_open flag for window modes.

        Per spec section 6 (maintenance answer A3): the heartbeat is the UI
        liveness signal; what counts as a closed window depends on the run
        mode, which the watchdog interprets.
        """
        body = request.json()
        app = self.app
        app.note_heartbeat(body.get("window_open"))
        return 200, {"ok": True, "mode": app.service_mode}

    # --------------------------------------------------------- /i18n-data
    def i18n_data(self, request):
        """Serve the tested Python dictionaries to the console scripts."""
        import json as _json
        body = "window.COSMO_I18N = " + _json.dumps(
            TRANSLATIONS, ensure_ascii=False) + ";\n"
        return 200, RawBytes(body.encode("utf-8"),
                             "application/javascript; charset=utf-8")

    # ------------------------------------------------------- /api/engines/*
    def engines_list(self, request):
        return 200, self.app.engines.list_versions()

    def engines_check(self, request):
        return 200, self.app.engines.check()

    def engines_download(self, request):
        body = request.json()
        result = self.app.engines.start_download(body.get("version"))
        return (200 if result.get("ok") else 409), result

    def download_status(self, request):
        job = self.app.engines.download
        return 200, job.snapshot() if job is not None else {"state": "none"}

    def download_cancel(self, request):
        result = self.app.engines.cancel_download()
        return (200 if result.get("ok") else 409), result

    def engines_activate(self, request):
        body = request.json()
        result = self.app.engines.activate(str(body.get("path", "")))
        return (200 if result.get("ok") else 409), result

    def engines_remove(self, request):
        body = request.json()
        result = self.app.engines.remove(
            str(body.get("path", "")), bool(body.get("delete_files", False)))
        return (200 if result.get("ok") else 404), result

    def engines_import(self, request):
        body = request.json()
        result = self.app.engines.import_zip(str(body.get("zip", "")))
        return (200 if result.get("ok") else 400), result

    def engines_reveal(self, request):
        body = request.json()
        result = self.app.engines.reveal(str(body.get("path", "")))
        return (200 if result.get("ok") else 404), result

    def engines_repair(self, request):
        body = request.json()
        path = str(body.get("path", ""))
        manager = self.app.engines
        started = manager.start_repair(path)
        return 200, {"ok": True, "repair_started": started,
                     "status": manager.repair_status(path)}

    # ---------------------------------------------------------- /api/models
    def models_list(self, request):
        return 200, self.app.models.list()

    def models_pick(self, request):
        body = request.json()
        result = self.app.models.pick(str(body.get("path", "")))
        return (200 if result.get("ok") else 404), result

    def models_import(self, request):
        body = request.json()
        result = self.app.models.import_model(str(body.get("path", "")))
        return (200 if result.get("ok") else 404), result

    # ------------------------------------------------- /api/models/download
    def models_download(self, request):
        """Direct download: repository ID + file name from the set source."""
        body = request.json()
        result = self.app.models.start_download(
            str(body.get("repo", "")), str(body.get("filename", "")))
        return (200 if result.get("ok") else 409), result

    def models_download_status(self, request):
        return 200, self.app.models.download_status()

    def models_download_cancel(self, request):
        result = self.app.models.cancel_download()
        return (200 if result.get("ok") else 409), result

    # ------------------------------------------------------------- /api/chat
    def chat_complete(self, request):
        body = request.json()
        result = self.app.chat.complete(
            body.get("messages"),
            temperature=body.get("temperature"),
            max_tokens=body.get("max_tokens"))
        return (200 if result.get("ok") else 409), result

    # -------------------------------------------------------------- /api/hw
    def hw_sample(self, request):
        units = request.query.get("units", "c")
        if units not in ("c", "f"):
            units = "c"
        return 200, self.app.hw.sample(units=units)

    # ----------------------------------------------------------- /api/tools
    def tools_list(self, request):
        return 200, {"tools": self.app.tools.list()}

    def tools_configure(self, request):
        body = request.json()
        result = self.app.tools.configure(
            str(body.get("id", "")), str(body.get("path", "")),
            str(body.get("preset", "")), str(body.get("harness", "")))
        return (200 if result.get("ok") else 400), result

    # ------------------------------------------------------------ /api/logs
    def logs_tail(self, request):
        raw = request.query.get("after", "0")
        try:
            after = int(raw)
        except ValueError:
            after = 0
        return 200, self.app.engine.read_logs(after)

    # ----------------------------------------------------------- /api/fix/*
    def fix_run(self, request):
        result = self.app.fixes.run()
        return (200 if result.get("ok") else 409), result

    def fix_status(self, request):
        return 200, self.app.fixes.snapshot()

    # ------------------------------------------------------- /api/engine/*
    def engine_start(self, request):
        result = self.app.engine.start()
        return (200 if result.get("ok") else 409), result

    def engine_stop(self, request):
        result = self.app.engine.stop()
        return 200, result

    def engine_restart(self, request):
        result = self.app.engine.restart()
        return (200 if result.get("ok") else 409), result

    # ------------------------------------------------------------- /api/web
    def get_web(self, request):
        """LAN console summary (spec section 4, maintenance answer A7)."""
        return 200, web_access.build_view(self.app)

    def post_web(self, request):
        """Apply web_lan/web_token and rebind the console socket (A7)."""
        return 200, web_access.apply_request(self.app, request.json())

    # --------------------------------------------------------- /api/session
    def get_session(self, request):
        return 200, self.app.sessions.state()

    def post_session(self, request):
        body = request.json()
        action = body.get("action")
        sessions = self.app.sessions
        if action == "login":
            result = sessions.login(body.get("password", ""))
        elif action == "logout":
            result = sessions.logout(str(body.get("token", "")))
        else:
            raise ApiError(400, "action must be login or logout")
        status = 200 if result.get("ok") else 401
        return status, result
