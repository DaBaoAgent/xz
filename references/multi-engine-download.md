# 多引擎下载：dl.py 统一入口（2026-12-05 实测）

xz 从「YouTube 一条线」扩成四条线：yt-dlp（通用视频）、N_m3u8DL-RE（HLS/DASH 直链+直播）、
yutto（B 站）、gallery-dl（图集）。全部通过 `scripts/dl.py` 按链接自动路由。

## 1. 引擎与路由

| 链接特征 | 引擎 | 底层命令 | 装法 |
|---------|------|---------|------|
| `magnet:?xt=` | magnet | `magnet_download.py` → aria2 | `winget install aria2.aria2` |
| `bilibili.com` / `b23.tv` | bilibili | `yutto` | `uv tool install yutto` |
| `*.m3u8` / `*.mpd` / `*.ism` | re | `N_m3u8DL-RE` | `winget install nilaoda.N_m3u8DL-RE` |
| pixiv / x.com / weibo / reddit / tumblr / artstation / danbooru / pinterest … | gallery | `gallery-dl` | `winget install mikf.gallery-dl` |
| 其余 | ytdlp | `yt-dlp`（外挂 aria2c） | 已有 |

`--engine ytdlp|re|bilibili|gallery|magnet` 可强制覆盖；`--dry-run` 只打印命令不发请求。

```powershell
python scripts/dl.py "https://www.bilibili.com/video/BV1xx" -q 1080 -d "E:\B站"
python scripts/dl.py "magnet:?xt=urn:btih:..." -d "E:\磁力"
python scripts/dl.py "https://x.com/foo/media" -d "E:\图集" --list
python scripts/dl.py --status -d "E:\B站"
```

## 2. 三个新引擎的边界

### N_m3u8DL-RE（流媒体直链）

- **只在 yt-dlp 抽不出流时用**：页面里没有 `yt-dlp` 能识别的流、只有一条 m3u8/dash 直链；
  或者需要手动给 AES-128 密钥、录直播。
- 有 `--probe`（= `--skip-download`）先解析：打印码率/分片数/时长，确认后再下。
- 0.6 beta 的参数改名过：线程是 `--thread-count`（不是 `-mt`），混流是
  `--mux-after-done format=mp4`，没有 `--proxy`，代理走 `HTTP_PROXY/HTTPS_PROXY` 环境变量。
- 加密流：`--key KID:KEY`（可多次）或 `--key-text-file`，程序自动调 mp4decrypt/shaka/ffmpeg。
- 直播：`--live-record-limit 00:05:00`，会自动开 `--live-real-time-merge`。

```powershell
python scripts/stream_download.py "<直链>" --probe
python scripts/stream_download.py "<直链>" -d "E:\流" --name "07-某片" --threads 16
python scripts/stream_download.py "<直播>" --live-limit 00:10:00 -d "E:\直播"
```

### yutto（B 站）

- BBDown 已在 2026-05 归档、bilix 2024 停更，**yutto 是现在唯一高频维护的 B 站 CLI**。
- 画质码：127=8K、126=杜比、125=HDR、120=4K、116=1080P60、112=1080P+、80=1080P、64=720P、32=480P。
  `dl.py -q` 吃的是高度（1080/720），内部映射成画质码；直接调 `bilibili_dl.py` 时才用码。
- 1080P+ / 番剧 / 课程要登录态：`XZ_BILI_AUTH` 或 `~/.xz/secrets.json` 的
  `{"bilibili": "SESSDATA=...; bili_jct=..."}`。
- 默认不生成弹幕（`--no-danmaku`），要弹幕加 `--danmaku`；字幕默认生成，`--no-subtitle` 关。

### gallery-dl（图集/图文）

- 支持 200+ 站点，按页/用户/话题整批抓，自带 `--download-archive` sqlite 去重
  （xz 侧落在 `<下载目录>/_xz/archive.sqlite3`，重跑不会重复下）。
- `--list` 只列 URL（预检），`--range 1-50` 限量，`--cookies` 传 Netscape cookies.txt。
- 包装器会写一份受控 config：重试 3 次、超时 30s、请求间隔 1–3s，避免高频被封。
- 站点风控差异极大：Pixiv 需要 cookies 才能看 R18/关注流；X/微博 基本要登录态；
  Reddit 走公开 JSON 有时也会 403，改用 cookies 或干脆换源。

## 3. yt-dlp 提速（不换项目）

```powershell
yt-dlp --downloader aria2c --downloader-args "aria2c:-x16 -s16 -k1M --file-allocation=none" `
  --concurrent-fragments 8 -f "bv*[height<=1080]+ba/b" "<URL>"
```

- 单连接 HTTP 下载 → aria2c 16 连接，是实测收益最大的一项。
- m3u8/DASH 分片走 `-N 8`（并发分片），比默认串行快数倍。
- **探测阶段（`--skip-download --print`）继续保持串行 + 间隔**，并发探测会直接触发 429/机器人验证。
- 被 CDN 单点限速（30–100KB/s）的片子，提速参数救不了，仍要 kill + 换节点重开。

## 4. 后台与状态

- `--background` 用 `pythonw.exe` 重新拉起自己（`CREATE_NO_WINDOW|DETACHED_PROCESS`），无控制台窗口。
- 台账统一在 `<下载目录>/_xz/job.json`，日志 `_xz/<engine>.log`（`re.log` / `bilibili.log` / `gallery.log`）。
- `python scripts/dl.py --status -d <目录>` 打印每个任务的存活状态 + 日志尾部 4 行。
- 引擎输出编码不统一：.NET 的 N_m3u8DL-RE 重定向后是 GBK，其他多是 UTF-8，
  `_dlcommon.run_stream()` 逐行先按 UTF-8 解、失败/含替换符再按 GBK 解，所以日志里中文不乱码。

## 5. 坑

1. `dl.py -q 1080` 给 B 站会自动映射成 80；直接调 `bilibili_dl.py` 时写 `-q 1080` 会被 yutto 拒绝。
2. N_m3u8DL-RE 的 `--auto-select` 会同时选视频+音频+字幕，最后按 `--mux-after-done` 混流；
   只想留某条轨就用 `-sv/-sa/-ss`，别混着用 `--auto-select`。
3. gallery-dl 的 `--download-archive` 只记"抓过的 URL"，文件被手动删掉后不会自动补，要重抓得清 archive 里对应行。
4. B 站下载目录直接用 yutto 的标题命名，中文/斜杠已由 yutto 清洗；不要再用 `--name` 二次改名。
5. 三条新引擎都是"单任务前台进程"，批量请外层循环调用或 `--background` 排队，别并发打同一站点。
6. 版权边界不变：只用于公有领域 / CC / 已授权素材；B 站、图集站的风控与授权由使用者自负。
