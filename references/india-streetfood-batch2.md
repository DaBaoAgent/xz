# 印度街头美食/家庭做饭 20 片批量实战（2026-08-04 第二批）

第一批（印度平民底层 10 片）见 `two-phase-and-exit-ip-block.md`。本文件记录同目录追加
第二批 20 片的全过程数据与决策。

## 选题与筛选

- 查询集（10 组，ytsearch30 合并去重）：India street vendor / Mumbai street food /
  India street food / Indian street hawker / India home cooking / Indian family cooking /
  India chai wallah / India street stall / Indian street kitchen / India food cart
- 结果：215 唯一 → ≥30min 64 条 → 按播放量取 TOP20
- **相关性过滤（标题关键词不够）**：剔除 Pakistan（Preying On Young Boys）、恐怖游戏
  （THE HAUNTED RAILWAY STATION / Railway Chai Wala）、NYC/LA 异地美食、新加坡小贩文化×3、
  孟加拉（Bangladesh 街贩）、Anthony Bourdain 全球集、短剧（CHAIWAALAA）等
- **频道归属验证（关键新坑）**：`--print "%(channel)s"` 验频道 —— "Food BD" = 孟加拉国
  （BD 后缀），标题写的 "Indian Street Food" 也白搭；"Village Recipe" 类频道印度/尼泊尔/
  孟加拉/巴基斯坦混站严重。入队前必须验，别等下完才发现
- 无字幕处理：`--list-subs` 全空 = 该视频一条字幕都没有（连自动字幕都没有，u-nrdkufWm0
  FV Stories / KU7D1RQULSg STREET FOOD KING / ejwpFzSu53o 明天再減肥 实测 0 条）。
  需字幕的工作流 → 换有 en 字幕的替补（100 Hours in Mumbai/Trivandrum/Hyderabad 系列，
  全部 1080p + en 字幕）；7.18M 播放的乡村烤鸡保留（唯一无字幕，报告里明示）

## 下载执行（UK 节点，两阶段架构）

- 20 片总时长 ~32 小时内容，1080p AV1；前 12 片 25 分钟下完（~10MB/s+）
- **字幕 429 自愈规律**：第一部（IEIMDFDBj4U）字幕连败 5 轮 60s 间隔后成功，此后全部
  字幕瞬时成功——timedtext 限速约 5 分钟冷却，保持节奏别加频
- **单视频单次 403 是瞬时的**：VDkcc15YX7c default 403 → 同轮 web_embedded 立即成功，
  后续全部正常。别误判为 IP 封禁
- **bot 墙升级（本次最大教训）**：下完 12 片后 hnFNRbJrT9c 起全 client 报
  "Sign in to confirm you're not a bot"（player 阶段，非媒体 403）。60s 间隔轮询 3 轮
  （25 分钟）不解——持续探测疑似重置封禁计时。**处理：kill 批次 → 零请求静默 25 分钟 →
  重启**（resume.sh 模式：sleep 1500 && python batch_download.py）。已完成的靠 SKIP 秒过。
- 对比第一批：媒体 403 墙（googlevideo 域）必须换出口节点；bot 墙（player 域）零请求
  冷启动能自愈——两者判别看报错阶段

## 编号与交付

- 同目录追加：第一批 01-11 不动，第二批 12-31 续编（按播放量降序）
- 重命名脚本 bug 教训：标题匹配拼接后缀时把 `-XX万播放` 拼成双份
  （`-285.2万播放-285.2万播放`）；正则
  `^(\d{2})-(.+?)-(\d+(?:\.\d+)?万播放)(?:-\d+(?:\.\d+)?万播放)?(\.[\w.-]+)$` 一次规范化修复
- 字幕改名必须从**视频文件名**反推映射（两套排序必错位，第一批踩过 04/07-10 全错一格）
- 排名文档按批次分组：第1批 01-11 + 第2批 12-31，备选片单独标注（如 DW 50万播放 作 11 号备选）
