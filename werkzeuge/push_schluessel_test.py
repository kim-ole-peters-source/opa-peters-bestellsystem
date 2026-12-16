#!/usr/bin/env python3
"""Test der Schlüsselpaar-Prüfung (push_schluessel.py) mit künstlich erzeugten Schlüsseln – berührt keine echten Schlüssel."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import push_schluessel as ps  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

ok = 0
alle = 0


def melde(n, text, gut, info=""):
    global ok, alle
    alle += 1
    ok += bool(gut)
    print(f"{n:4} {'OK    ' if gut else 'FEHLER'} {text} {'' if gut else info}")


def paar(kurve=ec.SECP256R1()):
    p = ec.generate_private_key(kurve)
    priv = p.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    pub = p.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return pub, priv


pub1, priv1 = paar()
pub2, priv2 = paar()
r = ps.pruefen(pub1, priv1)
melde("V1", "zusammengehöriges Paar wird erkannt", r["status"] == "ok" and len(r["kennung"]) == 12, r)
r = ps.pruefen(pub1, priv2)
melde("V2", "fremder privater Schlüssel (Ursache von VapidPkHashMismatch) wird erkannt", r["status"] == "passt_nicht", r)
with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, "privat.pem")
    open(f, "w").write(priv1)
    r = ps.pruefen(pub1, f)
    melde("V3", "privater Schlüssel aus Datei", r["status"] == "ok", r)
    os.chmod(f, 0o600)
melde("V4", "fehlender Schlüssel", ps.pruefen("", priv1)["status"] == "fehlt" and ps.pruefen(pub1, "")["status"] == "fehlt")
melde("V5", "unlesbarer Schlüssel", ps.pruefen("kein schluessel", priv1)["status"] == "unlesbar")
p384, q384 = paar(ec.SECP384R1())
melde("V6", "falscher Kurventyp wird abgewiesen", ps.pruefen(p384, q384)["status"] == "falscher_typ")
r = ps.pruefen(pub1, priv2)
melde("V7", "Ausgabe enthält keinen Schlüsselinhalt", "BEGIN" not in str(r) and priv2.split("\n")[1] not in str(r))
print(f"\nErgebnis: {ok}/{alle} bestanden")
sys.exit(0 if ok == alle else 1)
