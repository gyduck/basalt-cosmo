"""Milestone 7: the acceptance suite, mirroring CLEANROOM-SPEC.md section 9.

Each test group corresponds to one acceptance bullet of the spec; the
assertions exercise the same behaviours the packaged build must show.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from cosmo.app import CosmoApp
from cosmo.chat import ChatService
from cosmo.engine_control import EngineController, port_is_busy
from cosmo.engine_manage import EngineManager
from cosmo.hw import HardwareSampler
from cosmo.i18n import TRANSLATIONS
from cosmo.instance import (AutostartRegistrar, InstanceLock,
                             InstanceLockedError, is_elevated, pid_alive)
from cosmo.settings_store import SettingsStore
from cosmo.tools import ExternalToolsStore

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(REPO_ROOT, "cosmo", "web")

SMI_ROWS = (
    "Test GPU Alpha, 52, 210.0, 10240, 20480, 4",
    "Test GPU Beta, 33, 15.5, 2048, 8192, 1",
)


def visible_html_strings() -> set:
    with open(os.path.join(WEB_DIR, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    texts = re.findall(r">([^<>]+)<", html)
    texts += re.findall(r'placeholder="([^"]+)"', html)
    return {t.strip() for t in texts if t.strip()}


class EngineMonitorParseAcceptance(unittest.TestCase):
    """§9 first bullet: engine monitor parsing tolerances."""

    def test_layered_json_and_unknown_fields(self):
        raw = {"choices": [{"message": {"content": "hello",
                                        "tool_calls": None},
                           "logprobs": {"tok": [1, 2]},
                           "brand_new_field": {"deep": [True]}}],
               "usage": {"total_tokens": 9},
               "next_version_field": "x"}
        self.assertEqual(ChatService._extract_reply(raw), "hello")

    def test_legacy_text_shape_still_parses(self):
        raw = {"choices": [{"text": "older engines"}]}
        self.assertEqual(ChatService._extract_reply(raw), "older engines")

    def test_unreachable_engine_ok_false(self):
        tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        try:
            app = CosmoApp(os.path.join(tmp, "d"), service_mode="web")
            app.engine.phase = "loaded"

            def dead(url, payload, headers):
                raise OSError("connection refused")

            svc = ChatService(app, fetcher=dead)
            result = svc.complete([{"role": "user", "content": "hi"}])
            self.assertFalse(result["ok"])
            self.assertIn("connection refused", result["message"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SensorParseAcceptance(unittest.TestCase):
    """§9 second bullet: sensor and PCIe parsing with graceful degradation."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        self.app = CosmoApp(os.path.join(self.tmp, "d"), service_mode="web")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pcie_and_power_parse(self):
        sampler = HardwareSampler(self.app,
                                  run_command=lambda cmd: "\n".join(SMI_ROWS))
        snap = sampler.sample()
        self.assertTrue(snap["gpu"]["available"])
        alpha = snap["gpu"]["gpus"][0]
        self.assertEqual(alpha["pcie_link_gen"], 4)
        self.assertEqual(alpha["power_draw_w"], 210.0)
        self.assertEqual(alpha["source"], "nvidia-smi")

    def test_no_sensor_degrades_with_reason(self):
        def no_gpu(cmd):
            raise FileNotFoundError("nvidia-smi missing")

        sampler = HardwareSampler(self.app, run_command=no_gpu)
        snap = sampler.sample()
        self.assertFalse(snap["gpu"]["available"])
        gpu_reason = [u for u in snap["unavailable"] if u["item"] == "gpu"][0]
        self.assertIn("nvidia-smi", gpu_reason["reason"])
        # the rest of the snapshot still renders
        self.assertIn("memory", snap)
        self.assertIn("disk", snap)

    def test_cpu_reading_shape(self):
        sampler = HardwareSampler(self.app,
                                  run_command=lambda cmd: "")
        snap = sampler.sample()
        self.assertGreaterEqual(snap["cpu"]["count"], 1)


