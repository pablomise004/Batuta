"""Hablar con Batuta: «Oye Windows», tu frase, lo que hace y lo que contesta.

Mientras nadie le llama, todo se queda en este ordenador (ver `oido.py`). Cuando le llamas, a Groq
va solo esa frase, desde «Oye Windows» hasta que te callas, y se comprueba que de verdad empieza así.
"""

import asyncio
import base64
import json
import re
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import cifrado
import ordenes
from cerebro import OYEN, PIENSAN, Cerebro, Fallo
from consultas import Consultas
from oido import MUESTRAS, Oido

SEGURO = 0.5  # de 0 a 1: lo claro que tiene que oír que le llaman
CALLA = 0.9  # segundos sin hablar que cierran la frase
EMPIEZA = 5.0  # lo que espera a que digas algo después de «Oye Windows»
SIGUE = 6.0  # tras contestarte, lo que espera por si sigues la conversación sin volver a llamarle
LARGA = 14.0  # segundos que dura como mucho una frase
RECUERDA = 900  # segundos en los que «¿y la de Francia?» todavía se entiende
MEMORIA = 10  # cuántas frases tuyas, con su respuesta, se le recuerdan a Groq para seguir el hilo
CONTESTA = 8.0  # segundos para decir que sí
BAJA = 0.3  # a cuánto se queda el sonido mientras te escucha
BAJA_SIGUE = 0.1  # y mientras espera por si sigues: sin haberle llamado, un vídeo no puede parecer tu voz
POR_DEBAJO = 15  # decibelios: lo que suene así de más bajo que tú, en tu misma frase, es el fondo
VOCES = {"alvaro": "es-ES-AlvaroNeural", "elvira": "es-ES-ElviraNeural", "ximena": "es-ES-XimenaNeural"}
_A_QUIEN = r"(?:windows?|guindous?|winds|groq|grok|groc|grog|croc|crock|grock|brock)\b"
# «Hoy Windows» solo vale al principio: en medio de una frase, seguramente habla de Windows
LLAMADA = re.compile(rf"(?:\boye|\boiga|^(?:\S+ )?(?:hoy|oy|oie|ey|hey)) {_A_QUIEN}")


def sin_llamada(texto):
    """Lo que ha dicho después de llamarle, o None si no le ha llamado."""
    # Cada palabra llana, con el sitio donde acaba en el texto de verdad
    palabras = [(llana, p.end()) for p in re.finditer(r"\S+", texto) if (llana := ordenes.llano(p.group()))]
    encaja = LLAMADA.search(" ".join(llana for llana, _ in palabras))
    if not encaja:
        return None
    va = 0
    for llana, acaba in palabras:
        va += len(llana) + 1
        if va > encaja.end():
            return texto[acaba:].strip(" ,.;:")
    return ""


def partir(texto, largo=220):
    """En trozos de frases enteras: el primero suena enseguida y los demás se preparan mientras tanto."""
    frases = [f for f in re.split(r"(?<=[.!?;:])\s+", texto.strip()) if f]
    trozos = []
    for f in frases:
        if trozos and len(trozos[-1]) + len(f) < largo:
            trozos[-1] += " " + f
        else:
            trozos.append(f)
    return trozos


async def decir(texto, voz):
    """El texto, leído por Microsoft, en mp3. None si hoy no contesta: entonces se queda escrito."""
    import edge_tts

    async def pedir():
        trozos = [t["data"] async for t in edge_tts.Communicate(texto, voz, rate="+6%").stream() if t["type"] == "audio"]
        return b"".join(trozos) or None

    try:
        return await asyncio.wait_for(pedir(), 8 + len(texto) / 40)  # una respuesta larga tarda más en prepararse
    except Exception:  # noqa: BLE001 — es un servicio sin garantías: falle como falle, no se habla
        return None


