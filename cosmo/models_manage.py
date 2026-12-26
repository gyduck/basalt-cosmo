"""Model package management: listing, picking the current model, import,
and direct downloads from the selected source.

A model package is an immediate subdirectory of one of the configured
models_dirs folders. "Pick" marks a package current by pointing both
auto_model and last_model at it, so the engine controller picks it up on
the next start.

A direct download fills a repository ID and a file name; the file is
fetched from the configured source (huggingface or modelscope, spec
section 3 model entry) and lands inside a package folder named after the
repository's last path segment, so the finished download shows up in the
package list. One download runs at a time; progress and cancellation
mirror the engine download contract.
"""

from __future__ import annotations

import os
import threading
import urllib.request
from typing import Callable, Optional

DOWNLOAD_CHUNK = 65536


def source_download_url(source: str, repo: str, filename: str) -> str:
    """Public file URL of one source for one repository file.

    huggingface serves repository files through resolve/main; modelscope
    through its model repository file API. Both URL shapes are the
    sources' public facts, not implementation choices.
    """
    if source == "modelscope":
        return ("https://modelscope.cn/api/v1/models/%s/repo"
                "?Revision=master&FilePath=%s" % (repo, filename))
    return "https://huggingface.co/%s/resolve/main/%s" % (repo, filename)


class ModelDownloadJob:
    """State of one direct model download; mutated by its worker thread."""

    def __init__(self, repo: str, filename: str, source: str,
                 target: str):
        self.repo = repo
        self.filename = filename
        self.source = source
        self.target = target
        self.state = "downloading"     # downloading|done|error|cancelled
        self.received = 0
        self.total = 0
        self.message = ""
        self.cancel_requested = False

    def snapshot(self) -> dict:
        return {"repo": self.repo, "filename": self.filename,
                "source": self.source, "target": self.target,
                "state": self.state, "received": self.received,
                "total": self.total, "message": self.message}


class ModelManager:
    def __init__(self, app, urlopen: Optional[Callable] = None):
        self.app = app
        self._urlopen = urlopen or urllib.request.urlopen
        self.download: Optional[ModelDownloadJob] = None
        self._download_thread: Optional[threading.Thread] = None

    def scan(self) -> list:
        found = []
        for root in self.app.settings.get("models_dirs"):
            if not os.path.isdir(root):
                continue
            try:
                names = sorted(os.listdir(root))
            except OSError:
                continue
            for name in names:
                full = os.path.join(root, name)
                if os.path.isdir(full):
                    found.append({"name": name, "path": os.path.abspath(full)})
        return found

    def list(self) -> dict:
        current = (str(self.app.settings.get("auto_model") or "")
                   or str(self.app.settings.get("last_model") or ""))
        packages = self.scan()
        for package in packages:
            package["current"] = (current != "" and
                                  os.path.normpath(package["path"]) ==
                                  os.path.normpath(current))
        return {"packages": packages, "current": current or None,
                "source": str(self.app.settings.get("model_source") or ""),
                "dirs": list(self.app.settings.get("models_dirs") or []),
                "download": self.download.snapshot()
                if self.download is not None else None}

    def pick(self, path: str) -> dict:
        path = os.path.abspath(path or "")
        if not os.path.isdir(path):
            return {"ok": False, "message": "not a model directory: %s" % path}
        known = {os.path.normpath(p["path"]) for p in self.scan()}
        if os.path.normpath(path) not in known:
            return {"ok": False,
                    "message": "path is not inside any configured models_dirs"}
        self.app.settings.update({"auto_model": path, "last_model": path})
        return {"ok": True, "message": "current model set to %s" % path,
                "path": path}

    def import_model(self, path: str) -> dict:
        """Register an existing folder by adding its parent to models_dirs.

        Weights stay where they are; the launcher only widens its search.
        """
        path = os.path.abspath(path or "")
        if not os.path.isdir(path):
            return {"ok": False, "message": "not a directory: %s" % path}
        parent = os.path.abspath(os.path.dirname(path))
        dirs = list(self.app.settings.get("models_dirs") or [])
        if parent not in dirs:
            dirs.append(parent)
            self.app.settings.set("models_dirs", dirs)
        return {"ok": True, "message": "models_dirs now includes %s" % parent,
                "parent": parent}

    # ------------------------------------------------------ direct download
    def download_root(self) -> str:
        """The folder new downloads land in.

        The first configured models_dirs entry wins; with none configured a
        data/models folder is created and registered, so the finished
        package shows up in the list either way.
        """
        dirs = list(self.app.settings.get("models_dirs") or [])
        if dirs:
            return os.path.abspath(dirs[0])
        default = os.path.join(self.app.data_dir, "models")
        os.makedirs(default, exist_ok=True)
        dirs.append(default)
        self.app.settings.set("models_dirs", dirs)
        return default

    def start_download(self, repo: str, filename: str) -> dict:
        repo = str(repo or "").strip().strip("/")
        filename = str(filename or "").strip().lstrip("/\\")
        if not repo or not filename:
            return {"ok": False,
                    "message": "repository ID and file name are both required"}
        if self.download is not None and self.download.state == "downloading":
            return {"ok": False, "message": "a model download is already running"}
        source = str(self.app.settings.get("model_source") or "huggingface")
        if source not in ("huggingface", "modelscope"):
            source = "huggingface"
        root = self.download_root()
        os.makedirs(root, exist_ok=True)
        package = repo.rstrip("/").split("/")[-1] or "model"
        target_dir = os.path.join(root, package)
        os.makedirs(target_dir, exist_ok=True)
        job = ModelDownloadJob(repo, filename, source,
                               os.path.join(target_dir, os.path.basename(filename)))
        self.download = job
        self._download_thread = threading.Thread(
            target=self._download_worker, args=(job,), daemon=True)
        self._download_thread.start()
        return {"ok": True, "message": "download started", "job": job.snapshot()}

    def download_status(self) -> dict:
        return self.download.snapshot() if self.download is not None \
            else {"state": "none"}

    def cancel_download(self) -> dict:
        if self.download is None or self.download.state != "downloading":
            return {"ok": False, "message": "nothing to cancel"}
        self.download.cancel_requested = True
        return {"ok": True, "message": "cancellation requested"}

    def _download_worker(self, job: ModelDownloadJob) -> None:
        try:
            url = source_download_url(job.source, job.repo, job.filename)
            headers = {"User-Agent": "cosmo-launcher"}
            token = str(self.app.settings.get("modelscope_token") or "").strip()
            if token and job.source == "modelscope":
                headers["Authorization"] = "Bearer " + token
            request = urllib.request.Request(url, headers=headers)
            with self._urlopen(request, timeout=30) as resp:
                length = resp.headers.get("Content-Length")
                job.total = int(length) if length else 0
                with open(job.target, "wb") as fh:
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
            job.state = "done"
            job.message = "downloaded %s" % job.filename
        except Exception as exc:
            job.state = "error"
            job.message = str(exc)
