# 已下载视频去重对照（E:\油管 → F:\@成片 迁移后）

> ⚠️ 2026-08-09 更新：`E:\油管` 目录已不存在，历史批次原始视频已归档/清理。
> 现在"已下载"的证据在 **`F:\@成片`**（用户发布成片，`@已发\` 子目录 + 根目录）——
> 中文子目录名即已下载清单。全局 ID 库 `$HERMES_HOME/downloaded_videos.json` 优先，
> 库不完整时用 **session_search 反查历史下载会话的榜单txt**（含完整视频链接）恢复 ID，
> 详见 SKILL.md "ID库不完整时：session_search 反查历史批次ID" 一节（2026-08-09 监狱批次实测）。

已下载目录**没有 yt-dlp info.json**（下载时未带 `--write-info-json`），
无法按视频 ID 精确去重。唯一可靠途径：**人工把候选英文标题与中文目录名对应**，
主题/频道/系列名三重匹配后剔除。

## 历史目录结构（2026-08 实测，E:\油管 已迁移）

```
E:\油管\
├── @日本纪录片\       日本专题 01-20（+ @已做\、@已发\ 子目录）
├── @未做\             近期选题6个（+ @已做\）
├── 监狱\              全球最严酷的监狱系列 05-20（+ @已做\）
├── 新选题\            历史/工程/灾难选题 03-24（+ @已做\）
├── BGM\               背景音乐素材（宇宙/人文/自然/动物/探秘/历史/战争/奇趣/非洲/@经典BGM）
└── 下载.txt           任务说明（链接列表已清空）
```

每个选题目录内含：`中文名.mp4|webm` + `发布信息.txt` + `口播稿.txt`。
**同一主题下载过 = 目录名已存在**，新榜单必须避开。

## 2026-08-02 榜单排除实例

播放量前80中实测1080p的69个里，对照目录剔除6个已下载：

| 候选英文标题 | 已下载目录名 |
|---|---|
| Inside Atlanta's Craziest Jail | 监狱\15-深入亚特兰大最疯狂的监狱 |
| Meet The Deadliest Men On Death Row: Inside Indiana State Prison | 监狱\09-深入印第安纳州死囚区生命的最后时刻 |
| Behind Bars: NECC Missouri, USA \| World's Toughest Prisons | 监狱\19-全球最严酷的监狱-美国密苏里州NECC |
| Maximum Security \| Inside Walpole State Prison | 新选题\06-最高戒备监狱 |
| Trevor McDonald Meets America's Most Dangerous Death Row Killers | 监狱\18-直面死囚区最危险的男人 |
| Why So Many Ancient Civilizations Collapsed At The Same Time | 新选题\17-青铜时代崩溃 |

## 匹配要点

- **英文标题直译对照**：频道系列名（Free Documentary / Realtime History / PBS /
  National Geographic）是强信号——同系列中文名往往保留系列特征词（"全球最严酷的监狱"、
  "抽干"、"世界最强"等）。
- **主题近似但视频不同**（如另一频道的同类二战全史）**不算已下载**，保留在榜单。
- 排除后若不足 N 条，从 1080p 候补（TOP_CHECK 余量）顺延补齐。
- 中文标题翻译用「」避免与 Python 字符串引号冲突。
