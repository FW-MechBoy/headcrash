"""El disco en la terminal: el plato con lo que se perdería, y abajo dónde está."""
from __future__ import annotations

import math
import textwrap
import time
from typing import Any

from . import textos
from .terminal import Pantalla, Tarea, mezclar, rgb

FONDO, TINTA, GRIS, METAL = rgb("0a0b0d"), rgb("f2f5f7"), rgb("9aa5b0"), rgb("59636d")
COLOR = {"solo": rgb("ff5224"), "duda": rgb("ffc857"), "copia": rgb("b9c7d2")}


def plato(lado: int, sectores: list[str], ahora: float) -> list[list[Any]]:
    """El plato, visto de arriba. Sin sectores gira: todavía se está mirando."""
    r, puntos = lado / 2, []
    for y in range(lado):
        puntos.append([])
        for x in range(lado):
            dx, dy = x + 0.5 - r, y + 0.5 - r
            d, angulo = math.hypot(dx, dy) / r, (math.atan2(dx, -dy) / (2 * math.pi)) % 1
            if d > 1 or d < 0.2:
                puntos[-1].append(FONDO)
            elif d < 0.3:
                puntos[-1].append(TINTA)
            else:
                que = sectores[int(angulo * len(sectores)) % len(sectores)] if sectores else ""
                brillo = max(0.0, 1 - abs((angulo * 2 - (0 if sectores else ahora * 1.6)) % 1 - 0.5) * 5)
                color = mezclar(COLOR.get(que, METAL), rgb("ffffff"), brillo * 0.35)
                puntos[-1].append(mezclar(color, FONDO, 0.45) if que == "solo" and int(d * 40 + x * 5) % 7 == 0 else color)
    return puntos


