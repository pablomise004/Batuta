"""Cámara → MediaPipe → gestos → ratón. Corre en su propio hilo."""

import json
import logging
import os
import threading
import time
from collections import deque
from pathlib import Path

os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")  # abre más rápido

import cv2
import numpy as np

import registro
import ritmo
from ajustes_camara import AjustesCamara
from aviso import Aviso, explicar
from cara import Cara
from contacto import Contacto
from gestos import BOTONES, Control, Turno, analizar
from puntero import Puntero
from raton import Raton, f8_pulsada, tecleando
from volumen import Volumen, VolumenDePrueba

MODELO = Path(__file__).parent / "modelos" / "hand_landmarker.task"
MODELO_CONTACTO = MODELO.with_name("contacto.npz")
ANCHO_VISOR = 960
ANCHO_ISLA = 384  # el doble de lo que ocupa en la ventana flotante
JUNTO_AL_CURSOR = {"esperando", "doble", "armado", "arrastrando", "derecho", "rueda", "casi_derecho", "casi_rueda"}
ESCRIBIENDO = 0.8  # segundos tras la última tecla en los que las manos no hacen nada

cv2.setNumThreads(2)  # con más va casi igual y calienta el doble


class Camara:
    """Lee sin parar y guarda solo la última imagen, para no ir nunca con retraso."""

    def __init__(self, indice):
        # Media Foundation: con DirectShow esta cámara llegó a tardar 40 s en abrirse
        self.cap = cv2.VideoCapture(indice, cv2.CAP_MSMF)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.cap.set(cv2.CAP_PROP_FPS, 30)
        if not self.cap.isOpened():
            raise RuntimeError("No se puede abrir la cámara. ¿La está usando otro programa?")
        try:
            self._ajustes = AjustesCamara(indice)
        except OSError:
            self._ajustes = None  # esta cámara no lo admite: funciona igual, con sus fps
        self.cada = 0.0  # segundos entre fotos: las que sobran ni se convierten
        self._nueva = threading.Condition()
        self._imagen, self._t, self._viva = None, 0.0, True
        self._hilo = threading.Thread(target=self._leer, daemon=True, name="la cámara")
        self._hilo.start()

    def _leer(self):
        fallos, anterior = 0, None
        while self._viva and fallos < 30:
            ok = self.cap.grab()
            if ok and time.perf_counter() - self._t < self.cada:
                fallos = 0
                continue
            imagen = self.cap.retrieve()[1] if ok else None
            if imagen is None:
                fallos += 1
                time.sleep(0.03)
                continue
            fallos = 0
            # Con poca luz la cámara hace unas 8 fotos por segundo y Windows las repite
            # hasta 30. Las copias no aportan nada: solo cuentan las imágenes nuevas.
            muestra = imagen[::8, ::8]
            if anterior is not None and np.array_equal(muestra, anterior):
                continue
            anterior = muestra.copy()
            with self._nueva:
                self._imagen, self._t = imagen, time.perf_counter()
                self._nueva.notify()
        with self._nueva:
            self._viva = False
            self._nueva.notify()

    def siguiente(self):
        with self._nueva:
            self._nueva.wait_for(lambda: self._imagen is not None or not self._viva, timeout=3)
            if self._imagen is None:
                raise RuntimeError("La cámara no envía imagen. ¿Tiene la tapa puesta o está en uso?")
            imagen, self._imagen = self._imagen, None
            return imagen, self._t

    def cuidar(self, rapida, luz, t):
        if self._ajustes is None:
            return
        try:
            if self._ajustes.rapida != rapida:
                self._ajustes.poner_rapida(rapida)
            self._ajustes.cuidar_luz(luz, t)
        except OSError:
            self._ajustes = None

    def cerrar(self):
        self._viva = False
        self._hilo.join(timeout=2)
        if self._ajustes is not None:
            try:
                self._ajustes.cerrar()
            except OSError:
                pass  # la han desenchufado: no hay nada que devolver a su sitio
        self.cap.release()


