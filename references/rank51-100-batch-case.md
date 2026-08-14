# 51-100 批量下载实战案例(2026-08-03) — 第二段：换日本IP后续跑

继续下载 `candidates.json[50:100]`(播放量 276万~116万,50片,总时长91.8h)到
`D:\新选题50-100` 的完整过程与踩坑记录。姊妹案例:`references/resume-interrupted-batch.md`(1-50 批)。
**本文档是第二段**——美国IP被限速后用户换日本IP(185.220.238.4 Tokyo)续跑的记录。
第一段(51-62,美IP)见同目录旧版要点,已并入本文末尾。

## 状态目录布局 (~/yt-rank/)

| 文件 | 作用 |
|---|---|
| `candidates.json` | 270 候选,按播放量降序(Phase 1 搜索结果) |
| `rank51-100.json` | `candidates[50:100]` 切片(id/title/duration/view_count/channel/url) |
| `tasks51-100.json` | 每项 rank/cn/en/url/duration/view_count,cn=中文名 |
| `task60.json` | 摘除的卡死视频(地区锁),单独存待补 |
| `blocked_list.json` | **摘除汇总表**(rank+status+cn),换国家IP时按表补下 |
| `batch_download51-100.py` | 批量下载脚本(probe+client缓存+黑名单+15轮重试) |
| `precheck.py` / `precheck2.py` | 下载前真实下载预检(12s超时分类 ok/region/dead/403) |
| `translate51-100.py` / `translate_fix.py` | DeepSeek 批量翻译(位置对齐解析) |
| `download51-100.log` | 下载日志(时间戳+每个视频的 client/轮次/结果) |
| `make_rank_doc.py` | 生成 `排名51-100.txt`(编号/中文名/播放量/时长/状态/链接) |

## 换IP后脚本关键升级(batch_download51-100.py)

```python
CLIENTS = ["default", "android", "web_embedded", "tv", "mweb", "web_safari", "ios", "android_vr"]
_last_ok_client = [None]     # 缓存最近成功 client,下个视频优先试
_banned_clients = []         # 本轮下载失败 client 临时黑名单,probe 跳过

def probe(url):
    order = [c for c in CLIENTS if c not in _banned_clients]  # 黑名单优先剔除
    if _last_ok_client[0] and _last_ok_client[0] in order:
        order = [_last_ok_client[0]] + [c for c in order if c != _last_ok_client[0]]
    # 带 -f 验证 format_id 真实可取;特征串命中 → continue
    #   Sign in to confirm / Requested format is not available / drm protected
    #   / not made this video available / skipped as they are missing a URL

# 下载失败时:
#   if client not in _banned_clients: _banned_clients.append(client)  # 拉黑
# 成功时:
#   _banned_clients.clear(); _last_ok_client[0] = client             # 重置+缓存
```

- **黑名单价值**:default 对某视频 403 后立即拉黑,下轮 probe 直接试 android/web_embedded,
  不再浪费 90s 重试同一个必败 client。实测 72 号 default 403 → android 1MB/s 可下。
- 下载到 `子目录/.tmp/%(id)s.%(ext)s` → 完成后重命名 `NN-中文名.ext` 移出、删 .tmp
- 目录已有视频 → SKIP(重启幂等,已下目录秒过)
- 单视频 15 轮重试(被拦等 90s),失败摘除不阻塞整批

## 预检脚本模式(precheck2.py)

长批量开工前先对剩余视频做**真实下载预检**(不是格式探测),一次筛掉不可用项:

```python
def test_download(url):
    for c in ["default", "android"]:
        cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
               "--extractor-args", f"youtube:player_client={c}",
               "-f", "bv*[height<=720]+ba/b[height<=720]",
               "--no-warnings", "--newline",
               "-o", r"C:\Users\...\Temp\dl_test.%(ext)s", url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
        except subprocess.TimeoutExpired:
            return "ok", c      # 12秒还在下载 = 真能取流(超时≠失败!)
        out = r.stdout + r.stderr
        if r.returncode == 0: return "ok", c
        if "403" in out: continue
        if "not made this video available" in out: return "region", c
        if "Video unavailable" in out: return "dead", c
        return "err", c
    return "403", None
```

**⚠️ 预检分类陷阱(实测踩坑)**:`timeout=12` 超时=仍在下载=OK,不是 err。
第一版把 95-99 误判 err(实际全都能下,只是慢),白删了 5 个。只有"提前退出且带 403"
才是真失败。预检还会漏报(82 预检 ok 但正式下 403,CDN 波动),保留脚本重试兜底。

## 第二段逐视频结果(JP IP)

| 视频 | 现象 | 处理 |
|---|---|---|
| 61 | JP IP 下 default 满速 33MB/s,1分23秒完成 | 直接过(美IP时 24KB/s 限速,换IP即解) |
| 63 | round1 下到 435MB 断流 → round2 .part 续传成功 | 断点续传生效 |
| 65-79 | 大多 default 一次过(3-9分钟/片) | 正常 |
| 72 | **所有 client 最高只有 360p**(list-formats 无 720p+) | 360p-only,摘除 |
| 78/81/82/87/90/93/94 | **探测通过但下载 403**(CDN级,非bot) | 摘除存 blocked_list |
| 95-99 | 预检误判 err(超时) → 实际全可下 | 修正预检逻辑后恢复 |

## 关键教训(第二段新增)

1. **探测通过但下载 403 = CDN 级硬限制,不是 bot**:`--print format_id` 过、下载时
   `HTTP Error 403: Forbidden`(googlevideo)。client 轮询无效(全试过一样 403),
   冷却也常无效。判定后直接摘除,别烧 15 轮×90s。
2. **换国家 IP 能恢复满速,但引入新地区锁**:美IP限速 → 日IP满速(24KB/s→33MB/s),
   但 US/UK/CA-only 视频(62/64/75/77/80/92/100)在日IP变 region/403。没有万能出口,
   摘除项记 blocked_list.json 标注可补出口,换对应国家IP时按表补下。
3. **client 黑名单 + 最近成功缓存**:失败 client 拉黑跳过,成功 client 缓存优先,
   大幅减少无效轮询。72 号 default→android 的 fallback 即此机制。
4. **预检用真实下载测试而非格式探测**:12s 超时=OK;只有提前退出+403 才摘除。
5. **cookies-from-browser 浏览器运行中不可用**:Chrome=DB 锁(#7271),Edge=DPAPI(#10927)。
   批量中途被拦别指望它,先 client 轮询或换 IP。
6. **翻译别用 kimi-k3**:批量 50 标题必 429;DeepSeek `deepseek-chat` 稳定。
   模型会重排输出序号,必须"每行纯中文+按行位置 zip 输入序号"解析。
7. **MSYS 路径坑**:bash 里 `-o /d/xxx/%(id)s.%(ext)s` 会被当字面路径写到 `D:\d\xxx\`,
   脚本内用 Python os.path.join 或 `D:/` 正斜杠。
8. **孤儿进程**:kill 后台 bash 遗留 yt-dlp 子进程继续写 .part,重启前 tasklist 确认清干净。

## 第一段要点(美IP,51-62)

- 51-56 android 一次过;55 需 web_embedded;57 SABR+DRM+地区锁混合(手动 web_embedded 下);
  60 地区锁(仅USA)+bot 摘除存 task60;61 美IP被限速 24KB/s 摘除;62 地区锁(仅美洲)。
- 美IP连续下 9 个后触发 bot 拦截+限速,`default` client 是最后防线。
