"""La respuesta en la terminal: el disco es una ciudad de noche, dibujada con medios bloques y cuadrantes. Solo en Linux."""
from __future__ import annotations

import math
import os
import random
import textwrap
import threading
import time
from functools import lru_cache
from itertools import accumulate
from pathlib import PurePath
from typing import Any

from . import textos
from .terminal import BLOQUES, CUARTOS, NEGRO, VACIA, Celda, Color, Pantalla, Tarea, limpiar

Tramos = dict  # {fila: (desde, [cuánto tapa cada punto, de 0 a 1])}
Puntos = list  # [(x, y)]


def cobertura(polis: list[Puntos], an: int, al: int) -> Tramos:
    """Cuánto tapa cada punto la unión de los polígonos: exacto a lo ancho y con cuatro pasadas por fila. Da {fila: (desde, [0..1])}."""
    tramos = {}
    for p in polis:
        cruces = {}
        for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]):
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            a, b = max(0, math.ceil(y0 * 4 - 0.5)), min(al * 4, math.ceil(y1 * 4 - 0.5))
            if a < b:
                m = (x1 - x0) / (y1 - y0)
                x = 2 * (x0 + ((a + 0.5) / 4 - y0) * m)
                for s in range(a, b):
                    cruces.setdefault(s, []).append(x)
                    x += m / 2
        for s, xs in cruces.items():
            xs.sort()
            tramos.setdefault(s, []).extend(zip(xs[::2], xs[1::2]))
    filas = {}
    for s, t in tramos.items():
        t.sort()
        fila = filas.setdefault(s >> 2, [0.0] * (an + 1))
        hasta = 0.0
        for a, b in t:
            a, b = max(a, hasta), min(b, an)
            if a >= b:
                continue
            hasta = b
            i, j = int(a), int(b)
            if i == j:
                fila[i] += (b - a) / 4
            else:
                fila[i] += (i + 1 - a) / 4
                for k in range(i + 1, j):
                    fila[k] += 0.25
                fila[j] += (b - j) / 4
    salida = {}
    for y, fila in filas.items():
        x0 = next((i for i, v in enumerate(fila) if v), None)
        if x0 is not None:
            x1 = an - 1
            while x1 > x0 and not fila[x1]:
                x1 -= 1
            salida[y] = (x0, fila[x0:x1 + 1])
    return salida


class Lienzo:
    """Puntos de media fila de alto y media letra de ancho. Las medidas de afuera van en letras a lo ancho y medias filas a lo alto, que son cuadradas."""

    def __init__(self, an: int, al: int, filas: list[list[Color]] | None = None) -> None:
        self.an, self.al = an, al
        self.filas = filas or [[(4.0, 4.0, 12.0, 0.0)] * an for _ in range(al)]

    def copia(self) -> Lienzo:
        return Lienzo(self.an, self.al, [f[:] for f in self.filas])

    def tapar(self, cob: Tramos, color: Color, a: float = 1.0, color2: Color | None = None, a2: float | None = None, suma: bool = False, rango: tuple[float, float] | None = None) -> None:
        """Pinta una cobertura; color y fuerza pueden cambiar de arriba a abajo."""
        if not cob:
            return
        y0, alto = rango or (min(cob), max(1, max(cob) - min(cob)))
        for y, (x0, c) in cob.items():
            q = min(1.0, max(0.0, (y - y0) / alto))
            r, g, b, s = color if not color2 else [i + (j - i) * q for i, j in zip(color, color2)]
            k = a if a2 is None else a + (a2 - a) * q
            fila = self.filas[y]
            for x, v in enumerate(c, x0):
                if v:
                    v *= k
                    R, G, B, S = fila[x]
                    if suma:
                        fila[x] = (R + r * v, G + g * v, B + b * v, S + s * v)
                    else:
                        fila[x] = (R + (r - R) * v, G + (g - G) * v, B + (b - B) * v, S + (s - S) * v)

    def poli(self, puntos: Puntos, color: Color, a: float = 1.0, **k: Any) -> None:
        self.tapar(cobertura([puntos], self.an, self.al), color, a, **k)

    def linea(self, puntos: Puntos, grosor: float, color: Color, a: float = 1.0, **k: Any) -> None:
        self.tapar(cobertura([tira(p, q, grosor) for p, q in zip(puntos, puntos[1:]) if p != q], self.an, self.al), color, a, **k)

    def halo(self, x: float, y: float, r: float, color: Color, a: float = 1.0, estira: float = 1.0) -> None:
        """Luz redonda que se suma."""
        R, G, B, S = (c * a for c in color)
        for j in range(max(0, int(y - r)), min(self.al, int(y + r) + 2)):
            fila, dy = self.filas[j], ((j + 0.5 - y) / r) ** 2
            for i in range(max(0, int((x - r * estira) * 2)), min(self.an, int((x + r * estira) * 2) + 2)):
                q = 1 - dy - (((i + 0.5) / 2 - x) / r / estira) ** 2
                if q > 0:
                    q *= q * q
                    p = fila[i]
                    fila[i] = (p[0] + R * q, p[1] + G * q, p[2] + B * q, p[3] + S * q)

    def oscurecer(self, x0: float, y0: float, x1: float, y1: float, k: float, borde: float) -> None:
        """Baja la luz de una zona, con los bordes suaves, para que se lea lo que va encima."""
        for y in range(max(0, int(y0 - borde)), min(self.al, int(y1 + borde))):
            fila, fy = self.filas[y], min(1.0, 1 + min(y - y0, y1 - y) / borde)
            for x in range(max(0, int((x0 - borde) * 2)), min(self.an, int((x1 + borde) * 2))):
                q = min(1.0, 1 + min(x / 2 - x0, x1 - x / 2) / borde) * fy
                if q > 0:
                    q = 1 - (1 - k) * q * q * (3 - 2 * q)
                    a, b, c, s = fila[x]
                    fila[x] = (a * q, b * q, c * q, s * q)


def tira(p: tuple, q: tuple, grosor: float) -> Puntos:
    (x0, y0), (x1, y1) = p, q
    n = grosor / 2 / (math.hypot(x1 - x0, y1 - y0) or 1.0)
    a, b = (y0 - y1) * n, (x1 - x0) * n
    return [(x0 + a, y0 + b), (x1 + a, y1 + b), (x1 - a, y1 - b), (x0 - a, y0 - b)]


def caja(v: list[float], r: int) -> list[float]:
    """Promedio corrido."""
    ac, k = list(accumulate([0.0] * (r + 1) + v + [0.0] * r)), 1 / (2 * r + 1)
    return [(b - a) * k for a, b in zip(ac, ac[2 * r + 1:])]


def desenfocar(filas: list[list[float]], r: int) -> list[list[float]]:
    for _ in range(2):
        filas = [caja(f, r) for f in filas]
        filas = [list(c) for c in zip(*[caja(list(c), r) for c in zip(*filas)])]
    return filas


def resplandor(li: Lienzo, radios: tuple[tuple[int, float], ...]) -> None:
    """Las partes con mucha luz tiñen lo que tienen alrededor."""
    canales = []
    for n in range(4):
        brillo = [[max(0.0, a[n] + b[n] - 150) / 2 for a, b in zip(f[::2], f[1::2])] for f in li.filas]
        total = None
        for r, fuerza in radios:
            capa = desenfocar(brillo, r)
            total = [[v * fuerza for v in f] for f in capa] if total is None else [[a + v * fuerza for a, v in zip(f, g)] for f, g in zip(total, capa)]
        canales.append(total)
    for y, fila in enumerate(li.filas):
        r, g, b, s = (c[y] for c in canales)
        li.filas[y] = [(p[0] + r[x >> 1], p[1] + g[x >> 1], p[2] + b[x >> 1], p[3] + s[x >> 1]) for x, p in enumerate(fila)]


def redondear(puntos: Puntos, r: float) -> Puntos:
    salida = [puntos[0]]
    for a, b, c in zip(puntos, puntos[1:], puntos[2:]):
        la, lc = math.dist(a, b), math.dist(b, c)
        q = min(r, la * 0.5 if a != puntos[0] else la, lc * 0.5 if c != puntos[-1] else lc)
        p0, p1 = [(b[i] + (a[i] - b[i]) * q / la) for i in (0, 1)], [(b[i] + (c[i] - b[i]) * q / lc) for i in (0, 1)]
        for n in range(7):
            t = n / 6
            salida.append(tuple((1 - t) ** 2 * p0[i] + 2 * t * (1 - t) * b[i] + t * t * p1[i] for i in (0, 1)))
    return [*salida, puntos[-1]]


def trazo(puntos: Puntos, r: float = 0.17, gv: float = 0.2, gh: float = 0.165) -> Puntos:
    """Una línea gruesa: más ancha parada que acostada, para que no se empasten las letras chicas."""
    c, izq, der = redondear(puntos, r), [], []
    for i, p in enumerate(c):
        a, b = c[max(0, i - 1)], c[min(len(c) - 1, i + 1)]
        n = math.dist(a, b) or 1.0
        nx, ny = (a[1] - b[1]) / n * gv / 2, (b[0] - a[0]) / n * gh / 2
        izq.append((p[0] + nx, p[1] + ny))
        der.append((p[0] - nx, p[1] - ny))
    return izq + der[::-1]


def bloque(x0: float, y0: float, x1: float, y1: float) -> Puntos:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


_e = [trazo([(0.29, 0.677), (0.10, 0.677), (0.10, 0.083), (0.53, 0.083)]), trazo([(0.12, 0.385), (0.46, 0.385), (0.46, 0.677), (0.27, 0.677)])]
_a = [trazo([(0.07, 0.677), (0.46, 0.677), (0.46, 0.0)]), trazo([(0.46, 0.43), (0.10, 0.43), (0.10, 0.083), (0.46, 0.083)], 0.14)]
_n = trazo([(0.1, 0.4), (0.1, 0.677), (0.46, 0.677), (0.46, 0)])
_tilde = [(0.20, 0.86), (0.36, 1.1), (0.60, 1.1), (0.40, 0.86)]


def _espejo(p: Puntos, eje: float) -> Puntos:
    return [(eje - x, y) for x, y in p]


