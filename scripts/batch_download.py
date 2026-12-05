#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""批量下载榜单视频：E:\油管\<目录>\NN-中文名\ ← 1080P视频 + en字幕（串行防429）
用法:
  1. 先用 parse_doc() 逻辑把用户编辑过的榜单txt解析成 tasks.json
     （[{rank, cn, url, en}, ...]，rank 不连续 = 用户删掉的条目，不下载）
  2. python batch_download.py
特性:
  - 串行下载（YouTube 并行必 429）
  - 已存在视频自动跳过 → 可断点续跑
  - 字幕用 `en(-orig)?`（同时覆盖手动en+原始自动字幕，避开翻译变体防429）
  - 失败原地重试3次（间隔20-30s），重试前清 .vtt/.srt/.ytdl 残留但保留 .part 续传
  - 下载用 %(id)s 临时名，完成后重命名中文；多 en 字幕变体只保留 sorted 第一个
  - 日志追加 ~/yt-rank/download.log
"""
import json, os, re, subprocess, time

PROXY = "http://127.0.0.1:15715"   # Windows 走代理：端口查注册表 ProxyServer
BASE = r"E:\油管\新选题2"          # 目标根目录（用户放榜单txt的目录）
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
LOG = os.path.join(OUT, "download.log")
TASKS = os.path.join(OUT, "tasks.json")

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

def has_sub(d):
    try:
        return [f for f in os.listdir(d) if f.lower().endswith(SUB_EXT)]
    except FileNotFoundError:
        return []

def run(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def parse_doc(txt_path):
    """解析用户编辑过的榜单txt → tasks。rank 不连续=用户删除，跳过即可。"""
    tasks, cur = [], None
    for ln in open(txt_path, encoding="utf-8"):
        m = re.match(r"【\s*(\d+)】(.+)", ln)
        if m:
            cur = {"rank": int(m.group(1)), "cn": m.group(2).strip(), "url": None, "en": None}
            tasks.append(cur)
            continue
        m = re.match(r"\s*英文原名:\s*(.+)", ln)
        if m and cur:
            cur["en"] = m.group(1).strip()
            continue
        m = re.match(r"\s*链接:\s*(.+)", ln)
        if m and cur:
            cur["url"] = m.group(1).strip()
    ranks = sorted(t["rank"] for t in tasks)
    missing = [r for r in range(ranks[0], ranks[-1] + 1) if r not in ranks]
    if missing:
        log(f"deleted ranks (用户删除，不下载): {missing}")
    bad = [t for t in tasks if not t["url"]]
    assert not bad, f"missing url: {bad}"
    return tasks

def main():
    tasks = json.load(open(TASKS, encoding="utf-8"))
    log(f"===== 开始批量下载: {len(tasks)} 个视频 → {BASE} =====")
    done = skipped = failed = 0
    for t in tasks:
        rank, cn, url = t["rank"], t["cn"], t["url"]
        safe = safe_name(cn)
        d = os.path.join(BASE, f"{rank:02d}-{safe}")
        os.makedirs(d, exist_ok=True)
        if has_video(d):
            log(f"[{rank:02d}] SKIP 已存在: {cn}")
            skipped += 1
            continue
        log(f"[{rank:02d}] 开始下载: {cn} ({url})")
        cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
               "-f", "bv*[height<=1080]+ba/b[height<=1080]",
               "--write-subs", "--write-auto-subs", "--sub-langs", "en(-orig)?",
               "--convert-subs", "srt", "--embed-metadata",
               "-o", os.path.join(d, "%(id)s.%(ext)s"),
               "--no-warnings", url]
        r = None
        last_err = ""
        for attempt in range(1, 4):  # 最多3次尝试
            try:
                r = run(cmd)
            except Exception as e:
                last_err = str(e)
                log(f"[{rank:02d}] retry{attempt} 异常: {e}")
                time.sleep(20)
                continue
            if r.returncode == 0:
                break
            last_err = (r.stderr or "")[-300:].replace("\n", " ")
            log(f"[{rank:02d}] retry{attempt} 失败(rc={r.returncode}): {last_err}")
            # 清理字幕/临时残留（保留视频 .part 供yt-dlp续传）
            for f in os.listdir(d):
                if f.lower().endswith((".vtt", ".srt", ".ytdl")):
                    try:
                        os.remove(os.path.join(d, f))
                    except OSError:
                        pass
            time.sleep(30)
        if r is None or r.returncode != 0:
            log(f"[{rank:02d}] FAIL 最终失败: {last_err}")
            failed += 1
            continue
        # 重命名中文；多字幕变体只保留 sorted 第一个
        files = os.listdir(d)
        srt_files = sorted(f for f in files if f.lower().endswith(SUB_EXT))
        renamed_video = renamed_sub = False
        for f in files:
            src = os.path.join(d, f)
            if f.lower().endswith(VIDEO_EXT) and not f.startswith("."):
                dst = os.path.join(d, safe + os.path.splitext(f)[1])
                if f != os.path.basename(dst):
                    os.replace(src, dst)
                renamed_video = True
            elif f.lower().endswith(SUB_EXT):
                if srt_files and f == srt_files[0]:
                    dst = os.path.join(d, safe + ".srt")
                    if f != os.path.basename(dst):
                        os.replace(src, dst)
                    renamed_sub = True
                else:
                    os.remove(src)
        subs = "有字幕" if (renamed_sub or has_sub(d)) else "无字幕"
        log(f"[{rank:02d}] DONE 完成: {cn} | 视频:{renamed_video} 字幕:{subs}")
        done += 1
    log(f"===== 全部结束: 完成={done} 跳过={skipped} 失败={failed} =====")

if __name__ == "__main__":
    main()
