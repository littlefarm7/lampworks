#!/usr/bin/env bash
# Instalador do LampWorks para Linux (Fedora, Mint/LMDE, Ubuntu) e macOS.
# Uso: bash install.sh
set -euo pipefail

REPO_URL="${LAMPWORKS_REPO:-https://github.com/littlefarm7/lampworks.git}"
DADOS="${XDG_DATA_HOME:-$HOME/.local/share}/lampworks"
CODIGO="$DADOS/codigo"

passo() { printf '\n\033[1;34m==> %s\033[0m\n' "$1"; }

passo "1/4 Instalando FFmpeg e Git (só o que faltar)"
FALTA=()
command -v ffmpeg >/dev/null 2>&1 || FALTA+=(ffmpeg)
command -v git >/dev/null 2>&1 || FALTA+=(git)
command -v curl >/dev/null 2>&1 || FALTA+=(curl)
if [ ${#FALTA[@]} -gt 0 ]; then
  if command -v dnf >/dev/null 2>&1; then
    # Fedora: o pacote livre do FFmpeg se chama ffmpeg-free.
    sudo dnf install -y "${FALTA[@]/#ffmpeg/ffmpeg-free}"
  elif command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update -y && sudo apt-get install -y "${FALTA[@]}"
  elif command -v brew >/dev/null 2>&1; then
    brew install "${FALTA[@]}"
  else
    echo "Instale ${FALTA[*]} pelo gerenciador do seu sistema e rode de novo." >&2
    exit 1
  fi
else
  echo "FFmpeg, Git e curl já instalados."
fi

passo "2/4 Instalando o uv (gerencia o Python 3.12 sozinho)"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

passo "3/4 Baixando o LampWorks"
DIR_SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo "")"
if [ -n "$DIR_SCRIPT" ] && [ -f "$DIR_SCRIPT/pyproject.toml" ] && grep -q 'name = "lampworks"' "$DIR_SCRIPT/pyproject.toml"; then
  ORIGEM="$DIR_SCRIPT"            # rodando de dentro de uma cópia do código
else
  mkdir -p "$DADOS"
  if [ -d "$CODIGO/.git" ]; then git -C "$CODIGO" pull --ff-only; else git clone "$REPO_URL" "$CODIGO"; fi
  ORIGEM="$CODIGO"
fi

passo "4/4 Instalando o comando 'lampworks'"
EXTRA=""
# Janela própria (pywebview) precisa de GTK/WebKit no Linux; se falhar, usa o navegador.
if [ "$(uname)" = "Darwin" ] || python3 -c "import gi" >/dev/null 2>&1; then EXTRA="[janela]"; fi
uv tool install --python 3.12 --force "${ORIGEM}${EXTRA}" || uv tool install --python 3.12 --force "$ORIGEM"
uv tool update-shell >/dev/null 2>&1 || true

printf '\n\033[1;32mPronto!\033[0m Abra um terminal novo e rode:\n\n  lampworks iniciar\n\n'
