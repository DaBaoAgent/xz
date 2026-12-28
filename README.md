<!-- README-PROMO:START -->
<p align="center">
  <img src="assets/readme/hero.webp" alt="XZ：YouTube 纪录片批量下载" width="100%" />
  <img src="assets/readme/workflow.webp" alt="XZ 工作流：搜索筛选、时长核验、下载视频、获取字幕、中文归档" width="100%" />
  <img src="assets/readme/beginner.webp" alt="XZ 新手上手：准备链接、运行脚本、自动归档" width="100%" />
</p>
<!-- README-PROMO:END -->

# xz — YouTube 下载伞形技能

> 原 `xz`（v1.0.0）已并入 `youtube-batch-download` 伞形技能（2026-08-09），本仓库为合并后的完整技能内容。

## 功能

YouTube 纪录片/视频全流程工作流：

1. **搜索筛选** — 榜单/选题调研（youtube 官方榜单、话题搜索）
2. **选片铁律** — 只选 30–90 分钟高清（`1800s <= duration <= 5400s`）
3. **批量下载** — 1080P + 字幕（两阶段：先视频后字幕，避免 429）
4. **中文命名** — 中文标题 + 播放量编号
5. **归档整理** — `NN-` 前缀分组归入子目录（1 视频 + 1 字幕，只保留一个英文字幕）

YouTube 上找不到的片源，走第二条通道：

6. **磁力/BT 下载** — btdig + TPB 聚合搜磁力 → aria2 后台静默下载（Windows 全程无控制台窗口，进度/停止都有命令）
7. **多引擎统一入口** — `dl.py` 按链接自动路由：B 站走 yutto、m3u8/dash 直链与直播走 N_m3u8DL-RE、图集站走 gallery-dl、其余走 yt-dlp（外挂 aria2c + 分片并发）

## 结构

| 路径 | 内容 |
|------|------|
| `SKILL.md` | 主技能文档（含合并历史、选片时长铁律、防封策略） |
| `references/` | 调研/策略文档（榜单研究、防 429/403、`magnet-btdig-tpb.md`、`multi-engine-download.md` 等）；`batch-download*.sh/.py` 为早期脚本的历史归档，现行脚本在 `scripts/` |
| `scripts/` | 下载/调研脚本：`batch_download.py`（`--parse <txt>` 解析榜单后批量下载）、`batch_download_robust.py`、`batch_hd_redownload.py`、`precheck_downloads.py`、`robust_dl.sh`、`batch-download.sh`、`download.sh`、`youtube_rank.py`、`topic_search.py`、`probe-subs.py`、`proxy-speedtest.py`、`check-resolution.py`、`dl.py`、`magnet_search.py`、`magnet_download.py`、`stream_download.py`、`bilibili_dl.py`、`gallery_dl.py`、`douyin_download.py`；公共库 `_dlcommon.py`、`_batchcommon.py` |
| `templates/` | 按播放量重命名模板 |

## 环境要点

- 国内需代理：默认 `http://127.0.0.1:15715`；统一用 `XZ_PROXY` 指定（`YTDLP_PROXY`/`YT_PROXY` 为兼容别名），不设则读系统代理，脚本自动传给 yt-dlp `--proxy`
- 全视频媒体 403 = 出口 IP 封禁 → 换出口国（US→UK 立解）
- 单视频 403 = CDN 限制
- ffmpeg/ffprobe 8.1.1 不在 PATH：`C:\Users\xxx13\ffmpeg\ffmpeg-8.1.1-essentials_build\bin\`
- 磁力通道要装 `aria2`（`winget install aria2.aria2`）；btdig 国内直连不通、必须走系统代理，且 429 限流是常态（冷却 ≥90s）
- 多引擎通道：`uv tool install yutto`、`winget install nilaoda.N_m3u8DL-RE`、`winget install mikf.gallery-dl`
- yt-dlp 提速：`--downloader aria2c --downloader-args "aria2c:-x16 -s16 -k1M"` + `--concurrent-fragments 8`，`dl.py` 默认已带

## 使用

```bash
# 批量下载：解析榜单 txt 生成 tasks.json 后串行下载（代理走 XZ_PROXY/系统代理）
python scripts/batch_download.py --parse urls.txt

# 磁力：搜 → 挑第 2 条 → 后台静默下
python scripts/magnet_download.py search "BBC planet earth 1080p" --source tpb --limit 10 --pick 2 --dir "E:\磁力\地球脉动"

# 统一入口：按链接自动选引擎（B站 / 直链 / 图集 / YouTube / 磁力）
python scripts/dl.py "https://www.bilibili.com/video/BV1xx" -d "E:\B站" -q 1080
python scripts/dl.py "https://x.com/foo/media" -d "E:\图集" --list
python scripts/dl.py "https://cdn.example.com/master.m3u8" -d "E:\流" --engine re

# 磁力：从磁链表批量下 / 看进度
python scripts/magnet_download.py add --input magnets.txt --dir "E:\磁力\越战"
python scripts/magnet_download.py status --dir "E:\磁力\越战"
```

详见 `SKILL.md`。
