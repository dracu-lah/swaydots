"""The Bluetooth body: paired devices with a type icon and battery %, a Scan button with 'Other devices' to pair, Forget,
the High quality / Headset choice for a connected headphone, and the pairing prompt (PIN, passkey, confirm) our own agent shows
inside the panel. Used by the Bluetooth card in the panel and by the Bluetooth popover."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import bluez  # noqa: E402
from widgets import ConfirmButton, chip, clear, label, list_row, text_entry  # noqa: E402

GUARD_US = 600_000  # a question ignores 'yes' for its first 0.6 s
MAX_OTHERS = 6  # the nearest unpaired devices
SCAN_SECONDS = 30
POLL_MS = 2000


def say(lbl, text, err=False):
    lbl.set_text(text)
    lbl.set_no_show_all(True)
    lbl.set_visible(bool(text))
    ctx = lbl.get_style_context()
    (ctx.add_class if err else ctx.remove_class)("err")


def sub_text(d):
    """The second line of a device row."""
    if d.connected:
        return "Connected" + (f"  ·  {d.battery}%" if d.battery is not None else "")
    if d.paired:
        return "Paired" + (f"  ·  {d.battery}%" if d.battery is not None else "")
    return "Tap to pair"


class BtBody(Gtk.Box):
    def __init__(self, backend, on_changed=lambda: None, reveal=None, listen=True):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.be, self.on_changed, self.reveal = backend, on_changed, reveal
        self.on = None            # the radio: True / False / None (no hardware)
        self.devs, self.profiles = [], {}
        self.scanning, self.scan_left, self.timer = False, 0, 0
        self.busy = False
        self.alive = True
        self.connect("destroy", self.on_destroy)
        self.prompt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.prompt.get_style_context().add_class("form")
        self.prompt.set_no_show_all(True)
        self.inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)  # a plain box: a scroller inside the card's revealer clips
        self.status = label("", "status")
        self.scan_btn = chip("Scan for devices", self.toggle_scan, icon="magnifying-glass")
        self.bar = Gtk.Box()
        self.bar.get_style_context().add_class("form-actions")
        self.bar.set_margin_start(10)
        self.bar.pack_start(self.scan_btn, False, False, 0)
        for w in (self.prompt, self.inner, self.status, self.bar):
            self.pack_start(w, False, False, 0)
        self.agent = None
        if listen and not getattr(backend, "dry", False):
            self.agent = bluez.ensure_agent()
            if self.agent:
                self.agent.attach(self.on_request)
                if self.agent.pending:
                    self.on_request(self.agent.pending)

    def on_destroy(self, *_):
        self.alive = False
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.scanning:
            self.be.bg(lambda: self.be.bt_scan(False))
        if self.agent:
            self.agent.detach(self.on_request)

    # ---- radio state and data ----
    def set_on(self, on):
        if on == self.on:
            return
        self.on = on
        self.bar.set_visible(bool(on))
        if not on and self.scanning:
            self.stop_scan()
        if self.alive and (on is False):
            self.devs = []
            self.rebuild()
            say(self.status, "Bluetooth is off")

    def load(self):
        if self.on is False:
            say(self.status, "Bluetooth is off")
            clear(self.inner)
            return
        if not self.devs:
            say(self.status, "Looking for devices...")
        self.be.bg(self.be.bt_devices, self.fill)

    def fill(self, devs):
        if not self.alive:
            return
        self.devs = devs or []
        say(self.status, "" if self.devs else "No devices yet, tap Scan", False)
        self.rebuild()
        for d in self.devs:  # the sound profile of each connected audio device
            if d.connected and bluez.is_audio(d.icon) and d.mac not in self.profiles:
                self.profiles[d.mac] = None
                self.be.bg(lambda m=d.mac: self.be.bt_profiles(m), lambda r, m=d.mac: self.got_profiles(m, r))

    def got_profiles(self, mac, res):
        if self.alive and res and res[2]:
            self.profiles[mac] = res
            self.rebuild()

    # ---- list ----
    def header(self, text):
        h = label(text, "section-h")
        h.set_margin_start(10)
        return h

    def rebuild(self):
        clear(self.inner)
        paired = [d for d in self.devs if d.paired]
        others = [d for d in self.devs if not d.paired and d.named][:MAX_OTHERS] if (self.scanning or self.scan_left) else []
        if paired and others:
            self.inner.pack_start(self.header("Paired devices"), False, False, 0)
        for d in paired:
            actions = [ConfirmButton("x", f"Forget {d.name}", "Forget?", lambda d=d: self.forget(d))]
            self.inner.pack_start(list_row(bluez.phosphor_icon(d.icon), d.name, sub_text(d), selected=d.connected,
                                           on_click=lambda d=d: self.toggle(d), actions=actions), False, False, 0)
            prof = self.profiles.get(d.mac)
            if d.connected and prof:
                self.inner.pack_start(self.profile_row(d, prof), False, False, 0)
        if others:
            self.inner.pack_start(self.header("Other devices"), False, False, 0)
            for d in others:
                self.inner.pack_start(list_row(bluez.phosphor_icon(d.icon), d.name, sub_text(d),
                                               on_click=lambda d=d: self.pair(d)), False, False, 0)
        self.inner.show_all()

    def profile_row(self, d, prof):
        card, active, opts = prof
        row = Gtk.Box(spacing=6)
        row.get_style_context().add_class("form")
        row.pack_start(label("Sound", "opt-sub"), False, False, 6)
        for lbl, profile in opts.items():
            row.pack_start(chip(lbl, lambda c=card, p=profile, lb=lbl, m=d.mac: self.set_profile(m, c, p, lb), primary=(lbl == active)),
                           False, False, 0)
        return row

    # ---- actions ----
    def set_profile(self, mac, card, profile, lbl):
        say(self.status, f"Switching to {lbl}...")

        def done(err):
            if not self.alive:
                return
            say(self.status, err, bool(err))
            self.profiles.pop(mac, None)
            self.load()
        self.be.bg(lambda: self.be.bt_set_profile(card, profile), done)

    def toggle(self, d):
        say(self.status, ("Disconnecting " if d.connected else "Connecting to ") + d.name + "...")

        def done(err):
            if not self.alive:
                return
            say(self.status, err or "", bool(err))
            self.load()
            self.on_changed()
        self.be.bg(lambda: self.be.bt_toggle(d), done)

    def pair(self, d):
        if self.busy:
            return
        self.busy = True
        self.stop_scan(keep_list=True)
        say(self.status, f"Pairing with {d.name}...")

        def done(err):
            self.busy = False
            if not self.alive:
                return
            self.set_pending_done()
            say(self.status, err or "", bool(err))
            self.scan_left = 0
            self.load()
            self.on_changed()
        self.be.bg(lambda: self.be.bt_pair(d), done)

    def forget(self, d):
        say(self.status, f"Forgetting {d.name}...")

        def done(err):
            if not self.alive:
                return
            say(self.status, err or "", bool(err))
            self.profiles.pop(d.mac, None)
            self.load()
            self.on_changed()
        self.be.bg(lambda: self.be.bt_forget(d), done)

    # ---- scanning ----
    def toggle_scan(self):
        if self.scanning:
            self.stop_scan()
        else:
            self.start_scan()

    def set_scan_label(self):
        for c in self.scan_btn.get_children():
            self.scan_btn.remove(c)
        hb = Gtk.Box(spacing=6)
        hb.pack_start(label("Stop scanning" if self.scanning else "Scan for devices", ellipsize=False), False, False, 0)
        self.scan_btn.add(hb)
        self.scan_btn.show_all()

    def start_scan(self):
        self.scanning, self.scan_left = True, SCAN_SECONDS * 1000 // POLL_MS
        self.set_scan_label()
        say(self.status, "Scanning... put the device in pairing mode")
        self.be.bg(lambda: self.be.bt_scan(True))
        self.timer = GLib.timeout_add(POLL_MS, self.tick)

    def tick(self):
        if not self.alive or not self.scanning:
            return False
        self.scan_left -= 1
        if self.scan_left <= 0:
            self.stop_scan(keep_list=True)
            return False
        self.be.bg(self.be.bt_devices, self.fill_quiet)
        return True

    def fill_quiet(self, devs):
        if self.alive and self.scanning:
            self.devs = devs or []
            self.rebuild()

    def stop_scan(self, keep_list=False):
        was = self.scanning
        self.scanning = False
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.alive:
            self.set_scan_label()
            if was:
                self.be.bg(lambda: self.be.bt_scan(False))
                if not keep_list:
                    self.scan_left = 0
                say(self.status, "")
                self.rebuild()

    # ---- the pairing agent's questions ----
    def on_request(self, req):
        if not self.alive:
            return
        clear(self.prompt)
        if req is None:
            self.prompt.hide()
            return
        if self.reveal:
            self.reveal()
        name = req.name
        shown = GLib.get_monotonic_time()
        mine = self.busy  # a pairing the user started here; a request from the other end must not grab the keyboard

        def answer(value=None, ok=True):
            if ok and GLib.get_monotonic_time() - shown < GUARD_US:
                return  # an Enter or click that was already on its way when the question appeared
            (req.accept(value) if ok else req.reject())
            if self.agent:
                self.agent.set_pending(None)

        def text(s, cls="opt-text"):
            lb = label(s, cls, ellipsize=False)
            lb.set_line_wrap(True)
            lb.set_xalign(0.0)
            self.prompt.pack_start(lb, False, False, 0)

        buttons = Gtk.Box(spacing=6)
        if req.kind == "confirm":
            text(f"Pair with {name}?")
            text(req.code, "pair-code")
            text("Check that the same code is on the device.", "opt-sub")
            buttons.pack_start(chip("Pair", lambda: answer(), primary=True), False, False, 0)
            buttons.pack_start(chip("Cancel", lambda: answer(ok=False)), False, False, 0)
        elif req.kind in ("pin", "passkey"):
            text(f"Enter the {'PIN' if req.kind == 'pin' else 'passkey'} for {name}")
            text("Many devices use 0000 or 1234." if req.kind == "pin" else "It is shown on the device.", "opt-sub")
            entry = text_entry("0000" if req.kind == "pin" else "6 digits", lambda: answer(entry.get_text()))
            entry.set_max_length(16 if req.kind == "pin" else 6)
            self.prompt.pack_start(entry, False, False, 0)
            buttons.pack_start(chip("OK", lambda: answer(entry.get_text()), primary=True), False, False, 0)
            buttons.pack_start(chip("Cancel", lambda: answer(ok=False)), False, False, 0)
            if mine:
                GLib.idle_add(entry.grab_focus)
        elif req.kind == "authorize":
            text(f"{name} wants to connect")
            buttons.pack_start(chip("Allow", lambda: answer(), primary=True), False, False, 0)
            buttons.pack_start(chip("Deny", lambda: answer(ok=False)), False, False, 0)
        else:  # show-pin / show-passkey: type this on the device
            text(f"Type this code on {name}")
            text(req.code, "pair-code")
        if len(buttons.get_children()):
            self.prompt.pack_start(buttons, False, False, 0)
        self.prompt.set_no_show_all(False)
        self.prompt.show_all()

    def set_pending_done(self):
        """Pairing finished or failed: drop a code that was only displayed."""
        if self.agent and self.agent.pending and self.agent.pending.kind.startswith("show"):
            self.agent.set_pending(None)

    # ---- screenshots only ----
    def act(self, name):
        if name == "scan":
            self.scanning, self.scan_left = True, 3
            self.set_scan_label()
            self.rebuild()
        elif name in ("confirm", "pin", "passkey", "authorize", "show"):
            kind = {"show": "show-passkey"}.get(name, name)
            self.on_request(bluez.Request(kind, "/d/4", "Pixel 8", "123456"))
