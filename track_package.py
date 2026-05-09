#!/usr/bin/env python3
"""
ตามหาพัสดุในกล้อง NVR — ใครหยิบไป วันใหน คลิปไหน เวลาใด

วิธีใช้:
  python3 track_package.py carry/1001871_0.jpg        # ค้นจากภาพฉลาก
  python3 track_package.py --id 1001871               # ค้นจาก ID
  python3 track_package.py --tracking 07B-16442-05    # ค้นจากเลขพัสดุ
  python3 track_package.py --list                     # ดูรายการพัสดุทั้งหมด

ตัวเลือกเพิ่มเติม:
  --from 14       เริ่มค้นหาตั้งแต่ 14:00
  --to   16       ค้นหาถึง 16:00
  --sample 3      ตรวจทุก 3 frames (เร็วขึ้น ไม่ละเอียดเท่า)
  --frames-dir    ระบุโฟลเดอร์ frames เอง
"""
import sys
import os
import json
import re
import base64
import argparse
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime

BASE_DIR  = Path(__file__).parent
CARRY_DIR = BASE_DIR / "carry"
FRAMES_DIR = BASE_DIR / "frames" / "scan"
RAW_DIR   = BASE_DIR / "raw-vedio"
DB_PATH   = BASE_DIR / "scripts" / "packages.json"

CLAUDE_CLI   = os.environ.get("CLAUDE_PATH", "claude")
BATCH_SIZE   = 15   # frames ต่อ 1 claude call

OLLAMA_URL   = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "")
OLLAMA_BATCH = 5    # frames ต่อ 1 ollama call (น้อยกว่า claude เพราะ inference local)


# ─────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────

def img_b64(path: Path) -> tuple[str, str]:
    ext  = path.suffix.lower()
    mime = {".jpg":"image/jpeg",".jpeg":"image/jpeg",
            ".png":"image/png",".webp":"image/webp"}.get(ext,"image/jpeg")
    return base64.standard_b64encode(path.read_bytes()).decode(), mime


def frame_ts(name: str) -> str:
    return Path(name).stem.split("_")[0]


def ts_human(ts: str) -> str:
    if len(ts) < 12: return ts
    sec = ts[12:14] if len(ts) >= 14 else "00"
    return f"{ts[6:8]}/{ts[4:6]}/{ts[:4]} {ts[8:10]}:{ts[10:12]}:{sec}"


def find_clip(ts: str) -> str:
    for clip in sorted(RAW_DIR.glob("NVR_*.mp4")):
        parts = clip.stem.split("_")
        stamps = [p for p in parts if len(p)==14 and p.isdigit()]
        if len(stamps) >= 2 and stamps[0] <= ts <= stamps[1]:
            return clip.name
    hour = ts[:10]
    for clip in sorted(RAW_DIR.glob("NVR_*.mp4")):
        if hour in clip.stem:
            return clip.name
    return "ไม่ทราบ"


# ─────────────────────────────────────────────────────────
# Database
# ─────────────────────────────────────────────────────────

def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"packages": [], "next_id": 1001873}


def save_db(db: dict):
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def list_packages():
    db = load_db()
    if not db["packages"]:
        print("ยังไม่มีพัสดุในระบบ — ใช้ add_package.py เพื่อเพิ่ม")
        return
    print(f"\n{'ID':<10} {'Tracking':<22} {'ขนส่ง':<16} {'ห้อง':<6} คำอธิบาย")
    print("─" * 72)
    for p in db["packages"]:
        found = f"  ✓ พบ {len(p.get('found_in_frames',[]))} frames" if p.get("found_in_frames") else ""
        print(f"{p['id']:<10} {p['tracking_number']:<22} {p['carrier']:<16} {p.get('room',''):<6} {p.get('description','')}{found}")


# ─────────────────────────────────────────────────────────
# Ollama — offline mode (ไม่ต้อง internet หรือ API key)
# ─────────────────────────────────────────────────────────

def _ollama_generate(prompt: str, images: list[str], timeout: int = 120) -> str:
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "images": images,
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())["response"]


