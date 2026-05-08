#!/usr/bin/env python3
"""Extract log lines matching time ranges.

Priority (highest to lowest):
  1. --time "HH:MM:SS" "HH:MM:SS"          (user specifies directly)
  2. --config problems.txt                   (config file)
  3. video filename parsing                  (batch scan .mp4 files)
  4. warn user if no time info available

Output naming: [HHMMSS-HHMMSS]description.ext  (Windows-safe, no colons)
"""

import re
import sys
from pathlib import Path


# ─── time parsing ──────────────────────────────────────────────────────────

def _parse_single(s: str) -> str | None:
    """Parse '14:17:16', '14:17', '14点17分16秒', '14点17分', '141716' → 'HH:MM:SS'."""
    s = s.strip()
    if m := re.match(r"^(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$", s):
        return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}:{int(m.group(3) or 0):02d}"
    if m := re.match(r"^(\d{1,2})点(\d{1,2})分(?:(\d{1,2})秒)?$", s):
        return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}:{int(m.group(3) or 0):02d}"
    if m := re.match(r"^(\d{2})(\d{2})(\d{2})$", s):
        return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}:{int(m.group(3)):02d}"
    return None


def parse_time_range(text: str) -> tuple[str | None, str | None]:
    """Extract (start, end) 'HH:MM:SS' from text (looks inside 【】 or [] first)."""
    m = re.search(r"[【\[](.+?)[】\]]", text)
    inner = m.group(1) if m else text
    parts = re.split(r"\s*[-—]\s*", inner, maxsplit=1)
    if len(parts) != 2:
        return None, None
    return _parse_single(parts[0]), _parse_single(parts[1])


# ─── naming ────────────────────────────────────────────────────────────────

# Matches any bracketed time prefix: 【...-...】 or [...-...]
_TIME_PREFIX_RE = re.compile(r"^[【\[][^】\]]+[-—][^】\]]+[】\]]")
# Matches our output format: [HHMMSS-HHMMSS]
_OUTPUT_PREFIX_RE = re.compile(r"^\[\d{6}-\d{6}\]")


def _hms_compact(hms: str) -> str:
    """'14:17:16' → '141716'"""
    return hms.replace(":", "")


def strip_time_prefix(filename: str) -> str:
    """Remove any existing time prefix from filename, return clean stem."""
    s = Path(filename).stem
    s = _TIME_PREFIX_RE.sub("", s).strip()
    return s


def unified_name(start: str, end: str, desc: str, ext: str) -> str:
    """[HHMMSS-HHMMSS]desc.ext"""
    return f"[{_hms_compact(start)}-{_hms_compact(end)}]{desc}{ext}"


def is_output_file(path: Path) -> bool:
    return bool(_OUTPUT_PREFIX_RE.search(path.name))


# ─── log scanning ──────────────────────────────────────────────────────────

def extract_from_logs(log_files: list[Path], start: str, end: str):
    ts_re = re.compile(r"\[[\d-]+\s+([\d:.]+)")
    for log_path in log_files:
        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = ts_re.match(line)
                if m and start <= m.group(1)[:8] <= end:
                    yield line


def find_log_files(directory: Path, exclude_stems: set[str]) -> list[Path]:
    return [f for f in sorted(directory.glob("*.txt"))
            if f.stem not in exclude_stems and not is_output_file(f)]


# ─── video matching ────────────────────────────────────────────────────────

def find_matching_video(desc: str, mp4_files: list[Path]) -> Path | None:
    """Find an mp4 whose stem overlaps with desc. Returns best match or None."""
    desc_lower = desc.lower()
    best, best_score = None, 0
    for mp4 in mp4_files:
        stem_lower = mp4.stem.lower()
        # prefer desc contained in stem or vice versa
        if desc_lower in stem_lower:
            score = len(desc_lower)
        elif stem_lower in desc_lower:
            score = len(stem_lower)
        else:
            continue
        if score > best_score:
            best, best_score = mp4, score
    return best


# ─── mode: batch (video filenames) ─────────────────────────────────────────

