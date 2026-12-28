#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""批量下载榜单视频：E:\油管\<目录>\NN-中文名\ ← 1080P视频 + en字幕（串行防429）
用法:
  1. 先用 parse_doc() 逻辑把用户编辑过的榜单txt解析成 tasks.json
     （[{rank, cn, url, en}, ...]，rank 不连续 = 用户删掉的条目，不下载）
  2. python batch_download.py
     python batch_download.py --parse <榜单.txt>   # 直接解析并写 tasks.json 后下载
特性:
  - 串行下载（YouTube 并行必 429）
  - 已存在视频自动跳过 → 可断点续跑
  - 字幕用 `en(-orig)?`（同时覆盖手动en+原始自动字幕，避开翻译变体防429）
  - 失败原地重试3次（间隔20-30s），重试前清 .vtt/.srt/.ytdl 残留但保留 .part 续传
  - 下载用 %(id)s 临时名，完成后重命名中文；多 en 字幕变体只保留 sorted 第一个
  - 日志追加 ~/yt-rank/download.log
"""
import argparse, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402
import _batchcommon as B  # noqa: E402

PROXY = C.default_proxy()           # XZ_PROXY → 系统代理 → 本地兜底
BASE = r"E:\油管\新选题2"          # 目标根目录（用户放榜单txt的目录）
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
LOG = os.path.join(OUT, "download.log")
TASKS = os.path.join(OUT, "tasks.json")

VIDEO_EXT = B.VIDEO_EXT
SUB_EXT = B.SUB_EXT


def log(msg):
    B.log(LOG, msg)


def safe_name(s):
    return B.safe_name(s)


def has_video(d):
    return B.has_video(d)


def has_sub(d):
    return B.has_sub(d)


def run(cmd, timeout=None):
    return B.run(cmd, timeout=timeout)


def parse_doc(txt_path):
    """解析用户编辑过的榜单txt → tasks。rank 不连续=用户删除，跳过即可。"""
    tasks, cur = [], None
    with open(txt_path, encoding="utf-8") as f:
        for ln in f:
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
    if not tasks:
        raise SystemExit(f"未在 {txt_path} 中解析到任何条目")
    ranks = sorted(t["rank"] for t in tasks)
    missing = [r for r in range(ranks[0], ranks[-1] + 1) if r not in ranks]
    if missing:
        log(f"deleted ranks (用户删除，不下载): {missing}")
    bad = [t for t in tasks if not t["url"]]
    if bad:
        raise SystemExit(f"missing url: {bad}")
    return tasks


def main():
    ap = argparse.ArgumentParser(description="批量下载榜单视频")
    ap.add_argument("--parse", metavar="TXT", help="解析榜单 txt 并写入 tasks.json 后再下载")
    args = ap.parse_args()
    if args.parse:
        tasks = parse_doc(args.parse)
        with open(TASKS, "w", encoding="utf-8") as f:
            json.dump(tasks, f, ensure_ascii=False, indent=1)
        log(f"已解析 {len(tasks)} 条 -> {TASKS}")
    else:
        tasks = B.load_tasks(TASKS)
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
