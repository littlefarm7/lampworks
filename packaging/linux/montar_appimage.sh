#!/usr/bin/env bash
# Monta o LampWorks-<versão>-Linux-x86_64.AppImage a partir da pasta do PyInstaller.
# Uso: packaging/linux/montar_appimage.sh <pasta dist/LampWorks> <versão> <pasta de saída>
set -euo pipefail
BUNDLE="$1"; VERSAO="$2"; SAIDA="$3"
RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"
TRAB="$(mktemp -d)"
APPDIR="$TRAB/LampWorks.AppDir"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/share/icons/hicolor/256x256/apps" "$SAIDA"
cp -a "$BUNDLE" "$APPDIR/usr/lib/lampworks"
cp "$RAIZ/packaging/linux/AppRun" "$APPDIR/AppRun"
cp "$RAIZ/packaging/linux/lampworks.desktop" "$APPDIR/lampworks.desktop"
cp "$RAIZ/packaging/icones/lampworks-256.png" "$APPDIR/lampworks.png"
cp "$RAIZ/packaging/icones/lampworks-256.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/lampworks.png"
FERRAMENTA="$TRAB/appimagetool"
curl -sfL -o "$FERRAMENTA" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x "$FERRAMENTA"
ARCH=x86_64 "$FERRAMENTA" --appimage-extract-and-run --no-appstream "$APPDIR" "$SAIDA/LampWorks-$VERSAO-Linux-x86_64.AppImage"
rm -rf "$TRAB"
ls -la "$SAIDA"
