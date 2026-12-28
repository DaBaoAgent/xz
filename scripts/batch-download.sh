#!/bin/bash
# Batch download from a list of URL|SUBDIR|CN_TITLE entries
# Usage: populate VIDEOS array, then run.
set -e

YTDLP=(yt-dlp --js-runtimes node -f "bv*[height<=1080]+ba/b[height<=1080]"
       --write-auto-subs --sub-langs "en(-orig)?" --convert-subs srt --embed-metadata)

# Format: "URL|SUBDIR|CN_TITLE"
declare -a VIDEOS=(
  "https://www.youtube.com/watch?v=VIDEO_ID|/output/中文标题|中文标题"
)

TOTAL=${#VIDEOS[@]}
DONE=0
FAILED=0
shopt -s nullglob

for ENTRY in "${VIDEOS[@]}"; do
  IFS='|' read -r URL SUBDIR CN_TITLE <<< "$ENTRY"

  videos=("$SUBDIR"/*.mp4 "$SUBDIR"/*.mkv "$SUBDIR"/*.webm)
  if [ "${#videos[@]}" -gt 0 ]; then
    echo "[SKIP] $CN_TITLE (already downloaded)"
    DONE=$((DONE + 1))
    continue
  fi

  echo "[$((DONE + FAILED + 1))/$TOTAL] Downloading: $CN_TITLE"
  mkdir -p "$SUBDIR"

  if "${YTDLP[@]}" -o "$SUBDIR/%(id)s.%(ext)s" "$URL"; then
    # 中文标题清洗掉路径非法字符，再拼成目标文件名
    SAFE_TITLE=$(printf '%s' "$CN_TITLE" | sed 's#[\\/:*?"<>|]# #g; s/^ *//; s/ *$//')
    [ -n "$SAFE_TITLE" ] || SAFE_TITLE="untitled"
    for f in "$SUBDIR"/*; do
      base=$(basename "$f")
      ext="${base##*.}"
      case "$base" in
        *.mp4|*.mkv|*.webm) dest="$SUBDIR/$SAFE_TITLE.$ext" ;;
        *.srt) dest="$SUBDIR/$SAFE_TITLE.en.srt" ;;
        *) continue ;;
      esac
      [ -e "$dest" ] && [ "$f" != "$dest" ] && dest="$SUBDIR/$SAFE_TITLE-1.$ext"
      mv -- "$f" "$dest"
    done
    echo "[OK] $CN_TITLE"
    DONE=$((DONE + 1))
  else
    echo "[FAIL] $CN_TITLE"
    FAILED=$((FAILED + 1))
  fi
  sleep 5
done

echo "Done: $DONE success, $FAILED failed, $TOTAL total"
