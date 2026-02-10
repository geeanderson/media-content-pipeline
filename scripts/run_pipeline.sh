#!/usr/bin/env bash
set -euo pipefail

# Ubuntu/Linux runner. This script never posts; it only generates assets and a queue.
# It can be executed from any working directory.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

usage() {
  echo "Usage: $0 --products data/products.csv --assets content/raw --slots data/slots.json [--prompt prompts/instagram_reels.txt]" >&2
}

PRODUCTS=""
ASSETS=""
SLOTS=""
PROMPT="prompts/instagram_reels.txt"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --products) PRODUCTS="$2"; shift 2;;
    --assets) ASSETS="$2"; shift 2;;
    --slots) SLOTS="$2"; shift 2;;
    --prompt) PROMPT="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2;;
  esac
done

if [[ -z "${PRODUCTS}" || -z "${ASSETS}" || -z "${SLOTS}" ]]; then
  usage
  exit 2
fi

: "${LLM_PROVIDER:=ollama}"
: "${LLM_BASE_URL:=http://127.0.0.1:11434}"
: "${LLM_MODEL:=llama3.1}"
: "${BRAND_NAME:=Minha Marca}"
: "${OUTPUT_LANG:=pt-BR}"

PY_BIN="${PY_BIN:-}"
if [[ -z "${PY_BIN}" ]]; then
  if command -v python >/dev/null 2>&1; then
    PY_BIN="python"
  else
    PY_BIN="python3"
  fi
fi

"${PY_BIN}" scripts/generate_content.py \
  --products "${PRODUCTS}" \
  --prompt "${PROMPT}" \
  --out content/generated \
  --provider "${LLM_PROVIDER}" \
  --base-url "${LLM_BASE_URL}" \
  --model "${LLM_MODEL}" \
  --brand "${BRAND_NAME}" \
  --lang "${OUTPUT_LANG}"

VIDEO_EXTRA=()
if [[ -n "${AUDIO_FILE:-}" ]]; then
  VIDEO_EXTRA+=(--audio "${AUDIO_FILE}")
fi

# Enable TTS if requested (requires Piper installed + voice model files).
if [[ -n "${TTS_ENABLED:-}" ]]; then
  VIDEO_EXTRA+=(--tts)
fi
if [[ -n "${PIPER_MODEL:-}" ]]; then
  VIDEO_EXTRA+=(--piper-model "${PIPER_MODEL}")
fi
if [[ -n "${PIPER_CONFIG:-}" ]]; then
  VIDEO_EXTRA+=(--piper-config "${PIPER_CONFIG}")
fi
if [[ -n "${TTS_FROM:-}" ]]; then
  VIDEO_EXTRA+=(--tts-from "${TTS_FROM}")
fi

"${PY_BIN}" scripts/generate_video.py \
  --products "${PRODUCTS}" \
  --assets "${ASSETS}" \
  --generated content/generated \
  --template scripts/templates/basic_reel.json \
  "${VIDEO_EXTRA[@]}"

"${PY_BIN}" scripts/schedule_queue.py \
  --generated content/generated \
  --ready content/ready_to_post \
  --slots "${SLOTS}"

echo "OK: conteudo gerado em content/generated e fila em content/ready_to_post/POSTING_QUEUE.csv"
