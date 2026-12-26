"""Hardware sampling (spec section 7).

Sensors come from whatever the machine offers: GPU readings through
nvidia-smi when present, RAM through the Windows memory-status API,
disk usage through shutil, CPU basics through the stdlib, and battery
status through the Win32 power-status API. Maintenance answer A6 keeps
the battery read optional: a machine without one reports
reason "no battery" instead of failing. Every reading carries its
source (firmware/driver/library) and every missing item reports a
reason instead of showing blank. Peak values are tracked in memory for
the lifetime of the process, and temperatures can be rendered in
Celsius or Fahrenheit.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import time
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

    def __init__(self, app, run_command: Optional[Callable] = None,
                 time_fn: Optional[Callable[[], float]] = None,
                 battery_reader: Optional[Callable[[], dict]] = None):
        self.app = app
        self._run = run_command or self._shell
        self._time = time_fn or time.monotonic
        self._read_battery = battery_reader or self._windows_battery
        self.peaks: dict = {"gpu_temperature_c": None,
                            "gpu_power_w": None, "memory_used_mib": None,
                            "disk_used_pct": None}
        self.energy_mwh = 0.0
        self._last_energy_time: Optional[float] = None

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


    # ------------------------------------------------------------ battery
    def _windows_battery(self) -> dict:
        """One Win32 battery-status poll; desktops report "no battery".

        Maintenance answer A6 keeps this optional and quiet: a machine
        without a battery yields reason "no battery" rather than an error,
        and the energy integral stays GPU-based regardless.
        """
        if os.name != "nt":
            return {"available": False, "reason": "no battery",
                    "source": None}
        try:
            class POWER_STATUS(ctypes.Structure):
                _fields_ = [
                    ("ac_line", ctypes.c_ubyte),
                    ("battery_flag", ctypes.c_ubyte),
                    ("life_percent", ctypes.c_ubyte),
                    ("reserved", ctypes.c_ulong),
                    ("life_minutes", ctypes.c_ubyte),
                    ("full_life_minutes", ctypes.c_ubyte),
                ]

            status = POWER_STATUS()
            if not ctypes.windll.kernel32.GetSystemPowerStatus(
                    ctypes.byref(status)):
                return {"available": False,
                        "reason": "power status api failed",
                        "source": "windows-api"}
        except (AttributeError, OSError) as exc:
            return {"available": False,
                    "reason": "battery api unavailable: %s" % exc,
                    "source": "windows-api"}
        reading = {"available": True, "reason": None,
                   "source": "windows-api",
                   "ac_line_status": status.ac_line,
                   "charging": bool(status.battery_flag & 8),
                   "percent": (None if status.life_percent == 255
                               else status.life_percent)}
        if status.battery_flag & 128:      # 0x80: no system battery
            reading["available"] = False
            reading["reason"] = "no battery"
        return reading
    # ------------------------------------------------------------- energy
    def integrate_energy(self, snap: dict, now: Optional[float] = None) -> float:
        """Accumulate total GPU power draw into an energy budget (mWh).

        The integral runs over wall-clock gaps between samples; the first
        sample only establishes the baseline.
        """
        now = now if now is not None else self._time()
        gpus = []
        if isinstance(snap, dict):
            gpus = (snap.get("gpu") or {}).get("gpus") or []
        total_w = 0.0
        found = False
        for gpu in gpus:
            power = gpu.get("power_draw_w") if isinstance(gpu, dict) else None
            if isinstance(power, (int, float)):
                total_w += float(power)
                found = True
        previous = self._last_energy_time
        self._last_energy_time = now
        if not found or previous is None:
            return self.energy_mwh
        delta = max(0.0, float(now) - float(previous))
        self.energy_mwh += total_w * delta / 3.6   # W*s -> mWh
        return self.energy_mwh

    # ------------------------------------------------------------- sample
    def sample(self, units: str = "c") -> dict:
        """One snapshot. units="f" renders temperatures in Fahrenheit."""
        gpu = self._gpu()
        memory = self._memory()
        disk = self._disk()
        cpu = self._cpu()
        battery = self._read_battery()
        if units == "f":
            for entry in gpu["gpus"]:
                temperature = entry.get("temperature_c")
                if temperature is not None:
                    entry["temperature_c"] = round(celsius_to_fahrenheit(temperature), 1)
                    entry["unit"] = "f"
        unavailable = []
        for name, reading in (("gpu", gpu), ("memory", memory),
                              ("disk", disk), ("cpu", cpu),
                              ("battery", battery)):
            if not reading.get("available"):
                unavailable.append({"item": name,
                                    "reason": reading.get("reason", "unknown")})
        snapshot = {"units": units if units == "f" else "c", "gpu": gpu,
                    "memory": memory, "disk": disk, "cpu": cpu,
                    "battery": battery,
                    "peaks": dict(self.peaks), "unavailable": unavailable}
        snapshot["energy_mwh"] = self.integrate_energy(snapshot)
        return snapshot
