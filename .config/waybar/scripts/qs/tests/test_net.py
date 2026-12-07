import unittest

import helpers
from helpers import fx

import net


class WifiList(unittest.TestCase):
    def test_real_capture(self):
        n = net.parse_wifi_list(fx("wifi_list.txt"))
        self.assertEqual([x.ssid for x in n], ["Dracu Fi", "Keralavision-Wifi-2.4G", "CORONA WiFi"])
        self.assertTrue(n[0].in_use and n[0].secure)
        self.assertFalse(n[1].in_use)

    def test_escapes_dupes_open_and_hidden(self):
        n = {x.ssid: x for x in net.parse_wifi_list(fx("wifi_list_messy.txt"))}
        self.assertIn("Cafe: Free", n)
        self.assertFalse(n["Cafe: Free"].secure)
        self.assertEqual(n["Home\\Net"].signal, 80)  # strongest of the two
        self.assertTrue(n["Home\\Net"].in_use)
        self.assertEqual(n["Neighbour"].signal, 70)
        self.assertNotIn("", n)  # hidden SSID dropped
        self.assertFalse(n["Guest"].secure)
        self.assertEqual(n["Guest"].signal, 0)
        self.assertEqual(len(n), 4)

    def test_sorted_current_first_then_signal(self):
        order = [x.ssid for x in net.parse_wifi_list(fx("wifi_list_messy.txt"))]
        self.assertEqual(order[0], "Home\\Net")
        self.assertEqual(order[1], "Neighbour")

    def test_empty_and_error(self):
        self.assertEqual(net.parse_wifi_list(""), [])
        self.assertEqual(net.parse_wifi_list(None), [])
        self.assertEqual(net.parse_wifi_list("Error: NetworkManager is not running."), [])


class Misc(unittest.TestCase):
    def test_radio(self):
        self.assertTrue(net.parse_radio(fx("wifi_radio.txt")))
        self.assertFalse(net.parse_radio("disabled\n"))
        self.assertIsNone(net.parse_radio(""))
        self.assertIsNone(net.parse_radio("Error: x"))

    def test_active(self):
        self.assertEqual(net.parse_active(fx("nmcli_dev.txt")), ("wlp0s20f3", "Dracu Fi"))
        self.assertEqual(net.parse_active("wlan0:wifi:disconnected:\n"), (None, None))
        self.assertEqual(net.parse_active("wlan0:wifi:connecting (getting IP configuration):Home\n"), (None, None))
        self.assertEqual(net.parse_active(""), (None, None))

    def test_active_name_with_colon(self):
        self.assertEqual(net.parse_active("wlan0:wifi:connected:My\\:Net\n"), ("wlan0", "My:Net"))

    def test_ip(self):
        self.assertEqual(net.parse_ip(fx("nmcli_ip.txt")), "10.27.27.27")
        self.assertEqual(net.parse_ip(""), "")

    def test_saved(self):
        s = net.parse_saved(fx("nmcli_conns.txt"))
        self.assertIn("Dracu Fi", s)
        self.assertIn("Paku F5", s)
        self.assertNotIn("lo", s)

    def test_error_line(self):
        self.assertEqual(net.one_line_error("Error: Connection activation failed: Secrets were required\nmore"),
                         "Connection activation failed: Secrets were required")
        self.assertEqual(net.one_line_error(""), "Could not connect")
        self.assertLessEqual(len(net.one_line_error("Error: " + "x" * 200)), 60)


if __name__ == "__main__":
    unittest.main()
