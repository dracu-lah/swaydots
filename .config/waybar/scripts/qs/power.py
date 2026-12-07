"""Brightness, power profile, night light, do-not-disturb, keep-awake. Parsers take command output."""
import datetime as dt
import json
import os
import re
import signal
from dataclasses import dataclass

import proc

KBD = "dell::kbd_backlight"
SCRIPTS = proc.home(".config", "sway", "scripts")
NIGHT_SCRIPT = proc.home(".config", "waybar", "scripts", "toggle_night_light.sh")
PROFILES = (("powersave", "Saver", "leaf"), ("reset", "Auto", "gauge"), ("performance", "Performance", "rocket-launch"))
NIGHT_TEMPS = ((4500, "Warm"), (3500, "Warmer"))


@dataclass
class Backlight:
    device: str
    pct: int
    cur: int
    max: int


def parse_backlight(text):
    """brightnessctl -m: 'dev,class,cur,pct%,max' -> Backlight; None when empty or an error."""
    for line in (text or "").splitlines():
        f = line.strip().split(",")
        if len(f) >= 5 and f[3].endswith("%"):
            try:
                return Backlight(f[0], int(f[3].rstrip("%")), int(f[2]), int(f[4]))
            except ValueError:
                return None
    return None


def parse_profile(text):
    """auto-cpufreq --get-state -> 'powersave' | 'performance' | 'reset' (auto)."""
    t = (text or "").lower()
    m = re.search(r"override status:?\s*(\w+)", t)
    word = m.group(1) if m else t.strip().split()[-1] if t.strip() else ""
    return word if word in ("powersave", "performance") else "reset"


def parse_wlsunset(text):
    """pgrep -a wlsunset output -> the -t temperature, or None when it is not running."""
    for line in (text or "").splitlines():
        if "wlsunset" in line:
            m = re.search(r"\s-t\s*(\d+)", line)
            return int(m.group(1)) if m else 4000
    return None


def night_label(temp):
    """Name for a temperature: the closest preset."""
    if temp is None:
        return "Off"
    return min(NIGHT_TEMPS, key=lambda t: abs(t[0] - temp))[1]


def parse_dnd(text):
    t = (text or "").strip().lower()
    return True if t == "true" else False if t == "false" else None


def timer_options(now=None):
    """[(label, seconds or None)] for the DND timer; None = off."""
    now = now or dt.datetime.now()
    tomorrow = (now + dt.timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
    return [("Off", None), ("30 min", 1800), ("1 hour", 3600), ("Until tomorrow 08:00", int((tomorrow - now).total_seconds()))]


# ---- reads ----
def brightness():
    return parse_backlight(proc.out(["brightnessctl", "-m"]))


def kbd():
    return parse_backlight(proc.out(["brightnessctl", "-m", "-d", KBD]))


def profile():
    return parse_profile(proc.out(["auto-cpufreq", "--get-state"]))


def night_temp():
    return parse_wlsunset(proc.out(["pgrep", "-a", "wlsunset"]))


def dnd():
    return parse_dnd(proc.out(["swaync-client", "-D", "-sw"], timeout=1.5))


def awake():
    """True when keep-awake is on (swayidle stopped)."""
    o = proc.out([os.path.join(SCRIPTS, "keep-awake.sh"), "status"])
    return None if o is None else o.strip() == "on"


# ---- writes ----
def set_brightness(pct):
    proc.run(["brightnessctl", "-q", "set", f"{max(1, min(100, int(pct)))}%"])


def set_kbd(level):
    proc.run(["brightnessctl", "-q", "-d", KBD, "set", str(int(level))])


def set_profile(mode):
    proc.run(["sudo", "-n", "auto-cpufreq", f"--force={mode}"], timeout=10)


def refresh_bar():
    proc.run(["pkill", "-RTMIN+9", "waybar"])


def toggle_night():
    proc.run([NIGHT_SCRIPT, "toggle"])


def set_night(temp):
    proc.run(["pkill", "-x", "wlsunset"])
    if temp:
        proc.spawn(["wlsunset", "-t", str(temp), "-T", "6500", "-S", "00:00", "-s", "00:01", "-d", "1"])
    refresh_bar()


def toggle_awake():
    proc.run([os.path.join(SCRIPTS, "keep-awake.sh"), "toggle"])


def toggle_dnd():
    proc.run(["swaync-client", "-d", "-sw"], timeout=1.5)


# ---- DND timer: a detached "sleep N; swaync-client -df" job, one at a time ----
def _timer_file():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "qs-dnd-timer.json")


def timer_until():
    """datetime the running DND timer ends, or None."""
    try:
        with open(_timer_file()) as f:
            d = json.load(f)
        os.kill(int(d["pid"]), 0)
        return dt.datetime.fromtimestamp(d["until"])
    except (OSError, ValueError, KeyError):
        return None


def _kill_timer():
    try:
        with open(_timer_file()) as f:
            pid = int(json.load(f)["pid"])
        os.killpg(pid, signal.SIGTERM)
    except (OSError, ValueError, KeyError):
        pass
    try:
        os.remove(_timer_file())
    except OSError:
        pass


def set_timer(seconds):
    """None switches DND off; N starts DND for N seconds (replacing an older timer)."""
    import subprocess
    import time
    _kill_timer()
    if not seconds:
        proc.run(["swaync-client", "-df", "-sw"], timeout=1.5)
        return
    proc.run(["swaync-client", "-dn", "-sw"], timeout=1.5)
    try:
        p = subprocess.Popen(["sh", "-c", f"sleep {int(seconds)}; swaync-client -df -sw"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return
    with open(_timer_file(), "w") as f:
        json.dump({"pid": p.pid, "until": time.time() + int(seconds)}, f)
