#!/usr/bin/env bash
# Prints the path of the SVG a waybar `image` module should show. Always prints one: an image module keeps its
# last picture when the output is empty, so "hidden" would leave a stale icon on the bar.
#   bar-icon.sh brightness   the sun (always shown)
#   bar-icon.sh mic      microphone, struck while the mic is muted (always shown)
#   bar-icon.sh speaker  speaker, struck while the default output is muted (always shown)
#   bar-icon.sh notify   bell, or the struck bell while Do Not Disturb is on
#   bar-icon.sh wifi     signal bars by strength, struck while Wi-Fi is off, empty bars while not connected
#   bar-icon.sh bluetooth  outline when on, filled while a device is connected, struck while off
# Icons are Phosphor "regular" (MIT, outline like SF Symbols), recoloured white, in ../icons.
dir="$(dirname "$(readlink -f "$0")")/../icons"
show() { [ -f "$dir/$1.svg" ] && echo "$dir/$1.svg"; }

case "${1:-}" in
  brightness) show sun ;;
  mic)
    v=$(wpctl get-volume @DEFAULT_AUDIO_SOURCE@ 2>/dev/null)
    if echo "$v" | grep -q MUTED; then show microphone-slash
    else show microphone; fi ;;
  speaker)
    v=$(wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>/dev/null)
    if echo "$v" | grep -q MUTED; then show speaker-slash
    else show speaker-high; fi ;;
  notify)
    if [ "$(swaync-client -D -sw 2>/dev/null)" = true ]; then show bell-slash; else show bell; fi ;;
  wifi)
    if [ "$(nmcli radio wifi 2>/dev/null)" != enabled ]; then show wifi-slash; exit 0; fi
    sig=$(nmcli -t -f IN-USE,SIGNAL dev wifi list 2>/dev/null | sed -n 's/^\*://p' | head -n1)
    if [ -z "$sig" ]; then show wifi-none
    elif [ "$sig" -ge 70 ]; then show wifi-high
    elif [ "$sig" -ge 40 ]; then show wifi-medium
    else show wifi-low; fi ;;
  bluetooth)
    if rfkill -J 2>/dev/null | jq -e '[.rfkilldevices[] | select(.type=="bluetooth" and (.soft=="blocked" or .hard=="blocked"))] | length > 0' >/dev/null 2>&1 || ! bluetoothctl show 2>/dev/null | grep -q 'Powered: yes'; then show bluetooth-slash
    elif [ -n "$(bluetoothctl devices Connected 2>/dev/null)" ]; then show bluetooth-fill
    else show bluetooth; fi ;;
  *) echo "usage: $0 brightness|mic|speaker|notify|wifi|bluetooth" >&2; exit 2 ;;
esac
exit 0
