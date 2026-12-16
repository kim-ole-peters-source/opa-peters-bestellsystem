"""Prüfung des Push-Schlüsselpaars (VAPID): Gehört der veröffentlichte öffentliche Schlüssel zum signierenden privaten Schlüssel?

Es wird nichts verändert, nichts erzeugt und nichts ausgegeben, was den privaten Schlüssel verrät. Die produktiven Schlüssel werden
niemals automatisch ersetzt. Ergebnis: ein kurzes Wort (Status) und eine zwölfstellige Kennung des öffentlichen Schlüssels.
"""
import base64
import hashlib
import os

STATUS_TEXT = {
    "ok": "Das Schlüsselpaar passt zusammen.",
    "fehlt": "Es ist kein vollständiges Schlüsselpaar eingerichtet.",
    "unlesbar": "Ein Schlüssel ist nicht lesbar (kein gültiger Schlüssel).",
    "falscher_typ": "Ein Schlüssel hat nicht den für Web-Push vorgeschriebenen Typ (P-256).",
    "passt_nicht": "Der öffentliche Schlüssel gehört NICHT zum privaten Schlüssel. Push-Dienste lehnen Sendungen dann ab (z. B. VapidPkHashMismatch).",
}


def _punkt(zahlen):
    return (int(zahlen.x), int(zahlen.y))


def pruefen(public_pem, private_pem_oder_datei):
    """-> {"status": …, "text": …, "kennung": 12 Zeichen oder ""} ohne Schlüsselinhalt."""
    if not public_pem or not private_pem_oder_datei:
        return {"status": "fehlt", "text": STATUS_TEXT["fehlt"], "kennung": ""}
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        pub = serialization.load_pem_public_key(public_pem.encode("utf-8") if isinstance(public_pem, str) else public_pem)
        priv_roh = private_pem_oder_datei
        if isinstance(priv_roh, str) and "-----BEGIN" not in priv_roh and os.path.exists(priv_roh):
            priv_roh = open(priv_roh, "rb").read()
        elif isinstance(priv_roh, str):
            priv_roh = priv_roh.encode("utf-8")
        priv = serialization.load_pem_private_key(priv_roh, password=None)
    except Exception:
        return {"status": "unlesbar", "text": STATUS_TEXT["unlesbar"], "kennung": ""}
    if not isinstance(pub, ec.EllipticCurvePublicKey) or not isinstance(priv, ec.EllipticCurvePrivateKey) \
            or not isinstance(pub.curve, ec.SECP256R1) or not isinstance(priv.curve, ec.SECP256R1):
        return {"status": "falscher_typ", "text": STATUS_TEXT["falscher_typ"], "kennung": ""}
    zahlen = pub.public_numbers()
    roh = b"\x04" + zahlen.x.to_bytes(32, "big") + zahlen.y.to_bytes(32, "big")
    schluessel = base64.urlsafe_b64encode(roh).decode("ascii").rstrip("=")
    kennung = hashlib.sha256(schluessel.encode()).hexdigest()[:12]
    status = "ok" if _punkt(priv.public_key().public_numbers()) == _punkt(zahlen) else "passt_nicht"
    return {"status": status, "text": STATUS_TEXT[status], "kennung": kennung}
