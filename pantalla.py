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
