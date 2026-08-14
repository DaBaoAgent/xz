# 全品类二创选题调研配方（2026-08-07 实测，不局限纪录片）

场景：用户要从 YouTube 找**全品类**高播放视频做中文解说二创（发抖音/小红书/视频号），
先出**深度报告 + 目录清单**，**不下载**，等用户勾选后走下载流程。

与 `topic-research-2026.md`（纪录片频道版）的区别：题材不设限、按"国内解说流量"设计主题矩阵、
产出含赛道分析/版权矩阵/平台策略的完整报告。

## 主题矩阵（10 大题材 × 2 查询 = 20 个 ytsearch30）

```python
QUERIES = {
    "历史战争": ["war documentary full", "history documentary full"],
    "犯罪悬案": ["true crime documentary", "unsolved mystery documentary"],
    "科普知识": ["science documentary full", "how it works documentary"],
    "AI科技":   ["AI documentary 2026", "future technology documentary"],
    "商业财富": ["business documentary", "money documentary how rich"],
    "自然动物": ["wildlife documentary 4k", "animal attack documentary"],
    "灾难事故": ["disaster documentary", "plane crash investigation documentary"],
    "奇闻秘境": ["abandoned places documentary", "mysterious places documentary"],
    "黑帮人物": ["mafia documentary", "famous criminal biography documentary"],
    "太空宇宙": ["space documentary 2026", "universe documentary"],
}
```

题材选择逻辑 = 国内平台解说流量验证过的类目（悬案/历史/奇闻是抖音流量王，科普/AI/商业是小红书收藏池）。

## 搜索一条命令拿全（2026-08-07 实测核心优化）

```bash
yt-dlp --proxy 127.0.0.1:15715 --js-runtimes node --flat-playlist --no-warnings \
  --print "%(id)s\t%(view_count)s\t%(duration)s\t%(channel)s\t%(title)s" \
  "ytsearch30:<关键词>"
```

- **flat-playlist 直接带 view_count/duration/channel** → 播放量筛选零额外请求
  （旧流程"每批10个URL补抓播放量"几十次提取 = bot 检测高风险，已淘汰）
- ⚠️ `upload_date` flat-playlist 不返回（None）；要按近一年过滤只能事后批量补
- 每查询间隔 2s，20 查询 ≈ 4 分钟，后台跑 + 原始行存 raw.json

## 筛选管线（实测数据量级）

1. 合并去重（600 原始 → 529）+ **排除 `$HERMES_HOME/downloaded_videos.json` ID库**
2. `duration >= 1200` 且 `views >= 50万` → 291 合格
3. **启发式剔除无人声/睡眠向**（口播二创废片，探测前先砍）：
   `["fall asleep","sleep","scenic","relax","ambient","4k nature","nature scenes","soundscapes","meditation","lullaby","rain sounds","white noise","for sleeping","calm","ocean sounds"]`
   命中标题即剔——这类片字幕稀疏（音乐背景），探测也救不回来
4. **字幕探测**（Top100 内）：`--skip-download --write-auto-subs --write-subs --sub-langs "en(-orig)?"`
   `--convert-subs srt --ffmpeg-location <剪映ffmpeg>`，统计 .srt **和** .vtt 行数、跳过 <500B 空壳；
   每 2 条立即写 probe.json（防中断）；每批 8 个间隔 5s。实测 94 条探测 90 条字幕完整
5. 精选：字幕 ≥100 行 + 时长 20min~4h，**按题材均衡取数**（流量题材 5 个、小众 2 个）

## 报告六段结构（交付物 1：md 放桌面）

1. **调研概览**（方法/数据量级表）
2. **十大题材赛道分析**：每题材给 ★ 推荐 + 深度文字（平台热度 × 解说适配 × 账号对口 × 竞争度）
3. **精选 40 候选清单**：中文拟名/播放量/时长/字幕行数/题材/频道 表格
4. **优先推荐 Top10**：每个给 3 秒钩子/解说角度（悬念前置、揭秘、对比、故事重述、观点输出）
5. **版权风险矩阵**（关键差异化价值）：
   - 🔴 高 = BBC/NatGeo/PBS/HISTORY/Google 官方频道 → 精二创（全新文案+重剪辑）测试容忍度
   - 🟡 中 = DW/WSJ/Timeline/WELT/Real Stories → 重写文案+二次剪辑
   - 🟢 低 = Epic History/Mayday/Criminal Core/EXPLORE WITH US/BuzzFeed 等中小频道 → 常规二创保底
6. **平台发布策略**：抖音=3秒钩子+情绪（悬案/奇闻/灾难优先）；小红书=涨知识收藏（科普/商业/AI）；
   视频号=中老年转发（历史/太空/自然）；节奏=每周3-4更，2主赛道+1涨粉+1视觉调节

## 交付物 2：目录清单 txt（用户勾选后下载）

```
【 1】中文拟名 | 播放量 | 时长 | 题材 | 频道
链接: https://www.youtube.com/watch?v=ID
```
- 落桌面 `~/Desktop/<主题>二创选题目录清单-YYYY-MM-DD.txt`，utf-8
- 用户删掉不要的条目后说"开始下载" → 按 youtube-batch-download Phase 5 解析下载
- 同时存 `picks_final.json`（含 id/播放量/时长/题材/频道/字幕行数），下载时按 ID 直取

## 中文拟名要点

40 个标题逐个手翻（本会话直接写在报告脚本 dict 里，不必调 API）：
- 直译为主 + 悬念/钩子词（"诡异""惊天""背后""真相"）
- 保留专有名词（Mayday/福乐鸡/麦道夫）
- 中文名要能被搜索召回（题材词 + 钩子词）

## 报告生成脚本注意（2026-08-07 踩坑）

- 分析文字 dict 里中文引号统一用「」，**每段写单行完整字符串**——跨行拼接行尾带 `'` 会
  SyntaxError: unterminated string literal
- 脚本内硬编码 CN（中文拟名）/ANGLE（解说角度）/TRACK_ANALYSIS（赛道分析）/TOP10 dict，
  数据表部分从 picks JSON 动态渲染
