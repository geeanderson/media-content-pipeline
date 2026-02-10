#!/usr/bin/env bash
set -euo pipefail

# Install and configure LM Studio for Linux servers via llmster (headless daemon).
# Official method: curl -fsSL https://lmstudio.ai/install.sh | bash
# Docs: https://lmstudio.ai/docs/developer/core/headless_llmster
#
# This script:
# - installs llmster + lms CLI into the target user's home (~/.lmstudio)
# - optionally downloads and loads a model
# - installs a systemd service (lmstudio.service) to start daemon + server on boot
#
# Security:
# - Server is expected to be localhost-only (default).
# - Does NOT enable CORS.

usage() {
  cat >&2 <<'EOF'
Usage:
  sudo bash scripts/install_lmstudio_headless_ubuntu.sh [--user USER] [--model MODEL_ID] [--port PORT]

Examples:
  sudo bash scripts/install_lmstudio_headless_ubuntu.sh --user ubuntu
  sudo bash scripts/install_lmstudio_headless_ubuntu.sh --user ubuntu --model openai/gpt-oss-20b --port 1234

Notes:
- Run this on Ubuntu 24.04 with internet access.
- The model download can be large.
EOF
}

TARGET_USER=""
MODEL_ID=""
PORT="1234"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --user) TARGET_USER="$2"; shift 2;;
    --model) MODEL_ID="$2"; shift 2;;
    --port) PORT="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2;;
  esac
done

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  echo "Run as root (use sudo)." >&2
  exit 2
fi

if [[ -z "${TARGET_USER}" ]]; then
  if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    TARGET_USER="${SUDO_USER}"
  else
    echo "ERROR: --user is required when running as root without sudo context." >&2
    usage
    exit 2
  fi
fi

if ! id "${TARGET_USER}" >/dev/null 2>&1; then
  echo "ERROR: user not found: ${TARGET_USER}" >&2
  exit 2
fi

TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
if [[ -z "${TARGET_HOME}" || ! -d "${TARGET_HOME}" ]]; then
  echo "ERROR: could not resolve home dir for ${TARGET_USER}" >&2
  exit 2
fi

apt-get update
apt-get install -y --no-install-recommends curl ca-certificates

echo "Installing llmster into ${TARGET_HOME} (user ${TARGET_USER})..."

# Run installer as the target user so ~/.lmstudio is created under that home.
sudo -u "${TARGET_USER}" -H bash -lc 'curl -fsSL https://lmstudio.ai/install.sh | bash'

LMS_BIN="${TARGET_HOME}/.lmstudio/bin/lms"
if [[ ! -x "${LMS_BIN}" ]]; then
  echo "ERROR: lms not found at ${LMS_BIN} after install" >&2
  exit 2
fi

echo "OK: lms installed at ${LMS_BIN}"

if [[ -n "${MODEL_ID}" ]]; then
  echo "Downloading model: ${MODEL_ID} (this may take a while)"
  sudo -u "${TARGET_USER}" -H "${LMS_BIN}" get "${MODEL_ID}"
fi

UNIT_PATH="/etc/systemd/system/lmstudio.service"

# Build unit with optional model load.
# Use oneshot+RemainAfterExit as per LM Studio docs.
{
  echo "[Unit]"
  echo "Description=LM Studio Server (llmster headless)"
  echo "After=network-online.target"
  echo "Wants=network-online.target"
  echo
  echo "[Service]"
  echo "Type=oneshot"
  echo "RemainAfterExit=yes"
  echo "User=${TARGET_USER}"
  echo "Environment=\"HOME=${TARGET_HOME}\""
  echo "ExecStartPre=${LMS_BIN} daemon up"
  if [[ -n "${MODEL_ID}" ]]; then
    echo "ExecStartPre=${LMS_BIN} load ${MODEL_ID} --yes"
  fi
  echo "ExecStart=${LMS_BIN} server start --port ${PORT}"
  echo "ExecStop=${LMS_BIN} server stop"
  echo "ExecStop=${LMS_BIN} daemon down"
  echo
  echo "[Install]"
  echo "WantedBy=multi-user.target"
} > "${UNIT_PATH}"

systemctl daemon-reload
systemctl enable lmstudio.service
systemctl restart lmstudio.service

echo "OK: lmstudio.service enabled and started"

echo "Health check (localhost):"
if curl -fsS --max-time 3 "http://127.0.0.1:${PORT}/v1/models" >/dev/null; then
  echo "OK: API reachable at http://127.0.0.1:${PORT}"
else
  echo "WARN: API not reachable yet. Check: systemctl status lmstudio" >&2
fi

echo
echo "Next: run scripts/check_llm.sh to verify bind address and status."
