---
name: youtube-batch-download
description: "下载唯一伞形技能：YouTube 搜索筛选→批量下载1080P+字幕→中文命名；磁力/BT（aria2+btdig+TPB）；多引擎统一入口 dl.py（B站 yutto、HLS/DASH N_m3u8DL-RE、图集 gallery-dl）。已吸收xz/youtube-downloader/yt-dlp。"
version: 1.2.0
author: Hermes Agent
tags: [youtube, download, batch, subtitles, rate-limit, magnet, bittorrent, aria2, bilibili, hls, gallery]
platforms: [windows, linux, macos]
---

# YouTube Batch Download Skill

## Overview
Download multiple YouTube videos in batch: 1080p video + English subtitles, each in its own subdirectory, filenames renamed to Chinese. Handles YouTube's aggressive rate limiting with serial execution and subtitle-language-code precision.

## When to Use
- User provides a list of YouTube URLs to download with quality/subtitle requirements.
- Video filenames need to be translated to Chinese.
- Batch size > 3 videos (rate-limit awareness matters).
- **Ranking/selection mode**: user asks for a top-N ranked list of YouTube documentaries (search → duration/1080p filter → dedupe against already-downloaded → Chinese-titled doc), no download yet. See "Ranking Mode (搜索筛选出榜单)" below.
- **榜单下载模式**: user edited the ranking doc (deleted entries) and says "开始下载" — see Phase 5. Runner script: `scripts/batch_download.py`; doc parser: `--parse <txt>` in the same script.
- **检查/继续任务**: user says "检查下载进度" / "继续任务" for a batch dir (e.g. E:\油管\新选题2) — see "进度检查与断点续传" below. Usually the batch is STOPPED (process exited), not paused; restart = resume.
- **磁力/BT 下载**: 用户给磁力链/.torrent/info hash，或说"磁力搜""BT 下""种子下载"，或 YouTube 上没有只剩种子的片源 — see "磁力/BT 下载（aria2 + btdig + TPB）" below.
- **多平台链接**: B 站链接/番剧/裸 BV 号、m3u8/mpd 直链、直播源、图集站（Pixiv/X/微博/Reddit…）— 一律先走 `scripts/dl.py`，见 "多引擎下载（dl.py 统一入口）"。

## Prerequisites
- `yt-dlp` and `ffmpeg` in PATH（容错：`probe-subs.py`/`batch_download_robust.py` 在 PATH 无 ffmpeg 时回退剪映自带，`FFMPEG_LOCATION` 可手动指定且优先于 PATH）。
- 代理：统一用 `XZ_PROXY`（`YTDLP_PROXY`/`YT_PROXY` 为兼容别名），不设则读系统代理，兜底 `http://127.0.0.1:15715`。
- Python 3 with stdlib only (subprocess, json, re, os).
- 磁力/BT 通道另需 `aria2c`（`winget install aria2.aria2`；Linux `apt install -y aria2`）。
- B 站需 `yutto`（`uv tool install yutto`）；流媒体直链需 `N_m3u8DL-RE`（`winget install nilaoda.N_m3u8DL-RE`）；图集需 `gallery-dl`（`winget install mikf.gallery-dl`）。

## How to Run

1. **Inspect first** — run `yt-dlp --dump-json --no-download <URL>` for each video to confirm 1080p availability and subtitle languages.
2. **Download sequentially** — never parallel. Use a script that iterates videos with 12–15s sleep between each.
3. **Rename** — use `os.rename()` to Chinese filenames after each download completes.

## Ranking Mode (搜索筛选→榜单文档，不下载)

用户要"前50排名/榜单"时，先出榜单文档（中文标题+简介+播放量+链接），不下载。
全流程脚本参考 `scripts/youtube_rank.py`；排除已下载的对照方法见
`references/dedupe-downloaded.md`。

### Phase 1: 搜索候选（合并去重）

用 8-10 个主题相关查询，每个 `ytsearch30` 合并去重：

```bash
yt-dlp --js-runtimes node --proxy "$PROXY" --flat-playlist --dump-json \
  --no-warnings "ytsearch30:<关键词>"
```

**2026+ 新版 yt-dlp 的 flat-playlist dump-json 直接带 `view_count`、`description`、`duration`**，
无需像旧教程那样再批量补抓播放量。注意 Windows 走代理：`--proxy "http://127.0.0.1:<端口>"`
（端口查注册表 `HKCU\...\Internet Settings\ProxyServer`）。
**实测验证（2026-08-07 全品类调研）**：`--print "%(id)s\t%(view_count)s\t%(duration)s\t%(channel)s\t%(title)s"`
配 `--flat-playlist` 一次拿全 id/播放量/时长/频道/标题，**播放量筛选阶段可整个省掉**
（省几十次提取请求 = bot 检测风险大降）。⚠️ 但 `upload_date` flat-playlist **不返回**（None）——
近一年过滤仍需事后批量补抓 `--print "%(upload_date)s"`。

### Phase 2: 筛时长 ≥30 分钟

`duration >= 1800` 秒。10 组查询通常得到 ~270 个合格候选。

### Phase 3: 实测 1080p 可用性（并行探测）

`flat-playlist` 不报分辨率，需要逐个探测。用 `--print "%(id)s|%(height)s"` 让
yt-dlp 返回实际可选的最高高度，4 线程并行（探测不是下载，并行不触发 429）：

```bash
yt-dlp --js-runtimes node --proxy "$PROXY" --skip-download --no-warnings \
  -f "bv*[height<=1080]+ba/b[height<=1080]" --print "%(id)s|%(height)s" "URL"
# 输出形如 "ID|1080" —— height>=1080 即达标
```

只测播放量前 80 个（留余量），实测结果 1080p 达标率约 85%（69/80）。

### Phase 4: 排除已下载 + 生成中文榜单文档

- 已下载目录（如 `E:\油管`）**没有 info.json，无法按视频ID去重**——优先用全局ID库
  `$HERMES_HOME/downloaded_videos.json`（本机 `C:\Users\xxx13\AppData\Local\hermes\downloaded_videos.json`，
  127+ 条历史ID，用户要求 2026-08：所有下载过的视频默认排除）自动剔除：
  `cands = [c for c in cands if c["id"] not in json.load(open(DB))]`；
  库外老批次仍需人工把英文标题与中文目录名对应（如 `Inside Atlanta's Craziest Jail` =
  深入亚特兰大最疯狂的监狱）。多搜几个关键词合并是唯一的召回手段。
  **下载归档完成后写回清单**：`db[vid] = {"cn": 中文名, "views": 播放量, "added": 日期,
  "source": 批次名}`，`json.dump` 回同一文件。**只写成功项（2026-08-10 监狱3-5 实测铁律）**：
  从下载日志解析 `[NN] DONE` 排名集合再写库，FAIL/360p摘除项绝不入库——监狱3批次曾把全部
  tasks 直接写库、38号 FAIL 后被迫手动删条目。库的首次构建/从历史批次回填方法
  （任务清单+日志模式提取、blocked 按 rank 反查剔除）见 `references/downloaded-db-backfill.md`。
- 排除重复后取前 N 名。每条：中文标题 + 英文原名 + 播放量 + 时长 + 画质 + 中文简介 + 链接。
- 输出为 txt 放桌面：`~/Desktop/<主题>Top<N>榜单.txt`。

### Phase 5: 用户改榜后批量下载（榜单txt是唯一事实来源）

用户会把榜单txt复制到目标目录（如 `E:\油管\新选题2`）并**删掉不要的条目**后说"开始下载"。
此时必须**重新解析用户编辑过的txt**，不要复用之前生成的 tasks.json：

- 解析 `【 N】中文标题` + `链接: https://...` 行 → 生成 tasks.json。
- **编号不连续 = 用户删除了那些条目**（如 range 1-50 缺 11 = 用户删了冲绳战役），只下载
  剩下的。解析脚本打印 `deleted ranks: [11]` 是预期行为，不是 bug。
- 下载脚本参考 `scripts/batch_download.py`（`--parse <txt>` 先解析榜单写 tasks.json，缺省直接读 tasks.json）：串行下载（防429）、跳过已存在视频（断点续跑）、
  下载用 `%(id)s` 临时名→完成后重命名中文、日志追加 `~/yt-rank/download.log`。
- 子目录格式 `NN-中文名/`，与已下载目录风格一致（如 `28-军阀混战：1922-1928中国`）。

## 选题调研模式（用户频道二创选题审核，只搜不下载，2026-08-04 实测）

用户要"最近一年播放量最高的 30 分钟以上长视频，适合频道二创的选题"时：**搜索+筛选+出审核清单，
绝不下载**。产出 = 20 个候选（中文拟名 + 播放量 + 时长 + 上传日期 + 频道 + 链接 + 对口度评级 +
推荐理由），等用户审核勾选后才进入下载流程。完整配方见 `references/topic-research-2026.md`。
**全品类变体（2026-08-07 实测，用户要求"不局限于纪录片"时用）**：10大题材矩阵 + 睡眠/风景启发式
剔除 + 报告六段结构（概览/赛道分析/清单/Top10/版权矩阵/平台策略），完整配方见
`references/topic-research-full-category.md`，搜索脚本 `scripts/topic_search.py`（默认输出 `~/topic_out`）。
**近N个月变体（"最近3个月的爆款"类需求，2026-08-07 实测）**：flat-playlist 无 upload_date，
必须批量补抓日期（dates.json 增量+后台）再严格过滤；15题材30查询 + 两级播放量门槛（20万→10万）+
近N月噪音剔除（live/aftermovie/Hindi Dubbed/非英语剧集）+ 罪案类题材分布偏差说明，
完整配方见 `references/recent-uploads-research.md`。

- **`--dateafter` 对 `ytsearch` 过滤不可靠**（实测传 20250804 仍混入 2024/2023 老片）：
  正确做法是搜索时不过滤，播放量获取阶段 `--print "%(id)s|%(view_count)s|%(duration)s|%(upload_date)s"`
  带出上传日期，**事后按 `upload_date >= "YYYYMMDD"` 严格过滤**
- **280 候选的播放量获取必须增量保存 + 后台跑**：每批 10 个立即写 `views.json`（断点续跑跳过已有 id），
  `background=true + notify_on_complete`；前台 600s 超时 = 内存数据全丢（本会话踩过，25/28 批白跑）
- **剔除噪音**：AI 生成假电影（频道名 "Epic AI Films"/"ZED Drama"/"5 stars Entertainment"，
  标题带明星名+年份如 "Jason Statham × Scott Adkins 2026" = Deepfake 垃圾片）、他国题材混入、
  非纪录片（恐怖游戏实况/短剧）——入清单前剔除
