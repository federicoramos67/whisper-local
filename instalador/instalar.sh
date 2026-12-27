#!/usr/bin/env bash
# Instala Whisper Local para este usuario, sin permisos de administrador.
#   bash instalar.sh                 instala o actualiza
#   bash instalar.sh --desinstalar   lo quita (deja modelos, configuración y textos)
set -euo pipefail

datos="${XDG_DATA_HOME:-$HOME/.local/share}"
destino="$datos/whisper-local/programa"
menu="$datos/applications/whisper-local.desktop"
icono="$datos/icons/hicolor/256x256/apps/whisper-local.png"

if [[ "${1:-}" == "--desinstalar" ]]; then
  rm -rf "$destino" "$menu" "$icono"
  echo "Whisper Local se desinstaló. Los modelos, la configuración y tus textos siguen en su lugar."
  exit 0
fi

reabrir=0
while (($#)); do
  case "$1" in
    --esperar) # el programa que se está actualizando
      for _ in $(seq 60); do kill -0 "$2" 2>/dev/null || break; sleep 0.5; done
      shift ;;
    --reabrir) reabrir=1 ;;
  esac
  shift
done

origen="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$(dirname "$destino")" "$(dirname "$menu")" "$(dirname "$icono")"
rm -rf "$destino.nuevo"
cp -r "$origen/WhisperLocal" "$destino.nuevo"
rm -rf "$destino"
mv "$destino.nuevo" "$destino"
cp "$destino/_internal/recursos/icono.png" "$icono"
cat > "$menu" <<FIN
[Desktop Entry]
Type=Application
Name=Whisper Local
Comment=Audio y video a texto y subtítulos
Exec="$destino/WhisperLocal" %F
Icon=$icono
Terminal=false
Categories=AudioVideo;
StartupWMClass=whisper-local
FIN
command -v update-desktop-database >/dev/null && update-desktop-database "$(dirname "$menu")" || true
echo "Listo. Buscá \"Whisper Local\" en el menú de aplicaciones."
if ((reabrir)); then nohup "$destino/WhisperLocal" >/dev/null 2>&1 & fi
