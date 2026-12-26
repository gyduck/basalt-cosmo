"""F9 page reorganisation tests (spec section 3).

The overview entry gains the choose-engine / choose-model selection controls;
the engine-and-model-management entry merges the two management pages into
one. The behaviours are pinned three ways: structural pins on the shipped
assets (index.html / app.js / style.css), dictionary pins for every new copy
in the three non-source locales, and the shared Node console harness
(tests/js/console_render_harness.js) driving the real controller functions
against a stub DOM built from the real index.html. The Node case skips
itself when Node.js is absent. The backend pins cover the mirror-aware
source selection and the direct model download family (spec section 4).
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from cosmo.app import CosmoApp
from cosmo.i18n import TRANSLATIONS, roundtrip
from cosmo.models_manage import source_download_url

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(REPO_ROOT, "cosmo", "web")
CONSOLE_HARNESS = os.path.join(REPO_ROOT, "tests", "js",
                               "console_render_harness.js")
NODE = shutil.which("node")

# The confirmation dialogue of the F9-1 selection controls; the copy must
# exist verbatim in every locale (the native dialogue is translated at call
# time, the observer never sees it).
CONFIRM_SWITCH_TEXT = ("\u5f15\u64ce\u6b63\u5728\u8fd0\u884c\uff0c"
                       "\u5207\u6362\u7248\u672c\u9700\u5148\u505c\u6b62\u3002"
                       "\u505c\u6b62\u5f15\u64ce\u5e76\u5207\u6362\uff1f")


def read_web(name):
    with open(os.path.join(WEB_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class OverviewSelectionMarkupTests(unittest.TestCase):
    def test_selection_controls_ship_in_the_overview(self):
        html = read_web("index.html")
        for element_id in ("ov-engine-list", "ov-model-list",
                           "ov-engine-select-state",
                           "ov-model-select-state"):
            self.assertIn('id="%s"' % element_id, html)
        self.assertIn("<h2>\u9009\u62e9\u5f15\u64ce</h2>", html)
        self.assertIn("<h2>\u9009\u62e9\u6a21\u578b</h2>", html)

    def test_selection_copy_is_keyed_in_every_locale(self):
        for source in ("\u9009\u62e9\u5f15\u64ce", "\u9009\u62e9\u6a21\u578b",
                       "\u5f53\u524d", CONFIRM_SWITCH_TEXT):
            for locale, table in TRANSLATIONS.items():
                self.assertIn(source, table,
                              "%s missing %r" % (locale, source))
                self.assertEqual(roundtrip(source, locale), source)

    def test_controller_uses_the_existing_endpoints(self):
        app_js = read_web("app.js")
        # the existing activate / pick endpoints carry the set-as-current
        # actions of both selection controls
        self.assertIn("/api/engines/activate", app_js)
        self.assertIn("/api/models/pick", app_js)
        # the running-engine conflict contract: confirm, then stop, then
        # activate -- the same sequence the 409 conflict implies
        self.assertIn("/api/engine/stop", app_js)
        self.assertIn(CONFIRM_SWITCH_TEXT, app_js)
        self.assertIn("window.confirm(t(CONFIRM_SWITCH_TEXT))", app_js)
        # the current item is highlighted in the selected state
        self.assertIn("is-current", app_js)
        self.assertIn("select-row-badge", app_js)


class OverviewSelectionNodeTests(unittest.TestCase):
    def test_selection_logic_under_node(self):
        if not NODE:
            self.skipTest("node.js not installed")
        completed = subprocess.run(
            [NODE, CONSOLE_HARNESS, WEB_DIR],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        self.assertIn("CONSOLE-RENDER-OK", completed.stdout)
        self.assertNotIn("FAIL ", completed.stdout)


MERGED_PAGE_COPY = ["引擎与模型", "引擎与模型管理", "更新源", "zip 路径",
                    "目录路径", "仓库 ID", "文件名", "外部工具", "工具 ID",
                    "预设", "挂载器", "配置", "最新", "环境正常", "环境缺失",
                    "路径", "大小", "下载中", "下载完成", "已取消", "进度",
                    "符合资格", "不符合资格", "当前引擎", "暂无工具"]


class MergedPageMarkupTests(unittest.TestCase):
    def test_single_navigation_entry_to_the_merged_page(self):
        html = read_web("index.html")
        self.assertIn('id="page-manage"', html)
        self.assertNotIn('id="page-engines"', html)
        self.assertNotIn('id="page-models"', html)
        self.assertEqual(html.count('data-page="manage"'), 1)
        self.assertIn('href="#/manage"', html)
        # both sections ship on the merged page
        self.assertIn('id="manage-engine"', html)
        self.assertIn('id="manage-models"', html)

    def test_every_migrated_control_has_a_host_element(self):
        html = read_web("index.html")
        for element_id in ("eng-current", "eng-mirror", "eng-check",
                           "eng-download", "eng-download-cancel",
                           "eng-download-progress", "eng-import-path",
                           "eng-import", "eng-list", "manage-engine-state",
                           "model-list", "model-import-path", "model-import",
                           "model-source", "model-dl-repo", "model-dl-file",
                           "model-dl-start", "model-dl-cancel",
                           "model-dl-progress", "manage-model-state",
                           "tools-list", "tool-id", "tool-path",
                           "tool-preset", "tool-harness", "tool-configure"):
            self.assertIn('id="%s"' % element_id, html)

    def test_merged_page_copy_is_keyed_in_every_locale(self):
        for source in MERGED_PAGE_COPY:
            for locale, table in TRANSLATIONS.items():
                self.assertIn(source, table,
                              "%s missing %r" % (locale, source))
                self.assertEqual(roundtrip(source, locale), source)


class LegacyHashMappingTests(unittest.TestCase):
    def test_legacy_hashes_map_onto_the_merged_page(self):
        app_js = read_web("app.js")
        self.assertIn(
            'var LEGACY_PAGES = { engines: "manage", models: "manage" };',
            app_js)
        self.assertIn("normalizeHash", app_js)
        # the page list carries the merged page, not the old pair
        self.assertIn('var PAGES = ["overview", "manage", "run", "chat", '
                      '"monitor", "settings"];', app_js)


class MergedPageControllerTests(unittest.TestCase):
    def test_controller_keeps_every_migrated_endpoint(self):
        app_js = read_web("app.js")
        for marker in ("/api/engines/check", "/api/engines/download",
                       "/api/engines/download/cancel", "/api/engines/import",
                       "/api/engines/reveal", "/api/engines/remove",
                       "/api/engines/repair", "/api/engines/activate",
                       "/api/models/import", "/api/models/pick",
                       "/api/models/download", "/api/models/download/cancel",
                       "/api/tools/configure", "engine_mirror",
                       "model_source"):
            self.assertIn(marker, app_js)


class MirrorSourceSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-f9-")
        self.app = CosmoApp(os.path.join(self.tmp, "data"),
                            service_mode="web")
        self.mgr = self.app.engines

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_mirror_key_selects_a_builtin_source(self):
        self.assertEqual(self.mgr.active_source()["id"], "cosmo")
        # engine_repo outranks the mirror selection
        self.app.settings.set("engine_repo", "some/repo")
        self.assertEqual(self.mgr.active_source()["id"], "configured")
        candidates = self.mgr.source_candidates()
        self.assertEqual([c["id"] for c in candidates],
                         ["cosmo", "configured"])
        self.assertTrue(candidates[1]["active"])
        # without a configured repo the mirror picks the builtin candidate;
        # "direct" and unknown ids fall back to the first candidate
        self.app.settings.set("engine_repo", "")
        for mirror in ("cosmo", "direct", "nowhere", ""):
            self.app.settings.set("engine_mirror", mirror)
            self.assertEqual(self.mgr.active_source()["id"], "cosmo")

    def test_versions_listing_exposes_the_source_candidates(self):
        view = self.mgr.list_versions()
        self.assertIn("sources", view)
        self.assertEqual([s["id"] for s in view["sources"]], ["cosmo"])
        self.assertTrue(view["sources"][0]["active"])


class FakeModelDownload:
    """Injectable urlopen serving a fixed payload, optionally trickling.

    Each read() returns at most one chunk and can sleep, so cancellation
    lands mid-flight in a deterministic way.
    """

    def __init__(self, payload, chunk_delay=0.0):
        import io
        self._buffer = io.BytesIO(payload)
        self._chunk_delay = chunk_delay
        self.length = len(payload)

    def __call__(self, request, timeout=None):
        outer = self

        class FakeResponse:
            headers = {"Content-Length": str(outer.length)}

            def __init__(self):
                self._buf = outer._buffer

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, size=-1):
                import time as _time
                if outer._chunk_delay:
                    _time.sleep(outer._chunk_delay)
                return self._buf.read(size)

        return FakeResponse()


class ModelDownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-f9dl-")
        self.app = CosmoApp(os.path.join(self.tmp, "data"),
                            service_mode="web")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.models_root = os.path.join(self.tmp, "models")
        os.makedirs(self.models_root)
        self.app.settings.set("models_dirs", [self.models_root])

    def tearDown(self):
        self.app.stop()

    def _wait_for(self, mgr, deadline_seconds=5.0):
        deadline = time.time() + deadline_seconds
        snapshot = mgr.download_status()
        while (snapshot["state"] == "downloading"
               and time.time() < deadline):
            time.sleep(0.05)
            snapshot = mgr.download_status()
        return snapshot

    def test_source_url_shapes(self):
        self.assertEqual(
            source_download_url("huggingface", "org/repo", "f.bin"),
            "https://huggingface.co/org/repo/resolve/main/f.bin")
        self.assertEqual(
            source_download_url("modelscope", "org/repo", "f.bin"),
            "https://modelscope.cn/api/v1/models/org/repo/repo"
            "?Revision=master&FilePath=f.bin")

    def test_download_requires_repo_and_filename(self):
        result = self.app.models.start_download("", "")
        self.assertFalse(result["ok"])
        self.assertIn("required", result["message"])

    def test_download_lands_in_a_package_folder(self):
        from cosmo import models_manage
        payload = b"weights-bytes"
        self.app.models._urlopen = FakeModelDownload(payload)
        result = self.app.models.start_download("org/model-repo",
                                                "model.safetensors")
        self.assertTrue(result["ok"], result)
        snapshot = self._wait_for(self.app.models)
        self.assertEqual(snapshot["state"], "done")
        target = os.path.join(self.models_root, "model-repo",
                              "model.safetensors")
        self.assertTrue(os.path.isfile(target))
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(), payload)
        # the finished download shows up in the package list
        names = [p["name"] for p in self.app.models.list()["packages"]]
        self.assertIn("model-repo", names)

    def test_cancel_marks_the_job_cancelled(self):
        from cosmo import models_manage
        payload = b"x" * (models_manage.DOWNLOAD_CHUNK * 40)
        self.app.models._urlopen = FakeModelDownload(
            payload, chunk_delay=0.02)
        result = self.app.models.start_download("org/repo", "big.bin")
        self.assertTrue(result["ok"], result)
        time.sleep(0.1)
        cancelled = self.app.models.cancel_download()
        self.assertTrue(cancelled["ok"])
        snapshot = self._wait_for(self.app.models)
        self.assertEqual(snapshot["state"], "cancelled")

    def test_download_root_defaults_and_registers(self):
        # with no models_dirs configured a data/models folder is created
        # and registered so the finished package shows up in the list
        self.app.settings.set("models_dirs", [])
        root = self.app.models.download_root()
        self.assertEqual(root, os.path.join(self.app.data_dir, "models"))
        self.assertIn(root,
                      list(self.app.settings.get("models_dirs")))


class ModelDownloadHttpTests(unittest.TestCase):
    """The /api/models/download family over real HTTP (spec section 4)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-f9dlh-")
        self.root = os.path.join(self.tmp, "models")
        os.makedirs(self.root)
        self.app = CosmoApp(os.path.join(self.tmp, "data"),
                            service_mode="web")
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

    def test_download_endpoints(self):
        self.app.models._urlopen = FakeModelDownload(b"payload-bytes")
        status, body = self._request("POST", "/api/models/download",
                                     {"repo": "", "filename": ""})
        self.assertEqual(status, 409)          # missing inputs refused
        status, body = self._request("POST", "/api/models/download",
                                     {"repo": "org/repo", "filename": "f.bin"})
        self.assertEqual(status, 200)
        deadline = time.time() + 5.0
        snapshot = {"state": "downloading"}
        while snapshot["state"] == "downloading" and time.time() < deadline:
            time.sleep(0.05)
            status, snapshot = self._request(
                "POST", "/api/models/download/status")
            self.assertEqual(status, 200)
        self.assertEqual(snapshot["state"], "done")
        self.assertTrue(os.path.isfile(
            os.path.join(self.root, "repo", "f.bin")))
        # the job snapshot rides along with the model listing
        status, body = self._request("GET", "/api/models")
        self.assertEqual(status, 200)
        self.assertIsNotNone(body["download"])
        self.assertEqual(body["download"]["state"], "done")


class OverviewSpecGapTests(unittest.TestCase):
    """The two overview elements of the spec entry that sit next to the
    F9-1 selection controls: the instruction-set label and the engine log
    tail (the log host carries data-no-translate; log lines are data)."""

    def test_instruction_set_label_ships_and_is_keyed(self):
        html = read_web("index.html")
        self.assertIn('id="hw-isa"', html)
        self.assertIn("<dt>指令集</dt>", html)
        for locale, table in TRANSLATIONS.items():
            self.assertIn("指令集", table)
            self.assertEqual(roundtrip("指令集", locale), "指令集")

    def test_instruction_set_and_log_tail_wired(self):
        app_js = read_web("app.js")
        self.assertIn("instructionSetLabel", app_js)
        self.assertIn("hw-isa", app_js)
        # the engine log tail consumes /api/logs incrementally
        self.assertIn("/api/logs", app_js)
        self.assertIn('data-no-translate="true"', read_web("index.html"))


if __name__ == "__main__":
    unittest.main()

