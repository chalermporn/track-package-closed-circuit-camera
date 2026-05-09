# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

ระบบติดตามพัสดุผ่านกล้อง NVR (Parcel Tracking via NVR CCTV) — a Python-based tool for condominium administrators to identify who took a package and when, by analyzing security camera footage with Claude AI vision.

## Commands

### Setup
```bash
python3 -m venv .venv
.venv/bin/pip install anthropic
# ffmpeg must be installed separately (brew install ffmpeg on macOS)
```

### Register a new package
```bash
.venv/bin/python scripts/add_package.py carry/photo.jpg
.venv/bin/python scripts/add_package.py photo.jpg --id 1001875  # assign specific ID
```

### Extract frames from NVR videos
```bash
python3 scripts/extract_frames.py raw-vedio/NVR_ch2_main_20260413140000_20260413150000.mp4
python3 scripts/extract_frames.py --date 20260414        # all videos for a date
python3 scripts/extract_frames.py --all                  # all videos
python3 scripts/extract_frames.py --date 20260414 --fps 2  # higher frame rate
```

### Track a package
```bash
.venv/bin/python track_package.py carry/photo.jpg           # search by image
.venv/bin/python track_package.py --id 1001871              # search by ID
.venv/bin/python track_package.py --tracking 07B-16442-05   # search by tracking number
.venv/bin/python track_package.py --list                    # list all packages
.venv/bin/python track_package.py --id 1001871 --from 14 --to 17  # filter by hour
```

## Architecture

### Data Flow

```
1. ADD:    Package photo → Claude Opus (label reading) → scripts/packages.json
2. EXTRACT: raw-vedio/*.mp4 → ffmpeg → frames/scan/*.jpg
3. TRACK:  carry/*.jpg + frames/scan/*.jpg → Claude Haiku (batch analysis) → packages.json update
```

### Scripts

| Script | Purpose |
|--------|---------|
| `track_package.py` | Main tracking tool — batches 15 frames/call to Claude |
| `scripts/add_package.py` | Registers new packages using Claude Opus to read labels |
| `scripts/extract_frames.py` | Extracts frames from NVR videos via ffmpeg (default: 1 frame/min) |
| `scripts/find_package.py` | Legacy single-frame tracker (API only, kept for reference) |

### Database: `scripts/packages.json`

Simple JSON file with all packages and their found frames:
```json
{
  "packages": [{ "id": 1001871, "tracking_number": "...", "found_in_frames": [...] }],
  "next_id": 1001873
}
```
Each frame result records: timestamp, NVR clip, event type (`วางอยู่|กำลังหยิบ|ถือออกไป|ไม่พบ`), confidence, person description, and location.

### Claude AI Integration (Dual Mode)

| Mode | Trigger | Model |
|------|---------|-------|
| CLI subscription | Default (no API key) | `claude` subprocess |
| API mode | `ANTHROPIC_API_KEY` env var set | Anthropic SDK |

- **Frame analysis**: `claude-haiku-4-5-20251001` (batched, 15 frames per call)
- **Label reading**: `claude-opus-4-7` (single call, accurate OCR)
- Prompt caching is applied to reference images (`cache_control: ephemeral`) to reduce token usage across frame batches

### File Naming Conventions

- Frames: `{YYYYMMDDHHmmss}_{seq}.jpg` → e.g., `20260413140000_016.jpg`
- Videos: `NVR_ch2_main_{START}_{END}.mp4` (1-hour chunks, channel 2)
- Package images: `carry/{id}_{index}.jpg`

## Environment Variables

- `ANTHROPIC_API_KEY` — switches from Claude CLI mode to direct API mode
- `CLAUDE_PATH` — override claude CLI binary path (default: `"claude"`)
