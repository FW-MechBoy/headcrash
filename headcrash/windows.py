"""Lo que Windows sabe de sus discos y de sus nubes. Solo lee, y no hace falta ser administrador."""
from __future__ import annotations

import contextlib
import ctypes
import json
import os
import re
import shutil
import sqlite3
import struct
from collections.abc import Iterator
from ctypes import wintypes
from pathlib import Path
from typing import Any

from . import buscar, motor

try:
    import winreg
except ImportError:          # las pruebas de este archivo también corren en Linux
    winreg = None  # type: ignore[assignment]

RED, CD = 4, 5
EN_RED = -1          # el «disco» de los discos virtuales que se guardan en la red
CUENTA_INTERNA = re.compile(r"^(temp|umfd-\d+|dwm-\d+|defaultapppool|wsiaccount|\.net .*)(\..*)?$", re.IGNORECASE)
SOLO_EN_LA_NUBE = 0x400000 | 0x40000 | 0x1000          # abrirlo lo descargaría
SUBIDO = 0x8
DEL_SISTEMA = {"windows", "program files", "program files (x86)", "programdata", "users", "perflogs", "recovery", "msocache", "onedrivetemp", "documents and settings", "boot", "efi", "windows.old", "inetpub"}
RESPALDO = re.compile(r"veeam|acronis|macrium|duplicati|cobian|backblaze|crashplan|carbonite|iperius|aomei backup|easeus todo|urbackup|bacula|avamar|networker|syncback|goodsync|freefilesync|idrive|arq\b", re.IGNORECASE)
_estado = None


def _preparar() -> None:
    """Windows les esconde a los programas qué archivos son de una nube. Se le pide que no lo haga con este."""
    global _estado
    if winreg is None or _estado is not None:
        return
    try:
        ctypes.WinDLL("ntdll").RtlSetProcessPlaceholderCompatibilityMode(ctypes.c_char(2))
        _estado = ctypes.WinDLL("cldapi").CfGetPlaceholderStateFromAttributeTag
        _estado.argtypes, _estado.restype = [wintypes.DWORD, wintypes.DWORD], wintypes.DWORD
    except (OSError, AttributeError):          # Windows Server 2016 no lo tiene
        _estado = False


def subido(st: os.stat_result) -> bool:
    """Si la nube dice que este archivo ya está arriba, igual que acá."""
    marca = getattr(st, "st_reparse_tag", 0)
    return bool(_estado and marca and _estado(st.st_file_attributes, marca) & SUBIDO)


def leible(st: os.stat_result) -> bool:
    return not getattr(st, "st_file_attributes", 0) & SOLO_EN_LA_NUBE


@contextlib.contextmanager
def _abierto(volumen: str) -> Iterator[int | None]:
    k = ctypes.WinDLL("kernel32")
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.CreateFileW(f"\\\\.\\{volumen}", 0, 3, None, 3, 0, None)          # sin pedir lectura del disco: solo sus datos
    if h in (None, wintypes.HANDLE(-1).value):
        yield None
        return
    try:
        yield h
    finally:
        k.CloseHandle(h)


def _pedir(volumen: str, orden: int, entrada: bytes = b"") -> bytes:
    k = ctypes.WinDLL("kernel32")
    k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
    salida, n = ctypes.create_string_buffer(4096), wintypes.DWORD()
    with _abierto(volumen) as h:
        return salida.raw[:n.value] if h and k.DeviceIoControl(h, orden, entrada, len(entrada), salida, len(salida), ctypes.byref(n), None) else b""


class _Dependencia(ctypes.Structure):
    _fields_ = [("tipo", wintypes.DWORD * 2), ("formato", ctypes.c_byte * 20), ("nivel", wintypes.DWORD), ("aparato", wintypes.LPWSTR), ("anfitrion", wintypes.LPWSTR), ("volumen", wintypes.LPWSTR), ("ruta", wintypes.LPWSTR)]


def _servidor(ruta: str) -> str:
    """La computadora de una carpeta de red, como \\\\nas\\fotos o una letra conectada a ella."""
    if re.fullmatch(r"[A-Za-z]:", ruta):
        nombre, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ruta = nombre.value if not ctypes.WinDLL("mpr").WNetGetConnectionW(ruta, nombre, ctypes.byref(n)) else ""
    m = re.match(r"\\\\(?:\?\\UNC\\)?(?!\.\\)([^\\?@]+)", ruta, re.IGNORECASE)
    return m[1] if m else ""


