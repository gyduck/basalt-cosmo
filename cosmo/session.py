"""Console login state: password record, lockout bookkeeping, live sessions.

The password digest lives in its own auth file inside the data directory,
kept apart from settings.json. Failed attempts accumulate toward a lockout
governed by the login_max_fails / login_lock_minutes settings; a granted
session lasts session_hours. Sessions themselves are in-memory only -- a
launcher restart simply requires signing in again.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from typing import Callable, Optional


def _digest(salt_hex: str, password: str) -> str:
    return hashlib.sha256((salt_hex + password).encode("utf-8")).hexdigest()


class SessionManager:
    """Owns auth.json plus the in-memory table of live session tokens."""

    def __init__(self, path: str, settings_getter: Callable[[str], object],
                 now_fn: Optional[Callable[[], float]] = None):
        self.path = os.path.abspath(path)
        self._get = settings_getter          # reads one settings key by name
        self._now = now_fn or time.time
        self._sessions: dict[str, float] = {}   # token -> expiry epoch seconds
        self._auth: dict = {"salt": "", "password_hash": "", "fail_count": 0,
                            "lock_until": 0.0}
        self._load()

    # ---------------------------------------------------------------- storage
    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                for key in ("salt", "password_hash"):
                    if isinstance(raw.get(key), str):
                        self._auth[key] = raw[key]
                if isinstance(raw.get("fail_count"), int):
                    self._auth["fail_count"] = raw["fail_count"]
                if isinstance(raw.get("lock_until"), (int, float)):
                    self._auth["lock_until"] = float(raw["lock_until"])
        except (OSError, ValueError):
            pass  # an unreadable auth file degrades to "no password set"

    def _save(self) -> None:
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        tmp = f"{self.path}.tmp-{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self._auth, fh, ensure_ascii=False, indent=1,
                      sort_keys=True)
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ queries
    def password_set(self) -> bool:
        return bool(self._auth["password_hash"])

    def is_locked(self) -> bool:
        return self._auth["lock_until"] > self._now()

    def lock_seconds_left(self) -> int:
        return max(0, int(round(self._auth["lock_until"] - self._now())))

    def state(self) -> dict:
        """Public view of login status (no secrets)."""
        live = self._purge_expired()
        return {
            "logged_in": bool(live),
            "password_set": self.password_set(),
            "locked": self.is_locked(),
            "lock_seconds_left": self.lock_seconds_left() if self.is_locked() else 0,
        }

    def _purge_expired(self) -> list[str]:
        now = self._now()
        for tok in [t for t, e in self._sessions.items() if e <= now]:
            del self._sessions[tok]
        return list(self._sessions)

    # ------------------------------------------------------------- actions
    def login(self, password: str) -> dict:
        """Attempt a sign-in; always returns a dict with an "ok" flag.

        First run (no password recorded yet): any non-empty password becomes
        the account password. Afterwards the digest must match. Failures
        count toward the configured lockout.
        """
        if not isinstance(password, str) or not password:
            return {"ok": False, "message": "password is required"}
        if self.is_locked():
            return {"ok": False, "locked": True,
                    "message": "locked for %d more seconds" % self.lock_seconds_left()}
        if not self.password_set():
            self._auth["salt"] = secrets.token_hex(8)
            self._auth["password_hash"] = _digest(self._auth["salt"], password)
            self._auth["fail_count"] = 0
            self._auth["lock_until"] = 0.0
            self._save()
            return self._grant()
        if _digest(self._auth["salt"], password) == self._auth["password_hash"]:
            self._auth["fail_count"] = 0
            self._save()
            return self._grant()
        self._auth["fail_count"] += 1
        limit = int(self._get("login_max_fails"))
        if self._auth["fail_count"] >= limit:
            minutes = int(self._get("login_lock_minutes"))
            self._auth["lock_until"] = self._now() + minutes * 60.0
            self._auth["fail_count"] = 0
            message = "account locked after %d failed attempts" % limit
        else:
            message = "wrong password (%d of %d attempts)" % (
                self._auth["fail_count"], limit)
        self._save()
        return {"ok": False, "message": message}

    def _grant(self) -> dict:
        hours = max(1, int(self._get("session_hours")))
        token = secrets.token_hex(16)
        self._sessions[token] = self._now() + hours * 3600.0
        return {"ok": True, "token": token, "message": "signed in"}

    def logout(self, token: str) -> dict:
        if token in self._sessions:
            del self._sessions[token]
            return {"ok": True, "message": "signed out"}
        return {"ok": False, "message": "no such session"}

    def is_valid(self, token: str) -> bool:
        exp = self._sessions.get(token)
        return exp is not None and exp > self._now()

    def live_tokens(self) -> list[str]:
        return self._purge_expired()