class Fotos:
    """Sustituto de la cámara para pruebas: enseña las fotos de una carpeta."""

    def __init__(self, carpeta):
        self.fotos = [cv2.imread(str(f)) for f in sorted(Path(carpeta).glob("*.jpg"))]
        if not self.fotos:
            raise RuntimeError(f"No hay fotos .jpg en {carpeta}")
        self.n, self.cada = 0, 0.0

    def siguiente(self):
        time.sleep(max(1 / 30, self.cada))
        self.n += 1
        if self.n < 30:  # un segundo sin nadie: una mano tiene que llegar de algún sitio
            return np.full((720, 1280, 3), 40, np.uint8), time.perf_counter()
        foto = self.fotos[self.n // 90 % len(self.fotos)]
        alto, ancho = foto.shape[:2]
        escala = min(1280 / ancho, 720 / alto)
        foto = cv2.resize(foto, None, fx=escala, fy=escala)
        dy, dx = 720 - foto.shape[0], 1280 - foto.shape[1]
        foto = cv2.copyMakeBorder(
            foto, dy // 2, dy - dy // 2, dx // 2, dx - dx // 2, cv2.BORDER_CONSTANT, value=(40, 40, 40)
        )
        return foto, time.perf_counter()

    def cuidar(self, rapida, luz, t):
        pass

    def cerrar(self):
        pass


class Buscador:
    """MediaPipe buscando una mano o dos, sin soltar la que tiene al pasar de una cosa a la otra.

    Con una tarda la mitad, pero cambiar obliga a empezar de cero, y a oscuras eso puede costar varios
    segundos. Así que el de antes sigue de guardia hasta que el nuevo encuentra la mano. Los dos se guardan
    hasta apagar la cámara: crearlos cuesta como tres fotos, y se notaba un tirón.
    """

    GUARDIA = 0.5  # segundos sin ver nada tras los que el de antes ya no sirve

    def __init__(self):
        self.dos = None
        self._hechos = {}
        self._actual = self._guardia = None
        self._marca, self._t = 0, 0.0

    def cambiar(self, dos, t):
        if dos == self.dos:
            return
        self._guardia, cuantas = self._actual, 2 if dos else 1
        if cuantas not in self._hechos:
            self._hechos[cuantas] = self._crear(cuantas)
        self._actual = self._hechos[cuantas]
        self.dos, self._t = dos, t

    def buscar(self, imagen, t, completa=None):
        """`completa` es lo que mira el de antes, si al nuevo se le ha tapado algo."""
        self._marca = max(self._marca + 1, int(t * 1000))
        visto = self._mirar(self._actual, imagen)
        if self._guardia is None:
            return visto
        if visto.hand_landmarks:
            self._guardia = None
            return visto
        visto = self._mirar(self._guardia, imagen if completa is None else completa)
        if visto.hand_landmarks:
            self._t = t
        elif t - self._t > self.GUARDIA:
            self._guardia = None
        return visto

    def _mirar(self, detector, imagen):
        import mediapipe as mp  # pesa, y con la cámara apagada no hace falta

        # A la mitad y promediando: MediaPipe la encoge sin promediar, y a oscuras el grano no le deja ver la mano
        alto, ancho = imagen.shape[:2]
        imagen = cv2.resize(imagen, (ancho // 2, alto // 2), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB)
        return detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), self._marca)

    def cerrar(self):
        for detector in self._hechos.values():
            detector.close()
        self._hechos = {}
        self._actual = self._guardia = self.dos = None

    @staticmethod
    def _crear(manos):
        from mediapipe.tasks.python import BaseOptions, vision

        opciones = vision.HandLandmarkerOptions(
            # Se pasa el contenido y no la ruta: MediaPipe falla con algunas rutas de Windows
            base_options=BaseOptions(model_asset_buffer=MODELO.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=manos,
            min_hand_detection_confidence=0.4,
            min_hand_presence_confidence=0.6,  # con 0,5 se ve algo más a oscuras, pero con el doble de clics falsos
            min_tracking_confidence=0.6,
        )
        return vision.HandLandmarker.create_from_options(opciones)


class Prueba:
    """Lo que Batuta ha entendido durante la prueba guiada. Con esto cuenta la página los aciertos y lo que sobra."""

    def __init__(self):
        self.sucesos = deque(maxlen=30)
        self.girado = 0.0  # líneas de scroll, sumadas: hacia arriba, positivas
        self._n = 0

    def apuntar(self, orden):
        if orden[0] == "girar":
            self.girado += orden[1]
        elif orden[0] in ("clic", "doble", "pulsar", "soltar"):
            self._n += 1
            self.sucesos.append({"n": self._n, "que": orden[0], "boton": orden[1]})


class Motor(threading.Thread):
    def __init__(self, al_publicar, camara=0, fotos=None, grabadora=None):
        super().__init__(daemon=True, name="las manos")
        self._al_publicar = al_publicar
        self._indice, self._fotos = camara, fotos
        self.grabadora = grabadora
        self._encendida = threading.Event()
        self._ultimo = {"camara": "apagada", "raton": False}  # lo último contado, sin la imagen
        self._raton_activo = False
        # Buscar una sola mano tarda la mitad, así que la otra solo se busca cuando la que manda
        # no está haciendo nada o se ha perdido
        self._buscar_dos = True
        self._t_ocupada = 0.0
        self._cajas = []  # dónde estaban las manos en el fotograma anterior
        self._t_tecla = self._t_volumen = -10.0
        self._relevo = (0.0, None)  # hasta cuándo se avisa de que manda otra mano, y cuál
        self._rapida = True
        self._salir = False
        self._raton = Raton()
        self._puntero = Puntero(self._raton)
        self._control = Control()
        self._mano = "derecha"  # la única que manda. None: cualquiera de las dos
        self._turno = Turno(self._mano)
        self._volumen = Volumen()
        self._aviso = Aviso(self._raton)
        self._con_avisos = True
        self.visores = 0  # páginas abiertas que quieren la imagen grande
        self.con_mini = False  # si la ventana flotante está enseñando la cámara
        self.con_isla = False  # si está la ventana flotante, junto al cursor solo salen los botones
        self._reciente = deque(maxlen=1800)  # último minuto, por si hay que ver un fallo
        self._cara = None
        self._movimiento = ritmo.Movimiento()
        self._t_mano = 0.0  # la última vez que se vio una mano, mande o no
        self._contacto = Contacto.cargar(MODELO_CONTACTO)
        self._prueba = None  # la prueba guiada, mientras dura
        self._antes_de_probar = False
        self._eventos = deque(maxlen=12)
        self._n_evento = 0

    # ── Órdenes desde la página (otro hilo) ──

    def encender(self, si):
        self._encendida.set() if si else self._encendida.clear()

    @property
    def encendido(self):
        return self._encendida.is_set()

    def usar_raton(self, si):
        self._raton_activo = bool(si) and self._encendida.is_set()
        self._control.pausado = False

    def probar(self, si):
        """Empieza o acaba la prueba guiada: el cursor se mueve de verdad, y lo demás solo se apunta."""
        if si == (self._prueba is not None):
            return
        self._puntero.soltar_todo()
        if si:
            self._antes_de_probar = self._raton_activo
            self._raton.de_mentira = True
            self._prueba = Prueba()
            self.usar_raton(True)
        else:  # al revés: que ningún clic a medias se vuelva de verdad. Si se ha parado con F8, parado se queda
            self.usar_raton(self._raton_activo and self._antes_de_probar)
            self._prueba = None
            self._raton.de_mentira = False

    def ajustar(self, sensibilidad=None, suavidad=None, rapida=None, arrastre=None, avisos=None, scroll=None, firmeza=None, al_reves=None, mano=None):
        if mano in ("derecha", "izquierda", "las dos"):
            self._mano = self._turno.solo = None if mano == "las dos" else mano
        if al_reves is not None:
            self._control.al_reves = bool(al_reves)
        if scroll is not None:
            self._control.sensibilidad_scroll = min(max(float(scroll), 0.2), 3.0)
        if firmeza is not None:
            self._control.firmeza = min(max(float(firmeza), 0.0), 1.0)
        if arrastre is not None:
            self._control.espera_arrastre = min(max(float(arrastre), 0.3), 1.5)
        if avisos is not None:
            self._con_avisos = bool(avisos)
        if rapida is not None:
            self._rapida = bool(rapida)
        if sensibilidad is not None:
            self._control.sensibilidad = min(max(float(sensibilidad), 0.3), 3.0)
        if suavidad is not None:
            self._puntero.suavidad = min(max(float(suavidad), 0.0), 1.0)
        if not self._encendida.is_set():
            self._publicar(self._ultimo)  # con la cámara apagada no llega otra foto que lo cuente
        return self.ajustes

    @property
    def ajustes(self):
        return {
            "sensibilidad": self._control.sensibilidad,
            "suavidad": self._puntero.suavidad,
            "rapida": self._rapida,
            "arrastre": self._control.espera_arrastre,
            "avisos": self._con_avisos,
            "scroll": self._control.sensibilidad_scroll,
            "firmeza": self._control.firmeza,
            "al_reves": self._control.al_reves,
            "mano": self._mano or "las dos",
        }

    def guardar_reciente(self, carpeta):
        """Guarda el último minuto: solo los puntos de la mano y los gestos, ninguna imagen."""
        carpeta.mkdir(exist_ok=True)
        fichero = carpeta / time.strftime("%Y-%m-%d_%H-%M-%S.json")
        datos = {"ajustes": self.ajustes, "fotogramas": list(self._reciente)}
        fichero.write_text(json.dumps(datos, separators=(",", ":")), encoding="utf-8")

    def cerrar(self):
        self._salir = True
        self._raton_activo = False
        self._encendida.set()
        self.join(timeout=5)
        self._puntero.soltar_todo()
        self._puntero.cerrar()
        self._aviso.cerrar()

    # ── Bucle ──

    def run(self):
        self._puntero.start()
        self._aviso.start()
        while not self._salir:
            self._encendida.wait()
            if self._salir:
                break
            try:
                self._sesion()
                self._publicar({"camara": "apagada", "raton": False})
            except Exception as error:
                self._encendida.clear()
                logging.exception("La cámara se ha parado")
                registro.suceso(f"La cámara se ha parado: {error}", "fallo")
                self._publicar({"camara": "error", "raton": False, "error": str(error)})
            finally:
                self._raton_activo = False
                self._control.soltar_todo()
                self._volumen.cerrar()
                self._aviso.poner(None, None)
                self._aviso.cada = Aviso.APAGADO
                self._puntero.activar(False)
                self._puntero.parar()
                self._puntero.soltar_todo()

    def _publicar(self, estado, jpg=b"", mini=b""):
        self._ultimo = estado
        grabacion = {"grabacion": self.grabadora.estado} if self.grabadora and self.visores else {}
        self._al_publicar({"ajustes": self.ajustes, **grabacion, **estado}, jpg, mini)

    def _sesion(self):
        self._publicar({"camara": "abriendo", "raton": False})
        fuente = Fotos(self._fotos) if self._fotos else Camara(self._indice)
        buscador, sesion = Buscador(), registro.Sesion()
        try:
            f8_pulsada()  # descarta pulsaciones anteriores
            self._raton.mirar_pantallas()
            self._cara = self._cara or Cara(aparte=True)
            self._cara.reiniciar()
            self._buscar_dos, self._cajas, self._turno = True, [], Turno(self._mano)
            self._bucle(buscador, fuente, sesion)
        finally:
            registro.suceso(sesion.resumen())
            buscador.cerrar()
            fuente.cerrar()

    def _bucle(self, buscador, fuente, sesion):
        tiempos = deque(maxlen=30)
        solo, self._t_mano = None, time.perf_counter()
        self._movimiento.olvidar()
        self._aviso.cada = Aviso.ATENTO
        while self._encendida.is_set() and not self._salir:
            imagen, t_foto = fuente.siguiente()
            if f8_pulsada():
                self._raton_activo = False
            if tecleando() and self._raton_activo:
                self._t_tecla = t_foto
            if self._buscar_dos != buscador.dos:
                buscador.cambiar(self._buscar_dos, t_foto)
                solo = None if buscador.dos else self._cajas[0]
            dos = buscador.dos
            t0 = time.perf_counter()
            tiempos.append(t_foto)
            imagen = cv2.flip(imagen, 1)  # en espejo: tu derecha, a la derecha
            alto, ancho = imagen.shape[:2]

            pequena = self._cara.recordar(imagen, t_foto)
            sin_mano = t_foto - self._t_mano
            if sin_mano > ritmo.SE_ACABA_DE_IR and not self.visores and not self._movimiento.hay(pequena, t_foto):
                continue  # nadie delante y nada se mueve: no puede haber llegado una mano
            self._cara.mirar(imagen, t_foto, con_calma=sin_mano > ritmo.SE_ACABA_DE_IR)
            tapada = dos and self._cara.zona is not None and not self._manos_en_la_cara(ancho, alto)
            limpia = self._cara.tapar(imagen) if tapada else imagen
            if solo is not None:  # recién elegida: se tapa lo demás, para que no enganche otra mano
                limpia = self._solo_caja(imagen, solo)
            visto = buscador.buscar(limpia, t_foto, imagen)
            t1 = time.perf_counter()

            manos = self._medir(visto, ancho, alto)
            valen = self._cara.es_de_verdad([(m["centro"], m["medida"]["palma"] * alto, m["caja"]) for m in manos])
            manos = [m for m, vale in zip(manos, valen) if vale]
            principal = self._turno.elegir(manos, t_foto, self._control)
            if self.grabadora and self.grabadora.activa:
                self.grabadora.foto(imagen, principal, t_foto)
            if principal is not None:
                if self._contacto:
                    self._contacto.corregir(imagen, principal, t_foto)
                solo = None
                # La que manda va la primera: es con la que se queda el detector de una sola
                manos.sort(key=lambda m: m is not principal)
            if self._turno.relevo:
                self._relevo = (t_foto + 1.5, principal["lado"])
            if manos:
                self._t_mano = t_foto
                self._movimiento.olvidar()
            escribiendo = t_foto - self._t_tecla < ESCRIBIENDO and not self._control.armado
            if escribiendo:
                ordenes = self._control.soltar_todo()
            else:
                self._control.pantalla = self._raton.queda(*self._puntero.destino())
                ordenes = self._control.paso(
                    principal and principal["medida"], t_foto, self._turno.numero
                )
            # Si falta un fotograma suelto, el cursor sigue con la velocidad que llevaba
            parpadeo = principal is None and t_foto - self._control.vista < Control.SIN_VERLA
            self._aplicar(ordenes, t1, frenar=not parpadeo)
            if manos or not self._control.con_mano:
                self._cajas = [m["caja"] for m in manos]
            self._decidir_busqueda(principal, t_foto)
            fuente.cada = ritmo.cada(
                t_foto - self._t_mano,
                pausado=self._control.pausado,
                puno=principal is not None and principal["medida"]["postura"] == "puno",
                escribiendo=escribiendo,
                raton=self._raton_activo,
                mirando=self.visores > 0,
            )
            aviso = self._avisar(t_foto, escribiendo, principal is None and bool(manos) and self._mano)
            self._reciente.append(
                {
                    "t": round(t_foto, 4),
                    "lado": principal and principal["lado"],
                    "contacto": principal and principal.get("contacto"),
                    "turno": self._turno.numero,
                    "manos": len(manos),
                    "puntos": principal and [[round(v, 4) for v in p] for p in principal["medida"]["puntos"]],
                    "mundo": principal and [[round(v, 4) for v in p] for p in principal["mundo"]],
                    "tam": [ancho, alto],
                    "situacion": aviso["codigo"],
                    "ordenes": [o for o in ordenes if o[0] != "mover"],
                }
            )
            t2 = time.perf_counter()
            sesion.foto(t_foto, t2, con_mano=principal is not None and fuente.cada == 0)

            luz = float(cv2.cvtColor(cv2.resize(imagen, (64, 36)), cv2.COLOR_BGR2GRAY).mean())
            fuente.cuidar(self._rapida, luz, t0)
            jpg = self._en_jpg(imagen, ANCHO_VISOR) if self.visores else b""
            mini = self._en_jpg(imagen, ANCHO_ISLA) if self.con_mini else b""
            t3 = time.perf_counter()

            lapso = tiempos[-1] - tiempos[0]
            c = self._control
            self._publicar(
                {
                    "camara": "encendida",
                    "raton": self._raton_activo,
                    "tam": [ancho, alto],
                    "fps": round((len(tiempos) - 1) / lapso, 1) if lapso else 0,
                    "descansa": fuente.cada > 0,
                    "luz": round(luz),
                    "ms": {
                        "manos": round((t1 - t0) * 1000, 1),
                        "gestos": round((t2 - t1) * 1000, 2),
                        "imagen": round((t3 - t2) * 1000, 1),
                        "total": round((t3 - t_foto) * 1000, 1),
                    },
                    "manos": [self._para_la_pagina(m, m is principal, c.pinza) for m in manos],
                    "manda": self._mano,
                    "gesto": c.gesto if principal else None,
                    "cursor": [round(v) for v in self._puntero.posicion],
                    "pantallas": self._raton.pantallas,
                    "cara": [round(v) for v in self._cara.zona] if tapada else None,
                    "congelado": c.congelado,
                    "aviso": aviso,
                    "mapa": principal and self._mapa(principal["medida"]["queda"]),
                    "scroll": {"activo": c.origen_scroll is not None, "velocidad": round(c.velocidad_scroll, 1), "palanca": round(c.palanca, 2),
                               "altura": round(c.altura, 2), "centro": round(c.origen_scroll or 0.0, 2)},
                    "garra": round(c.garra, 2),
                    "volumen": None if self._volumen.nivel is None else round(self._volumen.nivel * 100),
                    "umbrales": [round(c.pinza_entra, 3), round(c.pinza_sale, 3)],
                    "pausado": c.pausado,
                    **({"prueba": {"sucesos": list(prueba.sucesos), "girado": round(prueba.girado, 2), "volumen": round(getattr(self._volumen, "va", 0.5) * 100)}} if (prueba := self._prueba) else {}),
                    "eventos": list(self._eventos),
                },
                jpg,
                mini,
            )

    @staticmethod
    def _en_jpg(imagen, ancho):
        tam = (ancho, round(imagen.shape[0] * ancho / imagen.shape[1]))
        _, jpg = cv2.imencode(".jpg", cv2.resize(imagen, tam, interpolation=cv2.INTER_AREA), (cv2.IMWRITE_JPEG_QUALITY, 78))
        return jpg.tobytes()

    @staticmethod
    def _medir(visto, ancho, alto):
        manos = []
        for puntos, mundo, lado in zip(
            visto.hand_landmarks, visto.hand_world_landmarks, visto.handedness
        ):
            x, y = [m.x for m in puntos], [m.y for m in puntos]
            mundo = [(m.x, m.y, m.z) for m in mundo]
            palma = np.array([(puntos[i].x * ancho, puntos[i].y * alto) for i in (0, 5, 9, 17)])
            manos.append(
                {
                    "centro": palma.mean(0),
                    # La imagen está en espejo, así que MediaPipe ve la mano contraria
                    "lado": "derecha" if lado[0].category_name == "Left" else "izquierda",
                    "confianza": lado[0].score,
                    "mundo": mundo,
                    "caja": (min(x), min(y), max(x), max(y)),
                    "medida": analizar([(m.x, m.y, m.z) for m in puntos], ancho, alto, mundo),
                }
            )
        if len(manos) == 2:  # a veces ve dos veces la misma mano: se queda la más segura
            separadas = np.linalg.norm(manos[0]["centro"] - manos[1]["centro"])
            if separadas < manos[0]["medida"]["palma"] * alto * 0.6:
                manos = [max(manos, key=lambda m: m["confianza"])]
        return manos

    def _decidir_busqueda(self, principal, t):
        ocupada = principal is not None and self._control.ocupada
        if ocupada:
            self._t_ocupada = t
        perdida = principal is None and t - self._control.vista > 0.1
        if self._mano and principal is not None and not self._turno.dudosa(t):
            self._buscar_dos = False  # ya está la que manda: la otra da igual
            return
        self._buscar_dos = perdida or not ocupada and (self._buscar_dos or t - self._t_ocupada > 0.5)

    def _manos_en_la_cara(self, ancho, alto):
        """Si hay una mano delante de la cara no se puede tapar la cara sin taparla a ella."""
        x0, y0, x1, y1 = self._cara.zona
        return any(
            a * ancho < x1 and c * ancho > x0 and b * alto < y1 and d * alto > y0 for a, b, c, d in self._cajas
        )

    @staticmethod
    def _solo_caja(imagen, caja):
        """La imagen en gris salvo alrededor de una mano."""
        alto, ancho = imagen.shape[:2]
        x0, y0, x1, y1 = caja
        mx, my = (x1 - x0) * 0.5, (y1 - y0) * 0.5
        x0, x1 = (int(min(max(v, 0), 1) * ancho) for v in (x0 - mx, x1 + mx))
        y0, y1 = (int(min(max(v, 0), 1) * alto) for v in (y0 - my, y1 + my))
        sola = np.full_like(imagen, 90)
        sola[y0:y1, x0:x1] = imagen[y0:y1, x0:x1]
        return sola

    def _aplicar(self, ordenes, t, frenar=True):
        activo, prueba = self._raton_activo, self._prueba
        if (prueba is not None) != isinstance(self._volumen, VolumenDePrueba):
            self._volumen.cerrar()
            self._volumen = VolumenDePrueba() if prueba else Volumen()
        if not activo:
            self._puntero.soltar_todo()
        self._puntero.activar(activo)
        if activo and self._control.perilla and self._volumen.nivel is None and t - self._t_volumen > 1:  # una vez por segundo si no hay altavoz
            self._volumen.abrir()
            self._t_volumen = t if self._volumen.nivel is None else -10.0
        movido = False
        for orden in ordenes:
            if prueba and activo:
                prueba.apuntar(orden)
                if self.grabadora and orden[0] not in ("mover", "rebobinar", "volver"):
                    self.grabadora.suceso(self._control.vista, orden)
            if orden[0] == "volumen":
                if len(orden) > 2:
                    self._volumen.volver(orden[2])
                else:
                    self._volumen.mover(orden[1], self._control.vista)
                continue
            if orden[0] == "mover":
                self._puntero.mover(orden[1], orden[2], t)
                movido = True
                continue
            if orden[0] in ("doble", "clic"):
                self._n_evento += 1
                self._eventos.append({"id": self._n_evento, "boton": orden[1]})
            self._puntero.boton(orden)
        if not (activo and self._control.perilla):
            self._volumen.cerrar()
        if not movido and frenar:
            self._puntero.parar()

    def _avisar(self, t, escribiendo, otra=False):
        c = self._control
        codigo, espera = c.situacion, c.espera if not c.arrastrando else 0.0
        texto = explicar(codigo, c.borde, c.velocidad_scroll)
        if codigo == "volumen" and self._volumen.nivel is not None:
            texto = f"Volumen: {self._volumen.nivel:.0%}"
        elif codigo == "sin_mano" and otra:
            texto = f"Solo manda la mano {self._mano}"
        if escribiendo and not c.pausado:
            codigo, espera, texto = "escribiendo", 0.0, explicar("escribiendo")
        elif t < self._relevo[0] and codigo in (None, "libre", "palma"):
            codigo, espera, texto = "relevo", 0.0, explicar("relevo", self._relevo[1])
        # En pausa solo se habla del puño, y escribiendo, de nada: lo demás sobra hasta que sigas
        callar = codigo in ("sigue_pausado", "escribiendo") or (self.con_isla and codigo not in JUNTO_AL_CURSOR)
        if self._con_avisos and self._raton_activo and not callar:
            # La barra no sale en un clic normal, solo si mantienes los dedos juntos
            rapido = codigo in ("esperando", "doble", "pausando", "reanudando") and espera < 0.25
            rapido = rapido or (codigo or "").startswith("casi_")
            bordes = {} if c.pausado else c.bordes
            self._aviso.poner(codigo, texto, 0.0 if rapido else espera, bordes)
        else:
            self._aviso.poner(None, None, 0.0, c.bordes if self._con_avisos and self._raton_activo and not c.pausado else None)
        return {"codigo": codigo, "texto": texto, "borde": c.borde, "bordes": c.bordes, "espera": round(espera, 2)}

    @staticmethod
    def _mapa(queda):
        """Dónde está la mano dentro de la cámara que sirve: 0 y 1 son los dos finales."""
        return [
            round(queda[a] / max(queda[a] + queda[b], 0.01), 3) for a, b in (("izquierda", "derecha"), ("arriba", "abajo"))
        ]

    @staticmethod
    def _para_la_pagina(mano, principal, pinza=None):
        m = mano["medida"]
        return {
            "lado": mano["lado"],
            "confianza": round(mano["confianza"], 2),
            "principal": principal,
            "puntos": [[round(v, 4) for v in p] for p in m["puntos"]],
            "mundo": [[round(v, 4) for v in p] for p in mano["mundo"]],
            "dedos": {
                d: {"alcance": round(a, 3), "estirado": m["estirado"][d]}
                for d, a in m["alcance"].items()
            },
            "pinzas": {d: round(m["pinzas"][d], 3) for d in BOTONES},
            "juntos": pinza if principal else None,  # el dedo que está tocando al pulgar
            "giro": round(m["giro"]),
            "postura": m["postura"],
        }
