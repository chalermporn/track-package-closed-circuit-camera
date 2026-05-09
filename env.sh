#!/usr/bin/env bash
# env.sh — ตั้งค่า environment สำหรับระบบติดตามพัสดุ
# ใช้งาน: source env.sh

# ─── Ollama (offline) ───────────────────────
export OLLAMA_MODEL="gemma4"
export OLLAMA_URL="http://localhost:11434"

# ─── Claude API (comment ออกถ้าใช้ Ollama) ──
# export ANTHROPIC_API_KEY="sk-ant-..."

# ─── path ของ venv ──────────────────────────
export PATH="$PWD/.venv/bin:$PATH"
