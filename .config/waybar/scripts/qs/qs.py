#!/usr/bin/env python3
"""Quick settings panel. GTK3 + gtk-layer-shell overlay at the top right of the focused output.

  qs.py --toggle [--section out|in] [--open battery]  open, or close if any panel is already open (pid file);
                                         --section: sound popover only (volume + device list; out also app volume)
  qs.py --screenshot out.png [--state demo|muted|missing|streams|charging] [--expand all|id,id] [--scale 2] [--section out|in]
"""
import json
import os
import signal
import sys
import time

T0 = time.monotonic()
RUN = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
DPID = os.path.join(RUN, "qs-daemon.pid")
REQ = os.path.join(RUN, "qs.req")


def daemon_pid():
    """PID of the running `qs.py --daemon`, or None."""
    try:
        with open(DPID) as f:
            pid = int(f.read().strip())
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmd = f.read()
    except (OSError, ValueError):
        return None
    return pid if pid != os.getpid() and b"qs.py" in cmd and b"--daemon" in cmd else None


def fast_toggle():
    """`--toggle` with a daemon running: hand it the request and exit. No GTK is loaded here, so a tap costs a few ms."""
    argv = sys.argv[1:]
    if "--toggle" not in argv or "--screenshot" in argv:
        return False
    pid = daemon_pid()
    if not pid:
        return False
    req = {}
    for key in ("--section", "--tab", "--open"):
        if key in argv and argv.index(key) + 1 < len(argv):
            req[key[2:]] = argv[argv.index(key) + 1]
    try:
        with open(REQ + ".tmp", "w") as f:
            json.dump(req, f)
        os.replace(REQ + ".tmp", REQ)
        os.kill(pid, signal.SIGUSR1)
    except OSError:
        return False
    return True


if __name__ == "__main__" and fast_toggle():
    sys.exit(0)

import argparse  # noqa: E402

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import backend  # noqa: E402
import panel  # noqa: E402
import tabs  # noqa: E402
import proc  # noqa: E402

PID = os.path.join(RUN, "qs.pid")
KCAL_PID = os.path.join(RUN, "kcal.pid")
WIDTH = 380
GAP = 0
# Distance (logical px) from the output's right edge to the centre of the bar icon, measured on the real bar with 2 tray
# items; each further tray item (26 px) pushes the icons left. Used when the pointer position is not known.
ICON_FROM_RIGHT = {"out": 347, "in": 373, "bri": 399}
TRAY_BASE, TRAY_ITEM = 2, 26


def tray_items():
    """How many StatusNotifier items the tray shows now (None when nobody answers)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        r = bus.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")),
                          None, Gio.DBusCallFlags.NONE, 500, None)
        return len(r.unpack()[0])
    except (GLib.Error, TypeError, ValueError):
        return None


def icon_centre_x(section, width):
    """Estimated x of the tapped bar icon, output-local."""
    n = tray_items()
    extra = TRAY_ITEM * ((TRAY_BASE if n is None else n) - TRAY_BASE)
    return width - ICON_FROM_RIGHT[section] - extra


def css():
    p = Gtk.CssProvider()
    p.load_from_path(os.path.join(HERE, "style.css"))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def alive(pid, needle):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return needle.encode() in f.read()
    except OSError:
        return False


def read_pid(path, needle="qs.py"):
    try:
        with open(path) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    return pid if pid and pid != os.getpid() and alive(pid, needle) else None


def toggle_lock():
    """True if we may open; False if a running panel was asked to close."""
    pid = read_pid(PID)
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        return False
    with open(PID, "w") as f:
        f.write(str(os.getpid()))
    return True


def unlock():
    try:
        with open(PID) as f:
            if int(f.read().strip()) == os.getpid():
                os.remove(PID)
    except (OSError, ValueError):
        pass


def close_kcal():
    pid = read_pid(KCAL_PID, "kcal.py")
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def focused_monitor(display):
    """The Gdk monitor of sway's focused output (matched by geometry), else the primary one."""
    try:
        outs = json.loads(proc.out(["swaymsg", "-t", "get_outputs", "-r"], timeout=1.5) or "[]")
        rect = next(o["rect"] for o in outs if o.get("focused"))
        for i in range(display.get_n_monitors()):
            g = display.get_monitor(i).get_geometry()
            if (g.x, g.y, g.width, g.height) == (rect["x"], rect["y"], rect["width"], rect["height"]):
                return display.get_monitor(i)
    except (ValueError, StopIteration, KeyError, TypeError):
        pass
    return display.get_primary_monitor() or display.get_monitor(0)


