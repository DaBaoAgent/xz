#!/usr/bin/env python3
"""批量检查视频清晰度 + 完整性（无需 ffprobe，用 ffmpeg -i 解析 stderr）。

用法:
    python check-resolution.py <视频根目录> [--ffmpeg 路径]

自动探测 ffmpeg：先找 PATH 里的 ffmpeg/剪映 ffmpeg，找不到时报错提示。
注意：剪映 ffmpeg 不认 MSYS 路径，脚本内部用 os.path 传 Windows 原生路径。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

VIDEO_EXTS = {'.webm', '.mp4', '.mkv', '.mov', '.avi'}
MIN_HEIGHT = 720


def find_ffmpeg(custom=None):
    if custom and os.path.isfile(custom):
        return custom
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg:
        return ffmpeg
    # 剪映自带 ffmpeg（常见位置）
    jianying = os.path.expanduser(
        r"~\AppData\Local\JianyingPro\Apps")
    if os.path.isdir(jianying):
        for ver in sorted(os.listdir(jianying), reverse=True):
            exe = os.path.join(jianying, ver, 'ffmpeg.exe')
            if os.path.isfile(exe):
                return exe
    return None


def probe(ffmpeg, path):
    r = subprocess.run([ffmpeg, '-hide_banner', '-i', path],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = r.stderr
    dur_m = re.search(r'Duration:\s*(\d+):(\d+):(\d+)\.\d+', err)
    dur = f"{int(dur_m.group(1))}h{int(dur_m.group(2))}m" if dur_m else "?"
    v = re.search(r'Video:\s*([\w-]+).*?,\s*(\d{2,5})x(\d{2,5})', err)
    codec, w, h = (v.group(1), int(v.group(2)), int(v.group(3))) if v else ("?", "?", "?")
    return codec, w, h, dur


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root', help='视频根目录（每个子目录 = 一部视频）')
    ap.add_argument('--ffmpeg', help='ffmpeg 可执行文件路径（默认自动探测）')
    args = ap.parse_args()

    ffmpeg = find_ffmpeg(args.ffmpeg)
    if not ffmpeg:
        print("错误: 未找到 ffmpeg，请用 --ffmpeg 指定路径", file=sys.stderr)
        sys.exit(1)
    print(f"使用 ffmpeg: {ffmpeg}")

    ok, bad = [], []
    for d in sorted(os.listdir(args.root)):
        dp = os.path.join(args.root, d)
        if not os.path.isdir(dp):
            continue
        if d.startswith('.') or d == '_xz':   # 跳过隐藏目录与 _xz 状态目录
            continue
        vids = [f for f in os.listdir(dp)
                if os.path.splitext(f)[1].lower() in VIDEO_EXTS]
        if not vids:
            bad.append((d, "无视频文件"))
            continue
        codec, w, h, dur = probe(ffmpeg, os.path.join(dp, vids[0]))
        if h == "?" or (isinstance(h, int) and h < MIN_HEIGHT):
            bad.append((d, f"{w}x{h} {codec} {dur}"))
        else:
            ok.append((d, f"{w}x{h} {codec} {dur}"))

    print(f"\n=== 合格 {len(ok)} 部 ===")
    for d, info in ok:
        print(f"  [OK] {d} | {info}")
    print(f"\n=== 低清/异常 {len(bad)} 部 ===")
    for d, info in bad:
        print(f"  [!!] {d} | {info}")
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
