#!/bin/sh
# Quita lo que puso instalar.sh. Tu fondo de XFCE nunca se modificó.
pkill -x fondo-giro || true
rm -f "$HOME/.local/bin/fondo-giro" "$HOME/.config/autostart/fondo-giro.desktop" "$HOME/.local/share/applications/fondo-giro.desktop"
rm -rf "$HOME/.local/share/fondo-giro"
echo "Desinstalado."