class Sonido:
    """Los últimos segundos del micrófono, y lo fuerte que sonaba cada trozo."""

    def __init__(self):
        self.oidas = 0  # muestras desde que se encendió
        self._trozos = deque(maxlen=375)  # 30 s de (dónde acaba, sonido, decibelios)
        self.novedad = asyncio.Event()

    def poner(self, sonido):
        muestras = np.frombuffer(sonido, np.int16).astype(np.float32)
        fuerza = 10 * float(np.log10(np.mean(muestras * muestras) + 1)) if len(muestras) else 0.0
        self.oidas += len(muestras)
        self._trozos.append((self.oidas, sonido, fuerza))
        self.novedad.set()

    def fuerza(self, desde, hasta=float("inf")):
        """[(dónde acaba, decibelios)] de cada trozo entre esas dos muestras."""
        return [(fin, f) for fin, _, f in self._trozos if desde < fin <= hasta]

    def recortar(self, desde, hasta):
        return b"".join(s for fin, s, _ in self._trozos if desde < fin <= hasta)

    @property
    def ultima(self):
        return self._trozos[-1][2] if self._trozos else 0.0


class Voz:
    """Vive en el bucle de aiohttp. `avisar()` se llama cada vez que cambia algo de `estado`."""

    def __init__(self, avisar, motor, musica, volumen, datos, cerebro=None, oido=Oido):
        self._avisar = avisar
        self._volumen = volumen
        self._fichero, self._fichero_clave = datos / "voz.json", datos / "claves.dat"
        self._crear_oido = oido
        self._datos = datos
        self._cerebro = cerebro or Cerebro()
        texto = cifrado.leer(self._fichero_clave) or ""
        claves = [l.strip() for l in texto.splitlines() if l.strip()]
        self._cerebro.poner_claves(claves, datos)
        self._ordenes = ordenes.Ordenes(motor, musica, self)
        self._ordenes.suyas, self._ordenes.ensenar_carpeta = self._carpetas, self._ensenar_carpeta
        self.carpeta = (0, None)  # la que hay que enseñar en el escritorio, contadas
        self._sonido_hilo = ThreadPoolExecutor(1, "volumen")  # Windows quiere el volumen siempre desde el mismo hilo
        self._oido = self._sonido = self._charla = None
        self._bajado = None  # (cómo estaba, cómo se ha dejado)
        self._turno_sonido = asyncio.Lock()
        self._tu_voz = None  # a cuántos decibelios le llamaste
        self._suena = None  # y a cuántos ha sonado la última frase
        self._boton = asyncio.Queue()
        self._antes = []  # (cuándo, frase, respuesta)
        self._callado = asyncio.Event()
        self.altavoces = 0  # ventanas abiertas que pueden hablar
        self.audio = None  # (número, mp3) de lo último que hay que decir
        self.ultimas = deque(maxlen=6)  # para verlo en «Por dentro». No se guarda en ningún sitio
        self.oidos = deque(maxlen=6)  # lo seguro que estaba Windows cada vez que creyó oír «Oye Windows»
        self._fallo = None
        self._ahora = {"que": "espera"}
        self.gustos = {"si": False, "alto": True, "voz": "alvaro"}
        try:
            self._elegir(json.loads(self._fichero.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass  # aún no ha elegido nada

    # ── Lo que se ve desde fuera ──

    @property
    def estado(self):
        que = self._ahora
        if que["que"] == "cuenta":
            pass  # se puede apagar desde el móvil aunque aquí no se use la voz, y hay que poder pararlo
        elif not self._cerebro.clave:
            que = {"que": "sin_clave"}
        elif not self.gustos["si"]:
            que = {"que": "apagada"}
        elif self._fallo:
            que = {"que": self._fallo}
        return {
            **que,
            "clave": bool(self._cerebro.claves),
            "cuantas": len(self._cerebro.claves),
            "finales": [c[-4:] for c in self._cerebro.claves],  # para reconocerlas en «Mis claves», sin enseñarlas
            "gasto": [self._gasto(c) for c in self._cerebro.por_cuenta[: len(self._cerebro.claves)]],
            "gustos": self.gustos,
            "cupo": self._cupo(),
            "ultimas": list(self.ultimas),
            "oidos": list(self.oidos),
            "charla": [{"tu": pide, "yo": resp, "hace": round(time.monotonic() - t)} for t, pide, resp in self._antes],
            "seguro": SEGURO,
        }

    def _cupo(self):
        """[{para, modelo, quedan, de, llenas_en, espera}] sumando todas las cuentas, en el orden en que se usan."""
        quedan = self._cerebro.ahora_juntas()
        return [{"para": para, "modelo": m, **quedan[m]} for para, modelos in (("oír", OYEN), ("contestar", PIENSAN)) for m in modelos if m in quedan]

    @staticmethod
    def _gasto(cuenta):
        """Lo que le queda a una cuenta, del modelo que se usa primero para oír y para contestar."""
        ahora = cuenta.ahora()
        salida = []
        for para, modelos in (("oír", OYEN), ("contestar", PIENSAN)):
            m = next((m for m in modelos if m in ahora), None)
            if m:
                salida.append({"para": para, "quedan": ahora[m]["quedan"], "de": ahora[m]["de"], "llenas_en": ahora[m]["llenas_en"]})
        return salida

    def _poner(self, que, **datos):
        self._ahora = {"que": que, **datos}
        self._avisar()

    # ── Encender y elegir ──

    def _elegir(self, nuevos):
        if not isinstance(nuevos, dict):
            return
        self.gustos |= {k: nuevos[k] for k in ("si", "alto") if isinstance(nuevos.get(k), bool)}
        if nuevos.get("voz") in VOCES:
            self.gustos["voz"] = nuevos["voz"]

    def elegir(self, nuevos):
        self._elegir(nuevos)
        self._fichero.write_text(json.dumps(self.gustos), encoding="utf-8")
        self.empezar()
        self._avisar()

    async def poner_clave(self, clave):
        """Devuelve qué ha pasado, para quien la ha escrito. La clave nunca vuelve a salir de aquí."""
        clave = clave.strip()
        if not re.fullmatch(r"gsk_[A-Za-z0-9]{20,200}", clave):
            return "Esa no es una clave de Groq: empiezan por gsk_."
        try:
            if not await self._cerebro.vale(clave):
                return "Groq dice que esa clave no vale."
        except Fallo as fallo:
            return str(fallo)

        claves = list(self._cerebro.claves)
        if clave not in claves:
            claves.append(clave)
            self._cerebro.poner_claves(claves, self._datos)
        cifrado.guardar(self._fichero_clave, "\n".join(claves))
        self.elegir({"si": True})
        return None

    def ver_clave(self, i):
        """La clave entera, solo cuando la pides en «Mis claves»."""
        claves = self._cerebro.claves
        return claves[i] if isinstance(i, int) and 0 <= i < len(claves) else None

    def quitar_una(self, i):
        claves = list(self._cerebro.claves)
        if not (isinstance(i, int) and 0 <= i < len(claves)):
            return
        del claves[i]
        if not claves:
            return self.quitar_clave()
        cuentas = self._cerebro.por_cuenta
        if i < len(cuentas):  # su cuenta se va con ella, y las de detrás corren un puesto
            cuentas.pop(i)
            for j, c in enumerate(cuentas):
                c._fichero = self._datos / f"consultas-{j}.json"
                c._guardar()
            (self._datos / f"consultas-{len(cuentas)}.json").unlink(missing_ok=True)
        self._cerebro.poner_claves(claves, self._datos)
        cifrado.guardar(self._fichero_clave, "\n".join(claves))

    def quitar_clave(self):
        cifrado.borrar(self._fichero_clave)
        self._cerebro.poner_claves([], self._datos)
        for c in self._cerebro.por_cuenta:
            c.olvidar()
        self.elegir({"si": False})

    def empezar(self):
        """Abre o cierra el micrófono según lo elegido. Apagada, el micrófono está cerrado del todo."""
        quiere = self.gustos["si"] and bool(self._cerebro.clave)
        if quiere and self._oido is None:
            bucle = asyncio.get_running_loop()
            sonido = self._sonido = Sonido()

            def en_el_bucle(funcion):
                def llamar(*datos):
                    if self._sonido is sonido and not bucle.is_closed():
                        bucle.call_soon_threadsafe(funcion, *datos)

                return llamar

            self._oido = self._crear_oido(en_el_bucle(sonido.poner), en_el_bucle(self._oye), en_el_bucle(self._falla))
            self._oido.start()
            bucle.run_in_executor(None, self._ordenes.programas)  # que ya estén cuando los pida
        elif not quiere and self._oido is not None:
            self._oido.cerrar()
            self._oido = self._sonido = None
            self._callar()

    def _falla(self, que):
        if que != self._fallo:
            self._fallo = que
            self._avisar()

    def _carpetas(self):
        """Las que ha puesto en el escritorio (isla/carpetas.js)."""
        try:
            todo = json.loads((self._datos / "carpetas.json").read_text(encoding="utf-8"))
            return {c["nombre"]: c["id"] for c in todo["carpetas"]} if todo["si"] else {}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def _ensenar_carpeta(self, cual):
        self.carpeta = (self.carpeta[0] + 1, cual)  # sale con el siguiente aviso: siempre hay uno tras hacer algo

    async def cerrar(self):
        if self._oido is not None:
            self._oido.cerrar()
            if self._oido.is_alive():  # que suelte el micrófono antes de que acabe el programa
                await asyncio.to_thread(self._oido.join, 2)
        if self._charla is not None:
            self._charla.cancel()
            await asyncio.gather(self._charla, return_exceptions=True)
        await self._cerebro.cerrar()

    # ── El volumen de Windows ──

    def poner(self, nivel):
        return self._sonido_hilo.submit(self._volumen.poner, nivel).result(3)

    def _suena_ahora(self):
        return self._sonido_hilo.submit(self._volumen.suena).result(3)

    def leer(self):
        return self._sonido_hilo.submit(self._volumen.leer).result(3)

    async def _bajar_sonido(self, a=BAJA):
        async with self._turno_sonido:
            antes = await asyncio.to_thread(self._suena_ahora)  # silenciado no se toca: al devolverlo, volvería a sonar
            if self._bajado is None and antes:
                self._bajado = (antes, antes * a)
                await asyncio.to_thread(self.poner, antes * a)

    async def _subir_sonido(self):
        async with self._turno_sonido:
            if self._bajado is None:
                return
            (antes, puesto), self._bajado = self._bajado, None
            ahora = await asyncio.to_thread(self.leer)
            if ahora is not None and abs(ahora - puesto) < 0.02:  # si lo has tocado tú, se queda como lo has puesto
                await asyncio.to_thread(self.poner, antes)

    # ── Le llaman ──

    def _oye(self, palabras, desde):
        """Lo que cuenta oido.exe: ver su cabecera."""
        if len(palabras) < 4:
            return  # «quiza» y «nada»: no se enseña nada hasta que esté seguro, que el ruido lo dispara a menudo
        seguro = float(palabras[1])
        if palabras[0] == "oye":
            self.oidos.append({"hora": time.strftime("%H:%M:%S"), "seguro": round(seguro, 2), "vale": seguro >= SEGURO})
            self._avisar()
        if seguro < SEGURO:
            return
        a, b = (desde + int(float(s) * MUESTRAS) for s in palabras[2:4])
        if palabras[0] == "calla":  # «cállate», «basta»: en cualquier momento, sin esperar a Groq
            if self._ahora["que"] in ("cuenta", "pregunta"):
                self._boton.put_nowait(False)
            elif self._ahora["que"] in ("oyendo", "pensando", "hablando"):
                self._callar()
        elif palabras[0] == "no":
            if self._ahora["que"] == "oyendo" and (self._charla is None or self._charla.done()):
                self._poner("espera")
            elif self._ahora["que"] in ("cuenta", "pregunta"):
                self._boton.put_nowait(False)
            elif self._ahora["que"] == "hablando":
                self._callar()
        elif self._charla is None or self._charla.done() or self._ahora["que"] in ("hablando", "cuenta"):
            self._empezar_charla(a, b, sola=len(palabras) > 4)

    def ordenar(self, orden):
        """Los botones de la isla."""
        if orden == "hablar" and self._sonido is not None and not self._fallo:
            if self._ahora["que"] == "oyendo":
                self._callar()
            else:
                self._empezar_charla(self._sonido.oidas, self._sonido.oidas, sola=True, llamada=False)
        elif orden in ("si", "no") and self._ahora["que"] in ("pregunta", "cuenta"):
            self._boton.put_nowait(orden == "si")
        elif orden == "callar":
            self._callar()
        elif orden == "olvidar":
            self.olvidar()
        elif orden == "callado":  # la isla ha terminado de hablar
            self._callado.set()

    def _callar(self):
        if self._charla is not None:
            self._charla.cancel()
        self._poner("espera")

    def _empezar_charla(self, *datos, **mas):
        if self._charla is not None:
            self._charla.cancel()
        self._charla = asyncio.create_task(self._charlar(*datos, **mas))

    async def _charlar(self, desde, hasta, sola, llamada=True):
        """Una charla: lo que le pides, su respuesta y, si era hablar y no hacer, lo que le digas después sin llamarle."""
        yo = asyncio.current_task()
        paso = {}
        try:
            self._tu_voz = None
            espera = EMPIEZA
            while True:
                paso = {}
                seguido = espera == SIGUE
                self._poner("oyendo", nivel=0, sigue=seguido)
                await self._bajar_sonido(BAJA_SIGUE if seguido else BAJA)
                frase = await self._frase(desde, hasta, sola, espera=espera, sigue=seguido)
                await self._subir_sonido()
                if frase is None:
                    return
                self._poner("pensando")
                t = time.monotonic()
                oido = await self._cerebro.oir(frase)
                paso = {"oido": oido, "hecho": [], "ms": [round((time.monotonic() - t) * 1000)]}
                pide = sin_llamada(oido) if llamada else oido
                if not pide:
                    if pide is None:
                        self.ultimas.append({**paso, "respuesta": "No iba conmigo"})
                    return
                if ordenes.es_parar(pide, seguido):
                    self.ultimas.append({**paso, "respuesta": "Me callo"})
                    return
                if not seguido:
                    self._poner("pensando", oido=pide)  # seguido, puede ser un vídeo: hasta saberlo no se enseña
                t = time.monotonic()
                respuesta, acciones = await self._cerebro.pensar(pide, self.recuerdo(), seguido=seguido)
                paso["ms"].append(round((time.monotonic() - t) * 1000))
                if respuesta is None:
                    self.ultimas.append({**paso, "respuesta": "No iba conmigo"})
                    return
                if any(a.get("que") == "callar" for a in acciones):
                    self.ultimas.append({**paso, "respuesta": "Me callo"})
                    return
                self._tu_voz = self._suena or self._tu_voz  # así de fuerte hablas: lo que siga, parecido
                pidio = []

                async def preguntar(permiso):
                    pidio.append(permiso)
                    return await self._preguntar(permiso)

                respuesta, en_alto = await self._cumplir(respuesta, acciones, paso["hecho"], preguntar)
                paso["respuesta"] = respuesta
                self.ultimas.append(paso)
                self.anotar(pide, respuesta)
                await self._contestar(respuesta, pide, en_alto)
                if pidio:
                    return  # tras apagar, reiniciar o algo así, se acaba la charla
                desde = hasta = self._sonido.oidas
                sola, llamada, espera = True, False, SIGUE
        except (Fallo, asyncio.TimeoutError) as fallo:
            motivo = str(fallo) if isinstance(fallo, Fallo) else "No me llega sonido del micrófono."
            if paso:
                self.ultimas.append({**paso, "respuesta": motivo})
            self._poner("hablando", texto=motivo, mal=True)
            await asyncio.sleep(5)
        finally:
            if self._charla is yo:
                self._poner("espera")
            await asyncio.shield(self._subir_sonido())

    # ── Lo que se habla, aquí y desde el móvil ──

    def recuerdo(self):
        """Las últimas (frase, respuesta): lo que se le manda a Groq para que siga el hilo. Solo en memoria."""
        t = time.monotonic()
        self._antes = [a for a in self._antes if t - a[0] < RECUERDA][-MEMORIA:]
        return [a[1:] for a in self._antes]

    def anotar(self, pide, respuesta):
        self._antes.append((time.monotonic(), pide, respuesta))
        self._avisar()

    def olvidar(self):
        self._antes = []
        self._avisar()

    async def _frase(self, desde, hasta, sola, espera=EMPIEZA, **muestra):
        """El sonido desde `desde` hasta que te callas, o None si no dices nada.

        Entre `desde` y `hasta` ha sonado «Oye Windows». Lo que suene mucho más bajo que eso no eres tú.
        """
        s = self._sonido
        ruido = float(np.percentile([f for _, f in s.fuerza(desde - 8 * MUESTRAS, desde)] or [30.0], 20))
        liston = ruido + 9
        llamada = [f for _, f in s.fuerza(desde, hasta)]
        if llamada:
            self._tu_voz = float(np.percentile(llamada, 90))
        if self._tu_voz is not None:
            liston = max(liston, self._tu_voz - (POR_DEBAJO - 4 if muestra.get("sigue") else 18))
        self._suena = None
        fuertes = []  # lo que ha sonado por encima del listón: tu frase
        ultima = None if sola else hasta  # la última vez que se te ha oído
        seguidos, mirado = 0, hasta
        while True:
            for fin, fuerza in s.fuerza(mirado):
                if fuerza > liston:
                    fuertes.append(fuerza)
                    if len(fuertes) >= 5:  # ya se sabe cómo suenas: un vídeo que siga por debajo no alarga la frase
                        self._suena = float(np.percentile(fuertes, 85))
                seguidos = seguidos + 1 if fuerza > max(liston, (self._suena or 0) - POR_DEBAJO) else 0
                if seguidos >= 2:
                    ultima = fin
                mirado = fin
            self._poner(**{"que": "oyendo", **muestra}, nivel=round(min(max((s.ultima - ruido - 4) / 35, 0), 1), 2))
            if ultima is None:
                if s.oidas - hasta > espera * MUESTRAS:
                    return None
            elif s.oidas - ultima > CALLA * MUESTRAS or s.oidas - hasta > LARGA * MUESTRAS:
                return s.recortar(desde - MUESTRAS // 3, s.oidas)
            s.novedad.clear()
            await asyncio.wait_for(s.novedad.wait(), 5)

    async def _cumplir(self, respuesta, acciones, hecho, preguntar=None):
        """Hace las acciones en orden. Devuelve qué contestar y si merece la pena decirlo en alto."""
        preguntar = preguntar or self._preguntar
        for accion in acciones:
            try:
                hecho.append(await asyncio.to_thread(self._ordenes.hacer, accion))
            except ordenes.NoPuedo as fallo:
                return str(fallo), True
            except ordenes.ConPermiso as permiso:
                if not await preguntar(permiso):
                    return "Vale, no hago nada.", False
                hecho.append(await asyncio.to_thread(permiso.hacer))
                return "Hecho.", False
            except OSError:
                return "Windows no me ha dejado hacerlo.", True
        return respuesta or ("Hecho." if hecho else "No te he entendido."), not hecho

    # ── Contestar y preguntar ──

    async def _hablar(self, texto):
        """Lo dice en alto y espera a que acabe. Falso si no ha podido: entonces solo queda escrito.

        Por trozos: mientras suena uno se prepara el siguiente, así una respuesta larga empieza igual de rápido."""
        if not self.gustos["alto"] or not self.altavoces:
            return False
        voz = VOCES[self.gustos["voz"]]
        trozos = partir(texto) or [texto]
        siguiente = asyncio.create_task(decir(trozos[0], voz))
        try:
            for i in range(len(trozos)):
                audio = await siguiente
                siguiente = asyncio.create_task(decir(trozos[i + 1], voz)) if i + 1 < len(trozos) else None
                if audio is None:
                    return i > 0
                self._callado.clear()
                self.audio = ((self.audio[0] if self.audio else 0) + 1, base64.b64encode(audio).decode())
                self._avisar()
                try:
                    await asyncio.wait_for(self._callado.wait(), len(audio) / 6000 + 2)  # a 48 kbit/s, 6000 bytes por segundo
                except asyncio.TimeoutError:
                    pass
            return True
        finally:
            if siguiente is not None:
                siguiente.cancel()

    async def _contestar(self, texto, pide, en_alto):
        self._poner("hablando", texto=texto, oido=pide)
        if en_alto and await self._hablar(texto):
            await asyncio.sleep(0.4)  # que no se oiga a sí mismo al volver a escuchar
        else:
            await asyncio.sleep(min(1 + len(texto) / 25, 8))  # lo justo para leerlo: «Abriendo YouTube», enseguida

    async def _preguntar(self, permiso):
        """Solo vale la frase entera o el botón. Cualquier otra cosa, o el silencio, es que no."""
        while not self._boton.empty():
            self._boton.get_nowait()
        pregunta = {"texto": permiso.pregunta, "di": permiso.di}
        self._poner("hablando", **pregunta)
        await self._hablar(permiso.pregunta)  # nunca dice en alto la frase que vale: se contestaría sola
        self._poner("pregunta", **pregunta)
        await self._bajar_sonido()
        boton = asyncio.create_task(self._boton.get())
        frase = asyncio.create_task(self._si_hablado(permiso.di, pregunta))
        try:
            hechas, _ = await asyncio.wait({boton, frase}, return_when=asyncio.FIRST_COMPLETED)
            si = all(t.result() for t in hechas)
        finally:
            boton.cancel()
            frase.cancel()
            await self._subir_sonido()
        if not si or not permiso.espera:
            return si
        avisa = asyncio.create_task(self._hablar(f"{permiso.aviso} {permiso.espera} segundos."))
        try:
            return await self._contar(permiso)
        finally:
            avisa.cancel()

    async def _contar(self, permiso):
        """Los segundos para arrepentirse. Falso si alguien lo ha parado."""
        for quedan in range(permiso.espera, 0, -1):
            self._poner("cuenta", texto=permiso.aviso, quedan=quedan, de=permiso.espera)
            try:
                await asyncio.wait_for(self._boton.get(), 1)
                return False  # cualquier botón, o un «no», lo para
            except asyncio.TimeoutError:
                pass
        return True

    # ── Desde el móvil ──

    async def encargo(self, dicho, antes, preguntar, al_oir):
        """Una orden del móvil: `dicho` es texto, sonido o una acción ya elegida con un botón.

        Devuelve (qué pedía, qué contestar, si merece la pena oírlo, qué ha hecho). Son las mismas acciones y las
        mismas preguntas que hablando aquí: lo único distinto es a quién se le pregunta.
        """
        if isinstance(dicho, dict):
            hecho = []
            respuesta, _ = await self._cumplir("", [dicho], hecho, preguntar)
            return "", respuesta, False, hecho
        if not self._cerebro.clave:
            raise Fallo("Falta la clave de Groq. Se pone en el ordenador, en Por dentro.")
        t = time.monotonic()
        pide = await self._cerebro.oir(dicho) if isinstance(dicho, bytes) else dicho
        paso = {"oido": pide, "hecho": [], "ms": [round((time.monotonic() - t) * 1000)], "movil": True}
        if not pide:
            raise Fallo("No te he oído.")
        await al_oir(pide)
        try:
            t = time.monotonic()
            respuesta, acciones = await self._cerebro.pensar(pide, antes)
            paso["ms"].append(round((time.monotonic() - t) * 1000))
            respuesta, en_alto = await self._cumplir(respuesta, acciones, paso["hecho"], preguntar)
        except Fallo as fallo:
            self.ultimas.append({**paso, "respuesta": str(fallo)})
            raise
        self.ultimas.append({**paso, "respuesta": respuesta})
        return pide, respuesta, en_alto, paso["hecho"]

    async def contar_para_movil(self, permiso, al_contar):
        """La cuenta atrás se ve en los dos sitios, y se para desde cualquiera."""
        if self._charla is not None:
            self._charla.cancel()
            await asyncio.gather(self._charla, return_exceptions=True)
        while not self._boton.empty():
            self._boton.get_nowait()
        await al_contar(permiso.espera)
        try:
            return await self._contar(permiso)
        finally:
            self._poner("espera")

    def parar_cuenta(self):
        if self._ahora["que"] == "cuenta":
            self._boton.put_nowait(False)

    async def _si_hablado(self, di, pregunta):
        await asyncio.sleep(0.25)  # el eco de su propia voz
        ahora = self._sonido.oidas
        frase = await self._frase(ahora, ahora, True, CONTESTA, que="pregunta", **pregunta)
        return frase is not None and ordenes.confirma(await self._cerebro.oir(frase), di)
