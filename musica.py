"""Lo que suena y sus mandos. Habla con `musica/musica.exe`, que es quien trata con Windows."""

import base64
import json
import subprocess
import threading
import time
from pathlib import Path

import cv2
import numpy as np

PROGRAMA = Path(__file__).parent / "musica" / "musica.exe"
SIN_VALOR = {"pausa", "siguiente", "anterior", "mezclar", "repetir", "abrir"}
CON_VALOR = {"ir", "volumen", "solo"}
LADO = 320  # píxeles de la carátula


class Musica:
    """`al_cambiar` recibe un diccionario cada vez que cambia algo. Lo llama otro hilo."""

    def __init__(self, al_cambiar):
        self._al_cambiar = al_cambiar
        self._proceso = None
        self._cerrada = False
        self.estado = {"hay": False}

    def empezar(self):
        if self._proceso is None and construir():
            self._proceso = self._abrir()
            threading.Thread(target=self._leer, daemon=True, name="la música").start()

    @staticmethod
    def _abrir():
        return subprocess.Popen(
            [str(PROGRAMA)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def _leer(self):
        intentos = 0
        while not self._cerrada:
            for linea in self._proceso.stdout:
                try:
                    self._enterarse(json.loads(linea))
                except (ValueError, cv2.error):
                    continue  # una línea cortada o una carátula rota: ya vendrá otra
            intentos += 1
            if self._cerrada or intentos > 5:
                break
            time.sleep(2)  # se ha caído: se levanta otra vez
            self._proceso = self._abrir()

    def _enterarse(self, datos):
        if datos.get("caratula") == "":  # esta canción no tiene
            self.estado = {k: v for k, v in self.estado.items() if k not in ("caratula", "color")}
        elif "caratula" in datos:
            self.estado = {**self.estado, **preparar(base64.b64decode(datos["caratula"]))}
        else:
            de_antes = {k: self.estado[k] for k in ("caratula", "color") if k in self.estado}
            # La hora a la que se supo, para que quien lo lea más tarde sepa por dónde va
            self.estado = {**(de_antes if datos["hay"] else {}), **datos, "_t": time.monotonic()}
        self._al_cambiar()

    def ahora(self):
        """El estado, con la canción por donde va en este momento."""
        estado = dict(self.estado)
        hace = time.monotonic() - estado.pop("_t", time.monotonic())
        if estado.get("suena") and estado.get("dura"):
            estado["va"] = round(min(estado["va"] + hace, estado["dura"]), 2)
        return estado

    def ordenar(self, orden, valor=None):
        """Solo pasan órdenes conocidas: lo que llega de la página nunca se escribe tal cual."""
        if orden in SIN_VALOR:
            linea = orden
        elif orden in CON_VALOR and isinstance(valor, (int, float)) and 0 <= valor < 1e6:
            linea = f"{orden} {float(valor):.3f}"
        else:
            return
        try:
            self._proceso.stdin.write(linea + "\n")
            self._proceso.stdin.flush()
        except (AttributeError, OSError, ValueError):
            pass  # no está en marcha

    def cerrar(self):
        self._cerrada = True
        if self._proceso is not None:
            try:
                self._proceso.stdin.close()  # con esto termina solo
                self._proceso.wait(1)
            except (OSError, subprocess.TimeoutExpired):
                self._proceso.kill()


def construir():
    """Si falta `musica.exe`, lo compila con lo que ya trae Windows. Tarda un segundo, una sola vez."""
    if not PROGRAMA.exists():
        subprocess.run(["cmd", "/c", str(PROGRAMA.with_name("construir.bat"))], creationflags=subprocess.CREATE_NO_WINDOW)
    return PROGRAMA.exists()


def preparar(datos):
    """La carátula cuadrada y en pequeño, y el color que más destaca en ella."""
    imagen = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
    if imagen is None:
        raise ValueError("no es una imagen")
    imagen = sin_marco(imagen)
    alto, ancho = imagen.shape[:2]
    lado = min(alto, ancho)
    y, x = (alto - lado) // 2, (ancho - lado) // 2
    imagen = imagen[y : y + lado, x : x + lado]
    if lado > LADO:
        imagen = cv2.resize(imagen, (LADO, LADO), interpolation=cv2.INTER_AREA)
    _, jpg = cv2.imencode(".jpg", imagen, (cv2.IMWRITE_JPEG_QUALITY, 88))
    return {"caratula": "data:image/jpeg;base64," + base64.b64encode(jpg).decode(), "color": color(imagen)}


def sin_marco(imagen):
    """Spotify a veces mete la carátula en un cuadro de 300 con franjas a los lados y su logo debajo."""
    if imagen.shape[:2] != (300, 300):
        return imagen
    franjas = np.concatenate([imagen[:230, :30], imagen[:230, -30:]], axis=1)
    return imagen[:234, 33:267] if franjas.reshape(-1, 3).std(axis=0).max() < 3 else imagen


def color(imagen):
    """Un color vivo de la carátula, lo bastante claro para verse sobre negro."""
    hsv = cv2.cvtColor(cv2.resize(imagen, (40, 40), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(float)
    tono, vivo, claro = hsv[:, 0], hsv[:, 1] / 255, hsv[:, 2] / 255
    peso = vivo**1.5 * claro
    if peso.mean() < 0.04:
        return "#d6d6d6"  # en blanco y negro
    cuantos, _ = np.histogram(tono, bins=18, range=(0, 180), weights=peso)
    juntos = cuantos + 0.5 * (np.roll(cuantos, 1) + np.roll(cuantos, -1))
    suyos = np.abs((tono - (juntos.argmax() * 10 + 5) + 90) % 180 - 90) < 12
    rad = np.radians(tono[suyos] * 2)
    h = np.degrees(np.arctan2((np.sin(rad) * peso[suyos]).sum(), (np.cos(rad) * peso[suyos]).sum())) % 360 / 2
    s = min(max(np.average(vivo[suyos], weights=peso[suyos] + 1e-6), 0.45), 0.8)
    b, g, r = cv2.cvtColor(np.uint8([[[round(h) % 180, s * 255, 240]]]), cv2.COLOR_HSV2BGR)[0, 0]
    return f"#{r:02x}{g:02x}{b:02x}"
