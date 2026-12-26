"""Milestone 1 tests: schema validation and JSON-backed settings storage."""

import json
import os
import tempfile
import unittest

from tephra.settings_schema import (
    FIELD_BY_NAME,
    FIELDS,
    SettingsValueError,
    default_map,
    validate,
)
from tephra.settings_store import SettingsStore


class SchemaShapeTests(unittest.TestCase):
    def test_every_field_has_type_and_factory(self):
        for spec in FIELDS:
            self.assertIn(spec.type, ("str", "int", "bool", "str_list", "obj"))
            self.assertNotEqual(spec.default, None, spec.name)

    def test_names_unique(self):
        names = [f.name for f in FIELDS]
        self.assertEqual(len(names), len(set(names)))

    def test_spec_covers_section5_keys(self):
        required = {
            "engine_dir", "engine_root", "engine_repo", "engine_mirror",
            "engine_auto_check", "engine_check_hours", "engine_include_prerelease",
            "python", "models_dirs", "model_source", "modelscope_token",
            "auto_model", "host", "port", "lan", "api_key", "web_lan",
            "web_token", "ui_port", "vision", "gpu", "gpu_mode", "kv",
            "kv_resident", "max_context", "max_running", "ple_io",
            "expert_cache", "peer_reserve_mib", "resident_budget_gib",
            "vram_reserve_mib", "ram_reserve_mib", "checkpoint_pool_mib",
            "theme", "locale", "window_mode", "window_close_action",
            "window_geometry", "watchdog_seconds", "stop_engine_on_exit",
            "autostart", "autostart_hidden", "login_max_fails",
            "login_lock_minutes", "session_hours",
        }
        self.assertTrue(required.issubset(set(FIELD_BY_NAME)),
                        "missing: %s" % (required - set(FIELD_BY_NAME),))

    def test_protected_and_secret_flags(self):
        self.assertTrue(FIELD_BY_NAME["engine_dir"].protected)
        self.assertTrue(FIELD_BY_NAME["python"].protected)
        for name in ("api_key", "modelscope_token", "web_token"):
            self.assertTrue(FIELD_BY_NAME[name].secret)
            self.assertFalse(FIELD_BY_NAME[name].protected)