class PowerEnergyAcceptance(unittest.TestCase):
    """§9 third bullet: power integration and peak statistics."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        self.app = CosmoApp(os.path.join(self.tmp, "d"), service_mode="web")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_energy_integral_over_one_hour(self):
        # The sampler reads the clock for several delta baselines per sample
        # (utilisation, throughput, energy), so the clock is a stable value
        # that the test advances between samples: the wall-clock gap between
        # the two samples is all the energy integral consumes.
        clock = [1000.0]
        sampler = HardwareSampler(self.app,
                                  run_command=lambda cmd: "\n".join(SMI_ROWS),
                                  time_fn=lambda: clock[0])
        first = sampler.sample()
        self.assertEqual(first["energy_mwh"], 0.0)  # baseline only
        clock[0] = 4600.0  # one hour apart
        second = sampler.sample()
        total_w = 210.0 + 15.5
        self.assertAlmostEqual(second["energy_mwh"], total_w * 1000.0,
                               places=3)  # W * 1h = 1000 * W mWh

    def test_peak_statistics(self):
        outputs = iter(["G, 40, 100.0, 1, 2, 1", "G, 55, 250.0, 3, 4, 2",
                        "G, 41, 120.0, 2, 3, 1"])
        sampler = HardwareSampler(self.app, run_command=lambda cmd: next(outputs))
        sampler.sample()
        sampler.sample()
        sampler.sample()
        self.assertEqual(sampler.peaks["gpu_temperature_c"], 55.0)
        self.assertEqual(sampler.peaks["gpu_power_w"], 250.0)


class SingleInstanceAcceptance(unittest.TestCase):
    """§9 fourth bullet: no double-open; window heartbeat closes the door."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-acc-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_second_start_refuses(self):
        lock = InstanceLock(self.tmp)
        lock.acquire()
        try:
            rival = InstanceLock(self.tmp)
            with self.assertRaises(InstanceLockedError):
                rival.acquire()
        finally:
            lock.release()
        rival = InstanceLock(self.tmp)
        rival.acquire()  # works again after release
        rival.release()

    def test_stale_lock_is_taken_over(self):
        os.makedirs(self.tmp, exist_ok=True)
        lock = InstanceLock(self.tmp, alive_fn=lambda pid: False)
        with open(lock.path, "w") as fh:
            fh.write("424242")
        lock.acquire()  # must not raise although the file exists
        lock.release()

    def test_live_holder_probe(self):
        self.assertTrue(pid_alive(os.getpid()))
        lock = InstanceLock(self.tmp)
        lock.acquire()
        try:
            rival = InstanceLock(self.tmp, alive_fn=lambda pid: True)
            with self.assertRaises(InstanceLockedError):
                rival.acquire()
        finally:
            lock.release()

    def test_window_heartbeat_closes_launcher(self):
        from cosmo.watchdog import Watchdog
        app = CosmoApp(os.path.join(self.tmp, "app"), service_mode="window")
        try:
            retired = []
            alive = {"value": False}
            wd = Watchdog(app, on_retire=retired.append,
                          window_alive=lambda: alive["value"])
            app.note_heartbeat()
            app.last_heartbeat = time.monotonic() - 1000
            reason = wd.check_once()
            self.assertIsNotNone(reason)
            alive["value"] = True
            self.assertIsNone(wd.check_once())
        finally:
            shutil.rmtree(os.path.join(self.tmp, "app"), ignore_errors=True)


