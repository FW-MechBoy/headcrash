"""headcrash: abre la ventana, o contesta en la terminal. Solo lee."""
from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Any

from . import __version__, buscar, consola, motor, terminal, textos

WINDOWS = os.name == "nt"
if WINDOWS:
    from . import windows as sistema
else:
    from . import linux as sistema  # type: ignore[no-redef]

COLOR = {"solo": "1;38;2;255;82;36", "duda": "1;38;2;255;200;87", "copia": "1;38;2;140;225;255", "gris": "38;2;140;150;165", "": "1"}


class Equipo:
    """Los discos de este equipo, y lo que se encontró en cada uno."""

    def __init__(self, t: dict[str, Any]) -> None:
        self.t, self.discos, self.crudos = t, [], {}  # type: ignore[var-annotated]
        self.vistos, self.fase = 0, "mirando"

    def leer(self) -> None:
        self.discos = sistema.discos()
        if not self.propios():
            raise ValueError("sin_discos")

    def propios(self) -> list[dict[str, Any]]:
        return [d for d in self.discos if not d["red"]]

    def paso(self, fase: str) -> None:
        self.fase, self.vistos = fase, self.vistos + 1

    def mirar(self, cual: str) -> dict[str, Any]:
        self.vistos, self.fase = 0, "mirando"
        self.discos = sistema.discos()          # pudo haberse conectado otro
        disco = next(d for d in self.propios() if d["id"] == cual)
        r = buscar.mirar(sistema, disco, self.discos, self.paso)
        self.crudos[cual] = {**r, "disco": motor.disco(r)}
        return self.crudos[cual]

    def informe(self, cual: str) -> dict[str, Any]:
        return textos.informe(self.t, self.crudos[cual])

    def cual(self, pedido: str) -> str:
        """El disco que nombraron: una letra, una carpeta montada o el nombre del aparato."""
        p = pedido.rstrip("\\/").rstrip(":").lower() or "/"
        for d in self.propios():
            if p in (d["id"].lower(), "/dev/" + d["id"].lower(), *(x.rstrip("\\/").rstrip(":").lower() or "/" for x in d["todo"])):
                return d["id"]
        raise ValueError("sin_disco", pedido, ", ".join(d["nombre"] for d in self.propios()))


def limpio(texto: str) -> str:
    # Los nombres vienen de archivos: sin los caracteres de control no pueden escribirle órdenes a la terminal.
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "", texto)


def pintar(texto: str, color: str) -> str:
    return f"\x1b[{COLOR[color]}m{limpio(texto)}\x1b[0m" if sys.stdout.isatty() and not os.environ.get("NO_COLOR") else limpio(texto)


def mostrar(e: Equipo, cual: str) -> int:
    u, i = e.t["ui"], e.informe(cual)
    nombre = next(textos.disco(e.t, d) for d in e.discos if d["id"] == cual)
    print("\n" + pintar(f"{u['lema'].upper()}: {nombre['nombre']}", "") + "  " + pintar(nombre["detalle"], "gris"))
    print("  " + "".join(pintar("█", s) for s in i["disco"][::2]) + "\n")
    if not i["perdes"]:
        a = i["respuesta"]
        print("  " + pintar(f"{a['palabra']} {a['que']}".strip(), "duda" if a["tipo"] == "duda" else "copia") + "".join("\n  " + x for x in a["frases"]))
    else:
        print("  " + pintar(u["perdes"].upper(), "solo") + "  " + pintar(i["bytes"], "gris"))
        ancho = max(len(x["n"]) for x in i["perdes"])
        for x in i["perdes"]:
            print(f"  {pintar(x['n'].rjust(ancho), 'solo')} {x['que']}")
    print("\n  " + " · ".join(f"{pintar(i['estados'][k], k)} {u[k].lower()}" for k in ("solo", "duda", "copia")))
    if i["carpetas"]:
        print("\n" + pintar(f"// {u['carpetas'].upper()}", "solo"))
        for c in i["carpetas"][:12]:
            print(f"  {pintar(c['ruta'], '')}\n    {c['que']} {pintar(c['tam'], 'gris')}")
        if len(i["carpetas"]) > 12:
            print("  " + pintar(u["mas"].format(textos.numero(e.t, len(i["carpetas"]) - 12)), "gris"))
        print("\n  " + u["consejo"])
    if i["proyectos"]:
        print("\n" + pintar(f"// {u['repos'].upper()}", "solo"))
        for p in i["proyectos"][:20]:
            print(f"  {pintar(p['ruta'], '')} {pintar(p['que'], p['estado'])}")
    if i["salvo"]:
        print("\n" + pintar(f"// {u['salvo'].upper()}", "copia"))
        for s in i["salvo"]:
            print(f"  {pintar(s['n'], 'copia')} {limpio(s['donde'])}")
    print("\n" + pintar(f"// {u['avisos'].upper()}", "duda"))
    for a in i["avisos"]:
        print("  " + limpio(a))
    print()
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if WINDOWS:
        os.system("")          # prende los colores de la consola vieja
    previo = argparse.ArgumentParser(add_help=False)
    previo.add_argument("--idioma", "--lang", choices=("es", "en"), default=textos.idioma_del_sistema())
    idioma = previo.parse_known_args()[0].idioma
    t = textos.TEXTOS[idioma]
    a = t["ayuda"]
    p = argparse.ArgumentParser(prog="headcrash", description=a["que"])
    p.add_argument("--version", action="version", version=f"Headcrash {__version__}. {t['consola']['hecho']}: https://github.com/FW-MechBoy/headcrash")
    p.add_argument("--idioma", "--lang", choices=("es", "en"), help=a["idioma"])
    p.add_argument("--consola", "--console", action="store_true", help=argparse.SUPPRESS if WINDOWS else a["consola"])
    p.add_argument("--lista", "--list", action="store_true", help=a["lista"])
    p.add_argument("disco", nargs="?", default="", help=a["disco"])
    d = p.parse_args()
    d.consola &= not WINDOWS          # en Windows siempre es la ventana
    e = Equipo(t)
    sin_escritorio = not WINDOWS and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    try:
        if not d.disco and not d.lista and (d.consola or sin_escritorio) and terminal.sirve():
            return consola.abrir(e)
        if d.disco or d.lista or d.consola or sin_escritorio:
            e.leer()
            cual = e.cual(d.disco) if d.disco else e.propios()[0]["id"]
            print(t["ui"]["mirando"] + "...", file=sys.stderr)
            e.mirar(cual)
            if d.lista:
                print("\n".join(limpio(x["ruta"]) for x in e.crudos[cual]["archivos"] if x["estado"] == "solo"))
                return 0
            return mostrar(e, cual)
    except BrokenPipeError:          # lo cortó otro comando, como head: no es un error
        raise
    except (ValueError, OSError, RuntimeError) as x:
        print(textos.decir(t, x), file=sys.stderr)
        return 3
    from .ventana import Ventana
    salida = Ventana(e, idioma, sistema).abrir()
    return consola.abrir(e) if salida == 2 and not WINDOWS and terminal.sirve() else salida          # sin navegador, la consola


def correr() -> int:
    try:
        salida = main()
        if sys.stdout:          # con pythonw no hay
            sys.stdout.flush()
        return salida
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())          # para que Python no se queje al cerrar
        return 0


if __name__ == "__main__":
    sys.exit(correr())
