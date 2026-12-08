import json
import os
import tempfile
import unittest

import helpers  # noqa: F401

import audio
import backend
import panel


class State(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "qs", "state.json")
            panel.save_state({"open": ["wifi", "battery"]}, path)
            self.assertEqual(panel.load_state(path), {"open": ["wifi", "battery"]})

    def test_missing_and_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(panel.load_state(os.path.join(d, "nope.json")), {"open": []})
            bad = os.path.join(d, "bad.json")
            with open(bad, "w") as f:
                f.write("{not json")
            self.assertEqual(panel.load_state(bad), {"open": []})
            with open(bad, "w") as f:
                json.dump([1, 2], f)
            self.assertEqual(panel.load_state(bad), {"open": []})


class Look(unittest.TestCase):
    def test_volume_icon(self):
        self.assertEqual(panel.vol_icon(None), "speaker-slash")
        self.assertEqual(panel.vol_icon(audio.Level(80, True)), "speaker-slash")
        self.assertEqual(panel.vol_icon(audio.Level(0, False)), "speaker-slash")
        self.assertEqual(panel.vol_icon(audio.Level(20, False)), "speaker-low")
        self.assertEqual(panel.vol_icon(audio.Level(70, False)), "speaker-high")


class Demo(unittest.TestCase):
    def test_variants(self):
        for v in ("demo", "muted", "missing", "streams", "charging"):
            s = backend.DemoBackend(v).snapshot()
            self.assertIsNotNone(s.battery)
        self.assertIsNone(backend.DemoBackend("missing").snapshot().wifi_on)
        self.assertEqual(len(backend.DemoBackend("streams").snapshot().streams), 2)
        self.assertTrue(backend.DemoBackend("muted").snapshot().sink.muted)


class Section(unittest.TestCase):
    VIS = {rid: True for rid, _i, _t in panel.ROWS}

    def test_full_panel_untouched(self):
        self.assertEqual(panel.section_visible(self.VIS, None), self.VIS)

    def test_out_and_in_filter(self):
        shown = lambda s: {k for k, v in panel.section_visible(self.VIS, s).items() if v}  # noqa: E731
        self.assertEqual(shown("out"), {"out"})
        self.assertEqual(shown("in"), {"in"})

    def test_wifi_and_bluetooth_popovers_show_only_their_row(self):
        shown = lambda s: {k for k, v in panel.section_visible(self.VIS, s).items() if v}  # noqa: E731
        self.assertEqual(shown("wifi"), {"wifi"})
        self.assertEqual(shown("bt"), {"bt"})

    def test_filter_keeps_hidden_rows_hidden(self):
        vis = dict(self.VIS, out=False)
        self.assertFalse(panel.section_visible(vis, "out")["out"])
        self.assertFalse(panel.section_visible(vis, "out")["apps"])  # per-app volume lives in pavucontrol, not the popover

    def test_sections_are_real_rows(self):
        ids = {rid for rid, _i, _t in panel.ROWS}
        for rows in panel.SECTIONS.values():
            self.assertTrue(set(rows) <= ids)


if __name__ == "__main__":
    unittest.main()