def check_batch_ollama(ref_paths: list[Path], frames: list[Path], pkg_info: dict) -> list[dict]:
    """ส่ง frames + ref images เป็น batch ให้ Ollama วิเคราะห์"""
    color   = pkg_info.get("color", "")
    desc    = pkg_info.get("description", "")
    carrier = pkg_info.get("carrier", "")

    ref_b64   = [img_b64(p)[0] for p in ref_paths]
    frame_b64 = [img_b64(f)[0] for f in frames]
    n_ref     = len(ref_b64)

    template = "\n".join(
        f'FRAME_{i+1}: {{"visible":true/false,"handled":true/false,"confidence":"high/medium/low","event":"วางอยู่|กำลังหยิบ|ถือออกไป|ไม่พบ","person":null,"location":null}}'
        for i in range(len(frames))
    )
    prompt = (
        f"ภาพที่ 1-{n_ref} คือภาพอ้างอิงพัสดุที่ต้องตามหา\n"
        f"ลักษณะพัสดุ: {color} {desc} {carrier}\n\n"
        f"ภาพที่ {n_ref+1}-{n_ref+len(frames)} คือ NVR security camera frames (FRAME_1 ถึง FRAME_{len(frames)})\n"
        f"ตรวจสอบแต่ละ frame ว่าพัสดุอ้างอิงปรากฏหรือไม่\n\n"
        f"ตอบ JSON เท่านั้น (ไม่ต้องอธิบายเพิ่ม):\n{template}"
    )

    try:
        raw = _ollama_generate(prompt, ref_b64 + frame_b64, timeout=60 + len(frames) * 20)
    except Exception as e:
        return [{"visible": False, "handled": False, "confidence": "low",
                 "event": "error", "person": None, "location": None, "_error": str(e)}
                for _ in frames]

    results = []
    for i in range(len(frames)):
        m = re.search(rf'FRAME_{i+1}\s*:\s*(\{{.*?\}})', raw, re.DOTALL)
        if m:
            try:
                results.append(json.loads(m.group(1)))
                continue
            except json.JSONDecodeError:
                pass
        results.append({"visible": False, "handled": False,
                         "confidence": "low", "event": "ไม่พบ",
                         "person": None, "location": None})
    return results


# ─────────────────────────────────────────────────────────
# Claude CLI — subscription mode (ไม่ต้องใช้ API key)
# ─────────────────────────────────────────────────────────

def _run_claude(prompt: str, timeout: int = 120) -> str:
    result = subprocess.run(
        [CLAUDE_CLI, "-p", prompt, "--allowedTools", "Read"],
        capture_output=True, text=True, timeout=timeout,
    )
    return result.stdout.strip()


def check_batch_claude(ref_paths: list[Path], frames: list[Path], pkg_info: dict) -> list[dict]:
    """ส่ง frames เป็น batch ให้ claude CLI ตรวจสอบ"""
    refs = " ".join(str(p.resolve()) for p in ref_paths)
    color = pkg_info.get("color","")
    desc  = pkg_info.get("description","")
    carrier = pkg_info.get("carrier","")

    frame_lines = "\n".join(f"{i+1}. {f.resolve()}" for i, f in enumerate(frames))
    template_lines = "\n".join(
        f'FRAME_{i+1}: {{"visible":true/false,"handled":true/false,"confidence":"high/medium/low","event":"วางอยู่|กำลังหยิบ|ถือออกไป|ไม่พบ","person":null,"location":null}}'
        for i in range(len(frames))
    )

    prompt = (
        f"ภาพอ้างอิงพัสดุ: {refs}\n"
        f"ลักษณะพัสดุ: {color} {desc} {carrier}\n\n"
        f"ตรวจสอบ NVR frames เหล่านี้ว่าพัสดุปรากฏหรือไม่:\n"
        f"{frame_lines}\n\n"
        f"ตอบ JSON ตามรูปแบบนี้เท่านั้น (ไม่ต้องอธิบายเพิ่ม):\n"
        f"{template_lines}"
    )

    raw = _run_claude(prompt, timeout=60 + len(frames) * 8)

    results = []
    for i in range(len(frames)):
        m = re.search(rf'FRAME_{i+1}\s*:\s*(\{{.*?\}})', raw, re.DOTALL)
        if m:
            try:
                results.append(json.loads(m.group(1)))
                continue
            except json.JSONDecodeError:
                pass
        results.append({"visible": False, "handled": False,
                         "confidence": "low", "event": "ไม่พบ",
                         "person": None, "location": None})
    return results


# ─────────────────────────────────────────────────────────
# API mode (ถ้ามี ANTHROPIC_API_KEY)
# ─────────────────────────────────────────────────────────

