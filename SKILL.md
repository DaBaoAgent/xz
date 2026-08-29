---
name: xz
description: YouTube批量调研下载：搜索筛选→英文字幕→高清视频，中文命名，字幕只留英文；抖音无水印下载（ttwid方案）。
version: 1.1.0
author: Dabao
tags: [youtube, douyin, download, subtitle, batch, chinese-rename, research]
platforms: [windows]
---

# XZ — YouTube 调研下载工作流

养老/康复辅具等题材的 YouTube 视频调研 + 批量下载：搜索筛选排行 → 中文字目录 + 英文 srt → 高清视频（IP 冷却后 web 客户端）。抖音无水印下载走 ttwid SSR 方案（scripts/douyin_download.py）。

## 触发

- 用户要求调研/下载 YouTube 某主题视频（如"养老康复辅具"）
- 需要按播放量排行、时长/画质筛选、批量下载

## 核心流程

### 0. 已下载清单排除（每次下载前必做）

下载任务开始前，先读 `D:\@新口播号\下载2\已下载清单.json`，把其中 `status=="ok"` 且 `mp4` 存在的视频 id 从待下载列表剔除。清单由下载脚本每个视频成功后即时追加（id/title_cn/views/dir/mp4/srt/status/time）。用户要求：**以后任何下载任务都要先排除已下载的**，禁止重复下载。

### 1. 搜索筛选（yt-search 技能）

```bash
yt-dlp --flat-playlist --dump-json --no-playlist --ignore-errors "ytsearch25:关键词"
```

- 8-10 个中英文关键词覆盖不同角度
- Python 汇总去重，`duration >= 1200`（20分钟）筛选，按 `view_count` 降序
- **分辨率验证**：`--dump-json ytsearch1:精确标题` 解析 `formats` 数组取最大 height（搜索端点不受 bot 检查；直接请求 watch 端点会 429）
- 过滤跑题关键词（对照主题语义）

### 2. 字幕下载（android 客户端绕过 bot 检查）

```bash
yt-dlp --no-playlist --skip-download --write-subs --write-auto-subs \
  --sub-langs "en" --convert-subs srt \
  --extractor-args "youtube:player_client=android" \
  --ffmpeg-location "<imageio_ffmpeg 的 ffmpeg.exe>" \
  -o "<子目录>/%(title)s.%(ext)s" URL
```

**关键**：IP 被 bot 检查（"Sign in to confirm you're not a bot"）时，`player_client=android` 可绕过——但 android 只提供 360p 格式（适合字幕/元数据，不适合高清视频）。部分视频会间歇性 bot 检查，重试 2-3 轮（间隔 60s）即可；个别视频完全无字幕轨道（如部分 BBC 视频），只能等视频下载后用 whisper 生成。

### 3. 视频高清下载（等 IP 冷却）

- bot 检查是 IP 级的，web 客户端恢复需要 1-6 小时冷却
- 后台脚本：每 10 分钟测 web 客户端格式列表是否含 ≥720p，恢复后逐批下载（每批 ≤4，`--sleep-requests 5 --sleep-interval 8`）
- 格式：`bestvideo[height<=2160][vcodec^=avc1]+bestaudio[ext=m4a]/best[height<=2160]`

### 4. 中文命名 + 清理

- 每个视频一个中文子目录（序号+中文标题，全角标点）
- **字幕只保留英文 `.en.srt`，删除 `.zh.srt`**（用户偏好：不要中文翻译）
- 视频和字幕文件名统一为中文（`{中文名}.mp4` / `{中文名}.en.srt`），子目录名即中文名

## VidBee 整合（多平台下载增强）

VidBee = yt-dlp 的 Electron 包装器，支持 **1000+ 网站**（YouTube/TikTok/Instagram/抖音/小红书等）。本地仓库已克隆并构建 CLI，作为 xz 的增强入口；所有 xz 命令可无缝换成 `vidbee`。

### 位置与命令

```bash
# 全局命令（包装脚本 C:\Users\Administrator\bin\vidbee）
vidbee :version
# 底层：node "D:\@佳康顺矩阵\@编程AI\repos\VidBee\apps\cli\dist\bin\vidbee.mjs" "$@"
```

### 工作方式（自动识别）

- **probe 模式**（含 `-j/--dump-json`、`-F`、`--print`、`--get-*`、`--skip-download`、`--list-subs` 等）：直接 spawn yt-dlp，不排队，等价直跑 yt-dlp
- **下载模式**（其余参数）：进 TaskQueue，可用子命令管理
- 每次调用输出**单个 JSON 文档**（`ok` / `mode` / `ytDlp.stdout` 字段），敏感参数自动脱敏

