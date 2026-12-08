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


class Actions(unittest.TestCase):
    def test_signal_icon(self):
        self.assertEqual([net.signal_icon(x) for x in (95, 70, 69, 45, 44, 20, 19, 0)],
                         ["wifi-high", "wifi-high", "wifi-medium", "wifi-medium", "wifi-low", "wifi-low", "wifi-none", "wifi-none"])

    def test_friendly_error(self):
        self.assertEqual(net.friendly_error("Error: Connection activation failed: Secrets were required, but not provided."), "Wrong password")
        self.assertEqual(net.friendly_error("Error: No network with SSID 'x' found."), "Network not in range")
        self.assertEqual(net.friendly_error("Error: Timeout expired (90 seconds)"), "Timed out, try again")
        self.assertEqual(net.friendly_error(""), "Could not connect")

    def test_new_secured_network_needs_a_password(self):
        n = net.Network("Cafe", 60, True)
        self.assertEqual(net.connect(n, set()), "Password needed")  # no nmcli call is made

    def test_password_never_reaches_argv(self):
        calls = []
        real = net.proc.run
        net.proc.run = lambda argv, timeout=3.0, stdin_text=None: (calls.append((argv, stdin_text)), (0, "", ""))[1]
        try:
            self.assertEqual(net.connect(net.Network("Cafe", 60, True), set(), password="hunter2"), "")
            self.assertEqual(net.connect(net.Network("Hid", 0, True), set(), password="pw", hidden=True), "")
        finally:
            net.proc.run = real
        self.assertNotIn("hunter2", " ".join(calls[0][0]))
        self.assertEqual(calls[0][1], "hunter2\n")
        self.assertEqual(calls[1][0][-2:], ["hidden", "yes"])

    def test_saved_network_connects_without_password(self):
        calls = []
        real = net.proc.run
        net.proc.run = lambda argv, timeout=3.0, stdin_text=None: (calls.append(argv), (0, "", ""))[1]
        try:
            self.assertEqual(net.connect(net.Network("Home", 80, True), {"Home"}), "")
        finally:
            net.proc.run = real
        self.assertEqual(calls[0], ["nmcli", "dev", "wifi", "connect", "Home"])


class ConnectedRow(unittest.TestCase):
    def test_ip_on_the_connected_line(self):
        import wifi_ui
        self.assertEqual(wifi_ui.connected_line("10.27.27.27"), "Connected  \u00b7  10.27.27.27")
        self.assertEqual(wifi_ui.connected_line(""), "Connected")
        self.assertEqual(wifi_ui.connected_line(None), "Connected")


if __name__ == "__main__":
    unittest.main()
