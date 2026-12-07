import unittest

import helpers
from helpers import fx

import audio


class Wpctl(unittest.TestCase):
    def test_muted(self):
        self.assertEqual(audio.parse_wpctl(fx("wpctl_sink.txt")), audio.Level(85, True))

    def test_unmuted_and_boost(self):
        self.assertEqual(audio.parse_wpctl("Volume: 0.40\n"), audio.Level(40, False))
        self.assertEqual(audio.parse_wpctl(fx("wpctl_boost.txt")).pct, 150)

    def test_garbage_and_empty(self):
        self.assertIsNone(audio.parse_wpctl(""))
        self.assertIsNone(audio.parse_wpctl(None))
        self.assertIsNone(audio.parse_wpctl("Could not connect to PipeWire"))


class Devices(unittest.TestCase):
    def test_sinks_real(self):
        devs = audio.parse_devices(fx("sinks.json"), fx("default_sink.txt"))
        self.assertEqual(len(devs), 1)
        self.assertEqual(devs[0].desc, "Built-in Audio Analog Stereo")
        self.assertTrue(devs[0].default and devs[0].muted)
        self.assertEqual(devs[0].pct, 85)

    def test_sources_drop_monitors(self):
        devs = audio.parse_devices(fx("sources.json"), "", sources=True)
        self.assertEqual([d.name for d in devs], ["alsa_input.pci-0000_00_1f.3.analog-stereo"])
        self.assertEqual(devs[0].pct, 10)
        self.assertFalse(devs[0].default)

    def test_sinks_keep_monitor_named_devices_when_not_sources(self):
        self.assertEqual(len(audio.parse_devices(fx("sources.json"), "")), 2)

    def test_empty_and_broken(self):
        self.assertEqual(audio.parse_devices("[]"), [])
        self.assertEqual(audio.parse_devices(""), [])
        self.assertEqual(audio.parse_devices(None), [])
        self.assertEqual(audio.parse_devices("not json"), [])
        self.assertEqual(audio.parse_devices('{"a":1}'), [])


class Streams(unittest.TestCase):
    def test_none_playing(self):
        self.assertEqual(audio.parse_streams(fx("sink_inputs.json")), [])

    def test_two_apps(self):
        s = audio.parse_streams(fx("sink_inputs_two.json"))
        self.assertEqual([(x.index, x.app, x.pct, x.muted) for x in s],
                         [(112, "Firefox", 50, False), (130, "mpv", 100, True)])
        self.assertEqual(s[0].title, "Lofi stream")

    def test_unknown_app_name(self):
        s = audio.parse_streams('[{"index":5,"properties":{}}]')
        self.assertEqual(s[0].app, "Unknown app")
        self.assertEqual(s[0].pct, 0)


if __name__ == "__main__":
    unittest.main()
