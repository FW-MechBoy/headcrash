"""Lo que Linux sabe de sus discos y de sus nubes. Solo lee."""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from . import buscar

EN_RED = re.compile(r"^(nfs4?|cifs|smb3|smbfs|fuse\.sshfs|fuse\.rclone|davfs|fuse\.davfs2?|ceph|glusterfs|fuse\.glusterfs|9p|virtiofs)$")
DEL_SISTEMA = {"bin", "boot", "dev", "etc", "home", "lib", "lib32", "lib64", "libx32", "lost+found", "media", "mnt", "opt", "proc", "root", "run", "sbin", "snap", "srv", "sys", "tmp", "usr", "var", "init", "nix", "gnu", "afs"}
SERVIDORES = (("MySQL / MariaDB", "/var/lib/mysql"), ("PostgreSQL", "/var/lib/postgresql"), ("PostgreSQL", "/var/lib/pgsql"), ("PostgreSQL", "/var/lib/postgres/data"), ("MongoDB", "/var/lib/mongodb"), ("MongoDB", "/var/lib/mongo"), ("SQL Server", "/var/opt/mssql/data"),
              ("InfluxDB", "/var/lib/influxdb"), ("Redis", "/var/lib/redis"), ("Docker", "/var/lib/docker/volumes"), ("libvirt", "/var/lib/libvirt/images"), ("Proxmox", "/var/lib/vz/images"))
RESPALDO = ("borg", "restic", "duplicity", "deja-dup", "timeshift", "rsnapshot", "duplicati", "kopia", "veeamconfig", "bacula-fd", "urbackupclientbackend", "proxmox-backup-client", "vzdump", "snapper", "rclone", "amanda")


def subido(_: os.stat_result) -> bool:
    return False          # en Linux ninguna nube lo anota en el archivo


def leible(_: os.stat_result) -> bool:
    return True


def leer_montajes(texto: str) -> list[dict[str, str]]:
    """Las líneas de /proc/self/mountinfo, sin las repetidas: la misma partición puede verse en varios lugares."""
    salida: dict[tuple[str, str], dict[str, str]] = {}
    for linea in texto.splitlines():
        antes, _, despues = linea.partition(" - ")
        a, d = antes.split(" "), despues.split(" ")
        if len(a) < 5 or len(d) < 2:
            continue
        donde, fuente = (re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), x) for x in (a[4], d[1]))
        clave = (fuente, a[3])
        if clave not in salida or len(donde) < len(salida[clave]["donde"]):
            salida[clave] = {"donde": donde, "fuente": fuente, "tipo": d[0], "aparato": a[2]}
    return list(salida.values())


def fisicos(fuente: str, bloques: Path = Path("/sys/class/block")) -> frozenset[str]:
    """Los discos que hay debajo de una partición, atravesando LVM, cifrado y RAID."""
    nombre = os.path.basename(os.path.realpath(fuente))
    aqui = bloques / nombre
    if not aqui.exists() or nombre.startswith(("loop", "zram", "ram")):
        return frozenset()
    if debajo := [p.name for p in (aqui / "slaves").glob("*")]:
        return frozenset().union(*(fisicos(n, bloques) for n in debajo))
    return frozenset({aqui.resolve().parent.name if (aqui / "partition").exists() else nombre})


def _de_esta_pc(m: dict[str, str]) -> bool:
    """Si es una carpeta de red que comparte esta misma computadora."""
    if m["tipo"] == "9p" and "microsoft" in _texto("/proc/sys/kernel/osrelease").lower():          # en WSL, C: es el mismo disco donde vive este Linux
        return True
    s = re.match(r"(?:\w+:(?=//))?(?://)?(?:[^@/]*@)?(?:\[(.+?)\]|([^:/]+))", m["fuente"])
    return bool(EN_RED.match(m["tipo"]) and m["tipo"] not in ("9p", "virtiofs", "fuse.rclone") and s and buscar.esta_pc(s[1] or s[2]))


