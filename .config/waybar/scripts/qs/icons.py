"""Phosphor icons from icons/*.svg, recoloured by replacing currentColor, rendered through GdkPixbuf."""
import os

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib  # noqa: E402

import proc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BATTERY_SCRIPT = proc.home(".config", "waybar", "scripts", "battery-icon.sh")
_svg = {}
_surf = {}
_batt = {}
missing = set()


def source(name):
    if name not in _svg:
        try:
            with open(os.path.join(HERE, "icons", f"{name}.svg")) as f:
                _svg[name] = f.read()
        except OSError:
            _svg[name] = None
    if _svg[name] is None:
        missing.add(name)
    return _svg[name]


def from_svg(text, w, h, scale=1):
    """SVG text -> cairo surface (device scale = scale), or None when it will not parse."""
    try:
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(text.encode()))
        pb = GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, int(w * scale), int(h * scale), True, None)
    except GLib.Error:
        return None
    return Gdk.cairo_surface_create_from_pixbuf(pb, scale, None)


def get(name, size, color, scale=1):
    """Square icon surface in `color` (any CSS colour string), or None when the file is missing."""
    key = (name, size, color, scale)
    if key not in _surf:
        text = source(name)
        _surf[key] = from_svg(text.replace("currentColor", color), size, size, scale) if text else None
    return _surf[key]


def battery(pct, state, frame, width=56, scale=1):
    """The shared battery glyph from battery-icon.sh, or None when the script is not there."""
    key = (pct, state, frame, width, scale)
    if key not in _batt:
        rc, o, _ = proc.run([BATTERY_SCRIPT, "render", str(pct), state, str(frame)], timeout=2)
        _batt[key] = from_svg(o, width, width // 2, scale) if rc == 0 and "<svg" in o else None
    return _batt[key]
