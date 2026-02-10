#!/usr/bin/env bash
set -euo pipefail

# Instala e configura Ollama no Ubuntu (server local apenas).
# Requer rede (download) e root (sudo).

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  echo "Run as root (use sudo): sudo bash scripts/install_ollama_ubuntu.sh" >&2
  exit 2
fi

apt-get update
apt-get install -y --no-install-recommends curl ca-certificates

# Official installer (creates user/service on most setups).
# Source: https://ollama.com/download/linux
curl -fsSL https://ollama.com/install.sh | sh

# Force localhost-only binding even if environment is changed later.
# Default is localhost; this makes it explicit.
mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/override.conf <<'EOF'
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
EOF

systemctl daemon-reload || true
systemctl enable ollama || true
systemctl restart ollama || true

echo "OK: Ollama installed and configured for localhost-only at http://127.0.0.1:11434"

echo "Optional: pre-pull a model (will download): ollama pull llama3.1"
