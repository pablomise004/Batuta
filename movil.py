"""Batuta desde el móvil: emparejarlo, mantener la conexión y hacer lo que pide.

El móvil y este ordenador se encuentran en tu servidor, que solo pasa sobres cerrados de uno a otro (ver `tunel.py`).
Lo que llega del móvil pasa por la misma lista cerrada que la voz. Para ver la pantalla, y para lo que en la voz hay
que confirmar, el móvil tiene que firmar con una clave que solo se abre con la huella.
"""

import asyncio
from collections import deque
import base64
import json
import re
import secrets
import socket
import time
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from urllib.parse import urlsplit

import aiohttp
import segno

import cifrado
import pantalla
from equipo import Equipo
from mando import Mando
from cerebro import Fallo
from tunel import Identidad, Roto, Tunel, firmado, sello
from voz import VOCES, decir

QR = 180  # segundos que vale un código
HUELLA = 60  # segundos para poner el dedo
PANTALLA = 300  # segundos que se puede ver la pantalla sin volver a ponerlo
RITMO = 15  # vistas por segundo de la pantalla en directo, como mucho: solo se manda lo que ha cambiado
EN_VUELO = 2  # vistas camino del móvil a la vez: sin esperar la ida y vuelta de cada una
MIRAR = 2  # segundos entre vistazos al volumen
EQUIPO_CADA = 5  # vistazos entre un estado del ordenador y otro. Con su hoja abierta en el móvil, en todos
MAXIMO = 2 * 1024 * 1024
FRASE = 15 * 32000  # bytes de sonido, como mucho: 15 segundos
MUSICA = {"pausa", "siguiente", "anterior", "mezclar", "repetir", "ir", "volumen"}
NO_ENTRA = {
    "alta": "Esa clave de alta no vale para este servidor.",
    "firma": "El servidor no reconoce este ordenador.",
}
LOCALES = ("localhost", "127.0.0.1")


def b64(datos):
    return base64.urlsafe_b64encode(datos).decode().rstrip("=")


def de_b64(texto):
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def leer_servidor(texto):
    """«batuta.midominio.org» en https://batuta.midominio.org, o None. Sin cifrar, solo en este ordenador.

    Puede llevar una ruta de un tramo («portal.midominio.org/batuta») si el servidor va detrás de otro, que es como
    se ahorra un dominio propio."""
    texto = texto.strip().rstrip("/")
    try:
        partes = urlsplit(texto if "://" in texto else "https://" + texto)
        puerto = f":{partes.port}" if partes.port else ""
    except ValueError:
        return None
    nombre = (partes.hostname or "").lower()
    ruta = partes.path.lower()
    if (ruta and not re.fullmatch(r"/[a-z0-9-]{1,40}", ruta)) or partes.query or partes.fragment or partes.username or not re.fullmatch(r"[a-z0-9.-]{3,200}", nombre):
        return None
    if partes.scheme == "https" or (partes.scheme == "http" and nombre in LOCALES):
        return f"{partes.scheme}://{nombre}{puerto}{ruta}"
    return None


@dataclass
class Charla:
    """Un móvil conectado."""

    id: bytes
    tunel: Tunel
    movil: dict = None  # lo que se guardó de él. None: aún no está emparejado
    orden: asyncio.Task = None
    firmas: dict = field(default_factory=dict)  # número de orden → a la espera de la huella
    ve_hasta: float = 0.0
    cara: int = 0  # la última carátula que tiene
    directo: asyncio.Task = None  # la pantalla en directo
    visto: asyncio.Event = field(default_factory=asyncio.Event)  # el móvil ha pintado otra vista
    vistos: deque = field(default_factory=deque)  # cuándo las ha ido pintando
    cual: int = 0  # qué pantalla está viendo, de izquierda a derecha
    sin_equipo: bool = True  # aún no sabe cómo está el ordenador
    mira: bool = False  # tiene abierta la hoja del ordenador
    maneja_hasta: float = 0.0  # hasta cuándo puede manejar el ordenador sin volver a poner la huella