def batch_extract(directory: Path, overwrite: bool = False, rename_video: bool = True):
    mp4_files = sorted(directory.glob("*.mp4"))
    if not mp4_files:
        print("错误：目录中没有找到 .mp4 文件。请在视频文件名中加上时间区段，如：")
        print("  [141716-141739]问题描述.mp4")
        print("  【14:17-14:18】问题描述.mp4")
        return

    log_files = find_log_files(directory, {f.stem for f in mp4_files})
    if not log_files:
        print("错误：没有找到日志 .txt 文件。")
        return

    print(f"找到 {len(mp4_files)} 个视频, {len(log_files)} 个日志文件:")
    for lf in log_files:
        print(f"  {lf.name} ({lf.stat().st_size / 1024 / 1024:.1f} MB)")

    total = skipped = 0
    for mp4 in mp4_files:
        start, end = parse_time_range(mp4.name)
        if start is None:
            print(f"跳过: {mp4.name} （未能解析时间区段）")
            skipped += 1
            continue

        desc = strip_time_prefix(mp4.name)
        out_path = directory / unified_name(start, end, desc, ".txt")

        if out_path.exists() and not overwrite:
            print(f"跳过: {out_path.name} （已存在）")
            continue

        lines = list(extract_from_logs(log_files, start, end))
        out_path.write_text("".join(lines), encoding="utf-8")
        print(f"  [{start} -> {end}] {desc} => {len(lines)} 行 -> {out_path.name}")

        if rename_video and mp4.name != unified_name(start, end, desc, ".mp4"):
            new_mp4 = directory / unified_name(start, end, desc, ".mp4")
            mp4.rename(new_mp4)
            print(f"    视频已重命名: {mp4.name} -> {new_mp4.name}")

        total += len(lines)

    print(f"完成。共提取 {total} 行。")
    if skipped:
        print(f"警告：{skipped} 个视频未能解析时间区段。")


# ─── mode: config file ─────────────────────────────────────────────────────

def parse_config(path: Path) -> list[tuple[str, str, str, Path | None]]:
    """Parse config. Returns list of (start, end, desc, matched_mp4_or_None)."""
    entries = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 2)
            if len(parts) < 2:
                print(f"  [warn] 第{lineno}行: 至少需要开始和结束时间，得到: {line}")
                continue
            s, e = _parse_single(parts[0]), _parse_single(parts[1])
            if s is None or e is None:
                print(f"  [warn] 第{lineno}行: 无法解析时间，得到: {line}")
                continue
            desc = parts[2] if len(parts) > 2 else ""
            entries.append((s, e, desc))
    return entries


def config_extract(directory: Path, config_path: Path, overwrite: bool = False, rename_video: bool = True):
    if not config_path.exists():
        print(f"错误：配置文件不存在: {config_path}", file=sys.stderr)
        sys.exit(1)

    entries = parse_config(config_path)
    if not entries:
        print("错误：配置文件中没有有效条目。格式: HH:MM:SS HH:MM:SS 描述")
        return

    mp4_files = sorted(directory.glob("*.mp4"))
    out_stems = {Path(unified_name(s, e, d, ".txt")).stem for s, e, d in entries}
    out_stems.add(config_path.stem)
    log_files = find_log_files(directory, out_stems)

    if not log_files:
        print("错误：没有找到日志 .txt 文件。")
        return

    print(f"找到 {len(entries)} 条配置, {len(log_files)} 个日志文件:")
    for lf in log_files:
        print(f"  {lf.name} ({lf.stat().st_size / 1024 / 1024:.1f} MB)")

    total = 0
    for start, end, desc in entries:
        out_path = directory / unified_name(start, end, desc, ".txt")
        if out_path.exists() and not overwrite:
            print(f"跳过: {out_path.name} （已存在）")
            continue

        lines = list(extract_from_logs(log_files, start, end))
        out_path.write_text("".join(lines), encoding="utf-8")
        print(f"  [{start} -> {end}] {desc} => {len(lines)} 行 -> {out_path.name}")

        # Try to find and rename matching video
        if rename_video:
            matched = find_matching_video(desc, mp4_files)
            if matched:
                target = unified_name(start, end, desc, ".mp4")
                if matched.name != target:
                    new_mp4 = directory / target
                    matched.rename(new_mp4)
                    print(f"    视频已重命名: {matched.name} -> {new_mp4.name}")

        total += len(lines)

    print(f"完成。共提取 {total} 行。")


