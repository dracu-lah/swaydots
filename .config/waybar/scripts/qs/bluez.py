"""BlueZ over D-Bus through Gio (no extra libraries): the device list with type and battery, scanning, pairing, forgetting,
and our own pairing agent, which asks for PIN codes, passkeys and confirmations inside the panel instead of a separate window."""
from dataclasses import dataclass
from typing import Optional

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

NAME, ADAPTER, DEVICE, BATTERY = "org.bluez", "org.bluez.Adapter1", "org.bluez.Device1", "org.bluez.Battery1"
AGENT_PATH = "/org/qs/agent"
REQUEST_TIMEOUT_S = 55  # BlueZ gives up after about a minute; we answer first


@dataclass
class Dev:
    path: str
    mac: str
    name: str
    icon: str = ""          # BlueZ icon name: audio-headset, input-mouse, phone...
    paired: bool = False
    connected: bool = False
    trusted: bool = False
    rssi: Optional[int] = None
    battery: Optional[int] = None
    named: bool = True      # False when BlueZ only knows the address


def phosphor_icon(bluez_icon):
    """The panel icon for a BlueZ icon name."""
    i = bluez_icon or ""
    if i in ("audio-headset", "audio-headphones"):
        return "headphones"
    for prefix, name in (("audio", "speaker-hifi"), ("input-mouse", "mouse"), ("input-keyboard", "keyboard"),
                         ("input-gaming", "game-controller"), ("input-tablet", "device-mobile"), ("phone", "device-mobile"),
                         ("computer", "laptop"), ("camera", "camera"), ("printer", "printer"), ("video-display", "monitor"),
                         ("modem", "device-mobile")):
        if i.startswith(prefix):
            return name
    return "bluetooth"


def is_audio(bluez_icon):
    return (bluez_icon or "").startswith("audio")


def parse_objects(objs):
    """GetManagedObjects result -> (adapter path or None, [Dev] sorted: connected, paired, then by signal)."""
    adapter, devs = None, []
    for path, ifs in objs.items():
        if ADAPTER in ifs and adapter is None:
            adapter = path
        d = ifs.get(DEVICE)
        if not d:
            continue
        mac = d.get("Address", "")
        alias = d.get("Alias") or d.get("Name") or mac
        named = alias.replace("-", ":").upper() != mac.upper()
        bat = ifs.get(BATTERY, {}).get("Percentage")
        devs.append(Dev(path, mac, alias, d.get("Icon", ""), bool(d.get("Paired")), bool(d.get("Connected")),
                        bool(d.get("Trusted")), d.get("RSSI"), int(bat) if bat is not None else None, named))
    devs.sort(key=lambda x: (not x.connected, not x.paired, -(x.rssi if x.rssi is not None else -200), x.name.lower()))
    return adapter, devs


def friendly_error(err):
    """A BlueZ / GLib error as one short line."""
    t = str(err)
    for key, text in (("AuthenticationRejected", "Pairing was rejected"), ("AuthenticationCanceled", "Pairing was cancelled"),
                      ("Rejected", "Pairing was rejected"), ("AuthenticationTimeout", "Timed out, try again"),
                      ("AuthenticationFailed", "Pairing failed (wrong code?)"), ("AlreadyExists", "Already paired"),
                      ("ConnectionAttemptFailed", "Could not connect, is it in range?"), ("InProgress", "Busy, try again"),
                      ("NotReady", "Bluetooth is not ready"), ("Timeout", "Timed out, try again")):
        if key in t:
            return text
    return "Could not complete that"


# ---- bus access ----
def _bus():
    return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)


def _call(path, iface, method, params=None, reply=None, timeout=5000):
    return _bus().call_sync(NAME, path, iface, method, params, GLib.VariantType(reply) if reply else None,
                            Gio.DBusCallFlags.NONE, timeout, None)


def snapshot():
    """(adapter path or None, [Dev])."""
    r = _call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", None, "(a{oa{sa{sv}}})")
    return parse_objects(r.unpack()[0])


def devices():
    return snapshot()[1]


def _set_prop(path, iface, prop, value):
    _call(path, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (iface, prop, value)))


def scan(on):
    adapter = snapshot()[0]
    if adapter:
        _call(adapter, ADAPTER, "StartDiscovery" if on else "StopDiscovery")


def pair(dev):
    """Pair, trust and connect. Blocks until done (run it off the UI thread). Returns an error line or ''."""
    try:
        _call(dev.path, DEVICE, "Pair", None, None, 65000)
        _set_prop(dev.path, DEVICE, "Trusted", GLib.Variant("b", True))
        try:
            _call(dev.path, DEVICE, "Connect", None, None, 20000)
        except GLib.Error:
            pass  # paired is the goal; some devices connect on their own a moment later
        return ""
    except GLib.Error as e:
        return friendly_error(e.message)


def connect_toggle(dev):
    try:
        _call(dev.path, DEVICE, "Disconnect" if dev.connected else "Connect", None, None, 20000)
        return ""
    except GLib.Error as e:
        return friendly_error(e.message)


def forget(dev):
    try:
        adapter = snapshot()[0]
        _call(adapter, ADAPTER, "RemoveDevice", GLib.Variant("(o)", (dev.path,)))
        return ""
    except (GLib.Error, TypeError) as e:
        return friendly_error(getattr(e, "message", e))


