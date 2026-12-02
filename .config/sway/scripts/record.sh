#!/bin/bash
# Toggle screen recording. Stop: run it again while recording. The waybar REC badge polls
# wf-recorder itself, so nothing needs to be signalled.
#   record.sh        quick start: pick a screen from a list (skipped if only one), Mic + system, 60 fps
#   record.sh menu   wofi menus for screen (or region), audio and quality (last choice first)
#
# wf-recorder takes one audio device, so "Mic + system" uses a temporary null sink
# "rec_mix" fed by the speaker monitor and the default mic through two loopbacks.

state="${XDG_RUNTIME_DIR:-/tmp}/record-mix.modules"
last_file="${XDG_STATE_HOME:-$HOME/.local/state}/record-last"
dir="$HOME/Videos/SwayRecordings"

notify() { notify-send -h string:x-canonical-private-synchronous:record -t "${2:-2000}" "$1"; }

unload_mix() {
    [ -f "$state" ] || return 0
    for m in $(cat "$state"); do pactl unload-module "$m" 2>/dev/null; done
    rm -f "$state"
}

# pick PROMPT LAST ITEM...: wofi list with LAST first and tagged; prints the plain item.
pick() {
    local prompt="$1" last="$2" item out=() choice
    shift 2
    for item in "$@"; do [ "$item" = "$last" ] && out+=("$item  (last)"); done
    for item in "$@"; do [ "$item" = "$last" ] || out+=("$item"); done
    choice=$(printf '%s\n' "${out[@]}" | wofi --dmenu -i --cache-file /dev/null \
        --prompt "$prompt" --lines "${#out[@]}" --width 360) || return 1
    printf '%s\n' "${choice%  (last)}"
}

# ---- stop -------------------------------------------------------------------
if pgrep -x wf-recorder >/dev/null; then
    pkill -INT -x wf-recorder
    for _ in $(seq 30); do pgrep -x wf-recorder >/dev/null || break; sleep 0.1; done
    unload_mix
    notify "Finished recording" 1000
    exit 0
fi

# ---- choices ----------------------------------------------------------------
last_screen="" last_audio="" last_quality=""
[ -f "$last_file" ] && . "$last_file"

mapfile -t outputs < <(swaymsg -t get_outputs | jq -r '.[] | select(.active) | .name')
screens=()
for o in "${outputs[@]}"; do screens+=("Screen $o"); done
screens+=("Region (drag)")

audios=("Mic + system" "Mic only" "System only" "No audio")

qualities=("60 fps" "30 fps")
if vainfo 2>/dev/null | grep -q 'VAProfileH264.*VAEntrypointEncSlice'; then
    qualities=("60 fps, GPU encode" "30 fps, GPU encode" "${qualities[@]}")
fi

if [ "$1" = menu ]; then
    screen=$(pick "Record: screen" "$last_screen" "${screens[@]}") || exit 0
    audio=$(pick "Record: audio" "$last_audio" "${audios[@]}") || exit 0
    quality=$(pick "Record: quality" "$last_quality" "${qualities[@]}") || exit 0
else
    audio="Mic + system" quality="60 fps"
    # Click an entry in a wofi list (no on-screen dragging); one monitor skips the list.
    if [ "${#outputs[@]}" -gt 1 ]; then
        screen=$(pick "Record: screen" "$last_screen" "${screens[@]:0:${#outputs[@]}}") || exit 0
    else
        screen="Screen ${outputs[0]}"
    fi
fi

mkdir -p "$(dirname "$last_file")" "$dir"
printf 'last_screen=%q\nlast_audio=%q\nlast_quality=%q\n' "$screen" "$audio" "$quality" >"$last_file"

# ---- flags ------------------------------------------------------------------
args=()
case "$screen" in
    "Region (drag)")
        geometry=$(slurp -f "%x,%y %wx%h") || { notify "Recording canceled"; exit 0; }
        args+=(-g "$geometry") ;;
    "Screen "*) args+=(-o "${screen#Screen }") ;;
esac

args+=(-r "${quality%% fps*}")
case "$quality" in
    *"GPU encode") args+=(-d /dev/dri/renderD128 -c h264_vaapi) ;;
esac

monitor="$(pactl get-default-sink).monitor"
mic="$(pactl get-default-source)"
case "$mic" in *.monitor) mic="" ;; esac

if { [ "$audio" = "Mic + system" ] || [ "$audio" = "Mic only" ]; } && [ -z "$mic" ]; then
    notify "No microphone found, recording system audio only" 3000
    audio="System only"
fi
if [ "$audio" = "Mic + system" ] || [ "$audio" = "Mic only" ]; then
    [ "$(pactl get-source-mute "$mic" 2>/dev/null | awk '{print $2}')" = "yes" ] &&
        notify-send -u critical -t 4000 "Mic is muted" "$mic"
fi

unload_mix
audio_dev=""
case "$audio" in
    "System only") audio_dev="$monitor" ;;
    "Mic only") audio_dev="$mic" ;;
    "Mic + system")
        ids=()
        id=$(pactl load-module module-null-sink sink_name=rec_mix \
            sink_properties=device.description=rec_mix) && ids+=("$id")
        if [ -n "$id" ]; then
            id=$(pactl load-module module-loopback source="$monitor" sink=rec_mix latency_msec=30) && ids+=("$id")
            id=$(pactl load-module module-loopback source="$mic" sink=rec_mix latency_msec=30) && ids+=("$id")
            echo "${ids[@]}" >"$state"
            audio_dev="rec_mix.monitor"
        else
            audio_dev="$monitor"
        fi ;;
esac
# --audio=DEVICE must be attached: "-a DEVICE" ignores the device.
[ -n "$audio_dev" ] && args+=(--audio="$audio_dev")

file="$dir/recording_$(date +%Y-%m-%d_%H-%M-%S).mp4"
wf-recorder "${args[@]}" -f "$file" >/dev/null 2>&1 &
disown
sleep 0.4
if ! pgrep -x wf-recorder >/dev/null; then
    unload_mix
    notify-send -u critical -t 4000 "Recording failed to start" "${args[*]}"
    exit 1
fi
notify "Recording: $screen, $audio, $quality" 3000
