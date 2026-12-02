#!/bin/bash
# Streams waybar JSON: a red "REC" badge with a blinking white dot while wf-recorder runs,
# empty (module hidden) otherwise. Long-running: waybar starts it once (no interval).

BADGE_BG="#e06c75" # must match the badge background in style.css; the "off" dot uses it

last=""
emit() { [ "$1" = "$last" ] || { echo "$1"; last="$1"; }; }

while true; do
  if pgrep -x wf-recorder >/dev/null; then
    for dot in "#ffffff" "$BADGE_BG"; do
      emit "{\"text\": \"<span foreground='${dot}'>●</span> REC\", \"class\": \"recording\", \"tooltip\": \"Recording...\"}"
      sleep 0.5
    done
  else
    emit '{"text": "", "class": "", "tooltip": ""}'
    sleep 1
  fi
done
