"""Hardware sampling (spec section 7).

Sensors come from whatever the machine offers: GPU readings (load,
temperature, power, memory, PCIe link, utilisation) through nvidia-smi
when present, RAM through the Windows memory-status API, disk usage
through shutil, CPU utilisation through the Win32 system-times API,
NIC throughput through the Win32 interface table, and battery status
through the Win32 power-status API. Maintenance answer A6 keeps
the battery read optional: a machine without one reports
reason "no battery" instead of failing. Every reading carries its
source (firmware/driver/library) and every missing item reports a
reason instead of showing blank. Peak values are tracked in memory for
the lifetime of the process, and temperatures can be rendered in
Celsius or Fahrenheit.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import shutil
import subprocess
import time
from typing import Callable, Optional

NVIDIA_QUERY = ("name,temperature.gpu,power.draw,"
                "memory.used,memory.total,pcie.link.gen.current,"
                "utilization.gpu")


def celsius_to_fahrenheit(value: float) -> float:
    return value * 9.0 / 5.0 + 32.0


def parse_nvidia_smi(csv_text: str) -> list:
    """Parse nvidia-smi --format=csv,noheader,nounits rows.

    Expected column order: name, temperature, power draw, memory used,
    memory total, PCIe link generation, utilisation. Extra columns are
    ignored and a short row degrades the missing tail fields to None, so
    an unknown driver version never crashes the monitor page.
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
            "utilization_pct": whole(6),
        })
    return gpus


