"""Lo que se puede hacer hablando: una lista cerrada.

La IA solo elige de aquí, y lo que elige se comprueba otra vez antes de hacerlo. No hay ninguna orden para
escribir comandos, borrar, comprar ni enviar nada, así que por mucho que se lo pidan no puede. Lo que
puede hacerte perder algo (apagar, cerrar programas) espera a que lo confirmes: ver `ConPermiso`.
"""

import ctypes
import difflib
import json
import os
import re
import subprocess
import time
import unicodedata
import winreg
from ctypes import wintypes
from pathlib import Path
from urllib.parse import quote, quote_plus, urlsplit

import brillo
import colocar

MUCHAS = 4  # acciones de una vez

QUE_HACE = {
    "abrir": "abre un programa, un juego o una carpeta (descargas, documentos, escritorio, imágenes, música, vídeos, o una de las suyas: «carpeta Juegos»). texto: su nombre",
    "web": "abre una página. texto: su dirección, como youtube.com. donde: el navegador, solo si lo nombra",
    "buscar": "busca algo. texto: qué. donde: google, youtube, spotify, mapas, imágenes, wikipedia o amazon",
    "volumen": "pone el volumen del ordenador. numero: de 0 a 100",
    "cambiar_volumen": "lo sube o lo baja. numero: cuánto, como 10 o -10; si no lo dice, 15",
    "brillo": "pone el brillo de la pantalla. numero: de 0 a 100",
    "cambiar_brillo": "lo sube o lo baja. numero: cuánto, como 10 o -10; si no lo dice, 20",
    "buscar_archivo": "busca un archivo o una carpeta en este ordenador por su nombre y enseña lo que encuentra. texto: el nombre o parte de él",
    "musica": "los mandos de la música. texto: pausa, sigue, siguiente o anterior",
    "camara": "la cámara de Batuta, para manejar con las manos. numero: 1 encender, 0 apagar",
    "raton": "que las manos muevan el ratón. numero: 1 sí, 0 no",
    "minimizar": "minimiza una ventana. texto: el programa o la página que enseña; vacío, la que está delante",
    "maximizar": "pone una ventana a pantalla completa. texto: igual que en minimizar",
    "mostrar": "saca delante una ventana que ya está abierta o minimizada. texto: igual que en minimizar",
    "mover_ventana": "lleva una ventana a otra pantalla. texto: igual que en minimizar. donde: principal, secundaria, grande, pequeña, izquierda, derecha u otra",
    "escritorio": "enseña el escritorio, apartando las ventanas",
    "callar": "deja de hablar y de escuchar. Para «cállate», «para ya», «déjalo», «adiós» o «no te hablo a ti»",
    "bloquear": "bloquea la pantalla",
    "cerrar": "cierra un programa. texto: su nombre",
    "apagar": "apaga el ordenador",
    "reiniciar": "reinicia el ordenador",
    "suspender": "suspende el ordenador",
}

SITIOS = {
    "google": "https://www.google.com/search?q={}",
    "youtube": "https://www.youtube.com/results?search_query={}",
    "mapas": "https://www.google.com/maps/search/{}",
    "imagenes": "https://www.google.com/search?udm=2&q={}",
    "wikipedia": "https://es.wikipedia.org/w/index.php?search={}",
    "amazon": "https://www.amazon.es/s?k={}",
}
NAVEGADORES = {"chrome": "chrome.exe", "edge": "msedge.exe", "firefox": "firefox.exe", "brave": "brave.exe", "opera": "opera.exe"}
CARPETAS = {
    "descargas": "Downloads", "documentos": "Personal", "escritorio": "Desktop",
    "imagenes": "My Pictures", "fotos": "My Pictures", "musica": "My Music", "videos": "My Video",
}  # fmt: skip
# «Claude» casi siempre llega escrito como otra cosa que suena igual
CLAUDE = ("claud", "clod", "clode", "cloud", "clot", "clo", "claudia", "claudio", "klaus", "klaud", "clout", "clau", "cloude", "claudi", "clodia")
OTROS_NOMBRES = dict.fromkeys(CLAUDE, "claude") | {"vs code": "visual studio code", "vscode": "visual studio code", "ajustes": "configuracion", "explorador": "explorador de archivos"}
NO_SE_ABRE = re.compile(r"desinstal|uninstall|restablec|reset|recuperacion|recovery|repair|reparar")
NO_SE_CIERRA = {"explorer", "batuta", "electron", "textinputhost", "shellexperiencehost", "searchhost", "startmenuexperiencehost"}
SISTEMA = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
SIN_VENTANA = subprocess.CREATE_NO_WINDOW


