#!/usr/bin/env python
# 历史归档（已过期）：现行脚本见 scripts/batch_download.py / scripts/dl.py；"已失效方案（App-Bound 加密）" 的 --cookies-from-browser chrome 不要再照搬。
# 仅保留作早期 media/youtube-downloader 技能资料。
"""Resumable batch YouTube downloader with state persistence.

Usage: python batch-download-resumable.py

Configuration: edit the VIDEOS list below with (URL, output_directory) tuples.
State is saved to .download_state.json — if interrupted, re-run picks up
where it left off.

Features:
- Skips videos that already have a merged .webm/.mkv/.mp4 in their directory
- Resumes partial downloads (yt-dlp's built-in resume)
- Retries on transient SSL errors (up to 3 attempts with backoff)
- Runs videos SERIALLY — parallel downloads destroy bandwidth (see skill pitfalls)
- 900s timeout per video (large 1080p files need it)
- Clean log output with timestamps

Requirements: yt-dlp, node (for --js-runtimes), cookies in Chrome

VPN users (China/GFW): VPN must be in global/redirect mode routing ALL traffic.
Split-tunnel causes cookie IP mismatch → 403. If VPN drops mid-batch, partial
.f399.mp4/.f251.webm files are preserved — just re-run after restoring VPN.
"""

import subprocess, os, glob, time, json

# ============================================================
# EDIT THIS LIST — (YouTube URL, output directory)
# ============================================================
VIDEOS = [
    # ("https://www.youtube.com/watch?v=VIDEO_ID", "D:/output/Directory Name"),
]

# ============================================================
# CONFIG
# ============================================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) or "."
STATE_FILE = os.path.join(SCRIPT_DIR, ".download_state.json")
LOG_FILE = os.path.join(SCRIPT_DIR, "download.log")
RETRY_DELAY_BASE = 10  # seconds base for SSL retry backoff

# yt-dlp base command — pick ONE of these patterns based on your network:
#
# Pattern A: VPN global mode (all traffic routed through VPN)
#   Cookies + JS runtime + challenge solver. Age-restricted content works.
#   VPN must be in REDIRECT/GLOBAL mode, not split-tunnel.
#   If you get 403 despite good VPN → try Pattern B (proxy, no cookies).
PATTERN_A = [
    "yt-dlp", "--js-runtimes", "node",
    "--cookies-from-browser", "chrome",
    "--remote-components", "ejs:github",
    "-f", "bv*+ba/b", "--embed-metadata", "--no-progress",
]

# Pattern B: Proxy mode (no cookies — avoids IP mismatch 403)
#   Use when VPN routes through a local HTTP proxy (Clash/V2Ray on Windows).
#   Find proxy port: reg query "HKCU\...\Internet Settings" /v ProxyServer
#   No cookies = no IP mismatch, but no JS challenge solving (fewer features).
PATTERN_B = [
    "yt-dlp", "--proxy", "http://127.0.0.1:15715",
    "-f", "bv*+ba/b", "--embed-metadata", "--no-progress",
]

# Active pattern — change this line to switch:
BASE_CMD = PATTERN_A


def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {"completed": [], "failed": []}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def has_video(outdir):
    """Check if a merged video file exists (not partial .f* files)."""
    if not os.path.isdir(outdir):
        return False
    for f in os.listdir(outdir):
        if f.endswith((".webm", ".mkv", ".mp4")) and ".f" not in f:
            return True
    return False


def download_one(url, outdir):
    """Download one video with SSL retry. Returns (success: bool, error: str)."""
    cmd = BASE_CMD + ["-o", f"{outdir}/%(id)s.%(ext)s", url]

    for attempt in range(3):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
            if result.returncode == 0:
                return True, ""
            stderr = result.stderr or ""
            # SSL errors are transient — retry with backoff
            if "SSL" in stderr or "EOF" in stderr:
                wait = RETRY_DELAY_BASE * (attempt + 1)
                log(f"  SSL error, retry {attempt+1}/3 in {wait}s...")
                time.sleep(wait)
                continue
            # Non-SSL error — don't retry
            return False, stderr.strip().split("\n")[-1][:120]
        except subprocess.TimeoutExpired:
            # Partial download saved — caller can resume later
            return False, "timeout (partial saved)"
        except Exception as e:
            return False, str(e)[:120]

    return False, "SSL error after 3 retries"


def main():
    state = load_state()
    total = len(VIDEOS)
    log(f"=== START: {len(state['completed'])}/{total} done, {len(state['failed'])} failed ===")

    ok = 0
    bad = []

    for i, (url, outdir) in enumerate(VIDEOS):
        idx = i + 1
        name = os.path.basename(outdir)

        # Skip already-processed
        if idx in state["completed"]:
            log(f"[{idx}/{total}] SKIP (prev): {name}")
            ok += 1
            continue
        if idx in state["failed"]:
            log(f"[{idx}/{total}] SKIP (prev fail): {name}")
            bad.append(idx)
            continue
        if has_video(outdir):
            log(f"[{idx}/{total}] SKIP (exists): {name}")
            state["completed"].append(idx)
            save_state(state)
            ok += 1
            continue

        log(f"[{idx}/{total}] DL: {name}")
        success, err = download_one(url, outdir)

        if success:
            log(f"[{idx}/{total}] DONE: {name}")
            state["completed"].append(idx)
            ok += 1
        else:
            log(f"[{idx}/{total}] FAIL: {name} — {err}")
            state["failed"].append(idx)
            bad.append(idx)

        save_state(state)

    log(f"=== DONE: {ok}/{total} ok, failed={bad} ===")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
