"""Milestone 3 tests: version resolution, engine lifecycle, watchdog modes.

The engine used in lifecycle tests is a generated engine.py stub (the fake
engine convention from design decision 7): it binds the requested port and
answers whatever arrives, which is exactly what the readiness probe needs.
"""

import json
import os
import shutil
import socket
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from tephra.app import TephraApp
from tephra.engine_control import EngineController, port_is_busy
from tephra.engine_versions import (compare_versions, find_engine_executable,
                                    newest_version_name, parse_version,
                                    resolve_engine_dir)
from tephra.watchdog import Watchdog


GOOD_ENGINE_LINES = [
    "import socket, sys",
    "port = int(sys.argv[sys.argv.index(\"--port\") + 1])",
    "host = sys.argv[sys.argv.index(\"--host\") + 1]",
    "srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)",
    "srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)",
    "srv.bind((host, port))",
    "srv.listen(16)",
    "srv.settimeout(120)",
    "while True:",
    "    try:",
    "        conn, _ = srv.accept()",
    "    except OSError:",
    "        break",
    "    try:",
    "        conn.recv(4096)",
    "        conn.sendall(b'HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\n\\r\\nok')",
    "    except OSError:",
    "        pass",
    "    conn.close()",
]

DYING_ENGINE = "import sys\nsys.exit(3)\n"


def free_port() -> int:
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    port = holder.getsockname()[1]
    holder.close()
    return port


