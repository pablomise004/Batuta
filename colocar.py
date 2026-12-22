"""Las ventanas en su sitio: minimizarlas, sacarlas delante y llevarlas de una pantalla a otra."""

import ctypes
import re
import time
from ctypes import wintypes as w

_u = ctypes.WinDLL("user32")
_MINIMIZAR, _RESTAURAR, _MAXIMIZAR = 6, 9, 3


class _Monitor(ctypes.Structure):
    _fields_ = [("tam", w.DWORD), ("todo", w.RECT), ("libre", w.RECT), ("principal", w.DWORD)]


_u.GetForegroundWindow.restype = w.HWND
_u.MonitorFromWindow.restype = w.HMONITOR
_u.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
_u.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(_Monitor)]
_u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
_u.ShowWindow.argtypes = _u.ShowWindowAsync.argtypes = [w.HWND, ctypes.c_int]
_u.SetForegroundWindow.argtypes = _u.IsIconic.argtypes = _u.IsZoomed.argtypes = [w.HWND]
_u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]


def _caja(r):
    return r.left, r.top, r.right, r.bottom


def monitores():
    """[{id, todo, libre, principal, ancho}] de izquierda a derecha. `libre` es sin la barra de tareas, y `ancho`
    lo que mide de verdad en pulgadas: dos pantallas con los mismos píxeles pueden ser una grande y una pequeña."""
    lista = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    def apuntar(monitor, _dc, _r, _dato):
        info = _Monitor(tam=ctypes.sizeof(_Monitor))
        if _u.GetMonitorInfoW(monitor, ctypes.byref(info)):
            x, y = w.UINT(), w.UINT()
            ctypes.WinDLL("shcore").GetDpiForMonitor(w.HMONITOR(monitor), 2, ctypes.byref(x), ctypes.byref(y))
            todo = _caja(info.todo)
            lista.append({"id": monitor, "todo": todo, "libre": _caja(info.libre), "principal": bool(info.principal & 1), "ancho": (todo[2] - todo[0]) / (x.value or 96)})
        return True

    _u.EnumDisplayMonitors(None, None, apuntar, 0)
    return sorted(lista, key=lambda m: m["todo"][:2])


def elegir(donde, lista, actual):
    """La pantalla que ha nombrado (`donde`, ya llano), o None. `actual` es el id de donde está ahora la ventana."""
    palabras = set(donde.split())
    if palabras & {"principal", "primera"}:
        return next((m for m in lista if m["principal"]), None)
    if palabras & {"secundaria", "segunda"}:
        return next((m for m in lista if not m["principal"]), None)
    if palabras & {"grande", "monitor", "externa", "mayor"}:
        return max(lista, key=lambda m: m["ancho"])
    if palabras & {"pequeña", "pequena", "portatil", "chica", "menor"}:
        return min(lista, key=lambda m: m["ancho"])
    if "izquierda" in palabras:
        return lista[0]
    if "derecha" in palabras:
        return lista[-1]
    # «a la otra», o sin decir cuál: la siguiente a donde está
    i = next((i for i, m in enumerate(lista) if m["id"] == actual), 0)
    return lista[(i + 1) % len(lista)]


def recolocar(caja, de, a):
    """Dónde queda en la pantalla `a` una ventana que en `de` ocupaba `caja`: en el mismo sitio, y sin salirse."""
    ancho, alto = min(caja[2] - caja[0], a[2] - a[0]), min(caja[3] - caja[1], a[3] - a[1])

    def lado(i, largo):
        hueco = (de[i + 2] - de[i]) - (caja[i + 2] - caja[i])
        parte = min(max((caja[i] - de[i]) / hueco, 0), 1) if hueco > 0 else 0
        return a[i] + round(parte * (a[i + 2] - a[i] - largo))

    return lado(0, ancho), lado(1, alto), ancho, alto


def pantalla_de(ventana):
    return _u.MonitorFromWindow(ventana, 2)


def delante():
    return _u.GetForegroundWindow()


def minimizada(ventana):
    return bool(_u.IsIconic(ventana))


def minimizar(ventana):
    _u.ShowWindowAsync(ventana, _MINIMIZAR)


def maximizar(ventana):
    _u.ShowWindowAsync(ventana, _MAXIMIZAR)


def mostrar(ventana):
    """La pone delante. Windows solo deja hacerlo a quien acaba de recibir una tecla, así que se toca Alt."""
    if minimizada(ventana):
        _u.ShowWindow(ventana, _RESTAURAR)
    _u.keybd_event(0x12, 0, 0, 0)
    _u.keybd_event(0x12, 0, 2, 0)
    _u.SetForegroundWindow(ventana)


def llevar(ventana, a):
    """A la pantalla `a`, como estaba: si ocupaba toda la pantalla, también allí. Falso si no se deja."""
    if minimizada(ventana):
        _u.ShowWindow(ventana, _RESTAURAR)
    entera = bool(_u.IsZoomed(ventana))
    if entera:
        _u.ShowWindow(ventana, _RESTAURAR)
    info, r = _Monitor(tam=ctypes.sizeof(_Monitor)), w.RECT()
    _u.GetMonitorInfoW(pantalla_de(ventana), ctypes.byref(info))
    _u.GetWindowRect(ventana, ctypes.byref(r))
    x, y, ancho, alto = recolocar(_caja(r), _caja(info.libre), a["libre"])
    for _ in range(2):  # al cambiar de escala, la ventana se cambia el tamaño sola: la segunda lo deja bien
        _u.SetWindowPos(ventana, None, x, y, ancho, alto, 0x0014)  # sin activarla ni cambiar el orden
        time.sleep(0.05)
    if entera:
        _u.ShowWindow(ventana, _MAXIMIZAR)
    return pantalla_de(ventana) == a["id"]


def nombres_de(programa, titulo):
    """Cómo se la puede llamar: por su programa o por cualquier parte del título («YouTube - Google Chrome»)."""
    return {programa, titulo, *re.split(r" [-–—|] ", titulo)} - {""}
