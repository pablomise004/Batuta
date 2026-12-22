"""Mueve el ratón de Windows de verdad, con SendInput."""

import ctypes
from ctypes import wintypes

_MOVER, _ABSOLUTO, _TODAS, _RUEDA = 0x0001, 0x8000, 0x4000, 0x0800
_PULSAR = {"izquierdo": 0x0002, "derecho": 0x0008, "rueda": 0x0020}
_SOLTAR = {"izquierdo": 0x0004, "derecho": 0x0010, "rueda": 0x0040}
_F8 = 0x77
# Las de escribir. Ctrl, Mayús y Alt no: se puede hacer clic con la mano mientras se aprietan
_ESCRIBIR = (0x08, 0x09, 0x0D, 0x20, *range(0x21, 0x2F), *range(0x30, 0x5B), *range(0x60, 0x70), *range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2)


class _Raton(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("datos", wintypes.DWORD),
        ("banderas", wintypes.DWORD),
        ("tiempo", wintypes.DWORD),
        ("extra", ctypes.c_size_t),
    ]


class _Entrada(ctypes.Structure):
    _fields_ = [("tipo", wintypes.DWORD), ("raton", _Raton)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_Entrada), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT
_user32.GetAsyncKeyState.restype = ctypes.c_short


def f8_pulsada():
    """True si se ha pulsado F8 desde la última consulta, estés en la ventana que estés."""
    return bool(_user32.GetAsyncKeyState(_F8) & 0x8001)


def tecleando():
    """True si se está escribiendo. Solo mira si hay alguna tecla, no cuál: no se guarda nada."""
    return any([_user32.GetAsyncKeyState(tecla) & 0x8001 for tecla in _ESCRIBIR])


def _pantallas():
    """Rectángulo de cada monitor: x0, y0, x1, y1."""
    lista = []
    tipo = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
    )

    def apuntar(_monitor, _dc, r, _dato):
        lista.append((r[0].left, r[0].top, r[0].right, r[0].bottom))
        return True

    _user32.EnumDisplayMonitors(None, None, tipo(apuntar), 0)
    return lista


class Raton:
    def __init__(self):
        self.pantallas = _pantallas()
        self.de_mentira = False  # en la prueba guiada: el cursor se mueve, pero no se pulsa ni se gira nada
        self._resto = 0.0
        self._abajo = set()

    @property
    def total(self):
        x0, y0, x1, y1 = zip(*self.pantallas)
        return min(x0), min(y0), max(x1), max(y1)

    def mirar_pantallas(self):
        self.pantallas = _pantallas() or self.pantallas

    @staticmethod
    def posicion():
        p = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def pantalla_de(self, x, y):
        for p in self.pantallas:
            if p[0] <= x < p[2] and p[1] <= y < p[3]:
                return p
        return self.total

    def dentro(self, x, y):
        """El punto más cercano que cae dentro de algún monitor."""
        cerca = [
            (min(max(x, x0), x1 - 1), min(max(y, y0), y1 - 1)) for x0, y0, x1, y1 in self.pantallas
        ]
        return min(cerca, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)

    def queda(self, x, y):
        """Píxeles hasta el final por cada lado, contando los monitores que estén en esa línea."""
        fila = [p for p in self.pantallas if p[1] <= y < p[3]] or self.pantallas
        columna = [p for p in self.pantallas if p[0] <= x < p[2]] or self.pantallas
        return {
            "izquierda": max(x - min(p[0] for p in fila), 0.0),
            "derecha": max(max(p[2] for p in fila) - x, 0.0),
            "arriba": max(y - min(p[1] for p in columna), 0.0),
            "abajo": max(max(p[3] for p in columna) - y, 0.0),
        }

    def _enviar(self, banderas, dx=0, dy=0, datos=0):
        entrada = _Entrada(0, _Raton(dx, dy, datos & 0xFFFFFFFF, banderas, 0, 0))
        return _user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_Entrada)) == 1

    def ejecutar(self, orden):
        tipo, *datos = orden
        if tipo == "mover":
            # 0-65535 recorre todos los monitores juntos, de punta a punta
            x0, y0, x1, y1 = self.total
            x = ((datos[0] - x0) * 65536 + 32768) // (x1 - x0)
            y = ((datos[1] - y0) * 65536 + 32768) // (y1 - y0)
            return self._enviar(_MOVER | _ABSOLUTO | _TODAS, x, y)
        if self.de_mentira:
            return True
        if tipo == "pulsar":
            self._abajo.add(datos[0])
            return self._enviar(_PULSAR[datos[0]])
        if tipo == "soltar":
            if datos[0] not in self._abajo:
                return True
            self._abajo.discard(datos[0])
            return self._enviar(_SOLTAR[datos[0]])
        if tipo == "clic":
            return self._enviar(_PULSAR[datos[0]]) and self._enviar(_SOLTAR[datos[0]])
        if tipo == "doble":
            return self.ejecutar(("clic", datos[0])) and self.ejecutar(("clic", datos[0]))
        if tipo == "girar":
            self._resto += datos[0] * 120
            entero = int(self._resto)
            self._resto -= entero
            return not entero or self._enviar(_RUEDA, datos=entero)
        raise ValueError(f"Orden desconocida: {tipo}")

    def soltar_todo(self):
        for boton in list(self._abajo):
            self.ejecutar(("soltar", boton))
