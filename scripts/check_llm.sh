#!/usr/bin/env bash
set -euo pipefail

# Verifica Ollama e LM Studio (servidores locais) no Ubuntu/Linux.
# Nao instala nada; apenas diagnostico.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

have() { command -v "$1" >/dev/null 2>&1; }

print_section() {
  echo
  echo "== $1 =="
}

check_listen_localonly() {
  local port="$1"
  if ! have ss; then
    echo "WARN: ss not found; cannot verify bind address for :${port}" >&2
    return 0
  fi

  # Typical secure binds: 127.0.0.1:PORT, [::1]:PORT
  # Risky binds: 0.0.0.0:PORT, [::]:PORT
  local out
  out="$(ss -lntH "sport = :${port}" 2>/dev/null || true)"
  if [[ -z "${out}" ]]; then
    echo "INFO: nothing listening on :${port}"
    return 0
  fi

  if echo "${out}" | grep -Eq '0\.0\.0\.0:'"${port}"'|\*:'"${port}"'|\[::\]:'"${port}"; then
    echo "WARN: service appears exposed (binds to all interfaces) on :${port}" >&2
    echo "      Fix: bind to 127.0.0.1 only (Ollama: OLLAMA_HOST=127.0.0.1:11434; LM Studio: set server host to localhost)" >&2
  else
    echo "OK: :${port} appears bound to localhost-only"
  fi
}

ollama_check() {
  print_section "Ollama"
  if ! have ollama; then
    echo "NOT INSTALLED: ollama not found in PATH"
    echo "Install (Ubuntu): sudo bash scripts/install_ollama_ubuntu.sh"
    return 0
  fi

  echo "OK: ollama present: $(command -v ollama)"
  (ollama --version 2>/dev/null || ollama -v 2>/dev/null || true) | sed -e 's/^/INFO: /'

  if have systemctl; then
    if systemctl list-unit-files 2>/dev/null | grep -q '^ollama\.service'; then
      echo "INFO: systemd unit exists: ollama.service"
      systemctl is-enabled ollama >/dev/null 2>&1 && echo "OK: enabled" || echo "INFO: not enabled"
      systemctl is-active ollama >/dev/null 2>&1 && echo "OK: active" || echo "INFO: not active"
    else
      echo "INFO: no systemd unit found (ollama.service)"
    fi
  fi

  check_listen_localonly 11434

  if have curl; then
    if curl -fsS --max-time 2 "http://127.0.0.1:11434/api/tags" >/dev/null; then
      echo "OK: Ollama API reachable at http://127.0.0.1:11434"
    else
      echo "WARN: Ollama API not reachable at http://127.0.0.1:11434" >&2
      echo "      Ensure ollama is running: ollama serve (or systemctl start ollama)" >&2
    fi
  else
    echo "WARN: curl not found; skipping HTTP check" >&2
  fi
}

lmstudio_check() {
  print_section "LM Studio"

  local lms_bin=""
  if have lms; then
    lms_bin="$(command -v lms)"
  elif [[ -x "${HOME}/.lmstudio/bin/lms" ]]; then
    lms_bin="${HOME}/.lmstudio/bin/lms"
  fi

  if [[ -z "${lms_bin}" ]]; then
    echo "NOT INSTALLED (or CLI not found): lms not found"
    echo "Install: download LM Studio for Linux, run it once, then enable the local server (OpenAI-compatible)."
    echo "Optional CLI: after first run, you may have ${HOME}/.lmstudio/bin/lms"
  else
    echo "OK: lms present: ${lms_bin}"
  fi

  check_listen_localonly 1234

  if have curl; then
    local hdr=()
    if [[ -n "${LM_API_TOKEN:-}" ]]; then
      hdr=(-H "Authorization: Bearer ${LM_API_TOKEN}")
    elif [[ -n "${LLM_API_KEY:-}" ]]; then
      hdr=(-H "Authorization: Bearer ${LLM_API_KEY}")
    fi

    if curl -fsS --max-time 2 "${hdr[@]}" "http://127.0.0.1:1234/v1/models" >/dev/null; then
      echo "OK: LM Studio API reachable at http://127.0.0.1:1234"
    else
      echo "INFO: LM Studio API not reachable at http://127.0.0.1:1234"
      echo "      In LM Studio: start 'Local Server' (OpenAI-compatible) on port 1234."
      echo "      If auth is enabled, export LM_API_TOKEN or LLM_API_KEY and re-run this check."
    fi
  else
    echo "WARN: curl not found; skipping HTTP check" >&2
  fi
}

echo "Local LLM checks (Ubuntu/Linux)"
ollama_check
lmstudio_check

echo
echo "Done"
