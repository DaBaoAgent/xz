#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_batchcommon.py — batch_download*.py 共用的工具函数（非独立脚本）"""
import json
import os
import re
import shutil
import subprocess
import time

VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov")
SUB_EXT = (".srt",)
# 探测输出里出现这些特征串即说明当前 client 不可用，换下一个
BLOCK_HINTS = (
    "Sign in to confirm",
    "Video unavailable",
    "Requested format is not available",
    "drm protected",
    "not made this video available",
    "has been skipped as they are missing a URL",
    "has been skipped as they are DRM protected",
)


def log(log_path, msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with open(log_path, "a", encoding="utf-8") as f:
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


def has_sub(d):
    try:
        return [f for f in os.listdir(d) if f.lower().endswith(SUB_EXT)]
    except FileNotFoundError:
        return []


def run(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def load_tasks(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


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


def is_blocked(out):
    low = out.lower()
    return any(hint.lower() in low for hint in BLOCK_HINTS)


def probe_client(url, proxy, clients, fmt, timeout=180):
    """按顺序探测可用 client（带格式验证，防 SABR/DRM/地区限制假成功）"""
    for c in clients:
        cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", proxy,
               "--extractor-args", f"youtube:player_client={c}",
               "-f", fmt, "--skip-download", "--print", "%(format_id)s", url]
        r = run(cmd, timeout=timeout)
        out = (r.stdout or "") + (r.stderr or "")
        if is_blocked(out):
            continue
        if r.returncode == 0 and (r.stdout or "").strip():
            return c
    return None


def cleanup_failed_dir(d, tmpdir):
    """失败时保留断点(.part/.ytdl)，只删空目录。"""
    for path in (tmpdir, d):
        try:
            os.rmdir(path)
        except OSError:
            pass
