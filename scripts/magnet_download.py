#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""magnet_download.py — aria2 磁力/BT 后台静默下载管线

子命令:
  search  "关键词" --pick 2,4 --dir D:\\Downloads\\bt   # 搜 → 挑 → 下载（一条命令）
  add     "magnet:?xt=..."  [更多磁力...] --dir ...      # 直链添加
  add     --input magnets.txt --dir ...                 # 从磁链表批量添加
  status  [--dir ...]                                   # 看进度（读日志，不依赖 RPC）
  stop    [--dir ...]                                   # 停掉本目录的任务

默认后台静默：Windows 用 pythonw.exe + CREATE_NO_WINDOW 重启自身，aria2c 也不弹窗；
Linux 用 setsid 脱离终端。前台调试加 --foreground。

依赖: aria2c（winget install aria2.aria2 / apt install -y aria2），Python 3 stdlib。
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = "_xz"          # 每个下载目录下的状态文件夹（job.json / aria2.log / session.txt）
SESSION_LIMIT = "30"       # 无 peers 时最多干等 30 分钟的 BT 元数据/连接阶段

TRACKERS = ",".join([
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.tracker.cl:1337/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://open.demonii.com:1337/announce",
    "udp://tracker.tiny-vps.com:6969/announce",
    "udp://tracker.dler.org:6969/announce",
])


# ------------------------------------------------------------------ aria2 查找
def find_aria2():
    exe = shutil.which("aria2c")
    if exe:
        return exe
    cands = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        cands += glob.glob(os.path.join(
            local, "Microsoft", "WinGet", "Packages", "aria2*", "**", "aria2c.exe"),
            recursive=True)
    cands += [r"C:\ProgramData\chocolatey\bin\aria2c.exe",
              "/usr/bin/aria2c", "/usr/local/bin/aria2c", "/opt/homebrew/bin/aria2c"]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


ARIA2_INSTALL_HINT = (
    "找不到 aria2c。安装方式：\n"
    "  Windows:  winget install --id aria2.aria2 --exact --accept-package-agreements\n"
    "  Debian:   sudo apt install -y aria2\n"
    "  macOS:    brew install aria2"
)


# ------------------------------------------------------------------ 工具函数
def state_path(out_dir):
    d = os.path.join(out_dir, STATE_DIR)
    os.makedirs(d, exist_ok=True)
    return d


def load_job(out_dir):
    p = os.path.join(state_path(out_dir), "job.json")
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            pass
    return {"tasks": []}


def save_job(out_dir, job):
    p = os.path.join(state_path(out_dir), "job.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)


def tail(path, n=400):
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except OSError:
        return []


def is_windows():
    return os.name == "nt"


def pythonw_path():
    if not is_windows():
        return None
    exe = sys.executable
    pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return pw if os.path.isfile(pw) else None


def spawn_detached(cmd, log_path):
    """静默后台起进程：Windows 无控制台窗口，POSIX setsid。"""
    log = open(log_path, "a", encoding="utf-8", buffering=1)
    kwargs = dict(stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                  close_fds=True)
    if is_windows():
        flags = 0x00000008 | 0x00000200 | 0x00000400   # DETACHED | NEW_GROUP | NO_WINDOW
        try:
            kwargs["creationflags"] = flags
        except Exception:  # noqa: BLE001
            pass
        proc = subprocess.Popen(cmd, **kwargs)
    else:
        kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kwargs)
    return proc


# ------------------------------------------------------------------ 搜索复用
def import_search():
    sys.path.insert(0, HERE)
    import magnet_search  # noqa: WPS433
    return magnet_search


# ------------------------------------------------------------------ add
def build_aria2_cmd(aria2, input_file, out_dir, opts, log_path, session_path):
    cmd = [
        aria2,
        f"--input-file={input_file}",
        f"--dir={out_dir}",
        f"--log={log_path}",
        "--log-level=notice",
        "--console-log-level=warn",
        "--summary-interval=30",
        "--continue=true",
        "--seed-time=0",
        "--bt-save-metadata=true",
        "--bt-enable-lpd=true",
        "--enable-dht=true",
        "--enable-dht6=false",
        "--dht-listen-port=6881-6999",
        "--enable-peer-exchange=true",
        "--bt-tracker=" + TRACKERS,
        "--bt-max-peers=100",
        "--max-concurrent-downloads=1",
        "--split=16",
        "--max-connection-per-server=16",
        "--min-split-size=4M",
        "--file-allocation=none",
        "--auto-file-renaming=false",
        "--allow-overwrite=false",
        "--bt-stop-timeout=" + str(int(SESSION_LIMIT) * 60),
        "--save-session=" + session_path,
        "--save-session-interval=60",
        "--retry-wait=15",
        "--max-tries=5",
        "--follow-torrent=mem",
    ]
    if opts.limit_rate:
        cmd.append(f"--max-overall-download-limit={opts.limit_rate}")
    if opts.proxy:
        cmd.append(f"--all-proxy={opts.proxy}")
    if opts.metadata_only:
        cmd.append("--bt-metadata-only=true")
    if getattr(opts, "select_file", None):
        cmd.append(f"--select-file={opts.select_file}")
    if getattr(opts, "check_integrity", False):
        cmd.append("--check-integrity=true")
    return cmd


