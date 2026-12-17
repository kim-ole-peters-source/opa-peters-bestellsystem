#!/usr/bin/env python3
"""Prüft den Teil von mailkonten_einrichten.sh, der die Anmeldung prüft und die Kontendatei schreibt – mit nachgebautem STRATO
(keine echte Verbindung). Der Rahmen des Skripts (Rechte, Dienst, Neustart) läuft nur auf dem Server.
Aufruf: python3 werkzeuge/mailkonten_skript_test.py"""
import imaplib
import json
import os
import smtplib
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


PASSWOERTER = {"info@opapeters.de": "richtig", "b2b@opapeters.de": "richtig2"}


class FalschesImap:
    def __init__(self, host, port, timeout=None):
        assert host == "imap.strato.de" and port == 993

    def login(self, b, p):
        if PASSWOERTER.get(b) != p:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Sent) "/" "Gesendete Objekte"', b'(\\Trash) "/" "Papierkorb"']

    def logout(self):
        pass


class FalschesSmtp:
    def __init__(self, host, port, timeout=None):
        assert host == "smtp.strato.de" and port == 465

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, b, p):
        if PASSWOERTER.get(b) != p:
            raise smtplib.SMTPAuthenticationError(535, b"no")


def lauf(code, adresse, passwort, datei):
    os.environ.update({"MK_ADRESSE": adresse, "MK_PASSWORT": passwort, "MK_DATEI": datei})
    try:
        exec(compile(code, "mailkonten_einrichten.sh", "exec"), {"__name__": "__main__"})
        return 0
    except SystemExit as e:
        return int(e.code or 0)


def main():
    text = open(os.path.join(HIER, "mailkonten_einrichten.sh"), encoding="utf-8").read()
    code = text.split("<<'PYEND'\n", 1)[1].split("\nPYEND\n", 1)[0]
    imaplib.IMAP4_SSL, smtplib.SMTP_SSL = FalschesImap, FalschesSmtp
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "k.json")
        with open(datei, "w", encoding="utf-8") as f:
            json.dump({"kunden": {"benutzer": "info@opapeters.de", "passwort": "alt", "unternehmen_id": 1, "imap_host": "imap.strato.de"}}, f)
        pruefe("S1", "falsches Passwort: abgelehnt, Datei unverändert", lauf(code, "info@opapeters.de", "falsch", datei) == 1
               and json.load(open(datei))["kunden"]["passwort"] == "alt")
        pruefe("S2", "richtiges Passwort: angenommen", lauf(code, "info@opapeters.de", "richtig", datei) == 0)
        k = json.load(open(datei))
        pruefe("S3", "vorhandenes Konto behält seinen Namen und das Unternehmen (keine doppelten Mails)", list(k) == ["kunden"]
               and k["kunden"]["passwort"] == "richtig" and k["kunden"]["unternehmen_id"] == 1, list(k))
        pruefe("S4", "Gesendet-Ordner automatisch erkannt", k["kunden"]["gesendet_ordner"] == "Gesendete Objekte", k["kunden"].get("gesendet_ordner"))
        pruefe("S5", "STRATO-Server und Absender eingetragen", k["kunden"]["smtp_host"] == "smtp.strato.de" and k["kunden"]["absender"] == "info@opapeters.de")
        lauf(code, "b2b@opapeters.de", "richtig2", datei)
        k = json.load(open(datei))
        pruefe("S6", "neues Konto unter seiner Adresse angehängt, Reihenfolge bleibt", list(k) == ["kunden", "b2b@opapeters.de"], list(k))
        pruefe("S7", "unbekanntes Postfach: abgelehnt", lauf(code, "bestellung@opapeters.de", "egal", datei) == 1 and len(json.load(open(datei))) == 2)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