# ─── mode: direct time ─────────────────────────────────────────────────────

def direct_extract(directory: Path, start_raw: str, end_raw: str, output: str):
    start = _parse_single(start_raw)
    end = _parse_single(end_raw)
    if start is None:
        print(f"错误：无法解析开始时间 '{start_raw}'", file=sys.stderr)
        print("支持格式: 14:17:16 / 14:17 / 14点17分16秒 / 14点17分", file=sys.stderr)
        sys.exit(1)
    if end is None:
        print(f"错误：无法解析结束时间 '{end_raw}'", file=sys.stderr)
        print("支持格式: 14:17:16 / 14:17 / 14点17分16秒 / 14点17分", file=sys.stderr)
        sys.exit(1)

    log_files = sorted(directory.glob("*.txt"))
    if not log_files:
        print("错误：目录中没有 .txt 文件。")
        sys.exit(1)

    # Auto-add [HHMMSS-HHMMSS] prefix if not present
    out_stem = Path(output).stem
    if not _OUTPUT_PREFIX_RE.search(out_stem):
        out_stem = f"[{_hms_compact(start)}-{_hms_compact(end)}]{out_stem}"
    out_path = Path(f"{out_stem}.txt")

    lines = list(extract_from_logs(log_files, start, end))
    out_path.write_text("".join(lines), encoding="utf-8")
    print(f"[{start} -> {end}] => {len(lines)} 行 -> {out_path.name}")


# ─── main ───────────────────────────────────────────────────────────────────

def main():
    import argparse

    p = argparse.ArgumentParser(description="按时间区段从日志提取匹配行")
    p.add_argument("directory", nargs="?", default=".", help="包含日志的目录")
    p.add_argument("--overwrite", action="store_true", help="覆盖已存在的输出文件")
    p.add_argument("--no-rename", action="store_true", help="不重命名视频文件")

    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--time", nargs=2, metavar=("开始", "结束"),
                      help="直接指定时间范围（优先级最高）")
    mode.add_argument("--config", "-c", metavar="文件",
                      help="配置文件路径（优先级次之）")

    p.add_argument("--output", "-o", default="extracted.txt", help="--time 模式的输出文件名")
    p.add_argument("--help-config", action="store_true", help="显示配置文件格式说明")
    args = p.parse_args()

    if args.help_config:
        print("""配置文件格式（每行一个条目）:

    开始时间 结束时间 描述

支持的时间格式:
    14:17:16    14:17    14点17分16秒    14点17分

'#' 开头 = 注释，空行忽略。

示例 problems.txt:
    # 自转回正问题
    14:17:16 14:17:39 自转回正多转一圈
    16:24:28 16:24:42 侧面有效范围外角度异常直行3米
    16:36 16:37 自转回正转过头

执行:
    python3 extract_logs.py . --config problems.txt

脚本会根据描述自动匹配同名视频文件，并将视频和 txt 统一命名为:
    [HHMMSS-HHMMSS]描述.ext  （Windows 兼容，不含冒号）""")
        return

    directory = Path(args.directory).resolve()
    if not directory.is_dir():
        print(f"错误：不是有效目录: {directory}", file=sys.stderr)
        sys.exit(1)

    rename = not args.no_rename

    # Priority: --time > --config > video filenames (batch)
    if args.time:
        direct_extract(directory, args.time[0], args.time[1], args.output)
    elif args.config:
        config_extract(directory, Path(args.config), args.overwrite, rename)
    else:
        batch_extract(directory, args.overwrite, rename)


if __name__ == "__main__":
    main()