def write_input_file(path, magnets):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for m in magnets:
            f.write(m.strip() + "\n")


def do_add(args):
    out_dir = os.path.abspath(args.dir or os.path.join(os.getcwd(), "磁力下载"))
    os.makedirs(out_dir, exist_ok=True)
    st = state_path(out_dir)

    magnets = list(args.magnet or [])
    if getattr(args, "input", None):
        with open(args.input, "r", encoding="utf-8") as f:
            magnets += [ln.strip() for ln in f if ln.strip().startswith("magnet:")]
    magnets = [m for m in dict.fromkeys(magnets) if m.startswith("magnet:")]
    if not magnets:
        print("没有磁力链（用位置参数、--input 或 search 子命令）")
        return 2

    aria2 = find_aria2()
    if not aria2:
        print(ARIA2_INSTALL_HINT)
        return 2

    job = load_job(out_dir)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    session_path = os.path.join(st, "session.txt")
    log_path = os.path.join(st, "aria2.log")

    # 后台：再套一层 pythonw，确保连 python 自身的控制台也不留。
    # 必须在写 input 文件之前分流，否则外层会多写一份空任务。
    pw = pythonw_path()
    if (not args.foreground and pw and not os.environ.get("XZ_INNER")
            and not args.no_relaunch):
        args2 = [pw, os.path.abspath(__file__), "add", *magnets,
                 "--dir", out_dir, "--no-relaunch"]
        for k, v in (("--limit-rate", args.limit_rate), ("--proxy", args.proxy),
                     ("--select-file", args.select_file)):
            if v:
                args2 += [k, str(v)]
        for flag, val in (("--metadata-only", args.metadata_only),
                          ("--check-integrity", args.check_integrity)):
            if val:
                args2.append(flag)
        env = dict(os.environ, XZ_INNER="1")
        subprocess.Popen(args2, env=env, close_fds=True,
                         stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x00000008 | 0x00000200 | 0x00000400)
        print(f"已在后台启动 {len(magnets)} 个磁力任务 → {out_dir}")
        print(f"进度: python {os.path.basename(__file__)} status --dir \"{out_dir}\"")
        return 0

    input_file = os.path.join(st, f"input-{stamp}.txt")
    write_input_file(input_file, magnets)
    cmd = build_aria2_cmd(aria2, input_file, out_dir, args, log_path, session_path)

    if args.foreground:
        print("前台运行（Ctrl+C 停止）:\n  " + " ".join(cmd))
        rc = subprocess.call(cmd)
        return rc

    proc = spawn_detached(cmd, os.path.join(st, "launcher.log"))
    job["tasks"].append({
        "pid": proc.pid,
        "started": stamp,
        "dir": out_dir,
        "magnets": magnets,
        "log": log_path,
        "session": session_path,
    })
    save_job(out_dir, job)
    print(f"已在后台启动 aria2c (pid={proc.pid})，{len(magnets)} 个任务 → {out_dir}")
    print(f"进度: python {os.path.basename(__file__)} status --dir \"{out_dir}\"")
    return 0


# ------------------------------------------------------------------ search
def do_search(args):
    ms = import_search()
    query = " ".join(args.query)
    sources = [s.strip() for s in args.source.split(",") if s.strip()]
    items = []
    if "tpb" in sources:
        items += ms.search_tpb(query, cat=ms.TPB_CATS.get(args.cat, 0))
    if "btdig" in sources:
        items += ms.search_btdig(query, pages=args.pages)
    if "bitsearch" in sources:
        items += ms.search_bitsearch(query)
    ranked = ms.merge_and_rank(items, min_seeders=args.min_seeders)
    if not ranked:
        print("没有结果")
        return 1
    top = ranked[: args.limit]
    ms.print_table(top)
    if not args.pick:
        print("\n加 --pick 序号(如 1,3) 直接开始下载；先看清单可加 --json out.json")
        return 0
    idx = [int(x) for x in re.split(r"[,\s]+", args.pick) if x.strip()]
    picked = [top[i - 1]["magnet"] for i in idx if 0 < i <= len(top)]
    if not picked:
        print("--pick 序号越界")
        return 1
    args.magnet = picked
    return do_add(args)


# ------------------------------------------------------------------ status
SUMMARY = re.compile(r"^\[#([0-9a-f]{6,16})\s+([^\]]+)\]")


def parse_progress(log_paths):
    """从 aria2 日志/启动器日志里取每个 GID 的最后进度行 + 完成数。

    aria2 的 `[#gid 1.2MiB/2GiB(59%) ...]` 进度行只打到控制台，
    所以真正的进度在 launcher.log（被我们重定向过去的 stdout）里，
    aria2.log 只负责 NOTICE/ERROR 与 "Download complete"。
    """
    prog, done = {}, 0
    for lp in log_paths:
        for line in tail(lp, 800):
            m = SUMMARY.search(line)
            if m:
                prog[m.group(1)] = m.group(2).strip()
            if "Download complete:" in line:
                done += 1
            elif "ERROR" in line and "download" in line.lower():
                pass
    return prog, done


