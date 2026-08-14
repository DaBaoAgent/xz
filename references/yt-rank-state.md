# ~/yt-rank 状态目录 — 纪录片批量下载的中间产物仓库

`C:\Users\xxx13\yt-rank\`（Windows 下 `~/yt-rank`）保存每次"搜索→筛选→下载→命名"
流水线的全部中间产物。**分批续下载（第N1-N2名）直接在这里取数，不要重新搜索。**

## 文件清单（2026-08 快照）

| 文件 | 作用 |
|---|---|
| `search1.py` | Phase A 搜索：10组查询 `ytsearch30` 合并去重 → 筛 duration>=1800s → `candidates.json` |
| `candidates.json` | 270个候选，按播放量降序。字段：`id/title/duration/view_count/description/channel/url` |
| `final50.json` | 前50名 + 1080p可用性探测结果，结构 `[[video_dict, height], ...]` |
| `tasks.json` | 下载任务：`rank/cn(中文名)/url/en(英文原名)`，rank从1起 |
| `batch_download.py` | 串行下载器：1080P+en字幕→`NN-中文名/`子目录，已存在跳过，日志 `download.log` |
| `check1080.py` | 1080p 探测（`--print "%(id)s|%(height)s"`） |
| `make_doc.py` / `parse_doc.py` / `parse_series.py` | 榜单文档生成/解析（parse_doc 现并入 batch_download.py 的 `parse_doc()`） |
| `robust_dl.sh` | 防bot重试：探测→下载→被拦等60s重试，最多15轮；`DIR` 变量示例 `E:/油管/新选题2/09-...` |
| `batch_run2.log` / `download.log` / `robust_dl.log` | 运行日志 |

## 查询集（search1.py 内，2026-08 实测有效）

```
full documentary history
documentary war history
prison documentary
ancient civilization documentary
wildlife nature documentary full
shipwreck documentary
megaproject engineering documentary
battle documentary
archaeology documentary
disaster documentary history
```

## 分批切片公式

- 第N1-N2名 = `candidates[n1-1:n2]`（Python 切片，0基）
- 例：第51-100名 = `candidates[50:100]` → 50条，播放量区间约 115万~276万
- 排名以候选池快照为准，不随下载日期的播放量漂移

## 命名规范（纪录片榜单模式）

- 子目录：`NN-中文名/`（如 `01-亚述人：铁之帝国`），NN 两位编号按播放量降序
- 与素材库模式（平铺 `NN-中文标题-XX万播放.ext`）不同，纪录片榜单**用子目录、播放量不进文件名**
- 中文名由标题批量翻译生成（百炼 kimi-k3）

## 环境注意（2026-08-03 实测）

- 历史脚本 BASE 指向 `E:\油管\新选题2`，但**本机只有 C/D 盘**（`df -h` 确认）——旧输出在别的机器/盘符。
  复用脚本前先验证目标路径存在，新批次目录由用户指定（如 `D:\新选题50-100`）。
- 50片长纪录片 1080p 合计约 40-80GB，开工前查磁盘余量。
