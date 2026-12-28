#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""增强版批量下载：client轮询 + 失败拉黑 + 成功缓存 + 断点续传 + 抗bot
2026-08 新选题50-100 实战验证（32片全成，仅地区/403/死链摘除）。

相比 scripts/batch_download.py（基础版）的新增能力：
  1. probe() 带格式验证（-f + --print %(format_id)s），命中 SABR/DRM/地区/格式不可用
     特征串即换 client —— 防"探测假成功→下载才炸"
  2. 失败 client 拉黑：下载失败的 client 进 _banned_clients，probe 跳过；成功后清空
     并缓存 _last_ok_client 优先试 —— 88号 default 失败→android 成功的关键
  3. client 顺序 default 放最前：default android web_embedded tv mweb web_safari ios android_vr
  4. 每视频最多15轮探测→下载，被拦等90s；.part 保留断点续传（--no-overwrites）
  5. 下载到 .tmp 子目录，成功后重命名中文并清空 tmp

用法：改 BASE/TASKS，python batch_download51-100.py（后台跑，防终端关闭杀进程）
"""
import json, os, re, shutil, subprocess, time

PROXY = "http://127.0.0.1:15715"   # Windows 走代理：端口查注册表 ProxyServer
BASE = r"D:\新选题50-100"          # 目标根目录
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
LOG = os.path.join(OUT, "download51-100.log")
TASKS = os.path.join(OUT, "tasks51-100.json")

CLIENTS = ["default", "android", "web_embedded", "tv", "mweb", "web_safari", "ios", "android_vr"]
_last_ok_client = [None]   # 缓存最近成功的 client，优先尝试
_banned_clients = []       # 本轮已下载失败的 client（临时黑名单）
VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov")
SUB_EXT = (".srt",)

def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)

def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', s).strip()
    return s.rstrip(". ") or "untitled"

def has_video(d):
    try:
        return [f for f in os.listdir(d) if f.lower().endswith(VIDEO_EXT)]
    except FileNotFoundError:
        return []

def find_ffmpeg():
    """PATH 无 ffmpeg 时找本机剪映自带 (2026-08-09: 缺 --ffmpeg-location 会 merge 静默失败
    → yt-dlp 返回非0 → 脚本误判下载失败并拉黑 client, 15轮全空转伪装成 bot 墙)"""
    if shutil.which("ffmpeg"):
        return None
    base = os.path.expandvars(r"%LOCALAPPDATA%\JianyingPro\Apps")
    if os.path.isdir(base):
        for ver in sorted(os.listdir(base), reverse=True):
            cand = os.path.join(base, ver, "ffmpeg.exe")
            if os.path.exists(cand):
                return cand
    return None

def max_height(url):
    """--list-formats 拿最高分辨率。返回 int 或 None(解析失败)。
    2026-08-10 监狱3批次: probe 对 360p-only 视频全 client 报
    'Requested format is not available' → 误判 bot 墙烧 15轮×90s=24分钟。
    入队前先查一次 max_height, <720 直接摘除, 不烧轮次。"""
    cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
           "--list-formats", url]
    try:
        r = run(cmd, timeout=120)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    # yt-dlp 格式表分辨率列是 1920x1080，不是 1080p；取 WxH 的高
    heights = [int(h) for w, h in re.findall(r"\b(\d{3,4})x(\d{3,4})\b", r.stdout)]
    return max(heights) if heights else None

def run(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def probe(url):
    """探测可用 client：验证 1080p 格式真实可取（防 SABR/DRM/地区限制假成功）"""
    order = [c for c in CLIENTS if c not in _banned_clients]
    if not order:
        order = CLIENTS
    if _last_ok_client[0] and _last_ok_client[0] in order:
        order = [_last_ok_client[0]] + [c for c in order if c != _last_ok_client[0]]
    for c in order:
        cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
               "--extractor-args", f"youtube:player_client={c}",
               "-f", "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]",
               "--skip-download", "--print", "%(format_id)s", url]
        r = run(cmd, timeout=180)
        out = (r.stdout + r.stderr)
        if ("Sign in to confirm" in out or "Video unavailable" in out
                or "Requested format is not available" in out
                or "drm protected" in out.lower()
                or "not made this video available" in out
                or "has been skipped as they are missing a URL" in out
                or "has been skipped as they are DRM protected" in out):
            continue
        if r.returncode == 0 and r.stdout.strip():
            return c
    return None

def download_one(url, tmpdir, client):
    """下载到临时目录(按id命名)，返回下载的文件路径列表"""
    cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
           "--extractor-args", f"youtube:player_client={client}",
           "-f", "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]"]
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        cmd += ["--ffmpeg-location", ffmpeg]
    cmd += ["--write-subs", "--write-auto-subs", "--sub-langs", "en(-orig)?",
            "--convert-subs", "srt", "--embed-metadata", "--no-warnings", "--no-overwrites",
            "-o", os.path.join(tmpdir, "%(id)s.%(ext)s"), url]
    r = run(cmd, timeout=7200)
    if r.returncode != 0:
        return None
    files = [f for f in os.listdir(tmpdir) if not f.endswith(".part")]
    return files

def main():
    tasks = json.load(open(TASKS, encoding="utf-8"))
    os.makedirs(BASE, exist_ok=True)
    log(f"===== 开始批量下载: {len(tasks)} 个视频 → {BASE} =====")
    done, skipped, failed = 0, 0, 0

    for t in tasks:
        rank = t["rank"]
        cn = t["cn"]
        url = t["url"]
        safe = safe_name(cn)
        d = os.path.join(BASE, f"{rank:02d}-{safe}")
        os.makedirs(d, exist_ok=True)

        if has_video(d):
            log(f"[{rank:02d}] SKIP 已存在: {cn}")
            skipped += 1
            continue

        log(f"[{rank:02d}] 开始: {cn} ({url})")
        tmpdir = os.path.join(d, ".tmp")
        os.makedirs(tmpdir, exist_ok=True)

        # 360p-only 快速摘除: 先查一次最高分辨率, <720 不烧 15 轮探测
        # (2026-08-10 监狱3: probe 全 client 报 format not available 会误判 bot 墙 24 分钟)
        mh = max_height(url)
        if mh is not None and mh < 720:
            log(f"[{rank:02d}] 360p-only(max={mh}p): 摘除 {cn}")
            shutil.rmtree(d, ignore_errors=True)   # 用户偏好: 无法下载的子目录直接删除
            failed += 1
            continue

        # 抗bot: 探测 client → 立即下载; 被拦等90s重试, 最多15轮
        ok = False
        for round_i in range(1, 16):
            client = probe(url)
            if not client:
                log(f"[{rank:02d}] round{round_i}: 全部client被拦, 等待90s")
                time.sleep(90)
                continue
            files = download_one(url, tmpdir, client)
            if files is None:
                if client not in _banned_clients:
                    _banned_clients.append(client)
                log(f"[{rank:02d}] round{round_i}: client={client} 下载失败(已拉黑), 清理残留等90s")
                time.sleep(90)
                continue
            ok = True
            _banned_clients.clear()   # 成功后重置黑名单
            _last_ok_client[0] = client
            log(f"[{rank:02d}] round{round_i}: client={client} 下载成功 {files}")
            break

        if not ok:
            log(f"[{rank:02d}] FAIL: 15轮后仍未成功: {cn}")
            failed += 1
            shutil.rmtree(d, ignore_errors=True)   # 用户偏好: 无法下载的子目录直接删除
            continue

        # 重命名: id.xxx -> NN-中文名.xxx ; id.srt -> NN-中文名.srt
        for f in sorted(os.listdir(tmpdir)):
            if f.endswith(".part"):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in VIDEO_EXT or ext in SUB_EXT:
                newname = f"{rank:02d}-{safe}{ext}"
            else:
                newname = f
            os.replace(os.path.join(tmpdir, f), os.path.join(d, newname))
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
        done += 1
        log(f"[{rank:02d}] DONE: {cn}")

    log(f"===== 完成: 成功{done} 跳过{skipped} 失败{failed} / 共{len(tasks)} =====")

if __name__ == "__main__":
    main()
