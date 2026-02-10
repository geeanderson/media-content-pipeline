#!/usr/bin/env bash
set -euo pipefail

# Quick checks for Ubuntu/Linux/macOS.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

fail() { echo "ERROR: $*" >&2; exit 2; }

PY="${PY_BIN:-}"
if [[ -z "${PY}" ]]; then
  if command -v python >/dev/null 2>&1; then PY=python; else PY=python3; fi
fi

command -v "${PY}" >/dev/null 2>&1 || fail "python not found"
command -v ffmpeg >/dev/null 2>&1 || fail "ffmpeg not found (Ubuntu: sudo apt-get install ffmpeg)"
command -v ffprobe >/dev/null 2>&1 || fail "ffprobe not found (install ffmpeg)"

# Python >= 3.10
"${PY}" - <<'PY'
import sys
maj, min = sys.version_info[:2]
if (maj, min) < (3, 10):
    raise SystemExit(f"Python {maj}.{min} detected; need 3.10+")
print(f"Python OK: {sys.version.split()[0]}")
PY

# Template exists
[[ -f scripts/templates/basic_reel.json ]] || fail "missing scripts/templates/basic_reel.json"
[[ -f data/slots.json ]] || fail "missing data/slots.json"
[[ -f data/products.csv ]] || echo "WARN: data/products.csv not found (set PRODUCTS or create file)" >&2
[[ -d content/raw ]] || echo "WARN: content/raw not found (assets directory)" >&2

# Font availability (used by ffmpeg drawtext)
if [[ -n "${FONT_FILE:-}" ]]; then
  [[ -f "${FONT_FILE}" ]] || fail "FONT_FILE set but not found: ${FONT_FILE}"
else
  if [[ ! -f /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf ]]; then
    echo "WARN: default font not found; set FONT_FILE env or install DejaVuSans" >&2
  fi
fi

# Virtualenv presence (warn only)
[[ -d .venv ]] || echo "WARN: .venv not found; run python3 -m venv .venv && pip install -r requirements.txt" >&2

# LLM endpoint (best-effort)
: "${LLM_PROVIDER:=ollama}"
: "${LLM_BASE_URL:=http://127.0.0.1:11434}"

if command -v curl >/dev/null 2>&1; then
  if [[ "${LLM_PROVIDER}" == "ollama" ]]; then
    curl -fsS "${LLM_BASE_URL%/}/api/tags" >/dev/null || fail "cannot reach Ollama at ${LLM_BASE_URL}"
  else
    # LM Studio OpenAI-compatible
    hdr=()
    if [[ -n "${LM_API_TOKEN:-}" ]]; then
      hdr=(-H "Authorization: Bearer ${LM_API_TOKEN}")
    elif [[ -n "${LLM_API_KEY:-}" ]]; then
      hdr=(-H "Authorization: Bearer ${LLM_API_KEY}")
    fi
    curl -fsS "${hdr[@]}" "${LLM_BASE_URL%/}/v1/models" >/dev/null || fail "cannot reach LM Studio at ${LLM_BASE_URL}"
  fi
else
  echo "WARN: curl not found; skipping LLM connectivity check" >&2
fi

echo "OK: basic checks passed"
