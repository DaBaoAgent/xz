#!/usr/bin/env python3
"""代理出口测速：验证出口IP + 测 Google 带宽 + 测真实 googlevideo 直链（按 client 对比）。

用法:
    python proxy-speedtest.py [--proxy http://127.0.0.1:15715] [--video-url <YT视频URL>]

步骤:
1. ipinfo.io 验证出口 country/city/ISP（确认节点真切了）
2. 下载 dl.google.com Chrome 安装包 15 秒测带宽（用 Python urllib，不用 curl——
   本机 curl 大文件测速异常返回 0 B/s / exit 23）
3. 传 --video-url 时：yt-dlp -g 拿真实 googlevideo 直链，分别测默认 client 和
   android client 的节点速度（googlevideo 按 client 分配 CDN 节点，快慢天差地别）
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

CHROME_URL = "https://dl.google.com/chrome/install/standalonesetup64.exe"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "Chrome/126.0 Safari/537.36")


def build_opener(proxy):
    if proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler(
            {"http": proxy, "https": proxy}))
    return urllib.request.build_opener()


def speed(op, url, label, dl_limit=15):
    t0 = time.time()
    total = 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with op.open(req, timeout=45) as r:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if time.time() - t0 > dl_limit:
                    break
        dt = time.time() - t0
        print(f"{label}: {total/1e6:.1f} MB / {dt:.1f}s = {total*8/dt/1e6:.0f} Mbps")
        return total * 8 / dt / 1e6
    except Exception as e:
        print(f"{label}: FAIL {e}")
        return 0


def get_googlevideo_url(proxy, video_url, client=None):
    cmd = ["yt-dlp", "--proxy", proxy, "--js-runtimes", "node", "-g",
           "-f", "bv*[height<=1080]", video_url]
    if client:
        cmd.insert(1, "--extractor-args")
        cmd.insert(2, f"youtube:player_client={client}")
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    lines = [l for l in out.stdout.strip().splitlines() if "googlevideo" in l]
    return lines[0] if lines else None


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--proxy", default=C.default_proxy(), help="代理地址")
    ap.add_argument("--video-url", help="YouTube 视频 URL，提供则测真实 googlevideo 直链")
    args = ap.parse_args()

    op = build_opener(args.proxy)

    # 1. 出口验证
    try:
        with op.open(urllib.request.Request("https://ipinfo.io/json",
                                            headers={"User-Agent": "curl/8"}), timeout=20) as r:
            d = json.loads(r.read())
            print(f"出口: {d.get('ip')} | {d.get('country')} {d.get('city')} | {d.get('org')}")
    except Exception as e:
        print(f"ipinfo: FAIL {e}")

    # 2. Google 带宽
    speed(op, CHROME_URL, "dl.google.com")

    # 3. 真实 YT 场景（默认 vs android client）
    if args.video_url:
        for client in [None, "android", "web"]:
            url = get_googlevideo_url(args.proxy, args.video_url, client)
            if url:
                host = re.sub(r"^https?://([^/]+).*", r"\1", url)
                label = f"googlevideo [{client or 'default'}] {host}"
                speed(op, url, label, dl_limit=10)
            else:
                print(f"googlevideo [{client or 'default'}]: 拿不到直链")


if __name__ == "__main__":
    main()