class Consola:
    def __init__(self, e: Any) -> None:
        self.e, self.u, self.c = e, e.t["ui"], e.t["consola"]
        self.i, self.arriba, self.error = 0, 0, ""
        self.lineas: list[list[tuple[str, Any, bool]]] = []
        self.clave: Any = None
        self.leyendo = True
        self.tarea: Tarea | None = Tarea(e.leer)

    def cual(self) -> str:
        discos = self.e.propios()
        return discos[min(self.i, len(discos) - 1)]["id"] if discos else ""

    def avanzar(self) -> None:
        if self.tarea and self.tarea.lista:
            t, self.tarea, self.leyendo, self.clave = self.tarea, None, False, None
            self.error = textos.decir(self.e.t, t.falla) if t.falla else ""

    def tocar(self, k: str, pagina: int) -> bool:
        """Una tecla. Devuelve si hay que salir."""
        if k.lower() == "q":
            return True
        if not self.tarea and self.cual():
            if k in ("izq", "der"):
                self.i, self.arriba, self.error = (self.i + (1 if k == "der" else -1)) % len(self.e.propios()), 0, ""
            elif k == "enter":
                cual = self.cual()
                self.arriba, self.tarea = 0, Tarea(lambda: self.e.mirar(cual))
        self.arriba += {"arriba": -1, "abajo": 1, "repag": -pagina, "avpag": pagina, "inicio": -10**6, "fin": 10**6}.get(k, 0)
        return False

    def _informe(self, i: dict[str, Any], ancho: int) -> list[list[tuple[str, Any, bool]]]:
        u = self.u
        salida: list[list[tuple[str, Any, bool]]] = []

        def titulo(texto: str, color: Any) -> None:
            salida.extend([[], [("// " + texto.upper(), color, True)]])

        def parrafo(texto: str, color: Any) -> None:
            salida.extend([(x, color, False)] for x in textwrap.wrap(texto, ancho))

        if i["carpetas"]:
            titulo(u["carpetas"], COLOR["solo"])
            for c in i["carpetas"]:
                salida.append([(c["ruta"], TINTA, True), (f"  {c['tam']}", GRIS, False)])
                parrafo(c["que"], GRIS)
            salida.append([])
            parrafo(u["consejo"], TINTA)
        if i["proyectos"]:
            titulo(u["repos"], COLOR["solo"])
            salida += [[(p["ruta"], TINTA, True), (f"  {p['que']}", COLOR[p["estado"]], False)] for p in i["proyectos"]]
        if i["salvo"]:
            titulo(u["salvo"], COLOR["copia"])
            salida += [[(f"{s['n']:>8} ", COLOR["copia"], True), (s["donde"], TINTA, False)] for s in i["salvo"]]
        titulo(u["avisos"], COLOR["duda"])
        for a in i["avisos"]:
            parrafo(a, TINTA)
        return salida[1:]

    def dibujar(self, p: Pantalla, ahora: float) -> int:
        """Dibuja todo y devuelve cuántas filas entran en el informe."""
        p.limpiar()
        u, ancho = self.u, max(20, p.ancho - 4)
        x = p.escribir(1, p.escribir(1, 2, " HEAD", FONDO, TINTA, True), "CRASH ", FONDO, COLOR["solo"], True)
        p.escribir(1, x + 2, u["lema"], TINTA, fuerte=True)
        if x + len(u["lema"]) + len(self.c["hecho"]) + 6 < p.ancho:
            p.escribir(1, p.ancho - len(self.c["hecho"]) - 2, self.c["hecho"], GRIS)
        x = 2
        for n, d in enumerate(self.e.propios()):
            puesto = d["id"] == self.cual()
            if x + len(d["nombre"]) + 3 < p.ancho:
                x = p.escribir(3, x, f" {d['nombre']} ", FONDO if puesto else GRIS, TINTA if puesto else None, puesto) + 1
            if puesto:
                p.escribir(4, 3, textos.disco(self.e.t, self.e.propios()[n])["detalle"], GRIS)
        cual = self.cual()
        i = self.e.informe(cual) if cual in self.e.crudos and not self.tarea else None
        lado = 0 if p.alto < 22 or p.ancho < 50 else min(26, max(12, (p.alto - 8) // 2 * 2 - 6), p.ancho // 3)
        lado -= lado % 2
        y, izq = 6, 2 + (lado + 3 if lado else 0)
        if lado:
            p.pixeles(y, plato(lado, i["disco"] if i else [] if self.tarea else ["copia"], ahora), 2)
        derecha, fila = max(10, p.ancho - izq - 2), y
        if self.error:
            for z in textwrap.wrap(self.error, derecha)[:4]:
                fila = p.escribir(fila, izq, z, COLOR["solo"], fuerte=True) and fila + 1
        elif self.tarea:
            p.escribir(fila, izq, u["mirando"] if self.leyendo else u[self.e.fase], TINTA, fuerte=True)
            if not self.leyendo:
                p.escribir(fila + 1, izq, u["vistos"].format(textos.numero(self.e.t, self.e.vistos)), COLOR["solo"], fuerte=True)
            fila += 2
        elif not i:
            for z in textwrap.wrap(u["txt1"] + " " + u["solo_lee"], derecha):
                p.escribir(fila, izq, z, TINTA)
                fila += 1
        else:
            for z in textwrap.wrap(u["perdes"].upper() + "  " + i["bytes"] if i["perdes"] else u["nada"] if i["hay"] else u["vacio"], derecha):
                p.escribir(fila, izq, z, COLOR["solo" if i["perdes"] else "copia"], fuerte=True)
                fila += 1
            for q in i["perdes"]:
                p.escribir(fila, p.escribir(fila, izq, f"{q['n']:>7} ", COLOR["solo"], fuerte=True), q["que"], TINTA)
                fila += 1
            x = izq
            for k in ("solo", "duda", "copia"):
                texto = f"{i['estados'][k]} {u[k].lower()}"
                if x > izq and x + len(texto) + 4 > p.ancho:
                    x, fila = izq, fila + 1
                x = p.escribir(fila, p.escribir(fila, x, "■ ", COLOR[k]), texto + "  ", GRIS)
            fila += 1
        y = max(y + lado // 2, fila) + 1
        visibles = max(1, p.alto - y - 2)
        if i:
            if (cual, ancho) != self.clave:
                self.lineas, self.clave = self._informe(i, ancho), (cual, ancho)
            self.arriba = max(0, min(self.arriba, len(self.lineas) - visibles))
            for n, linea in enumerate(self.lineas[self.arriba:self.arriba + visibles]):
                x = 2
                for t, color, fuerte in linea:
                    x = p.escribir(y + n, x, t, color, fuerte=fuerte)
        x = 2
        for tecla, que in self.c["teclas"]:
            if x + len(tecla) + len(que) + 3 < p.ancho:
                x = p.escribir(p.alto - 1, p.escribir(p.alto - 1, x, f" {tecla} ", FONDO, TINTA, True) + 1, que, GRIS) + 2
        return visibles


def abrir(e: Any) -> int:
    c = Consola(e)
    with Pantalla(FONDO) as p:
        try:
            while True:
                c.avanzar()
                pagina = c.dibujar(p, time.monotonic())
                p.mostrar()
                if c.tocar(p.tecla(0.12), pagina):
                    return 0
        except KeyboardInterrupt:
            return 0
