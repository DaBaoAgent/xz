# 历史归档（已过期）：现行脚本见 scripts/batch_download.py（--parse <txt>）与 scripts/batch_download_robust.py。
# 仅保留作早期 media/youtube-downloader 技能资料。
"""Batch YouTube downloader: 1080P check, English subs, Chinese filename renaming.

Usage:
  python batch-download.py <output_root>

The script expects a VIDEOS list of (id, chinese_title, url) tuples.
Edit the list to match the videos you want to download.

For each video:
  1. Checks if 1080P format exists → skips if not
  2. Downloads video + English auto-subs in one yt-dlp invocation
  3. If subs fail with 429, retries: video-only then subs-only
  4. Renames video and subtitle files to Chinese title
"""
import subprocess
import sys
import pathlib

OUTPUT_ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\下载")

# Edit this list: (youtube_id, chinese_title, url)
VIDEOS = [
    # ("dQw4w9WgXcQ", "示例视频标题", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
]


def check_1080p(url):
    """Return True if 1920x1080 format exists."""
    r = subprocess.run(
        ["yt-dlp", "-F", url],
        capture_output=True, text=True, timeout=30,
    )
    return "1920x1080" in r.stdout or "1080p" in r.stdout


def download_one(yid, chinese_title, url):
    subdir = OUTPUT_ROOT / chinese_title
    subdir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(subdir / f"{yid}.%(ext)s")

    print(f"\n{'='*60}\n📥 {chinese_title}\n   URL: {url}")

    # Step 1: Check 1080P
    print("   Checking 1080P...")
    if not check_1080p(url):
        print("   ❌ SKIPPED: No 1080P format")
        return "skipped_no_1080p"

    # Step 2: Download video + subs
    print("   Downloading 1080P + English subtitles...")
    cmd = [
        "yt-dlp",
        "-f", "bv*[height<=1080]+ba/b[height<=1080]",
        "--write-auto-subs", "--sub-langs", "en",
        "--convert-subs", "srt",
        "--embed-metadata",
        "-o", out_tmpl,
        "--no-playlist",
        url,
    ]
    result = subprocess.run(cmd, timeout=600)

    # Step 3: If failed (likely 429 on subs), retry two-phase
    if result.returncode != 0:
        print("   ⚠️ Combined download failed, retrying two-phase (video then subs)...")
        # Phase 1: video only
        r1 = subprocess.run([
            "yt-dlp", "-f", "bv*[height<=1080]+ba/b[height<=1080]",
            "--embed-metadata", "-o", out_tmpl, "--no-playlist", url,
        ], timeout=600)
        if r1.returncode != 0:
            print(f"   ❌ Video download failed")
            return "download_failed"
        # Phase 2: subs only
        r2 = subprocess.run([
            "yt-dlp", "--skip-download",
            "--write-auto-subs", "--sub-langs", "en",
            "--convert-subs", "srt",
            "-o", str(subdir / yid), url,
        ], timeout=60)
        if r2.returncode != 0:
            print("   ⚠️ Subs still failed (may not exist for this video)")

    # Step 4: Rename to Chinese
    for f in subdir.iterdir():
        ext = f.suffix
        if ext in (".mp4", ".mkv", ".webm"):
            f.rename(subdir / f"{chinese_title}{ext}")
            print(f"   ✅ 视频: {chinese_title}{ext}")
        elif ext == ".srt":
            f.rename(subdir / f"{chinese_title}.srt")
            print(f"   ✅ 字幕: {chinese_title}.srt")

    # Clean partials
    for f in subdir.iterdir():
        if f.suffix in (".part", ".ytdl", ".temp", ".vtt"):
            f.unlink()

    return "ok"


if __name__ == "__main__":
    if not VIDEOS:
        print("Edit the VIDEOS list in the script before running.")
        sys.exit(1)

    results = []
    for yid, title, url in VIDEOS:
        status = download_one(yid, title, url)
        results.append((title, status))

    print(f"\n{'='*60}\n📊 SUMMARY:")
    ok = sum(1 for _, s in results if s == "ok")
    skipped = sum(1 for _, s in results if s.startswith("skipped"))
    failed = sum(1 for _, s in results if s == "download_failed")
    for title, status in results:
        emoji = {"ok": "✅", "skipped_no_1080p": "❌"}.get(status, "⚠️")
        print(f"   {emoji} {title}: {status}")
    print(f"\n成功: {ok}  跳过(无1080P): {skipped}  失败: {failed}")
