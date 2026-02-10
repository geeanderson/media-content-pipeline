#!/usr/bin/env bash
set -euo pipefail

# Wrapper for cron/n8n. It never posts; it only generates local assets + queue.
# Expected to run on Ubuntu/Linux/macOS.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

load_dotenv() {
  local env_file="$1"
  [[ -f "${env_file}" ]] || return 0

  # Parse KEY=VALUE lines only. This avoids executing arbitrary shell from .env.
  # Supports quoted values with single or double quotes.
  while IFS= read -r line; do
    [[ -z "${line}" ]] && continue
    [[ "${line}" =~ ^[[:space:]]*# ]] && continue
    if [[ ! "${line}" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; then
      continue
    fi

    local key="${line%%=*}"
    local val="${line#*=}"

    # Trim surrounding whitespace
    key="$(echo "${key}" | xargs)"
    val="$(echo "${val}" | xargs)"

    # Remove surrounding quotes
    if [[ "${val}" =~ ^\".*\"$ ]]; then
      val="${val:1:${#val}-2}"
    elif [[ "${val}" =~ ^\'.*\'$ ]]; then
      val="${val:1:${#val}-2}"
    fi

    export "${key}=${val}"
  done < "${env_file}"
}

load_dotenv ".env"

: "${PRODUCTS:=data/products.csv}"
: "${ASSETS:=content/raw}"
: "${SLOTS:=data/slots.json}"
: "${PROMPT:=prompts/instagram_reels.txt}"

# LLM settings
: "${LLM_PROVIDER:=ollama}"
: "${LLM_BASE_URL:=http://127.0.0.1:11434}"
: "${LLM_MODEL:=llama3.1}"
: "${BRAND_NAME:=Minha Marca}"
: "${OUTPUT_LANG:=pt-BR}"

if [[ ! -d .venv ]]; then
  echo "Missing .venv. Create it first: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 2
fi

# shellcheck disable=SC1091
source .venv/bin/activate

PY_BIN="${PY_BIN:-python}"

bash scripts/run_pipeline.sh \
  --products "${PRODUCTS}" \
  --assets "${ASSETS}" \
  --slots "${SLOTS}" \
  --prompt "${PROMPT}"
