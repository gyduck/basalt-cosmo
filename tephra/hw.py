"""Hardware sampling (spec section 7).

Sensors come from whatever the machine offers: GPU readings through
nvidia-smi when present, RAM through the Windows memory-status API,
disk usage through shutil, CPU basics through the stdlib. Every reading
carries its source (firmware/driver/library) and every missing item
reports a reason instead of showing blank. Peak values are tracked in
memory for the lifetime of the process, and temperatures can be rendered
in Celsius or Fahrenheit.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
from typing import Callable, Optional

NVIDIA_QUERY = ("name,temperature.gpu,power.draw,"
                "memory.used,memory.total,pcie.link.gen.current")


def celsius_to_fahrenheit(value: float) -> float:
    return value * 9.0 / 5.0 + 32.0


def parse_nvidia_smi(csv_text: str) -> list:
    """Parse nvidia-smi --format=csv,noheader,nounits rows.

    Expected column order: name, temperature, power draw, memory used,
    memory total, PCIe link generation. Extra columns are ignored and a
    short row degrades the missing tail fields to None, so an unknown
    driver version never crashes the monitor page.
    """
    gpus = []
    for line in csv_text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2:
            continue

        def number(index):
            if index >= len(parts):
                return None
            try:
                return float(parts[index])
            except ValueError:
                return None

        def whole(index):
            value = number(index)
            return int(value) if value is not None else None

        gpus.append({
            "name": parts[0],
            "source": "nvidia-smi",
            "temperature_c": number(1),
            "power_draw_w": number(2),
            "memory_used_mib": whole(3),
            "memory_total_mib": whole(4),
            "pcie_link_gen": whole(5),
        })
    return gpus


class HardwareSampler:
    """Produces /api/hw snapshots and remembers peaks."""

    def __init__(self, app, run_command: Optional[Callable] = None):
        self.app = app
        self._run = run_command or self._shell
        self.peaks: dict = {"gpu_temperature_c": None,
                            "gpu_power_w": None, "memory_used_mib": None,
                            "disk_used_pct": None}

    @staticmethod
    def _shell(command: list) -> str:
        completed = subprocess.run(command, capture_output=True, text=True,
                                   timeout=10)
        if completed.returncode != 0:
            raise OSError(completed.stderr.strip() or "command failed")
        return completed.stdout

    # ------------------------------------------------------------ pieces
    def _gpu(self) -> dict:
        try:
            output = self._run(["nvidia-smi", "--query-gpu=" + NVIDIA_QUERY,
                               "--format=csv,noheader,nounits"])
        except (OSError, subprocess.SubprocessError) as exc:
            return {"available": False, "reason": "nvidia-smi unavailable: %s" % exc,
                    "gpus": []}
        gpus = parse_nvidia_smi(output)
        for gpu in gpus:
            temperature = gpu.get("temperature_c")
            power = gpu.get("power_draw_w")
            if temperature is not None and (self.peaks["gpu_temperature_c"] is None
                                            or temperature > self.peaks["gpu_temperature_c"]):
                self.peaks["gpu_temperature_c"] = temperature
            if power is not None and (self.peaks["gpu_power_w"] is None
                                      or power > self.peaks["gpu_power_w"]):
                self.peaks["gpu_power_w"] = power
        return {"available": bool(gpus),
                "reason": None if gpus else "no gpu reported", "gpus": gpus}

    def _memory(self) -> dict:
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            total_mib = status.ullTotalPhys // (1024 * 1024)
            avail_mib = status.ullAvailPhys // (1024 * 1024)
            used_mib = total_mib - avail_mib
        except (AttributeError, OSError) as exc:
            return {"available": False,
                    "reason": "memory api unavailable: %s" % exc}
        if self.peaks["memory_used_mib"] is None or used_mib > self.peaks["memory_used_mib"]:
            self.peaks["memory_used_mib"] = used_mib
        return {"available": True, "reason": None, "source": "windows-api",
                "total_mib": total_mib, "used_mib": used_mib,
                "used_pct": round(100.0 * used_mib / total_mib, 1) if total_mib else 0.0}

    def _disk(self) -> dict:
        target = self.app.data_dir
        usage = shutil.disk_usage(target)
        used_pct = round(100.0 * usage.used / usage.total, 1) if usage.total else 0.0
        if self.peaks["disk_used_pct"] is None or used_pct > self.peaks["disk_used_pct"]:
            self.peaks["disk_used_pct"] = used_pct
        return {"available": True, "reason": None, "source": "shutil",
                "total_bytes": usage.total, "used_bytes": usage.used,
                "used_pct": used_pct}

    def _cpu(self) -> dict:
        info = {"available": True, "reason": None, "source": "stdlib",
                "count": os.cpu_count() or 0}
        if hasattr(os, "getloadavg"):
            try:
                info["load"] = list(os.getloadavg())
            except OSError:
                info["load"] = None
        else:
            info["load"] = None
            info["reason"] = "load average unavailable on this platform"
        return info

    # ------------------------------------------------------------- sample
    def sample(self, units: str = "c") -> dict:
        """One snapshot. units="f" renders temperatures in Fahrenheit."""
        gpu = self._gpu()
        memory = self._memory()
        disk = self._disk()
        cpu = self._cpu()
        if units == "f":
            for entry in gpu["gpus"]:
                temperature = entry.get("temperature_c")
                if temperature is not None:
                    entry["temperature_c"] = round(celsius_to_fahrenheit(temperature), 1)
                    entry["unit"] = "f"
        unavailable = []
        for name, reading in (("gpu", gpu), ("memory", memory),
                              ("disk", disk), ("cpu", cpu)):
            if not reading.get("available"):
                unavailable.append({"item": name,
                                    "reason": reading.get("reason", "unknown")})
        return {"units": units if units == "f" else "c", "gpu": gpu,
                "memory": memory, "disk": disk, "cpu": cpu,
                "peaks": dict(self.peaks), "unavailable": unavailable}
