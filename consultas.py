"""Cuántas consultas de Groq quedan. Lo dice él en cada respuesta, y aquí se apunta y se guarda.

Groq no tiene dónde preguntarlo sin gastar una, así que es lo que había la última vez que se usó cada modelo.
"""

import json
import re
import time

_UNIDADES = {"d": 86400, "h": 3600, "m": 60, "s": 1, "ms": 0.001}


def segundos(texto):
    """«2m59.56s» en segundos. También vale un número suelto. None si no se entiende."""
    texto = str(texto or "").strip()
    if re.fullmatch(r"\d+(\.\d+)?", texto):
        return float(texto)
    if not re.fullmatch(r"(\d+(\.\d+)?(ms|[dhms]))+", texto):
        return None
    return sum(float(n) * _UNIDADES[u] for n, u in re.findall(r"(\d+(?:\.\d+)?)(ms|[dhms])", texto))


def dentro_de(cuanto):
    """Un rato, dicho como lo diría una persona."""
    for tam, uno, varios in ((86400, "día", "días"), (3600, "hora", "horas"), (60, "minuto", "minutos")):
        if cuanto >= tam:
            n = round(cuanto / tam)
            return f"{n} {uno if n == 1 else varios}"
    return "menos de un minuto"


class Consultas:
    """`modelos`: {modelo: {quedan, de, llenas, espera}}. Las dos últimas son horas, en segundos desde 1970."""

    def __init__(self, fichero=None):
        self._fichero = fichero
        self.modelos = {}
        try:
            guardado = json.loads(fichero.read_text(encoding="utf-8"))
            self.modelos = {
                str(m): {c: float(d[c]) if c in ("llenas", "espera") else int(d[c]) for c in ("quedan", "de", "llenas", "espera")}
                for m, d in guardado.items()
            }
        except (AttributeError, OSError, ValueError, KeyError, TypeError):
            pass  # la primera vez no hay nada, y si está roto se vuelve a aprender solo

    def apuntar(self, modelo, estado, cabeceras):
        """Lo que cuenta Groq en las cabeceras de su respuesta."""
        ahora = time.time()
        antes = self.modelos.get(modelo, {"quedan": 0, "de": 0, "llenas": 0.0, "espera": 0.0})
        numero = {c: cabeceras.get(f"x-ratelimit-{c}-requests", "") for c in ("remaining", "limit")}
        if not numero["remaining"].isdigit() and estado != 429:
            return
        d = dict(antes, espera=0.0)
        if numero["remaining"].isdigit():
            d["quedan"] = int(numero["remaining"])
            d["de"] = int(numero["limit"]) if numero["limit"].isdigit() else max(antes["de"], d["quedan"])
            d["llenas"] = ahora + (segundos(cabeceras.get("x-ratelimit-reset-requests")) or 0)
        if estado == 429:  # ha dicho basta: hasta entonces, ni se intenta
            d["espera"] = ahora + (segundos(cabeceras.get("retry-after")) or 60)
        self.modelos[modelo] = d
        self._guardar()

    def puede(self, modelo):
        return self.modelos.get(modelo, {}).get("espera", 0) <= time.time()

    def vuelven(self, modelos):
        """Segundos que faltan para que se pueda usar alguno."""
        return max(0, min(self.modelos.get(m, {}).get("espera", 0) for m in modelos) - time.time())

    def ahora(self):
        """Lo que queda en este momento: pasada su hora, vuelven a estar todas."""
        t = time.time()
        return {
            m: {
                "quedan": d["de"] if t >= d["llenas"] else d["quedan"],
                "de": d["de"],
                "llenas_en": round(max(0, d["llenas"] - t)),
                "espera": round(max(0, d["espera"] - t)),
            }
            for m, d in self.modelos.items()
        }  # fmt: skip

    def olvidar(self):
        """Con otra clave, las cuentas son otras."""
        self.modelos = {}
        self._guardar()

    def _guardar(self):
        if self._fichero is not None:
            try:
                self._fichero.write_text(json.dumps(self.modelos), encoding="utf-8")
            except OSError:
                pass  # se queda en la memoria, que es lo que se usa