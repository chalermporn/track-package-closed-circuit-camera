# Parcel Tracking — ระบบติดตามพัสดุผ่านกล้อง NVR

ระบบนี้ช่วยเพิ่มและค้นหาพัสดุในกล้องวงจรปิด NVR ของ condominium

## โครงสร้าง

- `carry/` — ภาพฉลากพัสดุ (ชื่อไฟล์: `{id}_{index}.jpg`)
- `frames/scan/` — frames จากกล้อง NVR (ชื่อไฟล์: `{YYYYMMDDHHmmss}_{seq}.jpg`)
- `raw-vedio/` — ไฟล์ NVR วิดีโอดิบ
- `scripts/packages.json` — ฐานข้อมูลพัสดุ
- `.venv/` — Python virtual environment (ใช้ `.venv/bin/python`)

## Commands

### เพิ่มพัสดุ (add)

ใช้เมื่อผู้ใช้ต้องการลงทะเบียนพัสดุใหม่เข้าระบบ:

```bash
.venv/bin/python scripts/add_package.py <path/to/label_photo.jpg>
```

ตัวอย่าง:
```bash
.venv/bin/python scripts/add_package.py /path/to/photo.jpg
.venv/bin/python scripts/add_package.py photo.jpg --id 1001875
```

Script จะ:
1. อ่านฉลากด้วย Claude API (tracking number, ขนส่ง, ผู้รับ, ห้อง, สี)
2. บันทึกข้อมูลลง `scripts/packages.json`
3. Copy ภาพไปยัง `carry/{id}_0.jpg`

### ตามหาพัสดุ (find)

ใช้เมื่อผู้ใช้ต้องการค้นหาพัสดุในกล้อง NVR:

```bash
# ค้นหาด้วย ID
.venv/bin/python scripts/find_package.py 1001871

# ค้นหาด้วย tracking number
.venv/bin/python scripts/find_package.py --tracking 07B-16442-05

# ดูรายการพัสดุทั้งหมด
.venv/bin/python scripts/find_package.py --list

# ค้นหาใน frames folder อื่น
.venv/bin/python scripts/find_package.py 1001871 --frames-dir frames/custom
```

### แยก frames จาก video (extract)

ใช้เมื่อต้องการค้นหาในช่วงเวลาที่ยังไม่มี frames:

```bash
# แยก 1 video
.venv/bin/python scripts/extract_frames.py raw-vedio/NVR_ch2_main_20260414140000_20260414150000.mp4

# แยกเฉพาะวันที่
.venv/bin/python scripts/extract_frames.py --date 20260414

# แยกทุก video (ใช้เวลานาน)
.venv/bin/python scripts/extract_frames.py --all

# เพิ่ม fps (default 1 frame/นาที)
.venv/bin/python scripts/extract_frames.py --date 20260414 --fps 2
```

## Environment

ต้องตั้ง `ANTHROPIC_API_KEY` ก่อนรัน:
```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

หรือใส่ใน `.env`:
```
ANTHROPIC_API_KEY=sk-ant-...
```

## ตัวอย่าง Workflow

**สถานการณ์: มีลูกบ้านแจ้งว่าพัสดุหาย ต้องการดูว่าใครเอาไป**

```bash
# 1. เพิ่มรูปพัสดุที่หาย
.venv/bin/python scripts/add_package.py carry/1001871_0.jpg

# 2. แยก frames จาก video ในช่วงเวลาที่สงสัย
.venv/bin/python scripts/extract_frames.py --date 20260415 --fps 2

# 3. ค้นหาพัสดุในทุก frames
.venv/bin/python scripts/find_package.py 1001871 --frames-dir frames/scan

# 4. ดูผลลัพธ์ (บันทึกลง packages.json อัตโนมัติ)
.venv/bin/python scripts/find_package.py --list
```

## Notes

- `find_package.py` ใช้ Claude Haiku สำหรับตรวจสอบแต่ละ frame (ประหยัด cost)
- `add_package.py` ใช้ Claude Opus สำหรับอ่านฉลาก (แม่นยำกว่า)
- ผลลัพธ์การค้นหาจะถูกบันทึกลง `found_in_frames` ใน packages.json
- รองรับภาพอ้างอิงหลายภาพต่อพัสดุหนึ่งชิ้น (index 0, 1, 2...)
