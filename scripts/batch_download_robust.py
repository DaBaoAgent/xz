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
import os, re, shutil, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402
import _batchcommon as B  # noqa: E402

PROXY = C.default_proxy()           # XZ_PROXY → 系统代理 → 本地兜底
BASE = r"D:\新选题50-100"          # 目标根目录
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
LOG = os.path.join(OUT, "download51-100.log")
TASKS = os.path.join(OUT, "tasks51-100.json")

CLIENTS = ["default", "android", "web_embedded", "tv", "mweb", "web_safari", "ios", "android_vr"]
_last_ok_client = [None]   # 缓存最近成功的 client，优先尝试
_banned_clients = []       # 本轮已下载失败的 client（临时黑名单）
VIDEO_EXT = B.VIDEO_EXT
SUB_EXT = B.SUB_EXT
FMT = "bv*[height>=720][height<=1080]+ba/b[height>=720][height<=1080]"


def log(msg):
    B.log(LOG, msg)


def safe_name(s):
    return B.safe_name(s)


def has_video(d):
    return B.has_video(d)


def find_ffmpeg():
    return B.find_ffmpeg()


def max_height(url):
    """--list-formats 拿最高分辨率。返回 int 或 None(解析失败)。
    2026-08-10 监狱3批次: probe 对 360p-only 视频全 client 报
    'Requested format is not available' → 误判 bot 墙烧 15轮×90s=24分钟。
    入队前先查一次 max_height, <720 直接摘除, 不烧轮次。"""
    cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
           "--list-formats", url]
    try:
        r = B.run(cmd, timeout=120)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    # yt-dlp 格式表分辨率列是 1920x1080，不是 1080p；取 WxH 的高
    heights = [int(h) for w, h in re.findall(r"\b(\d{3,4})x(\d{3,4})\b", r.stdout)]
    return max(heights) if heights else None


def probe(url):
    """探测可用 client：验证 1080p 格式真实可取（防 SABR/DRM/地区限制假成功）"""
    order = [c for c in CLIENTS if c not in _banned_clients]
    if not order:
        order = CLIENTS
    if _last_ok_client[0] and _last_ok_client[0] in order:
        order = [_last_ok_client[0]] + [c for c in order if c != _last_ok_client[0]]
    return B.probe_client(url, PROXY, order, FMT, timeout=180)


def download_one(url, tmpdir, client):
    """下载到临时目录(按id命名)，返回下载的文件路径列表；未产出视频视为失败"""
    cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
           "--extractor-args", f"youtube:player_client={client}",
           "-f", FMT]
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        cmd += ["--ffmpeg-location", ffmpeg]
    cmd += ["--write-subs", "--write-auto-subs", "--sub-langs", "en(-orig)?",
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
            log(f"[{rank:02d}] FAIL: 15轮后仍未成功: {cn} (保留 .part 断点)")
            failed += 1
            B.cleanup_failed_dir(d, tmpdir)   # 保留 .part 断点，只删空目录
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
