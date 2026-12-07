#!/usr/bin/env bash
# Turn what is on the clipboard into paths you can paste into a terminal app (Claude Code):
#   files copied in the file manager (Ctrl+C)  -> their paths
#   an image (copied from a browser, a viewer)  -> saved under ~/Pictures/clips, its path
#   a video file                                -> 1 frame a second (max 30) in a folder, the folder path
# The result replaces the clipboard; paste it with Ctrl+Shift+V. Bound to Super+Shift+I.
set -u
OUT="${CLIP_PATH_DIR:-$HOME/Pictures/clips}"
mkdir -p "$OUT"

note() { notify-send -h string:x-canonical-private-synchronous:clip-path "Clipboard path" "$1"; }
stamp() { date +%Y%m%d-%H%M%S; }

types=$(wl-paste --list-types 2>/dev/null) || { note "Clipboard is empty."; exit 0; }
paths=()

if grep -q '^text/uri-list$' <<<"$types"; then
  while IFS= read -r uri; do
    case "$uri" in file://*) ;; *) continue ;; esac
    f=$(python3 -I -c 'import sys, urllib.parse; print(urllib.parse.unquote(sys.argv[1][7:]))' "${uri%$'\r'}")
    [ -e "$f" ] || continue
    case "$(file -b --mime-type "$f")" in
      video/*)
        dir="$OUT/$(basename "${f%.*}")-frames-$(stamp)"; mkdir -p "$dir"
        if ffmpeg -v error -i "$f" -vf fps=1 -frames:v 30 "$dir/%03d.png" </dev/null; then
          paths+=("$dir")
        else
          note "ffmpeg failed on $(basename "$f")"
        fi
        ;;
      *) paths+=("$f") ;;
    esac
  done < <(wl-paste --type text/uri-list 2>/dev/null)
elif img=$(grep -m1 '^image/' <<<"$types"); then
  ext=${img#image/}; ext=${ext%%+*}; [ "$ext" = jpeg ] && ext=jpg
  f="$OUT/clip-$(stamp).$ext"
  wl-paste --type "$img" >| "$f" 2>/dev/null && [ -s "$f" ] && paths+=("$f")
fi

if [ "${#paths[@]}" -eq 0 ]; then
  note "Nothing to convert: copy a file in the file manager, or an image."
  exit 0
fi

printf '%q ' "${paths[@]}" | sed 's/ $//' | wl-copy
note "${#paths[@]} path(s) copied. Paste with Ctrl+Shift+V."
