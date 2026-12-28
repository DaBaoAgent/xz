#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_dlcommon.py — dl.py 与各引擎脚本共用的工具函数（非独立脚本）"""
import glob
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime

STATE = "_xz"


# ------------------------------------------------------------------ 环境
def ensure_env():
    """把 winget/uv 装的工具目录补进 PATH（pythonw 启动时 PATH 可能不全）。"""
    extra = []
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            extra.append(os.path.join(local, "Microsoft", "WinGet", "Links"))
            extra += glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "*"))
        extra.append(os.path.expanduser(r"~\.local\bin"))
        extra.append(os.path.expanduser(r"~\scoop\shims"))
    else:
        extra += ["/usr/local/bin", "/usr/bin", os.path.expanduser("~/.local/bin")]
    cur = os.environ.get("PATH", "")
    add = [p for p in extra if p and p not in cur and os.path.isdir(p)]
    if add:
        os.environ["PATH"] = os.pathsep.join(add + [cur])
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    return os.environ["PATH"]


def find_tool(name, extra_globs=()):
    ensure_env()
    exe = shutil.which(name)
    if exe:
        return exe
    for pattern in extra_globs:
        hits = glob.glob(os.path.expandvars(os.path.expanduser(pattern)), recursive=True)
        if hits:
            return hits[0]
    return None


def win_pkg(pattern, exe):
    return os.path.join(os.environ.get("LOCALAPPDATA", ""),
                        "Microsoft", "WinGet", "Packages", pattern, "**", exe)


def version_of(path, args=("--version",)):
    try:
        out = subprocess.run([path, *args], capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception:  # noqa: BLE001
        return "?"


# ------------------------------------------------------------------ 台账
def state_dir(out_dir):
    d = os.path.join(out_dir, STATE)
    os.makedirs(d, exist_ok=True)
    return d


def load_job(out_dir):
    p = os.path.join(state_dir(out_dir), "job.json")
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            pass
    return {"tasks": []}


def save_job(out_dir, job):
    with open(os.path.join(state_dir(out_dir), "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def tail(path, n=60):
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()[-n:]


# ------------------------------------------------------------------ 执行
def _decode(raw):
    """引擎输出编码不统一：.NET 工具重定向后常是 GBK，其余多是 UTF-8，逐行兜底。"""
    for enc in ("utf-8", "gbk"):
        try:
            s = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        if enc == "gbk" or "\ufffd" not in s:
            return s
    return raw.decode("utf-8", "replace")


def redact_cmd(cmd):
    """日志/打印用：把 --auth 后的凭据替换为 <redacted>。"""
    out = list(cmd)
    for i in range(len(out) - 1):
        if out[i] == "--auth":
            out[i + 1] = "<redacted>"
    return out


def run_stream(cmd, log_path, quiet=False, env=None):
    """前台执行：进度同时打到控制台和日志。返回退出码。"""
    os.makedirs(os.path.dirname(os.path.abspath(log_path)) or ".", exist_ok=True)
    env = dict(os.environ if env is None else env)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    with open(log_path, "a", encoding="utf-8", errors="replace", buffering=1) as log:
        log.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} {' '.join(redact_cmd(cmd))}\n")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=env, bufsize=0)
        for raw in proc.stdout:
            line = _decode(raw).rstrip("\r\n") + "\n"
            log.write(line)
            if not quiet:
                sys.stdout.write(line)
                sys.stdout.flush()
        proc.wait()
        log.write(f"=== exit {proc.returncode}\n")
    return proc.returncode


def spawn_detached(cmd, log_path):
    """静默后台：Windows 无窗口，POSIX setsid。"""
    log = open(log_path, "a", encoding="utf-8", errors="replace", buffering=1)
    kwargs = dict(stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                  close_fds=True)
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200 | 0x00000400
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def pythonw():
    if os.name != "nt":
        return None
    cand = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return cand if os.path.isfile(cand) else None


def spawn_background_self(script_path, argv, log_path):
    """用 pythonw 重启自身脚本（argv 已去掉 --background），全程无控制台窗口。"""
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    pw = pythonw()
    if not pw:
        return spawn_detached([sys.executable, "-u", script_path, *argv], log_path)
    return subprocess.Popen(
        [pw, "-u", script_path, *argv],
        stdout=open(log_path, "a", encoding="utf-8", errors="replace", buffering=1),
        stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, close_fds=True,
        env=env,
        creationflags=0x00000008 | 0x00000200 | 0x00000400)


def process_alive(pid):
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"],
                                 capture_output=True, text=True).stdout
            return str(pid) in out
        os.kill(pid, 0)
        return True
    except Exception:  # noqa: BLE001
        return False