# ---- the pairing agent ----
AGENT_XML = """<node><interface name="org.bluez.Agent1">
<method name="Release"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="Cancel"/>
</interface></node>"""


class Request:
    """One thing the remote device wants from us. kind: pin | passkey | confirm | authorize | show-pin | show-passkey."""

    def __init__(self, kind, path, name, code="", invocation=None):
        self.kind, self.path, self.name, self.code, self.inv = kind, path, name, code, invocation
        self.done = False

    def accept(self, value=None):
        if self.done or self.inv is None:
            return
        self.done = True
        if self.kind == "pin":
            self.inv.return_value(GLib.Variant("(s)", (str(value or ""),)))
        elif self.kind == "passkey":
            self.inv.return_value(GLib.Variant("(u)", (int(value or 0),)))
        else:
            self.inv.return_value(None)

    def reject(self):
        if self.done or self.inv is None:
            return
        self.done = True
        self.inv.return_dbus_error("org.bluez.Error.Rejected", "Rejected")


class Agent:
    def __init__(self):
        self.pending = None          # the Request being shown, if any
        self.listeners = []          # callables(Request or None): the Bluetooth bodies that are open
        self.on_nobody = None        # callable(Request): nobody is listening, tell the user (set by the daemon); the panel is never opened by a remote device
        self.timer = 0
        self.reg_id = None

    # -- who shows the request --
    def attach(self, fn):
        self.listeners.append(fn)

    def detach(self, fn):
        if fn in self.listeners:
            self.listeners.remove(fn)
        if not self.listeners and self.pending and not self.pending.done:
            self.pending.reject()  # the popover went away with a question open: say no
            self.set_pending(None)

    def set_pending(self, req):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.pending = req
        if req and not req.done and req.kind in ("pin", "passkey", "confirm", "authorize"):
            self.timer = GLib.timeout_add_seconds(REQUEST_TIMEOUT_S, self.expire)
        for fn in list(self.listeners):
            fn(req)
        if req and not self.listeners and self.on_nobody:
            self.on_nobody(req)

    def expire(self):
        self.timer = 0
        if self.pending:
            self.pending.reject()
            self.set_pending(None)
        return False

    # -- D-Bus side --
    def call(self, _conn, _sender, _path, _iface, method, params, inv):
        args = params.unpack() if params is not None else ()
        dev = args[0] if args else ""
        name = device_name(dev)
        if method == "RequestPinCode":
            self.set_pending(Request("pin", dev, name, "", inv))
        elif method == "RequestPasskey":
            self.set_pending(Request("passkey", dev, name, "", inv))
        elif method == "RequestConfirmation":
            self.set_pending(Request("confirm", dev, name, f"{args[1]:06d}", inv))
        elif method == "RequestAuthorization":
            self.set_pending(Request("authorize", dev, name, "", inv))
        elif method == "DisplayPinCode":
            inv.return_value(None)
            self.set_pending(Request("show-pin", dev, name, args[1]))
        elif method == "DisplayPasskey":
            inv.return_value(None)
            self.set_pending(Request("show-passkey", dev, name, f"{args[1]:06d}"))
        elif method == "AuthorizeService":
            if is_trusted(dev):
                inv.return_value(None)  # a device the user trusted (we trust what they pair here) may use its services
            else:
                self.set_pending(Request("authorize", dev, name, "", inv))  # anything else is asked first, and refused if nobody answers
        elif method == "Cancel":
            if self.pending:
                self.pending.done = True
            self.set_pending(None)
            inv.return_value(None) if inv else None
        else:  # Release
            inv.return_value(None)

    def register(self):
        """Export the agent and make it BlueZ's default. Safe to call again after bluetoothd restarts."""
        conn = _bus()
        if self.reg_id is None:
            node = Gio.DBusNodeInfo.new_for_xml(AGENT_XML)
            self.reg_id = conn.register_object(AGENT_PATH, node.interfaces[0], self.call, None, None)
        _call("/org/bluez", "org.bluez.AgentManager1", "RegisterAgent", GLib.Variant("(os)", (AGENT_PATH, "KeyboardDisplay")))
        _call("/org/bluez", "org.bluez.AgentManager1", "RequestDefaultAgent", GLib.Variant("(o)", (AGENT_PATH,)))


def safe_name(name, limit=40):
    """A device name is chosen by the device: drop control characters and markup, cut it short, never let it start with a dash."""
    text = "".join(ch for ch in str(name or "") if ch.isprintable())
    text = text.replace("&", " ").replace("<", " ").replace(">", " ").strip().lstrip("-").strip()
    return (text[:limit] + "...") if len(text) > limit else (text or "A device")


def is_trusted(path):
    try:
        return any(d.trusted for d in devices() if d.path == path)
    except GLib.Error:
        return False


def device_name(path):
    try:
        for d in devices():
            if d.path == path:
                return d.name
    except GLib.Error:
        pass
    return "this device"


_agent = None


def ensure_agent():
    """The one agent of this process, registered now and again whenever bluetoothd appears. None when BlueZ is missing."""
    global _agent
    if _agent is not None:
        return _agent
    _agent = Agent()

    def appeared(_c, _name, _owner):
        try:
            _agent.register()
        except GLib.Error:
            pass
    try:
        Gio.bus_watch_name(Gio.BusType.SYSTEM, NAME, Gio.BusNameWatcherFlags.NONE, appeared, None)
    except GLib.Error:
        return None
    return _agent
