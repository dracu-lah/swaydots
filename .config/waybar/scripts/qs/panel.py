"""The panel content: sliders, tiles, collapsible rows, power row. No window code here, so the same
widget tree is used by the real layer-shell window and by the offscreen screenshot."""
import json
import os
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import audio  # noqa: E402
import battery  # noqa: E402
import bt  # noqa: E402
import icons  # noqa: E402
import net  # noqa: E402
import power  # noqa: E402
import proc  # noqa: E402
import stats  # noqa: E402
from widgets import (DIM, LIGHT, Latest, Row, Slider, Tile, clear, icon_image, label, option,  # noqa: E402
                     scroller, set_icon)

LAST_SNAP = None  # the last real snapshot: a resident daemon opens the next panel from it at once, then refreshes

SCRIPTS = proc.home(".config", "sway", "scripts")
STATE_FILE = os.path.join(os.environ.get("XDG_CACHE_HOME") or proc.home(".cache"), "qs", "state.json")
ROWS = [  # id, icon, title
    ("out", "headphones", "Output"), ("in", "microphone", "Input"), ("wifi", "wifi-high", "Wi-Fi"),
    ("bt", "bluetooth", "Bluetooth"), ("profile", "gauge", "Power profile"), ("dnd", "bell-slash", "DND timer"),
    ("night", "moon-stars", "Night light"), ("mic", "sliders-horizontal", "Mic level"),
    ("kbd", "keyboard", "Keyboard light"), ("apps", "monitor-play", "App volume"),
    ("battery", "battery-full", "Battery"),
]


SOUND_ROWS = ("out", "in", "mic", "apps")  # not in the full panel: the bar icons cover them
SECTIONS = {"out": ("out",), "in": ("in",), "bri": ()}  # --section: the only rows each popover shows


def section_visible(vis, section):
    """Row visibility with the --section filter applied (None = the full panel)."""
    if section not in SECTIONS:
        return vis
    return {rid: v and rid in SECTIONS[section] for rid, v in vis.items()}


def load_state(path=STATE_FILE):
    try:
        with open(path) as f:
            d = json.load(f)
        return {"open": [str(x) for x in d.get("open", [])]}
    except (OSError, ValueError, AttributeError):
        return {"open": []}


def save_state(state, path=STATE_FILE):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(state, f)
    except OSError:
        pass


def say(lbl, text, err=False):
    """Set a status line; an empty one takes no room."""
    lbl.set_text(text)
    lbl.set_no_show_all(True)
    lbl.set_visible(bool(text))
    (lbl.get_style_context().add_class if err else lbl.get_style_context().remove_class)("err")


def vol_icon(level):
    if level is None or level.muted or level.pct == 0:
        return "speaker-slash"
    return "speaker-low" if level.pct < 40 else "speaker-high"


