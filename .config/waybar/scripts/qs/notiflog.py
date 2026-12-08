#!/usr/bin/env python3
"""Notification history for the panel. swaync has no API to list notifications, so a small daemon
watches the session bus (BecomeMonitor) and keeps the last 100 in $XDG_RUNTIME_DIR/notiflog.json.
Parsers and the Tracker take plain data; only daemon() and the swaync calls touch D-Bus."""
import fcntl
import html
import json
import os
import re
import sys
import tempfile
import time

LIMIT = 100
RULES = [
    "type='method_call',interface='org.freedesktop.Notifications',member='Notify'",
    "type='method_return'",
    "type='signal',interface='org.freedesktop.Notifications',member='NotificationClosed'",
]
# NotificationClosed reasons that remove a record: 2 dismissed by the user, 3 closed by a call.
# 1 (a toast timing out) keeps it: the notification stays in history until dismissed.
DROP_REASONS = (2, 3)
SWAYNC = ("org.erikreider.swaync.cc", "/org/erikreider/swaync/cc", "org.erikreider.swaync.cc")
DBUS_TIMEOUT_MS = 500


def _dir():
    return os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()


def log_path():
    return os.path.join(_dir(), "notiflog.json")


def strip_markup(text):
    """swaync bodies may hold <b>, <i>, <a href>, <br> and entities: reduce to plain text."""
    text = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"</?[a-zA-Z][^>]*>", "", text)
    return html.unescape(text).strip()


def parse_notify(args, now=None):
    """Notify(susssasa{sv}i) arguments -> (record without id, replaces_id), or None for OSD noise."""
    try:
        app, replaces, icon, summary, body, _actions, hints, _timeout = list(args)[:8]
    except (TypeError, ValueError):
        return None
    hints = hints if isinstance(hints, dict) else {}
    if "x-canonical-private-synchronous" in hints:
        return None
    summary, body = strip_markup(summary), strip_markup(body)
    if not summary and not body:
        return None
    urgency = hints.get("urgency", 1)
    rec = {
        "id": 0,
        "app": str(app or ""),
        "summary": summary,
        "body": body,
        "icon": str(icon or ""),
        "entry": str(hints.get("desktop-entry") or ""),  # the sender's .desktop id: which window a click should open
        "urgency": urgency if isinstance(urgency, int) and 0 <= urgency <= 2 else 1,
        "time": int(time.time() if now is None else now),
    }
    return rec, int(replaces or 0)


def apply_notify(records, rec, nid, replaces=0):
    """New list, newest first, capped. A replace keeps one record per id (the update moves to the top)."""
    rec = dict(rec, id=int(nid))
    drop = {rec["id"], int(replaces or 0)} - {0}
    out = [rec] + [r for r in records if r.get("id") not in drop]
    return out[:LIMIT]


def apply_closed(records, nid, reason=3):
    if reason not in DROP_REASONS:
        return records
    return [r for r in records if r.get("id") != nid]


class Tracker:
    """Pairs a Notify call with its method_return (by sender + serial) to learn the assigned id."""

    def __init__(self, records=None):
        self.records = list(records or [])
        self.pending = {}

    def on_call(self, sender, serial, args, now=None):
        parsed = parse_notify(args, now)
        if parsed:
            if len(self.pending) > 200:
                self.pending.clear()
            self.pending[(sender, serial)] = parsed
        return False

    def on_return(self, dest, reply_serial, body):
        parsed = self.pending.pop((dest, reply_serial), None)
        if not parsed or not body or not isinstance(body[0], int):
            return False
        rec, replaces = parsed
        self.records = apply_notify(self.records, rec, body[0], replaces)
        return True

    def on_closed(self, nid, reason):
        new = apply_closed(self.records, nid, reason)
        changed = len(new) != len(self.records)
        self.records = new
        return changed


def load():
    """Records newest first; [] when the file is missing or corrupt."""
    try:
        with open(log_path()) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [r for r in data if isinstance(r, dict) and isinstance(r.get("id"), int)][:LIMIT]


def save(records):
    path = log_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(records, f)
        os.replace(tmp, path)
    except OSError:
        pass


def age_text(rec, now=None):
    """'now', '5 min', '2 h', 'yesterday', '3 d'."""
    now = time.time() if now is None else now
    secs = max(0, int(now - rec.get("time", now)))
    if secs < 60:
        return "now"
    if secs < 3600:
        return f"{secs // 60} min"
    if secs < 86400:
        return f"{secs // 3600} h"
    days = secs // 86400
    return "yesterday" if days == 1 else f"{days} d"


def _norm(name):
    return (name or "").lower().removesuffix(".desktop").strip()


