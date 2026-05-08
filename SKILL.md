---
name: log-video-align
description: >
  从嵌入式设备日志中按时间区段提取匹配的日志行。当用户有日志txt（每行以 [YYYY-MM-DD HH:MM:SS.微秒] 开头）
  需要按时间区段提取日志时使用。
  触发词：日志提取、按时间提取日志、日志对齐视频、匹配日志、extract logs、
  用户提到 mp4 和 txt 日志需要时间对齐、查某个时间段的日志、自动提取视频时间。
---

# 日志-视频时间对齐

## 优先级规则

时间区段来源按以下优先级确定（高到低）：

1. **用户直接指定**（对话中说"查 14:17 到 14:18"）→ `--time`
2. **AI 自动提取**（从视频帧读取时间戳，无需人工标注）→ `auto_time.py --run`
3. **配置文件**（如 `problems.txt`）→ `--config`
4. **视频文件名解析**（扫描目录 .mp4）→ 默认批量模式
5. **都没有 → 提醒用户提供时间信息**

在对话中，如果用户给出了具体时间范围，直接用 `--time`。如果用户要求"自动提取时间"，用 `auto_time.py`。

## 模式和命令

所有模式生成的视频和 txt 文件名统一为 `[HHMMSS-HHMMSS]描述.ext`（Windows 兼容，不含冒号）。

### 模式 0: AI 自动提取（新增，优先级第 2）

从视频首尾帧自动读取时间戳，无需人工标注。需要 `DASHSCOPE_API_KEY` 环境变量。

```bash
# 仅获取时间范围
python3 <skill-dir>/scripts/auto_time.py <视频.mp4>

# 获取时间范围 + 自动提取日志
python3 <skill-dir>/scripts/auto_time.py <视频.mp4> --run -d <日志目录>
```

依赖：ffmpeg、Qwen2.5-VL（百炼 API，免费额度够用）。

### 模式 1: 直接指定（优先级最高）

```bash
python3 <skill-dir>/scripts/extract_logs.py <目录> --time "14:17:16" "14:17:39" -o 输出名
```

输出自动加 `[HHMMSS-HHMMSS]` 前缀。

### 模式 2: 配置文件

配置文件每行 `开始时间 结束时间 描述`。脚本会根据描述自动匹配同目录下的 mp4 视频，并将视频和 txt 统一重命名。

```bash
python3 <skill-dir>/scripts/extract_logs.py <目录> --config problems.txt [--overwrite]
```

### 模式 3: 批量模式（视频文件名）

扫描目录下所有 mp4，解析文件名中的时间区段，提取日志，统一命名。

```bash
python3 <skill-dir>/scripts/extract_logs.py <目录> [--overwrite]
```

`--no-rename` 可跳过视频重命名。

## 支持的时间格式

- `14:17:16` / `14:17`（冒号，秒默认 00）
- `14点17分16秒` / `14点17分`（中文，秒默认 00）
- `141716`（紧凑格式，Windows 文件名兼容）
- 起止格式可混用：`14点17分-14:17:39`

## 关键行为

- 时间匹配：只比对 HH:MM:SS，闭区间
- 日志逐行扫描，大文件无内存压力
- 自动排除 `[HHMMSS-HHMMSS]` 格式的输出文件
- 配置文件中的描述用于匹配同名视频，匹配后两者统一命名
