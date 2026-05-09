# ระบบติดตามพัสดุผ่านกล้อง NVR

ค้นหาว่าใครหยิบพัสดุไป วันไหน เวลาใด จากคลิปกล้องวงจรปิดอัตโนมัติ

---

## สิ่งที่ต้องมีก่อนใช้งาน

| รายการ | วิธีตรวจสอบ |
|--------|-------------|
| Python 3.12+ | `python3 --version` |
| ffmpeg | `ffmpeg -version` |
| Claude Code (subscription) | `claude --version` |

ถ้ายังไม่มี Claude Code → ดาวน์โหลดได้ที่ **https://claude.ai/code** แล้ว login ด้วย account ที่มี subscription

---

## ติดตั้งครั้งแรก

```bash
# 1. สร้าง virtual environment
python3 -m venv .venv

# 2. ติดตั้ง library
.venv/bin/pip install anthropic
```

ทำแค่ครั้งเดียว ครั้งต่อไปไม่ต้องทำซ้ำ

---

## วิธีใช้งาน

### 1. เพิ่มพัสดุ (ลงทะเบียนพัสดุที่ต้องการตามหา)

ถ่ายภาพฉลากพัสดุให้ชัด แล้วรัน:

```bash
.venv/bin/python scripts/add_package.py /path/to/photo.jpg
```

Script จะอ่านข้อมูลจากฉลากอัตโนมัติ (หมายเลข, ขนส่ง, ห้อง, สี) และบันทึก ID ให้

> **หมายเหตุ:** `add_package.py` ต้องใช้ ANTHROPIC_API_KEY  
> ถ้าไม่มี ให้บันทึก ID และข้อมูลเองลงใน `scripts/packages.json` ตามรูปแบบที่มีอยู่

---

### 2. ดูรายการพัสดุทั้งหมด

```bash
.venv/bin/python track_package.py --list
```

---

### 3. ตามหาพัสดุ (ใช้ subscription — ไม่ต้องใช้ API key)

**ค้นหาด้วย ID:**
```bash
.venv/bin/python track_package.py --id 1001871
```

**ค้นหาด้วยภาพฉลากโดยตรง (ไม่ต้องลงทะเบียนก่อน):**
```bash
.venv/bin/python track_package.py carry/1001871_0.jpg
```

**ค้นหาด้วยเลขพัสดุ:**
```bash
.venv/bin/python track_package.py --tracking 07B-16442-05
```

ผลลัพธ์ที่ได้:
```
══════════════════════════════════════════════
  ผลการตรวจสอบ
══════════════════════════════════════════════
  พัสดุ   : ID 1001871 — 07B-16442-05 (Flash Express)
  ลักษณะ  : ชมพู ถุงพลาสติกสีชมพูลายหัวใจ

  ⚠️  สถานะ : ถือออกไป
  🕐 เวลา   : 13/04/2026 14:35:00  [high]
  📹 คลิป   : NVR_ch2_main_20260413140000_20260413150000.mp4
  🖼️  Frame  : 20260413143500_022.jpg
  📍 ตำแหน่ง: ตรงกลางโถง
  👤 บุคคล  : ผู้ชายสวมเสื้อสีขาว กางเกงสีดำ
══════════════════════════════════════════════
```

---

## ตัวเลือกเพิ่มเติม

| ตัวเลือก | ความหมาย | ตัวอย่าง |
|----------|----------|---------|
| `--from HH` | เริ่มค้นหาจากชั่วโมงที่ | `--from 14` |
| `--to HH` | ค้นหาถึงชั่วโมงที่ | `--to 16` |
| `--sample N` | ตรวจทุก N frames (เร็วขึ้น) | `--sample 3` |
| `--frames-dir` | โฟลเดอร์ frames เอง | `--frames-dir frames/custom` |

ตัวอย่างการจำกัดช่วงเวลา (ลดเวลารอ):
```bash
.venv/bin/python track_package.py --id 1001871 --from 14 --to 17
```

---

## ถ้าช่วงเวลาที่ต้องการยังไม่มี frames

Frames ที่มีอยู่ใน `frames/scan/` ครอบคลุมเฉพาะบางช่วงเวลา  
ถ้าต้องการค้นในช่วงอื่น ให้แยก frames จาก NVR video ก่อน:

```bash
# แยก frames เฉพาะวันที่ต้องการ
python3 scripts/extract_frames.py --date 20260414

# หรือแยก 1 คลิปโดยตรง
python3 scripts/extract_frames.py raw-vedio/NVR_ch2_main_20260414140000_20260414150000.mp4

# แล้วค้นหาได้เลย
.venv/bin/python track_package.py --id 1001871
```

> ค่าเริ่มต้น: 1 frame ต่อ 1 นาที  
> เพิ่มความละเอียด: เติม `--fps 2` (1 frame ทุก 30 วิ)

---

## Workflow ตัวอย่าง — พัสดุหาย

```bash
# 1. ถ่ายรูปฉลากพัสดุที่หาย แล้วเพิ่มเข้าระบบ
.venv/bin/python scripts/add_package.py ~/Desktop/parcel_photo.jpg
# → ได้ ID เช่น 1001873

# 2. แยก frames จากวันที่สงสัย
python3 scripts/extract_frames.py --date 20260415

# 3. ตามหา
.venv/bin/python track_package.py --id 1001873

# 4. ดู frame ที่พบเพื่อยืนยัน
open frames/scan/20260415143500_022.jpg

# 5. เปิดคลิป NVR เพื่อดูภาพต่อเนื่อง
open "raw-vedio/NVR_ch2_main_20260415140000_20260415150000.mp4"
```

---

## โครงสร้างไฟล์

```
├── track_package.py          ← script หลัก (รันเพื่อตามหาพัสดุ)
├── scripts/
│   ├── add_package.py        ← เพิ่มพัสดุใหม่เข้าระบบ
│   ├── extract_frames.py     ← แยก frames จาก NVR video
│   └── packages.json         ← ฐานข้อมูลพัสดุ
├── carry/                    ← ภาพฉลากพัสดุ
├── frames/scan/              ← frames จากกล้อง NVR
└── raw-vedio/                ← ไฟล์วิดีโอ NVR ดิบ
```

---

## หมายเหตุ

- `track_package.py` ใช้ Claude subscription ผ่าน `claude` CLI — **ไม่ต้องใช้ API key**
- ตรวจ 15 frames ต่อ 1 ครั้ง — ช่วง 8 ชั่วโมง (540 frames) ใช้เวลาประมาณ 5–10 นาที
- ถ้ามี `ANTHROPIC_API_KEY` จะเปลี่ยนไปใช้ API โดยอัตโนมัติ (เร็วกว่า)
- ผลการค้นหาบันทึกลง `scripts/packages.json` อัตโนมัติ ดูได้ด้วย `--list`
