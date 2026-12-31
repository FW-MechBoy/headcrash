"""Todo lo que se lee, en los dos idiomas. Una prueba falla si a uno le falta algo."""
from __future__ import annotations

import ctypes
import os
from typing import Any


def idioma_del_sistema() -> str:
    """Español si el sistema está en español; si no, inglés."""
    if os.name == "nt":
        return "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"
    return "es" if next((v for k in ("LC_ALL", "LC_MESSAGES", "LANG") if (v := os.environ.get(k))), "").startswith("es") else "en"


TEXTOS: dict[str, dict[str, Any]] = {
    "es": {
        "error": "No se pudo: {}", "fallo": "No se pudo.", "sin_disco": "No encontré el disco «{}». Los que hay: {}.", "sin_discos": "No encontré ningún disco para mirar.",
        "ayuda": {"que": "Qué perdés si este disco se rompe hoy. Sin opciones, abre la ventana. Solo lee: no copia ni cambia nada.", "disco": "el disco a mirar, por ejemplo C: o /", "lista": "la lista completa de lo que está solo en ese disco, un archivo por línea", "idioma": "es o en", "consola": "el disco dibujado en la terminal"},
        "tipos": {"foto": ["foto", "fotos"], "video": ["video", "videos"], "documento": ["documento", "documentos"], "clave": ["archivo de claves", "archivos de claves"], "base": ["base de datos", "bases de datos"], "proyecto": ["proyecto de Git", "proyectos de Git"], "correo": ["archivo de correo", "archivos de correo"],
                  "diseno": ["archivo de diseño", "archivos de diseño"], "audio": ["audio", "audios"], "imagen": ["imagen", "imágenes"], "servidor": ["base de servidor", "bases de servidor"]},
        "motivos": {"sin_leer": ["no pude revisarlo con Git", "no pude revisarlo con Git"], "sin_remoto": ["nunca se subió a ningún lado", "nunca se subió a ningún lado"], "sin_subir": ["{} commit sin subir", "{} commits sin subir"], "cambios": ["{} cambio sin guardar", "{} cambios sin guardar"], "apartados": ["{} cambio apartado (stash)", "{} cambios apartados (stash)"]},
        "donde": {"git": "Git, ya subido", "nube": "la nube"},
        "avisos": {"programas": "Encontré {}. Si está guardando este disco, algo de esto puede tener copia ahí: no puedo mirar adentro.", "sin_otros": "No hay otro disco conectado. Si tenés copias en uno externo, conectalo y volvé a mirar.", "cortados": "En {} no terminé de buscar copias: puede haber más.",
                   "cerradas": ["Una carpeta no se dejó leer.", "{} carpetas no se dejaron leer."], "nube": "{}: están en una carpeta que se sincroniza, pero no pude comprobar que ya subieron.", "servidor": "{} ({}): una base en marcha se guarda con su propia copia. Fijate cuándo se hizo la última."},
        "ui": {"lema": "Si se muere hoy", "txt1": "Elegí un disco. Te digo qué perderías si se rompe ahora, porque no está copiado en ningún otro lado.", "solo_lee": "Solo lee. No copia ni cambia nada, y tus datos no salen de esta máquina.", "hecho": "Gratis y de código abierto, hecho por FW-MechBoy.", "cual": "¿Qué disco se rompe?", "otra": "Volver a mirar",
               "mirando": "Mirando qué hay", "proyectos": "Revisando los proyectos de Git", "copias": "Buscando copias en los otros discos", "vistos": "{} archivos", "si": "Si {} se muere hoy", "perdes": "Perdés", "nada": "No perdés nada de lo que sé reconocer", "nada2": "Todo lo que encontré tiene otra copia. Igual leé lo que no se puede asegurar, más abajo.",
               "solo": "Solo acá", "copia": "Con otra copia", "duda": "Sin comprobar", "carpetas": "Dónde está lo que perderías", "repos": "Proyectos sin subir", "salvo": "Dónde está la otra copia", "avisos": "Para tener en cuenta", "mas": "{} más", "consejo": "Copiá primero las de arriba, a otro disco o a la nube, y volvé a mirar.", "cerrado": "El programa se cerró. Abrilo de nuevo.",
               "cero": "Nada.", "y": "y", "son": "Son {}.", "sin_comprobar": ["archivo sin comprobar", "archivos sin comprobar"], "duda2": "No pude comprobar si hay otra copia. El detalle está más abajo.",
               "vacio": "No encontré archivos personales en este disco.", "sin_info": "No veo lo que tengas solo en la web, como Google Fotos, ni en un disco desconectado. No cuento programas, juegos ni archivos comprimidos."},
        "consola": {"hecho": "Hecho por FW-MechBoy", "teclas": [("←→", "otro disco"), ("ENTER", "mirar este disco"), ("↑↓", "moverse"), ("E", "English"), ("Q", "salir")], "volver": "volver a mirar", "abriendo": "Abriendo el navegador. Si no se abre en 20 segundos, sigo acá."},
    },
    "en": {
        "error": "It failed: {}", "fallo": "It failed.", "sin_disco": "I could not find the drive “{}”. Available: {}.", "sin_discos": "I found no drive to check.",
        "ayuda": {"que": "What you lose if this drive dies today. With no options, it opens the window. Read-only: it copies and changes nothing.", "disco": "the drive to check, for example C: or /", "lista": "the full list of what only exists on that drive, one file per line", "idioma": "es or en", "consola": "the drive, drawn in the terminal"},
        "tipos": {"foto": ["photo", "photos"], "video": ["video", "videos"], "documento": ["document", "documents"], "clave": ["key file", "key files"], "base": ["database", "databases"], "proyecto": ["Git project", "Git projects"], "correo": ["mail file", "mail files"],
                  "diseno": ["design file", "design files"], "audio": ["audio file", "audio files"], "imagen": ["image", "images"], "servidor": ["server database", "server databases"]},
        "motivos": {"sin_leer": ["I could not check it with Git", "I could not check it with Git"], "sin_remoto": ["never pushed anywhere", "never pushed anywhere"], "sin_subir": ["{} commit not pushed", "{} commits not pushed"], "cambios": ["{} uncommitted change", "{} uncommitted changes"], "apartados": ["{} stashed change", "{} stashed changes"]},
        "donde": {"git": "Git, already pushed", "nube": "the cloud"},
        "avisos": {"programas": "I found {}. If it backs up this drive, some of this may have a copy there: I can't look inside.", "sin_otros": "No other drive is connected. If you keep copies on an external one, plug it in and check again.", "cortados": "On {} I didn't finish looking for copies: there may be more.",
                   "cerradas": ["One folder could not be read.", "{} folders could not be read."], "nube": "{}: they are in a synced folder, but I could not confirm they were uploaded.", "servidor": "{} ({}): a running database needs its own backup. Check when the last one was made."},
        "ui": {"lema": "If it dies today", "txt1": "Pick a drive. I'll tell you what you would lose if it broke right now, because it isn't copied anywhere else.", "solo_lee": "Read-only. It copies and changes nothing, and your data never leaves this machine.", "hecho": "Free and open source, made by FW-MechBoy.", "cual": "Which drive breaks?", "otra": "Check again",
               "mirando": "Looking at what is there", "proyectos": "Checking Git projects", "copias": "Looking for copies on the other drives", "vistos": "{} files", "si": "If {} dies today", "perdes": "You lose", "nada": "You lose nothing I can recognize", "nada2": "Everything I found has another copy. Still, read what can't be guaranteed below.",
               "solo": "Only here", "copia": "Copied elsewhere", "duda": "Could not confirm", "carpetas": "Where the things you would lose are", "repos": "Projects not pushed", "salvo": "Where the other copy is", "avisos": "Keep in mind", "mas": "{} more", "consejo": "Copy the ones at the top first, to another drive or to the cloud, then check again.", "cerrado": "The program was closed. Open it again.",
               "cero": "Nothing.", "y": "and", "son": "That is {}.", "sin_comprobar": ["file not confirmed", "files not confirmed"], "duda2": "I could not confirm whether there is another copy. The details are below.",
               "vacio": "I found no personal files on this drive.", "sin_info": "I can't see what you keep only on the web, like Google Photos, or on an unplugged drive. Programs, games and compressed files are not counted."},
        "consola": {"hecho": "Made by FW-MechBoy", "teclas": [("←→", "another drive"), ("ENTER", "check this drive"), ("↑↓", "move"), ("E", "Español"), ("Q", "quit")], "volver": "check again", "abriendo": "Opening the browser. If it does not open in 20 seconds, I will continue here."},
    },
}


