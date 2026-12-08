import unittest

import helpers
from helpers import fx

import battery
import metrics
import stats


class CellValues(unittest.TestCase):
    ST = stats.Stats(cpu=44, temp=74, mem_used=15.4, mem_total=30.8, disk_used=250, disk_total=500, load="3.10 3.42 3.38")

    def test_each_cell(self):
        self.assertEqual(metrics.cell_values("cpu", self.ST), ("44%", 0.44, "load 3.10"))
        self.assertEqual(metrics.cell_values("mem", self.ST), ("15.4G", 0.5, "of 30.8 GB  ·  50%"))
        self.assertEqual(metrics.cell_values("disk", self.ST), ("50%", 0.5, "250 / 500 GB"))
        self.assertEqual(metrics.cell_values("temp", self.ST)[:2], ("74°C", 0.74))

    def test_no_temperature_sensor_and_no_memory(self):
        self.assertEqual(metrics.cell_values("temp", stats.Stats(temp=None)), ("n/a", 0.0, ""))
        self.assertEqual(metrics.cell_values("mem", stats.Stats())[:2], ("0.0G", 0))  # no division by zero


class BatterySummary(unittest.TestCase):
    def test_discharging(self):
        b = battery.parse_uevent(fx("battery_uevent_discharging.txt"))
        self.assertEqual(battery.summary(b), "15%  \u00b7  30 min left")

    def test_plugged_in(self):
        self.assertEqual(battery.summary(battery.parse_uevent(fx("battery_uevent.txt"))), "82%  \u00b7  Plugged in")

    def test_charging_shows_time_to_full(self):
        b = battery.parse_uevent(fx("battery_uevent_charging_energy.txt"))
        self.assertEqual(battery.summary(b), "50%  \u00b7  " + battery.time_text(b))
        self.assertIn("to full", battery.summary(b))


if __name__ == "__main__":
    unittest.main()
