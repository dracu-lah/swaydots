# swaydots: agent notes

Dotfiles for sway on a Dell Latitude 7430. `setup.sh` and the README target Arch (pacman/yay); the
laptop currently runs Fedora 43. Use `dnf` equivalents there.

## Layout

- `.config/`: stowed into `$HOME` with `stow .` (sway, waybar, scripts in `.config/sway/scripts`).
- `system/etc/`: root-owned configs, copied by `setup.sh` (not stowed). Keep these in sync when `/etc` changes.
- `system/bin/`: root diagnostics (`cpu-throttle-diag.sh`, `dell-bios.sh`). Run them in a real terminal: sudo needs a TTY.
- `docs/`: runbooks. Start with `docs/laptop-performance.md` for slowness, battery, heat or charger issues.
- `.stow-local-ignore`: lists everything that must not be symlinked into `$HOME`.

## Rules

- One CPU power manager: auto-cpufreq. Never enable tlp, tuned or power-profiles-daemon next to it.
- Do not use the `performance` governor in auto-cpufreq; it overrides EPP. Use powersave + EPP.
- Battery charge limits are set in the BIOS (Custom 50/80), not by auto-cpufreq.
- Waybar's battery module only mirrors `/sys/class/power_supply`. A wrong charging icon is a
  firmware/charger issue, not a waybar bug.
- `Super+Shift+P` (`power-profile.sh`) cycles the auto-cpufreq override through a NOPASSWD sudoers rule for `/usr/local/bin/auto-cpufreq`.

## Displays

