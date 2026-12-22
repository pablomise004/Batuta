"""Banco de pruebas de los gestos: una mano en 3D los hace desde muchos ángulos, con los fallos de la cámara.

    python herramientas/banco.py             los diez gestos, cada uno en cada ángulo
    python herramientas/banco.py cadenas     cada gesto justo después de cada otro
    python herramientas/banco.py todo -r 8   más repeticiones

No sustituye a probarlo con la mano: sirve para comparar un cambio con lo que había, y para ver qué gesto
estropea a otro. La mano tiene las mismas medidas que la de `web/mano.js`.
"""

import argparse
import itertools
import math
import os
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"  # son cuentas pequeñas: repartirlas entre hilos las hace más lentas
import numpy as np  # noqa: E402

CODIGO = Path(__file__).resolve().parent.parent
if "--codigo" in sys.argv:  # para comparar con otra versión
    CODIGO = Path(sys.argv[sys.argv.index("--codigo") + 1])
sys.path.insert(0, str(CODIGO))
from gestos import Control, analizar  # noqa: E402

# ── La mano: en palmas. x hacia el meñique, y hacia los dedos, z hacia donde mira la palma ──

NUDILLO = np.array([[-0.265, 0.955, 0.0], [-0.01, 1.0, -0.03], [0.215, 0.935, -0.015], [0.4, 0.82, 0.03]])
FALANGES = np.array([[0.455, 0.27, 0.2], [0.5, 0.31, 0.215], [0.465, 0.295, 0.21], [0.365, 0.215, 0.185]])
PULGAR = [np.array([-0.2, 0.2, 0.09]), (0.47, 0.335, 0.24)]
GROSOR = 0.09

# Cada dedo: separación y lo que se dobla en cada nudillo (radianes)
RECTO = [[-0.10, 0.10, 0.10, 0.06], [0.0, 0.08, 0.10, 0.06], [0.08, 0.10, 0.12, 0.08], [0.18, 0.14, 0.14, 0.09]]
CERRADO = [[-0.03, 1.40, 1.70, 0.90], [0.0, 1.45, 1.75, 0.90], [0.03, 1.45, 1.75, 0.90], [0.06, 1.40, 1.70, 0.90]]
JUNTA = [[-0.02, 0.72, 0.95, 0.45], [0.0, 0.85, 1.00, 0.50], [0.02, 0.98, 1.05, 0.50], [0.02, 1.10, 1.05, 0.55]]

# Los cinco dedos juntos, como agarrando una ruedecita
AGARRE = [[0.16, 0.72, 0.72, 0.30], [0.02, 0.78, 0.78, 0.32], [-0.14, 0.76, 0.74, 0.30], [-0.34, 0.66, 0.62, 0.26]]


def mezcla(a, b, k):
    return np.asarray(a, float) * (1 - k) + np.asarray(b, float) * k


def postura(dedos, pulgar):
    """`pulgar` es dónde va su punta: un sitio de la mano, o el número del dedo con el que se junta."""
    return np.array(dedos, float), pulgar


def garra(v, abierta):
    """Agarrando la ruedecita: de 0, con las puntas juntas, a 1, con la mano abierta."""
    dedos = v(mezcla(AGARRE, RECTO, abierta), 0.06)
    junto = puntas(dedos)[1][3] + (-0.02, -0.03, 0.07)
    return postura(dedos, tuple(mezcla(junto, (-0.75, 0.90, 0.15), abierta)))


def posturas(r):
    """Las posturas de una persona: cada vez con los dedos algo distintos."""
    v = lambda d, s=0.08: np.array(d) + r.normal(0, s, (4, 4)) * (0.3, 1, 1, 1)  # noqa: E731
    suelto = r.uniform(0.0, 0.35)  # al apuntar, los demás no llegan a cerrarse del todo
    cerrado = mezcla(CERRADO, RECTO, suelto)
    descansa = [(-0.36, 1.0, 0.22), (-0.10, 0.85, 0.42), (-0.60, 0.75, 0.10)][r.integers(3)]
    apuntar = v([RECTO[0], *cerrado[1:]])
    dos = v([RECTO[0], RECTO[1], *cerrado[2:]])
    dos[:2, 1] += 0.35
    pinza_clic = apuntar.copy()
    pinza_clic[0] = JUNTA[0] + r.normal(0, 0.08, 4) * (0.3, 1, 1, 1)
    derecho = v([RECTO[0], JUNTA[1], mezcla(RECTO[2], CERRADO[2], 0.30), mezcla(RECTO[3], CERRADO[3], 0.2)])
    rueda = v([RECTO[0], mezcla(RECTO[1], CERRADO[1], 0.25), JUNTA[2], mezcla(RECTO[3], CERRADO[3], 0.45)])
    return {
        "apuntar": postura(apuntar, descansa),
        "clic": postura(pinza_clic, 0),
        # Al soltar, el pulgar se suele quedar cerca: en una grabación real, a 0,41 del índice
        "entreabierta": postura(mezcla(pinza_clic, apuntar, 0.4), 0.41),
        "abierta": postura(v(RECTO), (-0.75, 0.90, 0.15)),
        "derecho": postura(derecho, 1),
        "rueda": postura(rueda, 2),
        "dos": postura(dos, (0.10, 0.78, 0.45)),
        "puno": postura(v(CERRADO), (0.0, 0.80, 0.50)),
        "agarre": garra(v, r.uniform(0, 0.5)),
    }


