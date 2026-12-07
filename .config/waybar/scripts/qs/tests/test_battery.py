import unittest

import helpers
from helpers import fx

import battery


class Battery(unittest.TestCase):
    def test_real_capture_held_by_bios_limit(self):
        b = battery.parse_uevent(fx("battery_uevent.txt"))
        self.assertEqual((b.pct, b.state, b.cycles), (82, "full", None))  # 0 from the firmware = unknown
        self.assertEqual(b.health, 91)  # 3490000 / 3816000
        self.assertIsNone(b.hours)  # 1 mA is noise
        self.assertEqual(battery.time_text(b), "Plugged in")

    def test_discharging_time_left(self):
        b = battery.parse_uevent(fx("battery_uevent_discharging.txt"))
        self.assertEqual((b.pct, b.state, b.cycles), (15, "discharging", 42))
        self.assertAlmostEqual(b.hours, 0.5, places=1)
        self.assertEqual(battery.time_text(b), "30 min left")

    def test_charging_energy_units(self):
        b = battery.parse_uevent(fx("battery_uevent_charging_energy.txt"))
        self.assertEqual(b.state, "charging")
        self.assertAlmostEqual(b.hours, 2.0)
        self.assertEqual(b.health, 83)
        self.assertIsNone(b.cycles)
        self.assertEqual(battery.time_text(b), "2 h 00 min to full")

    def test_no_battery_or_junk(self):
        self.assertIsNone(battery.parse_uevent(""))
        self.assertIsNone(battery.parse_uevent(None))
        self.assertIsNone(battery.parse_uevent("POWER_SUPPLY_NAME=AC\n"))

    def test_read_missing_dir(self):
        self.assertIsNone(battery.read("/nonexistent"))

    def test_fmt_hours(self):
        self.assertEqual(battery.fmt_hours(None), "")
        self.assertEqual(battery.fmt_hours(1.75), "1 h 45 min")
        self.assertEqual(battery.fmt_hours(0.2), "12 min")


if __name__ == "__main__":
    unittest.main()
