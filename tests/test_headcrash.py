"""Las reglas, el recorrido con carpetas y repositorios de verdad, y las dos pantallas."""
from __future__ import annotations

import contextlib
import ctypes
import io
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from headcrash import __main__ as programa
from headcrash import buscar, consola, linux, motor, terminal, textos, windows
from headcrash.ventana import Ventana

GIT = {**os.environ, "GIT_AUTHOR_NAME": "Ana", "GIT_AUTHOR_EMAIL": "ana@example.com", "GIT_COMMITTER_NAME": "Ana", "GIT_COMMITTER_EMAIL": "ana@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(carpeta, *orden):
    subprocess.run(["git", "-C", str(carpeta), *orden], check=True, capture_output=True, env=GIT)


def archivo(tipo="foto", estado="solo", ruta="/casa/ana/Fotos/a.jpg", tam=1000, **mas):
    return {"tipo": tipo, "estado": estado, "ruta": ruta, "tam": tam, "donde": "" if estado == "solo" else "OneDrive", "proyecto": "", **mas}


class Reglas(unittest.TestCase):
    def test_que_es_cada_archivo(self):
        for nombre, tam, que in (("IMG_1.JPG", 90_000, "foto"), ("tesis.docx", 10, "documento"), ("id_ed25519", 400, "clave"), ("id_ed25519.pub", 90, ""), ("clientes.sqlite", 90_000, "base"), ("icono.png", 900, ""), ("Thumbs.db", 90_000, ""), ("LICENSE-MIT.txt", 900, ""), ("juego.exe", 90_000, ""), ("vacio.pdf", 0, ""), ("jpg", 90_000, "")):
            self.assertEqual(motor.tipo(nombre, tam), que, nombre)

    def test_las_carpetas_de_programas_no_se_miran(self):
        self.assertEqual([n for n in ("Fotos", "node_modules", ".cache", ".ssh", "$RECYCLE.BIN", "AppData") if motor.saltar(n)], ["node_modules", ".cache", "$RECYCLE.BIN", "AppData"])

    def test_un_proyecto_sin_subir_se_pierde_y_uno_ilegible_es_una_duda(self):
        bien = {"remoto": True, "sin_subir": 0, "cambios": 0, "apartados": 0}
        self.assertEqual(motor.proyecto(bien), ("copia", []))
        self.assertEqual(motor.proyecto({**bien, "sin_subir": 2, "apartados": 1}), ("solo", [("sin_subir", 2), ("apartados", 1)]))
        self.assertEqual(motor.proyecto({**bien, "remoto": False}), ("solo", [("sin_remoto", 0)]))
        for roto in ({"error": True}, {**bien, "cambios": None}, {**bien, "sin_subir": None}):
            self.assertEqual(motor.proyecto(roto)[0], "duda")

    def test_el_resumen_cuenta_y_ordena_por_lo_que_mas_duele(self):
        casa = os.path.join(os.sep, "casa", "ana")
        r = motor.resumen([archivo(ruta=os.path.join(casa, "Fotos", "2024", "enero", f"{i}.jpg")) for i in range(3)] + [archivo("audio", ruta=os.path.join(casa, "Musica", f"{i}.mp3")) for i in range(9)] + [archivo(estado="copia"), archivo(estado="duda")], [casa])
        self.assertEqual((r["solo"], r["copia"], r["duda"], r["bytes"]), (12, 1, 1, 12000))
        self.assertEqual([(c["ruta"], c["cuantos"]) for c in r["carpetas"]], [(os.path.join(casa, "Fotos", "2024"), 3), (os.path.join(casa, "Musica"), 9)])

    def test_el_plato_siempre_muestra_lo_poco_que_se_perderia(self):
        d = motor.disco({"solo": 1, "duda": 0, "copia": 99_999})
        self.assertEqual((len(d), d.count("solo"), d.count("duda")), (90, 1, 0))
        self.assertEqual(len(motor.disco({"solo": 0, "duda": 0, "copia": 0})), 90)


class ConCarpetas(unittest.TestCase):
    """Dos «discos» que son dos carpetas."""

    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        self.a, self.b = Path(os.path.realpath(d), "a"), Path(os.path.realpath(d), "b")
        self.a.mkdir()
        self.b.mkdir()
        self.nubes, self.arriba = [], set()
        self.sistema = SimpleNamespace(nubes=lambda: self.nubes, subido=lambda st: st.st_size in self.arriba, leible=lambda _: True, otro_disco=lambda r, _: os.path.realpath(r).startswith(str(self.b)), servidores=lambda _: [], programas_de_copia=list)

    def poner(self, ruta, letra="x", tam=200_000):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(letra.encode() * tam)
        return ruta

    def mirar(self, otro=True):
        discos = [{"id": n, "nombre": n, "red": False, "todo": [str(c)], "raices": [str(c)], "bases": [str(c)]} for n, c in (("A", self.a), ("B", self.b))]
        r = buscar.mirar(self.sistema, discos[0], discos if otro else discos[:1], lambda _: None)
        return r, {os.path.relpath(x["ruta"], self.a).replace(os.sep, "/"): (x["estado"], x["donde"]) for x in r["archivos"]}

    def test_solo_cuenta_la_copia_que_esta_en_otro_disco(self):
        self.poner(self.a / "Fotos/copiada.jpg", "a")
        self.poner(self.a / "Fotos/sola.jpg", "b")
        self.poner(self.a / "Copia de fotos/sola.jpg", "b")          # en el mismo disco: se rompen juntas
        self.poner(self.b / "respaldo/otro nombre.jpg", "a")
        _, e = self.mirar()
        self.assertEqual(e, {"Fotos/copiada.jpg": ("copia", "B"), "Fotos/sola.jpg": ("solo", ""), "Copia de fotos/sola.jpg": ("solo", "")})

    def test_mismo_nombre_y_tamano_con_otro_contenido_no_es_una_copia(self):
        self.poner(self.a / "clientes.db", "a")
        self.poner(self.b / "clientes.db", "b")
        self.assertEqual(self.mirar()[1], {"clientes.db": ("solo", "")})

    def test_se_compara_tambien_el_medio_y_el_final(self):
        base = b"x" * 400_000
        for n, donde in (("medio.jpg", 200_000), ("final.jpg", 399_999)):
            (self.a / n).write_bytes(base)
            (self.b / n).write_bytes(base[:donde] + b"y" + base[donde + 1:])
        self.assertEqual(self.mirar()[1], {"medio.jpg": ("solo", ""), "final.jpg": ("solo", "")})

    def test_en_la_nube_sin_confirmar_es_una_duda(self):
        self.nubes = [(str(self.a / "Nube"), "Dropbox")]
        self.poner(self.a / "Nube/subida.jpg", tam=200_001)
        self.poner(self.a / "Nube/pendiente.jpg")
        self.arriba = {200_001}
        self.assertEqual(self.mirar()[1], {"Nube/subida.jpg": ("copia", "Dropbox"), "Nube/pendiente.jpg": ("duda", "Dropbox")})

    def test_no_se_cuenta_lo_que_se_vuelve_a_instalar(self):
        for r in ("web/node_modules/x/a.pdf", "ia/pyvenv.cfg", "ia/lib/b.pdf", ".cache/c.pdf"):
            self.poner(self.a / r)
        self.poner(self.a / ".ssh/id_rsa", tam=900)
        self.assertEqual(self.mirar()[1], {".ssh/id_rsa": ("solo", "")})

    def repo(self, nombre, remoto=True):
        c = self.a / nombre
        self.poner(c / "leeme.pdf", "r")
        (c / ".gitignore").write_text("datos.db\n")
        git(c.parent, "init", "-q", "-b", "main", str(c))
        git(c, "add", ".")
        git(c, "commit", "-qm", "uno")
        if remoto:
            lejos = self.b / f"{nombre}.git"
            git(self.b, "init", "-q", "--bare", str(lejos))
            git(c, "remote", "add", "origin", str(lejos))
            git(c, "push", "-q", "-u", "origin", "main")
        return c

    def test_los_proyectos_de_git(self):
        self.poner(self.repo("subido") / "datos.db", "d")          # Git no lo guarda, así que se cuenta aparte
        self.repo("nunca", remoto=False)
        c = self.repo("a medias")
        (c / "nuevo.txt").write_text("x")
        git(c, "commit", "-qm", "dos", "--allow-empty")
        r, e = self.mirar()
        self.assertEqual(e, {"subido": ("copia", "git"), "subido/datos.db": ("solo", ""), "nunca": ("solo", ""), "a medias": ("solo", ""), "a medias/nuevo.txt": ("solo", "")})
        self.assertEqual({os.path.basename(p["ruta"]): p["motivos"] for p in r["proyectos"]}, {"nunca": [("sin_remoto", 0)], "a medias": [("sin_subir", 1), ("cambios", 1)]})

    def test_una_descarga_recortada_no_es_un_commit_sin_subir(self):
        c = self.repo("origen")
        git(c, "tag", "v1")
        git(c, "push", "-q", "origin", "v1")
        shutil.rmtree(c, onerror=lambda f, r, _: (os.chmod(r, 0o700), f(r)))
        git(self.a, "clone", "-q", "--depth", "1", "-b", "v1", (self.b / "origen.git").as_uri(), str(self.a / "bajado"))
        self.assertEqual(self.mirar()[1], {"bajado": ("copia", "git")})

    def test_un_proyecto_no_puede_ejecutar_nada(self):
        c, marca = self.repo("trampa"), self.b / "ejecutado"
        orden = f"echo x > '{marca.as_posix()}'"
        git(c, "config", "core.fsmonitor", orden)
        (c / "leeme.pdf").write_text("cambio")
        self.assertEqual(self.mirar()[1]["trampa"][0], "solo")
        git(c, "config", "filter.malo.clean", orden)
        (c / ".gitattributes").write_text("* filter=malo\n")
        self.assertEqual(self.mirar()[1]["trampa"][0], "duda")
        self.assertFalse(marca.exists())

    def test_no_cambia_nada(self):
        self.repo("subido")
        self.poner(self.a / "foto.jpg")
        self.poner(self.b / "foto.jpg")

        def huellas():
            return {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for r in (self.a, self.b) for p in r.rglob("*")}
        antes = huellas()
        self.mirar()
        self.assertEqual(huellas(), antes)

    def test_si_no_termina_de_buscar_lo_dice(self):
        self.poner(self.a / "a.jpg")
        self.poner(self.b / "x/y.jpg", "b")
        cortados = buscar.copias([archivo(ruta=str(self.a / "a.jpg"), tam=200_000)], [(str(self.b), "B", -1)], lambda _: True, lambda: None)
        self.assertEqual(cortados, ["B"])


class Discos(unittest.TestCase):
    def test_windows_junta_las_letras_del_mismo_disco(self):
        self.assertEqual(windows.leer_discos(struct.pack("<II", 2, 0) + struct.pack("<IIqq", 3, 0, 0, 1) + struct.pack("<IIqq", 1, 0, 0, 1)), {1, 3})
        self.assertEqual(windows.leer_discos(b""), frozenset())
        self.assertEqual(windows.leer_modelo(struct.pack("<5I", 0, 0, 0, 0, 24) + b"\0" * 4 + b"ACME  SSD 1TB  \0basura"), "ACME SSD 1TB")

    def test_windows_un_disco_virtual_esta_donde_esta_su_archivo(self):
        aparatos = {"C:": (17, 4), "Volume{c}": (17, 4), "V:": (15, 5), "W:": (15, 6), "X:": (15, 7), "Y:": (15, 8), "Z:": (15, 9), "D:": (11, 1)}          # tipo de conexión y número que le da Windows

        def pedir(volumen, orden, entrada=b""):
            tipo, numero = aparatos[volumen]
            return struct.pack("<II", 1, 0) + struct.pack("<IIqq", numero, 0, 0, 1) if orden == 0x560000 else bytes(28) + struct.pack("<II", tipo, 0)

        with mock.patch.multiple(windows, _pedir=pedir, _anfitriones={"V:": ["Volume{c}"], "W:": ["V:"], "X:": ["D:", "Volume{c}"], "Y:": ["D:", ""], "Z:": [None]}.get):
            self.assertEqual([windows._fisicos(v) for v in ("C:", "V:")], [{4}, {4}])
            self.assertEqual(windows._fisicos("W:"), {4}, "un disco virtual adentro de otro")
            self.assertEqual(windows._fisicos("X:"), {1, 4}, "su archivo depende de otro que está en otro disco: se pierde con cualquiera de los dos")
            self.assertEqual(windows._fisicos("Y:"), frozenset(), "si falta saber dónde está una parte, no sirve como prueba")
            self.assertEqual(windows._fisicos("Z:"), {windows.EN_RED}, "su archivo está en la red: no se pierde con ningún disco de acá")

    def test_reconoce_una_carpeta_de_red_de_esta_misma_pc(self):
        for servidor, es in (("localhost", True), ("127.0.0.1", True), (socket.gethostname(), True), ("WSL$", True), ("", False), ("192.0.2.1", False), ("no-existe.invalid", False)):
            self.assertEqual(buscar.esta_pc(servidor), es, servidor)
        for ruta, servidor in ((r"\\nas\fotos", "nas"), ("\\\\?\\UNC\\nas\\fotos", "nas"), (r"\\nas@SSL\web", "nas"), ("\\\\?\\Volume{c}\\", ""), ("\\\\.\\C:", ""), ("", "")):
            self.assertEqual(windows._servidor(ruta), servidor, ruta)
        with mock.patch.object(buscar, "esta_pc", "yo".__eq__), mock.patch.object(linux, "_texto", return_value=""):
            for tipo, fuente, es in (("nfs4", "yo:/datos", True), ("nfs4", "[yo]:/datos", True), ("cifs", "//yo/datos", True), ("fuse.sshfs", "ana@yo:", True), ("davfs", "https://yo/datos", True), ("nfs4", "nas:/yo", False), ("cifs", "//nas/yo", False), ("fuse.rclone", "yo:", False), ("virtiofs", "yo", False), ("ext4", "yo", False)):
                self.assertEqual(linux._de_esta_pc({"tipo": tipo, "fuente": fuente}), es, fuente)

    def test_linux_una_carpeta_de_red_propia_no_es_otro_disco(self):
        montajes = "1 0 0:9 / /nas rw - nfs4 nas:/fotos rw\n2 1 0:8 / /eco rw - nfs4 yo:/datos rw\n"
        with mock.patch.object(buscar, "esta_pc", "yo".__eq__), mock.patch.object(linux, "_texto", lambda r: montajes if r.endswith("mountinfo") else ""), mock.patch.object(linux.os.path, "realpath", str):
            self.assertEqual([d["id"] for d in linux.discos() if d["red"]], ["/nas"])
            self.assertEqual([linux.otro_disco(r, {"todo": ["/datos"]}) for r in ("/nas/web.git", "/eco/web.git")], [True, False])

    @unittest.skipUnless(os.name == "nt", "conecta una carpeta de red de Windows")
    def test_windows_una_carpeta_de_red_de_esta_pc_no_es_otro_disco(self):
        letra = next(f"{x}:" for x in "ZYXWVUTSRQ" if not os.path.exists(f"{x}:\\"))
        ruta = rf"\\localhost\{os.environ['SystemDrive'][0]}$"
        if subprocess.run(["net", "use", letra, ruta, "/persistent:no"], check=False, capture_output=True).returncode:
            self.skipTest("esta PC no comparte sus discos")
        try:
            lugares = [x for d in windows.discos() for x in d["todo"]]
            self.assertNotIn(letra + "\\", lugares)
            self.assertEqual([windows.otro_disco(r, windows.discos()[0]) for r in (letra + r"\web.git", ruta + r"\web.git")], [False, False])
            with mock.patch.object(buscar, "esta_pc", return_value=False):          # la misma carpeta, si fuera de otra computadora
                self.assertIn(letra + "\\", [x for d in windows.discos() if d["red"] for x in d["todo"]])
                self.assertEqual([windows.otro_disco(r, windows.discos()[0]) for r in (letra + r"\web.git", ruta + r"\web.git")], [True, True])
        finally:
            subprocess.run(["net", "use", letra, "/delete", "/y"], check=True, capture_output=True)

    @unittest.skipUnless(os.name == "nt", "lee los discos de Windows")
    def test_windows_muestra_su_disco_aunque_sea_virtual_y_no_sepa_donde_esta(self):
        with mock.patch.multiple(windows, _es_virtual=lambda _: True, _anfitriones=lambda _: []):
            self.assertEqual([g["todo"] for g in windows.discos() if not g["red"]], [[os.environ["SystemDrive"] + "\\"]])

    @unittest.skipUnless(os.name == "nt" and ctypes.windll.shell32.IsUserAnAdmin(), "conecta un disco virtual: necesita administrador")
    def test_windows_junta_un_disco_virtual_de_verdad(self):
        with tempfile.TemporaryDirectory() as d:
            vhd, guion = os.path.join(os.path.realpath(d), "prueba.vhd"), Path(d, "guion.txt")
            por_red = rf"\\localhost\{vhd[0]}${vhd[2:]}"

            guion.write_text(f'create vdisk file="{vhd}" maximum=64 type=expandable\nselect vdisk file="{vhd}"\nattach vdisk\ncreate partition primary\nformat fs=ntfs quick\nassign\n', encoding="ascii")
            antes = {x for g in windows.discos() for x in g["todo"]}
            try:
                r = subprocess.run(["diskpart", "/s", str(guion)], check=False, capture_output=True, text=True, errors="replace")
                self.assertEqual(r.returncode, 0, r.stdout)
                suyo = next(g for g in windows.discos() if set(g["todo"]) - antes)
                self.assertIn(os.path.splitdrive(os.path.abspath(d))[0].upper() + "\\", suyo["todo"])
            finally:
                # no con diskpart: Microsoft pide 15 segundos entre dos usos seguidos
                subprocess.run(["powershell", "-NoProfile", "-Command", f"Dismount-DiskImage -ImagePath '{vhd}' -ErrorAction Stop"], check=True)
            # el mismo archivo, pero abierto desde una carpeta de red de esta PC
            subprocess.run(["powershell", "-NoProfile", "-Command", f"Mount-DiskImage -ImagePath '{por_red}' -ErrorAction Stop"], check=True)
            try:
                letra = next(f"{x}:" for x in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{x}:\\") and f"{x}:\\" not in antes)
                self.assertEqual(windows._anfitriones(letra), [""])
                self.assertNotIn(letra + "\\", [x for g in windows.discos() for x in g["todo"]])
                with mock.patch.object(buscar, "esta_pc", return_value=False):
                    self.assertEqual(windows._fisicos(letra), {windows.EN_RED})
            finally:
                subprocess.run(["powershell", "-NoProfile", "-Command", f"Dismount-DiskImage -ImagePath '{por_red}' -ErrorAction Stop"], check=True)

    def test_linux_lee_los_montajes_sin_repetir(self):
        r = linux.leer_montajes("1 0 8:2 / / rw - ext4 /dev/sda2 rw\n2 1 8:2 / /var/x rw shared:1 - ext4 /dev/sda2 rw\n3 1 8:17 / /media/Mis\\040fotos rw - ext4 /dev/sdb1 rw\n4 1 0:9 / /nas rw - nfs4 nas:/fotos rw\nbasura\n")
        self.assertEqual([(m["donde"], m["tipo"]) for m in r], [("/", "ext4"), ("/media/Mis fotos", "ext4"), ("/nas", "nfs4")])

    def test_linux_no_mira_dos_veces_ni_lo_de_otro_disco(self):
        self.assertEqual(linux.elegir(["/home/ana", "/home/ana/datos", "/srv", "/nas"], ["/", "/home"], ["/", "/home", "/srv"]), ["/home/ana", "/nas"])

    @unittest.skipIf(os.name == "nt", "necesita enlaces")
    def test_linux_atraviesa_lvm_y_particiones(self):
        with tempfile.TemporaryDirectory() as d:
            b = Path(d, "block")
            (b / "dm-0/slaves").mkdir(parents=True)
            (Path(d) / "sda/sda1/slaves").mkdir(parents=True)
            (Path(d) / "sda/sda1/partition").touch()
            (b / "sda1").symlink_to(Path(d) / "sda/sda1")
            (b / "dm-0/slaves/sda1").symlink_to(b / "sda1")
            self.assertEqual(linux.fisicos("/dev/dm-0", b), {"sda"})

    def test_se_nombra_como_uno_quiera(self):
        e = programa.Equipo(textos.TEXTOS["es"])
        e.discos = [{"id": "C", "nombre": "C:", "red": False, "todo": ["C:\\"]}, {"id": "sda", "nombre": "/ + /home", "red": False, "todo": ["/", "/home"]}]
        self.assertEqual([e.cual(x) for x in ("c", "C:", "C:\\", "/", "/home/", "/dev/sda")], ["C"] * 3 + ["sda"] * 3)
        with self.assertRaises(ValueError):
            e.cual("Z:")

    def test_sin_discos_lo_dice(self):
        e = programa.Equipo(textos.TEXTOS["es"])
        with mock.patch.object(programa.sistema, "discos", return_value=[]), self.assertRaises(ValueError) as x:
            e.leer()
        self.assertEqual(textos.decir(e.t, x.exception), "No encontré ningún disco para mirar.")

    def test_los_de_este_equipo(self):
        propios = [d for d in programa.sistema.discos() if not d["red"]]
        self.assertTrue(propios)
        self.assertEqual(len({d["id"] for d in propios}), len(propios))


RESULTADO = {**motor.resumen([archivo(), archivo("base", ruta="/casa/ana/x/ventas.db"), archivo(estado="copia"), archivo("video", "duda")], ["/casa/ana"]), "archivos": [archivo(), archivo(estado="copia"), archivo("video", "duda"), archivo("servidor", "duda", ruta="/var/lib/mysql", donde="MySQL")],
             "cerradas": 2, "cortados": ["G:"], "programas": ["Veeam"], "otros": [], "proyectos": [archivo("proyecto", ruta="/casa/ana/web", motivos=[("sin_subir", 3)])]}
RESULTADO["disco"] = motor.disco(RESULTADO)
DISCO = {"id": "C", "nombre": "C:", "modelo": "ACME", "tam": 10**12, "red": False, "todo": ["C:\\"], "raices": [], "bases": []}


class EnWindowsNoHayConsola(unittest.TestCase):
    def test_siempre_abre_la_ventana(self):
        for orden in ([], ["--consola"]):
            with mock.patch.object(programa, "WINDOWS", True), mock.patch.object(programa.os, "system"), mock.patch("headcrash.ventana.Ventana.abrir", return_value=2) as ventana, mock.patch.object(consola, "abrir") as terminal_, mock.patch.object(terminal, "sirve", return_value=True), mock.patch.object(sys, "argv", ["headcrash", *orden]):
                self.assertEqual(programa.main(), 2)
            ventana.assert_called_once()
            terminal_.assert_not_called()


class Textos(unittest.TestCase):
    def test_los_dos_idiomas_dicen_lo_mismo(self):
        def claves(d, antes=""):
            return {k2 for k, v in d.items() for k2 in (claves(v, f"{antes}{k}.") if isinstance(v, dict) else {(antes + k, str(v).count("{}"), len(v) if isinstance(v, list) else 0)})}
        self.assertEqual(claves(textos.TEXTOS["es"]), claves(textos.TEXTOS["en"]))

    def test_cada_tipo_tiene_nombre_y_orden(self):
        self.assertEqual(set(motor.ORDEN), set(textos.TEXTOS["es"]["tipos"]))
        self.assertLessEqual(set(motor.TIPO.values()), set(motor.ORDEN))

    def test_el_informe_dice_lo_que_no_se_puede_asegurar(self):
        i = textos.informe(textos.TEXTOS["es"], RESULTADO)
        self.assertEqual([(x["n"], x["que"]) for x in i["perdes"]], [("1", "foto"), ("1", "base de datos")])
        self.assertEqual(i["proyectos"][0]["que"], "3 commits sin subir")
        todo = " ".join(i["avisos"])
        for parte in ("/var/lib/mysql", "OneDrive, 1 video", "Veeam", "G:", "2 carpetas"):
            self.assertIn(parte, todo)

    def test_la_respuesta_nunca_promete_una_copia_que_no_comprobo(self):
        def respuesta(idioma, *archivos):
            r = {**motor.resumen(list(archivos), []), "archivos": list(archivos), "cerradas": 0, "cortados": [], "programas": [], "otros": ["E:"], "proyectos": []}
            return textos.informe(textos.TEXTOS[idioma], {**r, "disco": motor.disco(r)})["respuesta"]
        duda, copia = archivo(estado="duda", donde="Dropbox"), archivo(estado="copia", donde="E:")
        self.assertEqual([respuesta("es", *x)["tipo"] for x in ([], [copia], [duda, copia], [archivo(), duda])], ["vacio", "nada", "duda", "pierde"])
        a = respuesta("es", duda, copia)
        self.assertEqual((a["palabra"], a["que"]), ("1", "archivo sin comprobar"))
        self.assertNotIn(textos.TEXTOS["es"]["ui"]["nada2"], a["frases"])
        self.assertEqual(respuesta("es", archivo(), archivo("video"), archivo("audio"), archivo("audio")), {"tipo": "pierde", "palabra": "1", "que": "foto", "frases": ["y 1 video y 2 audios."], "total": "Son 4 KB."})
        self.assertEqual(respuesta("en", archivo(), archivo("video"))["frases"], ["and 1 video."])
        self.assertEqual(respuesta("en", archivo("proyecto", tam=0)), {"tipo": "pierde", "palabra": "1", "que": "Git project", "frases": [], "total": ""})
        self.assertEqual((respuesta("es")["palabra"], respuesta("es")["que"]), ("0", "archivos"))

    def test_los_numeros_van_en_su_idioma(self):
        self.assertEqual((textos.cuantos(textos.TEXTOS["es"], "foto", 4312), textos.tam(textos.TEXTOS["es"], 1_500_000_000)), ("4.312 fotos", "1,5 GB"))
        self.assertEqual((textos.cuantos(textos.TEXTOS["en"], "foto", 4312), textos.tam(textos.TEXTOS["en"], 1_500_000_000)), ("4,312 photos", "1.5 GB"))


class LaVentana(unittest.TestCase):
    def setUp(self):
        self.e = programa.Equipo(textos.TEXTOS["es"])
        self.e.discos, self.e.mirar, self.sigue = [DISCO], self.mirar, threading.Event()
        self.v = Ventana(self.e, "es", None)
        s = ThreadingHTTPServer(("127.0.0.1", 0), self.v._pedidos())
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.base = f"http://127.0.0.1:{s.server_address[1]}/"

    def mirar(self, cual):
        self.sigue.wait(5)
        next(d for d in self.e.propios() if d["id"] == cual)
        self.e.vistos, self.e.crudos[cual] = 1234, dict(RESULTADO)
        return self.e.crudos[cual]

    def pedir(self, ruta, datos=None):
        with urllib.request.urlopen(self.base + self.v.clave + "/" + ruta, None if datos is None else json.dumps(datos).encode()) as r:
            return r.read()

    def test_solo_contesta_con_la_clave_y_por_la_direccion_local(self):
        self.assertIn(b"Headcrash", self.pedir(""))
        self.assertEqual(json.loads(self.pedir("inicio")), {"listo": False, "falla": "", "discos": [{"id": "C", "nombre": "C:", "detalle": "ACME · 1,0 TB"}], "mirando": ""})
        self.assertEqual(json.loads(self.pedir("idioma", {"a": "en"}))["fallo"], "It failed.")
        self.assertIn(b'lang="en"', self.pedir(""))
        self.assertNotIn(b"__", self.pedir(""))          # no quedó ningún hueco sin llenar
        for url, cabecera in ((self.base + "otra/", {}), (self.base + self.v.clave + "/", {"Host": "malo.example"})):
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(url, headers=cabecera))
            e.exception.close()

    def seguir(self):
        self.sigue.set()
        self.v.tarea.hilo.join()

    def falla(self, datos):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.pedir("mirar", datos)
        with e.exception as r:
            return json.loads(r.read())["error"]

    def test_mira_un_disco_y_avisa_por_donde_va(self):
        self.e.vistos, self.e.fase = 99, "copias"          # lo que quedó de la búsqueda anterior no se cuenta en esta
        self.assertEqual(json.loads(self.pedir("mirar", {"disco": "C"})), {"listo": False, "disco": "C", "fase": "mirando", "vistos": 0})
        self.assertEqual(json.loads(self.pedir("inicio"))["mirando"], "C")          # la página se recargó: sigue con ese
        self.assertEqual(json.loads(self.pedir("mirar", {"disco": "E"}))["disco"], "C")
        self.seguir()
        r = json.loads(self.pedir("mirar", {"disco": "C"}))
        self.assertEqual((r["listo"], r["vistos"], r["respuesta"]["palabra"], r["respuesta"]["que"]), (True, 1234, "1", "foto"))
        self.pedir("idioma", {"a": "en"})
        r = json.loads(self.pedir("mirar", {"disco": "C"}))
        self.assertEqual((r["listo"], r["respuesta"]["que"], json.loads(self.pedir("inicio"))["mirando"]), (True, "photo", ""))

    def test_una_falla_se_dice_en_el_idioma_de_ahora_y_se_puede_volver_a_mirar(self):
        self.pedir("mirar", {"disco": "../x"})
        self.seguir()
        self.assertEqual(self.falla({"disco": "../x"}), "No encontré el disco «../x». Los que hay: C:.")
        self.assertEqual(json.loads(self.pedir("idioma", {"a": "en"}))["falla"], "I could not find the drive “../x”. Available: C:.")
        self.e.crudos["C"] = dict(RESULTADO)
        with mock.patch.object(self.e, "mirar", side_effect=OSError("roto")):
            self.pedir("mirar", {"disco": "C", "otra": True})
            self.v.tarea.hilo.join()
        self.assertEqual(self.falla({"disco": "C"}), "roto")          # el «No se pudo» ya va en grande
        self.assertFalse(json.loads(self.pedir("mirar", {"disco": "C"}))["listo"])          # la respuesta vieja no vuelve como si fuera de ahora
        self.seguir()
        self.assertTrue(json.loads(self.pedir("mirar", {"disco": "C"}))["listo"])
        self.assertEqual(json.loads(self.pedir("inicio"))["falla"], "")

    def test_un_disco_que_se_desconecta_se_nombra_como_se_lo_veia(self):
        self.e.discos = [DISCO, {**DISCO, "id": "sdb", "nombre": "/mnt/fotos"}]

        def se_fue(_):
            self.e.discos = [DISCO]
            raise StopIteration
        with mock.patch.object(self.e, "mirar", side_effect=se_fue):
            for _ in range(2):          # la segunda vez ya no está en la lista
                self.pedir("mirar", {"disco": "sdb"})
                self.v.tarea.hilo.join()
                self.assertEqual(self.falla({"disco": "sdb"}), "No encontré el disco «/mnt/fotos». Los que hay: C:.")

    def test_si_no_se_pueden_leer_los_discos_lo_dice(self):
        with mock.patch.object(self.e, "leer", side_effect=RuntimeError("x")):
            self.v.leer()
        r = json.loads(self.pedir("inicio"))
        self.assertEqual((r["listo"], r["falla"]), (True, "x"))


class EnLaTerminal(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "en Windows no hay head")
    def test_si_head_corta_la_salida_no_es_un_error(self):
        codigo = "import sys; from headcrash import __main__ as p; p.main = lambda: print('x\\n' * 100000) or 0; sys.exit(p.correr())"
        r = subprocess.run(["bash", "-o", "pipefail", "-c", '"$0" -c "$1" | head -1', sys.executable, codigo], capture_output=True, text=True, check=False)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "x\n", ""))

    def test_un_nombre_no_le_puede_dar_ordenes_a_la_terminal(self):
        self.assertEqual((terminal.limpiar("a\x1b[2Jb\n名"), programa.limpio("a\x1b[2Jb")), ("a[2Jb?", "a[2Jb"))

    def test_la_salida_de_texto(self):
        for idioma, t in textos.TEXTOS.items():
            e, salida = programa.Equipo(t), io.StringIO()
            e.discos, e.crudos["C"] = [DISCO], RESULTADO
            with contextlib.redirect_stdout(salida):
                self.assertEqual(programa.mostrar(e, "C"), 0)
            self.assertIn("base de datos" if idioma == "es" else "database", salida.getvalue())
            dudas = [archivo(estado="duda", donde="Dropbox")]
            e.crudos["C"] = {**RESULTADO, **motor.resumen(dudas, []), "archivos": dudas, "proyectos": []}
            with contextlib.redirect_stdout(io.StringIO()) as salida:
                programa.mostrar(e, "C")
            self.assertIn("1 " + t["ui"]["sin_comprobar"][0], salida.getvalue())
            self.assertNotIn(t["ui"]["nada"], salida.getvalue())


if __name__ == "__main__":
    unittest.main()
