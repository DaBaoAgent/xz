# 磁力/BT 下载：aria2 + btdig + TPB（2026-12-05 实测）

YouTube 之外的补片通道：找不到片源、只剩种子的纪录片/老片/素材包，用磁力搜。
两个搜索源各有硬伤，正解是「TPB 拿做种数 + btdig 拿冷门货」合并去重。

- 搜+下脚本：`scripts/magnet_search.py`、`scripts/magnet_download.py`
- 引擎：aria2c（DHT + PEX，无需客户端 GUI）

## 1. 安装 aria2

```powershell
winget install --id aria2.aria2 --exact --accept-package-agreements --accept-source-agreements
# 装完 PATH 要新开 shell 才生效；脚本自己会去 WinGet Packages 目录兜底找 aria2c.exe
```
```bash
sudo apt install -y aria2     # Linux
```

验证：`aria2c --version` → 1.37.0。

## 2. 搜索源实测

### TPB（apibay.org，JSON，首选）

```
https://apibay.org/q.php?q=<关键词>&cat=<分类>
```

返回 JSON 数组，字段 `name / info_hash / seeders / leechers / size / num_files / added / category`。
分类常用：`0` 全部、`201` 电影、`207` 高清电影、`205` 剧集、`208` 高清剧集、`211` 剧集打包、`601` 电子书。

- 无结果时返回 `info_hash = 000...0`、`name = "No results returned"` 的占位行，**必须过滤掉**。
- 中文关键词召回差，用英文/原名 + 年份；纪录片类加 `documentary`、`BBC`、`PBS`、`NOVA`。
- 国内可直连，不需要代理。

### btdig（HTML 抓取，冷门/老种子的唯一来源）

```
https://btdig.com/search?q=<关键词>&p=<页码，0 起>
```

结果块 `<div class="one_result">`，逐块取：

| 数据 | 选择器 |
|------|--------|
| 名称 | `class="torrent_name"` 内的 `<a>`（**含 `<b>` 高亮标签，必须去标签**） |
| 体积 | `class="torrent_size"` |
| 文件数 | `class="torrent_files"` |
| 发现时间 | `class="torrent_age"`（韩语界面，如「1년 전 발견」） |
| 磁力链 | `href="magnet:?xt=...&dn=..."`，**HTML 实体 `&amp;` 要反转义** |
| infohash | 详情页 `https://btdig.com/<40位hex>/<slug>` |

**btdig 没有 seeders 数据**——只能靠 TPB 的做种数判断死活，或直接开下看能不能连上 peer。

### bitsearch（btdig 被打死时的替补，2026-12-05 实测）

```
https://bitsearch.to/search?q=<关键词>&page=<页码，1 起>
```

结果卡 `class="torrent-result-card"`，可取：

| 数据 | 选择器 |
|------|--------|
| infohash | `href="/download/torrent/<40位hex>` |
| 名称 | `<a data-listed-torrent="...">名称</a>` |
| 体积 / 日期 | `fa-download` / `fa-calendar` 图标后的 `<span>` |
| 做种 / 吸血 | `data-swarm-field="seeders"` / `="leechers"` |

直连可用、不 429，代价是资源偏旧、`seeders=0` 的条目多。用 `--source bitsearch`
（或 `--source tpb,btdig,bitsearch` 三源合并）。

### ⚠️ btdig 的 429 是常态，不是故障

- 首页/搜索接口会返回 **HTTP 200 + `<h1>Too Many Requests</h1>`（30 字节）**，按 IP 令牌桶限流。
- 连打 2-3 次就进冷却，冷却期实测 **≥ 3 分钟**（多次探测最长到 30 分钟仍未解除）。
  所以脚本遇到 429 **不重试、立刻换线路/放弃**——多等几十秒没用，只会白卡住交互。
- **国内直连 btdig 基本 timeout**（TCP 被丢包），走系统代理（`127.0.0.1:15715`）才通。
  脚本默认自动读 `HKCU\...\Internet Settings` 的系统代理，线路顺序是「代理 → 直连」，
  一条不成换另一条。
- 所以 **btdig 只做兜底**：TPB 有货就别碰 btdig；必须用时一次搜一个词，别循环批量搜。
  被 429 后直接 `--source tpb,bitsearch` 换替补源，别再打 btdig。

## 3. 用法

### 一条命令：搜 → 挑 → 后台下

```powershell
python scripts/magnet_download.py search "BBC planet earth 1080p" --source tpb `
    --limit 10 --pick 2 --dir "E:\磁力\地球脉动"
