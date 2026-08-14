# Multi-Region Asian YouTube Discovery

Proven query patterns for discovering high-view-count content across
Asian markets. Each region needs its own language-specific queries.

## Search Query Templates

### Korea (한국어)
```
메이크업 풀메이크업 긴영상
화장법 메이크업 튜토리얼
메이크업 풀영상
```

### Japan (日本語)
```
メイク フルメイク 長編
化粧 メイク動画 ロング
メイク 長時間
```

### Taiwan / Hong Kong / Chinese-speaking (中文)
```
化妆教程 完整版 长视频 美妆
美妆 化妆 详细教程 完整
新手化妆教学
```

### Malaysia / Southeast Asia (English + region hints)
```
malaysia makeup tutorial full length
makeup malaysia 化妆教程
```

### Cross-regional (English with region keywords)
```
korean makeup tutorial full length long
japanese makeup tutorial long video
taiwan makeup tutorial full
hong kong makeup tutorial long
```

## Execution Pattern

1. Run 8-12 queries across all relevant languages
2. Use `ytsearch15:` to `ytsearch30:` per query
3. Filter: duration >= 900s (15min), deduplicate by video ID
4. Batch-fetch view counts (flat-playlist doesn't include them)
5. Rank by view_count descending
6. Verify 1080p for top N candidates with `-F | grep "1920x1080"`
7. Take top 10-20 with regional diversity

## Common Gotchas

- Flat-playlist `view_count` is null — must batch-fetch with `--print`
- Videos with only 2160p in search results often have 1080p — verify with `-F`
- Non-English query results need manual title translation for Chinese filenames
