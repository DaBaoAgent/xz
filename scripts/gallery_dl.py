#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gallery_dl.py — gallery-dl 封装：图集/图文站批量抓取（Pixiv / X / 微博 / Reddit ...）

用法:
  # 先看会抓哪些文件（不下载）
  python scripts/gallery_dl.py "https://www.pixiv.net/users/12345" --list

  # 抓取（默认写 <dir>/<站点>/<作者>/ 结构，带 sqlite 去重）
  python scripts/gallery_dl.py "https://x.com/xxx/media" -d "E:\\图集\\某号" --range 1-50

  # 用浏览器导出的 cookies
  python scripts/gallery_dl.py "<URL>" -d "E:\\图集" --cookies cookies.txt

去重：<dir>/_xz/archive.sqlite3，同一 URL 抓过就不会重复下。
依赖: winget install mikf.gallery-dl
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

INSTALL_HINT = "找不到 gallery-dl：winget install --id mikf.gallery-dl --exact"


def find_gdl():
    return C.find_tool("gallery-dl",
                       [C.win_pkg("mikf.gallery-dl*", "gallery-dl.exe"),
                        "/usr/local/bin/gallery-dl", "/usr/bin/gallery-dl"])


def ensure_config(st):
    """受控配置：重试/超时/请求间隔，避免封号节奏过快。"""
    conf = os.path.join(st, "gallery-dl.conf")
    data = {
        "extractor": {
            "retries": 3,
            "timeout": 30,
            "sleep-request": [1.0, 3.0],
            "skip": True,
        },
        "downloader": {
            "retries": 3,
            "timeout": 30,
            "part": False,
        },
    }
    with open(conf, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return conf


def build_cmd(exe, args):
    out_dir = os.path.abspath(args.dir or os.getcwd())
    os.makedirs(out_dir, exist_ok=True)
    st = C.state_dir(out_dir)
    conf = ensure_config(st)
    archive = os.path.join(st, "archive.sqlite3")

    cmd = [exe, "--config", conf, "--download-archive", archive, "-d", out_dir]
    if args.list:
        cmd.append("-g")
    if args.simulate:
        cmd.append("--simulate")
    if args.range:
        cmd += ["--range", args.range]
    if args.cookies:
        cmd += ["--cookies", args.cookies]
    if args.proxy:
        cmd += ["--proxy", args.proxy]
    if args.filter:
        cmd += ["--filter", args.filter]
    if args.quiet:
        cmd.append("-q")
    cmd.append(args.url)
    return cmd, out_dir


def main():
    ap = argparse.ArgumentParser(description="gallery-dl 封装（图集/图文站）")
    ap.add_argument("url", help="图集页 / 用户主页 / 话题页")
    ap.add_argument("-d", "--dir", default=None, help="输出目录")
    ap.add_argument("--range", default=None, help="只抓前 N 个，如 1-50 或 1,3,5")
    ap.add_argument("--cookies", default=None, help="Netscape 格式 cookies.txt")
    ap.add_argument("--proxy", default=os.environ.get("XZ_PROXY"), help="HTTP 代理")
    ap.add_argument("--filter", default=None, help="gallery-dl --filter 表达式")
    ap.add_argument("--list", action="store_true", help="只列 URL，不下载")
    ap.add_argument("--simulate", action="store_true", help="模拟运行，打印目标路径")
    ap.add_argument("-q", "--quiet", action="store_true", help="安静模式")
    ap.add_argument("--background", action="store_true", help="后台静默运行")
    args = ap.parse_args()

    exe = find_gdl()
    if not exe:
        print(INSTALL_HINT)
        return 2

    cmd, out_dir = build_cmd(exe, args)
    log = os.path.join(C.state_dir(out_dir), "gallery.log")

    if args.background and not (args.list or args.simulate):
        argv = [a for a in sys.argv[1:] if a != "--background"]
        proc = C.spawn_background_self(os.path.abspath(__file__), argv, log)
        job = C.load_job(out_dir)
        job["tasks"].append({"engine": "gallery", "pid": proc.pid, "started": C.stamp(),
                             "url": args.url, "log": log})
        C.save_job(out_dir, job)
        print(f"已在后台启动 gallery-dl (pid={proc.pid}) → {out_dir}")
        print(f"日志: {log}")
        return 0

    print("执行: " + " ".join(cmd))
    return C.run_stream(cmd, log)


if __name__ == "__main__":
    sys.exit(main())
