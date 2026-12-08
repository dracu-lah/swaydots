"""Shared widgets: iOS style slider, tile, collapsible row, option list."""
import math

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import icons  # noqa: E402

LIGHT = "#f2f2f7"
DARK = "#000000"
DIM = "#a1a1a6"
FOCUS = (0.04, 0.52, 1.0)


def rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    if r <= 0:  # square: the style of this desktop
        cr.rectangle(x, y, w, h)
        return
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def label(text="", *classes, xalign=0.0, ellipsize=True):
    lb = Gtk.Label(label=text, xalign=xalign)
    for c in classes:
        lb.get_style_context().add_class(c)
    if ellipsize:
        lb.set_ellipsize(Pango.EllipsizeMode.END)
    return lb


def set_icon(img, name, size, color):
    """Fill a Gtk.Image with a recoloured Phosphor icon; empty when the icon file is missing."""
    surf = icons.get(name, size, color, img.get_scale_factor()) if name else None
    if surf is None:
        img.clear()
        img.set_size_request(size, size)
    else:
        img.set_from_surface(surf)


def icon_image(name, size, color):
    img = Gtk.Image()
    set_icon(img, name, size, color)
    return img


def clear(box):
    for c in box.get_children():
        box.remove(c)


class Slider(Gtk.DrawingArea):
    """Big rounded fill slider, 0..1. The icon sits inside the left end and is its own button."""
    H = 52

    def __init__(self, icon="speaker-high", on_change=None, on_icon=None, name=""):
        super().__init__()
        self.value = 0.0
        self.icon = icon
        self.dimmed = False
        self.show_value = True
        self.on_change, self.on_icon = on_change, on_icon
        self.dragging = False
        self.set_size_request(-1, self.H)
        self.set_can_focus(True)
        self.get_style_context().add_class("slider")
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("scroll-event", self.on_scroll)
        self.connect("key-press-event", self.on_key)
        self.connect("focus-in-event", lambda *_: self.queue_draw())
        self.connect("focus-out-event", lambda *_: self.queue_draw())
        acc = self.get_accessible()
        if acc and name:
            acc.set_name(name)

    def set_value(self, v):
        if self.dragging:
            return
        v = max(0.0, min(1.0, v))
        if abs(v - self.value) > 1e-6:
            self.value = v
            self.queue_draw()

    def set_look(self, icon, dimmed):
        if icon != self.icon or dimmed != self.dimmed:
            self.icon, self.dimmed = icon, dimmed
            self.queue_draw()

    def _emit(self, v):
        self.value = max(0.0, min(1.0, v))
        self.queue_draw()
        if self.on_change:
            self.on_change(self.value)

    def at_icon(self, x):
        return self.on_icon is not None and x < self.H

    def on_press(self, _w, ev):
        self.grab_focus()
        if ev.button != 1:
            return False
        if self.at_icon(ev.x):
            self.on_icon()
            return True
        self.dragging = True
        self._emit(ev.x / max(1, self.get_allocated_width()))
        return True

    def on_motion(self, _w, ev):
        if self.dragging:
            self._emit(ev.x / max(1, self.get_allocated_width()))
        return True

    def on_release(self, _w, _ev):
        self.dragging = False
        return True

    def on_scroll(self, _w, ev):
        d = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.RIGHT: 1, Gdk.ScrollDirection.DOWN: -1, Gdk.ScrollDirection.LEFT: -1}.get(ev.direction, 0)
        if d:
            self._emit(self.value + d * 0.03)
        return True

    def on_key(self, _w, ev):
        step = {Gdk.KEY_Left: -0.05, Gdk.KEY_Right: 0.05, Gdk.KEY_Page_Down: -0.1, Gdk.KEY_Page_Up: 0.1}.get(ev.keyval)
        if step is not None:
            self._emit(self.value + step)
            return True
        if ev.keyval == Gdk.KEY_Home:
            self._emit(0.0)
            return True
        if ev.keyval == Gdk.KEY_End:
            self._emit(1.0)
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_space, Gdk.KEY_KP_Enter) and self.on_icon:
            self.on_icon()
            return True
        return False  # Up/Down move focus

    def on_draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        rounded(cr, 0, 0, w, h, 0)
        cr.set_source_rgb(0.11, 0.11, 0.118)  # #1c1c1e track on the black panel
        cr.fill_preserve()
        cr.save()
        cr.clip()
        fw = w * self.value
        if self.dimmed:
            cr.set_source_rgb(0.557, 0.557, 0.576)  # #8e8e93
        else:
            cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, fw, h)
        cr.fill()
        cr.restore()
        rounded(cr, 0.5, 0.5, w - 1, h - 1, 0)  # hairline edge, so the track reads on pure black
        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.stroke()
        size = 24
        sc = self.get_scale_factor()
        ix, iy = 16, (h - size) / 2
        for color, x0, x1 in ((DARK, 0, fw), (LIGHT, fw, w)):  # black on the fill, light on the track
            surf = icons.get(self.icon, size, color, sc)
            if surf is None or x1 <= x0:
                continue
            cr.save()
            cr.rectangle(x0, 0, x1 - x0, h)
            cr.clip()
            cr.set_source_surface(surf, ix, iy)
            cr.paint()
            cr.restore()
        if self.show_value:  # the level as a number at the right end: dark on the fill, light on the track
            lay = self.create_pango_layout(f"{round(self.value * 100)}%")
            lay.set_font_description(Pango.FontDescription("JetBrainsMono Nerd Font Bold 12"))
            tw, th = lay.get_pixel_size()
            tx, ty = w - 16 - tw, (h - th) / 2
            for rgb, x0, x1 in (((0, 0, 0), 0, fw), ((0.95, 0.95, 0.97), fw, w)):
                if x1 <= x0:
                    continue
                cr.save()
                cr.rectangle(x0, 0, x1 - x0, h)
                cr.clip()
                cr.set_source_rgb(*rgb)
                cr.move_to(tx, ty)
                PangoCairo.show_layout(cr, lay)
                cr.restore()
        if self.has_focus():
            rounded(cr, 1.5, 1.5, w - 3, h - 3, 0)
            cr.set_source_rgb(*FOCUS)
            cr.set_line_width(3)
            cr.stroke()
        return False


