import unittest

import helpers
from helpers import fx

import bt


class Bt(unittest.TestCase):
    def test_devices(self):
        d = bt.parse_devices(fx("bt_devices_two.txt"))
        self.assertEqual([(x.mac, x.name) for x in d],
                         [("41:42:2B:AA:10:01", "WH-1000XM4"), ("00:1B:66:00:AA:BB", "Logitech MX Keys")])

    def test_devices_empty_and_error(self):
        self.assertEqual(bt.parse_devices(""), [])
        self.assertEqual(bt.parse_devices(fx("bt_devices.txt")), [])  # "No default controller available"

    def test_info(self):
        self.assertEqual(bt.parse_info(fx("bt_info_connected.txt")), {"connected": True, "paired": True})
        self.assertEqual(bt.parse_info(fx("bt_info_off.txt")), {"connected": False, "paired": True})
        self.assertEqual(bt.parse_info(""), {"connected": False, "paired": False})

    def test_show(self):
        self.assertTrue(bt.parse_show(fx("bt_show_on.txt")))
        self.assertFalse(bt.parse_show(fx("bt_show_off.txt")))
        self.assertIsNone(bt.parse_show("No default controller available\n"))

    def test_rfkill_real_is_blocked(self):
        self.assertTrue(bt.parse_rfkill(fx("rfkill.json")))

    def test_rfkill_no_bluetooth_and_junk(self):
        self.assertIsNone(bt.parse_rfkill(fx("rfkill_nobt.json")))
        self.assertIsNone(bt.parse_rfkill(""))
        self.assertIsNone(bt.parse_rfkill("garbage"))

    def test_rfkill_unblocked(self):
        t = '{"rfkilldevices":[{"type":"bluetooth","soft":"unblocked","hard":"unblocked"}]}'
        self.assertFalse(bt.parse_rfkill(t))
        t = '{"rfkilldevices":[{"type":"bluetooth","soft":"unblocked","hard":"blocked"}]}'
        self.assertTrue(bt.parse_rfkill(t))


if __name__ == "__main__":
    unittest.main()
