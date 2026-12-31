"""Las imágenes de la documentación, con un equipo inventado. Uso, desde la raíz:  python docs/fuentes/capturas.py"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import time
from html import escape
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

RAIZ = Path(__file__).parents[2]
sys.path.insert(0, str(RAIZ))
from headcrash import __main__ as programa
from headcrash import consola as consola_
from headcrash import motor, textos
from headcrash.terminal import CUARTOS
from headcrash.ventana import Ventana

NAVEGADOR = next(p for p in (Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"), Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")) if p.exists())
CASA = "C:\\Users\\Ana\\"


def archivos(estado: str, donde: str, carpetas: list[tuple[str, dict[str, int], int]]) -> list[dict[str, Any]]:
    return [{"tipo": t, "estado": estado, "donde": donde, "ruta": f"{CASA}{c}\\{t}{i}", "tam": tam // sum(tipos.values()), "proyecto": ""} for c, tipos, tam in carpetas for t, n in tipos.items() for i in range(n)]


PROYECTOS = [{"tipo": "proyecto", "estado": "solo", "donde": "", "ruta": CASA + "tienda-web", "tam": 0, "proyecto": "", "motivos": [("sin_subir", 7), ("cambios", 3)]}]
ARCHIVOS = archivos("solo", "", [("Pictures\\Camino a Ushuaia", {"foto": 3120, "video": 38}, 61 * 10**9), ("Pictures\\Lola", {"foto": 1192}, 9 * 10**9), ("Documents\\Tesis", {"documento": 86}, 240 * 10**6), ("negocio", {"base": 2, "documento": 31}, 900 * 10**6), ("Music\\Ensayos", {"audio": 64}, 4 * 10**9)])
ARCHIVOS += PROYECTOS + archivos("copia", "OneDrive", [("OneDrive\\Fotos", {"foto": 6210, "documento": 912}, 10**9)]) + archivos("copia", "E:", [("Videos", {"video": 118, "foto": 2304}, 10**9)]) + archivos("duda", "Dropbox", [("Dropbox\\Clientes", {"documento": 640}, 10**9)])
R = {**motor.resumen(ARCHIVOS, [CASA]), "archivos": ARCHIVOS, "cerradas": 0, "cortados": [], "programas": ["Copias Norte"], "otros": ["E:"], "proyectos": PROYECTOS}
R["disco"] = motor.disco(R)
DISCOS = [{"id": x, "nombre": n, "modelo": m, "tam": t, "red": False, "todo": [], "raices": [], "bases": []} for x, n, m, t in (("C", "C: + D:", "Boreal SSD", 10**12), ("E", "E:", "Cobre HDD", 4 * 10**12))]
programa.sistema = SimpleNamespace(discos=lambda: DISCOS)  # type: ignore[assignment]


def equipo(idioma: str) -> Any:
    e = programa.Equipo(textos.TEXTOS[idioma])
    e.leer()
    e.crudos["C"] = R
    return e


def foto(url: str, salida: str, ancho: int, alto: int, escala: float = 1.5) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
        subprocess.run([str(NAVEGADOR), "--headless=new", f"--user-data-dir={perfil}", "--hide-scrollbars", "--force-prefers-reduced-motion", f"--force-device-scale-factor={escala}", f"--window-size={ancho},{alto}",
                        "--virtual-time-budget=6000", f"--screenshot={RAIZ / 'docs/capturas' / salida}", url], capture_output=True, timeout=60, check=True)


def ventana(idioma: str, salida: str, alto: int, guion: str, escala: float = 1.5) -> None:
    """La página de verdad, servida como siempre, con un guion que toca los botones."""
    v = Ventana(equipo(idioma), idioma, None)
    v.leer()
    pagina = v.pagina
    v.pagina = lambda: pagina().replace("</body>", f"<script>addEventListener('load',()=>setTimeout(async()=>{{{guion}}},900))</script></body>")  # type: ignore[method-assign]
    s = ThreadingHTTPServer(("127.0.0.1", 0), v._pedidos())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    foto(f"http://127.0.0.1:{s.server_address[1]}/{v.clave}/", salida, 1280, alto, escala)
    s.shutdown()


def consola(idioma: str) -> None:
    """La terminal a pantalla completa, letra por letra. En Linux, que es donde hay consola."""
    ancho, alto = 120, 36
    e = equipo(idioma)
    r = json.loads(json.dumps(R).replace(json.dumps(CASA)[1:-1], "/home/ana/").replace("\\\\", "/").replace('"E:"', '"/mnt/copias"').replace("OneDrive", "Nextcloud"))
    e.discos = [{**d, "nombre": n} for d, n in zip(DISCOS, ("/ + /home", "/mnt/copias"))]
    e.leer = lambda: None
    e.mirar = lambda cual: e.crudos.setdefault(cual, r)
    c = consola_.Consola(SimpleNamespace(tamano=lambda: (ancho, alto), colores=1 << 24, ensuciar=lambda: None), e)
    while not (c.fase == "final" and c.lista_final()):          # adelanta el reloj hasta la respuesta
        c.pintar(0.1)
        if c.fase == "elegir" and not c.tarea:
            c.tocar("enter")
        c.desde -= 0.3
        time.sleep(0.01)
    c.chispas = []
    html = ['<meta charset="utf-8"><body style="margin:0;background:#04040c"><pre style="margin:0;font:16px/20px Cascadia Mono,Consolas,monospace">']
    for n, (letra, frente, fondo, fuerte) in enumerate(c.pintar(0.1)):
        estilo, cuartos = f"background:rgb{tuple(fondo)}", CUARTOS.get(letra)
        if cuartos is None:
            estilo += f";color:rgb{tuple(frente)};font-weight:{700 if fuerte else 400}"
        elif cuartos:          # los bloques se pintan: la letra del navegador deja rayas
            estilo = "background:" + ",".join(f"linear-gradient(rgb{tuple(frente)} 0 0) {x} {y}/50.5% 50.5% no-repeat" for bit, x, y in ((1, 0, 0), (2, "100%", 0), (4, 0, "100%"), (8, "100%", "100%")) if cuartos & bit) + f",rgb{tuple(fondo)}"
        html.append(f'<span style="display:inline-block;width:10px;height:20px;vertical-align:top;overflow:hidden;{estilo}">{escape(letra) if cuartos is None else ""}</span>' + "\n" * (n % ancho == ancho - 1))
    with tempfile.TemporaryDirectory() as d:
        a = Path(d) / "c.html"
        a.write_text("".join(html), encoding="utf-8")
        foto(a.as_uri(), f"consola.{idioma}.png", ancho * 10, alto * 20, 2)          # a 1,5 quedan rayas entre las celdas


def main() -> None:
    (RAIZ / "docs/capturas").mkdir(exist_ok=True)
    mirar = "document.querySelector('#discos button').click();setInterval(()=>document.activeElement.blur(),200)"
    informe = ";document.querySelector('#puesto').style.cssText='position:absolute;visibility:hidden';document.body.style.paddingTop='64px'"
    for i in ("es", "en"):
        ventana(i, f"ventana.{i}.webp", 720, mirar)
        ventana(i, f"donde.{i}.webp", 960, mirar + informe)
        consola(i)
    ventana("en", "vista-previa.jpg", 640, mirar, 1)


if __name__ == "__main__":
    main()
