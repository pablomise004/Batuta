"""Arranca Batuta: el motor de manos y la página que lo enseña.

    python batuta.py            abre la ventana flotante (o el visor, si no está instalada)
    python batuta.py --no-abrir no abre el visor en ningún caso
    python batuta.py --sin-isla no abre la ventana flotante
"""

import argparse
import asyncio
import base64
import ctypes
import errno
import json
import math
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

# Antes de cargar nada: memoria que se reserva y aquí no sirve. Son 480 MB por tener un hilo de cálculo por
# núcleo, y 210 MB por preparar la tarjeta gráfica para algo que no la usa.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OPENCV_OPENCL_RUNTIME", "disabled")

from aiohttp import WSMsgType, web

import registro
from grabacion import Grabadora
from motor import Motor
from movil import Movil
from musica import Musica
from volumen import Volumen, vigilar_el_cero
from voz import VOCES, Voz, decir

PUERTO = int(os.environ.get("BATUTA_PUERTO") or 8777)  # otro, solo para probar sin tocar la instalada
WEB = Path(__file__).parent / "web"
ISLA = Path(__file__).parent / "isla"
# Instalada como aplicación, lo tuyo se guarda aparte para que no se pierda al actualizarla
DATOS = Path(os.environ.get("BATUTA_DATOS") or Path(__file__).parent)
FALLOS = DATOS / "fallos"
GRABACIONES = DATOS / "grabaciones"
AJUSTES = DATOS / "ajustes.json"
# La cámara viaja por aquí: solo se acepta a esta página, en este ordenador.
# Sin esta comprobación, cualquier web abierta en el navegador podría conectarse.
ANFITRIONES = {f"localhost:{PUERTO}", f"127.0.0.1:{PUERTO}"}
ESPERA_SIN_NADIE = 4  # segundos sin página abierta antes de apagar la cámara


class Difusor:
    """Guarda el último fotograma y avisa a las páginas. Si una va lenta, se salta fotogramas."""

    def __init__(self):
        self.bucle = None
        self.poner({"camara": "apagada", "raton": False})
        self.avisos = set()
        self.version = self.version_musica = self.version_voz = self.version_movil = self.version_salud = 0
        self.salud = None
        self.al_cambiar_musica = lambda: None

    @staticmethod
    def _empaquetar(estado, jpg):
        texto = json.dumps(estado, separators=(",", ":")).encode()
        return len(texto).to_bytes(4, "little") + texto + jpg

    def poner(self, estado, jpg=b"", mini=b""):
        self._estado, self._imagenes, self._hechos = estado, {"grande": jpg, "mini": mini, "": b""}, {}

    def paquete(self, imagen=""):
        """El estado con la imagen grande, con ella en pequeño o sin ella. Solo se prepara lo que alguien pide."""
        if imagen not in self._hechos:
            self._hechos[imagen] = self._empaquetar(self._estado, self._imagenes[imagen])
        return self._hechos[imagen]

    def publicar(self, estado, jpg, mini):  # lo llama el hilo del motor
        if self.bucle and not self.bucle.is_closed():
            self.bucle.call_soon_threadsafe(self._repartir, estado, jpg, mini)

    def avisar(self):  # ha cambiado la música: lo llama su hilo
        if self.bucle and not self.bucle.is_closed():
            self.bucle.call_soon_threadsafe(self._cambia_la_musica)

    def _cambia_la_musica(self):
        self.version_musica += 1
        self._despertar()
        self.al_cambiar_musica()

    def avisar_voz(self):  # esta ya vive en el bucle
        self.version_voz += 1
        self._despertar()

    def avisar_movil(self):
        self.version_movil += 1
        self._despertar()

    def contar(self, salud):
        self.salud = salud
        self.version_salud += 1
        self._despertar()

    def _despertar(self):
        for aviso in self.avisos:
            aviso.set()

    def _repartir(self, estado, jpg, mini):
        self.poner(estado, jpg, mini)
        self.version += 1
        self._despertar()


@web.middleware
async def solo_local(peticion, handler):
    if peticion.host not in ANFITRIONES:
        raise web.HTTPForbidden()
    respuesta = await handler(peticion)
    if not respuesta.prepared:  # el canal ya ha enviado sus cabeceras
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


async def portada(_):
    return web.FileResponse(WEB / "index.html")