### xz 命令对照表

| xz 原命令 | vidbee 等价（参数完全一致） |
|---|---|
| `yt-dlp --flat-playlist --dump-json ... ytsearch25:关键词` | `vidbee --flat-playlist --dump-json ... ytsearch25:关键词` |
| 字幕下载（`--skip-download --write-subs --sub-langs en ...`） | `vidbee` 同参数（自动 probe，直接跑） |
| 高清下载（`bestvideo[...]+bestaudio[...]`） | `vidbee` 同参数（进队列，可 `:download list/cancel/pause/resume` 管理） |

**实用技巧**：因为 probe 模式直接转发，批处理脚本里把 `yt-dlp` 前缀换成 `vidbee` 即可，其余逻辑（解析 `--dump-json` 输出、中文命名、字幕清理）完全不动。

### 子命令（任务队列管理）

```bash
vidbee :status                      # 队列状态
vidbee :download list --status running
vidbee :download cancel <id>
vidbee :download retry <id>
vidbee :download logs <id>
```

### 多平台扩展

调研/下载 TikTok、抖音、B站、Instagram 等内容时用 vidbee（底层 yt-dlp 原生支持），无需额外脚本。

### 坑与限制

- **bot 检查仍是 IP 级**：VidBee 底层就是 yt-dlp，绕不过 GFW/YouTube 的 IP 封锁；xz 的 `player_client=android`、IP 冷却等待方案照常适用
- **better-sqlite3 本机编译失败**（node-gyp 无 VS 工具链）：它是可选依赖，仅影响 `--vidbee-local` 的崩溃恢复，核心功能不受影响；`--vidbee-local` 模式可用于无 Desktop 环境跑任务队列
- 本机**未安装 VidBee Desktop**：CLI 默认找 Desktop 描述符会失败/尝试启动，日常用 probe 模式（转发参数）即可，或加 `--vidbee-no-autostart`；下载模式想排队可用 `--vidbee-local`
- 输出是 JSON envelope，`ytDlp.stdout` 才是 yt-dlp 实际输出；脚本解析时先取该字段

## 2026-08 新坑（必须遵守）

- **yt-dlp 必须升级到 ≥2026.08 并加 `--js-runtimes node`**：旧版（如 2026.07.04）报 `[pot:bgutil:http]` 连本地 4416 失败，播放请求 HTTP 403（metadata 能拿、播放被拒）。新版内置 `bgutil script-node` PO token 方案自动生成 gvs PO Token，前提是 node 在 PATH（本机 v22.23.2）。升级：`python -m pip install -U yt-dlp -i https://pypi.tuna.tsinghua.edu.cn/simple`。**每个 yt-dlp 命令都要带 `--js-runtimes node`**。
- **SSL_CERT_FILE 坑（curl 77 错误）**：yt-dlp 的 curl 后端把 CAfile 指向 `D:\@佳康顺矩阵\hermes\.venv\...\certifi\cacert.pem`，路径含 `@` 开头会被 curl 当特殊语法解析 → `curl: (77) error setting certificate verify locations`，字幕/部分下载失败。解法：`cp <certifi>/cacert.pem D:/cacert.pem`，运行前 `export SSL_CERT_FILE="D:/cacert.pem"`。
- **下载命令模板（视频+字幕一步到位，web 客户端即可，不再需要 android 绕 bot）**：
  ```bash
  yt-dlp --no-playlist --js-runtimes node --ffmpeg-location <ffmpeg.exe> \
    -f "bestvideo[height<=1080]+bestaudio/best[height<=1080]" --merge-output-format mp4 \
    --write-subs --write-auto-subs --sub-langs "en" --convert-subs srt \
    --proxy http://127.0.0.1:15715 --socket-timeout 30 --retries 5 \
    --sleep-requests 5 --sleep-interval 8 -o "<子目录>/<中文名>.%(ext)s" URL
  ```

## 已失效方案（不要浪费时间）

| 方案 | 结果 |
|------|------|
| `--cookies-from-browser chrome/edge` | Chrome 新版 App-Bound 加密（Local State 有 `app_bound_encrypted_key`），yt-dlp 2026.07 不支持解密；Edge 同样 DPAPI 失败 |
| Chrome App-Bound 手动解密 | 双层 DPAPI：外层 SYSTEM 上下文可解（UAC ConsentPromptBehaviorAdmin=0 时用提权+SYSTEM计划任务），但内层带**版本特定熵**（硬编码在 chrome.dll），需逆向提取，成本过高 |
| Cobalt / Invidious 公共实例 | v7 API 已关、SSL 错误、实例同样被 bot 检查 |
| `--impersonate`、visitor_data、其他 player_client | 全部无效，bot 检查是 IP 级 |
| 中文字幕翻译 | 用户明确不要中文翻译，只保留英文 |

