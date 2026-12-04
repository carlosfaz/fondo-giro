#!/usr/bin/python3
"""Pruebas de robustez. Necesita Xephyr y xprop. No toca el fondo en marcha.
Deja assets/ con copernico."""
import tempfile, gzip, os, shutil, subprocess, sys, time, random
from pathlib import Path
P=Path(__file__).resolve().parent.parent; T=Path(tempfile.mkdtemp(prefix='fondo-pruebas-'))
ok=bad=0
def check(n,c,extra=''):
    global ok,bad
    ok+=bool(c); bad+=not c
    print(('OK   ' if c else 'FALLA'),n,'' if c else extra)
shutil.rmtree(T/'c',ignore_errors=True); C=T/'c'; shutil.copytree(P/'herramientas',C/'herramientas'); (C/'svg').mkdir(); (C/'assets').mkdir()
(C/'assets/diseno.conf').write_text('previo')
S='<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}">{}</svg>'
R='<rect id="a" width="8" height="9"/>'
def gen(n,svg,conf=None):
    f=C/'svg'/f'{n}.svg'; f.write_bytes(svg if isinstance(svg,bytes) else svg.encode())
    if conf is not None: f.with_suffix('.conf').write_text(conf)
    return subprocess.run([str(C/'herramientas/generar.py'),str(f)],capture_output=True,text=True,timeout=900)
malos={'roto':('hola',None),'binario':(os.urandom(5000),None),'html':('<html/>',None),'cortado':(S.format(16,9,R)[:50],None),
 'vacio':(S.format(100,50,''),None),'opaco':(S.format(16,9,'<rect width="16" height="9"/>'),None),
 'hilo':(S.format(100000,1,'<rect width="5" height="1"/>'),None),'sin_id':(S.format(16,9,R),'id nada\n'),
 'ancho':(S.format(16,9,R),'ancho abc\n'),'gigante':(S.format(16,9,R),'ancho 999999\n'),'nan':(S.format(16,9,R),'parada 0.5 0.5 nan\n'),
 'fuera':(S.format(16,9,R),'parada 4 0.5 1\n'),'color':(S.format(16,9,R),'tinta 999 0 0\n')}
for n,(s,c) in malos.items():
    r=gen(n,s,c)
    check(f'rechaza {n}', r.returncode==1 and r.stderr.startswith('Error:') and 'Traceback' not in r.stderr and (C/'assets/diseno.conf').read_text()=='previo', r.stderr[-200:])
for n,s in {'normal':S.format(16,9,R),'muy alto':S.format(10,400,'<rect width="5" height="400"/>'),'ñ y $(x) ;':S.format(16,9,R)}.items():
    r=gen(n,s); check(f'acepta {n}',r.returncode==0,r.stderr[-200:])
# programa: diseños y láminas dañados (sin pantalla: nunca debe abortar)
B=str(P/'target/release/fondo-giro'); D=T/'d'
good=gzip.compress(b'P5\n4 4\n255\n'+bytes(16))
def run(conf,lam=good):
    shutil.rmtree(D,ignore_errors=True); D.mkdir(); (D/'diseno.conf').write_bytes(conf); (D/'lamina.pgm.gz').write_bytes(lam)
    return subprocess.run([B,'-d',str(D)],env={**os.environ,'DISPLAY':':97'},capture_output=True,timeout=20)
for c in [b'',b'parada 0.5 0.5 nan',b'parada inf 0 1',b'parada 0 0 1e9',b'parada 0 0 -1',b'parada 1',b'curva nan\nparada .5 .5 1',b'\xff\xfe']:
    r=run(c); check(f'programa rechaza {c!r}',r.returncode==1 and b'X11' not in r.stderr,r.stderr)
