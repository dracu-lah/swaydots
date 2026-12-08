#!/usr/bin/env bash
# Battery % for the bar (waybar custom module, JSON), and the hover text shared with the battery glyph.
#   battery-pct.sh          {"text":"82%","tooltip":...,"class":[...]}   classes: warning, critical, charging, plugged
#   battery-pct.sh tip      the hover text only (battery-icon.sh status prints it as the glyph's tooltip)
# Everything comes from /sys/class/power_supply, like the quick-settings Battery card (qs/battery.py).
set -u

tip() {
  local b=$1 pct st now full design cur volt hrs h m line power cyc
  pct=$(<"$b/capacity"); st=$(<"$b/status")
  now=$(<"$b/charge_now"); full=$(<"$b/charge_full"); design=$(<"$b/charge_full_design")
  cur=$(<"$b/current_now"); volt=$(<"$b/voltage_now")
  line="$pct% $(tr '[:upper:]' '[:lower:]' <<<"$st")"
  case "$st" in
    Discharging) hrs=$(awk -v n="$now" -v c="$cur" 'BEGIN { if (c > 20000) printf "%.4f", n / c }') ;;
    Charging)    hrs=$(awk -v n="$now" -v f="$full" -v c="$cur" 'BEGIN { if (c > 20000) printf "%.4f", (f - n) / c }') ;;
    *) hrs="" ;;
  esac
  if [ -n "$hrs" ]; then
    h=$(awk -v x="$hrs" 'BEGIN { print int(x) }'); m=$(awk -v x="$hrs" 'BEGIN { print int((x - int(x)) * 60 + 0.5) }')
    [ "$st" = Charging ] && line+=", full in ${h} h ${m} min" || line+=", ${h} h ${m} min left"
  fi
  printf '%s' "$line"
  power=$(awk -v c="$cur" -v v="$volt" 'BEGIN { printf "%.1f", c * v / 1e12 }')
  [ "$cur" -gt 20000 ] && printf '\nPower: %s W' "$power"
  [ "$design" -gt 0 ] && printf '\nHealth: %s%%' "$(awk -v f="$full" -v d="$design" 'BEGIN { printf "%d", f / d * 100 + 0.5 }')"
  cyc=$(<"$b/cycle_count"); [ "${cyc:-0}" -gt 0 ] && printf '\nCycles: %s' "$cyc"
  printf '\n'
}

for bat in /sys/class/power_supply/BAT*; do [ -d "$bat" ] && break; done
[ -d "$bat" ] || exit 0

if [ "${1:-}" = tip ]; then tip "$bat"; exit 0; fi

pct=$(<"$bat/capacity"); st=$(<"$bat/status")
classes=()
[ "$pct" -le 30 ] && classes+=(warning)
[ "$pct" -le 15 ] && classes+=(critical)
if [ "$st" = Charging ]; then classes+=(charging)
elif [ "$st" != Discharging ]; then classes+=(plugged)
elif grep -q 1 /sys/class/power_supply/A{C,DP}*/online 2>/dev/null; then classes+=(plugged); fi
jq -nc --arg text "$pct%" --arg tip "$(tip "$bat")" --argjson cls "$(printf '%s\n' "${classes[@]:-}" | jq -R . | jq -sc 'map(select(length>0))')" \
  '{text: $text, tooltip: $tip, class: $cls}'
