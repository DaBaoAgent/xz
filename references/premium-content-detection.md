# B站大会员内容检测流程

## 识别标志

yt-dlp 下载时看到这条警告：
```
WARNING: [BiliBiliBangumi] Only preview format is available, you have to become a premium member
```

## 验证四步

```bash
# 1. 下载一集试看
yt-dlp --cookies ~/.hermes/bilibili_cookies.txt -f 80 \
  -o "test.mp4" "https://www.bilibili.com/bangumi/play/epXXXXXX"

# 2. 检查实际时长（秒）
ffprobe -v quiet -show_entries format=duration -of csv=p=0 test.mp4

# 3. 判断
#    < 600s → 预览片段 → 需要大会员
#    > 3000s → 完整正片 → 正常

# 4. 清理
rm test.mp4
```

## 典型数值

| 类型 | 文件大小 | 时长 | 码率 |
|------|---------|------|------|
| 预览片(1080P) | ~52MB | 360s | 1.2Mbps |
| 正片(1080P) | 2-5GB | 3000-3600s | 5-10Mbps |

## 解决方案

1. **开通大会员**后重新导出 cookie → 完整下载
2. **换免费纪录片** → 搜索非大会员内容
3. **换渠道** → 纪录片之家(jlpzj.net)、Internet Archive 等
