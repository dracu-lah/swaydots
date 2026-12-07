"""Battery detail from /sys/class/power_supply/BAT*. The parser takes the uevent text."""
import glob
import os
from dataclasses import dataclass
from typing import Optional

BASE = "/sys/class/power_supply"
NOTE = "Charging is limited to 80% in the BIOS"


@dataclass
class Battery:
    pct: int
    state: str  # discharging | charging | full
    hours: Optional[float]  # to empty or to full; None when unknown
    health: Optional[int]  # percent of design capacity
    cycles: Optional[int]


def parse_uevent(text):
    kv = {}
    for line in (text or "").splitlines():
        if "=" in line:
            k, v = line.strip().split("=", 1)
            kv[k.removeprefix("POWER_SUPPLY_")] = v
    if "CAPACITY" not in kv:
        return None

    def num(*keys):
        for k in keys:
            try:
                return float(kv[k])
            except (KeyError, ValueError):
                pass
        return None

    pct = int(num("CAPACITY") or 0)
    st = kv.get("STATUS", "").lower()
    state = "charging" if st == "charging" else "discharging" if st == "discharging" else "full"
    now, full, design = num("CHARGE_NOW", "ENERGY_NOW"), num("CHARGE_FULL", "ENERGY_FULL"), num("CHARGE_FULL_DESIGN", "ENERGY_FULL_DESIGN")
    rate = num("CURRENT_NOW", "POWER_NOW")
    hours = None
    if rate and rate > 20000 and now is not None:  # below ~20 mA it is just noise
        if state == "discharging":
            hours = now / rate
        elif state == "charging" and full:
            hours = max(0.0, full - now) / rate
    health = round(full / design * 100) if full and design else None
    cycles = int(num("CYCLE_COUNT") or 0) if "CYCLE_COUNT" in kv else None
    if not cycles:  # Dell firmware (and some others) always report 0: that means "unknown", not a new battery
        cycles = None
    return Battery(pct, state, hours, health, cycles)


def fmt_hours(h):
    if h is None:
        return ""
    mins = int(round(h * 60))
    return f"{mins // 60} h {mins % 60:02d} min" if mins >= 60 else f"{mins} min"


def time_text(b):
    if b.state == "full":
        return "Plugged in"
    t = fmt_hours(b.hours)
    if not t:
        return "Calculating..."
    return f"{t} left" if b.state == "discharging" else f"{t} to full"


def read(base=BASE):
    for d in sorted(glob.glob(os.path.join(base, "BAT*"))):
        try:
            with open(os.path.join(d, "uevent")) as f:
                b = parse_uevent(f.read())
        except OSError:
            continue
        if b:
            return b
    return None