_seis = [trazo([(0.5, 0.915), (0.1, 0.915), (0.1, 0.085), (0.48, 0.085), (0.48, 0.55), (0.14, 0.55)])]
_c = trazo([(0.5, 0.677), (0.1, 0.677), (0.1, 0.083), (0.5, 0.083)])
_cola = trazo([(0.46, 0.76), (0.46, -0.17), (0.08, -0.17)])
_u = [trazo([(0.1, 0.76), (0.1, 0.083), (0.46, 0.083)]), bloque(0.36, 0, 0.56, 0.76)]
_lazo = [(0.29, 0.915), (0.48, 0.915), (0.48, 0.085), (0.29, 0.085)]
_ocho = [trazo([(0.29, 0.915), (0.46, 0.915), (0.46, 0.51), (0.29, 0.51)]), trazo([(0.29, 0.51), (0.48, 0.51), (0.48, 0.085), (0.29, 0.085)])]
_v = [(0, 0.76), (0.21, 0.76), (0.4, 0), (0.19, 0)]
LETRAS = {
    "N": (0.68, [bloque(0, 0, 0.2, 1), bloque(0.48, 0, 0.68, 1), [(0, 1), (0.22, 1), (0.68, 0), (0.46, 0)]]),
    "s": (0.54, [trazo([(0.50, 0.685), (0.10, 0.685), (0.10, 0.39), (0.44, 0.39), (0.44, 0.075), (0.02, 0.075)], 0.14, 0.2, 0.15)]),
    "p": (0.56, [bloque(0, -0.25, 0.2, 0.76), trazo([(0.1, 0.677), (0.46, 0.677), (0.46, 0.083), (0.1, 0.083)])]),
    "e": (0.56, _e), "a": (0.56, _a), "á": (0.56, [*_a, _tilde]),
    "r": (0.42, [bloque(0, 0, 0.2, 0.76), trazo([(0.1, 0.3), (0.1, 0.677), (0.42, 0.677)], 0.2)]),
    "l": (0.31, [trazo([(0.1, 1), (0.1, 0.083), (0.31, 0.083)], 0.15)]),
    "d": (0.56, [bloque(0.36, 0, 0.56, 1), trazo([(0.46, 0.677), (0.1, 0.677), (0.1, 0.083), (0.46, 0.083)])]),
    "o": (0.56, [trazo([(0.28, 0.677), (0.46, 0.677), (0.46, 0.083), (0.28, 0.083)]), trazo([(0.28, 0.677), (0.1, 0.677), (0.1, 0.083), (0.28, 0.083)])]),
    "G": (0.65, [trazo([(0.58, 0.915), (0.1, 0.915), (0.1, 0.085), (0.55, 0.085), (0.55, 0.47), (0.33, 0.47)], 0.24)]),
    "I": (0.21, [bloque(0, 0, 0.21, 1)]),
    "h": (0.56, [bloque(0, 0, 0.2, 1), _n]), "n": (0.56, [bloque(0, 0, 0.2, 0.76), _n]),
    "t": (0.42, [trazo([(0.15, 0.93), (0.15, 0.083), (0.42, 0.083)], 0.15), bloque(0, 0.595, 0.4, 0.76)]),
    "k": (0.6, [bloque(0, 0, 0.2, 1), [(0.14, 0.3), (0.14, 0.5), (0.35, 0.76), (0.59, 0.76)], [(0.22, 0.46), (0.37, 0.58), (0.61, 0), (0.37, 0)]]),
    ".": (0.21, [bloque(0, 0, 0.21, 0.2)]), " ": (0.16, []),
    "0": (0.58, [trazo(_lazo, 0.24), trazo(_espejo(_lazo, 0.58), 0.24)]),
    "1": (0.4, [bloque(0.19, 0, 0.4, 1), [(0.21, 1), (0.21, 0.79), (0, 0.66), (0, 0.86)]]),
    "2": (0.58, [trazo([(0.1, 0.7), (0.1, 0.915), (0.48, 0.915), (0.48, 0.5), (0.13, 0.12)], 0.22), bloque(0, 0, 0.58, 0.175)]),
    "3": (0.58, [trazo([(0.02, 0.915), (0.48, 0.915), (0.48, 0.51), (0.18, 0.51)]), trazo([(0.18, 0.51), (0.48, 0.51), (0.48, 0.085), (0.02, 0.085)])]),
    "4": (0.62, [bloque(0.35, 0, 0.55, 0.66), [(0.27, 1), (0.48, 1), (0.21, 0.3), (0, 0.3)], bloque(0, 0.2, 0.62, 0.37)]),
    "5": (0.58, [bloque(0.03, 0.825, 0.54, 1), bloque(0.03, 0.46, 0.23, 1), trazo([(0.1, 0.56), (0.48, 0.56), (0.48, 0.085), (0.02, 0.085)])]),
    "6": (0.58, _seis), "7": (0.56, [bloque(0, 0.825, 0.56, 1), [(0.35, 0.9), (0.56, 0.9), (0.31, 0), (0.09, 0)]]),
    "8": (0.58, [*_ocho, *(_espejo(p, 0.58) for p in _ocho)]), "9": (0.58, [[(0.58 - x, 1 - y) for x, y in p] for p in _seis]),
    ",": (0.21, [[(0, 0.2), (0.21, 0.2), (0.21, 0), (0.1, -0.18), (-0.02, -0.18), (0.05, 0), (0, 0)]]),
    "f": (0.44, [trazo([(0.18, 0), (0.18, 0.93), (0.46, 0.93)], 0.2, 0.2, 0.15), bloque(0, 0.5, 0.42, 0.65)]),
    "i": (0.2, [bloque(0, 0, 0.2, 0.76), bloque(0, 0.85, 0.2, 1.02)]), "g": (0.56, [_c, _cola]), "c": (0.5, [_c]), "u": (0.56, _u), "y": (0.56, [*_u, _cola]),
    "b": (0.56, [bloque(0, 0, 0.2, 1), trazo([(0.1, 0.677), (0.46, 0.677), (0.46, 0.083), (0.1, 0.083)])]), "v": (0.59, [_v, _espejo(_v, 0.59)]),
    "m": (0.88, [bloque(0, 0, 0.2, 0.76), trazo([(0.1, 0.677), (0.44, 0.677), (0.44, 0)]), trazo([(0.44, 0.677), (0.78, 0.677), (0.78, 0)])]),
    "j": (0.24, [trazo([(0.14, 0.76), (0.14, -0.17), (-0.06, -0.17)]), bloque(0.04, 0.85, 0.24, 1.02)]), "ñ": (0.56, [bloque(0, 0, 0.2, 0.76), _n, bloque(0.08, 0.87, 0.5, 1.02)])}
SEPARA = 0.11


def ancho_palabra(palabra: str) -> float:
    return sum(LETRAS[c][0] + SEPARA for c in palabra) - SEPARA


def letras(palabra: str, x: float, base: float, alto: float) -> list[Puntos]:
    polis = []
    for c in palabra:
        ancho, formas = LETRAS[c]
        polis += [[(x + px * alto, base - py * alto) for px, py in f] for f in formas]
        x += (ancho + SEPARA) * alto
    return polis


def celdas(li: Lienzo, m: Medidas, tinte: Color, zona: list[int] | None = None, cuadrantes: bool = True) -> dict[tuple[int, int], Celda]:
    """Pasa el dibujo a letras: en cada casillero, los dos colores y el corte que mejor lo imitan. Da {(fila, columna): celda}."""
    tr, tg, tb = tinte
    x0, y0, x1, y1 = zona or (0, 0, m.cols, m.filas)
    salida, NADA = {}, li.filas[0][0] if li.filas[0][0] == (4.0, 4.0, 12.0, 0.0) else None

    def tono(r: float, g: float, b: float, s: float) -> Color:
        r, g, b = r + s * tr, g + s * tg, b + s * tb
        t = max(r, g, b)
        if t > 255:          # lo que se pasa de brillo se va al blanco
            k, w = 255 / t, min(1.0, (t - 255) / 420)
            r, g, b = [c * k + (255 - c * k) * w for c in (r, g, b)]
        return r, g, b

    def redondo(r: float, g: float, b: float) -> Color:
        return (min(255, max(0, int(r / 4 + 0.5) * 4)), min(255, max(0, int(g / 4 + 0.5) * 4)), min(255, max(0, int(b / 4 + 0.5) * 4)))
    for y in range(max(0, y0), min(m.filas, y1)):
        arriba, abajo = li.filas[2 * y], li.filas[2 * y + 1]
        for x in range(max(0, x0), min(m.cols, x1)):
            a, b, c, d = arriba[2 * x], arriba[2 * x + 1], abajo[2 * x], abajo[2 * x + 1]
            if a is b is c is d is NADA:
                salida[y, x] = VACIA
                continue
            a, b, c, d = tono(*a), tono(*b), tono(*c), tono(*d)
            ab, cd = abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2]), abs(c[0] - d[0]) + abs(c[1] - d[1]) + abs(c[2] - d[2])
            if ab + cd < 42 or not cuadrantes:
                letra, uno, otro = "▀", [(p + q) / 2 for p, q in zip(a, b)], [(p + q) / 2 for p, q in zip(c, d)]
            else:
                p, mejor = (a, b, c, d), None
                for corte in (3, 5, 9, 1, 2, 4, 8):
                    u, o = [q for i, q in enumerate(p) if corte >> i & 1], [q for i, q in enumerate(p) if not corte >> i & 1]
                    mu, mo = [sum(k) / len(u) for k in zip(*u)], [sum(k) / len(o) for k in zip(*o)]
                    error = sum((q[i] - mu[i]) ** 2 for q in u for i in (0, 1, 2)) + sum((q[i] - mo[i]) ** 2 for q in o for i in (0, 1, 2))
                    if mejor is None or error < mejor[0]:
                        mejor = (error, corte, mu, mo)
                _, corte, uno, otro = mejor
                letra = BLOQUES[corte]
            uno, otro = redondo(*uno), redondo(*otro)
            salida[y, x] = (" ", uno, uno, False) if uno == otro else (letra, uno, otro, False)
    return salida

TINTA, GRIS, CIAN, AMBAR = (236, 240, 255), (150, 156, 186), (96, 228, 244), (255, 190, 92)
LUZ = {"calma": (0.42, 0.55, 1.0), "pierde": (1.0, 0.30, 0.10), "nada": (0.20, 0.80, 1.0), "vacio": (0.42, 0.55, 1.0), "duda": (1.0, 0.62, 0.10), "fallo": (1.0, 0.62, 0.10)}          # el color de cada respuesta
ZONA = {"solo": (255, 88, 36), "duda": (255, 178, 60), "copia": (90, 214, 255), "": (112, 126, 255)}          # sin zona: todavía no se sabe
FILO = {"solo": (340, 104, 44), "duda": (350, 222, 62), "copia": (74, 214, 285), "": (104, 112, 270)}
PARED = {"solo": (46, 11, 12), "duda": (62, 38, 8), "copia": (8, 20, 46), "": (13, 13, 44)}
VENTANA = {"solo": (350, 176, 74), "duda": (330, 240, 130), "copia": (130, 260, 330), "": (110, 120, 250)}
CENTRO, FRENTE, FIN_PISTA = 2.4, math.radians(50), 0.9          # a qué distancia está el eje, hacia dónde mira la zona que se pierde, y por qué pista pasa la cabeza
ABANICO = 1.95          # hasta dónde se abren la cabeza y las torres con nombre: si se pierde casi todo, no se van abajo del texto
PASOS = 40          # el plato se repite cada tercio de vuelta: esos son los cuadros del giro
GIRO = math.tau / 3
BUSCA, SUBE, QUIETA = 4.2, 1.0, 0.8          # segundos: lo mínimo que dura la búsqueda, lo que tarda la ciudad en tomar color, y cuánto se la ve entera antes del golpe
APAGON, CAE, TOCA, RASPA = 0.4, 0.26, 0.2, 1.15          # el golpe: a oscuras, la caída, el instante en que toca y el raspón
MUESTRA = 12


class Medidas:
    """Dónde va cada cosa según el tamaño de la terminal."""

    def __init__(self, cols: int, filas: int, puntos: bool = True) -> None:
        self.cols, self.filas, self.puntos = cols, filas, puntos
        self.asoma = 0 if filas < 30 else 5 if filas < 44 else 9          # cuánto se ve del informe sin tocar nada
        self.alto, self.margen = filas * 2, 2 if cols < 100 else 4
        H = self.vista = 2 * (filas - 1 - self.asoma)
        he = self.he = min(H, cols * 0.72)          # en una terminal alta, el plato queda abajo y no se deforma
        self.hy, self.cx, self.f = H - he + 0.015 * he, cols * 0.56, cols * 1.24
        self.ojo = 1.31 * he / self.f
        self.k = self.ojo / 0.546          # las torres guardan su proporción con el alto
        self.renglones = (0, 1) if filas < 30 else (1, 3) if filas < 44 else (2, 4)
        self.ancho = int(min(66, cols * (0.51 if cols >= 100 else 0.62)))          # hasta dónde llegan los textos
        self.chapa = min(50, max(45, self.ancho))          # lo que ocupa la chapa del disco: que entre «Buscando copias en los otros discos...»
        self.capas: dict[Any, Any] = {}
        self.finales: dict[Any, Any] = {}
        self.plano = plano(self)
        self.sombra = Lienzo(cols * 2, self.alto, [[(1.0, 1.0, 1.0, 1.0)] * (cols * 2) for _ in range(self.alto)])
        self.oscurecer(self.sombra)

    def pos(self, x: float, y: float, z: float) -> tuple[float, float]:
        z += CENTRO
        return self.cx + x * self.f / z, self.hy + (self.ojo - y) * self.f / z

    def polar(self, r: float, a: float, y: float = 0.0) -> tuple[float, float]:
        return self.pos(r * math.cos(a), y, -r * math.sin(a))

    def oscurecer(self, li: Lienzo) -> None:
        """Baja la luz detrás de los textos."""
        borde = self.cols * 0.17
        li.oscurecer(-99, -99, self.ancho - borde * 0.6, self.vista * 0.56, 0.36, borde)

    def palabra(self, i: dict[str, Any]) -> tuple[list[tuple[list[Puntos], float, float]], float, float, int]:
        """La palabra gigante y lo que la acompaña, cada una con su línea de base y su alto; el ancho de todo, hasta dónde baja, y el renglón de la frase."""
        p, que = i["palabra"], i["que"]
        arriba = 4.6 if self.filas < 30 else 9 if self.filas < 44 else 12
        libre, a, b = self.cols * (0.62 if self.cols >= 100 else 0.74), ancho_palabra(p), ancho_palabra(que) if que else 0.0
        alto, otro = self.he * 0.27, 0.0
        if que:
            otro = max(7, round(alto * 0.48))          # más chicas, las letras se empastan
            alto = min(alto, (libre - b * otro) / (a + 0.26))
        debajo = alto < self.he * 0.2          # un nombre largo va en su propia línea
        if debajo or not que:
            alto, otro = min(self.he * 0.27, libre / a), min(otro, (libre if self.cols >= 80 else self.cols - 5) / b if b else 0)          # en una terminal angosta, todo el ancho: más chica no se lee
            que = que if self.puntos else ""          # con 16 colores, tan chicas no se leen: va escrita, con la frase
        alto = int(alto)          # medidas enteras: el borde de arriba y el de abajo caen justo en un casillero
        base = math.ceil(arriba + alto + 0.5)
        partes, fin, abajo = [(letras(p, self.margen, base, alto), base, alto)], self.margen + a * alto, base + alto * (0.38 if "g" in p else 0.12)
        if que:
            x, y = (self.margen, round(base + otro * 1.35)) if debajo else (fin + 0.26 * alto, base)
            partes.append((letras(que, x, y, otro), y, otro))
            fin, abajo = max(fin, x + b * otro), max(abajo, y + otro * (0.3 if set("gjpy") & set(que) else 0.15))
        return partes, fin - self.margen, abajo, math.ceil((abajo + max(1.0, alto * 0.05)) / 2 + (0.2 if self.filas < 34 else 0.8))


