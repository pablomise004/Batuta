"""Lo que Batuta enseña en la pantalla: una etiqueta junto al cursor y un resplandor en los lados.

La etiqueta es una ventana que no se puede pulsar ni roba el foco: los clics la atraviesan.
"""

import ctypes
import gc
import threading
import time
import tkinter as tk

from raton import Raton
from resplandor import Resplandor

_LADOS = {"izquierda": "la izquierda", "derecha": "la derecha", "arriba": "arriba", "abajo": "abajo"}

# Las pausas solo se explican un momento: si estás escribiendo o usando el ratón, no molestan
_PAUSAS = {"palma", "libre", "sin_mano", "fuera", "pausado", "reanudado", "cerca", "lejos", "canto", "relevo"}
_AL_MOMENTO = {"pausado", "reanudado", "relevo"}
TARDA_PAUSA, DURA_PAUSA = 0.4, 3.0


def explicar(codigo, borde=None, velocidad=0.0):
    """Texto para cada situación del control. None: todo normal, no hay nada que decir."""
    lado = _LADOS.get(borde, "un lado")
    return {
        "esperando": "Clic",
        "doble": "Doble clic",
        "armado": "Ya puedes arrastrar",
        "arrastrando": "Arrastrando: separa los dedos para soltar",
        "derecho": "Clic derecho",
        "rueda": "Clic de rueda",
        "scroll": "Scroll: subiendo" if velocidad > 0 else "Scroll: bajando" if velocidad < 0 else "Scroll parado: apunta con los dedos arriba o abajo",
        "volumen": "Volumen: gira la mano",
        "borde": f"Te sales por {lado}: abre la mano y vuelve al centro",
        "cerca": "Muy cerca de la cámara: aleja un poco la mano",
        "lejos": "Muy lejos de la cámara: acerca la mano",
        "canto": "Mano de lado: unos dedos tapan a otros, ponla más de frente",
        "casi_derecho": "Clic derecho…",
        "casi_rueda": "Clic de rueda…",
        "pausando": "Mantén el puño para pausar",
        "pausado": "En pausa",
        "sigue_pausado": "En pausa: mantén el puño para seguir",
        "reanudando": "Mantén el puño para seguir",
        "reanudado": "En marcha",
        "palma": "Mano abierta: recolócala, el cursor espera",
        "libre": "Estira solo el índice para mover",
        "sin_mano": "No veo tu mano",
        "relevo": f"Ahora manda la mano {borde}",
        "escribiendo": "Estás escribiendo: las manos no hacen nada",
        "fuera": f"Tu mano se ha salido por {lado}",
    }.get(codigo)


class Aviso(threading.Thread):
    """Tk solo funciona bien si todo pasa en un mismo hilo, así que vive en el suyo."""

    # Milisegundos entre una mirada y la siguiente: cámara apagada, sin nada que enseñar y enseñando algo
    APAGADO, ATENTO, DIBUJANDO = 400, 33, 16
    FONDO, TEXTO, ACENTO, PISTA = "#1b1b1b", "#f1f1f1", "#ffb224", "#3a3a3a"

    def __init__(self, raton):
        super().__init__(daemon=True)
        self._raton = raton
        self._datos = (None, None, 0.0)  # código, texto y progreso de 0 a 1
        self._bordes = {}  # cuánto se sale la mano por cada lado, de 0 a 1
        self._codigo, self._desde, self._visible = None, 0.0, False
        self._salir = False
        self.cada = self.APAGADO

    def poner(self, codigo, texto, progreso=0.0, bordes=None):
        self._datos, self._bordes = (codigo, texto, progreso), bordes or {}

    def cerrar(self):
        self._salir = True
        self.join(timeout=1)

    def run(self):
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        usando = u.GetForegroundWindow()
        self._v = v = tk.Tk()
        v.withdraw()  # no se enseña hasta que tenga el estilo que impide robar el foco
        v.overrideredirect(True)
        v.attributes("-topmost", True, "-alpha", 0.0)
        v.configure(bg=self.FONDO)
        self._letrero = tk.Label(
            v, bg=self.FONDO, fg=self.TEXTO, font=("Segoe UI Semibold", -15), padx=12, pady=6
        )
        self._letrero.pack()
        self._barra = tk.Frame(v, bg=self.PISTA, height=3)
        self._lleno = tk.Frame(self._barra, bg=self.ACENTO)
        v.update_idletasks()
        self._estilo()
        v.deiconify()
        v.update()
        u.SetForegroundWindow(ctypes.c_void_p(usando))  # Tk se queda el foco al nacer: se devuelve
        self._resplandor = Resplandor()
        v.after(16, self._latido)
        v.mainloop()
        self._resplandor.cerrar()
        # Tk se queja si sus objetos se borran desde otro hilo
        del self._v, self._letrero, self._barra, self._lleno, v
        gc.collect()

    def _estilo(self):
        u = ctypes.windll.user32
        u.GetParent.restype = ctypes.c_void_p
        ventana = ctypes.c_void_p(u.GetParent(self._v.winfo_id()) or self._v.winfo_id())
        # Por capas + transparente a los clics + sin foco + fuera de la barra de tareas
        u.SetWindowLongW(ventana, -20, u.GetWindowLongW(ventana, -20) | 0x80000 | 0x20 | 0x8000000 | 0x80)
        redondeo = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ventana, 33, ctypes.byref(redondeo), 4)

    def _latido(self):
        if self._salir:
            self._v.destroy()
            return
        codigo, texto, progreso = self._datos
        ahora = time.perf_counter()
        if codigo != self._codigo:
            self._codigo, self._desde = codigo, ahora
        edad = ahora - self._desde
        tarda = 0 if codigo in _AL_MOMENTO else TARDA_PAUSA
        mostrar = bool(texto) and (codigo not in _PAUSAS or tarda <= edad < DURA_PAUSA)
        if mostrar:
            self._dibujar(texto, progreso)
        if mostrar != self._visible:
            self._visible = mostrar
            # Se vuelve transparente en vez de cerrarse: mostrar una ventana puede robar el foco
            self._v.attributes("-alpha", 0.95 if mostrar else 0.0)
        bordes = {} if codigo == "fuera" and edad > DURA_PAUSA else self._bordes
        dibuja = mostrar or any(bordes.values()) or self._resplandor.se_ve
        if dibuja:
            self._resplandor.paso(bordes, self._raton.pantalla_de(*Raton.posicion()))
        self._v.after(self.DIBUJANDO if dibuja else self.cada, self._latido)

    def _dibujar(self, texto, progreso):
        if self._letrero["text"] != texto:
            self._letrero["text"] = texto
        if progreso:
            if not self._barra.winfo_manager():
                self._barra.pack(fill="x")
            self._lleno.place(x=0, y=0, relheight=1, relwidth=progreso)
        elif self._barra.winfo_manager():
            self._barra.pack_forget()
        self._v.update_idletasks()
        ancho, alto = self._v.winfo_reqwidth(), self._v.winfo_reqheight()
        x, y = Raton.posicion()
        x0, y0, x1, y1 = self._raton.pantalla_de(x, y)
        # A la derecha y debajo del cursor; si no cabe, al otro lado
        dx = x + 22 if x + 22 + ancho < x1 else x - 14 - ancho
        dy = y + 26 if y + 26 + alto < y1 else y - 14 - alto
        self._v.geometry(f"{ancho}x{alto}+{max(dx, x0)}+{max(dy, y0)}")
