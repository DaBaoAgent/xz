#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全品类二创选题调研 - Phase 1: 主题矩阵搜索（flat-playlist 直接带 view_count）

用法: python topic_search.py [输出目录]   （默认 ~/topic_out，不写进仓库）
产出: <输出目录>/raw.json  (每行一条: id/views/duration/channel/title/topic)
       <输出目录>/search.log
2026-08-07 实测: yt-dlp 2026.07.04 flat-playlist 直接返回 view_count/duration/channel;
upload_date 不返回(None)。20 查询约 4 分钟，后台跑 + notify_on_complete。
"""
import subprocess, json, time, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

QUERIES = {
    "历史战争": ["war documentary full", "history documentary full"],
    "犯罪悬案": ["true crime documentary", "unsolved mystery documentary"],
    "科普知识": ["science documentary full", "how it works documentary"],
    "AI科技":   ["AI documentary 2026", "future technology documentary"],
    "商业财富": ["business documentary", "money documentary how rich"],
    "自然动物": ["wildlife documentary 4k", "animal attack documentary"],
    "灾难事故": ["disaster documentary", "plane crash investigation documentary"],
    "奇闻秘境": ["abandoned places documentary", "mysterious places documentary"],
    "黑帮人物": ["mafia documentary", "famous criminal biography documentary"],
    "太空宇宙": ["space documentary 2026", "universe documentary"],
}


def log(log_path, msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.expanduser("~"), "topic_out")
    os.makedirs(out, exist_ok=True)
    log_path = os.path.join(out, "search.log")
    proxy = C.default_proxy()
    kwargs = {"creationflags": 0x08000000} if os.name == "nt" else {}  # CREATE_NO_WINDOW
    raw = []
    for topic, qs in QUERIES.items():
        for q in qs:
            log(log_path, f"搜索 [{topic}] {q}")
            cmd = ["yt-dlp", "--proxy", proxy, "--js-runtimes", "node",
                   "--flat-playlist", "--no-warnings",
                   "--print", "%(id)s\t%(view_count)s\t%(duration)s\t%(channel)s\t%(title)s",
                   f"ytsearch30:{q}"]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=180, **kwargs)
                for line in r.stdout.splitlines():
                    parts = line.split("\t")
                    if len(parts) >= 5 and parts[0]:
                        raw.append({
                            "id": parts[0],
                            "views": int(parts[1]) if parts[1] not in ("", "NA") else 0,
                            "duration": int(parts[2]) if parts[2] not in ("", "NA") else 0,
                            "channel": parts[3],
                            "title": parts[4],
                            "topic": topic,
                        })
                log(log_path, f"  -> {len(r.stdout.splitlines())} 条")
            except Exception as e:
                log(log_path, f"  ERROR: {e}")
            time.sleep(2)

    with open(os.path.join(out, "raw.json"), "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=1)
    log(log_path, f"===== 搜索完成: {len(raw)} 条 -> {out}/raw.json =====")


if __name__ == "__main__":
    main()