def decir(t: dict[str, Any], e: BaseException) -> str:
    clave, *datos = e.args or ("",)
    return t[clave].format(*datos) if isinstance(clave, str) and clave in t else t["error"].format(e)


def numero(t: dict[str, Any], n: int) -> str:
    return f"{n:,}" if t is TEXTOS["en"] else f"{n:,}".replace(",", ".")


def tam(t: dict[str, Any], b: float) -> str:
    for u in ("B", "KB", "MB", "GB", "TB"):
        if b < 1000 or u == "TB":
            break
        b /= 1000
    n = f"{b:.1f}" if b < 10 and u not in ("B", "KB") else f"{b:.0f}"
    return f"{n if t is TEXTOS['en'] else n.replace('.', ',')} {u}"


def cuantos(t: dict[str, Any], tipo: str, n: int) -> str:
    return f"{numero(t, n)} {t['tipos'][tipo][n != 1]}"


def disco(t: dict[str, Any], d: dict[str, Any]) -> dict[str, Any]:
    return {"id": d["id"], "nombre": d["nombre"], "detalle": " · ".join(filter(None, (d["modelo"], tam(t, d["tam"]) if d["tam"] else "")))}


def respuesta(t: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """Lo que se lee en grande y la frase de abajo. «Nada» solo si no quedó ninguna duda."""
    u = t["ui"]
    if solos := [(numero(t, x["solo"]), t["tipos"][x["tipo"]][x["solo"] != 1]) for x in r["tipos"] if x["solo"]]:
        (n, que), *otros = solos
        *partes, ultima = [" ".join(x) for x in otros] or [""]
        frase = f"{u['y']} {', '.join(partes)} {u['y']} {ultima}." if partes else f"{u['y']} {ultima}." if ultima else ""
        return {"tipo": "pierde", "palabra": n, "que": que, "frases": [frase] if frase else [], "total": u["son"].format(tam(t, r["bytes"])) if r["bytes"] else ""}
    if r["duda"]:
        return {"tipo": "duda", "palabra": numero(t, r["duda"]), "que": u["sin_comprobar"][r["duda"] != 1], "frases": [u["duda2"]], "total": ""}
    if r["archivos"]:
        return {"tipo": "nada", "palabra": u["cero"], "que": "", "frases": [u["nada"] + ".", u["nada2"]], "total": ""}
    return {"tipo": "vacio", "palabra": "0", "que": u["vistos"].format("").strip(), "frases": [u["vacio"]], "total": ""}


def informe(t: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """El resultado, ya en palabras. Lo usan la ventana, la consola y la salida de texto."""
    a = t["avisos"]
    avisos = [a["servidor"].format(x["donde"], x["ruta"]) for x in r["archivos"] if x["tipo"] == "servidor"]
    dudosos: dict[str, dict[str, int]] = {}
    for x in r["archivos"]:
        if x["estado"] == "duda" and x["tipo"] not in ("servidor", "proyecto"):
            de = dudosos.setdefault(x["donde"], {})
            de[x["tipo"]] = de.get(x["tipo"], 0) + 1
    avisos += [a["nube"].format(f"{n}, {', '.join(cuantos(t, k, v) for k, v in tipos.items())}") for n, tipos in dudosos.items()]
    if r["programas"]:
        avisos.append(a["programas"].format(", ".join(r["programas"])))
    if not r["otros"]:
        avisos.append(a["sin_otros"])
    if r["cortados"]:
        avisos.append(a["cortados"].format(", ".join(r["cortados"])))
    if r["cerradas"]:
        avisos.append(a["cerradas"][r["cerradas"] != 1].format(numero(t, r["cerradas"])))
    avisos.append(t["ui"]["sin_info"])
    copiados: dict[str, int] = {}
    for x in r["archivos"]:
        if x["estado"] == "copia":
            copiados[x["donde"]] = copiados.get(x["donde"], 0) + 1
    return {
        "respuesta": respuesta(t, r), "perdes": [{"n": numero(t, x["solo"]), "que": t["tipos"][x["tipo"]][x["solo"] != 1]} for x in r["tipos"] if x["solo"]], "bytes": tam(t, r["bytes"]) if r["bytes"] else "", "hay": bool(r["archivos"]),
        "estados": {k: numero(t, r[k]) for k in ("solo", "duda", "copia")}, "disco": r["disco"],
        "carpetas": [{"ruta": c["ruta"], "que": ", ".join(cuantos(t, k, n) for k, n in c["tipos"]), "tam": tam(t, c["bytes"])} for c in r["carpetas"]],
        "proyectos": [{"ruta": p["ruta"], "estado": p["estado"], "que": ", ".join(t["motivos"][k][n != 1].format(numero(t, n)) for k, n in p["motivos"]) + (f" · {p['donde']}" if p["donde"] else "")} for p in r["proyectos"]],
        "salvo": [{"donde": t["donde"].get(d, d), "n": numero(t, n)} for d, n in sorted(copiados.items(), key=lambda x: -x[1])], "avisos": avisos}
