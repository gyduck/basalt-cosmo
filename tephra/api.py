"""Core API endpoints: state, settings, heartbeat, session.

These four families form the console's lifeline (CLEANROOM-SPEC.md section 4):
/api/state aggregates engine, settings, machine and model information; 
/api/settings reads and writes the persisted configuration; /api/heartbeat 
receives the UI liveness signal the watchdog consults; /api/session reports
and steers the login state. Later milestones extend the same router with
engine, model, chat, hardware and log endpoints.
"""

from __future__ import annotations

import os
import platform
import time

from .settings_schema import SettingsValueError
from .webserver import ApiError, TephraHttpService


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
    """Registers the core endpoints on an TephraHttpService.

    The app object supplies: settings store, session manager, engine status
    holder, heartbeat bookkeeping and the resolved service mode.
    """

    def __init__(self, service: TephraHttpService, app):
        self.app = app
        service.route("GET", "/api/state", self.get_state)
        service.route("GET", "/api/settings", self.get_settings)
        service.route("POST", "/api/settings", self.post_settings)
        service.route("POST", "/api/heartbeat", self.post_heartbeat)
        service.route("GET", "/api/session", self.get_session)
        service.route("POST", "/api/session", self.post_session)
        service.route("POST", "/api/engine/start", self.engine_start)
        service.route("POST", "/api/engine/stop", self.engine_stop)
        service.route("POST", "/api/engine/restart", self.engine_restart)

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
