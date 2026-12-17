#!/usr/bin/env python3
"""Automatischer Abruf des Kundenpostfachs (alle 15 Minuten): Lauf, Sperre, Unternehmen, Abstand, IMAP-Suche.
Nur simulierte Postfächer, keine echte Verbindung.  Aufruf: python3 werkzeuge/mailabruf_test.py"""
import json
import os
import shutil
import sys
import tempfile
import threading
from datetime import date
from email.message import EmailMessage
from email.utils import make_msgid

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import auftraege as au  # noqa: E402
import mailbasis as mb  # noqa: E402

ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


def roh(betreff):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "kunde@example.org", "info@example.org", betreff
    m["Message-ID"] = make_msgid(domain="test.example")
    m["Date"] = "Wed, 16 Dec 2026 09:00:00 +0100"
    m.set_content("Hallo, eine Frage.")
    return m.as_bytes()


class FalschesImap:
    """Ersetzt imaplib.IMAP4_SSL: merkt sich Ordner und Suchbefehl."""
    letzte = {}

    def __init__(self, host, port, timeout=None):
        FalschesImap.letzte = {"timeout": timeout}

    def login(self, b, p):
        pass

    def select(self, ordner, readonly=False):
        FalschesImap.letzte["ordner"] = ordner
        return ("NO", [b""]) if "Gibtsnicht" in ordner else ("OK", [b"0"])

    def search(self, charset, *kriterien):
        FalschesImap.letzte["suche"] = kriterien
        return "OK", [b""]

    def logout(self):
        pass


def main():
    ordner = tempfile.mkdtemp(prefix="mailabruf-")
    os.environ.pop("TEST_MODUS", None)
    try:
        db = os.path.join(ordner, "t.db")
        dbk.einrichten(db)
        kb.init(db)
        au.init(db, kb, {"unternehmen": lambda: 1, "pin_zuordnen": lambda *a: (None, "", 0), "onlineshop": None, "get_locations": lambda: []})
        lokal = threading.local()
        mb.init(db, os.path.join(ordner, "ablage"), {"unternehmen": lambda: int(getattr(lokal, "uid", 1) or 1)})
        konten = os.path.join(ordner, "konten.json")
        with open(konten, "w", encoding="utf-8") as f:
            json.dump({"kunden": {"imap_host": "x", "smtp_host": "x", "benutzer": "info@example.org", "passwort": "geheim", "unternehmen_id": 2}}, f)
        os.chmod(konten, 0o600)
        os.environ["OP_MAIL_KONTEN_DATEI"] = konten

        print("M1 Lauf")
        pf = mb.SimuliertesPostfach()
        pf.eingang += [roh("Frage 1"), roh("Frage 2")]
        fabrik = lambda: (pf, "kunden", "info@example.org")  # noqa: E731
        setzen = lambda uid: setattr(lokal, "uid", int(uid or 1))  # noqa: E731
        text = mb.automatik_lauf(fabrik, setzen, voll=True)
        pruefe("M1a", "zwei neue Nachrichten werden übernommen", text and text.startswith("2 neue"), text)
        text = mb.automatik_lauf(fabrik, setzen)
        pruefe("M1b", "zweiter Lauf: nichts doppelt", text and text.startswith("0 neue") and "2 schon bekannt" in text, text)
        con = dbk.verbinden(db)
        uids = {z[0] for z in con.execute("SELECT unternehmen_id FROM mail_nachrichten")}
        con.close()
        pruefe("M1c", "Nachrichten landen im Unternehmen aus der Kontendatei", uids == {2}, str(uids))
        pruefe("M1d", "Status für die Seite E-Mails", mb.AUTOMATIK["letzter_lauf"] and not mb.AUTOMATIK["fehler"])
        pruefe("M1e", "es wird nie etwas gesendet", pf.ausgang == [])

        print("M2 Sperre und Fehler")
        mb._abruf_sperre.acquire()
        try:
            pruefe("M2a", "läuft schon ein Abruf, startet kein zweiter", mb.automatik_lauf(fabrik, setzen) is None)
        finally:
            mb._abruf_sperre.release()

        def kaputt():
            raise mb.Fehler("keine Verbindung (Test)")
        try:
            mb.automatik_lauf(kaputt, setzen)
            geworfen = False
        except mb.Fehler:
            geworfen = True
        pruefe("M2b", "Fehler wird gemeldet und auf der Seite angezeigt", geworfen and mb.AUTOMATIK["fehler"] and "keine Verbindung" in mb.AUTOMATIK["meldung"])
        pruefe("M2c", "Sperre ist nach einem Fehler wieder frei", mb._abruf_sperre.acquire(blocking=False))
        mb._abruf_sperre.release()

        print("M3 Abstand und Einschalten")
        for wert, soll in (("", 15), ("15", 15), ("30", 30), ("2", 5), ("0", 0), ("abc", 15)):
            if wert:
                os.environ["OP_MAIL_ABRUF_MINUTEN"] = wert
            else:
                os.environ.pop("OP_MAIL_ABRUF_MINUTEN", None)
            pruefe("M3a", f"Abstand '{wert or 'Standard'}' -> {soll} Minuten", mb.automatik_minuten() == soll, str(mb.automatik_minuten()))
        os.environ["OP_MAIL_ABRUF_MINUTEN"] = "0"
        pruefe("M3b", "0 Minuten: kein Hintergrundabruf", mb.automatik_starten(fabrik, setzen) is False)
        os.environ.pop("OP_MAIL_ABRUF_MINUTEN", None)
        os.environ["TEST_MODUS"] = "1"
        pruefe("M3c", "Testbetrieb: kein Hintergrundabruf", mb.automatik_starten(fabrik, setzen) is False)
        os.environ.pop("TEST_MODUS", None)

        print("M4 IMAP-Anfragen (ohne Verbindung)")
        import imaplib
        echt = imaplib.IMAP4_SSL
        imaplib.IMAP4_SSL = FalschesImap
        try:
            p = mb.ImapSmtpPostfach({"imap_host": "x", "benutzer": "b", "passwort": "p", "gesendet_ordner": "Gesendete Objekte"})
            p.abrufen("INBOX", date(2026, 12, 3))
            pruefe("M4a", "nur Nachrichten ab einem Tag (englischer Monatsname)", FalschesImap.letzte["suche"] == ("SINCE", "03-Dec-2026"), str(FalschesImap.letzte))
            pruefe("M4b", "Verbindung hat eine Zeitgrenze", FalschesImap.letzte["timeout"] == 60)
            p.abrufen("INBOX")
            pruefe("M4c", "ohne Datum: ganzes Postfach", FalschesImap.letzte["suche"] == ("ALL",))
            p.abrufen("Sent")
            pruefe("M4d", "Gesendet-Ordner aus der Einstellung, in Anführungszeichen", FalschesImap.letzte["ordner"] == '"Gesendete Objekte"', FalschesImap.letzte["ordner"])
            p2 = mb.ImapSmtpPostfach({"imap_host": "x", "benutzer": "b", "passwort": "p", "gesendet_ordner": "Gibtsnicht"})
            try:
                p2.abrufen("Sent")
                fehler = None
            except mb.Fehler as f:
                fehler = str(f)
            pruefe("M4e", "fehlender Ordner gibt eine verständliche Meldung", fehler and "Gibtsnicht" in fehler, str(fehler))
        finally:
            imaplib.IMAP4_SSL = echt
    finally:
        shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
