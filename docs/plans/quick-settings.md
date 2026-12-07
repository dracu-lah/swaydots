# Quick settings panel (qs)

Decided with the user over 5 grill rounds, 2026-12-08. Look: iOS Control Centre, dark rounded tiles,
active tile white fill with black glyph, Phosphor "regular" icons (fill on active tiles), pitch-black theme, System card (Wi-Fi + IP, CPU, temp, mem, disk).

## Task A: the panel (worker) model: sonnet, high. files: `.config/waybar/scripts/qs/**` only

Done when: `qs.py --toggle` opens/closes the panel; `python3 -m unittest discover -s tests` passes in `qs/`;
`qs.py --screenshot out.png [--state demo]` renders the panel offscreen (like `kcal/kcal.py --screenshot`);
shellcheck clean on any shell. Reuse kcal's patterns (read `.config/waybar/scripts/kcal/kcal.py`: layer-shell
setup, pid-file toggle, backdrop for outside-click close, offscreen shot).

### Window
- GTK3 + gtk-layer-shell, OVERLAY layer, anchored top-right, margin 6, about 380 px wide, height fits content,
  scrolls when taller than the output. Opens on the focused output (map `swaymsg -t get_workspaces` focused
  output name to a Gdk monitor; fallback primary). Fade in 120 ms, no slide.
- Closes on: tap outside (full-screen transparent backdrop under it), Esc, a second `--toggle`, SIGTERM.
  Opening it closes the kcal calendar if open (`kcal.py --toggle` pid file at `$XDG_RUNTIME_DIR/kcal.pid`).
- Keyboard: Tab / arrows move focus, sliders react to arrows, visible focus ring, text 14 px or more, contrast 4.5:1.
- Remember which collapsed rows are open in `~/.cache/qs/state.json`.

### Look
- Panel bg `rgba(28,28,30,0.96)`, radius 22 px, 1 px border `rgba(255,255,255,0.08)`. Tiles `#2c2c2e`, radius 18 px.
  Active tile: fill `#ffffff`, glyph and label `#000000`. Muted/off: dimmed. Font: JetBrainsMono Nerd Font.
- Icons are `icons/*.svg` (Phosphor regular + `-fill` variants, MIT, `currentColor`): recolour by replacing `currentColor` in the SVG text
  before loading (GdkPixbuf svg loader from a stream). Names: wifi-high wifi-slash bluetooth bluetooth-slash
  moon-stars coffee bell bell-slash microphone microphone-slash camera record speaker-high speaker-low
  speaker-slash sun keyboard battery-full battery-charging battery-low lightning lock-simple moon power
  arrow-clockwise clipboard-text eyedropper caret-down caret-up check gauge leaf rocket-launch
  sliders-horizontal headphones monitor-play x warning. (Being downloaded by the main session; if one is missing,
  skip it and list it in your reply. Do not call external APIs.)

### Content, top to bottom
1. VOLUME slider: iOS style big rounded fill slider, speaker icon inside the left end; icon taps = mute;
   max 100% (keys may boost to 150%, the slider shows full); muted = struck speaker + greyed fill.
   Use `wpctl` (`@DEFAULT_AUDIO_SINK@`). BRIGHTNESS slider: `brightnessctl -m`, 1..100 (never 0).
2. Tiles 4 x 2: Wifi, Bluetooth, Night light, Keep awake / DND, Mic mute, Screenshot, Record. Label under glyph,
   wifi and bluetooth tiles show the network or device name. Wifi: `nmcli radio wifi on|off`. Bluetooth: `rfkill`
   + `bluetoothctl`. Night light: `~/.config/waybar/scripts/toggle_night_light.sh toggle` (then `pkill -RTMIN+9 waybar`).
   Keep awake: new script `~/.config/sway/scripts/keep-awake.sh on|off|toggle|status` (write it: on = `pkill -x swayidle`,
   off = start swayidle exactly as in `~/.config/sway/config` line `exec swayidle -w ...`; move that command into
   `~/.config/sway/scripts/idle-start.sh` that both use; status = `pgrep -x swayidle`). DND: `swaync-client -d -sw`
   state via `swaync-client -D`. Mic mute: `wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle`.
   Screenshot and Record: close the panel first, then `~/.config/sway/scripts/screenshot -s` / `record.sh`.
3. Collapsed rows (a row shows its current value, a chevron, opens inline in one tap):
   OUTPUT device and INPUT device (`pactl -f json list sinks|sources`, `pactl set-default-sink`),
   WIFI networks (`nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY dev wifi list`, tap connects with
   `nmcli dev wifi connect`; a new secured network opens `nm-connection-editor`; failures show a one line error),
   BLUETOOTH devices (`bluetoothctl devices` + `info`, tap connects/disconnects),
   POWER PROFILE (Saver / Auto / Performance via `~/.config/sway/scripts/power-profile.sh`-style forcing:
   `sudo auto-cpufreq --force=powersave|reset|performance`, current from `auto-cpufreq --get-state`; the sudoers rule exists),
   DND TIMER (off, 30 min, 1 hour, until tomorrow 08:00; `swaync-client -dn`/`-df` plus a detached
   `sleep N; swaync-client -df` job, kill the older timer),
   NIGHT LIGHT temperature (Warm 4500 / Warmer 3500 / Off: restart `wlsunset -t T -T 6500 -S 00:00 -s 00:01 -d 1`),
   MIC level slider, KEYBOARD BACKLIGHT (`brightnessctl -d dell::kbd_backlight`, steps off/low/high),
   PER-APP VOLUME (`pactl -f json list sink-inputs`, one slider per app),
   BATTERY detail (`/sys/class/power_supply/BAT*`: time left, health = energy_full/energy_full_design, cycles, and the
   note "Charging is limited to 80% in the BIOS"),
   SHORTCUTS: Clipboard history (`~/.config/sway/scripts/clipboard.sh`), Colour picker (`wl-color-picker clipboard`).
