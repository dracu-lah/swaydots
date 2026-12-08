#!/usr/bin/env bash
# Battery % for the bar (waybar custom module, JSON): {"text":"82%","class":[...]}   classes: warning, critical, charging, plugged
# Everything comes from /sys/class/power_supply. The watts, time left, adapter and health live in the quick-settings Battery card.
set -u

for bat in /sys/class/power_supply/BAT*; do [ -d "$bat" ] && break; done
[ -d "$bat" ] || exit 0

pct=$(<"$bat/capacity"); st=$(<"$bat/status")
classes=()
[ "$pct" -le 30 ] && classes+=(warning)
[ "$pct" -le 15 ] && classes+=(critical)
if [ "$st" = Charging ]; then classes+=(charging)
elif [ "$st" != Discharging ]; then classes+=(plugged)
elif grep -q 1 /sys/class/power_supply/A{C,DP}*/online 2>/dev/null; then classes+=(plugged); fi
jq -nc --arg text "$pct%" --argjson cls "$(printf '%s\n' "${classes[@]:-}" | jq -R . | jq -sc 'map(select(length>0))')" \
  '{text: $text, class: $cls}'
