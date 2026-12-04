//! fondo-giro: fondo de escritorio X11 que recorre un grabado al cambiar de
//! espacio de trabajo. La imagen sale de un SVG (ver svg/).
//! Uso: fondo-giro [-d carpeta_assets] [-t milisegundos] [-v]
//! Recarga en caliente: al escribir un número en la propiedad _FONDO_GIRO_RECARGA
//! de la raíz, vuelve a leer la carpeta sin cerrar la ventana y responde con ese
//! número en _FONDO_GIRO_LISTO (0 si falló y sigue la imagen anterior).
mod datos;
mod ffi;

use datos::{Camara, Diseno, Imagen};
use ffi::*;
use std::ffi::{c_int, CString};
use std::path::{Path, PathBuf};
use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

const TEXTURE_2D: u32 = 0x0DE1;
const EXPOSE: c_int = 12;
const PROPERTY_NOTIFY: c_int = 28;

static SALIR: AtomicBool = AtomicBool::new(false);
extern "C" fn terminar(_: c_int) {
    SALIR.store(true, Ordering::SeqCst);
}

#[derive(Clone, Copy, PartialEq)]
struct Monitor {
    x: i32,
    y: i32,
    w: i32,
    h: i32,
}

struct Textura {
    id: u32,
    w: f64,
    h: f64,
}

struct X {
    dpy: *mut Display,
    root: Window,
    visual: *mut XVisualInfo,
    mapa: u64,
    ctx: GlxContext,
    ventanas: Vec<(Window, Monitor)>,
}

impl X {
    fn atomo(&self, n: &str) -> Atom {
        let c = CString::new(n).expect("nombre de átomo");
        unsafe { XInternAtom(self.dpy, c.as_ptr(), 0) }
    }

    fn propiedad(&self, nombre: &str, def: i64) -> i64 {
        let (mut tipo, mut fmt, mut n, mut resto, mut d) = (0, 0, 0, 0, null_mut());
        // SAFETY: se piden como mucho 4 bytes de un CARDINAL y se libera la memoria.
        unsafe {
            let ok = XGetWindowProperty(self.dpy, self.root, self.atomo(nombre), 0, 1, 0, 6, &mut tipo, &mut fmt, &mut n, &mut resto, &mut d);
            let mut v = def;
            if ok == 0 && !d.is_null() {
                if n > 0 && fmt == 32 {
                    v = *(d as *const std::ffi::c_long) as i64;
                }
                XFree(d.cast());
            }
            v
        }
    }

    fn monitores(&self) -> Vec<Monitor> {
        let mut lista: Vec<Monitor> = Vec::new();
        // SAFETY: XRandR devuelve `n` elementos contiguos.
        unsafe {
            let mut n = 0;
            let r = XRRGetMonitors(self.dpy, self.root, 1, &mut n);
            if !r.is_null() {
                for i in 0..n.max(0) as usize {
                    let m = &*r.add(i);
                    let m = Monitor { x: m.x, y: m.y, w: m.width, h: m.height };
                    if m.w > 0 && m.h > 0 && !lista.contains(&m) {
                        lista.push(m);
                    }
                }
                XRRFreeMonitors(r);
            }
            if lista.is_empty() {
                let s = XDefaultScreen(self.dpy);
                lista.push(Monitor { x: 0, y: 0, w: XDisplayWidth(self.dpy, s), h: XDisplayHeight(self.dpy, s) });
            }
        }
        lista
    }

