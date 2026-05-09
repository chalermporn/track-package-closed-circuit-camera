#!/usr/bin/env python3
"""
เพิ่มพัสดุใหม่เข้าระบบ
Usage: python3 scripts/add_package.py <image_path> [--id ID]
"""
import sys
import os
import json
import re
import shutil
import base64
import argparse
import urllib.request
from pathlib import Path
from datetime import datetime

BASE_DIR     = Path(__file__).parent.parent
CARRY_DIR    = BASE_DIR / "carry"
DB_PATH      = Path(__file__).parent / "packages.json"

OLLAMA_URL   = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "")


def load_db():
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"packages": [], "next_id": 1001873}


def save_db(db):
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def image_to_base64(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    mime = {"jpg": "image/jpeg", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".png": "image/png", ".webp": "image/webp"}.get(suffix, "image/jpeg")
    return base64.standard_b64encode(path.read_bytes()).decode(), mime


LABEL_PROMPT = (
    "อ่านข้อมูลจากฉลากพัสดุในภาพ แล้วตอบเป็น JSON เท่านั้น:\n"
    "{\n"
    '  "tracking_number": "หมายเลขพัสดุ",\n'
    '  "carrier": "ชื่อบริษัทขนส่ง เช่น Flash Express, Kerry, J&T, ไปรษณีย์ไทย",\n'
    '  "recipient_name": "ชื่อผู้รับ (ปิดบังตัวเลขโทรศัพท์)",\n'
    '  "room": "ห้องหรือรหัสปลายทาง เช่น C13",\n'
    '  "color": "สีหลักของบรรจุภัณฑ์",\n'
    '  "description": "คำอธิบายสั้น เช่น ถุงสีชมพูลายหัวใจ"\n'
    "}"
)

_EMPTY = {"tracking_number": "unknown", "carrier": "unknown",
          "recipient_name": "", "room": "", "color": "", "description": ""}


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            pass
    return _EMPTY.copy()


def extract_label_info_ollama(image_path: Path) -> dict:
    data, _ = image_to_base64(image_path)
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": LABEL_PROMPT,
        "images": [data],
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        text = json.loads(resp.read())["response"].strip()
    return _parse_json(text)


def extract_label_info_api(image_path: Path) -> dict:
    import anthropic
    client = anthropic.Anthropic()
    data, mime = image_to_base64(image_path)
    resp = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}},
                {"type": "text",  "text": LABEL_PROMPT},
            ],
        }],
    )
    return _parse_json(resp.content[0].text.strip())


def extract_label_info(image_path: Path) -> dict:
    if OLLAMA_MODEL:
        return extract_label_info_ollama(image_path)
    return extract_label_info_api(image_path)


def add_package(image_path: str, pkg_id: int | None = None):
    src = Path(image_path).resolve()
    if not src.exists():
        print(f"ไม่พบไฟล์: {src}")
        sys.exit(1)

    mode = f"Ollama ({OLLAMA_MODEL})" if OLLAMA_MODEL else "Claude API"
    print(f"กำลังอ่านข้อมูลจากฉลากพัสดุ... [{mode}]")
    info = extract_label_info(src)

    db = load_db()

    if pkg_id is None:
        pkg_id = db["next_id"]
        db["next_id"] += 1
    else:
        # ตรวจว่า ID ซ้ำหรือไม่
        if any(p["id"] == pkg_id for p in db["packages"]):
            print(f"ID {pkg_id} มีอยู่แล้ว ใช้ --id อื่น")
            sys.exit(1)

    # หา index ของภาพถัดไปสำหรับ ID นี้
    existing = [p for p in db["packages"] if p["id"] == pkg_id]
    img_index = len(existing)
    dest_name = f"{pkg_id}_{img_index}.jpg"
    dest = CARRY_DIR / dest_name
    shutil.copy2(src, dest)

    package = {
        "id": pkg_id,
        "images": [dest_name],
        "tracking_number": info.get("tracking_number", "unknown"),
        "carrier": info.get("carrier", "unknown"),
        "recipient_name": info.get("recipient_name", ""),
        "room": info.get("room", ""),
        "color": info.get("color", ""),
        "description": info.get("description", ""),
        "added_at": datetime.now().isoformat(timespec="seconds"),
        "found_in_frames": [],
    }

    db["packages"].append(package)
    save_db(db)

    print(f"\n✓ เพิ่มพัสดุสำเร็จ")
    print(f"  ID            : {pkg_id}")
    print(f"  หมายเลขพัสดุ  : {package['tracking_number']}")
    print(f"  บริษัทขนส่ง   : {package['carrier']}")
    print(f"  ผู้รับ         : {package['recipient_name']}")
    print(f"  ห้อง          : {package['room']}")
    print(f"  สี/รายละเอียด : {package['color']} — {package['description']}")
    print(f"  บันทึกภาพที่   : carry/{dest_name}")
    return pkg_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="เพิ่มพัสดุใหม่เข้าระบบ")
    parser.add_argument("image", help="path ของภาพฉลากพัสดุ")
    parser.add_argument("--id", type=int, default=None, help="กำหนด ID เอง (ถ้าไม่ระบุจะ auto)")
    args = parser.parse_args()
    add_package(args.image, args.id)
