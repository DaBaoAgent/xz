#!/bin/bash
# 抗 YouTube 间歇性 bot 验证下载器（youtube-batch-download 技能配套脚本）
# 用法: bash robust_dl.sh "视频URL" "输出目录" [代理]
# 行为: 轮询多个 player_client 探测可用者 → 立即下载 → 被拦则等待重试（最多15轮）
# 依赖: yt-dlp + Node/deno (--js-runtimes)
# 代理优先级: 第3个参数 → XZ_PROXY → YTDLP_PROXY/YT_PROXY → 本地默认

URL="${1:?用法: bash robust_dl.sh 视频URL 输出目录 [代理]}"
DIR="${2:?用法: bash robust_dl.sh 视频URL 输出目录 [代理]}"
PROXY="${3:-${XZ_PROXY:-${YTDLP_PROXY:-${YT_PROXY:-http://127.0.0.1:15715}}}}"
case "$PROXY" in *://*) ;; *) PROXY="http://$PROXY" ;; esac
CLIENTS=(android tv mweb web_embedded web_safari ios android_vr default)

for round in $(seq 1 15); do
  echo "===== round $round ====="
  WIN=""
  for c in "${CLIENTS[@]}"; do
    OUT=$(yt-dlp --js-runtimes node --proxy "$PROXY" \
      --extractor-args "youtube:player_client=$c" \
      -f "bv*[height<=1080]+ba/b[height<=1080]" \
      --skip-download --print "%(format_id)s" "$URL" 2>&1)
    RC=$?
    if [ $RC -ne 0 ]; then continue; fi
    if echo "$OUT" | grep -qiE "Sign in to confirm|Video unavailable|Requested format is not available|drm protected|not made this video available|has been skipped as they are"; then
      continue
    fi
    if [ -z "$OUT" ]; then continue; fi
    WIN="$c"
    echo "探测成功: client=$c"
    break
  done

  if [ -z "$WIN" ]; then
    echo "全部 client 被拦,等待 90 秒"
    sleep 90
    continue
  fi

  echo "开始下载 (client=$WIN)"
  yt-dlp --js-runtimes node --proxy "$PROXY" \
    --extractor-args "youtube:player_client=$WIN" \
    -f "bv*[height<=1080]+ba/b[height<=1080]" \
    --write-subs --write-auto-subs --sub-langs "en(-orig)?" \
    --convert-subs srt --embed-metadata --no-warnings --no-overwrites \
    -o "$DIR/%(id)s.%(ext)s" "$URL"
  RC=$?
  echo "yt-dlp 退出码: $RC"
  if [ $RC -eq 0 ]; then
    echo "===== 下载完成 ====="
    exit 0
  fi
  echo "下载被拦,等待 60 秒后重试"
  sleep 60
done
echo "===== 15 轮后仍未成功 ====="
exit 1