    fn crear_ventanas(&mut self) {
        // SAFETY: llamadas Xlib con una conexión y un visual válidos.
        unsafe {
            glXMakeCurrent(self.dpy, 0, null_mut());
            for (w, _) in self.ventanas.drain(..) {
                XDestroyWindow(self.dpy, w);
            }
            for m in self.monitores() {
                let mut a: XSetWindowAttributes = std::mem::zeroed();
                a.colormap = self.mapa;
                a.event_mask = 1 << 15; // Exposure
                let v = &*self.visual;
                let mascara = (1 << 1) | (1 << 3) | (1 << 11) | (1 << 13);
                let w = XCreateWindow(self.dpy, self.root, m.x, m.y, m.w as u32, m.h as u32, 0, v.depth, 1, v.visual, mascara, &mut a);
                XStoreName(self.dpy, w, b"fondo-giro\0".as_ptr().cast());
                let poner = |prop: &str, tipo: Atom, vals: &[u64]| {
                    XChangeProperty(self.dpy, w, self.atomo(prop), tipo, 32, 0, vals.as_ptr().cast(), vals.len() as i32);
                };
                poner("_NET_WM_WINDOW_TYPE", 4, &[self.atomo("_NET_WM_WINDOW_TYPE_DESKTOP")]);
                let estados = ["_NET_WM_STATE_BELOW", "_NET_WM_STATE_STICKY", "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER"];
                poner("_NET_WM_STATE", 4, &estados.map(|e| self.atomo(e)));
                poner("_NET_WM_DESKTOP", 6, &[0xFFFF_FFFF]);
                let mut h: XSizeHints = std::mem::zeroed();
                (h.flags, h.x, h.y, h.width, h.height) = (3, m.x, m.y, m.w, m.h);
                XSetWMNormalHints(self.dpy, w, &mut h);
                // zona de entrada vacía: los clics llegan al escritorio
                XShapeCombineRectangles(self.dpy, w, 2, 0, 0, null(), 0, 0, 0);
                XMapWindow(self.dpy, w);
                XMoveWindow(self.dpy, w, m.x, m.y);
                self.ventanas.push((w, m));
            }
            glXMakeCurrent(self.dpy, self.ventanas[0].0, self.ctx);
        }
    }
}

fn subir(img: &Imagen) -> Textura {
    let mut id = 0;
    // SAFETY: el búfer mide exactamente w*h*canales y la alineación es de 1 byte.
    unsafe {
        glGenTextures(1, &mut id);
        glBindTexture(TEXTURE_2D, id);
        glPixelStorei(0x0CF5, 1);
        glTexParameteri(TEXTURE_2D, 0x2802, 0x812F);
        glTexParameteri(TEXTURE_2D, 0x2803, 0x812F);
        glTexParameteri(TEXTURE_2D, 0x2800, 0x2601);
        glTexParameteri(TEXTURE_2D, 0x2801, 0x2703);
        glTexParameteri(TEXTURE_2D, 0x8191, 1); // mipmaps
        glTexImage2D(TEXTURE_2D, 0, 0x803C, img.w as i32, img.h as i32, 0, 0x1906, 0x1401, img.pix.as_ptr().cast());
    }
    Textura { id, w: img.w as f64, h: img.h as f64 }
}

/// Para gráficas antiguas: reduce la máscara a la mitad.
fn mitad(i: Imagen) -> Imagen {
    let (w, h) = (i.w / 2, i.h / 2);
    let pix = (0..w * h)
        .map(|n| {
            let o = (n / w) * 2 * i.w + (n % w) * 2;
            ((i.pix[o] as u32 + i.pix[o + 1] as u32 + i.pix[o + i.w] as u32 + i.pix[o + i.w + 1] as u32) / 4) as u8
        })
        .collect();
    Imagen { w, h, pix }
}

unsafe fn cuadro(x: f64, y: f64, w: f64, h: f64) {
    glBegin(7);
    for (s, t) in [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)] {
        glTexCoord2f(s, t);
        glVertex2d(x + s as f64 * w, y + t as f64 * h);
    }
    glEnd();
}

fn dibujar(x: &X, d: &Diseno, lamina: &Textura, cam: Camara) {
    for &(win, m) in &x.ventanas {
        let (vw, vh) = (m.w as f64, m.h as f64);
        // SAFETY: contexto válido y texturas creadas en él.
        unsafe {
            glXMakeCurrent(x.dpy, win, x.ctx);
            glViewport(0, 0, m.w, m.h);
            glMatrixMode(0x1701);
            glLoadIdentity();
            glOrtho(0.0, vw, vh, 0.0, -1.0, 1.0);
            let f = d.fondo.map(|v| v as f32 / 255.0);
            glClearColor(f[0], f[1], f[2], 1.0);
            glClear(0x4000);
            glEnable(TEXTURE_2D);
            glEnable(0x0BE2);
            glBlendFunc(0x0302, 0x0303);
            let s = (vw / lamina.w).min(vh / lamina.h) * d.ocupacion * cam.z;
            glBindTexture(TEXTURE_2D, lamina.id);
            glColor3ub(d.tinta[0], d.tinta[1], d.tinta[2]);
            cuadro(vw / 2.0 - cam.x * lamina.w * s, vh / 2.0 - cam.y * lamina.h * s, lamina.w * s, lamina.h * s);
            glXSwapBuffers(x.dpy, win);
        }
    }
}

