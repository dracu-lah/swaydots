#!/bin/sh
# Volume, mic and brightness keys. Every change shows the on-screen display (osd.py): a square block at the
# bottom centre with an icon, the level as blocks and, for sound, the device in use.
# Usage: osd.sh volume up|down|mute  |  osd.sh mic (mute toggle)  |  osd.sh brightness up|down

osd="$(dirname "$0")/osd.py"
pct_of() { wpctl get-volume "$1" | awk '{print int($2*100)}'; }
flag_of() { if wpctl get-volume "$1" | grep -q MUTED; then echo muted; else echo on; fi; }
show_sound() { "$osd" "$1" "$(pct_of "$2")" "$(flag_of "$2")" >/dev/null 2>&1 & }

case "$1" in
    volume)
        sink=@DEFAULT_AUDIO_SINK@
        case "$2" in
            up)   wpctl set-mute "$sink" 0; wpctl set-volume -l 1.5 "$sink" 5%+ ;;
            down) wpctl set-volume "$sink" 5%- ;;
            mute) wpctl set-mute "$sink" toggle ;;
        esac
        show_sound volume "$sink"
        ;;
    mic)
        wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle
        show_sound mic @DEFAULT_AUDIO_SOURCE@
        ;;
    brightness)
        case "$2" in
            up)   step=+5% ;;
            down) step=5%- ;;
        esac
        pct=$(brightnessctl -m s "$step" | cut -d, -f4 | tr -d %)
        "$osd" brightness "$pct" >/dev/null 2>&1 &
        ;;
esac
