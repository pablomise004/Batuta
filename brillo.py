"""El brillo de las pantallas: la del portátil por WMI y los monitores por DDC/CI, que es como lo cambian sus botones.

No todos los monitores dejan: algunos traen el DDC/CI apagado en su menú, y por HDMI a veces no llega. Lo que no deja
se salta, y si no deja ninguna, se dice.
"""

import ctypes
import subprocess
from ctypes import wintypes as w

SIN_VENTANA = subprocess.CREATE_NO_WINDOW


class _Fisico(ctypes.Structure):
    _fields_ = [("mango", w.HANDLE), ("nombre", w.WCHAR * 128)]


def _monitores():
    """Los monitores físicos que dejan tocar el brillo, como [(mango, mínimo, máximo, ahora)]. Hay que soltarlos."""
    user32, dxva2 = ctypes.WinDLL("user32"), ctypes.WinDLL("dxva2")
    pantallas = []
    Llamada = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    user32.EnumDisplayMonitors(None, None, Llamada(lambda m, *_: pantallas.append(m) or True), 0)
    salida = []
    for pantalla in pantallas:
        cuantos = w.DWORD()
        if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(pantalla, ctypes.byref(cuantos)) or not cuantos.value:
            continue
        fisicos = (_Fisico * cuantos.value)()
        if not dxva2.GetPhysicalMonitorsFromHMONITOR(pantalla, cuantos, fisicos):
            continue
        for f in fisicos:
            minimo, ahora, maximo = w.DWORD(), w.DWORD(), w.DWORD()
            if dxva2.GetMonitorBrightness(f.mango, ctypes.byref(minimo), ctypes.byref(ahora), ctypes.byref(maximo)) and maximo.value > minimo.value:
                salida.append((f.mango, minimo.value, maximo.value, ahora.value))
            else:
                dxva2.DestroyPhysicalMonitor(f.mango)
    return salida


def _soltar(monitores):
    dxva2 = ctypes.WinDLL("dxva2")
    for mango, *_ in monitores:
        dxva2.DestroyPhysicalMonitor(mango)


def _wmi(orden):
    try:
        hecho = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", orden],
            capture_output=True, text=True, timeout=8, creationflags=SIN_VENTANA,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    return hecho.stdout.strip() if hecho.returncode == 0 else None


def leer():
    """El brillo de 0 a 100, o None si ninguna pantalla deja verlo."""
    monitores = _monitores()
    try:
        if monitores:
            _, minimo, maximo, ahora = monitores[0]
            return round((ahora - minimo) * 100 / (maximo - minimo))
    finally:
        _soltar(monitores)
    texto = _wmi("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1).CurrentBrightness")
    return int(texto) if texto and texto.isdigit() else None


def poner(nivel):
    """Pone todas las pantallas que se dejan a `nivel` (0 a 100). Devuelve en cuántas lo ha hecho."""
    nivel = min(max(int(nivel), 0), 100)
    hechas = 0
    monitores = _monitores()
    try:
        dxva2 = ctypes.WinDLL("dxva2")
        for mango, minimo, maximo, _ in monitores:
            hechas += bool(dxva2.SetMonitorBrightness(mango, round(minimo + (maximo - minimo) * nivel / 100)))
    finally:
        _soltar(monitores)
    portatil = _wmi(
        f"$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; "
        f"$m | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={nivel}}} | Out-Null; $m.Count"
    )
    if portatil is not None:
        hechas += max(1, int(portatil)) if portatil.isdigit() else 1
    return hechas
