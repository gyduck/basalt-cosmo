"""Finishing-round tests: the dedicated LAN console endpoint (answer A7).

Covers the GET/POST /api/web contract, the socket rebind it triggers, the
settings listener that keeps web_lan/ui_port writes effective through any
route, and the masking rule shared with the settings public view.
"""

import json
import os
import shutil
import socket
import tempfile
import unittest
import urllib.error
import urllib.request

from tephra.app import TephraApp
from tephra.settings_store import SettingsStore, mask_secret
from tephra.web_access import console_urls, local_ipv4_addresses


def _free_port() -> int:
    """Ask the OS for an unused port and hand it back."""
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


class MaskingRuleTests(unittest.TestCase):
    def test_mask_secret_rule(self):
        self.assertEqual(mask_secret("hunter2"), "\u2022" * 6)
        self.assertEqual(mask_secret(""), "")
        self.assertEqual(mask_secret(7), 7)
        self.assertEqual(mask_secret(None), None)

    def test_public_view_uses_the_same_rule(self):
        tmp = tempfile.mkdtemp(prefix="tephra-mask-")
        try:
            store = SettingsStore(os.path.join(tmp, "s.json"))
            store.set("web_token", "abc123")
            self.assertEqual(store.public_view()["web_token"], "\u2022" * 6)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class UrlHelperTests(unittest.TestCase):
    def test_loopback_only_when_not_lan(self):
        self.assertEqual(console_urls(8799, False), ["http://127.0.0.1:8799/"])

    def test_lan_urls_include_local_addresses(self):
        addresses = local_ipv4_addresses()
        urls = console_urls(8799, True)
        self.assertEqual(urls[0], "http://127.0.0.1:8799/")
        for address in addresses:
            self.assertIn("http://%s:8799/" % address, urls)
        for url in urls[1:]:
            self.assertNotIn("127.", url)

    def test_local_addresses_exclude_loopback(self):
        for address in local_ipv4_addresses():
            self.assertFalse(address.startswith("127."))
            self.assertEqual(address.count("."), 3)


class WebEndpointTests(unittest.TestCase):
    """One launcher instance per test, on an ephemeral port."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-web-")
        self.app = TephraApp(os.path.join(self.tmp, "data"),
                             service_mode="web")
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port
        self.port = self.server.port

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _request(self, method, path, body=None, base=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        req = urllib.request.Request((base or self.base) + path, data=data,
                                     method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    # -- GET shape ----------------------------------------------------------
    def test_get_web_default_view(self):
        status, body = self._request("GET", "/api/web")
        self.assertEqual(status, 200)
        self.assertFalse(body["lan"])
        self.assertEqual(body["token"], "")
        self.assertEqual(body["port"], self.port)
        self.assertEqual(body["urls"], ["http://127.0.0.1:%d/" % self.port])

    def test_get_web_masks_a_set_token(self):
        self._request("POST", "/api/settings", {"web_token": "opensesame"})
        status, body = self._request("GET", "/api/web")
        self.assertEqual(status, 200)
        self.assertEqual(body["token"], "\u2022" * 6)
        # the settings route still exposes the full value
        _, full = self._request("GET", "/api/settings")
        self.assertEqual(full["settings"]["web_token"], "opensesame")

    # -- POST apply + rebind --------------------------------------------------
    def test_post_web_enables_lan_and_rebinds(self):
        status, body = self._request("POST", "/api/web", {"enabled": True})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertTrue(body["lan"])
        self.assertEqual(self.app.console_host(), "0.0.0.0")
        # the flip persisted
        reloaded = SettingsStore(
            os.path.join(self.tmp, "data", "settings.json"))
        self.assertTrue(reloaded.get("web_lan"))
        # the console still answers after the socket swap
        status, _ = self._request("GET", "/api/state")
        self.assertEqual(status, 200)

    def test_post_web_disables_lan_again(self):
        self._request("POST", "/api/web", {"enabled": True})
        status, body = self._request("POST", "/api/web", {"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(body["lan"])
        self.assertEqual(self.app.console_host(), "127.0.0.1")
        status, _ = self._request("GET", "/api/state")
        self.assertEqual(status, 200)

    def test_post_web_token_optional_and_persistent(self):
        status, body = self._request("POST", "/api/web",
                                     {"enabled": False, "token": "code42"})
        self.assertEqual(status, 200)
        self.assertEqual(body["token"], "\u2022" * 6)
        # a later flip without a token keeps the stored code
        status, body = self._request("POST", "/api/web", {"enabled": True})
        self.assertEqual(status, 200)
        self.assertEqual(body["token"], "\u2022" * 6)
        reloaded = SettingsStore(
            os.path.join(self.tmp, "data", "settings.json"))
        self.assertEqual(reloaded.get("web_token"), "code42")

    def test_post_web_validation(self):
        status, body = self._request("POST", "/api/web", {})
        self.assertEqual(status, 400)
        self.assertIn("enabled", body["error"])
        status, _ = self._request("POST", "/api/web", {"enabled": "yes"})
        self.assertEqual(status, 400)
        status, body = self._request("POST", "/api/web",
                                     {"enabled": True, "token": 7})
        self.assertEqual(status, 400)
        self.assertIn("token", body["error"])

    def test_repeated_flip_is_idempotent(self):
        for _ in range(2):
            status, body = self._request("POST", "/api/web", {"enabled": False})
            self.assertEqual(status, 200)
            self.assertFalse(body["lan"])
        status, _ = self._request("GET", "/api/state")
        self.assertEqual(status, 200)

    # -- the settings route drives the same rebind -----------------------------
    def test_settings_route_also_rebinds(self):
        status, _ = self._request("POST", "/api/settings", {"web_lan": True})
        self.assertEqual(status, 200)
        self.assertEqual(self.app.console_host(), "0.0.0.0")
        status, _ = self._request("GET", "/api/state")
        self.assertEqual(status, 200)
        self._request("POST", "/api/settings", {"web_lan": False})
        self.assertEqual(self.app.console_host(), "127.0.0.1")

    def test_ui_port_change_rebinds(self):
        target = _free_port()
        status, _ = self._request("POST", "/api/settings",
                                  {"ui_port": target})
        self.assertEqual(status, 200)
        self.assertEqual(self.app.console_port(), target)
        base = "http://127.0.0.1:%d" % target
        status, body = self._request("GET", "/api/web", base=base)
        self.assertEqual(status, 200)
        self.assertEqual(body["port"], target)

    # -- boot-time behaviour ----------------------------------------------------
    def test_saved_lan_flip_applies_at_boot(self):
        tmp = tempfile.mkdtemp(prefix="tephra-webboot-")
        try:
            data_dir = os.path.join(tmp, "data")
            os.makedirs(data_dir)
            with open(os.path.join(data_dir, "settings.json"), "w",
                      encoding="utf-8") as fh:
                json.dump({"web_lan": True}, fh)
            app = TephraApp(data_dir, service_mode="web")
            server = app.start(port=0)
            server.start_background()
            try:
                self.assertEqual(app.console_host(), "0.0.0.0")
                base = "http://127.0.0.1:%d" % server.port
                req = urllib.request.Request(base + "/api/web")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body["lan"])
                self.assertIn("http://127.0.0.1:%d/" % server.port,
                              body["urls"])
            finally:
                app.stop()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