class NoPuedo(Exception):
    """Lo que hay que contestar cuando algo no sale."""


class ConPermiso(Exception):
    """Antes de hacerlo hay que preguntar. `di` es lo que hay que contestar, entero, para que valga."""

    def __init__(self, pregunta, di, hacer, espera=0, aviso=""):
        super().__init__(pregunta)
        self.pregunta, self.di, self.hacer, self.espera, self.aviso = pregunta, di, hacer, espera, aviso


def llano(texto):
    """Sin mayúsculas, tildes ni signos: «¡Sí, apágalo!» queda en «si apagalo»."""
    letras = unicodedata.normalize("NFD", str(texto).lower())
    return " ".join(re.sub(r"[^a-z0-9ñ+#]+", " ", "".join(c for c in letras if not unicodedata.combining(c))).split())


# Dichas solas son para Batuta. Las de abajo, tras «Oye Windows», pueden ser para la música: eso lo decide la IA
_CALLA = "callate|calla|calla ya|dejalo|olvidalo|nada|nada mas|adios|hasta luego|deja de (?:escuchar|hablar)|no me escuches|no te hablo a ti|no es (?:a|para) ti|no hablaba contigo"
_PARA = "para|para ya|parate|stop|basta|basta ya|silencio|ya|ya esta|ya vale|vale ya|espera|cancela"
_ADORNO = r"(?:vale|bueno|oye|eh|venga|batuta|windows|groq|grok|ya|gracias|por favor)"


def es_parar(dicho, seguido=True):
    """Si lo único que ha dicho es que se calle. `seguido`: está en medio de una charla, sin volver a llamarle."""
    vale = f"{_CALLA}|{_PARA}" if seguido else _CALLA
    return re.fullmatch(rf"(?:{_ADORNO} )*(?:(?:{vale})(?: |$))+(?:{_ADORNO}(?: |$))*", llano(dicho)) is not None