class AutostartAcceptance(unittest.TestCase):
    """§9 fifth bullet: elevation probe and startup registration."""

    def test_elevation_probe_returns_bool(self):
        self.assertIsInstance(is_elevated(), bool)

    def test_register_and_unregister(self):
        tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        try:
            reg = AutostartRegistrar(folder_fn=lambda: tmp)
            self.assertFalse(reg.is_registered())
            result = reg.register("python -m cosmo")
            self.assertTrue(result["ok"])
            self.assertTrue(reg.is_registered())
            with open(reg.entry_path(), encoding="utf-8") as fh:
                self.assertIn("python -m cosmo", fh.read())
            reg.unregister()
            self.assertFalse(reg.is_registered())
            self.assertTrue(reg.unregister()["ok"])  # idempotent
            self.assertFalse(reg.register("")["ok"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_window_geometry_memory(self):
        tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        try:
            path = os.path.join(tmp, "settings.json")
            store = SettingsStore(path)
            store.set("window_geometry", {"x": 12, "y": 34,
                                          "width": 1024, "height": 768})
            reloaded = SettingsStore(path)
            self.assertEqual(reloaded.get("window_geometry")["width"], 1024)
            from cosmo.settings_schema import SettingsValueError
            with self.assertRaises(SettingsValueError):
                store.set("window_geometry", {"x": -5})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ExternalToolAcceptance(unittest.TestCase):
    """§9 sixth bullet: preset/harness eligibility and persistence."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        self.tool_dir = os.path.join(self.tmp, "harness-tool")
        os.makedirs(self.tool_dir)
        self.store = ExternalToolsStore(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_eligible_and_ineligible_entries(self):
        ok = self.store.configure("chat", self.tool_dir, preset="p1",
                                  harness="h1")
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["record"]["eligible"])
        bad = self.store.configure("other", os.path.join(self.tmp, "ghost"))
        self.assertTrue(bad["ok"])
        self.assertFalse(bad["record"]["eligible"])
        listing = self.store.list()
        by_id = {e["id"]: e for e in listing}
        self.assertTrue(by_id["chat"]["eligible"])
        self.assertFalse(by_id["other"]["eligible"])
        self.assertIn("does not exist", by_id["other"]["reason"])

    def test_configuration_persists(self):
        self.store.configure("chat", self.tool_dir, preset="px")
        reopened = ExternalToolsStore(self.tmp)
        entry = [e for e in reopened.list() if e["id"] == "chat"][0]
        self.assertEqual(entry["preset"], "px")
        self.assertTrue(entry["eligible"])


class SelfCheckAcceptance(unittest.TestCase):
    """§9 seventh bullet: settings IO, language persistence, source switch."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        self.app = CosmoApp(os.path.join(self.tmp, "data"), service_mode="web")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_settings_roundtrip(self):
        self.app.settings.update({"theme": "light", "max_context": 8192})
        reloaded = SettingsStore(os.path.join(self.app.data_dir, "settings.json"))
        self.assertEqual(reloaded.get("theme"), "light")
        self.assertEqual(reloaded.get("max_context"), 8192)

    def test_language_switch_persists(self):
        self.app.settings.set("locale", "ja")
        reloaded = SettingsStore(os.path.join(self.app.data_dir, "settings.json"))
        self.assertEqual(reloaded.get("locale"), "ja")

    def test_update_source_switch(self):
        mgr = self.app.engines
        self.assertEqual(mgr.active_source()["id"], "cosmo")
        self.app.settings.set("engine_repo", "someone/thing")
        self.assertEqual(mgr.active_source()["id"], "configured")
        seen = {}

        def fake_fetch(url):
            seen["url"] = url
            return {"tag_name": "v0.1", "assets": []}

        mgr._fetch = fake_fetch
        mgr.check()
        self.assertIn("api.github.com/repos/someone/thing", seen["url"])


class PackageVerificationAcceptance(unittest.TestCase):
    """§9 eighth bullet: entry point, API availability, dictionaries,
    and no leftover engine processes.
    """

    def test_module_entry_point_help(self):
        completed = subprocess.run(
            [sys.executable, "-m", "cosmo", "--help"],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(completed.returncode, 0)
        self.assertIn("--data-dir", completed.stdout)

    def test_api_available_and_dictionary_complete(self):
        tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        try:
            import urllib.request
            app = CosmoApp(os.path.join(tmp, "d"), ui_dir=WEB_DIR,
                            service_mode="web")
            server = app.start(port=0)
            server.start_background()
            try:
                base = "http://127.0.0.1:%d" % server.port
                with urllib.request.urlopen(base + "/api/state",
                                            timeout=10) as resp:
                    self.assertEqual(resp.status, 200)
                    json.loads(resp.read().decode("utf-8"))
                with urllib.request.urlopen(base + "/i18n-data.js",
                                            timeout=10) as resp:
                    payload = resp.read().decode("utf-8")
                self.assertIn("window.COSMO_I18N", payload)
            finally:
                app.stop()
            strings = visible_html_strings()
            whitelist = {"Basalt Cosmo", "auto", "light", "dark", "zh-CN",
                         "zh-TW", "en", "ja", "\u2014", "\u00b0C", "\u00b0F",
                         "%", "MB/s", "W",
                         # model source identifiers are technical tags (F9)
                         "huggingface", "modelscope",
                         "Basalt Cosmo \u2014 MIT License \u2014 行为参考 Hjialiang/basalt-launcher(Apache-2.0),实现独立编写"}
            for locale, table in TRANSLATIONS.items():
                missing = {s for s in strings - whitelist if s not in table}
                self.assertFalse(missing, "%s: %s" % (locale, missing))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_no_residual_engine_process(self):
        tmp = tempfile.mkdtemp(prefix="cosmo-acc-")
        try:
            repo = os.path.join(tmp, "engines", "4.2.0")
            os.makedirs(repo)
            engine_source = "\n".join([
                "import socket, sys",
                "port = int(sys.argv[sys.argv.index(\"--port\") + 1])",
                "host = sys.argv[sys.argv.index(\"--host\") + 1]",
                "srv = socket.socket()",
                "srv.bind((host, port))",
                "srv.listen(8)",
                "srv.settimeout(60)",
                "while True:",
                "    srv.accept()[0].close()",
            ])
            with open(os.path.join(repo, "engine.py"), "w",
                      encoding="utf-8") as fh:
                fh.write(engine_source)
            import socket as _socket
            holder = _socket.socket()
            holder.bind(("127.0.0.1", 0))
            port = holder.getsockname()[1]
            holder.close()
            app = CosmoApp(os.path.join(tmp, "d"), service_mode="web")
            app.settings.update({
                "engine_dir": os.path.join(tmp, "engines"),
                "python": sys.executable, "port": port,
                "models_dirs": [os.path.join(tmp, "m")],
            }, privileged=True)
            os.makedirs(os.path.join(tmp, "m", "pkg"))
            ctl = EngineController(app, ready_timeout=20, probe_interval=0.1)
            app.engine = ctl
            result = ctl.start()
            self.assertTrue(result["ok"], result)
            proc = ctl.process
            ctl.stop()
            self.assertIsNotNone(proc.returncode)  # process fully reaped
            self.assertFalse(port_is_busy("127.0.0.1", port))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
