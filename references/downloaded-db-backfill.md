# 已下载ID库：构建/回填/写回（2026-08-07 实测）

全局排除库 `$HERMES_HOME/downloaded_videos.json`（本机
`C:\Users\xxx13\AppData\Local\hermes\downloaded_videos.json`），结构：

```json
{"<videoID>": {"cn": "中文名", "views": 播放量, "added": "YYYY-MM-DD", "source": "批次名/文件名"}}
```

ID 是排除主键（cn 可为空，不阻塞功能）。**下载归档完成后立即写回**
（趁重命名映射在手边，别拖到下次会话——ID 会随目录移动/改名丢失）。

## 首次构建：从历史批次产物反推（本会话 127 条实测）

数据源优先级与提取模式：

1. **任务清单**（主证据）：`tasks.json` / `tasks51-100.json` / `tasks_africa.json` /
   `final50.json` / `rank51-100.json` —— 递归提取 `id` 字段与 `url` 里的 `v=`/`youtu.be/`
2. **下载日志**（补充确认）：`download*.log` / `robust_dl.log` / `india*/download.log` 等，
   成功行特征：
   - `[N] DONE 完成: ... (https://www.youtube.com/watch?v=ID)`
   - `VIDEO <ID>: OK` / `A-OK <ID>`
   - 合并路径 `...\<ID>.webm`（Merger 行）
3. **blocked 反查剔除**（关键）：`blocked_list.json` 等只有 `{rank, status, cn}` 无 ID——
   按 rank 在任务清单里反查 ID 剔除。region/dead/403/lowres 的**不算已下载**，下次要能重试
4. 日志确认的条目 cn 为空属正常（ID 是主键）；`downloaded.txt` 这类纯中文标题清单
   无 ID 无法入库，靠对应批次的 tasks.json 覆盖

参考脚本：`~/yt-rank/collect_downloaded.py`（v2 版含 blocked rank 反查 + 日志模式）。

## 写回时机（两个技能都已内置）

- xz 技能 Phase 0（读库排除）+ Phase 6 归档后（写回）
- youtube-batch-download Phase 4（读库排除）+ 下载归档后（写回）
- 写回字段：`db[vid] = {"cn": 中文名, "views": 播放量, "added": 今天, "source": 批次名}`

## 注意

- 库内排除用 `c["id"] not in db`（候选的 id 字段），不要用 URL 匹配
- 用户要求"所有下载过的视频默认排除"（2026-08）——每次下载任务开工前必读库
