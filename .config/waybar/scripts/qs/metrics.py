"""The metrics strip pinned above the tabs: CPU, RAM, disk and temperature as a 2x2 grid of label, value, thin
bar and detail line. One tap opens btop. Same widget in the panel and the screenshot."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import battery  # noqa: E402
import stats  # noqa: E402
from widgets import DIM, icon_image, label  # noqa: E402

TEMP_SCALE = 100  # the temperature bar is full at 100 C

CELLS = (("cpu", "cpu", "CPU"), ("mem", "memory", "RAM"), ("disk", "hard-drives", "DISK"), ("temp", "thermometer-simple", "TEMP"))


def cell_values(kid, st):
    """(value text, fraction 0..1, detail text) for one cell."""
    if kid == "cpu":
        return f"{st.cpu}%", st.cpu / 100, f"load {st.load.split()[0]}" if st.load else ""
    if kid == "mem":
        pct = 100 * st.mem_used / st.mem_total if st.mem_total else 0
        return f"{st.mem_used:.1f}G", pct / 100, f"of {st.mem_total:.1f} GB  ·  {pct:.0f}%"
    if kid == "disk":
        pct = 100 * st.disk_used / st.disk_total if st.disk_total else 0
        return f"{pct:.0f}%", pct / 100, f"{st.disk_used:.0f} / {st.disk_total:.0f} GB"
    if st.temp is None:
        return "n/a", 0.0, ""
    return f"{st.temp}°C", min(1.0, st.temp / TEMP_SCALE), f"warns at {stats.LIMITS['temp']}°C"


class Metrics(Gtk.Button):
    def __init__(self, on_click):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("metrics")
        self.connect("clicked", lambda *_: on_click())
        self.set_tooltip_text("Tap: open btop")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=22, row_spacing=12)
        self.val, self.bar, self.sub = {}, {}, {}
        for i, (kid, icon, cap) in enumerate(CELLS):
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            head = Gtk.Box(spacing=6)
            head.pack_start(icon_image(icon, 16, DIM), False, False, 0)
            head.pack_start(label(cap, "metric-cap"), True, True, 0)
            self.val[kid] = label("", "metric-val", xalign=1.0, ellipsize=False)
            head.pack_end(self.val[kid], False, False, 0)
            self.bar[kid] = Gtk.ProgressBar()
            self.sub[kid] = label("", "metric-sub")
            for w in (head, self.bar[kid], self.sub[kid]):
                cell.pack_start(w, False, False, 0)
            grid.attach(cell, i % 2, i // 2, 1, 1)
        box.pack_start(grid, False, False, 0)
        self.add(box)

    def update(self, snap):
        st = snap.stats
        if st:
            for kid, _icon, _cap in CELLS:
                text, frac, detail = cell_values(kid, st)
                self.val[kid].set_text(text)
                self.bar[kid].set_fraction(frac)
                self.sub[kid].set_text(detail)
                for w in (self.val[kid], self.bar[kid]):
                    ctx = w.get_style_context()
                    for c in ("warn", "crit"):
                        ctx.remove_class(c)
                    lv = stats.level(kid, st)
                    if lv:
                        ctx.add_class(lv)
