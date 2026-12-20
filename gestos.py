"""De 21 puntos a un gesto, y de un gesto a una orden de ratón.

Aquí no hay cámara ni ventanas: solo geometría y tiempos, para poder probarlo aparte.
Los puntos llegan ya en espejo y numerados como en MediaPipe:

    0 muñeca · 1-4 pulgar · 5-8 índice · 9-12 corazón · 13-16 anular · 17-20 meñique
"""

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

DEDOS = {
    "pulgar": (1, 2, 3, 4),
    "indice": (5, 6, 7, 8),
    "corazon": (9, 10, 11, 12),
    "anular": (13, 14, 15, 16),
    "menique": (17, 18, 19, 20),
}
_CUATRO = list(DEDOS.values())[1:]

# Qué botón pulsa cada dedo al juntarse con el pulgar. El anular y el meñique hacen lo mismo: se doblan
# casi siempre juntos, y así no hay que acertar con uno de los dos.
BOTONES = {"indice": "izquierdo", "corazon": "derecho", "anular": "rueda", "menique": "rueda"}

# Distancias de pinza, medidas en «palmas» (de la muñeca al nudillo del corazón),
# así dan lo mismo con la mano cerca o lejos de la cámara.
# La distancia a la que cuenta como pinza se ajusta con la «firmeza» (ver Control).
# La cámara ve bien si dos puntas se tocan de lado a lado, pero la profundidad se la inventa: con los
# dedos cerrados de una grabación real decía que el índice estaba 2 cm por delante. Por eso cuenta la mitad.
PINZA_FONDO = 0.5
PINZA_MARGEN = 0.13  # para soltar hay que separarse esto más (evita rebotes)
PINZA_AVISA = 0.50  # el cursor se congela un poco antes, para no fallar al pinchar

# Alcance de un dedo: distancia de la punta a la muñeca entre la del nudillo de en medio
# a la muñeca. En fotos reales, doblado da 0,75 o menos y estirado 1,17 o más.
ESTIRADO = 1.10
RECOGIDO = 0.85
EN_EL_PUNO = 0.78  # en la pinza el índice se dobla casi tanto como en el puño

# Lo recto que está un dedo en sí, mire hacia donde mire: del nudillo a la punta en línea recta,
# entre lo que miden sus huesos. Con una mano real: estirado 0,92 o más, recogido 0,70 o menos.
RECTO = 0.80
SIGUE_RECTO = 0.72  # en pleno scroll los dedos se curvan un poco al bajar, y basta con que siga recto uno…
SIGUE_CURVO = 0.55  # …si el otro no se ha doblado del todo

# El cursor recorre lo que le queda de pantalla mientras la mano recorre lo que le queda de cámara,
# así que los dos llegan al final a la vez. Despacio va por detrás de esa cuenta, para apuntar
# fino, y rápido por delante; aun así el final sigue coincidiendo, porque se rehace a cada paso.
PARTE_LENTA, PARTE_RAPIDA = 0.55, 2.2
# Cámara que se deja sin usar por cada lado. El final tiene que llegar con la mano entera dentro:
# en cuanto se corta la punta del dedo o la muñeca, MediaPipe se inventa dónde están.
MARGEN = {"izquierda": 0.12, "derecha": 0.12, "arriba": 0.08, "abajo": 0.08}
ULTIMO_TRAMO = 0.3  # altos de imagen
RECORRIDO_MINIMO = 1500  # píxeles por alto de imagen: menos, y el cursor parecería pegado
RECORRIDO_MAXIMO = 14000  # más, y no habría quien apuntara
VEL_LENTA, VEL_RAPIDA = 0.12, 0.9  # altos de imagen por segundo
VEL_QUIETA = 0.05  # por debajo de esto es el pulso, no un movimiento
ORILLA = 0.15  # desde qué distancia del borde de la imagen se empieza a avisar
TE_SALES = 0.65  # de 0 a 1, cuándo se dice además con palabras
CERCA, LEJOS = 0.45, 0.08  # tamaños de la palma (en altos de imagen) con los que falla más
DE_CANTO = 0.28  # ancho de la palma entre su largo: de lado, unos dedos tapan a otros
# La ruedecita del volumen: la mano en garra, como agarrándola. Todos los dedos a medio doblar, que es lo que no pasa en
# ningún otro gesto: en ellos siempre hay alguno estirado del todo o metido en la palma. `agarre` dice cuánto se aparta
# de eso: hasta 1 es una garra clara. De 6.400 fotos reales de otros gestos, solo 8 lo parecen, y nunca más de 2 seguidas.
AGARRA = 1.0
SUELTA = 1.2
PALMA_RIGIDA = [0, 1, 5, 9, 13, 17]  # puntos que no se mueven entre sí al doblar los dedos
PALMA_NORMAL = 0.20  # tamaño de la palma (en altos de imagen) a distancia normal


def recorrido(velocidad, pantalla, camara, lejos=1.0):
    """Píxeles que se mueve el cursor por cada alto de imagen que se mueve la mano, en un eje.

    `pantalla` son los píxeles que quedan en ese sentido y `camara` lo que le queda a la mano.
    `lejos` es mayor que 1 si la mano está lejos: se ve moverse menos.
    """
    k = min(max((velocidad - VEL_LENTA) / (VEL_RAPIDA - VEL_LENTA), 0), 1)
    k = k * k * (3 - 2 * k)
    quieta = min(velocidad / VEL_QUIETA, 1) ** 2
    justo = pantalla / max(camara, 0.04) * max(lejos, 1.0)
    # En el último tramo ya no se puede ir por detrás, o no daría tiempo a llegar
    lenta = 1 - (1 - PARTE_LENTA) * min(camara / ULTIMO_TRAMO, 1)
    justo *= lenta + (PARTE_RAPIDA - lenta) * k
    return quieta * min(max(justo, RECORRIDO_MINIMO * lejos), RECORRIDO_MAXIMO)


def _dist(a, b):
    return float(np.linalg.norm(a - b))


