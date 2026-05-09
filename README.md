# ระบบติดตามพัสดุผ่านกล้อง NVR

ค้นหาว่าใครหยิบพัสดุไป วันไหน เวลาใด จากคลิปกล้องวงจรปิดอัตโนมัติ

---

## โหมด AI ที่รองรับ

| โหมด | ต้องการ | ความเร็ว |
|------|---------|---------|
| **Ollama (offline)** | Ollama + model เช่น `gemma4` | ปานกลาง (local GPU/CPU) |
| **Claude API** | `ANTHROPIC_API_KEY` | เร็ว |
| **Claude CLI** | Claude Code subscription | ปานกลาง |

ระบบเลือก mode อัตโนมัติตาม priority: **Ollama → Claude API → Claude CLI**

---

## สิ่งที่ต้องมีก่อนใช้งาน

| รายการ | วิธีตรวจสอบ |
|--------|-------------|
| Python 3.12+ | `python3 --version` |
| ffmpeg | `ffmpeg -version` |
| Ollama **หรือ** Claude Code | ดูด้านล่าง |

---

## ติดตั้งครั้งแรก

```bash
bash setup.sh
```

script จะติดตั้งทุกอย่างให้อัตโนมัติ: Python venv, anthropic, ffmpeg, Ollama และ pull model `gemma4`

**ตัวเลือกเพิ่มเติม:**

```bash
bash setup.sh --ollama-model qwen3     # เลือก model อื่น
bash setup.sh --skip-ollama            # ใช้ Claude แทน ไม่ติดตั้ง Ollama
bash setup.sh --skip-model             # ติดตั้ง Ollama แต่ไม่ pull model
```

> รันซ้ำได้ปลอดภัย — ขั้นตอนที่เสร็จแล้วจะข้ามไปโดยอัตโนมัติ

---

## ตั้งค่า AI (เลือก 1 วิธี)

### วิธี A — Ollama (offline ไม่ต้องมี internet) — แนะนำ

`setup.sh` จัดการให้ครบแล้ว จากนั้นโหลด environment ด้วย:

```bash
source env.sh
```

`env.sh` ที่ได้จาก setup มีค่าดังนี้ (แก้ได้ตามต้องการ):

```bash
export OLLAMA_MODEL="gemma4"
export OLLAMA_URL="http://localhost:11434"
# export ANTHROPIC_API_KEY="sk-ant-..."   # เปิดถ้าใช้ Claude API
```

### วิธี B — Claude API

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

### วิธี C — Claude Code (subscription)

ดาวน์โหลด Claude Code ที่ **https://claude.ai/code** แล้ว login ด้วย account ที่มี subscription

---

## วิธีใช้งาน

### 1. เพิ่มพัสดุ (ลงทะเบียนพัสดุที่ต้องการตามหา)

ถ่ายภาพฉลากพัสดุให้ชัด แล้วรัน:

```bash
.venv/bin/python scripts/add_package.py /path/to/photo.jpg
```

Script จะอ่านข้อมูลจากฉลากอัตโนมัติ (หมายเลข, ขนส่ง, ห้อง, สี) และบันทึก ID ให้

> **หมายเหตุ:** ถ้าใช้ Ollama mode ให้ตั้ง `OLLAMA_MODEL` ก่อนรัน  
> ถ้าไม่มีทั้ง Ollama และ API key ให้บันทึกข้อมูลเองลงใน `scripts/packages.json` ตามรูปแบบที่มีอยู่

---

### 2. ดูรายการพัสดุทั้งหมด

```bash
.venv/bin/python track_package.py --list
```

---

### 3. ตามหาพัสดุ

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
| `--frames-dir` | ระบุโฟลเดอร์ frames เอง | `--frames-dir frames/custom` |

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

## Workflow ตัวอย่าง — พัสดุหาย (Ollama mode)

```bash
# 0. ติดตั้งและโหลด environment (ทำครั้งเดียว)
bash setup.sh
source env.sh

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
├── setup.sh                  ← ติดตั้ง environment ครั้งแรก
├── env.sh                    ← โหลด environment variables (source env.sh)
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

## Environment Variables

| Variable | Default | ความหมาย |
|----------|---------|---------|
| `OLLAMA_MODEL` | (ไม่มี) | ชื่อ model เช่น `gemma4` — เปิดใช้ Ollama mode |
| `OLLAMA_URL` | `http://localhost:11434` | URL ของ Ollama server |
| `ANTHROPIC_API_KEY` | (ไม่มี) | ใช้ Claude API แทน CLI |
| `CLAUDE_PATH` | `claude` | path ของ Claude CLI binary |

---

## หมายเหตุ

- Ollama mode ตรวจ 5 frames ต่อ 1 ครั้ง ไม่ต้องมี internet เลย
- Claude CLI mode ตรวจ 15 frames ต่อ 1 ครั้ง ผ่าน subscription
- Claude API mode ตรวจทีละ frame พร้อม prompt caching บนภาพอ้างอิง
- ผลการค้นหาบันทึกลง `scripts/packages.json` อัตโนมัติ ดูได้ด้วย `--list`
