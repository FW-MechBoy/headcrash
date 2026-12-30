"""Las imágenes de la documentación, con un equipo inventado. Uso, desde la raíz:  python docs/fuentes/capturas.py"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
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
from headcrash.terminal import Pantalla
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
        subprocess.run([str(NAVEGADOR), "--headless=new", f"--user-data-dir={perfil}", "--disable-gpu", "--hide-scrollbars", "--force-prefers-reduced-motion", f"--force-device-scale-factor={escala}", f"--window-size={ancho},{alto}",
                        "--virtual-time-budget=6000", f"--screenshot={RAIZ / 'docs/capturas' / salida}", url], capture_output=True, timeout=60, check=True)


def ventana(idioma: str, salida: str, alto: int, guion: str) -> None:
    """La página de verdad, servida como siempre, con un guion que toca los botones."""
    v = Ventana(equipo(idioma), idioma, None)
    v.leer()
    pagina = v.pagina
    v.pagina = lambda: pagina().replace("</body>", f"<script>addEventListener('load',()=>setTimeout(async()=>{{{guion}}},900))</script></body>")  # type: ignore[method-assign]
    s = ThreadingHTTPServer(("127.0.0.1", 0), v._pedidos())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    foto(f"http://127.0.0.1:{s.server_address[1]}/{v.clave}/", salida, 1240, alto)
    s.shutdown()


def pantalla(hacer: Any, salida: str) -> None:
    """La consola a pantalla completa, letra por letra."""
    p = Pantalla(consola_.FONDO, (120, 36))
    hacer(p)
    html = [f'<meta charset="utf-8"><body style="margin:0;background:rgb{p.fondo}"><pre style="margin:0;font:16px/20px Cascadia Mono,Consolas,monospace">']
    for fila in p.celdas:
        for letra, frente, fondo, fuerte in fila:
            medio = letra == "▀"
            estilo = f"background:linear-gradient(rgb{frente} 50%,rgb{fondo} 50%)" if medio else f"background:rgb{fondo};color:rgb{frente};font-weight:{700 if fuerte else 400}"
            html.append(f'<span style="display:inline-block;width:10px;height:20px;vertical-align:top;overflow:hidden;{estilo}">{"" if medio else escape(letra)}</span>')
        html.append("\n")
    with tempfile.TemporaryDirectory() as d:
        a = Path(d) / "c.html"
        a.write_text("".join(html), encoding="utf-8")
        foto(a.as_uri(), salida, 1200, 720, 2)


def plato(idioma: str, p: Pantalla) -> None:
    c = consola_.Consola(equipo(idioma))
    c.tarea.hilo.join()  # type: ignore[union-attr]
    c.avanzar()
    c.dibujar(p, 4.2)


def main() -> None:
    (RAIZ / "docs/capturas").mkdir(exist_ok=True)
    portada = (RAIZ / "docs/fuentes/portada.html").as_uri()
    for i in ("es", "en"):
        foto(f"{portada}?{i}", f"portada.{i}.png", 1280, 560, 2)
        ventana(i, f"ventana.{i}.png", 800, "document.querySelector('#discos button').click()")
        ventana(i, f"donde.{i}.png", 860, "document.querySelector('#discos button').click();setTimeout(()=>{const d=document.querySelector('#detalle');document.querySelector('main').replaceChildren(d)},700)")
        pantalla(lambda p, i=i: plato(i, p), f"consola.{i}.png")
    foto(f"{portada}?en", "vista-previa.png", 1280, 640, 1)


if __name__ == "__main__":
    main()
