"""The tabbed panel: a tab bar (Notifications | Settings) over a stack. Settings is panel.Content; Notifications is the
history list kept by notiflog (a small D-Bus logger), with dismiss, Clear all and Do Not Disturb. No window code."""
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import metrics  # noqa: E402
import panel  # noqa: E402
import proc  # noqa: E402
from widgets import DIM, LIGHT, clear, icon_image, label  # noqa: E402

try:
    import notiflog
except ImportError:  # the logger is optional: the tab then just says so
    notiflog = None

TABS = [("notifications", "bell", "Notifications"), ("settings", "sliders-horizontal", "Settings")]
MAX_SHOWN = 40


class NotifTab(Gtk.Box):
    def __init__(self, close=lambda: None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.close = close
        self.sig = None  # what is drawn now, to skip identical redraws
        self.get_style_context().add_class("qs-page")
        self.set_size_request(380, -1)
        head = Gtk.Box(spacing=8)
        head.get_style_context().add_class("notif-head")
        self.count = label("", "row-title")
        self.dnd = Gtk.Button()
        self.dnd.set_relief(Gtk.ReliefStyle.NONE)
        self.dnd.get_style_context().add_class("chip")
        self.dnd.connect("clicked", lambda *_: self.toggle_dnd())
        self.clear_btn = Gtk.Button(label="Clear all")
        self.clear_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.clear_btn.get_style_context().add_class("chip")
        self.clear_btn.connect("clicked", lambda *_: self.clear_all())
        head.pack_start(self.count, True, True, 0)
        head.pack_end(self.clear_btn, False, False, 0)
        head.pack_end(self.dnd, False, False, 0)
        self.pack_start(head, False, False, 0)
        rule = Gtk.Separator()
        rule.get_style_context().add_class("row-sep")
        self.pack_start(rule, False, False, 0)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pack_start(self.list, False, False, 0)
        self.dnd_on = False
        self.refresh()

    # ---- actions ----
    def toggle_dnd(self):
        self.dnd_on = not self.dnd_on
        self.render_dnd()
        proc.spawn(["swaync-client", "-dn" if self.dnd_on else "-df", "-sw"])

    def clear_all(self):
        if notiflog:
            notiflog.clear()
        self.refresh()

    def dismiss(self, nid):
        if notiflog:
            notiflog.dismiss(nid)
        self.refresh()

    # ---- drawing ----
    def render_dnd(self):
        self.dnd.set_label("Do Not Disturb: on" if self.dnd_on else "Do Not Disturb")
        (self.dnd.get_style_context().add_class if self.dnd_on else self.dnd.get_style_context().remove_class)("on")

    def refresh(self):
        out = proc.out(["swaync-client", "-D", "-sw"], timeout=1.0)
        self.dnd_on = (out or "").strip() == "true"
        self.render_dnd()
        items = notiflog.load()[:MAX_SHOWN] if notiflog else []
        now = int(time.time() // 30)  # ages change at most every 30 s
        sig = (self.dnd_on, now, [(r.get("id"), r.get("summary"), r.get("body")) for r in items])
        if sig == self.sig:
            return
        self.sig = sig
        self.count.set_text(f"{len(items)} notification{'' if len(items) == 1 else 's'}" if items else "Notifications")
        self.clear_btn.set_sensitive(bool(items))
        clear(self.list)
        if not items:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            empty.set_margin_top(36)
            empty.set_margin_bottom(36)
            empty.pack_start(icon_image("bell", 40, DIM), False, False, 0)
            empty.pack_start(label("No notifications" if notiflog else "Logger not running", "row-value", xalign=0.5), False, False, 0)
            self.list.pack_start(empty, False, False, 0)
        for i, r in enumerate(items):
            if i:
                sep = Gtk.Separator()
                sep.get_style_context().add_class("row-sep")
                self.list.pack_start(sep, False, False, 0)
            self.list.pack_start(self.item(r), False, False, 0)
        self.list.show_all()

    def item(self, r):
        box = Gtk.Box(spacing=10)
        box.get_style_context().add_class("notif")
        if r.get("urgency") == 2:
            box.get_style_context().add_class("critical")
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        top = Gtk.Box(spacing=8)
        top.pack_start(label(r.get("app") or "", "notif-app"), False, False, 0)
        top.pack_start(label(notiflog.age_text(r) if notiflog else "", "notif-app"), False, False, 0)
        col.pack_start(top, False, False, 0)
        col.pack_start(label(r.get("summary") or "", "notif-sum"), False, False, 0)
        body = r.get("body") or ""
        if body:
            b = label(body, "notif-body", ellipsize=False)
            b.set_line_wrap(True)
            b.set_lines(3)
            b.set_ellipsize(3)
            b.set_max_width_chars(44)
            col.pack_start(b, False, False, 0)
        box.pack_start(col, True, True, 0)
        x = Gtk.Button()
        x.set_relief(Gtk.ReliefStyle.NONE)
        x.get_style_context().add_class("notif-x")
        x.add(icon_image("x", 16, LIGHT))
        x.set_valign(Gtk.Align.START)
        x.connect("clicked", lambda *_: self.dismiss(r.get("id")))
        acc = x.get_accessible()
        if acc:
            acc.set_name("Dismiss")
        box.pack_end(x, False, False, 0)
        ev = Gtk.EventBox()  # a click on the entry (not on the X) opens the app that sent it
        ev.add(box)
        ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        ev.connect("button-press-event", lambda _w, e: self.open_source(r) if e.button == 1 else False)
        return ev

    def open_source(self, rec):
        if notiflog and notiflog.open_source(rec):
            self.close()
        return True


POWER = [  # id, icon, label, command, confirm question (None = acts at once)
    ("lock", "lock-simple", "Lock", ["loginctl", "lock-session"], None),
    ("sleep", "moon", "Sleep", ["systemctl", "suspend"], None),
    ("logout", "sign-out", "Log out", ["swaymsg", "exit"], "Log out now?"),
    ("reboot", "arrow-clockwise", "Restart", ["systemctl", "reboot"], "Restart now?"),
    ("off", "power", "Power off", ["systemctl", "poweroff"], "Power off now?"),
]
KEYS = {"lock": "l", "sleep": "s", "logout": "o", "reboot": "r", "off": "p"}  # the underlined letter of each button


def hint(text, key):
    """Label markup with the hotkey letter underlined."""
    i = text.lower().index(key)
    return f"{text[:i]}<u>{text[i]}</u>{text[i + 1:]}"


class PowerBar(Gtk.Box):
    """Pinned at the bottom of the panel: Lock, Sleep, Log out, Restart, Power off. The last three ask first, in place
    of the buttons: question, Cancel, Confirm. The question times out after 8 s; nothing runs without a second tap.
    Keyboard (Super+X opens the panel with Lock selected): the underlined letter selects a button, the arrows move the
    selection, Enter runs it; Esc cancels a question, or closes the panel."""

    def __init__(self, be, close=lambda: None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.be, self.close = be, close
        self.timer = 0
        self.btns, self.last_btn = {}, None
        self.get_style_context().add_class("powerbar")
        self.stack = Gtk.Stack()
        self.stack.set_vhomogeneous(True)  # row and question line share one height
        row = Gtk.Box(spacing=6, homogeneous=True)
        for pid, icon, text, cmd, ask in POWER:
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("tile")
            b.get_style_context().add_class("pw")
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.set_halign(Gtk.Align.CENTER)
            col.set_valign(Gtk.Align.CENTER)  # icon and label centred in the button, both ways
            col.pack_start(icon_image(icon, 18, LIGHT), False, False, 0)
            name = label("", "tile-label", xalign=0.5)
            name.set_markup(hint(text, KEYS[pid]))
            col.pack_start(name, False, False, 0)
            b.add(col)
            b.get_style_context().add_class("pw-warn" if ask else "pw-calm")
            b.connect("clicked", lambda _b, i=(text, cmd, ask): self.tap(*i))
            self.btns[pid] = b
            row.pack_start(b, True, True, 0)
        self.prompt = Gtk.Box(spacing=6)  # one line, same height as the button row: the panel must not move
        self.question = label("", "power-q", xalign=0.0, ellipsize=False)
        self.cancel = Gtk.Button(label="Cancel")
        self.ok = Gtk.Button(label="")
        for b, cls in ((self.cancel, "chip"), (self.ok, "danger")):
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class(cls)
            b.set_size_request(96, -1)
        self.cancel.connect("clicked", lambda *_: self.back())
        self.prompt.pack_start(self.question, True, True, 8)
        self.prompt.pack_end(self.ok, False, False, 0)
        self.prompt.pack_end(self.cancel, False, False, 0)
        self.stack.add_named(row, "row")
        self.stack.add_named(self.prompt, "prompt")
        self.pack_start(self.stack, False, False, 0)
        self.connect("destroy", lambda *_: self.stop_timer())

    def order(self):
        return [self.btns[p[0]] for p in POWER]

    def focus_first(self):
        self.order()[0].grab_focus()

    def asking(self):
        return self.stack.get_visible_child_name() == "prompt"

    def focused(self):
        w = self.get_toplevel().get_focus()
        return w if w is not None and w.is_ancestor(self) else None

    def handle_key(self, ev):
        """Keys while the focus is inside the power bar. True when handled."""
        cur = self.focused()
        if cur is None or ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK):
            return False
        k = ev.keyval
        if self.asking():
            if k == Gdk.KEY_Escape:
                self.back()
                return True
            if k in (Gdk.KEY_Left, Gdk.KEY_Right):
                (self.cancel if cur is self.ok else self.ok).grab_focus()
                return True
            return False
        order = self.order()
        i = order.index(cur) if cur in order else 0
        if k in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Home, Gdk.KEY_End):
            j = {Gdk.KEY_Left: (i - 1) % len(order), Gdk.KEY_Right: (i + 1) % len(order), Gdk.KEY_Home: 0, Gdk.KEY_End: len(order) - 1}[k]
            order[j].grab_focus()
            return True
        ch = chr(Gdk.keyval_to_lower(k)) if 32 < k < 127 else ""
        for pid, key in KEYS.items():
            if ch == key:
                self.btns[pid].grab_focus()  # selects only: Enter runs it
                return True
        return False

    def stop_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def tap(self, text, cmd, ask):
        cur = self.focused()
        self.last_btn = cur if cur in self.btns.values() else None
        if not ask:
            self.run(cmd)
            return
        self.question.set_text(ask)
        self.ok.set_label(text)
        if getattr(self, "ok_id", 0):
            self.ok.disconnect(self.ok_id)
        self.ok_id = self.ok.connect("clicked", lambda *_: self.run(cmd))
        self.stack.set_visible_child_name("prompt")
        self.ok.grab_focus()  # Enter confirms, Left / Right pick Cancel, Esc backs out
        self.stop_timer()
        self.timer = GLib.timeout_add_seconds(8, self.back)

    def back(self):
        self.stop_timer()
        self.stack.set_visible_child_name("row")
        if self.get_toplevel().get_focus() is None or self.focused():
            (self.last_btn or self.order()[0]).grab_focus()
        return False

    def run(self, cmd):
        self.stop_timer()
        self.close()
        self.be.spawn(cmd, delay=0.2)


class Tabs(Gtk.Box):
    """Tab bar over a stack of NotifTab and panel.Content. Same interface as Content (refresh)."""

    def __init__(self, backend, state=None, close=lambda: None, tab="settings", max_total=None, reveal=None, power=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.tab = tab if tab in dict((t[0], 1) for t in TABS) else "settings"
        self.settings = panel.Content(backend, state, close=close)
        self.notifs = NotifTab(close)
        self.stack = Gtk.Stack()
        self.stack.set_vhomogeneous(False)  # each page takes its own height
        self.stack.add_named(self.notifs, "notifications")
        self.stack.add_named(self.settings, "settings")
        bar = Gtk.Box(homogeneous=True)
        bar.get_style_context().add_class("tabbar")
        self.btns = {}
        for tid, icon, text in TABS:
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("tab")
            hb = Gtk.Box(spacing=8)
            hb.set_halign(Gtk.Align.CENTER)
            img = icon_image(icon, 18, LIGHT)
            hb.pack_start(img, False, False, 0)
            hb.pack_start(label(text, "tab-label"), False, False, 0)
            b.add(hb)
            b.connect("clicked", lambda _b, t=tid: self.select(t))
            self.btns[tid] = b
            bar.pack_start(b, True, True, 0)
        self.scroll = Gtk.ScrolledWindow()  # only the pages scroll: the tab bar above and the power bar below stay put
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_overlay_scrolling(False)  # a thin bar that stays visible when the page is taller than the panel
        self.scroll.set_shadow_type(Gtk.ShadowType.NONE)
        self.scroll.set_propagate_natural_height(True)
        self.max_total = max_total
        self.scroll.add(self.stack)
        self.power = PowerBar(backend, close)
        self.metrics = metrics.Metrics(lambda: self.settings.launch(["alacritty", "--class", "float-tool", "-e", "btop"]))
        self.settings.on_render = self.metrics.update
        self.metrics.update(self.settings.snap)
        self.pack_start(bar, False, False, 0)
        self.pack_start(self.scroll, True, True, 0)
        self.pack_start(self.rule(), False, False, 0)
        self.metrics.set_margin_start(8)  # the same 8 px inset as the pages and the power buttons
        self.metrics.set_margin_end(8)
        self.pack_start(self.metrics, False, False, 0)  # pinned above the power buttons, on both tabs
        self.pack_start(self.rule(), False, False, 0)
        self.pack_start(self.power, False, False, 0)
        self.show_all()
        if max_total:  # the pages get what is left under the fixed parts (tab bar, metrics, power buttons), so nothing runs off the screen
            fixed = sum(w.get_preferred_height()[1] for w in self.get_children() if w is not self.scroll)
            self.scroll.set_max_content_height(max(200, max_total - fixed))
        self.select(self.tab)
        if power:
            self.power.focus_first()  # Super+X: the power buttons are selected from the start
        if reveal in self.settings.rows:  # opened for one card (e.g. the bar's battery): scroll it into view
            self.tries = 0
            GLib.timeout_add(30, self.reveal_row, self.settings.rows[reveal])

    @staticmethod
    def rule():
        r = Gtk.Separator()
        r.get_style_context().add_class("row-sep")
        r.set_margin_start(8)
        r.set_margin_end(8)
        return r

    def reveal_row(self, row):
        """Scroll the page so the whole row (header and open body) is visible. Runs once the rows have a size."""
        self.tries += 1
        if (not self.get_realized() or row.get_allocated_height() <= 1) and self.tries < 40:
            return True  # not laid out yet: try again in 30 ms (at most 40 times)
        pos = row.translate_coordinates(self.stack, 0, 0)
        adj = self.scroll.get_vadjustment()
        if pos:
            bottom = pos[1] + row.get_allocated_height()
            adj.set_value(max(0, min(bottom - adj.get_page_size(), adj.get_upper() - adj.get_page_size())))
        return False

    def select(self, tab):
        self.tab = tab
        for tid, b in self.btns.items():
            (b.get_style_context().add_class if tid == tab else b.get_style_context().remove_class)("active")
        self.stack.set_visible_child_name(tab)
        if tab == "notifications":
            self.notifs.refresh()
        else:
            self.settings.refresh()

    def refresh(self):
        self.settings.refresh()  # always: it fetches the snapshot the metrics strip shows, on both tabs
        if self.tab == "notifications":
            self.notifs.refresh()
        return True
