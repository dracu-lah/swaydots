"""Wi-Fi through nmcli. Parsers take the terse (-t) output as a string."""
import re
from dataclasses import dataclass

import proc


@dataclass
class Network:
    ssid: str
    signal: int
    secure: bool
    in_use: bool = False


def split_terse(line):
    """Split an nmcli -t line on unescaped ':' and unescape '\\:' and '\\\\'."""
    parts, cur, i = [], [], 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur.append(line[i + 1])
            i += 2
            continue
        if c == ":":
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur))
    return parts


def parse_wifi_list(text):
    """IN-USE,SSID,SIGNAL,SECURITY lines -> [Network], one per SSID (strongest wins), current first."""
    best = {}
    for line in (text or "").splitlines():
        f = split_terse(line)
        if len(f) < 4 or not f[1].strip():
            continue
        ssid = f[1]
        try:
            sig = int(f[2])
        except ValueError:
            sig = 0
        n = Network(ssid, sig, f[3].strip() not in ("", "--"), f[0].strip() == "*")
        old = best.get(ssid)
        if old is None:
            best[ssid] = n
        else:
            old.in_use = old.in_use or n.in_use
            if n.signal > old.signal:
                n.in_use = old.in_use
                best[ssid] = n
    return sorted(best.values(), key=lambda n: (not n.in_use, -n.signal, n.ssid.lower()))


def parse_radio(text):
    """'enabled' / 'disabled' -> True / False; None when nmcli is missing or failed."""
    t = (text or "").strip()
    return True if t == "enabled" else False if t == "disabled" else None


def parse_active(text):
    """DEVICE,TYPE,STATE,CONNECTION lines -> (device, connection) of the connected wifi, or (None, None)."""
    for line in (text or "").splitlines():
        f = split_terse(line)
        if len(f) >= 4 and f[1] == "wifi" and f[2].startswith("connected") and "(" not in f[2]:
            return f[0], f[3]
    return None, None


def parse_ip(text):
    m = re.search(r"IP4\.ADDRESS\[\d+\]:(\d+\.\d+\.\d+\.\d+)", text or "")
    return m.group(1) if m else ""


def parse_saved(text):
    """NAME,TYPE lines -> set of saved wifi connection names."""
    names = set()
    for line in (text or "").splitlines():
        f = split_terse(line)
        if len(f) >= 2 and f[1].endswith("wireless"):
            names.add(f[0])
    return names


def one_line_error(text):
    """First meaningful line of an nmcli error, without the 'Error:' prefix, 60 chars at most."""
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            line = re.sub(r"^Error:\s*", "", line)
            return line if len(line) <= 60 else line[:57] + "..."
    return "Could not connect"


# ---- reads ----
def radio():
    return parse_radio(proc.out(["nmcli", "radio", "wifi"]))


def active():
    """(ssid, ip) of the connected network; ('', '') when offline."""
    dev, conn = parse_active(proc.out(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"]))
    if not dev:
        return "", ""
    return conn, parse_ip(proc.out(["nmcli", "-t", "-f", "IP4.ADDRESS", "dev", "show", dev]))


def networks():
    return parse_wifi_list(proc.out(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list"]))


def saved():
    return parse_saved(proc.out(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"]))


# ---- writes ----
def set_radio(on):
    proc.run(["nmcli", "radio", "wifi", "on" if on else "off"])


def rescan():
    proc.run(["nmcli", "dev", "wifi", "rescan"], timeout=5)


def signal_icon(sig):
    """Phosphor icon name for a 0-100 signal strength."""
    return "wifi-high" if sig >= 70 else "wifi-medium" if sig >= 45 else "wifi-low" if sig >= 20 else "wifi-none"


def friendly_error(text):
    """An nmcli failure as one short line a person can act on."""
    t = (text or "").lower()
    if "secrets were required" in t or "password" in t and "invalid" in t or "802-1x" in t and "fail" in t:
        return "Wrong password"
    if "no network with ssid" in t:
        return "Network not in range"
    if "timeout" in t or "timed out" in t:
        return "Timed out, try again"
    return one_line_error(text)


def connect(net, known, password=None, hidden=False):
    """Connect to net (a Network, or anything with .ssid and .secure). Returns an error line, or '' on success.
    A new secured network needs a password; it goes to nmcli on stdin, never in the argument list."""
    ssid = net.ssid
    if net.secure and ssid not in known and not password:
        return "Password needed"
    argv = ["nmcli", "--ask", "dev", "wifi", "connect", ssid] if password else ["nmcli", "dev", "wifi", "connect", ssid]
    if hidden:
        argv += ["hidden", "yes"]
    rc, o, err = proc.run(argv, timeout=30, stdin_text=(password + "\n") if password else None)
    return "" if rc == 0 else friendly_error(err or o)


def forget(ssid):
    """Delete the saved connection for ssid (this also disconnects it). Returns an error line or ''."""
    rc, o, err = proc.run(["nmcli", "connection", "delete", "id", ssid], timeout=8)
    return "" if rc == 0 else friendly_error(err or o)
