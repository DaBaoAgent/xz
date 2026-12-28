#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抖音无水印视频+封面批量下载（ttwid SSR 方案，2026-08 实战验证）

用法:
    python douyin_download.py <输出目录> <链接1> [链接2] ...
    链接支持 v.douyin.com 短链、iesdouyin/douyin 分享页、纯视频ID

依赖: curl（Windows 10+ 自带）、Python 3.8+
输出: {desc清洗后}-{作者}-无水印.mp4 + {desc清洗后}-封面.webp
"""
import subprocess, json, re, os, sys, time

UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"


def get_ttwid():
    """注册一个 ttwid cookie（抖音分享页 SSR 必需）"""
    payload = json.dumps({
        "region": "cn", "aid": 6383, "needFid": False,
        "service": "www.ixigua.com",
        "migrate_info": {"ticket": "", "source": "node"},
        "cbUrlProtocol": "https", "union": True,
    })
    r = subprocess.run(
        ["curl", "-s", "-X", "POST", "https://ttwid.bytedance.com/ttwid/union/register/",
         "-H", "Content-Type: application/json", "-d", payload, "-D", "-"],
        capture_output=True, timeout=30)
    headers = r.stdout.decode("utf-8", errors="replace").split("\r\n\r\n")[0]
    for line in headers.split("\r\n"):
        if line.lower().startswith("set-cookie:") and "ttwid=" in line:
            return line.split("ttwid=")[1].split(";")[0]
    return None


def resolve_video_id(link):
    """短链/分享页/纯ID → 视频ID"""
    if re.fullmatch(r"\d{15,25}", link):
        return link
    try:
        r = subprocess.run(["curl", "-sI", "-o", "NUL", "-w", "%{redirect_url}", link],
                           capture_output=True, text=True, timeout=30)
    except (subprocess.TimeoutExpired, OSError):
        return None
    m = re.search(r"/(?:video|note)/(\d+)", r.stdout)
    return m.group(1) if m else None


def fetch_item(vid, ttwid):
    """拉分享页 SSR，解析 _ROUTER_DATA 返回 item dict"""
    r = subprocess.run(
        ["curl", "-s", "-L", "-A", UA, "-H", f"Cookie: ttwid={ttwid}",
         "--max-time", "30", f"https://www.iesdouyin.com/share/video/{vid}/"],
        capture_output=True, timeout=40)
    html = r.stdout.decode("utf-8", errors="replace")
    idx = html.find("_ROUTER_DATA")
    if idx < 0:
        return None
    start = html.find("{", idx)
    end = html.find("</script>", start)
    try:
        data = json.loads(html[start:end].strip())
    except Exception:
        return None
    page = data.get("loaderData", {}).get("video_(id)/page", {})
    items = page.get("videoInfoRes", {}).get("item_list", [])
    return items[0] if items else None


def sanitize(name, limit=60):
    """desc → 安全文件名：去#标签后缀、非法字符、换行、压缩空白"""
    name = name.split("#")[0]
    name = re.sub(r"[\r\n\\/:*?\"<>|]", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:limit] or "untitled"


def curl_download(url, out, ttwid=None, timeout=240):
    args = ["curl", "-sL", "-A", UA, "--max-time", str(timeout), "-o", out]
    if ttwid:
        args += ["-H", f"Cookie: ttwid={ttwid}"]
    args.append(url)
    try:
        subprocess.run(args, timeout=timeout + 20)
    except (subprocess.TimeoutExpired, OSError):
        return 0
    try:
        return os.path.getsize(out) if os.path.exists(out) else 0
    except OSError:
        return 0


def download_one(link, out_dir, ttwid=None):
    vid = resolve_video_id(link)
    if not vid:
        return None, f"无法解析video_id: {link}"
    ttwid = ttwid or get_ttwid()
    if not ttwid:
        return None, "ttwid注册失败"
    time.sleep(1)
    item = fetch_item(vid, ttwid)
    if not item:
        return None, "SSR数据提取失败（ttwid可能过期，重试）"
    desc = sanitize(item.get("desc", ""))
    author = sanitize(item.get("author", {}).get("nickname", ""), 30)
    uri = item["video"]["play_addr"]["uri"]
    cover_urls = item["video"].get("cover", {}).get("url_list", [])
    duration = item["video"].get("duration", 0) / 1000

    out_video = os.path.join(out_dir, f"{desc}-{author}-无水印.mp4")
    size = 0
    for attempt in range(3):
        size = curl_download(
            f"https://aweme.snssdk.com/aweme/v1/play/?video_id={uri}&ratio=720p&line=0",
            out_video, ttwid)
        if size > 100_000:
            break
        time.sleep(3)
        ttwid = get_ttwid() or ttwid
    if size <= 100_000:
        return None, f"下载失败（3次尝试，最大{size}B）"

    cover_out = None
    if cover_urls:
        cover_out = os.path.join(out_dir, f"{desc}-封面.webp")
        curl_download(cover_urls[0], cover_out, timeout=60)

    return {"vid": vid, "desc": desc, "author": author,
            "duration": round(duration, 2), "size": size,
            "video": out_video, "cover": cover_out}, None


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    ttwid = get_ttwid()
    print("ttwid:", "OK" if ttwid else "FAIL")
    ok = fail = 0
    for link in sys.argv[2:]:
        try:
            res, err = download_one(link, out_dir, ttwid)
        except Exception as exc:  # noqa: BLE001
            res, err = None, f"异常: {exc}"
        if err:
            fail += 1
            print(f"[FAIL] {link}\n       {err}")
        else:
            ok += 1
            print(f"[OK] {res['desc'][:40]} | {res['duration']}s | {res['size']:,}B")
            print(f"     {res['video']}")
        time.sleep(2)
    print(f"\n完成: {ok} 成功, {fail} 失败")


if __name__ == "__main__":
    main()