# ---------------------------------------------------------------- el plato

def plano(m: Medidas) -> list[list[tuple]]:
    """Qué parte del plato se ve en cada punto: (radio, ángulo, distancia, cuánto plato abarca el punto). Dos muestras a lo alto."""
    filas = []
    for y in range(m.alto):
        fila = []
        for x in range(m.cols * 2):
            muestras = []
            for d in (0.25, 0.75):
                baja = y + d - m.hy
                if baja < 0.6 or y >= m.vista + 2:
                    muestras.append(None)
                    continue
                z = m.ojo * m.f / baja
                px, pz = ((x + 0.5) / 2 - m.cx) * z / m.f, z - CENTRO
                r = math.hypot(px, pz) or 0.001
                muestras.append((r, math.atan2(-pz, px), z, 0.5 * math.hypot(z * z / m.ojo / m.f * pz / r, z / m.f * px / r) + 0.0015))
            fila.append(muestras)
        filas.append(fila)
    return filas


PISTAS = ((0.225, 0.01, 0.9), (0.265, 0.005, 0.4), (0.33, 0.006, 0.6), (0.37, 0.005, 0.4), (0.49, 0.012, 1.0), (0.515, 0.005, 0.4), (0.60, 0.006, 0.5), (0.635, 0.012, 1.0), (0.765, 0.008, 0.6), (0.81, 0.014, 1.1), (0.865, 0.005, 0.45), (0.905, 0.012, 0.9), (0.947, 0.005, 0.5), (0.985, 0.014, 1.5))          # (radio, medio ancho, fuerza)
SURCO = [random.Random(8).random() for _ in range(97)]


def estado_en(sectores: list[str], a: float) -> tuple[str, float]:
    """El sector que cae en ese ángulo, y a cuánto está el borde de la zona."""
    if not sectores:
        return "", 1.0
    n = len(sectores)
    u = ((a - giro_de(sectores)) / math.tau % 1) * n
    i = int(u) % n
    borde = 1.0
    if sectores[i] != sectores[i - 1]:
        borde = u - int(u)
    if sectores[i] != sectores[(i + 1) % n]:
        borde = min(borde, 1 - u + int(u))
    return sectores[i], borde


def frente(sectores: list[str]) -> tuple[float, float]:
    """El medio de la zona que se pierde y cuánto se abre. Una zona muy angosta se corre hacia el frente, para que no quede en el borde."""
    return _frente(sectores.count("solo"), len(sectores) or 1)


@lru_cache(maxsize=16)
def _frente(solo: int, n: int) -> tuple[float, float]:
    arco = solo / n * math.tau
    return max(FRENTE, 1.0 - arco / 2) if solo else FRENTE, arco


def giro_de(sectores: list[str]) -> float:
    """Desde dónde se cuentan los sectores: lo que se pierde siempre queda adelante a la derecha, bajo la cabeza."""
    medio, arco = frente(sectores)
    return medio - (arco or math.pi) / 2


def disco_vacio(m: Medidas, sectores: list[str]) -> Lienzo:
    """El plato pulido, con sus pistas encendidas del color de lo que guardan."""
    grosor, filas = 0.032, []
    for y in range(m.alto):
        fila = []
        for x in range(m.cols * 2):
            R = G = B = 0.0
            for q in m.plano[y][x]:
                if q is None:
                    R, G, B = R + 4, G + 4, B + 14
                    continue
                r, a, z, paso = q
                if r > 1:
                    canto = z * (1 + grosor / m.ojo)          # el mismo punto, visto en el plano de abajo del plato
                    px, pz = r * math.cos(a) * canto / z, canto - CENTRO
                    if pz < 0 and math.hypot(px, pz) < 1:
                        c = ZONA[estado_en(sectores, math.atan2(-pz, px))[0]]
                        R, G, B = R + 8 + c[0] * 0.2, G + 8 + c[1] * 0.2, B + 24 + c[2] * 0.2
                    elif pz > 0 and z > CENTRO:          # la bruma de atrás
                        h = math.exp(-(z - 3.3) * 0.42)
                        R, G, B = R + 4 + 22 * h, G + 4 + 14 * h, B + 13 + 62 * h
                    else:
                        c, h = ZONA[estado_en(sectores, a)[0]], 0.13 * math.exp(-(r - 1) * 9)
                        R, G, B = R + 4 + c[0] * h, G + 4 + c[1] * h, B + 12 + c[2] * h
                    continue
                e, borde = estado_en(sectores, a)
                c, lejos = ZONA[e], 1 - 0.42 * min(1.0, max(0.0, (z - 1.4) / 2.0))
                pulido = max(0.0, math.cos(2 * (a - 2.0))) ** 9 * 0.5 + max(0.0, math.cos(2 * (a - 0.7))) ** 26 * 0.5          # el brillo en abanico del metal torneado
                surco = 0.72 + 0.56 * (SURCO[int(r * 88)] - 0.5) * max(0.0, 1 - paso * 40) + 0.28
                luz = sum(b * min(1.0, w / paso * 1.4) * max(0.0, 1 - abs(r - p) / max(w, paso) / 1.5) for p, w, b in PISTAS if abs(r - p) < 1.5 * max(w, paso))
                if borde < 0.16 * 0.9 / r:          # el corte entre zonas
                    luz *= 0.15
                k = (0.03 + 0.8 * luz) * lejos
                R += (9 + 46 * pulido) * surco + c[0] * k
                G += (12 + 62 * pulido) * surco + c[1] * k
                B += (32 + 108 * pulido) * surco + c[2] * k
            fila.append((R / 2, G / 2, B / 2, 0.0))
        filas.append(fila)
    return Lienzo(m.cols * 2, m.alto, filas)


# ---------------------------------------------------------------- las torres

def ciudad(sectores: list[str], carpetas: list[tuple[str, float]]) -> list[dict[str, Any]]:
    """Las torres, de atrás para adelante. Las carpetas que se perderían, que vienen de mayor a menor, son las más altas de su zona; las demás son relleno."""
    r, torres = random.Random(11), []
    medio, arco = frente(sectores)
    abre, mayor = min(arco, ABANICO), max((b for _, b in carpetas), default=1) or 1
    lugares = ((0.475, 0.47), (0.42, 0.72), (0.735, 0.7), (0.62, 0.43), (0.17, 0.62)) if abre > 0.6 else ((0.5, 0.7), (0.5, 0.5), (0.5, 0.33))
    for n, ((nombre, bytes_), (donde, radio)) in enumerate(zip(carpetas, lugares)):
        lado = min(0.082 if n < 3 else 0.055, max(0.05, abre * radio * 0.45))
        torres.append({"r": radio, "a": medio + abre * (donde - 0.5), "dr": lado, "dt": lado, "alto": 0.40 * max(0.3, (bytes_ / mayor) ** 0.33), "e": "solo", "nombre": PurePath(nombre).name if n < 3 else "", "clave": n})
    propias, techo = len(torres), min((t["alto"] for t in torres), default=1.0) * 0.9          # el relleno, siempre más bajo que las carpetas
    for radio, cuantas, dr in ((0.295, 11, 0.032), (0.43, 17, 0.036), (0.555, 22, 0.036), (0.70, 27, 0.04), (0.90, 34, 0.04)):
        for n in range(cuantas):
            a = (n + r.uniform(-0.12, 0.12)) * math.tau / cuantas
            atras, sorteo, ancho = (1 - math.sin(a)) / 2, r.random(), r.uniform(0.6, 0.82)
            e, borde = estado_en(sectores, a)
            x, z = radio * math.cos(a), -radio * math.sin(a)
            if borde < 0.2 or (radio > 0.8 and (e == "solo" or math.sin(a) > 0.35)):          # por esa pista pasa la cabeza
                continue
            if any(math.hypot(x - t["r"] * math.cos(t["a"]), z + t["r"] * math.sin(t["a"])) < 0.15 for t in torres[:propias]):
                continue
            alto = 0.035 + 0.05 * sorteo + atras ** 2.2 * (0.08 + 0.25 * sorteo ** 1.5)
            torres.append({"r": radio, "a": a, "dr": dr, "dt": math.pi * radio / cuantas * ancho, "alto": min(alto, techo) if e == "solo" else alto, "e": e, "nombre": "", "clave": len(torres)})
    return sorted(torres, key=lambda t: t["r"] * math.sin(t["a"]))


