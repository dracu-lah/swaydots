# kcal: Kerala wall calendar for Linux desktops

A paper wall-calendar popup with Kerala government holidays, the Malayalam (Kollavarsham) date for every
day, and sunrise and sunset in Kochi. It opens from a bar click or a key. It is Python and GTK 3, with no
pip packages.

<p align="center">
  <img src="screenshots/hero.png" width="860" alt="Left: kcal open under the Waybar clock on Sway, November 2026. Right: August 2026 with the hover card for 28 August">
  <br><sub>On Sway under the Waybar clock, and August with a day's hover card. Full size: <a href="screenshots/sway.png">Sway</a>, <a href="screenshots/month.png">month</a>.</sub>
</p>

## Features

- **Kerala gazette holidays** from [officeholidays.com](https://www.officeholidays.com/ics/india/kerala),
  with Google's Indian holidays as the fallback for later years. The data is cached for 7 days and a
  bundled snapshot covers offline first runs.
- **Red days** are Sundays, 2nd and 4th Saturdays, and the holidays you list in `it_set.json`. Other gazette
  days are shown muted.
- **Malayalam date** in each cell, Malayalam month starts, and the month span in the header.
- **Hover card** per day with the holiday's reason. Click a holiday to search for it; right-click a day to
  copy the date.
- **Your own masthead**, as text or an image. No newspaper branding ships with it.
- **Runs on any desktop.** On Sway, Hyprland, river, niri, labwc and KDE Plasma it is a layer-shell overlay
  that closes on an outside click. On X11 (i3, Openbox, XFCE) and on GNOME it is an undecorated window
  that closes when it loses focus.

## Install

```bash
git clone https://github.com/dracu-lah/kerala-calendar.git ~/.local/share/kcal
~/.local/share/kcal/install.sh
```

`install.sh` installs the packages with dnf, pacman or apt, writes `~/.config/kcal/config.json`, and draws
one test frame. Use `--no-deps` to skip the packages. Only Fedora has been tested; the Arch and Debian
package names are untested.

| | Fedora | Arch | Debian / Ubuntu |
| --- | --- | --- | --- |
| GTK + Python | `python3-gobject python3-cairo gtk3` | `python-gobject python-cairo gtk3` | `python3-gi python3-gi-cairo gir1.2-gtk-3.0` |
| Overlay (optional) | `gtk-layer-shell` | `gtk-layer-shell` | `gir1.2-gtklayershell-0.1` |
| Clock + copy | `jq wl-clipboard` | `jq wl-clipboard` | `jq wl-clipboard` |
| Malayalam font | `rit-rachana-fonts` | `noto-fonts` | `fonts-smc-rachana` |

## Open it

The command is `~/.local/share/kcal/kcal.py --toggle`. A second run closes the popup.

**Font:** the Malayalam text uses Noto Serif Malayalam (Fedora: `google-noto-serif-malayalam-fonts`, Arch: `noto-fonts-extra`); without it GTK falls back to another font and the labels look uneven.

**Open on hover, optional (Sway, Hyprland, any layer-shell compositor; off by default)**: run `kcal.py --daemon` once at login
(Sway: `exec ~/.local/share/kcal/kcal.py --daemon`, with `--right-offset PX` as a one-off `hover_right_offset`; a second instance exits, the pid file guards it). Waybar has no
on-hover command, so the daemon puts a transparent strip over the clock on each output. The strip is anchored
top-right and ends `hover_right_offset` px from the screen edge, plus the live width of waybar's tray
(counted from the StatusNotifier watcher, re-checked every 5 s and when the pointer enters), so it follows the
clock as tray icons come and go. That suits a clock right-aligned just left of the tray; for another
layout set `hover_tray_auto` to `false` and `hover_right_offset` to the px between the clock and the screen edge.
`hover_width` (clock text plus padding, 205) and `hover_height` (the bar height, 32) size it. The popup opens
flush under the bar at the top-right, stays open while the pointer is on the clock, the popup or its
month/year menus, and closes 350 ms after it leaves. Click the clock to pin it open; a second click, Esc or a
click outside closes it. With the daemon running, `--toggle` (your keybind) pins or closes it too.
Debug: `KCAL_DEBUG_STRIP=1 kcal.py --daemon` tints the strip red; check it with `grim -o NAME`.

**Waybar**: `clock.sh` prints the time with today's holiday in the tooltip:

```json
"custom/clock": {
  "exec": "~/.local/share/kcal/clock.sh",
  "return-type": "json",
  "interval": 30,
  "on-click": "~/.local/share/kcal/kcal.py --toggle"
}
```

**Keys:**

| Desktop | Add |
| --- | --- |
| Sway / i3 | `bindsym $mod+Shift+d exec ~/.local/share/kcal/kcal.py --toggle` |
| Hyprland | `bind = SUPER SHIFT, D, exec, ~/.local/share/kcal/kcal.py --toggle` |
| GNOME | Settings > Keyboard > Custom Shortcuts, command `~/.local/share/kcal/kcal.py --toggle` |
| KDE Plasma | System Settings > Shortcuts > Add New > Command |

Without layer-shell the window has the class `Kcal` (instance and Wayland app_id `kcal`). Add a window rule if your window manager tiles it, for
example in i3: `for_window [class="Kcal"] floating enable`.

In the popup, use **Left, Right, Up and Down** to move a day, **PageUp and PageDown** or the scroll wheel
to change the month, **t** to jump to today, **Enter** to search the selected holiday, and **Esc** to close.

## Configure

`~/.config/kcal/config.json` (or the file in `$KCAL_CONFIG`). Every key is optional:

```json
{
  "masthead_text": "കേരള കലണ്ടർ",
  "masthead_image": "",
  "masthead_height": 88,
  "search_command": [],
  "search_url": "https://www.google.com/search?q={query}"
}
```

| Key | What it does |
| --- | --- |
| `masthead_text` | Title in the masthead. Long titles end with an ellipsis. |
| `masthead_image` | PNG, SVG or JPEG shown instead of the text. A relative path is read from `~/.config/kcal/`. If it fails to load, the text is shown. |
| `masthead_height` | Image height in px (8 to 400). The default, 88, matches the mini months. |
| `search_command` | A browser command for a holiday click, with `{query}` filled in, e.g. `["firefox", "--search", "{query}"]`. If empty, `search_url` opens in your default browser. |
| `search_url` | The search engine URL, with `{query}` filled in. |

<p align="center">
  <img src="screenshots/mastheads.png" width="620" alt="The masthead with the typed title ഓഫീസ് കലണ്ടർ, and with an example image logo that reads Team Calendar">
  <br><sub>A text masthead, and an image one using the <a href="examples/masthead.svg">example SVG</a>.</sub>
</p>

`--masthead "Title"` and `--masthead-image file.png` override the config for one run.

**Colours and fonts:** `~/.config/kcal/style.css` loads after the built-in [`style.css`](style.css). Copy
any rule you want to change, for example `.mast { font-family: "Manjari"; }`.

**Holidays:** `it_set.json` sets which holidays are red. `holidays-custom.json` adds, renames or removes
days and wins over both feeds.

## Check it

```bash
./kcal.py --screenshot aug.png --month 2026-08 --hover 2026-08-28 --scale 2   # offscreen render
python3 -m pytest -q tests                                                     # date maths, data, config
KCAL_NO_LAYER=1 ./kcal.py --toggle                                             # try the plain-window mode
```

## Files

- **Cache:** `${XDG_CACHE_HOME:-~/.cache}/kcal/`. Delete it to fetch again.
- **Config:** `${XDG_CONFIG_HOME:-~/.config}/kcal/`.

---

Made in [swaydots](https://github.com/dracu-lah/swaydots), where it lives at `.config/waybar/scripts/kcal`.
This repo is that folder with its history. MIT licensed, see [LICENSE](LICENSE).
