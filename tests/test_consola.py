"""La consola sin terminal: qué dibuja, qué dice y qué busca. En Linux, además, una terminal de verdad para ver que quede como estaba."""
from __future__ import annotations

import contextlib
import os
import random
import re
import sys
import threading
import time
import unittest
from collections import Counter
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from headcrash import __main__ as programa
from headcrash import consola, motor, terminal, textos


def disco(id_, nombre, red=False):
    return {"id": id_, "nombre": nombre, "modelo": "ACME", "tam": 10**12, "red": red, "todo": [nombre], "raices": [], "bases": []}


def archivos(estado, carpeta, **tipos):
    return [{"tipo": t, "estado": estado, "donde": "" if estado == "solo" else "Nube Norte", "ruta": f"/casa/{carpeta}/{t}{i}", "tam": 10**6, "proyecto": ""} for t, n in tipos.items() for i in range(n)]


def proyecto(n):
    return {"tipo": "proyecto", "estado": "solo", "donde": "", "ruta": f"/casa/proyecto-{n}", "tam": 0, "proyecto": "", "motivos": [("sin_subir", 7)]}


DISCOS = [disco("a", "/ + /casa"), disco("n", "/mnt/red", red=True), disco("b", "/mnt/copias")]
HAY = {"pierde": archivos("solo", "Viajes", foto=60, video=2) + archivos("solo", "Tesis", documento=9) + archivos("copia", "x", foto=90) + archivos("duda", "y", foto=20), "duda": archivos("copia", "x", foto=9) + archivos("duda", "y", foto=5), "nada": archivos("copia", "x", foto=9), "vacio": []}


class Falso(programa.Equipo):
    """El equipo de verdad, con los discos y lo encontrado puestos a mano. Cuenta cuántas veces se buscó."""

    def __init__(self, idioma="es", hay="pierde", discos=DISCOS, falla=None, proyectos=()):
        super().__init__(textos.TEXTOS[idioma])
        self.hay, self.conectados, self.falla, self.proyectos, self.veces, self.sigue = hay, discos, falla, list(proyectos), 0, threading.Event()
        self.sigue.set()

    def leer(self):
        if self.falla == "leer":
            raise OSError("no contestan")
        self.discos = self.conectados

    def mirar(self, cual):
        self.veces, self.vistos, self.fase, self.discos = self.veces + 1, 0, "mirando", list(self.conectados)
        self.sigue.wait(20)
        if self.falla:
            raise self.falla
        next(d for d in self.propios() if d["id"] == cual)          # como el de verdad, cuando ya no está
        todos = (HAY[self.hay] if isinstance(self.hay, str) else self.hay) + self.proyectos
        r = {**motor.resumen(todos, ["/casa"]), "archivos": todos, "cerradas": 0, "cortados": [], "programas": [], "otros": ["/mnt/copias"], "proyectos": self.proyectos}
        self.crudos[cual] = {**r, "disco": motor.disco(r)}


def abrir(e, medida, colores=256):
    return consola.Consola(SimpleNamespace(tamano=lambda: medida, colores=colores, ensuciar=lambda: None), e)


def adelantar(c, hasta, fases=None):
    """Adelanta el reloj hasta que se cumpla. Anota las fases por las que pasó."""
    limite = time.monotonic() + 60
    while not hasta():
        if time.monotonic() > limite:
            raise AssertionError(f"quedó en {c.fase}")
        c.pintar(0.3)
        c.desde -= 0.3
        if fases is not None and c.fase != (fases or [""])[-1]:
            fases.append(c.fase)
        time.sleep(0.002)
    return c.pintar(0.1)


def elegir(c):
    return adelantar(c, lambda: not c.tarea and (c.chica or "neutra" in c.m.capas))


