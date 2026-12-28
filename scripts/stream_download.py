#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stream_download.py — N_m3u8DL-RE 封装：HLS/DASH/ISM 直链、加密流、直播录制

用法:
  # 探测（只解析，不下载）
  python scripts/stream_download.py "<m3u8/mpd 直链>" --probe

  # 下载（默认取最佳视频+音频，混流成 mp4）
  python scripts/stream_download.py "<直链>" --dir "E:\\油管\\新选题3" --name "07-某片" --threads 16

  # AES-128 加密流 + 自定义请求头
  python scripts/stream_download.py "<直链>" --key "KID1:KEY1" --header "Referer: https://x.com/"

  # 直播录 5 分钟
  python scripts/stream_download.py "<直播 m3u8>" --live-limit 00:05:00

依赖: N_m3u8DL-RE（winget install nilaoda.N_m3u8DL-RE）
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

INSTALL_HINT = "找不到 N_m3u8DL-RE：winget install --id nilaoda.N_m3u8DL-RE --exact"


def find_re():
    return C.find_tool("N_m3u8DL-RE",
                       [C.win_pkg("nilaoda.N_m3u8DL-RE*", "N_m3u8DL-RE.exe"),
                        "/usr/local/bin/N_m3u8DL-RE", "/usr/bin/N_m3u8DL-RE"])


def build_cmd(exe, args):
    out_dir = os.path.abspath(args.dir or os.getcwd())
    os.makedirs(out_dir, exist_ok=True)

    cmd = [exe, args.url,
           "--save-dir", out_dir,
           "--tmp-dir", os.path.join(C.state_dir(out_dir), "tmp"),
           "--thread-count", str(args.threads),
           "--no-log"]
    if args.name:
        cmd += ["--save-name", args.name]

    if args.auto_select or not (args.select_video or args.select_audio or args.select_subtitle):
        cmd.append("--auto-select")
    if args.select_video:
        cmd += ["--select-video", args.select_video]
    if args.select_audio:
        cmd += ["--select-audio", args.select_audio]
    if args.select_subtitle:
        cmd += ["--select-subtitle", args.select_subtitle]

    for k in args.key or []:
        cmd += ["--key", k]
    if args.key_file:
        cmd += ["--key-text-file", args.key_file]
    for h in args.header or []:
        cmd += ["--header", h]
    if args.cookies:
        cmd += ["--cookies", args.cookies]
    # N_m3u8DL-RE 没有独立 --proxy 参数，走 HTTP_PROXY/HTTPS_PROXY 环境变量（见 main）
    if args.live_limit:
        cmd += ["--live-record-limit", args.live_limit, "--live-real-time-merge"]
    if args.mux:
        cmd += ["--mux-after-done", f"format={args.mux}"]
    if args.probe:
        cmd += ["--skip-download"]
    return cmd, out_dir


def main():
    ap = argparse.ArgumentParser(description="N_m3u8DL-RE 封装（HLS/DASH/直链/直播）")
    ap.add_argument("url", help="m3u8 / mpd / ism 直链")
    ap.add_argument("--dir", default=None, help="输出目录")
    ap.add_argument("--name", default=None, help="保存文件名（不含扩展名）")
    ap.add_argument("--threads", type=int, default=16, help="分片线程数（默认 16）")
    ap.add_argument("--mux", default="mp4", help="混流容器格式，默认 mp4，设 none 关闭")
    ap.add_argument("--select-video", default=None, help='如 "res=1080" 或 "best"')
    ap.add_argument("--select-audio", default=None, help='如 "lang=en"')
    ap.add_argument("--select-subtitle", default=None, help='如 "all"')
    ap.add_argument("--auto-select", action="store_true", help="自动选最佳轨道")
    ap.add_argument("--key", action="append", help="解密密钥 KID:KEY 或 KEY，可多次")
    ap.add_argument("--key-file", default=None, help="密钥文件")
    ap.add_argument("--header", action="append", help='自定义请求头 "Referer: ..."，可多次')
    ap.add_argument("--cookies", default=None, help="cookies.txt 路径")
    ap.add_argument("--proxy", default=os.environ.get("XZ_PROXY"),
                    help="HTTP 代理（写入 HTTPS_PROXY/HTTP_PROXY 供引擎使用）")
    ap.add_argument("--live-limit", default=None, help="直播录制时长 HH:MM:SS")
    ap.add_argument("--probe", action="store_true", help="只解析不下载")
    ap.add_argument("--background", action="store_true", help="后台静默运行")
    args = ap.parse_args()

    if args.mux and args.mux.lower() == "none":
        args.mux = None

    exe = find_re()
    if not exe:
        print(INSTALL_HINT)
        return 2

    cmd, out_dir = build_cmd(exe, args)
    log = os.path.join(C.state_dir(out_dir), "stream.log")

    if args.background:
        if args.probe:
            print("--probe 请前台运行")
            return 2
        argv = [a for a in sys.argv[1:] if a != "--background"]
        proc = C.spawn_background_self(os.path.abspath(__file__), argv, log)
        job = C.load_job(out_dir)
        job["tasks"].append({"engine": "re", "pid": proc.pid, "started": C.stamp(),
                             "url": args.url, "name": args.name, "log": log})
        C.save_job(out_dir, job)
        print(f"已在后台启动 N_m3u8DL-RE (pid={proc.pid}) → {out_dir}")
        print(f"日志: {log}")
        return 0

    env = dict(os.environ)
    if args.proxy:
        env["HTTP_PROXY"] = env["HTTPS_PROXY"] = args.proxy
    print("执行: " + " ".join(cmd))
    rc = C.run_stream(cmd, log, env=env)
    if rc == 0 and args.probe:
        metas = [p for p in os.listdir(out_dir) if p.endswith(".meta.json")]
        if metas:
            print(f"\n探测结果: {os.path.join(out_dir, metas[-1])}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
