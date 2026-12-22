"""El volumen general de Windows, el mismo de la barra de tareas (con COM, sin instalar nada)."""

import ctypes as c
from collections import deque
from ctypes import wintypes as w

from ajustes_camara import _guid, _llamar

_ENUMERADOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
_I_ENUMERADOR = "A95664D2-9614-4F35-A746-DE8DB63617E6"
_I_VOLUMEN = "5CDF2C82-841E-4546-9722-0CF74078229A"  # IAudioEndpointVolume
CERO = 0.005  # por debajo, es volumen 0


class Volumen:
    """Se abre al agarrar la ruedecita y se suelta al acabar: la salida de sonido puede cambiar entre medias."""

    def __init__(self):
        self._objetos, self._mando = [], None
        self._antes = deque(maxlen=60)  # (momento, nivel que había)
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

    def mover(self, cuanto, t):
        """`cuanto` va de -1 a 1."""
        if self.nivel is not None:
            self._antes.append((t, self.nivel))
            self._poner(self.nivel + cuanto)

    def volver(self, t):
        """Al nivel que había en el momento `t`."""
        nivel = next((nivel for cuando, nivel in self._antes if cuando > t), None)
        if self.nivel is not None and nivel is not None:
            self._poner(nivel)

    def poner(self, nivel):
        """Para una vez: abre, lo pone y suelta. Falso si no hay por dónde suene."""
        self.abrir()
        hay = self.nivel is not None
        if hay:
            self._poner(nivel)
        self.cerrar()
        return hay

    def leer(self):
        self.abrir()
        nivel = self.nivel
        self.cerrar()
        return nivel

    def suena(self):
        """El nivel, o 0 si está silenciado."""
        self.abrir()
        callado = w.BOOL()
        try:
            if self.nivel is not None:
                _llamar(self._mando, 15, (c.c_void_p,), c.byref(callado))
            return 0.0 if callado.value else self.nivel
        except OSError:
            return None
        finally:
            self.cerrar()

    def _poner(self, nivel):
        """Al subirlo se quita el silencio, como con las teclas; a 0, se silencia, para que el icono lo diga."""
        nivel = min(max(nivel, 0.0), 1.0)
        sube, self.nivel = nivel > self.nivel, nivel
        try:
            _llamar(self._mando, 7, (c.c_float, c.c_void_p), self.nivel, None)
            if nivel <= CERO:
                _llamar(self._mando, 14, (w.BOOL, c.c_void_p), True, None)
            elif sube:
                _llamar(self._mando, 14, (w.BOOL, c.c_void_p), False, None)
        except OSError:
            self.cerrar()  # han quitado los cascos

    def silenciar_si_cero(self):
        """Windows deja el volumen a 0 sin silenciar, y el icono sigue con el altavoz normal: aquí se silencia."""
        self.abrir()
        try:
            if self.nivel is not None and self.nivel <= CERO:
                callado = w.BOOL()
                _llamar(self._mando, 15, (c.c_void_p,), c.byref(callado))
                if not callado.value:
                    _llamar(self._mando, 14, (w.BOOL, c.c_void_p), True, None)
                    return True
            return False
        except OSError:
            return False
        finally:
            self.cerrar()

    def cerrar(self):
        for objeto in reversed(self._objetos):
            if objeto:
                _llamar(objeto, 2, ())  # Release
        self._objetos, self._mando, self.nivel = [], None, None
        self._antes.clear()


class VolumenDePrueba(Volumen):
    """El de la prueba guiada: se mueve igual, pero no toca el de Windows."""

    def __init__(self):
        super().__init__()
        self.va = 0.5

    def abrir(self):
        self.nivel = self.va

    def _poner(self, nivel):
        self.nivel = self.va = min(max(nivel, 0.0), 1.0)

    def cerrar(self):
        self.nivel = None
        self._antes.clear()


def vigilar_el_cero(cada=1.0):
    """Hilo para toda la vida de Batuta: si el volumen se queda a 0 (lo baje quien lo baje), lo silencia."""
    import threading
    import time

    def bucle():
        volumen = Volumen()
        while True:
            volumen.silenciar_si_cero()
            time.sleep(cada)

    threading.Thread(target=bucle, daemon=True, name="volumen a cero").start()
