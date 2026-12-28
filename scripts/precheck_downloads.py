#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""长批量开工前真实下载预检：按结果分类 ok/region/dead/403/err
2026-08 新选题51-100 实战验证。

用法：改 TASKS 路径后运行，输出每视频分类 + 汇总，结果存 precheck.json。
关键教训：
  - 超时(仍在下载)= OK，不是失败！实测 95-99 曾被误判 err，实际全都能下（只是慢）
  - 只有"提前退出且带 403"才是真失败
  - 预检会漏报：某视频预检 ok 但正式下仍 403（CDN 波动），保留下载脚本重试兜底
  - region = 地区锁（换对应国家 IP 可补，记入 blocked_list）
  - dead = Video unavailable（换2-3个client确认后判死）
"""
import json, os, shutil, subprocess, sys, tempfile, time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

PROXY = C.default_proxy()
OUT = os.path.join(os.path.expanduser("~"), "yt-rank")
TASKS = os.path.join(OUT, "tasks51-100.json")   # 改为你的 tasks 文件
CLIENTS = ["default", "android"]


def test_download(url, tmpdir):
    """实际下载12秒，检查是否真的能取流"""
    last_status, last_client = "403", None
    for c in CLIENTS:
        cmd = ["yt-dlp", "--js-runtimes", "node", "--proxy", PROXY,
               "--extractor-args", f"youtube:player_client={c}",
               "-f", "bv*[height<=720]+ba/b[height<=720]",
               "--no-warnings", "--newline",
               "-o", os.path.join(tmpdir, f"dl_test_{c}.%(ext)s"), url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
        except subprocess.TimeoutExpired:
            return "ok", c   # 12秒还在下载 = 真能取流（关键！超时≠失败）
        out = r.stdout + r.stderr
        if r.returncode == 0:
            return "ok", c
        if "not made this video available" in out:
            return "region", c
        if "Video unavailable" in out:
            return "dead", c
        # 403 或其他错误都继续试下一个 client，最后回报
        last_status, last_client = ("403" if "403" in out else "err"), c
    return last_status, last_client


def main():
    with open(TASKS, encoding="utf-8") as f:
        tasks = json.load(f)
    tmpdir = tempfile.mkdtemp(prefix="dl_test_")
    try:
        results = {}
        for t in tasks:
            status, client = test_download(t["url"], tmpdir)
            results[t["rank"]] = {"status": status, "client": client}
            print(f"{t['rank']:3d} | {status:6s} | {client or '':10s} | {t['cn'][:28]}", flush=True)
            time.sleep(0.3)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    with open(os.path.join(OUT, "precheck.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)

    print("\n=== 汇总 ===", flush=True)
    print(Counter(v["status"] for v in results.values()))


if __name__ == "__main__":
    main()