/// Sube la lámina a la memoria gráfica; la copia en RAM se libera al volver.
fn cargar_lamina(dir: &Path) -> Result<Textura, String> {
    let mut img = datos::imagen(&dir.join("lamina.pgm.gz"))?;
    let mut max = 0;
    unsafe { glGetIntegerv(0x0D33, &mut max) };
    while max > 0 && (img.w > max as usize || img.h > max as usize) {
        img = mitad(img);
    }
    let t = subir(&img);
    unsafe { glTexEnvf(0x8500, 0x8501, -0.5) }; // trazo más nítido
    Ok(t)
}

fn devolver_memoria() {
    #[cfg(target_env = "gnu")]
    unsafe {
        malloc_trim(0);
    }
}

fn carpeta_datos() -> PathBuf {
    // en el proyecto (target/release) o instalado (bin -> share/fondo-giro)
    let exe = std::env::current_exe().unwrap_or_default();
    let candidatas = ["../../assets", "../share/fondo-giro", "assets"];
    let base = exe.parent().map(PathBuf::from).unwrap_or_default();
    candidatas.iter().map(|c| base.join(c)).find(|p| p.join("diseno.conf").exists()).unwrap_or_else(|| "assets".into())
}

fn ejecutar() -> Result<(), String> {
    let (mut dir, mut duracion, mut hablar) = (None, None, false);
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "-d" => dir = args.next().map(PathBuf::from),
            "-t" => duracion = args.next().and_then(|v| v.parse::<f64>().ok()).filter(|v| v.is_finite()),
            "-v" => hablar = true,
            _ => return Err("uso: fondo-giro [-d assets] [-t milisegundos] [-v]".into()),
        }
    }
    let dir = dir.unwrap_or_else(carpeta_datos);
    let mut d = datos::diseno(&dir)?;
    let forzada = duracion;
    if let Some(t) = forzada {
        d.duracion = t.max(16.0);
    }

    // SAFETY: inicialización estándar de Xlib y GLX, comprobando cada puntero.
    let mut x = unsafe {
        let dpy = XOpenDisplay(null());
        if dpy.is_null() {
            return Err("no hay sesión X11".into());
        }
        let root = XDefaultRootWindow(dpy);
        let attr = [4, 5, 8, 8, 9, 8, 10, 8, 0];
        let visual = glXChooseVisual(dpy, XDefaultScreen(dpy), attr.as_ptr());
        if visual.is_null() {
            return Err("no hay OpenGL".into());
        }
        let mapa = XCreateColormap(dpy, root, (*visual).visual, 0);
        let ctx = glXCreateContext(dpy, visual, null_mut(), 1);
        if ctx.is_null() {
            return Err("no se pudo crear el contexto OpenGL".into());
        }
        X { dpy, root, visual, mapa, ctx, ventanas: Vec::new() }
    };
    // una sola instancia por pantalla: la selección se libera sola al morir el proceso
    let unica = x.atomo("_FONDO_GIRO_S0");
    // SAFETY: con el servidor tomado, consultar y reclamar es indivisible.
    let ocupada = unsafe {
        XGrabServer(x.dpy);
        let ocupada = XGetSelectionOwner(x.dpy, unica) != 0;
        if !ocupada {
            x.crear_ventanas();
            XSetSelectionOwner(x.dpy, unica, x.ventanas[0].0, 0);
        }
        XUngrabServer(x.dpy);
        XSync(x.dpy, 0);
        ocupada
    };
    if ocupada {
        return Err("ya está en marcha".into());
    }

    let mut lamina = cargar_lamina(&dir)?;
    devolver_memoria();

    let (mut rr, mut rr_err) = (0, 0);
    // SAFETY: registro de eventos y señales.
    unsafe {
        if XRRQueryExtension(x.dpy, &mut rr, &mut rr_err) != 0 {
            XRRSelectInput(x.dpy, x.root, 1 | 2 | 4); // pantalla, CRTC y salidas
        } else {
            rr = -1000;
        }
        XSelectInput(x.dpy, x.root, 1 << 22); // PropertyChange
        signal(2, terminar);
        signal(15, terminar);
    }
    let escritorio = x.atomo("_NET_CURRENT_DESKTOP");
    let clientes = x.atomo("_NET_CLIENT_LIST");
    let recarga = x.atomo("_FONDO_GIRO_RECARGA");
    let mut actual = x.propiedad("_NET_CURRENT_DESKTOP", 0);
        // cada área de trabajo tiene siempre la misma parada: área n -> parada n
    let parada = |area: i64, d: &Diseno| area.rem_euclid(d.paradas.len() as i64) as usize;
    let (mut i, mut cuadros, mut sucio) = (parada(actual, &d), 0u32, true);
    let mut cam = d.paradas[i];
    let mut viaje: Option<(Camara, Instant)> = None;

    while !SALIR.load(Ordering::SeqCst) {
        // SAFETY: XEvent es una unión; solo se lee la variante que indica `tipo`.
        unsafe {
            // en reposo el proceso duerme hasta que X tenga algo que decir
            if viaje.is_none() && !sucio && XPending(x.dpy) == 0 {
                let mut p = PollFd { fd: XConnectionNumber(x.dpy), events: 1, revents: 0 };
                poll(&mut p, 1, -1);
            }
            while XPending(x.dpy) > 0 {
                let mut e: XEvent = std::mem::zeroed();
                XNextEvent(x.dpy, &mut e);
                if e.tipo == EXPOSE {
                    sucio = true;
                } else if e.tipo == rr || e.tipo == rr + 1 {
                    XRRUpdateConfiguration(&mut e);
                    if x.monitores() != x.ventanas.iter().map(|v| v.1).collect::<Vec<_>>() {
                        x.crear_ventanas();
                        XSetSelectionOwner(x.dpy, unica, x.ventanas[0].0, 0);
                    }
                    sucio = true;
                } else if e.tipo == PROPERTY_NOTIFY && e.property.atom == clientes {
                    // si el escritorio se reinicia, volver a quedar por encima de él
                    for &(w, _) in &x.ventanas {
                        XRaiseWindow(x.dpy, w);
                    }
                } else if e.tipo == PROPERTY_NOTIFY && e.property.atom == recarga {
                    let pedido = x.propiedad("_FONDO_GIRO_RECARGA", 0);
                    // primero se carga lo nuevo; si falla, se conserva lo anterior
                    let nuevo = datos::diseno(&dir).and_then(|n| cargar_lamina(&dir).map(|l| (n, l)));
                    let respuesta = match nuevo {
                        Ok((n, l)) => {
                            glDeleteTextures(1, &lamina.id);
                            (d, lamina) = (n, l);
                            if let Some(t) = forzada {
                                d.duracion = t.max(16.0);
                            }
                            i = parada(actual, &d);
                            (cam, viaje, sucio) = (d.paradas[i], None, true);
                            pedido
                        }
                        Err(e) => {
                            eprintln!("fondo-giro: {e}");
                            0
                        }
                    };
                    devolver_memoria();
                    let valor = [respuesta as u64];
                    XChangeProperty(x.dpy, x.root, x.atomo("_FONDO_GIRO_LISTO"), 6, 32, 0, valor.as_ptr().cast(), 1);
                } else if e.tipo == PROPERTY_NOTIFY && e.property.atom == escritorio {
                    let nuevo = x.propiedad("_NET_CURRENT_DESKTOP", actual);
                    if nuevo == actual {
                        continue;
                    }
                    actual = nuevo;
                    i = parada(actual, &d);
                    viaje = Some((cam, Instant::now()));
                    cuadros = 0;
                }
            }
        }
        if let Some((de, t0)) = viaje {
            let ms = t0.elapsed().as_secs_f64() * 1000.0;
            let k = (ms / d.duracion).min(1.0);
            let a = 1.0 - (1.0 - k).powf(d.curva);
            let p = d.paradas[i];
            cam = Camara { x: de.x + (p.x - de.x) * a, y: de.y + (p.y - de.y) * a, z: de.z * (p.z / de.z).powf(a) };
            cuadros += 1;
            if k >= 1.0 {
                viaje = None;
                if hablar {
                    eprintln!("{i}: {cuadros} cuadros en {ms:.0} ms");
                }
            }
            dibujar(&x, &d, &lamina, cam);
            sucio = false;
        } else if sucio {
            dibujar(&x, &d, &lamina, cam);
            sucio = false;
        }
    }
    unsafe { XCloseDisplay(x.dpy) };
    Ok(())
}

fn main() {
    if let Err(e) = ejecutar() {
        eprintln!("fondo-giro: {e}");
        std::process::exit(1);
    }
}
