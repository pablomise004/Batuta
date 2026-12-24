"""El micrófono y `oido/oido.exe`, que espera a que le llames. Aquí no sale nada a internet."""

import atexit
import subprocess
import threading
import time
from pathlib import Path

PROGRAMA = Path(__file__).parent / "oido" / "oido.exe"
MUESTRAS = 16000  # por segundo
BLOQUE = 1280  # 80 ms


class Microfono:
    """El micrófono que tenga puesto Windows. Da trozos de 80 ms, o un error si deja de haber.

    Solo puede haber uno: al abrirlo se reinicia PortAudio, y si otro hilo aún tenía el suyo abierto, los dos
    liberaban la misma memoria y se caía Batuta entera (0xc0000374).
    """

    _unico = threading.Lock()

    def __init__(self):
        import sounddevice  # tarda en cargar, y sin la voz no hace falta

        atexit.unregister(sounddevice._exit_handler)  # al salir haría lo mismo, con el hilo aún leyendo
        if not self._unico.acquire(timeout=5):
            raise RuntimeError("El micrófono de antes no se ha cerrado")
        try:
            sounddevice._terminate()  # si no, no se entera de los micrófonos enchufados después
            sounddevice._initialize()
            self._entrada = sounddevice.RawInputStream(samplerate=MUESTRAS, blocksize=BLOQUE, channels=1, dtype="int16")
            self._entrada.start()
        except BaseException:
            self._unico.release()
            raise

    def leer(self):
        return bytes(self._entrada.read(BLOQUE)[0])

    def cerrar(self):
        try:
            self._entrada.close()
        finally:
            self._unico.release()


class Oido(threading.Thread):
    """Mientras vive, escucha. Avisa desde su hilo:

    al_sonar(sonido)         cada trozo de 80 ms
    al_oir(palabras, desde)  lo que cuenta oido.exe, y en qué muestra empezó a escuchar él
    al_fallar(que)           "sin_micro", "sin_idioma" o None cuando ya va bien
    """

    def __init__(self, al_sonar, al_oir, al_fallar, microfono=Microfono):
        super().__init__(daemon=True)
        self._al_sonar, self._al_oir, self._al_fallar = al_sonar, al_oir, al_fallar
        self._abrir_micro = microfono
        self._viva = True
        self._proceso = None

    def run(self):
        if not construir():
            self._al_fallar("sin_idioma")
            return
        escuchadas = 0
        while self._viva:
            micro = None
            try:
                micro = self._abrir_micro()
                self._proceso = self._abrir_programa(escuchadas)
                callado = 0
                while self._viva:
                    sonido = micro.leer()
                    callado = 0 if any(sonido) else callado + 1
                    if callado in (0, 60):  # cinco segundos de ceros justos: Windows no le deja oír
                        self._al_fallar("sin_micro" if callado else None)
                    escuchadas += len(sonido) // 2
                    self._al_sonar(sonido)
                    self._proceso.stdin.write(sonido)
                    self._proceso.stdin.flush()
            except EOFError:
                break  # en las pruebas, se ha acabado la grabación
            except Exception:  # noqa: BLE001 — cada tarjeta de sonido falla a su manera
                if self._proceso is not None and self._proceso.poll() == 2:
                    self._al_fallar("sin_idioma")
                    break
                self._al_fallar("sin_micro")
            finally:
                if micro is not None:
                    micro.cerrar()
                self._acabar_programa()
            for _ in range(30):
                if self._viva:
                    time.sleep(0.1)  # y se prueba otra vez: puede que lo enchufen

    def _abrir_programa(self, desde):
        proceso = subprocess.Popen(
            [str(PROGRAMA)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )  # fmt: skip

        def leer():
            for linea in proceso.stdout:
                self._al_oir(linea.decode("ascii", "replace").split(), desde)

        threading.Thread(target=leer, daemon=True, name="el oído").start()
        return proceso

    def _acabar_programa(self):
        if self._proceso is not None:
            try:
                self._proceso.stdin.close()  # con esto termina solo
                self._proceso.wait(2)
            except (OSError, subprocess.TimeoutExpired):
                self._proceso.kill()

    def cerrar(self):
        self._viva = False


def construir():
    """Si falta `oido.exe`, lo compila con lo que ya trae Windows."""
    if not PROGRAMA.exists():
        subprocess.run(["cmd", "/c", str(PROGRAMA.with_name("construir.bat"))], creationflags=subprocess.CREATE_NO_WINDOW)
    return PROGRAMA.exists()