- **审核交付物**：`picks20.json`（含链接）+ 聊天内表格（中文拟名/播放量/时长/频道/对口度★级）；
  标出"优先推荐"（热度+叙事空间+解说可塑性）和"延续现有受众"的衔接选题
- **同时落一份桌面 txt**（2026-08-05 实测）：用户会要\"整合成一份 txt 放桌面\"——
  每条含 中文拟名/原名/播放量/时长/上传日期/频道/链接/推荐理由，外加【强推TOP5】【延续现有受众】
  【已剔除噪音】三节说明；编码 utf-8 直接写 `~/Desktop/<主题>选题清单.txt`
- **下载衔接支持\"排除指定序号\"**（2026-08-05 实测）：用户\"下载除了序列4以外的所有视频\"=
  从 picks 数组按索引排除后生成下载队列（重新按播放量编号 01-N，不是保留原编号留空）；\n  排除项仍是\"该不该下\"的用户决策，无字幕/稀疏字幕的探测排除照常执行（两套排除叠加）
- 下一环节衔接：用户勾选后走正常下载流程，但先按"筛选阶段排除无字幕/稀疏字幕"规则探测（见上文）

### 近3月爆款调研配方（2026-08-07 实测，时效性选题）

用户要"最近 N 个月内的爆款"（如近3月）时，与"最近一年"版的关键差异：

1. **flat-playlist 带 view_count/duration/channel，但 `upload_date` 永远是 None**（2026.07.04 实测）
   ——不能靠 dump-json 拿日期，`--dateafter` 对 ytsearch 也不可靠（见上）。
   **必须分批补抓 upload_date**：`--print "%(id)s|%(upload_date)s" --skip-download`，
   每批 10 个 URL + 间隔 4-5s，**每批立即增量写 dates.json**，后台跑 + notify；
   277 个候选 ≈ 28 批 ≈ 8 分钟，全程无 bot 拦截。
2. **门槛要降**：近3月爆款播放量天然低于老爆款——合格线 `时长≥15min 且 播放量≥10万`；
   只按播放量排 Top100 会漏掉近期中量级爆款，需全量查日期后过滤 `upload_date >= (今天-3个月)`
3. **搜索词带时间信号**：15 题材 × 2 关键词，全部拼 `2026`（如 "true crime documentary 2026"），
   让搜索结果本身偏向近期
4. **噪音剔除新增**：`#live`/`livestream`（直播录像）、`aftermovie`（音乐节宣传片）、
   `Hindi Dubbed`（印地语配音电影）、他国剧集（如菲律宾语 `DrugWarSeries`）——都混在 2026 搜索里
5. **完整流程**：900 条原始 → 去重+排除ID库 → 门槛筛选(277) → 补抓日期(276 成功) → 近3月过滤(82)
   → 字幕探测(77) → 完整 72 → 按播放量取 Top50 审核清单
6. 实测近3月爆款题材分布：黑帮人物/罪案 12+6、AI 7、历史 5、科普 5——48 Hours/ABC 20/20 剧集
   全集近3月持续高产且字幕完整，是时效性素材主力来源

## 分批续下载(用户说"继续下载第N1-N2名")

与"中断后恢复"不同——这是**用户主动要求下一个排名区间**（如先下了1-50名，现在要51-100名）。
**不要重新搜索**，直接复用 `~/yt-rank/candidates.json` 切片，保持与已下载批次同一排名快照口径：

- 状态目录布局与查询集：`references/yt-rank-state.md`
- 切片公式：`candidates.json[n1-1:n2]`（第51-100名 = `candidates[50:100]`，候选池270条按播放量降序）
- 播放量会随日期漂移，但**排名以候选池快照为准**，与上一批口径一致
- 中文命名：批量翻译标题 → 生成 `tasks.json`（rank+中文名+URL）→ 复用 `batch_download.py` 串行下载

**⚠️ 上一批可能不是干净切片——续批前先对账（2026-08-10 监狱3批次实测）**：
用户说"继续21-40"时，上一批（监狱2）实际消费了池排名 1-3、7-17、19-24
（4/5/6/18 因低清/无字幕摘除，用21-24补位）——切片 [20:40] 里有 4 个已被上批下载。
**续批三步对账**：
1. 建 `pool_id_rank = {id: 排名}` 映射，把上一批 tasks.json 的每个 id 反查池位置，
   确认上批实际消费的排名（别默认 [0:20] 干净切片）
2. 新切片 id 过 `downloaded_videos.json` ID库：命中即剔除（监狱3 实下 25-40 共16个）
3. 编号**保留池排名**（25-40），不重排 01-N——空缺排名=已下载，向用户说明；
   与 picks 审核流"排除指定序号→重排01-N"区分：续批对账场景保留原排名
完整案例：`references/prison-batch-continuation-2026-08-10.md`

**续批脚本不要盲复用旧本地副本**：`~/yt-rank/` 里的旧批量脚本可能是修复前版本
（监狱2 的 prison_batch.py 格式串还是 `bv*[height<=1080]`，无 `[height>=720]` 下限
= android 静默降级 360p 根因，probe/download 两处都没有）。续批直接拷仓库
`scripts/batch_download_robust.py`（已内置 height>=720 + find_ffmpeg + timeout 7200），
`re.sub` 改 BASE/TASKS/LOG 三个常量（路径用正斜杠 `"D:/自动剪辑/监狱3"` 防 \1x 转义坑）。

**长批量任务先给规划再执行**（用户偏好，2026-08 确认）：2-4小时、40-80GB 的批次，
用户会要求先看"规划和下载参数"再开工。交付物 = 步骤表（切列表→中文命名→串行下载→
重命名→排名文档→验证）+ 目标列表预览（编号/播放量/时长）+ 核心yt-dlp参数 +
预计耗时与磁盘占用；确认后才启动下载，不要直接开跑。

- 批量翻译 50 个标题：**DeepSeek API**(`api.deepseek.com/chat/completions`, model `deepseek-chat`)
  比 kimi-k3 稳——kimi 批量翻译必 429（DashScope 限流严,退避重试 5 次仍失败）。
  **解析技巧**:让模型"每行只输出中文标题、行数必须与输入一致、保持顺序、不要序号",
  解析时按**行位置 zip 输入序号**——模型会自行重排序号(输出 1..N 而非 51..100),
  正则解析序号必错位,位置对齐 100% 可靠。
- **卡死视频摘除模式**:地区锁/DRM/反复 bot 拦的视频先从 tasks.json 移除(存 taskN.json 待处理),
  先下完其余——别让一个视频阻塞整批(2026-08 实测 60/61 摘除后整批继续,最后单独补)。
- 长批量(50片)中途 **IP 会被限速**:连续下 10+ 个后 20MB/s+ → 24~300KB/s(1GB 要 10 小时),
  探测仍通但下载极慢。处理:冷却 30-60 分钟再续跑,或换代理节点/IP(唯一可靠解);
  单出口代理无备用端口(`netstat -ano | grep LISTENING` 确认)只能等。判断法:
  对目标视频 `timeout 15 yt-dlp ... -o /tmp/speed.%(ext)s` 看速度,<1MB/s 即被限。
- **进度检查/续传时先清孤儿进程**:kill 后台 bash 会留孤儿 yt-dlp 子进程继续写 .part,
  与新版并行抢文件。重启前 `tasklist | grep -i yt-dlp` 确认无残留。

开工前必须确认：① 新输出目录（用户指定，如 `D:\新选题50-100`，可能已建好为空）；
② 磁盘空间（长片1080p约0.8-1.6GB/片，50片约40-80GB，先 `df -h`）；③ 旧批次脚本里的
BASE 路径是否仍存在（历史脚本可能指向旧盘符如 `E:\油管\新选题2`，本机可能只有C/D盘——
不要盲信脚本里的路径，先验证）。

**手动单测时 `-o` 路径陷阱（MSYS/Windows，2026-08 实测）**：bash 里写
`yt-dlp ... -o "/d/新选题50-100/57-test.%(ext)s"` 时，yt-dlp 收到的输出路径可能是
**`\d\新选题50-100\...`（相对路径）**，文件实际落到 `/d/d/新选题50-100/`（路径多加一层）——
日志里写 `\d\新选题50-100\57-test.webm` 就是中了。手动测试/补下单个视频时，先 `cd` 进目标
目录再给**相对路径** `-o "57-test.%(ext)s"`，或用 `-o "D:/新选题50-100/57-test.%(ext)s"`
正斜杠+盘符形式，避免 bash 路径转换。

### bash heredoc 里写 Windows 路径：`\1x` 反斜杠+数字被吞成控制字符（2026-08-09 实测）
**症状**：`python << 'PYEOF'` heredoc 里 `BASE = r"F:\16 监狱2"` 落地后变成
`BASE = r"F:\u000e 监狱2"`（`\16` 被当作八进制转义 → 控制字符 \x0e），yt-dlp 建出乱码目录。
**修复**：Windows 路径写入 Python 字符串一律用**正斜杠** `"F:/16 监狱2"`（yt-dlp 兼容），
或 `F:\\16 监狱2` 双反斜杠。改脚本参数时用 `re.sub(r'BASE = r".*?"', 'BASE = "F:/16 监狱2"', src)`
整行替换，别手写含数字的反斜杠序列。

### bash 重定向到 `/tmp` 落点在 AppData\Local\Temp，原生 Windows Python 读不到（2026-08-09 实测）
**症状**：`yt-dlp ... > /tmp/search.txt` 后，Python（原生 Windows 解释器）读
`/tmp/search.txt` 和 `~/yt-rank/search.txt` 都 FileNotFoundError——MSYS 的 `/tmp` 实际映射到
`C:\Users\<user>\AppData\Local\Temp`，bash 能 `cat` 但 Python 用 MSYS 路径找不到。
**修复**：重定向直接写 `~/yt-rank/xxx.txt`（bash 展开到真实家目录），或
`cygpath -w /tmp` 拿 Windows 路径；已在 bash 侧落盘的先 `cp /tmp/x ~/yt-rank/x` 再给 Python。

### ID库不完整时：session_search 反查历史批次ID（2026-08-09 监狱批次实测）
**症状**：用户说\"排除已下载的10个\"，但 `downloaded_videos.json` 里只有 1 条该主题记录——
历史批次的 ID 没写回库。直接搜候选会混入已下载视频。
**修复（两查）**：
1. **查成片目录**：用户发布的成片目录（如 `F:\@成片`、`F:\@成片\@已发`）里的中文子目录名
   = 已下载证据，数出 N 个（本案例 10 个成片 = 用户说的\"已下载的10个\"）。
