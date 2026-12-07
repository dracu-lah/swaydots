#!/usr/bin/env python3
"""On-screen display for volume, microphone and brightness: a square black block at the bottom centre with an icon,
the level as blocks and the count. One window, updated in place while you keep
pressing; it disappears 1.4 s after the last change. Click-through, takes no focus.

Usage: osd.py volume|mic|brightness PCT [muted|on]      (osd.sh calls this)
"""
import fcntl
import json
import os
import signal
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

QS = os.path.expanduser("~/.config/waybar/scripts/qs")
sys.path.insert(0, QS)
import icons  # noqa: E402

RUN = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
LOCK = os.path.join(RUN, "osd.lock")
STATE = os.path.join(RUN, "osd.json")
BLOCKS, BLOCK_W, BLOCK_H, GAP = 16, 6, 10, 2
SHOW_MS = 1400
BOTTOM_MARGIN = 8  # as low as it goes: there is no bottom bar
WHITE, DIM, WARN = (1, 1, 1), (0.22, 0.22, 0.24), (1.0, 0.84, 0.04)

CSS = b"""
window { background: transparent; }
.osd { background-color: #000000; border: 1px solid #ffffff; padding: 9px 12px; }
.osd label { color: #ffffff; font-family: "JetBrainsMono Nerd Font", monospace; font-size: 12px; }
.osd .pct { font-weight: bold; font-size: 12px; }
"""


def look(kind, pct, muted):
    """(icon name, count text) for one state."""
    if kind == "brightness":
        return "sun", f"{pct}%"
    if kind == "mic":
        return ("microphone-slash" if muted else "microphone"), "Muted" if muted else f"{pct}%"
    icon = "speaker-slash" if muted else "speaker-low" if pct < 34 else "speaker-high"
    return icon, "Muted" if muted else f"{pct}%"


class Bar(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.pct, self.muted = 0, False
        self.set_size_request(BLOCKS * BLOCK_W + (BLOCKS - 1) * GAP, BLOCK_H)
        self.connect("draw", self.on_draw)

    def on_draw(self, _w, cr):
        lit = round(min(self.pct, 100) / 100 * BLOCKS)
        colour = WARN if self.pct > 100 else WHITE
        for i in range(BLOCKS):
            on = i < lit and not self.muted
            cr.set_source_rgb(*(colour if on else DIM))
            cr.rectangle(i * (BLOCK_W + GAP), 0, BLOCK_W, BLOCK_H)
            cr.fill()


class Osd(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.layered = self.setup_layer()
        box = Gtk.Box(spacing=10)  # icon, blocks, count: nothing else
        box.get_style_context().add_class("osd")
        self.img = Gtk.Image()
        self.bar = Bar()
        self.pct = Gtk.Label(xalign=0.5)  # centred in a fixed width: the block stays symmetrical as the count changes
        self.pct.get_style_context().add_class("pct")
        self.pct.set_width_chars(4)
        for w in (self.img, self.bar, self.pct):
            w.set_valign(Gtk.Align.CENTER)
            box.pack_start(w, False, False, 0)
        self.add(box)
        self.timer = 0
        self.connect("map", lambda *_: self.get_window().set_pass_through(True))  # clicks go to what is underneath

    def setup_layer(self):
        try:
            gi.require_version("GtkLayerShell", "0.1")
            from gi.repository import GtkLayerShell as L
        except (ValueError, ImportError):
            return False
        L.init_for_window(self)
        L.set_namespace(self, "osd")
        L.set_layer(self, L.Layer.OVERLAY)
        L.set_anchor(self, L.Edge.BOTTOM, True)
        L.set_margin(self, L.Edge.BOTTOM, BOTTOM_MARGIN)
        L.set_keyboard_mode(self, L.KeyboardMode.NONE)
        mon = focused_monitor()
        if mon is not None:
            L.set_monitor(self, mon)
        return True

    def update(self, kind, pct, muted):
        icon, value = look(kind, pct, muted)
        surf = icons.get(icon, 18, "#ffffff", self.get_scale_factor())
        if surf is not None:
            self.img.set_from_surface(surf)
        self.pct.set_text(value)
        self.bar.pct, self.bar.muted = pct, muted
        self.bar.set_visible(not muted)  # muted: icon and word only, no empty bars
        self.bar.queue_draw()
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(SHOW_MS, lambda: (Gtk.main_quit(), False)[1])


def focused_monitor():
    try:
        out = subprocess.run(["swaymsg", "-t", "get_outputs", "-r"], capture_output=True, text=True, timeout=2).stdout
        rect = next(o["rect"] for o in json.loads(out) if o.get("focused"))
        display = Gdk.Display.get_default()
        for i in range(display.get_n_monitors()):
            g = display.get_monitor(i).get_geometry()
            if (g.x, g.y, g.width, g.height) == (rect["x"], rect["y"], rect["width"], rect["height"]):
                return display.get_monitor(i)
    except (OSError, ValueError, StopIteration, KeyError, subprocess.SubprocessError):
        pass
    return None


def read_state():
    with open(STATE) as f:
        s = json.load(f)
    return s["kind"], int(s["pct"]), bool(s["muted"])


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("volume", "mic", "brightness"):
        print(__doc__, file=sys.stderr)
        return 2
    kind, pct, muted = sys.argv[1], int(float(sys.argv[2])), len(sys.argv) > 3 and sys.argv[3] == "muted"
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"kind": kind, "pct": pct, "muted": muted}, f)
    os.replace(tmp, STATE)

    lock = open(LOCK, "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:  # a window is already up: it re-reads the state
        for _ in range(10):
            lock.seek(0)
            txt = lock.read().strip()
            if txt.isdigit():
                try:
                    os.kill(int(txt), signal.SIGUSR1)
                except OSError:
                    pass
                return 0
            GLib.usleep(50000)
        return 0
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()

    p = Gtk.CssProvider()
    p.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    win = Osd()
    win.show_all()
    win.update(kind, pct, muted)  # after show_all, which would show the hidden bar again
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (win.update(*read_state()), True)[1])
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (Gtk.main_quit(), False)[1])
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
