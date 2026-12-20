"""Enseña a `contacto.py` cuándo se tocan el pulgar y el corazón, con lo grabado en «Grabar mi mano».

    .venv\\Scripts\\python.exe herramientas\\entrenar.py [carpeta de grabaciones]

Primero se examina: aprende de todas las grabaciones menos una y se prueba con esa, que no ha visto. Luego
aprende de todas y guarda `modelos/contacto.npz`. Las imágenes no salen de este ordenador ni van en el modelo.
"""

import os
import sys
from pathlib import Path

import cv2
import numpy as np

BATUTA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BATUTA))

from contacto import SEGURO, Contacto, rasgos  # noqa: E402
from gestos import analizar  # noqa: E402
from grabacion import leer  # noqa: E402

TOCAN, NO_TOCAN = {"corazon-junto", "derecho-junto"}, {"corazon-casi", "derecho-suelto", "palma", "scroll"}
DEL_INDICE = {"indice-junto", "indice-casi", "indice-separado"}  # valen si el corazón se ve lejos
VERSIONES, REDES, NEURONAS = 14, 6, 24


def ejemplos(sesion):
    """(etiqueta, gris, puntos en píxeles del recorte, si es la izquierda, si se tocan, distancia según MediaPipe)"""
    paso, empezo = None, 0.0
    for dato, imagen in leer(sesion):
        etiqueta = dato["etiqueta"]
        if etiqueta != paso:
            paso, empezo = etiqueta, dato["t"]
        # Al cambiar de paso la mano aún está haciendo el de antes
        tarda = 1.6 if etiqueta in ("palma", "scroll") else 0.35 if etiqueta.startswith("derecho") else 0.6
        if not dato["puntos"] or dato["t"] - empezo < tarda:
            continue
        distancia = analizar(dato["puntos"], *dato["tam"], dato["mundo"])["pinzas"]["corazon"]
        if etiqueta not in TOCAN | NO_TOCAN and not (etiqueta in DEL_INDICE and distancia > 0.45):
            continue
        x0, y0, x1, _ = dato["caja"]
        p = (np.array(dato["puntos"])[:, :2] * dato["tam"] - (x0, y0)) * imagen.shape[1] / (x1 - x0)
        gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
        yield etiqueta, gris, p, dato["lado"] == "izquierda", etiqueta in TOCAN, distancia


def entrenar_red(x, y, semilla):
    """Una capa oculta, entrenada con Adam. Para algo tan pequeño no hace falta ninguna librería."""
    azar = np.random.default_rng(semilla)
    n = x.shape[1]
    pesos = [azar.normal(0, n**-0.5, (n, NEURONAS)), np.zeros(NEURONAS), azar.normal(0, NEURONAS**-0.5, NEURONAS), np.zeros(1)]
    m, v, t = [0 * w for w in pesos], [0 * w for w in pesos], 0
    importancia = np.where(y > 0, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    for _ in range(10):
        for trozo in np.array_split(azar.permutation(len(x)), max(len(x) // 128, 1)):
            t += 1
            a = x[trozo] * (azar.random((len(trozo), n)) > 0.35) / 0.65
            capa = np.maximum(a @ pesos[0] + pesos[1], 0)
            error = (1 / (1 + np.exp(-(capa @ pesos[2] + pesos[3]))) - y[trozo]) * importancia[trozo] / len(trozo)
            atras = np.outer(error, pesos[2]) * (capa > 0)
            cambios = [a.T @ atras + 0.004 * pesos[0], atras.sum(0), capa.T @ error + 0.004 * pesos[2], error.sum(keepdims=True)]
            for i, g in enumerate(cambios):
                m[i] = 0.9 * m[i] + 0.1 * g
                v[i] = 0.999 * v[i] + 0.001 * g * g
                pesos[i] = pesos[i] - 0.001 * m[i] / (1 - 0.9**t) / (np.sqrt(v[i] / (1 - 0.999**t)) + 1e-8)
    return pesos


def entrenar(casos):
    azar = np.random.default_rng(1)
    # De cada foto, varias versiones algo movidas, giradas y de otro tamaño
    x = np.array([rasgos(g, p, zurda, azar if k else None) for k in range(VERSIONES) for _, g, p, zurda, *_ in casos])
    y = np.tile([float(c[4]) for c in casos], VERSIONES)
    media, escala = x.mean(0), x.std(0) + 1e-3
    redes = [entrenar_red((x - media) / escala, y, i) for i in range(REDES)]
    modelo = {"media": media, "escala": escala}
    modelo |= {nombre: np.array([r[i] for r in redes]) for i, nombre in enumerate(("w1", "b1", "w2", "b2"))}
    return {k: w.astype(np.float32) for k, w in modelo.items()}


def examinar(casos, modelo):
    opinion = Contacto(modelo).opinar(np.array([rasgos(g, p, zurda) for _, g, p, zurda, *_ in casos]))
    for etiqueta in dict.fromkeys(c[0] for c in casos):
        cuales = [i for i, c in enumerate(casos) if c[0] == etiqueta]
        antes = np.mean([casos[i][5] < 0.232 for i in cuales])
        print(f"   {etiqueta:16} dice que se tocan: MediaPipe {antes:4.0%}, la red {np.mean(opinion[cuales] > SEGURO):4.0%}")


def main():
    carpeta = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(os.environ["APPDATA"]) / "Batuta" / "grabaciones"
    sesiones = {s.name: list(ejemplos(s)) for s in sorted(carpeta.iterdir()) if (s / "datos.jsonl").exists()}
    sesiones = {n: c for n, c in sesiones.items() if {x[4] for x in c} == {True, False}}
    if not sesiones:
        sys.exit("No hay grabaciones completas.")
    for nombre in sesiones if len(sesiones) > 1 else ():
        print(f"Examen con {nombre}, sin haberla visto:")
        examinar(sesiones[nombre], entrenar([c for n, casos in sesiones.items() if n != nombre for c in casos]))
    destino = BATUTA / "modelos" / "contacto.npz"
    np.savez_compressed(destino, **entrenar([c for casos in sesiones.values() for c in casos]))
    print(f"Guardado {destino.name}: {destino.stat().st_size / 1000:.0f} kB, de {sum(map(len, sesiones.values()))} fotos")


if __name__ == "__main__":
    main()
