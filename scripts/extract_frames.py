#!/usr/bin/env python3
"""
แยก frames จาก NVR video เพื่อใช้ในการค้นหาพัสดุ
Usage:
  python3 scripts/extract_frames.py <video_path>
  python3 scripts/extract_frames.py raw-vedio/NVR_ch2_main_20260413140000_20260413150000.mp4
  python3 scripts/extract_frames.py --all            # แยกทุก video ใน raw-vedio/
  python3 scripts/extract_frames.py --date 20260414  # เฉพาะวันที่
Options:
  --fps N        จำนวน frames ต่อนาที (default: 1 = 1 frame ทุก 60 วิ)
  --out DIR      โฟลเดอร์ output (default: frames/scan)
  --workers N    จำนวน parallel processes (default: 80% ของ CPU cores)
"""
import sys
import subprocess
import argparse
import os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

def default_workers() -> int:
    """80% ของ CPU cores, อย่างน้อย 1"""
    return max(1, int((os.cpu_count() or 1) * 0.8))

BASE_DIR = Path(__file__).parent.parent
RAW_DIR = BASE_DIR / "raw-vedio"
FRAMES_DIR = BASE_DIR / "frames" / "scan"


def parse_video_timestamp(video_path: Path) -> str:
    """ดึง timestamp จากชื่อไฟล์ เช่น NVR_ch2_main_20260413140000_... → 20260413140000"""
    parts = video_path.stem.split("_")
    for p in parts:
        if len(p) == 14 and p.isdigit():
            return p
    return video_path.stem


def extract_frames(video_path: Path, out_dir: Path, fps_per_min: float = 1.0):
    """
    แยก frames จาก video
    fps_per_min=1 → 1 frame ทุก 60 วินาที
    fps_per_min=2 → 1 frame ทุก 30 วินาที
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = parse_video_timestamp(video_path)
    output_pattern = out_dir / f"{ts}_%03d.jpg"

    # คำนวณ fps จริง: fps_per_min frames ต่อ 60 วิ
    fps = fps_per_min / 60.0

    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-vf", f"fps={fps}",
        "-q:v", "2",
        str(output_pattern),
        "-y",
        "-loglevel", "error",
    ]

    print(f"  แยก frames: {video_path.name}")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"  ✗ error: {result.stderr[:200]}")
        return 0

    count = len(list(out_dir.glob(f"{ts}_*.jpg")))
    print(f"  ✓ {count} frames → {out_dir.relative_to(BASE_DIR)}/{ts}_*.jpg")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="แยก frames จาก NVR video")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("video", nargs="?", help="path ของ video file")
    group.add_argument("--all", action="store_true", help="แยกทุก video ใน raw-vedio/")
    group.add_argument("--date", help="เฉพาะวันที่ เช่น 20260414")
    parser.add_argument("--fps", type=float, default=1.0, help="frames ต่อนาที (default: 1)")
    parser.add_argument("--out", default=str(FRAMES_DIR), help="โฟลเดอร์ output")
    parser.add_argument("--workers", type=int, default=None, help="จำนวน parallel processes (default: 80%% ของ CPU cores)")
    args = parser.parse_args()

    out_dir = Path(args.out)

    if args.video:
        videos = [Path(args.video)]
    elif args.all:
        videos = sorted(RAW_DIR.glob("*.mp4"))
        print(f"พบ {len(videos)} video files")
    elif args.date:
        videos = sorted(RAW_DIR.glob(f"*{args.date}*.mp4"))
        print(f"พบ {len(videos)} video files สำหรับวันที่ {args.date}")
    else:
        parser.print_help()
        sys.exit(1)

    if not videos:
        print("ไม่พบ video files")
        sys.exit(1)

    videos = [v for v in videos if v.exists() or (print(f"ไม่พบไฟล์: {v}") or False)]

    if len(videos) == 1:
        total = extract_frames(videos[0], out_dir, fps_per_min=args.fps)
    else:
        workers = min(args.workers or default_workers(), len(videos))
        print(f"รัน {workers} processes พร้อมกัน (จาก {os.cpu_count()} cores)...")
        total = 0
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(extract_frames, v, out_dir, args.fps): v for v in videos}
            for fut in as_completed(futures):
                try:
                    total += fut.result()
                except Exception as e:
                    print(f"  ✗ {futures[fut].name}: {e}")

    print(f"\nสรุป: แยกได้ {total} frames ทั้งหมด")
