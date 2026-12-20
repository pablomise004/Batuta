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
NOMBRES = "Windows, Groq, Chrome, YouTube, Spotify, WhatsApp, Batuta."
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")

ESQUEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["respuesta", "acciones"],
    "properties": {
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
    partes = [f"{sum(d['quedan'] for m, d in quedan.items() if m in modelos)} para {que}" for modelos, que in ((OYEN, "oír"), (PIENSAN, "contestar")) if any(m in quedan for m in modelos)]
    return f"A la cuenta de Groq le quedan hoy, como poco, {' y '.join(partes)}. Cada orden gasta una de cada." if partes else "Aún no sabes cuántas consultas de Groq quedan hoy."


def instrucciones(ahora, quedan={}):
    hora = f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}, {ahora:%H:%M}"
    lista = "\n".join(f"- {que}: {para}" for que, para in ordenes.QUE_HACE.items())
    return f"""Eres Batuta, el asistente de voz de un ordenador con Windows 11. Es {hora}.
Te llega lo que ha dicho la persona, pasado a texto: puede tener alguna palabra mal oída.

«respuesta» se lee en voz alta: español de España, natural y directo, una o dos frases, sin listas, símbolos ni emojis.
«acciones» es lo que hay que hacer, en orden. Vacía si solo pregunta algo. Solo existen estas:
{lista}
Deja en "" o 0 los campos que no uses.

- Si pide abrir una página o buscar algo, usa una sola acción web o buscar, sin abrir antes el navegador. Si nombra un navegador, va en «donde» de web; en buscar, «donde» es el sitio.
- Con acciones, la respuesta es muy corta: «Abriendo YouTube».
- No preguntes si está seguro de apagar o cerrar: eso ya lo pregunta la aplicación.
- Nunca digas que has hecho algo que no está en la lista. Si no se puede, dilo.
- No tienes internet: para el tiempo, las noticias, precios o resultados, busca en Google con la acción buscar.
- {cuentas(quedan)} Dilo solo si lo pregunta.
- Si lo que llega no tiene sentido o no va contigo, di que no lo has entendido y no hagas nada."""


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
        self.clave = None
        self.consultas = consultas or Consultas()

    async def _pedir(self, camino, **cuerpo):
        if self._sesion is None:
            self._sesion = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20, connect=6))
        metodo = self._sesion.post if cuerpo else self._sesion.get
        try:
            async with metodo(self._direccion + camino, headers={"Authorization": f"Bearer {self.clave}"}, **cuerpo) as r:
                datos = await r.json(content_type=None)
                return r.status, datos if isinstance(datos, dict) else {}, r.headers
        except asyncio.TimeoutError:
            raise Fallo("Groq tarda demasiado. Prueba otra vez.") from None
        except (aiohttp.ClientError, ValueError):
            raise Fallo("No llego a Groq. ¿Hay internet?") from None

    async def _con_alguno(self, modelos, camino, cuerpo):
        """Prueba los modelos en orden, hasta que uno pueda."""
        estado = 429
        for modelo in filter(self.consultas.puede, modelos):
            estado, datos, cabeceras = await self._pedir(camino, **cuerpo(modelo))
            self.consultas.apuntar(modelo, estado, cabeceras)
            if estado == 200:
                return datos
            if estado == 401:
                raise Fallo("Groq no acepta tu clave. Cámbiala en Por dentro.")
            motivo = datos.get("error") if isinstance(datos.get("error"), dict) else {}
            print(f"Groq, {modelo}: {estado} {str(motivo.get('message', ''))[:200]}", flush=True)  # va a registro.txt
        if estado == 429:
            raise Fallo(f"Se han acabado las consultas de Groq. Vuelven en {dentro_de(self.consultas.vuelven(modelos))}.")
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
            for campo, valor in {"model": modelo, "language": "es", "temperature": "0", "response_format": "json", "prompt": NOMBRES}.items():
                f.add_field(campo, valor)
            return {"data": f}

        datos = await self._con_alguno(OYEN, "/audio/transcriptions", cuerpo)
        return str(datos.get("text", "")).strip()

    async def pensar(self, frase, antes=()):
        """`antes` son las últimas (frase, respuesta). Devuelve qué decir y la lista de acciones."""
        mensajes = [{"role": "system", "content": instrucciones(datetime.now(), self.consultas.ahora())}]
        for suya, mia in antes:
            mensajes += [{"role": "user", "content": suya}, {"role": "assistant", "content": mia}]
        mensajes.append({"role": "user", "content": frase})

        def cuerpo(modelo):
            pide = {
                "model": modelo,
                "messages": mensajes,
                "temperature": 0.2,
                "max_completion_tokens": 1200,
                "response_format": {"type": "json_schema", "json_schema": {"name": "orden", "strict": True, "schema": ESQUEMA}},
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
        return respuesta.strip()[:600], [a for a in acciones if isinstance(a, dict)][: ordenes.MUCHAS]

    async def cerrar(self):
        if self._sesion is not None:
            await self._sesion.close()
