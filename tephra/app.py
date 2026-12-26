"""Assembly layer: wires store, sessions, engine status and the HTTP service.

TephraApp owns the runtime objects of one launcher instance and exposes the
pieces the API and the (future) watchdog need: the settings store, the
session manager, an engine status holder, heartbeat bookkeeping and the
resolved service mode. The service mode follows maintenance answer A3:

  * "window"   -- a windowed console form (edge/browser/webview);
  * "web"      -- pure web serving, no window of its own;
  * "headless" -- started with --no-window / --keep-alive; the watchdog
                 stays disabled and missing heartbeats never retire us.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Optional

from .api import CoreApi
from .chat import ChatService
from .engine_control import EngineController
from .engine_manage import EngineManager, FixManager
from .hw import HardwareSampler
from .models_manage import ModelManager
from .tools import ExternalToolsStore
from .session import SessionManager
from .settings_store import SettingsStore
from .watchdog import Watchdog
from .webserver import TephraHttpService, TephraServer

WINDOW_MODES = ("edge", "browser", "window")

# Console bind addresses: the loopback default and the LAN-wide override
# that web_lan switches to (maintenance answer A7).
LOOPBACK_BIND = "127.0.0.1"
LAN_BIND = "0.0.0.0"


def derive_service_mode(window_mode: str) -> str:
    """Map a window_mode setting onto the A3 run-mode vocabulary."""
    return "window" if window_mode in WINDOW_MODES else "web"


class TephraApp:
    def __init__(self, data_dir: str, ui_dir: Optional[str] = None,
                 service_mode: Optional[str] = None):
        self.data_dir = os.path.abspath(data_dir)
        os.makedirs(self.data_dir, exist_ok=True)
        self.settings = SettingsStore(os.path.join(self.data_dir, "settings.json"))
        self.sessions = SessionManager(
            os.path.join(self.data_dir, "auth.json"),
            settings_getter=self.settings.get)
        self.engine = EngineController(self)
        self.engines = EngineManager(self)
        self.fixes = FixManager(self)
        self.models = ModelManager(self)
        self.chat = ChatService(self)
        self.hw = HardwareSampler(self)
        self.tools = ExternalToolsStore(self.data_dir)
        self.watchdog = None
        self.last_heartbeat: Optional[float] = None
        self.window_open: Optional[bool] = None
        if service_mode in ("window", "web", "headless"):
            self.service_mode = service_mode
        elif service_mode is None:
            self.service_mode = derive_service_mode(
                str(self.settings.get("window_mode")))
        else:
            raise ValueError("service_mode must be window, web or headless")
        self.service = TephraHttpService(static_dir=ui_dir)
        CoreApi(self.service, self)
        self._server: Optional[TephraServer] = None
        self.rebind_error: Optional[str] = None
        self._launch_host: Optional[str] = None
        self._port_override: Optional[int] = None
        self._console_serving = False
        self._stopped_event = threading.Event()
        # web_lan and ui_port decide where the console listens; keep the
        # live socket in step with writes coming through any route.
        self.settings.subscribe(self._settings_key_changed)

    # ------------------------------------------------------------- heartbeat
    def note_heartbeat(self, window_open: Optional[bool] = None) -> None:
        self.last_heartbeat = time.monotonic()
        if isinstance(window_open, bool):
            self.window_open = window_open

    def heartbeat_age(self) -> Optional[float]:
        if self.last_heartbeat is None:
            return None
        return time.monotonic() - self.last_heartbeat

    # ---------------------------------------------------------------- engine
    def engine_status(self) -> dict:
        """Current engine phase snapshot, whatever holds control now."""
        return self.engine.status()

    # ---------------------------------------------------------------- models
    def list_model_packages(self) -> list:
        """Enumerate model packages found under the configured folders.

        Every immediate subdirectory of every configured models_dirs entry is
        treated as one model package. Missing directories are skipped.
        """
        found = []
        for root in self.settings.get("models_dirs"):
            if not os.path.isdir(root):
                continue
            try:
                names = sorted(os.listdir(root))
            except OSError:
                continue
            for name in names:
                full = os.path.join(root, name)
                if os.path.isdir(full):
                    found.append({"name": name, "path": full})
        return found

    # -------------------------------------------------------------- watchdog
    def attach_watchdog(self, exit_fn=None) -> Watchdog:
        """Create and start the watchdog for this app's run mode.

        Retiring stops the engine first when stop_engine_on_exit is set,
        then calls exit_fn (default: interpreter exit).
        """
        import sys

        def retire(reason: str) -> None:
            if self.settings.get("stop_engine_on_exit"):
                try:
                    self.engine.stop()
                except Exception:
                    pass
            (exit_fn or sys.exit)(0)

        self.watchdog = Watchdog(self, on_retire=retire)
        self.watchdog.start_background()
        return self.watchdog

    # ------------------------------------------------------ console reachability
    def _settings_key_changed(self, key: str, value) -> None:
        """Follow web_lan/ui_port writes with a socket resync (answer A7).

        Each key drives its own dimension of the bind: web_lan picks the
        address, ui_port picks the port. A failure is recorded on
        rebind_error instead of raising: the settings write itself already
        succeeded, through whatever route produced it.
        """
        if key == "web_lan":
            self.rebind_error = self.rebind_console(
                host=self.console_host_wanted())
        elif key == "ui_port":
            self.rebind_error = self.rebind_console(port=int(value))

    def console_host_wanted(self) -> str:
        """Bind address the current web_lan setting asks for."""
        if self.settings.get("web_lan"):
            return LAN_BIND
        return self._launch_host or LOOPBACK_BIND

    def console_host(self) -> str:
        """Address the live socket listens on (wanted address while down)."""
        if self._server is not None:
            return self._server.host
        return self.console_host_wanted()

    def console_port(self) -> int:
        """Port the console listens on (configured port while not up)."""
        if self._server is not None:
            return self._server.port
        if self._port_override is not None:
            return self._port_override
        return int(self.settings.get("ui_port"))

    def rebind_console(self, host: Optional[str] = None,
                       port: Optional[int] = None) -> Optional[str]:
        """Swap the listening socket to a new host/port.

        A None dimension keeps whatever the current socket uses. Returns
        None when the socket now matches the request (or nothing needed
        doing) and an error message otherwise. The replacement is created
        before the old socket closes, so a failed bind leaves the current
        console serving; the old socket is retired only once the new one
        exists.
        """
        server = self._server
        if server is None:
            return None       # nothing listening; start() applies settings
        wanted_host = host if host is not None else server.host
        wanted_port = port if port is not None else server.port
        if server.host == wanted_host and server.port == wanted_port:
            return None
        try:
            replacement = TephraServer(self.service, host=wanted_host,
                                       port=wanted_port)
        except OSError as exc:
            return "console rebind failed: %s" % exc
        keep_serving = server.is_serving
        server.stop()
        self._server = replacement
        if keep_serving:
            replacement.start_background()
        return None

    def console_serving(self) -> bool:
        """True between start() and stop()."""
        return self._console_serving

    def wait_until_stopped(self, timeout: Optional[float] = None) -> bool:
        """Block until stop() retires the console.

        The entry point parks here instead of on one server object: the
        /api/web route may replace the listening socket underneath a
        running launcher, and the wait must survive that swap.
        """
        return self._stopped_event.wait(timeout)

    # ---------------------------------------------------------------- server
    def start(self, host: str = LOOPBACK_BIND, port: Optional[int] = None) -> TephraServer:
        if self._server is not None:
            return self._server
        self._launch_host = host
        if port is not None and port != 0:
            # 0 means an ephemeral pick: nothing sticky to remember
            self._port_override = int(port)
        bind_host = host
        if self.settings.get("web_lan"):
            bind_host = LAN_BIND   # a saved LAN flip applies from the first boot
        chosen = port if port is not None else int(self.settings.get("ui_port"))
        self._server = TephraServer(self.service, host=bind_host, port=chosen)
        self._console_serving = True
        self._stopped_event.clear()
        return self._server

    def stop(self) -> None:
        self._console_serving = False
        if self._server is not None:
            self._server.stop()
            self._server = None
        self._stopped_event.set()
