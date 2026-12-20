"""Las claves, cifradas por Windows: solo las puede abrir tu usuario en este ordenador.

Nunca se escriben tal cual ni salen en el registro de fallos. Solo se enseñan en «Por dentro → Mis claves», si las pides.
"""

import ctypes as c
from ctypes import wintypes as w


class _Trozo(c.Structure):
    _fields_ = [("largo", w.DWORD), ("datos", c.POINTER(c.c_char))]


def _pasar(funcion, datos):
    entra = _Trozo(len(datos), c.cast(c.create_string_buffer(datos, len(datos)), c.POINTER(c.c_char)))
    sale = _Trozo()
    if not getattr(c.windll.crypt32, funcion)(c.byref(entra), None, None, None, None, 1, c.byref(sale)):
        raise OSError("Windows no ha podido con la clave")
    try:
        return c.string_at(sale.datos, sale.largo)
    finally:
        c.windll.kernel32.LocalFree(c.cast(sale.datos, c.c_void_p))


def guardar(fichero, clave):
    fichero.parent.mkdir(parents=True, exist_ok=True)
    fichero.write_bytes(_pasar("CryptProtectData", clave.encode()))


def leer(fichero):
    """La clave, o None si no hay o es de otro ordenador."""
    try:
        return _pasar("CryptUnprotectData", fichero.read_bytes()).decode()
    except (OSError, ValueError):
        return None


def borrar(fichero):
    fichero.unlink(missing_ok=True)
