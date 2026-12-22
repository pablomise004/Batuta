"""Groq: pasa tu frase a texto y decide qué hacer. Solo se le manda lo que dices después de llamarle."""

import asyncio
import io
import json
import wave
from datetime import datetime

import aiohttp

import ordenes
from consultas import Consultas, dentro_de

DIRECCION = "https://api.groq.com/openai/v1"

# Cada modelo tiene su propio límite al día: si se acaba el de uno, sigue el siguiente
OYEN = ("whisper-large-v3-turbo", "whisper-large-v3")
PIENSAN = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b")

# Solo nombres sueltos, para que los escriba bien. Con «Oye Windows» aquí, lo oiría donde no está
NOMBRES = "Claude, Windows, Groq, Chrome, YouTube, Spotify, WhatsApp, Discord, ChatGPT, Batuta, Claude."
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

ESQUEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["conmigo", "respuesta", "acciones"],
    "properties": {
        "conmigo": {"type": "boolean"},
        "respuesta": {"type": "string"},
        "acciones": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["que", "texto", "donde", "numero"],
                "properties": {
                    "que": {"type": "string", "enum": list(ordenes.QUE_HACE)},
                    "texto": {"type": "string"},
                    "donde": {"type": "string"},
                    "numero": {"type": "integer"},
                },
            },
        },
    },
}


class Fallo(Exception):
    """Algo que hay que contarle a quien lo usa, ya con sus palabras."""


def cuentas(quedan):
    """Para que sepa contestar si le preguntan cuántas consultas quedan."""
    partes = [
        f"{sum(d['quedan'] for m, d in quedan.items() if m in modelos)} para {que}"
        for modelos, que in ((OYEN, "oír"), (PIENSAN, "contestar"))
        if any(m in quedan for m in modelos)
    ]
    if not partes:
        return "Aún no sabes cuántas consultas de Groq quedan hoy."
    return (
        f"A las cuentas de Groq les quedan hoy, como poco, {' y '.join(partes)}. "
        "Cada orden gasta una de cada."
    )


SEGUIDO = """
Esta última frase la has oído justo después de contestar, SIN que te vuelvan a llamar. Puede ser la persona que sigue
hablando contigo, o puede ser un vídeo, la tele, una canción u otra gente. Pon «conmigo» en false, sin respuesta ni
acciones, si suena a narración, a anuncio, a diálogo entre otros, a despedida de vídeo («gracias por ver el vídeo»,
«suscríbete»), a un trozo suelto sin relación con lo que hablabais, o si dudas. Ponlo en true si es una orden, una
pregunta o una respuesta que encaja con vuestra charla."""


def instrucciones(ahora, quedan={}, seguido=False):
    hora = f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}, {ahora:%H:%M}"
    lista = "\n".join(f"- {que}: {para}" for que, para in ordenes.QUE_HACE.items())
    return f"""Eres Batuta, el asistente de voz de un ordenador con Windows 11. Es {hora}.

Te llega lo que ha dicho la persona, pasado a texto: puede tener alguna palabra mal oída.

«conmigo» dice si te hablan a ti. Casi siempre true.
«respuesta» se lee en voz alta: español de España, natural y directo, sin listas, símbolos, asteriscos ni emojis.
Normalmente una o dos frases. Si pide que expliques, cuentes o enumeres algo, alárgate lo que haga falta (hasta unas
diez frases), en prosa hablada: «puedo abrir programas, buscar en Google…», nunca con guiones ni números de lista.
«acciones» es lo que hay que hacer, en orden. Vacía si solo pregunta algo. Solo existen estas:
{lista}
Deja en "" o 0 los campos que no uses.

- Si pide abrir una página o buscar algo, usa una sola acción web o buscar, sin abrir antes el navegador. Si nombra un navegador, va en «donde» de web; en buscar, «donde» es el sitio.
- Con acciones, la respuesta es muy corta: «Abriendo YouTube».
- No preguntes si está seguro de apagar o cerrar: eso ya lo pregunta la aplicación.
- La persona usa mucho Claude, un programa. El que pasa la voz a texto lo escribe mal: Claudia, Cloud, Claudio, Clod, Klaus… Si habla de abrir, cerrar, mover o minimizar algo así, es «Claude».
- Si solo quiere que te calles o que dejes de escuchar, usa callar, con la respuesta vacía. «Para» o «pausa» hablando de música o de un vídeo es musica.
- Nunca digas que has hecho algo que no está en la lista. Si no se puede, dilo.
- No tienes internet: para el tiempo, las noticias, precios o resultados, busca en Google con la acción buscar.
- {cuentas(quedan)} Dilo solo si lo pregunta.
- Si lo que llega no tiene sentido o no va contigo, di que no lo has entendido y no hagas nada.{SEGUIDO if seguido else ""}"""