class Latest:
    """Runs fn(value) off the UI thread, newest value only, so dragging a slider never queues commands."""

    def __init__(self, backend, fn):
        self.backend, self.fn = backend, fn
        self.pending = None
        self.busy = False
        self.timer = 0

    def push(self, value):
        self.pending = value
        if not self.timer:
            self.timer = GLib.timeout_add(60, self.fire)

    def fire(self):
        self.timer = 0
        if self.busy or self.pending is None:
            if self.pending is not None:
                self.timer = GLib.timeout_add(60, self.fire)
            return False
        v, self.pending, self.busy = self.pending, None, True
        self.backend.bg(lambda: self.backend.do(self.fn, v), self.done)
        return False

    def done(self, _r):
        self.busy = False


class Tile(Gtk.Button):
    """One square toggle: glyph over a label. Active = white fill, black glyph."""

    def __init__(self, tid, on_click):
        super().__init__()
        self.tid = tid
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("tile")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        self.img = Gtk.Image()
        self.lbl = label("", "tile-label", xalign=0.5)
        self.lbl.set_max_width_chars(9)
        self.sub = label("", "tile-sub", xalign=0.5)  # optional second line (the Wi-Fi tile's IP address)
        self.sub.set_max_width_chars(13)
        self.sub.set_no_show_all(True)
        box.pack_start(self.img, False, False, 0)
        box.pack_start(self.lbl, False, False, 0)
        box.pack_start(self.sub, False, False, 0)
        self.add(box)
        self.connect("clicked", lambda *_: on_click())
        self.state = None

    def set_state(self, active, icon, text, enabled=True, sub=""):
        key = (active, icon, text, enabled, sub)
        if key == self.state:
            return
        self.state = key
        ctx = self.get_style_context()
        (ctx.add_class if active else ctx.remove_class)("active")
        set_icon(self.img, icon + "-fill" if active else icon, 28, DARK if active else LIGHT)  # filled glyph when on, like SF Symbols
        self.lbl.set_text(text)
        self.sub.set_text(sub)
        self.sub.set_visible(bool(sub))
        self.set_sensitive(enabled)
        acc = self.get_accessible()
        if acc:
            acc.set_name(f"{text}, {'on' if active else 'off'}")