def analizar(puntos, ancho, alto, mundo=None):
    """Mide una mano. `puntos` son 21 (x, y, z) normalizados de 0 a 1.

    `mundo` son los mismos puntos en metros: aciertan más con la profundidad, que es lo que
    hace falta cuando los dedos apuntan hacia la cámara.
    """
    p = np.asarray(puntos, dtype=float) * (ancho, alto, ancho)
    palma = max(_dist(p[0], p[9]), 1e-6)

    alcance = {
        dedo: _dist(p[punta], p[0]) / max(_dist(p[medio], p[0]), 1e-6)
        for dedo, (_, medio, _, punta) in DEDOS.items()
    }
    # El pulgar casi siempre está recto: lo que cambia es si se aparta de la palma.
    alcance["pulgar"] = _dist(p[4], p[17]) / palma
    pinzas = {dedo: _dist(p[4] * (1, 1, PINZA_FONDO), p[DEDOS[dedo][3]] * (1, 1, PINZA_FONDO)) / palma for dedo in BOTONES}
    estirado = {dedo: a > ESTIRADO for dedo, a in alcance.items()}
    real = p if mundo is None else np.asarray(mundo, dtype=float)
    recto = {dedo: _recto(real[list(DEDOS[dedo])]) for dedo in ("indice", "corazon", "anular", "menique")}
    # Con los dedos hacia la cámara la palma se ve corta, pero igual de ancha
    tamano = max(palma, 1.45 * _dist(p[5][:2], p[17][:2]))
    doblez = [_dist(real[f], real[0]) / max(_dist(real[m], real[0]), 1e-9) for _, m, _, f in _CUATRO]
    largo = max(_dist(real[0], real[9]), 1e-9)
    puntas = [real[f] for *_, f in _CUATRO]
    agarre = max(
        (1.0 - min(doblez)) / 0.20,  # ninguno recogido
        (max(doblez) - 1.0) / 0.33,  # ni estirado del todo
        (max(doblez) - min(doblez)) / 0.33,  # y parecidos entre sí
        max(_dist(a, b) for a in puntas for b in puntas) / largo / 0.85,  # las puntas, más o menos juntas
        max(_dist(real[4], a) for a in puntas) / largo / 1.0,  # con el pulgar enfrente
        max(pinzas.values()) * palma / tamano / 0.95,
        (max(pinzas.values()) - min(pinzas.values())) * palma / tamano / 0.5,  # uno pegado y los demás lejos es un clic
    )
    huecos = _huecos(puntos)
    bordes = {lado: min(max(1 - hueco / ORILLA, 0.0), 1.0) for lado, hueco in huecos.items()}
    unidad = {"izquierda": ancho / alto, "derecha": ancho / alto}  # todo en altos de imagen

    # Giro de la mano: 0 = dedos hacia arriba, positivo = hacia la derecha
    eje = p[9] - p[0]
    giro = math.degrees(math.atan2(eje[0], -eje[1]))

    return {
        "puntos": puntos,
        "palma": palma / alto,
        # Los nudillos apenas se mueven al juntar los dedos. La punta del índice sí, y si
        # llevara ella el cursor, cada clic lo movería.
        "nudillo": (p[5][:2] + p[9][:2]) / 2 / alto,
        "queda": {lado: max(h * unidad.get(lado, 1) - MARGEN[lado], 0.0) for lado, h in huecos.items()},
        "bordes": bordes,
        "borde": max(bordes, key=bordes.get) if max(bordes.values()) >= TE_SALES else None,
        "ancho": _dist(p[5][:2], p[17][:2]) / max(_dist(p[0][:2], p[9][:2]), 1e-6),
        "alcance": alcance,
        "estirado": estirado,
        "recto": recto,
        # Lo altas que están las puntas de índice y corazón en la imagen: es lo que lleva el scroll, y
        # así cuenta igual mover los dedos que la mano. Vale la que esté más alta, para que doblar uno
        # solo (al volver a apuntar) no cuente como bajar los dos
        "altura": -float(min(p[8, 1], p[12, 1])) / alto,
        "pinzas": pinzas,
        "agarre": agarre,
        # Como la ves tú: x a la derecha, y hacia abajo, z hacia la pantalla
        "marco": real[PALMA_RIGIDA] * (1, 1, -1),
        "giro": giro,
        "postura": _postura(alcance, estirado, pinzas),
        # Los dedos que se salen de la imagen son inventados: con ellos no se empieza ningún clic
        "entera": all(0 < puntos[i][0] < 1 and 0 < puntos[i][1] < 1 for i in (4, 8, 12, 16)),
    }


def girado(antes, ahora):
    """Grados que ha girado la muñeca entre dos `marco`. Positivo: como subir el volumen, en el sentido del reloj.

    Cuenta girar sobre el brazo, como al atornillar, y girar de frente a la cámara: si los dedos apuntan
    a la pantalla son lo mismo, y si apuntan hacia arriba vale cualquiera de las dos.
    """
    a, b = antes - antes.mean(0), ahora - ahora.mean(0)
    u, _, v = np.linalg.svd(a.T @ b)
    m = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
    angulo = math.acos(min(max((np.trace(m) - 1) / 2, -1), 1))
    eje = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]]) / max(2 * math.sin(angulo), 1e-6)
    brazo = antes[2:].mean(0) - antes[0]
    brazo = brazo / max(np.linalg.norm(brazo), 1e-9)
    frente = np.array([0, 0, 1]) - brazo[2] * brazo
    return math.degrees(angulo * float(eje @ (brazo + frente)))


def _recto(huesos):
    largo = sum(_dist(a, b) for a, b in zip(huesos, huesos[1:]))
    return _dist(huesos[0], huesos[-1]) / max(largo, 1e-9)


def _huecos(puntos):
    """Cuánto sitio le queda a la mano por cada lado de la imagen, de 0 a 1."""
    x, y = [q[0] for q in puntos], [q[1] for q in puntos]
    return {
        "izquierda": min(x),
        "derecha": 1 - max(x),
        "arriba": min(y),
        "abajo": 1.08 - max(y),  # la muñeca puede asomar un poco por debajo
    }


def _postura(alcance, estirado, pinzas):
    indice, corazon = estirado["indice"], estirado["corazon"]
    anular, menique = estirado["anular"], estirado["menique"]
    if indice and corazon and anular and menique:
        # Con el pulgar pegado a un dedo es una pinza, por muy estirado que parezca de frente
        return "palma" if min(pinzas.values()) > 0.33 else "libre"
    if indice and corazon and not anular and not menique:
        return "dos"
    if indice and not corazon and not anular:
        return "apuntar"
    cuatro = [alcance[d] for d in ("indice", "corazon", "anular", "menique")]
    if sum(cuatro) / 4 < RECOGIDO - 0.03 and max(cuatro) < 1.0 and alcance["indice"] < 0.92:  # uno puede verse mal
        return "pulgar" if estirado["pulgar"] else "puno"
    return "libre"


def mano_abierta(mano, dedo):
    """Si los demás dedos están estirados: entonces la pinza es a propósito."""
    a = mano["alcance"]
    if dedo == "corazon":  # el índice, y además otro que no sea el que suele acompañarlo
        return a["indice"] > 1.05 and max(a["anular"], a["menique"]) > 1.0
    if dedo != "indice":  # al doblar el anular o el meñique, el otro se va detrás y el corazón un poco
        return a["indice"] > 1.05 and a["corazon"] > 0.92
    return all(a[d] > 1.0 for d in ("corazon", "anular", "menique"))


def sujetos(mano):
    """El pulgar sujetando el anular y el meñique para hacer scroll… o una pinza con los dos doblados."""
    a = mano["alcance"]
    return a["corazon"] > 0.92 and max(a["anular"], a["menique"]) < 0.97


def pinza_posible(mano, dedo):
    """Un dedo metido en el puño roza el pulgar sin querer: eso no cuenta como pinza."""
    if BOTONES[dedo] == "rueda" and sujetos(mano):
        return False
    if mano_abierta(mano, dedo):
        return mano["alcance"][dedo] > 0.6
    return mano["alcance"][dedo] > (EN_EL_PUNO if dedo == "indice" else RECOGIDO)


def parecido(mano, dedo):
    """Lo que parece que se junta con el pulgar: cuanto menos, más. Para elegir entre dedos.

    Cuando unos dedos tapan a otros, las distancias se parecen mucho. Pero el que pincha se
    dobla y los demás no, así que a un dedo recto se le suma distancia.
    """
    recto = min(max((mano["alcance"][dedo] - 1.10) / 0.15, 0.0), 1.0)
    return mano["pinzas"][dedo] + 0.12 * recto


