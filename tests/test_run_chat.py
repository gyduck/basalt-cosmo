"""Finishing-round tests: functional run page and chat page (F2).

The console copy itself lives in the browser, so this module pins the
backend half (chat relay timing/usage forwarding, history and temperature
pass-through over real HTTP) and the structural half (page markup, observer
and controller wiring, and dictionary coverage of every dynamic string the
controller emits).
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
from tephra.i18n import TRANSLATIONS

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "tephra", "web")


def _read(name):
    with open(os.path.join(WEB_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class ChatRelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-f2-")
        self.app = TephraApp(os.path.join(self.tmp, "data"),
                             service_mode="web")
        self.calls = []

        def rich_fetch(url, payload, headers):
            self.calls.append((url, payload, headers))
            return {"choices": [{"message": {"content": "pong"}}],
                    "timings": {"ttft_ms": 12.3, "decode_tps": 45.6,
                                "prompt_tps": 7.8, "extra": "ignored"},
                    "usage": {"total_tokens": 42}}

        self.app.chat = ChatService(self.app, fetcher=rich_fetch)
        self.app.engine.phase = "loaded"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_timings_and_usage_forwarded(self):
        result = self.app.chat.complete([{"role": "user", "content": "ping"}])
        self.assertTrue(result["ok"], result)
        stats = result["stats"]
        self.assertIn("latency_seconds", stats)
        self.assertEqual(stats["ttft_ms"], 12.3)
        self.assertEqual(stats["decode_tps"], 45.6)
        self.assertEqual(stats["prompt_tps"], 7.8)
        self.assertEqual(stats["total_tokens"], 42)

    def test_history_and_temperature_relayed(self):
        messages = [{"role": "user", "content": "a"},
                    {"role": "assistant", "content": "b"},
                    {"role": "user", "content": "c"}]
        self.app.chat.complete(messages, temperature=0.25)
        _, payload, _ = self.calls[-1]
        self.assertEqual(payload["messages"], messages)
        self.assertEqual(payload["temperature"], 0.25)

    def test_engine_without_timings(self):
        def bare_fetch(url, payload, headers):
            return {"choices": [{"message": {"content": "ok"}}]}

        self.app.chat._fetch = bare_fetch
        result = self.app.chat.complete([{"role": "user", "content": "x"}])
        self.assertTrue(result["ok"])
        self.assertNotIn("ttft_ms", result["stats"])
        self.assertNotIn("total_tokens", result["stats"])

    def test_malformed_metrics_tolerated(self):
        def weird_fetch(url, payload, headers):
            return {"choices": [{"message": {"content": "ok"}}],
                    "timings": {"ttft_ms": "fast", "decode_tps": None},
                    "usage": {"total_tokens": "many"}}

        self.app.chat._fetch = weird_fetch
        result = self.app.chat.complete([{"role": "user", "content": "x"}])
        self.assertTrue(result["ok"])
        self.assertNotIn("ttft_ms", result["stats"])
        self.assertNotIn("decode_tps", result["stats"])
        self.assertNotIn("total_tokens", result["stats"])


class ChatHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-f2h-")
        self.app = TephraApp(os.path.join(self.tmp, "data"),
                             service_mode="web")

        def fake_fetch(url, payload, headers):
            return {"choices": [{"message": {"content": "pong"}}],
                    "timings": {"ttft_ms": 9.0, "decode_tps": 100.0},
                    "usage": {"total_tokens": 7}}

        self.app.chat = ChatService(self.app, fetcher=fake_fetch)
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path, body):
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data,
                                     method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_chat_endpoint_reports_latency_and_timings(self):
        self.app.engine.phase = "loaded"
        status, body = self._post("/api/chat", {
            "messages": [{"role": "user", "content": "hi"}],
            "temperature": 0.4,
        })
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["reply"], "pong")
        self.assertIn("latency_seconds", body["stats"])
        self.assertEqual(body["stats"]["ttft_ms"], 9.0)
        self.assertEqual(body["stats"]["total_tokens"], 7)

    def test_chat_endpoint_requires_loaded_engine(self):
        self.app.engine.phase = "idle"
        status, body = self._post("/api/chat",
                                  {"messages": [{"role": "user",
                                                "content": "hi"}]})
        self.assertEqual(status, 409)


class RunChatAssetTests(unittest.TestCase):
    def test_run_page_markup(self):
        html = _read("index.html")
        for element_id in ("run-model", "run-temperature", "run-context",
                           "run-vram-reserve", "run-kv-resident",
                           "run-max-running", "run-form-state",
                           "run-engine-state", "run-action-state",
                           "run-stats"):
            self.assertIn('id="%s"' % element_id, html)

    def test_chat_page_markup(self):
        html = _read("index.html")
        for element_id in ("chat-summary", "chat-log", "chat-input",
                           "chat-send", "chat-clear"):
            self.assertIn('id="%s"' % element_id, html)

    def test_observer_and_controller_wiring(self):
        i18n_js = _read("i18n.js")
        self.assertIn("rememberSource", i18n_js)
        self.assertIn("data-no-translate", i18n_js)
        app_js = _read("app.js")
        for marker in ("refreshRunPage", "sendChatTurn", "updateChatSummary",
                       "renderEngineState", "renderRunStats",
                       "data-no-translate", "/api/models/pick"):
            self.assertIn(marker, app_js)

    def test_dynamic_copy_is_translated(self):
        app_js = _read("app.js")
        dynamic = ["等待引擎回复…", "轮", "平均延迟", "累计词元",
                   "首 token 延迟", "解码速度", "总延迟", "延迟", "词元",
                   "已保存", "保存失败", "暂无回复", "暂无模型"]
        for text in dynamic:
            self.assertIn(text, app_js,
                          "controller no longer emits %r" % text)
            for locale, table in TRANSLATIONS.items():
                self.assertIn(text, table,
                              "%s missing %r" % (locale, text))


if __name__ == "__main__":
    unittest.main()
