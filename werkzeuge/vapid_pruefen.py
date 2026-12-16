#!/usr/bin/env python3
"""Prüft, ob der öffentliche Push-Schlüssel zum privaten gehört (nur lesend, gibt keine Schlüssel aus).

Auf dem Server als Dienstbenutzer mit denselben Einstellungen wie der Dienst ausführen, z. B.:
    sudo -u opa-peters env $(grep -v '^#' /etc/opa-peters/opa-peters.env | xargs) python3 /opt/opa-peters/app/werkzeuge/vapid_pruefen.py
(Die Dateien liegen standardmäßig unter /etc/opa-peters/push_public.pem und push_private.pem; abweichende Pfade über PUSH_VAPID_PUBLIC_KEY_FILE
 und PUSH_VAPID_PRIVATE_KEY_FILE.) Ausgabe: Status und zwölfstellige Kennung – sonst nichts.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import push_schluessel as ps  # noqa: E402


def lies(pfad):
    try:
        return open(pfad, "r", encoding="utf-8").read().strip()
    except OSError:
        return ""


pub = os.environ.get("PUSH_VAPID_PUBLIC_KEY") or lies(os.environ.get("PUSH_VAPID_PUBLIC_KEY_FILE", "/etc/opa-peters/push_public.pem"))
priv_datei = os.environ.get("PUSH_VAPID_PRIVATE_KEY_FILE", "/etc/opa-peters/push_private.pem")
priv = priv_datei if os.path.exists(priv_datei) else (os.environ.get("PUSH_VAPID_PRIVATE_KEY") or "")
erg = ps.pruefen(pub, priv)
print(f"Status: {erg['status']} – {erg['text']}")
if erg["kennung"]:
    print(f"Kennung des öffentlichen Schlüssels: {erg['kennung']}")
sys.exit(0 if erg["status"] == "ok" else 1)
