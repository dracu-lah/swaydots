#!/usr/bin/env bash
# Start swayidle with the idle/lock rules. Used by sway (exec at startup) and by keep-awake.sh.
# Battery: screen off at 2 min, suspend at 3 min. AC: screen off at 10 min, suspend at 30 min.
# idle.sh skips the battery steps when plugged in, so nothing polls the charger.
scripts="$HOME/.config/sway/scripts"
lock="swaylock -f -i $HOME/wallpapers/wallpaper.webp"

exec swayidle -w \
    timeout 120  "$scripts/idle.sh bat screen-off" resume 'swaymsg "output * power on"' \
    timeout 180  "$scripts/idle.sh bat suspend" \
    timeout 600  "$scripts/idle.sh any screen-off" resume 'swaymsg "output * power on"' \
    timeout 1800 "$scripts/idle.sh any suspend" \
    before-sleep "$lock" \
    lock "$lock"