def discos() -> list[dict[str, Any]]:
    """Los discos físicos, con lo que tienen montado. / y /home pueden ser el mismo disco."""
    grupos: list[tuple[set[str], list[str]]] = []
    red = []
    for m in leer_montajes(_texto("/proc/self/mountinfo")):
        if EN_RED.match(m["tipo"]):
            if not _de_esta_pc(m):
                red.append({"id": m["donde"], "nombre": m["donde"], "modelo": m["fuente"], "tam": 0, "red": True, "todo": [m["donde"]], "raices": [], "bases": []})
            continue
        ids = set(fisicos(m["fuente"])) if m["fuente"].startswith("/dev/") else {f"zfs:{m['fuente'].split('/')[0]}"} if m["tipo"] == "zfs" else set()
        if not ids or m["donde"].startswith(("/boot", "/snap/", "/var/snap", "/mnt/wslg")) or m["tipo"] in ("squashfs", "iso9660") or not os.path.isdir(m["donde"]):
            continue
        lugares, resto = [m["donde"]], []
        for otro in grupos:
            if otro[0] & ids:
                ids, lugares = otro[0] | ids, otro[1] + lugares
            else:
                resto.append(otro)
        grupos = [*resto, (ids, lugares)]
    if not any("/" in x for _, x in grupos):          # adentro de un contenedor no se ve el disco
        grupos.insert(0, (set(), ["/"]))
    montados = [x for _, todos in grupos for x in todos] + [r["id"] for r in red]
    salida = []
    for ids, lugares in sorted(grupos, key=lambda x: ("/" not in x[1], sorted(x[1]))):
        lugares.sort()
        tam = 0
        for x in lugares:
            with contextlib.suppress(OSError):
                tam = max(tam, shutil.disk_usage(x).total)
        raices = elegir([x for x in (*lugares, *(_de_la_raiz() if "/" in lugares else ())) if x != "/" and not x.startswith(("/var/lib/", "/usr/", "/var/log"))], lugares, montados)
        nombres = sorted(i.replace("zfs:", "") for i in ids)
        salida.append({"id": nombres[0] if nombres else "/", "nombre": " + ".join(lugares[:3]) + (" …" if len(lugares) > 3 else ""), "modelo": " + ".join(filter(None, (_texto(f"/sys/block/{n}/device/model").strip() for n in nombres))) or ", ".join(nombres),
                       "tam": tam, "red": False, "todo": lugares, "raices": raices, "bases": sorted({"/", *lugares, *(r for r in raices if r.startswith(("/home/", "/root")))})})
    return salida + red


def elegir(carpetas: list[str], lugares: list[str], montados: list[str]) -> list[str]:
    """Las que están de verdad en este disco, y ninguna adentro de otra."""
    propias = [c for c in dict.fromkeys(carpetas) if max((m for m in montados if (c + "/").startswith(m.rstrip("/") + "/")), key=len, default="/") in lugares]
    return sorted(c for c in propias if not any(c != o and c.startswith(o + "/") for o in propias))


def _de_la_raiz() -> list[str]:
    """Las carpetas de las personas, los sitios web y lo que alguien creó en la raíz."""
    salida = [x for x in ("/root", "/srv", "/var/www") if os.path.isdir(x)]
    for base, fuera in (("/home", {"lost+found", "linuxbrew"}), ("/", DEL_SISTEMA)):
        with contextlib.suppress(OSError), os.scandir(base) as entradas:
            salida += [e.path for e in entradas if e.is_dir(follow_symlinks=False) and e.name not in fuera and not e.name.startswith(".") and not os.path.ismount(e.path)]
    return sorted(salida)


def otro_disco(ruta: str, disco: dict[str, Any]) -> bool:
    """Si esa carpeta está montada desde otro lado."""
    propias = [m["donde"] for m in leer_montajes(_texto("/proc/self/mountinfo")) if _de_esta_pc(m)]
    suya = max((x for d in (disco, *discos(), {"todo": propias}) for x in d["todo"] if (os.path.realpath(ruta) + "/").startswith(x.rstrip("/") + "/")), key=len, default="/")
    return suya not in disco["todo"] and suya not in propias


def nubes() -> list[tuple[str, str]]:
    casa = Path.home()
    salida = {}
    with contextlib.suppress(OSError, ValueError, AttributeError):
        salida |= {str(c["path"]): "Dropbox" for c in json.loads((casa / ".dropbox/info.json").read_text(encoding="utf-8")).values() if c.get("path")}
    salida |= {c.strip(): "Nextcloud" for c in re.findall(r"localPath=(.+)", _texto(str(casa / ".config/Nextcloud/nextcloud.cfg")))}
    for a in (".config/syncthing/config.xml", ".local/state/syncthing/config.xml"):
        with contextlib.suppress(OSError, ET.ParseError):
            salida |= {os.path.expanduser(c.get("path", "")): "Syncthing" for c in ET.parse(casa / a).getroot().findall("folder") if len(c.findall("device")) > 1}
    if m := re.search(r'^\s*sync_dir\s*=\s*"(.+)"', _texto(str(casa / ".config/onedrive/config")), re.MULTILINE):
        salida[os.path.expanduser(m[1])] = "OneDrive"
    return [(c.rstrip("/"), n) for c, n in salida.items() if os.path.isdir(c)]


def programas_de_copia() -> list[str]:
    return [p for p in RESPALDO if shutil.which(p)]


def servidores(disco: dict[str, Any]) -> list[tuple[str, str]]:
    return [(n, r) for n, r in SERVIDORES if os.path.isdir(r) and not otro_disco(r, disco)]


def _texto(ruta: str) -> str:
    try:
        return Path(ruta).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
