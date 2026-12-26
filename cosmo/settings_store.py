"""JSON-backed settings storage with validation and atomic persistence.

The store owns one JSON file. Known keys are validated against the schema on
both load and write; keys on disk that the schema does not know are kept
untouched in an ``extras`` bag so forward/backward file sharing never loses
data. A file that fails to parse is quarantined next to the store and the
factory values are used instead, so one corrupt write can never brick the
launcher.
"""

from __future__ import annotations

import json
import os
import time
from typing import Callable, Optional

from .settings_schema import (
    FIELD_BY_NAME,
    FieldSpec,
    SettingsValueError,
    default_map,
    validate,
)

ChangeListener = Callable[[str, object], None]


SECRET_MASK = "\u2022" * 6


def mask_secret(value):
    """Public-view rendering of one stored value.

    A non-empty secret collapses to six bullet characters; every other
    value -- including an empty secret -- passes through unchanged, so
    clients can tell "unset" from "set" (PROGRESS design decision 5).
    """
    if isinstance(value, str) and value:
        return SECRET_MASK
    return value


class SettingsStore:
    def __init__(self, path: str, on_change: Optional[ChangeListener] = None):
        self.path = os.path.abspath(path)
        self._values: dict = default_map()
        self._extras: dict = {}
        self.load_warnings: list[str] = []
        self._listeners: list[ChangeListener] = []
        if on_change is not None:
            self._listeners.append(on_change)
        self.load()

    # ---------------------------------------------------------------- loading
    def load(self) -> None:
        self._values = default_map()
        self._extras = {}
        self.load_warnings = []
        if not os.path.exists(self.path):
            self.save()
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError) as exc:
            self._quarantine()
            self.load_warnings.append(f"settings file unreadable ({exc}); defaults used")
            self.save()
            return
        if not isinstance(raw, dict):
            self._quarantine()
            self.load_warnings.append("settings file is not an object; defaults used")
            self.save()
            return
        for key, value in raw.items():
            if key in FIELD_BY_NAME:
                try:
                    self._values[key] = validate(key, value)
                except SettingsValueError as exc:
                    self.load_warnings.append(f"stored value rejected: {exc}")
            else:
                self._extras[key] = value

    def _quarantine(self) -> None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = f"{self.path}.corrupt-{stamp}"
        try:
            os.replace(self.path, target)
        except OSError:
            pass

    # ----------------------------------------------------------------- saving
    def save(self) -> None:
        merged = dict(self._values)
        merged.update(self._extras)
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        tmp = f"{self.path}.tmp-{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(merged, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)

    # --------------------------------------------------------------- accessors
    def all(self) -> dict:
        return dict(self._values)

    def extras(self) -> dict:
        return dict(self._extras)

    def get(self, name: str):
        if name not in FIELD_BY_NAME:
            raise SettingsValueError(f"unknown settings key: {name!r}")
        return self._values[name]

    def spec(self, name: str) -> FieldSpec:
        spec = FIELD_BY_NAME.get(name)
        if spec is None:
            raise SettingsValueError(f"unknown settings key: {name!r}")
        return spec

    def is_protected(self, name: str) -> bool:
        spec = FIELD_BY_NAME.get(name)
        return bool(spec and spec.protected)

    # ----------------------------------------------------------------- writes
    def set(self, name: str, value, *, privileged: bool = False) -> None:
        self.update({name: value}, privileged=privileged)

    def update(self, changes: dict, *, privileged: bool = False) -> None:
        """Apply a batch of changes atomically.

        Every candidate is validated first; if any fails, nothing is applied.
        Protected keys (engine_dir, python) require ``privileged=True``, which
        only engine-side tooling passes.
        """
        checked: list[tuple[str, object]] = []
        for key, value in changes.items():
            spec = FIELD_BY_NAME.get(key)
            if spec is None:
                raise SettingsValueError(f"unknown settings key: {key!r}")
            if spec.protected and not privileged:
                raise SettingsValueError(
                    f"{key} is protected; engine tooling must write it")
            checked.append((key, validate(key, value)))
        for key, value in checked:
            self._values[key] = value
        self.save()
        for key, value in checked:
            for listener in self._listeners:
                listener(key, value)

    # ------------------------------------------------------------- public view
    def public_view(self, extra: Optional[dict] = None) -> dict:
        """Settings as shown to clients: secrets masked, derived flags merged."""
        out = {}
        for name, value in self._values.items():
            spec = FIELD_BY_NAME[name]
            if spec.secret:
                out[name] = mask_secret(value)
            else:
                out[name] = (
                    list(value) if isinstance(value, list)
                    else dict(value) if isinstance(value, dict)
                    else value
                )
        if extra:
            out.update(extra)
        return out

    def subscribe(self, listener: ChangeListener) -> None:
        self._listeners.append(listener)
