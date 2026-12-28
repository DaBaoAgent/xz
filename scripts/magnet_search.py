#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""magnet_search.py — 磁力聚合搜索（btdig + The Pirate Bay / apibay）

用法:
  python magnet_search.py "big buck bunny"
  python magnet_search.py "ubuntu 24.04" --source tpb --cat 303 --limit 15
  python magnet_search.py "some doc" --source btdig,tpb --json out.json
  python magnet_search.py "some doc" --json out.json --pick 1,3 --emit magnets.txt

输出: 终端表格 + 可选 JSON（含 magnet 原链）+ 可选纯磁链表（给 aria2 用）。
依赖: 仅 Python 3 stdlib。

数据源:
  - TPB   https://apibay.org/q.php?q=<q>&cat=<cat>   JSON，自带 seeders/leechers
  - btdig https://btdig.com/search?q=<q>&p=<page>    HTML，无 seeders，有体积/发现时间
"""
import argparse
import base64
import html
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dlcommon as C  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

TRACKERS = C.TRACKERS
SOURCES = ("tpb", "btdig", "bitsearch")

TPB_CATS = {
    "all": 0, "audio": 100, "music": 101, "movies": 201, "hdmovies": 207,
    "tv": 205, "hdtv": 208, "tvpacks": 211, "apps": 301, "games": 401,
    "books": 601,
}

system_proxy = C.system_proxy  # 兼容旧调用


def normalize_infohash(ih):
    """把 40 位十六进制或 32 位 base32 infohash 统一成小写十六进制。"""
    ih = (ih or "").strip().lower()
    if len(ih) == 40 and re.fullmatch(r"[0-9a-f]{40}", ih):
        return ih
    if len(ih) == 32:
        try:
            return base64.b32decode(ih.upper()).hex()
        except Exception:  # noqa: BLE001
            return ""
    return ""


def _open(url, proxy, timeout):
    opener = urllib.request.build_opener()
    if proxy:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "close",
    })
    with opener.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def http_get(url, proxy=None, timeout=30, retries=3, quiet=False):
    """GET + 退避重试 + 代理/直连自动切换。

    btdig 在国内直连常被丢包（timeout），但走系统代理稳定；反过来 apibay 直连可用。
    所以候选线路是 [指定代理或系统代理, 直连]，逐条试。
    """
    primary = proxy or system_proxy()
    routes = [primary, None] if primary else [None]
    last = None
    retries_left = retries
    for route in routes:
        for attempt in range(retries_left):
            try:
                body = _open(url, route, timeout)
                if "Too Many Requests" in body[:200]:
                    raise RuntimeError("HTTP 429 Too Many Requests")
                return body
            except Exception as e:  # noqa: BLE001
                last = e
                if not quiet:
                    tag = route or "直连"
                    print(f"  ! {url.split('?')[0]} [{tag}] 第 {attempt + 1} 次失败: {e}",
                          file=sys.stderr)
                if "429" in str(e):
                    # btdig 的 429 是按 IP 的令牌桶，冷却以分钟计——重试只会白等，
                    # 换下一条线路（且只给 1 次机会，别让交互卡在连接超时上）
                    retries_left = 1
                    timeout = min(timeout, 12)
                    break
                if attempt < retries_left - 1:
                    time.sleep(4 + attempt * 5 + random.uniform(0, 2))
    raise RuntimeError(f"GET 失败: {url} ({last})")


def build_magnet(info_hash, name, extra_trackers=True):
    ih = normalize_infohash(info_hash) or info_hash.strip().lower()
    dn = urllib.parse.quote(name or "download")
    url = f"magnet:?xt=urn:btih:{ih}&dn={dn}"
    if extra_trackers:
        url += "".join(f"&tr={urllib.parse.quote(t, safe='')}" for t in TRACKERS)
    return url


# ---------------------------------------------------------------- TPB / apibay
def search_tpb(query, cat=0, proxy=None, quiet=False):
    url = f"https://apibay.org/q.php?q={urllib.parse.quote(query)}&cat={int(cat)}"
    body = http_get(url, proxy=proxy, quiet=quiet)
    try:
        rows = json.loads(body)
    except json.JSONDecodeError:
        return []
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        ih = normalize_infohash(r.get("info_hash") or "")
        name = (r.get("name") or "").strip()
        if not ih or ih == "0" * 40:
            continue  # "No results returned" 占位
        out.append({
            "source": "tpb",
            "name": html.unescape(name),
            "infohash": ih,
            "seeders": int(r.get("seeders") or 0),
            "leechers": int(r.get("leechers") or 0),
            "size": int(r.get("size") or 0),
            "files": int(r.get("num_files") or 0),
            "added": int(r.get("added") or 0),
            "added_text": "",
            "category": r.get("category", ""),
            "magnet": build_magnet(ih, name),
        })
    return out


# ------------------------------------------------------------------- btdig
_TAG = re.compile(r"<[^>]+>")
_ONE = re.compile(r'class="one_result"')


def _strip(fragment):
    return html.unescape(_TAG.sub("", fragment)).strip()


def search_btdig(query, pages=1, proxy=None, quiet=False, delay=6.0):
    """抓 btdig HTML 结果页。btdig 无 seeders 数据，只有体积/文件数/发现时间。"""
    out = []
    for page in range(pages):
        url = f"https://btdig.com/search?q={urllib.parse.quote(query)}&p={page}"
        try:
            body = http_get(url, proxy=proxy, quiet=quiet)
        except RuntimeError as e:
            print(f"  ! btdig 第 {page + 1} 页放弃: {e}", file=sys.stderr)
            break
        chunks = _ONE.split(body)[1:]
        for ch in chunks:
            m_name = re.search(r'class="torrent_name"[^>]*>\s*<a[^>]*>(.*?)</a>', ch, re.S)
            m_hash = re.search(r'href="https://btdig\.com/([0-9a-fA-F]{40})/', ch)
            m_mag = re.search(r'href="(magnet:\?[^"]+)"', ch)
            m_size = re.search(r'class="torrent_size"[^>]*>(.*?)</span>', ch, re.S)
            m_age = re.search(r'class="torrent_age"[^>]*>(.*?)</span>', ch, re.S)
            m_files = re.search(r'class="torrent_files"[^>]*>(.*?)</span>', ch, re.S)
            if not (m_hash or m_mag):
                continue
            ih = normalize_infohash(m_hash.group(1) if m_hash else "")
            if not ih and m_mag:
                mm = re.search(r"btih:([0-9a-zA-Z]{32,40})", m_mag.group(1))
                ih = normalize_infohash(mm.group(1)) if mm else ""
            if not ih:
                continue
            name = _strip(m_name.group(1)) if m_name else ""
            magnet = html.unescape(m_mag.group(1)) if m_mag else build_magnet(ih, name)
            out.append({
                "source": "btdig",
                "name": name,
                "infohash": ih,
                "seeders": None,
                "leechers": None,
                "size": _parse_size(_strip(m_size.group(1))) if m_size else 0,
                "files": int(_strip(m_files.group(1)) or 0) if m_files and _strip(m_files.group(1)).isdigit() else 0,
                "added": 0,
                "added_text": _strip(m_age.group(1)) if m_age else "",
                "category": "",
                "magnet": magnet,
            })
        if page + 1 < pages:
            time.sleep(delay + random.uniform(0, 4))
    return out


_UNITS = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4,
          "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}


# --------------------------------------------------------- bitsearch（btdig 替补）
def search_bitsearch(query, page=1, proxy=None, quiet=False):
    """bitsearch.to 的 HTML 结果。btdig 被 429 打死后用它顶上，有 seeders 数据。"""
    url = f"https://bitsearch.to/search?q={urllib.parse.quote(query)}&page={page}"
    try:
        body = http_get(url, proxy=proxy, quiet=quiet)
    except RuntimeError as e:
        print(f"  ! bitsearch 放弃: {e}", file=sys.stderr)
        return []
    out = []
    for ch in body.split('class="torrent-result-card')[1:]:
        m_ih = re.search(r'href="/download/torrent/([0-9A-Fa-f]{40})', ch)
        m_name = re.search(r'data-listed-torrent="[^"]+"[^>]*>\s*(.*?)\s*</a>', ch, re.S)
        if not (m_ih and m_name):
            continue
        m_size = re.search(r'fa-download"></i>\s*<span>([^<]+)</span>', ch)
        m_seed = re.search(r'data-swarm-field="seeders">(\d+)<', ch)
        m_leech = re.search(r'data-swarm-field="leechers">(\d+)<', ch)
        m_date = re.search(r'fa-calendar"></i>\s*<span>([^<]+)</span>', ch)
        name = _strip(m_name.group(1))
        ih = m_ih.group(1).lower()
        out.append({
            "source": "bitsearch",
            "name": name,
            "infohash": ih,
            "seeders": int(m_seed.group(1)) if m_seed else None,
            "leechers": int(m_leech.group(1)) if m_leech else None,
            "size": _parse_size(_strip(m_size.group(1))) if m_size else 0,
            "files": 0,
            "added": 0,
            "added_text": _strip(m_date.group(1)) if m_date else "",
            "category": "",
            "magnet": build_magnet(ih, name),
        })
    return out


def _parse_size(text):
    m = re.match(r"([\d.]+)\s*([KMGT]?B?)", text.strip(), re.I)
    if not m:
        return 0
    try:
        return int(float(m.group(1)) * _UNITS.get(m.group(2).upper(), 1))
    except (ValueError, KeyError):
        return 0


# ------------------------------------------------------------------- helpers
def human_size(n):
    if not n:
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.2f}{unit}"
        n /= 1024.0


ITEM_FIELDS = ("source", "name", "infohash", "seeders", "leechers", "size",
               "files", "added", "added_text", "category", "magnet")


def _normalize_item(it):
    """统一各数据源字段集合，避免 merge/sort 时 KeyError 或类型混用。"""
    d = {
        "source": it.get("source") or "",
        "name": it.get("name") or "",
        "infohash": normalize_infohash(it.get("infohash")),
        "seeders": it.get("seeders"),
        "leechers": it.get("leechers"),
        "size": int(it.get("size") or 0),
        "files": int(it.get("files") or 0),
        "added": int(it.get("added") or 0),
        "added_text": it.get("added_text") or "",
        "category": it.get("category") or "",
        "magnet": it.get("magnet") or "",
    }
    if d["seeders"] is not None:
        d["seeders"] = int(d["seeders"])
    if d["leechers"] is not None:
        d["leechers"] = int(d["leechers"])
    return d


def merge_and_rank(items, min_seeders=0, sort="seeders"):
    seen, merged = {}, []
    for raw in items:
        it = _normalize_item(raw)
        if not it["infohash"]:
            continue
        old = seen.get(it["infohash"])
        if old is not None:
            # 同一种子跨源命中：补齐缺失字段，seeders 以有数据（TPB/bitsearch）的来源为准
            for k in ITEM_FIELDS:
                if not old.get(k) and it.get(k):
                    old[k] = it[k]
            if old["seeders"] is None and it["seeders"] is not None:
                old["seeders"] = it["seeders"]
                old["leechers"] = it["leechers"]
                old["source"] = it["source"]
            continue
        if it["seeders"] is not None and it["seeders"] < min_seeders:
            continue
        seen[it["infohash"]] = it
        merged.append(it)
    if sort == "size":
        merged.sort(key=lambda x: x["size"], reverse=True)
    elif sort == "date":
        merged.sort(key=lambda x: x["added"] or 0, reverse=True)
    else:
        merged.sort(key=lambda x: (x["seeders"] if x["seeders"] is not None else -1, x["size"]), reverse=True)
    return merged


def print_table(items):
    print(f"{'#':>3}  {'源':<6} {'做种':>5} {'体积':>9}  {'文件名'}")
    print("-" * 96)
    for i, it in enumerate(items, 1):
        seed = "?" if it["seeders"] is None else str(it["seeders"])
        name = it["name"][:64]
        print(f"{i:>3}  {it['source']:<6} {seed:>5} {human_size(it['size']):>9}  {name}")


def main():
    ap = argparse.ArgumentParser(description="btdig + TPB 磁力聚合搜索")
    ap.add_argument("query", nargs="+", help="搜索关键词（多个词会拼成一个查询）")
    ap.add_argument("--source", default="tpb,btdig",
                    help="数据源，逗号分隔: tpb,btdig,bitsearch（默认 tpb,btdig）")
    ap.add_argument("--cat", default="all", help=f"TPB 分类: {','.join(TPB_CATS)}")
    ap.add_argument("--pages", type=int, default=1, help="btdig 抓取页数（默认 1，每页约 10 条）")
    ap.add_argument("--limit", type=int, default=20, help="输出条数上限（默认 20）")
    ap.add_argument("--min-seeders", type=int, default=0, help="过滤 TPB 做种数下限")
    ap.add_argument("--sort", choices=["seeders", "size", "date"], default="seeders")
    ap.add_argument("--proxy", default=C.default_proxy(), help="如 http://127.0.0.1:15715")
    ap.add_argument("--json", help="把结果写入 JSON（含完整 magnet）")
    ap.add_argument("--pick", help="从结果里挑序号（1 起，逗号分隔）写成磁链表")
    ap.add_argument("--emit", help="配合 --pick 使用，输出纯磁力链文件路径")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    query = " ".join(args.query).strip()
    sources = [s.strip().lower() for s in args.source.split(",") if s.strip()]
    bad = [s for s in sources if s not in SOURCES]
    if bad:
        ap.error(f"未知数据源: {', '.join(bad)}（可选: {', '.join(SOURCES)}）")
    cat = TPB_CATS.get(str(args.cat).lower(), 0) if not str(args.cat).isdigit() else int(args.cat)

    items = []
    if "tpb" in sources:
        if not args.quiet:
            print(f"[TPB] 搜索: {query} (cat={cat})", file=sys.stderr)
        items += search_tpb(query, cat=cat, proxy=args.proxy, quiet=args.quiet)
    if "btdig" in sources:
        if not args.quiet:
            print(f"[btdig] 搜索: {query} (pages={args.pages})", file=sys.stderr)
        items += search_btdig(query, pages=args.pages, proxy=args.proxy, quiet=args.quiet)
    if "bitsearch" in sources:
        if not args.quiet:
            print(f"[bitsearch] 搜索: {query}", file=sys.stderr)
        items += search_bitsearch(query, proxy=args.proxy, quiet=args.quiet)

    ranked = merge_and_rank(items, min_seeders=args.min_seeders, sort=args.sort)
    if not ranked:
        print("没有结果（换关键词、换数据源，或 btdig 被限流后重试）")
        return 1

    top = ranked[: args.limit]
    print_table(top)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(top, f, ensure_ascii=False, indent=2)
        print(f"\nJSON -> {args.json}")

    if args.pick:
        idx = [int(x) for x in re.split(r"[,\s]+", args.pick) if x.strip()]
        picked = [top[i - 1] for i in idx if 0 < i <= len(top)]
        if not picked:
            print("--pick 序号越界", file=sys.stderr)
            return 1
        out_path = args.emit or os.path.join(os.getcwd(), "magnets.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            for it in picked:
                f.write(it["magnet"] + "\n")
        print(f"磁链表({len(picked)} 条) -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