def puntas(dedos):
    """Los cuatro dedos, articulación a articulación."""
    salida = []
    for (lado, *angulos), q, largos in zip(dedos, NUDILLO, FALANGES):
        fila, a = [q], 0.0
        for x, largo in zip(angulos, largos):
            a += x
            q = q + largo * np.array([np.sin(lado), np.cos(lado) * np.cos(a), np.cos(lado) * np.sin(a)])
            fila.append(q)
        salida.append(fila)
    return np.array(salida)


def poner_pulgar(meta):
    base, largos = PULGAR
    base, meta = tuple(base), tuple(float(v) for v in meta)
    q = [base, (base[0] - 0.25, base[1] + 0.38, base[2] + 0.1), (base[0] - 0.4, base[1] + 0.65, base[2] + 0.2), meta]

    def a_su_distancia(fijo, otro, largo):
        x, y, z = (b - a for a, b in zip(fijo, otro))
        k = largo / math.sqrt(x * x + y * y + z * z)
        return fijo[0] + x * k, fijo[1] + y * k, fijo[2] + z * k

    for _ in range(12):  # tira de la punta y luego de la base
        q[3] = meta
        for i in (2, 1, 0):
            q[i] = a_su_distancia(q[i + 1], q[i], largos[i])
        q[0] = base
        for i in (1, 2, 3):
            q[i] = a_su_distancia(q[i - 1], q[i], largos[i - 1])
    return np.array(q)


def mano(a, b, k):
    """La mano a medio camino entre dos posturas."""
    d = puntas(mezcla(a[0], b[0], k))

    def meta(p):
        if isinstance(p[1], float):
            return d[0][3] + (-p[1], -0.05, 0.07)
        return d[p[1]][3] + (-0.02, -0.03, 0.07) if isinstance(p[1], (int, np.integer)) else np.array(p[1], float)

    return np.concatenate([[(0, 0, 0)], poner_pulgar(mezcla(meta(a), meta(b), k)), d.reshape(-1, 3)])


# ── La cámara, con sus fallos ──


def giro(yaw, pitch, roll):
    y, p, r = np.radians([yaw, pitch, roll])
    ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    return rz @ rx @ ry


ASPECTO, FOCO = 16 / 9, 0.96
INI, FIN = np.array([p for d in range(5) for p in itertools.pairwise(range(1 + 4 * d, 5 + 4 * d))]).T
MIRA = np.array([3, 4, 6, 7, 8, 10, 11, 12, 14, 15, 16, 18, 19, 20])  # las que pueden quedar tapadas
OTRO = (MIRA[:, None] - 1) // 4 != (INI[None] - 1) // 4


