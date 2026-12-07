# fondo-giro

Fondo de escritorio animado para **X11 / XFCE**: una cámara recorre un dibujo SVG
y gira a una parada distinta en cada área de trabajo. Escrito en Rust, sin crates
externos, con una ventana sencilla para cambiar de dibujo.

## Instalar en otra computadora (Debian / Ubuntu)

```bash
sudo apt install git build-essential libgl-dev libx11-dev libxrandr-dev libxext-dev zlib1g-dev inkscape python3-gi python3-cairo gir1.2-gtk-3.0 x11-utils procps
```

Rust, si no lo tienes: <https://rustup.rs> (o `sudo apt install cargo`).

```bash
git clone https://github.com/carlosfaz/fondo-giro.git
```

```bash
./fondo-giro/instalar.sh --autoarranque
```

Sin `--autoarranque` no se inicia con la sesión. No borres la carpeta clonada: la
ventana y los dibujos viven en ella. Para quitar todo: `./desinstalar.sh`.

## Usar

Abre **Fondo El Giro** desde el menú (o `./herramientas/ventana.py`):

- **Elegir o arrastrar un SVG** y pulsar **Aplicar**. Cambia sin parpadeo.
- **Fondo activado:** al apagarlo se ve tu fondo de XFCE, que nunca se modifica.
- **Aplicar al iniciar sesión.**

Cada área de trabajo muestra siempre la misma parada: la 1 la primera, la 2
la segunda, etc. Todas son acercamientos: nunca se muestra el dibujo completo. Los dibujos incluidos traen 4. Con menos áreas que
paradas, las sobrantes no salen; con más, se repiten.

## Dibujos incluidos (`svg/`)

| Archivo | Obra | Origen |
|---|---|---|
| `copernico` | Typus universi orbis (la esfera y el durmiente) | grabado antiguo, vectorizado |
| `durero-rinoceronte` | Alberto Durero, *Rhinocerus*, 1515 | [Wikimedia Commons, MET, CC0](https://commons.wikimedia.org/wiki/File:The_Rhinoceros_MET_MM2134.jpg) |
| `san-miguel` | Alberto Durero, San Miguel contra el dragón | [Wikimedia Commons, Rijksmuseum, CC0](https://commons.wikimedia.org/wiki/File:Aartsengel_Micha%C3%ABl_en_zijn_engelen_bestrijden_enkele_draken,_RP-P-OB-1389.jpg) |
| `tory-justa` | Caballero a caballo, duplicado en espejo | A. Bernard, *Geofroy Tory* (1909), Internet Archive |

Las obras originales son de dominio público.

## Añadir tus propios dibujos

El dibujo se pinta como **una sola tinta** sobre un fondo liso, usando la
transparencia del SVG. Un `.conf` con el mismo nombre ajusta el resultado:

```
id dibujo            # elemento a dibujar (sin él, todo el SVG)
area pagina          # encuadre = página del SVG
ancho 3840           # píxeles de la textura (máximo 16384)
tinta 255 255 255
fondo 0 0 0
duracion 450         # ms del giro
curva 4              # frenada (0.1 a 20)
ocupacion 1.0        # tamaño base (zoom 1 = dibujo completo; úsalo solo como base)
parada 0.5 0.5 1.8   # x y (0 a 1) y acercamiento (0.1 a 50)
parada 0.3 0.2 2.6
```

Si el SVG trae un rectángulo de fondo, indica con `id` solo el dibujo. Sin `.conf`
se usan paradas genéricas. A mano, sin la ventana:
`./herramientas/generar.py svg/dibujo.svg && ./instalar.sh`.

## Cómo está hecho

| Ruta | Función |
|---|---|
| `svg/` | dibujos y sus ajustes |
| `herramientas/generar.py` | SVG → `assets/` (máscara comprimida y `diseno.conf`), con Inkscape |
| `herramientas/ventana.py` | ventana GTK 3 |
| `src/` | el fondo: Xlib, XRandR, XShape y OpenGL |
| `assets/` | imagen inicial que instala `instalar.sh` |
| `pruebas/robustez.py` | pruebas |

- Una ventana de tipo escritorio por monitor, transparente a los clics.
- En reposo duerme esperando eventos de X.
- Una sola instancia por pantalla.
- Recarga en caliente: la ventana escribe un número en `_FONDO_GIRO_RECARGA`; el
  programa relee la carpeta instalada y responde en `_FONDO_GIRO_LISTO` (0 = falló,
  se conserva la imagen anterior).

## Pruebas

Requieren además `sudo apt install xserver-xephyr x11-xserver-utils`.

```bash
cargo build --release && ./pruebas/robustez.py
```

Cubren entradas dañadas, 1500 diseños aleatorios, giro, recarga, memoria, CPU en
reposo, instancia única, dos monitores virtuales, la lógica de la ventana e
instalar/desinstalar. Abren ventanas de prueba (Xephyr) y no tocan el fondo en marcha.

## Límites

- Solo X11 con un gestor que publique `_NET_CURRENT_DESKTOP`. **No funciona en Wayland.**
- Probado en Debian con XFCE 4.20. Los dos monitores solo con monitores virtuales.
- Los clics en la ventana (arrastrar, botones) no tienen prueba automática.
