"""Evita manos falsas en la cara y el cuello.

Con poca luz, los tendones y la sombra del cuello pueden parecerle dedos a MediaPipe, y con
mucha seguridad. Hay dos defensas:

1. Se localiza la cara y, mientras no haya ninguna mano, se tapan cara y cuello antes de buscar.
   Una mano que ya se está siguiendo sí puede pasar por delante sin perderse.
2. Una mano de verdad llega de algún sitio: donde aparece, la imagen acaba de cambiar. Si sale
   una «mano» donde todo sigue igual que hace un momento, no cuenta. Funciona aunque no se vea
   la cara.
"""

import threading
from collections import deque

import cv2
import numpy as np


class Cara:
    CADA = 0.2  # segundos entre búsquedas, unas de frente y otras de perfil: cuestan unos 25 ms de procesador
    CON_MANO = 1.2  # …con una mano ya en marcha, que no urge
    CON_CALMA = 0.6  # …y cuando hace rato que no hay ninguna
    MEMORIA = 10.0  # si giras la cabeza deja de verse; se recuerda este rato
    ANTES = 0.8  # con qué momento se compara la imagen al aparecer una mano
    CAMBIO = 0.25  # parte de la mano que tiene que haber cambiado
    OLVIDO = 1.0  # una mano que se pierde menos que esto es la misma
    # A oscuras, MediaPipe pierde varios segundos una mano que sigue ahí. Si ya se sabía que era de verdad, al
    # volver no tiene que demostrarlo: quieta no podría, porque a su alrededor no cambia nada
    OLVIDO_DE_VERDAD = 8.0

    def __init__(self, aparte=False):
        """`aparte`: buscar la cara en otro hilo, para que no retrase el cursor."""
        self._aparte, self._buscando = aparte, None
        self._frente, self._perfil = (
            cv2.CascadeClassifier(f"{cv2.data.haarcascades}haarcascade_{n}.xml")
            for n in ("frontalface_alt", "profileface")
        )
        # Contraste por zonas: con una cara a contraluz o en penumbra es lo que más ayuda
        self._contraste = cv2.createCLAHE(3.0, (8, 8))
        self.reiniciar()
        for _ in range(2):  # la primera vez tarda medio segundo
            self._buscar(np.zeros((720, 1280, 3), np.uint8))

    def reiniciar(self):
        self._cara = self._candidata = None
        self._t_cara = self._t_candidata = self._t_busqueda = -10.0
        self._de_perfil = False
        self._manos = []
        self._antes = deque()  # (momento, imagen pequeña en gris) del último segundo
        self._ahora, self._t = None, 0.0

    # ── La cara ──

    def _buscar(self, imagen):
        alto, ancho = imagen.shape[:2]
        gris = cv2.cvtColor(
            cv2.resize(imagen, (480, 270), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY
        )
        gris = self._contraste.apply(gris)
        self._de_perfil = not self._de_perfil
        if not self._de_perfil:
            caras = list(self._frente.detectMultiScale(gris, 1.15, 3, minSize=(40, 40)))
        else:  # el de perfil solo conoce un lado: se busca también en la imagen al revés
            caras = list(self._perfil.detectMultiScale(gris, 1.15, 4, minSize=(40, 40)))
            if not caras:
                vuelta = self._perfil.detectMultiScale(cv2.flip(gris, 1), 1.15, 4, minSize=(40, 40))
                caras = [(480 - x - w, y, w, h) for x, y, w, h in vuelta]
        if not caras:
            return None
        x, y, w, h = max(caras, key=lambda c: c[2] * c[3])
        return np.array([x / 480 * ancho, y / 270 * alto, w / 480 * ancho, h / 270 * alto])

    @staticmethod
    def _misma(a, b):
        centro_a, centro_b = a[:2] + a[2:] / 2, b[:2] + b[2:] / 2
        return np.abs(centro_a - centro_b).max() < max(a[2], b[2]) * 0.5

    def recordar(self, imagen, t):
        """Guarda la imagen en pequeño, para saber luego qué ha cambiado. Hay que hacerlo con todas."""
        pequena = cv2.resize(imagen, (160, 90), interpolation=cv2.INTER_AREA)
        self._ahora, self._t = cv2.cvtColor(pequena, cv2.COLOR_BGR2GRAY).astype(np.float32), t
        self._antes.append((t, self._ahora))
        while t - self._antes[0][0] > self.ANTES:
            self._antes.popleft()
        return self._ahora

    def mirar(self, imagen, t, con_calma=False):
        if t != self._t:
            self.recordar(imagen, t)
        siguiendo = any(m["vale"] and t - m["t"] < 0.2 for m in self._manos)
        if t - self._t_busqueda < (self.CON_MANO if siguiendo else self.CON_CALMA if con_calma else self.CADA):
            return
        if self._aparte:
            if self._buscando is not None and self._buscando.is_alive():
                return
            self._t_busqueda = t
            self._buscando = threading.Thread(target=lambda: self._apuntar(self._buscar(imagen), t), daemon=True, name="cara")
            self._buscando.start()
            return
        self._t_busqueda = t
        self._apuntar(self._buscar(imagen), t)

    def _apuntar(self, nueva, t):
        if nueva is not None:
            if self._cara is not None and self._misma(nueva, self._cara):
                self._cara, self._t_cara = self._cara * 0.6 + nueva * 0.4, t
            # En un sitio nuevo solo vale si sale dos veces seguidas
            elif t - self._t_candidata < 2 and self._misma(nueva, self._candidata):
                self._cara, self._t_cara = nueva, t
            self._candidata, self._t_candidata = nueva, t
        if t - self._t_cara > self.MEMORIA:
            self._cara = None

    @property
    def zona(self):
        """Cara y cuello, en píxeles: x0, y0, x1, y1."""
        cara = self._cara  # una sola lectura: puede cambiarla el otro hilo
        if cara is None:
            return None
        x, y, w, h = cara
        return (x - 0.05 * w, y, x + 1.05 * w, y + 1.85 * h)

    def tapar(self, imagen):
        """Copia de la imagen con la cara y el cuello en gris."""
        zona = self.zona
        if zona is None:
            return imagen
        alto, ancho = imagen.shape[:2]
        x0, y0, x1, y1 = (int(v) for v in zona)
        x0, y0 = max(x0, 0), max(y0, 0)
        tapada = imagen.copy()
        tapada[y0 : min(y1, alto), x0 : min(x1, ancho)] = 90
        return tapada

    # ── Las manos ──

    def _ha_cambiado(self, caja, referencia):
        """Si en ese trozo (x0, y0, x1, y1 de 0 a 1) la imagen es distinta a la de referencia."""
        resta = self._ahora - referencia
        resta = np.abs(resta - np.median(resta))  # fuera los cambios de luz de toda la imagen
        x0, x1 = (int(min(max(v, 0), 1) * 160) for v in (caja[0], caja[2]))
        y0, y1 = (int(min(max(v, 0), 1) * 90) for v in (caja[1], caja[3]))
        trozo = resta[y0 : y1 + 1, x0 : x1 + 1]
        ruido = min(max(5 * np.median(resta), 6.0), 12.0)
        return bool(trozo.size) and bool((trozo > ruido).mean() > self.CAMBIO)

    def _olvido(self, mano):
        return self.OLVIDO_DE_VERDAD if mano["vale"] else self.OLVIDO

    def es_de_verdad(self, manos):
        """Para cada mano, si cuenta o es una sombra.

        `manos` son (centro en píxeles, tamaño de la palma en píxeles, caja de 0 a 1).
        """
        zona, vistas, respuesta = self.zona, [], []
        ancho = zona[2] - zona[0] if zona else 300.0
        for centro, palma, caja in manos:
            centro = np.asarray(centro, dtype=float)
            dentro = zona and zona[0] < centro[0] < zona[2] and zona[1] < centro[1] < zona[3]
            # ¿Es una de las de antes? Si pega un salto o cambia de tamaño, es otra cosa. En el
            # cuello se olvida enseguida, para que una sombra no herede el sitio de una mano.
            candidatas = [
                m
                for m in self._manos
                if np.linalg.norm(m["centro"] - centro) < ancho * 0.5
                and 0.6 < palma / m["palma"] < 1.65
                and self._t - m["t"] < (0.12 if dentro else self._olvido(m))
            ]
            mano = min(candidatas, key=lambda m: np.linalg.norm(m["centro"] - centro), default=None)
            if mano is None:
                mano = {"nacio": centro, "vale": False, "cambio": False, "antes": self._antes[0][1]}
            mano = {**mano, "centro": centro, "palma": palma, "t": self._t}
            if not mano["vale"]:
                mano["cambio"] = mano["cambio"] or self._ha_cambiado(caja, mano["antes"])
                movida = np.linalg.norm(centro - mano["nacio"]) > ancho * 0.5
                mano["vale"] = mano["cambio"] and (not dentro or movida)
            vistas.append(mano)
            respuesta.append(mano["vale"])
        perdidas = [
            m
            for m in self._manos
            if self._t - m["t"] < self._olvido(m)
            and all(np.linalg.norm(m["centro"] - v["centro"]) > ancho * 0.5 for v in vistas)
        ]
        self._manos = vistas + perdidas
        return respuesta