4. Power row: Lock (`loginctl lock-session`), Sleep (`systemctl suspend`) act at once; Restart (`systemctl reboot`) and
   Shut down (`systemctl poweroff`) turn into "CONFIRM?" for 3 s, a second tap confirms, then revert.

### Battery glyph (shared, owned by the main session)
`~/.config/waybar/scripts/battery-icon.sh render <pct 0-100> <state> [frame 0|1]` prints an Apple-style battery SVG to
stdout (28x14 viewBox: rounded body, nub, fill in the level, white; green `#30d158` with a black bolt when state is
`charging` or `full`; red `#ff453a` at 20% or less on `discharging`; frame 1 dims the bolt for the charging pulse).
States: `discharging`, `charging`, `full`. In the panel's BATTERY row show this glyph (about 56 px wide) next to the
percentage, and animate the charging pulse by alternating frame 0/1 every 700 ms with a GLib timeout (only while the
row is visible). Load the SVG from the string via GdkPixbuf stream. The script is written by the main session; call it
with the `run()` helper and cache by (pct, state, frame).

### Structure and tests
- Pure data modules with parsers that take the command output as a string (unit-testable): `audio.py`, `net.py`,
  `bt.py`, `power.py`, `battery.py`; every external command goes through one `run()` helper with a timeout so a hung
  tool never freezes the UI; missing tools (no bluetooth, no wifi, no keyboard backlight) hide that row/tile.
- `tests/` with fixtures (real captured output) for each parser; empty, one item, many items, and error cases.
- Never use sudo except the auto-cpufreq rule above. Do not move the user's cursor in tests. No commits.
- zsh is the user's shell: quote globs, use `>|` to overwrite, scripts get `#!/usr/bin/env bash`.

## Task B: bar, swaync, osd (own square block, replaced wob), keybinds (main session)
Right-aligned bar, wifi name + IP as text, BAT and NOTIFS buttons, swaync config and CSS, wob, osd.sh, keybinds
(Super+N notifications, Super+Shift+N DND, Super+A panel), calendar tap-to-open, dunst off, AGENTS.md/README/setup.sh.

## Progress
- [x] A: panel (not committed). `qs.py --toggle|--screenshot`, 49 unit tests pass (`python3 -m unittest discover -s tests` in `qs/`),
  shellcheck clean on `keep-awake.sh`, `idle-start.sh`; `config` now does `exec ~/.config/sway/scripts/idle-start.sh`.
  Screenshot states: `--state demo|muted|missing|streams|charging`, `--expand all|id,id`, `--scale 2`.
  Checked the real layer-shell window in a headless sway (top right, 380 px, margin 6, scroll cap, toggle and SIGTERM close).
  Decisions: backdrop + EXCLUSIVE keyboard mode; tile labels Night/Awake/Capture/Record (14 px width limit); mic tile
  "active" = muted; power profile uses `sudo -n auto-cpufreq --force=...` (not run, sudo); DND timer job + pid in
  `$XDG_RUNTIME_DIR/qs-dnd-timer.json`; panel re-reads state every 3 s while open.
  Untested here: Esc and Tab focus ring (headless seat has no keyboard), real wifi/bt connect, power profile, timers.
- [x] B: bar (right-aligned, icons + values, wifi name + IP, Apple-style battery glyph), swaync swapped in (dunst stopped, files kept), keybinds Super+N / Super+Shift+N / Super+Shift+A, scale 1.25 on eDP-1, bar 32 px. Still the user: `sudo dnf install wob` (volume/brightness bar), optional `google-noto-serif-malayalam-fonts`.
  - [x] B (worker, uncommitted): `.config/swaync/{config.json,style.css}`, `.config/wob/wob.ini`, `sway/scripts/{wob-start.sh,battery-alert.sh,osd.sh}`. Left for main: sway config (exec wob-start.sh, battery-alert.sh, swaync, keybinds), daemon swap, install wob. Verify live: toast top offset (CSS margin 42px on `.floating-notifications`; remove if sway already offsets for the bar), `control-center-height -1` scrolls when long.
- [x] Sound popovers: `qs.py --toggle --section out|in` (waybar speaker and mic icons) show only volume or mic slider + its device list expanded (out also App volume); filter in `panel.SECTIONS` / `section_visible`, `--screenshot ... --section` works too; checked in screenshots and live on HDMI-A-1 (opens flush top right, second toggle closes, no process left).
