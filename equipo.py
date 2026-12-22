"""Cómo está el ordenador: batería, red, procesador, memoria, disco y programa de delante. Es lo que enseña el móvil.

Todo sale de funciones de Windows y de memoria: no se guarda nada. De las ventanas solo se dice el programa, nunca el
título, porque para ver la pantalla hay que poner la huella."""

import ctypes
import re
import shutil
import subprocess
import time
from ctypes import wintypes

import colocar
import ordenes

SIN_VENTANA = 0x08000000
WIFI_CADA = 20  # segundos: preguntar por el wifi arranca un programa de Windows
NOMBRES = {"explorer": "Explorador de archivos", "msedge": "Microsoft Edge", "chrome": "Google Chrome", "code": "Visual Studio Code", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint",
           "applicationframehost": "Aplicación de Windows", "windowsterminal": "Terminal"}

nucleo = ctypes.WinDLL("kernel32", use_last_error=True)
energia = ctypes.WinDLL("powrprof")
red = ctypes.WinDLL("iphlpapi")
nucleo.GetTickCount64.restype = ctypes.c_ulonglong


class Corriente(ctypes.Structure):
    _fields_ = [("enchufado", ctypes.c_ubyte), ("aviso", ctypes.c_ubyte), ("nivel", ctypes.c_ubyte), ("ahorro", ctypes.c_ubyte), ("queda", wintypes.DWORD), ("entera", wintypes.DWORD)]


class Bateria(ctypes.Structure):
    _fields_ = [("enchufado", ctypes.c_ubyte), ("hay", ctypes.c_ubyte), ("carga", ctypes.c_ubyte), ("gasta", ctypes.c_ubyte), ("_", ctypes.c_ubyte * 4), ("maximo", wintypes.DWORD),
                ("tiene", wintypes.DWORD), ("ritmo", wintypes.LONG), ("queda", wintypes.DWORD), ("a1", wintypes.DWORD), ("a2", wintypes.DWORD)]


class Memoria(ctypes.Structure):
    _fields_ = [("tam", wintypes.DWORD), ("uso", wintypes.DWORD), ("total", ctypes.c_ulonglong), ("libre", ctypes.c_ulonglong), ("resto", ctypes.c_ulonglong * 5)]


class Tarjeta(ctypes.Structure):  # MIB_IF_ROW2
    _fields_ = [("luid", ctypes.c_ulonglong), ("indice", wintypes.ULONG), ("guid", ctypes.c_ubyte * 16), ("alias", wintypes.WCHAR * 257), ("nombre", wintypes.WCHAR * 257),
                ("l_fisica", wintypes.ULONG), ("fisica", ctypes.c_ubyte * 32), ("fija", ctypes.c_ubyte * 32), ("mtu", wintypes.ULONG), ("tipo", wintypes.ULONG), ("tunel", wintypes.ULONG),
                ("medio", wintypes.ULONG), ("medio_fisico", wintypes.ULONG), ("acceso", wintypes.ULONG), ("sentido", wintypes.ULONG), ("marcas", ctypes.c_ubyte), ("activa", wintypes.ULONG),
                ("admin", wintypes.ULONG), ("conectada", wintypes.ULONG), ("red", ctypes.c_ubyte * 16), ("conexion", wintypes.ULONG), ("v_sube", ctypes.c_ulonglong), ("v_baja", ctypes.c_ulonglong),
                ("entra", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong * 8), ("sale", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong * 8)]


def bateria():
    """{nivel, enchufado, carga, minutos, vatios}, o None si el ordenador no tiene."""
    c, b = Corriente(), Bateria()
    if not nucleo.GetSystemPowerStatus(ctypes.byref(c)) or c.nivel > 100:
        return None
    energia.CallNtPowerInformation(5, None, 0, ctypes.byref(b), ctypes.sizeof(b))
    return leer_bateria(c.nivel, c.enchufado == 1, bool(b.carga), None if c.queda == 0xFFFFFFFF else c.queda, b.tiene, b.maximo, b.ritmo)


