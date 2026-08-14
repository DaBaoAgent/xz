#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""YouTube 纪录片榜单生成流水线（Ranking Mode，不下载）。

用法:
    python youtube_rank.py "full documentary history" "war history documentary" ...

流程:
    Phase 1  多关键词 ytsearch30 合并去重
    Phase 2  筛 duration >= 1800s (30分钟)
    Phase 3  播放量前 TOP_CHECK 个并行探测 1080p 可用性
    Phase 4  输出 topN.json —— 由 LLM 对照已下载目录人工排除后生成中文榜单 txt

产物(~/yt-rank/):
    candidates.json  全部时长合格候选 (含 view_count/description)
    top1080.json     1080p 可用候选 (按播放量降序)
    topN.json        前 N 名 (未排除已下载)

前置:
    - yt-dlp 2026+ (flat-playlist dump-json 自带 view_count/description)
    - node (--js-runtimes node 防403)
    - 系统代理: Windows 注册表 HKCU\...\Internet Settings\ProxyServer
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

PROXY = os.environ.get("YT_PROXY", "http://127.0.0.1:15715")  # 按本机代理改
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
MIN_DUR = 1800       # 30分钟
TOP_CHECK = 80       # 探测1080p的播放量前N个(留余量)
FINAL_N = 50         # 榜单条数


def run(cmd, timeout=180):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def search(query, n=30):
    r = run(["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
             "--flat-playlist", "--dump-json", "--no-warnings",
             f"ytsearch{n}:{query}"])
    items = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("id"):
            items.append(d)
    print(f"  [{query}] -> {len(items)}", flush=True)
    return items


def check_height(v):
    """探测视频实际可选最高高度。返回 (video, height, err)。"""
    r = run(["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
             "--skip-download", "--no-warnings",
             "-f", "bv*[height<=1080]+ba/b[height<=1080]",
             "--print", "%(id)s|%(height)s", v["url"]], timeout=120)
    out = (r.stdout or "").strip()
    if "|" in out:
        vid, h = out.split("|", 1)
        h = h.strip()
        return v, (int(h) if h.isdigit() else 0), ""
    return v, 0, (r.stderr or "")[-200:]


def main():
    os.makedirs(OUT, exist_ok=True)
    queries = sys.argv[1:] or [
        "full documentary history",
        "documentary war history",
        "prison documentary",
        "ancient civilization documentary",
        "wildlife nature documentary full",
        "shipwreck documentary",
        "megaproject engineering documentary",
        "battle documentary",
        "archaeology documentary",
        "disaster documentary history",
    ]

    # Phase 1: 搜索合并去重
    merged = {}
    for q in queries:
        try:
            for d in search(q):
                merged[d["id"]] = {
                    "id": d["id"],
                    "title": d.get("title", ""),
                    "duration": d.get("duration") or 0,
                    "view_count": d.get("view_count"),
                    "description": d.get("description"),
                    "channel": d.get("channel") or d.get("uploader", ""),
                    "url": f"https://www.youtube.com/watch?v={d['id']}",
                }
        except Exception as e:
            print(f"  [ERR] {q}: {e}", flush=True)
        time.sleep(1)

    # Phase 2: 筛时长
    cands = [v for v in merged.values() if (v["duration"] or 0) >= MIN_DUR]
    cands.sort(key=lambda v: -(v["view_count"] or 0))
    print(f"\nTotal unique: {len(merged)} | duration>=30min: {len(cands)}", flush=True)
    with open(os.path.join(OUT, "candidates.json"), "w", encoding="utf-8") as f:
        json.dump(cands, f, ensure_ascii=False, indent=1)

    # Phase 3: 并行探测1080p
    top = cands[:TOP_CHECK]
    results = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(check_height, v): v for v in top}
        for i, fut in enumerate(as_completed(futs), 1):
            v, h, err = fut.result()
            results.append((v, h, err))
            if i % 10 == 0:
                print(f"  ...{i}/{len(top)}", flush=True)

    ok = [(v, h) for v, h, _ in results if h >= 1080]
    ok.sort(key=lambda r: -(r[0]["view_count"] or 0))
    print(f"\n1080p available: {len(ok)} / {len(results)}", flush=True)
    with open(os.path.join(OUT, "top1080.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=1)

    # Phase 4: 前N名(未排除已下载) —— 供LLM对照已下载目录人工去重
    final = [v for v, _ in ok[:FINAL_N]]
    with open(os.path.join(OUT, "topN.json"), "w", encoding="utf-8") as f:
        json.dump(final, f, ensure_ascii=False, indent=1)
    print(f"\nTop {len(final)} saved -> {OUT}/topN.json (人工排除已下载后再生成榜单)", flush=True)
    for i, v in enumerate(final, 1):
        print(f"{i:>2} {v['view_count']:>10,} {v['duration']//60:>4}m {v['title'][:60]}")


if __name__ == "__main__":
    main()