def do_status(args):
    out_dir = os.path.abspath(args.dir or os.path.join(os.getcwd(), "磁力下载"))
    st = state_path(out_dir)
    job = load_job(out_dir)
    log_path = os.path.join(st, "aria2.log")
    if not os.path.isfile(log_path):
        print(f"{out_dir} 下还没有任务记录（{log_path} 不存在）")
        return 1

    prog, done = parse_progress([os.path.join(st, "aria2.log"),
                                 os.path.join(st, "launcher.log")])
    alive = False
    for t in job.get("tasks", []):
        try:
            if is_windows():
                out = subprocess.run(["tasklist", "/FI", f"PID eq {t['pid']}"],
                                     capture_output=True, text=True).stdout
                alive = alive or str(t["pid"]) in out
            else:
                os.kill(t["pid"], 0)
                alive = True
        except Exception:  # noqa: BLE001
            pass

    print(f"目录: {out_dir}")
    print(f"aria2 进程: {'运行中' if alive else '已退出'}")
    print(f"日志: {log_path}")
    print(f"已完成下载: {done} 个")
    if prog:
        print("\n当前/最近任务:")
        for gid, s in list(prog.items())[-10:]:
            print(f"  #{gid}  {s}")

    files = [f for f in os.listdir(out_dir) if not f.startswith(STATE_DIR)
             and os.path.isfile(os.path.join(out_dir, f)) and not f.endswith(".aria2")]
    if files:
        print("\n输出文件:")
        for f in sorted(files)[:15]:
            p = os.path.join(out_dir, f)
            print(f"  {os.path.getsize(p) / 1024 / 1024:>9.1f} MB  {f}")
    todos = [f for f in os.listdir(out_dir) if f.endswith(".aria2")]
    if todos:
        print(f"\n未完成控制文件 {len(todos)} 个（.aria2，说明还在下或已中断）")
    return 0


# ------------------------------------------------------------------ stop
def do_stop(args):
    out_dir = os.path.abspath(args.dir or os.path.join(os.getcwd(), "磁力下载"))
    job = load_job(out_dir)
    killed = 0
    for t in job.get("tasks", []):
        pid = t.get("pid")
        if not pid:
            continue
        try:
            if is_windows():
                subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                               capture_output=True, text=True)
            else:
                os.kill(pid, 15)
            killed += 1
        except Exception:  # noqa: BLE001
            pass
    # 兜底：按命令行特征清理本目录的 aria2c（wmic 已在新版 Windows 移除，用 CIM）
    if is_windows():
        ps = ("Get-CimInstance Win32_Process -Filter \"Name='aria2c.exe'\" | "
              "Where-Object { $_.CommandLine -like '*-"
              f"{out_dir.replace(chr(39), '')}*' }} | "
              "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       capture_output=True, text=True)
    print(f"已停止 {killed} 个记录任务（目录 {out_dir}）")
    return 0


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="aria2 磁力后台下载管线")
    sub = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--dir", default=None, help="下载目录（默认 ./磁力下载）")
        p.add_argument("--limit-rate", default=None, help="限速，如 5M / 800K")
        p.add_argument("--proxy", default=os.environ.get("XZ_PROXY"),
                       help="aria2 走代理，如 http://127.0.0.1:15715")
        p.add_argument("--metadata-only", action="store_true", help="只取 .torrent 元数据")
        p.add_argument("--select-file", default=None,
                       help="BT 只下指定文件序号，如 1,3（aria2 --select-file）")
        p.add_argument("--check-integrity", action="store_true",
                       help="开工前先做完整性校验（续传被改过的文件时才用）")
        p.add_argument("--foreground", action="store_true", help="前台运行（调试）")
        p.add_argument("--no-relaunch", action="store_true", help=argparse.SUPPRESS)

    p_add = sub.add_parser("add", help="添加磁力链并后台下载")
    p_add.add_argument("magnet", nargs="*", help="magnet:?xt=...")
    p_add.add_argument("--input", help="磁链表文件，一行一条")
    common(p_add)

    p_search = sub.add_parser("search", help="搜索并（可选）直接下载")
    p_search.add_argument("query", nargs="+")
    p_search.add_argument("--source", default="tpb,btdig")
    p_search.add_argument("--cat", default="all")
    p_search.add_argument("--pages", type=int, default=1)
    p_search.add_argument("--limit", type=int, default=15)
    p_search.add_argument("--min-seeders", type=int, default=0)
    p_search.add_argument("--pick", help="选中序号，逗号分隔，如 1,3")
    p_search.add_argument("--json", help="把候选清单存成 JSON")
    common(p_search)

    p_st = sub.add_parser("status", help="查看进度")
    p_st.add_argument("--dir", default=None)

    p_stop = sub.add_parser("stop", help="停止任务")
    p_stop.add_argument("--dir", default=None)

    args = ap.parse_args()
    if args.cmd == "add":
        return do_add(args)
    if args.cmd == "search":
        return do_search(args)
    if args.cmd == "status":
        return do_status(args)
    if args.cmd == "stop":
        return do_stop(args)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
