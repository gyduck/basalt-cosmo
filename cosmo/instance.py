"""Single-instance guard and startup registration.

Two acceptance behaviours from spec section 9 live here:

  * a second launcher start against the same data directory detects the
    first one through a pid-stamped lock file and refuses to double-open;
    a lock left behind by a dead process is taken over;
  * the autostart entry is a small .cmd file in the Windows Startup folder,
    written and removed on request (the folder is injectable for tests).
"""

from __future__ import annotations

import os
import subprocess
from typing import Callable, Optional


def is_elevated() -> bool:
    """True when the current process carries Windows administrator rights."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


class InstanceLockedError(RuntimeError):
    def __init__(self, pid: int):
        super().__init__("another cosmo instance holds the lock (pid %d)" % pid)
        self.pid = pid


def pid_alive(pid: int) -> bool:
    """True when the pid refers to a live process.

    Windows probing avoids os.kill: signalling the own process there
    interferes with later thread creation, so an OpenProcess + exit-code
    query is used instead. On POSIX the classic signal-0 probe is fine.
    """
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            # 0x1000 = PROCESS_QUERY_LIMITED_INFORMATION
            handle = kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            kernel32.CloseHandle(handle)
            return code.value == 259  # STILL_ACTIVE
        except (AttributeError, OSError):
            return True  # cannot probe: assume alive (conservative)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by someone else
    except OSError:
        return False
    return True


class InstanceLock:
    """A pid-stamped lock file inside the data directory.

    alive_fn is injectable so tests can simulate a dead holder without
    racing Windows pid reuse.
    """

    def __init__(self, data_dir: str, alive_fn=None):
        self.path = os.path.join(os.path.abspath(data_dir), "launcher.lock")
        self._alive = alive_fn or pid_alive

    def acquire(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    holder = int(fh.read().strip() or "0")
            except (OSError, ValueError):
                holder = 0  # unreadable lock: treat as stale
            if holder and self._alive(holder):
                raise InstanceLockedError(holder)
        self._write(os.getpid())

    def _write(self, pid: int) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(str(pid))
        os.replace(tmp, self.path)

    def release(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                holder = int(fh.read().strip() or "0")
        except (OSError, ValueError):
            return
        # remove only after closing the read handle: Windows refuses to
        # delete a file that this process still holds open
        if holder == os.getpid():
            try:
                os.remove(self.path)
            except OSError:
                pass


class AutostartRegistrar:
    """Manages the Startup-folder entry for boot-time launch.

    The entry is a .cmd wrapper so the registration works without a
    packaged executable; the command line it runs is written into the file.
    """

    ENTRY_NAME = "cosmo.cmd"

    def __init__(self, folder_fn: Optional[Callable[[], str]] = None):
        self._folder = folder_fn or self._default_folder

    @staticmethod
    def _default_folder() -> str:
        appdata = os.environ.get("APPDATA", "")
        return os.path.join(appdata, "Microsoft", "Windows", "Start Menu",
                            "Programs", "Startup")

    def entry_path(self) -> str:
        return os.path.join(self._folder(), self.ENTRY_NAME)

    def is_registered(self) -> bool:
        return os.path.isfile(self.entry_path())

    def register(self, command: str) -> dict:
        command = (command or "").strip()
        if not command:
            return {"ok": False, "message": "empty command"}
        folder = self._folder()
        os.makedirs(folder, exist_ok=True)
        with open(self.entry_path(), "w", encoding="utf-8") as fh:
            fh.write("@echo off\nrem Basalt Cosmo autostart entry\n" + command + "\n")
        return {"ok": True, "message": "autostart registered",
                "path": self.entry_path()}

    def unregister(self) -> dict:
        path = self.entry_path()
        if os.path.isfile(path):
            try:
                os.remove(path)
                return {"ok": True, "message": "autostart removed"}
            except OSError as exc:
                return {"ok": False, "message": str(exc)}
        return {"ok": True, "message": "nothing to remove"}
