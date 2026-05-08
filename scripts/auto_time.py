#!/usr/bin/env python3
"""
Auto-extract time range from video by reading the Windows clock in the
bottom-right corner of first/last frames via Qwen2.5-VL (DashScope).

Usage:
    python3 auto_time.py <video.mp4>                   # print start end
    python3 auto_time.py <video.mp4> --run             # also run extract_logs
    python3 auto_time.py <video.mp4> -d /path/to/logs  # specify log directory

Requires:
    - ffmpeg / ffprobe
    - DASHSCOPE_API_KEY environment variable
      Get one at: https://bailian.console.alibabacloud.com/ (登录后 → API-KEY)
"""

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import requests


DASHSCOPE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
MODEL = "qwen-vl-max"

PROMPT = """Look at this screenshot. In the bottom-right corner there is a Windows system clock showing the current time in HH:MM:SS format.

Read ONLY the time from the bottom-right corner. Return ONLY the time in this exact format: HH:MM:SS

If you cannot find the time, return: UNKNOWN"""


def extract_frames(video_path: str, tmpdir: str) -> tuple[str, str]:
    """Extract first and last frames from video. Returns (first_path, last_path)."""
    first = os.path.join(tmpdir, "first_frame.jpg")
    last = os.path.join(tmpdir, "last_frame.jpg")

    # First frame
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-vframes", "1", "-q:v", "2", first],
        capture_output=True, check=True, timeout=30,
    )

    # Last frame: seek from end
    subprocess.run(
        ["ffmpeg", "-y", "-sseof", "-1", "-i", video_path, "-vframes", "1", "-q:v", "2", last],
        capture_output=True, check=True, timeout=30,
    )

    return first, last


def image_to_base64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def read_time_from_frame(image_path: str, api_key: str) -> str | None:
    """Send frame to Qwen-VL, return 'HH:MM:SS' or None."""
    b64 = image_to_base64(image_path)

    payload = {
        "model": MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": PROMPT},
            ],
        }],
        "temperature": 0.1,
        "max_tokens": 50,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(DASHSCOPE_URL, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    content = data["choices"][0]["message"]["content"].strip()
    # Extract HH:MM:SS pattern
    import re
    m = re.search(r"(\d{1,2}:\d{2}:\d{2})", content)
    if m:
        return m.group(1)
    return None


def compute_time_range(first_time: str, last_time: str) -> tuple[str, str]:
    """Normalize and return (start, end) ensuring start <= end."""
    return first_time, last_time


def format_compact(hms: str) -> str:
    """'14:17:16' → '141716'"""
    return hms.replace(":", "")


def main():
    import argparse
    p = argparse.ArgumentParser(description="Auto-extract time range from video via AI")
    p.add_argument("video", help="Path to video file")
    p.add_argument("--run", "-r", action="store_true",
                   help="Also run extract_logs after getting time range")
    p.add_argument("--log-dir", "-d", default=".",
                   help="Directory containing log files (default: current dir)")
    p.add_argument("--api-key", help="DashScope API key (or set DASHSCOPE_API_KEY env var)")
    args = p.parse_args()

    api_key = args.api_key or os.environ.get("DASHSCOPE_API_KEY")
    if not api_key:
        print("错误：需要 DASHSCOPE_API_KEY 环境变量或 --api-key 参数")
        print("获取地址：https://bailian.console.alibabacloud.com/ （登录 → 右上角头像 → API-KEY）")
        sys.exit(1)

    video_path = Path(args.video).resolve()
    if not video_path.exists():
        print(f"错误：视频文件不存在: {video_path}")
        sys.exit(1)

    print(f"处理视频: {video_path.name}")

    with tempfile.TemporaryDirectory() as tmpdir:
        # Step 1: Extract frames
        print("  [1/3] 提取首尾帧...")
        first_frame, last_frame = extract_frames(str(video_path), tmpdir)

        # Step 2: OCR time from frames
        print("  [2/3] AI 读取时间戳...")
        start_time = read_time_from_frame(first_frame, api_key)
        end_time = read_time_from_frame(last_frame, api_key)

        if not start_time or not end_time:
            print("错误：无法从视频帧中读取时间戳")
            if not start_time:
                print("  首帧时间读取失败")
            if not end_time:
                print("  尾帧时间读取失败")
            sys.exit(1)

    # Step 3: Output
    print(f"  [3/3] 时间区段: {start_time} → {end_time}")
    desc = video_path.stem
    # Strip any existing time prefix
    import re as _re
    desc = _re.sub(r"^[【\[][^】\]]+[-—][^】\]]+[】\]]", "", desc).strip()

    compact_start = format_compact(start_time)
    compact_end = format_compact(end_time)
    print(f"  文件名前缀: [{compact_start}-{compact_end}]")
    print(f"  描述: {desc}")
    print()
    print(f"  --time \"{start_time}\" \"{end_time}\" -o \"{desc}\"")

    if args.run:
        log_dir = Path(args.log_dir).resolve()
        script_dir = Path(__file__).resolve().parent
        extract_script = script_dir / "extract_logs.py"
        if not extract_script.exists():
            print(f"错误：找不到 extract_logs.py: {extract_script}")
            sys.exit(1)
        print()
        print("  → 执行日志提取...")
        subprocess.run([
            sys.executable, str(extract_script),
            str(log_dir), "--time", start_time, end_time, "-o", desc,
        ])


if __name__ == "__main__":
    main()
