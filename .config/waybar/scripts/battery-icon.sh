#!/usr/bin/env bash
# Apple-style battery glyph (rounded body, nub, fill in the level), as SVG.
#   battery-icon.sh render <pct 0-100> <discharging|charging|full> [frame 0|1]   SVG on stdout
#   battery-icon.sh status                                                       for waybar's `image` module:
#       writes $XDG_RUNTIME_DIR/battery-icon.svg from /sys/class/power_supply/BAT*, prints its path, then the hover text
# Charging and full: green with a black bolt; frame 1 dims the bolt, so a 1 s refresh makes it pulse.
# Discharging: white fill, red at 20% or less (the iOS rule).
set -u

render() {
  local pct=$1 state=$2 frame=${3:-0}
  [ "$pct" -lt 0 ] && pct=0; [ "$pct" -gt 100 ] && pct=100
  local color="#ffffff" bolt="" boltop="1"
  case "$state" in
    charging|full) color="#30d158" ;;
    *) [ "$pct" -le 20 ] && color="#ff453a" ;;
  esac
  [ "$frame" = 1 ] && boltop="0.35"
  case "$state" in
    charging|full) bolt="<path d=\"M13.3 2.4 L8.3 7.7 h3.2 l-.8 3.9 l5-5.4 h-3.2 z\" fill=\"#000\" fill-opacity=\"$boltop\"/>" ;;
  esac
  # inner fill is 19.4 wide at 100%; keep a visible sliver above 0 and round the corners to fit
  local w rx
  w=$(awk -v p="$pct" 'BEGIN { w = 19.4 * p / 100; if (p > 0 && w < 2.6) w = 2.6; printf "%.2f", w }')
  rx=$(awk -v w="$w" 'BEGIN { r = w / 2; if (r > 2.3) r = 2.3; printf "%.2f", r }')
  printf '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="14" viewBox="0 0 28 14">'
  printf '<rect x="0.75" y="0.75" width="23.5" height="12.5" rx="3.8" fill="none" stroke="#fff" stroke-opacity=".45" stroke-width="1.3"/>'
  printf '<path d="M25.4 4.8v4.4c.9-.3 1.5-1.2 1.5-2.2s-.6-1.9-1.5-2.2z" fill="#fff" fill-opacity=".5"/>'
  [ "$pct" -gt 0 ] && printf '<rect x="2.3" y="2.3" width="%s" height="9.4" rx="%s" fill="%s"/>' "$w" "$rx" "$color"
  printf '%s</svg>\n' "$bolt"
}

status() {
  local bat pct state frame out dir
  for bat in /sys/class/power_supply/BAT*; do [ -d "$bat" ] && break; done
  [ -d "$bat" ] || exit 0
  pct=$(cat "$bat/capacity"); state=$(tr '[:upper:]' '[:lower:]' < "$bat/status")
  case "$state" in charging) ;; full) ;; *) state=discharging ;; esac
  # plugged in but "not charging" (the 80% BIOS limit): show it as full, green
  if [ "$state" = discharging ] && grep -q 1 /sys/class/power_supply/A{C,DP}*/online 2>/dev/null; then state=full; fi
  frame=$(( $(date +%s) % 2 ))
  dir=${XDG_RUNTIME_DIR:-/tmp}; out=$dir/battery-icon.svg
  render "$pct" "$state" "$frame" > "$out.tmp" && mv -f "$out.tmp" "$out"
  echo "$out"
  "$(dirname "$(readlink -f "$0")")/battery-pct.sh" tip  # second line = the hover text, same as the % next to it
}

case "${1:-status}" in
  render) render "${2:?pct}" "${3:?state}" "${4:-0}" ;;
  status) status ;;
  *) echo "usage: $0 render <pct> <state> [frame] | status" >&2; exit 2 ;;
esac
