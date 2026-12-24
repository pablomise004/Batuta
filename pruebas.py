"""Pruebas de la parte de gestos, sin cámara ni ratón:  python pruebas.py"""

import asyncio
import ctypes
import json
import subprocess
import shutil
import base64
import io
import tempfile
import threading
import time
import types
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import cifrado
import colocar
import equipo
import mando
import voz as voz_mod
import movil
import ordenes
import registro
import ritmo
import tunel
from aviso import explicar
from consultas import Consultas, dentro_de, segundos
from cara import Cara
from volumen import Volumen
from gestos import ESTIRADO, Control, Turno, _postura, analizar
from contacto import LADO, Contacto, recortar
from motor import Buscador
from grabacion import Grabadora, leer
from musica import Musica, sin_marco
from puntero import Puntero, Suavizador
from raton import Raton
from voz import MUESTRAS, Voz, sin_llamada

# Mano de frente, dedos hacia arriba, en una imagen cuadrada.
NUDILLOS = {"indice": (0.44, 0.50), "corazon": (0.50, 0.48), "anular": (0.56, 0.50), "menique": (0.61, 0.54)}
INICIO = {"indice": 5, "corazon": 9, "anular": 13, "menique": 17}


def mano(estirados=(), pinza=None, pulgar=False, dx=0.0, dy=0.0):
    p = np.zeros((21, 3))
    p[0] = (0.50, 0.75, 0)
    for dedo, (x, y) in NUDILLOS.items():
        i = INICIO[dedo]
        p[i] = (x, y, 0)
        if dedo in estirados:
            altos = (0.08, 0.14, 0.19)
        else:  # doblado sobre la palma
            altos = (0.06, 0.02, -0.03)
        for k, a in enumerate(altos, 1):
            p[i + k] = (x, y - a, 0)
    p[1:5] = [(0.44, 0.70, 0), (0.40, 0.65, 0), (0.38, 0.62, 0), (0.45, 0.60, 0)]
    if pulgar:
        p[1:5] = [(0.43, 0.69, 0), (0.37, 0.64, 0), (0.31, 0.60, 0), (0.25, 0.56, 0)]
    if pinza:
        i = INICIO[pinza]
        x, y = NUDILLOS[pinza]
        p[i + 1 : i + 4] = [(x - 0.03, y - 0.07, 0), (x - 0.07, y - 0.08, 0), (x - 0.10, y - 0.05, 0)]
        p[4] = p[i + 3] + (0.01, 0.02, 0)
    return analizar([tuple(q) for q in p + (dx, dy, 0)], 1000, 1000)


def dedos(angulo, dx=0.0, dy=0.0):
    """Índice y corazón rectos, inclinados: 0 hacia arriba, 90 hacia la cámara, 120 caídos."""
    p = np.array(mano(("indice", "corazon"))["puntos"])
    a = np.radians(angulo)
    for d in ("indice", "corazon"):
        i, (x, y) = INICIO[d], NUDILLOS[d]
        for k, largo in enumerate((0.11, 0.18, 0.23), 1):
            p[i + k] = (x, y - largo * np.cos(a), -largo * np.sin(a))
    return analizar([tuple(q) for q in p + (dx, dy, 0)], 1000, 1000)


def de_frente(dedo):
    """Pinza con los demás dedos abiertos, vista de frente: el dedo parece casi estirado."""
    m = mano(tuple(d for d in NUDILLOS if d != dedo), pinza=dedo)
    alcance = {**m["alcance"], dedo: 1.12}
    estirado = {d: a > ESTIRADO for d, a in alcance.items()}
    return {**m, "alcance": alcance, "postura": _postura(alcance, estirado, m["pinzas"])}


def pasar(control, medida, t, segundos):
    ordenes = []
    for _ in range(round(segundos * 30)):
        ordenes += control.paso(medida, t, "derecha")
        t += 1 / 30
    return ordenes, t


def sin_mover(ordenes):
    """Solo los botones y la rueda: lo que de verdad hace algo en Windows."""
    return [o for o in ordenes if o[0] not in ("mover", "rebobinar", "volver")]



class CerebroDePrueba:
    """Lo que Voz espera de un Cerebro para las claves: una cuenta, la de `consultas`, y la clave que diga la prueba."""

    def poner_claves(self, claves, carpeta_consultas=None):
        self.claves = list(claves) or ([self.clave] if self.clave else [])
        self.por_cuenta = [self.consultas]

    def ahora_juntas(self):
        return self.consultas.ahora()

class Posturas(unittest.TestCase):
    def test_posturas(self):
        todos = tuple(NUDILLOS)
        self.assertEqual(mano(todos, pulgar=True)["postura"], "palma")
        self.assertEqual(mano(("indice", "corazon"))["postura"], "dos")
        self.assertEqual(mano(("indice",))["postura"], "apuntar")
        self.assertEqual(mano()["postura"], "puno")
        self.assertEqual(mano(pulgar=True)["postura"], "pulgar")


