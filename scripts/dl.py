#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dl.py — xz 多引擎下载统一入口：按链接自动选引擎

  python scripts/dl.py "https://www.youtube.com/watch?v=xxx" -d "E:\\油管\\x"
  python scripts/dl.py "https://www.bilibili.com/video/BV1xx" -q 80 -d "E:\\B站"
  python scripts/dl.py "https://xxx/master.m3u8" -d "E:\\流" --engine re
  python scripts/dl.py "https://www.pixiv.net/users/123" -d "E:\\图集" --list
  python scripts/dl.py "magnet:?xt=urn:btih:..." -d "E:\\磁力"

路由表（--engine 可强制覆盖）:
  magnet:            → magnet_download.py（aria2）
  bilibili.com/b23   → bilibili_dl.py（yutto）
  *.m3u8 / *.mpd/.ism→ stream_download.py（N_m3u8DL-RE）
  图集站域名          → gallery_dl.py（gallery-dl）
  其余               → yt-dlp（外挂 aria2c，多分片并发）

--dry-run 只打印最终命令，不发请求。
"""
import argparse
import os
import re
import shutil
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

GALLERY_HOSTS = (
    "pixiv.net", "twitter.com", "x.com", "weibo.com", "reddit.com", "tumblr.com",
    "artstation.com", "danbooru.donmai.us", "gelbooru.com", "safebooru.org",
    "pinterest.", "flickr.com", "deviantart.com", "imgur.com", "mastodon",
)
RE_EXTS = (".m3u8", ".mpd", ".ism")
BILI_BARE = re.compile(r"^(bv[0-9a-z]+|av\d+|ep\d+)$")
LOG_NAMES = {
    "bilibili": "bilibili.log",
    "re": "stream.log",
    "gallery": "gallery.log",
    "ytdlp": "ytdlp.log",
    "magnet": "aria2.log",
}


def _hostname(u):
    if "://" not in u:
        u = "http://" + u
    try:
        return (urlparse(u).hostname or "").lower()
    except ValueError:
        return ""


def _is_gallery_host(host):
    for h in GALLERY_HOSTS:
        if h.endswith("."):
            if host.startswith(h):
                return True
        elif "." not in h:  # mastodon 这类实例域名关键词
            if h in host:
                return True
        elif host == h or host.endswith("." + h):
            return True
    return False


def route(url, engine=None):
    u = url.strip().lower()
    if engine and engine != "auto":
        return engine
    if u.startswith("magnet:"):
        return "magnet"
    if BILI_BARE.match(u):
        return "bilibili"
    path = u.split("?")[0]
    if path.endswith(RE_EXTS):
        return "re"
    host = _hostname(u)
    if host == "bilibili.com" or host.endswith(".bilibili.com") \
            or host == "b23.tv" or host.endswith(".b23.tv"):
        return "bilibili"
    if _is_gallery_host(host):
        return "gallery"
    return "ytdlp"


def out_dir_of(args):
    d = os.path.abspath(args.dir or os.path.join(os.getcwd(), "下载"))
    os.makedirs(d, exist_ok=True)
    return d


BILI_CODES = {"127", "126", "125", "120", "116", "112", "100", "80", "74", "64", "32", "16"}
BILI_HEIGHT = {"4320": "127", "2160": "120", "1080": "80", "720": "64", "480": "32", "360": "16"}


def bili_quality(q):
    """dl.py 的 -q 是高度（1080），yutto 要画质码（80），这里做映射。"""
    q = str(q)
    if q in BILI_CODES:
        return q
    return BILI_HEIGHT.get(q, "80")


def build(engine, url, args, out_dir):
    py = sys.executable
    here = os.path.dirname(os.path.abspath(__file__))

    if engine == "magnet":
        return [py, os.path.join(here, "magnet_download.py"), "add", url, "--dir", out_dir]

    if engine == "bilibili":
        cmd = [py, os.path.join(here, "bilibili_dl.py"), url, "-d", out_dir,
               "-q", bili_quality(args.quality)]
        if args.audio_only:
            cmd.append("--audio-only")
        if args.proxy:
            cmd += ["--proxy", args.proxy]
        return cmd

    if engine == "re":
        cmd = [py, os.path.join(here, "stream_download.py"), url, "--dir", out_dir,
               "--threads", str(args.threads)]
        if args.name:
            cmd += ["--name", args.name]
        if args.proxy:
            cmd += ["--proxy", args.proxy]
        if args.live_limit:
            cmd += ["--live-limit", args.live_limit]
        if args.probe:
            cmd.append("--probe")
        return cmd

    if engine == "gallery":
        cmd = [py, os.path.join(here, "gallery_dl.py"), url, "-d", out_dir]
        if args.list:
            cmd.append("--list")
        if args.range:
            cmd += ["--range", args.range]
        if args.proxy:
            cmd += ["--proxy", args.proxy]
        if args.cookies:
            cmd += ["--cookies", args.cookies]
        return cmd

    # ---- 默认：yt-dlp，外挂 aria2c + 分片并发
    yt = shutil.which("yt-dlp") or "yt-dlp"
    tmpl = (args.name + ".%(ext)s") if args.name else "%(title).100s.%(ext)s"
    cmd = [yt, "--newline", "-P", out_dir, "-o", tmpl,
           "-f", f"bv*[height<={args.quality}]+ba/b[height<={args.quality}]",
           "--merge-output-format", "mp4",
           "--concurrent-fragments", str(args.fragments),
           "--no-playlist"]
    if shutil.which("aria2c"):
        cmd += ["--downloader", "aria2c",
                "--downloader-args", "aria2c:-x16 -s16 -k1M --file-allocation=none"]
    if args.subs:
        cmd += ["--write-subs", "--sub-langs", "en"]
    if args.proxy:
        cmd += ["--proxy", args.proxy]
    cmd.append(url)
    return cmd


def status(args):
    out_dir = out_dir_of(args)
    job = C.load_job(out_dir)
    if not job["tasks"]:
        print(f"{out_dir} 没有任务记录")
        return 1
    print(f"目录: {out_dir}")
    for t in job["tasks"][-10:]:
        alive = C.process_alive(t.get("pid", 0))
        print(f"\n[{t.get('engine')}] {'运行中' if alive else '已退出'}  {t.get('started')}")
        print(f"  URL: {t.get('url', '')[:110]}")
        if t.get("log"):
            for line in C.tail(t["log"], 4):
                print("  | " + line.strip()[:110])
    return 0


def main():
    ap = argparse.ArgumentParser(description="xz 统一下载入口（自动选引擎）")
    ap.add_argument("url", nargs="*", help="一个或多个链接")
    ap.add_argument("-d", "--dir", default=None, help="输出目录（默认 ./下载）")
    ap.add_argument("--engine", default="auto",
                    choices=["auto", "ytdlp", "re", "bilibili", "gallery", "magnet"])
    ap.add_argument("-q", "--quality", default="1080", help="画质上限（yt-dlp 高度）/ B 站画质码，默认 1080")
    ap.add_argument("--name", default=None, help="输出文件名（不含扩展名）")
    ap.add_argument("--fragments", type=int, default=8, help="yt-dlp 分片并发数，默认 8")
    ap.add_argument("--threads", type=int, default=16, help="N_m3u8DL-RE 分片线程数")
    ap.add_argument("--range", default=None, help="gallery-dl 只抓前 N 个，如 1-50")
    ap.add_argument("--cookies", default=None, help="gallery-dl cookies.txt")
    ap.add_argument("--list", action="store_true", help="gallery-dl 只列 URL")
    ap.add_argument("--subs", action="store_true", help="yt-dlp 同时下英文字幕")
    ap.add_argument("--audio-only", action="store_true", help="B 站只下音频")
    ap.add_argument("--live-limit", default=None, help="直播录制时长 HH:MM:SS")
    ap.add_argument("--proxy", default=C.default_proxy(), help="HTTP 代理")
    ap.add_argument("--probe", action="store_true", help="re 引擎：只解析不下载")
    ap.add_argument("--background", action="store_true", help="后台静默运行")
    ap.add_argument("--dry-run", action="store_true", help="只打印路由与命令")
    ap.add_argument("--status", action="store_true", help="查看 --dir 下任务状态")
    args = ap.parse_args()

    if args.status:
        return status(args)

    if not args.url:
        ap.print_help()
        return 2

    out_dir = out_dir_of(args)
    plans = []
    for url in args.url:
        engine = route(url, args.engine)
        cmd = build(engine, url, args, out_dir)
        plans.append((url, engine, cmd))
        print(f"[{engine}] {url[:100]}")
        if args.dry_run or args.background:
            print("  " + " ".join(cmd))

    if args.dry_run:
        return 0

    if args.background:
        argv = [a for a in sys.argv[1:] if a != "--background"]
        launch_log = os.path.join(C.state_dir(out_dir), "dl.log")
        proc = C.spawn_background_self(os.path.abspath(__file__), argv, launch_log)
        job = C.load_job(out_dir)
        started = C.stamp()
        for url, engine, _cmd in plans:
            job["tasks"].append({
                "engine": engine, "pid": proc.pid, "started": started, "url": url,
                "log": os.path.join(C.state_dir(out_dir), LOG_NAMES.get(engine, engine + ".log")),
            })
        C.save_job(out_dir, job)
        print(f"  后台已启动 (pid={proc.pid})，{len(plans)} 个链接，入口日志 {launch_log}")
        return 0

    overall = 0
    for url, engine, cmd in plans:
        log = os.path.join(C.state_dir(out_dir), LOG_NAMES.get(engine, engine + ".log"))
        rc = C.run_stream(cmd, log)
        if rc != 0:
            print(f"  退出码 {rc}，详见 {log}")
            if overall == 0:
                overall = rc
    return overall


if __name__ == "__main__":
    sys.exit(main())