def caras(m: Medidas, t: dict[str, Any]) -> list[tuple]:
    """Las paredes que se ven: (punta, punta, cuánta luz reciben, ancho)."""
    c, s = math.cos(t["a"]), -math.sin(t["a"])
    x, z = t["r"] * c, t["r"] * s
    p = [(x + c * i * t["dr"] - s * j * t["dt"], z + s * i * t["dr"] + c * j * t["dt"]) for i, j in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    salida = []
    for n, (a, b) in enumerate(zip(p, p[1:] + p[:1])):
        mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        nx, nz = mx - x, mz - z
        if nx * -mx + nz * (-CENTRO - mz) > 0:
            largo = math.hypot(nx, nz)
            if m.pos(*a[:1], 0, a[1])[0] > m.pos(*b[:1], 0, b[1])[0]:
                a, b = b, a
            salida.append((a, b, 0.6 + 0.75 * max(0.0, (nx * -0.75 - nz * 0.66) / largo), 2 * (t["dt"] if n % 2 == 0 else t["dr"])))
    return sorted(salida, key=lambda q: -(q[0][1] + q[1][1]))


def torre(li: Lienzo, m: Medidas, t: dict[str, Any], dueno: list[list[int]] | None, espejo: bool = False, rota: bool = False) -> None:
    e, z0 = t["e"], CENTRO - t["r"] * math.sin(t["a"])
    alto, esc = t["alto"] * m.k, m.f / z0
    viva = 1 - 0.38 * min(1.0, max(0.0, (z0 - 1.5) / 1.9))
    r = random.Random(t["clave"] * 7 + 1)
    signo = -1 if espejo else 1
    filo, pared, vidrio = ((*(c * viva for c in q[e]), 0) for q in (FILO, PARED, VENTANA))
    paredes = caras(m, t)
    dientes = [r.uniform(0.2, 0.36) + 0.2 * (n % 2) for n in range(9)]
    for n, (a, b, luz, ancho) in enumerate(paredes):
        def en(u: float, v: float, a: tuple = a, b: tuple = b) -> tuple[float, float]:
            return m.pos(a[0] + (b[0] - a[0]) * u, v * alto * signo, a[1] + (b[1] - a[1]) * u)
        if rota:
            arriba = [en(q / 4, dientes[n * 4 + q]) for q in range(5)] if n < 2 else [en(0, 0.3), en(1, 0.3)]
        else:
            arriba = [en(0, 1), en(1, 1)]
        cara = [en(0, 0), *arriba, en(1, 0)]
        cob = cobertura([cara], li.an, li.al)
        if espejo:
            li.tapar(cob, (*(c * 0.55 for c in filo[:3]), 0), 0.34 * luz, a2=0.0)
            continue
        for y, (x0, c) in cob.items():
            for x, q in enumerate(c, x0):
                if q > 0.4 and dueno:
                    dueno[y][x] = t["clave"] + 2
        k = 0.55 if rota else 1.0
        li.tapar(cob, tuple(c * luz * 1.5 * k for c in pared), color2=tuple(c * luz * 0.8 * k + f * 0.11 for c, f in zip(pared, filo)))
        w, h = abs(en(1, 0)[0] - en(0, 0)[0]), alto * esc
        cw, ch = max(1, round(w / 2.4)), max(1, round(h / 2.6))
        ventanas: dict[int, list[Puntos]] = {0: [], 1: []}
        if w > 1.6 and h > 4:
            for i in range(cw):
                for j in range(ch):
                    if r.random() < (0.66 if t["nombre"] else 0.5) and not (rota and (j + 1) / ch > dientes[n % 2 * 4 + round(i / cw * 4)] - 0.04):
                        u, v = (i + 0.24) / cw, (j + 0.3) / ch
                        ventanas[r.random() < 0.4].append([en(u, v), en(u + 0.55 / cw, v), en(u + 0.55 / cw, v + 0.42 / ch), en(u, v + 0.42 / ch)])
            for k, polis in ventanas.items():
                li.tapar(cobertura(polis, li.an, li.al), vidrio, (0.9 if k else 0.42) * min(1.0, luz + 0.1))
        g = min(1.0, max(0.5, esc * 0.0085))
        for p, q, fuerza in ((en(0, 0), arriba[0], 0.8), (arriba[-1], en(1, 0), 0.8)):
            li.linea([p, q], g, filo, fuerza * luz * (1.1 if rota else 1.0))
        li.linea(arriba, g * (1.3 if rota else 1.1), tuple(c * (1.25 if rota else 1.0) for c in filo), 1.0 if t["nombre"] or not rota else 0.62)
    if rota and t["nombre"]:
        escombros(li, m, t, r, dueno, filo)


def escombros(li: Lienzo, m: Medidas, t: dict[str, Any], r: random.Random, dueno: list[list[int]] | None, filo: Color) -> None:
    """Lo que quedó de la mitad de arriba: pedazos en el aire, corridos y torcidos."""
    x, abajo = m.polar(t["r"], t["a"])
    esc = m.f / (CENTRO - t["r"] * math.sin(t["a"]))
    alto, ancho = t["alto"] * m.k * esc, (t["dt"] + t["dr"]) * esc * 0.72
    # la punta entera, quebrada y cayéndose hacia un costado, y alrededor los cascotes
    pedazos = [(x + ancho * 0.42, abajo - alto * 0.76, ancho * 0.8, alto * 0.15, 0.42)]
    for n in range(7):
        pedazos.append((x + ancho * r.uniform(-1.5, 1.7), abajo - alto * r.uniform(0.45, 0.98), max(0.6, ancho * r.uniform(0.08, 0.2)), max(0.6, ancho * r.uniform(0.04, 0.08)), r.uniform(-0.9, 0.9)))
    for n, (cx, cy, w, h, giro) in reversed(list(enumerate(pedazos))):
        def en(i: float, j: float, x: float = cx, y: float = cy, w: float = w, h: float = h, c: float = math.cos(giro), s: float = math.sin(giro)) -> tuple[float, float]:
            return x + i * w * c - j * h * s, y + i * w * s + j * h * c
        p = [en(-1, -1), en(1, -1), en(1, 1), *([en(0.55, 0.62), en(0.2, 1.25), en(-0.2, 0.7), en(-0.6, 1.2)] if not n else []), en(-1, 1)]
        cob = cobertura([p], li.an, li.al)
        for y, (x0, q) in cob.items():
            for k, u in enumerate(q, x0):
                if u > 0.3 and dueno:
                    dueno[y][k] = t["clave"] + 2
        if n:
            li.tapar(cob, tuple(k * 0.85 for k in filo), 0.95, color2=(150, 30, 18, 0))
            continue
        li.tapar(cob, (104, 22, 18, 0), color2=(52, 10, 14, 0))
        cuantas = max(2, round(w * 2 / 2.4))
        li.tapar(cobertura([[en(u, v), en(u + 0.9 / cuantas, v), en(u + 0.9 / cuantas, v + 0.4), en(u, v + 0.4)] for i in range(cuantas) for v in (-0.65, 0.05) if r.random() < 0.6 for u in [-0.86 + 1.72 * i / cuantas]], li.an, li.al), VENTANA["solo"] + (0,), 0.8)
        li.linea([*p, p[0]], max(0.6, esc * 0.0085), filo, 1.0)
        li.linea([en(-1.5, 1.5), en(0.3, 1.5)], 0.6, (250, 40, 190, 0), 0.75)          # la interferencia: una franja corrida, con el magenta de acento


def eje(li: Lienzo, m: Medidas) -> None:
    """La tapa del centro."""
    def aro(r: float, y: float) -> Puntos:
        return [m.polar(r, math.tau * n / 40, y) for n in range(40)]
    y = 0.05 * m.k
    li.poli(aro(0.175, 0), (4, 4, 14, 0))
    li.poli([*aro(0.16, 0)[:21], *aro(0.16, y)[20::-1]], (74, 88, 150, 0), color2=(16, 18, 48, 0))
    li.poli(aro(0.16, y), (62, 74, 128, 0), color2=(26, 30, 68, 0))
    li.linea([*aro(0.16, y), aro(0.16, y)[0]], 0.6, (150, 180, 270, 0), 0.9)
    li.poli(aro(0.06, y), (12, 14, 38, 0))
    li.linea([*aro(0.06, y), aro(0.06, y)[0]], 0.5, (120, 150, 240, 0), 0.7)


def raspon(li: Lienzo, m: Medidas, sectores: list[str]) -> None:
    """La marca que deja la cabeza: metal al rojo a lo largo de lo que se pierde."""
    inicio, arco, n = giro_de(sectores), frente(sectores)[1], 60
    puntas = [inicio + arco * (0.03 + 0.93 * q / n) for q in range(n + 1)]
    for r, g, color, fuerza in ((0.9, 0.05, (250, 60, 14, 0), 0.5), (0.9, 0.024, (330, 130, 40, 0), 0.9), (0.905, 0.009, (330, 290, 210, 0), 1.0), (0.865, 0.004, (300, 110, 40, 0), 0.7), (0.95, 0.004, (300, 90, 30, 0), 0.6)):
        gordo = [g * min(1.0, 5 * q / n, 5 * (n - q) / n + 0.25) * (0.7 + 0.6 * SURCO[q * 7 % 97]) for q in range(n + 1)]
        li.poli([m.polar(r + w, a) for w, a in zip(gordo, puntas)] + [m.polar(r - w, a) for w, a in reversed(list(zip(gordo, puntas)))], color, fuerza)


def capa(m: Medidas, sectores: list[str], torres: list[dict[str, Any]], rota: bool = False) -> tuple[Lienzo, list[list[int]]]:
    """Una versión entera de la escena, sin el brazo. De quién es cada punto: 0 el fondo, 1 el plato, de 2 en adelante las torres."""
    li = disco_vacio(m, sectores)
    dueno = [[1 if q[0] and q[1] and q[0][0] < 0.99 and q[1][0] < 0.99 and min(q[0][0], q[1][0]) > 0.19 else 0 for q in fila] for fila in m.plano]
    if torres:
        limpio = [f[:] for f in li.filas]
        for t in torres:
            torre(li, m, t, None, True)
        for y, fila in enumerate(m.plano):          # el reflejo queda en el plato
            f = li.filas[y]
            for x, q in enumerate(fila):
                if not q[0] or q[0][0] > 1:
                    f[x] = limpio[y][x]
    if rota:
        raspon(li, m, sectores)
    puesto = False
    for t in torres:
        if not puesto and t["r"] * math.sin(t["a"]) > 0:
            eje(li, m)
            puesto = True
        torre(li, m, t, dueno, rota=rota and t["e"] == "solo")
    if not puesto:
        eje(li, m)
    resplandor(li, ((1, 0.32), (max(3, int(m.he / 14)), 0.62)))
    m.oscurecer(li)
    return li, dueno


# ---------------------------------------------------------------- el brazo

RONDA, RASPADAS = 14, 14          # cuántos lugares recorre la cabeza buscando, y cuántos raspando


def punta(m: Medidas, sectores: list[str], pose: tuple[str, float]) -> tuple[tuple[float, float], tuple[float, float]]:
    """Dónde están la cabeza y el hombro del brazo. En alto o buscando, 0 a 1 de izquierda a derecha; cayendo, 0 arriba y 1 en el plato; raspando, 0 a 1 a lo largo de lo que se pierde."""
    que, q = pose
    arriba = lambda q: (m.cols * (0.69 + 0.2 * q), m.hy + m.he * (0.125 + 0.035 * q))
    hombro = m.cols * 1.05, m.hy + m.he * 0.0
    if que in ("alto", "haz"):
        return arriba(q), hombro
    medio, arco = frente(sectores)
    arco = min(arco, ABANICO)
    en = lambda q: m.polar(FIN_PISTA, medio + arco / 2 - arco * (0.03 + 0.17 * q), 0.012)
    bajo = m.cols * 1.05, m.hy + m.he * 0.60
    if que == "cae":
        a, b = arriba(0.4), en(0)
        return (a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q), (hombro[0], hombro[1] + (bajo[1] - hombro[1]) * q)
    return en(q), bajo


def brazo(li: Lienzo, m: Medidas, sectores: list[str], pose: tuple[str, float]) -> None:
    (tx, ty), (hx, hy) = punta(m, sectores, pose)
    u, largo = m.he, math.dist((tx, ty), (hx, hy))
    dx, dy = (hx - tx) / largo, (hy - ty) / largo
    en = lambda d, t: (tx + dx * d - dy * t, ty + dy * d + dx * t)          # d desde la cabeza hacia el hombro, t hacia abajo
    if dx < 0:
        dx, dy = -dx, -dy
    caliente = pose[0] in ("raspa", "cae")
    cuello, g = largo * 0.34, max(0.6, u * 0.011)
    if pose[0] == "haz":          # la luz con que lee
        fin = m.hy + u * 0.83
        for w, fuerza in ((u * 0.15, 0.32), (u * 0.06, 0.45)):
            li.poli([(tx - w * 0.12, ty), (tx + w * 0.12, ty), (tx + w, fin), (tx - w, fin)], (110, 130, 300, 0), fuerza, a2=0.06, suma=True)
    cuerpo = [en(cuello, -u * 0.028), en(largo, -u * 0.082), en(largo, u * 0.082), en(cuello, u * 0.03)]
    grueso = u * 0.04
    li.poli([(x + 0.4, y + grueso) for x, y in cuerpo], (10, 8, 26, 0))
    li.poli([cuerpo[3], cuerpo[2], (cuerpo[2][0], cuerpo[2][1] + grueso), (cuerpo[3][0], cuerpo[3][1] + grueso)], (38, 26, 70, 0), color2=(14, 9, 32, 0))
    li.poli([en(-u * 0.01, -u * 0.009), en(cuello, -u * 0.02), en(cuello, u * 0.02), en(-u * 0.01, u * 0.009)], (150, 166, 220, 0), color2=(60, 66, 116, 0))          # la lámina que sostiene la cabeza
    li.poli(cuerpo, (118, 130, 186, 0), color2=(44, 48, 92, 0))
    for d0, d1 in ((0.45, 0.62), (0.68, 0.92)):          # los huecos que lo hacen liviano
        a0, a1 = u * (0.004 + 0.03 * d0), u * (0.004 + 0.046 * d1)
        li.poli([en(largo * d0, 0), en(largo * (d0 + 0.02), -a0), en(largo * d1, -a1), en(largo * (d1 + 0.01), a1), en(largo * (d0 + 0.02), a0)], (7, 6, 20, 0))
    li.linea([en(0, -u * 0.009), en(cuello, -u * 0.027), en(largo, -u * 0.082)], g, (200, 220, 300, 0), 0.95)
    li.linea([(x, y + grueso) for x, y in (en(cuello, u * 0.032), en(largo, u * 0.084))], g, (255, 40, 205, 0), 0.9)          # el magenta, solo de acento
    w, h = u * 0.034, u * 0.017
    li.poli(bloque(tx - w, ty - h, tx + w, ty + h * 1.5), (196, 206, 245, 0), color2=(70, 74, 130, 0))
    luz = (330, 150, 50, 0) if caliente else (130, 170, 330, 0)
    li.halo(tx, ty + h * 1.7, u * (0.17 if caliente else 0.1), luz, 0.9, 1.3)
    li.poli(bloque(tx - w * 0.75, ty + h * 0.9, tx + w * 0.75, ty + h * 2.1), (345, 300, 230, 0) if caliente else (230, 245, 345, 0))


# ---------------------------------------------------------------- capas de la escena, ya pasadas a letras

class Capa:
    """Una versión de la escena, con lo que hace falta para pasar de una a otra."""

    def __init__(self, m: Medidas, sectores: list[str], torres: list[dict[str, Any]], rota: bool = False) -> None:
        self.m, self.sectores, self.torres = m, sectores, {t["clave"] + 2: t for t in torres}
        self.li, dueno = capa(m, sectores, torres, rota)
        dic = celdas(self.li, m, LUZ["calma"], None, m.puntos)
        self.z = [dic[y, x] for y in range(m.filas) for x in range(m.cols)]
        self.duenos = [max(dueno[2 * y][2 * x:2 * x + 2] + dueno[2 * y + 1][2 * x:2 * x + 2]) for y in range(m.filas) for x in range(m.cols)]
        self.suelo = [min(dueno[2 * y][2 * x:2 * x + 2] + dueno[2 * y + 1][2 * x:2 * x + 2]) == 1 == self.duenos[y * m.cols + x] for y in range(m.filas) for x in range(m.cols)]
        self.poses: dict[Any, dict[int, Celda]] = {}

    def brazo(self, pose: tuple[str, float]) -> dict[int, Celda]:
        """Los casilleros que cambian cuando el brazo está ahí."""
        if pose not in self.poses:
            self.poses[pose] = con_brazo(self.li, self.m, self.sectores, pose, self.z)
        return self.poses[pose]

    def con(self, pose: tuple[str, float]) -> list[Celda]:
        z = self.z[:]
        for i, q in self.brazo(pose).items():
            z[i] = q
        return z


def zona_brazo(m: Medidas, sectores: list[str], pose: tuple[str, float]) -> list[int]:
    (tx, ty), (_, hy) = punta(m, sectores, pose)
    u = m.he * 0.2
    return [int(tx - u * 1.3), int((min(ty, hy) - u * 0.6) / 2), m.cols, int((m.hy + m.he * 0.85 if pose[0] == "haz" else max(ty, hy) + u) / 2) + 1]


def con_brazo(li: Lienzo, m: Medidas, sectores: list[str], pose: tuple[str, float], antes: list[Celda]) -> dict[int, Celda]:
    zona = zona_brazo(m, sectores, pose)
    a, b = max(0, zona[1] * 2), zona[3] * 2
    otro = Lienzo(li.an, li.al, [f[:] if a <= y < b else f for y, f in enumerate(li.filas)])
    brazo(otro, m, sectores, pose)
    return {y * m.cols + x: q for (y, x), q in celdas(otro, m, LUZ["calma"], zona, m.puntos).items() if q != antes[y * m.cols + x]}


def subida(m: Medidas, c: Capa) -> list[float]:
    """En qué momento, de 0 a 1, aparece cada casillero: la ciudad crece desde el suelo, dando la vuelta al plato."""
    vuelta, salida = lambda a: (a - FRENTE + 0.9) / math.tau % 1, []
    for i, d in enumerate(c.duenos):
        y, x = divmod(i, m.cols)
        if d > 1:
            t = c.torres[d]
            base = m.polar(t["r"], t["a"])[1]
            tope = m.polar(t["r"], t["a"], t["alto"] * m.k)[1]
            salida.append(0.72 * vuelta(t["a"]) + 0.27 * min(1.0, max(0.0, (base - 2 * y) / (base - tope))))
        else:
            q = m.plano[2 * y][2 * x][0]
            salida.append(0.72 * vuelta(q[1]) + 0.06 if q and q[0] < 1.1 else 0.55)
    for i, d in enumerate(c.duenos):          # el filo de una torre se pasa al casillero de al lado: que no aparezca antes que ella
        cerca = [salida[j] for j in (i - 1, i + 1, i + m.cols) if d < 2 and 0 <= j < len(salida) and c.duenos[j] > 1]
        salida[i] = max(salida[i], *cerca) if cerca else salida[i]
    return salida


def rotura(m: Medidas, entera: Capa, rota: Capa) -> list[float | None]:
    """En qué momento del raspón cae cada casillero, a partir de donde toca la cabeza. None en lo que sigue en pie."""
    medio, arco = frente(entera.sectores)
    toca, arco = medio + min(arco, ABANICO) / 2, min(arco, math.pi)
    salida: list[float | None] = []
    for i, (d, e) in enumerate(zip(entera.duenos, rota.duenos)):
        y, x = divmod(i, m.cols)
        t, q = entera.torres.get(e) or entera.torres.get(d), m.plano[2 * y][2 * x][0]
        if t and t["e"] == "solo":
            a, alto = t["a"], (m.polar(t["r"], t["a"])[1] - 2 * y) / m.he
        elif not t and q and q[0] < 1.05 and estado_en(entera.sectores, q[1])[0] == "solo":
            a, alto = q[1], 0.0
        else:
            salida.append(None)
            continue
        salida.append(min(0.98, max(0.0, abs((toca - a + math.pi) % math.tau - math.pi) / arco * 0.8 + 0.25 * alto)))
    return salida


def giro(m: Medidas) -> list[list[tuple[int, int, int]]]:
    """La luz que da vueltas con el plato: rayos curvos, marcas en las pistas y los tornillos del centro. Por cuadro: (casillero, luz de arriba, luz de abajo)."""
    alto = 0.05 * m.k
    tapa = cobertura([[m.polar(0.145, math.tau * n / 40, alto) for n in range(40)]], m.cols * 2, m.alto)
    marcas = [(r, w, n * 0.37 % 1, 0.1 + 0.16 * (n * 0.61 % 1)) for n, (r, w, b) in enumerate(PISTAS) if b > 0.55]
    puntos = []
    for i in range(m.cols * (m.vista // 2)):
        y, x = divmod(i, m.cols)
        lados = []
        for j in (0, 1):
            cubre = tapa.get(2 * y + j)
            if cubre and 0 <= 2 * x - cubre[0] < len(cubre[1]) and cubre[1][2 * x - cubre[0]] > 0.5:
                z = (m.ojo - alto) * m.f / (2 * y + j + 0.5 - m.hy)
                px, pz = (x + 0.5 - m.cx) * z / m.f, z - CENTRO
                lados.append((-math.hypot(px, pz), math.atan2(-pz, px), 0.0, 0.0))
            else:
                q = m.plano[2 * y + j][2 * x + 1]
                q = q[0] and q[1] and [(a + b) / 2 for a, b in zip(q[0], q[1])]
                lados.append((q[0], q[1], q[3], 1 - 0.4 * min(1.0, max(0.0, (q[2] - 1.4) / 2))) if q and 0.2 < q[0] < 1 else None)
        if lados[0] or lados[1]:
            puntos.append((i, lados))
    cuadros = []
    for k in range(PASOS):
        cuadro, fase = [], k / PASOS
        for i, lados in puntos:
            v = [0, 0]
            for j, q in enumerate(lados):
                if not q:
                    continue
                r, a, paso, lejos = q
                if r < 0:          # un tornillo
                    u = (a / GIRO * 2 - fase * 2) % 1
                    v[j] = 5 * (-0.135 < r < -0.075 and (u < 0.22 or u > 0.78))
                    continue
                u = (a / GIRO - fase + 0.3 * r) % 1
                luz = 0.8 * (1 - u / 0.1) if u < 0.1 else 0.0
                for p, w, desde, largo in marcas:
                    if abs(r - p) < w + paso * 0.6 and (u - desde) % 1 < largo:
                        luz = max(luz, 0.95)
                v[j] = int(luz * lejos * 4 + 0.5)
            if v[0] or v[1]:
                cuadro.append((i, *v))
        cuadros.append(cuadro)
    return cuadros


def dibujar_palabra(li: Lienzo, m: Medidas, i: dict[str, Any]) -> list[int]:
    """La respuesta, con cara, costado y luz propia. Devuelve la parte de la pantalla que ocupa."""
    partes, ancho, abajo, renglon = m.palabra(i)
    li.oscurecer(m.margen, partes[0][1] - partes[0][2], m.margen + ancho, abajo, 0.3, partes[0][2] * 0.3)
    costado, alto = [], partes[0][2]
    for polis, _, suyo in partes:
        fondo = max(1.0, suyo * 0.115)
        pasos = max(2, round(fondo * 2))
        costado += [[(px + fondo * 0.8 * n / pasos, py + fondo * n / pasos) for px, py in p] for n in range(1, pasos + 1) for p in polis]
    cara, lado = cobertura([p for polis, _, _ in partes for p in polis], li.an, li.al), cobertura(costado, li.an, li.al)
    mascara = [[0.0] * m.cols for _ in range(li.al)]
    for y, (x0, c) in cara.items():
        for x, q in enumerate(c, x0):
            mascara[y][x >> 1] += q / 2
    cerca, amplio = desenfocar(mascara, 1), desenfocar(mascara, max(2, round(alto * 0.16)))
    for y, fila in enumerate(li.filas):
        a, b = cerca[y], amplio[y]
        if m.puntos and max(b) > 0.004:
            li.filas[y] = [(p[0], p[1], p[2], p[3] + a[x >> 1] * 95 + b[x >> 1] * 120) if b[x >> 1] > 0.003 else p for x, p in enumerate(fila)]
    li.tapar(lado, (22, 3, 14, 84) if m.puntos else (0, 0, 0, 0), color2=(6, 0, 6, 46) if m.puntos else None)          # con 16 colores el costado cierra las letras: va negro
    for n, (polis, base, suyo) in enumerate(partes):          # el nombre de la cosa, más claro que el número
        li.tapar(cobertura(polis, li.an, li.al), (300, 296, 300, 10), color2=(170, 150, 155, 130) if n else (20, 4, 10, 268), rango=(base - suyo * 0.95, suyo * 0.9))
    base = partes[0][1]
    borde = alto * 0.4 + 2
    return [0, max(0, int((base - alto * 1.1 - borde) / 2)), min(m.cols, int(m.margen + ancho + borde) + 2), min(m.filas, renglon + int(borde / 2) + 1)]


ALTO, FINAL = ("alto", 0.0), ("raspa", 1.0)
MITAD = 20_000          # con cuántos archivos vistos una etapa va por la mitad: el total no se sabe hasta el final
ETAPAS = {"mirando": (0.0, 0.6), "proyectos": (0.6, 0.7), "copias": (0.7, 0.98)}          # qué parte de la ciudad levanta cada una


def partir(texto: str, ancho: int) -> list[str]:
    return textwrap.wrap(limpiar(texto), ancho, break_on_hyphens=False)


def corto(texto: str, ancho: int) -> str:
    texto = limpiar(texto)
    return texto if len(texto) <= ancho else texto[:max(0, ancho - 1)] + "…"


class Consola:
    def __init__(self, p: Any, e: Any) -> None:
        self.p, self.e, self.azar, self.paso = p, e, random.Random(4), 0.0
        self.disco: dict[str, Any] | None = None          # el elegido: se guarda entero, porque la lista cambia con cada búsqueda y puede desaparecer de ahí
        self.fase = "elegir"          # después, busca, choque (si se pierde algo) y final
        self.olvidar()
        self.medir()
        self.leer()

    # la búsqueda

    def olvidar(self) -> None:
        self.i: dict[str, Any] | None = None          # la respuesta en palabras
        self.r: dict[str, Any] | None = None          # la respuesta en dibujo: sectores y torres
        self.falla: Exception | None = None
        self.arriba, self.lineas = 0, None          # type: ignore[var-annotated]
        self.subio, self.toma, self.marca = 0.0, 0.0, ("mirando", 0)          # cuánta ciudad se levantó, cuándo empezó a tomar color, y en qué cuenta empezó la etapa

    def leer(self) -> None:
        self.olvidar()
        self.tarea: Tarea | None = Tarea(self.e.leer)
        self.pasar("elegir")

    def mirar(self) -> None:
        self.olvidar()
        if not self.chica:          # los dibujos de respuestas viejas no se juntan
            for k in list(self.m.capas):          # en el mismo diccionario, que otro hilo puede estar llenando
                if not isinstance(k, str):
                    self.m.capas.pop(k)
            self.m.finales.clear()
        self.e.vistos, self.e.fase = 0, "mirando"          # hasta que arranque el hilo, quedaría la cuenta de la vez anterior
        id_, nombre = self.disco["id"], self.disco["nombre"]  # type: ignore[index]
        self.e.crudos.pop(id_, None)          # si ahora falla, la respuesta de antes ya no vale

        def buscar() -> None:
            try:
                self.e.mirar(id_)
            except StopIteration:          # lo desconectaron: ya no está entre los discos
                raise ValueError("sin_disco", nombre, ", ".join(d["nombre"] for d in self.e.propios())) from None
        self.tarea = Tarea(buscar)
        self.pasar("busca")

    def recibir(self) -> None:
        """Terminó de leer los discos o de mirar uno."""
        tarea, self.tarea, discos = self.tarea, None, self.e.propios()
        self.falla = tarea.falla  # type: ignore[union-attr]
        self.disco = next((d for d in discos if self.disco and d["id"] == self.disco["id"]), self.disco or next(iter(discos), None))
        if self.falla or self.fase == "busca":
            self.armar()
            self.resolver()
        if self.falla and self.fase == "elegir":
            self.pasar("final")

    def otro(self, cuanto: int) -> None:
        """Pasa a otro disco. Si ya se miró, muestra lo que se encontró."""
        discos = self.e.propios()
        n = next((n for n, d in enumerate(discos) if d["id"] == self.disco["id"]), 0)  # type: ignore[index]
        self.disco = discos[(n + cuanto) % len(discos)]
        self.olvidar()
        if self.disco["id"] in self.e.crudos:
            self.armar()
            self.resolver()
            self.pasar("final")
        elif self.fase != "elegir":
            self.pasar("elegir")
        if self.chica:          # que el elegido quede a la vista
            self.arriba = discos.index(self.disco) if self.fase == "elegir" else 0

    @property
    def hay_otros(self) -> bool:
        return any(d["id"] != self.disco["id"] for d in self.e.propios()) if self.disco else False

    def armar(self) -> None:
        """Pone en palabras lo que se encontró."""
        t, self.lineas = self.e.t, None
        u, nombre = t["ui"], limpiar(self.disco["nombre"]) if self.disco else ""
        antes = u["si"].format(nombre) if self.disco else u["cual"]
        if self.falla:
            frase = textos.decir(t, self.falla).removeprefix(t["error"].format(""))          # «No se pudo» ya se lee en grande
            self.i = {"tipo": "fallo", "nombre": nombre, "antes": antes, "palabra": t["fallo"], "que": "", "frase": frase, "informe": None}
            return
        i = self.e.informe(self.disco["id"])  # type: ignore[index]
        a = i["respuesta"]
        self.i = {**a, "nombre": nombre, "antes": f"{antes}, {u['perdes'].lower()}" if a["tipo"] in ("pierde", "nada") else antes, "frase": " ".join(filter(None, [*a["frases"], a["total"]])), "informe": i}

    def resolver(self) -> None:
        """Lo que hay que dibujar, que no depende del idioma."""
        crudo = {"disco": [], "carpetas": [], "proyectos": []} if self.i["tipo"] in ("vacio", "fallo") else self.e.crudos[self.disco["id"]]  # type: ignore[index]
        carpetas = [(c["ruta"], c["bytes"]) for c in crudo["carpetas"]] or [(x["ruta"], 0) for x in crudo["proyectos"] if x["estado"] == "solo"]          # si solo se pierden proyectos, son ellos las torres
        carpetas = sorted(carpetas, key=lambda c: -c[1])[:5]
        self.r = {"sectores": crudo["disco"], "torres": ciudad(crudo["disco"], carpetas) if crudo["disco"] else [], "clave": (tuple(crudo["disco"]), tuple(carpetas))}
        if not self.chica and "neutra" in self.m.capas:          # si no, la dibuja «preparar»
            threading.Thread(target=self.pre_final, args=(self.m, self.r), daemon=True).start()

    def idioma(self) -> None:
        """Pasa al otro idioma sin buscar de nuevo ni repetir la animación."""
        self.e.t = textos.TEXTOS["en" if self.e.t is textos.TEXTOS["es"] else "es"]
        if self.i:
            self.armar()
            if not self.chica:
                self.terminar(self.m, self.i, self.r)  # type: ignore[arg-type]

    # tamaños y dibujos ya hechos

    def medir(self, cambio: bool = False) -> None:
        self.cols, self.filas = self.p.tamano()
        self.n, self.chica = self.cols * self.filas, self.cols < 60 or self.filas < 18
        self.lineas: list[Any] | None = None
        self.chispas: list[list[float]] = []
        self.brasas: list[list[float]] = []
        self.orden, self.fondo = [0.0] * self.n, [VACIA] * self.n
        self.sube = max(SUBE, self.n / 5000)          # en una terminal grande, lo que tarda en llegar
        if not self.chica:
            self.m = Medidas(self.cols, self.filas, self.p.colores != 16)
            threading.Thread(target=self.preparar, args=(self.m, cambio), daemon=True).start()

    def preparar(self, m: Medidas, cambio: bool) -> None:
        if cambio:          # mientras arrastran la ventana no se dibuja cada tamaño
            time.sleep(0.12)
        for hacer in (lambda: m.capas.update(vacio=Capa(m, [], [])), lambda: m.capas.update(giro=giro(m)), lambda: self.pre_neutra(m), lambda: self.r and self.pre_final(m, self.r)):
            if m is not self.m:
                return
            hacer()

    def pre_neutra(self, m: Medidas) -> None:
        c = Capa(m, [], ciudad([], []))
        m.capas["neutra"] = c, subida(m, c)

    def pre_final(self, m: Medidas, r: dict[str, Any]) -> None:
        """Las capas de una respuesta. Llega acá apenas termina la búsqueda, mientras la ciudad sigue girando."""
        if r["clave"] not in m.capas:
            if not r["sectores"]:
                capas: Any = m.capas["vacio"], None, None, None
            else:
                entera = Capa(m, r["sectores"], r["torres"])
                rota = Capa(m, r["sectores"], r["torres"], True) if "solo" in r["sectores"] else None
                capas = entera, subida(m, entera), rota, rotura(m, entera, rota) if rota else None
                for n in range(RASPADAS if rota and self.fase == "busca" else 0):
                    entera.brazo(("raspa", n / (RASPADAS - 1)))
                    rota.brazo(("raspa", n / (RASPADAS - 1)))  # type: ignore[union-attr]
            m.capas[r["clave"]] = capas
        i = self.i
        if i and self.r is r:
            self.terminar(m, i, r)

    def tinte(self, tipo: str) -> Color:
        return LUZ[tipo] if self.p.colores != 16 else {"nada": (0.1, 1.0, 1.0), "duda": (1.0, 0.95, 0.05), "fallo": (1.0, 0.95, 0.05), "pierde": (1.0, 0.1, 0.1)}.get(tipo, (0.6, 0.6, 1.0))

    def terminar(self, m: Medidas, i: dict[str, Any], r: dict[str, Any]) -> None:
        """La pantalla quieta de la respuesta: la escena, el brazo y la palabra gigante."""
        clave, capas = (r["clave"], i["palabra"], i["que"]), m.capas.get(r["clave"])
        if clave in m.finales or not capas:
            return
        entera, _, rota, _ = capas
        c, pose = (rota, FINAL) if rota else (entera, ALTO)
        z, li = c.con(pose), c.li.copia()
        brazo(li, m, c.sectores, pose)
        antes = [f[:] for f in li.filas]
        zona = dibujar_palabra(li, m, i)
        for (y, x), q in celdas(li, m, self.tinte(i["tipo"]), zona, m.puntos).items():
            if any(li.filas[2 * y + j][2 * x + k] != antes[2 * y + j][2 * x + k] for j in (0, 1) for k in (0, 1)):
                z[y * m.cols + x] = q
        m.finales[clave] = z, [s and z[n] is c.z[n] for n, s in enumerate(c.suelo)], c

    def lista_final(self, capas: bool = False) -> bool:
        if self.chica:
            return True
        return bool(self.r and self.i) and self.r["clave"] in self.m.capas and (capas or (self.r["clave"], self.i["palabra"], self.i["que"]) in self.m.finales)  # type: ignore[index]

    def ordenar(self, x: float, y: float) -> None:
        """La luz avanza desde un punto; los bordes, desparejos."""
        r = random.Random(1)
        self.orden = [math.hypot(i % self.cols - x, (i // self.cols - y) * 2) + r.random() * 6 for i in range(self.n)]

    # el paso del tiempo

    def pasar(self, fase: str) -> None:
        self.fase, self.desde = fase, time.monotonic()
        if self.chica:
            return
        m = self.m
        if fase == "final" and self.r["sectores"]:  # type: ignore[index]
            (x, y), _ = punta(m, self.r["sectores"], FINAL)  # type: ignore[index]
            self.ordenar(*((x, y / 2) if "solo" in self.r["sectores"] else (m.cx, m.hy / 2 + m.he / 4)))  # type: ignore[index]
            _, ancho, _, renglon = m.palabra(self.i)  # type: ignore[arg-type]
            for i in range(self.n):
                y, x = divmod(i, self.cols)
                if y < renglon and x < m.margen + ancho + 2:          # primero la palabra
                    self.orden[i] = self.orden[i] * 0.2 - 60
        elif fase == "choque":
            (x, y), (hx, hy) = punta(m, self.r["sectores"], ("raspa", 0.0))  # type: ignore[index]
            for i in range(self.n):          # la luz sale de todo el brazo: así tapa enseguida al que se vio caer
                a, b = i % self.cols - x, i // self.cols * 2 - y
                q = min(1.0, max(0.0, (a * (hx - x) + b * (hy - y)) / ((hx - x) ** 2 + (hy - y) ** 2)))
                self.orden[i] = math.hypot(a - q * (hx - x), b - q * (hy - y)) + self.azar.random() * 9
        else:
            self.ordenar(m.cx, m.hy / 2 + m.he / 4)

    def avanzar(self, dt: float) -> None:
        """Arma el fondo de este momento: qué capa se ve, dónde está el brazo y cuánto giró el plato."""
        if self.tarea and self.tarea.lista:
            self.recibir()
        t = time.monotonic() - self.desde
        if self.chica:
            if self.fase == "choque" or self.fase == "busca" and self.i:
                self.fase, self.arriba = "final", 0
            return
        m, capas = self.m, self.m.capas
        self.vuelta, self.suelo, self.tiñe = 0.0, None, None          # type: ignore[var-annotated]
        if "neutra" not in capas and not (self.fase == "elegir" and "vacio" in capas):
            self.fondo = capas["vacio"].con(ALTO) if "vacio" in capas else [VACIA] * self.n          # recién cambió el tamaño: el plato, hasta que esté la ciudad
            return
        vacio = capas["vacio"]
        if self.fase == "elegir":
            self.fondo, self.suelo, self.vuelta = vacio.con(ALTO), vacio.suelo, 0.6
        elif self.fase == "busca":
            self.buscar(t, dt, vacio)
        elif self.fase == "choque" and self.lista_final(True):
            self.chocar(t)
        elif self.fase == "final" and self.lista_final():
            self.fondo, self.suelo, c = m.finales[self.r["clave"], self.i["palabra"], self.i["que"]]  # type: ignore[index]
            self.tiñe = c.sectores
            self.fondo, self.vuelta = self.fondo[:], 0.22 if self.i["tipo"] == "pierde" else 0.8  # type: ignore[index]
        else:          # cambió el tamaño, o el disco ya se había mirado: todavía se está dibujando
            self.fondo = vacio.con(ALTO)

    def construido(self) -> float:
        """Cuánta ciudad corresponde a lo que se lleva visto, de 0 a 1."""
        if self.e.fase != self.marca[0]:
            self.marca = self.e.fase, self.e.vistos
        (desde, hasta), n = ETAPAS[self.marca[0]], self.e.vistos - self.marca[1]
        return desde + (hasta - desde) * n / (n + MITAD)

    def buscar(self, t: float, dt: float, vacio: Capa) -> None:
        m, (neutra, sube) = self.m, self.m.capas["neutra"]
        lista = self.i and self.lista_final()
        if lista and not self.r["sectores"] and t > BUSCA * 0.7:  # type: ignore[index]
            self.pasar("final")
            return
        meta = 1.05 if lista and self.r["sectores"] else self.construido()  # type: ignore[index]
        self.subio = max(self.subio, min(meta, self.subio + dt * 0.5)) if t > 0.2 else 0.0          # sin saltos, aunque la cuenta los dé
        if lista and not self.toma and self.subio >= 1.05 and t > BUSCA - SUBE:
            self.toma = t
        va = abs(((self.toma or t) * 0.42 + 1) % 2 - 1)          # la cabeza va y viene, y se frena cuando ya encontró
        pose = ("haz", round(va * (RONDA - 1)) / (RONDA - 1)) if t > 0.5 else ALTO
        self.vuelta = 0.0 if self.toma else min(2.2, 0.6 + t * 1.2)
        a, b, u, p = vacio, neutra, sube, self.subio
        if lista and self.toma:
            a, (b, u, rota, _), p = neutra, m.capas[self.r["clave"]], (t - self.toma) / self.sube  # type: ignore[index]
            if p > 1 + QUIETA / self.sube:
                self.pasar("choque" if rota else "final")
        x, y = a.con(pose), b.con(pose)
        self.fondo = [g if p >= w else f for f, g, w in zip(x, y, u)]
        self.suelo = [g if p >= w else f for f, g, w in zip(a.suelo, b.suelo, u)]
        self.tiñe = b.sectores
        if p < 1.02:          # el borde que sube va encendido
            for n, w in enumerate(u):
                if p - 0.03 < w <= p and b.duenos[n] > 1 and n not in b.brazo(pose):
                    c, f, g, k = self.fondo[n]
                    d = m.sombra.filas[n // self.cols * 2][n % self.cols * 2][0]
                    self.fondo[n] = (c, *(tuple(min(255, int(v * 1.5 + 46 * d)) & ~3 for v in q) for q in (f, g)), k)

    def chocar(self, t: float) -> None:
        """A oscuras cae la cabeza. Con el golpe vuelve la luz, desde donde tocó: las torres de esa zona se parten a su paso y las demás siguen en pie."""
        m, (entera, _, rota, cuando) = self.m, self.m.capas[self.r["clave"]]  # type: ignore[index]
        if t < APAGON + CAE:
            self.fondo = [VACIA] * self.n
            q = max(0.0, (t - APAGON) / CAE)
            negro = Lienzo(m.cols * 2, m.alto)
            for i, c in con_brazo(negro, m, entera.sectores, ("cae", q * q), self.fondo).items():
                self.fondo[i] = c
            return
        q = min(1.0, max(0.0, (t - APAGON - CAE - TOCA) / RASPA))
        pose = "raspa", round(q * (RASPADAS - 1)) / (RASPADAS - 1)
        self.fondo = [b if u is not None and q > u else a for a, b, u in zip(entera.z, rota.z, cuando)]
        for i, c in (rota.brazo(pose) if q > 0.5 else entera.brazo(pose)).items():
            self.fondo[i] = c
        (x, y), _ = punta(m, entera.sectores, pose)
        for _ in range(5 if q < 0.95 else 0):
            self.saltar(x, y, 1.0)
        for i in self.azar.sample(range(self.n), self.n // 60):          # donde se está partiendo, saltan pedazos
            u = cuando[i]
            if u is not None and q - 0.12 < u < q and rota.duenos[i] > 1:
                self.saltar(i % self.cols, i // self.cols * 2, 0.6)
        if t > APAGON + CAE + TOCA + RASPA + 0.1:
            self.pasar("final")

    # lo que se mueve por encima

    def saltar(self, x: float, y: float, fuerza: float) -> None:
        r = self.azar
        if len(self.chispas) < 70:
            self.chispas.append([x, y, r.uniform(-34, 30) * fuerza, -r.uniform(10, 48) * fuerza, r.uniform(0.3, 0.9)])

    def girar(self, z: list[Celda], tope: int) -> None:
        """La luz pegada al plato, corrida a donde va ahora."""
        if not self.suelo or "giro" not in self.m.capas:
            return
        tinte = [tuple(c * 0.15 for c in ZONA[e]) for e in ("", "solo", "duda", "copia")]
        zonas, limite = self.zonas(), tope * self.cols
        for i, a, b in self.m.capas["giro"][int(self.paso) % PASOS]:
            if i < limite and self.suelo[i] and z[i][3] is False:
                c, f, g, _ = z[i]
                s, d = tinte[zonas[i]], self.m.sombra.filas[i // self.cols * 2][i % self.cols * 2][0]
                if c not in "▀ ":
                    a = b = max(a, b)
                f, g = (tuple(min(255, int(p + (q + 8) * v * d)) & ~7 for p, q in zip(k, s)) if v else k for k, v in ((f, a), (g, b)))
                z[i] = ("▀" if c == " " else c, f, g, False)

    def zonas(self) -> list[int]:
        """De qué zona es cada casillero del plato."""
        clave = "zonas", tuple(self.tiñe or ())
        if clave not in self.m.capas:
            self.m.capas[clave] = [("", "solo", "duda", "copia").index(estado_en(self.tiñe or [], q[1])[0]) if (q := self.m.plano[i // self.cols * 2][i % self.cols * 2][0]) else 0 for i in range(self.n)]
        return self.m.capas[clave]

    def animar(self, z: list[Celda], tope: int, dt: float) -> None:
        m, r = self.m, self.azar
        self.paso += self.vuelta * dt * 9
        self.girar(z, tope)
        if self.fase == "final" and self.i["tipo"] == "pierde" and self.lista_final():  # type: ignore[index]
            c = m.capas[self.r["clave"]][2]  # type: ignore[index]
            desde, hasta = self.cols * int(m.hy / 2 + 1), tope * self.cols
            for _ in range(self.n // 240 if hasta > desde else 0):          # las brasas laten
                i = r.randrange(desde, hasta)
                t = c.torres.get(c.duenos[i])
                if t and t["e"] == "solo" and z[i][3] is False:
                    k = r.choice((0.7, 1.3))
                    z[i] = (z[i][0], *(tuple(min(255, int(v * k)) & ~3 for v in q) for q in z[i][1:3]), False)
            if len(self.brasas) < 9 and r.random() < 0.2:
                t = r.choice([t for t in c.torres.values() if t["e"] == "solo"])
                x, y = m.polar(t["r"], t["a"], t["alto"] * 0.3 * m.k)
                self.brasas.append([x + r.uniform(-4, 4), y, r.uniform(-1, 1), -r.uniform(2, 5), r.uniform(2.0, 4.5)])
        else:
            self.brasas = []
        self.chispas = self.volar(z, self.chispas, tope, dt, 95, (255, 236, 200))
        self.brasas = self.volar(z, self.brasas, tope, dt, 0, (255, 140, 60))

    def volar(self, z: list[Celda], puntos: list[list[float]], tope: int, dt: float, pesa: float, color: Color) -> list[list[float]]:
        vivas = []
        for x, y, vx, vy, vida in puntos:
            x, y, vy, vida = x + vx * dt, y + vy * dt, vy + pesa * dt, vida - dt
            if vida > 0 and 0 <= x < self.cols and 0 <= y < self.m.alto - 2:
                vivas.append([x, y, vx, vy, vida])
                i = int(y) // 2 * self.cols + int(x)
                c, _, b, f = z[i]
                if y // 2 < tope and f is False and c in CUARTOS and z[i - 1][3] is False:          # pegada a una letra, parece un error
                    z[i] = ("▘▝▖▗"[int(x * 2) % 2 + 2 * (int(y) % 2)], color if vida > 0.3 else (255, 120, 60), b, False)
        return vivas

    # los textos

    def escribir(self, z: list[Celda], y: int, x: int, texto: str, color: Color, fuerte: bool = False, fondo: Color | bool | None = None) -> int:
        for c in limpiar(texto):
            if 0 <= y < self.filas and 0 <= x < self.cols:
                _, a, b, _ = z[y * self.cols + x]
                f = b if fondo is True else fondo or tuple(min(40, int((p + q) * 0.3)) & ~7 for p, q in zip(a, b))
                z[y * self.cols + x] = (c, color, f, int(fuerte))          # 0 y 1 en los textos, False en el dibujo: así salen primero
            x += 1
        return x

    @property
    def tipo(self) -> str:
        return self.i["tipo"] if self.i and self.fase == "final" else "calma"

    @property
    def color(self) -> Color:
        luz = LUZ[self.tipo]
        if self.p.colores == 16:
            return {"pierde": (255, 85, 85), "nada": (0, 195, 195), "duda": (200, 130, 0), "fallo": (200, 130, 0)}.get(self.tipo, (195, 195, 195))
        return tuple(min(255, int(74 + 181 * c)) for c in luz)

    @property
    def sobre(self) -> Color:
        """La letra que se lee encima de ese color: con 16 colores, el rojo y el ámbar de fondo son oscuros."""
        return TINTA if self.p.colores == 16 and self.tipo in ("pierde", "duda", "fallo") else NEGRO

    def informe(self, ancho: int) -> list[list[tuple]]:
        """Los renglones del informe: listas de (columna, texto, color, fuerte)."""
        u, i, C, salida = self.e.t["ui"], self.i["informe"], self.color, []          # type: ignore[index, var-annotated]
        doble = ancho >= 88
        columna = 39 if doble else 2

        def tramo(titulo: str, color: Color, *partes: list[tuple[str, Color, bool]]) -> None:
            renglones: list[list[tuple]] = []
            x, cabe = (columna, ancho - columna - 4) if titulo else (0, ancho)
            cabe = min(96, cabe)
            for n, parte in enumerate(partes):
                renglones += [[]] * bool(n)
                for texto, tinta, fuerte in parte:
                    renglones += [[(x, q, tinta, fuerte)] for q in partir(texto, cabe)]
            izq = partir(titulo, columna - 4) if doble and titulo else []
            renglones += [[]] * (len(izq) - len(renglones))
            if titulo:
                renglones = [[(x - 2, "█" if n else "▙", color, None), *q] for n, q in enumerate(renglones)]
            for n, q in enumerate(izq):
                renglones[n].append((0, q, color, True))
            arriba, abajo = ([[(x - 2, c, color, None)] if titulo else []] for c in "▄▀")
            salida.extend([*(arriba if doble else [[], [(0, titulo, color, True)]] if titulo else []), *renglones, *abajo])
        if i and i["hay"]:
            todas = self.cuentas(999)
            salida += [self.cuentas(ancho)] if self.cuentas(ancho) else [[(0, *q[1:]), (2, *r[1:])] for q, r in zip(todas[::2], todas[1::2])]          # si no entran a lo ancho, una debajo de la otra
        if i and i["carpetas"]:
            sobran = len(i["carpetas"]) - MUESTRA
            tramo(u["carpetas"], C, *[[(q["ruta"], TINTA, True), (f"{q['que']} · {q['tam']}", GRIS, False)] for q in i["carpetas"][:MUESTRA]], *([[(u["mas"].format(textos.numero(self.e.t, sobran)), CIAN, True)]] if sobran > 0 else []), [(u["consejo"], AMBAR, True)])
        if i and i["proyectos"]:
            tramo(u["repos"], C, *[[(q["ruta"], TINTA, True), (q["que"], C if q["estado"] == "solo" else AMBAR, False)] for q in i["proyectos"]])
        if i and i["salvo"]:
            tramo(u["salvo"], CIAN, [(f"{q['n']:>7}  {q['donde']}", TINTA, False) for q in i["salvo"]])
        if i:
            tramo(u["avisos"], AMBAR, *[[(q, TINTA, False)] for q in i["avisos"]])
        tramo("", GRIS, *[[(q, GRIS, False)] for q in (u["solo_lee"], u["hecho"])])
        return salida

    def cuentas(self, ancho: int) -> list[tuple]:
        """Qué quiere decir cada color, con sus números."""
        x, salida = 0, []
        for k in ("solo", "duda", "copia"):
            texto = f"{self.i['informe']['estados'][k]} {self.e.t['ui'][k].lower()}"  # type: ignore[index]
            salida += [(x, "■ ", ZONA[k], False), (x + 2, texto, TINTA, False)]
            x += len(texto) + 5
        return salida if x - 3 <= ancho else []          # a medias, confunde

    def frase(self) -> list[str]:
        escrita = "" if len(self.m.palabra(self.i)[0]) > 1 else self.i["que"]  # type: ignore[arg-type, index]
        return [*partir(escrita, self.m.ancho), *partir(self.i["frase"], self.m.ancho)]  # type: ignore[index]

    @property
    def minimo(self) -> int:
        return 0 if self.chica else self.m.asoma

    @property
    def cabe(self) -> int:
        """Hasta dónde sube el informe."""
        return self.filas - 1 - (3 if self.filas < 30 else 4)

    def panel(self, z: list[Celda], y: int, ancho: int, renglones: list[tuple[str, Color, bool]], color: Color) -> int:
        """Una chapa con renglones, en la escena."""
        x = self.m.margen
        for n, parte in enumerate(["▄", *["█"] * len(renglones), "▀"]):
            self.chapa(z, y + n, x, parte if n != 1 else "▙", color, x + ancho)
        for n, (texto, tinta, fuerte) in enumerate(renglones):
            self.escribir(z, y + 1 + n, x + 2, corto(texto, ancho - 4), tinta, fuerte, True)
        return y + len(renglones) + 2

    def textos(self, z: list[Celda]) -> int:
        """Escribe todo y devuelve la primera fila que tapa el informe."""
        m, u, t = self.m, self.e.t["ui"], self.e.t
        y0, y1 = m.renglones
        apagado = self.fase == "choque"
        d = textos.disco(t, self.disco) if self.disco else {"nombre": "", "detalle": ""}
        x = self.escribir(z, y0, m.margen, "Headcrash", TINTA if not apagado else GRIS, True)
        self.escribir(z, y0, x + 2, d["detalle"] if self.fase != "elegir" else t["consola"]["hecho"], GRIS)
        ancho, largo, ahora = m.chapa, self.cols - 2 * m.margen, time.monotonic() - self.desde
        y, puntos = y1 + 2 if self.filas >= 30 else y1 + 1, "." * (int(ahora * 2) % 4)
        if self.fase == "elegir":
            discos, que = self.e.propios(), partir(u["txt1"], m.ancho)
            entran = max(1, (self.filas - 2 - m.asoma - y - len(que) - (self.filas >= 30)) // 4)
            puesto = next((n for n, q in enumerate(discos) if q["id"] == d.get("id")), 0)
            desde = max(0, min(puesto - entran // 2, len(discos) - entran))
            self.escribir(z, y1, m.margen, u["cual"] + (f"  {puesto + 1}/{len(discos)}" if len(discos) > entran else ""), TINTA, True)
            for n, q in enumerate(discos[desde:desde + entran], desde):
                q, tinta = textos.disco(t, q), TINTA if n == puesto else GRIS
                y = self.panel(z, y, ancho, [(q["nombre"], tinta, n == puesto), (q["detalle"], CIAN if n == puesto else GRIS, False)], (255, 70, 210) if n == puesto else (74, 78, 112))
            if self.tarea and ahora > 0.4:          # hay discos que tardan en contestar
                y = self.panel(z, y, ancho, [(u["mirando"] + puntos, CIAN, False)], (74, 78, 112))
            y += self.filas >= 30
            for q in [*que, "", *partir(u["solo_lee"], m.ancho)][:len(que) if m.asoma else None]:
                if y < self.filas - 2:
                    self.escribir(z, y, m.margen, q, TINTA)
                y += 1
        elif self.fase == "busca":
            self.escribir(z, y1, m.margen, u["cual"], TINTA, True)
            self.panel(z, y, ancho, [(d["nombre"], TINTA, True), (u[self.e.fase] + puntos, CIAN, False), (u["vistos"].format(textos.numero(t, self.e.vistos)), TINTA, True)], (255, 70, 210))
        tope = self.filas - 1
        if self.fase in ("elegir", "busca") and m.asoma:
            for n, q in enumerate(partir(u["solo_lee"], largo)[:m.asoma - 2]):
                self.escribir(z, self.filas - m.asoma + n + (m.asoma > 6), m.margen, q, GRIS)
        if self.fase == "final" and self.lista_final():
            i, renglon = self.i, m.palabra(self.i)[3]  # type: ignore[arg-type]
            sobra = len(i["antes"]) - largo  # type: ignore[index]
            antes = i["antes"].replace(i["nombre"], corto(i["nombre"], len(i["nombre"]) - sobra)) if sobra > 0 else i["antes"]  # type: ignore[index]
            self.escribir(z, y1, m.margen, antes, TINTA, True)
            for n, q in enumerate(self.frase()):
                self.escribir(z, renglon + n, m.margen, q, TINTA, True)
            self.placas(z, True)
            if not m.asoma and i["informe"] and i["informe"]["hay"]:  # type: ignore[index]
                for x, q, color, _ in self.cuentas(largo):
                    self.escribir(z, self.filas - 2, m.margen + x, q, color)
            tope = self.hoja(z, int(m.palabra(i)[2] / 2))  # type: ignore[arg-type]
        elif self.fase == "busca" and self.toma and self.lista_final() and ahora - self.toma > self.sube * 0.9:
            self.placas(z, False)
        self.pie(z, apagado)
        return tope

    def placas(self, z: list[Celda], rota: bool) -> None:
        """El nombre de las carpetas más pesadas, en su torre. No tapan la respuesta ni se tapan entre ellas."""
        m, puestas = self.m, []          # type: ignore[var-annotated]
        libre = m.renglones[1] + 7, m.margen + m.chapa + 1          # hasta qué renglón hay texto a la izquierda, y dónde termina
        if rota:
            frase = self.frase()
            _, ancho, _, renglon = m.palabra(self.i)  # type: ignore[arg-type]
            libre = renglon + len(frase), math.ceil(m.margen + max(ancho + 2, *(len(q) + 1 for q in frase or [""])))
        for t in self.r["torres"]:  # type: ignore[index]
            if not t["nombre"] or self.cols < 80 and t["clave"]:          # en una terminal angosta, solo la más pesada
                continue
            px, py = m.polar(t["r"], t["a"], t["alto"] * m.k * (0.17 if rota else 0.72))
            texto = corto(t["nombre"], 20)
            w = len(texto) + 2
            x, y = round(px - w / 2), int(py / 2)
            if y - 1 < libre[0] and x < libre[1]:
                x = libre[1]
                if x > self.cols - w - 1:          # al costado no entra: va abajo
                    y = libre[0] + 1
            x = max(m.margen, min(self.cols - w - 1, x))
            while any(abs(y - b) < 3 and x <= a + c and a <= x + w for a, b, c in puestas):
                y += 1
            if y > self.filas - 3:
                continue
            puestas.append((x, y, w))
            luz = FILO["solo"] if self.p.colores != 16 else (255, 90, 90)
            luz = tuple(min(255, int(c)) for c in luz)
            for j in range(w):
                for fila, letra in ((y - 1, "▄"), (y + 1, "▀")):
                    k = fila * self.cols + x + j
                    c, a, b, _ = z[k]
                    z[k] = (letra, luz, (b if c != "▀" else a) if letra == "▄" else (b if c in "▀ " else a), 0)
            self.escribir(z, y, x, f" {texto} ", (255, 240, 226), True, (44, 10, 14) if self.p.colores != 16 else NEGRO)

    def hoja(self, z: list[Celda], tapa: int) -> int:
        """El informe, una hoja que sube desde abajo tapando la escena."""
        margen = self.m.margen
        if self.lineas is None:
            self.lineas = self.informe(self.cols - 2 * margen - 1)
        self.arriba = max(self.minimo, min(self.arriba, len(self.lineas) + 3))
        alto = min(self.arriba, self.cabe)
        salta, y0 = max(0, self.arriba - self.cabe), self.filas - 1 - alto
        for y in range(y0, self.filas - 1):
            z[y * self.cols:(y + 1) * self.cols] = [(" ", NEGRO, NEGRO, 0)] * self.cols
            n = y - y0 - 1 + salta
            if y0 < y < self.filas - 2 and 0 <= n < len(self.lineas):          # el último renglón queda libre, para despegarse de las teclas
                for x, texto, color, fuerte in self.lineas[n]:
                    if fuerte is None:
                        self.chapa(z, y, margen + x, texto, color)
                    else:
                        self.escribir(z, y, margen + x, texto, color, fuerte, True)
        if alto:
            filo = tuple(int(c * 0.6) for c in self.color) if self.p.colores != 16 else self.color
            z[y0 * self.cols:(y0 + 1) * self.cols] = [("▀", filo, NEGRO, 0)] * self.cols
            if salta:
                for x in range(self.cols - 1 - margen, self.cols - margen):
                    self.escribir(z, y0 + 1 + int((alto - 3) * min(1.0, salta / max(1, len(self.lineas) + 3 - self.cabe))), x, "█", self.color, False, NEGRO)
        if y0 <= tapa:          # la palabra quedó tapada: que la respuesta siga a la vista
            texto = f" {self.i['palabra']} {self.i['que']}".rstrip() + " "  # type: ignore[index]
            self.escribir(z, self.m.renglones[0], self.cols - margen - len(texto), texto, self.sobre, True, self.color)
        return y0

    def chapa(self, z: list[Celda], y: int, x: int, parte: str, color: Color, fin: int = 0) -> None:
        """Un renglón de chapa: canto de color, fondo que se apaga hacia la derecha y la esquina de arriba cortada."""
        i, escena = y * self.cols, fin          # en la escena, lo que la chapa no tapa queda a la vista
        fin = fin or self.cols - self.m.margen - 2

        def atras(n: int) -> Color:
            return (z[n][1] if z[n][0] == "▀" and parte != "▀" else z[n][2]) if escena else NEGRO
        z[i + x] = (parte if parte in "▄▀" else "█", color, atras(i + x), 0)
        for j in range(x + 1, fin):
            q = min(1.0, (j - x) / (fin - x) * 1.25)
            c = tuple(int(p * 0.26 * (1 - q) + n * (0.4 + 0.6 * q)) & ~1 for p, n in zip(color, (11, 13, 42))) if self.p.colores != 16 else NEGRO
            falta = fin - j
            letra = parte if parte in "▄▀" else " "
            if parte == "▄" and falta <= 3:
                letra = "▖" if falta == 3 else ""
            elif parte == "▙" and falta <= 2:
                letra = "▙" if falta == 2 else "▖"
            z[i + j] = (" ", c, c, 0) if letra == " " else (letra, c, atras(i + j), 0) if letra else z[i + j] if escena else (" ", NEGRO, NEGRO, 0)

    def pie(self, z: list[Celda], oscuro: bool = False) -> None:
        y, x = self.filas - 1, self.m.margen if not self.chica else 0
        z[y * self.cols:] = [VACIA] * self.cols
        otro, mirar, mover, *teclas = self.e.t["consola"]["teclas"]
        otro, volver = [otro] * self.hay_otros, ("ENTER", self.e.t["consola"]["volver"])
        if self.fase == "elegir" and not self.tarea:
            teclas = [*otro, mirar if self.disco else volver, *teclas]
        elif self.fase == "final":
            teclas = [volver, mover, *otro, *teclas]

        def largo(aire: int) -> int:
            return x + sum(len(a) + len(b) + 3 + aire for a, b in teclas) - aire
        while len(teclas) > 1 and largo(1) > self.cols:          # si no entran todas, la de salir queda
            teclas = [q for n, q in enumerate(teclas) if n != min(2, len(teclas) - 2)]
        aire = 2 if largo(2) <= self.cols else 1
        for tecla, que in teclas:
            x = self.escribir(z, y, x, f" {tecla} ", self.sobre if tecla == "ENTER" else NEGRO, True, (126, 130, 158) if oscuro else self.color if tecla == "ENTER" else (190, 196, 224))
            x = self.escribir(z, y, x + 1, que, GRIS if not oscuro else (126, 130, 158), False, NEGRO) + aire

    def solo_texto(self, z: list[Celda]) -> None:
        """Una terminal muy chica: la respuesta, sin escena."""
        ancho, u, i, t = max(8, self.cols - 2), self.e.t["ui"], self.i, self.e.t

        def parrafo(q: str, color: Color, fuerte: bool) -> list[list[tuple]]:
            return [[(0, x, color, fuerte)] for x in partir(q, ancho)]
        self.escribir(z, 0, 1, "Headcrash", TINTA, True, NEGRO)
        if self.fase == "final" and i:
            self.lineas = self.lineas or self.informe(ancho - 1)
            lineas = [*parrafo(i["antes"], TINTA, True), [(0, f" {i['palabra']} {i['que']}".rstrip() + " ", self.sobre, True, self.color)], *parrafo(i["frase"], TINTA, True), [], *self.lineas]
        elif self.fase == "elegir":
            lineas = parrafo(u["cual"], TINTA, True)
            for q in self.e.propios():
                puesto = bool(self.disco) and q["id"] == self.disco["id"]
                lineas.append([(0, f" {corto(q['nombre'], ancho - 2)} ", NEGRO if puesto else GRIS, puesto, self.color if puesto else NEGRO)])
            lineas += [[], *parrafo(u["txt1"], TINTA, False), *parrafo(u["solo_lee"], GRIS, False)]
        else:
            lineas = [*parrafo(self.disco["nombre"], TINTA, True), *parrafo(u[self.e.fase], CIAN, False), *parrafo(u["vistos"].format(textos.numero(t, self.e.vistos)), TINTA, True)]
        alto = max(1, self.filas - 2)
        self.arriba = max(0, min(self.arriba, len(lineas) - alto))
        for n, linea in enumerate(lineas[self.arriba:self.arriba + alto]):
            for x, texto, color, fuerte, *fondo in linea:
                if fuerte is None:          # el canto de una chapa
                    if texto in "▄▀":
                        continue
                    texto, fuerte = "▌", False
                self.escribir(z, n + 1, 1 + x, texto, color, fuerte, fondo[0] if fondo else NEGRO)
        self.pie(z)

    # el bucle

    def tocar(self, k: str) -> bool:
        """Una tecla. Devuelve si hay que salir."""
        pagina = max(1, self.cabe - 2)
        quieta = self.fase in ("elegir", "final") and not self.tarea          # de a una búsqueda: dos a la vez se estorban
        if k in ("izq", "der") and quieta and self.hay_otros:
            self.otro(1 if k == "der" else -1)
        elif k == "enter" and quieta:
            self.mirar() if self.disco else self.leer()
        elif k == "e":
            self.idioma()
        elif k == "repintar":
            self.p.ensuciar()
        if self.fase == "final" or self.chica:
            self.arriba += {"arriba": -2, "abajo": 2, "repag": -pagina, "avpag": pagina, "inicio": -10**6, "fin": 10**6}.get(k, 0)
        return k == "q"

    def pintar(self, dt: float) -> list[Celda]:
        """La pantalla de este momento, casillero por casillero."""
        if self.p.tamano() != (self.cols, self.filas):
            desde, self.arriba = self.desde, self.arriba if self.arriba > self.minimo else 0
            self.medir(True)
            self.pasar(self.fase)
            self.desde = desde          # acomodar no vuelve a empezar la búsqueda
        self.avanzar(dt)
        if self.chica:
            z = [VACIA] * self.n
            self.solo_texto(z)
        else:
            z = self.fondo[:]
            self.animar(z, self.textos(z), dt)
        return z

    def correr(self) -> None:
        antes = time.monotonic()
        while True:
            ahora = time.monotonic()
            z, antes = self.pintar(min(0.3, ahora - antes)), ahora
            completo = self.p.mostrar(z, self.orden, self.cols, self.filas)
            limite = ahora + (0.066 if self.fase in ("busca", "choque") or not completo or self.chispas else 0.11)
            while True:
                for k in self.p.teclas(limite - time.monotonic()):
                    if self.tocar(k):
                        return
                    limite = 0
                if time.monotonic() >= limite:
                    break


def abrir(e: Any) -> int:
    c = None
    try:
        with Pantalla() as p:
            c = Consola(p, e)
            c.correr()
    except (KeyboardInterrupt, OSError):
        pass
    if c and c.tarea and not c.tarea.lista:          # al cerrar, Python esperaría a que termine la búsqueda
        os._exit(0)
    return 0
