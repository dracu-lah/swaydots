"""What the panel reads and does. Backend talks to the machine; DemoBackend serves fixed data for
screenshots and does nothing on actions."""
import datetime as dt
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

import audio
import battery
import bt
import net
import power
import proc
import stats


@dataclass
class Snapshot:
    sink: Optional[audio.Level] = None
    source: Optional[audio.Level] = None
    brightness: Optional[power.Backlight] = None
    kbd: Optional[power.Backlight] = None
    wifi_on: Optional[bool] = None
    ssid: str = ""
    ip: str = ""
    bt_on: Optional[bool] = None
    bt_name: str = ""
    night: Optional[int] = None
    awake: bool = False
    dnd: Optional[bool] = None
    timer_until: Optional[dt.datetime] = None
    profile: Optional[str] = None
    sinks: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    streams: list = field(default_factory=list)
    battery: Optional[battery.Battery] = None
    recording: bool = False
    stats: Optional[stats.Stats] = None


def _safe(fn):
    try:
        return fn()
    except Exception:  # a broken tool must never take the panel down
        return None


class Backend:
    sync = False  # True: bg() runs inline (demo, tests)
    dry = False

    def snapshot(self, slow=True, profile=None):
        """slow=False skips the slow power-profile query (0.4 s) and uses `profile` instead: for the first paint."""
        jobs = {
            "sink": audio.sink, "source": audio.source, "brightness": power.brightness, "kbd": power.kbd,
            "wifi_on": net.radio, "active": net.active, "bt_on": bt.powered, "bt_name": bt.connected_name,
            "night": power.night_temp, "awake": power.awake, "dnd": power.dnd, "timer_until": power.timer_until,
            "profile": power.profile if slow and proc.have("auto-cpufreq") else (lambda: profile),
            "sinks": audio.sinks, "sources": audio.sources, "streams": audio.streams, "battery": battery.read,
            "recording": lambda: proc.out(["pgrep", "-x", "wf-recorder"]) is not None,
            "stats": stats.read,
        }
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {k: ex.submit(_safe, fn) for k, fn in jobs.items()}
            r = {k: f.result() for k, f in futs.items()}
        ssid, ip = r["active"] or ("", "")
        return Snapshot(
            sink=r["sink"], source=r["source"], brightness=r["brightness"], kbd=r["kbd"],
            wifi_on=r["wifi_on"], ssid=ssid, ip=ip, bt_on=r["bt_on"], bt_name=(r["bt_name"] or "") if r["bt_on"] else "",
            night=r["night"], awake=bool(r["awake"]), dnd=r["dnd"], timer_until=r["timer_until"],
            profile=r["profile"], sinks=r["sinks"] or [], sources=r["sources"] or [], streams=r["streams"] or [],
            battery=r["battery"], recording=bool(r["recording"]), stats=r["stats"])

    def wifi_networks(self):
        """(networks, saved connection names); rescans first so the list is fresh."""
        net.rescan()
        return net.networks(), net.saved()

    def bt_devices(self):
        return bt.devices()

    def do(self, fn, *args):
        return fn(*args)

    def spawn(self, argv, delay=0.0):
        return proc.spawn(argv, delay)

    def bg(self, fn, done=None):
        """Run fn off the UI thread; done(result) is called back on the GLib main loop."""
        from gi.repository import GLib

        def work():
            res = _safe(fn)
            if done:
                GLib.idle_add(lambda: (done(res), False)[1])
        if self.sync:
            res = _safe(fn)
            if done:
                done(res)
        else:
            threading.Thread(target=work, daemon=True).start()


class DemoBackend(Backend):
    """Fixed data. Variants: demo, muted, missing, streams."""
    sync = True
    dry = True

    def __init__(self, variant="demo"):
        self.variant = variant

    def snapshot(self, slow=True, profile=None):
        v = self.variant
        sinks = [audio.Device("spk", "Built-in Audio Analog Stereo", 62, False, True),
                 audio.Device("hdmi", "HDMI / DisplayPort 1", 100, False),
                 audio.Device("bt", "WH-1000XM4", 40, False)]
        sources = [audio.Device("mic", "Built-in Audio Analog Stereo", 55, False, True),
                   audio.Device("hs", "WH-1000XM4 Headset", 70, False)]
        s = Snapshot(
            sink=audio.Level(62, False), source=audio.Level(55, False),
            brightness=power.Backlight("intel_backlight", 64, 61440, 96000), kbd=power.Backlight("dell::kbd_backlight", 1, 1, 2),
            wifi_on=True, ssid="Dracu Fi", ip="10.27.27.27", bt_on=True, bt_name="WH-1000XM4",
            night=None, awake=False, dnd=False, profile="reset", sinks=sinks, sources=sources, streams=[],
            battery=battery.Battery(82, "discharging", 3.4, 91, 112),
            stats=stats.Stats(cpu=44, temp=74, mem_used=17.7, mem_total=30.8, disk_used=259, disk_total=499,
                              load="3.10 3.42 3.38", uptime="3d 4h"))
        if v == "muted":
            s.sink, s.source = audio.Level(62, True), audio.Level(55, True)
            sinks[0].muted = sources[0].muted = True
            s.battery = battery.Battery(14, "discharging", 0.4, 88, 240)
            s.dnd, s.night, s.awake = True, 4500, True
            s.timer_until = dt.datetime.now() + dt.timedelta(minutes=30)
            s.profile = "powersave"
            s.stats.cpu, s.stats.temp = 91, 94
        elif v == "missing":
            s.wifi_on = s.bt_on = s.kbd = None
            s.ssid = s.ip = s.bt_name = ""
            s.sources = []
            s.source = None
        elif v == "streams":
            s.streams = [audio.Stream(112, "Firefox", "Lofi stream", 50, False), audio.Stream(130, "mpv", "", 100, True)]
        elif v == "charging":
            s.battery = battery.Battery(47, "charging", 1.2, 91, 112)
            s.recording = True
        return s

    def wifi_networks(self):
        n = [net.Network("Dracu Fi", 89, True, True), net.Network("Keralavision-Wifi-2.4G", 62, True),
             net.Network("CORONA WiFi", 40, True), net.Network("Cafe Guest", 28, False)]
        return n, {"Dracu Fi", "CORONA WiFi"}

    def bt_devices(self):
        return [bt.Device("41:42", "WH-1000XM4", True), bt.Device("00:1B", "Logitech MX Keys"),
                bt.Device("AA:BB", "JBL Flip 6")]

    def do(self, fn, *args):
        return ""

    def spawn(self, argv, delay=0.0):
        return True
