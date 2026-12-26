"""Milestone 4 tests: engine management API behaviours and auto-repair.

The network is never touched: update checks use an injected fetcher and
downloads read from file:// URLs pointing at locally generated zips.
"""

import json
import os
import shutil
import tempfile
import time
import unittest
import urllib.request
import zipfile

from tephra.app import TephraApp
from tephra.engine_manage import BUILTIN_SOURCES, environment_status


def file_url(path: str) -> str:
    return "file:///" + os.path.abspath(path).replace("\\", "/")


class EngineManageTestCase(unittest.TestCase):
    """Shared fixture: temp workspace, engine_root with fake versions."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-m4-")
        self.root = os.path.join(self.tmp, "engines")
        for name in ("1.0.0", "2.0.0"):
            version_dir = os.path.join(self.root, name)
            os.makedirs(version_dir)
            with open(os.path.join(version_dir, "engine.py"), "w") as fh:
                fh.write("pass\n")
            with open(os.path.join(version_dir, "weights.bin"), "w") as fh:
                fh.write("x" * 128)
        os.makedirs(os.path.join(self.root, "not-a-version"))
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")
        self.app.settings.update({
            "engine_root": self.root,
            "engine_dir": os.path.join(self.root, "1.0.0"),
            "python": "",
            "models_dirs": [],
        }, privileged=True)
        self.mgr = self.app.engines

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class ListTests(EngineManageTestCase):
    def test_listing_flags(self):
        view = self.mgr.list_versions()
        versions = {v["version"]: v for v in view["versions"]}
        self.assertEqual(set(versions), {"1.0.0", "2.0.0"})
        self.assertTrue(versions["1.0.0"]["active"])
        self.assertFalse(versions["2.0.0"]["active"])
        self.assertTrue(versions["2.0.0"]["newest"])
        self.assertFalse(versions["1.0.0"]["newest"])
        self.assertGreater(versions["1.0.0"]["size_bytes"], 0)
        self.assertFalse(versions["1.0.0"]["has_venv"])
        self.assertFalse(versions["1.0.0"]["environment_ok"])
        self.assertEqual(view["current"], "1.0.0")
        self.assertEqual(view["source"]["id"], BUILTIN_SOURCES[0]["id"])

    def test_listing_with_venv_and_interpreter(self):
        venv_dir = os.path.join(self.root, "1.0.0", "venv")
        os.makedirs(os.path.join(venv_dir, "Scripts"))
        with open(os.path.join(venv_dir, "Scripts", "python.exe"), "w") as fh:
            fh.write("fake")
        view = self.mgr.list_versions()
        versions = {v["version"]: v for v in view["versions"]}
        self.assertTrue(versions["1.0.0"]["has_venv"])
        self.assertTrue(versions["1.0.0"]["environment_ok"])

    def test_registry_entry_appears(self):
        stray = os.path.join(self.tmp, "imported", "7.7.7")
        os.makedirs(stray)
        self.mgr.registry.add(stray)
        view = self.mgr.list_versions()
        paths = {v["path"] for v in view["versions"]}
        self.assertIn(os.path.abspath(stray), paths)


class CheckTests(EngineManageTestCase):
    def test_check_uses_builtin_source_when_repo_empty(self):
        seen = {}

        def fake_fetch(url):
            seen["url"] = url
            return {"latest": "3.0.0", "url": "https://example.org/3.0.0.zip"}

        self.mgr._fetch = fake_fetch
        info = self.mgr.check()
        self.assertEqual(seen["url"], BUILTIN_SOURCES[0]["url"])
        self.assertEqual(info["newest"], "3.0.0")
        self.assertTrue(info["update_available"])
        self.assertEqual(info["current"], "1.0.0")

    def test_check_with_github_slug(self):
        self.app.settings.set("engine_repo", "owner/name")

        def fake_fetch(url):
            self.assertIn("api.github.com/repos/owner/name/releases/latest", url)
            return {"tag_name": "v4.1.0",
                    "assets": [{"name": "other.txt",
                                "browser_download_url": "u0"},
                               {"name": "engine-4.1.0.zip",
                                "browser_download_url": "u1"}]}

        self.mgr._fetch = fake_fetch
        info = self.mgr.check()
        self.assertEqual(info["newest"], "4.1.0")
        self.assertEqual(info["download_url"], "u1")

    def test_check_error_is_reported_not_raised(self):
        def broken_fetch(url):
            raise OSError("network down")

        self.mgr._fetch = broken_fetch
        info = self.mgr.check()
        self.assertIsNone(info["newest"])
        self.assertIn("network down", info["error"])


class DownloadTests(EngineManageTestCase):
    def _make_zip(self, version: str) -> str:
        zip_path = os.path.join(self.tmp, "%s.zip" % version)
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("engine.py", "print('stub engine')\n")
            archive.writestr("extra.txt", "payload")
        return zip_path

    def test_download_extracts_and_registers(self):
        zip_path = self._make_zip("5.0.0")
        self.mgr.update_info = {"newest": "5.0.0",
                                "download_url": file_url(zip_path)}
        result = self.mgr.start_download()
        self.assertTrue(result["ok"], result)
        deadline = time.time() + 10
        while time.time() < deadline:
            snap = self.mgr.download.snapshot()
            if snap["state"] in ("done", "error", "cancelled"):
                break
            time.sleep(0.05)
        self.assertEqual(snap["state"], "done", snap)
        target = os.path.join(self.root, "5.0.0")
        self.assertTrue(os.path.isfile(os.path.join(target, "engine.py")))
        self.assertIn(os.path.abspath(target), self.mgr.registry.paths())

    def test_download_without_info_fails(self):
        result = self.mgr.start_download()
        self.assertFalse(result["ok"])

    def test_cancel_with_nothing_running(self):
        result = self.mgr.cancel_download()
        self.assertFalse(result["ok"])


class ActivateRemoveImportTests(EngineManageTestCase):
    def test_activate_conflicts_while_running(self):
        self.app.engine.phase = "loaded"
        try:
            result = self.mgr.activate(os.path.join(self.root, "2.0.0"))
            self.assertFalse(result["ok"])
            self.assertTrue(result["conflict"])
        finally:
            self.app.engine.phase = "idle"

    def test_activate_rejects_non_version_dir(self):
        result = self.mgr.activate(os.path.join(self.root, "not-a-version"))
        self.assertFalse(result["ok"])

    def test_activate_triggers_auto_repair(self):
        target = os.path.join(self.root, "2.0.0")
        # fake the venv builder so the test stays fast
        def fake_venv(venv_dir):
            os.makedirs(os.path.join(venv_dir, "Scripts"), exist_ok=True)
            with open(os.path.join(venv_dir, "Scripts", "python.exe"), "w") as fh:
                fh.write("fake")

        self.mgr._run_venv = fake_venv
        result = self.mgr.activate(target)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["repair_started"])
        thread = self.mgr._repair_threads[os.path.abspath(target)]
        thread.join(timeout=5)
        interpreter = os.path.join(target, "venv", "Scripts", "python.exe")
        self.assertEqual(self.app.settings.get("python"), interpreter)
        self.assertTrue(self.mgr.environment_ok(target))
        # a second activate of a healthy version needs no repair
        result2 = self.mgr.activate(os.path.join(self.root, "1.0.0"))
        self.assertTrue(result2["ok"])

    def test_remove_record_and_files(self):
        target = os.path.join(self.root, "1.0.0")
        result = self.mgr.remove(target, delete_files=True)
        self.assertTrue(result["ok"], result)
        self.assertFalse(os.path.exists(target))
        self.assertEqual(self.app.settings.get("engine_dir"), "")

    def test_remove_unknown(self):
        result = self.mgr.remove(os.path.join(self.root, "ghost"))
        self.assertFalse(result["ok"])

    def test_import_zip(self):
        zip_path = os.path.join(self.tmp, "6.0.0.zip")
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("engine.py", "pass\n")
        result = self.mgr.import_zip(zip_path)
        self.assertTrue(result["ok"], result)
        target = os.path.join(self.root, "6.0.0")
        self.assertTrue(os.path.isfile(os.path.join(target, "engine.py")))
        self.assertIn(os.path.abspath(target), self.mgr.registry.paths())

    def test_import_bad_name(self):
        zip_path = os.path.join(self.tmp, "holiday-pack.zip")
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("readme.txt", "x")
        result = self.mgr.import_zip(zip_path)
        self.assertFalse(result["ok"])
        self.assertIn("version", result["message"])

    def test_import_missing_file(self):
        result = self.mgr.import_zip(os.path.join(self.tmp, "ghost.zip"))
        self.assertFalse(result["ok"])

    def test_reveal(self):
        revealed = []
        self.mgr._reveal = revealed.append
        result = self.mgr.reveal(os.path.join(self.root, "2.0.0"))
        self.assertTrue(result["ok"])
        self.assertEqual(revealed, [os.path.join(self.root, "2.0.0")])
        result = self.mgr.reveal(os.path.join(self.root, "ghost"))
        self.assertFalse(result["ok"])


class EnvironmentStatusTests(unittest.TestCase):
    def test_reasons(self):
        tmp = tempfile.mkdtemp(prefix="tephra-env-")
        try:
            self.assertFalse(environment_status(tmp, "")["ok"])
            with open(os.path.join(tmp, "engine.py"), "w") as fh:
                fh.write("pass")
            bad = environment_status(tmp, "")
            self.assertFalse(bad["ok"])
            self.assertIn("interpreter", bad["reason"])
            import sys as _sys
            good = environment_status(tmp, _sys.executable)
            self.assertTrue(good["ok"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class HttpSurfaceTests(unittest.TestCase):
    """The /api/engines and /api/fix endpoints over real HTTP."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-m4h-")
        self.root = os.path.join(self.tmp, "engines")
        os.makedirs(os.path.join(self.root, "8.0.0"))
        with open(os.path.join(self.root, "8.0.0", "engine.py"), "w") as fh:
            fh.write("pass")
        self.app = TephraApp(os.path.join(self.tmp, "data"), service_mode="web")
        self.app.settings.update({"engine_root": self.root,
                                  "engine_dir": os.path.join(self.root, "8.0.0")},
                                 privileged=True)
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
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_engines_list_endpoint(self):
        status, body = self._request("GET", "/api/engines")
        self.assertEqual(status, 200)
        self.assertEqual(body["current"], "8.0.0")
        self.assertEqual(len(body["versions"]), 1)
        self.assertIsNone(body["download"])

    def test_activate_and_fix_endpoints(self):
        status, body = self._request("POST", "/api/engines/activate",
                                     {"path": os.path.join(self.root, "8.0.0")})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        status, body = self._request("POST", "/api/fix/run")
        self.assertEqual(status, 200)
        deadline = time.time() + 10
        snapshot = {}
        while time.time() < deadline:
            status, snapshot = self._request("GET", "/api/fix/status")
            if snapshot.get("state") in ("done", "error"):
                break
            time.sleep(0.05)
        self.assertEqual(snapshot["state"], "done")
        names = {s["name"] for s in snapshot["steps"]}
        self.assertIn("python_environment", names)
        self.assertIn("engine_directory", names)
        self.assertIn("model_folders", names)

if __name__ == "__main__":
    unittest.main()
