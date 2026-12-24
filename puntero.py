"""El cursor entre fotograma y fotograma.

La cámara dice dónde está la mano 8-30 veces por segundo; la pantalla se refresca muchas más.
`Suavizador` rellena los huecos: adivina por dónde sigue la mano según la velocidad que
llevaba (previsión) y persigue ese punto como si tirara de él un muelle sin rebote (suavidad).
"""

import math
import threading
import time
from collections import deque


class Suavizador:
    PREVISION_MAX = 0.045  # segundos como mucho de adivinar el futuro: más, y se pasa de largo

    def __init__(self, x=0.0, y=0.0, suavidad=0.5):
        self.suavidad = suavidad  # 0 = pegado a la mano, 1 = muy suave
        self.hueco = 1 / 30  # segundos entre fotogramas, se va midiendo
        self.colocar(x, y)

    def colocar(self, x, y):
        self.pos, self.vel = [x, y], [0.0, 0.0]
        self.meta, self.vel_meta = [x, y], [0.0, 0.0]
        self.t_meta, self.t = None, None

    def apuntar(self, x, y, t):
        """Llega un fotograma nuevo con la posición a la que hay que ir."""
        if self.t_meta is not None:
            hueco = t - self.t_meta
            if 0 < hueco < 0.2:
                self.hueco += 0.2 * (hueco - self.hueco)
                v = [(x - self.meta[0]) / hueco, (y - self.meta[1]) / hueco]
                antes, ahora = math.hypot(*self.vel_meta), math.hypot(*v)
                if ahora < antes:  # frenando: prever que seguirá frenando, para no pasarse
                    self.vel_meta = [c * ahora / antes for c in v]
                else:
                    self.vel_meta = [a + 0.6 * (c - a) for a, c in zip(self.vel_meta, v)]
            else:
                self.vel_meta = [0.0, 0.0]
        self.meta, self.t_meta = [x, y], t

    def frenar(self):
        """La mano ha dejado de apuntar: se llega a la meta sin seguir adivinando."""
        self.vel_meta = [0.0, 0.0]
        self.t_meta = None

    @property
    def quieto(self):
        """Ya ha llegado y nadie lo lleva a otro sitio."""
        return self.t_meta is None and math.dist(self.pos, self.meta) < 0.01 and math.hypot(*self.vel) < 0.5

    def paso(self, t):
        dt = min(t - self.t, 0.05) if self.t is not None else 0.0
        self.t = t
        if dt <= 0:
            return self.pos
        futuro = 0.0
        if self.t_meta is not None:
            edad = t - self.t_meta
            limite = min(self.hueco, self.PREVISION_MAX)
            futuro = min(edad, limite)
            if edad > self.hueco * 1.8:  # no llegan fotogramas: no fiarse de la previsión
                futuro = max(0.0, limite - (edad - self.hueco * 1.8))
        # A menos fotogramas, muelle más blando, o se notarían los escalones
        base = 0.4 + 1.2 * self.suavidad
        w = 2 / min(0.12, max(0.012, self.hueco * base))
        e = math.exp(-w * dt)
        for i in (0, 1):
            meta = self.meta[i] + self.vel_meta[i] * futuro
            d = self.pos[i] - meta
            k = self.vel[i] + w * d
            self.pos[i] = meta + (d + k * dt) * e
            self.vel[i] = (self.vel[i] - w * k * dt) * e
        return self.pos


class Puntero(threading.Thread):
    """Lleva el cursor 250 veces por segundo, en su propio hilo."""

    RITMO = 1 / 250

    def __init__(self, raton):
        super().__init__(daemon=True)
        self.raton = raton
        self.activo = False
        self._cerrojo = threading.Lock()
        self._suave = Suavizador(*raton.posicion())
        self._enviado = None
        self._apuntando = False
        self._ultimo_clic = None
        self._historial = deque(maxlen=250)  # último segundo de cursor
        self._salir = False
        self._hay = threading.Event()  # si hay algo que mover: si no, el hilo duerme

    @property
    def suavidad(self):
        return self._suave.suavidad

    @suavidad.setter
    def suavidad(self, valor):
        self._suave.suavidad = valor

    @property
    def posicion(self):
        return tuple(self._suave.pos)

    def destino(self):
        """A dónde va el cursor. Si entretanto has movido el ratón de verdad, donde lo has dejado."""
        with self._cerrojo:
            if self.activo and not self._apuntando:
                return self.raton.posicion()
            return tuple(self._suave.meta)

    def activar(self, si):
        with self._cerrojo:
            if si and not self.activo:
                self._suave.colocar(*self.raton.posicion())
                self._enviado = None
            self.activo = si

    def mover(self, dx, dy, t):
        with self._cerrojo:
            if not self._apuntando and self.activo:
                # Por si entretanto has movido el ratón de verdad: se sigue desde donde está
                x, y = self.raton.posicion()
                if abs(x - self._suave.pos[0]) + abs(y - self._suave.pos[1]) > 4:
                    self._suave.colocar(x, y)
            self._apuntando = True
            self._hay.set()
            mx, my = self._suave.meta
            self._suave.apuntar(*self.raton.dentro(mx + dx, my + dy), t)

    def parar(self):
        with self._cerrojo:
            self._apuntando = False
            self._suave.frenar()

    def boton(self, orden):
        """Los botones actúan donde se ve el cursor, no donde iba a llegar."""
        with self._cerrojo:
            if orden[0] == "volver":  # segundo clic de un doble: donde el primero
                self._saltar(self._ultimo_clic, 120)
                return
            if orden[0] == "rebobinar":
                antes = [p for t, p in self._historial if t <= orden[1]]
                # Si estaba lejos es que ibas lanzado, y entonces vale donde está ahora
                self._saltar(antes[-1] if antes else None, 90)
                return
            if orden[0] != "soltar":
                self._suave.colocar(*self._suave.pos)
                self._ultimo_clic = tuple(self._suave.pos)
            if self.activo:
                self.raton.ejecutar(orden)

    def _saltar(self, sitio, maximo):
        if sitio is None or math.dist(sitio, self._suave.pos) > maximo:
            return
        self._suave.colocar(*sitio)
        if self.activo:
            self._enviado = tuple(round(v) for v in sitio)
            self.raton.ejecutar(("mover", *self._enviado))

    def soltar_todo(self):
        with self._cerrojo:
            self.raton.soltar_todo()

    def cerrar(self):
        self._salir = True
        self._hay.set()
        if self.is_alive():
            self.join(timeout=1)

    def run(self):
        while not self._salir:
            if not self._hay.is_set():
                self._hay.wait()
                self._suave.t = None  # lo que ha dormido no cuenta como movimiento
            time.sleep(self.RITMO)
            with self._cerrojo:
                ahora = time.perf_counter()
                x, y = self._suave.paso(ahora)
                self._historial.append((ahora, (x, y)))
                x, y = self.raton.dentro(x, y)
                pixel = (round(x), round(y))
                if not self.activo:
                    self._enviado = pixel
                elif pixel != self._enviado:
                    if self._enviado is not None:
                        self.raton.ejecutar(("mover", *pixel))
                    self._enviado = pixel
                if not self._apuntando and self._suave.quieto:
                    self._hay.clear()
