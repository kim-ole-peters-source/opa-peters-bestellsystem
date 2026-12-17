#!/usr/bin/env python3
"""Versand der Server-Mails (Tagesmail, Zeiten-Export, Monatserinnerung, Beleg anfordern, Test-Mail) über das unter „Mailkonten“
gewählte Konto bzw. den Server-Versand. Kein echter Mailserver: die Verbindung wird nachgebaut.  Aufruf: python3 werkzeuge/mailversand_test.py"""
import json
import os
import shutil
import sys
import tempfile
from email.message import EmailMessage

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = tempfile.mkdtemp(prefix="mailversand-")
os.environ.update({"DATA_DIR": ORDNER, "TEST_MODUS": "", "SMTP_HOST": "server.example", "SMTP_PORT": "587", "SMTP_USER": "server@example.org",
                   "SMTP_PASSWORD": "pw-server", "SMTP_FROM": "server@example.org", "OP_MAIL_KONTEN_DATEI": os.path.join(ORDNER, "konten.json")})
sys.path.insert(0, HIER)
import app  # noqa: E402
import mailbasis as mb  # noqa: E402
import datenbank as dbk  # noqa: E402

ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


class FalscheVerbindung:
    gesendet = []

    def __init__(self, host, port):
        self.host, self.port = host, int(port)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pw):
        self.user = user

    def send_message(self, msg):
        FalscheVerbindung.gesendet.append({"host": self.host, "port": self.port, "user": self.user, "from": msg["From"], "to": msg["To"],
                                           "betreff": msg["Subject"]})


def main():
    try:
        with open(os.environ["OP_MAIL_KONTEN_DATEI"], "w", encoding="utf-8") as f:
            json.dump({"kunden": {"smtp_host": "smtp.kunden.example", "smtp_port": 465, "benutzer": "info@example.org", "passwort": "pw1"},
                       "buero": {"smtp_host": "smtp.buero.example", "smtp_port": 465, "benutzer": "buero@example.org", "passwort": "pw2",
                                 "absender": "Opa Peters Büro <buero@example.org>"}}, f)
        os.chmod(os.environ["OP_MAIL_KONTEN_DATEI"], 0o600)
        dbk.einrichten(app.DB_PATH)
        mb.init(app.DB_PATH, os.path.join(ORDNER, "ablage"), {"unternehmen": lambda: 1})
        app.bh.init(ORDNER)
        dbk.einrichten(app.BH_DB_PATH)
        app.smtp_oeffnen = FalscheVerbindung
        app.sich.protokollieren = lambda *a, **k: None   # Änderungsprotokoll prüft mailkonten_web.py im laufenden Programm

        def senden(art):
            m = EmailMessage()
            m["Subject"], m["To"], m["From"] = art, "ziel@example.org", "alt@example.org"
            m.set_content("x")
            app.mail_verschicken(art, m)
            return FalscheVerbindung.gesendet[-1]

        g = senden("tagesmail")
        pruefe("V1", "noch nichts gespeichert: Tagesmail wie bisher über den Server-Versand", g["host"] == "server.example" and g["from"] == "server@example.org", g)
        mb.zuordnung_speichern(1, {"kunden_abruf": "kunden", "kunden_senden": "kunden", "tagesmail": "buero", "beleg_anfordern": "buero"}, "Test")
        g = senden("tagesmail")
        pruefe("V2", "Tagesmail über das gewählte Konto, Absender dieses Kontos", g["host"] == "smtp.buero.example" and g["port"] == 465
               and g["user"] == "buero@example.org" and "buero@example.org" in g["from"], g)
        g = senden("zeiten_export")
        pruefe("V3", "Zeiten-Export ohne Auswahl: Server-Versand", g["host"] == "server.example", g)
        ok, fehler = app.mail_senden("lieferant@example.org", "Beleg fehlt", "Bitte senden", "beleg_anfordern")
        g = FalscheVerbindung.gesendet[-1]
        pruefe("V4", "Beleg anfordern über das gewählte Konto an die eingetragene Adresse", ok and g["host"] == "smtp.buero.example"
               and g["to"] == "lieferant@example.org", (ok, fehler, g))
        ok, _ = app.mail_senden("chef@example.org", "Erinnerung", "x", "bh_erinnerung")
        pruefe("V5", "Monatserinnerung ohne Auswahl: Server-Versand", ok and FalscheVerbindung.gesendet[-1]["host"] == "server.example")
        for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
            os.environ.pop(k)
        pruefe("V6", "ohne Server-Versand: Tagesmail geht trotzdem über das gewählte Konto", app.versand_bereit("tagesmail")
               and senden("tagesmail")["host"] == "smtp.buero.example")
        ok, fehler = app.mail_senden("x@example.org", "x", "x", "bh_erinnerung")
        pruefe("V7", "ohne Server-Versand und ohne Konto: verständliche Meldung, nichts gesendet", not ok and "nicht eingerichtet" in fehler, fehler)
        app.mail_empfaenger_speichern({"tagesmail": "a@example.org", "zeiten_export": "", "bh_erinnerung": "b@example.org"}, "Test")
        e = app.mail_empfaenger_lesen()
        pruefe("V8", "Empfänger landen an den bisherigen Stellen (leerer Zeiten-Export = info@opapeters.de wie bisher)",
               e == {"tagesmail": "a@example.org", "zeiten_export": "info@opapeters.de", "bh_erinnerung": "b@example.org"}, e)
    finally:
        shutil.rmtree(ORDNER, ignore_errors=True)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