2. **查 session 历史**：`session_search` 按主题关键词（如监狱名：达拉斯/圣佩德罗/CECOT/NECC）
   找当年下载会话 → 该会话里 read_file 的榜单txt（`YouTube监狱纪录片Top20.txt`）带完整
   `视频链接: https://www.youtube.com/watch?v=<ID>` → 提取全部 ID 建排除集。
   **注意：历史批次可能比用户记忆的更多**（本案例用户说10个，实际批次下载过20个——
   E:\油管 和 D:\下载 都已不存在，但 ID 全部从会话恢复），**全部排除**避免重复下载，
   并向用户说明实际排除数。
- 排除集 = 历史批次全部ID + `downloaded_videos.json` 全库，候选过滤后再按播放量取 Top N。

**摘除/失败项的子目录清理（用户偏好，2026-08 确认）**：无法下载的视频（region/dead/403/
360p-only）摘除后，**它对应的输出子目录要一并删除**（含 `.tmp` 残留），保持输出目录只含
成功项——用户明确要求\"无法下载的子目录直接删除\"。脚本：遍历输出目录，按目录名前两位数字
匹配 blocked 清单（`blocked_list.json` 的 rank），`shutil.rmtree` 清理。

## 进度检查与断点续传(用户问"检查进度/继续任务")

批处理脚本是前台进程,退出即停止——**没有暂停态、没有守护进程**。"已停止"≠"已完成":
日志最后一条是 `DONE` 但仍有缺视频目录 = 脚本提前退出(终端关闭/Ctrl+C),重启补完即可。

1. **先判死活**: `tasklist | grep -i yt-dlp`;python 进程命令行含 `batch_download.py`
   - 有 yt-dlp.exe → 正在下载,查其 CommandLine 可知当前目标 URL
   - 无 yt-dlp 且无 batch_download.py → 任务已停止,走续传
2. **看日志新鲜度**: `tail ~/yt-rank/download.log` — 最后时间戳 >10 分钟且无进程 = 已死
3. **目录体检**(遍历子目录): 有 `.part` 无视频 = 中断可续传;只有字幕无视频 = 从未下成;
   只有 `.vtt` 无 `.srt` = 429 失败残留(可删)
4. **续传 = 重启脚本**(幂等,已有视频目录自动 SKIP):
   `cd ~/yt-rank && python batch_download.py > batch_run2.log 2>&1`(后台跑,防终端关闭杀掉)
5. **重启前确认单实例**: 曾现 2 个 python + 3 个 bash 包装同时跑同一脚本(重复启动),
   双实例并发互相干扰并触发 429
6. **403/429 首次失败是常态**: 脚本内置 3 次重试(间隔 30s,重试前清 .vtt/.srt/.ytdl、
   保留 .part),retry 第 2 次通常成功——不要人工干预,等日志推进

完整实操记录(2026-08 新选题2 案例): `references/resume-interrupted-batch.md`
51-100 批量实战(2026-08,含 SABR/DRM/地区锁/限速/cookies 坑+DeepSeek 翻译):
`references/rank51-100-batch-case.md`
非洲底层生存题材搜索配方(几内亚童工/乌干达艾滋/坦桑尼亚 9 查询集+选片规律+360p返工):
`references/africa-topics-search.md`
印度平民底层题材批量实战(2026-08-04: 两阶段架构脚本骨架+出口IP媒体封禁全过程+en-ar字幕码+替补探测):
`references/two-phase-and-exit-ip-block.md`
印度街头美食/家庭做饭 20 片追加批次(2026-08-04: 频道归属验证坑+bot墙零请求冷却+字幕429自愈规律+同目录续编12-31):
`references/india-streetfood-batch2.md`
监狱主题20片批次(2026-08-10: ID反查排除法+ffmpeg merge假bot墙判别+android 360p返工+首败即停冷却):
`references/prison-batch-case-2026-08-10.md`
监狱3续批案例(2026-08-10: 上批非干净切片对账+ID库剔除+保留池排名编号+旧脚本格式串版本检查):
`references/prison-batch-continuation-2026-08-10.md`

## Quick Reference

```bash
# Single video: 1080p + English subs (en + en-orig, 防翻译变体429)
yt-dlp --js-runtimes node -f "bv*[height<=1080]+ba/b[height<=1080]" \
  --write-subs --write-auto-subs --sub-langs "en(-orig)?" \
  --convert-subs srt --embed-metadata -o "DIR/%(id)s.%(ext)s" "URL"
```

## Pitfalls

### 批量下载失败 → 同命令原地重试（勿用两步法）
一图流命令（视频+字幕一起）失败后，**直接原命令重试 2-3 次**，每次间隔 20-30s，不要拆成
"先下视频再下字幕"两步——第二步的 `--skip-download` 也会耗 API 预算，且字幕单独请求更容易 429。
重试前清理字幕/临时残留（`.vtt`/`.srt`/`.ytdl`），**保留 `.part`** 让 yt-dlp 断点续传视频流：
```python
for f in os.listdir(d):
    if f.lower().endswith((".vtt", ".srt", ".ytdl")):
        os.remove(os.path.join(d, f))
```
实测：429 是瞬时的，等 20-30s 重试大多能过；403 Forbidden（视频数据）也常是瞬时错误，同样重试可过。

**批量持久429 → 两阶段架构（2026-08-04 印度批次实测，批量默认推荐）**：当字幕 429 反复出现
（同一视频连败 6+ 次、单命令模式拖死整批）时，"原地重试"不够用——改两阶段：
Phase A 只下视频+音频（不带 `--write-subs`），落地后 Phase B 单独
`--skip-download --write-subs --write-auto-subs --sub-langs "en(-orig)?"` 拉字幕，
429 时 sleep 60 重试最多 6 轮。完成判断用「文件存在且 >50MB」而非 yt-dlp 退出码；
字幕失败不阻塞视频，视频失败不浪费字幕请求。实测：单命令模式 y7xTSy4P9QI 字幕连败 6 次
（60s 冷却也过不去），切两阶段后视频+字幕一次全成。脚本骨架见
`references/two-phase-and-exit-ip-block.md`。

### NEVER use `--sub-langs 'en.*'` — regex is greedy
`en.*` matches ALL auto-translated subtitle variants (`en-ar`, `en-bg`, `en-zh`, `en-it`, `en-ja`, `en-ko`, etc.). yt-dlp treats each as a separate timedtext API call — YouTube 429s after ~3-4 hits, **inside a single command**, before the video even downloads. 实测批量下载 6/49 视频因此失败。

**首选修复（2026-08 实测最稳）：`--sub-langs "en(-orig)?"`**（`scripts/download.sh` 与 `scripts/batch-download.sh` 默认已用）
这个正则同时匹配手动 `en` 和原始自动字幕 `en-orig`，排除一切翻译变体。比精确代码列表
`"en,en-US,en-GB"` 更好——很多视频**只有** `en-orig`（自动生成原轨），精确列表会漏掉它导致无字幕。
```bash
yt-dlp --js-runtimes node -f "bv*[height<=1080]+ba/b[height<=1080]" \
  --write-subs --write-auto-subs --sub-langs "en(-orig)?" \
  --convert-subs srt --embed-metadata -o "DIR/%(id)s.%(ext)s" "URL"
```
副作用：可能下载出多个文件（`en.srt`/`en-en.srt`/`en-orig.srt`/`en-pl.srt`），重命名时
`sorted()` 只保留第一个（手动 en 最标准），其余删除——见下方"同一语言多个字幕变体"。

### Parallel downloads = guaranteed 429
Running 2+ yt-dlp processes simultaneously against YouTube triggers IP-level rate limiting. For N videos, serialize with `time.sleep(12)` between each. Sleep is not needed after the last video.

### 429 retry: two-step (video first, subs second)
When a one-shot fails with 429, the video data was wasted. Retry in two steps:

```bash
# Step 1: Download video only
yt-dlp -f "bv*[height=1080]+ba/b[height=1080]" --merge-output-format mp4 \
  -o "DIR/%(title)s.%(ext)s" "URL"

# Step 2: Download subtitles separately with exact codes
yt-dlp --skip-download --write-subs --write-auto-subs \
  --sub-langs "en,en-US,en-GB" --convert-subs srt \
  -o "DIR/%(title)s.%(ext)s" "URL"
```

If step 2 fails again (YouTube sign-in wall), check if a `.vtt` file already exists on disk from the original failed run — convert it: replace `WEBVTT` header + change timestamp dots to commas (.→,).

### Empty subtitle files
Small-duration subtitle files (~0.0MB) can result from `en-en` or `en-en-US` auto-generated variant tracks that have no content. These are harmless but can be deleted.

### 合成字幕语言码（en-ar）匹配不到
某些视频只有自动翻译轨：`--list-subs` 显示 "en-ar English from Arabic" 这类 `X-ar` 码，
`--sub-langs "en(-orig)?"` 匹配不到 → 报 "no subtitles for the requested languages"。
先 `--list-subs` 看实际语言码再精确指定（如 `--sub-langs "en-ar"`）。注意与 `en.*` 贪婪正则 429
坑的区别：`en.*` 禁用于批量，但精确复合码（`en-ar`）是安全的。
自动翻译字幕可能**本来就稀疏**：4K 漫步视频 39 分钟只有 10 条 cue（1KB）是真实内容
（2026-08-04 实测 ZY5JdCitzoQ），先看内容再判断是否下载失败，别当损坏重下。

### 筛选阶段就把"无字幕/字幕稀疏"的片源排除掉（用户明确要求，2026-08-04）
教训：高播放量诱惑下放进来的无字幕片（原片连自动字幕都没有）进不了 douyin-doc-script
口播流程 = 废片。**播放量再高，无字幕=无法转文案**。筛选规则：
1. 探测格式时**顺带 `--list-subs`**，无任何字幕轨道（含自动字幕）的直接排除
2. **稀疏判定**：30+ 分钟视频字幕 <100KB 或 cue 数 <100 条 = 稀疏（ASMR/4K漫步/无人声解说类），慎选；
   优先选 3000+ 行（约 40KB+）的完整字幕
3. `en-ar` 等翻译轨道可接受，但先看行数再入队
4. 播放量 vs 字幕冲突时**字幕优先**，除非用户明确说可以无字幕
5. 探测脚本输出加两列：`字幕语言` + `字幕行数`，一眼可筛
6. 已下载才发现无字幕的处理顺序：**换替补片源 > 保留但标记 > 人工转录**（成本高不推荐）