async def canal(peticion):
    origen = peticion.headers.get("Origin", "")
    if origen.removeprefix("http://") not in ANFITRIONES:
        raise web.HTTPForbidden()
    difusor, motor, musica, voz, movil = (peticion.app[k] for k in ("difusor", "motor", "musica", "voz", "movil"))
    es_isla = "isla" in peticion.query
    viendo = not es_isla  # si tiene la cámara a la vista: solo entonces hace falta mandarle la imagen
    if not es_isla:
        peticion.app["contando"]["paginas"] += 1
        contar_salud(peticion.app)
    ws = web.WebSocketResponse(heartbeat=10)
    await ws.prepare(peticion)
    aviso = asyncio.Event()
    aviso.set()
    difusor.avisos.add(aviso)
    motor.con_isla = motor.con_isla or es_isla
    motor.visores += viendo
    voz.altavoces += es_isla
    if es_isla:
        await asyncio.to_thread(musica.empezar)

    async def enviar():
        oida = hablada = vista = llamado = contada = None
        dicho, ensenada = voz.audio and voz.audio[0], voz.carpeta[0]
        while not ws.closed:
            await aviso.wait()
            aviso.clear()
            if hablada != difusor.version_voz:
                hablada = difusor.version_voz
                await ws.send_str(json.dumps({"voz": voz.estado}))
            if not es_isla and contada != difusor.version_salud:
                contada = difusor.version_salud
                await ws.send_str(json.dumps({"salud": difusor.salud}))
            if llamado != difusor.version_movil:
                llamado = difusor.version_movil
                await ws.send_str(json.dumps({"movil": movil.estado}))
            if es_isla and ensenada != voz.carpeta[0]:
                ensenada = voz.carpeta[0]
                await ws.send_str(json.dumps({"carpeta": voz.carpeta[1]}))
            if es_isla and voz.audio and dicho != voz.audio[0]:
                dicho = voz.audio[0]
                await ws.send_str(json.dumps({"audio": voz.audio[1]}))
            if es_isla and oida != difusor.version_musica:
                oida = difusor.version_musica
                await ws.send_str(json.dumps({"musica": musica.ahora()}))
            if vista == difusor.version:
                continue
            vista = difusor.version
            await ws.send_bytes(difusor.paquete(("mini" if motor.con_mini else "") if es_isla else "grande" if viendo else ""))

    tarea = asyncio.create_task(enviar())
    graba = False  # si es esta página la que está grabando
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                orden = json.loads(msg.data)
            except ValueError:
                continue
            if not isinstance(orden, dict):
                continue
            if not es_isla and isinstance(orden.get("mirar"), bool):
                motor.visores += orden["mirar"] - viendo
                viendo = orden["mirar"]
            if isinstance(orden.get("camara"), bool):
                motor.encender(orden["camara"])
            if isinstance(orden.get("raton"), bool):
                motor.usar_raton(orden["raton"])
            if isinstance(orden.get("ajustes"), dict):
                cambiar_ajustes(motor, orden["ajustes"])
            if es_isla and isinstance(orden.get("imagen"), bool):
                motor.con_mini = orden["imagen"]
            if es_isla and isinstance(orden.get("musica"), str):
                musica.ordenar(orden["musica"], orden.get("valor"))
            if isinstance(orden.get("voz"), str):
                voz.ordenar(orden["voz"])
            if isinstance(orden.get("gustos_voz"), dict):
                voz.elegir(orden["gustos_voz"])
            if orden.get("probar") in VOCES:
                mp3 = await decir("Hola, soy Batuta. Así sueno cuando te contesto.", VOCES[orden["probar"]])
                if mp3:
                    await ws.send_str(json.dumps({"audio": base64.b64encode(mp3).decode()}))
            if isinstance(orden.get("clave"), str):  # vacía: la quita
                mal = await voz.poner_clave(orden["clave"]) if orden["clave"].strip() else voz.quitar_clave()
                await ws.send_str(json.dumps({"clave": mal or ""}))
            if isinstance(orden.get("ver_clave"), int):
                await ws.send_str(json.dumps({"clave_vista": {"i": orden["ver_clave"], "texto": voz.ver_clave(orden["ver_clave"]) or ""}}))
            if isinstance(orden.get("quitar_clave"), int):
                voz.quitar_una(orden["quitar_clave"])
            if isinstance(orden.get("movil"), str):
                await mandar_movil(ws, movil, orden)
            if orden.get("grabar") in ("empezar", "terminar", "borrar"):
                graba = orden["grabar"] == "empezar"
                if graba and orden.get("prueba") is not True:
                    motor.usar_raton(False)
                elif not graba:
                    motor.probar(False)
                await asyncio.to_thread(getattr(motor.grabadora, orden["grabar"]))
                if graba and orden.get("prueba") is True:
                    motor.probar(True)
            if graba and "informe" in orden:
                await asyncio.to_thread(motor.grabadora.informe, orden["informe"])
            if graba and "etiqueta" in orden:
                motor.grabadora.etiquetar(orden["etiqueta"])
            if orden.get("fallo") is True:
                await asyncio.to_thread(motor.guardar_reciente, FALLOS)
            if orden.get("cerrar") is True:
                asyncio.get_running_loop().call_soon(salir)
    finally:
        tarea.cancel()
        difusor.avisos.discard(aviso)
        if es_isla:
            voz.altavoces -= 1
            motor.con_isla = motor.con_mini = False
        else:
            motor.visores -= viendo
            peticion.app["contando"]["paginas"] -= 1
        if graba:  # se ha cerrado la página a medias
            motor.probar(False)
            await asyncio.to_thread(motor.grabadora.terminar)
        if not difusor.avisos:
            asyncio.get_running_loop().call_later(ESPERA_SIN_NADIE, apagar_si_nadie, difusor, motor)
    return ws