def _anfitriones(volumen: str) -> list[str | None]:
    """Los volúmenes que guardan los archivos de un disco virtual: pueden ser varios si uno depende de otro. None es otra computadora de la red, y vacío, que no se sabe."""
    datos = ctypes.create_string_buffer(8192)
    struct.pack_into("<I", datos, 0, 2)
    with contextlib.suppress(OSError), _abierto(volumen) as h:
        pedir = ctypes.WinDLL("virtdisk").GetStorageDependencyInformation
        pedir.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
        if h and not pedir(h, 1, len(datos), datos, None):
            partes = (_Dependencia * struct.unpack_from("<I", datos, 4)[0]).from_buffer(datos, 8)
            # la marca de «remoto» no sirve: con el archivo en una carpeta de red, Windows 11 no la pone
            return [("" if buscar.esta_pc(s) else None) if (s := _servidor(p.anfitrion or "")) else (p.anfitrion or "")[4:].rstrip("\\") for p in partes]
    return []


def _es_virtual(volumen: str) -> bool:
    """Si es un disco que en realidad es un archivo, como un VHD."""
    d = _pedir(volumen, 0x2D1400, bytes(12))
    return len(d) >= 32 and struct.unpack_from("<I", d, 28)[0] == 15


def _fisicos(volumen: str) -> frozenset[int]:
    """Los discos físicos donde está. Windows numera aparte a los virtuales, pero se pierden con los discos que guardan sus archivos."""
    if not _es_virtual(volumen):
        return leer_discos(_pedir(volumen, 0x560000))
    partes = [frozenset({EN_RED}) if h is None else _fisicos(h) if h else frozenset() for h in _anfitriones(volumen)]
    return frozenset().union(*partes) if all(partes) else frozenset()


def leer_discos(d: bytes) -> frozenset[int]:
    """Los discos físicos de una letra. Puede ser más de uno."""
    return frozenset(struct.unpack_from("<I", d, 8 + 24 * i)[0] for i in range(struct.unpack_from("<I", d)[0])) if len(d) >= 32 else frozenset()


def leer_modelo(d: bytes) -> str:
    donde = struct.unpack_from("<I", d, 16)[0] if len(d) > 20 else 0
    return re.sub(r"\s+", " ", d[donde:].split(b"\0", 1)[0].decode("ascii", "replace")).strip() if donde else ""


def discos() -> list[dict[str, Any]]:
    """Los discos físicos, con sus letras. C: y D: pueden ser el mismo disco: si se rompe, se van juntas."""
    _preparar()
    k = ctypes.WinDLL("kernel32")
    del_sistema = os.environ.get("SystemDrive", "C:")[0].upper()
    mapa, grupos, red = k.GetLogicalDrives(), {}, []  # type: ignore[var-annotated]
    for i in range(26):
        letra = chr(65 + i)
        raiz = f"{letra}:\\"
        if not mapa >> i & 1 or (clase := k.GetDriveTypeW(raiz)) == CD:
            continue
        if clase == RED:
            if not buscar.esta_pc(_servidor(raiz[:2])):          # si la comparte esta PC, son los mismos discos de acá
                red.append({"id": raiz, "nombre": raiz[:2], "modelo": "", "tam": 0, "red": True, "todo": [raiz], "raices": [], "bases": []})
        elif ids := _fisicos(f"{letra}:") or (leer_discos(_pedir(f"{letra}:", 0x560000)) if letra == del_sistema else None):          # si no se sabe en qué disco está, no sirve como prueba de copia; el de Windows se muestra igual
            grupos.setdefault(ids, []).append(letra)
    juntos: list[tuple[set[int], list[str]]] = []
    for ids, letras in grupos.items():          # una letra repartida en dos discos los une
        unidos, resto = (set(ids), list(letras)), []
        for otro in juntos:
            if otro[0] & unidos[0]:
                unidos = (otro[0] | unidos[0], otro[1] + unidos[1])
            else:
                resto.append(otro)
        juntos = [*resto, unidos]
    salida = []
    for ids, letras in sorted(juntos, key=lambda x: (del_sistema not in x[1], sorted(x[1]))):
        letras.sort()
        raices, bases, tam = [], [], 0
        propias = [x for x in letras if not _es_virtual(f"{x}:")] or letras
        for letra in letras:
            raiz = f"{letra}:\\"
            if letra in propias:
                with contextlib.suppress(OSError):
                    tam += shutil.disk_usage(raiz).total
            suyas = _del_sistema(raiz) if letra == del_sistema else [raiz]
            raices += suyas
            bases += [raiz, *(r for r in suyas if "\\Users\\" in r)]
        salida.append({"id": letras[0], "nombre": " + ".join(f"{x}:" for x in letras), "modelo": leer_modelo(_pedir(f"{propias[0]}:", 0x2D1400, bytes(12))), "tam": tam, "red": False, "todo": [f"{x}:\\" for x in letras], "raices": raices, "bases": bases, "ids": sorted(ids)})
    return salida + red


