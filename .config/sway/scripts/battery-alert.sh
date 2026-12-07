#!/usr/bin/env bash
# Long-running low-battery alerts: one critical toast at 15%, one at 5%.
# Re-arms when charging starts or capacity rises above 20%. Single instance via flock.

lock="${XDG_RUNTIME_DIR:-/tmp}/battery-alert.lock"
exec 9>"$lock"
flock -n 9 || exit 0

armed15=1
armed5=1

alert() {
    notify-send -u critical -h string:x-canonical-private-synchronous:battery "$@"
}

while true; do
    bat=""
    for b in /sys/class/power_supply/BAT*; do
        [ -r "$b/capacity" ] && { bat=$b; break; }
    done

    if [ -n "$bat" ]; then
        cap=$(<"$bat/capacity")
        status=$(<"$bat/status")

        if [ "$status" = "Discharging" ]; then
            if [ "$cap" -le 5 ] && [ "$armed5" = 1 ]; then
                alert "Battery ${cap}% - plug in now"
                armed5=0
                armed15=0
            elif [ "$cap" -le 15 ] && [ "$cap" -gt 5 ] && [ "$armed15" = 1 ]; then
                alert "Battery ${cap}%"
                armed15=0
            fi
        else
            # Charging, full or unknown: re-arm.
            armed15=1
            armed5=1
        fi
        if [ "$cap" -gt 20 ]; then
            armed15=1
            armed5=1
        fi
    fi
    sleep 60
done
