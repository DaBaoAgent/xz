#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""高清强制重下脚本（修复 android 静默降360p 后的重下工具，2026-08 实战）
强制 default client + 高度下限格式串；源无720p+的项跳过并记日志。
用法: 改 BASE/TASKS 后 `python batch_hd_redownload.py`（后台跑,串行,断点续传）。
与 batch_download_robust.py 的区别: 这里格式串带 height>=720 下限(拒绝低清),
probe 也用同一条格式串验证(360p-only 视频会报 Requested format is not available
而被正确跳过,不会假成功)。"""
import os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402
import _batchcommon as B  # noqa: E402

PROXY = C.default_proxy()           # XZ_PROXY → 系统代理 → 本地兜底
BASE = r"D:\新选题4"                      # 改: 目标输出目录
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
LOG = os.path.join(OUT, "download_hd.log")
TASKS = os.path.join(OUT, "tasks.json")   # 改: 任务列表(rank/cn/url)

CLIENTS = ["default", "web_embedded", "tv", "mweb", "web_safari", "ios", "android"]
VIDEO_EXT = B.VIDEO_EXT
SUB_EXT = B.SUB_EXT
FMT_HD = "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]"


def log(msg):
    B.log(LOG, msg)


def safe_name(s):
    return B.safe_name(s)


def has_video(d):
    return B.has_video(d)


def probe_hd(url):
    """探测哪个 client 有 720p+ 格式(带高度下限,拒绝360p假成功)"""
    return B.probe_client(url, PROXY, CLIENTS, FMT_HD, timeout=90)


def download_one(url, tmpdir, client):
    # 注意: timeout 必须足够大(7200s), 慢速出口下1080p长片40-60分钟是常态,
    # 3600s 会 TimeoutExpired 崩溃整批(2026-08 实测)
    cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
           "--extractor-args", f"youtube:player_client={client}",
           "-f", FMT_HD,
           "--write-subs", "--write-auto-subs", "--sub-langs", "en(-orig)?",
           "--convert-subs", "srt", "--embed-metadata", "--no-warnings", "--no-overwrites",
           "-o", os.path.join(tmpdir, "%(id)s.%(ext)s"), url]
    r = B.run(cmd, timeout=7200)
    if r.returncode != 0:
        return None
    files = [f for f in os.listdir(tmpdir) if not f.endswith(".part")]
    if not any(f.lower().endswith(VIDEO_EXT) for f in files):
        return None
    return files


def main():
    tasks = B.load_tasks(TASKS)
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
            log(f"[{rank:02d}] FAIL: 无高清源: {cn} (保留 .part 断点)")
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