class ValidateTests(unittest.TestCase):
    def test_type_enforcement(self):
        self.assertEqual(validate("theme", "dark"), "dark")
        with self.assertRaises(SettingsValueError):
            validate("theme", 7)
        with self.assertRaises(SettingsValueError):
            validate("port", "8080")          # numeric string is not an int
        with self.assertRaises(SettingsValueError):
            validate("lan", 1)                # bool is not accepted for int keys
        with self.assertRaises(SettingsValueError):
            validate("max_running", True)
        with self.assertRaises(SettingsValueError):
            validate("models_dirs", "C:\\models")
        with self.assertRaises(SettingsValueError):
            validate("models_dirs", ["ok", 3])
        with self.assertRaises(SettingsValueError):
            validate("models_dirs", ["  "])
        with self.assertRaises(SettingsValueError):
            validate("window_geometry", [1, 2])

    def test_unknown_key(self):
        with self.assertRaises(SettingsValueError):
            validate("no_such_key", 1)

    def test_choice_enforcement(self):
        self.assertEqual(validate("locale", "system"), "system")
        for bad in ("fr", "ZH-cn", ""):
            with self.assertRaises(SettingsValueError):
                validate("locale", bad)
        self.assertEqual(validate("model_source", "modelscope"), "modelscope")
        with self.assertRaises(SettingsValueError):
            validate("model_source", "civitai")

    def test_numeric_bounds(self):
        validate("port", 1)
        validate("port", 65535)
        with self.assertRaises(SettingsValueError):
            validate("port", 0)
        with self.assertRaises(SettingsValueError):
            validate("port", 65536)
        validate("watchdog_seconds", 0)       # 0 disables the watchdog
        with self.assertRaises(SettingsValueError):
            validate("watchdog_seconds", -1)
        with self.assertRaises(SettingsValueError):
            validate("session_hours", 0)

    def test_geometry_shape(self):
        validate("window_geometry", {})
        validate("window_geometry", {"x": 10, "y": 20, "width": 800, "height": 600})
        with self.assertRaises(SettingsValueError):
            validate("window_geometry", {"width": -4})
        with self.assertRaises(SettingsValueError):
            validate("window_geometry", {"width": "800"})


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "settings.json")

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, **kw):
        return SettingsStore(self.path, **kw)

    def test_creates_file_with_defaults(self):
        store = self.make()
        self.assertTrue(os.path.exists(self.path))
        with open(self.path, encoding="utf-8") as fh:
            on_disk = json.load(fh)
        self.assertEqual(on_disk, default_map())

    def test_defaults_match_schema(self):
        store = self.make()
        for spec in FIELDS:
            self.assertEqual(store.get(spec.name), spec.default, spec.name)

    def test_roundtrip_typed_values(self):
        store = self.make()
        store.update({
            "models_dirs": ["C:\\one", "D:\\two"],
            "window_geometry": {"x": 1, "y": 2, "width": 900, "height": 700},
            "port": 9000,
            "lan": False,
            "locale": "ja",
        })
        reloaded = self.make()
        self.assertEqual(reloaded.get("models_dirs"), ["C:\\one", "D:\\two"])
        self.assertEqual(reloaded.get("window_geometry"),
                         {"x": 1, "y": 2, "width": 900, "height": 700})
        self.assertEqual(reloaded.get("port"), 9000)
        self.assertFalse(reloaded.get("lan"))
        self.assertEqual(reloaded.get("locale"), "ja")

    def test_invalid_write_rejected_and_nothing_changes(self):
        store = self.make()
        with self.assertRaises(SettingsValueError):
            store.set("port", 99999)
        self.assertEqual(store.get("port"), 8080)

    def test_batch_update_is_atomic(self):
        store = self.make()
        with self.assertRaises(SettingsValueError):
            store.update({"theme": "dark", "port": -5})
        self.assertEqual(store.get("theme"), "auto")
        self.assertEqual(store.get("port"), 8080)

    def test_protected_keys_need_privileged_flag(self):
        store = self.make()
        with self.assertRaises(SettingsValueError):
            store.set("engine_dir", "C:\\engines\\v1")
        with self.assertRaises(SettingsValueError):
            store.set("python", "C:\\py\\python.exe")
        store.set("engine_dir", "C:\\engines\\v1", privileged=True)
        store.set("python", "C:\\py\\python.exe", privileged=True)
        reloaded = self.make()
        self.assertEqual(reloaded.get("engine_dir"), "C:\\engines\\v1")
        self.assertTrue(reloaded.is_protected("engine_dir"))

    def test_change_listener_fires(self):
        seen = []
        store = self.make(on_change=lambda k, v: seen.append((k, v)))
        store.set("theme", "light")
        self.assertEqual(seen, [("theme", "light")])

    def test_corrupt_file_quarantined_and_defaults_used(self):
        self.make().set("theme", "dark")
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{ this is not json")
        store = self.make()
        self.assertEqual(store.get("theme"), "auto")
        self.assertTrue(store.load_warnings)
        survivors = [n for n in os.listdir(self.tmp.name)
                     if n.startswith("settings.json.corrupt-")]
        self.assertEqual(len(survivors), 1)

    def test_stored_invalid_value_rejected_on_load(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"port": "eighty", "theme": "dark"}, fh)
        store = self.make()
        self.assertEqual(store.get("port"), 8080)
        self.assertEqual(store.get("theme"), "dark")
        self.assertTrue(any("rejected" in w for w in store.load_warnings))

    def test_unknown_keys_preserved_across_save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"theme": "dark", "future_key": {"a": 1}}, fh)
        store = self.make()
        self.assertEqual(store.extras(), {"future_key": {"a": 1}})
        store.set("ui_port", 9001)
        reloaded = self.make()
        self.assertEqual(reloaded.extras(), {"future_key": {"a": 1}})
        self.assertEqual(reloaded.get("theme"), "dark")

    def test_public_view_masks_secrets(self):
        store = self.make()
        store.set("api_key", "sk-abcdef123456", privileged=True)
        store.set("modelscope_token", "ms-token", privileged=True)
        view = store.public_view(extra={"password_set": False})
        self.assertEqual(view["api_key"], "\u2022" * 6)
        self.assertEqual(view["modelscope_token"], "\u2022" * 6)
        self.assertEqual(view["web_token"], "")       # empty stays empty
        self.assertEqual(view["theme"], "auto")        # non-secret untouched
        self.assertFalse(view["password_set"])

    def test_public_view_copies_containers(self):
        store = self.make()
        store.set("models_dirs", ["C:\\m"], privileged=True)
        view = store.public_view()
        view["models_dirs"].append("mutated")
        self.assertEqual(store.get("models_dirs"), ["C:\\m"])


if __name__ == "__main__":
    unittest.main()
