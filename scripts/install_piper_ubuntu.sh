#!/usr/bin/env bash
set -euo pipefail

# Installs Piper TTS (pip) into the project's venv and downloads a default PT-BR voice.
# Requires internet.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [[ ${EUID:-$(id -u)} -eq 0 ]]; then
  echo "Do not run as root. Use a normal user with sudo for apt, if needed." >&2
fi

if [[ ! -d .venv ]]; then
  echo "Missing .venv. Create it first: python3 -m venv .venv" >&2
  exit 2
fi

# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install "piper-tts>=1.2.0"
python -m pip install "pathvalidate>=3.2.0"

if ! command -v piper >/dev/null 2>&1; then
  echo "ERROR: piper CLI not found after install. Check pip output above." >&2
  echo "Try: python -m pip install --force-reinstall piper-tts" >&2
  exit 2
fi

python - <<'PY'
import pathvalidate
print("OK: pathvalidate import:", pathvalidate.__version__)
PY

VOICE_ID="${PIPER_VOICE_ID:-pt_BR-faber-medium}"
VOICE_DIR="models/piper/voices/${VOICE_ID}"
mkdir -p "${VOICE_DIR}"

# Default voice files are hosted under rhasspy/piper-voices.
# These URLs are stable for the tag v1.0.0. You can change tag/voice if desired.
TAG="${PIPER_VOICES_TAG:-v1.0.0}"
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/${TAG}"

ONNX_PATH="${VOICE_DIR}/${VOICE_ID}.onnx"
JSON_PATH="${VOICE_DIR}/${VOICE_ID}.onnx.json"

# Derive repo path from VOICE_ID pattern: <locale>-<name>-<quality>
# Example: pt_BR-faber-medium -> pt/pt_BR/faber/medium/<voice_id>.onnx
IFS='-' read -r LOCALE VOICE_NAME VOICE_QUALITY <<<"${VOICE_ID}"
LANG_FAMILY="${LOCALE%%_*}"
if [[ -z "${LOCALE}" || -z "${VOICE_NAME}" || -z "${VOICE_QUALITY}" ]]; then
  echo "ERROR: invalid PIPER_VOICE_ID: ${VOICE_ID} (expected LOCALE-NAME-QUALITY)" >&2
  exit 2
fi

VOICE_URL_BASE="${BASE}/${LANG_FAMILY}/${LOCALE}/${VOICE_NAME}/${VOICE_QUALITY}"

if [[ ! -f "${ONNX_PATH}" ]]; then
  curl -fL "${VOICE_URL_BASE}/${VOICE_ID}.onnx?download=true" -o "${ONNX_PATH}"
fi
if [[ ! -f "${JSON_PATH}" ]]; then
  curl -fL "${VOICE_URL_BASE}/${VOICE_ID}.onnx.json?download=true" -o "${JSON_PATH}"
fi

if [[ ! -s "${ONNX_PATH}" || ! -s "${JSON_PATH}" ]]; then
  echo "ERROR: voice download incomplete." >&2
  echo "Tried base URL: ${VOICE_URL_BASE}" >&2
  echo "Files:" >&2
  ls -la "${VOICE_DIR}" >&2 || true
  exit 2
fi

echo "OK: Piper installed in venv and voice downloaded:"
echo "  ${ONNX_PATH}"
echo "  ${JSON_PATH}"
echo
echo "Enable in pipeline:"
echo "  export TTS_ENABLED=1"
echo "  export PIPER_MODEL=\"${ONNX_PATH}\""
echo "  export PIPER_CONFIG=\"${JSON_PATH}\""
