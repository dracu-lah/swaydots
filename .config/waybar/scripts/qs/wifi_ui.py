"""The Wi-Fi body: networks with signal bars and a lock, an inline password box for new secured networks, Forget for saved
ones, Rescan, and 'Join other network' for hidden ones. Used by the Wi-Fi card in the panel and by the Wi-Fi popover."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import net  # noqa: E402
from widgets import ConfirmButton, chip, clear, label, list_row, secret_entry, text_entry  # noqa: E402

MAX_ROWS = 8  # the strongest networks; the rest are one Rescan or Network settings away


def say(lbl, text, err=False):
    lbl.set_text(text)
    lbl.set_no_show_all(True)
    lbl.set_visible(bool(text))
    ctx = lbl.get_style_context()
    (ctx.add_class if err else ctx.remove_class)("err")


def connected_line(ip):
    return f"Connected  ·  {ip}" if ip else "Connected"


class WifiBody(Gtk.Box):
    def __init__(self, backend, on_changed=lambda: None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.be, self.on_changed = backend, on_changed
        self.nets, self.known = [], set()
        self.joining = None      # ssid whose password box is open
        self.hidden_open = False
        self.busy = False
        self.err = ""
        self.alive = True
        self.connect("destroy", lambda *_: setattr(self, "alive", False))
        self.inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)  # a plain box: a scroller inside the card's revealer clips
        self.status = label("", "status")
        self.addr = ""  # the IP of the connected network, shown on its row
        self.hidden_form = self.build_hidden_form()
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("form-actions")
        bar.set_margin_start(10)
        bar.pack_start(chip("Rescan", self.load, icon="arrow-clockwise"), False, False, 0)
        bar.pack_start(chip("Join other network", self.toggle_hidden, icon="plus"), False, False, 0)
        for w in (self.inner, self.status, bar, self.hidden_form):
            self.pack_start(w, False, False, 0)
        self.hidden_form.set_no_show_all(True)

    # ---- data ----
    def load(self):
        if not self.busy:
            say(self.status, "Scanning...")
        self.be.bg(self.be.wifi_networks, self.fill)

    def fill(self, res):
        if not self.alive:
            return
        self.nets, self.known = res if res else ([], set())
        more = len(self.nets) - MAX_ROWS
        say(self.status, self.err or ("No networks found" if not self.nets else f"{more} weaker networks not shown" if more > 0 else ""),
            bool(self.err))
        self.rebuild()

    def set_ip(self, ip):
        ip = ip or ""
        if ip != self.addr:
            self.addr = ip
            if self.nets:
                self.rebuild()

    # ---- list ----
    def rebuild(self):
        clear(self.inner)
        shown = self.nets[:MAX_ROWS]
        for n in shown:
            saved = n.ssid in self.known
            sub = connected_line(self.addr) if n.in_use else "Saved" if saved else "Secured" if n.secure else "Open"
            actions = [ConfirmButton("x", f"Forget {n.ssid}", "Forget?", lambda n=n: self.forget(n))] if saved else []
            row = list_row(net.signal_icon(n.signal), n.ssid, sub, selected=n.in_use, on_click=lambda n=n: self.pick(n),
                           trail="lock-simple" if n.secure else None, actions=actions)
            self.inner.pack_start(row, False, False, 0)
            if self.joining == n.ssid:
                self.inner.pack_start(self.password_form(n), False, False, 0)
        self.inner.show_all()

    def password_form(self, n):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.get_style_context().add_class("form")
        pw_box, entry = secret_entry("Password", lambda: self.join(n, entry.get_text()))
        actions = Gtk.Box(spacing=6)
        actions.pack_start(chip("Join", lambda: self.join(n, entry.get_text()), primary=True), False, False, 0)
        actions.pack_start(chip("Cancel", self.cancel), False, False, 0)
        box.pack_start(pw_box, False, False, 0)
        box.pack_start(actions, False, False, 0)
        entry.grab_focus()
        box.entry = entry
        self._entry = entry
        return box

    # ---- actions ----
    def pick(self, n):
        self.err = ""
        if n.in_use:
            return
        if n.secure and n.ssid not in self.known:  # a new secured network: ask for the password right here
            self.joining = n.ssid
            say(self.status, "")
            self.rebuild()
            self._entry.grab_focus()
            return
        self.joining = None
        self.run_connect(n, None, False)

    def cancel(self):
        self.joining = None
        self.rebuild()

    def join(self, n, password):
        if not password:
            say(self.status, "Type the password first", True)
            return
        self.run_connect(n, password, False)

    def run_connect(self, n, password, hidden):
        self.busy = True
        say(self.status, f"Connecting to {n.ssid}...")

        def done(err):
            self.busy = False
            if not self.alive:
                return
            self.err = err or ""
            say(self.status, self.err, bool(err))
            if not err:
                self.joining = None
                self.close_hidden()
                self.load()
                self.on_changed()
        self.be.bg(lambda: self.be.do(net.connect, n, self.known, password, hidden), done)

    def forget(self, n):
        say(self.status, f"Forgetting {n.ssid}...")

        def done(err):
            if not self.alive:
                return
            self.err = err or ""
            say(self.status, self.err, bool(err))
            self.load()
            self.on_changed()
        self.be.bg(lambda: self.be.do(net.forget, n.ssid), done)

    # ---- hidden network ----
    def build_hidden_form(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.get_style_context().add_class("form")
        self.h_ssid = text_entry("Network name", lambda: self.h_pw.grab_focus())
        pw_box, self.h_pw = secret_entry("Password (leave empty for an open network)", self.join_hidden)
        actions = Gtk.Box(spacing=6)
        actions.pack_start(chip("Join", self.join_hidden, primary=True), False, False, 0)
        actions.pack_start(chip("Cancel", self.close_hidden), False, False, 0)
        for w in (self.h_ssid, pw_box, actions):
            box.pack_start(w, False, False, 0)
        return box

    def toggle_hidden(self):
        self.hidden_open = not self.hidden_open
        self.hidden_form.set_no_show_all(False)
        if self.hidden_open:
            self.hidden_form.show_all()
            self.h_ssid.grab_focus()
        else:
            self.hidden_form.hide()

    def close_hidden(self):
        self.hidden_open = False
        self.hidden_form.hide()
        self.h_ssid.set_text("")
        self.h_pw.set_text("")

    def join_hidden(self):
        ssid, pw = self.h_ssid.get_text().strip(), self.h_pw.get_text()
        if not ssid:
            say(self.status, "Type the network name first", True)
            return
        self.run_connect(net.Network(ssid, 0, bool(pw)), pw or None, True)
