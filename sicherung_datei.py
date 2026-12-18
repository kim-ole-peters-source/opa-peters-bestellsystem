"""Dateibasierte OPSIC1/Fernet-Verarbeitung mit konstantem Speicherbedarf.

Das Format bleibt unverändert (Fernet-Spezifikation v0x80). Die kryptographischen
Operationen und die konstante HMAC-Prüfung übernimmt cryptography. Der Klartext
wird ausschließlich in einen privaten, namenlosen temporären Dateideskriptor
geschrieben; erst nach erfolgreicher Authentifizierung wird dieser freigegeben.
Keine TTL: auch alte Sicherungen müssen wiederherstellbar bleiben.
"""
import base64
import binascii
import contextlib
import os
import struct
import tempfile
import time

from cryptography.exceptions import InvalidSignature
from cryptography.fernet import InvalidToken
from cryptography.hazmat.primitives import hashes, hmac, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b"OPSIC1\n"
BLOCK = 1024 * 1024  # Vielfaches von vier für Base64


def verschluesseln(quelle, ziel, kennwort, ableiten):
    """Schreibt dasselbe Fernet-Token wie die bisherige Bytes-Funktion."""
    salz = os.urandom(16)
    key = base64.urlsafe_b64decode(ableiten(kennwort, salz))
    iv = os.urandom(16)
    kopf = b"\x80" + struct.pack(">Q", int(time.time())) + iv
    mac = hmac.HMAC(key[:16], hashes.SHA256())
    enc = Cipher(algorithms.AES(key[16:]), modes.CBC(iv)).encryptor()
    pad = padding.PKCS7(128).padder()
    ziel.write(MAGIC + salz)
    rest = b""

    def ausgabe(roh):
        nonlocal rest
        roh = rest + roh
        n = len(roh) - len(roh) % 3
        ziel.write(base64.urlsafe_b64encode(roh[:n]))
        rest = roh[n:]

    def ciphertext(roh):
        mac.update(roh)
        ausgabe(roh)

    mac.update(kopf)
    ausgabe(kopf)
    while True:
        block = quelle.read(BLOCK)
        if not block:
            break
        ciphertext(enc.update(pad.update(block)))
    ciphertext(enc.update(pad.finalize()) + enc.finalize())
    ausgabe(mac.finalize())
    ziel.write(base64.urlsafe_b64encode(rest))


def _dekodiert(quelle):
    """Strikte, kanonische Base64-Dekodierung ohne Token im Speicher."""
    ende = False
    while True:
        block = quelle.read(BLOCK)
        if not block:
            return
        if ende or len(block) % 4:
            raise InvalidToken
        try:
            roh = base64.b64decode(block, altchars=b"-_", validate=True)
        except (ValueError, binascii.Error) as exc:
            raise InvalidToken from exc
        if base64.urlsafe_b64encode(roh) != block:
            raise InvalidToken
        ende = b"=" in block
        yield roh


def _entschluesseln(quelle, ziel, kennwort, salz, ableiten):
    key = base64.urlsafe_b64decode(ableiten(kennwort, salz))
    teile = _dekodiert(quelle)
    anfang = next(teile, b"")
    if len(anfang) < 25 or anfang[0] != 0x80:
        raise InvalidToken
    kopf, rest = anfang[:25], anfang[25:]
    mac = hmac.HMAC(key[:16], hashes.SHA256())
    mac.update(kopf)
    dec = Cipher(algorithms.AES(key[16:]), modes.CBC(kopf[9:25])).decryptor()
    unpad = padding.PKCS7(128).unpadder()
    anzahl = 0

    def weiter(roh):
        nonlocal rest, anzahl
        daten = rest + roh
        if len(daten) <= 32:
            rest = daten
            return
        daten, rest = daten[:-32], daten[-32:]
        anzahl += len(daten)
        mac.update(daten)
        ziel.write(unpad.update(dec.update(daten)))

    weiter(b"")
    for block in teile:
        weiter(block)
    if len(rest) != 32 or anzahl < 16 or anzahl % 16:
        raise InvalidToken
    try:
        # Kein Klartext wird an den Aufrufer übergeben, bevor dieser Test besteht.
        mac.verify(rest)
        ziel.write(unpad.update(dec.finalize()) + unpad.finalize())
    except (InvalidSignature, ValueError) as exc:
        raise InvalidToken from exc
    ziel.seek(0)


@contextlib.contextmanager
def lesbar(pfad, kennwort, ableiten):
    """Verifizierter Klartext als Datei, nie als großer Bytes-Wert.

    Temporärdatei auf derselben Platte wie das Paket (nicht in einem RAM-tmpfs).
    Historische, unverschlüsselte gzip-Pakete bleiben lesbar.
    """
    with open(pfad, "rb") as quelle:
        kopf = quelle.read(len(MAGIC))
        if kopf != MAGIC:
            if not kopf.startswith(b"\x1f\x8b") or os.fspath(pfad).endswith(".verschluesselt"):
                raise InvalidToken
            quelle.seek(0)
            yield quelle
            return
        salz = quelle.read(16)
        if len(salz) != 16:
            raise InvalidToken
        if not kennwort:
            raise ValueError("Für dieses Paket wird das Kennwort gebraucht.")
        with tempfile.TemporaryFile(mode="w+b", dir=os.path.dirname(os.path.abspath(pfad))) as ziel:
            _entschluesseln(quelle, ziel, kennwort, salz, ableiten)
            yield ziel
