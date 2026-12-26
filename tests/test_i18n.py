"""Milestone 5 tests: i18n dictionaries, resolution and console assets.

The dictionary completeness check parses the real index.html: every visible
word and every placeholder in the markup must have a translation for each of
the three non-source locales (a small technical whitelist is excluded).
"""

import json
import os
import re
import shutil
import tempfile
import unittest
import urllib.request

from cosmo.app import CosmoApp
from cosmo.i18n import (LOCALES, SOURCE_LOCALE, TRANSLATIONS,
                         resolve_system_locale, reverse_map, roundtrip,
                         translate)

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "cosmo", "web")

# Technical strings that intentionally stay untranslated.
# Technical strings that intentionally stay untranslated: brand, theme and
# locale identifiers are standard tags, not prose.
# Technical strings that intentionally stay untranslated: brand, theme and
# locale identifiers are standard tags, not prose.
WHITELIST = {"Basalt Cosmo", "auto", "light", "dark", "zh-CN", "zh-TW",
             "en", "ja", "\u2014", "\u00b0C", "\u00b0F", "%", "MB/s", "W", "",
             # model source identifiers are technical tags, not prose
             "huggingface", "modelscope",
             "Basalt Cosmo \u2014 MIT License \u2014 行为参考 Hjialiang/basalt-launcher(Apache-2.0),实现独立编写"}


def visible_strings(html: str) -> set:
    texts = re.findall(r">([^<>]+)<", html)
    texts += re.findall(r'placeholder="([^"]+)"', html)
    return {t.strip() for t in texts if t.strip()}


class DictionaryTests(unittest.TestCase):
    def test_all_locales_present(self):
        for locale in ("zh-TW", "en", "ja"):
            self.assertIn(locale, TRANSLATIONS)
        self.assertNotIn(SOURCE_LOCALE, TRANSLATIONS)

    def test_roundtrip_restores_source(self):
        for locale, table in TRANSLATIONS.items():
            for source in table:
                self.assertEqual(roundtrip(source, locale), source)

    def test_reverse_maps_are_injective(self):
        for locale, table in TRANSLATIONS.items():
            rev = reverse_map(locale)
            self.assertEqual(len(rev), len(table),
                             "duplicate translations in %s" % locale)

    def test_translate_falls_back_to_source(self):
        self.assertEqual(translate("ja", "总览"), "概要")
        self.assertEqual(translate("ja", "missing entry"), "missing entry")
        self.assertEqual(translate("zz", "总览"), "总览")
        self.assertEqual(translate("zh-CN", "总览"), "总览")

    def test_html_copy_is_fully_translated(self):
        with open(os.path.join(WEB_DIR, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        strings = visible_strings(html) - WHITELIST
        self.assertTrue(strings, "no copy found in index.html")
        for locale, table in TRANSLATIONS.items():
            missing = {s for s in strings if s not in table}
            self.assertFalse(missing,
                             "%s missing translations for: %s" % (locale, missing))

    def test_pages_present_after_the_f9_merge(self):
        # The F9 merge replaced the engine/model management pair with one
        # page; the old section ids are gone and the navigation carries a
        # single entry pointing at the merged page.
        with open(os.path.join(WEB_DIR, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        for page in ("overview", "manage", "run", "chat",
                     "monitor", "settings"):
            self.assertIn('id="page-%s"' % page, html)
        self.assertNotIn('id="page-engines"', html)
        self.assertNotIn('id="page-models"', html)
        self.assertEqual(html.count('data-page="manage"'), 1)
        self.assertIn('href="#/manage"', html)


class SystemLocaleTests(unittest.TestCase):
    def test_mapping(self):
        self.assertEqual(resolve_system_locale("zh-CN"), "zh-CN")
        self.assertEqual(resolve_system_locale("zh"), "zh-CN")
        self.assertEqual(resolve_system_locale("zh-TW"), "zh-TW")
        self.assertEqual(resolve_system_locale("zh-Hant"), "zh-TW")
        self.assertEqual(resolve_system_locale("zh-HK"), "zh-TW")
        self.assertEqual(resolve_system_locale("ja-JP"), "ja")
        self.assertEqual(resolve_system_locale("en-US"), "en")
        self.assertEqual(resolve_system_locale("fr"), "en")
        self.assertEqual(resolve_system_locale(""), "en")


class ConsoleServingTests(unittest.TestCase):
    """Assets and the generated dictionary script over real HTTP."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-m5-")
        self.app = CosmoApp(os.path.join(self.tmp, "data"),
                             ui_dir=WEB_DIR, service_mode="web")
        self.server = self.app.start(port=0)
        self.server.start_background()
        self.base = "http://127.0.0.1:%d" % self.server.port

    def tearDown(self):
        self.app.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()

    def test_assets_served(self):
        for path, marker in (("/", b"page-overview"),
                             ("/app.js", b"hashchange"),
                             ("/i18n.js", b"MutationObserver"),
                             ("/style.css", b"--accent")):
            status, ctype, body = self._get(path)
            self.assertEqual(status, 200, path)
            self.assertIn(marker, body)

    def test_dictionary_script_matches_python(self):
        status, ctype, body = self._get("/i18n-data.js")
        self.assertEqual(status, 200)
        self.assertIn("application/javascript", ctype)
        self.assertIn(b"window.COSMO_I18N", body)
        payload = body.decode("utf-8")
        payload = payload[len("window.COSMO_I18N = "):].rstrip(";\n")
        served = json.loads(payload)
        self.assertEqual(served, TRANSLATIONS)

if __name__ == "__main__":
    unittest.main()
