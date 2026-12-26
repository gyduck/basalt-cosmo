"""F9 page reorganisation tests (spec section 3).

The overview entry gains the choose-engine / choose-model selection controls;
the engine-and-model-management entry merges the two management pages into
one. The behaviours are pinned three ways: structural pins on the shipped
assets (index.html / app.js / style.css), dictionary pins for every new copy
in the three non-source locales, and the shared Node console harness
(tests/js/console_render_harness.js) driving the real controller functions
against a stub DOM built from the real index.html. The Node case skips
itself when Node.js is absent.
"""

import os
import shutil
import subprocess
import unittest

from cosmo.i18n import TRANSLATIONS, roundtrip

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


if __name__ == "__main__":
    unittest.main()