def _del_sistema(raiz: str) -> list[str]:
    """En el disco de Windows, las carpetas de las personas y las que alguien creó en la raíz."""
    salida = []
    for base, fuera in ((raiz, DEL_SISTEMA), (os.path.join(raiz, "Users"), {"default", "default user", "all users"})):
        with contextlib.suppress(OSError), os.scandir(base) as entradas:
            for e in entradas:
                oculta = e.stat(follow_symlinks=False).st_file_attributes & 2
                if e.is_dir(follow_symlinks=False) and e.name.lower() not in fuera and not motor.saltar(e.name) and not oculta and not (base != raiz and CUENTA_INTERNA.match(e.name)):
                    salida.append(e.path)
    return sorted(salida)


def otro_disco(ruta: str, disco: dict[str, Any]) -> bool:
    letra = os.path.splitdrive(os.path.abspath(ruta))[0].upper()
    if not letra or letra + "\\" in disco["todo"] or buscar.esta_pc(_servidor(letra)):
        return False
    return len(letra) > 2 or not os.path.exists(letra + "\\") or any(letra + "\\" in d["todo"] for d in discos())          # conectado pero sin saber en qué disco está: no sirve como prueba


def _claves(raiz: Any, donde: str, vista: int = 0) -> list[dict[str, Any]]:
    salida = []
    with contextlib.suppress(OSError), winreg.OpenKey(raiz, donde, 0, winreg.KEY_READ | vista) as base:
        for i in range(winreg.QueryInfoKey(base)[0]):
            with contextlib.suppress(OSError), winreg.OpenKey(base, winreg.EnumKey(base, i)) as k:
                salida.append({n.lower(): v for n, v, _ in (winreg.EnumValue(k, j) for j in range(winreg.QueryInfoKey(k)[1]))})
    return salida


def nubes() -> list[tuple[str, str]]:
    """Las carpetas que se sincronizan, con el nombre de su nube."""
    salida = {str(d["userfolder"]).rstrip("\\"): "OneDrive" for d in _claves(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive\Accounts") if d.get("userfolder")}
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    for base in (local, Path(os.environ.get("APPDATA", ""))):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            salida |= {str(c["path"]).rstrip("\\"): "Dropbox" for c in json.loads((base / "Dropbox/info.json").read_text(encoding="utf-8")).values() if c.get("path")}
        with contextlib.suppress(OSError):
            salida |= {_barra(c): "Nextcloud" for c in re.findall(r"localPath=(.+)", (base / "Nextcloud/nextcloud.cfg").read_text(encoding="utf-8", errors="replace"))}
    base = local / "Google/DriveFS/root_preference_sqlite.db"
    if base.exists():
        with contextlib.suppress(sqlite3.Error), contextlib.closing(sqlite3.connect(f"{base.as_uri()}?mode=ro", uri=True)) as b:
            salida |= {str(c).rstrip("\\"): "Google Drive" for (c,) in b.execute("select last_seen_absolute_path from roots") if c}
    return [(c, n) for c, n in salida.items() if os.path.isdir(c)]


def _barra(ruta: str) -> str:
    return ruta.strip().replace("/", "\\").rstrip("\\")


def programas_de_copia() -> list[str]:
    nombres = {str(d.get("displayname") or "") for raiz, vista in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY), (winreg.HKEY_CURRENT_USER, 0))
               for d in _claves(raiz, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", vista)}
    salida = sorted(n for n in nombres if RESPALDO.search(n))
    if (Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/FileHistory/Configuration/Config1.xml").exists():
        salida.insert(0, "File History")
    return salida


def servidores(disco: dict[str, Any]) -> list[tuple[str, str]]:
    """Bases de datos en marcha: sus archivos no se pueden copiar así nomás, y su copia es otro archivo."""
    salida = []
    for letra in disco["todo"]:
        for programa, nombre, patron in (("Program Files", "SQL Server", "Microsoft SQL Server/MSSQL*/MSSQL/DATA"), ("Program Files", "PostgreSQL", "PostgreSQL/*/data"), ("ProgramData", "MySQL", "MySQL/*/Data"), ("Program Files", "MariaDB", "MariaDB*/data"), ("Program Files", "MongoDB", "MongoDB/Server/*/data")):
            with contextlib.suppress(OSError):
                salida += [(nombre, str(p)) for p in Path(letra, programa).glob(patron)]
    return salida
