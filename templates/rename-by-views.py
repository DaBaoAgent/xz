#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量下载视频重命名模板（用户命名规范，2026-08 确认）：
   下载目录平铺文件：<id>.<ext>  →  NN-中文标题-XX万播放.<ext>
   规范：NN = 按播放量降序两位编号(01=最高)；中文标题(品牌/型号名保留英文)；
         播放量放文件名末尾，一位小数万数(181.9万 / 84.1万 / 6.1万)。
   用法：填好 BASE 与 VIDEOS 后运行，自动重命名 + 生成清单.txt。
"""
import os, glob, re

BASE = r"D:\pride"                 # 下载目录
OUT_DOC = "清单.txt"               # 生成的清单文件名
URL_PREFIX = "https://www.youtube.com/watch?v="

# id: (排名, 播放量, 中文标题)  —— 排名=按播放量降序的编号(01起)
VIDEOS = {
    # "MA2zd1-mKws": (1, 1819452, "Jazzy Carbon 27X 折叠电动轮椅评测"),
}

def wan(v):
    """1819452 -> 181.9万；840870 -> 84.1万；60925 -> 6.1万"""
    s = f"{v / 10000:.1f}".rstrip("0").rstrip(".")
    return f"{s}万"

def safe_name(s):
    """去掉 Windows 文件名非法字符，空标题兜底"""
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', s).strip()
    return s.rstrip(". ") or "untitled"

def main():
    files = (glob.glob(os.path.join(BASE, "*.mp4")) +
             glob.glob(os.path.join(BASE, "*.mkv")) +
             glob.glob(os.path.join(BASE, "*.webm")))
    rows = []
    for f in files:
        name = os.path.basename(f)
        m = re.match(r"^([\w-]+)\.(mp4|mkv|webm)$", name)
        if not m:
            print("SKIP(no id match):", name); continue
        vid, ext = m.group(1), m.group(2)
        if vid not in VIDEOS:
            print("SKIP(no mapping):", name); continue
        rank, views, title = VIDEOS[vid]
        new = f"{rank:02d}-{safe_name(title)}-{wan(views)}播放.{ext}"
        dst = os.path.join(BASE, new)
        if new != name:
            if os.path.exists(dst):
                print("SKIP(conflict):", new); continue
            os.rename(f, dst)
        rows.append((rank, views, new))
    rows.sort()
    lines = ["视频下载清单", "=" * 60, ""]
    for rank, views, new in rows:
        lines.append(f"{rank:2d}. [{views:>9,} views] {new}")
    with open(os.path.join(BASE, OUT_DOC), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print("\n".join(lines))

if __name__ == "__main__":
    main()
