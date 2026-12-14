#!/usr/bin/env python3
"""AP13: erzeugt das Schlüsselpaar für Web-Push (VAPID) direkt auf dem Server – ohne Kosten, ohne Fremddienst.

Aufruf (auf dem Server, einmalig):  sudo python3 werkzeuge/vapid_schluessel_erzeugen.py [Zielordner]
Standard-Zielordner: /etc/opa-peters   (genau dort sucht das Programm: push_private.pem, push_public.pem)

Schutzregeln:
- Existiert schon ein Schlüssel, wird NICHTS überschrieben (sonst würden alle registrierten Geräte stumm). Ein neuer Schlüssel
  ist nur nach ausdrücklichem Entschluss möglich: vorhandene Dateien selbst umbenennen, dann erneut starten.
- Die private Datei erhält Rechte 600 (nur Besitzer). Es wird KEIN Schlüsselinhalt ausgegeben – nur Pfade.
- Nichts davon gehört ins GitHub-Repository. Der Schlüssel muss zusätzlich in die verschlüsselte Schlüsselsicherung (docs/WIEDERHERSTELLUNG.md).
"""
import os
import stat
import sys


def main():
    ziel = sys.argv[1] if len(sys.argv) > 1 else "/etc/opa-peters"
    privat, oeffentlich = os.path.join(ziel, "push_private.pem"), os.path.join(ziel, "push_public.pem")
    if os.path.exists(privat) or os.path.exists(oeffentlich):
        print("Es gibt bereits einen Push-Schlüssel – nichts wurde verändert.\n"
              "Ein neuer Schlüssel macht alle angemeldeten Geräte ungültig (sie müssten Push neu einrichten).")
        return 2
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except ImportError:
        print("Das Paket „cryptography“ fehlt (pip install cryptography).")
        return 1
    os.makedirs(ziel, mode=0o750, exist_ok=True)
    schluessel = ec.generate_private_key(ec.SECP256R1())
    pem = schluessel.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    oeff = schluessel.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    fd = os.open(privat, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    with open(oeffentlich, "wb") as f:
        f.write(oeff)
    os.chmod(oeffentlich, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP)
    print(f"Fertig. Privater Schlüssel: {privat} (nur Besitzer lesbar). Öffentlicher Schlüssel: {oeffentlich}.")
    print("Nächste Schritte: Dienst neu starten; Schlüssel in die verschlüsselte Schlüsselsicherung aufnehmen; NICHT in Git ablegen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
