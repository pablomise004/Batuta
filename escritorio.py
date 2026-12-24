"""Lo que las carpetas del escritorio necesitan de Windows y su ventana no puede hacer. La llama isla/carpetas.js.

Se arranca, contesta y se va. Recibe por la entrada un JSON, y contesta un JSON por línea:

    {"pegar": 1234}                   deja esa ventana en el escritorio: detrás de todas, y a la vista con Win+D
    {"traer": 1234}                   la pone por encima de todo, sin quitarte el teclado
    {"iconos": [["C:\\\\a.lnk", "a.png"]]}  dibuja el icono de cada cosa, en grande. Los va contestando según salen
    {"programas": true}               los del menú Inicio: [[nombre, identificador]]
"""

import ctypes
import json
import os
import struct
import sys
import zlib
from ctypes import wintypes

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

PIDE, SALE = 256, 128  # píxeles
P = ctypes.c_void_p


FONDO, ENCIMA = 1, -1


def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.FindWindowW.restype = u.SetWindowLongPtrW.restype = P
    u.SetWindowLongPtrW.argtypes = (P, ctypes.c_int, P)
    u.SetWindowPos.argtypes = (P, P, *[ctypes.c_int] * 4, wintypes.UINT)
    return u


def poner(ventana, donde):
    return bool(_user32().SetWindowPos(ventana, P(donde), 0, 0, 0, 0, 0x13))  # sin moverla ni activarla


def pegar(ventana):
    """Con el escritorio de dueño, Windows la mantiene siempre justo encima de él: sube y baja con él."""
    u = _user32()
    escritorio = u.FindWindowW("Progman", None)
    if not escritorio:
        return False
    u.SetWindowLongPtrW(ventana, -8, escritorio)
    return poner(ventana, FONDO)


class _Mapa(ctypes.Structure):  # BITMAP
    _fields_ = [("tipo", wintypes.LONG), ("ancho", wintypes.LONG), ("alto", wintypes.LONG), ("paso", wintypes.LONG), ("planos", wintypes.WORD), ("bits", wintypes.WORD), ("datos", P)]


class _Cabecera(ctypes.Structure):  # BITMAPINFOHEADER
    _fields_ = [("tam", wintypes.DWORD), ("ancho", wintypes.LONG), ("alto", wintypes.LONG), ("planos", wintypes.WORD), ("bits", wintypes.WORD), ("resto", wintypes.DWORD * 6)]


def _pixeles(sitio):
    """El icono de algo (una ruta o `shell:AppsFolder\\...`) en BGRA, con la transparencia ya multiplicada."""
    import numpy as np

    guid = (ctypes.c_ubyte * 16).from_buffer_copy(bytes.fromhex("798bc1bc16ba2f4480c48a59c30c463b"))  # IShellItemImageFactory
    fabrica, mapa = P(), wintypes.HBITMAP()
    crear = ctypes.OleDLL("shell32").SHCreateItemFromParsingName
    crear.argtypes = (wintypes.LPCWSTR, P, P, P)
    crear(sitio, None, guid, ctypes.byref(fabrica))
    tabla = ctypes.cast(ctypes.cast(fabrica, ctypes.POINTER(P))[0], ctypes.POINTER(P))
    try:
        ctypes.WINFUNCTYPE(ctypes.HRESULT, P, wintypes.SIZE, ctypes.c_int, P)(tabla[3])(fabrica, wintypes.SIZE(PIDE, PIDE), 0, ctypes.byref(mapa))
    finally:
        ctypes.WINFUNCTYPE(wintypes.ULONG, P)(tabla[2])(fabrica)
    g, u = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    g.GetObjectW.argtypes, g.DeleteObject.argtypes = (P, ctypes.c_int, P), (P,)
    g.GetDIBits.argtypes = (P, P, wintypes.UINT, wintypes.UINT, P, P, wintypes.UINT)
    u.GetDC.restype, u.GetDC.argtypes, u.ReleaseDC.argtypes = P, (P,), (P, P)
    m = _Mapa()
    g.GetObjectW(mapa, ctypes.sizeof(m), ctypes.byref(m))
    cabecera, dc = _Cabecera(40, m.ancho, -m.alto, 1, 32), u.GetDC(None)
    datos = np.empty((m.alto, m.ancho, 4), np.uint8)
    g.GetDIBits(dc, mapa, 0, m.alto, datos.ctypes.data, ctypes.byref(cabecera), 0)
    u.ReleaseDC(None, dc)
    g.DeleteObject(mapa)
    return datos


