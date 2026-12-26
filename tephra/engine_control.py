"""Engine process lifecycle: spawn, readiness polling, stop, restart.

The controller turns settings into a running child process:

  * the version directory comes from engine_dir resolution (M3 helper);
  * the program inside it is engine.exe when present, otherwise engine.py
    started through the configured interpreter (design decision 7);
  * the child is handed --host/--port plus any extra_args, and is considered
    loaded once its port accepts a TCP connection within the readiness
    timeout (design decision 5); an early death or a timeout lands in error;
  * start refuses while the model is missing or the port is busy.

Phases: idle -> starting -> loaded | error; stop always returns to idle.
"""

from __future__ import annotations

import os
import shlex
import socket
import subprocess
import sys
import time
from typing import Callable, Optional

from .engine_versions import find_engine_executable, resolve_engine_dir

READY_TIMEOUT_SECONDS = 60.0
PROBE_INTERVAL_SECONDS = 0.25
KILL_GRACE_SECONDS = 5.0


def port_is_busy(host: str, port: int, timeout: float = 0.5) -> bool:
    """True when something already accepts connections on host:port."""
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    try:
        with socket.create_connection((probe_host, port), timeout=timeout):
            return True
    except OSError:
        return False


class EngineController:
    """Owns the engine child process and its phase machine."""

    def __init__(self, app, ready_timeout: float = READY_TIMEOUT_SECONDS,
                 probe_interval: float = PROBE_INTERVAL_SECONDS,
                 sleep_fn: Callable[[float], None] = time.sleep):
        self.app = app
        self.ready_timeout = ready_timeout
        self.probe_interval = probe_interval
        self._sleep = sleep_fn
        self.phase = "idle"
        self.process: Optional[subprocess.Popen] = None
        self.engine_dir: Optional[str] = None
        self.version: Optional[str] = None
        self.error: Optional[str] = None
        self.log_file = None

    # -------------------------------------------------------------- status
    def status(self) -> dict:
        alive = (self.process is not None and self.process.poll() is None)
        return {
            "phase": self.phase,
            "version": self.version,
            "pid": self.process.pid if alive else None,
            "port": int(self.app.settings.get("port")),
            "error": self.error,
        }

    # ------------------------------------------------------------- guards
    def _model_available(self) -> bool:
        auto = str(self.app.settings.get("auto_model") or "")
        if auto:
            return os.path.exists(auto)
        return bool(self.app.list_model_packages())

    def _resolve_launch_target(self):
        """(command list, version directory, version) or (None, message)."""
        store = self.app.settings
        resolved = resolve_engine_dir(str(store.get("engine_dir") or ""))
        if resolved is None:
            return None, "engine directory not configured or empty"
        directory, version = resolved
        found = find_engine_executable(directory)
        if found is None:
            return None, "no engine program inside %s" % directory
        path, via_python = found
        host = str(store.get("host") or "127.0.0.1")
        port = int(store.get("port"))
        command = [path] if not via_python else [
            str(store.get("python") or sys.executable), path]
        command += ["--host", host, "--port", str(port)]
        extra = str(store.get("extra_args") or "").strip()
        if extra:
            command += shlex.split(extra)
        return command, directory, version

    # ------------------------------------------------------------- actions
    def start(self) -> dict:
        if self.phase in ("starting", "loaded"):
            return {"ok": False, "message": "engine already %s" % self.phase}
        store = self.app.settings
        host = str(store.get("host") or "127.0.0.1")
        port = int(store.get("port"))
        if not self._model_available():
            return {"ok": False, "message": "no model available to start"}
        if port_is_busy(host, port):
            return {"ok": False, "message": "port %d is busy" % port}
        target = self._resolve_launch_target()
        if target is None:
            message = "engine directory not configured or empty"
            self.phase = "error"
            self.error = message
            return {"ok": False, "message": message}
        if len(target) == 2:
            message = target[1]
            self.phase = "error"
            self.error = message
            return {"ok": False, "message": message}
        command, directory, version = target
        self.engine_dir = directory
        self.version = version
        self.error = None
        self.phase = "starting"
        self.log_file = self._open_log()
        try:
            self.process = subprocess.Popen(
                command, cwd=directory,
                stdout=self.log_file, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL)
        except OSError as exc:
            self.phase = "error"
            self.error = "spawn failed: %s" % exc
            return {"ok": False, "message": self.error}
        ready = self._wait_ready(host, port)
        if ready == "loaded":
            self.phase = "loaded"
            return {"ok": True, "message": "engine loaded",
                    "version": version}
        self._reap()
        self.phase = "error"
        self.error = ready
        return {"ok": False, "message": ready}

    def _wait_ready(self, host: str, port: int) -> str:
        probe_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            if self.process is not None and self.process.poll() is not None:
                return "engine exited early (code %s)" % self.process.returncode
            try:
                with socket.create_connection((probe_host, port), timeout=0.5):
                    return "loaded"
            except OSError:
                pass
            self._sleep(self.probe_interval)
        return "engine did not become ready within %g seconds" % self.ready_timeout

    def stop(self) -> dict:
        if self.process is None:
            self.phase = "idle"
            return {"ok": True, "message": "engine not running"}
        proc = self.process
        self.process = None
        try:
            proc.terminate()
        except OSError:
            pass
        try:
            proc.wait(timeout=KILL_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=KILL_GRACE_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                pass
        self.phase = "idle"
        self.error = None
        if self.log_file is not None:
            try:
                self.log_file.close()
            except OSError:
                pass
            self.log_file = None
        return {"ok": True, "message": "engine stopped"}

    def restart(self) -> dict:
        stopped = self.stop()
        started = self.start()
        return {"ok": started.get("ok", False),
                "message": "restart: %s" % started.get("message", "?")}

    # ---------------------------------------------------------------- logs
    @property
    def log_path(self) -> str:
        return os.path.join(self.app.data_dir, "logs", "engine.log")

    def _open_log(self):
        directory = os.path.dirname(self.log_path)
        os.makedirs(directory, exist_ok=True)
        return open(self.log_path, "ab")

    def read_logs(self, after: int = 0) -> dict:
        """Incremental engine log view: everything after line index."""
        try:
            with open(self.log_path, "r", encoding="utf-8",
                      errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError:
            lines = []
        start = max(0, int(after))
        return {"lines": lines[start:], "total": len(lines),
                "path": self.log_path}

    def _reap(self) -> None:
        if self.process is None:
            return
        try:
            self.process.kill()
            self.process.wait(timeout=KILL_GRACE_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            pass
