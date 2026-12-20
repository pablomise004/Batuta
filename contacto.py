"""¿Se tocan de verdad el pulgar y el corazón? Lo dice la imagen, no los puntos.

MediaPipe se inventa dónde está la punta que queda tapada, y con el corazón le pasa a menudo: lo da por
separado cuando toca. Aquí se recorta la imagen alrededor de las dos puntas, se pone siempre derecha y al
mismo tamaño, y una red muy pequeña dice si se tocan. Solo opina con la mano abierta, que es como se hace el
clic derecho. Se entrena con tus grabaciones: `herramientas/entrenar.py`. Sin modelo, no cambia nada.
"""

from collections import deque

import cv2
import numpy as np

from gestos import VA_A_AGARRAR, _postura

LADO = 40
ZONAS = (0.6, 0.8)  # lado del recorte, en palmas: uno ceñido y otro con algo de alrededor
SEGURO = 1.0  # por debajo de esto, la red duda y manda MediaPipe
LEJOS = 0.70  # dedos así de separados no necesitan segunda opinión
TOCA, NO_TOCA = 0.15, 0.40
_BORDES = cv2.HOGDescriptor((LADO, LADO), (16, 16), (8, 8), (8, 8), 9)


def abierta(medida):
    return min(medida["alcance"]["anular"], medida["alcance"]["menique"]) > 1.0


def recortar(gris, p, zurda, zona, ruido=None):
    """`p` son los 21 puntos en píxeles de `gris`. Con `ruido`, un recorte algo movido, para entrenar."""
    palma = np.linalg.norm(p[0] - p[9])
    centro = (p[4] + p[12]) / 2
    arriba = centro - p[9]
    angulo, lado = np.arctan2(arriba[0], -arriba[1]), palma * zona
    if ruido is not None:
        angulo += ruido.normal(0, 0.18)
        lado *= np.exp(ruido.normal(0, 0.1))
        centro = centro + ruido.normal(0, 0.05, 2) * palma
    paso = max(lado, 1) / LADO
    x, y = (int(v) for v in centro - lado)
    x, y = max(x, 0), max(y, 0)
    trozo = gris[y : int(centro[1] + lado) + 2, x : int(centro[0] + lado) + 2]
    if min(trozo.shape) < 4:
        return np.zeros((LADO, LADO), np.uint8)
    if paso > 1.6:
        trozo = cv2.GaussianBlur(trozo, (0, 0), paso * 0.45)
    c, s, espejo = np.cos(angulo) * paso, np.sin(angulo) * paso, -1 if zurda else 1
    m = np.array([[c * espejo, -s, 0], [s * espejo, c, 0]])
    m[:, 2] = centro - (x, y) - m[:, :2] @ ((LADO - 1) / 2, (LADO - 1) / 2)
    return cv2.warpAffine(trozo, m, (LADO, LADO), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def rasgos(gris, p, zurda, ruido=None):
    return np.concatenate([_BORDES.compute(recortar(gris, p, zurda, z, ruido)).ravel() for z in ZONAS])


class Contacto:
    def __init__(self, modelo):
        """`modelo`: media, escala y las redes (varias parecidas, que opinan a la vez)."""
        self._m = modelo
        self._ultimas = deque(maxlen=3)

    @classmethod
    def cargar(cls, fichero):
        try:
            with np.load(fichero, allow_pickle=False) as m:
                return cls({k: m[k] for k in m.files})
        except (OSError, ValueError, KeyError):
            return None

    def opinar(self, x):
        """Más de 0, se tocan. Cuanto más lejos de 0, más seguro."""
        m = self._m
        x = (x - m["media"]) / m["escala"]
        capa = np.maximum(np.einsum("...i,rih->r...h", x, m["w1"]) + m["b1"].reshape(len(m["b1"]), *[1] * (x.ndim - 1), -1), 0)
        return np.einsum("r...h,rh->...", capa, m["w2"]) / len(m["w2"]) + m["b2"].mean()

    def corregir(self, imagen, mano, t):
        """Corrige en la mano a qué distancia está el pulgar, si la imagen lo ve claro."""
        medida = mano["medida"]
        agarrando = medida["agarre"] < VA_A_AGARRAR  # con los cinco dedos juntos, claro que se tocan
        if agarrando or not abierta(medida) or medida["pinzas"]["corazon"] > LEJOS:
            self._ultimas.clear()
            return
        alto, ancho = imagen.shape[:2]
        p = np.array(medida["puntos"])[:, :2] * (ancho, alto)
        x0, y0 = np.maximum(p.min(0) - 60, 0).astype(int)
        x1, y1 = p.max(0).astype(int) + 60
        gris = cv2.cvtColor(imagen[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        mano["contacto"] = float(self.opinar(rasgos(gris, p - (x0, y0), mano["lado"] == "izquierda")))
        self.juzgar(medida, mano["contacto"], t)

    def juzgar(self, medida, opinion, t):
        while self._ultimas and t - self._ultimas[0][0] > 0.15:
            self._ultimas.popleft()
        self._ultimas.append((t, opinion))
        media = np.mean([o for _, o in self._ultimas])
        pinzas = medida["pinzas"]
        if media > SEGURO:
            pinzas["corazon"] = min(pinzas["corazon"], TOCA)
            # Con los dedos juntos, MediaPipe a veces los confunde y da por pegado el índice
            pinzas["indice"] = max(pinzas["indice"], NO_TOCA)
        elif media < -SEGURO:
            pinzas["corazon"] = max(pinzas["corazon"], NO_TOCA)
        medida["postura"] = _postura(medida["alcance"], medida["estirado"], pinzas)