def _encajar(p):
    """Sin el margen vacío (hay iconos pequeños en medio de un cuadro grande), en `SALE` píxeles y como los quiere un PNG."""
    import numpy as np

    p = p.astype(np.float32)
    if p[..., 3].max() == 0:  # los hay antiguos, sin transparencia
        p[..., 3] = 255
    lleno = p[..., 3] > 12
    # A los iconos pequeños Windows les pone un marco alrededor: si dentro hay algo chico y suelto, sobra el marco
    dentro = np.zeros_like(lleno)
    dentro[6:-6, 6:-6] = lleno[6:-6, 6:-6]
    if dentro.any() and max(np.ptp(np.flatnonzero(dentro.any(eje))) for eje in (0, 1)) < PIDE * 0.5:
        lleno = dentro
    filas, columnas = (np.flatnonzero(lleno.any(eje)) for eje in (1, 0))
    p = p[filas[0] : filas[-1] + 1, columnas[0] : columnas[-1] + 1]
    lado = max(p.shape[:2])
    cuadro = np.zeros((lado, lado, 4), np.float32)
    y, x = ((lado - v) // 2 for v in p.shape[:2])
    cuadro[y : y + p.shape[0], x : x + p.shape[1]] = p

    def reducir(a):  # promediando lo que cae en cada píxel, primero a lo alto y luego a lo ancho
        bordes = np.linspace(0, lado, SALE + 1)
        suma = np.concatenate([np.zeros((1, *a.shape[1:]), np.float32), np.cumsum(a, 0)])
        entero = np.minimum(bordes.astype(int), lado - 1)
        hasta = suma[entero] + (bordes - entero)[:, None, None] * a[entero]
        return np.diff(hasta, axis=0) * SALE / lado

    chico = reducir(reducir(cuadro).transpose(1, 0, 2)).transpose(1, 0, 2)
    alfa = chico[..., 3:]
    color = np.divide(chico[..., 2::-1] * 255, alfa, out=np.zeros_like(chico[..., :3]), where=alfa > 0.5)
    return np.concatenate([color, alfa], 2).clip(0, 255).round().astype(np.uint8)


def _png(p):
    alto, ancho = p.shape[:2]
    trozo = lambda tipo, d: struct.pack(">I", len(d)) + tipo + d + struct.pack(">I", zlib.crc32(tipo + d))
    lineas = b"".join(b"\0" + linea.tobytes() for linea in p)
    return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0)) + trozo(b"IDAT", zlib.compress(lineas, 6)) + trozo(b"IEND", b"")


def _donde_esta(sitio):
    """Los accesos a juegos y páginas (.url) dicen en qué fichero está su icono, y Windows a veces ni lo mira."""
    if sitio.lower().endswith(".url"):
        with open(sitio, encoding="mbcs", errors="replace") as f:
            for linea in f:
                clave, _, valor = linea.strip().partition("=")
                if clave.lower() == "iconfile" and valor:
                    if not os.path.isfile(valor):
                        raise OSError("El juego ya no está instalado")  # Windows pondría una hoja en blanco
                    return valor
    return sitio


def iconos(pares):
    ctypes.WinDLL("ole32").CoInitializeEx(None, 2)
    for sitio, destino in pares:
        try:
            png = _png(_encajar(_pixeles(_donde_esta(sitio))))
            with open(destino, "wb") as f:
                f.write(png)
            yield destino
        except (OSError, IndexError, ValueError):
            pass  # sin icono: se dibuja su inicial


def programas():
    from ordenes import Ordenes

    return sorted(Ordenes.del_menu().items(), key=lambda p: p[0].lower())


def main():
    pide = json.loads(sys.stdin.buffer.read())
    contestar = lambda sale: print(json.dumps(sale), flush=True)
    if "pegar" in pide:
        contestar({"pegada": pegar(int(pide["pegar"]))})
    if "traer" in pide:
        contestar({"traida": poner(int(pide["traer"]), ENCIMA)})
    if pide.get("programas"):
        contestar({"programas": programas()})
    for destino in iconos(pide.get("iconos", ())):
        contestar({"icono": destino})


if __name__ == "__main__":
    main()
