"""Registry of every persisted Basalt Cosmo settings key.

Each key is described by one ``FieldSpec``: its storage type, factory value,
and the guards checked on write.

  * ``choices``          when non-empty, string values must be a member.
  * ``minimum``/``maximum``  inclusive bounds for integer keys.
  * ``secret``           value is masked in public views (state API, logs).
  * ``protected``        generic settings writes are refused; only engine-side
                         tooling (the engine page / repair tooling) writes
                         these keys.
  * ``color``            string key that may hold either an empty value (the
                         theme default) or a six-digit hex triplet such as
                         ``#2563eb``; nothing else is accepted.

The key set follows CLEANROOM-SPEC.md section 5. Value domains that the spec
describes only in prose (vision modes, io placement, model sources, theme,
locale) are enumerated here; the chosen vocabularies are recorded as open
questions in PROGRESS.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional


class SettingsValueError(ValueError):
    """Raised when a candidate value fails schema validation."""


TYPE_STR = "str"
TYPE_INT = "int"
TYPE_BOOL = "bool"
TYPE_STR_LIST = "str_list"
TYPE_OBJ = "obj"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: str
    default: Any
    choices: tuple = ()
    minimum: Optional[int] = None
    maximum: Optional[int] = None
    secret: bool = False
    protected: bool = False
    note: str = ""
    color: bool = False


def _s(name, default="", *, secret=False, protected=False, note="", choices=()):
    return FieldSpec(name, TYPE_STR, default, choices=tuple(choices),
                     secret=secret, protected=protected, note=note)


def _c(name, note=""):
    """String key accepting an empty value or a #rrggbb triplet."""
    return FieldSpec(name, TYPE_STR, "", note=note, color=True)


def _i(name, default, *, lo=None, hi=None, note=""):
    return FieldSpec(name, TYPE_INT, default, minimum=lo, maximum=hi, note=note)


def _b(name, default, *, note=""):
    return FieldSpec(name, TYPE_BOOL, default, note=note)


# Ordered registry; order is stable so generated views are deterministic.
FIELDS: tuple[FieldSpec, ...] = (
    # --- engine repository location and update-source behavior -------------
    _s("engine_dir", protected=True,
       note="active engine version directory; written by engine tooling"),
    _s("engine_root", note="workspace root that holds engine version folders"),
    _s("engine_repo", note="upstream repository slug used for update checks"),
    _s("engine_mirror", default="direct",
       note="download mirror identifier"),
    _b("engine_auto_check", False, note="check for updates automatically"),
    _i("engine_check_hours", 6, lo=1, hi=720,
       note="interval between automatic update checks"),
    _b("engine_include_prerelease", True,
       note="let pre-release versions participate in update checks"),
    # --- interpreter for the engine runtime --------------------------------
    _s("python", protected=True,
       note="engine virtual-environment interpreter; written by repair tooling"),
    # --- model packages -----------------------------------------------------
    FieldSpec("models_dirs", TYPE_STR_LIST, [],
              note="folders scanned for model packages"),
    _s("model_source", default="huggingface", note="where new models are fetched from",
       choices=("huggingface", "modelscope")),
    _s("modelscope_token", secret=True, note="access token for the modelscope source"),
    _s("auto_model", note="model path started automatically with the engine"),
    _s("last_model", note="most recently selected model path"),
    # --- network and access --------------------------------------------------
    _s("host", default="127.0.0.1", note="address the engine API binds to"),
    _i("port", 8080, lo=1, hi=65535, note="engine API port"),
    _b("lan", True, note="expose the engine API on the local network"),
    _s("api_key", secret=True, note="bearer key required by the engine API"),
    _b("web_lan", False, note="expose the launcher console on the local network"),
    _s("web_token", secret=True, note="access code for console visitors"),
    _i("ui_port", 8799, lo=1, hi=65535, note="port the launcher console listens on"),
    # --- inference parameters -------------------------------------------------
    _s("vision", default="dynamic", note="vision tower placement policy",
       choices=("off", "dynamic", "on")),
    _s("gpu", default="0", note="gpu device selection expression"),
    _s("gpu_mode", note="explicit gpu mode override, empty means automatic"),
    _s("kv", default="k8v4", note="kv cache quantization label handed to the engine"),
    _i("kv_resident", 0, lo=0, hi=65536, note="mib of kv cache pinned in vram"),
    _i("max_context", 1048576, lo=1024, hi=16777216,
       note="context window requested from the engine"),
    _i("max_running", 1, lo=0, hi=64, note="concurrent request slots"),
    _s("ple_io", default="ram", note="placement for the positional embedding cache",
       choices=("ram", "disk")),
    _s("expert_cache", default="auto", note="expert weight cache policy"),
    _i("spec", 4, lo=1, hi=16, note="speculative decoding depth"),
    _s("extra_args", note="additional raw command-line arguments for the engine"),
    # --- memory budget series --------------------------------------------------
    _i("peer_reserve_mib", 0, lo=0, hi=65536, note="vram reserved for peer transfers"),
    _i("resident_budget_gib", 0, lo=0, hi=512, note="gib budget for resident weights"),
    _i("vram_reserve_mib", 1024, lo=0, hi=65536, note="vram kept free of model use"),
    _i("ram_reserve_mib", 8192, lo=0, hi=262144, note="ram kept free of model use"),
    _i("checkpoint_pool_mib", 2048, lo=0, hi=262144,
       note="vram pool size for checkpoint staging"),
    # --- appearance and window --------------------------------------------------
    _s("theme", default="auto", note="color theme",
       choices=("auto", "light", "dark")),
    _s("locale", default="zh-CN", note="interface language; 'system' follows the OS",
       choices=("system", "zh-CN", "zh-TW", "en", "ja")),
    _s("window_mode", default="edge", note="how the console window is opened",
       choices=("edge", "browser", "window")),
    _s("window_close_action", default="ask",
       note="what closing the window does",
       choices=("ask", "minimize", "exit")),
    FieldSpec("window_geometry", TYPE_OBJ, {},
              note="remembered window position and size"),
    # --- interface customization (button colour, monitor card layout) -----
    _c("accent_color",
       note="button colour override; empty means the theme default blue"),
    FieldSpec("monitor_order", TYPE_STR_LIST, [],
              note="monitor card order as card ids"),
    FieldSpec("monitor_hidden", TYPE_STR_LIST, [],
              note="monitor card ids currently hidden from the page"),
    # --- watchdog and autostart ---------------------------------------------------
    _i("watchdog_seconds", 45, lo=0, hi=86400,
       note="staleness threshold before the watchdog may retire the launcher"),
    _b("stop_engine_on_exit", True, note="stop the engine when the launcher exits"),
    _b("autostart", False, note="register the launcher to start with windows"),
    _b("autostart_hidden", True, note="start the autostart entry without a window"),
    # --- login protection -----------------------------------------------------------
    _s("auth_user", default="admin", note="account name used for console login"),
    _i("session_hours", 24, lo=1, hi=8760, note="lifetime granted to a login session"),
    _i("login_max_fails", 5, lo=1, hi=100,
       note="failed logins that trigger a lockout"),
    _i("login_lock_minutes", 30, lo=0, hi=10080,
       note="lockout duration in minutes"),
)

