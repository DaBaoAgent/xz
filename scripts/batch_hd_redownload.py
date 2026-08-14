#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""高清强制重下脚本（修复 android 静默降360p 后的重下工具，2026-08 实战）
强制 default client + 高度下限格式串；源无720p+的项跳过并记日志。
用法: 改 BASE/TASKS 后 `python batch_hd_redownload.py`（后台跑,串行,断点续传）。
与 batch_download_robust.py 的区别: 这里格式串带 height>=720 下限(拒绝低清),
probe 也用同一条格式串验证(360p-only 视频会报 Requested format is not available
而被正确跳过,不会假成功)。"""
import json, os, re, subprocess, time

PROXY = "http://127.0.0.1:15715"
BASE = r"D:\新选题4"                      # 改: 目标输出目录
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
LOG = os.path.join(OUT, "download_hd.log")
TASKS = os.path.join(OUT, "tasks.json")   # 改: 任务列表(rank/cn/url)

CLIENTS = ["default", "web_embedded", "tv", "mweb", "web_safari", "ios", "android"]
VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov")
SUB_EXT = (".srt",)
FMT_HD = "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]"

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

def run(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def probe_hd(url):
    """探测哪个 client 有 720p+ 格式(带高度下限,拒绝360p假成功)"""
    for c in CLIENTS:
        cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
               "--extractor-args", f"youtube:player_client={c}",
               "-f", FMT_HD, "--skip-download", "--print", "%(format_id)s", url]
        r = run(cmd, timeout=90)
        out = (r.stdout + r.stderr)
        if ("Sign in to confirm" in out or "Video unavailable" in out
                or "Requested format is not available" in out
                or "drm protected" in out.lower()
                or "not made this video available" in out):
            continue
        if r.returncode == 0 and r.stdout.strip():
            return c
    return None

def download_one(url, tmpdir, client):
    # 注意: timeout 必须足够大(7200s), 慢速出口下1080p长片40-60分钟是常态,
    # 3600s 会 TimeoutExpired 崩溃整批(2026-08 实测)
    cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
           "--extractor-args", f"youtube:player_client={client}",
           "-f", FMT_HD,
           "--write-subs", "--write-auto-subs", "--sub-langs", "en(-orig)?",
           "--convert-subs", "srt", "--embed-metadata", "--no-warnings", "--no-overwrites",
           "-o", os.path.join(tmpdir, "%(id)s.%(ext)s"), url]
    r = run(cmd, timeout=7200)
    if r.returncode != 0:
        return None
    return [f for f in os.listdir(tmpdir) if not f.endswith(".part")]

def main():
    tasks = json.load(open(TASKS, encoding="utf-8"))
    os.makedirs(BASE, exist_ok=True)
    log(f"===== 高清重下开始: {len(tasks)} 个 → {BASE} (强制>=720p) =====")
    done = skipped = lowres = 0

    for t in tasks:
        rank, cn, url = t["rank"], t["cn"], t["url"]
        safe = safe_name(cn)
        d = os.path.join(BASE, f"{rank:02d}-{safe}")
        os.makedirs(d, exist_ok=True)
        if has_video(d):
            log(f"[{rank:02d}] SKIP 已存在: {cn}")
            skipped += 1
            continue
        log(f"[{rank:02d}] 开始: {cn}")
        tmpdir = os.path.join(d, ".tmp")
        os.makedirs(tmpdir, exist_ok=True)
        ok = False
        for round_i in range(1, 13):
            client = probe_hd(url)
            if not client:
                log(f"[{rank:02d}] round{round_i}: 无720p+格式(可能仅低清源), 等待60s")
                time.sleep(60)
                continue
            files = download_one(url, tmpdir, client)
            if files is None:
                log(f"[{rank:02d}] round{round_i}: client={client} 下载失败, 等待60s")
                time.sleep(60)
                continue
            ok = True
            log(f"[{rank:02d}] round{round_i}: client={client} 高清下载成功 {files}")
            break
        if not ok:
            log(f"[{rank:02d}] FAIL: 无高清源: {cn}")
            lowres += 1
            continue
        for f in sorted(os.listdir(tmpdir)):
            if f.endswith(".part"):
                continue
            ext = os.path.splitext(f)[1].lower()
            newname = f"{rank:02d}-{safe}{ext}" if ext in VIDEO_EXT + SUB_EXT else f
            os.replace(os.path.join(tmpdir, f), os.path.join(d, newname))
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
        done += 1
        log(f"[{rank:02d}] DONE: {cn}")

    log(f"===== 完成: 高清{done} 跳过{skipped} 无高清源{lowres} / 共{len(tasks)} =====")

if __name__ == "__main__":
    main()
