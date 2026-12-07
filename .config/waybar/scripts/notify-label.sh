#!/usr/bin/env bash
# Waybar custom module (long-running): the swaync notification count as text next to the bell icon.
# Empty (module hidden) when there are none, or while swaync is not running.
command -v swaync-client >/dev/null && command -v jq >/dev/null || exit 0
swaync-client -swb | while IFS= read -r line; do
  jq -c '((.text // "0") | tonumber? // 0) as $n
    | {text: (if $n > 0 then "\($n)" else "" end), class: (if $n > 0 then "unread" else "" end),
       tooltip: "\($n) notification(s)"}' <<<"$line"
done