def hasta_el_final(c):
    """Mira el disco elegido. Devuelve la pantalla y las fases por las que pasó."""
    elegir(c)
    c.tocar("enter")
    fases = [c.fase]
    adelantar(c, lambda: c.fase == "final" and c.lista_final(), fases)
    c.chispas = []
    return c.pintar(0.1), fases


def texto(z, cols):
    return "\n".join("".join(q[0] for q in z[i:i + cols]) for i in range(0, len(z), cols))


def informe(c):
    return " ".join(q[1] for linea in c.informe(90) for q in linea if q[3] is not None)


def contraste(a, b):
    luz = [sum(k * ((v / 12.92) if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for k, v in zip((0.2126, 0.7152, 0.0722), (x / 255 for x in c))) + 0.05 for c in (a, b)]
    return max(luz) / min(luz)


def sale(color, fondo):
    """El color que muestra una terminal de 16: los fondos son solo ocho."""
    n = int(terminal.codigo(color, fondo, 16, -1)) - 10 * fondo
    return terminal.VGA[n - 30 if n < 90 else n - 82]


class Pantallas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):          # con menos lugares para el brazo, y cada ciudad dibujada una sola vez para todas las pruebas
        hechas, capa = {}, consola.Capa

        def una_vez(m, sectores, torres, rota=False):
            clave = m, tuple(sectores), repr(torres), rota
            hechas[clave] = hechas.get(clave) or capa(m, sectores, torres, rota)
            return hechas[clave]
        parche = mock.patch.multiple(consola, Medidas=lru_cache(maxsize=None)(consola.Medidas), Capa=una_vez, RONDA=3, RASPADAS=3)
        parche.start()
        cls.addClassCleanup(parche.stop)

    def se_lee(self, c, z):
        self.assertEqual((len(z), {len(q) for q in z}, {len(q[0]) for q in z}), (c.cols * c.filas, {4}, {1}))
        letras = {q[1:3] for q in z if q[3] is not False and q[0] not in terminal.CUARTOS and q[0] != "■"}
        self.assertEqual([q for q in letras if contraste(*((sale(q[0], False), sale(q[1], True)) if c.p.colores == 16 else q)) < 4.5], [])

    def test_cada_respuesta_en_cada_tamano_y_los_dos_idiomas(self):
        for medida in ((1, 1), (40, 12), (60, 18), (80, 24), (80, 40)):
            e = Falso()
            c = abrir(e, medida, 16 if medida[0] == 60 else 256)
            for tipo in (*HAY, "fallo"):
                e.hay, e.falla = (tipo, None) if tipo in HAY else ("nada", OSError("se rompió"))
                hasta_el_final(c)
                for _ in textos.TEXTOS:
                    c.tocar("e")
                    with self.subTest(medida=medida, idioma=e.t["consola"]["volver"], tipo=tipo):
                        self.assertEqual(c.i["tipo"], tipo)
                        z = c.pintar(0.1)
                        self.se_lee(c, z)
                        dice = texto(z, medida[0])
                        if medida[0] >= 40:
                            self.assertIn(c.i["antes"][:36], dice)
                            self.assertIn(c.i["frase"].split()[0], dice)
                            if (medida[0], tipo) == (60, "duda"):          # con 16 colores no se lee dibujada: va escrita
                                self.assertIn(c.i["que"], dice)
                            self.assertIn(" Q  " + e.t["consola"]["teclas"][4][1], dice)
                        for k in ("inicio", "avpag", "fin"):
                            c.tocar(k)
                            self.se_lee(c, c.pintar(0.1))
                        if not c.chica and c.arriba >= c.cabe:          # con el informe arriba de todo, la respuesta sigue a la vista
                            self.assertIn(f"{c.i['palabra']} {c.i['que']}".strip(), texto(c.pintar(0.1), medida[0]))
                        c.tocar("inicio")

    def test_las_fases_y_cuando_hay_golpe(self):
        for hay, fases in (("pierde", ["busca", "choque", "final"]), ("duda", ["busca", "final"]), ("nada", ["busca", "final"]), ("vacio", ["busca", "final"])):
            self.assertEqual(hasta_el_final(abrir(Falso(hay=hay), (60, 18)))[1], fases, hay)

    def test_una_falla_se_dice_una_sola_vez_y_se_puede_volver_a_probar(self):
        e = Falso(falla=OSError("se rompió"))
        c = abrir(e, (80, 24))
        z, _ = hasta_el_final(c)
        self.assertEqual((c.i["palabra"], c.i["frase"], "se rompió" in texto(z, 80)), ("No se pudo.", "se rompió", True))
        c.tocar("e")
        self.assertEqual((c.i["palabra"], c.i["frase"]), ("It failed.", "se rompió"))
        e.falla = None
        self.assertEqual((hasta_el_final(c)[1][-1], c.i["tipo"], e.veces), ("final", "pierde", 2))
        e.falla = OSError("se rompió")          # la respuesta de antes no vuelve como si fuera de ahora
        hasta_el_final(c)
        c.tocar("der")
        c.tocar("izq")
        self.assertEqual((c.i, c.fase, e.crudos), (None, "elegir", {}))

    def test_si_no_se_pueden_leer_los_discos_se_dice_y_enter_vuelve_a_leer(self):
        for medida in ((80, 24), (40, 12)):
            e = Falso(falla="leer")
            c = abrir(e, medida)
            z = adelantar(c, lambda c=c: c.fase == "final" and c.lista_final())
            self.assertIn("no contestan", texto(z, medida[0]))
            c.tocar("der")
            e.falla = None
            c.tocar("enter")
            self.assertIn("/mnt/copias", texto(elegir(c), medida[0]))
            self.assertEqual((c.fase, c.disco["id"], e.veces), ("elegir", "a", 0))

    def test_la_ciudad_sube_con_la_cuenta_y_el_golpe_espera_la_respuesta(self):
        e = Falso()
        e.sigue.clear()
        c = abrir(e, (80, 24))
        elegir(c)
        c.tocar("enter")

        def torres():
            for _ in range(30):
                c.pintar(0.1)
            return sum(c.subio >= w for w in c.m.capas["neutra"][1])
        c.desde -= 30          # mucho más que la entrada
        antes, veces = torres(), []
        for fase, vistos in (("mirando", 3000), ("mirando", 400_000), ("proyectos", 400_001), ("copias", 900_000)):
            e.fase, e.vistos = fase, vistos
            veces.append(torres())
            dice = texto(c.pintar(0.1), 80)
            self.assertIn(textos.TEXTOS["es"]["ui"][fase], dice)
            self.assertIn(textos.numero(e.t, vistos) + " archivos", dice)
        self.assertEqual([antes, *veces], sorted({antes, *veces}))
        self.assertEqual((c.fase, c.toma), ("busca", 0))
        for k in ("enter", "der", "enter"):          # de a una búsqueda
            c.tocar(k)
        self.assertEqual((e.veces, c.disco["id"]), (1, "a"))
        e.sigue.set()
        fases = []
        adelantar(c, lambda: c.fase == "final", fases)
        self.assertEqual(fases, ["busca", "choque", "final"])

    def test_aunque_conteste_enseguida_se_ve_la_busqueda(self):
        c = abrir(Falso(), (60, 18))
        elegir(c)
        c.tocar("enter")
        limite = time.monotonic() + 30
        while not (c.i and c.lista_final()) and time.monotonic() < limite:
            c.pintar(0.1)
            time.sleep(0.005)
        c.desde = time.monotonic() - consola.BUSCA + consola.SUBE + 0.5
        for _ in range(40):
            c.pintar(0.1)
        self.assertEqual((c.fase, c.toma), ("busca", 0))

    def test_enter_antes_de_que_este_la_ciudad(self):
        c = abrir(Falso(), (77, 25))          # una medida que ninguna otra prueba dejó dibujada
        while not c.disco:
            c.pintar(0.1)
        c.tocar("enter")
        adelantar(c, lambda: c.fase == "final" and c.lista_final())
        self.assertEqual({"vacio", "giro", "neutra"} - set(c.m.capas), set())
        c.m.capas.pop(c.r["clave"])          # un dibujo de la búsqueda anterior que terminó tarde
        self.assertFalse(c.lista_final())
        c.pintar(0.1)

    def test_cambia_de_idioma_sin_buscar_de_nuevo(self):
        e = Falso()
        c = abrir(e, (80, 24))
        self.assertIn(" E  English", texto(elegir(c), 80))
        c.tocar("e")
        self.assertIn("Which drive breaks?", texto(c.pintar(0.1), 80))
        hasta_el_final(c)
        for quiero in ("60 fotos", "60 photos"):
            desde = c.desde
            c.tocar("e")
            self.assertEqual((e.veces, c.fase, c.desde, f"{c.i['palabra']} {c.i['que']}", c.lista_final()), (1, "final", desde, quiero, True))
        c.tocar("enter")
        for fase in ("busca", "choque"):          # y con la búsqueda y el golpe andando
            adelantar(c, lambda fase=fase: c.fase == fase and c.i)
            c.tocar("e")
        adelantar(c, lambda: c.fase == "final" and c.lista_final())
        self.assertEqual((e.veces, c.i["que"], c.tocar("q")), (2, "photos", True))

    def test_un_disco_ya_mirado_se_muestra_sin_buscar(self):
        for medida in ((60, 18), (40, 12)):
            e = Falso()
            c = abrir(e, medida)
            hasta_el_final(c)
            c.tocar("der")
            self.assertEqual((c.fase, c.disco["id"], c.i), ("elegir", "b", None))
            e.hay = "nada"
            hasta_el_final(c)
            for k, tipo in (("izq", "pierde"), ("der", "nada")):
                c.tocar(k)
                self.assertEqual((c.fase, c.i["tipo"], e.veces), ("final", tipo, 2))
                adelantar(c, c.lista_final)
            e.hay = "vacio"
            hasta_el_final(c)          # ENTER, en cambio, busca otra vez
            self.assertEqual((c.i["tipo"], e.veces), ("vacio", 3))

    def test_ninguno_uno_u_ocho_discos(self):
        t = textos.TEXTOS["es"]["consola"]
        for medida in ((80, 24), (61, 40), (40, 12)):
            e = Falso(discos=DISCOS[1:2])
            c = abrir(e, medida)
            dice = texto(elegir(c), medida[0])
            self.assertEqual((t["volver"] in dice, "/mnt/red" in dice), (True, False))          # los de red no se miran
            e.conectados = DISCOS[:1]
            c.tocar("enter")          # se conectó uno
            dice = texto(elegir(c), medida[0])
            self.assertEqual((t["teclas"][1][1] in dice, t["teclas"][0][1] in dice, "/ + /casa" in dice, e.veces), (True, False, True, 0))
            c = abrir(Falso(discos=[disco(str(n), f"/mnt/disco-{n}-{'largo' * 30}") for n in range(8)]), medida)
            elegir(c)
            for n in (*range(1, 8), 0):
                c.tocar("der")
                z = c.pintar(0.1)
                self.assertIn(f"/mnt/disco-{n}-", texto(z, medida[0]))
                self.se_lee(c, z)
            z, _ = hasta_el_final(c)
            self.assertIn("se muere hoy" if medida[0] > 40 else "/mnt/disco-0", texto(z, medida[0]))

    def test_el_disco_se_recuerda_aunque_cambie_la_lista(self):
        e = Falso()
        c = abrir(e, (60, 18))
        elegir(c)
        c.tocar("der")
        e.conectados = [disco("nuevo", "/mnt/nuevo"), *DISCOS]
        hasta_el_final(c)
        self.assertEqual((c.disco["id"], list(e.crudos)), ("b", ["b"]))
        e.conectados = DISCOS[:1]
        dice = texto(hasta_el_final(c)[0], 60)
        self.assertIn("Si /mnt/copias se muere hoy", dice)
        self.assertEqual((c.i["palabra"], c.i["frase"]), ("No se pudo.", "No encontré el disco «/mnt/copias». Los que hay: / + /casa."))
        self.assertIn("No encontré el disco", dice)
        c.tocar("der")
        self.assertEqual((c.disco["id"], c.fase), ("a", "elegir"))

    def test_cambia_de_tamano_en_cualquier_momento(self):
        for fase in ("elegir", "busca", "choque", "final"):
            medida = [(80, 24)]
            c = consola.Consola(SimpleNamespace(tamano=lambda medida=medida: medida[0], colores=256, ensuciar=lambda: None), Falso())
            elegir(c)
            if fase != "elegir":
                c.tocar("enter")
            adelantar(c, lambda c=c, fase=fase: c.fase == fase)
            for otra in ((61, 40), (40, 12), (1, 1), (60, 18)):
                medida[0] = otra
                self.se_lee(c, c.pintar(0.1))
            if fase == "elegir":
                self.assertEqual(c.fase, "elegir")
                c.tocar("enter")
            z = adelantar(c, lambda c=c: c.fase == "final" and c.lista_final())
            self.assertEqual((c.i["tipo"], c.e.veces, len(z)), ("pierde", 1, 1080))

    def test_los_nombres_raros_no_rompen_nada(self):
        raros = [x for n, nombre in enumerate(("a\x1b[2J\x07b", "名" * 90, "e\u0301" * 40 + "\u202e", "sin fin " * 60)) for x in archivos("solo", nombre, foto=9 - n)]
        for medida in ((60, 18), (80, 24), (40, 12)):
            c = abrir(Falso(hay=raros, discos=[disco("a", "/mnt/\x1b]0;x\x07名")]), medida)
            z, _ = hasta_el_final(c)
            for k in ("inicio", *["avpag"] * 9):
                c.tocar(k)
                z = c.pintar(0.1)
                self.se_lee(c, z)
                self.assertFalse(re.search("[\x00-\x09\x0b-\x1f\x7f名\u0301\u202e]", texto(z, medida[0])))

    def test_miles_de_carpetas_no_traban_la_pantalla(self):
        muchas = [x for n in range(6000) for x in archivos("solo", f"carpeta-{n}", foto=1)]
        c = abrir(Falso(hay=muchas, proyectos=[proyecto(n) for n in range(2000)]), (60, 18))
        hasta_el_final(c)
        self.assertLess(len(c.r["torres"]), 120)
        c.tocar("fin")
        empezo = time.monotonic()
        for _ in range(10):
            c.pintar(0.1)
        self.assertLess(time.monotonic() - empezo, 2)
        dice = informe(c)
        self.assertEqual((dice.count("carpeta-"), "5.988 más" in dice, dice.count("proyecto-")), (12, True, 2000))

    def test_si_solo_se_pierden_proyectos_son_ellos_las_torres(self):
        c = abrir(Falso(hay=archivos("copia", "x", foto=3), proyectos=[proyecto(1)]), (80, 24))
        z, _ = hasta_el_final(c)
        self.assertEqual((c.i["palabra"], c.i["que"], " proyecto-1 " in texto(z, 80)), ("1", "proyecto de Git", True))

    def test_las_placas_no_tapan_la_respuesta(self):
        c = abrir(Falso(hay=[x for n in range(4) for x in archivos("solo", "Fotos " * 9 + str(n), foto=900)]), (80, 24))
        z, _ = hasta_el_final(c)
        _, ancho, abajo, _ = c.m.palabra(c.i)
        self.assertIn("Fotos Fotos", texto(z[:-3 * 80], 80))
        self.assertFalse(any(z[y * c.cols + x][3] is not False for y in range(c.m.renglones[1] + 1, int(abajo / 2)) for x in range(c.m.margen, int(c.m.margen + ancho))))

    def test_el_plato_dice_la_verdad(self):
        sectores = motor.disco(motor.resumen(HAY["pierde"], ["/casa"]))
        vistas = Counter(consola.estado_en(sectores, consola.math.tau * (n + 0.5) / 900)[0] for n in range(900))
        for k in ("solo", "duda", "copia"):
            self.assertAlmostEqual(vistas[k] / 10, sectores.count(k), delta=0.5)

    def test_hay_letras_para_todo(self):
        for t in textos.TEXTOS.values():
            u = t["ui"]
            for palabra in (u["cero"], t["fallo"], u["vistos"].format("").strip(), *u["sin_comprobar"], *(x for par in t["tipos"].values() for x in par), textos.numero(t, 1234567890)):
                self.assertGreater(consola.ancho_palabra(palabra), 1, palabra)


