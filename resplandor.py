"""Un resplandor en el lado de la pantalla por el que la mano se está saliendo de la cámara.

Son cuatro ventanas transparentes, una por lado. Los clics las atraviesan y no roban el foco.
Tienen que crearse y pintarse siempre desde el mismo hilo (el de la etiqueta).
"""

import ctypes
from ctypes import wintypes

import numpy as np

HONDO = 90  # píxeles que entra en la pantalla
COLOR = (255, 178, 36)
LADOS = ("izquierda", "derecha", "arriba", "abajo")

_u = ctypes.WinDLL("user32", use_last_error=True)
_g = ctypes.WinDLL("gdi32", use_last_error=True)
_P = ctypes.c_void_p


class _Cabecera(ctypes.Structure):
    _fields_ = [
        ("tam", wintypes.DWORD),
        ("ancho", wintypes.LONG),
        ("alto", wintypes.LONG),
        ("planos", wintypes.WORD),
        ("bits", wintypes.WORD),
        ("resto", wintypes.DWORD * 6),
    ]


class _Mezcla(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ubyte) for n in ("operacion", "banderas", "opacidad", "formato")]


_u.CreateWindowExW.restype = _P
_u.CreateWindowExW.argtypes = (
    [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [_P] * 4
)
_u.UpdateLayeredWindow.argtypes = (
    [_P, _P, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE), _P]
    + [ctypes.POINTER(wintypes.POINT), wintypes.DWORD, ctypes.POINTER(_Mezcla), wintypes.DWORD]
)
_u.ShowWindow.argtypes = (_P, ctypes.c_int)
_u.DestroyWindow.argtypes = (_P,)
_g.CreateCompatibleDC.restype = _P
_g.CreateCompatibleDC.argtypes = (_P,)
_g.CreateDIBSection.restype = _P
_g.CreateDIBSection.argtypes = (_P, _P, wintypes.UINT, ctypes.POINTER(_P), _P, wintypes.DWORD)
_g.SelectObject.restype = _P
_g.SelectObject.argtypes = (_P, _P)
_g.DeleteObject.argtypes = _g.DeleteDC.argtypes = (_P,)


def pintar(lado, ancho, alto):
    """Los píxeles (BGRA) del degradado: más fuerte junto al borde y en el centro del lado."""
    y, x = np.mgrid[0:alto, 0:ancho].astype(np.float32)
    lejos = {"izquierda": x / ancho, "derecha": 1 - x / ancho, "arriba": y / alto, "abajo": 1 - y / alto}
    largo = y / alto if lado in ("izquierda", "derecha") else x / ancho
    luz = (1 - lejos[lado]) ** 2.2 * np.sin(np.pi * np.clip(largo, 0, 1)) ** 0.5 * 0.9
    pixeles = np.empty((alto, ancho, 4), np.uint8)
    for i, c in enumerate(reversed(COLOR)):
        pixeles[..., i] = luz * c
    pixeles[..., 3] = luz * 255
    return pixeles


class _Lado:
    def __init__(self, lado):
        self.lado, self.opacidad = lado, 0.0
        self._puesta, self._sitio = 0, None
        # Por capas, atravesable, encima de todo, sin foco y fuera de la barra de tareas
        estilo = 0x80000 | 0x20 | 0x8 | 0x8000000 | 0x80
        self._ventana = _u.CreateWindowExW(
            estilo, "Static", None, 0x80000000, 0, 0, 1, 1, None, None, None, None
        )
        self._dc = _g.CreateCompatibleDC(None)
        self._mapa = None

    def _colocar(self, pantalla):
        x0, y0, x1, y1 = pantalla
        vertical = self.lado in ("izquierda", "derecha")
        ancho, alto = (HONDO, y1 - y0) if vertical else (x1 - x0, HONDO)
        x = x1 - ancho if self.lado == "derecha" else x0
        y = y1 - alto if self.lado == "abajo" else y0
        if self._sitio is None or self._sitio[2:] != (ancho, alto):
            cabecera = _Cabecera(40, ancho, -alto, 1, 32)
            memoria = _P()
            mapa = _g.CreateDIBSection(self._dc, ctypes.byref(cabecera), 0, ctypes.byref(memoria), None, 0)
            if not mapa:
                return
            pixeles = pintar(self.lado, ancho, alto)
            ctypes.memmove(memoria, pixeles.ctypes.data, pixeles.nbytes)
            _g.SelectObject(self._dc, mapa)
            if self._mapa:
                _g.DeleteObject(self._mapa)
            self._mapa = mapa
        self._sitio, self._puesta = (x, y, ancho, alto), -1

    def paso(self, meta, pantalla):
        self.opacidad += (meta - self.opacidad) * 0.18  # aparece y se va poco a poco
        nueva = round(self.opacidad * 255)
        if nueva == 0 and self._puesta == 0:
            return
        if self._sitio is None or self._pantalla != pantalla:
            self._pantalla = pantalla
            self._colocar(pantalla)
        if nueva == self._puesta or self._sitio is None:
            return
        x, y, ancho, alto = self._sitio
        _u.UpdateLayeredWindow(
            self._ventana,
            None,
            ctypes.byref(wintypes.POINT(x, y)),
            ctypes.byref(wintypes.SIZE(ancho, alto)),
            self._dc,
            ctypes.byref(wintypes.POINT(0, 0)),
            0,
            ctypes.byref(_Mezcla(0, 0, nueva, 1)),
            2,
        )
        if self._puesta <= 0 and nueva:
            _u.ShowWindow(self._ventana, 4)  # enseñarla sin activarla
        elif nueva == 0:
            _u.ShowWindow(self._ventana, 0)
        self._puesta = nueva

    def cerrar(self):
        _u.DestroyWindow(self._ventana)
        _g.DeleteDC(self._dc)
        if self._mapa:
            _g.DeleteObject(self._mapa)


class Resplandor:
    def __init__(self):
        self._lados = [_Lado(lado) for lado in LADOS]

    def paso(self, fuerzas, pantalla):
        """`fuerzas` va de 0 a 1 por lado. Se llama unas 60 veces por segundo."""
        for lado in self._lados:
            lado.paso(fuerzas.get(lado.lado, 0.0), pantalla)

    @property
    def se_ve(self):
        return any(lado._puesta for lado in self._lados)

    def cerrar(self):
        for lado in self._lados:
            lado.cerrar()
