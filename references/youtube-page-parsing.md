# YouTube 页面解析（yt-dlp 被 bot 验证拦截时的备选路径）

场景：yt-dlp 报 "Sign in to confirm you're not a bot"，但代理 IP 本身没被封
（curl 抓 YouTube 页面返回 200 + 完整 HTML）。此时用 curl + Python 解析页面，
拿标题、频道、相关视频、搜索结果，用于系列发现和任务规划。

## 抓页面

```bash
curl -s --compressed --proxy http://127.0.0.1:15715 -m 30 \
  -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36" \
  "https://www.youtube.com/watch?v=<ID>" -o page.html
```

- 单视频页：`https://www.youtube.com/watch?v=<ID>`
- 频道内搜索：`https://www.youtube.com/@<频道名>/search?query=<URL编码关键词>`
- 全局搜索：`https://www.youtube.com/results?search_query=<URL编码>`
  （精确短语用 `%22...%22` 包裹引号，如 `%22Complete+History+of+the+Second+World+War%22`）

## 提取关键数据

页面含 `var ytInitialData = {...};</script>`。用 Python json 解析后递归遍历：

- `videoRenderer`（经典结构）：
  - `videoId` → 视频 ID
  - `title.runs[].text` 或 `title.simpleText` → 标题
  - `lengthText.simpleText` → 时长
  - `viewCountText.simpleText` → 播放量
- `lockupViewModel`（新版结构）：
  - `contentId` → 视频 ID
  - `metadata.lockupMetadataViewModel.title.content` → 标题

```python
import re, json
html = open('page.html', encoding='utf-8', errors='ignore').read()
m = re.search(r'var ytInitialData = (\{.*?\});</script>', html, re.S)
data = json.loads(m.group(1))
def walk(node):
    if isinstance(node, dict):
        if 'videoRenderer' in node:
            vr = node['videoRenderer']
            t = vr.get('title', {})
            title = ''.join(r.get('text','') for r in t['runs']) \
                if isinstance(t, dict) and 'runs' in t \
                else (t.get('simpleText','') if isinstance(t, dict) else '')
            print(vr.get('videoId',''), '|', title)
        for v in node.values(): walk(v)
    elif isinstance(node, list):
        for v in node: walk(v)
walk(data)
```

## 系列发现流程（"下载其余部分"场景）

1. 当前视频标题含 "Part N" → 是系列的一部分
2. 抓当前视频页 → 相关视频里通常有 Part N+1（筛标题含 "Part" 的条目）
3. 抓频道搜索页 `@频道/search?query=<系列名>` → 确认系列全集
4. 全局搜索精确短语 → 排除其他频道的同名重传（不同频道可能做同名系列，注意区分）
5. 用 yt-dlp 探测 client（见 SKILL.md 的 bot 验证 pitfall）下载确认的 ID

## 陷阱

- **bash -c 里写复杂 Python 正则必炸**（反斜杠转义地狱）。多行逻辑写 .py 文件再 `python file.py`。
- HTML 里 JSON 可能被 `\uXXXX` 转义，Python `json.loads` 自动处理；只有从 HTML 文本抠
  单字段（如 `shortDescription`）时才需要 `unicode_escape`。
- `videoDetails` 块 JSON 可能被截断（"Expecting ',' delimiter"），优先解析 `ytInitialData`。
- curl 加 `--compressed`（否则可能收到 0 字节）；`-o` 输出到 home 目录而非 /tmp
  （MSYS /tmp 映射偶尔丢文件）。
