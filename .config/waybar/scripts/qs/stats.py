"""CPU, temperature, memory and disk for the System card. Read straight from /proc and /sys (no tools)."""
import glob
import json
import os
import shutil
import time
from dataclasses import dataclass
from typing import Optional

LIMITS = {"cpu": 80, "temp": 85, "mem": 90, "disk": 90}  # percent (temp in °C): above this the value turns yellow
TEMP_CRIT = 92

_prev = None  # (busy, total) from the last call


@dataclass
class Stats:
    cpu: int = 0
    temp: Optional[int] = None
    mem_used: float = 0.0   # GB
    mem_total: float = 0.0
    disk_used: float = 0.0
    disk_total: float = 0.0
    load: str = ""
    uptime: str = ""


def parse_cpu(line):
    """(busy, total) jiffies from the first line of /proc/stat."""
    f = [int(x) for x in line.split()[1:9]]
    user, nice, system, idle, iowait, irq, softirq, steal = f
    busy = user + nice + system + irq + softirq + steal
    return busy, busy + idle + iowait


def cpu_pct(a, b):
    total = b[1] - a[1]
    return round(100 * (b[0] - a[0]) / total) if total > 0 else 0


def parse_mem(text):
    """(used GB, total GB) from /proc/meminfo; used = total - available."""
    kb = {}
    for ln in text.splitlines():
        k, _, v = ln.partition(":")
        kb[k] = int(v.split()[0]) if v.split() else 0
    total = kb.get("MemTotal", 0)
    return (total - kb.get("MemAvailable", 0)) / 1048576, total / 1048576


def _read(path):
    with open(path) as f:
        return f.read()


def temp_c():
    paths = glob.glob("/sys/devices/platform/coretemp.0/hwmon/hwmon*/temp1_input") + \
        glob.glob("/sys/class/thermal/thermal_zone*/temp")
    for p in paths:
        try:
            return int(_read(p)) // 1000
        except (OSError, ValueError):
            continue
    return None


def _uptime():
    try:
        s = int(float(_read("/proc/uptime").split()[0]))
    except (OSError, ValueError):
        return ""
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{m}m"


_PREV_FILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "qs-cpu.json")


def _load_prev():
    """The CPU counters from the last panel run, so a new run needs no sampling delay."""
    try:
        with open(_PREV_FILE) as f:
            b, t = json.load(f)
        return int(b), int(t)
    except (OSError, ValueError, TypeError):
        return None


def _save_prev(cur):
    try:
        with open(_PREV_FILE, "w") as f:
            json.dump(list(cur), f)
    except OSError:
        pass


def read():
    global _prev
    cur = parse_cpu(_read("/proc/stat").splitlines()[0])
    a = _prev or _load_prev()
    if a is None:  # very first reading ever: sample briefly
        time.sleep(0.1)
        a, cur = cur, parse_cpu(_read("/proc/stat").splitlines()[0])
    _prev = cur
    _save_prev(cur)
    used, total = parse_mem(_read("/proc/meminfo"))
    du = shutil.disk_usage("/")
    try:
        load = " ".join(f"{x:.2f}" for x in os.getloadavg())
    except OSError:
        load = ""
    return Stats(cpu=cpu_pct(a, cur), temp=temp_c(), mem_used=used, mem_total=total,
                 disk_used=du.used / 1e9, disk_total=du.total / 1e9, load=load, uptime=_uptime())


def level(kind, stats):
    """'' | 'warn' | 'crit' for the colour of one value."""
    if kind == "temp":
        v = stats.temp
        return "" if v is None else "crit" if v >= TEMP_CRIT else "warn" if v >= LIMITS["temp"] else ""
    pct = {"cpu": stats.cpu,
           "mem": 100 * stats.mem_used / stats.mem_total if stats.mem_total else 0,
           "disk": 100 * stats.disk_used / stats.disk_total if stats.disk_total else 0}[kind]
    return "warn" if pct >= LIMITS[kind] else ""
