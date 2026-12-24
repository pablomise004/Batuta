"""Cuántas fotos merece la pena mirar. Buscar manos es casi todo lo que gasta Batuta.

Con una mano manejando el ratón se miran todas. Si no hay ninguna, basta con unas pocas por segundo, y solo
si algo se ha movido: una mano siempre llega de algún sitio. En pausa solo importa el puño que la quita, y
mientras escribes las manos no hacen nada. En cuanto aparece algo que importa, se vuelven a mirar todas.
"""

import numpy as np

TODAS = 0.0
SIN_MANO = 1 / 12  # segundos entre fotos
MUCHO_SIN_MANO = 1 / 8
EN_PAUSA = 1 / 8
ESCRIBIENDO = 1 / 8
SIN_RATON = 1 / 15  # hay mano, pero no mueve nada: solo se dibuja en la isla

SE_ACABA_DE_IR = 3.0  # segundos sin mano en los que aún se miran todas, por si vuelve
SE_HA_IDO = 30.0
POR_SI_ACASO = 1.0  # aunque no se mueva nada, se busca cada tanto
TROZO = 10  # lado de los trozos en los que se mira si algo se ha movido (la imagen llega a 160 × 90)


def cada(sin_mano, pausado=False, puno=False, escribiendo=False, raton=True, mirando=False):
    """Segundos entre una foto y la siguiente. `sin_mano` son los que han pasado desde la última mano."""
    if mirando:  # alguien está viendo la cámara en «Por dentro»
        return TODAS
    if pausado:
        return TODAS if puno else EN_PAUSA
    if escribiendo:
        return ESCRIBIENDO
    if sin_mano < SE_ACABA_DE_IR:
        return TODAS if raton else SIN_RATON
    return SIN_MANO if sin_mano < SE_HA_IDO else MUCHO_SIN_MANO


class Movimiento:
    """Si ha cambiado algo desde la última vez que se buscaron manos sin encontrar ninguna."""

    def __init__(self):
        self._vista, self._t = None, 0.0

    def hay(self, gris, t):
        if self._vista is not None and t - self._t < POR_SI_ACASO and not self._distinta(gris):
            return False
        self._vista, self._t = gris, t
        return True

    def olvidar(self):
        self._vista = None

    def _distinta(self, gris):
        resta = gris - self._vista
        resta = np.abs(resta - np.median(resta))  # fuera los cambios de luz de toda la imagen
        ruido = min(max(5 * np.median(resta), 6.0), 12.0)
        alto, ancho = (v // TROZO * TROZO for v in gris.shape)
        trozos = (resta[:alto, :ancho] > ruido).reshape(alto // TROZO, TROZO, ancho // TROZO, TROZO)
        return bool((trozos.mean((1, 3)) > 0.2).any())