def direccion(texto):
    """Una dirección de internet bien formada, o None. Solo páginas: ni ficheros ni otros programas."""
    texto = texto.strip().replace(" ", "")
    if "://" not in texto:
        texto = "https://" + texto
    try:
        partes = urlsplit(texto)
        puerto = partes.port
    except ValueError:
        return None
    nombre = partes.hostname or ""
    if partes.scheme not in ("http", "https") or partes.username or puerto:
        return None
    if not re.fullmatch(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", nombre) or re.search(r"[\"'<>\\^`{}|\x00-\x20]", texto):
        return None
    return texto


def mas_parecido(buscado, nombres):
    """El nombre que mejor encaja con lo dicho, o None."""
    buscado = llano(buscado)
    if buscado in OTROS_NOMBRES and buscado not in map(llano, nombres):  # si hay uno que se llama justo así, es ese
        buscado = OTROS_NOMBRES[buscado]
    if not buscado:
        return None
    palabras = set(buscado.split())

    def nota(nombre):
        n = llano(nombre)
        if n == buscado:
            return 2.0
        if palabras <= set(n.split()):
            return 1.5 - len(n) / 1000  # «chrome» es «Google Chrome», y mejor que «Chrome Remote Desktop»
        pegado = difflib.SequenceMatcher(None, n.replace(" ", ""), buscado.replace(" ", "")).ratio()
        return pegado if pegado >= 0.74 else 0

    mejor = max(nombres, key=nota, default=None)
    return mejor if mejor is not None and nota(mejor) else None


def _navegador(cual):
    """Dónde está el navegador que ha nombrado, o None para usar el de siempre."""
    programa = next((p for n, p in NAVEGADORES.items() if n in llano(cual).split()), None)
    if programa:
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                sitio = winreg.QueryValue(raiz, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{programa}").strip('"')
            except OSError:
                continue
            if Path(sitio).is_file():
                return sitio
    return None


def ir_a(url, cual=""):
    navegador = _navegador(cual)
    if navegador:
        subprocess.Popen([navegador, url], close_fds=True)
    else:
        os.startfile(url)


def ventanas():
    """Las ventanas abiertas: (identificador, programa, título)."""
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    lista = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def mirar(v, _):
        largo = u.GetWindowTextLengthW(wintypes.HWND(v))
        oculta = ctypes.c_int()
        ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(wintypes.HWND(v), 14, ctypes.byref(oculta), 4)
        if not largo or not u.IsWindowVisible(wintypes.HWND(v)) or oculta.value:
            return True
        titulo, quien, ruta, n = ctypes.create_unicode_buffer(largo + 1), wintypes.DWORD(), ctypes.create_unicode_buffer(600), wintypes.DWORD(600)
        u.GetWindowTextW(wintypes.HWND(v), titulo, largo + 1)
        u.GetWindowThreadProcessId(wintypes.HWND(v), ctypes.byref(quien))
        proceso = k.OpenProcess(0x1000, False, quien)
        if proceso:
            k.QueryFullProcessImageNameW(wintypes.HANDLE(proceso), 0, ruta, ctypes.byref(n))
            k.CloseHandle(wintypes.HANDLE(proceso))
        lista.append((v, Path(ruta.value).stem.lower(), titulo.value))
        return True

    u.EnumWindows(mirar, 0)
    return lista


def _tecla_windows(letra):
    u = ctypes.WinDLL("user32")
    for tecla, suelta in ((0x5B, 0), (ord(letra), 0), (ord(letra), 2), (0x5B, 2)):
        u.keybd_event(tecla, 0, suelta, 0)


class Ordenes:
    """`mandos` son las partes de Batuta que se pueden manejar hablando: motor, musica y volumen."""

    def __init__(self, motor, musica, volumen):
        self._motor, self._musica, self._volumen = motor, musica, volumen
        self._programas, self._vistos = {}, -1e9
        self.suyas = dict  # las carpetas que ha puesto en el escritorio: {nombre: identificador}
        self.ensenar_carpeta = None

    def hacer(self, accion):
        """Hace una acción y cuenta qué ha hecho. Puede acabar en NoPuedo o ConPermiso."""
        que = accion.get("que")
        if que not in QUE_HACE:
            raise NoPuedo("Eso no sé hacerlo.")
        texto, donde = (str(accion.get(c) or "")[:200].strip() for c in ("texto", "donde"))
        numero = accion.get("numero")
        numero = numero if isinstance(numero, int) else 0
        return getattr(self, "hacer_" + que)(texto, donde, numero)

    # ── Programas y páginas ──

    def programas(self):
        """Los del menú Inicio: {nombre: cómo se abre}. Tarda unos segundos, así que se guarda un rato."""
        if time.monotonic() - self._vistos > 900:
            try:
                self._programas = self.del_menu()
                self._vistos = time.monotonic()
            except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
                pass  # vale la lista de antes
        return self._programas

    @staticmethod
    def del_menu():
        orden = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
        powershell = SISTEMA / "WindowsPowerShell/v1.0/powershell.exe"
        sale = subprocess.run([powershell, "-NoProfile", "-Command", orden], capture_output=True, timeout=25, creationflags=SIN_VENTANA).stdout
        lista = json.loads(sale.decode("utf-8", "replace"))
        return {p["Name"]: p["AppID"] for p in lista if not NO_SE_ABRE.search(llano(p["Name"])) and not p["AppID"].startswith("http")}

    def hacer_abrir(self, texto, _donde, _numero):
        pide, suyas = llano(texto), self.suyas()
        cual = mas_parecido(pide.removeprefix("carpeta ").removeprefix("de "), suyas)
        if cual and (pide.startswith("carpeta ") or llano(cual) == pide):
            self.ensenar_carpeta(suyas[cual])
            return f"Abrir la carpeta {cual}"
        carpeta = CARPETAS.get(llano(texto).removeprefix("carpeta ").removeprefix("de "))
        if carpeta:
            subprocess.Popen([SISTEMA.parent / "explorer.exe", f"shell:{carpeta}"])
            return f"Abrir la carpeta {texto}"
        if llano(texto) in ("navegador", "internet"):
            ir_a("https://www.google.com")
            return "Abrir el navegador"
        programas = self.programas()
        nombre = mas_parecido(texto, programas)
        if nombre is None:
            raise NoPuedo(f"No encuentro {texto} en este ordenador." if texto else "No sé qué programa dices.")
        subprocess.Popen([SISTEMA.parent / "explorer.exe", rf"shell:AppsFolder\{programas[nombre]}"])
        return f"Abrir {nombre}"

    def hacer_web(self, texto, donde, _numero):
        url = direccion(texto)
        if url is None:
            raise NoPuedo("Esa dirección no me vale.")
        ir_a(url, donde)
        return f"Abrir {urlsplit(url).hostname.removeprefix('www.')}"

    def hacer_buscar(self, texto, donde, _numero):
        if not texto:
            raise NoPuedo("No sé qué quieres buscar.")
        sitio = llano(donde)
        if sitio == "spotify":
            os.startfile("spotify:search:" + quote_plus(texto).replace("+", "%20"))
            return f"Buscar «{texto}» en Spotify"
        sitio = sitio if sitio in SITIOS else "google"
        ir_a(SITIOS[sitio].format(quote_plus(texto)), donde)
        return f"Buscar «{texto}» en {sitio.capitalize()}"

    def hacer_buscar_archivo(self, texto, _donde, _numero):
        if not texto:
            raise NoPuedo("No sé qué archivo buscas.")
        casa = Path.home()
        subprocess.Popen([SISTEMA.parent / "explorer.exe", f"search-ms:displayname=Buscar «{texto}»&crumb=System.Generic.String%3A{quote(texto)}&crumb=location:{quote(str(casa))}"])
        return f"Buscar «{texto}» en tus carpetas"

    # ── Pantalla ──

    def _brillo_a(self, nivel):
        nivel = min(max(nivel, 0), 100)
        if not brillo.poner(nivel):
            raise NoPuedo("Esta pantalla no me deja cambiar el brillo. En un monitor, mira que tenga el DDC/CI encendido en su menú.")
        return f"Brillo al {nivel} %"

    def hacer_brillo(self, _texto, _donde, numero):
        return self._brillo_a(numero)

    def hacer_cambiar_brillo(self, _texto, _donde, numero):
        ahora = brillo.leer()
        if ahora is None:
            raise NoPuedo("Esta pantalla no me deja cambiar el brillo. En un monitor, mira que tenga el DDC/CI encendido en su menú.")
        return self._brillo_a(ahora + (numero or 20))

    # ── Sonido ──

    def _volumen_a(self, nivel):
        nivel = min(max(nivel, 0), 100)
        if not self._volumen.poner(nivel / 100):
            raise NoPuedo("No encuentro ninguna salida de sonido.")
        return f"Volumen al {nivel} %"

    def hacer_volumen(self, _texto, _donde, numero):
        return self._volumen_a(numero)

    def hacer_cambiar_volumen(self, _texto, _donde, numero):
        ahora = self._volumen.leer()
        return self._volumen_a(round((ahora or 0) * 100) + (numero or 15))

    def hacer_musica(self, texto, _donde, _numero):
        que = llano(texto)
        suena = bool(self._musica.estado.get("suena"))
        if not self._musica.estado.get("hay"):
            raise NoPuedo("Ahora no hay música abierta.")
        if que in ("siguiente", "anterior"):
            self._musica.ordenar(que)
        elif que in ("pausa", "sigue"):
            if suena == (que == "pausa"):
                self._musica.ordenar("pausa")  # es el mismo botón para parar y para seguir
        else:
            raise NoPuedo("Con la música puedo parar, seguir, pasar y volver.")
        return {"pausa": "Parar la música", "sigue": "Seguir con la música"}.get(que, f"Canción {que}")

    # ── Batuta y Windows ──

    def hacer_camara(self, _texto, _donde, numero):
        self._motor.encender(bool(numero))
        return "Encender la cámara" if numero else "Apagar la cámara"

    def hacer_raton(self, _texto, _donde, numero):
        if numero and not self._motor.encendido:
            raise NoPuedo("Primero hay que encender la cámara.")
        self._motor.usar_raton(bool(numero))
        return "Mover el ratón con las manos" if numero else "Soltar el ratón"

    # ── Ventanas ──

    @staticmethod
    def _suyas(texto):
        """Las ventanas de lo que ha nombrado, primero la de más arriba; sin nombre, la que tiene delante."""
        abiertas = [v for v in ventanas() if (v[1] not in NO_SE_CIERRA or v[1] == "explorer") and v[2] != "Program Manager"]
        if not texto:
            actual = colocar.delante()
            suya = next((v for v in abiertas if v[0] == actual), None) or next((v for v in abiertas if not colocar.minimizada(v[0])), None)
            if suya is None:
                raise NoPuedo("No hay ninguna ventana delante.")
            return [suya[0]], "la ventana"
        por_nombre = {}
        for v, programa, titulo in abiertas:
            for nombre in colocar.nombres_de(programa, titulo):
                por_nombre.setdefault(nombre, []).append(v)
        nombre = mas_parecido(texto, por_nombre)
        if nombre is None:
            raise NoPuedo(f"No veo {texto} abierto.")
        return por_nombre[nombre], texto[:1].upper() + texto[1:]

    def hacer_minimizar(self, texto, _donde, _numero):
        suyas, visto = self._suyas(texto)
        for v in suyas:
            colocar.minimizar(v)
        return f"Minimizar {visto}"

    def hacer_maximizar(self, texto, _donde, _numero):
        suyas, visto = self._suyas(texto)
        colocar.maximizar(suyas[0])
        return f"Maximizar {visto}"

    def hacer_mostrar(self, texto, _donde, _numero):
        suyas, visto = self._suyas(texto)
        colocar.mostrar(suyas[0])
        return f"Mostrar {visto}"

    def hacer_mover_ventana(self, texto, donde, _numero):
        lista = colocar.monitores()
        if len(lista) < 2:
            raise NoPuedo("Ahora solo hay una pantalla.")
        suyas, visto = self._suyas(texto)
        a = colocar.elegir(llano(donde), lista, colocar.pantalla_de(suyas[0]))
        if a is None or not colocar.llevar(suyas[0], a):
            raise NoPuedo(f"Windows no me deja mover {visto}.")
        cual = f"pantalla {donde}" if donde and "otra" not in llano(donde) else "otra pantalla"
        return f"Mover {visto} a la {cual}"

    def hacer_callar(self, *_):
        return "Callarme"  # quien lleva la charla la acaba: ver Voz

    def hacer_escritorio(self, *_):
        _tecla_windows("D")
        return "Enseñar el escritorio"

    def hacer_bloquear(self, *_):
        ctypes.WinDLL("user32").LockWorkStation()
        return "Bloquear la pantalla"

    # ── Con permiso ──

    def hacer_cerrar(self, texto, _donde, _numero):
        abiertas = [v for v in ventanas() if v[1] not in NO_SE_CIERRA]
        por_nombre = {}
        for v, programa, titulo in abiertas:
            # Por cómo se llama el programa, o por el final del título: «Vídeo - Google Chrome»
            for nombre in {programa, re.split(r" [-–—] ", titulo)[-1]}:
                por_nombre.setdefault(nombre, {}).setdefault(programa, []).append(v)
        nombre = mas_parecido(texto, por_nombre)
        if nombre is None:
            raise NoPuedo(f"No veo {texto} abierto." if texto else "No sé qué quieres cerrar.")
        suyas = [v for lista in por_nombre[nombre].values() for v in lista]
        visto = texto[:1].upper() + texto[1:]

        def hacer():
            for v in suyas:  # como pulsar su X: si hay algo sin guardar, el programa pregunta
                ctypes.WinDLL("user32").PostMessageW(wintypes.HWND(v), 0x0010, 0, 0)
            return f"Cerrar {visto}"

        cuantas = f" Tiene {len(suyas)} ventanas." if len(suyas) > 1 else ""
        raise ConPermiso(f"¿Cierro {visto}?{cuantas}", "sí, ciérralo", hacer)

    @staticmethod
    def _apagado(opcion):
        # Sin /f: si hay algo sin guardar, Windows avisa en vez de cerrarlo a la fuerza
        subprocess.run([SISTEMA / "shutdown.exe", opcion, "/t", "0"], creationflags=SIN_VENTANA)

    def hacer_apagar(self, *_):
        raise ConPermiso("¿Apago el ordenador?", "sí, apágalo", lambda: self._apagado("/s") or "Apagar", 10, "Se apaga en")

    def hacer_reiniciar(self, *_):
        raise ConPermiso("¿Reinicio el ordenador?", "sí, reinícialo", lambda: self._apagado("/r") or "Reiniciar", 10, "Se reinicia en")

    def hacer_suspender(self, *_):
        raise ConPermiso("¿Suspendo el ordenador?", "sí, suspéndelo", lambda: ctypes.WinDLL("powrprof").SetSuspendState(0, 0, 0) and "Suspender")


def confirma(dicho, di):
    """Si lo que ha dicho es justo lo que había que decir. Un «sí» suelto no vale: lo puede decir un vídeo."""
    dicho = re.sub(r"^(oye|hoy|ey|hey) (windows|groq|grok|batuta) ", "", llano(dicho))
    dicho = re.sub(r"^(si )+", "si ", dicho)
    return difflib.SequenceMatcher(None, dicho, llano(di)).ratio() >= 0.9 and dicho.startswith("si ")
