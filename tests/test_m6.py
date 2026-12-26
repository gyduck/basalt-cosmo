"""Milestone 6 tests: model management, chat relay, hardware sampling,
incremental logs, and the new HTTP surface.

Hardware tests inject the nvidia-smi command result, so the monitor logic
is exercised without requiring a GPU.
"""

import json
import os
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request

from tephra.app import TephraApp
from tephra.chat import ChatService
from tephra.engine_control import EngineController
from tephra.hw import (HardwareSampler, celsius_to_fahrenheit,
                       parse_nvidia_smi)
from tephra.models_manage import ModelManager


SMI_FIXTURE = (
    "NVIDIA GeForce RTX 4090, 45, 120.5, 8192, 24576, 4\n"
    "NVIDIA GeForce RTX 3060, 38, 45.0, 4096, 12288, 3\n"
)


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-m6-")
        self.root = os.path.join(self.tmp, "models")
        os.makedirs(os.path.join(self.root, "alpha"))
        os.makedirs(os.path.join(self.root, "beta"))
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")
        self.app.settings.set("models_dirs", [self.root])
        self.mgr = self.app.models

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_list_and_current_flag(self):
        view = self.mgr.list()
        names = sorted(p["name"] for p in view["packages"])
        self.assertEqual(names, ["alpha", "beta"])
        self.assertFalse(any(p["current"] for p in view["packages"]))
        result = self.mgr.pick(os.path.join(self.root, "beta"))
        self.assertTrue(result["ok"])
        view = self.mgr.list()
        current = [p["name"] for p in view["packages"] if p["current"]]
        self.assertEqual(current, ["beta"])
        self.assertEqual(self.app.settings.get("auto_model"),
                         os.path.join(self.root, "beta"))

    def test_pick_rejects_outsider(self):
        outside = os.path.join(self.tmp, "elsewhere")
        os.makedirs(outside)
        result = self.mgr.pick(outside)
        self.assertFalse(result["ok"])
        result = self.mgr.pick(os.path.join(self.root, "ghost"))
        self.assertFalse(result["ok"])

    def test_import_widens_search(self):
        other_root = os.path.join(self.tmp, "extra", "weights")
        os.makedirs(other_root)
        result = self.mgr.import_model(other_root)
        self.assertTrue(result["ok"], result)
        self.assertIn(os.path.join(self.tmp, "extra"),
                      self.app.settings.get("models_dirs"))
        view = self.mgr.list()
        self.assertIn("weights", [p["name"] for p in view["packages"]])


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-chat-")
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")
        self.calls = []

        def fake_fetch(url, payload, headers):
            self.calls.append((url, payload, headers))
            return {"choices": [{"message": {"content": "pong"},
                                 "finish_reason": "stop"}],
                    "future_field": 1}

        self.svc = ChatService(self.app, fetcher=fake_fetch)
        self.app.chat = self.svc
        self.app.engine.phase = "loaded"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_relay_with_latency_stats(self):
        result = self.svc.complete([{"role": "user", "content": "ping"}],
                                    temperature=0.3)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["reply"], "pong")
        self.assertIn("latency_seconds", result["stats"])
        self.assertGreaterEqual(result["stats"]["latency_seconds"], 0)
        url, payload, headers = self.calls[0]
        self.assertIn("/v1/chat/completions", url)
        self.assertEqual(payload["temperature"], 0.3)

    def test_engine_not_loaded(self):
        self.app.engine.phase = "idle"
        result = self.svc.complete([{"role": "user", "content": "ping"}])
        self.assertFalse(result["ok"])
        self.assertIn("not loaded", result["message"])

    def test_empty_messages(self):
        result = self.svc.complete([])
        self.assertFalse(result["ok"])

    def test_unparseable_reply(self):
        def weird_fetch(url, payload, headers):
            return {"choices": []}

        self.svc._fetch = weird_fetch
        result = self.svc.complete([{"role": "user", "content": "x"}])
        self.assertFalse(result["ok"])


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-hw-")
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_parse_nvidia_smi(self):
        gpus = parse_nvidia_smi(SMI_FIXTURE)
        self.assertEqual(len(gpus), 2)
        self.assertEqual(gpus[0]["name"], "NVIDIA GeForce RTX 4090")
        self.assertEqual(gpus[0]["temperature_c"], 45.0)
        self.assertEqual(gpus[0]["power_draw_w"], 120.5)
        self.assertEqual(gpus[0]["memory_used_mib"], 8192)
        self.assertEqual(gpus[0]["pcie_link_gen"], 4)
        self.assertEqual(gpus[0]["source"], "nvidia-smi")

    def test_parse_tolerates_shapes(self):
        short = parse_nvidia_smi("Some GPU, 50, 10.0")
        self.assertEqual(len(short), 1)
        self.assertIsNone(short[0]["pcie_link_gen"])
        extra = parse_nvidia_smi("GPU, 40, 5.0, 1, 2, 3, surprise")
        self.assertEqual(extra[0]["pcie_link_gen"], 3)
        self.assertEqual(parse_nvidia_smi(""), [])
        self.assertEqual(parse_nvidia_smi("\n\n"), [])

    def test_fahrenheit_conversion(self):
        self.assertAlmostEqual(celsius_to_fahrenheit(100), 212.0)
        self.assertAlmostEqual(celsius_to_fahrenheit(0), 32.0)

    def test_sample_with_injected_gpu(self):
        sampler = HardwareSampler(self.app,
                                  run_command=lambda cmd: SMI_FIXTURE)
        snap = sampler.sample()
        self.assertTrue(snap["gpu"]["available"])
        self.assertEqual(len(snap["gpu"]["gpus"]), 2)
        self.assertEqual(snap["peaks"]["gpu_temperature_c"], 45.0)
        self.assertEqual(snap["peaks"]["gpu_power_w"], 120.5)
        # peaks are remembered across samples
        snap2 = sampler.sample()
        self.assertEqual(snap2["peaks"]["gpu_temperature_c"], 45.0)

    def test_sample_fahrenheit_renders(self):
        sampler = HardwareSampler(self.app,
                                  run_command=lambda cmd: SMI_FIXTURE)
        snap = sampler.sample(units="f")
        self.assertEqual(snap["units"], "f")
        self.assertAlmostEqual(snap["gpu"]["gpus"][0]["temperature_c"],
                               113.0, places=1)

    def test_unavailable_items_carry_reasons(self):
        def failing(cmd):
            raise OSError("no driver")

        sampler = HardwareSampler(self.app, run_command=failing)
        snap = sampler.sample()
        self.assertFalse(snap["gpu"]["available"])
        reasons = {u["item"]: u["reason"] for u in snap["unavailable"]}
        self.assertIn("gpu", reasons)
        self.assertIn("no driver", reasons["gpu"])


class LogAndHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-m6h-")
        self.root = os.path.join(self.tmp, "models")
        os.makedirs(os.path.join(self.root, "alpha"))
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")
        self.app.settings.set("models_dirs", [self.root])
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        req = urllib.request.Request(self.base + path, data=data,
                                     method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_models_endpoints(self):
        status, body = self._request("GET", "/api/models")
        self.assertEqual(status, 200)
        self.assertEqual([p["name"] for p in body["packages"]], ["alpha"])
        status, body = self._request("POST", "/api/models/pick",
                                     {"path": os.path.join(self.root, "alpha")})
        self.assertEqual(status, 200)
        status, body = self._request("POST", "/api/models/pick",
                                     {"path": os.path.join(self.tmp, "ghost")})
        self.assertEqual(status, 404)

    def test_chat_requires_loaded_engine(self):
        status, body = self._request("POST", "/api/chat",
                                     {"messages": [{"role": "user",
                                                    "content": "hi"}]})
        self.assertEqual(status, 409)
        self.assertIn("not loaded", body["message"])

    def test_hw_endpoint(self):
        status, body = self._request("GET", "/api/hw")
        self.assertEqual(status, 200)
        for key in ("gpu", "memory", "disk", "cpu", "peaks", "unavailable"):
            self.assertIn(key, body)
        status, body = self._request("GET", "/api/hw?units=f")
        self.assertEqual(status, 200)
        self.assertEqual(body["units"], "f")

    def test_logs_incremental(self):
        controller = EngineController(self.app)
        self.app.engine = controller
        os.makedirs(os.path.dirname(controller.log_path), exist_ok=True)
        with open(controller.log_path, "w", encoding="utf-8") as fh:
            fh.write("line one\nline two\nline three\n")
        status, body = self._request("GET", "/api/logs?after=0")
        self.assertEqual(status, 200)
        self.assertEqual(body["lines"], ["line one", "line two", "line three"])
        self.assertEqual(body["total"], 3)
        status, body = self._request("GET", "/api/logs?after=2")
        self.assertEqual(body["lines"], ["line three"])

if __name__ == "__main__":
    unittest.main()
