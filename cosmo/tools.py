"""External tool configuration (spec sections 3 and 9).

The model page offers a one-click configuration of outside tools. A tool
entry records an id, a path and optional preset/harness labels. Eligibility
is decided by the path actually existing; entries pointing at missing paths
are listed with a reason instead of being dropped. Storage is a JSON file in
the data directory, separate from settings (recorded as an open question).
"""

from __future__ import annotations

import json
import os


class ExternalToolsStore:
    def __init__(self, data_dir: str):
        self.path = os.path.join(os.path.abspath(data_dir), "external_tools.json")
        self.entries: list[dict] = []
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict) and isinstance(raw.get("entries"), list):
                    self.entries = [e for e in raw["entries"]
                                    if isinstance(e, dict) and e.get("id")]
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

    @staticmethod
    def check_eligibility(path: str) -> dict:
        if not path or not isinstance(path, str):
            return {"eligible": False, "reason": "no path given"}
        if os.path.exists(path):
            return {"eligible": True, "reason": None}
        return {"eligible": False, "reason": "path does not exist"}

    def configure(self, tool_id: str, path: str,
                  preset: str = "", harness: str = "") -> dict:
        tool_id = str(tool_id or "").strip()
        if not tool_id:
            return {"ok": False, "message": "tool id is required"}
        eligibility = self.check_eligibility(path)
        record = {"id": tool_id, "path": os.path.abspath(path or ""),
                  "preset": preset, "harness": harness,
                  "eligible": eligibility["eligible"],
                  "reason": eligibility["reason"]}
        replaced = False
        for index, existing in enumerate(self.entries):
            if existing.get("id") == tool_id:
                self.entries[index] = record
                replaced = True
                break
        if not replaced:
            self.entries.append(record)
        self._save()
        return {"ok": True, "record": record, "replaced": replaced}

    def list(self) -> list:
        out = []
        for entry in self.entries:
            eligibility = self.check_eligibility(str(entry.get("path", "")))
            out.append(dict(entry, eligible=eligibility["eligible"],
                            reason=eligibility["reason"]))
        return out
