"""Ajustes internos de la cámara que OpenCV no deja tocar (por DirectShow, con COM).

De fábrica, muchas cámaras bajan de 30 a 7 fotos por segundo cuando creen que falta luz, y el
cursor va a tirones. Quitándoles ese permiso se mantienen a 30, pero la imagen sale oscura: se
compensa subiendo la gamma de la propia cámara.
"""

import ctypes as c
import uuid
from ctypes import wintypes as w

_PRIORIDAD = 19  # KSPROPERTY_CAMERACONTROL_AUTO_EXPOSURE_PRIORITY: 1 = puede bajar los fps
_GAMMA = 5  # VideoProcAmp_Gamma
_A_MANO = 2

_ENUMERADOR = "62BE5D10-60EB-11D0-BD3B-00A0C911CE86"
_I_ENUMERADOR = "29840822-5B84-11D0-BD3B-00A0C911CE86"
_CAMARAS = "860BB310-5D01-11D0-BD3B-00A0C911CE86"
_I_FILTRO = "56A86895-0AD4-11CE-B03A-0020AF0BA770"
_I_CONTROL = "C6E13370-30AC-11D0-A18C-00A0C9118956"  # IAMCameraControl
_I_IMAGEN = "C6E13360-30AC-11D0-A18C-00A0C9118956"  # IAMVideoProcAmp


def _guid(texto):
    return (c.c_ubyte * 16)(*uuid.UUID(texto).bytes_le)


def _llamar(objeto, indice, tipos, *datos):
    """Llama al método número `indice` de un objeto COM. Si falla, lanza OSError."""
    tabla = c.cast(objeto, c.POINTER(c.c_void_p))[0]
    direccion = c.cast(tabla, c.POINTER(c.c_void_p))[indice]
    return c.WINFUNCTYPE(c.HRESULT, c.c_void_p, *tipos)(direccion)(objeto, *datos)


class AjustesCamara:
    """Hay que crearlo, usarlo y cerrarlo desde el mismo hilo."""

    LUZ_MIN, LUZ_MAX = 55, 120  # claridad media buscada, de 0 a 255

    def __init__(self, numero=0):
        self._objetos = []
        self.rapida = False
        # WinDLL y no OleDLL: si OpenCV ya lo inició en este hilo, da un error que no importa
        c.WinDLL("ole32").CoInitializeEx(None, 0)
        try:
            self._abrir(numero)
            self._prioridad = self._rango(self._control, _PRIORIDAD)
            self._gamma = self._rango(self._imagen, _GAMMA)
        except OSError:
            self.cerrar()
            raise
        self._valor_gamma = self._gamma[3]
        self._t = 0.0

    def _abrir(self, numero):
        p = c.c_void_p
        enumerador, camaras, filtro = p(), p(), p()
        c.OleDLL("ole32").CoCreateInstance(
            _guid(_ENUMERADOR), None, 1, _guid(_I_ENUMERADOR), c.byref(enumerador)
        )
        self._objetos.append(enumerador)
        _llamar(enumerador, 3, (p, p, w.DWORD), _guid(_CAMARAS), c.byref(camaras), 0)
        if not camaras:
            raise OSError("No hay cámaras")
        self._objetos.append(camaras)
        for _ in range(numero + 1):
            camara = p()
            _llamar(camaras, 3, (w.ULONG, p, p), 1, c.byref(camara), None)
            if not camara:
                raise OSError("No existe esa cámara")
            self._objetos.append(camara)
        _llamar(camara, 8, (p, p, p, p), None, None, _guid(_I_FILTRO), c.byref(filtro))
        self._objetos.append(filtro)
        self._control, self._imagen = p(), p()
        for iid, destino in ((_I_CONTROL, self._control), (_I_IMAGEN, self._imagen)):
            _llamar(filtro, 0, (p, p), _guid(iid), c.byref(destino))
            self._objetos.append(destino)

    @staticmethod
    def _rango(objeto, propiedad):
        """Mínimo, máximo, paso, valor de fábrica y modos."""
        v = [c.c_long() for _ in range(5)]
        _llamar(objeto, 3, (c.c_long, *[c.c_void_p] * 5), propiedad, *[c.byref(x) for x in v])
        return [x.value for x in v]

    @staticmethod
    def _poner(objeto, propiedad, valor):
        _llamar(objeto, 4, (c.c_long,) * 3, propiedad, int(valor), _A_MANO)

    def poner_rapida(self, si):
        self._poner(self._control, _PRIORIDAD, 0 if si else self._prioridad[3])
        self._valor_gamma = self._gamma[1] if si else self._gamma[3]
        self._poner(self._imagen, _GAMMA, self._valor_gamma)
        self.rapida = si

    def cuidar_luz(self, luz, t):
        """Cada segundo acerca la claridad a su sitio, para que no salga ni negra ni quemada."""
        if not self.rapida or t - self._t < 1:
            return
        self._t = t
        minimo, maximo = self._gamma[:2]
        cambio = (luz < self.LUZ_MIN) - (luz > self.LUZ_MAX)
        nuevo = min(max(self._valor_gamma + cambio * (maximo - minimo) // 10, minimo), maximo)
        if nuevo != self._valor_gamma:
            self._poner(self._imagen, _GAMMA, nuevo)
            self._valor_gamma = nuevo

    def cerrar(self):
        try:
            if self.rapida:
                self.poner_rapida(False)
        finally:
            for objeto in reversed(self._objetos):
                if objeto:
                    _llamar(objeto, 2, ())  # Release
            self._objetos = []
