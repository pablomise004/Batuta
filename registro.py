"""El diario de Batuta: lo que falla, con su hora, y lo que gasta. No sale de este ordenador.

`sucesos.txt` lo escriben a medias la ventana (isla/sucesos.js) y el motor: cuándo se abre, por qué se cierra y
qué ha fallado. Lo que suelta el programa entero va a `registro.txt`. Se ve en «Por dentro».
"""

import ctypes
import faulthandler
import logging
import os
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

ULTIMOS = 40  # sucesos que se enseñan
TIRON = 0.25  # segundos sin mover el cursor que ya se notan
_fichero = None


def empezar(datos):
    """Desde aquí, cualquier error deja rastro. También las caídas de golpe, que no pasan por Python."""
    global _fichero
    _fichero = Path(datos) / "sucesos.txt"
    faulthandler.enable()
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.WARNING)

    def anota(tipo, valor, rastro, donde):
        if issubclass(tipo, (KeyboardInterrupt, SystemExit)):
            return
        logging.error("Error en %s", donde, exc_info=(tipo, valor, rastro))
        suceso(f"Error en {donde}: {tipo.__name__}: {valor}", "fallo")

    sys.excepthook = lambda tipo, valor, rastro: anota(tipo, valor, rastro, "el motor")
    threading.excepthook = lambda e: anota(e.exc_type, e.exc_value, e.exc_traceback, e.thread.name if e.thread else "un hilo")


def suceso(texto, tipo="nota"):
    if _fichero is None:
        return  # en las pruebas
    try:
        with open(_fichero, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{tipo}\t{' '.join(str(texto).split())}\n")
    except OSError:
        pass


def ultimos():
    """Lo más nuevo primero: [{cuando, tipo, texto}]"""
    try:
        lineas = _fichero.read_text(encoding="utf-8", errors="replace").splitlines()[-ULTIMOS:]
    except (OSError, AttributeError):
        return []
    partes = [l.split("\t", 2) for l in reversed(lineas)]
    return [dict(zip(("cuando", "tipo", "texto"), p)) for p in partes if len(p) == 3]


# ── Lo que gasta ──

_nucleo = ctypes.WinDLL("kernel32", use_last_error=True)
_nucleo.OpenProcess.restype = _nucleo.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_nucleo.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_nucleo.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
_nucleo.CloseHandle.argtypes = (wintypes.HANDLE,)
_nucleo.GetProcessTimes.argtypes = (wintypes.HANDLE, *[ctypes.c_void_p] * 4)
_memoria = ctypes.WinDLL("psapi").GetProcessMemoryInfo
_memoria.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD)


class _Proceso(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [("tam", wintypes.DWORD), ("_u", wintypes.DWORD), ("pid", wintypes.DWORD), ("_h", ctypes.c_size_t), ("_m", wintypes.DWORD),
                ("hilos", wintypes.DWORD), ("padre", wintypes.DWORD), ("_p", wintypes.LONG), ("_f", wintypes.DWORD), ("nombre", wintypes.WCHAR * 260)]


class _Memoria(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS_EX
    _fields_ = [("tam", wintypes.DWORD), ("_f", wintypes.DWORD), *[(f"_{i}", ctypes.c_size_t) for i in range(8)], ("suya", ctypes.c_size_t)]


def _procesos():
    foto = _nucleo.CreateToolhelp32Snapshot(2, 0)
    p, todos = _Proceso(), {}
    p.tam = ctypes.sizeof(p)
    sigue = _nucleo.Process32FirstW(wintypes.HANDLE(foto), ctypes.byref(p))
    while sigue:
        todos[p.pid] = (p.padre, p.nombre.lower())
        sigue = _nucleo.Process32NextW(wintypes.HANDLE(foto), ctypes.byref(p))
    _nucleo.CloseHandle(foto)
    return todos


def _gastado(pid):
    """Segundos de procesador y bytes de memoria que lleva un proceso."""
    h = _nucleo.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    tiempos, m = [ctypes.c_ulonglong() for _ in range(4)], _Memoria()
    m.tam = ctypes.sizeof(m)
    bien = _nucleo.GetProcessTimes(h, *map(ctypes.byref, tiempos)) and _memoria(h, ctypes.byref(m), m.tam)
    _nucleo.CloseHandle(h)
    return ((tiempos[2].value + tiempos[3].value) / 1e7, m.suya) if bien else None


PARTES = {"batuta.exe": "ventana", "electron.exe": "ventana", "python.exe": "motor", "musica.exe": "musica", "oido.exe": "oido"}


class Gasto:
    """Procesador (en % de todo el ordenador, como el Administrador de tareas) y memoria de cada parte de Batuta."""

    def __init__(self):
        self._antes, self._t = {}, 0.0
        self._suyos, self._vez = [], 0

    @staticmethod
    def _buscar():
        todos, raiz = _procesos(), os.getpid()
        while (padre := todos.get(todos[raiz][0])) and padre[1] in PARTES:  # la ventana es la que arranca el motor
            raiz = todos[raiz][0]
        suyos = [raiz]
        for pid in suyos:
            suyos += [p for p, (padre, _) in todos.items() if padre == pid and p not in suyos]
        return [(p, PARTES[todos[p][1]]) for p in suyos if todos[p][1] in PARTES]

    def medir(self):
        if self._vez % 5 == 0:  # mirar qué procesos hay es lo que más cuesta, y casi nunca cambian
            self._suyos = self._buscar()
        self._vez += 1
        ahora = time.perf_counter()
        partes, antes, lapso = {}, self._antes, ahora - self._t
        self._antes, self._t = {}, ahora
        for pid, parte in self._suyos:
            dato = _gastado(pid)
            if dato is None:
                continue
            self._antes[pid] = dato[0]
            p = partes.setdefault(parte, {"cpu": 0.0, "memoria": 0})
            p["memoria"] += dato[1]
            if pid in antes and lapso > 0:
                p["cpu"] += 100 * (dato[0] - antes[pid]) / lapso / (os.cpu_count() or 1)
        for p in partes.values():
            p["cpu"] = round(max(p["cpu"], 0.0), 2)
        return partes


class Sesion:
    """Una sesión de cámara, para contar al acabar cómo ha ido: es lo que hace falta saber cuando «va a tirones»."""

    def __init__(self):
        self._t0 = time.perf_counter()
        self._cpu0 = time.process_time()
        self._antes = None
        self.fotos = self.tirones = 0
        self.peor = 0.0

    def foto(self, t, ahora, con_mano):
        """`t`: cuándo se hizo la foto. `ahora`: cuándo se ha acabado con ella. Solo cuentan las seguidas, con mano."""
        self.fotos += 1
        if con_mano and self._antes is not None:
            hueco = max(ahora - self._antes, ahora - t)
            if hueco > TIRON:
                self.tirones += 1
                self.peor = max(self.peor, hueco)
        self._antes = ahora if con_mano else None

    def resumen(self):
        dura = max(time.perf_counter() - self._t0, 1e-6)
        dato = _gastado(os.getpid())
        texto = f"Cámara encendida {dura / 60:.0f} min: {self.fotos / dura:.0f} fotos/s de media"
        texto += f", {self.tirones} tirones (el peor, {self.peor * 1000:.0f} ms)" if self.tirones else ", sin tirones"
        texto += f", procesador {100 * (time.process_time() - self._cpu0) / dura / (os.cpu_count() or 1):.1f} %"
        return texto + (f", memoria {dato[1] / 2**20:.0f} MB" if dato else "")