class Movil:
    """Vive en el bucle de aiohttp. `avisar()` se llama cuando cambia algo de `estado`."""

    def __init__(self, avisar, voz, motor, musica, datos):
        self._avisar, self._voz, self._motor, self._musica = avisar, voz, motor, musica
        self._mando = Mando()
        self._equipo = Equipo()
        self._fichero = datos / "movil.dat"
        self._ws = self._tarea = self._sesion = self._vigia = None
        self._charlas = {}  # id → Charla
        self._que, self._motivo = "sin_servidor", ""
        self._qr = None  # {secreto, hasta, dibujo}
        self._alta = None
        self._volumen = None
        self._yo, self._servidor, self._moviles = None, None, {}
        self._leer()

    # ── Lo que se guarda, cifrado por Windows ──

    def _leer(self):
        try:
            d = json.loads(cifrado.leer(self._fichero) or "")
            self._yo = Identidad(base64.b64decode(d["clave"]))
            self._servidor = d["servidor"] and leer_servidor(d["servidor"])
            self._moviles = {de_b64(i): m for i, m in d["moviles"].items()}
        except (ValueError, KeyError, TypeError, AttributeError):
            self._yo, self._servidor, self._moviles = Identidad(), None, {}

    def _guardar(self):
        d = {
            "clave": base64.b64encode(self._yo.guardada()).decode(),
            "servidor": self._servidor,
            "moviles": {b64(i): m for i, m in self._moviles.items()},
        }
        cifrado.guardar(self._fichero, json.dumps(d))

    # ── Lo que se ve en «Por dentro» ──

    @property
    def estado(self):
        conectados = {c.id for c in self._charlas.values() if c.movil}
        qr = self._qr and {"dibujo": self._qr["dibujo"], "enlace": self._qr["enlace"], "quedan": max(0, round(self._qr["hasta"] - time.monotonic()))}
        return {
            "que": self._que,
            "motivo": self._motivo,
            "servidor": self._servidor and self._servidor.removeprefix("https://"),
            "moviles": [{"id": b64(i), "nombre": m["nombre"], "desde": m["desde"], "conectado": i in conectados} for i, m in self._moviles.items()],
            "qr": qr,
        }

    def _poner(self, que, motivo=""):
        if (que, motivo) != (self._que, self._motivo):
            self._que, self._motivo = que, motivo
            self._avisar()

    # ── Encender, elegir servidor y emparejar ──

    def empezar(self):
        if self._servidor and self._tarea is None:
            self._tarea = asyncio.create_task(self._mantener())

    async def _parar(self):
        if self._tarea is not None:
            self._tarea.cancel()
            await asyncio.gather(self._tarea, return_exceptions=True)
            self._tarea = None

    async def cerrar(self):
        await self._parar()
        if self._sesion is not None:
            await self._sesion.close()

    async def poner_servidor(self, direccion, alta):
        """Entra en ese servidor y se queda con él. Devuelve qué ha ido mal, o None."""
        servidor = leer_servidor(direccion)
        if servidor is None:
            return "Esa dirección no vale. Es algo como batuta.duckdns.org o midominio.org/batuta."
        await self._parar()
        self._alta = alta.strip()
        try:
            ws = await self._entrar(servidor)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            self.empezar()
            return "No llego a ese servidor."
        except Roto as motivo:
            self.empezar()
            return str(motivo)
        finally:
            self._alta = None
        await ws.close()
        if servidor != self._servidor:
            self._moviles = {}  # estaban dados de alta en el otro
        self._servidor = servidor
        self._guardar()
        self.empezar()
        return None

    async def quitar_servidor(self):
        for movil in list(self._moviles):
            await self.desvincular(b64(movil))
        await self._parar()
        self._servidor, self._qr = None, None
        self._guardar()
        self._poner("sin_servidor")
        self._avisar()

    async def emparejar(self):
        """Un código nuevo. El secreto solo viaja por la cámara del móvil: el servidor nunca lo ve."""
        if self._ws is None:
            return
        secreto = secrets.token_bytes(16)
        sitio = self._servidor.removeprefix("https://")
        enlace = f"batuta://emparejar?s={sitio}&p={b64(self._yo.id)}&c={b64(secreto)}"
        self._qr = {"secreto": secreto, "hasta": time.monotonic() + QR, "enlace": enlace, "dibujo": segno.make(enlace, error="m").svg_inline(border=0, omitsize=True)}
        pase = b64(sha256(b"batuta-pase" + secreto).digest())
        await self._decir({"t": "pase", "pase": b64(sha256(pase.encode()).digest())})
        self._avisar()
        asyncio.get_running_loop().call_later(QR, self._caduca, secreto)

    def _caduca(self, secreto):
        if self._qr and self._qr["secreto"] == secreto:
            self._qr = None
            self._avisar()

    async def no_emparejar(self):
        self._qr = None
        await self._decir({"t": "pase", "pase": None})
        self._avisar()

    async def desvincular(self, cual):
        try:
            movil = de_b64(cual)
        except ValueError:
            return
        if self._moviles.pop(movil, None) is None:
            return
        self._guardar()  # lo primero: aunque el servidor no conteste, aquí ya no manda
        self._colgar(movil)
        await self._decir({"t": "fuera", "id": cual})
        self._avisar()

    # ── La conexión con el servidor ──

    async def _entrar(self, servidor):
        """Se presenta firmando. Devuelve la conexión, ya dentro."""
        if self._sesion is None:
            self._sesion = aiohttp.ClientSession()
        ws = await self._sesion.ws_connect(servidor + "/ws", heartbeat=25, max_msg_size=MAXIMO + 1024, timeout=aiohttp.ClientWSTimeout(ws_close=3))
        try:
            reto = await self._recibir(ws)
            mensaje = f"batuta-entrar-1\n{servidor.split('://')[1]}\npc\n{reto.get('reto')}"
            soy = {"t": "soy", "tipo": "pc", "clave": base64.b64encode(self._yo.publica).decode(), "firma": base64.b64encode(self._yo.firmar(mensaje.encode())).decode()}
            await ws.send_json({**soy, **({"alta": self._alta} if self._alta else {})})
            if (await self._recibir(ws)).get("t") != "dentro":
                raise Roto("El servidor no contesta lo que debería.")
            return ws
        except BaseException:
            await ws.close()
            raise

    @staticmethod
    async def _recibir(ws):
        m = await asyncio.wait_for(ws.receive(), 10)
        if m.type == aiohttp.WSMsgType.TEXT:
            try:
                d = json.loads(m.data)
                if isinstance(d, dict):
                    return d
            except ValueError:
                pass
        raise Roto(NO_ENTRA.get(m.extra, "El servidor no deja entrar.") if m.type == aiohttp.WSMsgType.CLOSE else "El servidor no contesta lo que debería.")

    async def _mantener(self):
        """Siempre conectado. Si se corta, vuelve: al segundo, y cada vez más tarde, hasta medio minuto."""
        espera = 1
        while True:
            self._poner("conectando", self._motivo)
            try:
                self._ws = await self._entrar(self._servidor)
                espera = 1
                self._poner("dentro")
                async for m in self._ws:
                    if m.type == aiohttp.WSMsgType.TEXT:
                        self._del_servidor(json.loads(m.data))
                    elif m.type == aiohttp.WSMsgType.BINARY and len(m.data) > 33:
                        await self._sobre(m.data[:32], m.data[32:])
                self._poner("conectando", "Se ha cortado.")
            except Roto as motivo:
                self._poner("fallo", str(motivo))
                espera = 30
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                self._poner("fallo", "No llego al servidor.")
            finally:
                ws, self._ws, self._qr = self._ws, None, None
                for movil in list(self._charlas):
                    self._colgar(movil)
                if ws is not None:
                    await ws.close()
            await asyncio.sleep(espera)
            espera = min(espera * 2, 30)

    async def _decir(self, mensaje):
        if self._ws is not None:
            try:
                await self._ws.send_json(mensaje)
            except (ConnectionError, aiohttp.ClientError):
                pass  # se ha cortado: ya volverá

    def _del_servidor(self, m):
        if isinstance(m, dict) and m.get("t") == "movil" and m.get("conectado") is False:
            self._colgar(de_b64(str(m.get("id"))))

    def _colgar(self, movil):
        charla = self._charlas.pop(movil, None)
        if charla is None:
            return
        self._mando.soltar()
        for tarea in (charla.orden, charla.directo):
            if tarea is not None:
                tarea.cancel()  # si estaba a punto de apagar, ya no; y la pantalla deja de salir
        if self._vigia is not None and not self._charlas:
            self._vigia.cancel()
            self._vigia = None
        self._avisar()

    # ── Lo que llega de un móvil ──

    async def _sobre(self, movil, datos):
        try:
            if datos[:1] == b"\x01":
                self._colgar(movil)
                self._charlas[movil] = Charla(movil, Tunel(self._yo, movil))
            charla = self._charlas.get(movil)
            if charla is None:
                return
            if datos[:1] != b"\x09":
                respuesta = charla.tunel.saludo(datos)
                if respuesta:
                    await self._ws.send_bytes(movil + respuesta)
                elif movil in self._moviles:
                    await self._recibir_movil(charla)
                return
            mensaje, adjunto = charla.tunel.abrir_sobre(datos)
            if charla.movil is not None:
                await self._atender(charla, mensaje, adjunto)
            elif mensaje.get("t") == "emparejar":
                await self._aceptar(charla, mensaje)
            else:
                raise Roto("sin emparejar")
        except Roto:
            self._colgar(movil)  # el móvil lo nota y vuelve a empezar

    async def _mandar(self, charla, mensaje, adjunto=b""):
        if self._ws is None or self._charlas.get(charla.id) is not charla:
            return
        try:
            await self._ws.send_bytes(charla.id + charla.tunel.cerrar_sobre(mensaje, adjunto))
        except (ConnectionError, aiohttp.ClientError):
            pass

    async def _aceptar(self, charla, m):
        """El móvil demuestra que ha visto el código, y deja la clave que solo abre su huella."""
        qr = self._qr
        try:
            huella, prueba = base64.b64decode(m["huella"]), base64.b64decode(m["prueba"])
        except (KeyError, ValueError, TypeError):
            raise Roto("le falta algo") from None
        if qr is None or time.monotonic() > qr["hasta"] or not compare_digest(prueba, sello(qr["secreto"], charla.tunel.guion, huella)):
            raise Roto("no ha visto el código")
        self._qr = None
        nombre = re.sub(r"[^\w .,()+'-]", "", str(m.get("nombre") or ""))[:40].strip() or "Móvil"
        self._moviles[charla.id] = {"nombre": nombre, "huella": base64.b64encode(huella).decode(), "desde": time.time()}
        self._guardar()
        await self._decir({"t": "alta", "id": b64(charla.id)})
        await self._mandar(charla, {"t": "emparejado"})
        await self._recibir_movil(charla)

    async def _recibir_movil(self, charla):
        charla.movil = self._moviles[charla.id]
        await asyncio.to_thread(self._musica.empezar)
        await self._mandar(charla, await self._como_va())
        await self._mandar_musica(charla)
        if self._vigia is None:
            self._vigia = asyncio.create_task(self._vigilar())
        self._avisar()

    async def _como_va(self):
        self._volumen = await asyncio.to_thread(self._voz.leer)
        return {"t": "estado", "nombre": socket.gethostname(), **self._cambia()}

    def _cambia(self):
        return {"volumen": None if self._volumen is None else round(self._volumen, 2), "camara": self._motor.encendido, "bloqueado": pantalla.bloqueada(), "groq": self._voz.estado["clave"]}

    async def _vigilar(self):
        antes, vez = self._cambia(), 0
        while True:
            await asyncio.sleep(MIRAR if vez else 0.5)  # el primero, pronto: el procesador y la red se miden entre dos vistazos
            vez += 1
            if self._emparejadas():
                await self._contar_equipo([c for c in self._emparejadas() if c.mira or c.sin_equipo or vez % EQUIPO_CADA == 0])
            self._volumen = await asyncio.to_thread(self._voz.leer)
            ahora = self._cambia()
            if ahora != antes:
                antes = ahora
                for charla in self._emparejadas():
                    await self._mandar(charla, {"t": "estado", "nombre": socket.gethostname(), **ahora})

    async def _contar_equipo(self, charlas):
        """Batería, red, procesador… Si algo no se puede leer, el móvil se queda sin ello y ya está."""
        if not charlas:
            return
        try:
            equipo = await asyncio.to_thread(self._equipo.leer)
        except (OSError, ValueError):
            return
        for charla in charlas:
            charla.sin_equipo = False
            await self._mandar(charla, {"t": "equipo", **equipo})

    def _emparejadas(self):
        return [c for c in self._charlas.values() if c.movil]

    def suena(self):
        """Ha cambiado la música."""
        for charla in self._emparejadas():
            asyncio.ensure_future(self._mandar_musica(charla))

    async def _mandar_musica(self, charla):
        musica = self._musica.ahora()
        foto = musica.pop("caratula", "")
        cara = hash(foto) if foto else 0
        adjunto = base64.b64decode(foto.split(",", 1)[1]) if foto and cara != charla.cara else b""
        charla.cara = cara
        await self._mandar(charla, {"t": "musica", **musica, "cara": bool(foto)}, adjunto)

    async def _atender(self, charla, m, adjunto):
        que, n = m.get("t"), m.get("n")
        if que == "musica" and m.get("que") in MUSICA:
            self._musica.ordenar(m["que"], m.get("valor"))
        elif que == "volumen" and isinstance(m.get("valor"), (int, float)):
            self._volumen = min(max(float(m["valor"]), 0.0), 1.0)
            await asyncio.to_thread(self._voz.poner, self._volumen)
        elif que == "firma" and n in charla.firmas and not charla.firmas[n].done():
            charla.firmas[n].set_result(m.get("firma"))
        elif que == "equipo":
            charla.mira = m.get("si") is True
            if charla.mira:
                await self._contar_equipo([charla])
        elif que == "visto":
            charla.vistos.append(time.monotonic())
            charla.visto.set()
        elif que == "directo" and isinstance(n, int):
            if charla.directo is not None:
                charla.directo.cancel()
            charla.directo = None
            self._mando.soltar()  # que no se quede un botón apretado a medio arrastrar
            if m.get("si") is True:
                cual = m.get("pantalla")
                charla.directo = asyncio.create_task(self._directo(charla, n, cual if isinstance(cual, int) else charla.cual))
        elif que == "manejar" and isinstance(n, int):
            if charla.orden is not None and not charla.orden.done():
                charla.orden.cancel()
            charla.orden = asyncio.create_task(self._manejar(charla, n))
        elif que == "mando":
            vale = charla.directo is not None and not charla.directo.done() and time.monotonic() < min(charla.maneja_hasta, charla.ve_hasta)
            if vale:  # solo sobre lo que está viendo, y con la huella de manejar puesta
                cajas = pantalla.pantallas()
                self._mando.ejecutar(cajas[min(charla.cual, len(cajas) - 1)], m)
        elif que == "adios":  # el móvil se ha desvinculado él solo
            await self.desvincular(b64(charla.id))
        elif que == "no":
            if n in charla.firmas and not charla.firmas[n].done():
                charla.firmas[n].set_result(None)
            else:
                self._voz.parar_cuenta()
        elif que in ("orden", "accion", "captura") and isinstance(n, int):
            if charla.orden is not None and not charla.orden.done():
                charla.orden.cancel()
            charla.orden = asyncio.create_task(self._hacer(charla, que, n, m, adjunto))

    # ── Hacer lo que pide ──

    async def _hacer(self, charla, que, n, m, sonido):
        async def decir_paso(paso, adjunto=b"", **mas):
            await self._mandar(charla, {"t": "orden", "n": n, "paso": paso, **mas}, adjunto)

        async def preguntar(permiso):
            if not await self._huella(charla, n, permiso.pregunta):
                return False
            if not permiso.espera:
                return True

            return await self._voz.contar_para_movil(permiso, lambda segundos: decir_paso("cuenta", texto=permiso.aviso, quedan=segundos))

        try:
            if que == "captura":
                await self._captura(charla, n, decir_paso)
                return
            if que == "accion":
                dicho = {c: m.get(c) for c in ("que", "texto", "donde", "numero")}
            elif sonido:
                dicho = sonido[: FRASE & ~1]
            else:
                dicho = str(m.get("texto") or "").strip()[:500]
            # Una sola conversación: lo que hablas desde el móvil y aquí sigue el mismo hilo
            pide, respuesta, en_alto, hecho = await self._voz.encargo(
                dicho, self._voz.recuerdo(), preguntar, lambda pide: decir_paso("oido", texto=pide)
            )
            if pide:
                self._voz.anotar(pide, respuesta)
            await decir_paso("fin", texto=respuesta, hecho=hecho)
            if en_alto and m.get("alto") is True:
                mp3 = await decir(respuesta, VOCES[self._voz.gustos["voz"]])
                if mp3:
                    await decir_paso("voz", mp3)
        except Fallo as fallo:
            await decir_paso("fin", texto=str(fallo), hecho=[], mal=True)

    async def _huella(self, charla, n, para):
        """Pide al móvil que firme justo esto. Solo puede si alguien pone el dedo."""
        reto = secrets.token_urlsafe(24)
        firma = charla.firmas[n] = asyncio.get_running_loop().create_future()
        await self._mandar(charla, {"t": "orden", "n": n, "paso": "huella", "texto": para, "reto": reto})
        try:
            datos = base64.b64decode(await asyncio.wait_for(firma, HUELLA) or "")
        except (asyncio.TimeoutError, ValueError, TypeError):
            return False
        finally:
            charla.firmas.pop(n, None)
        mensaje = f"batuta-huella-1\n{b64(self._yo.id)}\n{para}\n{reto}"
        return firmado(base64.b64decode(charla.movil["huella"]), mensaje.encode(), datos)

    async def _manejar(self, charla, n):
        """Manejar pide su propia huella: ver la pantalla no es lo mismo que poder tocarla."""
        if time.monotonic() > charla.maneja_hasta:
            if not await self._huella(charla, n, "Manejar el ordenador"):
                await self._mandar(charla, {"t": "orden", "n": n, "paso": "fin", "texto": "Sin la huella no se puede manejar.", "hecho": [], "mal": True})
                return
            charla.maneja_hasta = time.monotonic() + PANTALLA
        await self._mandar(charla, {"t": "orden", "n": n, "paso": "manejar"})

    async def _directo(self, charla, n, cual=0):
        """La pantalla en directo: la primera vista entera y después solo los trozos que cambian, sin pasar de RITMO
        por segundo ni dejar más de EN_VUELO sin pintar en el móvil (cada una la confirma con «visto»). Calidad y
        tamaño se ajustan a lo que tarda en llegar. Con la huella, como una captura, y como mucho PANTALLA s."""

        async def decir_paso(paso, adjunto=b"", **mas):
            await self._mandar(charla, {"t": "orden", "n": n, "paso": paso, **mas}, adjunto)

        if time.monotonic() > charla.ve_hasta:
            if not await self._huella(charla, n, "Ver la pantalla"):
                await decir_paso("fin", texto="Sin la huella no la enseño.", hecho=[], mal=True)
                return
            charla.ve_hasta = time.monotonic() + PANTALLA
        emisor = pantalla.Emisor()
        vuelo = []  # cuándo salió cada vista que el móvil aún no ha pintado
        charla.vistos.clear()
        caja_antes, raton_antes = None, None
        while time.monotonic() < charla.ve_hasta and self._charlas.get(charla.id) is charla:
            t = time.monotonic()
            while charla.vistos and vuelo:
                emisor.tardo(charla.vistos.popleft() - vuelo.pop(0))
            charla.vistos.clear()
            if len(vuelo) >= EN_VUELO:
                charla.visto.clear()
                try:
                    await asyncio.wait_for(charla.visto.wait(), 3)
                except TimeoutError:  # se han perdido: se vuelve a empezar, y más ligera
                    emisor.tardo(3)
                    emisor.antes, vuelo = None, []
                continue
            cajas = pantalla.pantallas()
            charla.cual = min(max(cual, 0), len(cajas) - 1)
            caja = cajas[charla.cual]
            if caja != caja_antes:
                emisor.antes, caja_antes = None, caja
            imagen = await asyncio.to_thread(pantalla.captura, caja)
            if imagen is None:
                await decir_paso("fin", texto="El ordenador está bloqueado.", hecho=[], mal=True)
                return
            trozos, datos = await asyncio.to_thread(emisor.preparar, imagen)
            raton = pantalla.raton_en(caja)
            if trozos or raton != raton_antes:  # si solo se ha movido el ratón, va sin imagen
                raton_antes = raton
                if trozos:
                    vuelo.append(time.monotonic())
                await decir_paso("marco", datos, trozos=trozos, lienzo=emisor.lienzo, pantallas=len(cajas), cual=charla.cual, raton=raton)
            await asyncio.sleep(max(0.0, 1 / RITMO - (time.monotonic() - t)))
        await decir_paso("fin", texto="Para seguir viéndola, vuelve a poner la huella.", hecho=[])

    async def _captura(self, charla, n, decir_paso):
        if time.monotonic() > charla.ve_hasta:
            if not await self._huella(charla, n, "Ver la pantalla"):
                await decir_paso("fin", texto="Sin la huella no la enseño.", hecho=[], mal=True)
                return
            charla.ve_hasta = time.monotonic() + PANTALLA
        jpg = await asyncio.to_thread(pantalla.foto)
        if jpg is None:
            await decir_paso("fin", texto="El ordenador está bloqueado.", hecho=[], mal=True)
        else:
            await decir_paso("captura", jpg)
