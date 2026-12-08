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
    watts: Optional[float] = None  # power now, from POWER_NOW or current x voltage
    adapter: Optional[float] = None  # watts the plugged-in USB-C charger offers; None when unplugged or unknown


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
    volt = num("VOLTAGE_NOW")
    watts = None
    if num("POWER_NOW"):
        watts = num("POWER_NOW") / 1e6
    elif rate and volt and rate > 20000:
        watts = rate * volt / 1e12
    health = round(full / design * 100) if full and design else None
    cycles = int(num("CYCLE_COUNT") or 0) if "CYCLE_COUNT" in kv else None
    if not cycles:  # Dell firmware (and some others) always report 0: that means "unknown", not a new battery
        cycles = None
    return Battery(pct, state, hours, health, cycles, watts)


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


def summary(b):
    """The Battery row's value, readable without opening the card: '82%  ·  Plugged in', '40 min to full' or '3 h 24 min left'."""
    return f"{b.pct}%  \u00b7  {time_text(b)}"


def adapter_watts(base=BASE):
    """Watts offered by the online USB-C power source (max volts x max amps); None when none is online."""
    for d in sorted(glob.glob(os.path.join(base, "ucsi-source-psy-*"))):
        try:
            kv = {}
            with open(os.path.join(d, "uevent")) as f:
                for line in f:
                    if "=" in line:
                        k, v = line.strip().split("=", 1)
                        kv[k.removeprefix("POWER_SUPPLY_")] = v
            if kv.get("ONLINE") == "1":
                w = int(kv["VOLTAGE_MAX"]) * int(kv["CURRENT_MAX"]) / 1e12
                if w > 0:
                    return round(w)
        except (OSError, KeyError, ValueError):
            continue
    return None


def power_line(b):
    """What the battery is doing in watts: 'Using 7.4 W', 'Charging at 28.4 W', or the adapter note."""
    w = b.watts if b.watts and b.watts >= 0.5 else None
    if b.state == "charging":
        return f"Charging at {w:.1f} W" if w else "Charging"
    if b.state == "discharging":
        return f"Using {w:.1f} W" if w else "On battery"
    return "Running from the adapter"


def detail_lines(b):
    """The lines under the big % in the Battery card."""
    lines = [power_line(b)]
    if b.adapter:
        lines.append(f"Adapter {b.adapter} W USB-C")
    if b.health is not None:
        lines.append(f"Health {b.health}% of design capacity")
    if b.cycles is not None:
        lines.append(f"{b.cycles} charge cycles")
    lines.append(NOTE)
    return lines


def read(base=BASE):
    for d in sorted(glob.glob(os.path.join(base, "BAT*"))):
        try:
            with open(os.path.join(d, "uevent")) as f:
                b = parse_uevent(f.read())
        except OSError:
            continue
        if b:
            b.adapter = adapter_watts(base)
            return b
    return None
