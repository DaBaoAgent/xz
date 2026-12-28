#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bilibili_dl.py — yutto 封装：B 站投稿/番剧/课程/批量，多轨高清 + 字幕

用法:
  python scripts/bilibili_dl.py "https://www.bilibili.com/video/BV1xx" -q 80 -d "E:\\B站"
  python scripts/bilibili_dl.py "https://www.bilibili.com/bangumi/play/ep12345" -q 127 -d "E:\\B站\\番剧"
  python scripts/bilibili_dl.py "BV1xx" --audio-only -q 30280

登录态（1080P+ / 番剧需要）：环境变量 XZ_BILI_AUTH，或 ~/.xz/secrets.json 里的
  {"bilibili": "SESSDATA=xxx; bili_jct=yyy"}

依赖: uv tool install yutto   （或 pipx install yutto）
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

INSTALL_HINT = "找不到 yutto：uv tool install yutto  （或 pipx install yutto）"


def find_yutto():
    return C.find_tool("yutto", [os.path.expanduser("~/.local/bin/yutto.exe"),
                                 os.path.expanduser("~/.local/bin/yutto")])


def load_auth():
    auth = os.environ.get("XZ_BILI_AUTH")
    if auth:
        return auth
    p = os.path.expanduser("~/.xz/secrets.json")
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                v = json.load(f).get("bilibili")
            if isinstance(v, dict):
                return "; ".join(f"{k}={val}" for k, val in v.items())
            return v
        except (OSError, json.JSONDecodeError):
            return None
    return None


def normalize(url):
    """裸 BV 号补成完整链接；b23.tv 短链原样交给 yutto。"""
    u = url.strip()
    if u[:2].lower() == "bv" or u[:2].lower() == "av" or u.lower().startswith("ep"):
        return f"https://www.bilibili.com/video/{u}"
    return u


def build_cmd(exe, args):
    out_dir = os.path.abspath(args.dir or os.getcwd())
    os.makedirs(out_dir, exist_ok=True)
    cmd = [exe, normalize(args.url), "-d", out_dir, "-q", str(args.quality)]
    if args.audio_quality:
        cmd += ["-aq", str(args.audio_quality)]
    if args.video_only:
        cmd.append("--video-only")
    if args.audio_only:
        cmd.append("--audio-only")
    if args.danmaku_only:
        cmd.append("--danmaku-only")
    elif not args.danmaku:
        cmd.append("--no-danmaku")
    if args.no_subtitle:
        cmd.append("--no-subtitle")
    if args.proxy:
        cmd += ["-x", args.proxy]
    auth = args.auth or load_auth()
    if auth:
        cmd += ["--auth", auth]
    if args.extra:
        cmd += args.extra
    return cmd, out_dir


def main():
    ap = argparse.ArgumentParser(description="yutto 封装（B 站投稿/番剧/课程）")
    ap.add_argument("url", help="视频/番剧链接，或裸 BV/av/ep 号")
    ap.add_argument("-d", "--dir", default=None, help="下载目录")
    ap.add_argument("-q", "--quality", default="80",
                    help="画质码：127=8K 126=杜比 125=HDR 120=4K 116=1080P60 112=1080P+ 80=1080P 64=720P")
    ap.add_argument("-aq", "--audio-quality", default=None, help="音质码：30280=192K 30232=132K 30216=64K")
    ap.add_argument("--video-only", action="store_true")
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--no-danmaku", action="store_true", default=False,
                    help="兼容旧参数：等价于默认行为（不生成弹幕）")
    ap.add_argument("--danmaku", action="store_true", help="生成 ASS 弹幕文件")
    ap.add_argument("--danmaku-only", action="store_true", help="只要弹幕")
    ap.add_argument("--no-subtitle", action="store_true", help="不生成字幕")
    ap.add_argument("--auth", default=None, help="登录 Cookie（默认读 XZ_BILI_AUTH / ~/.xz/secrets.json）")
    ap.add_argument("--proxy", default=C.default_proxy(), help="代理，默认按系统/环境变量探测")
    ap.add_argument("--background", action="store_true", help="后台静默运行")
    args, extra = ap.parse_known_args()
    args.extra = extra

    exe = find_yutto()
    if not exe:
        print(INSTALL_HINT)
        return 2

    cmd, out_dir = build_cmd(exe, args)
    log = os.path.join(C.state_dir(out_dir), "bilibili.log")

    if args.background:
        argv = [a for a in sys.argv[1:] if a != "--background"]
        proc = C.spawn_background_self(os.path.abspath(__file__), argv, log)
        job = C.load_job(out_dir)
        job["tasks"].append({"engine": "bilibili", "pid": proc.pid, "started": C.stamp(),
                             "url": args.url, "log": log})
        C.save_job(out_dir, job)
        print(f"已在后台启动 yutto (pid={proc.pid}) → {out_dir}")
        print(f"日志: {log}")
        return 0

    print("执行: " + " ".join(C.redact_cmd(cmd)))
    return C.run_stream(cmd, log)


if __name__ == "__main__":
    sys.exit(main())
