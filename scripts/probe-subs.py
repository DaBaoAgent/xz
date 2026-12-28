#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载前字幕筛查: 对候选列表逐部检查 高清格式 + 字幕语言 + 字幕行数(稀疏判定)
用法: python probe-subs.py candidates.json
candidates.json 形如 [{"id": "xxx", "title": "..."}, ...] (播放量排序前)
输出: 每部 ✅/❌ + HD高度 + en字幕有无 + 字幕行数; 末尾汇总通过数
通过标准: HD>=720 且有 en 字幕且行数>=MIN_SUB_LINES
环境变量: XZ_PROXY(兼容 YTDLP_PROXY/YT_PROXY; 不设则走系统代理或本地默认),
          MIN_SUB_LINES(默认100), FFMPEG_LOCATION(手动指定 ffmpeg 路径, 优先于 PATH)
2026-08-05 二创选题 19 片实测全过。稀疏字幕(ASMR/漫步/无人声解说)用行数挡住。
2026-08-07 增强:
  - 自动定位本机 ffmpeg (PATH 的 WinGet ffmpeg 可能是残留; 实际只有剪映自带),
    传给 --ffmpeg-location, 否则 --convert-subs srt 静默失败、字幕留 .vtt 被误判 0 字幕
  - 行数统计同时覆盖 .srt 和 .vtt, 跳过 <500B 的空壳轨道 (160B 的 en.vtt 是占位,
    真正内容在 en-orig.vtt), 取最大行数轨道
"""
import json, subprocess, sys, os, re, time, shutil, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

CANDIDATES = sys.argv[1] if len(sys.argv) > 1 else "candidates.json"
PROXY = C.default_proxy()
MIN_LINES = int(os.environ.get("MIN_SUB_LINES", "100"))
SHELL_MIN = 500  # 小于此字节数的字幕文件视为空壳占位轨道

def find_ffmpeg():
    """FFMPEG_LOCATION 优先；PATH 无 ffmpeg 时找本机剪映自带 (2026-08-07 实测)"""
    env = os.environ.get("FFMPEG_LOCATION")
    if env and os.path.exists(env):
        return env
    if shutil.which("ffmpeg"):
        return None  # PATH 有, 交给 yt-dlp 默认
    base = os.path.expandvars(r"%LOCALAPPDATA%\JianyingPro\Apps")
    if os.path.isdir(base):
        for ver in sorted(os.listdir(base), reverse=True):
            cand = os.path.join(base, ver, "ffmpeg.exe")
            if os.path.exists(cand):
                return cand
    return None

def run(cmd, timeout=120):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr

def main():
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        print(f"[ffmpeg-location] {ffmpeg}")
    with open(CANDIDATES, encoding="utf-8") as f:
        cands = json.load(f)
    report = []
    for v in cands:
        vid = v["id"]
        url = f"https://www.youtube.com/watch?v={vid}"
        # 1) 高清格式 + 频道(顺带验归属)
        out = run([sys.executable, "-m", "yt_dlp", "--js-runtimes", "node", "--proxy", PROXY,
                   "--skip-download", "--print", "%(height)s|%(channel)s",
                   "-f", "bv*[height>=720]", "--no-warnings", url])
        line = out.strip().split("|") if out.strip() else ["NONE", "?"]
        hd, ch = line[0], line[1] if len(line) > 1 else "?"
        # 2) 字幕语言
        sout = run([sys.executable, "-m", "yt_dlp", "--js-runtimes", "node", "--proxy", PROXY,
                    "--skip-download", "--list-subs", "--no-warnings", url])
        en_ok = bool(re.search(r"^\s*en(-orig)?\s", sout, re.M)) or "en-orig" in sout
        # 3) 拉取 en 字幕数行数(稀疏判定); 同时数 .srt/.vtt, 跳过空壳, 取最大行数
        nlines = 0
        if en_ok:
            tmpdir = tempfile.mkdtemp(prefix="subprobe-")
            try:
                cmd = [sys.executable, "-m", "yt_dlp", "--js-runtimes", "node", "--proxy", PROXY,
                       "--extractor-args", "youtube:player_client=default", "--skip-download",
                       "--write-auto-subs", "--write-subs", "--sub-langs", "en(-orig)?",
                       "--convert-subs", "srt", "--no-warnings", "--no-overwrites"]
                if ffmpeg:
                    cmd += ["--ffmpeg-location", ffmpeg]
                cmd += ["-o", os.path.join(tmpdir, f"{vid}.%(ext)s"), url]
                run(cmd)
                subs = [f for f in os.listdir(tmpdir)
                        if f.startswith(vid + ".en") and f.endswith((".srt", ".vtt"))
                        and os.path.getsize(os.path.join(tmpdir, f)) >= SHELL_MIN]
                for f in subs:
                    with open(os.path.join(tmpdir, f), encoding="utf-8", errors="ignore") as sf:
                        n = sum(1 for _ in sf)
                    nlines = max(nlines, n)
            finally:
                # 只删本脚本这次探测产生的文件（vid.*），再删空临时目录
                for f in os.listdir(tmpdir):
                    if f.startswith(vid + "."):
                        try:
                            os.remove(os.path.join(tmpdir, f))
                        except OSError:
                            pass
                try:
                    os.rmdir(tmpdir)
                except OSError:
                    pass
        try:
            hd_ok = hd != "NONE" and int(hd) >= 720
        except ValueError:
            hd_ok = False
        ok = bool(en_ok and nlines >= MIN_LINES and hd_ok)
        report.append({"id": vid, "hd": hd, "channel": ch, "en_ok": en_ok,
                       "lines": nlines, "ok": ok})
        print(f"{'✅' if ok else '❌'} {vid} | HD:{hd:>5} | en:{en_ok} | 行数:{nlines:<6} | "
              f"{ch[:22]:<22} | {v.get('title','')[:38]}")
        time.sleep(2)  # 防字幕端点 429

    with open("subcheck.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    n_ok = sum(1 for r in report if r["ok"])
    print(f"\n== 通过: {n_ok}/{len(report)} ==")
    if n_ok < len(report):
        print("被排除项(无字幕/稀疏/低清)在 subcheck.json, 可按标题换替补再跑")

if __name__ == "__main__":
    main()