class Camara:
    def __init__(self, r, angulos, tamano=0.20):
        self.r, self.g, self.lejos = r, giro(*angulos), FOCO / tamano
        self.deriva = np.zeros((21, 3))
        self.sesgo = r.normal(0, 0.05, (5, 1))  # cada persona y cada dedo, su error de profundidad

    def ver(self, p, dx, dy):
        q = p @ self.g.T * (1, -1, -1)  # a la imagen: y hacia abajo, z hacia el fondo
        tapado = self.tapados(q)
        r = self.r
        # Error que va cambiando despacio, y mucho mayor en lo que no se ve
        cuanto = np.where(tapado, 0.11, 0.022)[:, None] * (1, 1, 2.2)
        self.deriva = 0.8 * self.deriva + 0.6 * r.normal(0, 1, (21, 3)) * cuanto
        e = q + self.deriva
        e[1:, 2] = e[1:, 2] * 0.85 + np.repeat(self.sesgo, 4, axis=0)[:, 0] * np.tile([0.2, 0.5, 0.8, 1.0], 5)
        z = e[:, 2] + self.lejos
        escala = FOCO / z
        x = 0.5 + (e[:, 0] * escala) / ASPECTO + dx / ASPECTO
        y = 0.62 + e[:, 1] * escala + dy
        y, x = y + r.normal(0, 0.0015, 21), x + r.normal(0, 0.001, 21)
        fondo = (e[:, 2] - e[0, 2]) * FOCO / self.lejos / ASPECTO
        mundo = (e - e[[0, 5, 17]].mean(axis=0)) * 0.095
        return analizar([tuple(v) for v in np.c_[x, y, fondo]], 1280, 720, mundo)

    @staticmethod
    def tapados(q):
        """Las puntas y últimos nudillos que tienen otro dedo, o la palma, por delante."""
        u = (q[FIN] - q[INI])[None]
        v = q[MIRA][:, None] - q[INI][None]
        k = np.clip((v[..., :2] * u[..., :2]).sum(-1) / np.maximum((u[..., :2] ** 2).sum(-1), 1e-9), 0, 1)
        c = v - k[..., None] * u  # del hueso al punto
        delante = OTRO & (np.hypot(c[..., 0], c[..., 1]) < GROSOR * 0.75) & (c[..., 2] > GROSOR)
        t = np.zeros(21, bool)
        t[MIRA] = delante.any(axis=1)
        a, b, w = q[5] - q[0], q[17] - q[0], q[MIRA] - q[0]
        area = a[0] * b[1] - a[1] * b[0]
        if abs(area) > 0.05:  # detrás de la palma
            x, y = (w[:, 0] * b[1] - w[:, 1] * b[0]) / area, (a[0] * w[:, 1] - a[1] * w[:, 0]) / area
            t[MIRA] |= (x > 0) & (y > 0) & (x + y < 1.05) & (w[:, 2] > x * a[2] + y * b[2] + GROSOR)
        return t


# ── Los gestos, como los hace una persona: (postura, segundos en llegar, segundos que aguanta, dx, dy) ──

A = ("apuntar", 0.22, 0.5, 0, 0)
GUIONES = {
    "mover": [("apuntar", 0.22, 0.2, 0, 0), ("apuntar", 0.6, 0.4, 0.15, 0)],
    "clic": [A, ("clic", 0.16, 0.12, 0, 0), ("apuntar", 0.16, 0.8, 0, 0)],
    "doble": [A, ("clic", 0.13, 0.08, 0, 0), ("apuntar", 0.13, 0.10, 0, 0), ("clic", 0.13, 0.08, 0, 0), ("apuntar", 0.16, 0.8, 0, 0)],
    "arrastrar": [A, ("clic", 0.18, 1.0, 0, 0), ("clic", 0.5, 0.3, 0.12, 0), ("apuntar", 0.18, 0.6, 0.12, 0)],
    "soltar": [A, ("clic", 0.18, 1.0, 0, 0), ("clic", 0.5, 0.3, 0.12, 0), ("entreabierta", 0.15, 0.2, 0.12, 0), ("entreabierta", 0.1, 0.6, 0.12, 0)],
    "derecho": [("abierta", 0.25, 0.35, 0, 0), ("derecho", 0.20, 0.30, 0, 0), ("abierta", 0.20, 0.3, 0, 0)],
    "rueda": [("abierta", 0.25, 0.35, 0, 0), ("rueda", 0.22, 0.35, 0, 0), ("abierta", 0.20, 0.3, 0, 0)],
    # «dos^25»: los dedos apuntando a 25 grados de lo vertical, esté como esté la mano. 90 es hacia la cámara
    "scroll": [("dos^85", 0.25, 0.6, 0, 0), ("dos^30", 0.30, 0.6, 0, 0), ("dos^85", 0.35, 0.5, 0, 0), ("dos^140", 0.30, 0.6, 0, 0), ("dos^85", 0.35, 0.5, 0, 0)],
    "recolocar": [A, ("abierta", 0.25, 0.2, 0, 0), ("abierta", 0.5, 0.2, 0.15, 0), ("apuntar", 0.25, 0.4, 0.15, 0)],
    "volumen": [A, ("agarre", 0.30, 0.4, 0, 0), ("agarre@45", 0.6, 0.3, 0, 0), ("agarre@-20", 0.7, 0.3, 0, 0), ("abierta@-10", 0.25, 0.3, 0, 0)],
    "pausa": [("puno", 0.25, 1.0, 0, 0), ("abierta", 0.25, 0.4, 0, 0), ("puno", 0.25, 1.0, 0, 0), ("abierta", 0.25, 0.3, 0, 0)],
}


