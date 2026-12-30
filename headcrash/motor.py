"""Las reglas. No lee el equipo: trabaja con lo que le pasan.

Cada archivo queda en uno de tres estados: «solo» (no se encontró otra copia), «copia» (hay otra, y se comprobó) o «duda» (puede haberla, pero no se pudo comprobar).
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import PurePath
from typing import Any

EXTENSIONES = {
    "foto": "jpg jpeg heic heif raw dng cr2 cr3 nef arw orf rw2 raf", "video": "mp4 mov mkv avi m4v mts m2ts 3gp wmv webm", "documento": "doc docx docm xls xlsx xlsm ppt pptx odt ods odp pdf rtf txt csv vsdx pages numbers key one",
    "clave": "kdbx kdb ppk pem pfx p12 gpg asc", "base": "mdf accdb mdb sqlite sqlite3 db fdb bak ibd", "diseno": "psd ai blend dwg dxf kra xcf indd skp stl step stp fcstd f3d prproj aep als flp cpr", "audio": "mp3 flac wav m4a ogg opus aiff", "correo": "pst mbox eml",
    "imagen": "png webp gif bmp tif tiff"}
TIPO = {e: t for t, todas in EXTENSIONES.items() for e in todas.split()}
ORDEN = ("foto", "video", "documento", "clave", "base", "proyecto", "correo", "diseno", "audio", "imagen", "servidor")
MINIMO = {"foto": 30_000, "imagen": 30_000, "video": 100_000, "audio": 50_000, "base": 30_000}          # los más chicos son íconos y restos de programas
RUIDO = re.compile(r"^(thumbs\.db|desktop\.ini|(license|licence|readme|changelog|notice|requirements|robots|cmakelists|third.?party).*\.txt|~\$.*|\._.*)$", re.IGNORECASE)
LLAVE = re.compile(r"^id_(rsa|dsa|ecdsa|ed25519)(_sk)?$")

SOBRA = {"node_modules", "__pycache__", "site-packages", "venv", "env", "$recycle.bin", "system volume information", "steamapps", "steamlibrary", "xboxgames", "riot games", "epic games", "appdata", "cache", "caches", "tmp", "temp", "windowsapps", "lost+found", ".git", ".svn", ".trash-1000"}


def tipo(nombre: str, tam: int) -> str:
    """Qué es, por el nombre. Vacío si no es algo personal."""
    if LLAVE.match(nombre):
        return "clave"
    t = TIPO.get(nombre.rpartition(".")[2].lower(), "") if "." in nombre else ""
    return "" if not t or not tam or tam < MINIMO.get(t, 0) or RUIDO.match(nombre) else t


def saltar(nombre: str) -> bool:
    """Carpetas de programas: lo que hay adentro se vuelve a instalar. Las ocultas son de ajustes, menos la de las llaves."""
    n = nombre.lower()
    return n in SOBRA or n.startswith((".", "$")) and n not in (".ssh", ".gnupg")


def proyecto(d: dict[str, Any]) -> tuple[str, list[tuple[str, int]]]:
    """Un proyecto de Git está a salvo si todo lo que tiene ya se subió. «d» trae None en lo que no se pudo leer."""
    if d.get("error") or d.get("cambios") is None or d.get("sin_subir") is None:
        return "duda", [("sin_leer", 0)]
    if not d["remoto"]:
        return "solo", [("sin_remoto", 0)]
    motivos = [(k, d[k]) for k in ("sin_subir", "cambios", "apartados") if d.get(k)]
    return ("solo" if motivos else "copia"), motivos


def carpeta(ruta: str, bases: list[str]) -> str:
    """La carpeta que se muestra: hasta dos niveles debajo de la base, para no listar mil subcarpetas."""
    p = PurePath(ruta).parent
    for b in sorted(bases, key=len, reverse=True):
        try:
            return str(PurePath(b, *p.relative_to(b).parts[:2]))
        except ValueError:
            continue
    return str(p)


def resumen(archivos: list[dict[str, Any]], bases: list[str]) -> dict[str, Any]:
    """Cuánto hay en cada estado, por tipo, y en qué carpetas está lo que no tiene copia."""
    tipos: dict[str, dict[str, Any]] = {}
    lugares: dict[str, dict[str, Any]] = {}
    donde: Counter[str] = Counter()
    for a in archivos:
        t = tipos.setdefault(a["tipo"], {"tipo": a["tipo"], "solo": 0, "copia": 0, "duda": 0, "bytes": 0})
        t[a["estado"]] += 1
        if a["estado"] != "solo":
            donde[a["donde"]] += 1
            continue
        t["bytes"] += a["tam"]
        if a["tipo"] != "proyecto":
            c = lugares.setdefault(carpeta(a["ruta"], bases), {"tipos": Counter(), "bytes": 0})
            c["tipos"][a["tipo"]] += 1
            c["bytes"] += a["tam"]
    total = Counter(a["estado"] for a in archivos)
    return {"tipos": sorted(tipos.values(), key=lambda t: ORDEN.index(t["tipo"])), "solo": total["solo"], "copia": total["copia"], "duda": total["duda"], "bytes": sum(t["bytes"] for t in tipos.values()), "donde": donde.most_common(),
            "carpetas": sorted(({"ruta": r, "tipos": sorted(c["tipos"].items(), key=lambda x: ORDEN.index(x[0])), "cuantos": sum(c["tipos"].values()), "bytes": c["bytes"]} for r, c in lugares.items()), key=lambda c: (-_peso(c), c["ruta"]))}


def _peso(c: dict[str, Any]) -> float:
    """Primero lo que más duele: una foto o una clave pesan más que una canción."""
    return sum(n * {"foto": 3, "clave": 40, "base": 20, "documento": 3, "video": 5, "correo": 20, "diseno": 5}.get(t, 0.3) for t, n in c["tipos"])


def disco(r: dict[str, Any], sectores: int = 90) -> list[str]:
    """El plato del disco: cada sector con el estado que le toca. Si hay algo de un estado, se lleva al menos un sector."""
    total = r["solo"] + r["duda"] + r["copia"]
    if not total:
        return ["copia"] * sectores
    cuantos = {e: max(1, round(r[e] * sectores / total)) if r[e] else 0 for e in ("solo", "duda", "copia")}
    mayor = max(cuantos, key=lambda e: cuantos[e])
    cuantos[mayor] += sectores - sum(cuantos.values())
    return [e for e, n in cuantos.items() for _ in range(n)]
