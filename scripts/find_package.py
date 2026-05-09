#!/usr/bin/env python3
"""
ตามหาพัสดุในกล้อง NVR
Usage:
  python3 scripts/find_package.py <id>
  python3 scripts/find_package.py --tracking 07B-16442-05
  python3 scripts/find_package.py <id> --frames-dir frames/custom
  python3 scripts/find_package.py --list
"""
import sys
import json
import base64
import argparse
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent.parent
CARRY_DIR = BASE_DIR / "carry"
FRAMES_DIR = BASE_DIR / "frames" / "scan"
DB_PATH = Path(__file__).parent / "packages.json"

FOUND_THRESHOLD = 0.0  # ใช้ Claude ตัดสิน


def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"packages": [], "next_id": 1001873}


def save_db(db: dict):
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def image_to_base64(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".png": "image/png", ".webp": "image/webp"}.get(suffix, "image/jpeg")
    return base64.standard_b64encode(path.read_bytes()).decode(), mime


def parse_timestamp(frame_name: str) -> str:
    """แปลง 20260413140000_001.jpg → 13/04/2026 14:00:00"""
    stem = Path(frame_name).stem
    ts = stem.split("_")[0]
    if len(ts) == 12:
        return f"{ts[6:8]}/{ts[4:6]}/{ts[:4]} {ts[8:10]}:{ts[10:12]}:00"
    return stem


def list_packages():
    db = load_db()
    pkgs = db["packages"]
    if not pkgs:
        print("ยังไม่มีพัสดุในระบบ")
        return
    print(f"{'ID':<10} {'Tracking':<20} {'ขนส่ง':<15} {'ห้อง':<6} {'คำอธิบาย'}")
    print("-" * 70)
    for p in pkgs:
        found = f" [{len(p['found_in_frames'])} frames]" if p["found_in_frames"] else ""
        print(f"{p['id']:<10} {p['tracking_number']:<20} {p['carrier']:<15} {p['room']:<6} {p['description']}{found}")


def find_package(pkg: dict, frames_dir: Path, save_results: bool = True):
    import anthropic

    ref_images = []
    for img_name in pkg["images"]:
        img_path = CARRY_DIR / img_name
        if img_path.exists():
            data, mime = image_to_base64(img_path)
            ref_images.append((data, mime, img_name))

    if not ref_images:
        print(f"ไม่พบภาพอ้างอิงสำหรับพัสดุ ID {pkg['id']}")
        return []

    frames = sorted(frames_dir.glob("*.jpg"))
    if not frames:
        print(f"ไม่พบ frames ใน {frames_dir}")
        return []

    print(f"\nตามหาพัสดุ ID {pkg['id']} — {pkg['tracking_number']} ({pkg['carrier']})")
    print(f"อ้างอิงจากภาพ: {[r[2] for r in ref_images]}")
    print(f"ค้นหาใน {len(frames)} frames ใน {frames_dir.relative_to(BASE_DIR)}")
    print()

    client = anthropic.Anthropic()

    # สร้าง ref image content blocks (ใช้ cache_control)
    ref_blocks = []
    for i, (data, mime, name) in enumerate(ref_images):
        ref_blocks.append({
            "type": "text",
            "text": f"ภาพอ้างอิงที่ {i+1} (ภาพพัสดุที่ต้องการหา — {name}):",
        })
        ref_blocks.append({
            "type": "image",
            "source": {"type": "base64", "media_type": mime, "data": data},
            "cache_control": {"type": "ephemeral"},
        })

    ref_blocks.append({
        "type": "text",
        "text": (
            f"พัสดุที่ต้องการหา:\n"
            f"- สี: {pkg['color']}\n"
            f"- ลักษณะ: {pkg['description']}\n"
            f"- ขนส่ง: {pkg['carrier']}\n\n"
            "สำหรับแต่ละภาพกล้อง NVR ที่ฉันส่งให้ ตอบเป็น JSON บรรทัดเดียว:\n"
            '{"found": true/false, "confidence": "high/medium/low", "location": "ตำแหน่งในภาพถ้าเจอ"}\n'
            "ตอบเฉพาะ JSON เท่านั้น"
        ),
    })

    found_frames = []
    total = len(frames)

    for i, frame_path in enumerate(frames, 1):
        frame_name = frame_path.name
        ts = parse_timestamp(frame_name)
        sys.stdout.write(f"\r  ตรวจสอบ frame {i}/{total}: {frame_name} ... ")
        sys.stdout.flush()

        frame_data, frame_mime = image_to_base64(frame_path)

        messages = [
            {
                "role": "user",
                "content": ref_blocks + [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": frame_mime, "data": frame_data},
                    }
                ],
            }
        ]

        try:
            resp = client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=64,
                messages=messages,
            )
            text = resp.content[0].text.strip()
            # parse JSON
            import re
            m = re.search(r"\{.*\}", text)
            if m:
                result = json.loads(m.group())
            else:
                result = {"found": False}
        except Exception as e:
            sys.stdout.write(f"error: {e}\n")
            continue

        if result.get("found"):
            conf = result.get("confidence", "?")
            loc = result.get("location", "")
            sys.stdout.write(f"✓ พบ! [{conf}] {loc}\n")
            found_frames.append({
                "frame": frame_name,
                "timestamp": ts,
                "confidence": conf,
                "location": loc,
            })
        else:
            sys.stdout.write("—\n")

    print()

    if found_frames:
        print(f"=== พบพัสดุใน {len(found_frames)} frames ===")
        for f in found_frames:
            print(f"  {f['timestamp']}  [{f['confidence']}]  {f['location']}")
            print(f"    frames/scan/{f['frame']}")
    else:
        print("ไม่พบพัสดุในช่วงเวลาที่ค้นหา")

    if save_results:
        db = load_db()
        for p in db["packages"]:
            if p["id"] == pkg["id"]:
                p["found_in_frames"] = found_frames
                p["last_searched"] = datetime.now().isoformat(timespec="seconds")
                break
        save_db(db)
        print(f"\nบันทึกผลลัพธ์ลงใน packages.json แล้ว")

    return found_frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ตามหาพัสดุในกล้อง NVR")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("id", nargs="?", type=int, help="Package ID")
    group.add_argument("--tracking", "-t", help="หมายเลข tracking")
    group.add_argument("--list", "-l", action="store_true", help="แสดงรายการพัสดุทั้งหมด")
    parser.add_argument("--frames-dir", default=str(FRAMES_DIR), help="โฟลเดอร์ frames")
    parser.add_argument("--no-save", action="store_true", help="ไม่บันทึกผลลัพธ์")
    args = parser.parse_args()

    if args.list:
        list_packages()
        sys.exit(0)

    db = load_db()

    if args.id is not None:
        matches = [p for p in db["packages"] if p["id"] == args.id]
    elif args.tracking:
        matches = [p for p in db["packages"] if args.tracking.lower() in p["tracking_number"].lower()]
    else:
        parser.print_help()
        sys.exit(1)

    if not matches:
        print("ไม่พบพัสดุในระบบ ลองใช้ --list เพื่อดูรายการ")
        sys.exit(1)

    frames_dir = Path(args.frames_dir)
    if not frames_dir.exists():
        print(f"ไม่พบโฟลเดอร์ frames: {frames_dir}")
        sys.exit(1)

    for pkg in matches:
        find_package(pkg, frames_dir, save_results=not args.no_save)
