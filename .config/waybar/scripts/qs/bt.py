"""Bluetooth through rfkill and bluetoothctl. Parsers take command output as a string."""
import json
import re
from dataclasses import dataclass

import proc


@dataclass
class Device:
    mac: str
    name: str
    connected: bool = False
    paired: bool = True


def parse_devices(text):
    """'Device AA:BB:.. Name' lines -> [Device] (connection state not known yet)."""
    devs = []
    for line in (text or "").splitlines():
        m = re.match(r"Device\s+((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})\s+(.*)", line.strip())
        if m:
            devs.append(Device(m.group(1), m.group(2).strip()))
    return devs


def parse_info(text):
    """bluetoothctl info output -> {'connected': bool, 'paired': bool}."""
    def flag(key):
        m = re.search(rf"^\s*{key}:\s*(yes|no)", text or "", re.M)
        return bool(m and m.group(1) == "yes")
    return {"connected": flag("Connected"), "paired": flag("Paired")}


def parse_show(text):
    """bluetoothctl show -> True/False for Powered; None when there is no controller."""
    m = re.search(r"^\s*Powered:\s*(yes|no)", text or "", re.M)
    return None if not m else m.group(1) == "yes"


def parse_rfkill(text):
    """rfkill -J -> None when the machine has no bluetooth radio, else True if it is blocked."""
    try:
        devs = json.loads(text or "{}").get("rfkilldevices", [])
    except ValueError:
        return None
    bt = [d for d in devs if d.get("type") == "bluetooth"]
    if not bt:
        return None
    return any(d.get("soft") == "blocked" or d.get("hard") == "blocked" for d in bt)


def parse_connected_names(text):
    return [d.name for d in parse_devices(text)]


# ---- reads ----
def powered():
    """None: no bluetooth. False: off (blocked or powered down). True: on."""
    blocked = parse_rfkill(proc.out(["rfkill", "-J"]))
    if blocked is None:
        return None
    if blocked:
        return False
    return bool(parse_show(proc.out(["bluetoothctl", "show"])))


def connected_name():
    names = parse_connected_names(proc.out(["bluetoothctl", "devices", "Connected"]))
    return names[0] if names else ""


def devices():
    devs = parse_devices(proc.out(["bluetoothctl", "devices"]))
    for d in devs:
        info = parse_info(proc.out(["bluetoothctl", "info", d.mac]))
        d.connected, d.paired = info["connected"], info["paired"]
    return sorted(devs, key=lambda d: (not d.connected, d.name.lower()))


# ---- writes ----
def set_powered(on):
    if on:
        proc.run(["rfkill", "unblock", "bluetooth"])
        proc.run(["bluetoothctl", "power", "on"])
    else:
        proc.run(["bluetoothctl", "power", "off"])
        proc.run(["rfkill", "block", "bluetooth"])


def toggle_connection(dev):
    """Connect or disconnect. Returns an error line or ''."""
    rc, o, err = proc.run(["bluetoothctl", "disconnect" if dev.connected else "connect", dev.mac], timeout=15)
    if rc == 0 and "Failed" not in o:
        return ""
    msg = next((ln.strip() for ln in (o + err).splitlines() if "Failed" in ln), "Could not connect")
    return msg[:60]