class Content(Gtk.Box):
    def __init__(self, backend, state=None, close=lambda: None, persist=True, expand=(), section=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.section = section if section in SECTIONS else None
        self.be, self.close = backend, close
        self.persist = persist and not self.section  # a popover opening rows must not rewrite the full panel's saved rows
        self.state = state or {"open": []}
        # first paint: the last snapshot if there is one, else a fast one without the slow power-profile query
        self.snap = LAST_SNAP or backend.snapshot(slow=False, profile=self.state.get("profile"))
        self.sig, self.rows, self.pulse_frame = {}, {}, 0
        self.known, self.wifi_err, self.bt_err = set(), "", ""
        self.awake_tap, self.hold_awake = 0.0, 0.0
        self.alive = True
        self.connect("destroy", lambda *_: setattr(self, "alive", False))  # timers and late snapshots stop with the window
        self.get_style_context().add_class("qs-page")
        self.set_size_request(380, -1)
        self.vol_push = Latest(backend, lambda v: audio.set_volume(audio.SINK, v * 100))
        self.bri_push = Latest(backend, lambda v: power.set_brightness(max(0, round(v * 100))))
        self.mic_push = Latest(backend, lambda v: audio.set_volume(audio.SOURCE, v * 100))

        self.vol = Slider("speaker-high", self.on_vol, self.on_vol_mute, "Volume")
        self.bri = Slider("sun", self.on_bri, None, "Brightness")
        self.pack_start(self.vol, False, False, 0)
        self.pack_start(self.bri, False, False, 0)
        self.build_tiles()
        self.build_system()
        self.build_rows()
        if self.section:
            expand = SECTIONS[self.section]
        for rid in list(expand) or self.state.get("open", []):
            if rid in self.rows:
                self.rows[rid].set_open(True, notify=False)
                self.on_row_toggle(self.rows[rid], True, save=False)
        if self.section in ("out", "in"):  # last item of a sound popover: the full mixer, on the matching tab
            tab = "4" if self.section == "in" else "3"  # pavucontrol: 3 = Output Devices, 4 = Input Devices
            rule = Gtk.Separator()
            rule.get_style_context().add_class("row-sep")
            self.pack_start(rule, False, False, 0)
            self.pack_start(option("Sound settings", icon="sliders-horizontal", secondary="pavucontrol",
                                   on_click=lambda: self.launch(["pavucontrol", "-t", tab])), False, False, 0)
        self.show_all()
        if self.section:  # sound popover: only the volume slider and its device rows
            hidden = (self.grid, *self.sys_widgets) + (() if self.section == "bri" else (self.bri,))
            for w in hidden:
                w.set_no_show_all(True)
                w.hide()
            if self.section in ("in", "bri"):
                self.vol.set_no_show_all(True)
                self.vol.hide()
        self.render()
        GLib.idle_add(lambda: (self.refresh(), False)[1])  # the full snapshot, off the first paint
        GLib.timeout_add(700, self.pulse)

    # ---- actions ----
    def fire(self, fn, *args):
        self.be.bg(lambda: self.be.do(fn, *args), lambda _r: self.refresh_soon())

    def refresh_soon(self, ms=500):
        if getattr(self, "_soon", 0):
            return
        self._soon = GLib.timeout_add(ms, self.refresh)

    def refresh(self):
        self._soon = 0
        self.be.bg(self.be.snapshot, self.on_snap)
        return False

    def on_snap(self, snap):
        if snap is not None and self.alive:
            if not self.be.dry:
                globals()["LAST_SNAP"] = snap
            if snap.profile and snap.profile != self.state.get("profile") and self.persist:
                self.state["profile"] = snap.profile  # shown at once on the next open
                save_state(self.state)
            if time.monotonic() < self.hold_awake:  # a poll that raced the toggle must not flip the tile back
                snap.awake = self.snap.awake
            self.snap = snap
            self.render()

    def on_vol(self, v):
        if self.snap.sink:
            self.snap.sink.pct = round(v * 100)
        self.vol_push.push(v)
        self.render_vol()

    def on_vol_mute(self):
        if self.snap.sink:
            self.snap.sink.muted = not self.snap.sink.muted
        self.fire(audio.toggle_mute, audio.SINK)
        self.render_vol()

    def on_bri(self, v):
        if self.snap.brightness:
            self.snap.brightness.pct = max(0, round(v * 100))
        self.bri_push.push(v)

    def on_mic(self, v):
        if self.snap.source:
            self.snap.source.pct = round(v * 100)
        self.mic_push.push(v)
        self.rows["mic"].set_value(self.mic_text())

    def on_mic_mute(self):
        if self.snap.source:
            self.snap.source.muted = not self.snap.source.muted
        self.fire(audio.toggle_mute, audio.SOURCE)
        self.render()

    def launch(self, argv):
        self.close()
        self.be.spawn(argv, delay=0.3)

    # ---- system card: network name + IP, then CPU / temperature / memory / disk ----
    def build_system(self):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.get_style_context().add_class("rows")
        net_btn = Gtk.Button()
        net_btn.set_relief(Gtk.ReliefStyle.NONE)
        net_btn.get_style_context().add_class("row-head")
        hb = Gtk.Box(spacing=12)
        self.sys_net_img = icon_image("wifi-high", 22, LIGHT)
        self.sys_net = label("", "row-title")
        self.sys_ip = label("", "row-value", xalign=1.0)
        hb.pack_start(self.sys_net_img, False, False, 0)
        hb.pack_start(self.sys_net, False, False, 0)
        hb.pack_start(self.sys_ip, True, True, 0)
        net_btn.add(hb)
        net_btn.connect("clicked", lambda *_: self.copy_ip())
        card.pack_start(net_btn, False, False, 0)
        sep = Gtk.Separator()
        sep.get_style_context().add_class("row-sep")
        card.pack_start(sep, False, False, 0)
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.get_style_context().add_class("stat-grid")
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=4)
        self.stat_vals = {}
        for i, (kid, icon, cap) in enumerate((("cpu", "cpu", "CPU"), ("temp", "thermometer-simple", "TEMP"),
                                              ("mem", "memory", "MEM"), ("disk", "hard-drives", "DISK"))):
            grid.attach(icon_image(icon, 20, DIM), i, 0, 1, 1)
            v = label("", "stat-val", xalign=0.5, ellipsize=False)
            self.stat_vals[kid] = v
            grid.attach(v, i, 1, 1, 1)
            grid.attach(label(cap, "stat-cap", xalign=0.5), i, 2, 1, 1)
        btn.add(grid)
        btn.connect("clicked", lambda *_: self.launch(["alacritty", "--class", "float-tool", "-e", "btop"]))
        card.pack_start(btn, False, False, 0)
        self.sys_tip = btn
        self.pack_start(card, False, False, 0)
        rule = Gtk.Separator()
        rule.get_style_context().add_class("row-sep")
        self.pack_start(rule, False, False, 0)
        self.sys_widgets = (card, rule)

    def copy_ip(self):
        if self.snap.ip:
            self.be.spawn(["sh", "-c", 'printf %s "$1" | wl-copy && notify-send -t 2000 "IP copied" "$1"', "sh", self.snap.ip])

    def render_system(self):
        s = self.snap
        on = bool(s.wifi_on) and bool(s.ssid)
        self.sys_net.set_text(s.ssid if on else "Not connected" if s.wifi_on is not None else "Network")
        self.sys_ip.set_text(s.ip if on else "")
        set_icon(self.sys_net_img, "wifi-high" if on else "wifi-slash", 22, LIGHT)
        st = s.stats
        if not st:
            return
        text = {"cpu": f"{st.cpu}%", "temp": f"{st.temp}°C" if st.temp is not None else "n/a",
                "mem": f"{st.mem_used:.1f}G", "disk": f"{st.disk_used:.0f}G"}
        for kid, w in self.stat_vals.items():
            w.set_text(text[kid])
            ctx = w.get_style_context()
            for c in ("warn", "crit"):
                ctx.remove_class(c)
            lv = stats.level(kid, st)
            if lv:
                ctx.add_class(lv)
        self.sys_tip.set_tooltip_text(f"Load {st.load}   Memory {st.mem_used:.1f} of {st.mem_total:.1f} GB   "
                                      f"Disk {st.disk_used:.0f} of {st.disk_total:.0f} GB   Up {st.uptime}\nTap: open btop")

    # ---- tiles ----
    def build_tiles(self):
        self.grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        self.tiles = {}
        defs = [("wifi", self.t_wifi), ("bt", self.t_bt), ("night", self.t_night), ("awake", self.t_awake),
                ("dnd", self.t_dnd), ("mic", self.on_mic_mute), ("shot", self.t_shot), ("rec", self.t_rec)]
        for tid, cb in defs:
            self.tiles[tid] = Tile(tid, cb)
        self.pack_start(self.grid, False, False, 0)

    def t_wifi(self):
        self.snap.wifi_on = not self.snap.wifi_on
        self.fire(net.set_radio, self.snap.wifi_on)
        self.render()

    def t_bt(self):
        self.snap.bt_on = not self.snap.bt_on
        self.fire(bt.set_powered, self.snap.bt_on)
        self.render()

    def t_night(self):
        self.snap.night = None if self.snap.night else 4000
        self.fire(power.toggle_night)
        self.render()

    def t_awake(self):
        now = time.monotonic()
        if now - self.awake_tap < 0.4:  # debounce: a double tap must not toggle twice
            return
        self.awake_tap = now
        self.snap.awake = not self.snap.awake
        self.hold_awake = now + 2.0  # keep the tapped state on screen while the change settles
        self.fire(power.toggle_awake)
        self.render()

    def t_dnd(self):
        if self.snap.dnd and self.snap.timer_until:
            self.snap.dnd, self.snap.timer_until = False, None
            self.fire(power.set_timer, None)
        else:
            self.snap.dnd = not self.snap.dnd
            self.fire(power.toggle_dnd)
        self.render()

    def t_shot(self):
        self.launch([os.path.join(SCRIPTS, "screenshot"), "-s"])

    def t_rec(self):
        self.launch([os.path.join(SCRIPTS, "record.sh")])

    def render_tiles(self):
        s = self.snap
        t = self.tiles
        t["wifi"].set_state(bool(s.wifi_on), "wifi-high" if s.wifi_on else "wifi-slash",
                            (s.ssid or "Wi-Fi") if s.wifi_on else "Wi-Fi")
        t["bt"].set_state(bool(s.bt_on), "bluetooth" if s.bt_on else "bluetooth-slash",
                          (s.bt_name or "Bluetooth") if s.bt_on else "Bluetooth")
        t["night"].set_state(bool(s.night), "moon-stars", "Night")
        t["awake"].set_state(s.awake, "coffee", "Caffeine")
        t["dnd"].set_state(bool(s.dnd), "bell-slash" if s.dnd else "bell", "DND", enabled=s.dnd is not None)
        muted = bool(s.source and s.source.muted)
        t["mic"].set_state(muted, "microphone-slash" if muted else "microphone", "Muted" if muted else "Mic", enabled=s.source is not None)
        t["shot"].set_state(False, "camera", "Capture")
        t["rec"].set_state(s.recording, "record", "Stop" if s.recording else "Record")
        show = {"wifi": s.wifi_on is not None, "bt": s.bt_on is not None}
        order = [k for k in t if show.get(k, True)]
        if order != getattr(self, "_tile_order", None):
            for tile in t.values():
                if tile.get_parent():
                    self.grid.remove(tile)
            for i, k in enumerate(order):
                self.grid.attach(t[k], i % 4, i // 4, 1, 1)
                t[k].show_all()
            self._tile_order = order

    # ---- rows ----
    def build_rows(self):
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.card.get_style_context().add_class("rows")
        for rid, icon, title in ROWS:
            row = Row(rid, icon, title, self.on_row_toggle)
            self.rows[rid] = row
            self.card.pack_start(row, False, False, 0)
        self.pack_start(self.card, False, False, 0)
        r = self.rows
        self.mic_slider = Slider("microphone", self.on_mic, self.on_mic_mute, "Mic level")
        if self.section == "in":  # the popover shows the mic slider on top, above the Input device list
            self.pack_start(self.mic_slider, False, False, 0)
            self.reorder_child(self.mic_slider, 0)
        else:
            r["mic"].body.pack_start(self.mic_slider, False, False, 0)
        self.apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        r["apps"].body.pack_start(self.apps_box, False, False, 0)
        self.app_sliders = {}
        # wifi / bluetooth bodies: a list, a status line, a footer
        self.wifi_list = scroller()
        self.wifi_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.wifi_list.add(self.wifi_inner)
        self.wifi_inner.scroller = self.wifi_list
        self.wifi_status = label("", "status")
        self.wifi_ip = label("", "status")
        r["wifi"].body.pack_start(self.wifi_list, False, False, 0)
        r["wifi"].body.pack_start(self.wifi_status, False, False, 0)
        r["wifi"].body.pack_start(self.wifi_ip, False, False, 0)
        self.bt_list = scroller()
        self.bt_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.bt_list.add(self.bt_inner)
        self.bt_inner.scroller = self.bt_list
        self.bt_status = label("", "status")
        r["bt"].body.pack_start(self.bt_list, False, False, 0)
        r["bt"].body.pack_start(self.bt_status, False, False, 0)
        # battery body
        self.batt_img = Gtk.Image()
        self.batt_pct = label("", "batt-pct")
        self.batt_time = label("", "row-value", ellipsize=False)
        self.batt_lines = label("", "opt-sub", ellipsize=False)
        self.batt_lines.set_line_wrap(True)
        hb = Gtk.Box(spacing=14)
        hb.set_margin_start(10)
        for w in (self.batt_lines, self.wifi_ip):
            w.set_margin_start(10)
        hb.pack_start(self.batt_img, False, False, 0)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        col.pack_start(self.batt_pct, False, False, 0)
        col.pack_start(self.batt_time, False, False, 0)
        hb.pack_start(col, False, False, 0)
        r["battery"].body.pack_start(hb, False, False, 0)
        r["battery"].body.pack_start(self.batt_lines, False, False, 0)

    def on_row_toggle(self, row, opened, save=True):
        o = set(self.state.get("open", []))
        (o.add if opened else o.discard)(row.rid)
        self.state["open"] = [rid for rid, _i, _t in ROWS if rid in o]
        if save and self.persist:
            save_state(self.state)
        if opened:
            if row.rid == "wifi":
                self.load_wifi()
            elif row.rid == "bt":
                self.load_bt()
            self.render_bodies()

    def set_options(self, rid, items, box=None):
        """Rebuild an option body only when its content changed, so keyboard focus survives refreshes."""
        key = tuple((i[0], i[1]) for i in items)
        if self.sig.get(rid) == key:
            return
        self.sig[rid] = key
        box = box or self.rows[rid].body
        clear(box)
        for text, selected, icon, cb in items:
            box.pack_start(option(text, selected, icon, on_click=cb), False, False, 0)
        box.show_all()
        sw = getattr(box, "scroller", None)
        if sw is not None:  # a scrolled window in a revealer does not size itself: tell it the list height
            sw.set_min_content_height(min(250, box.get_preferred_height()[1]))

    def render_bodies(self):
        s, r = self.snap, self.rows
        if r["out"].opened:
            self.set_options("out", [(d.desc, d.default, None, lambda d=d: self.pick_dev("sink", d)) for d in s.sinks])
        if r["in"].opened:
            self.set_options("in", [(d.desc, d.default, None, lambda d=d: self.pick_dev("source", d)) for d in s.sources])
        if r["profile"].opened:
            self.set_options("profile", [(lbl, s.profile == key, ic, lambda k=key: self.pick_profile(k))
                                         for key, lbl, ic in power.PROFILES])
        if r["dnd"].opened:
            self.set_options("dnd", [(lbl, secs is None and not s.dnd, None, lambda x=secs: self.pick_timer(x))
                                     for lbl, secs in power.timer_options()])
        if r["night"].opened:
            cur = power.night_label(s.night)
            items = [(lbl, cur == lbl, None, lambda t=t: self.pick_night(t)) for t, lbl in power.NIGHT_TEMPS]
            items.append(("Off", s.night is None, None, lambda: self.pick_night(None)))
            self.set_options("night", items)
        if r["kbd"].opened and s.kbd:
            self.set_options("kbd", [(lbl, s.kbd.cur == lv, None, lambda lv=lv: self.pick_kbd(lv))
                                     for lbl, lv in self.kbd_levels()])
        if (r["mic"].opened or self.section == "in") and s.source:
            self.mic_slider.set_value(min(1.0, s.source.pct / 100))
            self.mic_slider.set_look("microphone-slash" if s.source.muted else "microphone", s.source.muted)
        if r["apps"].opened:
            self.render_apps()
        if r["battery"].opened:
            self.render_battery()

    def kbd_levels(self):
        mx = self.snap.kbd.max
        mid = [("Low", lv) for lv in (1,)] if mx >= 2 else []
        return [("Off", 0)] + mid + [("High", mx)]

    def pick_dev(self, kind, dev):
        for d in (self.snap.sinks if kind == "sink" else self.snap.sources):
            d.default = d.name == dev.name
        self.fire(audio.set_default, kind, dev.name)
        self.render()

    def pick_profile(self, key):
        self.snap.profile = key
        self.fire(power.set_profile, key)
        self.render()

    def pick_timer(self, secs):
        self.snap.dnd = secs is not None
        self.snap.timer_until = None
        self.fire(power.set_timer, secs)
        self.render()
        self.refresh_soon(900)

    def pick_night(self, temp):
        self.snap.night = temp
        self.fire(power.set_night, temp)
        self.render()

    def pick_kbd(self, lv):
        self.snap.kbd.cur = lv
        self.fire(power.set_kbd, lv)
        self.render()

    # wifi
    def load_wifi(self):
        say(self.wifi_status, "Scanning...")
        self.be.bg(self.be.wifi_networks, self.fill_wifi)

    def fill_wifi(self, res):
        nets, self.known = res if res else ([], set())
        say(self.wifi_status, self.wifi_err or ("" if nets else "No networks found"), bool(self.wifi_err))
        self.sig.pop("wifi", None)
        self.set_options("wifi", [(f"{n.ssid}", n.in_use, "wifi-high", lambda n=n: self.pick_wifi(n)) for n in nets],
                         self.wifi_inner)

    def pick_wifi(self, n):
        self.wifi_err = ""
        say(self.wifi_status, f"Connecting to {n.ssid}...")

        def done(err):
            self.wifi_err = err or ""
            say(self.wifi_status, self.wifi_err, bool(err))
            if not err:
                self.load_wifi()
                self.refresh_soon()
        self.be.bg(lambda: self.be.do(net.connect, n, self.known), done)

    def render_wifi_footer(self):
        say(self.wifi_ip, f"IP address {self.snap.ip}" if self.snap.ip else "")

    # bluetooth
    def load_bt(self):
        if not self.snap.bt_on:
            clear(self.bt_inner)
            self.bt_list.set_min_content_height(0)
            self.sig.pop("bt", None)
            say(self.bt_status, "Bluetooth is off")
            return
        say(self.bt_status, "Looking for devices...")
        self.be.bg(self.be.bt_devices, self.fill_bt)

    def fill_bt(self, devs):
        devs = devs or []
        say(self.bt_status, self.bt_err or ("" if devs else "No paired devices"), bool(self.bt_err))
        self.sig.pop("bt", None)
        self.set_options("bt", [(d.name, d.connected, "bluetooth", lambda d=d: self.pick_bt(d)) for d in devs], self.bt_inner)

    def pick_bt(self, d):
        self.bt_err = ""
        say(self.bt_status, ("Disconnecting " if d.connected else "Connecting to ") + d.name + "...")

        def done(err):
            self.bt_err = err or ""
            say(self.bt_status, self.bt_err, bool(err))
            if not err:
                self.load_bt()
                self.refresh_soon()
        self.be.bg(lambda: self.be.do(bt.toggle_connection, d), done)

    # app volume
    def render_apps(self):
        streams = self.snap.streams
        ids = tuple((x.index, x.app) for x in streams)
        if self.sig.get("apps") != ids:
            self.sig["apps"] = ids
            clear(self.apps_box)
            self.app_sliders = {}
            if not streams:
                self.apps_box.pack_start(label("Nothing is playing", "opt-sub"), False, False, 0)
            for x in streams:
                self.apps_box.pack_start(label(x.app + (f" - {x.title}" if x.title else ""), "app-name"), False, False, 0)
                sl = Slider("speaker-high", None, None, x.app)
                push = Latest(self.be, lambda v, i=x.index: audio.set_stream_volume(i, v * 100))
                sl.on_change = lambda v, push=push: push.push(v)
                self.apps_box.pack_start(sl, False, False, 0)
                self.app_sliders[x.index] = sl
            self.apps_box.show_all()
        for x in streams:
            sl = self.app_sliders.get(x.index)
            if sl:
                sl.set_value(min(1.0, x.pct / 100))
                sl.set_look("speaker-slash" if x.muted else "speaker-high", x.muted)

    # battery
    def render_battery(self):
        b = self.snap.battery
        if not b:
            return
        surf = icons.battery(b.pct, b.state, self.pulse_frame if b.state == "charging" else 0, 56, self.get_scale_factor())
        if surf is not None:
            self.batt_img.set_from_surface(surf)
        else:
            set_icon(self.batt_img, "battery-charging" if b.state == "charging" else "battery-low" if b.pct <= 20 else "battery-full", 40, LIGHT)
        self.batt_pct.set_text(f"{b.pct}%")
        self.batt_time.set_text(battery.time_text(b))
        lines = []
        if b.health is not None:
            lines.append(f"Health {b.health}% of design capacity")
        if b.cycles is not None:
            lines.append(f"{b.cycles} charge cycles")
        lines.append(battery.NOTE)
        self.batt_lines.set_text("\n".join(lines))

    def pulse(self):
        if not self.alive:
            return False
        b = self.snap.battery
        if b and b.state == "charging" and self.rows["battery"].opened and self.rows["battery"].get_mapped():
            self.pulse_frame ^= 1
            self.render_battery()
        return True

    # ---- headers ----
    def mic_text(self):
        s = self.snap.source
        return "Muted" if s and s.muted else f"{s.pct}%" if s else ""

    def render_rows(self):
        s, r = self.snap, self.rows
        default = lambda ds: next((d.desc for d in ds if d.default), ds[0].desc if ds else "")  # noqa: E731
        r["out"].set_value(default(s.sinks))
        r["in"].set_value(default(s.sources))
        r["wifi"].set_value((s.ssid or "Not connected") if s.wifi_on else "Off")
        r["bt"].set_value((s.bt_name or "On") if s.bt_on else "Off")
        r["profile"].set_value(next((lbl for key, lbl, _i in power.PROFILES if key == s.profile), ""))
        until = s.timer_until
        r["dnd"].set_value(f"Until {until:%H:%M}" if s.dnd and until else "On" if s.dnd else "Off")
        r["dnd"].set_icon("bell-slash" if s.dnd else "bell")
        r["night"].set_value(power.night_label(s.night))
        r["mic"].set_value(self.mic_text())
        r["mic"].set_icon("microphone-slash" if s.source and s.source.muted else "sliders-horizontal")
        if s.kbd:
            r["kbd"].set_value(dict((lv, lbl) for lbl, lv in self.kbd_levels()).get(s.kbd.cur, "On"))
        n = len(s.streams)
        r["apps"].set_value(f"{n} playing" if n else "None")
        if s.battery:
            r["battery"].set_value(f"{s.battery.pct}%")
        vis = {"out": bool(s.sinks), "in": bool(s.sources), "wifi": s.wifi_on is not None, "bt": s.bt_on is not None,
               "profile": s.profile is not None, "dnd": s.dnd is not None, "night": True, "mic": s.source is not None,
               "kbd": s.kbd is not None, "apps": True, "battery": s.battery is not None}
        if not self.section:  # sound lives on the bar (speaker and mic icons open their own popovers)
            vis.update({rid: False for rid in SOUND_ROWS})
        vis = section_visible(vis, self.section)
        first = True
        for rid, _i, _t in ROWS:
            r[rid].set_visible(vis[rid])
            r[rid].sep.set_visible(vis[rid] and not first)
            first = first and not vis[rid]
        self.render_wifi_footer()

    def render_vol(self):
        s = self.snap
        self.vol.set_visible(s.sink is not None and self.section in (None, "out"))
        if s.sink:
            self.vol.set_value(min(1.0, s.sink.pct / 100))
            self.vol.set_look(vol_icon(s.sink), s.sink.muted)
        self.bri.set_visible(s.brightness is not None and self.section in (None, "bri"))
        if s.brightness:
            self.bri.set_value(s.brightness.pct / 100)

    def render(self):
        self.render_vol()
        self.render_tiles()
        self.render_system()
        self.render_rows()
        self.render_bodies()