FIELD_BY_NAME: dict[str, FieldSpec] = {f.name: f for f in FIELDS}

# Derived flags reported alongside settings but never written through them.
DERIVED_KEYS: tuple[str, ...] = ("password_set",)


def default_map() -> dict:
    """Fresh copy of every factory value (list/dict defaults are copied)."""
    out = {}
    for spec in FIELDS:
        if isinstance(spec.default, list):
            out[spec.name] = list(spec.default)
        elif isinstance(spec.default, dict):
            out[spec.name] = dict(spec.default)
        else:
            out[spec.name] = spec.default
    return out


HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _check_geometry(value: Any) -> None:
    if not isinstance(value, dict):
        raise SettingsValueError("window_geometry must be an object")
    for key in ("x", "y", "width", "height"):
        if key in value:
            part = value[key]
            if isinstance(part, bool) or not isinstance(part, int) or part < 0:
                raise SettingsValueError(
                    f"window_geometry.{key} must be a non-negative integer")


def validate(name: str, value: Any) -> Any:
    """Validate one candidate value; returns the value when it is acceptable.

    Raises :class:`SettingsValueError` with a message naming the key and the
    problem. Booleans are deliberately not accepted where integers are
    expected even though ``bool`` subclasses ``int`` in Python.
    """
    spec = FIELD_BY_NAME.get(name)
    if spec is None:
        raise SettingsValueError(f"unknown settings key: {name!r}")

    if spec.type == TYPE_STR:
        if not isinstance(value, str):
            raise SettingsValueError(f"{name} must be a string")
        if spec.choices and value not in spec.choices:
            raise SettingsValueError(
                f"{name} must be one of: {', '.join(spec.choices)}")
        if spec.color and value and not HEX_COLOR.fullmatch(value):
            raise SettingsValueError(
                f"{name} must be empty or a hex colour like #2563eb")
        return value

    if spec.type == TYPE_INT:
        if isinstance(value, bool) or not isinstance(value, int):
            raise SettingsValueError(f"{name} must be an integer")
        if spec.minimum is not None and value < spec.minimum:
            raise SettingsValueError(
                f"{name} must be >= {spec.minimum}, got {value}")
        if spec.maximum is not None and value > spec.maximum:
            raise SettingsValueError(
                f"{name} must be <= {spec.maximum}, got {value}")
        return value

    if spec.type == TYPE_BOOL:
        if not isinstance(value, bool):
            raise SettingsValueError(f"{name} must be true or false")
        return value

    if spec.type == TYPE_STR_LIST:
        if not isinstance(value, list):
            raise SettingsValueError(f"{name} must be a list of strings")
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise SettingsValueError(
                    f"{name} must contain only non-empty strings")
        return list(value)

    if spec.type == TYPE_OBJ:
        if name == "window_geometry":
            _check_geometry(value)
        else:
            if not isinstance(value, dict):
                raise SettingsValueError(f"{name} must be an object")
        return value

    raise SettingsValueError(f"{name}: unhandled type {spec.type!r}")  # pragma: no cover