class Ordenes(unittest.TestCase):
    def test_clic_izquierdo_uno_solo_y_al_separar(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a, t = pasar(c, mano(pinza="indice"), t, 0.2)
        b, t = pasar(c, mano(("indice",)), t, 0.5)
        self.assertEqual((sin_mover(a), sin_mover(b)), ([], [("clic", "izquierdo")]))

    def test_el_cursor_no_se_mueve_al_pinchar(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a, t = pasar(c, mano(pinza="indice"), t, 0.2)
        self.assertFalse([o for o in a if o[0] == "mover"])

    def test_derecho_y_rueda(self):
        for dedo, boton in (("corazon", "derecho"), ("anular", "rueda")):
            c = Control()
            _, t = pasar(c, mano(("indice",), pulgar=True), 0, 0.5)
            a, t = pasar(c, mano(("indice",), pinza=dedo), t, 0.17)
            self.assertEqual(sin_mover(a), [])  # de pasada no cuenta
            b, _ = pasar(c, mano(("indice",), pinza=dedo), t, 0.5)
            self.assertEqual(sin_mover(b), [("clic", boton)])

    def test_el_corazon_descansando_junto_al_pulgar_no_es_clic(self):
        """Al apuntar van los dos doblados: se acercan un poco sin querer."""
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a, _ = pasar(c, mano(("indice",), pinza="corazon"), t, 0.6)
        self.assertEqual(sin_mover(a), [])

    def test_del_indice_al_scroll_rozando_el_pulgar_no_hace_clic(self):
        dos = ("indice", "corazon")
        for dedo in ("indice", "corazon", "anular"):
            c = Control()
            _, t = pasar(c, mano(("indice",)), 0, 0.5)
            a, t = pasar(c, mano(("indice",), pinza=dedo), t, 0.04)  # roce al estirar el dedo
            b, t = pasar(c, mano(dos), t, 0.4)
            d, t = pasar(c, dedos(90), t, 0.5)
            self.assertEqual(c.situacion, "scroll")
            self.assertEqual({o[0] for o in sin_mover(a + b + d)}, {"girar"}, dedo)

    def test_derecho_con_la_mano_abierta_y_de_frente(self):
        """De frente el corazón parece estirado, y los cinco dedos juntos parecían una palma."""
        todos = tuple(NUDILLOS)
        for previa in (mano(todos, pulgar=True), mano(("indice",))):
            c = Control()
            _, t = pasar(c, previa, 0, 0.6)
            a, t = pasar(c, de_frente("corazon"), t, 0.5)
            b, t = pasar(c, previa, t, 0.5)
            self.assertEqual(sin_mover(a + b), [("clic", "derecho")])

    def test_derecho_aunque_tape_al_indice(self):
        """Con los dedos tapados las dos distancias salen casi iguales: gana el que está doblado."""
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        tapado = mano(("indice", "anular", "menique"), pinza="corazon")
        tapado["pinzas"] = {"menique": 1.0, "indice": 0.13, "corazon": 0.17, "anular": 0.6}
        a, _ = pasar(c, tapado, t, 0.5)
        self.assertEqual(sin_mover(a), [("clic", "derecho")])

    def test_si_empieza_confundiendo_el_dedo_rectifica(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a, t = pasar(c, mano(pinza="indice"), t, 0.1)
        b, t = pasar(c, mano(("indice",), pinza="corazon"), t, 0.5)
        d, _ = pasar(c, mano(("indice",)), t, 0.3)
        self.assertEqual(sin_mover(a + b + d), [("clic", "derecho")])

    def test_un_salto_de_un_fotograma_no_suelta_lo_que_arrastras(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        _, t = pasar(c, mano(pinza="indice"), t, 1.2)
        salto = {**mano(pinza="indice"), "pinzas": {"menique": 1.0, "indice": 0.5, "corazon": 0.6, "anular": 0.7}}
        a, t = pasar(c, salto, t, 1 / 30)
        b, _ = pasar(c, mano(pinza="indice"), t, 0.3)
        self.assertEqual((sin_mover(a + b), c.armado), ([], True))

    def mover_dedos(self, c, desde, hasta, t, segundos):
        ordenes, n = [], round(segundos * 30)
        for i in range(1, n + 1):
            o, t = pasar(c, dedos(desde + (hasta - desde) * i / n), t, 1 / 30)
            ordenes += o
        return [o[1] for o in ordenes if o[0] == "girar"], t

    def test_arriba_sube_abajo_baja_y_cuanto_mas_mas_rapido(self):
        """dedos(): 0 hacia arriba, 90 hacia la cámara, 180 hacia abajo."""
        va = {}
        for angulo in (20, 50, 90, 125, 155):
            c = Control()
            _, t = pasar(c, dedos(90), 0, 0.5)
            _, t = self.mover_dedos(c, 90, angulo, t, 0.3)
            pasar(c, dedos(angulo), t, 0.6)
            va[angulo] = c.velocidad_scroll
        self.assertGreater(va[20], va[50] * 1.5)
        self.assertGreater(va[50], 0)
        self.assertEqual(va[90], 0)
        self.assertLess(va[125], 0)
        self.assertLess(va[155], va[125] * 1.5)

    def test_al_volver_al_centro_frena_y_no_rebota(self):
        for lejos, pasado in ((20, 110), (160, 70)):  # la mano se pasa un poco de largo
            c = Control()
            _, t = pasar(c, dedos(90), 0, 0.5)
            _, t = self.mover_dedos(c, 90, lejos, t, 0.2)
            va, t = self.mover_dedos(c, lejos, lejos, t, 0.6)
            vuelve, t = self.mover_dedos(c, lejos, pasado, t, 0.25)
            queda, t = self.mover_dedos(c, pasado, pasado, t, 0.4)
            self.assertLess(abs(sum(vuelve)), 2, vuelve)
            self.assertEqual(queda, [])
            self.assertGreater(abs(sum(va)), 8)

    def test_mover_la_mano_entera_no_hace_scroll(self):
        for hasta in (0.2, -0.2):
            c = Control()
            _, t = pasar(c, dedos(90), 0, 0.5)
            o, t = self.mover_la_mano(c, 0, hasta, t, 0.3)
            self.assertEqual(o, [])

    def test_viniendo_de_senalar_no_baja_hasta_que_los_mueves(self):
        c = Control()
        _, t = pasar(c, dedos(115), 0, 1)  # señalando, los dedos ya caen un poco
        self.assertEqual((c.situacion, c.velocidad_scroll), ("scroll", 0))
        o, t = self.mover_dedos(c, 115, 135, t, 0.3)
        self.assertLess(sum(o), 0)

    def test_colocar_los_dedos_no_hace_scroll(self):
        c, ordenes, t = Control(), [], 0.0
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        for i in range(8):  # la mano aún sube mientras estira el segundo dedo
            o, t = pasar(c, dedos(75, dy=-0.01 * i), t, 1 / 30)
            ordenes += o
        o, t = pasar(c, dedos(80, dy=-0.07), t, 0.5)
        self.assertEqual(sin_mover(ordenes + o), [])

    def test_volver_a_apuntar_no_hace_scroll(self):
        c = Control()
        _, t = pasar(c, dedos(50), 0, 0.5)
        ordenes = []
        for k in np.linspace(0, 1, 6):  # el corazón se dobla poco a poco; el índice no
            m = mano(("indice",))
            p = (1 - k) * np.array(dedos(50)["puntos"]) + k * np.array(m["puntos"])
            p[5:9] = np.array(dedos(50)["puntos"])[5:9]
            o, t = pasar(c, analizar([tuple(q) for q in p], 1000, 1000), t, 1 / 30)
            ordenes += o
        self.assertLess(sum(abs(o[1]) for o in sin_mover(ordenes)), 1)

    def mover_la_mano(self, c, desde, hasta, t, segundos):
        ordenes, n = [], round(segundos * 30)
        for i in range(1, n + 1):
            o, t = pasar(c, dedos(90, dy=-(desde + (hasta - desde) * i / n)), t, 1 / 30)
            ordenes += o
        return [o[1] for o in ordenes if o[0] == "girar"], t

    def test_cerrar_el_puno_no_hace_scroll(self):
        """Al doblarse, las puntas caen tan deprisa como al deslizar."""
        c = Control()
        _, t = pasar(c, dedos(30), 0, 0.6)
        a, b, ordenes = np.array(dedos(30)["puntos"]), np.array(mano()["puntos"]), []
        for k in np.linspace(0, 1, 7):
            o, t = pasar(c, analizar([tuple(q) for q in (1 - k) * a + k * b], 1000, 1000), t, 1 / 30)
            ordenes += o
        self.assertLess(sum(abs(o[1]) for o in ordenes if o[0] == "girar"), 1.5)  # iba a 20 líneas por segundo

    def test_los_dedos_caidos_ni_pausan_ni_salen_del_scroll(self):
        c = Control()
        _, t = pasar(c, dedos(60), 0, 0.5)
        a, t = pasar(c, dedos(125), t, 1.5)
        self.assertEqual((c.pausado, c.situacion, {o[0] for o in a}), (False, "scroll", {"girar"}))

    def test_en_pleno_scroll_no_hay_clics(self):
        c = Control()
        _, t = pasar(c, mano(("indice", "corazon")), 0, 0.5)
        roce = mano(("indice", "corazon"))
        roce["pinzas"] = {"menique": 1.0, "indice": 0.15, "corazon": 0.1, "anular": 0.5}
        a, t = pasar(c, roce, t, 0.5)
        b, t = pasar(c, mano(pinza="corazon"), t, 0.3)  # al cerrar la mano después
        self.assertEqual({o[0] for o in sin_mover(a + b)} - {"girar"}, set())

    def test_el_pulgar_apoyado_no_hace_clic(self):
        c = Control()
        apoyado = mano(pinza="indice")
        apoyado["pinzas"] = {"menique": 1.0, "indice": 0.30, "corazon": 0.6, "anular": 0.9}
        _, t = pasar(c, apoyado, 0, 1)
        mas = {**apoyado, "pinzas": {"menique": 1.0, "indice": 0.2, "corazon": 0.6, "anular": 0.9}}
        a, _ = pasar(c, mas, t, 0.5)
        self.assertEqual(sin_mover(a), [])

    def test_pausa_es_un_interruptor(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        _, t = pasar(c, mano(), t, 0.4)
        self.assertEqual((c.pausado, c.situacion), (False, "pausando"))
        _, t = pasar(c, mano(), t, 2)  # por mucho que se mantenga, solo cambia una vez
        self.assertEqual((c.pausado, c.situacion), (True, "pausado"))
        a, t = pasar(c, mano(("indice",)), t, 0.5)
        b, t = pasar(c, mano(("indice",), dx=0.2), t, 0.5)
        d, t = pasar(c, mano(pinza="indice"), t, 0.3)
        e, t = pasar(c, mano(("indice", "corazon"), dy=-0.1), t, 0.5)
        _, t = pasar(c, None, t, 1)  # y sigue aunque la mano se vaya y vuelva
        f, t = pasar(c, mano(("indice",)), t, 0.5)
        self.assertEqual((a + b + d + e + f, c.pausado), ([], True))
        for lejos in (None, mano(("indice",), dx=-0.4), None):  # y no se queja de no verla
            _, t = pasar(c, lejos, t, 1)
            self.assertEqual(c.situacion, "sigue_pausado")
        _, t = pasar(c, mano(), t, 1)
        self.assertEqual((c.pausado, c.situacion), (False, "reanudado"))
        pasar(c, mano(("indice",)), t, 0.5)
        self.assertEqual(c.situacion, None)

    def test_la_firmeza_pide_juntar_mas(self):
        for firmeza, clics in ((0.0, 1), (1.0, 0)):
            c = Control(firmeza=firmeza)
            _, t = pasar(c, mano(("indice",)), 0, 0.5)
            floja = mano(pinza="indice")
            floja["pinzas"] = {"menique": 1.0, "indice": 0.31, "corazon": 0.8, "anular": 0.9}
            _, t = pasar(c, floja, t, 0.2)
            a, _ = pasar(c, mano(("indice",)), t, 0.3)
            self.assertEqual(len(sin_mover(a)), clics)

    def test_el_gesto_de_clic_casi_no_mueve_el_cursor(self):
        """La punta baja mucho y la mano entera se va un poco, como al pinchar de verdad."""
        c, t, movido = Control(), 0, 0.0
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        abierta, cerrada = mano(("indice",)), mano(pinza="indice")
        for i in range(1, 7):
            k = i / 6
            puntos = (1 - k) * np.array(abierta["puntos"]) + k * np.array(cerrada["puntos"])
            puntos += (0, 0.015 * k, 0)
            for o in c.paso(analizar([tuple(p) for p in puntos], 1000, 1000), t, "derecha"):
                movido += abs(o[2]) if o[0] == "mover" else 0
            t += 1 / 30
        self.assertLess(movido, 15)  # y lo poco que se mueva, se rebobina

    def test_un_fotograma_suelto_no_hace_clic(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a = c.paso(mano(pinza="indice"), t, "derecha")
        b, _ = pasar(c, mano(("indice",)), t + 1 / 30, 0.3)
        self.assertEqual(sin_mover(a + b), [])

    def test_puno_y_palma_no_hacen_nada(self):
        for medida in (mano(), mano(tuple(NUDILLOS), pulgar=True)):
            c = Control()
            a, _ = pasar(c, medida, 0, 1)
            self.assertEqual(a, [])

    def barrido(self, segundos, ancho=None, tramo=0.3, **ajustes):
        """Píxeles que recorre el cursor con la misma distancia de mano, más o menos rápido."""
        c, t, total, n = Control(**ajustes), 0, 0, round(segundos * 30)
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        for i in range(n + 15):
            for o in c.paso(mano(("indice",), dx=tramo * min(i / n, 1)), t, "derecha"):
                total += o[1] if o[0] == "mover" else 0
            if ancho:
                c.pantalla = {**c.pantalla, "izquierda": ancho / 2 + total, "derecha": max(ancho / 2 - total, 0)}
            t += 1 / 30
        return total

    def test_rapido_cruza_dos_pantallas_y_lento_apunta_fino(self):
        self.assertGreater(self.barrido(0.2, ancho=3840), 1900)
        rapido, lento = self.barrido(0.1, 3840, 0.1), self.barrido(1, 3840, 0.1)
        self.assertGreater(rapido, 1.8 * lento)

    def test_la_sensibilidad_multiplica(self):
        self.assertAlmostEqual(self.barrido(1, sensibilidad=2), 2 * self.barrido(1), delta=1)

    def test_arrastrar_solo_tras_la_espera(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a, t = pasar(c, mano(pinza="indice"), t, 0.3)
        b, t = pasar(c, mano(pinza="indice", dx=0.1), t, 0.3)  # se mueve antes de tiempo
        self.assertEqual(sin_mover(a + b), [])  # ni siquiera está pulsado: no puede seleccionar
        d, t = pasar(c, mano(pinza="indice", dx=0.1), t, 0.4)
        self.assertEqual((d, c.situacion), ([("pulsar", "izquierdo")], "armado"))
        e, t = pasar(c, mano(pinza="indice", dx=0.2), t, 0.4)
        self.assertEqual(c.situacion, "arrastrando")
        self.assertGreater(sum(o[1] for o in e if o[0] == "mover"), 100)
        f, t = pasar(c, mano(("indice",), dx=0.2), t, 0.1)
        self.assertEqual(sin_mover(f), [("soltar", "izquierdo")])

    def dos_pinzas(self, separacion):
        c, ordenes = Control(), []
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        for _ in range(2):
            a, t = pasar(c, mano(pinza="indice"), t, 0.15)
            b, t = pasar(c, mano(("indice",)), t, separacion - 0.15)
            ordenes += a + b
        return sin_mover(ordenes)

    def test_doble_clic(self):
        clic = ("clic", "izquierdo")
        self.assertEqual(self.dos_pinzas(0.35), [clic, clic])
        # Despacio: los dos juntos, para que Windows lo dé por bueno
        self.assertEqual(self.dos_pinzas(0.75), [clic, ("doble", "izquierdo")])
        self.assertEqual(self.dos_pinzas(1.2), [clic, clic])

    def test_el_pulgar_cerca_no_para_el_cursor_para_siempre(self):
        c = Control()
        cerca = mano(("indice",))
        cerca["pinzas"] = {"menique": 1.0, "indice": 0.9, "corazon": 0.4, "anular": 0.9}
        cerca["alcance"] = {**cerca["alcance"], "corazon": 1.0}
        lejos = {**cerca, "pinzas": {"menique": 1.0, "indice": 0.9, "corazon": 0.9, "anular": 0.9}}
        _, t = pasar(c, lejos, 0, 0.5)
        _, t = pasar(c, cerca, t, 0.1)
        self.assertTrue(c.congelado)  # acaba de acercarse: quizá va a hacer clic
        _, t = pasar(c, cerca, t, 0.4)
        self.assertFalse(c.congelado)

    def test_un_indice_algo_torcido_sigue_apuntando(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        torcido = mano(("indice",))
        torcido["postura"], torcido["alcance"] = "libre", {**torcido["alcance"], "indice": 1.0}
        pasar(c, torcido, t, 0.5)
        self.assertEqual(c.situacion, None)

    def test_dice_por_que_esta_parado(self):
        for medida, dice in ((mano(), "pausando"), (mano(tuple(NUDILLOS)), "palma"), (None, "sin_mano")):
            c = Control()
            pasar(c, medida, 0, 0.5)
            self.assertEqual(c.situacion, dice)
            self.assertTrue(explicar(dice))

    def test_el_aviso_del_borde_crece_al_acercarse(self):
        fuerzas = [mano(("indice",), dx=dx)["bordes"]["izquierda"] for dx in (0, -0.28, -0.33, -0.38)]
        self.assertEqual(fuerzas[0], 0)
        self.assertEqual(fuerzas, sorted(set(fuerzas)))

    def test_avisa_del_borde_y_de_por_donde_se_ha_salido(self):
        c = Control()
        _, t = pasar(c, mano(("indice",), dx=-0.41), 0, 0.5)
        self.assertEqual((c.situacion, c.borde), ("borde", "izquierda"))
        pasar(c, None, t, 0.5)
        self.assertEqual(c.situacion, "fuera")
        self.assertIn("izquierda", explicar(c.situacion, c.borde))

    def test_si_la_mano_desaparece_se_suelta_el_boton(self):
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        _, t = pasar(c, mano(pinza="indice"), t, 1.2)
        a, _ = pasar(c, None, t, 1.2)
        self.assertEqual(a, [("soltar", "izquierdo")])


class FalsaPantalla:
    pantallas = [(-1920, 0, 0, 1080), (0, 0, 1920, 1080)]


class Cursor(unittest.TestCase):
    def test_no_se_sale_de_las_pantallas(self):
        dentro = lambda x, y: Raton.dentro(FalsaPantalla, x, y)
        self.assertEqual(dentro(-500, 300), (-500, 300))
        self.assertEqual(dentro(-9999, 300), (-1920, 300))
        self.assertEqual(dentro(5000, 5000), (1919, 1079))

    def test_rellena_los_huecos_y_llega_sin_pasarse(self):
        s, t, sitios = Suavizador(), 0.0, []
        for i in range(60):  # 30 fotogramas por segundo, cursor a 240
            s.apuntar(min(i, 20) * 50, 0, t)
            for _ in range(8):
                sitios.append(s.paso(t)[0])
                t += 1 / 240
        saltos = np.diff(sitios)
        self.assertLess(saltos.max(), 15)  # sin suavizar daría saltos de 50
        self.assertLess(max(sitios), 1000 + 60)
        self.assertAlmostEqual(sitios[-1], 1000, delta=1)


class CuelloYCara(unittest.TestCase):
    def setUp(self):
        self.cara = Cara()
        self.cara._buscar = lambda imagen: None  # aquí la cara se pone a mano
        self.t = 0.0

    def ver(self, *manchas, mano=None, con_cara=True):
        """Pasa un fotograma con manchas claras (x, y) y dice si cuenta la mano que hay en `mano`."""
        self.t += 1 / 30
        imagen = np.full((720, 1280, 3), 60, np.uint8)
        for x, y in manchas:
            imagen[max(y - 90, 0) : y + 90, max(x - 60, 0) : x + 60] = 160
        self.cara.mirar(imagen, self.t)
        self.cara._cara = np.array([500.0, 100.0, 200.0, 200.0]) if con_cara else None
        if mano is None:
            self.cara.es_de_verdad([])
            return None
        x, y = mano
        caja = ((x - 60) / 1280, (y - 90) / 720, (x + 60) / 1280, (y + 90) / 720)
        return self.cara.es_de_verdad([(mano, 100.0, caja)])[0]

    def test_una_sombra_en_el_cuello_no_cuenta(self):
        self.ver((600, 380))
        for i in range(60):
            self.assertFalse(self.ver((600, 380), mano=(600 + i % 5, 380)))

    def test_sin_ver_la_cara_una_sombra_tampoco_cuenta(self):
        for _ in range(30):
            self.ver((600, 380), con_cara=False)
        for i in range(60):
            self.assertFalse(self.ver((600, 380), mano=(600 + i % 5, 380), con_cara=False))

    def test_si_se_pierde_y_sigue_quieta_vuelve_enseguida(self):
        for _ in range(30):
            self.ver()
        for _ in range(30):
            self.ver((900, 400), mano=(900, 400))
        for _ in range(120):  # cuatro segundos a oscuras sin verla, sin moverse del sitio
            self.ver((900, 400))
        self.assertTrue(self.ver((900, 400), mano=(900, 400)))

    def test_una_mano_que_se_levanta_cuenta_enseguida(self):
        for _ in range(30):
            self.ver()
        for x in range(1000, 590, -20):  # y sigue contando al pasar por delante del cuello
            self.assertTrue(self.ver((x, 380), mano=(x, 380)))

    def test_una_mano_quieta_que_parpadea_sigue_contando(self):
        self.ver()
        for _ in range(60):
            self.assertTrue(self.ver((1000, 400), mano=(1000, 400)))
        for _ in range(10):
            self.ver((1000, 400))
        self.assertTrue(self.ver((1000, 400), mano=(1000, 400)))

    def test_una_sombra_tras_bajar_la_mano_no_cuenta(self):
        for _ in range(30):
            self.ver((600, 380))
        self.assertTrue(self.ver((600, 380), (1100, 500), mano=(1100, 500)))
        self.assertFalse(self.ver((600, 380), mano=(600, 380)))

    def test_tapa_la_zona_sin_tocar_el_original(self):
        self.cara._cara = np.array([500.0, 100.0, 200.0, 200.0])
        imagen = np.zeros((720, 1280, 3), np.uint8)
        tapada = self.cara.tapar(imagen)
        self.assertEqual((tapada[380, 600, 0], tapada[380, 1000, 0], imagen.max()), (90, 0, 0))


def ver(control, turno, t, segundos, *manos):
    """Como el motor: elige entre las manos que se ven y le pasa la suya al control."""
    ordenes = []
    for _ in range(round(segundos * 30)):
        elegida = turno.elegir([{"lado": lado, "medida": m} for lado, m in manos], t, control)
        ordenes += control.paso(elegida and elegida["medida"], t, turno.numero)
        t += 1 / 30
    return ordenes, t


def recorrido_total(ordenes):
    return round(sum(abs(o[1]) + abs(o[2]) for o in ordenes if o[0] == "mover"))


TODOS = tuple(NUDILLOS)
APUNTA = ("indice",)


class LlegarAlFinal(unittest.TestCase):
    """El cursor llega al final de la pantalla antes de que la mano se salga de la cámara."""

    def llevar(self, ancho, velocidad, cursor, dx):
        c = Control()
        _, t = pasar(c, mano(APUNTA, dx=dx), 0, 0.5)
        while True:
            dx += velocidad / 30
            m = mano(APUNTA, dx=dx)
            if max(p[0] for p in m["puntos"]) > 0.98:
                return ancho - cursor
            c.pantalla = {"izquierda": cursor, "derecha": ancho - cursor, "arriba": 540, "abajo": 540}
            for o in c.paso(m, t, "derecha"):
                cursor = min(max(cursor + (o[1] if o[0] == "mover" else 0), 0), ancho)
            t += 1 / 30

    def test_con_una_dos_y_tres_pantallas(self):
        for pantallas in (1, 2, 3):
            for velocidad in (0.12, 0.3, 1):
                for cursor, dx in ((0.5, 0), (0.1, 0), (0.1, -0.25)):
                    ancho = 1920 * pantallas
                    falta = self.llevar(ancho, velocidad, cursor * ancho, dx)
                    # Con la mano y el cursor muy desparejados puede faltar un poco
                    self.assertLess(falta, 60 if pantallas < 3 else 300, (pantallas, velocidad, cursor, dx))

    def test_en_la_orilla_solo_avisa_si_falta_pantalla(self):
        c = Control()
        _, t = pasar(c, mano(APUNTA, dx=-0.37), 0, 0.5)
        self.assertEqual(c.situacion, "borde")
        c.pantalla = {**c.pantalla, "izquierda": 0}
        _, t = pasar(c, mano(APUNTA, dx=-0.37), t, 0.1)
        self.assertIsNone(c.situacion)

    def test_lo_que_queda_con_monitores_de_distinto_alto(self):
        class Falsa:
            pantallas = [(-1920, 0, 0, 1080), (0, 0, 2560, 1440)]
        self.assertEqual(Raton.queda(Falsa, -100, 500), {"izquierda": 1820, "derecha": 2660, "arriba": 500, "abajo": 580})
        self.assertEqual(Raton.queda(Falsa, 100, 1300)["izquierda"], 100)  # ahí abajo no hay otro monitor


class DatosReales(unittest.TestCase):
    """Medidas sacadas de una mano real: grande en la imagen y con la muñeca abajo."""

    def test_el_final_de_abajo_llega_con_la_mano_entera_dentro(self):
        base = np.array(mano(APUNTA)["puntos"])
        grande = (base[:, :2] - base[9, :2]) * 1.4  # palma de 0,38: la mitad de la mano queda debajo
        c, t, y = Control(), 0.0, 540.0
        for dy in np.arange(0.40, 0.75, 0.006):
            p = np.c_[grande + (0.5, dy), base[:, 2]]
            m = analizar([tuple(q) for q in p], 1000, 1000)
            c.pantalla = {"izquierda": 960, "derecha": 960, "arriba": y, "abajo": 1080 - y}
            y = min(max(y + sum(o[2] for o in c.paso(m, t, 0) if o[0] == "mover"), 0), 1080)
            t += 1 / 30
            if p[:, 1].max() > 1.03:
                break
        self.assertGreater(y, 1060)

    def test_el_pulgar_cerca_al_apuntar_no_para_el_cursor(self):
        puntos = np.array(mano(APUNTA)["puntos"])
        puntos[4] = puntos[8] + (0.0, 0.11, 0)  # a 0,42 palmas del índice, quieto
        cerca = analizar([tuple(p) for p in puntos], 1000, 1000)
        c = Control()
        _, t = pasar(c, mano(APUNTA), 0, 0.5)
        _, t = pasar(c, cerca, t, 0.3)
        self.assertFalse(c.congelado)

    def test_la_rueda_vale_con_el_anular_y_con_el_menique(self):
        """Aunque el dedo de al lado se doble también, que es lo natural."""
        todos = tuple(NUDILLOS)
        for dedo, otro in (("anular", "menique"), ("menique", "anular")):
            for fuera in (todos, tuple(d for d in todos if d != otro)):
                c = Control()
                _, t = pasar(c, mano(todos, pulgar=True), 0, 0.6)
                a, t = pasar(c, mano(fuera, pinza=dedo), t, 0.25)
                b, t = pasar(c, mano(todos, pulgar=True), t, 0.5)
                self.assertEqual(sin_mover(a + b), [("clic", "rueda")], (dedo, fuera))

    def test_doblar_anular_y_menique_es_rueda_si_abres_y_scroll_si_sigues(self):
        """Se ven igual al empezar: lo decide si la mano se vuelve a abrir enseguida."""
        todos, dos = tuple(NUDILLOS), ("indice", "corazon")
        sujetos = mano(dos, pinza="anular")
        for aguanta, clics in ((0.3, [("clic", "rueda")]), (1.5, [])):
            c = Control()
            _, t = pasar(c, mano(todos, pulgar=True), 0, 0.6)
            a, t = pasar(c, sujetos, t, aguanta)
            b, t = pasar(c, mano(todos, pulgar=True), t, 0.5)
            self.assertEqual([o for o in sin_mover(a + b) if o[0] != "girar"], clics, aguanta)

    def test_un_dedo_que_asoma_no_deshace_el_puno(self):
        """Dentro del puño los dedos se tapan, y a ratos alguno parece medio estirado."""
        c = Control()
        _, t = pasar(c, mano(), 0, 0.3)
        asoma = mano()
        asoma["alcance"] = {**asoma["alcance"], "indice": 1.0}
        asoma["postura"] = "libre"
        _, t = pasar(c, asoma, t, 0.3)
        _, t = pasar(c, mano(), t, 0.3)
        self.assertTrue(c.pausado)

    def test_al_soltar_no_se_confunde_con_el_dedo_que_descansa(self):
        """El corazón descansando junto al pulgar no convierte el clic en un clic derecho."""
        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        cerrada = mano(pinza="indice")
        cerrada["pinzas"] = {"indice": 0.10, "corazon": 0.28, "anular": 0.6, "menique": 0.8}
        cerrada["alcance"] = {**cerrada["alcance"], "corazon": 0.91}
        suelta = {**mano(("indice",)), "pinzas": {"indice": 0.48, "corazon": 0.26, "anular": 0.6, "menique": 0.8}}
        suelta["alcance"] = {**suelta["alcance"], "corazon": 0.91}
        _, t = pasar(c, cerrada, t, 0.15)
        a, t = pasar(c, suelta, t, 0.1)
        b, t = pasar(c, mano(("indice",)), t, 0.3)
        self.assertEqual(sin_mover(a + b), [("clic", "izquierdo")])

    def test_se_puede_poner_al_reves(self):
        girado = {}
        for al_reves in (False, True):
            c = Control(al_reves=al_reves)
            _, t = pasar(c, dedos(40), 0, 0.8)
            a, _ = pasar(c, dedos(150), t, 0.8)
            girado[al_reves] = sum(o[1] for o in a if o[0] == "girar")
        self.assertLess(girado[False], -1)
        self.assertAlmostEqual(girado[True], -girado[False])

    def test_soltar_aunque_el_pulgar_se_quede_cerca(self):
        """Medidas de una grabación real: pinza a 0,23 y, al soltar, el pulgar descansa a 0,41."""
        def junta(distancia):
            m = mano(pinza="indice")
            return {**m, "pinzas": {"indice": distancia, "corazon": 0.8, "anular": 0.95, "menique": 1.1}}

        c = Control()
        _, t = pasar(c, mano(("indice",)), 0, 0.5)
        a, t = pasar(c, junta(0.23), t, 1.5)
        b, t = pasar(c, junta(0.41), t, 0.15)
        self.assertEqual((sin_mover(a), sin_mover(b)), ([("pulsar", "izquierdo")], [("soltar", "izquierdo")]))

    def test_la_profundidad_inventada_no_impide_el_clic(self):
        """Con los dedos cerrados, la cámara pone el índice por delante del pulgar."""
        puntos = np.array(mano(pinza="indice")["puntos"])
        puntos[[7, 8], 2] -= 0.21 * 0.27  # 0,21 palmas, como en la grabación
        puntos[4, :2] = puntos[8, :2] + (0.13 * 0.27, 0)
        cerrada = analizar([tuple(p) for p in puntos], 1000, 1000)
        c = Control()
        _, t = pasar(c, mano(APUNTA), 0, 0.5)
        a, t = pasar(c, cerrada, t, 0.3)
        b, t = pasar(c, mano(APUNTA), t, 0.3)
        self.assertEqual(sin_mover(a + b), [("clic", "izquierdo")])

    def test_con_los_dedos_fuera_de_la_imagen_no_hay_clics(self):
        c = Control()
        fuera = 0.5 - min(p[0] for p in mano(APUNTA)["puntos"]) - 0.55
        _, t = pasar(c, mano(APUNTA, dx=fuera), 0, 0.5)
        a, t = pasar(c, mano(pinza="indice", dx=fuera - 0.1), t, 0.2)
        b, t = pasar(c, mano(APUNTA, dx=fuera), t, 0.3)
        self.assertEqual(sin_mover(a + b), [])


class VariasManos(unittest.TestCase):
    def setUp(self):
        self.c, self.turno = Control(), Turno()

    def ver(self, t, segundos, *manos):
        return ver(self.c, self.turno, t, segundos, *manos)

    def test_la_segunda_mano_no_quita_el_sitio_a_la_que_apunta(self):
        _, t = self.ver(0, 0.5, ("izquierda", mano(APUNTA, dx=-0.25)))
        o, t = self.ver(t, 2, ("derecha", mano(APUNTA, dx=0.25)), ("izquierda", mano(APUNTA, dx=-0.25)))
        self.assertEqual((self.turno.numero, recorrido_total(o)), (1, 0))

    def test_una_mano_parada_cede_el_sitio_a_la_que_apunta(self):
        parada = ("izquierda", mano(TODOS, pulgar=True, dx=-0.25))
        _, t = self.ver(0, 1, parada)
        o, t = self.ver(t, 0.3, parada, ("derecha", mano(APUNTA, dx=0.25)))
        self.assertEqual(self.turno.numero, 1)  # de pasada no
        a, t = self.ver(t, 0.5, parada, ("derecha", mano(APUNTA, dx=0.25)))
        self.assertEqual((self.turno.numero, self.c.postura, recorrido_total(o + a)), (2, "apuntar", 0))

    def test_si_se_pierde_un_momento_no_coge_la_otra(self):
        mia, otra = ("derecha", mano(APUNTA, dx=0.25)), ("izquierda", mano(APUNTA, dx=-0.25))
        _, t = self.ver(0, 0.5, mia, otra)
        o, t = self.ver(t, 0.5, otra)
        a, t = self.ver(t, 0.3, otra, mia)
        self.assertEqual((self.turno.numero, recorrido_total(o + a), self.c.postura), (1, 0, "apuntar"))

    def test_si_no_vuelve_manda_la_otra_y_el_cursor_no_salta(self):
        _, t = self.ver(0, 0.5, ("derecha", mano(APUNTA, dx=0.25)))
        o, t = self.ver(t, 1.2, ("izquierda", mano(APUNTA, dx=-0.25)))
        self.assertEqual((self.turno.numero, recorrido_total(o), self.c.postura), (2, 0, "apuntar"))

    def test_en_pausa_vale_el_puno_de_cualquiera(self):
        derecha = ("derecha", mano(dx=0.25))
        _, t = self.ver(0, 1, derecha)
        self.assertTrue(self.c.pausado)
        parada = ("derecha", mano(TODOS, pulgar=True, dx=0.25))
        _, t = self.ver(t, 0.5, parada)
        _, t = self.ver(t, 1.4, parada, ("izquierda", mano(dx=-0.25)))
        self.assertFalse(self.c.pausado)


class PerderLaManoUnMomento(unittest.TestCase):
    def setUp(self):
        self.c, self.turno = Control(), Turno()

    def ver(self, t, segundos, *manos):
        return ver(self.c, self.turno, t, segundos, *[("derecha", m) for m in manos])

    def test_arrastrando_no_se_cae_lo_que_llevas(self):
        _, t = self.ver(0, 0.5, mano(APUNTA))
        _, t = self.ver(t, 1.2, mano(pinza="indice"))
        o, t = self.ver(t, 0.8)
        a, t = self.ver(t, 0.3, mano(pinza="indice", dx=0.1))
        self.assertEqual((sin_mover(o + a), recorrido_total(a), self.c.armado), ([], 0, True))
        b, t = self.ver(t, 1.3)
        self.assertEqual(sin_mover(b), [("soltar", "izquierdo")])

    def test_un_clic_a_medias_se_termina_al_volver(self):
        _, t = self.ver(0, 0.5, mano(APUNTA))
        _, t = self.ver(t, 0.15, mano(pinza="indice"))
        o, t = self.ver(t, 0.4)
        a, t = self.ver(t, 0.3, mano(APUNTA))
        self.assertEqual((sin_mover(o), sin_mover(a)), ([], [("clic", "izquierdo")]))

    def test_el_rato_sin_verla_no_cuenta_como_mantener(self):
        _, t = self.ver(0, 0.5, mano(APUNTA))
        _, t = self.ver(t, 0.4, mano(pinza="indice"))
        o, t = self.ver(t, 0.5)
        a, t = self.ver(t, 0.2, mano(pinza="indice"))
        self.assertEqual((sin_mover(o + a), self.c.armado), ([], False))
        self.c, self.turno = Control(), Turno()
        _, t = self.ver(0, 0.4, mano())
        _, t = self.ver(t, 0.5)
        _, t = self.ver(t, 0.2, mano())
        self.assertFalse(self.c.pausado)

    def test_el_scroll_sigue_al_volver(self):
        dos = ("indice", "corazon")
        _, t = self.ver(0, 0.8, mano(dos))
        _, t = self.ver(t, 0.3, dedos(140))
        o, t = self.ver(t, 0.3)
        a, t = self.ver(t, 0.3, dedos(140))
        self.assertEqual(o, [])
        self.assertLess(sum(x[1] for x in a if x[0] == "girar"), 0)

    def test_si_se_sale_por_la_orilla_no_se_espera(self):
        _, t = self.ver(0, 0.5, mano(APUNTA, dx=-0.37))
        self.assertEqual(self.c.situacion, "borde")
        _, t = self.ver(t, 0.4)
        self.assertEqual(self.c.situacion, "fuera")


class ClicDerecho(unittest.TestCase):
    def test_con_la_mano_abierta_es_casi_inmediato(self):
        for dedo, boton in (("corazon", "derecho"), ("anular", "rueda")):
            c = Control()
            abierta = tuple(d for d in NUDILLOS if d != dedo)
            _, t = pasar(c, mano(TODOS, pulgar=True), 0, 0.6)
            a, t = pasar(c, mano(abierta, pinza=dedo), t, 0.17)
            b, t = pasar(c, mano(TODOS, pulgar=True), t, 0.5)
            self.assertEqual((sin_mover(a), sin_mover(b)), ([("clic", boton)], []))


class Grabar(unittest.TestCase):
    def test_guarda_solo_lo_que_tiene_nombre_y_se_borra(self):
        imagen = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), dtype=np.uint8)
        vista = {"caja": (0.4, 0.3, 0.6, 0.7), "lado": "derecha", "medida": mano(("indice",)), "mundo": mano()["puntos"]}
        with tempfile.TemporaryDirectory() as sitio:
            g = Grabadora(Path(sitio) / "grabaciones")
            g.foto(imagen, vista, 0)
            g.empezar()
            for etiqueta, vale in (("palma", vista), (None, vista), ("../malo", vista), ("puno", None)):
                g.etiquetar(etiqueta)
                g.foto(imagen, vale, 1)
            g.terminar()
            fotos = list(leer(next(g.carpeta.iterdir())))
            self.assertEqual([(d["etiqueta"], d["puntos"] is None) for d, _ in fotos], [("palma", False), ("puno", True)])
            x0, y0, x1, y1 = fotos[0][0]["caja"]
            self.assertEqual(fotos[0][1].shape, (y1 - y0, x1 - x0, 3) if y1 - y0 <= 480 else fotos[0][1].shape)
            self.assertEqual(g.estado["sesiones"], 1)
            g.borrar()
            self.assertEqual((g.estado["sesiones"], list(g.carpeta.iterdir())), (0, []))

    def test_la_prueba_guiada_deja_lo_que_entendio_y_como_ha_ido(self):
        with tempfile.TemporaryDirectory() as sitio:
            g = Grabadora(Path(sitio) / "grabaciones")
            g.informe({"resumen": {"falsos": 9}})  # sin grabar no guarda nada
            g.empezar()
            g.etiquetar("prueba-clic")
            g.suceso(1.23456, ("clic", "izquierdo"))
            for malo in ("texto", {}, {"resumen": 3}, {"resumen": {}, "relleno": "x" * 70_000}):
                g.informe(malo)
            self.assertEqual([f.name for f in next(g.carpeta.iterdir()).glob("informe*")], [])
            g.informe({"resumen": {"falsos": 2}})
            g.terminar()
            sesion = next(g.carpeta.iterdir())
            self.assertEqual(json.loads((sesion / "sucesos.jsonl").read_text()), {"t": 1.2346, "etiqueta": "prueba-clic", "orden": ["clic", "izquierdo"]})
            self.assertEqual(g.estado["informes"], [{"fecha": sesion.name, "falsos": 2}])

    def test_en_la_prueba_guiada_el_cursor_va_pero_no_se_pulsa_nada(self):
        import motor

        m = motor.Motor(lambda *_: None)
        enviado = []
        m._raton._enviar = lambda banderas, *a, **k: enviado.append(banderas) or True
        m._encendida.set()
        m.probar(True)
        self.assertTrue(m._raton_activo)
        ordenes = [("mover", 5, 5), ("clic", "izquierdo"), ("doble", "izquierdo"), ("pulsar", "izquierdo"), ("soltar", "izquierdo"), ("girar", -3.5), ("girar", 1.0), ("volumen", 0.25)]
        m._control.perilla = True
        m._aplicar(ordenes, 1.0)
        m._raton.ejecutar(("mover", 10, 10))
        self.assertEqual(enviado, [0x0001 | 0x8000 | 0x4000])  # solo el movimiento
        self.assertEqual([s["que"] for s in m._prueba.sucesos], ["clic", "doble", "pulsar", "soltar"])
        self.assertEqual((m._prueba.girado, m._volumen.va), (-2.5, 0.75))
        m._raton_activo = False  # como con F8: al acabar no vuelve a encenderse solo
        m._antes_de_probar = True
        m.probar(False)
        self.assertEqual((m._raton_activo, m._raton.de_mentira, m._prueba), (False, False, None))
        m._control.perilla = False
        m._aplicar([], 2.0)
        self.assertEqual(type(m._volumen).__name__, "Volumen")

    def test_el_informe_cuenta_y_aconseja(self):
        if not shutil.which("node"):
            self.skipTest("hace falta node")
        guion = """
const { hacerInforme } = require(process.argv[1]);
const base = { x: .6, y: .5, palma: .28, ancha: .6 };
const d = (m = {}, mas = {}) => ({ pasos: [{ que: "izquierdo", bien: true, segundos: 2 }], falsos: [], confundidos: [], muestras: Array(100).fill({ ...base, ...m }), perdidas: { abajo: 0, arriba: 0, izquierda: 0, derecha: 0, medio: 0 },
  luz: Array(100).fill(120), fps: Array(100).fill(30), cara: [], saltos: 0, pasadas: 0, ajustes: { firmeza: .6, scroll: 1 }, ...mas });
const clic = { que: "izquierdo", paso: "llegar" }, mal = { que: "derecho", bien: false, segundos: 14 };
const casos = [d(), d({ y: .8 }), d({ arriba: true }), d({ x: .9 }), d({ palma: .5 }), d({ ancha: .3 }), d({}, { luz: Array(100).fill(30) }), d({}, { cara: Array(100).fill(.9) }),
  d({}, { falsos: [clic, clic, clic, { que: "scroll", paso: "llegar" }] }), d({}, { pasos: [mal, mal, mal] }), d({}, { pasadas: 3 })];
console.log(JSON.stringify(casos.map((c) => { const i = hacerInforme(c); return [i.resumen.falsos, i.consejos.length, i.consejos[0].texto.slice(0, 34), i.consejos[0].ajuste ?? null]; })));
"""
        sale = subprocess.run(["node", "-e", guion, str(Path(__file__).parent / "web" / "informe.js")], capture_output=True, encoding="utf8", check=True).stdout
        self.assertEqual([[f, n, t, a] for f, n, t, a in json.loads(sale)], [
            [0, 1, "La cámara está bien puesta y no ha", None],
            [0, 1, "La cámara mira demasiado hacia arr", None],
            [0, 1, "La cámara mira demasiado hacia aba", None],
            [0, 1, "La mano se te sale por la derecha.", None],
            [0, 1, "Tienes la mano muy cerca de la cám", None],
            [0, 1, "La cámara te ve la mano de canto. ", None],
            [0, 1, "Hay poca luz, y a oscuras se inven", None],
            [0, 1, "Estás muy a un lado de la cámara. ", None],
            [3, 1, "Te salen clics sin querer. Con más", {"firmeza": 0.75}],
            [0, 1, "Le cuesta ver tus clics. Con menos", {"firmeza": 0.45}],
            [0, 1, "Con el scroll te pasas de largo. U", {"scroll": 0.75}],
        ])


class CambioDeBuscador(unittest.TestCase):
    def setUp(self):
        self.ven, self.cerrados = {1: True, 2: True}, []
        self.b = Buscador()
        self.b._crear = lambda n: types.SimpleNamespace(
            detect_for_video=lambda imagen, marca: types.SimpleNamespace(hand_landmarks=[n] if self.ven[n] else []),
            close=lambda: self.cerrados.append(n),
        )

    def ver(self, dos, t):
        self.b.cambiar(dos, t)
        return self.b.buscar(np.zeros((72, 128, 3), np.uint8), t).hand_landmarks

    def test_el_de_antes_sigue_hasta_que_el_nuevo_la_encuentra(self):
        self.assertEqual(self.ver(True, 0), [2])
        self.ven[1] = False  # a oscuras, al nuevo le cuesta
        for i in range(90):
            self.assertEqual(self.ver(False, 1 + i / 30), [2])
        self.ven[1] = True
        self.assertEqual((self.ver(False, 5), self.b._guardia), ([1], None))

    def test_si_ninguno_la_ve_se_deja_de_mirar_con_dos(self):
        self.ver(True, 0)
        self.ven = {1: False, 2: False}
        for i in range(30):
            self.assertEqual(self.ver(False, 1 + i / 30), [])
        self.assertIsNone(self.b._guardia)

    def test_si_se_arrepiente_vuelve_al_que_ya_la_tenia(self):
        self.ver(True, 0)
        self.ven[1] = False
        self.ver(False, 1)
        self.assertEqual(self.ver(True, 1.1), [2])

    def test_no_se_crean_una_y_otra_vez(self):
        hechos, crear = [], self.b._crear
        self.b._crear = lambda n: hechos.append(n) or crear(n)
        for i in range(20):
            self.ver(i % 2 == 0, i)
        self.assertEqual((hechos, self.cerrados), ([2, 1], []))
        self.b.cerrar()
        self.assertEqual(sorted(self.cerrados), [1, 2])


class Ritmo(unittest.TestCase):
    """Con qué frecuencia se mira la cámara: lo que no aporta nada, no se mira."""

    def test_con_la_mano_en_marcha_se_miran_todas(self):
        self.assertEqual(ritmo.cada(0.0), 0)
        self.assertEqual(ritmo.cada(2.0), 0)  # se acaba de ir: puede volver
        self.assertGreater(ritmo.cada(10.0), 0)
        self.assertGreater(ritmo.cada(60.0), ritmo.cada(10.0))

    def test_en_pausa_solo_corre_el_puno(self):
        self.assertGreater(ritmo.cada(0.0, pausado=True), 0.1)
        self.assertEqual(ritmo.cada(0.0, pausado=True, puno=True), 0)
        self.assertGreater(ritmo.cada(0.0, escribiendo=True), 0.1)
        self.assertEqual(ritmo.cada(60.0, pausado=True, mirando=True), 0)

    def test_sin_movimiento_no_se_busca(self):
        r, m = np.random.default_rng(0), ritmo.Movimiento()
        foto = lambda luz=0: (r.normal(90 + luz, 3, (90, 160))).astype(np.float32)
        self.assertTrue(m.hay(foto(), 0))
        self.assertFalse(any(m.hay(foto(i), 0.1 + i * 0.05) for i in range(10)))  # grano y luz no cuentan
        con_mano = foto()
        con_mano[40:62, 70:86] += 50
        self.assertTrue(m.hay(con_mano, 0.7))
        self.assertFalse(m.hay(con_mano, 0.8))
        self.assertTrue(m.hay(con_mano, 1.9))  # por si acaso, cada tanto se mira


class CarpetasDelEscritorio(unittest.TestCase):
    def test_se_abren_hablando(self):
        o, vistas = ordenes.Ordenes(None, None, None), []
        o.suyas, o.ensenar_carpeta = (lambda: {"Juegos": "a1", "Clase de música": "b2"}), vistas.append
        with patch.object(ordenes.subprocess, "Popen") as abre:
            self.assertEqual(o.hacer({"que": "abrir", "texto": "carpeta Juegos"}), "Abrir la carpeta Juegos")
            o.hacer({"que": "abrir", "texto": "juegos"})
            o.hacer({"que": "abrir", "texto": "carpeta de música"})
            self.assertEqual((vistas, abre.called), (["a1", "a1", "b2"], False))
            o.hacer({"que": "abrir", "texto": "descargas"})  # las de Windows, como siempre
            self.assertIn("shell:", abre.call_args.args[0][1])

    def test_el_icono_chico_con_marco_se_aprovecha(self):
        import escritorio

        p = np.zeros((256, 256, 4), np.uint8)
        p[0], p[-1], p[:, 0], p[:, -1] = 90, 90, 90, 90
        p[112:144, 112:144] = (10, 20, 200, 255)
        sale = escritorio._encajar(p)
        self.assertEqual(sale.shape, (128, 128, 4))
        self.assertTrue((np.abs(sale[64, 64].astype(int) - (200, 20, 10, 255)) < 2).all())
        self.assertGreater((sale[..., 3] > 200).mean(), 0.9)
        self.assertEqual(cv2.imdecode(np.frombuffer(escritorio._png(sale), np.uint8), cv2.IMREAD_UNCHANGED).shape, (128, 128, 4))


class Diario(unittest.TestCase):
    def test_lo_que_falla_deja_rastro(self):
        carpeta = tempfile.mkdtemp()
        with patch.object(registro, "_fichero", Path(carpeta) / "sucesos.txt"):
            self.assertEqual(registro.ultimos(), [])
            registro.suceso("Una cosa\ncon\tsaltos", "fallo")
            registro.suceso("La última")
            self.assertEqual([(s["tipo"], s["texto"]) for s in registro.ultimos()], [("nota", "La última"), ("fallo", "Una cosa con saltos")])
        shutil.rmtree(carpeta)

    def test_solo_cuentan_los_tirones_con_mano(self):
        s = registro.Sesion()
        for t, mano in ((0, 1), (0.03, 1), (0.6, 1), (0.63, 0), (3, 1), (3.03, 1)):
            s.foto(t, t + 0.02, mano)
        self.assertEqual((s.fotos, s.tirones, round(s.peor, 2)), (6, 1, 0.57))
        self.assertIn("1 tirones (el peor, 570 ms)", s.resumen())

    def test_se_cuenta_lo_que_gasta(self):
        g = registro.Gasto()
        g.medir()
        partes = g.medir()
        self.assertGreater(partes["motor"]["memoria"], 1e6)
        self.assertGreaterEqual(partes["motor"]["cpu"], 0)


class UnSoloMicrofono(unittest.TestCase):
    """Reiniciar PortAudio con otro micrófono aún abierto corrompe la memoria y tumba Batuta entera."""

    def test_el_segundo_espera_a_que_se_cierre_el_primero(self):
        import oido

        abiertos, mal = [], []
        entrada = lambda **_: abiertos.append(1) or types.SimpleNamespace(start=lambda: None, close=abiertos.pop)
        falso = types.SimpleNamespace(
            _terminate=lambda: abiertos and mal.append(1), _initialize=lambda: None, _exit_handler=lambda: None, RawInputStream=entrada
        )
        with patch.dict("sys.modules", sounddevice=falso):
            uno = oido.Microfono()
            threading.Timer(0.2, uno.cerrar).start()
            dos = oido.Microfono()
            self.assertEqual((mal, len(abiertos)), ([], 1))
            dos.cerrar()
            falso.RawInputStream = Mock(side_effect=OSError("no hay"))
            for _ in range(2):  # si no se puede abrir, no se queda cerrado para siempre
                self.assertRaises(OSError, oido.Microfono)


class PunteroDormido(unittest.TestCase):
    def test_duerme_al_llegar_y_despierta_al_mover(self):
        dado = []
        raton = types.SimpleNamespace(posicion=lambda: (100, 100), dentro=lambda x, y: (x, y), ejecutar=dado.append, soltar_todo=lambda: None)
        p = Puntero(raton)
        p.activar(True)
        p.start()
        time.sleep(0.05)
        self.assertEqual((p._hay.is_set(), dado), (False, []))
        for vez in (1, 2):
            p.mover(50, 0, time.perf_counter())
            p.parar()
            time.sleep(0.6)
            self.assertFalse(p._hay.is_set())
            self.assertEqual(dado[-1], ("mover", 100 + 50 * vez, 100))
            raton.posicion = lambda v=vez: (100 + 50 * v, 100)
        p.cerrar()


class SeTocan(unittest.TestCase):
    """El modelo entrenado es de cada uno y puede no estar: aquí se prueba lo que se hace con su opinión."""

    def juzgar(self, opinion, **medida):
        m = mano(TODOS, pulgar=True, **medida)
        Contacto({}).juzgar(m, opinion, 0)
        return m

    def test_si_lo_ve_claro_manda_la_imagen(self):
        si, no, duda = (self.juzgar(o) for o in (5, -5, 0.3))
        self.assertLess(si["pinzas"]["corazon"], 0.2)
        self.assertEqual(si["postura"], "libre")
        self.assertEqual(duda["pinzas"], mano(TODOS, pulgar=True)["pinzas"])
        self.assertGreaterEqual(no["pinzas"]["corazon"], 0.4)
        abierta = tuple(d for d in NUDILLOS if d != "corazon")
        m = mano(abierta, pinza="corazon")
        Contacto({}).juzgar(m, -5, 0)
        self.assertGreaterEqual(m["pinzas"]["corazon"], 0.4)

    def test_el_recorte_no_cambia_al_girar_la_mano(self):
        gris = cv2.GaussianBlur(np.random.default_rng(0).integers(0, 255, (400, 400), dtype=np.uint8), (0, 0), 6)
        p = np.full((21, 2), 200.0)
        p[0], p[9], p[12], p[4] = (200, 300), (200, 200), (195, 150), (205, 150)
        girada = cv2.rotate(gris, cv2.ROTATE_90_CLOCKWISE)
        q = np.stack([399 - p[:, 1], p[:, 0]], 1)
        a, b = recortar(gris, p, False, 0.6), recortar(girada, q, False, 0.6)
        self.assertEqual(a.shape, (LADO, LADO))
        self.assertLess(np.abs(a.astype(int) - b).mean(), 3)

    def test_con_los_dedos_en_el_borde_no_falla(self):
        p = np.zeros((21, 2))
        p[9] = (0, 90)
        for donde in ((0, 0), (399, 399), (-80, 900)):
            self.assertEqual(recortar(np.zeros((400, 400), np.uint8), p + donde, True, 0.8).shape, (LADO, LADO))


class PruebasMusica(unittest.TestCase):
    def setUp(self):
        self.avisos = []
        self.m = Musica(lambda: self.avisos.append(1))
        self.escrito = io.StringIO()
        self.m._proceso = types.SimpleNamespace(stdin=self.escrito)

    def test_solo_pasan_ordenes_conocidas(self):
        for orden, valor in (("pausa", None), ("ir", 12), ("volumen", 0.5), ("borrar", None), ("pausa\nabrir", None), ("ir", "9\nabrir"), ("ir", None), ("ir", float("nan")), ("volumen", -1)):
            self.m.ordenar(orden, valor)
        self.assertEqual(self.escrito.getvalue(), "pausa\nir 12.000\nvolumen 0.500\n")

    def test_la_cancion_avanza_sola_y_no_se_pasa_del_final(self):
        self.m._enterarse({"hay": True, "suena": True, "dura": 100, "va": 10})
        self.m.estado["_t"] -= 5
        self.assertAlmostEqual(self.m.ahora()["va"], 15, delta=0.2)
        self.m.estado["_t"] -= 500
        self.assertEqual(self.m.ahora()["va"], 100)

    def test_la_caratula_se_queda_hasta_que_deja_de_haber_musica(self):
        _, png = cv2.imencode(".png", np.full((640, 640, 3), (40, 30, 200), np.uint8))
        self.m._enterarse({"hay": True, "titulo": "Una"})
        self.m._enterarse({"caratula": base64.b64encode(png.tobytes()).decode()})
        self.m._enterarse({"hay": True, "titulo": "Otra del mismo disco"})
        self.assertTrue(self.m.ahora()["caratula"].startswith("data:image/jpeg"))
        self.assertEqual(self.m.ahora()["color"][1:3], "f0")  # rojo
        self.m._enterarse({"hay": False})
        self.assertEqual(self.m.ahora(), {"hay": False})

    def test_quita_el_marco_de_spotify(self):
        con_marco = np.full((300, 300, 3), 18, np.uint8)
        con_marco[:234, 33:267] = np.random.default_rng(0).integers(0, 255, (234, 234, 3))
        self.assertEqual(sin_marco(con_marco).shape, (234, 234, 3))
        lisa = np.random.default_rng(0).integers(0, 255, (300, 300, 3), dtype=np.uint8)
        self.assertEqual(sin_marco(lisa).shape, (300, 300, 3))


class SoloUnaMano(unittest.TestCase):
    """Con la derecha elegida, la izquierda no hace nada."""

    def setUp(self):
        self.c, self.turno = Control(), Turno("derecha")

    def ver(self, t, segundos, *manos):
        return ver(self.c, self.turno, t, segundos, *manos)

    def test_la_otra_no_mueve_nada_ni_pausa(self):
        for postura in (mano(APUNTA), mano()):
            _, t = self.ver(0, 2, ("izquierda", postura))
        self.assertEqual((self.turno.numero, self.c.pausado), (0, False))

    def test_la_buena_manda_aunque_la_otra_estuviera_antes(self):
        otra = ("izquierda", mano(APUNTA, dx=-0.25))
        _, t = self.ver(0, 1, otra)
        _, t = self.ver(t, 0.5, otra, ("derecha", mano(APUNTA, dx=0.25)))
        self.assertEqual((self.turno.numero, self.c.postura), (1, "apuntar"))

    def test_parada_no_le_quita_el_sitio_la_otra(self):
        _, t = self.ver(0, 1, ("derecha", mano(TODOS, pulgar=True, dx=0.25)))
        _, t = self.ver(t, 2, ("derecha", mano(TODOS, pulgar=True, dx=0.25)), ("izquierda", mano(APUNTA, dx=-0.25)))
        self.assertEqual((self.turno.numero, self.c.postura), (1, "palma"))

    def test_leerla_mal_un_momento_no_corta_un_arrastre(self):
        _, t = self.ver(0, 0.5, ("derecha", mano(APUNTA)))
        _, t = self.ver(t, 1.2, ("derecha", mano(pinza="indice")))
        o, t = self.ver(t, 1.5, ("izquierda", mano(pinza="indice")))
        self.assertEqual((sin_mover(o), self.c.armado, self.turno.numero), ([], True, 1))

    def test_si_se_le_dio_por_error_lo_pierde(self):
        _, t = self.ver(0, 0.3, ("derecha", mano(APUNTA)))
        _, t = self.ver(t, 2.5, ("izquierda", mano(APUNTA)))
        self.assertIsNone(self.turno.elegir([{"lado": "izquierda", "medida": mano(APUNTA)}], t, self.c))


class Ruedecita(unittest.TestCase):
    """Los cinco dedos juntos y la muñeca girando: el volumen. La mano es la del banco de pruebas."""

    @classmethod
    def setUpClass(cls):
        from herramientas import banco

        cls.b = banco
        cls.p = banco.posturas(np.random.default_rng(3))

    def hacer(self, *pasos, c=None):
        """Cada paso: (postura, grados de muñeca al acabar, segundos). Devuelve las órdenes de cada uno."""
        cam = self.b.Camara(np.random.default_rng(5), (0, 20, 0))
        self.c = c or Control()
        salida, t, antes, g = [], 0.0, "apuntar", 0.0
        for postura, grados, segundos in pasos:
            o, n = [], round(segundos * 30)
            for i in range(1, n + 1):
                k = min(i / 8, 1)
                p = self.b.mano(self.p[antes], self.p[postura], k)
                m = cam.ver(self.b.torcida(p, g + (grados - g) * i / n), 0, 0)
                o += self.c.paso(m, t, 1)
                t += 1 / 30
            salida.append(o)
            antes, g = postura, grados
        return salida

    @staticmethod
    def volumen(ordenes):
        return sum(o[1] for o in ordenes if o[0] == "volumen")

    def test_a_la_derecha_sube_y_a_la_izquierda_baja(self):
        _, quieta, sube, baja = self.hacer(("apuntar", 0, 0.5), ("agarre", 0, 0.7), ("agarre", 45, 0.8), ("agarre", -20, 1))
        self.assertLess(abs(self.volumen(quieta)), 0.03)
        self.assertGreater(self.volumen(sube), 0.15)
        self.assertLess(self.volumen(baja), -0.25)

    def test_agarrarla_y_soltarla_no_hace_clics_ni_mueve_el_cursor(self):
        o = self.hacer(("apuntar", 0, 0.5), ("agarre", 0, 0.7), ("agarre", 40, 0.7), ("abierta", 40, 0.6))
        self.assertEqual([x for x in sin_mover(o[1] + o[2] + o[3]) if x[0] != "volumen"], [])
        self.assertEqual(recorrido_total(o[2]), 0)
        self.assertFalse(self.c.perilla)

    def test_en_pausa_no_hace_nada(self):
        c = Control()
        c.pausado = True
        o = self.hacer(("agarre", 0, 0.7), ("agarre", 45, 0.8), c=c)
        self.assertEqual(self.volumen(o[1]), 0)

    def test_girar_la_mano_sin_agarrar_no_toca_el_volumen(self):
        for postura in ("abierta", "apuntar", "puno", "dos", "clic"):
            o = self.hacer((postura, 0, 0.4), (postura, 40, 0.5))
            self.assertEqual(self.volumen(o[0] + o[1]), 0, postura)

    def test_vale_una_garra_a_medio_cerrar(self):
        banco, r = self.b, np.random.default_rng(1)
        v = lambda d, s=0.05: np.array(d) + r.normal(0, s, (4, 4)) * (0.3, 1, 1, 1)  # noqa: E731
        for abierta in (0.0, 0.25, 0.45):
            self.p["media"] = banco.garra(v, abierta)
            o = self.hacer(("apuntar", 0, 0.4), ("media", 0, 0.6), ("media", 45, 0.8))
            self.assertGreater(self.volumen(o[2]), 0.2, abierta)

    def test_de_0_a_100_de_un_giro(self):
        o = self.hacer(("abierta", -60, 0.5), ("agarre", -60, 0.6), ("agarre", 60, 1.2))
        self.assertGreater(self.volumen(o[2]), 0.95)

    def test_al_soltar_se_queda_donde_estaba(self):
        o = self.hacer(("abierta", -40, 0.5), ("agarre", -40, 0.6), ("agarre", 50, 1), ("agarre", 50, 0.3), ("abierta", 0, 0.6))
        self.assertLess(abs(self.volumen(o[4])), 0.06)

    def test_volver_respeta_los_topes(self):
        v = Volumen()
        v._mando, v.nivel = object(), 0.9
        with patch("volumen._llamar"):
            v.mover(0.05, 1.0)
            v.mover(0.3, 2.0)
            v.mover(-0.2, 3.0)
            v.volver(2.5)
            self.assertEqual(v.nivel, 1.0)


class SinVolver(unittest.TestCase):
    def test_si_la_mano_no_vuelve_deja_de_decir_por_donde_se_fue(self):
        c = Control()
        for i in range(30):
            c.paso(mano(APUNTA, dx=0.36), i / 30, 1)
        visto = {}
        for i in range(30, 200):
            c.paso(None, i / 30, None)
            visto[round(i / 30 - 29 / 30, 2)] = (c.situacion, bool(c.bordes))
        self.assertEqual(visto[2.0], ("fuera", True))
        self.assertEqual(visto[4.0], ("sin_mano", False))


class MandosDeMentira:
    """Motor, música y volumen que no tocan nada: solo apuntan lo que les piden."""

    def __init__(self):
        self.hecho, self.estado, self.encendido, self.nivel = [], {"hay": True, "suena": True}, False, 0.5

    def encender(self, si):
        self.hecho.append(("camara", si))

    def ordenar(self, que):
        self.hecho.append(("musica", que))

    def poner(self, nivel):
        self.nivel = nivel
        return True

    def leer(self):
        return self.nivel

    suena = leer


class OrdenesHabladas(unittest.TestCase):
    def setUp(self):
        self.m = MandosDeMentira()
        self.o = ordenes.Ordenes(self.m, self.m, self.m)

    def hacer(self, que, texto="", donde="", numero=0):
        return self.o.hacer({"que": que, "texto": texto, "donde": donde, "numero": numero})

    def test_lo_que_no_esta_en_la_lista_no_se_hace(self):
        for que in ("borrar", "ejecutar", "_tecla_windows", "programas", "", None):
            with self.assertRaises(ordenes.NoPuedo):
                self.hacer(que)

    def test_todo_lo_de_la_lista_existe(self):
        for que in ordenes.QUE_HACE:
            self.assertTrue(callable(getattr(self.o, "hacer_" + que)))

    def test_solo_abre_paginas_de_internet(self):
        with patch.object(ordenes, "ir_a") as ir_a:
            self.hacer("web", "youtube.com")
            ir_a.assert_called_once_with("https://youtube.com", "")
            for mala in ("file:///c:/windows", "javascript:alert(1)", "localhost:8777", "127.0.0.1", "ms-settings:", "a@b.com", "", "http://x.com:81"):
                with self.assertRaises(ordenes.NoPuedo, msg=mala):
                    self.hacer("web", mala)
            self.assertEqual(ir_a.call_count, 1)

    def test_lo_que_se_busca_va_escapado(self):
        with patch.object(ordenes, "ir_a") as ir_a:
            self.hacer("buscar", 'gatos & "perros"', "youtube")
            self.assertEqual(ir_a.call_args[0][0], "https://www.youtube.com/results?search_query=gatos+%26+%22perros%22")

    def test_apagar_y_cerrar_piden_permiso_y_no_hacen_nada_solos(self):
        with patch.object(ordenes.subprocess, "run") as run, patch.object(ordenes, "ventanas", return_value=[(1, "chrome", "Hola - Google Chrome")]):
            for que, texto in (("apagar", ""), ("reiniciar", ""), ("suspender", ""), ("cerrar", "Chrome")):
                with self.assertRaises(ordenes.ConPermiso):
                    self.hacer(que, texto)
            run.assert_not_called()

    def test_para_confirmar_hay_que_decir_la_frase(self):
        di = "sí, apágalo"
        for vale in ("Sí, apágalo.", "Oye Windows, sí, apágalo", "sí, sí, apágalo", "Sí. Apagalo"):
            self.assertTrue(ordenes.confirma(vale, di), vale)
        for no in ("Sí.", "Vale", "Apágalo", "No, no lo apagues", "Sí, ciérralo", "", "si no apágalo", "y entonces sí, apágalo"):
            self.assertFalse(ordenes.confirma(no, di), no)

    def test_el_volumen_no_se_pasa(self):
        self.hacer("volumen", numero=900)
        self.assertEqual(self.m.nivel, 1)
        self.hacer("cambiar_volumen", numero=-30)
        self.assertAlmostEqual(self.m.nivel, 0.7)

    def test_el_brillo_no_se_pasa_y_dice_si_no_puede(self):
        puesto = []
        with patch.object(ordenes.brillo, "poner", side_effect=lambda n: puesto.append(n) or 1), patch.object(ordenes.brillo, "leer", return_value=90):
            self.assertEqual(self.hacer("brillo", numero=150), "Brillo al 100 %")
            self.assertEqual(self.hacer("cambiar_brillo", numero=-30), "Brillo al 60 %")
            self.hacer("cambiar_brillo")  # si no dice cuánto, 20
        self.assertEqual(puesto, [100, 60, 100])
        with patch.object(ordenes.brillo, "poner", return_value=0), self.assertRaises(ordenes.NoPuedo):
            self.hacer("brillo", numero=50)
        with patch.object(ordenes.brillo, "leer", return_value=None), self.assertRaises(ordenes.NoPuedo):
            self.hacer("cambiar_brillo", numero=10)

    def test_buscar_un_archivo_abre_la_busqueda_del_explorador(self):
        with patch.object(ordenes.subprocess, "Popen") as abre:
            self.assertEqual(self.hacer("buscar_archivo", "factura luz"), "Buscar «factura luz» en tus carpetas")
        (orden,), _ = abre.call_args
        self.assertTrue(orden[1].startswith("search-ms:") and "factura%20luz" in orden[1])
        with self.assertRaises(ordenes.NoPuedo):
            self.hacer("buscar_archivo", "")

    def test_pausar_lo_que_ya_esta_parado_no_lo_pone_en_marcha(self):
        self.hacer("musica", "pausa")
        self.m.estado["suena"] = False
        self.hacer("musica", "pausa")
        self.assertEqual(self.m.hecho, [("musica", "pausa")])

    def test_encuentra_los_programas_por_su_nombre(self):
        lista = ["Google Chrome", "Chrome Remote Desktop", "Word", "Calculadora", "Visual Studio Code"]
        for dice, es in (("Chrome", "Google Chrome"), ("la calculadora", "Calculadora"), ("vs code", "Visual Studio Code"), ("Photoshop", None), ("", None)):
            self.assertEqual(ordenes.mas_parecido(dice, lista), es)


    def test_claude_suena_a_muchas_cosas(self):
        lista = ["Claude", "Clash Royale", "Google Chrome", "ChatGPT"]
        for dice in ("Claude", "Claudia", "Cloud", "Clod", "claud", "Klaus"):
            self.assertEqual(ordenes.mas_parecido(dice, lista), "Claude", dice)
        self.assertEqual(ordenes.mas_parecido("Cloud", ["Claude", "Cloud"]), "Cloud")  # si hay uno que se llama así

    VENTANAS = [(1, "batuta", "Batuta"), (2, "claude", "Claude"), (3, "chrome", "Vídeo - YouTube - Google Chrome"), (4, "chrome", "Correo - Google Chrome"), (5, "explorer", "Program Manager"), (6, "explorer", "Descargas - Explorador de archivos")]
    GRANDE = {"id": 10, "todo": (-1920, 0, 0, 1080), "libre": (-1920, 0, 0, 1032), "principal": False, "ancho": 24}
    CHICA = {"id": 20, "todo": (0, 0, 1920, 1080), "libre": (0, 0, 1920, 1020), "principal": True, "ancho": 14}

    def test_minimiza_por_el_programa_o_por_la_pagina(self):
        for dice, cuales in (("Cloud", [2]), ("YouTube", [3]), ("Chrome", [3, 4]), ("explorador de archivos", [6]), ("", [2])):
            fuera = []
            with patch.object(ordenes, "ventanas", return_value=self.VENTANAS), patch.object(colocar, "minimizar", fuera.append), \
                    patch.object(colocar, "delante", return_value=1), patch.object(colocar, "minimizada", return_value=False):
                self.hacer("minimizar", dice)
            self.assertEqual(fuera, cuales, dice)
        with patch.object(ordenes, "ventanas", return_value=self.VENTANAS), self.assertRaises(ordenes.NoPuedo):
            self.hacer("minimizar", "Photoshop")

    def test_lleva_la_ventana_a_la_pantalla_que_dices(self):
        lista = [self.GRANDE, self.CHICA]
        for donde, es in (("pantalla grande", 10), ("pequeña", 20), ("principal", 20), ("secundaria", 10), ("izquierda", 10), ("derecha", 20), ("otra", 10), ("", 10)):
            self.assertEqual(colocar.elegir(ordenes.llano(donde), lista, 20)["id"], es, donde)
        with patch.object(colocar, "monitores", return_value=[self.CHICA]), self.assertRaises(ordenes.NoPuedo):
            self.hacer("mover_ventana", "Claude", "grande")

    def test_al_cambiar_de_pantalla_la_ventana_cabe_y_queda_en_el_mismo_sitio(self):
        de, a = (0, 0, 1920, 1020), (-1280, 0, 0, 700)
        self.assertEqual(colocar.recolocar((1420, 520, 1920, 1020), de, a), (-500, 200, 500, 500))  # pegada a la esquina, sigue pegada
        self.assertEqual(colocar.recolocar((0, 0, 1920, 1020), de, a), (-1280, 0, 1280, 700))


class ComoEstaElEquipo(unittest.TestCase):
    def test_la_bateria_dice_lo_que_queda_o_lo_que_tarda(self):
        leer = equipo.leer_bateria
        self.assertEqual(leer(50, False, False, 7200, 30_000, 60_000, -15_000)["minutos"], 120)
        self.assertEqual(leer(50, False, False, None, 30_000, 60_000, -15_000)["minutos"], 120)  # Windows aún no lo sabe
        self.assertEqual(leer(50, True, True, None, 30_000, 60_000, 45_000)["minutos"], 40)
        self.assertEqual(leer(80, True, False, None, 48_000, 60_000, 0), {"nivel": 80, "enchufado": True, "carga": False, "minutos": None, "vatios": None})
        self.assertIsNone(leer(50, False, False, None, 30_000, 60_000, -2**31)["vatios"])  # así dice que no lo sabe

    def test_el_wifi_en_cualquier_idioma(self):
        es = "    Estado                 : conectado\n    SSID                   : Mi casa: 5G \n    AP BSSID               : aa:bb\n    Banda                  : 5 GHz\n    Señal                  : 75%\n"
        self.assertEqual(equipo.leer_wifi(es), {"nombre": "Mi casa: 5G", "senal": 75, "banda": "5"})
        self.assertEqual(equipo.leer_wifi("  SSID : Bar\n  Band : 2.4 GHz\n  Signal : 100% \n"), {"nombre": "Bar", "senal": 100, "banda": "2.4"})
        self.assertIsNone(equipo.leer_wifi("There is no wireless interface"))

    def test_leerlo_de_verdad(self):
        self.assertEqual(ctypes.sizeof(equipo.Tarjeta), 1352)  # lo que mide MIB_IF_ROW2
        e = equipo.Equipo()
        e.leer()
        d = e.leer()
        self.assertTrue(0 < d["memoria"]["usa"] < d["memoria"]["total"] and 0 < d["disco"]["usa"] < d["disco"]["total"])
        self.assertNotIn("titulo", json.dumps(d))


class ConsultasDeGroq(unittest.TestCase):
    @staticmethod
    def dice(quedan, vuelve="2h30m", **mas):
        return {"x-ratelimit-remaining-requests": str(quedan), "x-ratelimit-limit-requests": "100", "x-ratelimit-reset-requests": vuelve, **mas}

    def test_entiende_los_tiempos(self):
        for texto, es in (("2m59.56s", 179.56), ("7.66s", 7.66), ("1h2m3s", 3723), ("120ms", 0.12), ("2", 2), ("", None), (None, None), ("pronto", None)):
            self.assertEqual(segundos(texto), es, texto)
        self.assertEqual([dentro_de(s) for s in (20, 60, 600, 7300)], ["menos de un minuto", "1 minuto", "10 minutos", "2 horas"])

    def test_se_acuerda_al_volver_a_abrir(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "consultas.json"
            Consultas(f).apuntar("a", 200, self.dice(97))
            visto = Consultas(f).ahora()["a"]
            self.assertEqual((visto["quedan"], visto["de"]), (97, 100))
            self.assertAlmostEqual(visto["llenas_en"], 9000, delta=2)
            f.write_text("[roto")
            self.assertEqual(Consultas(f).ahora(), {})

    def test_pasada_la_hora_vuelven_a_estar_todas(self):
        c = Consultas()
        c.apuntar("a", 200, self.dice(3))
        self.assertEqual(c.ahora()["a"]["quedan"], 3)
        with patch("consultas.time.time", return_value=c.modelos["a"]["llenas"] + 1):
            self.assertEqual(c.ahora()["a"]["quedan"], 100)

    def test_sin_consultas_no_lo_intenta_hasta_que_vuelvan(self):
        c = Consultas()
        c.apuntar("a", 429, self.dice(0, **{"retry-after": "300"}))
        self.assertFalse(c.puede("a"))
        self.assertTrue(c.puede("b"))
        self.assertAlmostEqual(c.vuelven(["a"]), 300, delta=2)
        with patch("consultas.time.time", return_value=c.modelos["a"]["espera"] + 1):
            self.assertTrue(c.puede("a"))

    def test_un_error_sin_cuentas_no_borra_lo_que_se_sabia(self):
        c = Consultas()
        c.apuntar("a", 200, self.dice(50))
        c.apuntar("a", 500, {})
        self.assertEqual(c.ahora()["a"]["quedan"], 50)


class Hablar(unittest.TestCase):
    def test_sabe_si_le_llaman(self):
        for texto, queda in (
            ("Oye Windows, ábreme Chrome.", "ábreme Chrome"),
            ("Oye, Windows. ¿Qué hora es?", "¿Qué hora es?"),
            ("y por eso, oye Windows, pausa", "pausa"),
            ("Hoy Windows, sube el volumen", "sube el volumen"),
            ("Oye Grok", ""),
            ("En este vídeo hoy Windows 11 trae cosas", None),
            ("Oye, Juan, dos cosas", None),
            ("", None),
        ):
            self.assertEqual(sin_llamada(texto), queda, texto)

    def test_la_clave_se_guarda_cifrada(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "claves.dat"
            cifrado.guardar(f, "gsk_secreto")
            self.assertNotIn(b"secreto", f.read_bytes())
            self.assertEqual(cifrado.leer(f), "gsk_secreto")
            cifrado.borrar(f)
            self.assertIsNone(cifrado.leer(f))

    def con_voz(self, prueba):
        """Una voz sin micrófono ni internet. `prueba(voz, sonar)`: sonar(segundos, fuerza) mete sonido."""

        class Oido:
            def __init__(self, al_sonar, al_oir, al_fallar):
                self.al_sonar = al_sonar

            def start(self):
                pass

            cerrar = start

            def is_alive(self):
                return False

        class Cerebro(CerebroDePrueba):
            clave, consultas, dice = None, Consultas(), ""

            async def oir(self, _):
                return self.dice

            async def cerrar(self):
                pass

        async def todo():
            with tempfile.TemporaryDirectory() as d, patch.object(ordenes.Ordenes, "programas", return_value={}):
                m = MandosDeMentira()
                voz = Voz(lambda: None, m, m, m, Path(d), Cerebro(), Oido)
                voz._cerebro.clave = "gsk_x"
                voz.elegir({"si": True})
                azar = np.random.default_rng(0)

                async def sonar(segundos, fuerza):
                    for _ in range(round(segundos / 0.08)):
                        voz._sonido.poner(azar.normal(0, fuerza, 1280).astype(np.int16).tobytes())
                        await asyncio.sleep(0)
                        await asyncio.sleep(0)

                await prueba(voz, sonar)
                await voz.cerrar()

        asyncio.run(todo())

    def test_la_frase_acaba_al_callarse(self):
        async def prueba(voz, sonar):
            await sonar(3, 30)
            desde = voz._sonido.oidas
            await sonar(1, 3000)  # «Oye Windows»
            hasta = voz._sonido.oidas
            frase = asyncio.create_task(voz._frase(desde, hasta, sola=True))
            await sonar(1.5, 30)
            await sonar(2, 3000)
            await sonar(0.6, 30)  # una pausa corta no la corta
            await sonar(1, 3000)
            self.assertFalse(frase.done())
            await sonar(1.2, 30)
            self.assertAlmostEqual(len(await frase) / 2 / MUESTRAS, 1 + 1.5 + 2 + 0.6 + 1 + 0.9 + 0.33, delta=0.3)

        self.con_voz(prueba)

    def test_tras_contestar_sigue_escuchando_sin_llamarle(self):
        async def prueba(voz, sonar):
            pedidos = []

            async def pensar(pide, antes, seguido=False):
                pedidos.append(pide)
                return ("Bien, ¿y tú?" if len(pedidos) == 1 else "Me alegro."), []

            async def contestar(*_):
                pass

            async def dejar_pasar():
                for _ in range(50):
                    await asyncio.sleep(0.002)

            voz._cerebro.pensar, voz._contestar = pensar, contestar
            voz._cerebro.dice = "Oye Windows, ¿qué tal?"
            await sonar(3, 30)
            desde = voz._sonido.oidas
            await sonar(1, 3000)  # «Oye Windows, ¿qué tal?»
            voz._empezar_charla(desde, voz._sonido.oidas, sola=False)
            await sonar(1.5, 30)
            await dejar_pasar()
            self.assertEqual(len(pedidos), 1)
            self.assertEqual((voz.estado["que"], voz.estado.get("sigue")), ("oyendo", True))  # sin volver a llamarle

            voz._cerebro.dice = "Bien también"
            await sonar(1, 3000)
            await sonar(1.5, 30)
            await dejar_pasar()
            self.assertEqual(pedidos[1:], ["Bien también"])
            self.assertEqual([a[1:] for a in voz._antes], [(pedidos[0], "Bien, ¿y tú?"), ("Bien también", "Me alegro.")])

            await sonar(7, 30)  # si te callas, se acaba
            await dejar_pasar()
            self.assertEqual(voz.estado["que"], "espera")

        self.con_voz(prueba)

    def test_tras_hacer_algo_tambien_sigue_escuchando(self):
        async def prueba(voz, sonar):
            async def pensar(pide, antes, seguido=False):
                return "", [{"que": "volumen", "valor": 0.5}]

            async def contestar(*_):
                pass

            voz._cerebro.pensar, voz._contestar = pensar, contestar
            voz._ordenes.hacer = lambda accion: "Volumen al 50 %"
            voz._cerebro.dice = "Oye Windows, volumen a la mitad"
            await sonar(3, 30)
            desde = voz._sonido.oidas
            await sonar(1, 3000)
            voz._empezar_charla(desde, voz._sonido.oidas, sola=False)
            await sonar(1.5, 30)
            for _ in range(50):
                await asyncio.sleep(0.002)
            self.assertEqual((voz.estado["que"], voz.estado.get("sigue")), ("oyendo", True))  # «¿y el Barça?» sin volver a llamarle
            self.assertEqual(voz.estado["charla"][0]["tu"], "volumen a la mitad")

        self.con_voz(prueba)

    def test_solo_si_es_lo_unico_que_dices_se_calla(self):
        for dicho in ("Cállate.", "Vale, cállate ya", "Para, para", "Párate", "Déjalo, gracias", "Oye Windows, cállate", "no te hablo a ti", "Basta ya, por favor", "nada más, gracias"):
            self.assertTrue(ordenes.es_parar(dicho), dicho)
        for dicho in ("Para la música", "Espera un momento y abre Chrome", "Pausa", "vale", "no", "gracias", "ya he llegado", "", "Cállate y abre Spotify"):
            self.assertFalse(ordenes.es_parar(dicho), dicho)
        # Recién llamado, «para» puede ser para la música
        self.assertFalse(ordenes.es_parar("para", seguido=False))
        self.assertTrue(ordenes.es_parar("cállate", seguido=False))

    def test_un_video_tras_contestar_acaba_la_charla(self):
        """`pensar` dice que no iba con él: ni contesta, ni hace nada, ni lo recuerda. Y con «cállate», ni pregunta."""
        for dicho, piensa in (("y no olvidéis suscribiros al canal", 2), ("cállate", 1)):
            async def prueba(voz, sonar):
                pedidos, contestado = [], []

                async def pensar(pide, antes, seguido=False):
                    pedidos.append(seguido)
                    return (None if seguido else "Son las tres."), []

                async def contestar(texto, *_):
                    contestado.append(texto)

                voz._cerebro.pensar, voz._contestar = pensar, contestar
                voz._cerebro.dice = "Oye Windows, ¿qué hora es?"
                await sonar(3, 30)
                desde = voz._sonido.oidas
                await sonar(1, 3000)
                voz._empezar_charla(desde, voz._sonido.oidas, sola=False)
                await sonar(1.5, 30)
                for _ in range(50):
                    await asyncio.sleep(0.002)
                voz._cerebro.dice = dicho
                await sonar(1, 3000)
                await sonar(1.5, 30)
                for _ in range(50):
                    await asyncio.sleep(0.002)
                self.assertEqual((voz.estado["que"], len(pedidos), contestado, len(voz._antes)), ("espera", piensa, ["Son las tres."], 1))

            self.con_voz(prueba)

    def test_un_fondo_mas_bajo_que_tu_no_alarga_la_frase(self):
        async def prueba(voz, sonar):
            await sonar(3, 30)
            aqui = voz._sonido.oidas
            frase = asyncio.create_task(voz._frase(aqui, aqui, sola=True))
            await sonar(0.3, 30)
            await sonar(1.5, 4000)
            await sonar(1.2, 400)  # el vídeo, 20 dB por debajo, no se calla
            self.assertTrue(frase.done())

        self.con_voz(prueba)

    def test_callate_lo_para_en_el_acto(self):
        async def prueba(voz, sonar):
            for que in ("hablando", "pensando", "oyendo"):
                voz._charla = asyncio.create_task(asyncio.sleep(60))
                voz._poner(que)
                voz._oye(["calla", "0.8", "0.5", "1.0"], 0)
                await asyncio.sleep(0)
                self.assertEqual((voz.estado["que"], voz._charla.cancelled()), ("espera", True))

        self.con_voz(prueba)

    def test_se_ve_lo_seguro_que_estaba_al_llamarle(self):
        async def prueba(voz, sonar):
            voz._oye(["quiza"], 0)
            self.assertEqual(voz.estado["que"], "espera")  # el primer indicio ya no enseña «Te escucho»
            voz._oye(["oye", "0.31", "0.5", "1.4"], 0)
            self.assertEqual(voz.estado["que"], "espera")
            self.assertEqual([(o["seguro"], o["vale"]) for o in voz.estado["oidos"]], [(0.31, False)])

        self.con_voz(prueba)

    def test_a_cero_el_volumen_queda_silenciado_y_al_subir_no(self):
        import volumen

        llamadas = []
        v = volumen.Volumen()
        v._mando, v.nivel = object(), 0.3
        with patch.object(volumen, "_llamar", lambda _o, i, _t, *a: llamadas.append((i, a[0]))):
            v._poner(0.0)
            v._poner(0.2)
        self.assertEqual(llamadas, [(7, 0.0), (14, True), (7, 0.2), (14, False)])

    def test_si_esta_silenciado_al_llamarle_sigue_silenciado(self):
        import volumen

        for callado in (True, False):
            v = volumen.Volumen()

            def abrir(v=v):
                v._mando, v.nivel = object(), 0.6

            def llamar(_o, i, _t, *a, callado=callado):
                if i == 15:
                    a[0]._obj.value = callado

            puestos = []

            async def prueba(voz, _sonar, v=v, puestos=puestos):
                voz._volumen = v
                await voz._bajar_sonido()
                await voz._subir_sonido()

            with patch.object(volumen, "_llamar", llamar), patch.object(v, "abrir", abrir), patch.object(v, "_poner", puestos.append):
                self.con_voz(prueba)
            self.assertEqual(puestos == [], callado)

    def test_una_respuesta_larga_se_dice_entera_por_trozos(self):
        trozos = voz_mod.partir("Puedo abrir programas. " * 30)
        self.assertGreater(len(trozos), 2)
        self.assertTrue(all(len(t) < 240 and t.endswith(".") for t in trozos))
        self.assertEqual(" ".join(trozos), ("Puedo abrir programas. " * 30).strip())

        async def prueba(voz, sonar):
            dichos = []

            async def decir(texto, _voz):
                dichos.append(texto)
                return b"x" * 600

            async def callarse():  # la isla acaba cada trozo enseguida
                while len(dichos) < len(trozos) or not voz._callado.is_set():
                    voz._callado.set()
                    await asyncio.sleep(0.01)

            voz.altavoces = 1
            with patch.object(voz_mod, "decir", decir):
                calla = asyncio.create_task(callarse())
                self.assertTrue(await voz._hablar("Puedo abrir programas. " * 30))
                calla.cancel()
            self.assertEqual(dichos, trozos)

        self.con_voz(prueba)

    def test_si_no_dices_nada_no_manda_nada(self):
        async def prueba(voz, sonar):
            await sonar(4, 30)
            hasta = voz._sonido.oidas
            frase = asyncio.create_task(voz._frase(hasta, hasta, sola=True))
            await sonar(6, 30)
            self.assertIsNone(await frase)

        self.con_voz(prueba)

    def preguntar(self, dice=None, boton=None, espera=0):
        hecho = []

        async def prueba(voz, sonar):
            voz._cerebro.dice = dice
            await sonar(3, 30)
            permiso = ordenes.ConPermiso("¿Lo apago?", "sí, apágalo", lambda: hecho.append(1) or "Apagar", espera, "En")
            with patch.object(ordenes.Ordenes, "hacer", side_effect=permiso):
                tarea = asyncio.create_task(voz._cumplir("", [{"que": "apagar"}], []))
                await asyncio.sleep(0.5)
                if boton:
                    voz.ordenar(boton)
                elif dice:
                    await sonar(1.5, 3000)
                    await sonar(1.2, 30)
                else:
                    await sonar(9, 30)
                if espera:
                    await asyncio.sleep(0.3)
                    self.assertEqual(voz.estado["que"], "cuenta")
                    voz.ordenar("no")
                await tarea

        self.con_voz(prueba)
        return bool(hecho)

    def test_solo_lo_hace_si_lo_confirmas(self):
        self.assertTrue(self.preguntar("Sí, apágalo."))
        self.assertTrue(self.preguntar(boton="si"))
        self.assertFalse(self.preguntar("Sí."))
        self.assertFalse(self.preguntar("No."))
        self.assertFalse(self.preguntar(boton="no"))
        self.assertFalse(self.preguntar())  # callarse es que no

    def test_se_puede_parar_en_la_cuenta_atras(self):
        self.assertFalse(self.preguntar("Sí, apágalo.", espera=10))


class MovilDeMentira:
    """La punta del móvil, escrita aparte para comprobar que las dos se entienden. Igual que en Kotlin."""

    def __init__(self, id_pc):
        self.yo, self.dedo, self.id_pc = tunel.Identidad(), tunel.Identidad(), id_pc
        self.id = self.yo.id
        self.va = self.llega = 0

    def hola(self):
        self.suelta = ec.generate_private_key(tunel.CURVA)
        self.punto = self.suelta.public_key().public_bytes(*tunel.PUNTO)
        return b"\x01" + self.punto

    def contestar(self, datos):
        suyo, largo = datos[1:66], int.from_bytes(datos[66:68], "big")
        clave, firma = datos[68 : 68 + largo], datos[68 + largo :]
        self.guion = b"batuta-tunel-1" + self.id + self.id_pc + self.punto + suyo
        assert sha256(clave).digest() == self.id_pc and tunel.firmado(clave, self.guion + b"pc", firma), "no es el ordenador del código"
        comun = self.suelta.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(tunel.CURVA, suyo))
        k = HKDF(hashes.SHA256(), 64, salt=sha256(self.guion).digest(), info=b"batuta").derive(comun)
        self.mio, self.suyo = AESGCM(k[:32]), AESGCM(k[32:])
        return b"\x03" + len(self.yo.publica).to_bytes(2, "big") + self.yo.publica + self.yo.firmar(self.guion + b"movil")

    def sobre(self, mensaje, adjunto=b""):
        self.va += 1
        return b"\x09" + self.va.to_bytes(8, "big") + self.mio.encrypt(self.va.to_bytes(12, "big"), tunel.juntar(mensaje, adjunto), None)

    def abrir(self, datos):
        return tunel.separar(self.suyo.decrypt(bytes(4) + datos[1:9], datos[9:], None))

    def prueba(self, secreto, **cambia):
        huella = self.dedo.publica
        sello = tunel.sello(secreto, self.guion, huella)
        return {"t": "emparejar", "nombre": "Mi <b>móvil</b>", "huella": base64.b64encode(huella).decode(), "prueba": base64.b64encode(sello).decode(), **cambia}


class ElTunel(unittest.TestCase):
    def unir(self):
        pc = tunel.Identidad()
        movil = MovilDeMentira(pc.id)
        punta = tunel.Tunel(pc, movil.yo.id)
        punta.saludo(movil.contestar(punta.saludo(movil.hola())))
        return pc, movil, punta

    def test_se_entienden(self):
        _, movil, punta = self.unir()
        self.assertEqual(punta.abrir_sobre(movil.sobre({"a": "ñ"}, b"123")), ({"a": "ñ"}, b"123"))
        self.assertEqual(movil.abrir(punta.cerrar_sobre({"b": 1}, b"\x00")), ({"b": 1}, b"\x00"))
        self.assertEqual(punta.clave, movil.yo.publica)

    def test_no_vale_repetir_ni_cambiar_un_sobre(self):
        _, movil, punta = self.unir()
        uno = movil.sobre({"t": "orden"})
        punta.abrir_sobre(uno)
        dos = bytearray(movil.sobre({"t": "orden"}))
        dos[-1] ^= 1
        for malo in (uno, bytes(dos), b"\x09", b"", b"\x09" + bytes(40)):
            with self.assertRaises(tunel.Roto):
                punta.abrir_sobre(malo)

    def test_el_servidor_no_puede_ponerse_en_medio(self):
        pc, espia = tunel.Identidad(), tunel.Identidad()
        movil = MovilDeMentira(pc.id)
        falso = tunel.Tunel(espia, movil.yo.id)  # contesta el servidor, haciéndose pasar por el ordenador
        with self.assertRaises(AssertionError):
            movil.contestar(falso.saludo(movil.hola()))
        # y al revés: se hace pasar por un móvil que no es
        intruso = MovilDeMentira(pc.id)
        intruso.id = movil.yo.id
        punta = tunel.Tunel(pc, movil.yo.id)
        hola = punta.saludo(intruso.hola())
        with self.assertRaises(tunel.Roto):
            punta.saludo(intruso.contestar(hola))
        with self.assertRaises(tunel.Roto):  # sin presentarse tampoco
            punta.abrir_sobre(b"\x09" + bytes(60))

    def test_puntos_raros_no_lo_tumban(self):
        for raro in (b"", b"\x04" + bytes(64), bytes(65), b"\x02" + bytes(32)):
            with self.assertRaises(tunel.Roto):
                tunel.Tunel(tunel.Identidad(), bytes(32)).saludo(b"\x01" + raro)


class DesdeElMovil(unittest.TestCase):
    """Movil de verdad, sin servidor: lo que mandaría a la red se queda en una lista."""

    def con_movil(self, prueba):
        class Red:
            def __init__(self):
                self.salen, self.avisos = [], []

            async def send_bytes(self, datos):
                self.salen.append(datos)

            async def send_json(self, mensaje):
                self.avisos.append(mensaje)

        class Cerebro(CerebroDePrueba):
            clave, consultas, respuesta, acciones, oyo = "gsk_x", Consultas(), "Madrid.", [], "¿Capital de España?"

            async def oir(self, _):
                return self.oyo

            async def pensar(self, pide, antes, seguido=False):
                self.pide, self.antes = pide, antes
                return self.respuesta, self.acciones

            async def cerrar(self):
                pass

        async def todo():
            with tempfile.TemporaryDirectory() as d, patch.object(ordenes.Ordenes, "programas", return_value={}), patch.object(movil.pantalla, "bloqueada", return_value=False):
                m = MandosDeMentira()
                m.ahora = lambda: {"hay": True, "titulo": "Canción", "caratula": "data:image/jpeg;base64,QUJD"}
                m.empezar = lambda: None
                voz = Voz(lambda: None, m, m, m, Path(d), Cerebro(), None)
                voz._cerebro.clave = "gsk_x"
                self.mandos, self.datos = m, Path(d)
                t = movil.Movil(lambda: None, voz, m, m, Path(d))
                t._ws, t._servidor = Red(), "https://x.org"
                t._equipo.leer = Mock(side_effect=OSError)  # sin el estado del ordenador, salvo en su prueba
                await prueba(t)
                for c in list(t._charlas):
                    t._colgar(c)
                await voz.cerrar()

        asyncio.run(todo())

    def test_el_estado_del_ordenador_llega_solo_y_mas_a_menudo_si_lo_miras(self):
        async def prueba(t):
            with patch.object(t._equipo, "leer", return_value={"cpu": 7}), patch.object(movil, "MIRAR", 0.01):
                aparato = await self.emparejado(t)
                await asyncio.sleep(0.7)
                solo = [m for m in self.llegan(t, aparato) if m[0]["t"] == "equipo"]
                await t._sobre(aparato.yo.id, aparato.sobre({"t": "equipo", "si": True}))
                self.assertEqual([m for m in self.llegan(t, aparato) if m[0]["t"] == "equipo"], [({"t": "equipo", "cpu": 7}, b"")])
                self.assertGreaterEqual(len(solo), 1)

        self.con_movil(prueba)

    async def saludar(self, t, aparato):
        await t._sobre(aparato.yo.id, aparato.hola())
        await t._sobre(aparato.yo.id, aparato.contestar(t._ws.salen.pop()[32:]))

    async def emparejado(self, t):
        await t.emparejar()
        aparato = MovilDeMentira(t._yo.id)
        await self.saludar(t, aparato)
        await t._sobre(aparato.yo.id, aparato.sobre(aparato.prueba(t._qr["secreto"])))
        self.llegan(t, aparato)
        return aparato

    @staticmethod
    def llegan(t, aparato):
        sale = [aparato.abrir(s[32:]) for s in t._ws.salen]
        t._ws.salen.clear()
        return sale

    async def pedir(self, t, aparato, mensaje, adjunto=b"", espera=0.1):
        await t._sobre(aparato.yo.id, aparato.sobre({"n": 1, **mensaje}, adjunto))
        await asyncio.sleep(espera)
        return self.llegan(t, aparato)

    def test_se_empareja_con_el_codigo_y_se_acuerda(self):
        async def prueba(t):
            await t.emparejar()
            aparato = MovilDeMentira(t._yo.id)
            await self.saludar(t, aparato)
            await t._sobre(aparato.yo.id, aparato.sobre(aparato.prueba(t._qr["secreto"])))
            llega = self.llegan(t, aparato)
            self.assertEqual([m["t"] for m, _ in llega], ["emparejado", "estado", "musica"])
            self.assertEqual(llega[2][1], b"ABC")
            self.assertEqual(t.estado["moviles"][0]["nombre"], "Mi bmóvilb")
            self.assertIsNone(t.estado["qr"])  # cada código vale una vez
            self.assertNotIn(b"clave", (self.datos / "movil.dat").read_bytes())
            otra_vez = movil.Movil(lambda: None, t._voz, t._motor, t._musica, self.datos)
            self.assertEqual((otra_vez._yo.id, list(otra_vez._moviles)), (t._yo.id, [aparato.yo.id]))

        self.con_movil(prueba)

    def test_sin_ver_el_codigo_no_hay_manera(self):
        async def prueba(t):
            for secreto, cambia in ((bytes(16), {}), (None, {"prueba": ""}), (None, {"huella": base64.b64encode(b"otra").decode()}), (None, {"t": "orden", "texto": "apaga"})):
                await t.emparejar()
                aparato = MovilDeMentira(t._yo.id)
                await self.saludar(t, aparato)
                await t._sobre(aparato.yo.id, aparato.sobre(aparato.prueba(secreto or t._qr["secreto"], **cambia)))
                self.assertEqual((t._moviles, t._charlas), ({}, {}))
            t._qr["hasta"] = 0  # caducado
            aparato = MovilDeMentira(t._yo.id)
            await self.saludar(t, aparato)
            await t._sobre(aparato.yo.id, aparato.sobre(aparato.prueba(t._qr["secreto"])))
            self.assertEqual(t._moviles, {})

        self.con_movil(prueba)

    def test_pregunta_y_contesta(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            llega = await self.pedir(t, aparato, {"t": "orden"}, bytes(3200))
            self.assertEqual([(m["paso"], m["texto"]) for m, _ in llega], [("oido", "¿Capital de España?"), ("fin", "Madrid.")])
            await self.pedir(t, aparato, {"t": "orden", "texto": "¿y la de Francia?"})
            self.assertEqual((t._voz._cerebro.pide, t._voz._cerebro.antes), ("¿y la de Francia?", [("¿Capital de España?", "Madrid.")]))

        self.con_movil(prueba)

    def test_apagar_necesita_la_huella_y_se_puede_parar(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            pc = movil.b64(t._yo.id)

            def firma(quien, para, reto):
                return base64.b64encode(quien.firmar(f"batuta-huella-1\n{pc}\n{para}\n{reto}".encode())).decode()

            with patch.object(ordenes.subprocess, "run") as run:
                for caso in ("no", "otra clave", "otra cosa", "basura", "para", "bien"):
                    (m, _), *_ = await self.pedir(t, aparato, {"t": "accion", "que": "apagar"})
                    self.assertEqual((m["paso"], m["texto"]), ("huella", "¿Apago el ordenador?"))
                    responde = {
                        "no": {"t": "no"},
                        "otra clave": {"t": "firma", "firma": firma(aparato.yo, m["texto"], m["reto"])},
                        "otra cosa": {"t": "firma", "firma": firma(aparato.dedo, "Ver la pantalla", m["reto"])},
                        "basura": {"t": "firma", "firma": 5},
                    }.get(caso, {"t": "firma", "firma": firma(aparato.dedo, m["texto"], m["reto"])})
                    llega = await self.pedir(t, aparato, responde)
                    if caso in ("para", "bien"):
                        self.assertEqual(llega[0][0]["paso"], "cuenta")
                        self.assertEqual(t._voz.estado["que"], "cuenta")  # y se ve en la isla
                        if caso == "para":
                            llega = await self.pedir(t, aparato, {"t": "no"})
                        else:
                            await asyncio.sleep(10.2)
                            llega = self.llegan(t, aparato)
                    self.assertEqual(llega[-1][0]["paso"], "fin")
                    self.assertEqual(run.call_count, int(caso == "bien"), caso)

        self.con_movil(prueba)

    def test_si_se_corta_no_se_apaga(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            hecho = []
            with patch.object(t._voz._ordenes, "hacer", side_effect=ordenes.ConPermiso("¿?", "sí", lambda: hecho.append(1), 1, "En")), patch.object(t, "_huella", return_value=True):
                await self.pedir(t, aparato, {"t": "accion", "que": "apagar"})
                t._colgar(aparato.yo.id)
                await asyncio.sleep(1.3)
            self.assertEqual(hecho, [])
            self.assertNotEqual(t._voz.estado["que"], "cuenta")

        self.con_movil(prueba)

    def test_la_pantalla_pide_la_huella_una_vez_cada_rato(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            with patch.object(movil.pantalla, "foto", return_value=b"jpg") as foto:
                (m, _), *_ = await self.pedir(t, aparato, {"t": "captura"})
                self.assertEqual((m["paso"], m["texto"]), ("huella", "Ver la pantalla"))
                foto.assert_not_called()
                mensaje = f"batuta-huella-1\n{movil.b64(t._yo.id)}\nVer la pantalla\n{m['reto']}".encode()
                firma = base64.b64encode(aparato.dedo.firmar(mensaje)).decode()
                self.assertEqual((await self.pedir(t, aparato, {"t": "firma", "firma": firma}))[-1], ({"t": "orden", "n": 1, "paso": "captura"}, b"jpg"))
                self.assertEqual((await self.pedir(t, aparato, {"t": "captura"}))[-1][1], b"jpg")
                next(iter(t._charlas.values())).ve_hasta = 0
                self.assertEqual((await self.pedir(t, aparato, {"t": "captura"}))[0][0]["paso"], "huella")

        self.con_movil(prueba)

    def test_la_pantalla_en_directo_manda_lo_que_cambia_sin_ahogar_al_movil(self):
        def imagen(*cuadros):
            im = np.zeros((256, 512, 3), np.uint8)
            for c in cuadros:
                im[:64, c * 64 : c * 64 + 64] = 200
            return im

        async def prueba(t):
            aparato = await self.emparejado(t)
            capturas = iter([imagen(), imagen(), imagen(1), imagen(1, 3)] + [imagen(1, 3)] * 300)
            with patch.object(movil.pantalla, "captura", side_effect=lambda *_: next(capturas)), patch.object(movil.pantalla, "raton_en", return_value=None):
                (m, _), *_ = await self.pedir(t, aparato, {"t": "directo", "si": True})
                self.assertEqual((m["paso"], m["texto"]), ("huella", "Ver la pantalla"))
                mensaje = f"batuta-huella-1\n{movil.b64(t._yo.id)}\nVer la pantalla\n{m['reto']}".encode()
                firma = base64.b64encode(aparato.dedo.firmar(mensaje)).decode()
                llega = await self.pedir(t, aparato, {"t": "firma", "firma": firma}, espera=0.5)
                # entera, la igual no va, y solo el cuadro que cambia; la tercera espera a que pinte alguna
                self.assertEqual([m["trozos"] for m, _ in llega], [[[0, 0, 512, 256, len(llega[0][1])]], [[64, 0, 64, 64, len(llega[1][1])]]])
                self.assertEqual(llega[0][0]["lienzo"], [512, 256])
                llega = await self.pedir(t, aparato, {"t": "visto"}, espera=0.5)
                self.assertEqual([m["trozos"][0][:4] for m, _ in llega], [[192, 0, 64, 64]])
                await self.pedir(t, aparato, {"t": "directo", "si": False})
                self.assertTrue(next(iter(t._charlas.values())).directo is None)
                self.assertEqual(await self.pedir(t, aparato, {"t": "visto"}, espera=0.5), [])

        self.con_movil(prueba)

    def test_la_calidad_baja_con_la_red_lenta_y_sube_con_la_rapida(self):
        e = movil.pantalla.Emisor()
        e.preparar(np.zeros((1080, 1920, 3), np.uint8))
        self.assertEqual(e.lienzo, [1280, 720])
        for _ in range(4):
            e.tardo(1.0)
        self.assertEqual((e.nivel, e.antes), (0, None))  # más pequeña, y la siguiente va entera
        e.preparar(np.zeros((1080, 1920, 3), np.uint8))
        self.assertEqual(e.lienzo, [960, 540])
        for _ in range(40):
            e.tardo(0.05)
        self.assertEqual(e.nivel, 2)

    def test_al_quedarse_quieta_se_manda_entera_y_nitida(self):
        e = movil.pantalla.Emisor()
        quieta, cambia = np.zeros((256, 512, 3), np.uint8), np.zeros((256, 512, 3), np.uint8)
        cambia[:64, :64] = 255
        e.preparar(quieta)
        self.assertEqual(len(e.preparar(cambia)[0]), 1)
        enteras = [e.preparar(cambia)[0] for _ in range(20)]
        self.assertEqual([t[0][:4] for t in enteras if t], [[0, 0, 512, 256]])  # una sola vez

    def test_manejar_pide_su_huella_y_solo_vale_viendo_la_pantalla(self):
        async def prueba(t):
            aparato = await self.emparejado(t)

            def firmar(m):
                mensaje = f"batuta-huella-1\n{movil.b64(t._yo.id)}\n{m['texto']}\n{m['reto']}".encode()
                return {"t": "firma", "firma": base64.b64encode(aparato.dedo.firmar(mensaje)).decode()}

            hecho = []
            with patch.object(movil.pantalla, "captura", return_value=np.zeros((64, 64, 3), np.uint8)), patch.object(movil.pantalla, "raton_en", return_value=None), \
                    patch.object(movil.pantalla, "pantallas", return_value=[(0, 0, 100, 100), (100, 0, 300, 200)]), \
                    patch.object(t._mando, "ejecutar", side_effect=lambda caja, m: hecho.append((caja, m["que"]))):
                (m, _), *_ = await self.pedir(t, aparato, {"t": "directo", "si": True, "pantalla": 1})
                await self.pedir(t, aparato, firmar(m))
                await self.pedir(t, aparato, {"t": "mando", "que": "clic", "x": 0.5, "y": 0.5})
                self.assertEqual(hecho, [])  # ver no es manejar
                (m, _), *_ = await self.pedir(t, aparato, {"t": "manejar"})
                self.assertEqual((m["paso"], m["texto"]), ("huella", "Manejar el ordenador"))
                self.assertEqual((await self.pedir(t, aparato, firmar(m)))[-1][0]["paso"], "manejar")
                await self.pedir(t, aparato, {"t": "mando", "que": "clic", "x": 0.5, "y": 0.5})
                self.assertEqual(hecho, [((100, 0, 300, 200), "clic")])  # sobre la pantalla que ve
                await self.pedir(t, aparato, {"t": "directo", "si": False})
                await self.pedir(t, aparato, {"t": "mando", "que": "clic", "x": 0.5, "y": 0.5})
                self.assertEqual(len(hecho), 1)  # sin verla, nada

        self.con_movil(prueba)

    def test_mandos_y_lo_que_no_existe(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            await self.pedir(t, aparato, {"t": "volumen", "valor": 7})
            self.assertEqual(self.mandos.nivel, 1)
            self.mandos.ordenar = lambda que, valor=None: self.mandos.hecho.append((que, valor))
            await self.pedir(t, aparato, {"t": "musica", "que": "pausa"})
            await self.pedir(t, aparato, {"t": "musica", "que": "solo", "valor": 1})
            self.assertEqual(self.mandos.hecho, [("pausa", None)])
            llega = await self.pedir(t, aparato, {"t": "accion", "que": "_apagado", "texto": "/s"})
            self.assertEqual(llega[-1][0]["texto"], "Eso no sé hacerlo.")
            self.assertEqual(await self.pedir(t, aparato, {"t": "otra"}), [])

        self.con_movil(prueba)

    def test_al_desvincularlo_deja_de_mandar(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            await t.desvincular(movil.b64(aparato.yo.id))
            self.assertIn({"t": "fuera", "id": movil.b64(aparato.yo.id)}, t._ws.avisos)
            self.assertEqual(await self.pedir(t, aparato, {"t": "orden", "texto": "hola"}), [])
            await self.saludar(t, aparato)  # aunque el servidor le siga dejando pasar
            self.assertEqual(await self.pedir(t, aparato, {"t": "orden", "texto": "hola"}), [])
            self.assertEqual(t._charlas, {})

        self.con_movil(prueba)

    def test_el_movil_se_puede_ir_solo(self):
        async def prueba(t):
            aparato = await self.emparejado(t)
            await self.pedir(t, aparato, {"t": "adios"})
            self.assertIn({"t": "fuera", "id": movil.b64(aparato.yo.id)}, t._ws.avisos)
            self.assertEqual(await self.pedir(t, aparato, {"t": "orden", "texto": "hola"}), [])

        self.con_movil(prueba)

    def test_que_servidores_valen(self):
        for texto, es in (
            ("Batuta.duckdns.org/", "https://batuta.duckdns.org"), ("https://a.b.org:8443", "https://a.b.org:8443"), ("http://127.0.0.1:3000", "http://127.0.0.1:3000"),
            ("portal.org/Batuta/", "https://portal.org/batuta"), ("https://a.b.org:8443/batuta", "https://a.b.org:8443/batuta"),
            ("http://batuta.duckdns.org", None), ("ftp://a.org", None), ("https://a.org/x/y", None), ("https://a.org/../x", None), ("https://a.org/x?y=1", None),
            ("https://a.org/x#y", None), ("a b.org", None), ("", None), ("https://u@a.org", None),
        ):  # fmt: skip
            self.assertEqual(movil.leer_servidor(texto), es, texto)



class AjustesSinCamara(unittest.TestCase):
    def test_se_ven_aunque_la_camara_este_apagada(self):
        import motor

        contado = []
        m = motor.Motor(lambda estado, *_: contado.append(estado))
        m.ajustar(mano="izquierda")
        self.assertEqual((contado[-1]["ajustes"]["mano"], contado[-1]["camara"]), ("izquierda", "apagada"))
        m.ajustar(scroll=2.0, al_reves=True)
        self.assertEqual((contado[-1]["ajustes"]["scroll"], contado[-1]["ajustes"]["al_reves"]), (2.0, True))


class Mando(unittest.TestCase):
    def test_cae_en_su_pantalla_y_no_se_sale(self):
        r = types.SimpleNamespace(hecho=[], mirar_pantallas=lambda: None, soltar_todo=lambda: None)
        r.ejecutar = lambda orden: r.hecho.append(orden) or True
        m = mando.Mando(r)
        m.ejecutar((1920, 0, 3456, 864), {"que": "clic", "x": 0.5, "y": 0.25})
        m.ejecutar((1920, 0, 3456, 864), {"que": "bajar", "x": 2, "y": -1})
        m.ejecutar((1920, 0, 3456, 864), {"que": "rueda", "valor": 99})
        self.assertEqual(r.hecho, [("mover", 2688, 216), ("clic", "izquierdo"), ("mover", 3455, 0), ("pulsar", "izquierdo"), ("girar", 20.0)])
        self.assertFalse(m.ejecutar((0, 0, 10, 10), {"que": "formatear"}))
        self.assertFalse(m.ejecutar((0, 0, 10, 10), {"que": "tecla", "texto": "windows"}))

if __name__ == "__main__":
    unittest.main()