### ⚠️ ffmpeg 不在 PATH → 字幕转换静默失败 + 音视频分离成两个文件（2026-08-07 实测）
**症状一（探测假阴性）**：`--convert-subs srt` 在无 ffmpeg 时**静默失败**（只打 WARNING），
字幕实际以 `.vtt` 落地——探测脚本只数 `.srt` 会把全部视频误报"0字幕"（本会话 15/15 全误报，
实际都有完整字幕，en-orig.vtt 有 1.9MB）。**统计必须同时覆盖 .srt 和 .vtt。**
**症状二（下载产物分裂）**：不带 `--ffmpeg-location` 时 yt-dlp 无法 merge，每部视频产出
`<id>.f399.mp4`（视频流）+ `<id>.f251.webm`（音频流）两个文件；脚本的"已存在即跳过"检查
还会把分离的视频流误判为完成（>50MB 即通过），后续全部依赖这个不存在的"完整文件"。
**修复**：探测/下载命令都加 `--ffmpeg-location` 指到本机可用 ffmpeg——PATH 里的 WinGet
ffmpeg 目录可能是残留引用（目录已不存在），本机实际只有剪映自带
`%LOCALAPPDATA%\JianyingPro\Apps\<ver>\ffmpeg.exe`（`probe-subs.py` 已内置自动查找）。
已误下的分离文件手动合并（-c copy 不重编码，秒级）：
```bash
ffmpeg -i v.f399.mp4 -i v.f251.webm -c copy v.mkv
```
SKIP 判定只认合并单文件（`<id>.mp4/.mkv/.webm`，文件名不含 `.fNNN` 段）；`.part` 保留可续传。
字幕轨道还有空壳占位：`--sub-langs "en.*"` 会拉到多个轨道，160B 的 `<id>.en.vtt` 是空壳，
真正内容在 `<id>.en-orig.vtt`（原始自动字幕，带说话人标记）——统计时跳过 <500B 的文件。

**症状三（批量脚本缺 --ffmpeg-location → 15轮全空转伪装成 bot 墙，2026-08-09 监狱批次实测）**：
`scripts/batch_download_robust.py` 的 download_one() 不带 `--ffmpeg-location` 时，视频流+音频流
实际下载成功落盘（.tmp 里有 `f399.mp4`+`f251.webm`），但 merge 静默失败 → yt-dlp 返回非0 →
脚本把该 client 拉黑 → probe 换下一个 client 同样 merge 失败 → 15轮全烧。**日志只显示
"下载失败(已拉黑)"/"全部client被拦"，极易误判成 bot 验证墙而去冷却/换节点——白等。**
判别铁律：看 .tmp 目录——**分离流文件都在但没有合并后的单文件** = merge 失败（ffmpeg 缺失），
不是 bot 墙；真 bot 墙 .tmp 是空的或只有 .part。修复：`--ffmpeg-location` 指到剪映自带
（2026-08-09 已在 batch_download_robust.py 内置 find_ffmpeg() 自动查找），并同步把
download_one 的 timeout 从 3600 提到 7200（慢速长片防杀）。

### 中间态 .part 格式组合名不是低清信号（2026-08-07 40片批次实测）
下载中看到 `vid.f251-18.webm.part` 这类"音频+渐进式"组合名，或怀疑格式 fallback 到 360p 时，
**先别慌**——yt-dlp 的 `.part` 中间命名不代表最终产物（合并前/断点续传时命名很怪）。
等下载完成合并后，用 ffmpeg 实测最终文件（不信 .part 名、不信下载日志）：
```bash
ffmpeg -hide_banner -i "文件.webm" 2>&1 | grep -E "Duration|Video:"
```
本会话实测：71min 视频中间态 `f251-18.webm.part` 看着像 360p，最终合并产物实测
**1920x1080 AV1 完整**。判断低清唯一标准 = 最终文件容器实测；`.part` 大小波动/stat 失败
（文件正在合并改名）也常是虚惊，等合并完再判。与"下载慢"判定（采样 .part 增速）不冲突：
看速度采样要连续两次 stat 同一路径，文件被改名时 stat 失败是完成信号不是故障。

### 同一语言多个字幕变体 → 中文重命名互相覆盖
`--sub-langs "en.*"`（或宽松代码）会下载同一语言的多个变体：实测一个视频出了
`en`、`en-en`、`en-orig`、`en-pl` 四个 `.srt`。若重命名时全写成 `<中文名>.srt`，
后面的覆盖前面的，只剩最后一个文件（内容可能是最不标准的 en-pl）。
**修复：重命名前只保留 1 个字幕（用户偏好 2026-08：优先 `.en.srt` 手动轨，其次
`.en-orig.srt` 原始自动轨），其余 `os.remove()` 删除。⚠️ 不要用 `sorted()` 取第一个——
ASCII 比较 `-`(0x2D) < `.`(0x2E)，`en-orig` 会排在 `en` 前面，sorted 第一个实际是
en-orig；用显式优先级判断。**

### 间歇性 bot 验证（"Sign in to confirm you're not a bot"）
同一 client 探测时成功、60 秒后下载就被拦——YouTube 对代理 IP 的 bot 检测是**概率性**的，
不是固定封锁。curl 抓页面 200 正常 = IP 没被封，只是 yt-dlp 请求特征被识别。
- **探测必须带格式验证**（2026-08 实战教训）:只 `--print "%(title)s"` 会**假成功**——
  SABR/DRM/地区锁下 title 拿得到但格式下不了,下载时才炸。探测用
  `-f "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]" --skip-download --print "%(format_id)s"`,
  命中以下特征串即换 client:`Sign in to confirm` / `Requested format is not available` /
  `drm protected` / `not made this video available` / `has been skipped as they are missing a URL`
  **⚠️ 探测格式串必须带高度下限**（见下方"android 静默降级360p"坑）——只写
  `bv*[height<=1080]` 时 android 会返回 360p 的 format_id 导致探测"成功"但下成低清；
  带 `height>=720` 后只有低清源的视频会直接报 "Requested format is not available" 从而正确跳过
- **client 顺序: `default` 放最前**(2026-08 批量后期实测 android/tv 被拦时 default 仍通),
  并**缓存最近成功的 client 优先试它**。完整顺序:
  `default android web_embedded tv mweb web_safari ios android_vr`
- **失败 client 拉黑（批量脚本增强，2026-08 实测）**:下载失败的 client 加入临时黑名单
  `_banned_clients`，probe 时跳过（否则 default 对某个视频 403 时会反复烧轮次）；
  某个 client 下载成功后**清空黑名单**并缓存该 client 为 `_last_ok_client` 优先试。
  实测效果：88 号 default 失败 → android 成功；批量后期 89/91/95-99 全走 android 秒下。
