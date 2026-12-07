import datetime as dt
import unittest

import helpers
from helpers import fx

import power


class Backlight(unittest.TestCase):
    def test_screen(self):
        b = power.parse_backlight(fx("brightness.txt"))
        self.assertEqual((b.device, b.pct, b.cur, b.max), ("intel_backlight", 35, 33600, 96000))

    def test_kbd(self):
        b = power.parse_backlight(fx("kbd.txt"))
        self.assertEqual((b.cur, b.max), (0, 2))

    def test_missing_device(self):
        self.assertIsNone(power.parse_backlight("Device 'dell::kbd_backlight' not found.\n"))
        self.assertIsNone(power.parse_backlight(""))
        self.assertIsNone(power.parse_backlight(None))


class Profile(unittest.TestCase):
    def test_default_is_auto(self):
        self.assertEqual(power.parse_profile(fx("cpufreq.txt")), "reset")

    def test_override_lines(self):
        self.assertEqual(power.parse_profile(fx("cpufreq_override.txt")), "performance")
        self.assertEqual(power.parse_profile(fx("cpufreq_powersave.txt")), "powersave")

    def test_bare_word_and_empty(self):
        self.assertEqual(power.parse_profile("powersave\n"), "powersave")
        self.assertEqual(power.parse_profile(""), "reset")
        self.assertEqual(power.parse_profile(None), "reset")


class Night(unittest.TestCase):
    def test_temp(self):
        self.assertEqual(power.parse_wlsunset(fx("pgrep_wlsunset.txt")), 3500)
        self.assertEqual(power.parse_wlsunset("77 wlsunset -S 00:00\n"), 4000)

    def test_not_running(self):
        self.assertIsNone(power.parse_wlsunset(""))
        self.assertIsNone(power.parse_wlsunset(None))

    def test_labels(self):
        self.assertEqual(power.night_label(None), "Off")
        self.assertEqual(power.night_label(4500), "Warm")
        self.assertEqual(power.night_label(3500), "Warmer")
        self.assertEqual(power.night_label(4000), "Warm")  # the toggle default sits between: nearest wins


class Dnd(unittest.TestCase):
    def test_states(self):
        self.assertTrue(power.parse_dnd("true\n"))
        self.assertFalse(power.parse_dnd("false"))

    def test_service_down(self):
        self.assertIsNone(power.parse_dnd(fx("dnd.txt")))
        self.assertIsNone(power.parse_dnd(""))

    def test_timer_options(self):
        o = power.timer_options(dt.datetime(2026, 12, 8, 22, 0))
        self.assertEqual([x[0] for x in o], ["Off", "30 min", "1 hour", "Until tomorrow 08:00"])
        self.assertEqual(o[3][1], 10 * 3600)
        o = power.timer_options(dt.datetime(2026, 12, 8, 7, 0))  # early morning: still "tomorrow 08:00"
        self.assertEqual(o[3][1], 25 * 3600)


if __name__ == "__main__":
    unittest.main()