def check_frame_api(client, ref_blocks: list, frame_path: Path) -> dict:
    frame_data, frame_mime = img_b64(frame_path)
    try:
        resp = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=120,
            messages=[{"role":"user","content": ref_blocks + [{
                "type":"image",
                "source":{"type":"base64","media_type":frame_mime,"data":frame_data},
            }]}],
        )
        text = resp.content[0].text.strip()
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m: return json.loads(m.group())
    except Exception as e:
        return {"visible":False,"handled":False,"confidence":"low",
                "event":"error","person":None,"location":None,"_error":str(e)}
    return {"visible":False,"handled":False,"confidence":"low","event":"ไม่พบ","person":None,"location":None}


def build_ref_blocks(ref_images: list[tuple[str,str,str]], pkg_info: dict) -> list:
    blocks = []
    for i,(data,mime,name) in enumerate(ref_images):
        blocks.append({"type":"text","text":f"ภาพอ้างอิง {i+1} — {name}:"})
        blocks.append({"type":"image","source":{"type":"base64","media_type":mime,"data":data},
                       "cache_control":{"type":"ephemeral"}})
    blocks.append({
        "type":"text",
        "text":(
            f"พัสดุ: {pkg_info.get('color','')} {pkg_info.get('description','')} "
            f"ขนส่ง{pkg_info.get('carrier','')} ห้อง{pkg_info.get('room','')}\n"
            'ตอบ JSON บรรทัดเดียว: {"visible":bool,"handled":bool,"confidence":"high/medium/low",'
            '"event":"วางอยู่|กำลังหยิบ|ถือออกไป|ไม่พบ","person":null,"location":null}'
        ),
        "cache_control":{"type":"ephemeral"},
    })
    return blocks


# ─────────────────────────────────────────────────────────
# Main tracking
# ─────────────────────────────────────────────────────────