## GFW 网络阻塞（本机真实案例）

- **症状**：yt-dlp 直连超时（`Connection timed out`）、DNS 污染（youtube.com 解析到垃圾 IP）、Google IP 段 TCP 全超时
- **诊断**：`curl --noproxy "*"` 测 baidu(通)/youtube(不通) 区分内外网；`nslookup www.youtube.com 223.5.5.5` 看 DNS 是否污染
- **本机规律**：网络环境不稳定——某天可直连 YouTube（下载成功），第二天 GFW 全封（DNS污染+IP封锁）。**无代理软件时 YouTube 下载无法进行，纯等无意义**
- **系统代理残留坑**：注册表 `HKCU\...\Internet Settings` 的 ProxyEnable=1 + 死端口 15715 会拖累所有走系统代理的工具（yt-dlp 报 "Unable to connect to proxy"）。处理：`reg add HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings /v ProxyEnable /t REG_DWORD /d 0 /f`，并给 yt-dlp 加 `--proxy ""` 强制直连
- **后台等待脚本**：探测函数必须 try/except 捕获超时（yt-dlp 60s 超时会崩脚本），轮询间隔 10 分钟，设最大等待窗口（12h）防无限挂起

## 抖音无水印下载（2026-08 实战验证）

**背景**：yt-dlp 抖音提取器报 `Fresh cookies (not necessarily logged in) are needed`；旧 iteminfo 接口返回 `blocked`；公开解析API（jkyai/souke等）无响应。唯一稳定方案 = **ttwid Cookie + 分享页 SSR 数据提取**，纯 curl 即可，无需登录。

### 核心流程（5步）

1. **短链解析**：`curl -sI -o NUL -w "%{redirect_url}" https://v.douyin.com/xxxx/` → 302 到 `https://www.iesdouyin.com/share/video/{video_id}/?...`
2. **注册 ttwid**：POST `https://ttwid.bytedance.com/ttwid/union/register/`，body `{"region":"cn","aid":6383,"needFid":false,"service":"www.ixigua.com","migrate_info":{"ticket":"","source":"node"},"cbUrlProtocol":"https","union":true}`，从响应 Set-Cookie 头取 `ttwid=`
3. **取SSR数据**：带 `Cookie: ttwid={ttwid}` 和 iPhone Safari UA，GET `https://www.iesdouyin.com/share/video/{video_id}/`。HTML 中 `window._ROUTER_DATA = {...}`：取该行第一个 `{` 到 `</script>` 之间做 JSON。数据在 `loaderData["video_(id)/page"].videoInfoRes.item_list[0]`，含 desc/author.nickname/video.play_addr.uri/video.cover.url_list
4. **无水印下载**：`https://aweme.snssdk.com/aweme/v1/play/?video_id={play_addr.uri}&ratio=720p&line=0`（302→douyinvod CDN，`curl -sL` 下载）。`playwm` 接口是带水印版，勿用
5. **封面**：`video.cover.url_list[0]` 下载，实际是 **webp** 格式（勿按 .jpeg 存）

### 坑（必读）

- **不带 ttwid 时 SSR 只返回壳数据**（`video_layout: null`，item_list 为空）——必须先注册 ttwid
- **desc 可含换行符和 #标签后缀**：文件名需清洗——去 `#` 后缀、正则剔除 `\r\n\\/:*?"<>|`、压缩空白、限60字
- **偶发 0 字节下载**：重试（重注册 ttwid + sleep 3s）即可恢复
- **JSON 提取别用正则到 `</script>` 之外**：`_ROUTER_DATA` 在 HTML 尾部，取到 `</script>` 截断即可
- Windows 下 subprocess 用列表参数（不用 shell=True），UA 固定 iPhone Safari
- 时长单位毫秒（video.duration / 1000）；statistics 里只有 aweme_id，无播放量

### 现成脚本

`scripts/douyin_download.py` — 完整可复用：单链接或批量，短链直传，自动命名 `{desc截断}-{作者}-无水印.mp4` + 封面 webp，存到指定目录。用法：`python douyin_download.py <输出目录> <链接1> [链接2] ...`

## 参考

- `youtube-search`：排行筛选
- `youtube-batch-download`：demucs 去人声等扩展
