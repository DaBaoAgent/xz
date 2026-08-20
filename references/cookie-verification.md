# Cookie 验证记录 (2026-06-20)

## 关键 Cookie 字段

| 字段 | 用途 |
|------|------|
| SESSDATA | 登录会话（核心） |
| bili_jct | CSRF Token |
| DedeUserID | 用户ID（96088327） |

## 验证结果

### you-get + cookie → 1080P 解锁
```
$ you-get --cookies ~/.hermes/bilibili_cookies.txt --info BV1GJ411x7h7
    - format:        dash-flv-AVC
      quality:       高清 1080P avc1.640032
```

### yt-dlp + cookie → 412 消失，全格式可用
```
$ yt-dlp --cookies ~/.hermes/bilibili_cookies.txt --list-formats BV1GJ411x7h7
30080  mp4 1920x1080   25 |  66.58MiB 2629k  avc1.640032
100113 mp4 1920x1080   25 |  18.97MiB  749k  hev1.1.6.L150
100026 mp4 1920x1080   25 |  15.28MiB  604k  av01.0.08M.08
```

### 大会员检测：太阳系 (ss75753)
```
WARNING: Only preview format is available, you have to become a premium member
```
下载文件实际：360s / 52MB —— 确认为预览片段，非正片。

## 结论

当前 cookie 账号为普通用户（非大会员），可下载：
- 免费视频最高 1080P ✅
- 大会员视频仅预览 ❌（需换大会员账号 cookie）
