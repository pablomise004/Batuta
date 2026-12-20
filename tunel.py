"""El cifrado entre el móvil y este ordenador. El servidor que hay en medio pasa bytes que no puede leer.

Cada aparato tiene una clave fija, que dice quién es, y por cada conexión los dos inventan otra de usar y tirar:

    móvil → 1 · su clave de usar y tirar
    ordenador → 2 · la suya, quién es, y una firma de todo lo anterior
    móvil → 3 · quién es, y su firma de lo mismo
    los dos → 9 · cuenta · mensaje cifrado (AES-256-GCM)

Firmar las dos claves impide que alguien se ponga en medio. Tirarlas impide leer mañana lo que se grabe hoy. La
cuenta siempre sube, así que repetir un mensaje no sirve de nada.
"""

import json
from hashlib import sha256

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

CURVA = ec.SECP256R1()
FIRMA = ec.ECDSA(hashes.SHA256())
DER = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
PUNTO = serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint


class Roto(Exception):
    """Lo que ha llegado no encaja: se tira esta conexión y se empieza otra."""


class Identidad:
    """La clave fija de este ordenador."""

    def __init__(self, privada=None):
        self._privada = serialization.load_der_private_key(privada, None) if privada else ec.generate_private_key(CURVA)
        self.publica = self._privada.public_key().public_bytes(*DER)
        self.id = sha256(self.publica).digest()

    def guardada(self):
        sin_clave = serialization.NoEncryption()  # la cifra Windows al guardarla: ver cifrado.py
        return self._privada.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, sin_clave)

    def firmar(self, datos):
        return self._privada.sign(datos, FIRMA)


def firmado(publica, datos, firma):
    """Si esa firma es de quien tiene esa clave."""
    try:
        clave = serialization.load_der_public_key(publica)
        if not isinstance(clave, ec.EllipticCurvePublicKey) or clave.curve.name != CURVA.name:
            return False
        clave.verify(firma, datos, FIRMA)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def sello(secreto, *datos):
    h = hmac.HMAC(secreto, hashes.SHA256())
    for d in datos:
        h.update(sha256(d).digest())
    return h.finalize()


def juntar(mensaje, adjunto=b""):
    texto = json.dumps(mensaje, separators=(",", ":"), ensure_ascii=False).encode()
    return len(texto).to_bytes(4, "big") + texto + adjunto


def separar(datos):
    largo = int.from_bytes(datos[:4], "big")
    if len(datos) < 4 or largo > len(datos) - 4:
        raise Roto("mensaje cortado")
    try:
        mensaje = json.loads(datos[4 : 4 + largo])
    except ValueError:
        raise Roto("mensaje ilegible") from None
    if not isinstance(mensaje, dict):
        raise Roto("mensaje raro")
    return mensaje, datos[4 + largo :]


class Tunel:
    """La punta del ordenador. `clave` es la del móvil: solo se sabe cuando está `listo`."""

    def __init__(self, yo, id_movil):
        self._yo, self._id_movil = yo, id_movil
        self._guion = self._mio = self._suyo = None
        self._va = self._llega = 0
        self.listo = False
        self.clave = None

    def saludo(self, datos):
        """Al mensaje 1 devuelve el 2. Al 3, nada: ya está `listo`."""
        if datos[:1] == b"\x01" and self._guion is None:
            return self._responder(datos[1:])
        if datos[:1] == b"\x03" and self._guion is not None and not self.listo:
            return self._comprobar(datos[1:])
        raise Roto("no toca ese mensaje")

    def _responder(self, suya):
        if len(suya) != 65 or suya[0] != 4:
            raise Roto("clave rara")
        mia = ec.generate_private_key(CURVA)
        try:
            secreto = mia.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVA, suya))
        except ValueError:
            raise Roto("clave rara") from None
        punto = mia.public_key().public_bytes(*PUNTO)
        self._guion = b"batuta-tunel-1" + self._id_movil + self._yo.id + suya + punto
        claves = HKDF(hashes.SHA256(), 64, salt=sha256(self._guion).digest(), info=b"batuta").derive(secreto)
        self._suyo, self._mio = AESGCM(claves[:32]), AESGCM(claves[32:])
        firma = self._yo.firmar(self._guion + b"pc")
        return b"\x02" + punto + len(self._yo.publica).to_bytes(2, "big") + self._yo.publica + firma

    def _comprobar(self, datos):
        largo = int.from_bytes(datos[:2], "big")
        clave, firma = datos[2 : 2 + largo], datos[2 + largo :]
        if sha256(clave).digest() != self._id_movil or not firmado(clave, self._guion + b"movil", firma):
            raise Roto("no es quien dice")
        self.clave, self.listo = clave, True

    @property
    def guion(self):
        """Lo que identifica esta conexión y ninguna otra."""
        return self._guion

    def cerrar_sobre(self, mensaje, adjunto=b""):
        self._va += 1
        cuenta = self._va.to_bytes(8, "big")
        return b"\x09" + cuenta + self._mio.encrypt(bytes(4) + cuenta, juntar(mensaje, adjunto), None)

    def abrir_sobre(self, datos):
        cuenta = int.from_bytes(datos[1:9], "big")
        if not self.listo or datos[:1] != b"\x09" or cuenta <= self._llega:
            raise Roto("fuera de turno")
        try:
            claro = self._suyo.decrypt(bytes(4) + datos[1:9], datos[9:], None)
        except (InvalidTag, ValueError):
            raise Roto("no es para aquí") from None
        self._llega = cuenta
        return separar(claro)
