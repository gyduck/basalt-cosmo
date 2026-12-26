"""Engine management: registry, version list, update checks, downloads,
activation, removal, local import, folder reveal and environment repair.

Installed versions are discovered two ways: by scanning the configured
engine_root folder, and by a small registry file (data/engines.json) that
records locally imported zips. A version lacking a usable runtime
(interpreter for engine.py, or a version-local venv) is flagged; activating
such a version automatically kicks off an environment repair job.

Update sources follow maintenance answer A2: an empty engine_repo means the
built-in default source applies; the built-in list lives here and is
documented in README.md.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from typing import Callable, Optional

from .engine_versions import (compare_versions, find_engine_executable,
                              parse_version, resolve_engine_dir)

# Built-in update-source candidates (A2). The first entry is this project's
# own source; further slots stay for the user to fill in.
BUILTIN_SOURCES = (
    {"id": "cosmo", "label": "Basalt Cosmo project update source",
     "url": "https://cosmo-project.github.io/engines/manifest.json"},
)

DOWNLOAD_CHUNK = 65536


def directory_size(path: str) -> int:
    total = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return total


def venv_interpreter(venv_dir: str) -> Optional[str]:
    if os.name == "nt":
        candidate = os.path.join(venv_dir, "Scripts", "python.exe")
    else:
        candidate = os.path.join(venv_dir, "bin", "python")
    return candidate if os.path.isfile(candidate) else None


def environment_status(version_dir: str, configured_python: str) -> dict:
    """Does this version directory have a usable runtime?

    Returns {"ok": bool, "reason": str}. engine.py needs an interpreter
    (the configured one, or a version-local venv); engine.exe stands alone.
    """
    found = find_engine_executable(version_dir)
    if found is None:
        return {"ok": False, "reason": "no engine program found"}
    _path, via_python = found
    if not via_python:
        return {"ok": True, "reason": "native executable"}
    local = venv_interpreter(os.path.join(version_dir, "venv"))
    if local is not None:
        return {"ok": True, "reason": "version-local venv"}
    if configured_python and os.path.isfile(configured_python):
        return {"ok": True, "reason": "configured interpreter"}
    return {"ok": False, "reason": "no interpreter for engine.py"}


class EngineRegistry:
    """Records locally imported versions in data/engines.json."""

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        self.entries: list[dict] = []
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict) and isinstance(raw.get("entries"), list):
                    self.entries = [e for e in raw["entries"]
                                    if isinstance(e, dict) and e.get("path")]
            except (OSError, ValueError):
                self.entries = []

    def _save(self) -> None:
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"entries": self.entries}, fh, ensure_ascii=False,
                      indent=1, sort_keys=True)
        os.replace(tmp, self.path)

    def add(self, path: str) -> None:
        path = os.path.abspath(path)
        if any(e["path"] == path for e in self.entries):
            return
        self.entries.append({"path": path,
                             "registered_at": time.time()})
        self._save()

    def remove(self, path: str) -> bool:
        path = os.path.abspath(path)
        before = len(self.entries)
        self.entries = [e for e in self.entries if e["path"] != path]
        if len(self.entries) != before:
            self._save()
            return True
        return False

    def paths(self) -> list[str]:
        return [e["path"] for e in self.entries]


class DownloadJob:
    """State of one download attempt; mutated by its worker thread."""

    def __init__(self, version: str, url: str):
        self.version = version
        self.url = url
        self.state = "downloading"     # downloading|done|error|cancelled
        self.received = 0
        self.total = 0
        self.message = ""
        self.started_at = time.time()
        self.cancel_requested = False

    def snapshot(self) -> dict:
        return {"version": self.version, "url": self.url,
                "state": self.state, "received": self.received,
                "total": self.total, "message": self.message,
                "started_at": self.started_at}


class EngineManager:
    """Implements the /api/engines/* behaviours on top of the app.

    fetcher and reveal_fn are injectable so tests never touch the network
    or the desktop shell.
    """

    def __init__(self, app, fetcher: Optional[Callable[[str], object]] = None,
                 reveal_fn: Optional[Callable[[str], object]] = None):
        self.app = app
        self._fetch = fetcher or self._http_fetch
        self._reveal = reveal_fn or self._desktop_reveal
        self.registry = EngineRegistry(
            os.path.join(app.data_dir, "engines.json"))
        self.update_info: dict = {}
        self.download: Optional[DownloadJob] = None
        self._download_thread: Optional[threading.Thread] = None
        self._repair_threads: dict[str, threading.Thread] = {}

    # ------------------------------------------------------------- sources
    def _http_fetch(self, url: str):
        req = urllib.request.Request(url, headers={"User-Agent": "cosmo-launcher"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _desktop_reveal(self, path: str) -> None:
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    def active_source(self) -> dict:
        """The update source in effect (spec section 3, download mirror).

        A configured engine_repo outranks everything; otherwise the mirror
        selected through the engine_mirror key picks a built-in candidate;
        an empty or "direct" mirror falls back to the first candidate.
        """
        repo = str(self.app.settings.get("engine_repo") or "").strip()
        if repo:
            return {"id": "configured", "label": repo, "repo": repo}
        mirror = str(self.app.settings.get("engine_mirror") or "").strip()
        if mirror and mirror != "direct":
            for source in BUILTIN_SOURCES:
                if source["id"] == mirror:
                    return dict(source)
        return dict(BUILTIN_SOURCES[0])

    def source_candidates(self) -> list:
        """Every source the console may pick from, with the active flag."""
        active_id = self.active_source().get("id")
        candidates = [{"id": s["id"], "label": s["label"],
                       "active": s["id"] == active_id}
                      for s in BUILTIN_SOURCES]
        repo = str(self.app.settings.get("engine_repo") or "").strip()
        if repo:
            candidates.append({"id": "configured", "label": repo,
                               "active": active_id == "configured"})
        return candidates

    def _fetch_latest(self) -> dict:
        """Query the active source; returns normalized update info."""
        source = self.active_source()
        try:
            if "repo" in source and "/" in source["repo"]:
                slug = source["repo"]
                data = self._fetch(
                    "https://api.github.com/repos/%s/releases/latest" % slug)
                tag = str(data.get("tag_name", "")).strip().lstrip("v")
                assets = data.get("assets") or []
                url = ""
                for asset in assets:
                    if str(asset.get("name", "")).endswith(".zip"):
                        url = str(asset.get("browser_download_url", ""))
                        break
                return {"source": source["label"], "newest": tag or None,
                        "download_url": url or None, "error": None
                        if tag else "no release tag found"}
            url = source.get("url", "")
            data = self._fetch(url) if url else {}
            newest = str(data.get("latest", "") or "").strip().lstrip("v")
            return {"source": source["label"], "newest": newest or None,
                    "download_url": data.get("url") or None,
                    "error": None if newest else "manifest has no latest entry"}
        except Exception as exc:
            return {"source": source["label"], "newest": None,
                    "download_url": None, "error": str(exc)}

    def check(self) -> dict:
        info = self._fetch_latest()
        info["checked_at"] = time.time()
        current = self.current_version()
        info["current"] = current
        info["update_available"] = bool(
            info["newest"] and current
            and compare_versions(info["newest"], current) > 0)
        self.update_info = info
        return info

    # --------------------------------------------------------------- listing
    def scan_roots(self) -> list[str]:
        roots = []
        root = str(self.app.settings.get("engine_root") or "").strip()
        if root and os.path.isdir(root):
            roots.append(root)
        engine_dir = str(self.app.settings.get("engine_dir") or "").strip()
        if engine_dir:
            resolved = resolve_engine_dir(engine_dir)
            if resolved:
                parent = os.path.dirname(resolved[0])
                if parent not in roots and os.path.isdir(parent):
                    roots.append(parent)
        return roots

    def current_version_dir(self) -> Optional[str]:
        resolved = resolve_engine_dir(
            str(self.app.settings.get("engine_dir") or ""))
        return resolved[0] if resolved else None

    def current_version(self) -> Optional[str]:
        current = self.current_version_dir()
        return os.path.basename(current) if current else None

    def list_versions(self) -> dict:
        seen: dict[str, dict] = {}
        candidates: list[str] = []
        for root in self.scan_roots():
            try:
                for name in os.listdir(root):
                    full = os.path.join(root, name)
                    if os.path.isdir(full) and parse_version(name) is not None:
                        candidates.append(full)
            except OSError:
                pass
        candidates.extend(self.registry.paths())
        current = self.current_version_dir()
        for path in candidates:
            path = os.path.abspath(path)
            if path in seen or not os.path.isdir(path):
                continue
            name = os.path.basename(path)
            env = environment_status(path, str(self.app.settings.get("python") or ""))
            seen[path] = {
                "path": path,
                "version": name if parse_version(name) else None,
                "active": current == path,
                "newest": False,
                "has_venv": venv_interpreter(os.path.join(path, "venv")) is not None,
                "environment_ok": env["ok"],
                "environment_reason": env["reason"],
                "size_bytes": directory_size(path),
            }
        versions = list(seen.values())
        named = [v for v in versions if v["version"]]
        if named:
            top = max(named, key=lambda v: v["version"])  # placeholder sort
            best = named[0]["version"]
            for v in named:
                if compare_versions(v["version"], best) > 0:
                    best = v["version"]
            for v in versions:
                if v["version"] == best:
                    v["newest"] = True
        return {
            "versions": versions,
            "current": self.current_version(),
            "update": self.update_info,
            "download": self.download.snapshot() if self.download else None,
            "source": self.active_source(),
            "sources": self.source_candidates(),
        }

    # ------------------------------------------------------------- downloads
    def start_download(self, version: Optional[str] = None) -> dict:
        if self.download is not None and self.download.state == "downloading":
            return {"ok": False, "message": "a download is already running"}
        version = version or self.update_info.get("newest")
        url = self.update_info.get("download_url")
        if not version:
            return {"ok": False, "message": "no version to download; check for updates first"}
        if not url:
            return {"ok": False, "message": "update info carries no download url"}
        job = DownloadJob(version, url)
        self.download = job
        self._download_thread = threading.Thread(
            target=self._download_worker, args=(job,), daemon=True)
        self._download_thread.start()
        return {"ok": True, "message": "download started", "job": job.snapshot()}

    def cancel_download(self) -> dict:
        if self.download is None or self.download.state != "downloading":
            return {"ok": False, "message": "nothing to cancel"}
        self.download.cancel_requested = True
        return {"ok": True, "message": "cancellation requested"}

    def _download_worker(self, job: DownloadJob) -> None:
        try:
            root = str(self.app.settings.get("engine_root") or "").strip()
            if not root:
                root = os.path.join(self.app.data_dir, "engines")
            os.makedirs(root, exist_ok=True)
            staging = os.path.join(root, ".downloads")
            os.makedirs(staging, exist_ok=True)
            zip_path = os.path.join(staging, "%s.zip" % job.version)
            request = urllib.request.Request(
                job.url, headers={"User-Agent": "cosmo-launcher"})
            with urllib.request.urlopen(request, timeout=30) as resp:
                length = resp.headers.get("Content-Length")
                job.total = int(length) if length else 0
                with open(zip_path, "wb") as fh:
                    while True:
                        if job.cancel_requested:
                            job.state = "cancelled"
                            job.message = "cancelled by user"
                            fh.close()
                            return
                        chunk = resp.read(DOWNLOAD_CHUNK)
                        if not chunk:
                            break
                        fh.write(chunk)
                        job.received += len(chunk)
            if job.cancel_requested:
                job.state = "cancelled"
                return
            target = os.path.join(root, job.version)
            os.makedirs(target, exist_ok=True)
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(target)
            os.remove(zip_path)
            self.registry.add(target)
            job.state = "done"
            job.message = "installed %s" % job.version
        except Exception as exc:
            job.state = "error"
            job.message = str(exc)

    # ------------------------------------------------------ activate/remove
    def activate(self, path: str) -> dict:
        path = os.path.abspath(path or "")
        phase = self.app.engine.status()["phase"]
        if phase in ("starting", "loaded"):
            return {"ok": False, "conflict": True,
                    "message": "stop the engine before switching versions"}
        if not os.path.isdir(path) or parse_version(os.path.basename(path)) is None:
            return {"ok": False, "message": "not a version directory: %s" % path}
        self.app.settings.set("engine_dir", path, privileged=True)
        env = environment_status(path, str(self.app.settings.get("python") or ""))
        repair_started = False
        if not env["ok"]:
            repair_started = self.start_repair(path)
        return {"ok": True, "message": "engine_dir set to %s" % path,
                "environment_ok": env["ok"], "repair_started": repair_started}

    def remove(self, path: str, delete_files: bool = False) -> dict:
        path = os.path.abspath(path or "")
        # snapshot the active version before anything is deleted
        current = self.current_version_dir()
        current_match = (current is not None
                         and os.path.normpath(current) == path)
        existed = os.path.isdir(path)
        removed_record = self.registry.remove(path)
        files_deleted = False
        if delete_files and existed:
            shutil.rmtree(path, ignore_errors=True)
            files_deleted = True
        cleared_active = False
        if current_match:
            self.app.settings.set("engine_dir", "", privileged=True)
            cleared_active = True
        if not (existed or removed_record or files_deleted):
            return {"ok": False, "message": "unknown version: %s" % path}
        return {"ok": True, "record_removed": removed_record,
                "files_deleted": files_deleted, "active_cleared": cleared_active}

    def import_zip(self, zip_path: str) -> dict:
        zip_path = os.path.abspath(zip_path or "")
        if not os.path.isfile(zip_path):
            return {"ok": False, "message": "zip file not found: %s" % zip_path}
        stem = os.path.splitext(os.path.basename(zip_path))[0]
        if parse_version(stem) is None:
            return {"ok": False,
                    "message": "zip name must be a version directory name: %s" % stem}
        root = str(self.app.settings.get("engine_root") or "").strip()
        if not root:
            root = os.path.join(self.app.data_dir, "engines")
        os.makedirs(root, exist_ok=True)
        target = os.path.join(root, stem)
        if os.path.exists(target):
            return {"ok": False, "message": "version already present: %s" % stem}
        try:
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(target)
        except zipfile.BadZipFile:
            return {"ok": False, "message": "not a valid zip archive"}
        self.registry.add(target)
        return {"ok": True, "message": "imported %s" % stem, "path": target}

    def reveal(self, path: str) -> dict:
        path = os.path.abspath(path or "")
        if not os.path.isdir(path):
            return {"ok": False, "message": "not a directory: %s" % path}
        self._reveal(path)
        return {"ok": True, "message": "revealed %s" % path}

    # -------------------------------------------------------------- repair
    def environment_ok(self, path: str) -> bool:
        return environment_status(
            path, str(self.app.settings.get("python") or ""))["ok"]

    def start_repair(self, path: str) -> bool:
        """Launch (once) the repair job for a version directory."""
        path = os.path.abspath(path)
        existing = self._repair_threads.get(path)
        if existing is not None and existing.is_alive():
            return False
        thread = threading.Thread(target=self._repair_worker,
                                  args=(path,), daemon=True)
        self._repair_threads[path] = thread
        thread.start()
        return True

    def repair_status(self, path: str) -> dict:
        path = os.path.abspath(path or "")
        thread = self._repair_threads.get(path)
        running = thread is not None and thread.is_alive()
        env = environment_status(path, str(self.app.settings.get("python") or ""))
        return {"path": path, "running": running, "environment_ok": env["ok"],
                "reason": env["reason"]}

    def _repair_worker(self, path: str) -> None:
        """Create a version-local venv and point python at it.

        The real runner shells out to the standard venv module; tests
        substitute their own via _run_venv.
        """
        venv_dir = os.path.join(path, "venv")
        try:
            self._run_venv(venv_dir)
        except Exception as exc:
            self._repair_errors[path] = str(exc)
            return
        interpreter = venv_interpreter(venv_dir)
        if interpreter is not None:
            self.app.settings.set("python", interpreter, privileged=True)

    _repair_errors: dict = {}

    def _run_venv(self, venv_dir: str) -> None:
        subprocess.run([sys.executable, "-m", "venv", venv_dir],
                       check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=300)


class FixManager:
    """The one-click repair task behind /api/fix/run and /api/fix/status.

    Checks the pieces the engine page depends on (interpreter, engine
    directory, model folders) and repairs the Python environment when the
    configured interpreter is missing. Runs in a background thread; the
    status snapshot is kept in memory and mirrored to data/fix_status.json.
    """

    def __init__(self, app):
        self.app = app
        self.status: dict = {"state": "idle", "steps": [], "finished_at": None}
        self._thread: Optional[threading.Thread] = None
        self._path = os.path.join(app.data_dir, "fix_status.json")
        self._restore()

    def _restore(self) -> None:
        if os.path.exists(self._path):
            try:
                with open(self._path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict):
                    self.status = raw
            except (OSError, ValueError):
                pass

    def snapshot(self) -> dict:
        return dict(self.status)

    def run(self) -> dict:
        if self._thread is not None and self._thread.is_alive():
            return {"ok": False, "message": "a repair task is already running"}
        self.status = {"state": "running", "steps": [], "finished_at": None}
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()
        return {"ok": True, "message": "repair task started"}

    def _step(self, name: str, ok: bool, detail: str) -> None:
        self.status["steps"].append({"name": name, "ok": ok, "detail": detail})

    def _worker(self) -> None:
        store = self.app.settings
        try:
            interpreter = str(store.get("python") or "")
            python_ok = bool(interpreter) and os.path.isfile(interpreter)
            self._step("python_environment", python_ok,
                       "configured interpreter usable" if python_ok
                       else "configured interpreter missing")
            if not python_ok:
                repaired = self.app.engines.start_repair(
                    self.app.engines.current_version_dir() or store.get("engine_root", ""))
                self._step("python_repair", bool(repaired),
                          "repair job kicked off" if repaired
                          else "nothing to repair (no engine directory)")
            engine_dir = str(store.get("engine_dir") or "")
            resolved = resolve_engine_dir(engine_dir)
            self._step("engine_directory", resolved is not None,
                       "resolves to %s" % (resolved[0] if resolved else "nothing"))
            models_missing = [d for d in store.get("models_dirs")
                              if not os.path.isdir(d)]
            self._step("model_folders", not models_missing,
                       "all model folders exist" if not models_missing
                       else "missing: %s" % ", ".join(models_missing))
            self.status["state"] = "done"
        except Exception as exc:
            self._step("internal", False, str(exc))
            self.status["state"] = "error"
        finally:
            self.status["finished_at"] = time.time()
            try:
                with open(self._path, "w", encoding="utf-8") as fh:
                    json.dump(self.status, fh, ensure_ascii=False, indent=1)
            except OSError:
                pass
