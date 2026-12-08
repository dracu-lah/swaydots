#!/usr/bin/env bash
# Waybar custom module: shows a coffee cup while caffeine mode is on (swayidle stopped), nothing while off.
# Empty text hides the module; the cup itself is a CSS background (#custom-caffeine in style.css).
# keep-awake.sh signals waybar (RTMIN+12) after every change, so the interval is only a safety net.
if pgrep -x swayidle >/dev/null; then
    echo '{"text":"","class":"off"}'
else
    echo '{"text":"  ","class":"on","tooltip":false}'
fi
