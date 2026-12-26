"""Model package management: listing, picking the current model, import.

A model package is an immediate subdirectory of one of the configured
models_dirs folders. "Pick" marks a package current by pointing both
auto_model and last_model at it, so the engine controller picks it up on
the next start.
"""

from __future__ import annotations

import os


class ModelManager:
    def __init__(self, app):
        self.app = app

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
                "dirs": list(self.app.settings.get("models_dirs") or [])}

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
