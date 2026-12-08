import unittest

import helpers  # noqa: F401

from gi.repository import GLib

import bluez
import bt_ui

OBJS = {
    "/org/bluez": {"org.bluez.AgentManager1": {}},
    "/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": True}},
    "/org/bluez/hci0/dev_41": {"org.bluez.Device1": {"Address": "41:42:4B:01:02:03", "Alias": "WH-1000XM4", "Icon": "audio-headset",
                                                      "Paired": True, "Connected": True, "Trusted": True, "RSSI": -48},
                               "org.bluez.Battery1": {"Percentage": 85}},
    "/org/bluez/hci0/dev_5C": {"org.bluez.Device1": {"Address": "5C:E9:1E:01:02:03", "Alias": "5C-E9-1E-01-02-03", "Icon": "phone",
                                                      "Paired": False, "RSSI": -60}},
    "/org/bluez/hci0/dev_00": {"org.bluez.Device1": {"Address": "00:1B:44:11:3A:B7", "Alias": "MX Keys", "Icon": "input-keyboard",
                                                      "Paired": True, "Connected": False}},
}


class Parse(unittest.TestCase):
    def test_objects(self):
        adapter, devs = bluez.parse_objects(OBJS)
        self.assertEqual(adapter, "/org/bluez/hci0")
        self.assertEqual([d.name for d in devs], ["WH-1000XM4", "MX Keys", "5C-E9-1E-01-02-03"])  # connected, paired, rest
        self.assertEqual(devs[0].battery, 85)
        self.assertIsNone(devs[1].battery)
        self.assertTrue(devs[0].named)
        self.assertFalse(devs[2].named)  # BlueZ only knows the address: not listed as a device to pair

    def test_no_adapter(self):
        self.assertEqual(bluez.parse_objects({"/org/bluez": {}}), (None, []))

    def test_icons(self):
        names = {i: bluez.phosphor_icon(i) for i in ("audio-headset", "audio-headphones", "audio-card", "input-mouse",
                                                     "input-keyboard", "phone", "input-gaming", "computer", "", "weird")}
        self.assertEqual(names, {"audio-headset": "headphones", "audio-headphones": "headphones", "audio-card": "speaker-hifi",
                                 "input-mouse": "mouse", "input-keyboard": "keyboard", "phone": "device-mobile",
                                 "input-gaming": "game-controller", "computer": "laptop", "": "bluetooth", "weird": "bluetooth"})
        self.assertTrue(bluez.is_audio("audio-card"))
        self.assertFalse(bluez.is_audio("phone"))

    def test_errors(self):
        self.assertEqual(bluez.friendly_error("GDBus.Error:org.bluez.Error.AuthenticationFailed: Authentication Failed"),
                         "Pairing failed (wrong code?)")
        self.assertEqual(bluez.friendly_error("org.bluez.Error.AuthenticationCanceled"), "Pairing was cancelled")
        self.assertEqual(bluez.friendly_error("something else"), "Could not complete that")

    def test_device_names_are_made_safe(self):
        self.assertEqual(bluez.safe_name("--urgency=critical"), "urgency=critical")
        self.assertEqual(bluez.safe_name("<b>Evil</b>\x1b[31m & co"), "b Evil /b [31m   co")
        self.assertNotIn("<", bluez.safe_name("<b>x</b>"))
        self.assertNotIn("\x1b", bluez.safe_name("a\x1bb"))
        self.assertEqual(bluez.safe_name(""), "A device")
        self.assertTrue(len(bluez.safe_name("x" * 200)) <= 43)

    def test_row_subtitle(self):
        a, devs = bluez.parse_objects(OBJS)
        self.assertEqual(bt_ui.sub_text(devs[0]), "Connected  ·  85%")
        self.assertEqual(bt_ui.sub_text(devs[1]), "Paired")
        self.assertEqual(bt_ui.sub_text(devs[2]), "Tap to pair")


class FakeInv:
    def __init__(self):
        self.value, self.error = "unset", None

    def return_value(self, v):
        self.value = v

    def return_dbus_error(self, name, msg):
        self.error = name


class Agent(unittest.TestCase):
    def setUp(self):
        self.agent = bluez.Agent()
        self.seen = []
        self.agent.attach(self.seen.append)

    def test_confirmation_accept(self):
        inv = FakeInv()
        req = bluez.Request("confirm", "/d", "Pixel", "123456", inv)
        self.agent.set_pending(req)
        self.assertIs(self.seen[-1], req)
        req.accept()
        self.assertIsNone(inv.value)  # an empty reply = yes
        self.assertIsNone(inv.error)

    def test_reject_and_only_once(self):
        inv = FakeInv()
        req = bluez.Request("confirm", "/d", "Pixel", "123456", inv)
        req.reject()
        req.accept()  # too late: the first answer stands
        self.assertEqual(inv.error, "org.bluez.Error.Rejected")

    def test_pin_and_passkey_values(self):
        i1, i2 = FakeInv(), FakeInv()
        bluez.Request("pin", "/d", "Kbd", "", i1).accept("0000")
        bluez.Request("passkey", "/d", "Kbd", "", i2).accept("123456")
        self.assertEqual(i1.value.unpack(), ("0000",))
        self.assertEqual(i2.value.unpack(), (123456,))

    def test_popover_closing_with_a_question_open_says_no(self):
        inv = FakeInv()
        self.agent.set_pending(bluez.Request("confirm", "/d", "Pixel", "123456", inv))
        self.agent.detach(self.seen.append)
        self.assertEqual(inv.error, "org.bluez.Error.Rejected")
        self.assertIsNone(self.agent.pending)

    def test_nobody_listening_tells_the_daemon_which_request(self):
        agent = bluez.Agent()
        called = []
        agent.on_nobody = called.append
        req = bluez.Request("pin", "/d", "Kbd", "", FakeInv())
        agent.set_pending(req)
        self.assertEqual(called, [req])
        self.assertIsNotNone(agent.pending)  # kept, so the popover shows it as soon as it exists

    def test_service_authorisation_only_for_trusted_devices(self):
        agent = bluez.Agent()
        orig = bluez.is_trusted
        try:
            bluez.is_trusted = lambda path: path == "/trusted"
            inv1, inv2 = FakeInv(), FakeInv()
            agent.call(None, None, "/", "", "AuthorizeService", GLib.Variant("(os)", ("/trusted", "uuid")), inv1)
            self.assertIsNone(inv1.value)
            self.assertIsNone(agent.pending)
            agent.call(None, None, "/", "", "AuthorizeService", GLib.Variant("(os)", ("/stranger", "uuid")), inv2)
            self.assertEqual(agent.pending.kind, "authorize")  # asked, not allowed
            self.assertEqual(inv2.value, "unset")
        finally:
            bluez.is_trusted = orig

    def test_clearing_tells_the_listeners(self):
        self.agent.set_pending(bluez.Request("show-passkey", "/d", "Kbd", "123456"))
        self.agent.set_pending(None)
        self.assertIsNone(self.seen[-1])


if __name__ == "__main__":
    unittest.main()
