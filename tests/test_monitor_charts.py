"""F6 console monitoring tests: sparkline module and adaptive-height contract.

The monitor-charts.js factory is exercised at module level by a Node harness
(the same pattern as the card-customize and observer harnesses): rolling
history rules, placeholder/reason fallback drawing, and the injected
factory hooks. The Python-side cases pin the contract between the JS module
and the shipped page: the placeholder source string exists in every
dictionary locale, every one of the nine cards owns a chart canvas wired
before app.js loads, and the cards follow the spec section 3 Plan-B layout
(content-adaptive height inside the equal-width rounded grid, no fixed
aspect ratio). The Node case skips itself when Node.js is absent.
"""

import io
import os
import re
import shutil
import subprocess
import unittest

from cosmo.i18n import TRANSLATIONS, roundtrip, translate

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(REPO_ROOT, "cosmo", "web")
HARNESS = os.path.join(REPO_ROOT, "tests", "js", "monitor_charts_harness.js")
NODE = shutil.which("node")

CARD_IDS = ["cpu", "temp", "mem", "disk", "gpuload", "vram", "pcie",
            "net", "power"]


def read_web(name):
    with io.open(os.path.join(WEB_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def js_placeholder():
    match = re.search(r'DEFAULT_PLACEHOLDER = "([^"]+)"',
                      read_web("monitor-charts.js"))
    assert match, "monitor-charts.js lost its placeholder constant"
    return match.group(1)


class PlaceholderDictionaryTests(unittest.TestCase):
    def test_placeholder_is_keyed_in_every_locale(self):
        placeholder = js_placeholder()
        for locale, table in TRANSLATIONS.items():
            self.assertIn(placeholder, table,
                          "%s lacks the chart placeholder" % locale)
            self.assertEqual(roundtrip(placeholder, locale), placeholder)

    def test_placeholder_translations_differ_from_source(self):
        placeholder = js_placeholder()
        self.assertEqual(translate("zh-CN", placeholder), placeholder)
        for locale in ("zh-TW", "en", "ja"):
            self.assertNotEqual(translate(locale, placeholder), placeholder,
                              "%s did not translate the placeholder" % locale)


class PageWiringTests(unittest.TestCase):
    def test_every_card_owns_a_chart_canvas(self):
        html = read_web("index.html")
        for card_id in CARD_IDS:
            self.assertIn('id="mon-%s-chart"' % card_id, html,
                          "card %s has no chart canvas" % card_id)

    def test_chart_module_loads_before_the_controller(self):
        scripts = re.findall(r'<script src="([^"]+)"', read_web("index.html"))
        self.assertIn("monitor-charts.js", scripts)
        self.assertIn("app.js", scripts)
        self.assertLess(scripts.index("monitor-charts.js"),
                        scripts.index("app.js"))

    def test_cards_use_adaptive_height_in_the_equal_width_grid(self):
        css = read_web("style.css")
        grid = re.search(r"\.monitor-grid \{([^}]*)\}", css)
        card = re.search(r"\.mon-card \{([^}]*)\}", css)
        chart = re.search(r"\.mon-chart \{([^}]*)\}", css)
        self.assertTrue(grid and card and chart,
                        "monitor layout rules missing from style.css")
        # Plan B: height follows content, the equal-width grid and radius stay.
        self.assertNotIn("aspect-ratio", card.group(1))
        self.assertIn("border-radius", card.group(1))
        self.assertIn("grid-template-columns: repeat(4", grid.group(1))
        self.assertIn("height", chart.group(1))
        self.assertIn("--chart-1", css)

    def test_f8_pin_no_fixed_ratio_or_uniform_row_height(self):
        # F8: the grid keeps every card at its own content height -- no
        # aspect ratio anywhere in the monitor rules, no fixed card height,
        # and align-items: start defeats the grid's row-stretch uniformity.
        css = read_web("style.css")
        self.assertNotIn("aspect-ratio", css)
        grid = re.search(r"\.monitor-grid \{([^}]*)\}", css)
        card = re.search(r"\.mon-card \{([^}]*)\}", css)
        self.assertTrue(grid and card)
        self.assertIn("align-items: start", grid.group(1))
        self.assertNotIn("height", card.group(1))

    def test_f8_pin_all_ten_cards_live_in_the_adaptive_grid(self):
        # The adaptive layout applies to all ten cards, the battery card
        # included (its hardware gate only controls display, not layout).
        html = read_web("index.html")
        grid = html[html.index('id="monitor-grid"'):]
        grid = grid[:grid.index("</section>")]
        cards = re.findall(
            r'<div class="card mon-card" data-mc-card="([a-z]+)"', grid)
        self.assertEqual(sorted(cards),
                         sorted(CARD_IDS + ["battery"]))


class MonitorChartsNodeTests(unittest.TestCase):
    def test_rolling_placeholder_and_injection_logic_under_node(self):
        if not NODE:
            self.skipTest("node.js not installed")
        completed = subprocess.run(
            [NODE, HARNESS, WEB_DIR],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        self.assertIn("MONITOR-CHARTS-OK", completed.stdout)
        self.assertNotIn("FAIL ", completed.stdout)


if __name__ == "__main__":
    unittest.main()
