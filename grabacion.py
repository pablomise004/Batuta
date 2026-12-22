"""Graba tu mano para poder mejorar cómo la entiende Batuta. Solo mientras lo pides en /web/grabar.html.

Cada sesión es una carpeta con dos ficheros: `fotos.bin`, los recortes de la mano uno detrás de otro, y
`datos.jsonl`, una línea por recorte con lo que estabas haciendo, dónde está en la imagen y lo que vio
MediaPipe. La prueba guiada deja además `sucesos.jsonl`, lo que Batuta entendió en cada momento, e
`informe.json`, cómo ha ido. No sale de tu ordenador.
"""

import json
import re
import shutil
import threading
import time

import cv2

MARGEN = 0.45  # cuánto se deja alrededor de la mano: hace falta para volver a buscarla en el recorte
LADO_MAXIMO = 480
INFORMES = 6  # pruebas anteriores que se enseñan, para comparar
INFORME_MAXIMO = 60_000
ETIQUETA = re.compile(r"[a-z-]{1,40}")


class Grabadora:
    def __init__(self, carpeta):
        self.carpeta = carpeta
        self._candado = threading.Lock()  # las órdenes llegan de la página y las fotos, de la cámara
        self._fotos = self._datos = self._sucesos = self._sitio = None
        self._etiqueta = self._caja = None
        self._cuantas = 0
        self._contar()

    @property
    def activa(self):
        return self._fotos is not None

    @property
    def estado(self):
        return {"activa": self.activa, "fotos": self._cuantas, "sesiones": self._sesiones, "megas": self._megas, "informes": self._informes}

    def _contar(self):
        suyas = [c for c in self.carpeta.glob("*") if c.is_dir()]
        self._sesiones = len(suyas)
        self._megas = round(sum(f.stat().st_size for c in suyas for f in c.iterdir()) / 1e6)

        self._informes = []
        for c in sorted(suyas)[::-1]:
            try:
                self._informes.append({"fecha": c.name, **json.loads((c / "informe.json").read_text(encoding="utf-8"))["resumen"]})
            except (OSError, ValueError, KeyError, TypeError):
                continue  # no era una prueba guiada, o se quedó a medias
            if len(self._informes) == INFORMES:
                break

    def empezar(self):
        with self._candado:
            self._cerrar()
            sitio = self.carpeta / time.strftime("%Y-%m-%d_%H-%M-%S")
            sitio.mkdir(parents=True, exist_ok=True)
            self._fotos = open(sitio / "fotos.bin", "wb")
            self._datos = open(sitio / "datos.jsonl", "w", encoding="utf-8")
            self._sitio = sitio
            self._etiqueta, self._caja, self._cuantas = None, None, 0

    def etiquetar(self, etiqueta):
        """Lo que se está haciendo ahora. Sin etiqueta (entre paso y paso) no se guarda nada."""
        self._etiqueta = etiqueta if isinstance(etiqueta, str) and ETIQUETA.fullmatch(etiqueta) else None

    def suceso(self, t, orden):
        """Lo que Batuta ha entendido, para poder buscar luego por qué."""
        with self._candado:
            if not self._fotos:
                return
            self._sucesos = self._sucesos or open(self._sitio / "sucesos.jsonl", "w", encoding="utf-8")
            self._sucesos.write(json.dumps({"t": round(t, 4), "etiqueta": self._etiqueta, "orden": orden}, separators=(",", ":")) + "\n")

    def informe(self, datos):
        """Cómo ha ido la prueba guiada, según la página. Solo mientras se graba."""
        texto = json.dumps(datos, ensure_ascii=False) if isinstance(datos, dict) and isinstance(datos.get("resumen"), dict) else ""
        with self._candado:
            if self._fotos and 0 < len(texto) < INFORME_MAXIMO:
                (self._sitio / "informe.json").write_text(texto, encoding="utf-8")

    def terminar(self):
        with self._candado:
            self._cerrar()

    def borrar(self):
        with self._candado:
            self._cerrar()
            for sesion in self.carpeta.glob("*"):
                if (sesion / "datos.jsonl").exists():  # solo lo que ha hecho ella
                    shutil.rmtree(sesion)
            self._contar()

    def _cerrar(self):
        if self._fotos:
            self._fotos.close()
            self._datos.close()
            if self._sucesos:
                self._sucesos.close()
            self._fotos = self._datos = self._sucesos = None
            self._contar()

    def foto(self, imagen, mano, t):
        with self._candado:
            if not self._fotos or not self._etiqueta:
                return
            if mano:
                self._caja = self._cuadro(mano["caja"], imagen.shape)
            if not self._caja:
                return  # aún no ha visto ninguna mano
            # Si la pierde se sigue guardando donde estaba: son justo las fotos que más interesan
            x0, y0, x1, y1 = self._caja
            recorte = imagen[y0:y1, x0:x1]
            lado = max(recorte.shape[:2])
            if lado > LADO_MAXIMO:
                k = LADO_MAXIMO / lado
                recorte = cv2.resize(recorte, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            _, jpg = cv2.imencode(".jpg", recorte, (cv2.IMWRITE_JPEG_QUALITY, 90))
            alto, ancho = imagen.shape[:2]
            dato = {
                "t": round(t, 4), "etiqueta": self._etiqueta, "desde": self._fotos.tell(), "largo": len(jpg),
                "caja": self._caja, "tam": [ancho, alto],
                "lado": mano and mano["lado"],
                "puntos": mano and [[round(v, 5) for v in p] for p in mano["medida"]["puntos"]],
                "mundo": mano and [[round(v, 5) for v in p] for p in mano["mundo"]],
            }
            self._fotos.write(jpg.tobytes())
            self._datos.write(json.dumps(dato, separators=(",", ":")) + "\n")
            self._cuantas += 1

    @staticmethod
    def _cuadro(caja, forma):
        """Un cuadrado con la mano en medio, sin salirse de la imagen."""
        alto, ancho = forma[:2]
        x0, y0, x1, y1 = caja[0] * ancho, caja[1] * alto, caja[2] * ancho, caja[3] * alto
        medio = max(x1 - x0, y1 - y0) * (0.5 + MARGEN)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        x0, x1 = (round(min(max(v, 0), ancho)) for v in (cx - medio, cx + medio))
        y0, y1 = (round(min(max(v, 0), alto)) for v in (cy - medio, cy + medio))
        return [x0, y0, x1, y1] if x1 - x0 > 16 and y1 - y0 > 16 else None


def leer(sesion):
    """Las fotos de una sesión, de una en una: (dato, imagen)."""
    import numpy as np

    fotos = (sesion / "fotos.bin").read_bytes()
    for linea in (sesion / "datos.jsonl").read_text(encoding="utf-8").splitlines():
        dato = json.loads(linea)
        jpg = fotos[dato["desde"] : dato["desde"] + dato["largo"]]
        yield dato, cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