def find_window(tree, rec):
    """Id of the sway window that belongs to a notification's sender (desktop entry or app name), or None.
    Exact app_id / class first, then a name that contains the other (org.telegram.desktop vs telegram-desktop is not
    needed: 'telegram' is inside both)."""
    keys = [k for k in (_norm(rec.get("entry")), _norm(rec.get("app"))) if k]
    wins = []

    def walk(n):
        for c in n.get("nodes", []) + n.get("floating_nodes", []):
            walk(c)
        if n.get("pid") and (n.get("app_id") or (n.get("window_properties") or {}).get("class")):
            wins.append((_norm(n.get("app_id") or n["window_properties"]["class"]), n["id"]))
    walk(tree)
    for exact in (True, False):
        for key in keys:
            for ident, wid in wins:
                if (ident == key) if exact else (len(key) >= 4 and (key in ident or ident in key)):
                    return wid
    return None


def open_source(rec):
    """A click on a logged notification: focus the sender's window; if it has none (a tray app), start its desktop entry,
    which makes a single-instance app show itself. True when something was done."""
    import json
    import subprocess
    try:
        out = subprocess.run(["swaymsg", "-t", "get_tree"], capture_output=True, text=True, timeout=3).stdout
        wid = find_window(json.loads(out), rec)
        if wid:
            subprocess.run(["swaymsg", f"[con_id={wid}] focus"], capture_output=True, timeout=3)
            return True
        if rec.get("entry"):
            subprocess.Popen(["gtk-launch", _norm(rec["entry"])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return True
    except Exception:
        pass
    return False


def _swaync(method, args=None):
    """Call the swaync control interface; any failure (not running, timeout) is ignored."""
    try:
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        name, path, iface = SWAYNC
        bus.call_sync(name, path, iface, method, GLib.Variant("(u)", (args,)) if args is not None else None,
                      None, Gio.DBusCallFlags.NONE, DBUS_TIMEOUT_MS, None)
    except Exception:
        pass


def dismiss(nid):
    try:
        save([r for r in load() if r.get("id") != nid])
        _swaync("CloseNotification", nid)
    except Exception:
        pass


def clear():
    try:
        save([])
        _swaync("CloseAllNotifications")
    except Exception:
        pass


def _lock():
    """Single instance: returns the open lock file, or None when another daemon holds it."""
    f = open(os.path.join(_dir(), "notiflog.lock"), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def daemon():
    import gi

    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    lock = _lock()
    if lock is None:
        return 0
    tracker = Tracker(load())
    loop = GLib.MainLoop()

    def handle(msg):
        # Runs on the main loop, so reload first: dismiss() and clear() edit the file from another process.
        tracker.records = load()
        mtype = msg["type"]
        if mtype == Gio.DBusMessageType.METHOD_CALL:
            changed = tracker.on_call(msg["sender"], msg["serial"], msg["body"])
        elif mtype == Gio.DBusMessageType.METHOD_RETURN:
            changed = tracker.on_return(msg["dest"], msg["reply"], msg["body"])
        else:
            changed = tracker.on_closed(*msg["body"][:2]) if len(msg["body"]) >= 2 else False
        if changed:
            save(tracker.records)
        return False

    def on_message(conn, message, incoming, *_):
        # Called on a GDBus worker thread: copy plain data out and hand over to the main loop.
        try:
            t = message.get_message_type()
            body = message.get_body()
            body = body.unpack() if body is not None else ()
            iface, member = message.get_interface(), message.get_member()
            ok = (t == Gio.DBusMessageType.METHOD_RETURN
                  or (t == Gio.DBusMessageType.METHOD_CALL and member == "Notify"
                      and iface == "org.freedesktop.Notifications")
                  or (t == Gio.DBusMessageType.SIGNAL and member == "NotificationClosed"))
            if ok:
                msg = {"type": t, "sender": message.get_sender(), "dest": message.get_destination(),
                       "serial": message.get_serial(), "reply": message.get_reply_serial(), "body": body}
                GLib.idle_add(handle, msg)
        except Exception:
            pass
        return None  # a monitor never answers; drop the message

    addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    conn = Gio.DBusConnection.new_for_address_sync(addr, flags, None, None)
    conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.Monitoring",
                   "BecomeMonitor", GLib.Variant("(asu)", (RULES, 0)), None, Gio.DBusCallFlags.NONE, 2000, None)
    conn.add_filter(on_message)  # after BecomeMonitor: the filter drops everything, including our own reply
    conn.connect("closed", lambda *a: loop.quit())  # the bus went away: exit, autostart restarts us
    loop.run()
    return 0


if __name__ == "__main__":
    if "--daemon" in sys.argv:
        sys.exit(daemon())
    for r in load():
        print(age_text(r), r["app"], r["summary"], sep="\t")