class HardwareSampler:
    """Produces /api/hw snapshots and remembers peaks."""

    def __init__(self, app, run_command: Optional[Callable] = None,
                 time_fn: Optional[Callable[[], float]] = None,
                 battery_reader: Optional[Callable[[], dict]] = None,
                 cpu_times_reader: Optional[Callable] = None,
                 net_reader: Optional[Callable] = None):
        self.app = app
        self._run = run_command or self._shell
        self._time = time_fn or time.monotonic
        self._read_battery = battery_reader or self._windows_battery
        self._read_cpu_times = cpu_times_reader or self._windows_cpu_times
        self._read_net_counters = net_reader or self._windows_net_counters
        # Delta bookkeeping: utilisation and throughput rates need two
        # samples; the first one only establishes the baseline.
        self._cpu_prev: Optional[tuple] = None
        self._net_prev: Optional[tuple] = None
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
        usage, usage_reason = self._cpu_usage()
        info["usage_pct"] = usage
        info["usage_reason"] = usage_reason
        return info


    # ------------------------------------------------ cpu utilisation
    def _windows_cpu_times(self) -> tuple:
        """One GetSystemTimes poll: (idle, kernel, user) in 100ns units.

        Kernel time counts idle time too, which is what makes the
        utilisation ratio below computable from two consecutive reads.
        """
        if os.name != "nt":
            raise OSError("system times api is windows-only")

        class FILETIME(ctypes.Structure):
            _fields_ = [("low", ctypes.c_ulong), ("high", ctypes.c_long)]

        def as_int(ft):
            return (ft.high << 32) | (ft.low & 0xFFFFFFFF)

        idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            raise OSError("GetSystemTimes failed")
        return as_int(idle), as_int(kernel), as_int(user)

    def _cpu_usage(self) -> tuple:
        """(usage_pct or None, reason or None) from two system-time reads."""
        try:
            times = self._read_cpu_times()
        except (AttributeError, OSError) as exc:
            return None, "cpu utilisation unavailable: %s" % exc
        previous = self._cpu_prev
        self._cpu_prev = (times[0], times[1], times[2], self._time())
        if previous is None:
            return None, "cpu utilisation needs a second sample"
        idle_delta = times[0] - previous[0]
        busy_delta = (times[1] + times[2]) - (previous[1] + previous[2])
        if busy_delta <= 0:
            return None, "cpu utilisation window too short"
        usage = 100.0 * (1.0 - float(idle_delta) / float(busy_delta))
        return round(min(max(usage, 0.0), 100.0), 1), None

    # --------------------------------------------------- nic throughput
    def _windows_net_counters(self) -> tuple:
        """One GetIfTable poll: summed (received, sent) byte counters."""
        if os.name != "nt":
            raise OSError("interface table api is windows-only")

        class IF_ROW(ctypes.Structure):
            _fields_ = [
                ("name", ctypes.c_wchar * 257),
                ("index", ctypes.c_ulong), ("type", ctypes.c_ulong),
                ("mtu", ctypes.c_ulong), ("speed", ctypes.c_ulong),
                ("phys_len", ctypes.c_ulong),
                ("phys_addr", ctypes.c_ubyte * 33),
                ("admin_status", ctypes.c_ulong),
                ("oper_status", ctypes.c_ulong),
                ("last_change", ctypes.c_ulong),
                ("in_octets", ctypes.c_ulong), ("in_ucast", ctypes.c_ulong),
                ("in_nucast", ctypes.c_ulong), ("in_discards", ctypes.c_ulong),
                ("in_errors", ctypes.c_ulong), ("in_unknown", ctypes.c_ulong),
                ("out_octets", ctypes.c_ulong), ("out_ucast", ctypes.c_ulong),
                ("out_nucast", ctypes.c_ulong),
                ("out_discards", ctypes.c_ulong), ("out_errors", ctypes.c_ulong),
                ("out_qlen", ctypes.c_ulong),
                ("descr_offset", ctypes.c_ulong), ("descr_index", ctypes.c_ulong),
                ("name_offset", ctypes.c_ulong), ("name_index", ctypes.c_ulong),
            ]

        size = ctypes.wintypes.DWORD(512 * 1024)
        buf = ctypes.create_string_buffer(size.value)
        code = ctypes.windll.iphlpapi.GetIfTable(buf, ctypes.byref(size), True)
        if code == 2:                       # ERROR_INSUFFICIENT_BUFFER
            buf = ctypes.create_string_buffer(size.value)
            code = ctypes.windll.iphlpapi.GetIfTable(buf, ctypes.byref(size), True)
        if code != 0:
            raise OSError("GetIfTable failed with code %d" % code)
        count = ctypes.cast(buf,
                            ctypes.POINTER(ctypes.c_ulong)).contents.value
        rows = ctypes.cast(buf, ctypes.POINTER(IF_ROW))
        recv = sum(rows[i].in_octets for i in range(count))
        sent = sum(rows[i].out_octets for i in range(count))
        return recv, sent

    def _network(self) -> dict:
        """NIC throughput: cumulative counters plus a delta-based rate.

        Rates need two samples; until then the rate fields stay None and
        the page shows the reason instead of a fabricated zero.
        """
        try:
            counters = self._read_net_counters()
        except (AttributeError, OSError) as exc:
            return {"available": False,
                    "reason": "network counters unavailable: %s" % exc,
                    "source": None, "down_mbps": None, "up_mbps": None,
                    "total_in_bytes": None, "total_out_bytes": None,
                    "rate_reason": None}
        previous = self._net_prev
        now = self._time()
        self._net_prev = (counters[0], counters[1], now)
        down = up = None
        if previous is not None and now - previous[2] > 0.05:
            span = now - previous[2]
            down = round(max(counters[0] - previous[0], 0)
                         / span / 1048576.0, 2)
            up = round(max(counters[1] - previous[1], 0)
                       / span / 1048576.0, 2)
        return {"available": True, "reason": None, "source": "iphlpapi",
                "down_mbps": down, "up_mbps": up,
                "total_in_bytes": counters[0], "total_out_bytes": counters[1],
                "rate_reason": None if down is not None
                else "network rate needs a second sample"}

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
        network = self._network()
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
                              ("net", network), ("battery", battery)):
            if not reading.get("available"):
                unavailable.append({"item": name,
                                    "reason": reading.get("reason", "unknown")})
        snapshot = {"units": units if units == "f" else "c", "gpu": gpu,
                    "memory": memory, "disk": disk, "cpu": cpu,
                    "net": network, "battery": battery,
                    "peaks": dict(self.peaks), "unavailable": unavailable}
        snapshot["energy_mwh"] = self.integrate_energy(snapshot)
        return snapshot
