# 两阶段下载架构 & 出口IP媒体封禁（2026-08-04 印度平民底层题材批量实测）

10 部批量（D:\新选题 印度）：9 部正常，1 部（CUhDypVCouo 孟买贫富悬殊）单视频 403 持续
40+ 分钟，随后连番请求触发**全部视频**媒体 403，用户换英国节点后两部遗留一次全成。

## 出口IP媒体封禁（所有视频 googlevideo 403）

症状：
- player API 正常：`--list-formats` 有 1080p、字幕能下、网页 curl 200
- 所有视频报 `ERROR: unable to download video data: HTTP Error 403: Forbidden`
- 换 client（web_embedded/tv/mweb/ios/android_vr）、格式串（h264 强制/渐进式 18 号/720p）全无效

触发：1小时内 80+ 请求（6 查询×30 搜索 + 38 播放量 + 10×3 探测 + 逐部下载）后概率出现。

区分（关键）：
- **单视频 403**（其余正常）= 该视频 CDN 限制 → 冷却 90s 多轮重试，或摘除换替补
- **全部视频 403** = 出口 IP 封禁 → 冷却 15-20 分钟**不自动恢复**，别傻等

修复（实测）：
1. 立即停止所有重试（每次失败刷新封禁计时，继续打 = 保持封锁新鲜）
2. 换代理出口国/节点（本机 Palantir.exe GUI，US→UK 实测立刻恢复）
3. 换完做单次干净尝试（一个 client、无循环）立即成功，之前被卡的视频一并解封

判别铁律：**字幕能下 ≠ IP 没封**——封的是 googlevideo 媒体域，youtube.com API 域
（网页/player/timedtext）不受影响。

## 两阶段下载架构（视频/字幕分离，批量默认）

为什么：单命令同时下视频+字幕时，字幕 429 使整个命令 rc!=0 失败——视频白下。
批量连番请求后 timedtext 端点必 429（60s~几分钟冷却），会拖死后续所有视频。

骨架（Phase B 核心，Phase A 就是不带 `--write-subs` 的同命令）：

```python
def done(vid):
    for ext in ("mp4", "mkv", "webm"):
        p = f"{OUT}/{vid}.{ext}"
        if os.path.exists(p) and os.path.getsize(p) > 50_000_000:
            return p
    return None  # 完成判断看文件，不看 yt-dlp 退出码

def grab_subs(vid):
    for i in range(6):
        r = subprocess.run(["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
            "--extractor-args", "youtube:player_client=default", "--skip-download",
            "--write-subs", "--write-auto-subs", "--sub-langs", "en(-orig)?",
            "--convert-subs", "srt", "--no-warnings", "--no-overwrites",
            "-o", f"{OUT}/%(id)s.%(ext)s",
            f"https://www.youtube.com/watch?v={vid}"],
            capture_output=True, text=True, timeout=300)
        files = [f for f in os.listdir(OUT)
                 if f.startswith(vid + ".en") and f.endswith(".srt")]
        if files:
            return True
        time.sleep(60)  # 429 冷却；不要连打
    return False
```

要点：字幕失败不阻塞视频；视频失败不浪费字幕请求；两阶段都加 `--no-overwrites` 保幂等。

## 合成字幕语言码（en-ar）

ZY5JdCitzoQ（4K 孟买漫步）字幕轨是 "en-ar English from Arabic"——阿拉伯语源的自动翻译轨。
`--sub-langs en` / `"en(-orig)?"` 匹配不到 → 报 "no subtitles for the requested languages"。
用 `--sub-langs "en-ar"` 精确指定即中。该字幕**本就稀疏**：39 分钟只有 10 条 cue / 1003 字节，
是真实内容不是下载失败——先看内容再判断。

## 替补候选探测

Kevin McCloud: Slumming It (2010) 标题带 "HD 720p" 但实测最高只有 360p（格式 134/243/18）。
换替补必须先行探测：`-f "bv*[height>=720]" --print "%(height)s"` + `--list-subs` 确认有 en。
本批次最终替补：DW 纪录片 R3M_XKOdg8k（50.1万播放，1080p，全量英文字幕 8025 行）。

## 重排一致性

把问题视频移到列表尾部重跑时，重命名脚本必须从「已存在视频文件名」解析 `NN-` 前缀反推
id→新名映射；不要用独立排序——本会话字幕脚本按播放量排、视频按列表序排，导致
04/07/08/09/10 编号全错一格，二次修正脚本才对齐。