def leer_bateria(nivel, enchufado, carga, queda, tiene, maximo, ritmo):
    """`tiene` y `maximo` en mWh, `ritmo` en mW: positivo si carga y negativo si gasta."""
    minutos = None
    if carga and ritmo > 0 and maximo > tiene:
        minutos = (maximo - tiene) / ritmo * 60
    elif not enchufado and queda:
        minutos = queda / 60
    elif not enchufado and ritmo < 0:
        minutos = tiene / -ritmo * 60
    return {"nivel": nivel, "enchufado": enchufado, "carga": carga, "minutos": round(minutos) if minutos and minutos < 48 * 60 else None, "vatios": round(abs(ritmo) / 1000, 1) if 0 < abs(ritmo) < 500_000 else None}


def leer_wifi(texto):
    """De lo que cuenta `netsh wlan show interfaces`, en cualquier idioma: {nombre, senal, banda} o None."""
    nombre = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", texto, re.M)
    if not nombre:
        return None
    senal, banda = re.search(r":\s*(\d{1,3})\s*%", texto), re.search(r":\s*([\d.,]+)\s*GHz", texto)
    return {"nombre": nombre[1][:40], "senal": min(int(senal[1]), 100) if senal else None, "banda": banda[1].replace(",", ".") if banda else None}


class Equipo:
    def __init__(self):
        self._cpu = self._red = None
        self._wifi, self._t_wifi = None, -WIFI_CADA

    def _procesador(self):
        """Lo ocupado que ha estado desde la vez anterior, de 0 a 100."""
        quieto, nucleos, usuario = (wintypes.FILETIME() for _ in range(3))
        nucleo.GetSystemTimes(ctypes.byref(quieto), ctypes.byref(nucleos), ctypes.byref(usuario))
        q, k, u = ((f.dwHighDateTime << 32) + f.dwLowDateTime for f in (quieto, nucleos, usuario))
        antes, self._cpu = self._cpu, (q, k + u)  # el tiempo quieto va dentro del del núcleo
        if antes is None or self._cpu[1] <= antes[1]:
            return None
        return max(0, min(100, round(100 * (1 - (q - antes[0]) / (self._cpu[1] - antes[1])))))

    def _conexion(self):
        """La tarjeta por la que se sale a internet y lo que pasa por ella, en bytes por segundo."""
        indice, t = wintypes.DWORD(), Tarjeta()
        if red.GetBestInterface(0x08080808, ctypes.byref(indice)):  # solo mira la tabla de rutas: no llama a nadie
            self._red = None
            return None
        t.indice = indice.value
        if red.GetIfEntry2(ctypes.byref(t)):
            return None
        ahora = time.monotonic()
        antes, self._red = self._red, (t.indice, ahora, t.entra, t.sale)
        baja = sube = 0
        if antes and antes[0] == t.indice and ahora > antes[1]:
            baja, sube = (max(0, round((x - y) / (ahora - antes[1]))) for x, y in ((t.entra, antes[2]), (t.sale, antes[3])))
        es_wifi = t.tipo == 71
        if es_wifi and ahora - self._t_wifi > WIFI_CADA:
            self._t_wifi = ahora
            try:
                salida = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, timeout=4, creationflags=SIN_VENTANA).stdout
                self._wifi = leer_wifi(salida.decode("utf8", "replace"))
            except (OSError, subprocess.SubprocessError):
                self._wifi = None
        return {"tipo": "wifi" if es_wifi else "cable" if t.tipo == 6 else "otra", **((self._wifi or {}) if es_wifi else {}), "baja": baja, "sube": sube}

    def leer(self):
        """Tarda unos milisegundos, salvo cuando toca preguntar por el wifi."""
        m = Memoria(tam=ctypes.sizeof(Memoria))
        nucleo.GlobalMemoryStatusEx(ctypes.byref(m))
        disco = shutil.disk_usage("C:\\")
        abiertas = [v for v in ordenes.ventanas() if v[2] != "Program Manager" and v[1] != "batuta"]
        delante = colocar.delante()
        programa = next((p for v, p, _ in abiertas if v == delante), None)
        return {
            "bateria": bateria(), "red": self._conexion(), "cpu": self._procesador(),
            "memoria": {"usa": m.total - m.libre, "total": m.total}, "disco": {"usa": disco.total - disco.free, "total": disco.total},
            "encendido": nucleo.GetTickCount64() // 1000, "delante": NOMBRES.get(programa, programa.capitalize()) if programa else None, "ventanas": len(abiertas),
        }
