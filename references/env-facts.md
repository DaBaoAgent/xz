# 本机 YouTube 下载关键事实（2026-08）

内存条目已精简,完整事实存此。操作细节见 `youtube-batch-download` / `xz` 技能。

## 网络与代理

- 国内需代理：`127.0.0.1:15715`,yt-dlp 加 `--proxy`
- `--cookies-from-browser` 不可用

## 常见故障与解法

- **全视频媒体 403**（API/字幕正常）= 出口 IP 被 YouTube 封禁 → 停重试 + 换出口国（US→UK 立解）
- **单视频 403** = CDN 限制,可摘除
- android client ≤ 360p → `player_client=default` + 格式串 `bv*[720-1080]` + ffprobe 验证分辨率
- kill 孤儿 yt-dlp → `taskkill`;勿高并发,串行 1-3 分钟

## 素材库

- 油管二创素材库 = `E:\@油管二创素材`（按 NN-选题-XX万播放/分目录）
- 每部只保留 1 个英文字幕（优先 .en.srt 干净版,其次 .en-orig.srt）,归档时删多余轨道
- 选片时长偏好：30-90 分钟高清（2026-08 起,超长马拉松/短片排除）
