#!/bin/bash
# 历史归档（已过期）：现行脚本见 scripts/batch-download.sh（--sub-langs "en(-orig)?"、中文名清洗、重名处理）。
# 仅保留作早期 xz 技能资料。
# Batch download from a filtered video list with auto-rename to Chinese.
# Populate the VIDEOS array with "URL|SUBDIR|CN_TITLE" entries, then run.
# Skips already-downloaded videos. Requires yt-dlp, ffmpeg, node (for JS runtime).
set -e

YTDLP="yt-dlp --js-runtimes node -f bv*[height<=1080]+ba/b[height<=1080] --write-auto-subs --sub-langs en --convert-subs srt --embed-metadata"

declare -a VIDEOS=(
  "https://www.youtube.com/watch?v=VIDEO_ID|D:/output/Chinese Title|Chinese Title"
)

TOTAL=${#VIDEOS[@]}
DONE=0
FAILED=0

echo "========================================="
echo "  Batch Download: $TOTAL videos"
echo "  1080P + English subtitles"
echo "========================================="

for ENTRY in "${VIDEOS[@]}"; do
  IFS='|' read -r URL SUBDIR CN_TITLE <<< "$ENTRY"

  # Skip if video file already exists
  VIDEO_COUNT=$(ls "$SUBDIR"/*.mp4 "$SUBDIR"/*.mkv "$SUBDIR"/*.webm 2>/dev/null | wc -l)
  if [ "$VIDEO_COUNT" -gt 0 ]; then
    echo "[SKIP] $CN_TITLE (already downloaded)"
    DONE=$((DONE + 1))
    continue
  fi

  echo ""
  echo "========================================="
  echo "[$((DONE + FAILED + 1))/$TOTAL] Downloading: $CN_TITLE"
  echo "========================================="

  mkdir -p "$SUBDIR"

  if $YTDLP -o "$SUBDIR/%(id)s.%(ext)s" "$URL"; then
    # Rename to Chinese filenames, preserving language tags
    for f in "$SUBDIR"/*; do
      base=$(basename "$f")
      ext="${base##*.}"
      case "$base" in
        *.mp4|*.mkv|*.webm)
          mv "$f" "$SUBDIR/$CN_TITLE.$ext" ;;
        *.srt|*.vtt)
          # Strip the video ID prefix, keep the language tag
          # e.g. "dQw4w9WgXcQ.en.srt" → "Chinese Title.en.srt"
          #      "dQw4w9WgXcQ.en-US.srt" → "Chinese Title.en-US.srt"
          #      "dQw4w9WgXcQ.srt" → "Chinese Title.srt" (no lang tag)
          rest="${base#*.}"  # en.srt or en-US.srt or srt
          if [ "$rest" = "srt" ] || [ "$rest" = "vtt" ]; then
            mv "$f" "$SUBDIR/$CN_TITLE.$rest"
          else
            mv "$f" "$SUBDIR/$CN_TITLE.$rest"
          fi
          ;;
      esac
    done
    echo "[OK] $CN_TITLE downloaded and renamed"
    DONE=$((DONE + 1))
  else
    echo "[FAIL] $CN_TITLE - download failed"
    FAILED=$((FAILED + 1))
  fi

  # Pause between downloads to avoid rate limits
  sleep 5
done

echo ""
echo "========================================="
echo "  BATCH COMPLETE"
echo "  Success: $DONE | Failed: $FAILED | Total: $TOTAL"
echo "========================================="