class Panel(Gtk.Window):
    def __init__(self, section=None, tab="settings", open_row=None):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.section = section
        self.get_style_context().add_class("qs")
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_resizable(False)
        self.closing = False
        display = Gdk.Display.get_default()
        self.mon = focused_monitor(display)
        self.layered = self.setup_layer()
        if not self.layered:
            self.setup_floating()
        be = backend.Backend()
        if section:
            self.content = panel.Content(be, panel.load_state(), close=self.close_panel, section=section)
        else:  # the full panel is tabbed: Notifications | Settings
            state = panel.load_state()
            if open_row and open_row not in state["open"]:  # e.g. the bar's battery: open with that card expanded
                state["open"].append(open_row)
            self.content = tabs.Tabs(be, state, close=self.close_panel, tab=tab,
                                     max_h=(self.mon.get_geometry().height if self.mon else 900) - 170, reveal=open_row)
        frame = Gtk.Box()
        frame.get_style_context().add_class("qs-panel")
        frame.set_vexpand(True)
        if section:  # popovers: one scroller around the content, sized to it
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sw.set_propagate_natural_height(True)
            sw.set_shadow_type(Gtk.ShadowType.NONE)
            sw.set_max_content_height(self.mon.get_geometry().height - 2 * GAP - 40 if self.mon else 800)
            sw.add(self.content)
            frame.pack_start(sw, True, True, 0)
            shown = (self.content, sw, frame)
        else:  # the full panel: Tabs scrolls its pages itself, between the fixed tab bar and power bar
            frame.pack_start(self.content, True, True, 0)
            shown = (self.content, frame)
        self.add(frame)
        self.add_events(Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("key-press-event", self.on_key)
        self.set_opacity(0.0)
        for w in shown:  # not show_all: Content hides the rows and tiles that do not apply
            w.show()
        self.tick = GLib.timeout_add_seconds(3, lambda: (self.content.refresh(), True)[1])

    def setup_layer(self):
        try:
            gi.require_version("GtkLayerShell", "0.1")
            from gi.repository import GtkLayerShell as L
        except (ValueError, ImportError):
            return False
        if hasattr(L, "is_supported") and not L.is_supported():
            return False
        self.L = L
        L.init_for_window(self)
        L.set_namespace(self, "qs")
        L.set_layer(self, L.Layer.OVERLAY)
        L.set_anchor(self, L.Edge.TOP, True)
        L.set_anchor(self, L.Edge.RIGHT, True)
        if not self.section:  # the full panel (both tabs) uses the whole height under the bar
            L.set_anchor(self, L.Edge.BOTTOM, True)
        L.set_margin(self, L.Edge.TOP, GAP)
        L.set_margin(self, L.Edge.RIGHT, GAP)
        L.set_keyboard_mode(self, L.KeyboardMode.EXCLUSIVE)
        if self.mon is not None:
            L.set_monitor(self, self.mon)
        self.set_size_request(WIDTH, -1)
        self.make_backdrop(L)
        return True

    def setup_floating(self):
        self.set_title("Quick settings")
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_default_size(WIDTH, -1)
        self.set_position(Gtk.WindowPosition.MOUSE)
        self.connect("focus-out-event", lambda *_: GLib.timeout_add(200, lambda: (None if self.is_active() else self.close_panel(), False)[1]))

    def make_backdrop(self, L):
        bd = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        bd.set_app_paintable(True)
        vis = bd.get_screen().get_rgba_visual()
        if vis:
            bd.set_visual(vis)
        bd.get_style_context().add_class("qs-backdrop")
        L.init_for_window(bd)
        L.set_namespace(bd, "qs-backdrop")
        L.set_layer(bd, L.Layer.TOP)
        for e in (L.Edge.TOP, L.Edge.BOTTOM, L.Edge.LEFT, L.Edge.RIGHT):
            L.set_anchor(bd, e, True)
        L.set_exclusive_zone(bd, -1)
        L.set_keyboard_mode(bd, L.KeyboardMode.NONE)
        if self.mon is not None:
            L.set_monitor(bd, self.mon)
        bd.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        bd.connect("button-press-event", lambda *_: self.close_panel())
        bd.connect("enter-notify-event", lambda _w, ev: self.on_pointer(ev.x))
        bd.connect("motion-notify-event", lambda _w, ev: self.on_pointer(ev.x))
        bd.show_all()
        self.backdrop = bd

    def start(self):
        """Show the panel. A sound popover opens under the bar icon that was tapped: the backdrop covers the
        output, so its first pointer event says where that is. Without one (keybind, no pointer) it opens at the right."""
        self.placed = False
        if self.section and self.layered:
            L = self.L
            L.set_anchor(self, L.Edge.RIGHT, False)
            L.set_anchor(self, L.Edge.LEFT, True)
            GLib.timeout_add(int(os.environ.get("QS_WAIT", "250")), lambda: (self.place(None), False)[1])
            return
        self.show()
        self.fade_in()

    def on_pointer(self, x):
        if os.environ.get("QS_DEBUG"):
            print("qs: pointer event x =", x, file=sys.stderr)
        if self.section and not getattr(self, "placed", True):
            self.place(x)
        return False

    def place(self, x):
        """Centre the popover on x (output-local, logical px), kept inside the output; None = the right edge."""
        if self.placed or self.closing:
            return
        self.placed = True
        if os.environ.get("QS_DEBUG"):
            print("qs: place x =", x, file=sys.stderr)
        L = self.L
        width = self.mon.get_geometry().width if self.mon is not None else 1920
        if x is None:  # no pointer event (keybind, pointer on another output): where the bar icon is, by layout
            x = icon_centre_x(self.section, width)
        L.set_margin(self, L.Edge.LEFT, max(0, min(int(x - WIDTH / 2), width - WIDTH)))
        self.show()
        self.fade_in()

    def fade_in(self):
        if os.environ.get("QS_DEBUG"):
            print(f"qs: shown after {time.monotonic() - T0:.2f}s", file=sys.stderr)
        step = {"n": 0}

        def f():
            step["n"] += 1
            self.set_opacity(min(1.0, step["n"] / 6))
            return step["n"] < 6
        GLib.timeout_add(20, f)  # 6 steps x 20 ms = 120 ms

    def on_key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.close_panel()
            return True
        return False

    def close_panel(self):
        if self.closing:
            return
        self.closing = True
        if getattr(self, "tick", 0):
            GLib.source_remove(self.tick)
            self.tick = 0
        if getattr(self, "backdrop", None):
            self.backdrop.destroy()
        self.destroy()


def screenshot(a):
    be = backend.DemoBackend(a.state)
    expand = [r[0] for r in panel.ROWS] if a.expand == "all" else [x for x in (a.expand or "").split(",") if x]
    if a.section:
        content = panel.Content(be, {"open": []}, persist=False, expand=expand, section=a.section)
    else:
        content = tabs.Tabs(be, {"open": []}, tab=a.tab)
    off = Gtk.OffscreenWindow()
    bg = Gtk.Box()
    bg.get_style_context().add_class("shot-bg")
    frame = Gtk.Box()
    frame.get_style_context().add_class("qs-panel")
    frame.pack_start(content, True, True, 0)
    bg.pack_start(frame, True, True, 0)
    off.add(bg)
    off.set_default_size(WIDTH + 48, -1)
    for w in (content, frame, bg, off):  # not show_all: Content hides the rows and tiles that do not apply
        w.show()
    for _ in range(30):
        while Gtk.events_pending():
            Gtk.main_iteration()
    if a.scale == 1:
        off.get_pixbuf().savev(a.screenshot, "png", [], [])
    else:
        import cairo
        al = off.get_allocation()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, al.width * a.scale, al.height * a.scale)
        ctx = cairo.Context(surf)
        ctx.scale(a.scale, a.scale)
        off.draw(ctx)
        surf.write_to_png(a.screenshot)
    from icons import missing
    if missing:
        print("qs: missing icons: " + " ".join(sorted(missing)), file=sys.stderr)
    return 0


