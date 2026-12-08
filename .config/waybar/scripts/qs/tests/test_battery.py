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


class Details(unittest.TestCase):
    def test_power_line(self):
        b = battery.Battery(80, "discharging", 2.0, 90, None, 7.44)
        self.assertEqual(battery.power_line(b), "Using 7.4 W")
        b.state, b.watts = "charging", 28.36
        self.assertEqual(battery.power_line(b), "Charging at 28.4 W")
        b.state = "full"
        self.assertEqual(battery.power_line(b), "Running from the adapter")

    def test_noise_watts_are_not_shown(self):
        self.assertEqual(battery.power_line(battery.Battery(80, "discharging", None, None, None, 0.01)), "On battery")

    def test_detail_lines(self):
        b = battery.Battery(80, "charging", 1.0, 91, 112, 28.4, 65)
        self.assertEqual(battery.detail_lines(b), ["Charging at 28.4 W", "Adapter 65 W USB-C", "Health 91% of design capacity",
                                                   "112 charge cycles", battery.NOTE])

    def test_adapter_from_online_source_only(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for n, online in (("ucsi-source-psy-A", 0), ("ucsi-source-psy-B", 1)):
                os.mkdir(os.path.join(d, n))
                with open(os.path.join(d, n, "uevent"), "w") as f:
                    f.write(f"POWER_SUPPLY_ONLINE={online}\nPOWER_SUPPLY_VOLTAGE_MAX=20000000\nPOWER_SUPPLY_CURRENT_MAX=3250000\n")
            self.assertEqual(battery.adapter_watts(d), 65)
            self.assertIsNone(battery.adapter_watts(os.path.join(d, "none")))
