"""Milestone 2 tests: core API endpoints and static serving.

Every test boots a real TephraApp on an ephemeral port inside a temporary
workspace directory, so no state leaks between cases and the whole assembly
(store + sessions + router + static mount) is exercised end to end.
"""

import json
import os
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request

from tephra.app import TephraApp
from tephra.settings_store import SettingsStore


class ApiTestCase(unittest.TestCase):
    """Base case: one launcher instance per test, on a random port."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-test-")
        self.data_dir = os.path.join(self.tmp, "data")
        self.ui_dir = os.path.join(self.tmp, "ui")
        os.makedirs(os.path.join(self.ui_dir, "sub"))
        self._put(os.path.join(self.ui_dir, "index.html"),
                  "<html><body>tephra home</body></html>")
        self._put(os.path.join(self.ui_dir, "sub", "index.html"),
                  "<html><body>tephra sub</body></html>")
        self._put(os.path.join(self.ui_dir, "note.txt"), "plain bytes")
        self.app = TephraApp(self.data_dir, ui_dir=self.ui_dir,
                             service_mode="web")
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _put(path, text):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def _request(self, method, path, body=None):
        url = self.base + path
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method,
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                status = resp.status
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            ctype = exc.headers.get("Content-Type", "")
            status = exc.code
        payload = None
        if "json" in ctype:
            payload = json.loads(raw.decode("utf-8"))
        return status, ctype, raw, payload

    def get(self, path):
        return self._request("GET", path)

    def post(self, path, body=None, query=""):
        return self._request("POST", path + query,
                             body if body is not None else {})


class StateEndpointTests(ApiTestCase):
    def test_state_shape(self):
        status, _, _, body = self.get("/api/state")
        self.assertEqual(status, 200)
        for key in ("engine", "settings", "machine", "models", "console"):
            self.assertIn(key, body)
        self.assertEqual(body["engine"]["phase"], "idle")
        self.assertIsNone(body["engine"]["pid"])
        self.assertIn("os", body["machine"])
        self.assertEqual(body["console"]["mode"], "web")

    def test_settings_masked_in_state_but_full_in_settings(self):
        self.post("/api/settings", {"api_key": "abc123"})
        _, _, _, state = self.get("/api/state")
        self.assertEqual(state["settings"]["api_key"], "\u2022" * 6)
        _, _, _, full = self.get("/api/settings")
        self.assertEqual(full["settings"]["api_key"], "abc123")
        self.assertFalse(state["settings"]["password_set"])

    def test_empty_secret_stays_empty(self):
        _, _, _, state = self.get("/api/state")
        self.assertEqual(state["settings"]["api_key"], "")

    def test_models_scan(self):
        models_root = os.path.join(self.tmp, "models")
        os.makedirs(os.path.join(models_root, "alpha-model"))
        os.makedirs(os.path.join(models_root, "beta-model"))
        self.post("/api/settings", {"models_dirs": [models_root]})
        _, _, _, state = self.get("/api/state")
        names = [m["name"] for m in state["models"]]
        self.assertEqual(names, ["alpha-model", "beta-model"])


class SettingsEndpointTests(ApiTestCase):
    def test_roundtrip_and_persistence(self):
        status, _, _, body = self.post("/api/settings", {"theme": "dark"})
        self.assertEqual(status, 200)
        self.assertIn("theme", body["changed"])
        reloaded = SettingsStore(os.path.join(self.data_dir, "settings.json"))
        self.assertEqual(reloaded.get("theme"), "dark")

    def test_validation_error(self):
        status, _, _, body = self.post("/api/settings", {"theme": "sepia"})
        self.assertEqual(status, 400)
        self.assertIn("theme", body["error"])

    def test_non_object_body(self):
        req = urllib.request.Request(self.base + "/api/settings",
                                     data=b"[1, 2]", method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                status = resp.status
        except urllib.error.HTTPError as exc:
            status = exc.code
        self.assertEqual(status, 400)

    def test_protected_key_needs_privilege(self):
        status, _, _, _ = self.post("/api/settings", {"engine_dir": "X-eng"})
        self.assertEqual(status, 400)
        status, _, _, _ = self.post("/api/settings", {"engine_dir": "X-eng"},
                                    query="?privileged=1")
        self.assertEqual(status, 200)
        reloaded = SettingsStore(os.path.join(self.data_dir, "settings.json"))
        self.assertEqual(reloaded.get("engine_dir"), "X-eng")


class HeartbeatEndpointTests(ApiTestCase):
    def test_heartbeat_recorded(self):
        status, _, _, body = self.post("/api/heartbeat")
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["mode"], "web")
        _, _, _, state = self.get("/api/state")
        self.assertIsNotNone(state["console"]["heartbeat_age_seconds"])

    def test_window_open_flag_recorded(self):
        self.assertIsNone(self.app.window_open)
        self.post("/api/heartbeat", {"window_open": True})
        self.assertTrue(self.app.window_open)
        self.post("/api/heartbeat", {"window_open": False})
        self.assertFalse(self.app.window_open)


class SessionEndpointTests(ApiTestCase):
    def test_first_run_login_sets_password(self):
        status, _, _, body = self.get("/api/session")
        self.assertEqual(status, 200)
        self.assertFalse(body["logged_in"])
        self.assertFalse(body["password_set"])
        status, _, _, body = self.post("/api/session",
                                       {"action": "login", "password": "s3cret"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        token = body["token"]
        status, _, _, body = self.get("/api/session")
        self.assertTrue(body["logged_in"])
        self.assertTrue(body["password_set"])
        self.assertTrue(os.path.exists(os.path.join(self.data_dir, "auth.json")))
        status, _, _, body = self.post("/api/session",
                                       {"action": "logout", "token": token})
        self.assertTrue(body["ok"])
        status, _, _, body = self.get("/api/session")
        self.assertFalse(body["logged_in"])

    def test_wrong_password_then_lockout(self):
        token = self._login("pw")
        self.post("/api/session", {"action": "logout", "token": token})
        self.post("/api/settings", {"login_max_fails": 2,
                                    "login_lock_minutes": 30})
        status, _, _, body = self.post("/api/session",
                                       {"action": "login", "password": "bad"})
        self.assertFalse(body["ok"])
        status, _, _, body = self.post("/api/session",
                                       {"action": "login", "password": "bad"})
        self.assertFalse(body["ok"])
        self.assertIn("locked", body["message"])
        status, _, _, body = self.get("/api/session")
        self.assertTrue(body["locked"])
        self.assertGreater(body["lock_seconds_left"], 0)
        # even the correct password is refused while locked
        status, _, _, body = self.post("/api/session",
                                       {"action": "login", "password": "pw"})
        self.assertFalse(body["ok"])

    def test_unknown_action(self):
        status, _, _, body = self.post("/api/session", {"action": "explode"})
        self.assertEqual(status, 400)

    def _login(self, password):
        _, _, _, body = self.post("/api/session",
                                  {"action": "login", "password": password})
        return body["token"]


class StaticServingTests(ApiTestCase):
    def test_root_and_subdirectory_index(self):
        status, ctype, raw, _ = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"tephra home", raw)
        status, ctype, raw, _ = self.get("/sub/")
        self.assertEqual(status, 200)
        self.assertIn(b"tephra sub", raw)

    def test_plain_file(self):
        status, ctype, raw, _ = self.get("/note.txt")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"plain bytes")

    def test_missing_file(self):
        status, _, _, body = self.get("/nope.html")
        self.assertEqual(status, 404)

    def test_traversal_guard(self):
        secret = os.path.join(self.tmp, "outside.txt")
        self._put(secret, "leaked")
        status, _, raw, _ = self.get("/%2e%2e/outside.txt")
        self.assertIn(status, (403, 404))
        self.assertNotIn(b"leaked", raw)

    def test_unknown_api_endpoint(self):
        status, ctype, _, body = self.get("/api/does-not-exist")
        self.assertEqual(status, 404)
        self.assertIn("json", ctype)
        status, _, _, body = self.post("/api/does-not-exist")
        self.assertEqual(status, 404)


class ServiceModeTests(unittest.TestCase):
    """Mode resolution follows maintenance answer A3; no server needed."""

    def _make(self, tmp, mode=None, window_mode=None):
        app = TephraApp(os.path.join(tmp, "d"), service_mode=mode)
        if window_mode is not None:
            app.settings.set("window_mode", window_mode)
        return app

    def test_explicit_modes(self):
        tmp = tempfile.mkdtemp(prefix="tephra-mode-")
        try:
            self.assertEqual(self._make(tmp, mode="headless").service_mode,
                             "headless")
            self.assertEqual(self._make(tmp, mode="window").service_mode,
                             "window")
            self.assertEqual(self._make(tmp, mode="web").service_mode, "web")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_derived_from_window_mode(self):
        tmp = tempfile.mkdtemp(prefix="tephra-mode-")
        try:
            app = TephraApp(os.path.join(tmp, "d"))
            self.assertEqual(app.service_mode, "window")  # default edge
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        from tephra.app import derive_service_mode
        self.assertEqual(derive_service_mode("edge"), "window")
        self.assertEqual(derive_service_mode("browser"), "window")
        self.assertEqual(derive_service_mode("window"), "window")
        self.assertEqual(derive_service_mode("none-of-those"), "web")

    def test_bad_mode_rejected(self):
        tmp = tempfile.mkdtemp(prefix="tephra-mode-")
        try:
            with self.assertRaises(ValueError):
                TephraApp(os.path.join(tmp, "d"), service_mode="sleepy")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
