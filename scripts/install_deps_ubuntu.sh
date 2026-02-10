#!/usr/bin/env bash
set -euo pipefail

# Ubuntu 24.04 dependency bootstrap (local only).
# This does NOT install Ollama/LM Studio; it only installs system deps for the pipeline.

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  echo "Run as root (use sudo): sudo bash scripts/install_deps_ubuntu.sh" >&2
  exit 2
fi

apt-get update
apt-get install -y --no-install-recommends \
  ffmpeg \
  python3 \
  python3-venv \
  python3-pip \
  fonts-dejavu-core \
  ca-certificates

echo "OK: system deps installed"
