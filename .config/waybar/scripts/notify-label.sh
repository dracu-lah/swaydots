#!/usr/bin/env bash
# Waybar custom module (long-running): the swaync notification count as text next to the bell icon.
# Always two characters wide, so the bar never shifts: a blank when there are none, the count up to 9, then 9+.
# (An empty text would hide the module and move everything left of it.) Empty only while swaync is not running.
command -v swaync-client >/dev/null && command -v jq >/dev/null || exit 0
swaync-client -swb | while IFS= read -r line; do
  jq -c '((.text // "0") | tonumber? // 0) as $n
    | {text: (if $n > 9 then "9+" elif $n > 0 then "\($n)" else " " end), class: (if $n > 0 then "unread" else "" end)}' <<<"$line"
done