class Row(Gtk.Box):
    """A collapsed row: icon, title, current value, chevron. One tap opens its body inline."""

    def __init__(self, rid, icon, title, on_toggle):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.rid, self.icon_name, self.on_toggle = rid, icon, on_toggle
        self.opened = False
        self.get_style_context().add_class("qs-row")
        self.sep = Gtk.Separator()
        self.sep.get_style_context().add_class("row-sep")
        self.pack_start(self.sep, False, False, 0)
        self.head = Gtk.Button()
        self.head.set_relief(Gtk.ReliefStyle.NONE)
        self.head.get_style_context().add_class("row-head")
        hb = Gtk.Box(spacing=12)
        self.img = icon_image(icon, 22, LIGHT)
        self.title = label(title, "row-title")
        self.value = label("", "row-value", xalign=1.0)
        self.value.set_max_width_chars(22)
        self.caret = Gtk.Image()
        set_icon(self.caret, "caret-down", 16, DIM)
        hb.pack_start(self.img, False, False, 0)
        hb.pack_start(self.title, False, False, 0)
        hb.pack_start(self.value, True, True, 0)
        hb.pack_start(self.caret, False, False, 0)
        self.head.add(hb)
        self.head.connect("clicked", lambda *_: self.set_open(not self.opened))
        self.pack_start(self.head, False, False, 0)
        self.rev = Gtk.Revealer()
        self.rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.rev.set_transition_duration(140)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.get_style_context().add_class("row-body")
        self.rev.add(self.body)
        self.pack_start(self.rev, False, False, 0)

    def set_value(self, text):
        self.value.set_text(text)
        acc = self.head.get_accessible()
        if acc:
            acc.set_name(f"{self.title.get_text()}: {text}")

    def set_icon(self, name):
        if name != self.icon_name:
            self.icon_name = name
            set_icon(self.img, name, 22, LIGHT)

    def set_open(self, on, notify=True):
        self.opened = on
        if not notify:  # restoring the saved state: no slide
            self.rev.set_transition_type(Gtk.RevealerTransitionType.NONE)
        self.rev.set_reveal_child(on)
        if not notify:
            self.rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        set_icon(self.caret, "caret-up" if on else "caret-down", 16, DIM)
        (self.get_style_context().add_class if on else self.get_style_context().remove_class)("open")
        if notify:
            self.on_toggle(self, on)


def option(text, selected=False, icon=None, sub="", on_click=None, secondary=""):
    """A row inside an opened body: [icon] text [secondary] [check]."""
    b = Gtk.Button()
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.get_style_context().add_class("opt")
    if selected:
        b.get_style_context().add_class("selected")
    hb = Gtk.Box(spacing=10)
    if icon is not None:
        hb.pack_start(icon_image(icon, 20, LIGHT), False, False, 0)
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    col.set_valign(Gtk.Align.CENTER)
    col.pack_start(label(text, "opt-text"), False, False, 0)
    if sub:
        col.pack_start(label(sub, "opt-sub"), False, False, 0)
    hb.pack_start(col, True, True, 0)
    if secondary:
        hb.pack_start(label(secondary, "opt-sub", xalign=1.0), False, False, 0)
    check = Gtk.Image()
    set_icon(check, "check" if selected else None, 18, LIGHT)
    check.set_valign(Gtk.Align.CENTER)
    hb.pack_end(check, False, False, 0)
    b.add(hb)
    if on_click:
        b.connect("clicked", lambda *_: on_click())
    acc = b.get_accessible()
    if acc:
        acc.set_name(f"{text}{', selected' if selected else ''}")
    return b


def scroller(max_h=250):
    sw = Gtk.ScrolledWindow()
    sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sw.set_propagate_natural_height(True)
    sw.set_max_content_height(max_h)
    sw.set_shadow_type(Gtk.ShadowType.NONE)
    return sw