SALUD_CADA = 2  # segundos


def contar_salud(app):
    """Lo que gasta Batuta y lo último que ha pasado, mientras haya alguien en «Por dentro»."""
    difusor, motor = app["difusor"], app["motor"]
    if app["contando"]["tarea"]:
        return

    async def contar():
        gasto = registro.Gasto()
        await asyncio.to_thread(gasto.medir)
        await asyncio.sleep(1)
        while app["contando"]["paginas"]:
            difusor.contar({"gasto": await asyncio.to_thread(gasto.medir), "nucleos": os.cpu_count(), "sucesos": await asyncio.to_thread(registro.ultimos)})
            await asyncio.sleep(SALUD_CADA)
        app["contando"]["tarea"] = None

    app["contando"]["tarea"] = asyncio.create_task(contar())


async def mandar_movil(ws, movil, orden):
    """Lo que se elige en «Por dentro» sobre el móvil."""
    que = orden["movil"]
    if que == "servidor":
        mal = await movil.poner_servidor(str(orden.get("direccion") or ""), str(orden.get("alta") or ""))
        await ws.send_str(json.dumps({"servidor": mal or ""}))
    elif que == "quitar_servidor":
        await movil.quitar_servidor()
    elif que == "emparejar":
        await movil.emparejar()
    elif que == "no_emparejar":
        await movil.no_emparejar()
    elif que == "desvincular":
        await movil.desvincular(str(orden.get("id") or ""))


def cambiar_ajustes(motor, nuevos):
    valores = {
        k: nuevos[k]
        for k in ("sensibilidad", "suavidad", "rapida", "arrastre", "avisos", "scroll", "firmeza", "al_reves")
        if isinstance(nuevos.get(k), (int, float)) and math.isfinite(nuevos[k])
    }
    if isinstance(nuevos.get("mano"), str):
        valores["mano"] = nuevos["mano"]
    AJUSTES.write_text(json.dumps(motor.ajustar(**valores)), encoding="utf-8")


def leer_ajustes(motor):
    try:
        cambiar_ajustes(motor, json.loads(AJUSTES.read_text(encoding="utf-8")))
    except (OSError, ValueError, AttributeError):
        pass  # no hay ajustes guardados o están rotos: valen los de fábrica


def error_suelto(bucle, que):
    bucle.default_exception_handler(que)
    error = que.get("exception")
    if not isinstance(error, (ConnectionError, asyncio.CancelledError)):  # cerrar una página no es un error
        registro.suceso(f"Error suelto: {type(error).__name__ if error else ''} {error or que.get('message')}", "fallo")


def salir():
    raise web.GracefulExit


def salir_con_la_aplicacion(bucle):
    """La aplicación instalada mantiene abierta nuestra entrada: si se cierra, es que ella ya no está."""
    sys.stdin.buffer.read()
    bucle.call_soon_threadsafe(salir)


def abrir_isla():
    """La ventana flotante. Si algo mata Batuta de golpe, se cierra sola a los pocos segundos."""
    electron = ISLA / "node_modules" / "electron" / "dist" / "electron.exe"
    if not electron.exists():
        return None
    entorno = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    nada = subprocess.DEVNULL
    return subprocess.Popen([str(electron), str(ISLA)], env=entorno, stdin=nada, stdout=nada, stderr=nada)


