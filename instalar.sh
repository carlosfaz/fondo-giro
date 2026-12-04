#!/bin/sh
# Instala para el usuario actual. Con --autoarranque se inicia con la sesión.
set -e
cd "$(dirname "$(readlink -f "$0")")"
RAIZ="$(pwd)"
PAQUETES="build-essential libgl-dev libx11-dev libxrandr-dev libxext-dev zlib1g-dev inkscape python3-gi python3-cairo gir1.2-gtk-3.0 x11-utils"

falta=""
command -v cargo >/dev/null || falta="$falta cargo(https://rustup.rs)"
for p in cc inkscape xprop pgrep; do command -v "$p" >/dev/null || falta="$falta $p"; done
/usr/bin/python3 -c "import cairo, gi; gi.require_version('Gtk', '3.0')" 2>/dev/null || falta="$falta python3-gi/python3-cairo"
if [ -n "$falta" ]; then
  echo "Falta:$falta"
  echo "En Debian/Ubuntu: sudo apt install $PAQUETES procps"
  exit 1
fi
if ! cargo build --release; then
  echo "No compiló. En Debian/Ubuntu: sudo apt install $PAQUETES"
  exit 1
fi
install -Dm755 target/release/fondo-giro "$HOME/.local/bin/fondo-giro"
mkdir -p "$HOME/.local/share/fondo-giro" "$HOME/.local/share/applications"
# -u: no pisa la imagen elegida en la ventana si es más reciente que assets/
cp -u assets/lamina.pgm.gz assets/diseno.conf "$HOME/.local/share/fondo-giro/"
# la ventana, en el menú de aplicaciones (usa esta carpeta: no la borres)
printf '[Desktop Entry]\nType=Application\nName=Fondo El Giro\nExec="%s"\nIcon=preferences-desktop-wallpaper\nCategories=Settings;\n' "$RAIZ/herramientas/ventana.py" > "$HOME/.local/share/applications/fondo-giro.desktop"
if [ "$1" = "--autoarranque" ]; then
  mkdir -p "$HOME/.config/autostart"
  printf '[Desktop Entry]\nType=Application\nName=Fondo El Giro\nExec="%s"\n' "$HOME/.local/bin/fondo-giro" > "$HOME/.config/autostart/fondo-giro.desktop"
  echo "Arrancará al iniciar sesión."
fi
if [ -z "$DISPLAY" ]; then
  echo "Instalado. No hay sesión gráfica: ábrelo desde el escritorio."
  exit 0
fi
pkill -x fondo-giro || true
for i in 1 2 3 4 5 6 7 8 9 10; do pgrep -r R,S,D -x fondo-giro >/dev/null || break; sleep 0.1; done
setsid -f "$HOME/.local/bin/fondo-giro" >/dev/null 2>&1
echo "En marcha. Ventana: busca «Fondo El Giro» en el menú. Parar: pkill -x fondo-giro"