class VersionResolutionTests(unittest.TestCase):
    def test_parse_variants(self):
        self.assertEqual(parse_version("1.2.3"), ((1, 2, 3), None))
        self.assertEqual(parse_version("v10.20.30"), ((10, 20, 30), None))
        self.assertEqual(parse_version("2.0-rc1"), ((2, 0), "rc1"))
        self.assertEqual(parse_version("1.0-alpha.2"), ((1, 0), "alpha.2"))
        self.assertIsNone(parse_version("abc"))
        self.assertIsNone(parse_version("1..2"))
        self.assertIsNone(parse_version(""))
        self.assertIsNone(parse_version("v"))

    def test_ordering(self):
        self.assertEqual(compare_versions("1.2.3", "1.2.4"), -1)
        self.assertEqual(compare_versions("1.2", "1.2.0"), 0)
        self.assertEqual(compare_versions("1.2", "1.2.1"), -1)
        self.assertEqual(compare_versions("1.0", "1.0-rc1"), 1)
        self.assertEqual(compare_versions("1.0-rc1", "1.0-rc2"), -1)
        self.assertEqual(compare_versions("1.0-rc", "1.0-rc.1"), -1)
        self.assertEqual(compare_versions("1.0-alpha", "1.0-beta"), -1)
        self.assertEqual(compare_versions("1.0-1", "1.0-alpha"), -1)
        self.assertEqual(compare_versions("1.0-2", "1.0-10"), -1)
        self.assertEqual(compare_versions("garbage", "1.0"), -1)

    def test_newest_version_name(self):
        names = ["1.0.0", "1.2.0", "2.0-rc1", "notes", "1.10.0"]
        self.assertEqual(newest_version_name(names), "2.0-rc1")
        self.assertEqual(newest_version_name(["notes"]), None)

    def test_resolve_engine_dir(self):
        tmp = tempfile.mkdtemp(prefix="tephra-ver-")
        try:
            repo = os.path.join(tmp, "engines")
            for name in ("1.0.0", "1.2.0", "2.0-rc1", "misc-notes"):
                os.makedirs(os.path.join(repo, name))
            got = resolve_engine_dir(repo)
            self.assertIsNotNone(got)
            self.assertEqual(os.path.basename(got[0]), "2.0-rc1")
            direct = resolve_engine_dir(os.path.join(repo, "1.0.0"))
            self.assertEqual(direct[1], "1.0.0")
            self.assertIsNone(resolve_engine_dir(""))
            self.assertIsNone(resolve_engine_dir(os.path.join(tmp, "ghost")))
            empty_repo = os.path.join(tmp, "empty")
            os.makedirs(empty_repo)
            self.assertIsNone(resolve_engine_dir(empty_repo))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_find_engine_executable(self):
        tmp = tempfile.mkdtemp(prefix="tephra-exe-")
        try:
            with open(os.path.join(tmp, "engine.py"), "w") as fh:
                fh.write("pass")
            path, via_python = find_engine_executable(tmp)
            self.assertEqual(path, os.path.join(tmp, "engine.py"))
            self.assertTrue(via_python)
            native = "engine.exe" if os.name == "nt" else "engine.bin"
            with open(os.path.join(tmp, native), "w") as fh:
                fh.write("x")
            path, via_python = find_engine_executable(tmp)
            self.assertEqual(path, os.path.join(tmp, native))
            self.assertFalse(via_python)
            self.assertIsNone(find_engine_executable(tempfile.mkdtemp()))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class EngineControlTests(unittest.TestCase):
    """Lifecycle against a generated engine.py stub."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-ctl-")
        self.data_dir = os.path.join(self.tmp, "data")
        self.repo = os.path.join(self.tmp, "engines")
        version_dir = os.path.join(self.repo, "9.9.9")
        os.makedirs(version_dir)
        self.engine_path = os.path.join(version_dir, "engine.py")
        self.models_dir = os.path.join(self.tmp, "models")
        os.makedirs(os.path.join(self.models_dir, "pkg-one"))
        self.port = free_port()
        self.app = TephraApp(self.data_dir, service_mode="web")
        self.app.settings.update({
            "engine_dir": self.repo,
            "python": sys.executable,
            "host": "127.0.0.1",
            "port": self.port,
            "models_dirs": [self.models_dir],
        }, privileged=True)
        self.ctl = EngineController(self.app, ready_timeout=20,
                                    probe_interval=0.1)
        self.app.engine = self.ctl

    def tearDown(self):
        try:
            self.ctl.stop()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_engine(self, source: str) -> None:
        with open(self.engine_path, "w", encoding="utf-8") as fh:
            fh.write(source)

    def test_start_stop_restart_cycle(self):
        self._write_engine("\n".join(GOOD_ENGINE_LINES) + "\n")
        result = self.ctl.start()
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.ctl.phase, "loaded")
        self.assertEqual(self.ctl.version, "9.9.9")
        status = self.ctl.status()
        self.assertIsNotNone(status["pid"])
        self.assertEqual(status["port"], self.port)
        self.assertTrue(port_is_busy("127.0.0.1", self.port))
        stopped = self.ctl.stop()
        self.assertTrue(stopped["ok"])
        self.assertEqual(self.ctl.phase, "idle")
        self.assertIsNone(self.ctl.status()["pid"])
        restarted = self.ctl.restart()
        self.assertTrue(restarted["ok"], restarted)
        self.assertEqual(self.ctl.phase, "loaded")

    def test_early_death_lands_in_error(self):
        self._write_engine(DYING_ENGINE)
        result = self.ctl.start()
        self.assertFalse(result["ok"])
        self.assertEqual(self.ctl.phase, "error")
        self.assertIn("exited early", result["message"])

    def test_busy_port_refuses_start(self):
        self._write_engine("\n".join(GOOD_ENGINE_LINES) + "\n")
        blocker = socket.socket()
        blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        blocker.bind(("127.0.0.1", self.port))
        blocker.listen(4)
        try:
            result = self.ctl.start()
            self.assertFalse(result["ok"])
            self.assertIn("busy", result["message"])
        finally:
            blocker.close()

    def test_missing_model_refuses_start(self):
        self._write_engine("\n".join(GOOD_ENGINE_LINES) + "\n")
        self.app.settings.update({"models_dirs": []})
        result = self.ctl.start()
        self.assertFalse(result["ok"])
        self.assertIn("model", result["message"])

    def test_missing_engine_dir_refuses_start(self):
        self._write_engine("\n".join(GOOD_ENGINE_LINES) + "\n")
        self.app.settings.set("engine_dir", "", privileged=True)
        result = self.ctl.start()
        self.assertFalse(result["ok"])
        self.assertEqual(self.ctl.phase, "error")


class WatchdogModeTests(unittest.TestCase):
    """A3: mode is explicit, and each mode follows its own rule."""

    def _app(self, mode):
        tmp = tempfile.mkdtemp(prefix="tephra-wd-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return TephraApp(os.path.join(tmp, "d"), service_mode=mode)

    def _go_stale(self, app, seconds=100):
        app.note_heartbeat()
        app.last_heartbeat = time.monotonic() - seconds

    def test_mode_recorded(self):
        for mode in ("window", "web", "headless"):
            app = self._app(mode)
            wd = Watchdog(app, on_retire=lambda r: None)
            self.assertEqual(wd.mode, mode)

    def test_web_mode_stale_retires(self):
        app = self._app("web")
        wd = Watchdog(app, on_retire=lambda r: None)
        self.assertIsNone(wd.check_once())
        app.note_heartbeat()
        self.assertIsNone(wd.check_once())
        self._go_stale(app)
        reason = wd.check_once()
        self.assertIsNotNone(reason)
        self.assertIn("web", reason)

    def test_window_mode_needs_dead_window(self):
        app = self._app("window")
        alive = {"value": True}
        wd = Watchdog(app, on_retire=lambda r: None,
                      window_alive=lambda: alive["value"])
        self._go_stale(app)
        self.assertIsNone(wd.check_once())
        alive["value"] = False
        self.assertIsNotNone(wd.check_once())

    def test_headless_mode_disabled(self):
        app = self._app("headless")
        wd = Watchdog(app, on_retire=lambda r: None)
        self._go_stale(app)
        self.assertFalse(wd.enabled())
        self.assertIsNone(wd.check_once())

    def test_zero_threshold_disables(self):
        app = self._app("web")
        app.settings.set("watchdog_seconds", 0)
        wd = Watchdog(app, on_retire=lambda r: None)
        self._go_stale(app)
        self.assertFalse(wd.enabled())
        self.assertIsNone(wd.check_once())


class EngineEndpointHttpTests(unittest.TestCase):
    """POST /api/engine/* over real HTTP against the stub engine."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-ep-")
        repo = os.path.join(self.tmp, "engines", "3.1.4")
        os.makedirs(repo)
        with open(os.path.join(repo, "engine.py"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(GOOD_ENGINE_LINES) + "\n")
        models = os.path.join(self.tmp, "models")
        os.makedirs(os.path.join(models, "pkg"))
        self.port = free_port()
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")
        self.app.settings.update({
            "engine_dir": os.path.join(self.tmp, "engines"),
            "python": sys.executable,
            "host": "127.0.0.1",
            "port": self.port,
            "models_dirs": [models],
        }, privileged=True)
        self.app.engine = EngineController(self.app, ready_timeout=20,
                                           probe_interval=0.1)
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port

    def tearDown(self):
        self.app.engine.stop()
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path, body=None):
        data = json.dumps(body or {}).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _get_state(self):
        with urllib.request.urlopen(self.base + "/api/state", timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_start_and_stop_over_http(self):
        status, body = self._post("/api/engine/start")
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        engine = self._get_state()["engine"]
        self.assertEqual(engine["phase"], "loaded")
        self.assertEqual(engine["version"], "3.1.4")
        status, body = self._post("/api/engine/stop")
        self.assertEqual(status, 200)
        engine = self._get_state()["engine"]
        self.assertEqual(engine["phase"], "idle")

    def test_start_twice_conflicts(self):
        status, body = self._post("/api/engine/start")
        self.assertEqual(status, 200)
        req = urllib.request.Request(self.base + "/api/engine/start",
                                     data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                status = resp.status
        except urllib.error.HTTPError as exc:
            status = exc.code
        self.assertEqual(status, 409)
        self._post("/api/engine/stop")


if __name__ == "__main__":
    unittest.main()
