# 近N个月爆款调研配方（2026-08-07 实测：近3月50个审核清单全流程）

场景：用户要"最近3个月内的爆款二创素材，先列50个审核"。与通用选题调研（topic-research-2026.md）
的区别：**时效性优先**——必须按 upload_date 过滤，不能只按播放量排序。

## 关键前提：flat-playlist 不带 upload_date（2026-08-07 实测）
`--flat-playlist --dump-json` 和 `--print` 都拿不到 upload_date（字段为 None），
但 view_count / duration / channel 都在。`--dateafter` 对 ytsearch 不可靠（既有经验）。
**结论：近N月筛选 = 搜索后批量补抓 upload_date，无捷径。**

## 搜索配方（15题材×2查询=30查询，每查询带 2026/近期向词）
```python
QUERIES = {
  "历史战争": ["war documentary 2026", "history documentary 2026"],
  "犯罪悬案": ["true crime documentary 2026", "unsolved mystery 2026"],
  "科普知识": ["science documentary 2026", "space discovery 2026"],
  "AI科技":   ["AI documentary 2026", "artificial intelligence 2026"],
  "商业财富": ["business documentary 2026", "economy 2026 documentary"],
  "自然动物": ["wildlife documentary 2026", "animal documentary 2026"],
  "灾难事故": ["plane crash 2026 investigation", "disaster documentary 2026"],
  "奇闻秘境": ["mystery documentary 2026", "paranormal investigation 2026"],
  "黑帮人物": ["mafia documentary 2026", "crime story documentary 2026"],
  "太空宇宙": ["space documentary 2026", "NASA documentary 2026"],
  "未来科技": ["future technology 2026", "new inventions 2026"],
  "海洋探索": ["ocean documentary 2026", "deep sea documentary 2026"],
  "美食文化": ["food documentary 2026", "street food documentary 2026"],
  "工程奇迹": ["megaprojects 2026", "engineering documentary 2026"],
  "人体健康": ["health documentary 2026", "human body documentary 2026"],
}
```
近期向关键词让搜索本身偏向新内容，但**必须**用 upload_date 事后严格过滤
（`upload_date >= "YYYYMMDD"`；近3个月 = 当天往前推 92 天，如 2026-08-07 → 20260507）。

## 批量补抓 upload_date（核心步骤：增量保存 + 后台 + 断点续跑）
```bash
yt-dlp --proxy $PROXY --js-runtimes node --print "%(id)s|%(upload_date)s" --skip-download URL1 ... URL10
```
- 每批 10 个 URL，批间隔 4s；**每批立即 json.dump(dates.json)**，重启跳过已有 id
- 必须 background=true + notify_on_complete（前台 600s 超时丢内存数据，既有教训）
- 350 个候选 ≈ 8-10 分钟；277+74 两轮补抓共 351 个，近3月筛出 82 个
- **播放量门槛两级放宽**：第一轮 ≥20万（277 候选→近3月 53 个）→ 不足 N 个时降门槛到 ≥10万
  补抓第二批（74 候选→新增 28 个近3月）→ 合并探测后取 Top N

## 近N月噪音剔除清单（比通用调研更严）
- `#live` / `livestream` / 🔴 开头 → 直播录像，剔除
- `aftermovie`（Tomorrowland 等音乐节）→ 非纪录片
- `Hindi Dubbed` / `Movie 2026` / `Full Movie` → AI 假电影/搬运片
- 非英语剧集（如菲律宾语 DrugWarSeries）→ 无法中文解说
- 48 Hours / ABC 20/20 全集搬运（"48 Mystery Full Episodes 2026"）→ **保留**：
  罪案题材、字幕完整（17000+行）、可正常解说

## 题材分布偏差（如实告知用户）
近3月爆款严重偏向罪案类（48 Hours / ABC 20/20 每周发全集且播放量高），
实测 50 个里"黑帮人物12 + 犯罪悬案6 = 18/50"。审核时向用户说明这是真实分布，
或按题材配额重选，不要静默交付失衡清单。

## 输出（用户偏好）
- 审核清单 txt 放桌面：`【序号】中文拟名 | 播放量 | 时长 | 上传日期 | 题材 | 频道` + `链接: https://...` 行
- 聊天给完整表格（50 行）+ 题材分布统计 + 筛选逻辑一句话
- picks JSON 存 `yt-rank/topic_latest/` 备下载（含 id/views/duration/channel/topic）

## 实测数据量级（2026-08-07）
900 原始 → 去重 737 → 合格 277 → 近3月 82 → 字幕完整 72 → Top50。
总时长 61.6 小时、播放量合计 3890万、预计体积 25-40GB。
