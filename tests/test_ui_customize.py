"""Fork-line UI sync tests: the three customization settings keys and the
card-board / accent logic exercised at module level.

The schema cases pin the validation contract (empty-or-hex accent colour,
string-list layout keys, defaults, atomic batches). The HTTP cases prove the
keys survive a real /api/settings round trip and reach /api/state. The
hardware cases pin the sampling additions that feed the nine cards (CPU
utilisation from system times, NIC throughput from interface counters, GPU
utilisation parsing, and their degradation paths). The Node harness drives
the shipped card-customize.js factory against a DOM stub -- the same
pattern as the observer harness -- so layout and panel rules are verified
without a browser; it skips itself when Node.js is absent.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request

from cosmo.app import CosmoApp
from cosmo.hw import HardwareSampler, parse_nvidia_smi
from cosmo.i18n import TRANSLATIONS, roundtrip
from cosmo.settings_schema import SettingsValueError, default_map, validate
from cosmo.settings_store import SettingsStore

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(REPO_ROOT, "cosmo", "web")
HARNESS = os.path.join(REPO_ROOT, "tests", "js", "card_customize_harness.js")
NODE = shutil.which("node")


def read_web(name):
    with open(os.path.join(WEB_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class AccentColorSchemaTests(unittest.TestCase):
    def test_default_is_empty(self):
        self.assertEqual(default_map()["accent_color"], "")

    def test_accepts_empty_and_hex(self):
        self.assertEqual(validate("accent_color", ""), "")
        self.assertEqual(validate("accent_color", "#2563eb"), "#2563eb")
        self.assertEqual(validate("accent_color", "#ABCDEF"), "#ABCDEF")

    def test_rejects_other_strings(self):
        for bad in ("blue", "#12345", "#1234567", "#2563EB ", " 2563eb",
                    7, None, ["#2563eb"]):
            with self.assertRaises(SettingsValueError):
                validate("accent_color", bad)


class MonitorLayoutSchemaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "settings.json")

    def tearDown(self):
        self.tmp.cleanup()

    def make(self):
        return SettingsStore(self.path)

    def test_defaults_are_empty_lists(self):
        store = self.make()
        self.assertEqual(store.get("monitor_order"), [])
        self.assertEqual(store.get("monitor_hidden"), [])

    def test_layout_keys_roundtrip(self):
        store = self.make()
        store.update({"monitor_order": ["net", "cpu", "temp", "mem"],
                      "monitor_hidden": ["disk"]})
        reloaded = self.make()
        self.assertEqual(reloaded.get("monitor_order"),
                         ["net", "cpu", "temp", "mem"])
        self.assertEqual(reloaded.get("monitor_hidden"), ["disk"])

    def test_rejects_bad_shapes(self):
        store = self.make()
        with self.assertRaises(SettingsValueError):
            store.set("monitor_order", "cpu")
        with self.assertRaises(SettingsValueError):
            store.set("monitor_order", ["cpu", 3])
        with self.assertRaises(SettingsValueError):
            store.set("monitor_hidden", {})

    def test_batch_with_new_keys_is_atomic(self):
        store = self.make()
        with self.assertRaises(SettingsValueError):
            store.update({"accent_color": "#16a34a", "monitor_order": "bad"})
        self.assertEqual(store.get("accent_color"), "")
        self.assertEqual(store.get("monitor_order"), [])


class SettingsHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cosmo-uic-")
        self.app = CosmoApp(os.path.join(self.tmp, "data"), service_mode="web")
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

    def test_three_keys_roundtrip_over_http(self):
        status, body = self._request("POST", "/api/settings", {
            "accent_color": "#7c3aed",
            "monitor_order": ["net", "cpu", "temp", "mem", "disk", "gpuload",
                              "vram", "pcie", "power"],
            "monitor_hidden": ["disk"],
        })
        self.assertEqual(status, 200, body)
        self.assertTrue(body["ok"])
        status, body = self._request("GET", "/api/settings")
        settings = body["settings"]
        self.assertEqual(settings["accent_color"], "#7c3aed")
        self.assertEqual(settings["monitor_hidden"], ["disk"])
        self.assertEqual(len(settings["monitor_order"]), 9)

    def test_invalid_accent_rejected(self):
        status, body = self._request("POST", "/api/settings",
                                     {"accent_color": "blue"})
        self.assertEqual(status, 400)
        self.assertIn("hex", body.get("error", ""))

    def test_reset_to_theme_default(self):
        self._request("POST", "/api/settings", {"accent_color": "#0e9f6e"})
        status, body = self._request("POST", "/api/settings",
                                     {"accent_color": ""})
        self.assertEqual(status, 200, body)
        status, body = self._request("GET", "/api/settings")
        self.assertEqual(body["settings"]["accent_color"], "")

    def test_state_exposes_customization_keys(self):
        status, body = self._request("GET", "/api/state")
        settings = body["settings"]
        for key in ("accent_color", "monitor_order", "monitor_hidden"):
            self.assertIn(key, settings)


class SamplerCustomizationDataTests(unittest.TestCase):
    class FakeApp:
        data_dir = "."

    def test_cpu_usage_from_two_samples(self):
        readings = [(100, 1000, 500), (300, 1600, 800)]
        clock = [100.0]          # stable within a sample; advanced between

        def tick():
            return clock[0]

        sampler = HardwareSampler(
            self.FakeApp(), time_fn=tick,
            cpu_times_reader=lambda: readings.pop(0) if readings else (0, 0, 0),
            net_reader=lambda: (0, 0))
        first = sampler.sample()
        self.assertIsNone(first["cpu"]["usage_pct"])
        self.assertIn("second sample", first["cpu"]["usage_reason"])
        clock[0] += 2.0
        second = sampler.sample()
        # idle grew 200 while the busy window grew 900 -> 1 - 200/900
        self.assertEqual(second["cpu"]["usage_pct"], 77.8)

    def test_cpu_usage_degrades_when_reader_fails(self):
        def failing():
            raise OSError("no api")

        sampler = HardwareSampler(self.FakeApp(), cpu_times_reader=failing,
                                  net_reader=lambda: (0, 0))
        snap = sampler.sample()
        self.assertIsNone(snap["cpu"]["usage_pct"])
        self.assertIn("no api", snap["cpu"]["usage_reason"])

    def test_net_rate_from_two_samples(self):
        counters = [(10 * 1048576, 4 * 1048576), (12 * 1048576, 5 * 1048576)]
        clock = [100.0]          # stable within a sample; advanced between

        def tick():
            return clock[0]

        sampler = HardwareSampler(
            self.FakeApp(), time_fn=tick,
            cpu_times_reader=lambda: (0, 100, 50),
            net_reader=lambda: counters.pop(0))
        first = sampler.sample()
        self.assertTrue(first["net"]["available"])
        self.assertIsNone(first["net"]["down_mbps"])
        self.assertIn("second sample", first["net"]["rate_reason"])
        clock[0] += 2.0          # exactly two seconds between the baselines
        second = sampler.sample()
        self.assertEqual(second["net"]["down_mbps"], 1.0)
        self.assertEqual(second["net"]["up_mbps"], 0.5)

    def test_net_degrades_when_reader_fails(self):
        def failing():
            raise OSError("no table")

        sampler = HardwareSampler(self.FakeApp(), net_reader=failing,
                                  cpu_times_reader=lambda: (0, 100, 50))
        snap = sampler.sample()
        self.assertFalse(snap["net"]["available"])
        reasons = {u["item"]: u["reason"] for u in snap["unavailable"]}
        self.assertIn("no table", reasons["net"])

    def test_gpu_utilization_column(self):
        seven = parse_nvidia_smi("GPU, 40, 5.0, 1, 2, 3, 42")
        self.assertEqual(seven[0]["utilization_pct"], 42)
        six = parse_nvidia_smi("GPU, 40, 5.0, 1, 2, 3")
        self.assertIsNone(six[0]["utilization_pct"])
        na = parse_nvidia_smi("GPU, 40, N/A, 1, 2, 3, N/A")
        self.assertIsNone(na[0]["utilization_pct"])


class CardCustomizeNodeTests(unittest.TestCase):
    def test_layout_and_panel_logic_under_node(self):
        if not NODE:
            self.skipTest("node.js not installed")
        completed = subprocess.run(
            [NODE, HARNESS, WEB_DIR],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        self.assertIn("CARD-CUSTOMIZE-OK", completed.stdout)


class EditModeStructureTests(unittest.TestCase):
    """F8 (spec section 3, card customisation = edit mode): the customise
    button drives edit mode; per-card hide buttons and the explanation bar
    replace the old panel rows."""

    def test_toggle_button_and_hosts_exist_in_the_page(self):
        html = read_web("index.html")
        self.assertIn('id="mon-board-toggle"', html)
        self.assertIn(">自定义卡片</button>", html)
        self.assertIn('id="monitor-board"', html)
        self.assertIn('id="monitor-grid"', html)

    def test_hide_button_visibility_is_css_driven(self):
        css = read_web("style.css")
        hide = re.search(r"\.mon-hide-btn \{([^}]*)\}", css)
        editing = re.search(
            r"\.monitor-grid\.is-editing \.mon-hide-btn \{([^}]*)\}", css)
        toggle = re.search(r"#mon-board-toggle\.is-editing \{([^}]*)\}", css)
        card = re.search(r"\.mon-card \{([^}]*)\}", css)
        self.assertTrue(hide and editing and toggle and card,
                        "edit-mode rules missing from style.css")
        # the hide button is hidden outside edit mode, absolutely placed at
        # the card corner, and the card anchors the corner position
        self.assertIn("display: none", hide.group(1))
        self.assertIn("position: absolute", hide.group(1))
        self.assertIn("top:", hide.group(1))
        self.assertIn("left:", hide.group(1))
        self.assertIn("display: flex", editing.group(1))
        self.assertIn("position: relative", card.group(1))

    def test_controller_wires_edit_mode_and_hardware_gate(self):
        app_js = read_web("app.js")
        self.assertIn('gridHost: $("monitor-grid")', app_js)
        self.assertIn("hardwareManaged", app_js)
        self.assertIn("conditionFor: batteryCondition", app_js)

    def test_hardware_priority_beats_the_hidden_list(self):
        # F8-5: a hardware-managed card's visibility follows the hardware
        # condition alone -- the persisted hidden list overrides it neither
        # when the gate is met nor when it is not; the drawer excludes it.
        js = read_web("card-customize.js")
        self.assertIn("var off = isManaged(order[i])", js)
        self.assertIn("? !conditionMet(order[i])", js)
        self.assertIn("!isManaged(order[i])", js)

    def test_old_panel_rows_are_gone(self):
        js = read_web("card-customize.js")
        css = read_web("style.css")
        self.assertNotIn("\u4e0a\u79fb", js)              # 上移 panel copy
        self.assertNotIn("monitor-panel-row", css)
        self.assertNotIn("renderPanel", js)

    def test_edit_mode_copy_is_keyed_in_every_locale(self):
        sources = ["完成编辑",
                   "编辑模式：长按卡片可拖拽排序，点 × 隐藏；隐藏的卡片在底部抽屉还原。"]
        for source in sources:
            for locale, table in TRANSLATIONS.items():
                self.assertIn(source, table,
                              "%s missing %r" % (locale, source))
                self.assertEqual(roundtrip(source, locale), source)



class DragReorderStructureTests(unittest.TestCase):
    """F8 (spec section 3): long-press drag reordering -- the pointer state
    machine, its threshold injection points, and the drag visual rules."""

    def test_drag_css_rules_exist(self):
        css = read_web("style.css")
        dragging = re.search(r"\.monitor-grid\.is-dragging \{([^}]*)\}", css)
        pass_through = re.search(
            r"\.monitor-grid\.is-dragging \.mon-card \{([^}]*)\}", css)
        drag_card = re.search(r"\.mon-card\.is-drag \{([^}]*)\}", css)
        target = re.search(r"\.mon-card\.is-drop-target \{([^}]*)\}", css)
        self.assertTrue(dragging and pass_through and drag_card and target,
                        "drag rules missing from style.css")
        self.assertIn("user-select: none", dragging.group(1))
        self.assertIn("pointer-events: none", pass_through.group(1))

    def test_state_machine_exposes_threshold_injection_points(self):
        js = read_web("card-customize.js")
        for marker in ("longPressMs", "moveThreshold", "pointerDown",
                       "pointerMove", "pointerUp", "pointerCancel",
                       "dropOrder", "insertionIndex", "is-dragging",
                       "is-drop-target"):
            self.assertIn(marker, js)
        # the default hold time is the spec's ~350ms
        self.assertIn("? env.longPressMs : 350;", js)

    def test_drop_persists_through_the_write_queue(self):
        js = read_web("card-customize.js")
        # the drop commits the reordered monitor_order through the
        # serialised queue, never a bare write
        self.assertIn("commit(function (currentOrder, hidden)", js)
        self.assertIn("dropOrder(currentOrder, id, index)", js)



class DrawerStructureTests(unittest.TestCase):
    """F8 (spec section 3): hidden cards wait in a bottom drawer with a
    restore button; the drawer appears only while something is hidden and the
    edit-mode toggle never changes its visibility."""

    def test_drawer_lives_at_the_bottom_of_the_monitor_page(self):
        html = read_web("index.html")
        self.assertIn('id="monitor-drawer"', html)
        self.assertIn('id="monitor-drawer-list"', html)
        self.assertIn(">隐藏卡片</div>", html)
        # the drawer sits after the card grid, inside the monitor section
        grid_at = html.index('id="monitor-grid"')
        drawer_at = html.index('id="monitor-drawer"')
        section_end = html.index("</section>", drawer_at)
        self.assertGreater(drawer_at, grid_at)
        self.assertLess(drawer_at, section_end)

    def test_drawer_is_sticky_and_selfcontained_when_empty(self):
        css = read_web("style.css")
        drawer = re.search(r"\.monitor-drawer \{([^}]*)\}", css)
        self.assertTrue(drawer)
        self.assertIn("position: sticky", drawer.group(1))
        self.assertIn("bottom:", drawer.group(1))
        # the shipped markup starts hidden; JS flips it only with content
        html = read_web("index.html")
        self.assertIn('<div id="monitor-drawer" class="monitor-drawer" hidden>',
                      html)

    def test_controller_wires_the_drawer_and_excludes_managed_cards(self):
        app_js = read_web("app.js")
        self.assertIn('drawerHost: $("monitor-drawer")', app_js)
        self.assertIn('drawerListHost: $("monitor-drawer-list")', app_js)
        js = read_web("card-customize.js")
        self.assertIn("drawerItems", js)
        self.assertIn("renderDrawer", js)
        # the drawer visibility follows the hidden list, not the edit mode
        self.assertIn("drawerHost.hidden = items.length === 0;", js)

    def test_drawer_copy_is_keyed_in_every_locale(self):
        for source in ("隐藏卡片", "还原", "还原此卡片"):
            for locale, table in TRANSLATIONS.items():
                self.assertIn(source, table,
                              "%s missing %r" % (locale, source))
                self.assertEqual(roundtrip(source, locale), source)

if __name__ == "__main__":
    unittest.main()