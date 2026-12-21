"""Una foto de la pantalla, para el móvil. No se guarda en ningún sitio."""

import ctypes

import cv2
import numpy as np
from PIL import ImageGrab

LARGO = 1920  # píxeles del lado más largo


def bloqueada():
    """Si está la pantalla de bloqueo o un aviso de administrador: Windows no deja ver ni tocar eso."""
    u = ctypes.WinDLL("user32")
    u.OpenInputDesktop.restype = ctypes.c_void_p
    escritorio = u.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not escritorio:
        return True
    puede = u.SwitchDesktop(ctypes.c_void_p(escritorio))
    u.CloseDesktop(ctypes.c_void_p(escritorio))
    return not puede


DIRECTO = 1280  # en directo, más pequeña: llega antes y el móvil la amplía si hace falta


def vista(antes=None):
    """Para la pantalla en directo: (jpg, huella), con jpg vacío si no ha cambiado desde `antes`; o None si está
    bloqueada. La huella es la pantalla en miniatura: un cursor que parpadea no la cambia, una ventana nueva sí."""
    if bloqueada():
        return None
    try:
        imagen = cv2.cvtColor(np.asarray(ImageGrab.grab().convert("RGB")), cv2.COLOR_RGB2BGR)
    except OSError:
        return None
    alto, ancho = imagen.shape[:2]
    k = min(1.0, DIRECTO / max(alto, ancho))
    imagen = cv2.resize(imagen, (round(ancho * k), round(alto * k)), interpolation=cv2.INTER_AREA)
    huella = cv2.resize(cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY), (96, 54), interpolation=cv2.INTER_AREA) // 4
    if antes is not None and antes.shape == huella.shape and (huella != antes).sum() < 3:
        return b"", antes
    bien, jpg = cv2.imencode(".jpg", imagen, (cv2.IMWRITE_JPEG_QUALITY, 60))
    return (jpg.tobytes() if bien else b""), huella


def foto():
    """La pantalla principal en jpg, o None si ahora no se puede ver."""
    if bloqueada():
        return None
    try:
        imagen = cv2.cvtColor(np.asarray(ImageGrab.grab().convert("RGB")), cv2.COLOR_RGB2BGR)
    except OSError:
        return None
    alto, ancho = imagen.shape[:2]
    if max(alto, ancho) > LARGO:
        k = LARGO / max(alto, ancho)
        imagen = cv2.resize(imagen, (round(ancho * k), round(alto * k)), interpolation=cv2.INTER_AREA)
    bien, jpg = cv2.imencode(".jpg", imagen, (cv2.IMWRITE_JPEG_QUALITY, 80))
    return jpg.tobytes() if bien else None
