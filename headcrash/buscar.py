"""Recorre las carpetas y busca copias. Es igual en Windows y en Linux; lo que cambia lo sabe cada sistema. Solo lee."""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import shutil
import socket
import stat
import subprocess
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import chain
from typing import Any
from urllib.request import url2pathname

from . import motor

HILOS = 8
TROZO = 65_536
UNION = 0xA0000003          # un acceso de Windows a otra carpeta: seguirlo contaría dos veces lo mismo
ACTUAL = {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"}


def _listar(carpeta: str) -> list[tuple[str, str, os.stat_result]] | None:
    salida = []
    try:
        with os.scandir(carpeta) as entradas:
            for e in entradas:
                try:
                    if not e.is_symlink():
                        salida.append((e.name, e.path, e.stat(follow_symlinks=False)))
                except OSError:
                    continue
    except OSError:
        return None
    return salida


def recorrer(raices: list[str], cerradas: list[str], limite: float = 0, saltar: Callable[[str], bool] = motor.saltar) -> Iterator[tuple[str, str, os.stat_result, str]]:
    """Cada archivo con su nombre, su ruta, sus datos y el proyecto de Git al que pertenece. En «cerradas» quedan las carpetas que no se pudieron abrir."""
    fin = time.monotonic() + limite if limite else 0
    with ThreadPoolExecutor(HILOS) as hilos:
        for raiz in raices:
            try:
                aparato = os.stat(raiz).st_dev
            except OSError:
                cerradas.append(raiz)
                continue
            frente = [(raiz, "")]
            while frente:
                siguiente = []
                for i in range(0, len(frente), 512):
                    if fin and time.monotonic() > fin:
                        cerradas.append(raiz)
                        return
                    tanda = frente[i:i + 512]
                    grupos = hilos.map(lambda g: [_listar(c) for c, _ in g], [tanda[j:j + 16] for j in range(0, len(tanda), 16)])          # de a una, los hilos pasan más tiempo turnándose que leyendo
                    for (carpeta, proyecto), hay in zip(tanda, chain.from_iterable(grupos)):
                        if hay is None:
                            cerradas.append(carpeta)
                            continue
                        nombres = {n for n, _, _ in hay}
                        if "pyvenv.cfg" in nombres or {"mod", "sumdb"} <= nombres:          # entornos de Python y descargas de Go
                            continue
                        if ".git" in nombres:
                            proyecto = carpeta
                            yield ".git", carpeta, os.stat_result((0,) * 10), carpeta
                        for nombre, ruta, st in hay:
                            if stat.S_ISDIR(st.st_mode):
                                if getattr(st, "st_reparse_tag", 0) != UNION and not saltar(nombre) and (os.name == "nt" or st.st_dev == aparato):          # en Linux, otro aparato es otro disco
                                    siguiente.append((ruta, proyecto))
                            elif stat.S_ISREG(st.st_mode):
                                yield nombre, ruta, st, proyecto
                frente = siguiente


def _parte(ruta: str, desde: int) -> bytes:
    with open(ruta, "rb", buffering=0) as f:
        f.seek(desde)
        return hashlib.blake2b(f.read(TROZO), digest_size=16).digest()


def copias(pendientes: list[dict[str, Any]], otros: list[tuple[str, str, float]], leible: Callable[[os.stat_result], bool], paso: Callable[[], None]) -> list[str]:
    """Marca los que están iguales en otro disco. «otros» trae carpeta, nombre y cuántos segundos dedicarle. Devuelve los que no se terminaron de mirar."""
    por_tam: dict[int, list[dict[str, Any]]] = {}
    for a in pendientes:
        por_tam.setdefault(a["tam"], []).append(a)
    mias: dict[tuple[str, int], bytes] = {}

    def listar(otro: tuple[str, str, float]) -> tuple[list[tuple[str, int]], bool, float]:
        """Los de ese disco que miden lo mismo que alguno de los míos, si se vio entero y cuánto tardó."""
        cerradas: list[str] = []
        empezo, parecidos = time.monotonic(), []
        for _, ruta, st, _ in recorrer([otro[0]], cerradas, otro[2], lambda n: n.lower() in motor.SOBRA - {"env", "venv"}):
            paso()
            if st.st_size in por_tam and leible(st):
                parecidos.append((ruta, st.st_size))
        return parecidos, otro[0] not in cerradas, time.monotonic() - empezo

    def mia(ruta: str, desde: int) -> bytes:
        if (ruta, desde) not in mias:
            try:
                mias[ruta, desde] = _parte(ruta, desde)
            except OSError:
                mias[ruta, desde] = b""
        return mias[ruta, desde]

    def comparar(parecido: tuple[str, int]) -> list[dict[str, Any]]:
        """El principio, el medio y el final. Al primero que no coincide, no se lee más."""
        # shortcut: dos archivos del mismo tamaño que solo difieran entre esos trozos pasan por iguales; leerlos enteros si alguna vez pasa.
        ruta, tam = parecido
        iguales = [a for a in por_tam[tam] if a["estado"] != "copia"]
        for desde in sorted({0, max(0, tam // 2 - TROZO // 2), max(0, tam - TROZO)}):
            if not iguales:
                break
            try:
                suya = _parte(ruta, desde)
            except OSError:
                return []
            iguales = [a for a in iguales if mia(a["ruta"], desde) == suya]
        paso()
        return iguales

    cortados = []
    with ThreadPoolExecutor(max(1, len(otros))) as discos, ThreadPoolExecutor(HILOS) as hilos:
        for (_, nombre, segundos), (parecidos, entero, tardo) in zip(otros, discos.map(listar, otros)):          # se listan a la vez; se comparan en orden, para que la respuesta sea siempre la misma
            fin = time.monotonic() + segundos - tardo
            for i in range(0, len(parecidos), 64):
                if segundos and time.monotonic() > fin:
                    entero = False
                    break
                for iguales in hilos.map(comparar, parecidos[i:i + 64]):
                    for a in iguales:
                        a["estado"], a["donde"] = "copia", nombre
            if not entero:
                cortados.append(nombre)
    return cortados


def _git(carpeta: str, *orden: str) -> str | None:
    """Git, sin que el proyecto pueda ejecutar nada suyo: ni avisos de cambios, ni ganchos, ni firmas."""
    try:
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}", "-c", "log.showSignature=false", "-c", "core.quotePath=false", "-C", carpeta, *orden], check=False, capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                           env={**os.environ, **ACTUAL}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.decode("utf-8", "surrogateescape") if not r.returncode else None


def leer_proyecto(carpeta: str, otro_disco: Callable[[str], bool]) -> dict[str, Any]:
    ajustes = _git(carpeta, "config", "--includes", "--local", "--list")
    if ajustes is None:
        return {"error": True}
    # Un filtro propio es un programa que Git ejecutaría al comparar: en un proyecto bajado de internet puede ser cualquier cosa.
    if re.search(r"^(filter\..*|extensions\.worktreeconfig)=", ajustes, re.MULTILINE | re.IGNORECASE):
        return {"error": True}
    remotos = re.findall(r"^remote\..*\.url=(.+)$", ajustes, re.MULTILINE)
    lejos = any(not _local(r) or otro_disco(os.path.join(carpeta, url2pathname(r[7:]) if r.startswith("file://") else r)) for r in remotos)
    cabeza = _git(carpeta, "rev-parse", "--verify", "-q", "HEAD")
    try:          # en una descarga recortada, los commits del borde vinieron de afuera
        with open(os.path.join(carpeta, ".git", "shallow"), encoding="ascii") as f:
            borde = f.read().split()
    except OSError:
        borde = []
    subidos = _git(carpeta, "rev-list", "--count", "--branches", *(["HEAD"] if cabeza else []), "--not", "--remotes", *borde) if lejos else "0"
    cambios = _git(carpeta, "status", "--porcelain", "-z", "--no-renames", "--ignore-submodules=all")
    apartados = _git(carpeta, "stash", "list", "--format=%H")
    return {"remoto": lejos, "sin_subir": None if subidos is None else int(subidos), "cambios": None if cambios is None else cambios.count("\0"), "tocados": [x[3:] for x in (cambios or "").split("\0") if x], "apartados": len((apartados or "").split()),
            "archivos": set(filter(None, (_git(carpeta, "ls-files", "-z") or "").split("\0")))}


@lru_cache(None)
def esta_pc(servidor: str) -> bool:
    """Si una carpeta de red la comparte esta misma computadora. Solo una dirección propia se puede ocupar."""
    if not servidor or servidor.lower() in ("wsl$", "wsl.localhost"):          # sin nombre, el sistema contestaría con esta PC
        return bool(servidor)
    with contextlib.suppress(OSError, UnicodeError):
        for familia, *_, direccion in socket.getaddrinfo(servidor, 0, type=socket.SOCK_DGRAM):
            with contextlib.suppress(OSError), socket.socket(familia, socket.SOCK_DGRAM) as s:
                s.bind(direccion)
                return True
    return False


def _local(url: str) -> bool:
    return url.startswith(("file://", "/", ".")) or bool(re.match(r"[A-Za-z]:[\\/]", url)) or not re.search(r":|@", url)


def proyectos(carpetas: list[str], otro_disco: Callable[[str], bool]) -> dict[str, dict[str, Any]]:
    if not shutil.which("git"):
        return {c: {"error": True} for c in carpetas}
    with ThreadPoolExecutor(HILOS) as hilos:
        return dict(zip(carpetas, hilos.map(lambda c: leer_proyecto(c, otro_disco), carpetas)))


def mirar(sistema: Any, disco: dict[str, Any], discos: list[dict[str, Any]], paso: Callable[[str], None]) -> dict[str, Any]:
    """Todo el recorrido de un disco: qué hay, qué está subido y qué está repetido en otro lado."""
    archivos: list[dict[str, Any]] = []
    repos: list[str] = []
    cerradas: list[str] = []
    nubes = sistema.nubes()
    for nombre, ruta, st, proyecto in recorrer(disco["raices"], cerradas):
        paso("mirando")
        if nombre == ".git":
            repos.append(ruta)
        elif t := motor.tipo(nombre, st.st_size):
            nube = next((n for c, n in nubes if ruta.lower().startswith(c.lower() + os.sep)), "")
            subido = sistema.subido(st)          # lo dice el propio sistema, archivo por archivo
            archivos.append({"ruta": ruta, "tipo": t, "tam": st.st_size, "proyecto": proyecto, "estado": "copia" if subido else "duda" if nube else "solo", "donde": nube or ("nube" if subido else "")})
    paso("proyectos")
    leidos = proyectos(repos, lambda r: sistema.otro_disco(r, disco))
    suyos = {}
    for c, d in leidos.items():
        estado, motivos = motor.proyecto(d)
        suyos[c] = estado
        nube = next((n for x, n in nubes if (c + os.sep).lower().startswith(x.lower() + os.sep)), "")
        if estado != "copia" and nube and motivos != [("sin_leer", 0)]:          # sin subir a Git, pero adentro de una carpeta de la nube
            estado = "copia" if _todo_subido(c, d["tocados"], sistema) else "duda"
        archivos.append({"ruta": c, "tipo": "proyecto", "tam": 0, "proyecto": c, "estado": estado, "donde": "" if estado == "solo" else nube or ("git" if estado == "copia" else ""), "motivos": motivos})
    # Lo que está dentro de un proyecto ya cuenta con él; lo que Git no guarda, como datos ignorados, se cuenta aparte.
    archivos = [a for a in archivos if a["tipo"] == "proyecto" or not a["proyecto"] or os.path.relpath(a["ruta"], a["proyecto"]).replace(os.sep, "/") not in leidos.get(a["proyecto"], {}).get("archivos", ())]
    paso("copias")
    otros = [(r, d["nombre"], 0.0) for d in discos if d is not disco and not d.get("red") for r in d["todo"]] + [(r, d["nombre"], 60.0) for d in discos if d.get("red") for r in d["todo"]]
    cortados = copias([a for a in archivos if a["tipo"] != "proyecto" and a["estado"] != "copia"], otros, sistema.leible, lambda: paso("copias"))
    archivos += [{"ruta": r, "tipo": "servidor", "tam": 0, "proyecto": "", "estado": "duda", "donde": n} for n, r in sistema.servidores(disco)]
    return {**motor.resumen(archivos, disco["bases"]), "archivos": archivos, "cerradas": len(cerradas), "cortados": cortados, "programas": sistema.programas_de_copia(), "otros": [d["nombre"] for d in discos if d is not disco],
            "proyectos": sorted((a for a in archivos if a["tipo"] == "proyecto" and a["estado"] != "copia"), key=lambda a: (a["estado"], a["ruta"].lower()))}


def _todo_subido(carpeta: str, tocados: list[str], sistema: Any) -> bool:
    """Si la nube ya tiene la historia del proyecto y los archivos que todavía no se guardaron en Git."""
    cerradas: list[str] = []
    vecinos = {r: st for d in {os.path.dirname(os.path.join(carpeta, t.rstrip("/"))) for t in tocados} for _, r, st in _listar(d) or ()}          # la marca de la nube solo aparece al listar la carpeta
    sueltos = [st for t in tocados if (st := vecinos.get(os.path.join(carpeta, t.replace("/", os.sep)))) and stat.S_ISREG(st.st_mode)]
    raices = [os.path.join(carpeta, ".git"), *(os.path.join(carpeta, t) for t in tocados if t.endswith("/"))]
    return all(sistema.subido(st) or not st.st_size for st in sueltos) and all(sistema.subido(st) or not st.st_size for n, _, st, _ in recorrer(raices, cerradas, 10, lambda _: False) if n != ".git") and not cerradas
