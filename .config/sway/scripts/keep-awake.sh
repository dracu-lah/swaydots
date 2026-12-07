#!/usr/bin/env bash
# Caffeine mode: keep the screen awake by stopping swayidle (on), or start it again (off).
# Usage: keep-awake.sh on|off|toggle|status   (status prints "on" when caffeine is on, else "off")
# on/off/toggle return only once the change has happened (so a caller that re-reads the state right after
# sees the new one), are serialised by a lock (rapid taps queue instead of racing) and refresh the bar icon.

scripts="$HOME/.config/sway/scripts"
running() { pgrep -x swayidle >/dev/null; }

# wait up to 1.5 s for swayidle to reach the wanted state
wait_for() { # $1 = up|down
    for _ in $(seq 15); do
        if running; then [ "$1" = up ] && return; else [ "$1" = down ] && return; fi
        sleep 0.1
    done
}

awake_on()  { running && pkill -x swayidle; wait_for down; }
awake_off() { running || setsid -f "$scripts/idle-start.sh" </dev/null >/dev/null 2>&1 9>&-; wait_for up; }  # 9>&-: swayidle must not inherit the lock

change() {
    exec 9>"${XDG_RUNTIME_DIR:-/tmp}/keep-awake.lock"
    flock 9
    case "$1" in
        on) awake_on ;;
        off) awake_off ;;
        toggle) if running; then awake_on; else awake_off; fi ;;
    esac
    pkill -RTMIN+12 -x waybar 2>/dev/null # bar icon (signal 12) now, not at the next poll
    return 0
}

case "$1" in
    on | off | toggle) change "$1" ;;
    status) if running; then echo off; else echo on; fi ;;
    *) echo "Usage: keep-awake.sh on|off|toggle|status" >&2; exit 2 ;;
esac
