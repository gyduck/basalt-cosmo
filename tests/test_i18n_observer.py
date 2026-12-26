"""Finishing-round tests: observer logic under Node and dictionary fidelity.

The console observer is exercised at module level: a Node harness runs the
real i18n.js factory against a hand-rolled DOM stub and the exact object
/i18n-data.js serves, so the browser-side translation rules and the
Python-side dictionaries verify each other. The Node-dependent case skips
itself when Node.js is absent, keeping the suite green elsewhere.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.request

from tephra.app import TephraApp
from tephra.i18n import TRANSLATIONS, translate

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(REPO_ROOT, "tephra", "web")
HARNESS = os.path.join(REPO_ROOT, "tests", "js", "observer_harness.js")
NODE = shutil.which("node")


class I18nConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tephra-f4-")
        self.app = TephraApp(os.path.join(self.tmp, "data"),
                             service_mode="web")
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _served_payload(self):
        with urllib.request.urlopen(self.base + "/i18n-data.js",
                                    timeout=10) as resp:
            ctype = resp.headers.get("Content-Type", "")
            payload = resp.read().decode("utf-8")
        return ctype, payload

    def test_payload_shape(self):
        ctype, payload = self._served_payload()
        self.assertIn("javascript", ctype)
        self.assertTrue(payload.startswith("window.TEPHRA_I18N = "))
        self.assertTrue(payload.endswith(";\n"))

    def test_served_matches_module_dictionaries(self):
        _, payload = self._served_payload()
        served = json.loads(payload[len("window.TEPHRA_I18N = "):]
                            .rstrip(";\n"))
        self.assertEqual(served, TRANSLATIONS)
        # every translation the Python side computes is present verbatim
        for locale, table in TRANSLATIONS.items():
            for source in table:
                self.assertEqual(served[locale][source],
                                 translate(locale, source))

    def test_observer_logic_under_node(self):
        if not NODE:
            self.skipTest("node.js not installed")
        _, payload = self._served_payload()
        served = json.loads(payload[len("window.TEPHRA_I18N = "):]
                            .rstrip(";\n"))
        fixture = os.path.join(self.tmp, "fixture")
        os.makedirs(fixture)
        with open(os.path.join(fixture, "dict.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(served, fh, ensure_ascii=False)
        expected = {locale: {source: translate(locale, source)
                             for source in table}
                    for locale, table in TRANSLATIONS.items()}
        with open(os.path.join(fixture, "expected.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(expected, fh, ensure_ascii=False)
        completed = subprocess.run(
            [NODE, HARNESS, fixture, WEB_DIR],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        self.assertIn("OBSERVER-OK", completed.stdout)


if __name__ == "__main__":
    unittest.main()
