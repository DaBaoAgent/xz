# 监狱2批次完整案例（2026-08-09/10 实测）

20片监狱纪录片批次下载到 `F:\16 监狱2`。本篇记录 ID 反查排除法、ffmpeg merge 根因、
android 静默降级返工、首败即停冷却的完整过程，供同类批次参考。

## 任务与排除

- 目标：监狱主题按播放量 Top20，排除已下载的10个（用户口述）。
- 已下载证据：`F:\@成片` + `F:\@成片\@已发` 里 10 个监狱成片中文子目录（05/06/07/11/12/14/15/16/17/19）。
- 历史批次实际下载过 **20 个**（用户记忆只有10个成片）：session_search 找 2026-07-29 下载会话，
  会话内 read_file 的榜单 txt（`YouTube监狱纪录片Top20_按播放量排行.txt`）带完整
  `视频链接: https://www.youtube.com/watch?v=<ID>` → 提取全部 20 个 ID。
- 排除集 = 历史批次 20 个 ID + `downloaded_videos.json` 全库（216条）→ 候选 121 条按播放量取 Top20。

## 时间线（教训浓缩）

| 时间 | 事件 | 教训 |
|---|---|---|
| 21:38 | 批次启动，01号探测全过 | — |
| 21:38-22:04 | 01号15轮全"被拦" | 误判 bot 墙，实际是 ffmpeg merge 失败伪装 |
| 22:10 | kill + 零请求冷却 | 技能铁律触发 |
| 22:21 | 发现 `.tmp` 有 f399+f251 分离流但无合并文件 | **判别铁律：分离流在=merge失败，不是bot墙** |
| 22:21 | 加 `--ffmpeg-location`（剪映自带）→ 01-04 全成 | 修复根因 |
| 23:19-05:17 | 05-20 每片烧15轮×90s=24分钟，共6.5小时白耗 | **首败即停：FAIL后下片round1再拦=墙，立即kill** |
| 05:17 | 批次退出=零请求冷却，探测05号立即成功 | 冷却后自愈，无需换节点 |
| 05:32 | 重启后 05-20 全在 round1 通过 | SKIP 秒过已完成项 |
| 05:40 | ffmpeg -i 验分辨率：19/20 号 640x360 ⚠️ | android 静默降级（源有 1080/720） |
| — | default client + `bv*[height>=720]` 重下 19/20 | 19号1080、20号720（源上限） |

## 两个根因 + 修复

### 1. 脚本缺 --ffmpeg-location → merge 静默失败 → 误判下载失败

- 症状：`.tmp` 里有 `<id>.f399.mp4`（视频流）+ `<id>.f251.webm`（音频流），无合并单文件；
  日志只显示"下载失败(已拉黑)"/"全部client被拦"，极易误判成 bot 墙。
- 根因：PATH 无 ffmpeg（WinGet 残留），yt-dlp 无法 merge → returncode≠0 → 脚本拉黑 client。
- 修复：cmd 加 `--ffmpeg-location %LOCALAPPDATA%\JianyingPro\Apps\<ver>\ffmpeg.exe`。
  `batch_download_robust.py` 已内置 find_ffmpeg() 自动查找 + timeout 7200。
- 验证：出现 `[Merger] Merging formats into ...` = merge 成功。

### 2. 格式串缺 [height>=720] → android 静默降级 360p

- 症状：19/20 号 android client 下出 640x360，源其实 1080/720。
- 根因：probe 用 `bv*[height<=1080]` 拿到 android 的 360p format_id 判"成功"。
- 修复：probe + download 格式串都必须
  `bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]`
  （2026-08-09 已写入 batch_download_robust.py 两处）。
- 返工：default client + 下限格式串重下已入库的低清项，下完 `ffmpeg -i` 验分辨率再算完成。

## 判别铁律（避免再错判）

- 真 bot 墙：`.tmp` 空或只有 `.part`；报 "Sign in to confirm you're not a bot"。
- merge 失败：`.tmp` 有分离流 fNNN 文件但无合并单文件；日志假报"下载失败"。
- 一个 FAIL 后下片 round1 也拦 = 墙 → kill 冷却，别烧完列表。
- 批次退出本身就是零请求冷却；重启前 `tasklist | grep yt-dlp` 确认无孤儿。