def torcida(p, grados):
    """La muñeca girada sobre el brazo."""
    a = math.radians(grados)
    return p @ np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])


def inclinada(p, grados):
    """La muñeca doblada hacia delante."""
    a = math.radians(grados)
    return p @ np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]])


def pasan(guion, angulos, semilla, tamano=0.20, antes=None, fps=28):
    """Hace el guion y devuelve lo que ha mandado al ratón en cada tramo, y el control."""
    r = np.random.default_rng(semilla)
    p, cam, c = posturas(r), Camara(r, angulos, tamano), Control()
    pasos = [("apuntar", 0.0, 0.5, 0, 0), *(antes or []), *guion]
    t, (de, dx, dy), tramos, pausas, gira, cae = 0.0, ("apuntar", 0, 0), [], [], 0.0, 0.0
    for nombre, llega, aguanta, hx, hy in pasos:
        nombre, _, giros = nombre.partition("@")  # «agarre@40»: con la muñeca girada 40 grados
        hg = float(giros or 0)
        hc = 0.0
        if "^" in nombre:  # la mitad con la muñeca y la mitad con los nudillos
            base, meta = nombre.split("^")
            hc = (float(meta) - angulos[1] - 20) / 2
            dedos = p[base][0].copy()
            dedos[:2, 1] += math.radians(hc)
            p[nombre] = (dedos, *p[base][1:])
        ordenes, n = [], max(round((llega + aguanta) * fps), 1)
        for i in range(1, n + 1):
            k = min(i / fps / llega, 1) if llega else 1
            k = k * k * (3 - 2 * k)
            cerca = tamano / 0.20  # el mismo gesto, más cerca de la cámara, se ve más grande
            m = cam.ver(inclinada(torcida(mano(p[de], p[nombre], k), gira + (hg - gira) * k), cae + (hc - cae) * k), (dx + (hx - dx) * k) * cerca, (dy + (hy - dy) * k) * cerca)
            ordenes += c.paso(m, t, "derecha")
            if i == n - 5:
                ordenes.append(("asentado",))
            t += 1 / fps
        tramos.append(ordenes)
        pausas.append(c.pausado)
        de, dx, dy, gira, cae = nombre, hx, hy, hg, hc
    k = 1 + len(antes or [])
    return tramos[k:], pausas[k:], tramos[:k]


def botones(tramos):
    return [o for tramo in tramos for o in tramo if o[0] in ("clic", "doble", "pulsar", "soltar")]


def lineas(tramo):
    return sum(o[1] for o in tramo if o[0] == "girar")


def juzgar(nombre, tramos, pausas):
    """None si ha salido bien; si no, qué ha pasado."""
    b, todo = botones(tramos), [o for tramo in tramos for o in tramo]
    iz, rueda = ("clic", "izquierdo"), any(o[0] == "girar" for o in todo)
    if nombre != "pausa" and any(pausas):
        return "se pausa"
    # Al cerrar el puño con los dedos en scroll, bajan: esas tres líneas como mucho no se pueden evitar
    if nombre != "scroll" and rueda and abs(sum(o[1] for o in todo if o[0] == "girar")) > (3 if nombre == "pausa" else 0.5):
        return "hace scroll"
    esperado = {
        "clic": ([iz],), "doble": ([iz, iz], [iz, ("doble", "izquierdo")]), "derecho": ([("clic", "derecho")],),
        "rueda": ([("clic", "rueda")],), "arrastrar": ([("pulsar", "izquierdo"), ("soltar", "izquierdo")],),
    }.get("arrastrar" if nombre == "soltar" else nombre, ([],))
    if b not in esperado:
        return "no hace nada" if not b else "+".join({"izquierdo": "izq", "derecho": "der", "rueda": "rueda"}[o[1]] + ("" if o[0] == "clic" else f"({o[0]})") for o in b)
    v = [sum(o[1] for o in tramo if o[0] == "volumen") for tramo in tramos]
    if nombre == "volumen":
        if abs(v[2]) < 0.1 or abs(v[3]) < 0.15:
            return "no gira"
        if v[2] < 0 or v[3] > 0:
            return "gira al revés"
        if abs(v[1]) > 0.05 or abs(v[4]) > 0.08:
            return "cambia al agarrar o soltar"
    elif any(v):
        return "cambia el volumen"
    if nombre == "scroll":
        if abs(lineas(tramos[0])) > 1:
            return "arranca solo"
        if lineas(tramos[1]) < 1:
            return "no sube"
        if lineas(tramos[3]) > -1:
            return "no baja"
        if sum(o[1] for o in tramos[2] if o[0] == "girar" and o[1] < 0) < -0.5 or sum(o[1] for o in tramos[4] if o[0] == "girar" and o[1] > 0) > 0.5:
            return "se deshace al volver"
        if any(o[0] == "girar" for n in (2, 4) for o in tramos[n][tramos[n].index(("asentado",)) :]):
            return "no para"
    if nombre == "soltar" and ("soltar", "izquierdo") not in tramos[3]:
        return "tarda en soltar"
    if nombre in ("mover", "arrastrar"):
        x = sum(o[1] for o in tramos[1 if nombre == "mover" else 2] if o[0] == "mover")
        if x < 80:
            return "no se mueve"
    if nombre == "recolocar" and abs(sum(o[1] for o in tramos[2] if o[0] == "mover")) > 15:
        return "se mueve"
    if nombre == "pausa" and pausas != [True, True, False, False]:
        return "no pausa" if not pausas[0] else "no reanuda"
    return None


