//! Lee lo que produce herramientas/generar.py: diseno.conf y las imágenes.
use crate::ffi::*;
use std::ffi::CString;
use std::path::Path;

pub struct Imagen {
    pub w: usize,
    pub h: usize,
    pub pix: Vec<u8>,
}

#[derive(Clone, Copy)]
pub struct Camara {
    pub x: f64,
    pub y: f64,
    pub z: f64,
}

pub struct Diseno {
    pub tinta: [u8; 3],
    pub fondo: [u8; 3],
    pub duracion: f64,
    pub curva: f64,
    pub ocupacion: f64,
    pub paradas: Vec<Camara>,
}

pub fn diseno(dir: &Path) -> Result<Diseno, String> {
    let ruta = dir.join("diseno.conf");
    let texto = std::fs::read_to_string(&ruta).map_err(|e| format!("{}: {e}", ruta.display()))?;
    let mut d = Diseno {
        tinta: [237, 230, 214], fondo: [0; 3], duracion: 450.0, curva: 4.0, ocupacion: 0.94,
        paradas: Vec::new(),
    };
    for linea in texto.lines() {
        let p: Vec<&str> = linea.split_whitespace().collect();
        let n = |i: usize| p.get(i).and_then(|v| v.parse::<f64>().ok()).filter(|v| v.is_finite()).ok_or_else(|| format!("línea no válida: {linea}"));
        match p.first().copied() {
            Some("tinta") => d.tinta = [n(1)? as u8, n(2)? as u8, n(3)? as u8],
            Some("fondo") => d.fondo = [n(1)? as u8, n(2)? as u8, n(3)? as u8],
            Some("duracion") => d.duracion = n(1)?.clamp(16.0, 60000.0),
            Some("curva") => d.curva = n(1)?.clamp(0.1, 20.0),
            Some("ocupacion") => d.ocupacion = n(1)?.clamp(0.05, 4.0),
            Some("parada") => {
                let c = Camara { x: n(1)?, y: n(2)?, z: n(3)? };
                if !(0.1..=50.0).contains(&c.z) || !(0.0..=1.0).contains(&c.x) || !(0.0..=1.0).contains(&c.y) {
                    return Err(format!("parada fuera de rango: {linea}"));
                }
                d.paradas.push(c);
            }
            _ => {}
        }
    }
    if d.paradas.is_empty() {
        return Err("el diseño no tiene paradas".into());
    }
    Ok(d)
}

/// PGM (P5) comprimido con gzip.
pub fn imagen(ruta: &Path) -> Result<Imagen, String> {
    let mal = || format!("imagen no válida: {}", ruta.display());
    let c = CString::new(ruta.as_os_str().as_encoded_bytes()).map_err(|_| mal())?;
    // SAFETY: cadenas terminadas en nulo; cada lectura se limita al tamaño del búfer.
    unsafe {
        let f = gzopen(c.as_ptr(), b"rb\0".as_ptr().cast());
        if f.is_null() {
            return Err(format!("no se puede abrir {}", ruta.display()));
        }
        let leer = |buf: &mut [u8]| gzread(f, buf.as_mut_ptr().cast(), buf.len() as u32) == buf.len() as i32;
        let resultado = (|| {
            let (mut cab, mut saltos, mut b) = (Vec::new(), 0, [0u8; 1]);
            while saltos < 3 {
                if cab.len() > 64 || !leer(&mut b) {
                    return Err(mal());
                }
                saltos += (b[0] == b'\n') as u32;
                cab.push(b[0]);
            }
            let cab = String::from_utf8(cab).map_err(|_| mal())?;
            let p: Vec<&str> = cab.split_whitespace().collect();
            let dim = |i: usize| p.get(i).and_then(|v| v.parse::<usize>().ok()).filter(|v| (2..=16384).contains(v)).ok_or_else(mal);
            if p.first() != Some(&"P5") {
                return Err(mal());
            }
            let (w, h) = (dim(1)?, dim(2)?);
            let mut pix = vec![0; w * h];
            if !leer(&mut pix) {
                return Err(mal());
            }
            Ok(Imagen { w, h, pix })
        })();
        gzclose(f);
        resultado
    }
}