def list_row(icon, text, sub="", selected=False, on_click=None, trail=None, actions=()):
    """A device or network row: [icon] text / sub [trail icon] [check], then optional small buttons (Forget...).
    Returns the row box; row.main is the tappable part."""
    row = Gtk.Box()
    main = Gtk.Button()
    main.set_relief(Gtk.ReliefStyle.NONE)
    main.get_style_context().add_class("opt")
    if selected:
        main.get_style_context().add_class("selected")
    hb = Gtk.Box(spacing=10)
    hb.pack_start(icon_image(icon, 20, LIGHT), False, False, 0)
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    col.set_valign(Gtk.Align.CENTER)
    col.pack_start(label(text, "opt-text"), False, False, 0)
    if sub:
        col.pack_start(label(sub, "opt-sub"), False, False, 0)
    hb.pack_start(col, True, True, 0)
    if trail:
        hb.pack_start(icon_image(trail, 16, DIM), False, False, 0)
    check = Gtk.Image()
    set_icon(check, "check" if selected else None, 18, LIGHT)
    check.set_valign(Gtk.Align.CENTER)
    hb.pack_end(check, False, False, 0)
    main.add(hb)
    if on_click:
        main.connect("clicked", lambda *_: on_click())
    acc = main.get_accessible()
    if acc:
        acc.set_name(f"{text}{', ' + sub if sub else ''}{', connected' if selected else ''}")
    row.pack_start(main, True, True, 0)
    for a in actions:
        row.pack_start(a, False, False, 0)
    row.main = main
    return row


def icon_button(icon, tip, on_click):
    """A small square icon-only button."""
    b = Gtk.Button()
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.get_style_context().add_class("icon-btn")
    b.add(icon_image(icon, 18, DIM))
    b.set_tooltip_text(tip)
    b.connect("clicked", lambda *_: on_click())
    acc = b.get_accessible()
    if acc:
        acc.set_name(tip)
    return b


class ConfirmButton(Gtk.Button):
    """A destructive icon button that needs a second tap: the first turns it into a red 'text?' label for 4 seconds."""

    def __init__(self, icon, tip, ask, on_confirm):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("icon-btn")
        self.icon, self.tip, self.ask, self.on_confirm = icon, tip, ask, on_confirm
        self.armed, self.timer = False, 0
        self.connect("clicked", self.on_tap)
        self.disarm()

    def on_tap(self, *_):
        if self.armed:
            self.disarm()
            self.on_confirm()
            return
        self.armed = True
        for c in self.get_children():
            self.remove(c)
        lb = label(self.ask, "danger-text", ellipsize=False)
        self.add(lb)
        self.get_style_context().add_class("armed")
        self.show_all()
        self.timer = GLib.timeout_add_seconds(4, self.disarm)

    def disarm(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer, self.armed = 0, False
        for c in self.get_children():
            self.remove(c)
        self.add(icon_image(self.icon, 18, DIM))
        self.get_style_context().remove_class("armed")
        self.set_tooltip_text(self.tip)
        acc = self.get_accessible()
        if acc:
            acc.set_name(self.tip)
        self.show_all()
        return False


def secret_entry(placeholder, on_activate):
    """A password box with a show / hide eye. Returns (box, entry)."""
    box = Gtk.Box()
    entry = Gtk.Entry()
    entry.set_placeholder_text(placeholder)
    entry.set_visibility(False)
    entry.get_style_context().add_class("qs-entry")
    entry.connect("activate", lambda *_: on_activate())
    eye = Gtk.ToggleButton()
    eye.set_relief(Gtk.ReliefStyle.NONE)
    eye.get_style_context().add_class("icon-btn")
    eye.add(icon_image("eye", 18, DIM))
    eye.set_tooltip_text("Show password")

    def flip(b):
        entry.set_visibility(b.get_active())
        for c in b.get_children():
            b.remove(c)
        b.add(icon_image("eye-slash" if b.get_active() else "eye", 18, DIM))
        b.show_all()
    eye.connect("toggled", flip)
    box.pack_start(entry, True, True, 0)
    box.pack_start(eye, False, False, 0)
    return box, entry


def text_entry(placeholder, on_activate):
    entry = Gtk.Entry()
    entry.set_placeholder_text(placeholder)
    entry.get_style_context().add_class("qs-entry")
    entry.connect("activate", lambda *_: on_activate())
    return entry


def chip(text, on_click, primary=False, icon=None):
    """A square bordered button; primary = white fill."""
    b = Gtk.Button()
    b.set_relief(Gtk.ReliefStyle.NONE)
    ctx = b.get_style_context()
    ctx.add_class("chip")
    if primary:
        ctx.add_class("on")
    hb = Gtk.Box(spacing=6)
    if icon:
        hb.pack_start(icon_image(icon, 16, DARK if primary else LIGHT), False, False, 0)
    hb.pack_start(label(text, ellipsize=False), False, False, 0)
    b.add(hb)
    b.connect("clicked", lambda *_: on_click())
    return b
