#!/usr/bin/env bash
# Name of the connected Wi-Fi network for the bar (waybar custom module). Prints nothing while Wi-Fi is off or not
# connected, so the module hides and only the icon stays.
[ "$(nmcli radio wifi 2>/dev/null)" = enabled ] || exit 0
nmcli -t -f ACTIVE,SSID dev wifi 2>/dev/null | sed -n 's/^yes://p' | head -n1 | sed 's/\\:/:/g'
exit 0
