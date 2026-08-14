#!/bin/bash
# Batch download from a list of URL|SUBDIR|CN_TITLE entries
# Usage: populate VIDEOS array, then run.
set -e

YTDLP="yt-dlp --js-runtimes node -f bv*[height<=1080]+ba/b[height<=1080] --write-auto-subs --sub-langs en --convert-subs srt --embed-metadata"

# Format: "URL|SUBDIR|CN_TITLE"
declare -a VIDEOS=(
  "https://www.youtube.com/watch?v=VIDEO_ID|/output/中文标题|中文标题"
)

TOTAL=${#VIDEOS[@]}
DONE=0
FAILED=0

for ENTRY in "${VIDEOS[@]}"; do
  IFS='|' read -r URL SUBDIR CN_TITLE <<< "$ENTRY"
  
  VIDEO_COUNT=$(ls "$SUBDIR"/*.mp4 "$SUBDIR"/*.mkv "$SUBDIR"/*.webm 2>/dev/null | wc -l)
  if [ "$VIDEO_COUNT" -gt 0 ]; then
    echo "[SKIP] $CN_TITLE (already downloaded)"
    DONE=$((DONE + 1))
    continue
  fi
  
  echo "[$((DONE + FAILED + 1))/$TOTAL] Downloading: $CN_TITLE"
  mkdir -p "$SUBDIR"
  
  if $YTDLP -o "$SUBDIR/%(id)s.%(ext)s" "$URL"; then
    for f in "$SUBDIR"/*; do
      base=$(basename "$f")
      ext="${base##*.}"
      case "$base" in
        *.mp4|*.mkv|*.webm) mv "$f" "$SUBDIR/$CN_TITLE.$ext" ;;
        *.srt) mv "$f" "$SUBDIR/$CN_TITLE.en.srt" ;;
      esac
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
