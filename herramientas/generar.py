#!/usr/bin/python3
"""svg/ -> assets/ (lo que lee el programa en Rust).
Uso: generar.py [dibujo.svg]   sin argumento toma el .svg más reciente de svg/.
Necesita inkscape y python3-cairo. Si algo falla, assets/ no se toca."""
import gzip, math, os, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
import cairo

MAXIMO = 16384  # lado máximo que acepta src/datos.rs
raiz = Path(__file__).resolve().parent.parent

class Fallo(Exception):
    pass

def numeros(texto, cuantos, minimo, maximo, que):
    try:
        v = [float(x) for x in texto.split()]
    except ValueError:
        v = []
    if len(v) != cuantos or not all(math.isfinite(x) and minimo <= x <= maximo for x in v):
        raise Fallo(f'{que}: se esperaban {cuantos} números entre {minimo} y {maximo}, hay «{texto}»')
    return v

RANGOS = {'ancho': (1, 64, MAXIMO), 'tinta': (3, 0, 255), 'fondo': (3, 0, 255),
          'duracion': (1, 16, 60000), 'curva': (1, 0.1, 20), 'ocupacion': (1, 0.05, 4)}

def leer_ajustes(svg):
    ajustes = {'ancho': '3600', 'tinta': '255 255 255', 'fondo': '0 0 0',
               'duracion': '450', 'curva': '4', 'ocupacion': '0.94'}
    paradas = []
    conf = svg.with_suffix('.conf')
    if conf.exists():
        for linea in conf.read_text(encoding='utf-8', errors='replace').splitlines():
            clave, _, valor = linea.split('#')[0].strip().partition(' ')
            valor = valor.strip()
            if clave == 'parada':
                x, y, z = numeros(valor, 3, 0, 50, f'{conf.name}: parada')
                if not (x <= 1 and y <= 1 and z >= 0.1):
                    raise Fallo(f'{conf.name}: parada fuera de rango «{valor}»')
                paradas.append(valor)
            elif clave:
                ajustes[clave] = valor
    for clave, (n, a, b) in RANGOS.items():
        numeros(ajustes[clave], n, a, b, f'{conf.name}: {clave}')
    return ajustes, paradas or ['0.5 0.5 1.8', '0.25 0.25 2.5', '0.75 0.25 2.5', '0.75 0.75 2.5']

def mascara(svg, ajustes):
    """La tinta del SVG como canal alfa: (ancho, alto, bytes)."""
    try:
        if not ET.parse(svg).getroot().tag.endswith('svg'):
            raise Fallo(f'{svg.name} no es un SVG')
    except (ET.ParseError, OSError) as e:
        raise Fallo(f'{svg.name} no se puede leer: {e}')
    ident = ajustes.get('id')
    consulta = ['inkscape', str(svg)] + ([f'--query-id={ident}'] if ident else [])
    def medir(opcion):
        r = subprocess.run(consulta + [opcion], capture_output=True, text=True, timeout=300)
        try:
            return float(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise Fallo(f'{svg.name}: está vacío o no existe el id «{ident}»')
    if ident and not any(e.get('id') == ident for e in ET.parse(svg).iter()):
        raise Fallo(f'{svg.name}: no existe el id «{ident}»')
    pagina = ajustes.get('area') == 'pagina'
    if pagina:
        consulta = ['inkscape', str(svg)]
    w, h = medir('--query-width'), medir('--query-height')
    if not (w > 0 and h > 0):
        raise Fallo(f'{svg.name}: no tiene tamaño')
    ancho = int(float(ajustes['ancho']))
    ancho = max(2, min(ancho, int(MAXIMO * w / h)))  # también limita los muy altos
    if ancho * h / w < 2:
        raise Fallo(f'{svg.name}: demasiado alargado')
    with tempfile.TemporaryDirectory() as tmp:
        crudo = Path(tmp) / 'crudo.png'
        orden = ['inkscape', str(svg), '-w', str(ancho), '-o', str(crudo)]
        if ident:
            orden += [f'--export-id={ident}', '--export-id-only']
        if pagina:
            orden += ['--export-area-page']
        r = subprocess.run(orden, capture_output=True, timeout=600)
        if r.returncode or not crudo.exists():
            raise Fallo(f'{svg.name}: Inkscape no pudo dibujarlo')
        sup = cairo.ImageSurface.create_from_png(str(crudo))
    sup.flush()
    d, paso, w, h = bytes(sup.get_data()), sup.get_stride(), sup.get_width(), sup.get_height()
    if sup.get_format() != cairo.FORMAT_ARGB32:
        raise Fallo(f'{svg.name}: es un bloque opaco; quita el fondo o indica «id» en su .conf')
    if not (2 <= w <= MAXIMO and 2 <= h <= MAXIMO):
        raise Fallo(f'{svg.name}: tamaño no admitido {w}x{h}')
    alfa = b''.join(d[y * paso + 3:y * paso + w * 4:4] for y in range(h))
    if alfa.count(0) == len(alfa):
        raise Fallo(f'{svg.name}: no dibuja nada')
    if alfa.count(255) > 0.995 * len(alfa):
        raise Fallo(f'{svg.name}: es un bloque opaco; quita el fondo o indica «id» en su .conf')
    return w, h, alfa

def escribir(ruta, datos):
    """Escritura atómica: nunca deja un archivo a medias."""
    tmp = ruta.with_name(ruta.name + '.tmp')
    tmp.write_bytes(datos)
    os.replace(tmp, ruta)

def main():
    if len(sys.argv) > 1:
        svg = Path(sys.argv[1]).resolve()
    else:
        todos = sorted((raiz / 'svg').glob('*.svg'), key=lambda p: p.stat().st_mtime)
        if not todos:
            raise Fallo('No hay ningún .svg en svg/')
        svg = todos[-1]
    ajustes, paradas = leer_ajustes(svg)
    w, h, alfa = mascara(svg, ajustes)
    lineas = ['# generado por herramientas/generar.py: no editar a mano']
    lineas += [f'{k} {ajustes[k]}' for k in ('tinta', 'fondo', 'duracion', 'curva', 'ocupacion')]
    lineas += [f'parada {p}' for p in paradas]
    salida = raiz / 'assets'
    salida.mkdir(exist_ok=True)
    escribir(salida / 'lamina.pgm.gz', gzip.compress(b'P5\n%d %d\n255\n' % (w, h) + alfa, 6, mtime=0))
    escribir(salida / 'diseno.conf', ('\n'.join(lineas) + '\n').encode())
    print(f'{svg.name}: lámina {w}x{h}, {len(paradas)} paradas')

if __name__ == '__main__':
    try:
        main()
    except (Fallo, OSError, subprocess.TimeoutExpired, cairo.Error) as e:
        sys.exit(f'Error: {e}')