- **SABR 实验**(yt-dlp issue #12482):android client 的 https 1080p 格式被跳过(missing a URL)
  → 换 `web_embedded`/`default`
- **DRM 实验**(issue #12563):tv client 全部格式 DRM 保护 → 换 client
- **"Playback on other websites has been disabled by the video owner"**(2026-08-07 实测):
  web_embedded 报 Video unavailable = 视频主禁外站播放，**换 default/android/ios 常直接成功**
- **单视频全 client 被拦 ≠ IP 封禁**(2026-08-07 40片批次实测):某视频 5 个 client 全拦 3 轮，
  紧邻的下一个视频立刻探测OK秒下——概率性检测单点命中。处理:记 failed.txt 继续跑整批，
  **批结束后单独重试该视频**(实测 default client 一次成功)
- **地区锁**:报 "not made this video available in your country" 的视频仅限特定国家;
  即使代理是美国 IP,android/ios/mweb 仍可能被拒,`web_embedded`/`default` 常可绕过;
  实在不行接受低清或跳过(摘除模式见上)
- **cookies 修复（同出口前提,但浏览器运行中会失败）**:浏览器走**同一系统代理**时
  （本机 Chrome + 系统代理 127.0.0.1:XXXXX）,`--cookies-from-browser chrome` 可解 bot 墙。
  **⚠️ 浏览器运行中此路不通**:Chrome 开着 → `Could not copy Chrome cookie database`
  (DB 锁,issue #7271);Edge 开着 → `Failed to decrypt with DPAPI`(issue #10927)。
  批量中途被拦时别依赖 cookies,用多 client 轮询+等待重试;要真用 cookies 需先关浏览器,
  或用 Cookie-Editor 导出 Netscape 格式走 `--cookies file.txt`。
- 下载命令加 `--no-overwrites`，重试幂等（已下完的视频/字幕不会重下）
- web_embedded 等 client 会触发 JS challenge，靠 `--js-runtimes node` 解决（deno 也可）
- 成品脚本：`scripts/robust_dl.sh`（探测→下载→被拦等待重试，最多15轮），
  用法 `bash robust_dl.sh "URL" "输出目录" [代理]`（代理优先级：第3参数 → XZ_PROXY → YTDLP_PROXY/YT_PROXY → 本地默认）
- **增强版批量脚本**：`scripts/batch_download_robust.py`（client轮询+失败拉黑+成功缓存+
  断点续传+15轮抗bot，2026-08 新选题50-100 实战32片全成）——新批次直接用这个，基础版
  `scripts/batch_download.py` 适合简单场景
- **高清强制重下脚本**：`scripts/batch_hd_redownload.py`（default client + 高度下限格式串
  `bv*[height>=720][height<=1080]`，拒绝360p假成功；已确认低清的批次整批重下时用这个，
  2026-08 非洲批次11片返工即此模式）
- **长批量预检脚本**：`scripts/precheck_downloads.py`（12秒真实下载分类 ok/region/dead/403，
  超时=OK是铁律，详见下方"长批量开工前：真实下载预检"）
- 找系列其他集（"下载 Part 2/其余部分"场景）：yt-dlp 被拦时用 curl 抓页面解析
  `ytInitialData` 拿相关视频/频道搜索，见 `references/youtube-page-parsing.md`

### 批量脚本的下载超时上限要足够大（2026-08 实测崩溃）
`subprocess.run(cmd, timeout=3600)` 在慢速出口（~150KB/s，被限速时）下 1080p 长片会
**1小时超时被杀**，`TimeoutExpired` 直接崩溃整个批处理脚本（python traceback 退出，
不是优雅的"跳过该视频"）——已下到 87% 的 .part 白费，重启后靠 `--no-overwrites` +
.part 续传但白白浪费一整轮。修复：`timeout` 提到 **7200** 或干脆不设（`timeout=None`），
慢速下长片 40-60 分钟是常态。判断"下载是否卡死"看 `.part` 的 mtime 是否仍在增长，
不要靠脚本日志长时间没更新就判死。

### 探测通过但下载 403（CDN 级限制，不是 bot 拦截）
`--skip-download --print format_id` 探测通过（元数据可达），但真正下载时
`ERROR: unable to download video data: HTTP Error 403: Forbidden`（googlevideo CDN 拒绝）。
**client 轮询无效**——default/android/web_embedded 全试过一样 403；等冷却也常无效。
这是**特定 IP/国家出口对该视频 CDN 节点的硬限制**，与 bot 拦截（Sign in to confirm）是两回事。
- 判定：探测成功 + 下载 403 = 该视频对该出口不可用，直接摘除（存 blocked_list 待换 IP 补），
  别让脚本烧 15 轮 ×90s 重试
- 换国家 IP 可解一部分（见下"多国家 IP 权衡"），但**换 IP 会引入新的地区锁**——没有万能出口
- 同一视频在 A 出口 403、换 B 出口后可能满速，重试逻辑必须"探测→立即下载"紧凑衔接
- **全部视频 403（媒体403全家桶）= 出口IP整体封禁**（2026-08-04 印度批次实测）：
  症状 = player API 正常（能列格式/能下字幕/网页 curl 200），但**所有**视频的媒体数据一律
  `unable to download video data: HTTP Error 403`，换 client（web_embedded/tv/ios/android_vr）、
  格式串（h264/渐进式18号/720p）全无效。触发 = 1小时内 80+ 请求（搜索+播放量+探测+下载）后概率出现。
  **修复：立即停止一切重试**（继续打保持封锁新鲜；冷却 15-20 分钟不自动恢复）→ 换代理出口国/节点
  （本机 Palantir GUI，US→UK 实测立刻恢复）→ 换完单次干净重试即成功，之前被卡的视频一并解封。
  **判别铁律：字幕能下 ≠ IP没封**——封的是 googlevideo 媒体域，youtube.com API 域（网页/player/timedtext）不受影响。

### bot 验证墙升级：持续探测会重置封禁计时 → 零请求冷却（2026-08-04 第二批 20 片实测）
连番下载 12 片后（字幕 429 重试过猛是诱因），UK 出口出现**全 client 一致的 "Sign in to confirm" 墙**，
60 秒间隔轮询打了 25 分钟（3 轮 × 7 client）纹丝不动——持续探测可能不断重置封禁计时，等不来解封。
- **铁律：全 client 持续被拦 20+ 分钟 → kill 批次、确认无孤儿 yt-dlp、零请求静默 25 分钟**，
  再重启（已完成视频靠 SKIP 秒过、.part 断点续传）。实测重启后剩余视频全速下完。
- **首败即停（2026-08-09 监狱2批次实测）**：一个视频 FAIL（15轮烧完）后，**下一个视频
  round1/round2 仍全被拦 = 墙，立即 kill 批次**，别让脚本把剩余列表每片再烧 24 分钟
  （05-20 共16片 × 24min = 6.5 小时白耗）。判据：看下个视频前 2 轮的日志即可，不用等 15 轮。
  kill 后零请求冷却（批次退出本身就是冷却）→ 重启，剩余片实测全在 round1 通过。
  与"单视频全client被拦≠IP封禁"区分：**连续多个不同视频**都被拦才是墙，单点命中继续跑。
- 与 403 媒体封禁区分：bot 墙报 "Sign in to confirm you're not a bot"（player 阶段，冷启动能自愈），
  403 墙报 "unable to download video data"（媒体阶段，必须换出口节点）。
- **字幕 429 在两阶段架构下约 5 分钟自愈**：第一部字幕连败 6 轮（60s 间隔）后，后续视频字幕全部瞬时成功——
  保持 60s 间隔重试即可，别加大请求频率。
- **单视频单次 403 ≠ 封禁**：轮询内换下一个 client 常立即成功（实测 default 403 → web_embedded 成功，
  该视频及后续全正常）。只有**连续多个不同视频**都 403/被拦才升级为 IP 级处理。

### 长批量开工前：真实下载预检（不是格式探测）
40+ 视频的长批次，先对剩余视频做**短时真实下载测试**（`timeout 12-15s` 下载 720p），
按结果分类 ok/region/dead/403/360p-only，摘除不可用项后再启动正式批量——省掉大量
"15 轮重试一个死视频"的时间。脚本参考 `~/yt-rank/precheck2.py` 模式：
```python
try:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
except subprocess.TimeoutExpired:
    return "ok"   # 12秒还在下载 = 真能取流（关键！超时≠失败）
# returncode==0 → ok; "403" → 403; "not made this video available" → region;
# "Video unavailable" → dead
```
**⚠️ 预检分类陷阱**：超时（仍在下载）必须判 OK，不是 err——实测 95-99 曾被误判 err，
实际全都能下（只是慢）。只有**提前退出且带 403**才是真失败。预检也会漏报：某个视频
预检 ok 但正式下仍 403（CDN 波动），保留脚本重试兜底。

### 年龄限制视频（"Sign in to confirm your age"，2026-08-10 监狱4批次实测）
**症状**：probe 全 client 报 `Sign in to confirm your age`，15轮×90s全烧（47号
"Overcrowded and Violent Prison" 74万播放因此白耗27分钟）。年龄限制 ≠ bot墙，
所有 client 无 cookies 必拦。
**修复**：`--cookies-from-browser chrome` 直接绕过（实测 default client + chrome
cookies 一次成功）。⚠️ Edge 报 `Failed to decrypt with DPAPI`（issue #10927）——
用 Chrome；浏览器本体运行中会锁库（`Could not copy Chrome cookie database`），
需先关浏览器。判别铁律：报 "confirm your age" = 年龄限制走 cookies；报
"confirm you're not a bot" = bot墙走冷却。批量探测把两者都当"被拦"，事后
`--list-formats` 看报错文本区分。

### 仅 360p 的视频（所有 client 无 720p/1080p）
`--list-formats` 输出最高只有 360p（134/243/18）时，所有 client 都拿不到高清——
不是探测问题，是上传者/YouTube 对该视频的清晰度限制。剪辑素材不够用 → 摘除，
别在格式选择上浪费时间。
**已内置快速摘除（2026-08-10 监狱3批次实测）**：`batch_download_robust.py` 新增
`max_height()`——每视频开工前先 `--list-formats` 一次拿最高分辨率，<720 直接摘除，
**不再烧 15轮×90s=24分钟**。背景：probe 对 360p-only 视频全 client 报
"Requested format is not available"，脚本会误判成 bot 墙空转（本批次 38 号
"Breakout - John W. Parsons" 源只有 624x352 即此坑，批后手动 --list-formats 才确诊）。
判别铁律：probe 全 client 报 format not available ≠ 被拦，先 --list-formats 看源。
**先预检再入队（2026-08 实测）**：批量开工前用 `--list-formats`（default client）
一次性拿每个视频的最高分辨率，把 360p/240p-only 的项在**入队前**就摘除并记入
blocked_list——不要等下载脚本对它们跑"无720p格式→等60s"的 13 轮空转循环
（每轮60s+探测，一个低清视频能白耗 13 分钟）。老纪录片源本身可能仅 240p
（如 87min 的 Born in Africa），如实告知"源本身低清"，不要静默交付。

### ⚠️ android client 静默降级 360p（2026-08 用户投诉"你下载的都是360p以下的"）
**症状**：批量下载全部完成后 ffprobe 一查，整批是 640x360 甚至 320x240，但
`--list-formats` 明明显示该视频有 1080p/2160p。用户直接投诉画质。
**根因**：`player_client=android`（及部分组合）对很多视频**只返回低清格式**，
而 `default`/`web_embedded` 同一视频能看到 1080p（format 137/248/399）。若探测逻辑
`-f "bv*[height<=1080]" --print "%(format_id)s"` 拿到的是 360p 的 format_id（如 18/134/243），
会误判"探测成功"，脚本就固定用 android 下完整批 → 全低清。黑名单机制反而固化问题：
android 每次"成功"，default 永远轮不到。
**修复（三条铁律）**：
1. **探测与下载的格式串都必须带高度下限**：
   `-f "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]"`
   —— 源只有低清时该串直接报 "Requested format is not available"，client 被正确跳过，
   而不是拿到 360p format_id 假成功。批处理脚本参考 `scripts/batch_download_robust.py`。
2. **client 顺序 default 优先**（android 放后面，见上节顺序）。
3. **下载后必须 ffprobe 验分辨率**，不只是验时长/文件数：
   `ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 file`
   （2026-08 非洲批次 13 片中 11 片因此返工重下 1080p，每次 40-60 分钟，代价极大）
老纪录片源本身可能仅 240p（如 87min 的 Born in Africa 只有 240p），
如实告知"源本身低清"，不要静默交付。
**中途换替补也先探测（2026-08-04 实测）**：列表里某视频下不了要换替补时，新候选必须先
`-f "bv*[height>=720]" --print "%(height)s"` 验证 ≥720p + `--list-subs` 验证有 en 再 commit——
老片（2010年）可能最高只有 360p，标题写"HD 720p"也白搭（Kevin McCloud: Slumming It 实测
360p 弃用换 DW 纪录片，50万播放 1080p 全量字幕）。

### 多国家 IP 权衡（换 IP ≠ 全解）
单出口 IP 连续下 10+ 个后必被限速/拦截。换国家 IP 能立刻恢复满速（实测 24KB/s → 33MB/s），
**但每个国家出口都有各自的视频覆盖盲区**：
- 地区锁视频只认特定国家：US/UK/CA-only 的视频在 JP 出口必 403/region，反之亦然
- 摘除项要记 `blocked_list.json`（rank + status + cn），标注哪个国家出口可补，
  换对应国家 IP 时按清单补下（如 62/64/75/77/80/92/100 需美国/北美出口）
- 验证出口：`curl -s -x http://127.0.0.1:PORT https://ipinfo.io/json` 看 country
- 判断限速：`timeout 15 yt-dlp ... -o /tmp/speed.%(ext)s` 看速度，<1MB/s 即被限

### ⚠️ googlevideo 按 client 分配 CDN 节点：部分节点被限速（2026-08-05 新 wifi 测速实测）
**症状**：换代理出口国后，Python 单连接测 googlevideo 直链只有 1 Mbps，但 yt-dlp 实际下载
满速（16-19 MB/s ≈ 160 Mbps）。根因：**googlevideo 按 player client 分配不同 CDN 节点**，
部分节点对数据中心 IP 限速（`sn-oguelnsr` 稳定 1 Mbps，`sn-npoe7nsr` 104-116 Mbps）。
**诊断**：`yt-dlp -g -f "bv*[height<=1080]" <URL>` 拿直链，看 host 的 `sn-XXXX` 节点段；
换 `--extractor-args "youtube:player_client=android"`（或 `web`）重新 `-g` 对比节点。
**修复**：下载慢时加 `--extractor-args "youtube:player_client=android"` 强制走快节点；
被 SABR 降级（android 无 https 高清 URL）就换 `web`。
**代理出口快速测速流程**（换节点后 30 秒验证，比直接开下整批试错快）：
1. 验证出口真切了：`ipinfo.io/json` 走代理查 country/city/ISP（本机 `--proxy 127.0.0.1:15715`）
2. 测 Google 带宽：Python urllib 下载 `https://dl.google.com/chrome/install/standalonesetup64.exe`
   15 秒。**⚠️ 用 Python urllib 不用 curl**：本机 curl 大文件测速异常（返回 0 B/s / exit 23，
   schannel 问题），Python 实测正常
3. 测真实 YT 场景：`yt-dlp -g` 拿 googlevideo 直链后分段下载 10 秒，对比默认 vs android client
4. 出口节点实测参考（2026-08-05 同批 7 节点实测，Akile/Akari 机场 + Palantir GUI 切换）：
   排名 **SG ≈ HK > UK ≈ TR ≈ DE >> US > JP**——
   - 🇸🇬 SG 新加坡：dl.google 245 Mbps + googlevideo 快节点 104-116 Mbps，84 分钟 1080P 全片 27 秒下完（~160 Mbps）
   - 🇭🇰 HK 香港：dl.google 238 Mbps + googlevideo android 直链 187 Mbps，实测下载 ~97 Mbps（42 秒）
   - 🇬🇧 UK 英国：dl.google 99 Mbps，实测下载 ~73 Mbps（59 秒）；🇹🇷 TR 土耳其：dl.google 83 Mbps，实测 ~70 Mbps（50 秒）；🇩🇪 DE 法兰克福：dl.google 44 Mbps + googlevideo 34 Mbps，实测 ~65 Mbps（62 秒）——三者为良好可用档
   - 🇺🇸 US 1-5 Mbps；🇯🇵 JP 东京(Akari) 0-1 Mbps 均不佳（且 US 出口 IP 185.220.238.4 实际标注 JP，出口地理错位）
   **换节点优先试 SG/HK**。注意出口速度会随时间/线路漂移，每次换节点后重新测；
   ipinfo.io 会 503（换 `api.ip.sb/geoip` 验出口），出口验证服务偶尔全挂就靠
   `yt-dlp -g` 直链能拿 + dl.google 能下判断节点存活

### 选题相关性：标题关键词不够，必须验频道归属（2026-08-04 实测）
乡村做饭/街头美食类频道**跨国混站严重**：印度/尼泊尔/孟加拉/巴基斯坦频道都做 "village recipe"，
标题常带 "India" 字样但实际在他国（实测 "Food BD" = 孟加拉国，BD 后缀即 Bangladesh）。
选题筛选（尤其"XX国底层生活"类题材）时，探测阶段顺带 `--print "%(channel)s"` 验频道归属，
把非目标国家/主题的混入项（恐怖游戏实况、他国纪录片混进搜索结果）在入队前剔除换替补，
别等下载完才发现。频道名带 BD/PK/NP/PH 后缀（孟加拉/巴基斯坦/尼泊尔/菲律宾）是高风险信号。

### yt-dlp 二进制被 Windows 应用程序控制策略拦截 → `python -m yt_dlp`（2026-08-04 实测）
**症状**：整批 `subprocess.run` 报 `WinError 4551 应用程序控制策略已阻止此文件`（或 bash 里
`yt-dlp: Permission denied`），但几小时前还能跑——Windows Smart App Control/WDAC 对
Scripts 目录的 yt-dlp.exe 临时起效。
**修复（FIX，不是"工具坏了"）**：直接用 Python 模块调用，功能完全一致：
```python
# 脚本里
cmd = [sys.executable, "-m", "yt_dlp", "--js-runtimes", "node", ...]
# bash 里
python -m yt_dlp --version
```
⚠️ 替换时别把列表字面量改成嵌套列表（`[sys.executable,"-m","yt_dlp"]` 直接塞进 cmd 数组 =
subprocess 收到 list 元素 → `expected str, not list`）。正确写法是**展开**：
`cmd = [sys.executable, "-m", "yt_dlp", "--js-runtimes", ...]`。`python -m yt_dlp --version`
确认模块可用后再整批替换。另注意 `--dateafter` 参数对 `ytsearch` 并不可靠（见选题调研模式）。

### 搜索结果ID可能是截断ID
错误 `[youtube:truncated_id] ...: Incomplete YouTube ID ... looks truncated`：
搜索返回的 ID 偶尔不足 11 位（如 10 位），查播放量阶段能过（返回了数据）但下载必挂。
修复：直接从候补列表换下一个视频，不要为坏 ID 浪费时间。

### 素材库下载的命名规范（用户偏好）
用户做竞品调研/素材库批量下载时，明确偏好**平铺文件 + 播放量进文件名**（2026-08 实测确认）：
- 文件名 = `NN-中文标题-XX万播放.ext`：`NN` 按播放量降序两位编号（01=最高），
  中文标题（品牌/型号名如 Jazzy Carbon 保留英文），**播放量放文件名末尾**，
  一位小数万数（`181.9万`、`84.1万`、`6.1万`）
- 与纪录片榜单模式（子目录 `NN-中文名/`）不同——素材库场景**不做子目录**，平铺即可
- 重命名脚本模板：`templates/rename-by-views.py`（含万数格式化 + 清单.txt 生成）
- 用户改口示例：先要"按播放量排序"→"名字改中文"→"播放量放最后面"，一次做对可免两轮返工
- **重排列表后重命名必须从文件名反推映射**：把问题视频移到列表尾部重跑时，重命名脚本从
  「已存在的视频文件名」解析 `NN-` 前缀反推 id→新名映射，不要用独立排序——两套排序会编号
  错位（本会话踩过：字幕脚本按播放量排、视频按列表序排，04/07/08/09/10 全错一格，二次修正才对齐）
- **同目录追加第二批（2026-08-04 实测）**：第一批 01-11 已在目录时，第二批从 12 续编
  （12-31，仍按播放量降序），**不动已有文件**；排名文档按批次分组列出。补片/换片导致编号
  错位时用"临时前缀两阶段重命名"（全部转 TMP~ 再转目标）防碰撞；重命名脚本 bug 会把
  `-XX万播放` 后缀拼成双份（`-285.2万播放-285.2万播放`），用正则
  `^(\d{2})-(.+?)-(\d+(?:\.\d+)?万播放)(?:-\d+(?:\.\d+)?万播放)?(\.[\w.-]+)$` 一次规范化。
- **素材库目录归组（用户要求"每部一个中文子目录"，2026-08-04 实测）**：31 部整理成
  `NN-中文标题-XX万播放/` 每部一目录（视频+字幕全移入），编号 = **全库播放量全局降序重排**
  （跨批次统一排序，不是各批内部序号）。执行要点：
  - 解析文件基础名必须用 `f.rsplit(".",1)[0]`（完整基础名，含 `-XX万播放` 后缀）；
    用正则只抓标题部分会漏掉后缀 → `startswith` 匹配不上 → **移动 0 文件**（本会话踩过）
  - 新旧编号并存时：先建新目录再移入（目录名与旧文件名不冲突），无需 TMP 两阶段
  - 移动前先清掉上次 bug 留下的空目录（`os.path.isdir and not os.listdir` → rmdir）
  - 全局排序映射：文件标题 → id → 精确播放量（`wan()` 格式化），从已保存的 topN.json 反查
  - 归组后排名文档按全局序重写，含目录名 + 链接 + 时长
- **⚠️ 归组脚本重跑必须幂等且按 id 判断（2026-08-07 50部批次踩坑）**：归档中断后重跑，
  判断"已归档"不能用 `startswith(cn)`（子目录内文件名带 `NN-` 前缀匹配不上裸 cn）→ 已归档项
  漏判、剩余项从 01 重新编号，产生**重复编号目录**且 ID 库只写回部分。
  正确做法：按 `vid` 查（来自 tasks 映射），或从目录名 `NN-` 前缀+目录内容反推。
- **编号错乱修复 = 平铺回收重排（2026-08-07 实操）**：把 `NN-cn-XX万播放/` 目录内文件移回
  根目录平铺，id 靠「目录名 (clean_cn, 万数) 双键 → tasks 映射」反查（目录名可能已被清洗
  `I/O`→`I·O`，两侧都要 `clean()`），删空目录后按播放量降序重新编号 01-N，重写 ID 库与排名文档

### TikTok / Instagram 视频获取（无搜索，只认直链）
yt-dlp **没有 TikTok 搜索提取器**（`/search/video?q=` 直接报 Unsupported URL），TikTok 网页
搜索是 JS+签名+captcha（国内代理 IP 基本必弹验证墙）；镜像站（urlebird/tikwm/exolyt）与
DDG/Bing/Mojeek 站内搜索也全部反爬，不要在这上面耗时间。
**可行路径：拿到视频直链即可下载**——`https://www.tiktok.com/@<user>/video/<id>` 用
`--proxy` + `--cookies-from-browser` 直下。发现直链：`web_search`（后端可用时）或让用户直接
给链接；Instagram 同理需登录态 + cookies。

### 中文文案写进 Python 字符串 → 引号冲突 SyntaxError
榜单生成脚本里中英混排时，中文「引号」若被写成英文双引号 `"..."` 会提前闭合 Python 字符串
（如 `"跟随拖船"阿贝耶号"..."`）。中文内嵌引号统一用「」或『』，或改单引号字符串。
**跨行拼接陷阱（2026-08-07 实测）**：分析文字写成 `"长文本…适配。'` 行尾带单引号时，
双引号字符串未闭合跨物理行 → `SyntaxError: unterminated string literal`（隐式相邻字符串拼接
`"a" "b"` 只在每段都闭合时才成立）。修复：**每段分析文字写成单行完整字符串**，内部引号全用「」，
不要拆多行拼接。

### flat-playlist 永远没有分辨率信息
`--flat-playlist --dump-json` 拿不到 formats/height——这是轻量元数据，YouTube 不返回。
判断 1080p 必须走 Phase 3 的逐条探测，不能跳过。

### 单视频 CDN 限速（30-100KB/s）→ kill + 删 .part + 重启换新 URL（2026-08-05 二创选题批次实测）
**症状**：同批其他视频 5-10MB/s，唯独某视频 .part 在增长但速率几十 KB/s（ETA 数小时）。
这是**单个 googlevideo URL 被限速**，不是 IP 封禁——不用换 client、不用冷却。
**判定**：`stat -c%s file.part` 采样两次（间隔 15-30s）算速率，<100KB/s 且同批其他视频正常即触发。
**修复**：kill 批次 → 删该视频 .part → 重启（SKIP 逻辑秒过已完成），新 googlevideo URL 通常恢复满速。
实测 30KB/s → 重启后 90 秒下完（WKKEkSFaCvs）；108KB/s → 90 秒下完（KFGap8jLMqg）；
1.7GB 的 qprNraWQZF4 慢速后被 403 打断，换 web_embedded 后 30 分钟下完。
与"下载超时上限要足够大"那条不冲突：慢速是**相对同批其他视频**判定的——整批都慢是出口问题
（等冷却/换节点），单部慢是 URL 问题（kill-restart）。

### 单视频坏节点：Read timed out 反复烧轮 → 摘除模式（2026-08-07 50部批次实测）
**症状**：某视频下载报 `HTTPSConnectionPool(host='rr4---sn-XXXX.googlevideo.com'): Read timed out. Giving up after 10 retries`，
**每轮耗时 ~7-8 分钟**（10 次重试 × 20s 超时），换 client（default/web_embedded）仍是**同一个坏节点**，3 轮能烧 25 分钟。
与"单视频 CDN 限速"不同：限速是慢速下载，坏节点是**根本连不上/读取超时**。
**处理（摘除模式）**：不要等脚本烧完 3 轮——kill 批次 → 从 tasks 清单摘除该 id（记 blocked）→ 重启
（已完成 SKIP 秒过）→ 整批结束后单独重试该视频（换时间/换节点，实测后续可能恢复）。
判定铁律：连续 2 个 client 都是同一 `sn-XXXX` 节点 Read timeout = 节点级问题，轮询无效，直接摘除。

### 分辨率验证：ffprobe 路径 + 中文文件名 glob 坑（2026-08-10 监狱3-5 实测）
剪映目录只有 `ffmpeg.exe` **没有 `ffprobe.exe`**——验分辨率用用户自带
`C:\Users\xxx13\ffmpeg\ffmpeg-8.1.1-essentials_build\bin\ffprobe.exe`（写绝对路径）。
bash 里 `find` glob 中文文件名喂给 ffprobe 报 `Illegal byte sequence`（MSYS 编码问题）——
用 Python `os.listdir` 取文件路径再 `subprocess` 调 ffprobe：
`ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 <path>`。
批量验证+空目录清理+ID库写回可合成一个 Python 脚本一次跑完（监狱5 实测模式）。

### ⚠️ 文件名以 `-` 开头 → `ls *.webm | wc -l` 计数为 0（2026-08-07 实测）
**症状**：YouTube ID 可能以 `-` 开头（如 `-TiMsWE_Hwc.webm`），bash 里 `ls *.webm 2>/dev/null | wc -l`
返回 0（ls 把 `-T...` 当选项报 invalid option，错误被吞）→ 误判"目录里没有视频"。
**修复**：一律用 `ls -- *.webm` 或 `find . -name "*.webm" | wc -l` 计数；
Python 里用 `glob`（无此问题）。检查"是否下载完"时也要警惕此坑。

### Windows 文件名非法字符清洗（2026-08-07 实测）
**症状**：中文标题含 `/`（如 "Google I/O 2026 大会"）时，`os.makedirs(dest)` 把 `/` 当路径分隔符
创建出错误的多级目录，`shutil.move` 报 `WinError 3 系统找不到指定的路径`，归档中断。
**修复**：重命名/归档前必须清洗：`re.sub(r'[<>:"/\\|?*]', '·', cn)`（`/` 替换为 `·` 全角点）。
所有从英文标题翻译的中文名都要过这道清洗，不止是归档脚本——**生成 tasks 清单时就清洗**，
避免下载阶段就踩坑。

### 硬地区锁：错误带国家列表 = client 轮换无效（2026-08-05 实测）
**症状**：地区锁分两种，判别看错误文本：
- **软锁**："not made this video available in your country"——`web_embedded`/`default` 常可绕过（已有记录）
- **硬锁**：错误含 **一串国家列表**（"This video is not available in: UK, U.S., Viet Nam, Vanuatu, ..."）
  且当前出口 IP 在列表内——**任何 client 都无效**（BBC 频道视频常见，如 "The Darkest Web" 在 UK 出口）。
**操作**：把该视频**移到队列末尾**先下完其余（别让它烧 9 轮 × 7 client 的空转），最后只能
换代理出口国（Palantir GUI 切到非禁放区）或放弃该片。用户侧提醒用"换节点后我立刻补下"话术。

### 支持文件
- `scripts/proxy-speedtest.py` — 代理出口测速（换节点后验证）：ipinfo 验出口 + dl.google 带宽
  + googlevideo 直链按 client 对比（默认 vs android vs web），见上方 googlevideo 节点限速坑
- `scripts/check-resolution.py` — 批量检查子目录视频清晰度（自动跳过 `.` 开头与 `_xz` 状态目录）。
- `scripts/probe-subs.py` — 下载前字幕筛查：候选列表 → 逐部检查高清/字幕语言/行数（稀疏判定），
  输出 ✅/❌ + 汇总通过数；通过标准 = HD≥720 + en 字幕 + 行数≥100（30分钟+视频）
  （2026-08-05 二创选题 19 片实测全过；2026-08-07 增强：`FFMPEG_LOCATION` 优先，否则 PATH 无 ffmpeg
  时找剪映自带，传给 --ffmpeg-location；行数统计同时覆盖 .srt/.vtt 并跳过 <500B 空壳轨道）

## 转码衔接

素材库下载+命名完成后，如需 webm/mkv → MP4(H.264+AAC) 供剪映等剪辑软件导入，
用 `video-transcode` 技能（编码探测 + QSV 硬编码批量转码 + 脚本，含 ffmpeg 参数坑）。

## Verification
- Ranking mode: 榜单每条含中文标题/英文原名/播放量/时长/画质/中文简介/链接；已下载主题已剔除；总条数 = 用户要求的 N。

---

## 🎯 合并来源（2026-08-09 — YouTube下载唯一伞形技能）

本技能为 YouTube 下载**唯一伞形入口**，已吸收三个重叠技能的全部内容：

| 已吸收 | 关键内容去向 |
|--------|-------------|
| `xz`（v1.0.0，大宝） | 全流程工作流：搜索→30-90分钟筛→1080P下载→中文命名→播放量编号→归档整理。新增 `references/douyin-documentary-strategy.md`、`scripts/batch-download.sh`、`scripts/check-resolution.py` |
| `media/youtube-downloader`（v1.5.0，大宝） | 两阶段下载（先视频后字幕）、`--cookies-from-browser`、`--remote-components ejs:github`、多语言字幕(en/ja/ko/zh-Hans)、亚洲区题材发现。新增 `references/asian-region-discovery.md`；`references/batch-download-resumable.py`、`references/batch-download.py`、`references/batch-download.sh`（已标历史归档，现行版见 `scripts/`） |
| `yt-dlp`（通用封装） | 通用 yt-dlp 用法：播放列表、音频提取(MP3)、av01/h264 选码、cookies 安全。新增 `references/guide.md`、`references/usage.md`、`references/yt-dlp-skill-card.md`、`scripts/download.sh`（通用单视频/播放列表/音频下载封装） |

**选片时长铁律（原 xz，用户偏好 2026-08）**：`1800s <= duration <= 5400s`（30-90 分钟）。下限 30min 保证文案素材量；上限 90min 排除超长马拉松/大部头。Phase 1 筛选时就生效。

**两阶段下载模式（原 media/youtube-downloader）**：批量默认推荐——Phase A 只下视频+音频（不带 `--write-subs`），落地后 Phase B 单独 `--skip-download --write-subs --write-auto-subs --sub-langs "en,ja,ko,zh-Hans"` 拉字幕，避免 429 拖死整批。注意该模式字幕码用多语言列表（en/ja/ko/zh-Hans），与本文"只用 en"的单语言策略按需二选一。

**归档整理（原 xz Phase 6）**：平铺文件按 `NN-` 前缀分组归入子目录（1视频+1字幕），字幕只保留一个（优先 `.en.srt`，其次 `.en-orig.srt`）。脚本见 `scripts/batch-download.sh` 与 xz 旧文 Phase 6 逻辑（已并入本技能历史）。

> 原 `xz`/`youtube-downloader`/`yt-dlp` 已删除（absorbed），本技能 description 与 references 已覆盖三者全部能力。

---

## VidBee Integration (multi-platform downloader, 2026-08-15 实测)

VidBee = Electron wrapper around yt-dlp supporting **1000+ sites** (YouTube / TikTok / Douyin / Bilibili / XiaoHongShu / Instagram / Twitter / Facebook / Weibo / Youku / Twitch / SoundCloud … — **1752 extractors** confirmed locally). Repo cloned at `D:\@佳康顺矩阵\@编程AI\repos\VidBee`, CLI built from source (pnpm, desktop app skipped).

### Command

```bash
# global wrapper: C:\Users\Administrator\bin\vidbee
vidbee :version
# underlying: node "D:\@佳康顺矩阵\@编程AI\repos\VidBee\apps\cli\dist\bin\vidbee.mjs" "$@"
```

### Auto probe vs download

- **Probe mode** (auto-detected when argv contains `-j/--dump-json`, `-J`, `-F`, `--print`, `--get-*`, `--skip-download`, `--list-subs`, `--simulate`, …): spawns yt-dlp **directly**, no queue → **drop-in replacement for every `yt-dlp` command in this skill**
- **Download mode** (anything else): enqueues into the VidBee TaskQueue; manage via subcommands
- Every invocation prints **one JSON doc** on stdout (`ok` / `mode` / `ytDlp.stdout`); sensitive args (`--password`, `token=` URLs…) auto-redacted

### Command mapping

Replace the `yt-dlp` prefix with `vidbee` everywhere above — args are forwarded verbatim (ranking search, sub download, HD video, all of it). Batch scripts only need the prefix swap; `--dump-json` parsing, Chinese naming, subtitle cleanup stay untouched.

### Subcommands (queue management)

```bash
vidbee :status
vidbee :download list [--status running] [--limit N]
vidbee :download status <id> | logs <id> | cancel <id> | pause <id> | resume <id> | retry <id>
vidbee :history list | remove <id...>
vidbee :upgrade [--force]
```

### Multi-platform notes

- **China-hosted** (Bilibili/Douyin/XiaoHongShu/Weibo/Youku/AcFun/Huya/Douyu): direct, no proxy
- **Overseas** (YouTube/Twitter/IG/TikTok/Facebook/Twitch): `--proxy http://127.0.0.1:15715`
- Login-walled sites (XiaoHongShu/Weibo): may need `--cookies-from-browser` — see App-Bound encryption caveat above

### Pitfalls (local machine, 实测)

- **bot-check is still IP-level** — VidBee wraps yt-dlp, so `player_client=android`, cooldown waiting and all GFW strategies above still apply unchanged
- **better-sqlite3 failed to compile** locally (node-gyp, no VS toolchain): optional dep, only affects `--vidbee-local` crash recovery, core works
- **No VidBee Desktop installed**: CLI probes for the Desktop automation descriptor and may try to autostart it → add `--vidbee-no-autostart` for pure probe use, or `--vidbee-local` for queued downloads
- Always read `ytDlp.stdout` from the JSON envelope, not raw stdout

---

## 磁力/BT 下载（aria2 + btdig + TPB，2026-12-05 实测）

YouTube 找不到的片源（老纪录片、下架片、素材包、冷门剧集）走磁力。整套流程是
**搜（btdig + TPB）→ 挑 → aria2 后台静默下**，一条命令能跑完，也可以拆开用。

### 何时用

- 用户给的是磁力链 / `.torrent` / info hash（`btih`）
- 用户说「BT 下」「磁力搜一下」「种子下载」或明确要装 aria2
- YouTube 上没有、只剩种子能下到的片源

### 前置：aria2

```powershell
winget install --id aria2.aria2 --exact --accept-package-agreements --accept-source-agreements
```
```bash
sudo apt install -y aria2
```

脚本会自己 `shutil.which` + 扫 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\aria2*\**\aria2c.exe`，
找不到就打印安装命令并退出（PATH 没刷新也能用）。

### 一条命令：搜 → 挑 → 后台下

```powershell
python scripts/magnet_download.py search "BBC planet earth 1080p" --source tpb `
    --limit 10 --pick 2 --dir "E:\磁力\地球脉动"
```

- 不给 `--pick` 只打候选表，让用户自己挑；给了就直接进后台下载队列。
- 只要清单：`python scripts/magnet_search.py "关键词" --json picks.json`（含完整磁力链）。
- 磁链表批量下：`python scripts/magnet_download.py add --input magnets.txt --dir <目录>`。
- 看进度 / 停：`... status --dir <目录>`、`... stop --dir <目录>`。

### 两个数据源的分工（别混为一谈）

| 源 | 接口 | 有做种数 | 国内直连 | 定位 |
|----|------|----------|----------|------|
| TPB | `https://apibay.org/q.php?q=<q>&cat=<cat>` JSON | ✅ seeders/leechers | ✅ | **首选**，`--cat 207` 高清电影、`205` 剧集、`601` 电子书 |
| btdig | `https://btdig.com/search?q=<q>&p=<page>` HTML | ❌ 只有体积/文件数/发现时间 | ❌ 必须走系统代理 | 冷门老种子，但 429 频繁 |
| bitsearch | `https://bitsearch.to/search?q=<q>&page=<n>` HTML | ✅ seeders/leechers | ✅ | **替补**，btdig 被限流时 `--source tpb,bitsearch` |

- TPB 无结果会返回 `"No results returned"` + 全 0 info_hash 的占位行，脚本已过滤。
- btdig 名称里带 `<b>` 高亮标签、磁力链 `&` 是 `&amp;`，解析时必须去标签 + 反转义。
- 合并去重按 info_hash；同一种子两边都有时保留 TPB 那条（有做种数）。

### ⚠️ btdig 的 429 是常态

搜索接口限流时返回 **HTTP 200 + `<h1>Too Many Requests</h1>`（30 字节）**，不是错误码。
连打 2-3 次就进冷却，冷却期实测 **≥3 分钟，最长一次 30 分钟还在封**。
脚本遇 429 立刻换线路/放弃（重试只会白等），**这时不要反复重试，换 TPB 或换关键词**，
别把 IP 打进长时间封禁。
国内直连 btdig 基本 timeout，脚本默认自动读系统代理（`HKCU\...\Internet Settings`），
线路顺序「代理 → 直连」。btdig 全灭时直接 `--source tpb,bitsearch`（bitsearch 直连可用、不 429）。

### 关键开关

| 开关 | 用途 |
|------|------|
| `--metadata-only` | 只取 `.torrent`，几秒验证种子死活，不占盘 |
| `--select-file 2,3` | 只下 torrent 内指定文件（序号先用 `aria2c -S x.torrent` 看） |
| `--limit-rate 5M` | 限速 |
| `--proxy http://127.0.0.1:15715` | aria2 走代理（国外 tracker 握手更顺） |
| `--check-integrity` | 续传前校验（**默认关闭**，全新任务开会直接 Checksum error 停掉） |
| `--foreground` | 前台调试，默认后台静默 |

### 后台静默实现

Windows 外层 `python` 用 **`pythonw.exe` 重启自己**（`CREATE_NO_WINDOW|DETACHED_PROCESS`），
内层再用同样 flags 起 `aria2c`，全程无控制台窗口；Linux 用 `start_new_session`。
状态落在下载目录的 `_xz/`（`job.json` / `aria2.log` / `launcher.log` / `session.txt`）。
aria2 的 `[#gid 59% CN:7]` 进度行只打到 stdout，被重定向进 `launcher.log`，`status` 两个日志都读。

### 坑（详见 `references/magnet-btdig-tpb.md`）

- `--check-integrity=true` 会让全新多文件种子报 Checksum error 并终止 → 默认关
- `--select-file` 仍会建出整包等长**稀疏文件**，目录体积虚高，看 `status` 完成数判断进度
- PowerShell 里磁力链的 `&` 必须整体加引号，否则被当命令分隔符
- 只有 `btih` 的裸磁力也能下：脚本统一补 8 个公共 UDP tracker
- 版权边界：只用于公有领域 / CC / 已授权素材（Blender 开源片、Linux ISO 这类），不做站点白名单判断



## 多引擎下载（dl.py 统一入口，2026-12-05 实测）

YouTube 之外的三类链接现在走三个专用引擎，由 `scripts/dl.py` 按域名自动路由，
全部支持前台看进度 / `--background` 静默后台 / `--status` 查状态。

### 路由表

| 链接特征 | 引擎 | 装法 |
|---------|------|------|
| `magnet:?xt=` | aria2（`magnet_download.py`） | `winget install aria2.aria2` |
| `bilibili.com` / `b23.tv` / 裸 `BV` 号 | yutto（`bilibili_dl.py`） | `uv tool install yutto` |
| `*.m3u8` / `*.mpd` / `*.ism` | N_m3u8DL-RE（`stream_download.py`） | `winget install nilaoda.N_m3u8DL-RE` |
| pixiv / x.com / weibo / reddit / tumblr / artstation / danbooru / pinterest / flickr | gallery-dl（`gallery_dl.py`） | `winget install mikf.gallery-dl` |
| 其余（YouTube 及 yt-dlp 支持的 1700+ 站） | yt-dlp | 已有 |

```powershell
python scripts/dl.py "<URL>" -d "E:\下载"            # 自动路由
python scripts/dl.py "<URL>" -d ... --dry-run        # 只看命令
python scripts/dl.py "<URL>" -d ... --background     # 静默后台
python scripts/dl.py --status -d "E:\下载"            # 看进度
python scripts/dl.py "<URL>" --engine re             # 强制引擎
```

### 什么时候用哪个（判据，别乱试）

- **yt-dlp 抽不出流 / 页面里只有一条 m3u8** → `re`。先 `--probe`（`dl.py` 已支持，re 引擎=`--skip-download`）看码率和分片数，
  确认后 `--threads 16` 开下；加密流给 `--key KID:KEY`，直播给 `--live-limit 00:05:00`。
- **B 站链接一律走 yutto**，别用 yt-dlp 硬啃：多轨（8K/HDR/杜比）、番剧、课程、字幕只有 yutto 拿得全。
  1080P+ 以上要登录态（`XZ_BILI_AUTH` 或 `~/.xz/secrets.json`）。画质码 127/126/125/120/116/112/80/64/32，
  `dl.py -q` 写高度（1080）会自动映射。
- **图集/图文站一律走 gallery-dl**：`--list` 先预检要下多少张，`--range 1-50` 限量，
  去重靠 `<目录>/_xz/archive.sqlite3`，重跑不会重复下。
- **磁力/种子** → 走上面的磁力通道（`magnet_download.py`），`dl.py` 会自动转过去。

### yt-dlp 提速（比换项目收益大，先做这个）

```powershell
yt-dlp --downloader aria2c --downloader-args "aria2c:-x16 -s16 -k1M --file-allocation=none" `
  --concurrent-fragments 8 -f "bv*[height<=1080]+ba/b" "<URL>"
```

`dl.py` 的 ytdlp 分支默认就带这两个参数（aria2c 不存在时自动退回原生下载器）。
**探测阶段仍然串行**——`--skip-download --print` 绝不开并发，这是防 429 的底线（`youtube_rank.py` Phase 3 同样串行）。

### 后台与台账

`--background` 用 `pythonw.exe` 重启自身（无控制台窗口），任务记在 `<目录>/_xz/job.json`，
日志按引擎分文件（`stream.log` / `bilibili.log` / `gallery.log` / `ytdlp.log` / `aria2.log`，后台拉起过程记 `dl.log`）。`--status` 打存活状态 + 日志尾 4 行。

### 坑（详见 `references/multi-engine-download.md`）

- N_m3u8DL-RE 0.6 参数改名：`--thread-count`（不是 `-mt`）、`--mux-after-done format=mp4`，没有 `--proxy`（走环境变量）
- `--auto-select` 会连字幕一起选，只想要某条轨就单独 `-sv/-sa/-ss`
- gallery-dl 的 archive 只记 URL，文件被手动删掉不会自动补
- 引擎输出编码不统一（.NET 工具是 GBK），`_dlcommon.run_stream()` 已做逐行兜底解码
- 三个新引擎都是单任务进程，批量用外层循环或后台排队，别并发打同一站点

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


---

## 合并记录

- 2026-08-29: 合并本地 xz 技能（YouTube工作流精简版 + 抖音无水印下载 ttwid SSR 方案 + scripts/douyin_download.py）。抖音方案 2026-08 实战验证（3条视频下载成功）。