def track(pkg_info: dict, ref_paths: list[Path], frames_dir: Path,
          sample: int = 1, hour_from=None, hour_to=None):

    # รวบรวม frames
    all_frames = sorted(frames_dir.glob("*.jpg"))
    if hour_from is not None or hour_to is not None:
        def in_range(f):
            ts = frame_ts(f.name)
            if len(ts) < 10: return True
            h = int(ts[8:10])
            if hour_from is not None and h < hour_from: return False
            if hour_to   is not None and h > hour_to:   return False
            return True
        all_frames = [f for f in all_frames if in_range(f)]
    frames = all_frames[::sample]

    if not frames:
        print("ไม่พบ frames ในช่วงเวลาที่ระบุ")
        return

    use_ollama = bool(OLLAMA_MODEL)
    use_api    = not use_ollama and bool(os.environ.get("ANTHROPIC_API_KEY"))
    mode_label = (
        f"Ollama offline ({OLLAMA_MODEL})" if use_ollama
        else "API key" if use_api
        else "subscription (claude CLI)"
    )

    label = f"ID {pkg_info.get('id','?')} — {pkg_info.get('tracking_number','?')} ({pkg_info.get('carrier','?')})"
    desc  = f"{pkg_info.get('color','')} {pkg_info.get('description','')}".strip()

    print(f"\n{'─'*62}")
    print(f" ตามหาพัสดุ : {label}")
    print(f" ลักษณะ     : {desc}")
    print(f" ตรวจสอบ   : {frames[0].name[:12]}  →  {frames[-1].name[:12]}")
    print(f" จำนวน      : {len(frames)} frames{f' (ทุก {sample} frame)' if sample>1 else ''}")
    print(f" โหมด       : {mode_label}")
    print(f"{'─'*62}")

    # เตรียม client (API mode)
    api_client   = None
    api_ref_blks = None
    if use_api:
        import anthropic
        api_client   = anthropic.Anthropic()
        ref_images   = [(img_b64(p)[0], img_b64(p)[1], p.name) for p in ref_paths]
        api_ref_blks = build_ref_blocks(ref_images, pkg_info)

    results: list[tuple[Path, dict]] = []
    total = len(frames)

    if use_ollama:
        # ─── Ollama mode: batch OLLAMA_BATCH frames ต่อ 1 call ───
        batches = [frames[i:i+OLLAMA_BATCH] for i in range(0, len(frames), OLLAMA_BATCH)]
        done = 0
        for batch in batches:
            bar = "█"*int(30*done/total) + "░"*(30-int(30*done/total))
            sys.stdout.write(f"\r [{bar}] {done}/{total}  กำลังตรวจ {len(batch)} frames ({OLLAMA_MODEL})...")
            sys.stdout.flush()
            batch_results = check_batch_ollama(ref_paths, batch, pkg_info)
            for fp, r in zip(batch, batch_results):
                if r.get("visible") or r.get("handled"):
                    results.append((fp, r))
                    ts    = frame_ts(fp.name)
                    event = r.get("event", "")
                    conf  = r.get("confidence", "")
                    sys.stdout.write(f"\r ✓ {ts_human(ts)}  {event} [{conf}]\n")
                    sys.stdout.flush()
            done += len(batch)
    elif use_api:
        # ─── API mode: ตรวจทีละ frame ───
        for i, fp in enumerate(frames, 1):
            ts  = frame_ts(fp.name)
            bar = "█"*int(30*i/total) + "░"*(30-int(30*i/total))
            sys.stdout.write(f"\r [{bar}] {i}/{total}  {ts_human(ts)}")
            sys.stdout.flush()
            r = check_frame_api(api_client, api_ref_blks, fp)
            if r.get("visible") or r.get("handled"):
                results.append((fp, r))
                event = r.get("event","")
                sys.stdout.write(f"\r [{bar}] {i}/{total}  {ts_human(ts)}  ✓ {event}\n")
                sys.stdout.flush()
    else:
        # ─── Subscription mode: batch BATCH_SIZE frames ต่อ 1 call ───
        batches = [frames[i:i+BATCH_SIZE] for i in range(0, len(frames), BATCH_SIZE)]
        done = 0
        for batch in batches:
            bar = "█"*int(30*done/total) + "░"*(30-int(30*done/total))
            sys.stdout.write(f"\r [{bar}] {done}/{total}  กำลังตรวจ {len(batch)} frames...")
            sys.stdout.flush()
            batch_results = check_batch_claude(ref_paths, batch, pkg_info)
            for fp, r in zip(batch, batch_results):
                if r.get("visible") or r.get("handled"):
                    results.append((fp, r))
                    ts = frame_ts(fp.name)
                    event = r.get("event","")
                    conf  = r.get("confidence","")
                    sys.stdout.write(f"\r ✓ {ts_human(ts)}  {event} [{conf}]\n")
                    sys.stdout.flush()
            done += len(batch)

    sys.stdout.write("\n\n")

    # ─────────────────────────────────────────────
    # วิเคราะห์: หาเหตุการณ์ "หยิบ"
    # ─────────────────────────────────────────────
    pickup = [(f,r) for f,r in results if r.get("event") in ("กำลังหยิบ","ถือออกไป") or r.get("handled")]
    present= [(f,r) for f,r in results if r.get("visible") and not r.get("handled")]
    key    = pickup[0] if pickup else (present[-1] if present else None)

    # ─────────────────────────────────────────────
    # รายงาน
    # ─────────────────────────────────────────────
    print("═"*62)
    print("  ผลการตรวจสอบ")
    print("═"*62)
    print(f"  พัสดุ   : {label}")
    print(f"  ลักษณะ  : {desc}")
    print()

    if key:
        kf, kr = key
        kts  = frame_ts(kf.name)
        clip = find_clip(kts)
        print(f"  {'⚠️  สถานะ' if pickup else '📌 สถานะ'} : {kr.get('event','พบพัสดุ')}")
        print(f"  🕐 เวลา   : {ts_human(kts)}  [{kr.get('confidence','?')}]")
        print(f"  📹 คลิป   : {clip}")
        print(f"  🖼️  Frame  : {kf.name}")
        print(f"  📍 ตำแหน่ง: {kr.get('location') or '—'}")
        print(f"  👤 บุคคล  : {kr.get('person') or 'ไม่ระบุ'}")
    else:
        print("  ไม่พบพัสดุในช่วงเวลาที่ค้นหา")

    if len(results) > 1:
        print()
        print(f"  ─── timeline ทั้งหมด ({len(results)} frames) ───")
        for f, r in results:
            ts   = frame_ts(f.name)
            mark = "⚠" if r.get("handled") else " "
            clip = find_clip(ts)
            print(f"  {mark} {ts_human(ts)}  [{r.get('confidence','?')}] {r.get('event','?')}")
            if r.get("person"):
                print(f"      👤 {r['person']}")
            print(f"      📹 {clip}")
            print(f"      🖼️  {f.name}")

    print("═"*62)

    # บันทึกลง DB
    if "id" in pkg_info:
        found_list = [{
            "frame": f.name, "timestamp": ts_human(frame_ts(f.name)),
            "clip": find_clip(frame_ts(f.name)),
            "event": r.get("event"), "confidence": r.get("confidence"),
            "person": r.get("person"), "location": r.get("location"),
        } for f,r in results]
        db = load_db()
        for p in db["packages"]:
            if p["id"] == pkg_info["id"]:
                p["found_in_frames"] = found_list
                p["last_searched"] = datetime.now().isoformat(timespec="seconds")
                break
        save_db(db)


