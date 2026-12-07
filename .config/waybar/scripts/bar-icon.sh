#!/usr/bin/env bash
# Prints the path of the SVG a waybar `image` module should show. Always prints one: an image module keeps its
# last picture when the output is empty, so "hidden" would leave a stale icon on the bar.
#   bar-icon.sh brightness   the sun (always shown)
#   bar-icon.sh mic      microphone, struck while the mic is muted (always shown)
#   bar-icon.sh speaker  speaker, struck while the default output is muted (always shown)
#   bar-icon.sh notify   bell, or the struck bell while Do Not Disturb is on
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
  *) echo "usage: $0 brightness|mic|speaker|notify" >&2; exit 2 ;;
esac
exit 0
