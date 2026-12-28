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
DEFAULT_PROXY = "http://127.0.0.1:15715"
# 磁力链默认追加的公共 tracker（aria2 自己也会走 DHT，这里只是提高握手成功率）
TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.tracker.cl:1337/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://open.demonii.com:1337/announce",
    "udp://tracker.tiny-vps.com:6969/announce",
    "udp://tracker.dler.org:6969/announce",
]


# ------------------------------------------------------------------ 环境
def normalize_proxy(value):
    """保证代理带 scheme（http://）。空值返回 None。"""
    v = (value or "").strip()
    if not v:
        return None
    return v if "://" in v else f"http://{v}"


def system_proxy():
    """读 Windows 系统代理（HKCU Internet Settings），非 Windows 返回 None。"""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
        server, _ = winreg.QueryValueEx(key, "ProxyServer")
        if enabled and server:
            if "=" in server:  # http=host:port;https=host:port
                parts = dict(p.split("=", 1) for p in server.split(";") if "=" in p)
                server = parts.get("https") or parts.get("http") or ""
            if server:
                return normalize_proxy(server)
    except Exception:  # noqa: BLE001
        return None
    return None


def default_proxy():
    """统一代理优先级：XZ_PROXY → YTDLP_PROXY/YT_PROXY(兼容别名) → 系统代理 → 本地兜底。"""
    for key in ("XZ_PROXY", "YTDLP_PROXY", "YT_PROXY"):
        v = normalize_proxy(os.environ.get(key))
        if v:
            return v
    return system_proxy() or DEFAULT_PROXY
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


state_path = state_dir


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
    """原子写 job.json：先写临时文件再 os.replace，避免并发/崩溃留下截断 JSON。"""
    p = os.path.join(state_dir(out_dir), "job.json")
    tmp = f"{p}.tmp.{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(job, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def tail(path, n=60):
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except OSError:
        return []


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
                                env=env)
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


pythonw_path = pythonw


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
