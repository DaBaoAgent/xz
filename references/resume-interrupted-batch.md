# 断点续传实操记录(2026-08 新选题2 案例)

## 部署位置(用户机器上的实际实现)

- 脚本: `~/yt-rank/batch_download.py`(即 `C:\Users\<user>\yt-rank\`)
- 任务列表: `~/yt-rank/tasks.json` — 每条 `{rank, cn(中文名), url}`,如 49 条
- 日志: `~/yt-rank/download.log`(追加式;每次运行写 `===== 开始批量下载: N 个视频 =====` 头)
- 输出: `E:\油管\新选题2\NN-中文名\`(每个视频一个子目录)

## 脚本内置行为(续传依赖这些特性)

- 已有视频(`.mp4/.mkv/.webm/.mov`)的目录 → SKIP → **幂等,重跑即续传**
- 下载命令固定参数:
  `yt-dlp --js-runtimes node --proxy http://127.0.0.1:15715 -f "bv*[height<=1080]+ba/b[height<=1080]" --write-subs --write-auto-subs --sub-langs "en(-orig)?" --convert-subs srt --embed-metadata -o "<目录>/%(id)s.%(ext)s" URL`
- 失败自动重试 3 次(间隔 30s),重试前删 `.vtt/.srt/.ytdl` 残留,**保留 `.part`**
- 成功后按中文名重命名视频+首个 srt(`sorted()` 取第一个),删多余字幕变体
- 串行下载(防429)

## 案例过程(2026-08-02)

- 09:08 起跑 49 任务;09:36 完成第 09 项后进程退出(用户侧终端关闭,非正常结束)
- 缺视频目录: 12(只有 4 个 `.vtt` 429 残留)、20(`.part` 238MB 中断)
- 处理: 删 12 的 `.vtt` 残留 → **保留 20 的 `.part`** → 后台重启脚本
- 结果: 12 首试 403 → retry2 成功(视频 251MB + 字幕);20 断点续传 `.part` 238MB→302MB→完成
- 全程无需人工干预,脚本重试机制吃掉了瞬时 403/429

## 陷阱补充

- 判断"还在下"看 `.part` 文件 mtime/大小增长,不是看日志行数
- 长视频单条 10-30 分钟,串行全流程数小时;中途检查一切正常就别动
- 双实例乱象来源: 同一脚本被不同 shell(hermes venv + codex runtime)各启动一次;
  重启前用 wmic/powershell 查命令行含 `batch_download` 的进程,确认只有一个实例
- `--sub-langs "en(-orig)?"` 会拉取 en/en-ar/en-GB/en-orig 多个变体,是 429 高发点;
  若某目录反复 429,改纯 `--sub-langs en` 再试
