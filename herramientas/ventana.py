#!/usr/bin/python3
"""Ventana para elegir o arrastrar un SVG y ponerlo de fondo."""
import os, shutil, subprocess, threading, time
from pathlib import Path
import gi
gi.require_version('Gtk', '3.0'); gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk

raiz = Path(__file__).resolve().parent.parent
carpeta = raiz / 'svg'
instalado = Path.home() / '.local/share/fondo-giro'
programa = Path.home() / '.local/bin/fondo-giro'
inicio = Path.home() / '.config/autostart/fondo-giro.desktop'

def activo():
    return subprocess.run(['pgrep', '-r', 'R,S,D', '-x', 'fondo-giro'], stdout=subprocess.DEVNULL).returncode == 0

def activar(si):
    """Desactivar cierra el programa y reaparece el fondo de XFCE, que no se toca."""
    if si and not programa.exists():
        raise RuntimeError('El fondo no está instalado: ejecuta ./instalar.sh')
    subprocess.run(['pkill', '-x', 'fondo-giro'])
    for _ in range(50):
        if not activo():
            break
        time.sleep(0.02)
    else:
        subprocess.run(['pkill', '-KILL', '-x', 'fondo-giro'])
        time.sleep(0.1)
    if si:
        hijo = subprocess.Popen([str(programa)], start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Thread(target=hijo.wait, daemon=True).start()  # sin procesos zombi
        time.sleep(0.8)
        if hijo.poll() is not None:
            raise RuntimeError('El fondo se cerró al arrancar.')

def propiedad(nombre):
    r = subprocess.run(['xprop', '-root', nombre], capture_output=True, text=True, timeout=5)
    return r.stdout.rpartition('=')[2].strip()

def recargar():
    """Pide al fondo en marcha que lea la imagen nueva sin cerrar su ventana.
    True: hecho. False: no contesta (versión antigua). Error: no pudo leerla."""
    pedido = str(time.time_ns() % 2_000_000_000 + 1)
    subprocess.run(['xprop', '-root', '-f', '_FONDO_GIRO_LISTO', '32c', '-remove', '_FONDO_GIRO_LISTO'], timeout=5)
    subprocess.run(['xprop', '-root', '-f', '_FONDO_GIRO_RECARGA', '32c', '-set', '_FONDO_GIRO_RECARGA', pedido],
                   check=True, timeout=5)
    for _ in range(100):
        listo = propiedad('_FONDO_GIRO_LISTO')
        if listo == pedido:
            return True
        if listo == '0':
            raise RuntimeError('El fondo no pudo leer la imagen nueva.')
        time.sleep(0.05)
    return False

def mostrar():
    """Muestra la imagen instalada; solo arranca el programa si hace falta."""
    if not (activo() and recargar()):
        activar(True)

def al_iniciar(si):
    if si:
        inicio.parent.mkdir(parents=True, exist_ok=True)
        inicio.write_text('[Desktop Entry]\nType=Application\nName=Fondo El Giro\n'
                          f'Exec="{programa}"\n')
    else:
        inicio.unlink(missing_ok=True)

def poner(origen, destino):
    """Copia atómica."""
    tmp = destino.with_name(destino.name + '.tmp')
    shutil.copyfile(origen, tmp)
    os.replace(tmp, destino)

def aplicar_svg(origen):
    """Copia el SVG a svg/, genera la lámina y la muestra sin parpadeo.
    Si algo falla, queda el fondo anterior y no se deja basura en svg/."""
    if not programa.exists():
        raise RuntimeError('El fondo no está instalado: ejecuta ./instalar.sh')
    if not origen.is_file():
        raise RuntimeError(f'No existe {origen.name}.')
    destino = carpeta / (origen.stem + '.svg')
    nuevos = []
    if not (destino.exists() and origen.samefile(destino)):
        for de, a in ((origen, destino), (origen.with_suffix('.conf'), destino.with_suffix('.conf'))):
            if not de.is_file():
                continue
            if a.exists() and a.read_bytes() != de.read_bytes():
                raise RuntimeError(f'Ya hay otro {a.name} en svg/. Cambia el nombre.')
            if not a.exists():
                nuevos.append((de, a))
    try:
        for de, a in nuevos:
            poner(de, a)
        r = subprocess.run([str(raiz / 'herramientas/generar.py'), str(destino)], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[-300:] or 'No se pudo leer el SVG.')
        instalado.mkdir(parents=True, exist_ok=True)
        nombres = ('lamina.pgm.gz', 'diseno.conf')
        antes = {n: (instalado / n).read_bytes() for n in nombres if (instalado / n).exists()}
        try:
            for n in nombres:
                poner(raiz / 'assets' / n, instalado / n)
            mostrar()
        except Exception:
            for n, datos in antes.items():
                (instalado / n).write_bytes(datos)
            mostrar()
            raise
    except Exception:
        for _, a in nuevos:
            a.unlink(missing_ok=True)
        raise

class Ventana(Gtk.Window):
    def __init__(self):
        super().__init__(title='Fondo El Giro')
        self.set_default_size(420, 220)
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=18)
        self.add(caja)
        caja.pack_start(Gtk.Label(label='Arrastra aquí un SVG o elígelo'), True, True, 0)
        self.selector = Gtk.FileChooserButton(title='Elegir SVG')
        filtro = Gtk.FileFilter(); filtro.set_name('SVG'); filtro.add_pattern('*.svg'); filtro.add_pattern('*.SVG')
        self.selector.add_filter(filtro)
        self.selector.set_current_folder(str(carpeta))
        self.selector.connect('file-set', lambda s: self.elegir(Path(s.get_filename())))
        caja.pack_start(self.selector, False, False, 0)
        self.boton = Gtk.Button(label='Aplicar', sensitive=False)
        self.boton.connect('clicked', self.aplicar)
        caja.pack_start(self.boton, False, False, 0)
        self.estado = Gtk.Label(wrap=True, max_width_chars=45)
        caja.pack_start(self.estado, False, False, 0)
        fila = Gtk.Box(spacing=12)
        fila.pack_start(Gtk.Label(label='Fondo activado', xalign=0), True, True, 0)
        self.interruptor = Gtk.Switch(active=activo())
        self.senal = self.interruptor.connect('notify::active', self.cambiar_activo)
        fila.pack_start(self.interruptor, False, False, 0)
        caja.pack_start(fila, False, False, 0)
        marca = Gtk.CheckButton(label='Aplicar al iniciar sesión', active=inicio.exists())
        marca.connect('toggled', self.cambiar_inicio)
        caja.pack_start(marca, False, False, 0)
        self.svg = None
        self.trabajando = False
        self.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect('drag-data-received', self.soltar)

    def cambiar_inicio(self, marca):
        try:
            al_iniciar(marca.get_active())
        except OSError as e:
            self.estado.set_text(f'No se pudo cambiar el inicio: {e}')

    def mostrar_activo(self, si):
        with self.interruptor.handler_block(self.senal):
            self.interruptor.set_active(si)

    def cambiar_activo(self, interruptor, _):
        si = interruptor.get_active()
        try:
            activar(si)
            self.estado.set_text('Fondo activado.' if si else 'Desactivado: vuelve tu fondo original.')
        except Exception as e:
            self.estado.set_text(str(e))
            self.mostrar_activo(activo())

    def ocupado(self, si):
        """Mientras se aplica no se admite otra orden."""
        self.trabajando = si
        self.boton.set_sensitive(not si and self.svg is not None)
        self.interruptor.set_sensitive(not si)

    def elegir(self, ruta):
        valido = ruta.suffix.lower() == '.svg'
        self.svg = ruta if valido else None
        self.boton.set_sensitive(valido and not self.trabajando)
        self.estado.set_text(ruta.name if valido else 'Ese archivo no es un SVG.')

    def soltar(self, _w, _c, _x, _y, datos, *_):
        uris = datos.get_uris()
        if uris:
            try:
                self.elegir(Path(GLib.filename_from_uri(uris[0])[0]))
            except GLib.Error:
                self.estado.set_text('Solo se admiten archivos locales.')

    def aplicar(self, _):
        self.ocupado(True)
        self.estado.set_text('Aplicando…')
        def trabajo(svg):
            try:
                aplicar_svg(svg); msg = f'Listo: {svg.name} es tu fondo.'
            except Exception as e:
                msg = str(e)
            def fin():
                self.estado.set_text(msg); self.ocupado(False)
                self.mostrar_activo(activo())
            GLib.idle_add(fin)
        threading.Thread(target=trabajo, args=(self.svg,), daemon=True).start()

if __name__ == '__main__':
    v = Ventana(); v.connect('destroy', Gtk.main_quit); v.show_all(); Gtk.main()