ANGULOS = [(y, p, r) for y in (-40, -20, 0, 20, 40) for p in (-15, 10, 35, 55) for r in (-25, 0, 25)]


def uno(tarea):
    antes, nombre, angulos, semilla, tamano = tarea
    previo = GUIONES[antes] if antes else None
    tramos, pausas, _ = pasan(GUIONES[nombre], angulos, semilla, tamano, previo)
    return antes, nombre, angulos, juzgar(nombre, tramos, pausas)


def con_calma():
    """Por detrás de todo lo demás: si Batuta está abierta, que no se note."""
    import ctypes

    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("que", nargs="?", default="gestos", choices=("gestos", "cadenas", "todo", *GUIONES))
    a.add_argument("-r", type=int, default=4, help="repeticiones")
    a.add_argument("--codigo", help="carpeta con otra versión de gestos.py")
    a.add_argument("--manos", type=int, default=0, help="por qué número empezar: otro número, otras manos")
    op = a.parse_args()
    semillas = range(op.manos, op.manos + op.r)
    with Pool(max((os.cpu_count() or 4) - 2, 1), con_calma) as pool:
        if op.que != "cadenas":
            cuales = [op.que] if op.que in GUIONES else list(GUIONES)
            tareas = [(None, n, g, s, (0.14, 0.20, 0.30)[s % 3]) for n in cuales for g in ANGULOS for s in semillas]
            res = pool.map(uno, tareas, chunksize=20)
            print(f"{'gesto':11} bien   fallos más comunes{'':34} peor giro lateral · peor inclinación")
            for n in cuales:
                suyos = [x for x in res if x[1] == n]
                fallos = Counter(x[3] for x in suyos if x[3])
                por = {}
                for eje in (0, 1):
                    g = defaultdict(list)
                    for x in suyos:
                        g[x[2][eje]].append(x[3] is None)
                    por[eje] = " ".join(f"{k:+d}:{100 * np.mean(v):.0f}" for k, v in sorted(g.items()))
                texto = ", ".join(f"{k} {100 * v / len(suyos):.0f}%" for k, v in fallos.most_common(3))
                print(f"{n:11} {100 * np.mean([x[3] is None for x in suyos]):3.0f}%   {texto:52} {por[0]} · {por[1]}")
        if op.que in ("cadenas", "todo"):
            suaves = [g for g in ANGULOS if abs(g[0]) <= 20 and 10 <= g[1] <= 35 and abs(g[2]) <= 25]
            tareas = [(b, n, g, s, 0.20) for b in GUIONES for n in GUIONES for g in suaves for s in semillas]
            res = pool.map(uno, tareas, chunksize=20)
            print("\nCada gesto (columna) justo después de otro (fila). Porcentaje que sale bien")
            print(" " * 11 + "".join(f"{n[:8]:>9}" for n in GUIONES))
            for b in GUIONES:
                print(f"{b:11}" + "".join(f"{100 * np.mean([x[3] is None for x in res if x[0] == b and x[1] == n]):9.0f}" for n in GUIONES))
            peores = Counter((x[0], x[1], x[3]) for x in res if x[3])
            print("Lo que más falla:", ", ".join(f"{b}→{n}: {f} ({v})" for (b, n, f), v in peores.most_common(8)))


if __name__ == "__main__":
    main()