def daemon():
    """Keep GTK and the icon cache loaded; a --toggle (SIGUSR1) opens or closes the panel in a few tens of ms."""
    if daemon_pid():
        return 0
    with open(DPID, "w") as f:
        f.write(str(os.getpid()))
    state = {"win": None}

    def closed(_w):
        state["win"] = None

    def on_toggle():
        global T0
        T0 = time.monotonic()  # QS_DEBUG: "shown after" counts from the request
        if state["win"] is not None:  # any panel open: this toggle closes it
            state["win"].close_panel()
            return True
        try:
            with open(REQ) as f:
                req = json.load(f)
        except (OSError, ValueError):
            req = {}
        close_kcal()
        win = Panel(req.get("section"), req.get("tab", "settings"), req.get("open"))
        win.connect("destroy", closed)
        state["win"] = win
        win.start()
        return True

    def warm():  # build once off-screen so icons and CSS are cached for the first real open
        try:
            panel.LAST_SNAP = backend.Backend().snapshot()
            w = tabs.Tabs(backend.DemoBackend("demo"), {"open": []}, tab="settings")
            w.destroy()
        except Exception:  # warming is only an optimisation
            pass
        return False

    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, on_toggle)
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (Gtk.main_quit(), False)[1])
    GLib.idle_add(warm)
    Gtk.main()
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daemon", action="store_true", help="stay resident so --toggle opens instantly")
    ap.add_argument("--toggle", action="store_true")
    ap.add_argument("--screenshot")
    ap.add_argument("--state", default="demo", help="demo | muted | missing | streams | charging (screenshot only)")
    ap.add_argument("--expand", help="all, or comma separated row ids (screenshot only)")
    ap.add_argument("--section", choices=sorted(panel.SECTIONS), help="popover: out (volume, output device, app volume), in (mic, input device) or bri (brightness)")
    ap.add_argument("--tab", choices=[t[0] for t in tabs.TABS], default="settings", help="tab the full panel opens on")
    ap.add_argument("--open", choices=[r[0] for r in panel.ROWS], help="full panel: also open this card (e.g. battery)")
    ap.add_argument("--scale", type=int, default=1)
    a = ap.parse_args()
    css()
    if a.daemon:
        return daemon()
    if a.screenshot:
        return screenshot(a)
    if not a.toggle:
        ap.error("use --toggle or --screenshot")
    if not toggle_lock():
        return 0
    try:
        close_kcal()
        win = Panel(a.section, a.tab, a.open)
        win.connect("destroy", lambda *_: Gtk.main_quit())
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (win.close_panel(), False)[1])
        win.start()
        Gtk.main()
    finally:
        unlock()
    return 0


if __name__ == "__main__":
    sys.exit(main())