class Terminal(unittest.TestCase):
    def test_teclas_y_respuestas(self):
        self.assertEqual(terminal.leer("\x1b[A\x1b[6~qE\r\x0c"), (["arriba", "avpag", "q", "e", "enter", "repintar"], ""))
        self.assertEqual(terminal.leer("\x1bP1$r48;2;1;2;3m\x1b\\\x1b[?62;22c"), (["=color", "=da"], ""))
        self.assertEqual(terminal.leer("\x1bP1$r0;48:2:1:1:2:3m\x1b\\")[0] + terminal.leer("\x1bP0$r\x1b\\")[0], ["=color"])
        self.assertEqual((terminal.leer("\x1b[D\x1bOC\x1b\x1b[0n"), terminal.leer("\x1b\x1b[B")), ((["izq", "der", "=listo"], ""), (["abajo"], "")))          # Esc suelta no se come lo que viene detrás
        self.assertEqual((terminal.leer("x\x1b["), terminal.leer("\x1bP1$r48;2")), ((["x"], "\x1b["), ([], "\x1bP1$r48;2")))

    def test_los_nombres_ocupan_un_lugar_por_letra(self):
        self.assertEqual(terminal.limpiar("Camio\u0301n \u2764\ufe0f \u0915\u0941\u20dd\udcff\u200b"), "Camión \u2764 \u0915")

    def test_los_colores_existen(self):
        for color in ((0, 0, 0), (12, 8, 40), (255, 80, 100), (255, 255, 255)):
            a, b, t = terminal.pareja(color, 256)
            self.assertTrue(16 <= a <= 255 and 16 <= b <= 255 and 0 <= t <= 1)

    def test_limpia_lo_que_la_terminal_ensucia_al_cambiar_de_medida(self):
        """La terminal reacomoda lo que muestra después de que ya se redibujó: tiene que quedar como si nada."""
        reloj, muestra = [100.0], {}

        def llega(datos):
            y = x = 0
            for fila, col, corre, letra in re.findall(r"\x1b\[(\d+)(?:;(\d+))?H|\x1b\[(\d+)C|\x1b\[[?\d;]*[a-zA-Z]|(.)", datos):
                if fila:
                    y, x = int(fila) - 1, int(col or 1) - 1
                elif corre:
                    x += int(corre)
                elif letra:
                    muestra[y, x], x = letra, x + 1
        r = random.Random(1)
        with mock.patch.object(terminal, "time", SimpleNamespace(monotonic=lambda: reloj[0])):
            p = terminal.Pantalla()
            p.crudo = llega

            def mostrar(cols, filas, segundos):
                z = [(r.choice("abc"), (9, 9, 9), (4, 4, 12), 0) for _ in range(cols * filas - cols)] + [terminal.VACIA] * cols
                for _ in range(int(segundos * 10)):
                    p.mostrar(z, [0.0] * len(z), cols, filas)
                    reloj[0] += 0.1
                return {divmod(i, cols): q[0] for i, q in enumerate(z)}

            def distintas(z):
                return [k for k in z if z[k] != muestra.get(k)][:9]

            def ensuciar():
                for k in r.sample(sorted(muestra), 500):
                    muestra[k] = "#"
            self.assertEqual(distintas(mostrar(100, 30, 1)), [])
            for tarde in (0.2, 1.0):          # antes del primer repaso, y entre los dos
                for medida in ((50, 30), (100, 30)):
                    muestra.clear()
                    z = mostrar(*medida, tarde)
                    ensuciar()
                    self.assertTrue(distintas(z))
                    r.seed(2)
                    self.assertEqual(distintas(mostrar(*medida, 3)), [])
            ensuciar()          # y a mano, con Ctrl+L
            p.ensuciar()
            self.assertEqual(distintas(mostrar(100, 30, 2)), [])

    @unittest.skipIf(os.name == "nt", "en Windows no hay consola")
    def test_al_salir_la_terminal_queda_como_estaba(self):
        import fcntl
        import pty
        import select
        import signal
        import struct
        import termios
        codigo = """import sys, time; from concurrent.futures import ThreadPoolExecutor; from headcrash import __main__ as p, buscar
p.sistema.discos = lambda: [{"id": "a", "nombre": "/", "modelo": "ACME", "tam": 9, "red": False, "todo": ["/"], "raices": [], "bases": []}]
buscar.mirar = lambda s, d, ds, paso: ThreadPoolExecutor(1).submit(time.sleep, 30).result()
sys.argv = ["headcrash", "--consola", "--idioma", "es"]; sys.exit(p.correr())"""
        t = textos.TEXTOS["es"]
        for salir in (b"", b"q", b"\x03", signal.SIGHUP):          # sin haber buscado, y con la búsqueda por la mitad
            with self.subTest(salir=salir):
                pid, fd = pty.fork()
                if not pid:
                    os.chdir(Path(__file__).parents[1])
                    os.execve(sys.executable, [sys.executable, "-c", codigo], {**os.environ, "TERM": "xterm-256color"})
                otra = os.open(f"/dev/pts/{struct.unpack('I', fcntl.ioctl(fd, 0x80045430, bytes(4)))[0]}", os.O_RDWR | os.O_NOCTTY)          # TIOCGPTN: os.ptsname recién está en Python 3.13
                fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
                antes, salida, limite, estado = termios.tcgetattr(otra), b"", time.monotonic() + 15, 0
                pasos = [(t["consola"]["teclas"][1][1], b"\r"), (t["ui"]["mirando"], salir)] if salir else [(t["consola"]["teclas"][1][1], b"q")]
                while time.monotonic() < limite:
                    if select.select([fd], [], [], 0.05)[0]:
                        with contextlib.suppress(OSError):
                            salida += os.read(fd, 65536)
                    if pasos and pasos[0][0].encode() in re.sub(rb"\x1b\[[?\d;]*[a-zA-Z]", b"", salida):
                        _, toca = pasos.pop(0)
                        os.write(fd, toca) if isinstance(toca, bytes) else os.kill(pid, toca)
                    listo, estado = os.waitpid(pid, os.WNOHANG)
                    if listo:
                        break
                else:
                    os.kill(pid, signal.SIGKILL)
                    self.fail("no salió")
                while select.select([fd], [], [], 0.1)[0] and (resto := os.read(fd, 65536)):
                    salida += resto
                self.assertEqual((estado, termios.tcgetattr(otra) == antes, salida.endswith(b"\x1b[?7h\x1b[?25h\x1b[?1049l")), (0, True, True))
                os.close(otra)
                os.close(fd)


if __name__ == "__main__":
    unittest.main()
