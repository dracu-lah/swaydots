import json
import os
import tempfile
import unittest

import helpers  # noqa: F401  (puts the qs folder on sys.path)

import notiflog


def args(summary="Hi", body="", app="app", replaces=0, hints=None, icon=""):
    return (app, replaces, icon, summary, body, [], hints or {}, -1)


class Parse(unittest.TestCase):
    def test_basic(self):
        rec, rep = notiflog.parse_notify(args("Title", "Text", hints={"urgency": 2}), now=1000)
        self.assertEqual((rec["app"], rec["summary"], rec["body"], rec["urgency"], rec["time"]),
                         ("app", "Title", "Text", 2, 1000))
        self.assertEqual(rep, 0)

    def test_default_urgency_and_bad_hint(self):
        self.assertEqual(notiflog.parse_notify(args())[0]["urgency"], 1)
        self.assertEqual(notiflog.parse_notify(args(hints={"urgency": 9}))[0]["urgency"], 1)

    def test_osd_noise_and_empty_skipped(self):
        self.assertIsNone(notiflog.parse_notify(args(hints={"x-canonical-private-synchronous": "vol"})))
        self.assertIsNone(notiflog.parse_notify(args("", "")))
        self.assertIsNone(notiflog.parse_notify(("too", "short")))

    def test_transient_kept(self):
        self.assertIsNotNone(notiflog.parse_notify(args(hints={"transient": True})))

    def test_markup(self):
        self.assertEqual(notiflog.strip_markup('<b>bold</b> &amp; <i>it</i> <a href="x">link</a>'), "bold & it link")
        self.assertEqual(notiflog.strip_markup("a<br/>b"), "a\nb")
        self.assertEqual(notiflog.strip_markup("1 < 2"), "1 < 2")
        self.assertEqual(notiflog.strip_markup(None), "")
        self.assertEqual(notiflog.parse_notify(args("<b>S</b>", "<u>B</u>"))[0]["summary"], "S")


class Track(unittest.TestCase):
    def test_reply_matching(self):
        t = notiflog.Tracker()
        t.on_call(":1.5", 7, args("one"), now=1)
        t.on_call(":1.6", 7, args("two"), now=2)
        self.assertFalse(t.on_return(":1.9", 7, (3,)))  # unknown caller
        self.assertTrue(t.on_return(":1.6", 7, (11,)))
        self.assertTrue(t.on_return(":1.5", 7, (12,)))
        self.assertEqual([(r["id"], r["summary"]) for r in t.records], [(12, "one"), (11, "two")])
        self.assertFalse(t.on_return(":1.5", 7, (12,)))  # already consumed

    def test_replace(self):
        t = notiflog.Tracker()
        t.on_call(":1.5", 1, args("a"), now=1)
        t.on_return(":1.5", 1, (4,))
        t.on_call(":1.5", 2, args("b"), now=2)
        t.on_return(":1.5", 2, (5,))
        t.on_call(":1.5", 3, args("a2", replaces=4), now=3)
        t.on_return(":1.5", 3, (4,))
        self.assertEqual([(r["id"], r["summary"]) for r in t.records], [(4, "a2"), (5, "b")])

    def test_replace_with_new_id(self):
        recs = notiflog.apply_notify([{"id": 4}], {"summary": "x"}, 9, replaces=4)
        self.assertEqual([r["id"] for r in recs], [9])

    def test_closed(self):
        t = notiflog.Tracker([{"id": 1}, {"id": 2}])
        self.assertFalse(t.on_closed(1, 1))  # a toast timing out keeps history
        self.assertTrue(t.on_closed(1, 2))
        self.assertTrue(t.on_closed(2, 3))
        self.assertFalse(t.on_closed(99, 2))
        self.assertEqual(t.records, [])

    def test_cap(self):
        recs = []
        for i in range(1, 131):
            recs = notiflog.apply_notify(recs, {"summary": str(i)}, i)
        self.assertEqual(len(recs), 100)
        self.assertEqual((recs[0]["id"], recs[-1]["id"]), (130, 31))


