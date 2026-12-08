"""Volume, devices and per-app streams through wpctl and pactl. Parsers take command output."""
import json
import re
from dataclasses import dataclass

import proc

SINK = "@DEFAULT_AUDIO_SINK@"
SOURCE = "@DEFAULT_AUDIO_SOURCE@"


@dataclass
class Level:
    pct: int
    muted: bool


@dataclass
class Device:
    name: str
    desc: str
    pct: int
    muted: bool
    default: bool = False


@dataclass
class Stream:
    index: int
    app: str
    title: str
    pct: int
    muted: bool


def parse_wpctl(text):
    """'Volume: 0.85 [MUTED]' -> Level(85, True); None when the output is not a volume line."""
    m = re.search(r"Volume:\s*([0-9.]+)(\s*\[MUTED\])?", text or "")
    if not m:
        return None
    return Level(round(float(m.group(1)) * 100), bool(m.group(2)))


def _avg_pct(volume):
    vals = [c.get("value", 0) for c in (volume or {}).values() if isinstance(c, dict)]
    return round(sum(vals) / len(vals) / 65536 * 100) if vals else 0


def _load(text):
    try:
        data = json.loads(text or "[]")
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def parse_devices(text, default_name="", sources=False):
    """pactl -f json list sinks|sources -> [Device]. Monitor sources are not microphones: dropped."""
    default_name = (default_name or "").strip()
    devs = []
    for d in _load(text):
        name = d.get("name", "")
        if sources and (name.endswith(".monitor") or d.get("monitor_of_sink") not in (None, "n/a")):
            continue
        devs.append(Device(name, d.get("description") or name, _avg_pct(d.get("volume")),
                           bool(d.get("mute")), name == default_name))
    return devs


def parse_streams(text):
    """pactl -f json list sink-inputs -> [Stream], one per playing app."""
    streams = []
    for d in _load(text):
        p = d.get("properties") or {}
        app = p.get("application.name") or p.get("application.process.binary") or "Unknown app"
        streams.append(Stream(int(d.get("index", 0)), app, p.get("media.name") or "",
                              _avg_pct(d.get("volume")), bool(d.get("mute"))))
    return streams


# ---- reads ----
def sink():
    return parse_wpctl(proc.out(["wpctl", "get-volume", SINK]))


def source():
    return parse_wpctl(proc.out(["wpctl", "get-volume", SOURCE]))


def sinks():
    return parse_devices(proc.out(["pactl", "-f", "json", "list", "sinks"]),
                         proc.out(["pactl", "get-default-sink"]))


def sources():
    return parse_devices(proc.out(["pactl", "-f", "json", "list", "sources"]),
                         proc.out(["pactl", "get-default-source"]), sources=True)


def streams():
    return parse_streams(proc.out(["pactl", "-f", "json", "list", "sink-inputs"]))


# ---- writes ----
def set_volume(target, pct):
    proc.run(["wpctl", "set-volume", "-l", "1.0", target, f"{max(0, min(100, int(pct)))}%"])


def toggle_mute(target):
    proc.run(["wpctl", "set-mute", target, "toggle"])


def set_default(kind, name):
    proc.run(["pactl", f"set-default-{kind}", name])


def set_stream_volume(index, pct):
    proc.run(["pactl", "set-sink-input-volume", str(index), f"{max(0, min(100, int(pct)))}%"])


# ---- Bluetooth sound profile (PipeWire / PulseAudio card profiles) ----
def bt_profiles(cards, mac):
    """From `pactl -f json list cards` (parsed) and a MAC: (card name, active label, {label: profile}) or None.
    Labels: 'High quality' (A2DP, music) and 'Headset' (HFP / HSP, calls with a microphone)."""
    key = f"bluez_card.{mac.upper().replace(':', '_')}"
    for c in cards or []:
        if c.get("name") != key:
            continue
        profs = {n: p for n, p in (c.get("profiles") or {}).items() if p.get("available") not in (False, "no")}

        def best(prefix):
            names = [n for n in profs if n.startswith(prefix)]
            return max(names, key=lambda n: profs[n].get("priority", 0)) if names else None
        opts = {lbl: p for lbl, p in (("High quality", best("a2dp-sink")), ("Headset", best("headset-head-unit"))) if p}
        active = c.get("active_profile") or ""
        label = "High quality" if active.startswith("a2dp") else "Headset" if active.startswith("headset") else ""
        return c["name"], label, opts
    return None


def bt_card(mac):
    out = proc.out(["pactl", "-f", "json", "list", "cards"], timeout=4)
    try:
        return bt_profiles(json.loads(out or "[]"), mac)
    except ValueError:
        return None


def set_card_profile(card, profile):
    """Returns an error line or ''."""
    rc, _o, _e = proc.run(["pactl", "set-card-profile", card, profile], timeout=6)
    return "" if rc == 0 else "Could not switch the sound profile"
