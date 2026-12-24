"""Dibuja el icono de Batuta: una batuta que deja una estela de gotas. Se usa al empaquetar.

    icono.py fichero.ico            el de la aplicación
    icono.py fichero.ico bandeja    el de junto al reloj: sin baldosa, y con menos detalle para que se lea a 16 píxeles
    icono.py fichero.png bandeja    el mismo, para la isla y las notificaciones
"""

import sys

import numpy as np
from PIL import Image

N = 1024


def mezclar(a, b, k):
    """Une dos formas como si fueran líquidas (distancias con signo)."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def dibujar(bandeja=False):
    y, x = np.mgrid[0:N, 0:N] / N * 2 - 1 + 1 / N
    if bandeja:  # llena el hueco, y todo más gordo
        x, y = x * 0.80 - 0.07, y * 0.80 + 0.04
    gordo = 0.05 if bandeja else 0

    def circulo(cx, cy, r):
        return np.hypot(x - cx, y - cy) - r

    def palo(ax, ay, bx, by, ra, rb):
        t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
        return np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)) - (ra + (rb - ra) * t)

    lienzo = np.zeros((N, N, 4))

    def pintar(forma, color):
        a = np.clip(0.5 - forma * N / 2, 0, 1)[..., None]
        color = np.broadcast_to(np.asarray(color, float), (N, N, 3))
        fondo = lienzo[..., 3:]
        alfa = a + fondo * (1 - a)
        lienzo[..., :3] = np.where(alfa > 0, (color * a + lienzo[..., :3] * fondo * (1 - a)) / np.maximum(alfa, 1e-6), 0)
        lienzo[..., 3:] = alfa

    # La misma baldosa que las demás aplicaciones (Clima, Trenes, Mar…): lisa, #12202b, con las esquinas a 7/32
    if not bandeja:
        r = 7 / 16
        dx, dy = np.abs(x) - 1 + r, np.abs(y) - 1 + r
        pintar(np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - r, np.array([18, 32, 43]) / 255)

    # La estela: gotas que se funden, del verde del índice al ámbar
    gotas = circulo(-0.60, 0.02, 0.085)
    for cx, cy, r in ((-0.47, -0.22, 0.12), (-0.24, -0.43, 0.155), (0.06, -0.52, 0.19)):
        gotas = mezclar(gotas, circulo(cx, cy, r), 0.16)
    t = np.clip((x + 0.6) / 0.8, 0, 1)[..., None]
    pintar(gotas - gordo, np.array([0.176, 0.855, 0.627]) * (1 - t) + np.array([1.0, 0.698, 0.141]) * t)

    # La batuta: mango redondo y vara que se afina
    vara = palo(0.36, 0.40, 0.08, -0.50, 0.05, 0.03)
    mango = palo(0.46, 0.70, 0.36, 0.40, 0.125, 0.075)
    pintar(mezclar(vara, mango, 0.10) - gordo, (0.955, 0.955, 0.955))
    return Image.fromarray((np.clip(lienzo, 0, 1) * 255).round().astype("uint8"), "RGBA")


if __name__ == "__main__":
    icono = dibujar("bandeja" in sys.argv[2:])
    if sys.argv[1].endswith(".png"):
        icono.resize((192, 192), Image.LANCZOS).save(sys.argv[1])
    else:
        icono.save(sys.argv[1], sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