def apagar_si_nadie(difusor, motor):
    if not difusor.avisos:
        motor.usar_raton(False)
        motor.encender(False)


def terminar():
    """Con la cámara ya cerrada, acaba el proceso directamente.

    Las librerías de vídeo de Windows dejan Python colgado al salir, también con os._exit.
    """
    nucleo = ctypes.windll.kernel32
    nucleo.GetCurrentProcess.restype = ctypes.c_void_p
    nucleo.TerminateProcess(ctypes.c_void_p(nucleo.GetCurrentProcess()), 0)


def cerrar_bien(motor):
    """Si cierras la ventana con la X, apaga la cámara y la deja como estaba antes de morir."""

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def al_cerrar(suceso):
        if suceso == 0:  # Ctrl+C ya lo atiende Python
            return 0
        motor.cerrar()
        terminar()

    ctypes.windll.kernel32.SetConsoleCtrlHandler(al_cerrar, 1)
    return al_cerrar  # hay que guardarlo: si Python lo borra, Windows llamaría a la nada


def main():
    argumentos = argparse.ArgumentParser(description="Maneja el ordenador con las manos.")
    argumentos.add_argument("--camara", type=int, default=0, help="número de cámara (0, 1…)")
    argumentos.add_argument("--fotos", help="carpeta con fotos .jpg en vez de cámara, para pruebas")
    argumentos.add_argument("--no-abrir", action="store_true", help="no abrir el navegador")
    argumentos.add_argument("--sin-isla", action="store_true", help="no abrir la ventana flotante")
    argumentos.add_argument("--desde-app", action="store_true", help="lo usa la aplicación instalada")
    op = argumentos.parse_args()

    registro.empezar(DATOS)
    # Con el escalado de Windows al 125 % o 150 %, sin esto el cursor no llegaría a los bordes
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

    difusor = Difusor()
    motor = Motor(difusor.publicar, camara=op.camara, fotos=op.fotos, grabadora=Grabadora(GRABACIONES))
    vigilar_el_cero()
    leer_ajustes(motor)
    difusor.poner({"camara": "apagada", "raton": False, "ajustes": motor.ajustes})
    app = web.Application(middlewares=[solo_local])
    app["difusor"], app["motor"], app["musica"] = difusor, motor, Musica(difusor.avisar)
    app["voz"] = Voz(difusor.avisar_voz, motor, app["musica"], Volumen(), DATOS)
    app["movil"] = Movil(difusor.avisar_movil, app["voz"], motor, app["musica"], DATOS)
    app["contando"] = {"tarea": None, "paginas": 0}
    difusor.al_cambiar_musica = app["movil"].suena
    app.add_routes([web.get("/", portada), web.get("/canal", canal), web.static("/web", WEB)])

    async def al_empezar(_):
        difusor.bucle = asyncio.get_running_loop()
        difusor.bucle.set_exception_handler(error_suelto)
        motor.start()
        app["voz"].empezar()
        app["movil"].empezar()
        print(f"Batuta está en http://localhost:{PUERTO}  (Ctrl+C para cerrar)", flush=True)
        app["isla"] = None if op.sin_isla or op.desde_app else abrir_isla()
        if op.desde_app:
            threading.Thread(target=salir_con_la_aplicacion, args=(difusor.bucle,), daemon=True, name="la salida").start()
        elif not op.no_abrir and app["isla"] is None:  # desde la isla se abre con un botón
            webbrowser.open(f"http://localhost:{PUERTO}")

    async def al_acabar(_):
        if app["isla"]:
            app["isla"].terminate()
        await app["movil"].cerrar()
        await app["voz"].cerrar()
        await asyncio.to_thread(app["musica"].cerrar)
        await asyncio.to_thread(motor.cerrar)

    _aviso_de_cierre = cerrar_bien(motor)
    app.on_startup.append(al_empezar)
    app.on_cleanup.append(al_acabar)
    try:
        web.run_app(app, host="127.0.0.1", port=PUERTO, print=None, shutdown_timeout=1)
    except OSError as error:
        if error.errno != errno.EADDRINUSE and getattr(error, "winerror", 0) != 10048:
            raise
        sys.exit("Ya hay otro Batuta abierto. Ciérralo desde su isla y vuelve a probar.")
    terminar()


if __name__ == "__main__":
    main()
