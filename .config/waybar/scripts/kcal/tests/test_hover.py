import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import kcal  # noqa: E402
import settings  # noqa: E402


class FakePopup:
    pinned = False
    menus = []

    def __init__(self):
        self.closed = False

    def close_popup(self):
        self.closed = True

    def pin(self):
        self.pinned = True


def make_hover():
    """A Hover without a display: timers are recorded instead of scheduled."""
    h = kcal.Hover.__new__(kcal.Hover)
    h.pop, h.triggers, h.t_over, h.p_over, h.mon = None, {}, False, False, None
    h.open_id = h.close_id = 0
    h.reposition = lambda: True
    h.opened = []
    h.open_now = lambda pin=False: (h.opened.append(pin), setattr(h, "open_id", 0), False)[2]
    return h


class StripOffset(unittest.TestCase):
    def cfg(self, **kw):
        return dict(settings.DEFAULTS, **kw)

    def test_tray_width_follows_items(self):
        self.assertEqual(kcal.strip_right_offset(self.cfg(), lambda: 2), 60)  # the current bar: wifi + bluetooth
        self.assertEqual(kcal.strip_right_offset(self.cfg(), lambda: 3), 86)

    def test_no_tray_or_no_watcher(self):
        self.assertEqual(kcal.strip_right_offset(self.cfg(), lambda: 0), 0)
        self.assertEqual(kcal.strip_right_offset(self.cfg(), lambda: None), 0)

    def test_manual_offset(self):
        c = self.cfg(hover_tray_auto=False, hover_right_offset=60)
        self.assertEqual(kcal.strip_right_offset(c, lambda: 5), 60)
        self.assertEqual(kcal.strip_right_offset(self.cfg(hover_right_offset=10), lambda: 2), 70)


class HoverLogic(unittest.TestCase):
    def setUp(self):
        self.timers = {}
        self.n = 0

        def add(ms, fn, *a):
            self.n += 1
            self.timers[self.n] = (ms, fn)
            return self.n
        p1 = mock.patch.object(kcal.GLib, "timeout_add", add)
        p2 = mock.patch.object(kcal.GLib, "source_remove", lambda i: self.timers.pop(i, None))
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)
        self.h = make_hover()

    def fire(self, ms):
        for i, (m, fn) in list(self.timers.items()):
            if m == ms:
                del self.timers[i]
                fn()

    def test_enter_opens_after_delay(self):
        self.h.trigger_over(True, "m")
        self.assertEqual(self.h.opened, [])
        self.fire(kcal.Hover.OPEN_MS)
        self.assertEqual(self.h.opened, [False])

    def test_quick_pass_does_not_open(self):
        self.h.trigger_over(True, "m")
        self.h.trigger_over(False, "m")
        self.fire(kcal.Hover.OPEN_MS)
        self.assertEqual(self.h.opened, [])

    def test_strip_to_popup_keeps_it_open(self):
        self.h.pop = FakePopup()
        self.h.trigger_over(True, "m")
        self.h.trigger_over(False, "m")  # pointer leaves the strip downwards...
        self.h.popup_over(True)  # ...and lands on the popup before the close timer fires
        self.fire(kcal.Hover.CLOSE_MS)
        self.assertFalse(self.h.pop.closed)

    def test_leaving_both_closes(self):
        self.h.pop = FakePopup()
        self.h.popup_over(True)
        self.h.popup_over(False)
        self.fire(kcal.Hover.CLOSE_MS)
        self.assertTrue(self.h.pop.closed)

    def test_pinned_stays(self):
        self.h.pop = FakePopup()
        self.h.pop.pinned = True
        self.h.trigger_over(False, "m")
        self.fire(kcal.Hover.CLOSE_MS)
        self.assertFalse(self.h.pop.closed)

    def test_click_pins_then_closes(self):
        self.h.pop = FakePopup()
        self.h.click("m")
        self.assertTrue(self.h.pop.pinned)
        self.h.click("m")
        self.assertTrue(self.h.pop.closed)

    def test_toggle_signal_closes_open_popup(self):
        self.h.pop = FakePopup()
        self.h.mon = "m"
        self.h.toggle()
        self.assertTrue(self.h.pop.closed)


if __name__ == "__main__":
    unittest.main()