def en_wav(sonido):
    fichero = io.BytesIO()
    with wave.open(fichero, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(sonido)
    return fichero.getvalue()


class Cerebro:
    def __init__(self, consultas=None, direccion=DIRECCION):
        self._direccion = direccion
        self._sesion = None
        self.claves = []
        self.cuenta = 0
        self.clave = None  # la activa; se mantiene al cambiar de cuenta
        if consultas is None:
            self.por_cuenta = [Consultas()]
        elif isinstance(consultas, Consultas):
            self.por_cuenta = [consultas]
        else:
            self.por_cuenta = list(consultas)

    @property
    def consultas(self):
        """Cupo de la cuenta activa (para el resto del programa)."""
        return self.por_cuenta[self.cuenta]

    def _activar(self, i):
        self.cuenta = i
        self.clave = self.claves[i] if 0 <= i < len(self.claves) else None

    def poner_claves(self, claves, carpeta_consultas=None):
        """Guarda la lista de claves y crea un Consultas por cuenta si hace falta."""
        self.claves = [c.strip() for c in claves if c and c.strip()]
        while len(self.por_cuenta) < max(len(self.claves), 1):
            i = len(self.por_cuenta)
            fichero = None
            if carpeta_consultas is not None:
                fichero = carpeta_consultas / f"consultas-{i}.json"
            self.por_cuenta.append(Consultas(fichero))
        self._activar(0 if self.claves else -1)

    def ahora_juntas(self):
        """Suma lo que queda en todas las cuentas, por modelo."""
        juntas = {}
        for c in self.por_cuenta:
            for m, d in c.ahora().items():
                if m not in juntas:
                    juntas[m] = dict(d)
                else:
                    juntas[m]["quedan"] += d["quedan"]
                    juntas[m]["de"] += d["de"]
                    juntas[m]["llenas_en"] = min(juntas[m]["llenas_en"], d["llenas_en"])
                    juntas[m]["espera"] = min(juntas[m]["espera"], d["espera"])
        return juntas

    async def _pedir(self, camino, **cuerpo):
        if self._sesion is None:
            self._sesion = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20, connect=6))
        metodo = self._sesion.post if cuerpo else self._sesion.get
        try:
            async with metodo(
                self._direccion + camino,
                headers={"Authorization": f"Bearer {self.clave}"},
                **cuerpo,
            ) as r:
                datos = await r.json(content_type=None)
                return r.status, datos if isinstance(datos, dict) else {}, r.headers
        except asyncio.TimeoutError:
            raise Fallo("Groq tarda demasiado. Prueba otra vez.") from None
        except (aiohttp.ClientError, ValueError):
            raise Fallo("No llego a Groq. ¿Hay internet?") from None

    async def _con_alguno(self, modelos, camino, cuerpo):
        """Prueba cuentas y, en cada una, los modelos en orden."""
        estado = 429
        if not self.claves:
            raise Fallo("Falta la clave de Groq. Se pone en Por dentro.")

        inicio = self.cuenta if 0 <= self.cuenta < len(self.claves) else 0
        for vuelta in range(len(self.claves)):
            i = (inicio + vuelta) % len(self.claves)
            self._activar(i)
            cupo = self.por_cuenta[i]

            for modelo in filter(cupo.puede, modelos):
                estado, datos, cabeceras = await self._pedir(camino, **cuerpo(modelo))
                cupo.apuntar(modelo, estado, cabeceras)

                if estado == 200:
                    return datos
                if estado == 401:
                    # esta clave no vale: pasa a la siguiente cuenta
                    break
                motivo = datos.get("error") if isinstance(datos.get("error"), dict) else {}
                print(
                    f"Groq, cuenta {i + 1}, {modelo}: {estado} {str(motivo.get('message', ''))[:200]}",
                    flush=True,
                )

        if estado == 429:
            espera = min(c.vuelven(modelos) for c in self.por_cuenta)
            raise Fallo(f"Se han acabado las consultas de Groq. Vuelven en {dentro_de(espera)}.")
        if estado == 401:
            raise Fallo("Groq no acepta tu clave. Cámbiala en Por dentro.")
        raise Fallo("Groq no ha podido contestar. Prueba otra vez.")

    async def vale(self, clave):
        """Si Groq acepta esta clave. No gasta consultas."""
        antes, self.clave = self.clave, clave
        try:
            estado, _, _ = await self._pedir("/models")
        except Fallo:
            self.clave = antes
            raise
        if estado != 200:
            self.clave = antes
        return estado == 200

    async def oir(self, sonido):
        audio = en_wav(sonido)

        def cuerpo(modelo):
            f = aiohttp.FormData()
            f.add_field("file", audio, filename="frase.wav", content_type="audio/wav")
            for campo, valor in {
                "model": modelo,
                "language": "es",
                "temperature": "0",
                "response_format": "json",
                "prompt": NOMBRES,
            }.items():
                f.add_field(campo, valor)
            return {"data": f}

        datos = await self._con_alguno(OYEN, "/audio/transcriptions", cuerpo)
        return str(datos.get("text", "")).strip()

    async def pensar(self, frase, antes=(), seguido=False):
        """`antes` son las últimas (frase, respuesta). Devuelve qué decir y la lista de acciones.

        `seguido`: nadie le ha llamado para decir esto. Si parece que no iba con él, qué decir es None."""
        mensajes = [{"role": "system", "content": instrucciones(datetime.now(), self.ahora_juntas(), seguido)}]
        for suya, mia in antes:
            mensajes += [{"role": "user", "content": suya}, {"role": "assistant", "content": mia}]
        mensajes.append({"role": "user", "content": frase})

        def cuerpo(modelo):
            pide = {
                "model": modelo,
                "messages": mensajes,
                "temperature": 0.2,
                "max_completion_tokens": 1200,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "orden", "strict": True, "schema": ESQUEMA},
                },
            }
            if "gpt-oss" in modelo:
                pide["reasoning_effort"] = "low"
            return {"json": pide}

        datos = await self._con_alguno(PIENSAN, "/chat/completions", cuerpo)
        try:
            dicho = json.loads(datos["choices"][0]["message"]["content"])
            respuesta, acciones = dicho["respuesta"], dicho["acciones"]
        except (KeyError, IndexError, TypeError, ValueError):
            raise Fallo("No he entendido la respuesta de Groq. Prueba otra vez.") from None
        if not isinstance(respuesta, str) or not isinstance(acciones, list):
            raise Fallo("No he entendido la respuesta de Groq. Prueba otra vez.")
        if seguido and dicho.get("conmigo") is False:
            return None, []
        return respuesta.strip()[:1500], [a for a in acciones if isinstance(a, dict)][: ordenes.MUCHAS]

    async def cerrar(self):
        if self._sesion is not None:
            await self._sesion.close()