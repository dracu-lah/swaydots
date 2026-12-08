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

## Bar, popups and notifications

- Waybar: workspaces on the left; the right group starts (its left end) with the bell + unread count, then the REC badge,
  the caffeine cup (only while on), brightness, mic and speaker icons (struck when muted), Apple-style battery glyph + % as one button (`group/bat`: one hover box, the same hover text from `battery-pct.sh`, a tap opens the panel with the Battery card expanded via `qs.py --toggle --open battery`),
  clock, then the tray applets at the far right. Wi-Fi name + IP, CPU, temperature,
  memory and disk are not on the bar: they are the System card in the quick-settings panel. Height 32 logical px.
  Scale: laptop panel 1.25 (13.9 in FHD, about 158 PPI), HDMI monitor 1.0.
- Icons are Phosphor "regular" (outline, like SF Symbols; MIT): `waybar/icons/` (white) for the bar, `waybar/scripts/qs/icons/`
  for the panel, with `-fill` variants for active tiles. Panel theme is pitch black and square everywhere (no rounded corners), no card boxes (`scripts/qs/style.css`).
- One tap does the main thing: the bell opens the tabbed quick-settings panel on Settings (`scripts/qs/qs.py --toggle`; `qs.py --daemon`, started by sway, keeps GTK loaded so it opens in about 0.1 s; the panel uses the full height, with Lock / Sleep / Restart / Shut down pinned at the bottom (Restart and Shut down ask first)
  under the bar; `Super+Shift+A` and `Super+Q` are the same; `Super+N` opens it on the Notifications tab; DND `Super+Shift+N`), the clock opens the calendar on click (`scripts/kcal`; the optional hover mode, `kcal.py --daemon`, is off). In the panel the
  network row copies the IP and the stats open btop (`float-tool`, 80% of the screen). Nothing essential needs a right
  click, middle click or scroll. The mic and speaker icons open a sound popover centred under the icon
  (`qs.py --toggle --section in|out`: device list, mute, level, and a "Sound settings" button that opens pavucontrol); scrolling over the speaker icon changes the volume (no tooltips on these two icons). The volume and brightness keys show the on-screen block.
- Toasts are swaync (config in `.config/swaync`); the Notifications tab lists them from `qs/notiflog.py --daemon` (a D-Bus logger started by sway; history empties on logout). dunst is retired; `.config/dunst` stays for rollback.
  Volume, mic and brightness keys (and the bar icons) show a square on-screen block, icon + level blocks + count,
  at the bottom centre (`.config/sway/scripts/osd.sh` -> `osd.py`).
- Caffeine mode (keep-awake; a tile in the quick-settings panel, plus a coffee cup on the bar only while it is on, indicator only (no click action; toggle it from the panel tile): `custom/caffeine`, `waybar/scripts/caffeine-status.sh`, signal 12) is on at login, like the old eye icon (`.config/sway/scripts/keep-awake.sh`, which stops or starts swayidle; sway runs `keep-awake.sh on` at start). With it off the laptop idles as in `idle-start.sh`: on battery screen off at 2 min and suspend at 3 min, on AC screen off at 10 min and suspend at 30 min; the waybar idle inhibitor is gone. Caffeine only stops swayidle, so while it is on `loginctl lock-session` (Alt+L, the panel Lock button) and the lock before sleep do nothing; lid close, the Sleep button and manual suspend still work.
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