class FiltroSuave:
    """Filtro One Euro: quita el temblor al ir despacio y casi no retrasa al ir rápido."""

    def __init__(self, corte_min=1.5, beta=12.0, corte_vel=1.0):
        self.corte_min, self.beta, self.corte_vel = corte_min, beta, corte_vel
        self.reiniciar()

    def reiniciar(self):
        self.x = self.v = self.t = None

    @staticmethod
    def _alfa(corte, dt):
        r = 2 * math.pi * corte * dt
        return r / (r + 1)

    def __call__(self, valor, t):
        valor = np.asarray(valor, dtype=float)
        if self.t is None or t <= self.t:
            self.x, self.v, self.t = valor, np.zeros_like(valor), t
            return valor
        dt = t - self.t
        a = self._alfa(self.corte_vel, dt)
        self.v = a * (valor - self.x) / dt + (1 - a) * self.v
        a = self._alfa(self.corte_min + self.beta * float(np.linalg.norm(self.v)), dt)
        self.x = a * valor + (1 - a) * self.x
        self.t = t
        return self.x


@dataclass
class Control:
    """Sigue la mano que manda y decide qué haría el ratón.

    El cursor cuenta cuánto se mueve la mano, no dónde está, pero va repartiendo lo que queda
    de pantalla entre lo que queda de cámara: no te quedas sin sitio a medio camino.

    `paso` devuelve una lista de órdenes: ("mover", dx, dy) en píxeles, ("clic", boton),
    ("doble", boton), ("pulsar", boton), ("soltar", boton), ("girar", cantidad),
    ("volumen", cuánto) de -1 a 1, con un tercer dato si es volver a como estaba en ese momento,
    ("rebobinar", t) al sitio donde estaba el cursor en ese momento y ("volver",) al del
    último clic.
    """

    ESPERA_POSTURA = 0.10  # una postura tiene que durar esto para contar
    # La cámara pierde la mano a ratos. Si vuelve antes de esto, se sigue donde se estaba:
    PERDIDA = 0.6  # lo normal
    PERDIDA_ARRASTRANDO = 1.0  # para no dejar caer lo que llevas
    PERDIDA_AL_SALIR = 0.25  # si estaba en la orilla, es que se ha ido
    SIN_VERLA = 0.15  # tras no verla más que esto, lo que se haya movido mientras no cuenta
    QUIETO_TRAS_SOLTAR = 0.6  # tras un clic el cursor espera, por si viene otro…
    MOVER_LA_MANO = 0.035  # …salvo que la mano se desplace esto (en altos de imagen)
    CERRANDO = 0.12  # en palmas, lo que se acerca el pulgar en 0,2 s cuando vas a pinchar
    CASI_DURA = 0.12  # si deja de acercarse este rato, es que no ibas a pinchar
    SEPARAR = 0.12  # arrastrando, lo que hay que separar los dedos para soltar
    CLIC_MINIMO = 0.06  # una pinza más corta que esto es ruido
    # Derecho y rueda: hay que mantener la pinza, para no hacerlos al pasar
    ESPERA_CLARA = 0.08  # con la mano abierta y sin duda de qué dedo es
    ESPERA_OTROS = 0.20  # si no se ve tan claro
    CORTADA = 0.12  # tras salirse un dedo de la imagen, lo que tarda en volver a verse bien
    CALMA = 0.35  # tras scroll, palma o puño, los dedos se cruzan: aún no hay clics
    RUEDA_CORTA = 0.8  # doblar anular y meñique y volver a abrir la mano en menos que esto es un clic
    DE_GOLPE = 0.35  # una pinza hecha a propósito se cierra casi entera en este tiempo
    CIERRE = 0.8  # una pinza de verdad se cierra en menos que esto
    DOBLE_CLIC = 0.95  # dos clics en este tiempo son un doble clic
    DOBLE_CLIC_WINDOWS = 0.45  # Windows solo lo acepta si van más seguidos que esto
    SCROLL_EN_SERIO = 0.4  # hasta aquí, índice y corazón pueden ir camino de una pinza
    PARPADEO = 0.35  # si el scroll se corta menos que esto, sigue donde iba
    SIN_VOLVER = 3.0  # segundos sin mano para dejar de decir por dónde se ha salido: es que ya no la usas
    CASO_GARRA = 0.4  # cuánto cuenta cada foto nueva para saber si agarra la ruedecita
    ESPERA_AGARRE = 0.1  # la ruedecita se agarra cuando dura esto, y se suelta con el doble
    GIRO_MINIMO = 9.0  # grados: al agarrar la mano se tuerce un poco, y eso no es girar
    POR_GRADO = 0.011  # de 0 a 100 en unos 100 grados: lo que da la muñeca de una vez sin forzarla
    GIRO_IMPOSIBLE = 45.0  # entre dos fotos seguidas: la cámara ha visto mal la mano
    ESPERA_PAUSA = 0.7  # puño mantenido para pausar o seguir

    sensibilidad: float = 1.0
    sensibilidad_scroll: float = 1.0
    como_el_movil: bool = False  # la página sigue a los dedos: al subirlos, avanza hacia abajo
    firmeza: float = 0.6  # 0 = basta con acercar los dedos, 1 = hay que apretarlos
    espera_arrastre: float = 0.8  # segundos de pinza mantenida antes de poder arrastrar
    # Píxeles que le quedan al cursor por cada lado. Lo pone el motor en cada fotograma.
    pantalla: dict = field(
        default_factory=lambda: {"izquierda": 960.0, "derecha": 960.0, "arriba": 540.0, "abajo": 540.0}
    )
    pausado: bool = False
    postura: str = "libre"
    pinza: str | None = None
    congelado: bool = False
    armado: bool = False  # ya ha pasado la espera: si mueves la mano, arrastras
    arrastrando: bool = False
    doble: bool = False
    hecho: bool = False  # el clic derecho o de rueda de esta pinza ya se ha dado
    borde: str | None = None
    bordes: dict = field(default_factory=dict)
    palma: float = PALMA_NORMAL
    de_canto: bool = False
    origen_scroll: float | None = None
    velocidad_scroll: float = 0.0
    altura: float = 0.0  # la de los dedos, en palmas: lo que mira el scroll
    palanca: float = 0.0  # de -1 a 1, dónde están los dedos respecto al centro del scroll
    filtro: FiltroSuave = field(default_factory=FiltroSuave)
    filtro_giro: FiltroSuave = field(default_factory=lambda: FiltroSuave(corte_min=1.2, beta=0.04))
    filtro_dedos: FiltroSuave = field(default_factory=lambda: FiltroSuave(corte_min=2.0, beta=3.0))

    perilla: bool = False  # tienes agarrada la ruedecita del volumen

    _t_agarre: float | None = None  # desde cuándo están los dedos juntos, o separados si la tenías
    _garra: float = 3.0  # `agarre` suavizado: una foto mala no hace empezar de cero
    _marco: np.ndarray | None = None  # cómo estaba la mano la última vez que se apuntó
    _girado: float = 0.0  # grados hasta ese momento, desde que la agarraste
    _crudo: float = 0.0  # grados desde ese momento, sin suavizar
    _total: float = 0.0
    _puesto: float | None = None  # de esos grados, los que ya han ido al volumen. None: aún no giras
    _girando: deque = field(default_factory=lambda: deque(maxlen=60))  # lo último que ha ido al volumen, y cuándo
    _candidata: str = "libre"
    _desde: float = 0.0
    _cuenta: int = 0
    _otro: int = 0
    _metido: int = 0  # fotogramas seguidos con el dedo de la pinza recogido
    _t_abierta: float = -10.0
    _t_dudosa: float | None = None  # desde cuándo puede ser un clic de rueda o un scroll
    _claro: int = 0  # fotogramas en los que no había duda de qué dedo pinchaba
    _minimo: float = 0.0  # lo más juntos que han estado los dedos en esta pinza
    _espera_otros: float = ESPERA_OTROS
    _sueltos: int = 0
    _t_dos: float = 0.0
    _t_scroll: float = -10.0
    _tope: float = 0.0
    _t_asiento: float = 0.0
    _t_tope: float = 0.0  # la última vez que los dedos seguían alejándose
    _rectos: float = 1.0  # lo rectos que suelen estar los dos dedos
    _pico: float = 0.0  # lo más lejos que llegaron antes de volver
    _sentido: int = 0  # hacia dónde desliza, en el de los dedos: 1 arriba, -1 abajo, 0 parado
    _frenado: int = 0  # hacia dónde deslizaba, mientras los dedos vuelven
    _palma_scroll: float = PALMA_NORMAL  # se fija al empezar: si no, el scroll se movería con ella
    _quietos: tuple = (0.0, 0.0)  # última altura de los dedos, y desde cuándo no se apartan de ella
    _dedo_cuenta: str | None = None
    _distancias: deque = field(default_factory=lambda: deque(maxlen=40))
    _t: float = 0.0
    _t_pinza: float = 0.0
    _t_clic: float = -10.0
    _t_soltar: float = -10.0
    _t_vista: float = -10.0
    _t_calma: float = -10.0
    _t_cortada: float = -10.0
    _tras_palma: bool = False
    _t_puno: float | None = None
    _puno_usado: bool = False
    _t_casi: float | None = None
    _t_antes: float | None = None
    _punto: np.ndarray | None = None
    _palma: float | None = None
    _ancla: np.ndarray | None = None
    _lado: str | None = None
    _orilla: str | None = None  # lado de la cámara en el que está la mano, falte pantalla o no
    _hay_mano: bool = False

    @property
    def pinza_entra(self):
        return 0.34 - 0.18 * self.firmeza

    @property
    def pinza_sale(self):
        return self.pinza_entra + PINZA_MARGEN

    def paso(self, mano, t, lado=None):
        ordenes = []
        dt = min(t - self._t_antes, 0.1) if self._t_antes is not None else 0.033
        self._t_antes = self._t = t

        if mano is None:
            if t - self._t_vista > self.espera_perdida:
                ordenes += self.soltar_todo()
                if t - self._t_vista > self.SIN_VOLVER:
                    self._orilla = None
                self.borde = self._orilla
                self.bordes = {self.borde: 1.0} if self.borde else {}
            return ordenes
        if self._lado is not None and lado != self._lado:  # es otra mano: se empieza de cero
            ordenes += self.soltar_todo()
        if self._hay_mano:
            self._recuperar(mano, t - self._t_vista)
        self._t_vista, self._lado, self._hay_mano = t, lado, True
        self._orilla, self.palma = mano["borde"], mano["palma"]
        # Acercarse al final de la cámara solo importa si al cursor le falta pantalla por ese lado
        # y solo al mover: con la mano abierta se está volviendo al centro
        mueve = self.postura == "apuntar" or self.pinza is not None
        self.bordes = {l: v * min(self.pantalla[l] / 300, 1) * mueve for l, v in mano["bordes"].items()}
        mayor = max(self.bordes, key=self.bordes.get)
        self.borde = mayor if self.bordes[mayor] >= TE_SALES else None
        self.de_canto = mano["ancho"] < (DE_CANTO * 1.5 if self.de_canto else DE_CANTO)

        self._actualizar_postura(mano, t)
        ordenes += self._actualizar_pausa(mano, t)
        if self.pausado:
            return ordenes
        agarrando = self._actualizar_perilla(mano, t)
        if agarrando is not None:
            self.congelado, self._punto, self.origen_scroll, self.velocidad_scroll = True, None, None, 0.0
            self.filtro.reiniciar()
            return ordenes + agarrando
        ordenes += self._actualizar_pinza(mano, t)
        ordenes += self._actualizar_cursor(mano, t, dt)
        ordenes += self._actualizar_scroll(mano, t, dt)
        return ordenes

    @property
    def vista(self):
        """Cuándo se vio la mano por última vez."""
        return self._t_vista

    @property
    def garra(self):
        """Lo abierta que está la mano: por debajo de 1 agarra la ruedecita."""
        return self._garra

    @property
    def con_mano(self):
        return self._hay_mano

    @property
    def espera_perdida(self):
        """Cuánto se espera a que vuelva la mano antes de soltarlo todo."""
        if self.armado:
            return self.PERDIDA_ARRASTRANDO
        return self.PERDIDA_AL_SALIR if self._orilla else self.PERDIDA

    @property
    def ocupada(self):
        """Si la mano está haciendo algo. Mientras, otra mano no puede quitarle el sitio."""
        if not self._hay_mano:
            return False
        if self.pausado:
            return self._t_puno is not None
        return bool(self.pinza) or self.perilla or self.postura in ("apuntar", "dos") or self._t_puno is not None

    def _recuperar(self, mano, hueco):
        """La mano ha vuelto tras `hueco` segundos sin verla: ese rato es como si no hubiera pasado."""
        if hueco <= self.SIN_VERLA:
            return
        self._t_pinza += hueco
        self._t_asiento += hueco
        if self._t_puno is not None:
            self._t_puno += hueco
        # El cursor sigue desde donde está, sin saltar lo que la mano se haya movido mientras
        self._punto = self._marco = None
        self.filtro.reiniciar()
        if self._ancla is not None:
            self._ancla = mano["nudillo"]

    def soltar_todo(self):
        """Deja el ratón libre. Se llama al perder la mano, al pausar, al apagar y al cerrar.

        La pausa no se quita: si has pausado, sigue así aunque la mano se vaya y vuelva.
        """
        ordenes = [("soltar", "izquierdo")] if self.armado else []
        self.pinza = self._ancla = self.origen_scroll = self._lado = self._t_casi = None
        self.congelado = self.armado = self.arrastrando = self.doble = self.hecho = False
        self._hay_mano = self._puno_usado = False
        self._t_puno = self._t_agarre = self._marco = None
        self._garra = 3.0
        self.perilla = False
        self.velocidad_scroll = 0.0
        self.postura = self._candidata = "libre"
        self._cuenta = self._otro = self._sueltos = 0
        self._t_scroll = -10.0
        self._distancias.clear()
        self._punto = self._palma = None
        self.filtro.reiniciar()
        return ordenes

    @property
    def gesto(self):
        if self.perilla:
            return "perilla"
        if self.pinza:
            return "arrastrar" if self.armado else "pinza_" + self.pinza
        return self.postura

    @property
    def espera(self):
        """De 0 a 1, cuánto llevas de lo que se consigue manteniendo el gesto, o lo rápido del scroll."""
        if self._t_puno is not None and not self._puno_usado:
            return min((self._t - self._t_puno) / self.ESPERA_PAUSA, 1.0)
        if self.origen_scroll is not None:
            return abs(self.velocidad_scroll) / self.SCROLL_MAXIMO
        if self.pinza == "indice":
            return min((self._t - self._t_pinza) / self.espera_arrastre, 1.0)
        if self.pinza:
            return min((self._t - self._t_pinza) / self._espera_otros, 1.0)
        return 0.0

    @property
    def situacion(self):
        """En una palabra, qué pasa con el cursor. None: se mueve con normalidad."""
        if self._t_puno is not None and not self._puno_usado:
            return "reanudando" if self.pausado else "pausando"
        if self.pausado:  # da igual dónde esté la mano: en pausa no hace falta verla
            return "pausado" if self.postura == "puno" else "sigue_pausado"
        if not self._hay_mano:
            return "fuera" if self.borde else "sin_mano"
        if self._puno_usado:
            return "reanudado"
        if self.perilla:
            return "volumen"
        if self.pinza == "indice":
            if self.armado:
                return "arrastrando" if self.arrastrando else "armado"
            return "doble" if self.doble else "esperando"
        if self.pinza:
            return BOTONES[self.pinza] if self.hecho else "casi_" + BOTONES[self.pinza]
        if self.postura == "dos":
            return "scroll"
        if self.postura == "apuntar":
            if self.borde:
                return "borde"
            if self.palma > CERCA or self.palma < LEJOS:
                return "cerca" if self.palma > CERCA else "lejos"
            return "canto" if self.de_canto else None
        return self.postura if self.postura == "palma" else "libre"

    def _actualizar_postura(self, mano, t):
        nueva, alcance, pinzas = mano["postura"], mano["alcance"], mano["pinzas"]
        indice, corazon = alcance["indice"], alcance["corazon"]
        # Al mover la mano el índice se tuerce un poco: mientras sea el más estirado, se sigue
        if self.postura == "apuntar" and nueva == "libre":
            if indice > 0.92 and indice > corazon + 0.05:
                nueva = "apuntar"
        # Dentro del puño los dedos se tapan y alguno parece que sale: sigue siendo un puño
        if self.postura == "puno" and nueva == "libre":
            cuatro = sorted(alcance[d] for d in BOTONES)
            if cuatro[2] < RECOGIDO and cuatro[3] < 1.08:
                nueva = "puno"
        # Scroll: cuenta que los dos dedos estén rectos, apunten hacia donde apunten, porque
        # al moverlos arriba y abajo su distancia a la muñeca cambia
        recto = mano["recto"]
        dos, otros = min(recto["indice"], recto["corazon"]), max(recto["anular"], recto["menique"])
        if self.postura == "dos":
            # Si uno se dobla y el otro no, es que se vuelve a apuntar
            uno = abs(indice - corazon) > 0.25 and min(recto["indice"], recto["corazon"]) < RECTO
            if nueva != "palma" and not uno and dos > SIGUE_CURVO and max(recto["indice"], recto["corazon"]) > SIGUE_RECTO:
                nueva = "dos"
        # No se entra con el pulgar pegado a un dedo: eso es ir a hacer clic
        elif nueva == "dos" and (dos < RECTO or min(pinzas["indice"], pinzas["corazon"]) < 0.40):
            nueva = "libre" if recto["corazon"] > RECTO else "apuntar"
        elif nueva in ("libre", "apuntar") and dos > 0.88 and otros < 0.70 and min(pinzas[d] for d in BOTONES) > 0.40:
            nueva = "dos"  # los dos apuntando hacia la pantalla
        if nueva != self._candidata:
            self._candidata, self._desde = nueva, t
        if t - self._desde >= self.ESPERA_POSTURA:
            self.postura = self._candidata
        if self.postura != "dos":
            self._t_dos = t
        scroll = t - self._t_dos > self.SCROLL_EN_SERIO or self.velocidad_scroll != 0
        if self.postura in ("palma", "puno") or (self.postura == "dos" and scroll):
            self._t_calma = t
            self._tras_palma = self.postura == "palma"

    def _actualizar_pausa(self, mano, t):
        """Puño mantenido: apaga todo. Hay que abrir la mano antes de poder repetirlo."""
        # Solo con la mano más o menos derecha, para que no salte al escribir en el teclado
        if self.pinza or self.perilla or self.postura == "dos" or mano["postura"] != "puno" or abs(mano["giro"]) > 60:
            if self.postura != "puno":
                self._t_puno, self._puno_usado = None, False
            return []
        if self._t_puno is None:
            self._t_puno = t
        if self._puno_usado or t - self._t_puno < self.ESPERA_PAUSA:
            return []
        self.pausado = not self.pausado
        ordenes = self.soltar_todo()
        self._hay_mano = self._puno_usado = True
        self.postura = self._candidata = "puno"
        self._t_puno, self._t_calma = t, t
        return ordenes

    def _actualizar_perilla(self, mano, t):
        """La mano en garra agarra una ruedecita, y girar la muñeca mueve el volumen.

        Devuelve None si no la está agarrando ni a punto: entonces siguen los demás gestos.
        """
        if self.armado:  # llevas algo arrastrando: no se suelta por esto
            return None
        self._garra += (min(mano["agarre"], 3.0) - self._garra) * self.CASO_GARRA
        junta = self._garra < (SUELTA if self.perilla else AGARRA)
        if junta == self.perilla:
            self._t_agarre = None
        elif self._t_agarre is None:
            self._t_agarre = t
        if self._t_agarre is not None and t - self._t_agarre >= self.ESPERA_AGARRE * (1 + self.perilla):
            # Al abrir la mano la muñeca se tuerce un poco o vuelve a su sitio: eso último no iba al volumen
            sobra = sum(v for cuando, v in self._girando if t - cuando < 0.45)
            antes = sum([v for cuando, v in self._girando if t - cuando >= 0.45][-12:])
            self.perilla, self._t_agarre = junta, None
            self._girando.clear()
            if not junta and sobra and (abs(sobra) < 0.12 or sobra * antes < 0):
                return [("volumen", -sobra, t - 0.45)]
            self._marco, self._total, self._puesto = None, 0.0, None
        if junta and self.pinza:  # al juntarlos todos, alguno ha llegado antes: no era un clic
            self.pinza, self.doble, self.hecho = None, False, False
        if not self.perilla:
            if not junta:
                return None
            self._distancias.clear()
            return []
        self._t_calma, self._tras_palma = t, False  # al soltarla los dedos se cruzan: aún no hay clics
        if self._t_agarre is not None or mano["agarre"] > max(self._garra, AGARRA):  # ¿la está soltando? Si sigue, lo girado mientras sí cuenta
            return []
        if self._marco is None:
            self._marco, self._girado, self._crudo = mano["marco"], self._total, 0.0
            self.filtro_giro.reiniciar()
            self.filtro_giro(0.0, t)
            return []
        crudo = girado(self._marco, mano["marco"])
        if abs(crudo - self._crudo) > self.GIRO_IMPOSIBLE:
            self._marco = None
            return []
        self._crudo = crudo
        self._total = self._girado + float(self.filtro_giro(crudo, t))
        if abs(crudo) > 60:  # se vuelve a apuntar antes de que dar la vuelta por un lado o por otro sea lo mismo
            self._marco = None
        if self._puesto is None:
            if abs(self._total) < self.GIRO_MINIMO:
                return []
            self._puesto = math.copysign(self.GIRO_MINIMO, self._total)
        cambio = self._total - self._puesto
        if abs(cambio) < 0.8:  # el pulso
            return []
        self._puesto = self._total
        self._girando.append((t, cambio * self.POR_GRADO))
        return [("volumen", cambio * self.POR_GRADO)]

    def _actualizar_pinza(self, mano, t):
        distancias = dict(mano["pinzas"])
        if not pinza_posible(mano, "indice"):
            distancias["indice"] = 2.0  # metido en el puño cuenta como lejos, aunque roce el pulgar
        self._distancias.append((t, distancias))
        if self.pinza:
            return self._seguir_pinza(mano, t)

        if self._rueda_al_abrir(mano, t):
            return [("clic", "rueda")]
        posibles = [d for d in BOTONES if pinza_posible(mano, d)]
        dedo = min(posibles, key=lambda d: parecido(mano, d), default=None)
        if not mano["entera"]:
            self._t_cortada = t
        calma = t - self._t_calma < self.CALMA
        if calma and dedo and self._tras_palma:
            calma = not mano_abierta(mano, dedo)  # de mano abierta a pinza se puede ir directo
        if t - self._t_cortada < self.CORTADA:
            calma = True
        if dedo is None or calma or mano["pinzas"][dedo] > self._tope_de_entrada(dedo, t):
            self._cuenta, self._dedo_cuenta = 0, None
            return []
        # Una pinza es un movimiento: el pulgar descansando junto a un dedo no cuenta
        recientes = [(cuando, d[dedo]) for cuando, d in self._distancias if t - cuando < self.CIERRE]
        separados = max(distancia for _, distancia in recientes)
        # Al apuntar, el corazón doblado suele descansar junto al pulgar: con la mano cerrada se pide más
        if separados < self.pinza_entra + (0.12 if dedo == "indice" or mano_abierta(mano, dedo) else 0.28):
            return []
        empezo = max(cuando for cuando, distancia in recientes if distancia > separados * 0.85)
        self._cuenta = self._cuenta + 1 if dedo == self._dedo_cuenta else 1
        self._dedo_cuenta = dedo
        if self._cuenta < 2:  # dos fotogramas seguidos, por si es ruido
            return []
        self._cuenta = self._otro = self._sueltos = self._claro = 0
        self._t_dudosa = None
        self.pinza, self._t_pinza, self.hecho, self._minimo = dedo, t, False, mano["pinzas"][dedo]
        self.doble = dedo == "indice" and t - self._t_clic < self.DOBLE_CLIC
        # El cursor vuelve a donde estaba cuando los dedos empezaron a cerrarse
        return [("volver",)] if self.doble else [("rebobinar", empezo)]

    def _rueda_al_abrir(self, mano, t):
        """Clic de rueda doblando a la vez el anular y el meñique, que es como sale solo.

        Se ve igual que empezar un scroll, así que se decide al final: si la mano se vuelve a abrir
        enseguida, era un clic.
        """
        abierta = max(mano["alcance"]["anular"], mano["alcance"]["menique"]) > ESTIRADO
        if abierta and mano["postura"] == "palma":
            era = self._t_dudosa is not None and 0.1 < t - self._t_dudosa < self.RUEDA_CORTA
            self._t_abierta, self._t_dudosa = t, None
            return era
        if self.velocidad_scroll or self.postura == "apuntar":
            self._t_dudosa = None
        elif self._t_dudosa is None and sujetos(mano) and t - self._t_abierta < 0.4:
            if min(mano["pinzas"]["anular"], mano["pinzas"]["menique"]) < self.pinza_sale:
                self._t_dudosa = t
        return False

    def _tope_de_entrada(self, dedo, t):
        """Desde qué distancia cuenta como pinza. Más lejos si los dedos se acaban de cerrar de golpe.

        Con la mano girada, dos dedos que se tocan se ven algo separados, tanto como el pulgar descansando
        junto al índice. Lo que los distingue es el movimiento.
        """
        antes = max((d[dedo] for cuando, d in self._distancias if t - cuando < self.DE_GOLPE and d[dedo] < 2), default=0.0)
        ahora = self._distancias[-1][1][dedo]
        return self.pinza_entra + min(max(antes - ahora - 0.15, 0.0) * 0.35, 0.13)

    def _seguir_pinza(self, mano, t):
        self._corregir_dedo(mano, t)
        dedo, duracion = self.pinza, t - self._t_pinza
        # Iba a cerrar el puño o a cambiar de gesto, y el pulgar ha rozado un dedo por el camino
        self._metido = 0 if pinza_posible(mano, dedo) else self._metido + 1
        if self._metido >= 3 and not self.armado and not self.hecho:
            self._t_dudosa = self._t_pinza if BOTONES[dedo] == "rueda" else None
            self.pinza, self.doble, self._metido = None, False, 0
            self._distancias.clear()
            return []
        self._minimo = min(self._minimo, mano["pinzas"][dedo])
        if self.armado:
            return self._seguir_arrastre(mano, t)
        sale = max(self.pinza_sale, self._minimo + 0.17)
        # Con los dedos tapados la medida salta. Cuanto más claro es que se han separado, menos se espera
        distancia = mano["pinzas"][dedo]
        self._sueltos = self._sueltos + (2 if distancia >= sale + 0.10 else 1) if distancia >= sale else 0
        if self._sueltos < 4 and distancia < sale + 0.25:
            if dedo == "indice":
                if duracion >= self.espera_arrastre:
                    # El botón no se pulsa hasta aquí: un clic normal nunca puede seleccionar nada
                    self.armado, self._ancla = True, mano["nudillo"]
                    return [("pulsar", "izquierdo")]
            elif not self.hecho:
                clara = mano_abierta(mano, dedo) and self._sin_duda(mano, dedo)
                self._espera_otros = self.ESPERA_CLARA if clara else self.ESPERA_OTROS
                if duracion >= self._espera_otros:
                    self.hecho = True
                    return [("clic", BOTONES[dedo])]
            return []

        doble = self.doble
        self._cerrar_pinza(mano, t)
        if dedo != "indice" or duracion < self.CLIC_MINIMO:
            return []
        if not doble:
            self._t_clic = t
            return [("clic", "izquierdo")]
        # Con la mano cuesta hacer dos clics tan seguidos como pide Windows: si van más
        # despacio, se mandan los dos juntos.
        rapido = t - self._t_clic < self.DOBLE_CLIC_WINDOWS
        self._t_clic = -10.0  # el siguiente será un clic nuevo
        return [("clic" if rapido else "doble", "izquierdo")]

    def _cerrar_pinza(self, mano, t):
        self.pinza = None
        self.armado = self.arrastrando = self.doble = self.hecho = False
        self._t_soltar, self._ancla = t, mano["nudillo"]

    def _seguir_arrastre(self, mano, t):
        """Suelta cuando los dedos se separan de como los llevabas, no al pasar de una distancia fija.

        Tras soltar, el pulgar suele quedarse muy cerca del índice. Pero si lo que pasa es que un dedo
        tapa a otro, la medida también salta: entonces otro dedo parece de pronto más cerca, y se espera más.
        """
        distancia = mano["pinzas"]["indice"]
        agarre = sorted(d["indice"] for cuando, d in self._distancias if 0.15 < t - cuando < 0.9 and d["indice"] < 2)
        llevaba = min(agarre[len(agarre) // 2] if agarre else self._minimo, self.pinza_entra + 0.07)
        separa = distancia - llevaba
        tapado = min(mano["pinzas"][d] for d in BOTONES if d != "indice") < distancia
        self._sueltos = self._sueltos + (1 if tapado else 4) if separa > self.SEPARAR else 0
        if self._sueltos < 8 and separa < 0.45:
            return []
        self._cerrar_pinza(mano, t)
        self._t_clic = -10.0
        return [("soltar", "izquierdo")]

    @staticmethod
    def _sin_duda(mano, dedo):
        """Si ningún dedo de otro botón está casi igual de cerca del pulgar."""
        return all(parecido(mano, d) > parecido(mano, dedo) + 0.08 for d in BOTONES if BOTONES[d] != BOTONES[dedo])

    def _corregir_dedo(self, mano, t):
        """Al empezar la pinza unos dedos tapan a otros. Si luego se ve claro que era otro, se cambia."""
        if self.armado or self.hecho:
            return
        otro = min((d for d in BOTONES if pinza_posible(mano, d)), key=lambda d: parecido(mano, d), default=self.pinza)
        claro = parecido(mano, otro) < parecido(mano, self.pinza) - 0.08
        self._otro = self._otro + 1 if claro and mano["pinzas"][otro] < self.pinza_sale else 0
        # Si el primero ya se ha separado no hay duda: hay que cambiar antes de que cuente como clic
        soltado = mano["pinzas"][self.pinza] >= self.pinza_sale
        if self._sin_duda(mano, self.pinza) and not soltado:
            self._claro += 1
        if self._claro >= 2 and soltado:
            return  # se ha visto bien cuál era: los que quedan cerca del pulgar son los que descansan
        if self._otro >= (1 if soltado and t - self._t_pinza < self.ESPERA_OTROS else 3):
            self.pinza, self._otro, self.doble, self._minimo = otro, 0, False, mano["pinzas"][otro]
            self._t_pinza = max(self._t_pinza, t - self.ESPERA_OTROS / 2)

    def _a_punto_de_pinchar(self, mano, t):
        """El pulgar se está acercando deprisa a un dedo: se para el cursor, para no fallar el clic.

        Que esté cerca no basta: al apuntar, el pulgar suele descansar junto al índice.
        """
        for d in BOTONES:
            ahora = mano["pinzas"][d]
            if ahora < PINZA_AVISA and pinza_posible(mano, d):
                if any(t - cuando < 0.2 and antes[d] - ahora > self.CERRANDO for cuando, antes in self._distancias if antes[d] < 2):
                    self._t_casi = t
        return self._t_casi is not None and t - self._t_casi < self.CASI_DURA

    def _actualizar_cursor(self, mano, t, dt):
        casi = self._a_punto_de_pinchar(mano, t)
        if self.postura != "apuntar" and not self.pinza and not casi:
            self.congelado, self._punto = True, None
            self.filtro.reiniciar()
            return []

        antes, self._punto = self._punto, self.filtro(mano["nudillo"], t)
        # Más lejos de la cámara la mano se ve moverse menos: se compensa con su tamaño
        self._palma = self._palma or mano["palma"]
        self._palma += (mano["palma"] - self._palma) * min(dt, 1)

        if self.armado and not self.arrastrando:
            self.arrastrando = _dist(mano["nudillo"], self._ancla) > self.MOVER_LA_MANO

        tras_clic = (
            self._ancla is not None
            and t - self._t_soltar < self.QUIETO_TRAS_SOLTAR
            and _dist(mano["nudillo"], self._ancla) < self.MOVER_LA_MANO
        )
        if not self.pinza and not tras_clic:
            self._ancla = None
        self.congelado = bool((casi or self.pinza or tras_clic) and not self.arrastrando)
        if self.congelado or antes is None or dt <= 0:
            return []
        lejos = min(max(PALMA_NORMAL / self._palma, 0.6), 1.8)
        paso = self._punto - antes
        velocidad = float(np.linalg.norm(paso)) * lejos / dt
        movido = []
        for v, lados in zip(paso, (("izquierda", "derecha"), ("arriba", "abajo"))):
            lado = lados[int(v > 0)]
            px = recorrido(velocidad, self.pantalla[lado], mano["queda"][lado], lejos)
            movido.append(float(v) * px * self.sensibilidad)
        return [("mover", *movido)]

    SCROLL_MAXIMO = 25.0  # líneas de rueda por segundo, dejando los dedos lejos
    SCROLL_DE_GOLPE = 60.0  # y mientras se mueven
    # Todo en palmas. Con solo los dedos se recorre algo más de una; con la mano, lo que quieras.
    # Al deslizar a propósito los dedos van a entre 3 y 20 palmas por segundo; al volver a su postura, a una o dos
    SIN_QUERER = 0.7  # más despacio que esto no desliza: el centro se va con la mano…
    AL_VOLVER = 1.5  # …y volviendo, menos que esto
    ARRANCA = 0.16  # lo que hay que sacarle al centro para empezar
    POR_PALMA = 3.5  # líneas que avanza la página con cada palma que se mueven los dedos
    AGUANTA = 0.2  # segundos sin volver, tras moverlos, para que siga deslizando sola
    CERCA_DEL_CENTRO = 0.4  # un movimiento corto avanza lo que se mueve y ya está: no sigue solo
    LEJOS_DEL_CENTRO = 1.3  # donde ya va lo más rápido que puede
    AFLOJA = 0.06  # al volver esto hacia atrás deja de seguir sola…
    RETROCESO = 0.18  # …y con esto ya ha parado. Menos puede ser el rebote de los dedos al llegar
    CANSANCIO = 0.25  # palmas por segundo: manteniéndola, la mano se cae un poco, y eso no es volver
    DE_LARGO = 0.35  # al volver hay que pasarse esto de donde empezaste para ir en el otro sentido
    DOBLARSE = 0.07  # si de pronto están menos rectos que esto, caen porque se cierra la mano
    ASIENTO = 0.15  # segundos en los que el centro sigue a los dedos, mientras los colocas
    QUIETOS = 0.08  # moverse menos que esto es estar quietos…
    ESPERA_CENTRO = 0.3  # …y si paras de volver, el centro pasa a estar ahí

    def _actualizar_scroll(self, mano, t, dt):
        """Mover los dedos de golpe desliza la página con ellos, hacia arriba o hacia abajo, o al revés.

        Si los dejas ahí sigue sola, más rápido cuanto más lejos. Al volver se para en el acto, y volver no
        desliza en el otro sentido: la mano vuelve despacio y casi siempre se pasa de donde estaba. Da igual
        mover solo los dedos o la mano entera.
        """
        self.altura = mano["altura"] / self._palma_scroll
        if self.postura != "dos" or self.pinza:
            # Si solo ha sido un parpadeo, al volver sigue con el mismo centro
            if self.origen_scroll is not None and t - self._t_scroll > self.PARPADEO:
                self.origen_scroll = None
            self.velocidad_scroll = 0.0
            return []
        self._t_scroll = t
        if self._candidata != "dos":  # los dedos se están doblando para hacer otra cosa
            self.velocidad_scroll = 0.0
            return []
        if self.origen_scroll is None:
            self._t_asiento = t
            self._palma_scroll = mano["palma"]
            self.filtro_dedos.reiniciar()
        y = self.altura = float(self.filtro_dedos(mano["altura"] / self._palma_scroll, t))
        rectos = (mano["recto"]["indice"] + mano["recto"]["corazon"]) / 2
        # Mientras colocas los dedos aún se mueven: eso no es subir ni bajar
        if t - self._t_asiento < self.ASIENTO:
            self._sentido = self._frenado = 0
            self.origen_scroll = self._tope = y
            self._quietos = (y, t)
            self._rectos = rectos
            self.palanca = self.velocidad_scroll = 0.0
            return []
        self._rectos += (rectos - self._rectos) * min(dt / 0.4, 1)
        if self._rectos - rectos > self.DOBLARSE and y < self._tope:
            if not self._sentido:
                self._tope = self.origen_scroll = y
            self.velocidad_scroll = 0.0
            return []
        if abs(y - self._quietos[0]) > self.QUIETOS:
            self._quietos = (y, t)

        avance = 0.0  # palmas que la página acompaña a los dedos
        if not self._sentido:
            avance = self._arrancar(y, t, dt)
        else:
            avance = (y - self._tope) * self._sentido
            if avance > 0:
                if avance > self.SIN_QUERER * dt:
                    self._t_tope = t
                self._tope = y
            elif -avance > self.RETROCESO:
                self._pico = self._tope
                self._frenado, self._sentido, self._tope, self._quietos = self._sentido, 0, y, (y, t)
            else:
                self._tope -= self._sentido * min(self.CANSANCIO * dt, -avance)
            avance = max(avance, 0.0) * self._sentido
        self.palanca = min(max((y - self.origen_scroll) / self.LEJOS_DEL_CENTRO, -1.0), 1.0)

        v = avance * self.POR_PALMA / max(dt, 1e-3)
        v = math.copysign(min(abs(v), self.SCROLL_DE_GOLPE), v)
        aguanta = t - self._t_tope - self.AGUANTA
        if self._sentido and aguanta > 0:
            lejos = abs(self._tope - self.origen_scroll) - self.CERCA_DEL_CENTRO
            lejos = min(max(lejos / (self.LEJOS_DEL_CENTRO - self.CERCA_DEL_CENTRO), 0.0), 1.0)
            vuelve = min(abs(y - self._tope) / self.AFLOJA, 1.0)
            v += self._sentido * self.SCROLL_MAXIMO * lejos * min(aguanta / 0.25 + 0.2, 1.0) * (1 - vuelve)
        if abs(v) < 0.2:  # la cola del suavizado
            v = 0.0
        self.velocidad_scroll = v * self.sensibilidad_scroll * (-1 if self.como_el_movil else 1)
        return [("girar", self.velocidad_scroll * dt)] if v else []

    def _arrancar(self, y, t, dt):
        """Parado: mira si los dedos salen de golpe. Devuelve lo que ya han avanzado, en palmas."""
        if self._frenado and t - self._quietos[1] > self.ESPERA_CENTRO:
            self._frenado, self.origen_scroll, self._tope = 0, y, y  # ya ha vuelto: este es el centro nuevo
        d = y - self._tope  # parado, `_tope` persigue a los dedos sin correr más de lo que se corre sin querer
        volviendo = self._frenado and (y - self.origen_scroll) * self._frenado > -self.DE_LARGO
        if volviendo and d * self._frenado < 0:
            self._tope, d = y, 0.0
        if abs(d) < self.ARRANCA:
            corre = self.AL_VOLVER if self._frenado else self.SIN_QUERER
            self._tope += math.copysign(min(corre * dt, abs(d)), d)
            if not self._frenado:
                self.origen_scroll = self._tope
            return 0.0
        # Si ha dado la vuelta de un tirón, empezó arriba del todo: hasta ahí, volver será solo volver
        al_reves = self._frenado and d * self._frenado < 0
        self.origen_scroll, self._tope = self._pico if al_reves else self._tope, y
        self._sentido, self._frenado, self._t_tope = int(math.copysign(1, d)), 0, t
        return d


class Turno:
    """Qué mano manda cuando la cámara ve más de una.

    Manda la que ya mandaba. Si se pierde un momento se la espera, y al volver se la reconoce
    por dónde estaba y por si es la izquierda o la derecha. Solo pierde el sitio si está sin
    hacer nada y otra apunta un rato, o si no vuelve.

    Con `solo` puesto, la otra mano no cuenta. A oscuras, una de cada cincuenta fotos dice la mano que no es
    (hasta diez seguidas), así que una foto suelta ni da el sitio ni lo quita.
    """

    PIDE = 0.4  # segundos apuntando para quitarle el sitio a una mano parada
    SEGURA = 0.1  # segundos siendo la buena para darle el sitio
    OTRA = 0.8  # segundos pareciendo la otra para quitárselo

    def __init__(self, solo=None):
        self.solo = solo  # "derecha", "izquierda" o None: cualquiera
        self._t_buena = self._t_otra = None
        self.numero = 0  # cambia cada vez que manda otra mano
        self.relevo = False  # en este fotograma, una mano le ha quitado el sitio a otra
        self._sitio = None
        self._lado, self._palma, self._t, self._desde = None, 0.0, 0.0, None

    def _lejos(self, mano):
        """Distancia a donde estaba la que manda. El doble si parece la contraria."""
        distancia = _dist(mano["medida"]["nudillo"], self._sitio)
        return distancia * (1 if mano["lado"] == self._lado else 2)

    @staticmethod
    def _pide(mano, pausado):
        m = mano["medida"]
        if pausado:
            return m["postura"] == "puno" and abs(m["giro"]) < 60
        return m["postura"] in ("apuntar", "dos")

    def elegir(self, manos, t, control):
        """La mano que manda, o None si no hay o si se la está esperando."""
        self.relevo = False
        if self._sitio is not None:
            sin_verla = t - self._t
            mia = min(manos, key=self._lejos, default=None)
            tope = 1.2 * max(self._palma, 0.1) + 1.5 * min(sin_verla, 0.4)
            if mia is not None and self._lejos(mia) <= tope and not self._es_la_otra(mia, t, control):
                rival = next((m for m in manos if m is not mia and self._vale(m) and self._pide(m, control.pausado)), None)
                if rival is None or control.ocupada:
                    self._desde = None
                elif self._desde is None:
                    self._desde = t
                elif t - self._desde >= self.PIDE:
                    self.relevo = True
                    return self._dar(rival, t)
                return self._apuntar(mia, t)
            if sin_verla <= control.espera_perdida:
                return None
            self._sitio = None
        manos = [m for m in manos if self._vale(m)]
        if not manos:
            self._t_buena = None
            return None
        if self._t_buena is None:
            self._t_buena = t
        if self.solo and t - self._t_buena < self.SEGURA:
            return None
        return self._dar(max(manos, key=lambda m: (self._pide(m, control.pausado), m["lado"] == "derecha")), t)

    def _vale(self, mano):
        return self.solo in (None, mano["lado"])

    def dudosa(self, t):
        """La que manda lleva ya unas cuantas fotos pareciendo la otra."""
        return self._t_otra is not None and t - self._t_otra > self.OTRA / 2

    def _es_la_otra(self, mano, t, control):
        """La que manda lleva un rato pareciendo la que no es: se le dio el sitio por error."""
        if self._vale(mano) or control.armado or control.perilla:  # girada, a veces parece la contraria
            self._t_otra = None
        elif self._t_otra is None:
            self._t_otra = t
        return self._t_otra is not None and t - self._t_otra >= self.OTRA

    def _dar(self, mano, t):
        self.numero += 1
        self._t_buena = self._t_otra = None
        self._desde, self._lado = None, mano["lado"]
        return self._apuntar(mano, t)

    def _apuntar(self, mano, t):
        self._sitio, self._palma, self._t = mano["medida"]["nudillo"], mano["medida"]["palma"], t
        return mano
