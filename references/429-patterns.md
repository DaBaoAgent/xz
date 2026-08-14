# 429 Rate-Limit Patterns (2026-07-19)

## Pattern 1: Greedy `--sub-langs 'en.*'` inside single command

When `--sub-langs 'en.*'` is used, yt-dlp lists ALL matched subtitle tracks:

```
[info] FMds9JelUqw: Downloading subtitles: en, en-DfDlxigQafw, en-US-DfDlxigQafw,
  en-ar, en-bg, en-zh, en-hr, en-cs, en-da, en-nl, en-en, en-orig, en-en-DfDlxigQafw,
  en-en-US-DfDlxigQafw, en-fil, en-fi, en-fr, en-de, en-el, en-iw, en-hi, en-hu,
  en-id, en-it, en-ja, en-ko, en-ms, en-no, ...
```

yt-dlp then tries to download EACH of these as a separate timedtext API call. The first 2-3 succeed, then:

```
ERROR: Unable to download video subtitles for 'en-ar': HTTP Error 429: Too Many Requests
```

The entire yt-dlp invocation exits with rc=1 — video is never downloaded.

**Root cause**: `--sub-langs` accepts regex. `en.*` greedily matches `en-ar` (English→Arabic auto-translated), `en-bg`, `en-zh`, etc.

**Fix (2026-08 实测，首选)**: `--sub-langs "en(-orig)?"` — 正则同时匹配手动 `en` 和
原始自动字幕 `en-orig`，排除一切翻译变体。不要用精确代码列表 `"en,en-US,en-GB"`：
很多视频只有 `en-orig` 轨，精确列表会漏掉 → 无字幕。

（早期建议 "exact codes" 已废弃——它解决 429 但牺牲了 en-orig 字幕。）

## Pattern 2: Parallel yt-dlp processes

Running 4 yt-dlp processes simultaneously (one per batch of 3 videos each) — the first process's first video succeeded, but subsequent processes hit 429 on subtitle download.

**Fix**: Serial execution only. `time.sleep(12)` between videos.

## Pattern 3: Retry success rate

After waiting ~30 minutes (natural cooling from the serial run completing successfully-downloaded videos), the two-step retry succeeded for 4 of 5 failed videos. The 5th hit a sign-in wall on step 2 but the .vtt from step 1 was already on disk — manual conversion worked.

**2026-08 更新：不再用两步法。** 一图流命令失败后直接原命令重试 2-3 次（间隔 20-30s），
重试前清理 `.vtt`/`.srt`/`.ytdl` 残留、保留 `.part` 续传。429 和 403(Forbidden, 视频数据)
都是瞬时错误，原地重试大多能过。见 SKILL.md"批量下载失败 → 同命令原地重试"。

## Successful command template

```bash
yt-dlp --js-runtimes node -f "bv*[height<=1080]+ba/b[height<=1080]" \
  --write-subs --write-auto-subs \
  --sub-langs "en(-orig)?" \
  --convert-subs srt --embed-metadata \
  -o "DIR/%(id)s.%(ext)s" \
  "URL"
```
