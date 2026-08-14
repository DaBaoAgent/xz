# 二创选题调研配方（2026-08-04 实测，纪录片频道）

场景：用户频道（纪录片赛道，BBC风口播二创）要"最近一年 YouTube 播放量最高的 30 分钟以上长视频"选题，
先给 20 个审核，**不下载**。

## 搜索配方（12 查询，每个 ytsearch30）

```python
QUERIES = [
    "documentary full 2025", "documentary full 2026",
    "true crime documentary full", "survival documentary 2025",
    "war documentary 2025", "history documentary 2025",
    "mystery documentary 2025", "BBC documentary 2025",
    "undercover documentary", "nature wildlife documentary 2025",
    "food documentary 2025", "deep web documentary 2025",
]
```

12 查询合并去重 ≈ 334 候选，≥30 分钟 ≈ 279。`--flat-playlist --dump-json` 拿 id/title/duration/channel/upload_date。

## ⚠️ 日期过滤：--dateafter 对 ytsearch 不可靠

实测 `--dateafter 20250804` 后搜索结果仍混入 2023-12 ~ 2024-11 的老片（117/279 是更早或未知日期）。
**正确路径**：播放量批量获取时输出 `%(upload_date)s`，事后 `upload_date >= "20250804"` 严格过滤
（近一年 162 条）。

## 播放量获取（280 候选版，10 分钟级任务）

- 每批 10 个 URL + `--print "%(id)s|%(view_count)s|%(duration)s|%(upload_date)s" --skip-download`
- **每批立即 `json.dump(views.json)` 增量保存**，重启时跳过已有 id（断点续跑）
- 前台 600s 超时会把内存数据全丢（本会话 25/28 批白跑）→ 必须 `background=true + notify_on_complete`
- 单批失败 try/except 包住，不中断整程

## 噪音剔除清单（入清单前）

1. **AI 假电影**：频道名 "Epic AI Films" / "ZED Drama" / "5 stars Entertainment" / "Unraveling the Scriptu…"，
   标题 = 明星名+年份+Full Movie（如 "KILL BOX (2026) Jason Statham × Scott Adkins"）——Deepfake 垃圾片，剔除
2. 非目标国家/非纪录片：恐怖游戏实况（"HAUNTED RAILWAY STATION"）、他国题材（巴基斯坦/新加坡）、
   短剧（"CHAIWAALAA Love Story"）
3. 老片（日期过滤后仍漏网的）——upload_date 事后过滤兜底

## 审核清单格式（20 条）

每条：排名 | 中文拟名 | 播放量 | 时长 | 上传日期 | 频道 | 对口度★级
结尾给"优先推荐"（★5：热度+叙事空间+解说可塑性）和"延续现有受众"衔接选题（如贫富分化接印度贫富系列、
埃及街头美食接印度美食系列）。
保存 `picks20.json`（含 id/title/view_count/duration/upload_date/channel），供审核后按 ID 直接进下载。

## 本会话样例数据（参考量级）

TOP: The Thinking Game(DeepMind, 4.4亿/84min)、FBI卧底3K党(1342万/41min)、未解之谜(HISTORY 677万)、
冲绳战役(Timeline 626万)、阿滕伯勒集锦(BBC Earth 511万)、卧底朝鲜(NatGeo 282万)、暗网(BBC 278万)、
彩票暴富诅咒(242万)…… 20 条横跨 AI/卧底/悬疑/战争/自然/犯罪/暗网/贫富/美食。
