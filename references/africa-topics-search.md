# 非洲底层生存纪录片 选题搜索+下载案例(2026-08-03)

用户做抖音纪录片解说，非洲底层生存题材是已验证流量方向（B站：几内亚童工40万播、
乌干达艾滋家庭、东非坦桑尼亚）。本案例：YT 原片搜索 + 下载到 `D:\新选题4`。
**核心教训（android 静默降360p）已入 SKILL.md Pitfalls，本文件只记题材搜索配方。**

## 已验证的搜索查询集（9个，各 ytsearch30）

几内亚童工：
- `Guinea child labor documentary`
- `child miners Guinea gold documentary`
- `Guinea children working mine documentary`

乌干达艾滋家庭：
- `Uganda AIDS family documentary`
- `Uganda HIV orphans documentary`
- `Uganda grandmother raising grandchildren AIDS documentary`

东非坦桑尼亚（社会/生活类，非野生动物）：
- `Tanzania documentary full`
- `Tanzania survival documentary`
- `East Africa Tanzania people documentary`

9 查询合并去重得 233 唯一，时长≥30min 筛出 82 候选。

## 主题命中规律（选片时按此过滤，别选风光/动物片）

- **几内亚**：`Deadliest Journeys - Guinea`、`World's Most Dangerous Roads - Guinea`
  （Free Documentary/Show Me the World 频道，48min+，1080p 源齐全）
- **乌干达艾滋**：`Born in Africa Philly Lutaaya`（87min 长片但源仅 240p）、
  `The Mango Tree: Living with HIV in Uganda`（32min）、`IDI DOCUMENTARY: History of AIDS/HIV`
- **坦桑尼亚社会**：`Forced to Beg: Tanzania's Trafficked Kids`（BBC Africa Eye 46min，无字幕）、
  `Tanzania's Water War`、`Amazing Quest: Stories from Tanzania`、`Inside the Tanzania-Zambia Railway`
- **BBC Africa Eye 纪录片大多无英文字幕**（YouTube 未提供），接受无字幕状态
- 纯野生动物/旅游风光片（Serengeti、Safari、4K travel）与"底层生存"主题不符，过滤掉

## 分辨率坑（本次返工根源）

首批 14 片用 `player_client=android` + `bv*[height<=1080]` 下载 → **11/13 片全是 360p**，
用户投诉"你下载的都是360p以下的"。修复：`default` client + `bv*[height>=720][height<=1080]`
高度下限格式串，重下后 ffprobe 确认 1920×1080。详见 SKILL.md「android client 静默降级 360p」。

## 批次状态

- `tasks_africa.json`：13 条任务（rank/主题/cn/en/url）
- `blocked_africa.json`：12-坦赞铁路（全client 403，CDN 级）
- 04-生于非洲源本身仅 240p，如实告知用户，不静默交付
- 输出目录 `D:\新选题4\`，日志 `~/yt-rank/download_africa_hd.log`
