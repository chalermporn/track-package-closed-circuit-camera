#!/usr/bin/env bash
# setup.sh — ติดตั้งและตั้งค่าระบบติดตามพัสดุ NVR ให้พร้อมใช้งาน
# รัน: bash setup.sh
# หรือ: bash setup.sh --ollama-model gemma4   (เลือก model เอง)

set -euo pipefail

# ──────────────────────────────────────────────
# สี
# ──────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m'

ok()   { echo -e "${GREEN}✓${NC}  $*"; }
warn() { echo -e "${YELLOW}⚠${NC}  $*"; }
info() { echo -e "${BLUE}→${NC}  $*"; }
err()  { echo -e "${RED}✗${NC}  $*" >&2; }
hdr()  { echo -e "\n${BOLD}$*${NC}"; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OLLAMA_MODEL_DEFAULT="gemma4"
OLLAMA_MODEL="$OLLAMA_MODEL_DEFAULT"

# รับ argument
while [[ $# -gt 0 ]]; do
  case $1 in
    --ollama-model) OLLAMA_MODEL="$2"; shift 2 ;;
    --skip-ollama)  SKIP_OLLAMA=1; shift ;;
    --skip-model)   SKIP_MODEL=1; shift ;;
    *) echo "unknown option: $1"; exit 1 ;;
  esac
done

SKIP_OLLAMA="${SKIP_OLLAMA:-0}"
SKIP_MODEL="${SKIP_MODEL:-0}"

echo -e "${BOLD}════════════════════════════════════════════${NC}"
echo -e "${BOLD}  ติดตั้งระบบติดตามพัสดุ NVR${NC}"
echo -e "${BOLD}════════════════════════════════════════════${NC}"
echo "  โฟลเดอร์: $SCRIPT_DIR"
echo "  Ollama model: $OLLAMA_MODEL"
echo ""

# ──────────────────────────────────────────────
# 1. Python
# ──────────────────────────────────────────────
hdr "1/6  Python"

if ! command -v python3 &>/dev/null; then
  err "ไม่พบ python3 — ติดตั้งก่อน: brew install python"
  exit 1
fi

PY_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PY_MAJOR=$(echo "$PY_VER" | cut -d. -f1)
PY_MINOR=$(echo "$PY_VER" | cut -d. -f2)

if [[ $PY_MAJOR -lt 3 ]] || { [[ $PY_MAJOR -eq 3 ]] && [[ $PY_MINOR -lt 11 ]]; }; then
  err "ต้องการ Python 3.11+ (พบ $PY_VER)"
  exit 1
fi
ok "Python $PY_VER"

# ──────────────────────────────────────────────
# 2. Virtual environment + dependencies
# ──────────────────────────────────────────────
hdr "2/6  Virtual environment"

cd "$SCRIPT_DIR"

if [[ ! -d .venv ]]; then
  info "สร้าง .venv ..."
  python3 -m venv .venv
  ok "สร้าง .venv แล้ว"
else
  ok ".venv มีอยู่แล้ว"
fi

PYTHON=".venv/bin/python"

info "อัปเดต pip ..."
"$PYTHON" -m pip install --upgrade pip --quiet

info "ติดตั้ง anthropic ..."
"$PYTHON" -m pip install anthropic --quiet
ANTHROPIC_VER=$("$PYTHON" -m pip show anthropic 2>/dev/null | awk '/^Version/{print $2}')
ok "anthropic ${ANTHROPIC_VER:-installed}"

# ──────────────────────────────────────────────
# 3. ffmpeg
# ──────────────────────────────────────────────
hdr "3/6  ffmpeg"

if command -v ffmpeg &>/dev/null; then
  ok "ffmpeg $(ffmpeg -version 2>&1 | head -1 | awk '{print $3}')"
else
  if command -v brew &>/dev/null; then
    info "ติดตั้ง ffmpeg ผ่าน Homebrew ..."
    brew install ffmpeg --quiet
    ok "ติดตั้ง ffmpeg แล้ว"
  else
    err "ไม่พบ ffmpeg และไม่มี Homebrew"
    err "ติดตั้งเอง: https://ffmpeg.org/download.html"
    exit 1
  fi
fi

# ──────────────────────────────────────────────
# 4. Ollama
# ──────────────────────────────────────────────
hdr "4/6  Ollama"

if [[ "$SKIP_OLLAMA" == "1" ]]; then
  warn "ข้าม Ollama (--skip-ollama)"
