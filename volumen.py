"""El volumen general de Windows, el mismo de la barra de tareas (con COM, sin instalar nada)."""

import ctypes as c
from ctypes import wintypes as w

from ajustes_camara import _guid, _llamar

_ENUMERADOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
_I_ENUMERADOR = "A95664D2-9614-4F35-A746-DE8DB63617E6"
_I_VOLUMEN = "5CDF2C82-841E-4546-9722-0CF74078229A"  # IAudioEndpointVolume


class Volumen:
    """Se abre al agarrar la ruedecita y se suelta al acabar: la salida de sonido puede cambiar entre medias."""

    def __init__(self):
        self._objetos, self._mando = [], None
        self.nivel = None  # de 0 a 1. None: no hay ninguna salida de sonido

    def abrir(self):
        self.cerrar()
        p = c.c_void_p
        enumerador, aparato, mando, nivel = p(), p(), p(), c.c_float()
        c.WinDLL("ole32").CoInitializeEx(None, 0)
        try:
            c.OleDLL("ole32").CoCreateInstance(_guid(_ENUMERADOR), None, 1, _guid(_I_ENUMERADOR), c.byref(enumerador))
            self._objetos.append(enumerador)
            _llamar(enumerador, 4, (c.c_int, c.c_int, p), 0, 1, c.byref(aparato))  # por donde suena ahora
            self._objetos.append(aparato)
            _llamar(aparato, 3, (p, w.DWORD, p, p), _guid(_I_VOLUMEN), 1, None, c.byref(mando))
            self._objetos.append(mando)
            _llamar(mando, 9, (p,), c.byref(nivel))
            self._mando, self.nivel = mando, nivel.value
        except OSError:
            self.cerrar()

    def mover(self, cuanto):
        """`cuanto` va de -1 a 1. Al subirlo se quita el silencio, como con las teclas."""
        if self._mando is None or self.nivel is None:
            return
        self.nivel = min(max(self.nivel + cuanto, 0.0), 1.0)
        try:
            _llamar(self._mando, 7, (c.c_float, c.c_void_p), self.nivel, None)
            if cuanto > 0:
                _llamar(self._mando, 14, (w.BOOL, c.c_void_p), False, None)
        except OSError:
            self.cerrar()  # han quitado los cascos

    def cerrar(self):
        for objeto in reversed(self._objetos):
            if objeto:
                _llamar(objeto, 2, ())  # Release
        self._objetos, self._mando, self.nivel = [], None, None
