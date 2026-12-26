"""The watchdog: decides when a stale heartbeat retires the launcher.

Maintenance answer A3 defines three run modes, and the mode is recorded
explicitly on the app (also visible through /api/state) so tests and
operators can assert on it:

  1. "window"   -- a windowed console form. The watchdog retires the
                   launcher when the heartbeat has been stale longer than
                   watchdog_seconds AND no window process is alive.
  2. "web"      -- pure web serving. The heartbeat is the liveness signal;
                   stale beyond the threshold retires the launcher (the
                   service form is declared via --no-window/--keep-alive,
                   which moves us to mode 3).
  3. "headless" -- --no-window / --keep-alive. The watchdog is disabled;
                   missing heartbeats never retire the launcher.

watchdog_seconds == 0 also disables the watchdog. A launcher that never
received any heartbeat is treated as alive (the console may simply not have
been opened yet); recorded as design decision 12 in PROGRESS.md.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional


class Watchdog:
    """Periodically evaluates the A3 rules against the live app state."""

    def __init__(self, app, on_retire: Callable[[str], None],
                 check_interval: float = 1.0,
                 window_alive: Optional[Callable[[], bool]] = None):
        self.app = app
        self.on_retire = on_retire
        self.check_interval = check_interval
        self.window_alive = window_alive or (lambda: bool(app.window_open))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def mode(self) -> str:
        """The explicitly recorded run mode (A3 requires visibility)."""
        return self.app.service_mode

    def enabled(self) -> bool:
        if self.mode == "headless":
            return False
        return int(self.app.settings.get("watchdog_seconds")) > 0

    def heartbeat_stale(self) -> bool:
        age = self.app.heartbeat_age()
        if age is None:
            return False  # never any heartbeat: treat as alive
        threshold = int(self.app.settings.get("watchdog_seconds"))
        return age > threshold

    def check_once(self) -> Optional[str]:
        """None = keep running; a reason string = retire now."""
        if not self.enabled():
            return None
        if not self.heartbeat_stale():
            return None
        if self.mode == "window" and self.window_alive():
            return None  # window still on screen even without heartbeats
        return "heartbeat stale for more than %ds in mode %s" % (
            int(self.app.settings.get("watchdog_seconds")), self.mode)

    # ---------------------------------------------------------------- loop
    def run(self) -> None:
        while not self._stop_event.is_set():
            self._stop_event.wait(self.check_interval)
            reason = self.check_once()
            if reason is not None:
                self.on_retire(reason)
                return

    def start_background(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