class Age(unittest.TestCase):
    def test_texts(self):
        now = 1_000_000
        for secs, want in [(0, "now"), (59, "now"), (60, "1 min"), (300, "5 min"), (7200, "2 h"),
                           (86400, "yesterday"), (3 * 86400, "3 d"), (-5, "now")]:
            self.assertEqual(notiflog.age_text({"time": now - secs}, now), want)


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = self.tmp.name
        self.calls = []
        self.old_call = notiflog._swaync
        notiflog._swaync = lambda method, a=None: self.calls.append((method, a))

    def tearDown(self):
        notiflog._swaync = self.old_call
        if self.old is None:
            del os.environ["XDG_RUNTIME_DIR"]
        else:
            os.environ["XDG_RUNTIME_DIR"] = self.old
        self.tmp.cleanup()

    def test_missing_and_corrupt(self):
        self.assertEqual(notiflog.load(), [])
        with open(notiflog.log_path(), "w") as f:
            f.write("{not json")
        self.assertEqual(notiflog.load(), [])
        with open(notiflog.log_path(), "w") as f:
            json.dump({"a": 1}, f)
        self.assertEqual(notiflog.load(), [])
        with open(notiflog.log_path(), "w") as f:
            json.dump([{"id": 1}, "junk", {"nope": 2}], f)
        self.assertEqual(notiflog.load(), [{"id": 1}])

    def test_save_load_atomic(self):
        notiflog.save([{"id": 3, "summary": "x"}])
        self.assertEqual(notiflog.load()[0]["summary"], "x")
        self.assertFalse(os.path.exists(notiflog.log_path() + ".tmp"))

    def test_dismiss(self):
        notiflog.save([{"id": 1}, {"id": 2}])
        notiflog.dismiss(1)
        self.assertEqual(notiflog.load(), [{"id": 2}])
        self.assertEqual(self.calls, [("CloseNotification", 1)])

    def test_clear(self):
        notiflog.save([{"id": 1}, {"id": 2}])
        notiflog.clear()
        self.assertEqual(notiflog.load(), [])
        self.assertEqual(self.calls, [("CloseAllNotifications", None)])

    def test_never_raises(self):
        notiflog._swaync = self.old_call  # the real call, no bus or no swaync: must be swallowed
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent"
        try:
            notiflog.dismiss(5)
            notiflog.clear()
        finally:
            os.environ.pop("DBUS_SESSION_BUS_ADDRESS")


class FindWindow(unittest.TestCase):
    TREE = {"nodes": [{"nodes": [
        {"id": 11, "pid": 1, "app_id": "Alacritty", "nodes": []},
        {"id": 12, "pid": 2, "app_id": "org.telegram.desktop", "nodes": []},
        {"id": 13, "pid": 3, "app_id": None, "window_properties": {"class": "Zen"}, "nodes": []}]}], "floating_nodes": []}

    def test_desktop_entry_matches_app_id(self):
        self.assertEqual(notiflog.find_window(self.TREE, {"entry": "org.telegram.desktop", "app": "Telegram Desktop"}), 12)

    def test_app_name_is_the_fallback(self):
        self.assertEqual(notiflog.find_window(self.TREE, {"entry": "", "app": "alacritty"}), 11)
        self.assertEqual(notiflog.find_window(self.TREE, {"entry": "", "app": "Telegram"}), 12)  # contained in the app_id

    def test_x11_class_and_no_match(self):
        self.assertEqual(notiflog.find_window(self.TREE, {"entry": "zen.desktop", "app": ""}), 13)
        self.assertIsNone(notiflog.find_window(self.TREE, {"entry": "", "app": "Signal"}))
        self.assertIsNone(notiflog.find_window(self.TREE, {"entry": "", "app": ""}))

    def test_short_names_do_not_match_by_substring(self):
        self.assertIsNone(notiflog.find_window(self.TREE, {"entry": "", "app": "al"}))

    def test_desktop_entry_is_logged(self):
        rec, _ = notiflog.parse_notify(["Telegram", 0, "", "Hi", "x", [], {"desktop-entry": "org.telegram.desktop"}, -1])
        self.assertEqual(rec["entry"], "org.telegram.desktop")


if __name__ == "__main__":
    unittest.main()
