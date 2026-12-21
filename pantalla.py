"""Una foto de la pantalla, para el móvil. No se guarda en ningún sitio."""

import ctypes

import cv2
import numpy as np
from PIL import ImageGrab

from raton import Raton, _pantallas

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


def pantallas():
    """Los monitores, de izquierda a derecha: [(x0, y0, x1, y1)]."""
    return sorted(_pantallas(), key=lambda p: (p[0], p[1]))


def raton_en(caja):
    """Dónde está el ratón dentro de esa pantalla, de 0 a 1, o None si está en otra."""
    x, y = Raton.posicion()
    x0, y0, x1, y1 = caja
    if x0 <= x < x1 and y0 <= y < y1:
        return [round((x - x0) / (x1 - x0), 4), round((y - y0) / (y1 - y0), 4)]
    return None


QUIETA = 8  # vistas sin cambios (medio segundo) para mandarla otra vez entera y nítida
TESELA = 64  # píxeles de cada cuadro con el que se mira qué ha cambiado


def _gdi(caja):
    """Solo ese trozo del escritorio, directo de Windows: la mitad de rápido que Pillow, que copia todos los monitores."""
    import ctypes
    from ctypes import wintypes

    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    g.CreateCompatibleBitmap.restype = g.CreateCompatibleDC.restype = g.SelectObject.restype = wintypes.HANDLE
    u.GetDC.restype = wintypes.HANDLE
    x0, y0, x1, y1 = caja
    ancho, alto = x1 - x0, y1 - y0
    pantalla = u.GetDC(None)
    memoria = g.CreateCompatibleDC(wintypes.HANDLE(pantalla))
    lienzo = g.CreateCompatibleBitmap(wintypes.HANDLE(pantalla), ancho, alto)
    try:
        g.SelectObject(wintypes.HANDLE(memoria), wintypes.HANDLE(lienzo))
        if not g.BitBlt(wintypes.HANDLE(memoria), 0, 0, ancho, alto, wintypes.HANDLE(pantalla), x0, y0, 0x00CC0020 | 0x40000000):
            return None
        cabecera = (ctypes.c_uint32 * 10)(40, ancho, (-alto) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        datos = np.empty((alto, ancho, 4), np.uint8)
        if not g.GetDIBits(wintypes.HANDLE(memoria), wintypes.HANDLE(lienzo), 0, alto, datos.ctypes.data_as(ctypes.c_void_p), cabecera, 0):
            return None
        return np.ascontiguousarray(datos[:, :, :3])
    finally:
        g.DeleteObject(wintypes.HANDLE(lienzo))
        g.DeleteDC(wintypes.HANDLE(memoria))
        u.ReleaseDC(None, wintypes.HANDLE(pantalla))


def captura(caja=None):
    """La pantalla `caja` (o la principal) en BGR, o None si está bloqueada."""
    if bloqueada():
        return None
    try:
        if caja:
            imagen = _gdi(caja)
            if imagen is not None:
                return imagen
        foto = ImageGrab.grab(bbox=caja, all_screens=True) if caja else ImageGrab.grab()
    except OSError:
        return None
    return cv2.cvtColor(np.asarray(foto.convert("RGB")), cv2.COLOR_RGB2BGR)


class Emisor:
    """La pantalla en directo, como se manda: la primera vez entera y después solo las franjas que han cambiado.

    Calidad y tamaño se ajustan a lo que tarda el móvil en tenerla (`tardo`): con la red justa, menos calidad y
    más pequeña; con red de sobra, mejor."""

    ANCHOS = (960, 1280, 1600)

    def __init__(self):
        self.calidad, self.nivel = 50, 1
        self.antes = None  # lo último mandado, al tamaño de mandar
        self.lienzo = None  # (ancho, alto) de lo que pinta el móvil
        self.quieta, self.retocar = 0, False  # vistas seguidas sin cambios; si falta mandarla entera y nítida

    def tardo(self, segundos):
        if segundos > 0.45:
            self.calidad -= 10
            if self.calidad < 30:
                if self.nivel > 0:
                    self.nivel, self.antes = self.nivel - 1, None  # más pequeña: hay que mandarla entera
                self.calidad = 45 if self.antes is None else 30
        elif segundos < 0.15 and self.calidad < 75:
            self.calidad += 3
        elif segundos < 0.15 and self.nivel < len(self.ANCHOS) - 1:
            self.nivel, self.calidad, self.antes = self.nivel + 1, 55, None

    def _jpg(self, trozo, calidad=None):
        bien, jpg = cv2.imencode(".jpg", trozo, (cv2.IMWRITE_JPEG_QUALITY, int(calidad or self.calidad)))
        return jpg.tobytes() if bien else b""

    def preparar(self, imagen):
        """(trozos, datos): trozos = [[x, y, ancho, alto, bytes]] sobre el lienzo y datos, sus jpg seguidos.
        Sin cambios, ([], b"")."""
        alto, ancho = imagen.shape[:2]
        k = min(1.0, self.ANCHOS[self.nivel] / ancho)
        imagen = cv2.resize(imagen, (round(ancho * k), round(alto * k)), interpolation=cv2.INTER_AREA) if k < 1 else imagen
        alto, ancho = imagen.shape[:2]
        if self.antes is None or self.antes.shape != imagen.shape:
            self.antes, self.lienzo = imagen.copy(), [ancho, alto]
            jpg = self._jpg(imagen)
            return [[0, 0, ancho, alto, len(jpg)]], jpg
        cambia = (cv2.absdiff(imagen, self.antes).max(axis=2) > 10).astype(np.uint8)
        filas, columnas = -(-alto // TESELA), -(-ancho // TESELA)
        relleno = np.zeros((filas * TESELA, columnas * TESELA), np.uint8)
        relleno[:alto, :ancho] = cambia
        cuadros = relleno.reshape(filas, TESELA, columnas, TESELA).sum(axis=(1, 3)) > 0
        if not cuadros.any():
            self.quieta += 1
            if self.quieta == QUIETA and self.retocar:  # ya no se mueve: una entera y nítida, que el texto se lea
                self.retocar = False
                jpg = self._jpg(imagen, max(self.calidad, 80))
                return [[0, 0, ancho, alto, len(jpg)]], jpg
            return [], b""
        self.quieta, self.retocar = 0, True
        if cuadros.mean() > 0.6:  # casi todo: mejor entera
            self.antes = None
            return self.preparar(imagen)
        trozos, datos = [], []
        for f in range(filas):
            c = 0
            while c < columnas:
                if not cuadros[f, c]:
                    c += 1
                    continue
                fin = c
                while fin + 1 < columnas and cuadros[f, fin + 1]:
                    fin += 1
                x, y = c * TESELA, f * TESELA
                w, h = min((fin + 1) * TESELA, ancho) - x, min(TESELA, alto - y)
                jpg = self._jpg(imagen[y : y + h, x : x + w])
                self.antes[y : y + h, x : x + w] = imagen[y : y + h, x : x + w]
                trozos.append([x, y, w, h, len(jpg)])
                datos.append(jpg)
                c = fin + 1
        return trozos, b"".join(datos)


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