- Both panels are 1920x1080. `eDP-1` (Chimei Innolux, 13.9 in, 158 PPI): scale 1.25, linear filter, no subpixel (grayscale text), at x=0.
  `HDMI-A-1` (ViewSonic VA2432, 24 in, 92 PPI): scale 1.0, its 100 Hz mode, nearest filter, RGB subpixel, at x=1536 (right of the laptop).
  Positions are logical pixels (1536 = the laptop's width at 1.25). If 100 Hz blanks the monitor, use `1920x1080@60Hz` in the `output` line.
- GTK apps render at 2x on the laptop and sway downsamples, which keeps text sharp at 1.25; `~/.config/gtk-3.0/settings.ini` has
  `gtk-xft-rgba=none` to match (RGB subpixel AA would fringe at a fractional scale). Cursor: `seat seat0 xcursor_theme Adwaita 24` (scaled per output).
- Chromium, Firefox and Qt run native Wayland on this install; `$wlenv` (`ELECTRON_OZONE_PLATFORM_HINT=auto`) prefixes `$term` and `$menu` for Electron apps.
  Xwayland apps stay soft at 1.25 (no sway fix); prefer native Wayland builds.

## Bar, popups and notifications

- Waybar: workspaces on the left, the clock (time + date) alone in the centre, and on the right, left to right,
  groups (no divider lines): the tray (the apps' own icons) and the REC badge (they come and go, so they sit at the left end of the right side and shift nothing) | CPU, RAM, temperature
  (waybar's own `cpu`, `memory`, `temperature` modules, icons drawn from `style.css`; CPU in %, RAM as GB used e.g. `12.5G`; yellow at 80 % CPU / 90 % RAM,
  red at 85 °C; every value has a fixed `min-length` so a digit more or less moves nothing) | Wi-Fi icon with the network name (`group/wifi`, name hidden while off or not connected, cut at 16 characters) and the Bluetooth state icon | the Apple-style battery
  glyph + % at the far right (`group/bat`: one button, one hover highlight, padding on the group and a margin between the two, no hover text).
  There is no bell or notification count on the bar: read notifications in the panel's Notifications tab (`Super+N`, or any bar tap then the tab; DND `Super+Shift+N`).
  Wi-Fi and Bluetooth are our own icons (`bar-icon.sh wifi|bluetooth`; nm-applet is no longer started; `blueman-applet` still runs for its pairing agent with its tray icon off: `gsettings set org.blueman.general plugin-list "['!StatusNotifierItem']"`): a tap opens a small popover under the
  icon (`qs.py --toggle --section wifi|bt`: the networks or paired devices, a Turn on / off line, and a button for the full manager,
  `nm-connection-editor` or `blueman-manager`).
  Wi-Fi popover (`wifi_ui.py`): signal bars + lock, inline password box, Forget, Rescan, hidden network. Bluetooth popover (`bt_ui.py`, `bluez.py`, over BlueZ D-Bus):
  paired devices with type icon and battery %, Scan for devices with 'Other devices' to pair, Forget, High quality / Headset sound profile for a connected headset
  (`audio.bt_profiles`), and the pairing questions (PIN, passkey, confirm) asked inside the panel by our own BlueZ agent, which `qs.py --daemon` registers
  (a request from the other end only sends a notification, never opens a window or takes the keyboard; the bar's Bluetooth icon opens the popover with the question, which ignores 'yes' for its first 0.6 s; a service request from a device that is not trusted is asked first, and refused after 55 s). Still untested against real hardware (no controller present when written): once a real pair works, drop
  `exec blueman-applet` from the sway config (it would otherwise hold the default agent). A tap on the battery opens the panel on Settings (the Battery card inside stays closed until tapped) and holds all the battery stats: % and time left,
  watts in use or charging watts, the USB-C adapter watts, health, cycles and the 80 % BIOS limit note (`battery.detail_lines`). A tap on a metric opens the panel.
  The volume and brightness sliders show their level as a number at the right end. Caffeine, brightness, mic and speaker are not on the bar: they are tiles and sliders in the panel (keys still work). The panel also pins a metrics strip
  at the bottom, just above the Lock / Sleep / Log out / Restart / Power off buttons, (`scripts/qs/metrics.py`: CPU, RAM, disk, temperature, battery %, time left, watts; a tap opens btop). The calendar (`kcal.py`) opens
  top-centre, under the clock. Height 28 logical px (35 px on the 1.25 laptop panel).
  Scale: laptop panel 1.25 (13.9 in FHD, about 158 PPI), HDMI monitor 1.0.
- Icons are Phosphor "regular" (outline, like SF Symbols; MIT): `waybar/icons/` (white) for the bar, `waybar/scripts/qs/icons/`
  for the panel, with `-fill` variants for active tiles. Panel theme is pitch black and square everywhere (no rounded corners), no card boxes (`scripts/qs/style.css`).
- One tap does the main thing: a tap on the battery (far right) opens the tabbed quick-settings panel on Settings (`scripts/qs/qs.py --toggle`; `qs.py --daemon`, started by sway, keeps GTK loaded so it opens in about 0.1 s; the panel uses the full height, with Lock / Sleep / Restart / Shut down pinned at the bottom (Restart and Shut down ask first)
  under the bar; `Super+Shift+A` is the same; `Super+Q` toggles the calendar (as the clock does); `Super+X` opens the panel with the power buttons selected (waylogout is retired): the underlined letter (L S O R P) selects a button, Left / Right move, Enter runs it (Log out, Restart and Power off ask first: Enter again confirms, Esc cancels), hover and selection are filled blue (Lock, Sleep) or red (the others), no border; `Super+N` opens it on the Notifications tab; DND `Super+Shift+N`), the clock opens the calendar on click (`scripts/kcal`; the optional hover mode, `kcal.py --daemon`, is off). In the panel the
  Wi-Fi tile shows the IP under the network name (no separate network row) and the metrics strip opens btop (`float-tool`, 80% of the screen). Nothing essential needs a right
  click, middle click or scroll. The volume and brightness keys show the on-screen block. (`qs.py --section in|out|bri` popovers still exist but no bar icon opens them now.)
- Toasts are swaync (config in `.config/swaync`; `notification-window-height: -1` so long toasts are not cut; a click sends the app's `default` action, and sway's `focus_on_window_activation focus` then brings that window forward); the Notifications tab lists them from `qs/notiflog.py --daemon` (a D-Bus logger started by sway; history empties on logout). dunst is retired; `.config/dunst` stays for rollback.
  Volume, mic and brightness keys (and the bar icons) show a square on-screen block, icon + level blocks + count,
  at the bottom centre (`.config/sway/scripts/osd.sh` -> `osd.py`).
- Caffeine mode (keep-awake; a tile in the quick-settings panel only; not on the bar, so `waybar/scripts/caffeine-status.sh` is unused) is on at login, like the old eye icon (`.config/sway/scripts/keep-awake.sh`, which stops or starts swayidle; sway runs `keep-awake.sh on` at start). With it off the laptop idles as in `idle-start.sh`: on battery screen off at 2 min and suspend at 3 min, on AC screen off at 10 min and suspend at 30 min; the waybar idle inhibitor is gone. Caffeine only stops swayidle, so while it is on `loginctl lock-session` (Alt+L, the panel Lock button) and the lock before sleep do nothing; lid close, the Sleep button and manual suspend still work.
- The calendar and the panel need GTK3, gtk-layer-shell and python-gobject (Fedora: `gtk-layer-shell python3-gobject`).
  Fedora packages for the rest: `SwayNotificationCenter`.
- A new top-level folder under `.config/` needs `stow .` (or `ln -s ../swaydots/.config/NAME ~/.config/NAME`).

## Agent files

`AGENTS.md` is the single source; edit only this file.

- Read it directly: Codex, Cursor, Zed, OpenCode, Amp, Jules.
- Claude Code: `CLAUDE.md` imports it with `@AGENTS.md`.
- Gemini CLI: `GEMINI.md` imports it with `@AGENTS.md`.
- GitHub Copilot: `.github/copilot-instructions.md` is a symlink to it.
- Aider: `.aider.conf.yml` loads it with `read:`.
