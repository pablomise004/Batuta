"""Manejar el ordenador desde el móvil: clics, arrastrar, la rueda y escribir, sobre la pantalla que se está viendo.

Llega en coordenadas de 0 a 1 dentro de esa pantalla, para que no dependa de a qué tamaño la pinta el móvil.
"""

import ctypes
from ctypes import wintypes

from raton import Raton

_UNICODE, _SOLTAR = 0x0004, 0x0002
TECLAS = {
    "intro": 0x0D, "borrar": 0x08, "tab": 0x09, "esc": 0x1B, "suprimir": 0x2E,
    "izquierda": 0x25, "arriba": 0x26, "derecha": 0x27, "abajo": 0x28, "inicio": 0x24, "fin": 0x23,
}  # fmt: skip


class _Teclado(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("banderas", wintypes.DWORD), ("tiempo", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Hueco(ctypes.Union):
    _fields_ = [("teclado", _Teclado), ("relleno", ctypes.c_byte * 32)]  # del tamaño de la del ratón, la más grande


class _Entrada(ctypes.Structure):
    _fields_ = [("tipo", wintypes.DWORD), ("hueco", _Hueco)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)


def _teclas(*pulsaciones):
    """[(vk, scan, banderas)] de una vez, para que nada se cuele en medio."""
    lista = (_Entrada * len(pulsaciones))()
    for e, (vk, scan, banderas) in zip(lista, pulsaciones):
        e.tipo = 1
        e.hueco.teclado = _Teclado(vk, scan, banderas, 0, 0)
    return _user32.SendInput(len(lista), lista, ctypes.sizeof(_Entrada)) == len(lista)


def escribir(texto):
    pulsaciones = []
    for letra in texto.replace("\r\n", "\n").replace("\n", "\r"):
        datos = letra.encode("utf-16-le")  # los emojis son dos
        for i in range(0, len(datos), 2):
            codigo = int.from_bytes(datos[i : i + 2], "little")
            pulsaciones += [(0, codigo, _UNICODE), (0, codigo, _UNICODE | _SOLTAR)]
    return not pulsaciones or _teclas(*pulsaciones)


def tecla(nombre):
    vk = TECLAS[nombre]
    return _teclas((vk, 0, 0), (vk, 0, _SOLTAR))


class Mando:
    """Lo que manda el móvil. `ejecutar` devuelve False si no es nada que sepa hacer."""

    def __init__(self, raton=None):
        self._raton = raton or Raton()

    def _punto(self, caja, x, y):
        x0, y0, x1, y1 = caja
        dentro = lambda v, a, b: min(a + int(min(max(float(v), 0.0), 1.0) * (b - a)), b - 1)  # noqa: E731
        return dentro(x, x0, x1), dentro(y, y0, y1)

    def ejecutar(self, caja, m):
        que = m.get("que")
        r = self._raton
        r.mirar_pantallas()
        if que in ("clic", "derecho", "bajar", "mover", "subir"):
            if not all(isinstance(m.get(c), (int, float)) for c in ("x", "y")):
                return False
            r.ejecutar(("mover", *self._punto(caja, m["x"], m["y"])))
            boton = "derecho" if que == "derecho" else "izquierdo"
            orden = {"clic": ("clic", boton), "derecho": ("clic", boton), "bajar": ("pulsar", boton), "subir": ("soltar", boton)}.get(que)
            return orden is None or r.ejecutar(orden)
        if que == "rueda" and isinstance(m.get("valor"), (int, float)):
            return r.ejecutar(("girar", max(-20.0, min(20.0, float(m["valor"])))))
        if que == "escribir" and isinstance(m.get("texto"), str):
            return escribir(m["texto"][:500])
        if que == "tecla" and m.get("texto") in TECLAS:
            return tecla(m["texto"])
        return False

    def soltar(self):
        self._raton.soltar_todo()