```

- `--pick` 用 `magnet_search.py` 打印的序号（1 起，可 `1,3`）。
- 不给 `--pick` 就只打表，看清单再决定。

### 分开用

```powershell
# 只要候选清单（含完整磁力链）
python scripts/magnet_search.py "ken burns vietnam war" --source tpb,btdig --json picks.json

# 从磁链表批量下
python scripts/magnet_download.py add --input magnets.txt --dir "E:\磁力\越战"

# 只看进度 / 停任务
python scripts/magnet_download.py status --dir "E:\磁力\越战"
python scripts/magnet_download.py stop   --dir "E:\磁力\越战"
```

### 常用开关

| 开关 | 用途 |
|------|------|
| `--metadata-only` | 只取 `.torrent`（几秒），用来验证种子死活，不占盘 |
| `--select-file 2,3` | 只下 torrent 里的第 2、3 个文件（先用 `aria2c -S x.torrent` 看序号） |
| `--limit-rate 5M` | 限速，别把整条带宽占死 |
| `--proxy http://127.0.0.1:15715` | 让 aria2 走代理（国外 tracker 握手更顺） |
| `--check-integrity` | 续传前校验（**默认关闭**，见坑 1） |
| `--foreground` | 前台跑，调试用 |

## 4. aria2 参数为什么这么配

| 参数 | 原因 |
|------|------|
| `--seed-time=0` | 下完立刻停，不做种、不占上行 |
| `--bt-save-metadata=true` | 顺手把 `.torrent` 落盘，下次不用重新解析磁力 |
| `--enable-dht=true` `--dht-listen-port=6881-6999` | 只靠 tracker 的磁力经常连不上，DHT 是主力 |
| `--enable-peer-exchange=true` | PEX 补 peer，冷门种子提速明显 |
| `--bt-tracker=<8 个公共 UDP tracker>` | 磁力自带 tracker 常常是死的，追加公共列表 |
| `--max-concurrent-downloads=1` | BT 串行，多任务抢 peer 反而都慢 |
| `--file-allocation=none` | 机械盘/NTFS 不预分配，秒开；代价是生成等长稀疏文件 |
| `--bt-stop-timeout=1800` | 半小时连不上 peer 自动放弃，不无限挂着 |
| `--save-session` + `--save-session-interval=60` | 崩了/重启可续 |
| `--continue=true` | 断点续传 |

## 5. 静默后台怎么做的

- Windows：外层 `python` 先用 **`pythonw.exe`** 重启自己（`CREATE_NO_WINDOW | DETACHED_PROCESS`），
  inner 进程再用同样的 flags 起 `aria2c` —— 全程无控制台窗口。
- Linux：`start_new_session=True`（等价 setsid），脱离终端，关 shell 不影响。
- 进度不依赖 RPC：aria2 的 `[#gid 1.2MiB/2GiB(59%) CN:7]` 进度行只打到 stdout，
  被重定向进 `_xz/launcher.log`；`status` 同时读 `launcher.log` 和 `aria2.log`。
- 每个下载目录下的状态：`_xz/job.json`（pid/磁力/时间）、`_xz/aria2.log`、`_xz/launcher.log`、`_xz/session.txt`。

## 6. 坑（都是实测踩出来的）

1. **`--check-integrity=true` 会让全新任务直接报 Checksum error 并停掉**
   （多文件种子刚建出 0 字节占位文件就被拿去校验）。默认关掉，只在手动改过文件后续传时开。
2. **`--select-file` 仍会把整包所有文件建成等长稀疏文件**，`dir` 看着 900MB 实际只下了几百 KB。
   别用资源管理器体积判断进度，看 `status` 的完成数。
3. `magnet:` 里的 `&` 在 PowerShell 里必须加引号，否则被当命令分隔符。
4. 磁力缺 `dn=`/`tr=` 也能下：脚本统一补 8 个公共 tracker；只有 `btih` 就够了。
5. 同名目录已存在时 aria2 会把新文件塞进子目录（`--auto-file-renaming=false` + `--allow-overwrite=false`），
   重下前先清目录。
6. `status` 的「运行中」判断是按 `job.json` 里的 pid 查 `tasklist`；
   机器重启后 pid 失效会显示「已退出」，但 `session.txt` 可用来续传。
7. **版权**：这条管线只用于公有领域/CC/已授权素材（如 Blender 开源片、Ubuntu ISO）。
   拿它下院线片/付费内容是用户自己的责任，脚本不做任何站点白名单判断。