else
  if ! command -v ollama &>/dev/null; then
    if command -v brew &>/dev/null; then
      info "ติดตั้ง Ollama ผ่าน Homebrew ..."
      brew install ollama --quiet
      ok "ติดตั้ง Ollama แล้ว"
    else
      warn "ไม่พบ Ollama — ดาวน์โหลดที่ https://ollama.com"
      warn "ถ้าใช้ Claude แทน ไม่ต้องมี Ollama"
      SKIP_MODEL=1
    fi
  else
    ok "Ollama $(ollama --version 2>/dev/null | head -1)"
  fi

  # ตรวจว่า Ollama server ทำงานอยู่ไหม
  if command -v ollama &>/dev/null; then
    if ! curl -sf http://localhost:11434/api/tags &>/dev/null; then
      info "เริ่ม Ollama server ..."
      ollama serve &>/dev/null &
      OLLAMA_PID=$!
      sleep 3
      if curl -sf http://localhost:11434/api/tags &>/dev/null; then
        ok "Ollama server พร้อมใช้งาน (PID $OLLAMA_PID)"
      else
        warn "Ollama server ยังไม่พร้อม — รันเอง: ollama serve"
        SKIP_MODEL=1
      fi
    else
      ok "Ollama server ทำงานอยู่แล้ว"
    fi
  fi
fi

# ──────────────────────────────────────────────
# 5. Pull Ollama model
# ──────────────────────────────────────────────
hdr "5/6  Ollama model"

if [[ "$SKIP_OLLAMA" == "1" ]] || [[ "$SKIP_MODEL" == "1" ]]; then
  warn "ข้าม pull model"
else
  if ollama list 2>/dev/null | grep -q "^${OLLAMA_MODEL}"; then
    ok "Model ${OLLAMA_MODEL} มีอยู่แล้ว"
  else
    info "กำลัง pull ${OLLAMA_MODEL} (อาจใช้เวลานาน ขึ้นกับขนาด model) ..."
    if ollama pull "$OLLAMA_MODEL"; then
      ok "Pull ${OLLAMA_MODEL} เสร็จแล้ว"
    else
      err "Pull ${OLLAMA_MODEL} ล้มเหลว — ลองรัน: ollama pull ${OLLAMA_MODEL}"
    fi
  fi
fi

# ──────────────────────────────────────────────
# 6. โครงสร้างโฟลเดอร์และ database
# ──────────────────────────────────────────────
hdr "6/6  โฟลเดอร์และฐานข้อมูล"

for dir in carry "frames/scan" "frames/zoom" raw-vedio scripts; do
  if [[ ! -d "$dir" ]]; then
    mkdir -p "$dir"
    ok "สร้าง $dir/"
  else
    ok "$dir/ มีอยู่แล้ว"
  fi
done

DB="scripts/packages.json"
if [[ ! -f "$DB" ]]; then
  echo '{"packages":[],"next_id":1001000}' > "$DB"
  ok "สร้าง $DB (ฐานข้อมูลเริ่มต้น)"
else
  PKG_COUNT=$(python3 -c "import json; d=json.load(open('$DB')); print(len(d['packages']))" 2>/dev/null || echo "?")
  ok "$DB มีอยู่แล้ว ($PKG_COUNT พัสดุ)"
fi

# ──────────────────────────────────────────────
# สร้าง env.sh (template สำหรับ export ตัวแปร)
# ──────────────────────────────────────────────
if [[ ! -f env.sh ]]; then
  cat > env.sh <<EOF
#!/usr/bin/env bash
# env.sh — ตั้งค่า environment สำหรับระบบติดตามพัสดุ
# ใช้งาน: source env.sh

# ─── Ollama (offline) ───────────────────────
export OLLAMA_MODEL="${OLLAMA_MODEL}"
export OLLAMA_URL="http://localhost:11434"

# ─── Claude API (comment ออกถ้าใช้ Ollama) ──
# export ANTHROPIC_API_KEY="sk-ant-..."

# ─── path ของ venv ──────────────────────────
export PATH="\$PWD/.venv/bin:\$PATH"
EOF
  ok "สร้าง env.sh (template ตัวแปร environment)"
else
  ok "env.sh มีอยู่แล้ว"
fi

# ──────────────────────────────────────────────
# สรุปผล
# ──────────────────────────────────────────────
echo ""
echo -e "${BOLD}════════════════════════════════════════════${NC}"
echo -e "${BOLD}  พร้อมใช้งาน!${NC}"
echo -e "${BOLD}════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}เริ่มใช้งาน:${NC}"
echo -e "  ${BLUE}source env.sh${NC}                          # โหลด environment"
echo ""
echo -e "  ${BOLD}เพิ่มพัสดุ:${NC}"
echo -e "  ${BLUE}python scripts/add_package.py photo.jpg${NC}"
echo ""
echo -e "  ${BOLD}แยก frames จากวิดีโอ NVR:${NC}"
echo -e "  ${BLUE}python scripts/extract_frames.py --date YYYYMMDD${NC}"
echo ""
echo -e "  ${BOLD}ตามหาพัสดุ:${NC}"
echo -e "  ${BLUE}python track_package.py --id 1001000${NC}"
echo -e "  ${BLUE}python track_package.py --list${NC}"
echo ""
echo -e "  โหมดที่ใช้: ${BOLD}Ollama offline (${OLLAMA_MODEL})${NC}"
echo -e "  ดูวิธีใช้ทั้งหมด: ${BLUE}README.md${NC}"
echo ""
