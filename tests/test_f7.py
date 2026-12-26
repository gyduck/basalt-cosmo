"""F7 gap-filling tests (spec section 3, the "gap filling" entry; audit
"AUDIT-metric-cards.md).

Each case pins one behaviour the audit left without a display: the
hardware-conditional battery card, peak labels in the card feet, the
prefill-speed statistic on the run page, the live overview hardware card,
and the GPU memory foot with the temperature source annotation. The
console controller itself is driven at module level by
tests/js/console_render_harness.js against a stub DOM generated from the
real index.html (the established harness pattern); the Node case skips
itself when Node.js is absent. Structural and dictionary pins guard the
shipped assets.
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


def read_web(name):
    with open(os.path.join(WEB_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class BatteryCardMarkupTests(unittest.TestCase):
    def test_tenth_card_exists_with_default_hidden_state(self):
        html = read_web("index.html")
        self.assertIn('data-mc-card="battery"', html)
        for element_id in ("mon-battery-meta", "mon-battery-value",
                           "mon-battery-bar", "mon-battery-foot",
                           "mon-battery-chart"):
            self.assertIn('id="%s"' % element_id, html)
        # desktop default: the card ships hidden; the render layer decides
        self.assertIn('data-mc-card="battery" style="display:none"', html)

    def test_battery_copy_is_keyed_in_every_locale(self):
        sources = ["电池", "硬件条件", "充电", "市电",
                   "充电中", "未充电", "接通", "断开"]
        for source in sources:
            for locale, table in TRANSLATIONS.items():
                self.assertIn(source, table,
                              "%s missing %r" % (locale, source))
                self.assertEqual(roundtrip(source, locale), source)

    def test_battery_dynamic_copy_lives_in_the_controller(self):
        app_js = read_web("app.js")
        for text in ("电池", "充电", "市电", "充电中",
                     "未充电", "接通", "断开",
                     "batteryCondition"):
            self.assertIn(text, app_js)
        # the card board receives the hardware gate
        self.assertIn("conditionFor: batteryCondition", app_js)


class PeakFootTests(unittest.TestCase):
    def test_peak_label_is_keyed_in_every_locale(self):
        # the peak label already lives in every locale (temperature card)
        for locale, table in TRANSLATIONS.items():
            self.assertIn("峰值", table)
            self.assertEqual(roundtrip("峰值", locale), "峰值")

    def test_controller_consumes_the_remembered_peaks(self):
        app_js = read_web("app.js")
        # each foot consumes its peak key behind a non-null guard
        for marker in ("peaks.memory_used_mib != null",
                       "peaks.disk_used_pct != null",
                       "peaks.gpu_power_w != null"):
            self.assertIn(marker, app_js)
        # the memory/disk feet keep the used/total pair beside the peak
        self.assertIn("gib(memory.used_mib)", app_js)
        self.assertIn("gigabytes(disk.used_bytes)", app_js)

class PrefillSpeedTests(unittest.TestCase):
    def test_prefill_copy_is_keyed_in_every_locale(self):
        for locale, table in TRANSLATIONS.items():
            self.assertIn("预填充速度", table)
            self.assertEqual(roundtrip("预填充速度", locale), "预填充速度")

    def test_run_stats_render_prefill_with_placeholder(self):
        app_js = read_web("app.js")
        self.assertIn("预填充速度", app_js)
        self.assertIn("stats.prompt_tps != null", app_js)

class OverviewHardwareCardTests(unittest.TestCase):
    def test_machine_labels_are_keyed_in_every_locale(self):
        for source in ("系统", "架构", "Python", "CPU 核心"):
            for locale, table in TRANSLATIONS.items():
                self.assertIn(source, table,
                              "%s missing %r" % (locale, source))
                self.assertEqual(roundtrip(source, locale), source)

    def test_dead_key_revived_and_placeholder_replaced(self):
        html = read_web("index.html")
        # the audit dead key now ships; the static placeholder is gone
        self.assertIn("GPU / CPU / 内存 / 磁盘", html)
        self.assertNotIn("GPU / CPU / 内存 / 显存", html)
        for element_id in ("hw-os", "hw-arch", "hw-python", "hw-cpus"):
            self.assertIn('id="%s"' % element_id, html)

    def test_controller_fills_the_card_from_the_machine_block(self):
        app_js = read_web("app.js")
        for marker in ("state.machine", "hw-os", "hw-arch",
                       "hw-python", "hw-cpus"):
            self.assertIn(marker, app_js)

class GpuFootConsistencyTests(unittest.TestCase):
    def test_vram_card_owns_a_foot_before_its_chart(self):
        html = read_web("index.html")
        self.assertIn('id="mon-vram-foot"', html)
        self.assertLess(html.index('id="mon-vram-foot"'),
                        html.index('id="mon-vram-chart"'))

    def test_controller_sums_memory_and_annotates_the_source(self):
        app_js = read_web("app.js")
        self.assertIn("mon-vram-foot", app_js)
        # the degraded foot reuses the shared GPU reason, like its peers
        self.assertIn("gpu reports no memory", app_js)
        self.assertIn("degraded($(\"mon-vram-foot\"), gpuReason)", app_js)
        # the temperature foot names the gpus[0] source index
        self.assertIn("gpuTempIndex", app_js)
        self.assertIn("[\"\u6765\u6e90\", false], [\" GPU \"", app_js)

class ConsoleRenderNodeTests(unittest.TestCase):
    def test_controller_render_logic_under_node(self):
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