# ─────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────

def resolve_pkg(args, db) -> list[tuple[dict, list[Path]]]:
    """คืน list ของ (pkg_info, ref_paths)"""
    if args.image:
        p = Path(args.image)
        if not p.exists():
            print(f"ไม่พบไฟล์: {p}"); sys.exit(1)
        info = {"tracking_number": p.stem, "color":"", "description":"", "carrier":"", "room":""}
        return [(info, [p])]

    if args.id is not None:
        matches = [p for p in db["packages"] if p["id"] == args.id]
    elif args.tracking:
        matches = [p for p in db["packages"]
                   if args.tracking.lower() in p["tracking_number"].lower()]
    else:
        return []

    if not matches:
        key = f"ID {args.id}" if args.id else f"tracking '{args.tracking}'"
        print(f"ไม่พบ {key} ในระบบ  (ใช้ --list เพื่อดูรายการ)")
        sys.exit(1)

    out = []
    for pkg in matches:
        paths = [CARRY_DIR/n for n in pkg.get("images",[]) if (CARRY_DIR/n).exists()]
        if not paths:
            print(f"ไม่พบภาพอ้างอิงสำหรับ ID {pkg['id']}"); continue
        out.append((pkg, paths))
    return out


def main():
    ap = argparse.ArgumentParser(
        description="ตามหาพัสดุในกล้อง NVR — ใครหยิบไป วันใหน คลิปไหน เวลาใด")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("image",    nargs="?", help="path ภาพฉลากพัสดุ")
    grp.add_argument("--id",     type=int,  help="Package ID")
    grp.add_argument("--tracking","-t",     help="หมายเลข tracking")
    grp.add_argument("--list",   "-l",      action="store_true")
    ap.add_argument("--sample",  type=int, default=1, metavar="N")
    ap.add_argument("--from",    dest="hour_from", type=int, metavar="HH")
    ap.add_argument("--to",      dest="hour_to",   type=int, metavar="HH")
    ap.add_argument("--frames-dir", default=str(FRAMES_DIR), metavar="DIR")
    args = ap.parse_args()

    if args.list:
        list_packages(); return

    db = load_db()

    # ตรวจสอบ mode ที่จะใช้
    use_ollama = bool(OLLAMA_MODEL)
    use_api    = not use_ollama and bool(os.environ.get("ANTHROPIC_API_KEY"))

    if use_ollama:
        try:
            urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=5)
        except Exception:
            print(f"ไม่สามารถเชื่อมต่อ Ollama ที่ {OLLAMA_URL}")
            print("รันก่อน: ollama serve")
            print(f"และ pull model: ollama pull {OLLAMA_MODEL}")
            sys.exit(1)
    elif not use_api:
        r = subprocess.run([CLAUDE_CLI, "--version"], capture_output=True, text=True)
        if r.returncode != 0:
            print("ไม่พบ claude CLI และไม่มี ANTHROPIC_API_KEY หรือ OLLAMA_MODEL")
            print("ตัวเลือก:")
            print("  1) ติดตั้ง Claude Code: https://claude.ai/code")
            print("  2) ตั้ง ANTHROPIC_API_KEY=...")
            print("  3) ตั้ง OLLAMA_MODEL=gemma4 (offline)")
            sys.exit(1)

    frames_dir = Path(args.frames_dir)
    if not frames_dir.exists():
        print(f"ไม่พบโฟลเดอร์ frames: {frames_dir}")
        print("รันก่อน: python3 scripts/extract_frames.py --date YYYYMMDD")
        sys.exit(1)

    pairs = resolve_pkg(args, db)
    if not pairs:
        ap.print_help(); return

    for pkg_info, ref_paths in pairs:
        track(pkg_info, ref_paths, frames_dir, args.sample, args.hour_from, args.hour_to)


if __name__ == "__main__":
    main()