random.seed(1); w=[b'parada',b'tinta',b'curva',b'duracion',b'nan',b'inf',b'-1',b'1e999',b'0.5',b'\n',b' ',b'#',b'\x00',b'999999999999']
cod={run(b' '.join(random.choices(w,k=random.randint(0,40)))).returncode for _ in range(1500)}
check('1500 diseños aleatorios sin abortar',cod<={1},cod)

# --- en vivo, en una pantalla X aparte (Xephyr) ---
env={**os.environ,'DISPLAY':':97'}
X=subprocess.Popen(['Xephyr',':97','-noreset','-screen','960x540','-resizeable'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1.5)
def root(p,v): subprocess.run(['xprop','-root','-f',p,'32c','-set',p,str(v)],env=env,check=True)
root('_NET_NUMBER_OF_DESKTOPS',4); root('_NET_CURRENT_DESKTOP',0)
B=str(P/'target/release/fondo-giro'); A=T/'a'
def rss(p): return int([l for l in open(f'/proc/{p.pid}/status') if l.startswith('VmRSS')][0].split()[1])
def start(d=A):
    p=subprocess.Popen([B,'-d',str(d),'-v'],env=env,stderr=open(T/'log','w')); time.sleep(1.5); return p
for svg in sorted((P/'svg').glob('*.svg')):
    r=subprocess.run([str(P/'herramientas/generar.py'),str(svg)],capture_output=True,text=True); 
    shutil.rmtree(A,ignore_errors=True); shutil.copytree(P/'assets',A)
    p=start(); 
    root('_NET_CURRENT_DESKTOP',0); time.sleep(.3)
    for i in range(1,13): root('_NET_CURRENT_DESKTOP',i%4); time.sleep(.7 if i<4 else .03)
    time.sleep(1); sentido=(T/'log').read_text().startswith('1:'); vivo=p.poll() is None; p.terminate()
    try: c=p.wait(5)
    except Exception: p.kill(); c='colgado'
    log=(T/'log').read_text()
    check(f'{svg.stem}: genera, gira y cierra',r.returncode==0 and vivo and c==0 and 'cuadros' in log and sentido,(r.stderr,vivo,c,log[-200:]))
    print('     ',log.splitlines()[:2])
root('_NET_CURRENT_DESKTOP',2); p=start()
for area in (3,0,2,1,3,1): root('_NET_CURRENT_DESKTOP',area); time.sleep(.8)
visto=[int(l.split(':')[0]) for l in (T/'log').read_text().splitlines()]
check('cada área muestra siempre su parada',visto==[3,0,2,1,3,1],visto); p.terminate(); p.wait(5)
p=start(); m0=rss(p)
for i in range(600):
    root('_NET_CURRENT_DESKTOP',random.choice([0,1,2,3,99,4294967295])); time.sleep(.005)
    if i%100==0: subprocess.run(['xrandr','-s',random.choice(['800x600','1280x720','640x480'])],env=env,capture_output=True)
time.sleep(2); m1=rss(p) if p.poll() is None else -1
check('600 cambios rápidos, valores raros y cambios de resolución',p.poll() is None,(T/'log').read_text()[-300:])
check('memoria estable',0<m1<m0*1.5,(m0,m1)); print('      RSS kB',m0,m1)
t0=open(f'/proc/{p.pid}/stat').read().split()[13:15]; time.sleep(5); t1=open(f'/proc/{p.pid}/stat').read().split()[13:15]
check('CPU nula en reposo',sum(map(int,t1))-sum(map(int,t0))<=2,(t0,t1))
p.terminate(); p.wait(5)
# recarga en caliente: mismo proceso y misma ventana
def prop(n): return subprocess.run(['xprop','-root',n],env=env,capture_output=True,text=True).stdout.rpartition('=')[2].strip()
def ventana_id(): return [l.split()[0] for l in subprocess.run(['xwininfo','-root','-tree'],env=env,capture_output=True,text=True).stdout.splitlines() if 'fondo-giro' in l]
R2=T/'r'; shutil.rmtree(R2,ignore_errors=True); shutil.copytree(A,R2); p=start(R2); w0=ventana_id()
def pedir(n): root('_FONDO_GIRO_RECARGA',n); time.sleep(.6); return prop('_FONDO_GIRO_LISTO')
(R2/'lamina.pgm.gz').write_bytes(gzip.compress(b'P5\n4 4\n255\n'+bytes([255]*16)))
check('recarga en caliente sin cerrar la ventana',pedir(11)=='11' and p.poll() is None and ventana_id()==w0 and len(w0)==1,(prop('_FONDO_GIRO_LISTO'),w0,ventana_id()))
(R2/'lamina.pgm.gz').write_bytes(b'roto')
check('recarga dañada: avisa y sigue con la anterior',pedir(12)=='0' and p.poll() is None,prop('_FONDO_GIRO_LISTO'))
shutil.copy(A/'lamina.pgm.gz',R2/'lamina.pgm.gz'); m0=rss(p)
for n in range(100,160): root('_FONDO_GIRO_RECARGA',n); time.sleep(.1)
time.sleep(3); check('60 recargas sin fuga de memoria',p.poll() is None and prop('_FONDO_GIRO_LISTO')=='159' and rss(p)<m0*1.5,(m0,rss(p),prop('_FONDO_GIRO_LISTO')))
p.terminate(); p.wait(5)
# una sola instancia
p=start(); q=subprocess.run([B,'-d',str(A)],env=env,capture_output=True,timeout=20)
check('una segunda instancia se niega a abrir',q.returncode==1 and p.poll() is None,(q.returncode,q.stderr))
p.terminate(); p.wait(5); p=start(); check('tras cerrar se puede volver a abrir',p.poll() is None); 
# dos monitores (virtuales de XRandR)
env_previo=env; env={**os.environ,'DISPLAY':':96'}
X2=subprocess.Popen(['Xephyr',':96','-noreset','-screen','960x540','-resizeable'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1.5)
root('_NET_NUMBER_OF_DESKTOPS',4); root('_NET_CURRENT_DESKTOP',0)
def mon(*a):
    r=subprocess.run(['xrandr',*a],env=env,capture_output=True,text=True)
    if r.returncode: print('      xrandr',a,r.stderr.strip())
def geos(): return sorted(l.split()[-2] for l in subprocess.run(['xwininfo','-root','-tree'],env=env,capture_output=True,text=True).stdout.splitlines() if '"fondo-giro"' in l)
mon('--setmonitor','izq','480/120x540/140+0+0','default'); mon('--setmonitor','der','480/120x540/140+480+0','none'); time.sleep(.5)
p=start(); root('_NET_CURRENT_DESKTOP',2); time.sleep(.8)
check('dos monitores: una ventana en cada uno',geos()==['480x540+0+0','480x540+480+0'] and p.poll() is None,geos())
mon('--delmonitor','der'); mon('--delmonitor','izq'); mon('-s','800x600'); time.sleep(1.5)
check('al quitar un monitor queda una sola ventana',geos()==['800x600+0+0'] and p.poll() is None,(geos(),p.poll(),(T/'log').read_text()[-300:]))
q=subprocess.run([B,'-d',str(A)],env=env,capture_output=True,timeout=20)
check('sigue siendo única tras cambiar monitores',q.returncode==1 and b'en marcha' in q.stderr,q.stderr)
p.terminate(); p.wait(5); X2.terminate(); X2.wait(); env=env_previo
# instalador y desinstalador en un HOME vacío, sin sesión gráfica
H=T/'home'; H.mkdir(); e={k:v for k,v in os.environ.items() if k!='DISPLAY'}
e.update(HOME=str(H),CARGO_HOME=os.environ.get('CARGO_HOME',str(Path.home()/'.cargo')),RUSTUP_HOME=os.environ.get('RUSTUP_HOME',str(Path.home()/'.rustup')))
pk=T/'bin'; pk.mkdir(); (pk/'pkill').write_text('#!/bin/sh\nexit 0\n'); (pk/'pkill').chmod(0o755); e['PATH']=f'{pk}:'+e['PATH']  # no cerrar el fondo real
r=subprocess.run([str(P/'instalar.sh'),'--autoarranque'],env=e,capture_output=True,text=True,timeout=600)
check('instalar en HOME vacío',r.returncode==0 and all((H/x).exists() for x in ['.local/bin/fondo-giro','.local/share/fondo-giro/lamina.pgm.gz','.local/share/applications/fondo-giro.desktop','.config/autostart/fondo-giro.desktop']),r.stderr[-400:])
r=subprocess.run([str(P/'desinstalar.sh')],env=e,capture_output=True,text=True)
check('desinstalar no deja nada',r.returncode==0 and not [f for f in H.rglob('*') if f.is_file() and 'fondo-giro' in str(f)])
for n,lam in {'lamina truncada':(A/'lamina.pgm.gz').read_bytes()[:1000],'lamina basura':os.urandom(900),'lamina 1x1':gzip.compress(b'P5\n1 1\n255\n\0'),'lamina enorme':gzip.compress(b'P5\n99999 9\n255\n')}.items():
    D=T/'d'; shutil.rmtree(D,ignore_errors=True); shutil.copytree(A,D); (D/'lamina.pgm.gz').write_bytes(lam)
    r=subprocess.run([B,'-d',str(D)],env=env,capture_output=True,timeout=20); check(f'{n}: error limpio',r.returncode==1,(r.returncode,r.stderr))
p=start(); X.terminate(); X.wait()
try: p.wait(5); check('termina si muere el servidor X',True)
except Exception: check('termina si muere el servidor X',False); p.kill()
# ventana: fallos a mitad, sin tocar el fondo real

sys.path.insert(0,str(P/'herramientas')); sys.dont_write_bytecode=True; import ventana as v
V=T/'v'; shutil.rmtree(V,ignore_errors=True); (V/'inst').mkdir(parents=True); (V/'fuera').mkdir()
v.instalado=V/'inst'; (V/'inst/diseno.conf').write_text('previo'); (V/'inst/lamina.pgm.gz').write_text('previo')
v.activar=lambda si:None; v.mostrar_real=v.mostrar; v.activo=lambda:False; v.recargar=lambda:False  # nunca tocar el fondo real
antes=sorted(os.listdir(P/'svg'))
def falla(f):
    try: v.aplicar_svg(f); return False
    except Exception: return True
(V/'fuera/zz-roto.svg').write_text('no')
check('ventana: SVG roto no deja rastro',falla(V/'fuera/zz-roto.svg') and sorted(os.listdir(P/'svg'))==antes and (V/'inst/diseno.conf').read_text()=='previo')
check('ventana: archivo inexistente',falla(V/'fuera/nada.svg'))
(V/'fuera/copernico.svg').write_text('otro')
check('ventana: no pisa un SVG con el mismo nombre',falla(V/'fuera/copernico.svg') and sorted(os.listdir(P/'svg'))==antes)
def muere(si):
    muere.n+=1
    if muere.n==1: raise RuntimeError('x')
muere.n=0; v.activar=muere
check('ventana: si el fondo no arranca, vuelve el anterior',falla(P/'svg/copernico.svg') and (V/'inst/diseno.conf').read_text()=='previo' and muere.n==2)
v.activar=lambda si: llamadas.append(si); llamadas=[]; v.activo=lambda:True; v.recargar=lambda:True
v.aplicar_svg(P/'svg/copernico.svg'); check('ventana: aplicar no reinicia el fondo en marcha',llamadas==[],llamadas)
subprocess.run([str(P/'herramientas/generar.py'),str(P/'svg/copernico.svg')],capture_output=True)
shutil.rmtree(T); print(f'{ok} bien, {bad} mal'); sys.exit(bad>0)
