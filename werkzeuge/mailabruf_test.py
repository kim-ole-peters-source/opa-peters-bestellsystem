#!/usr/bin/env python3
"""Mailkonten und automatischer Abruf (alle 15 Minuten): Zuordnung je Zweck, Lauf, Sperre, Unternehmen, Abstand, IMAP-Suche.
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


def _fehler(f, *a):
    try:
        f(*a)
    except mb.Fehler as e:
        return str(e)
    return None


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
        postfaecher = {"kunden": pf}
        protokoll = []
        mb.H["protokoll"] = lambda *a: protokoll.append(a)

        def fabrik(zweck):
            name = mb.konto_fuer(zweck, mb.H["unternehmen"]())
            if not name:
                raise mb.Fehler("kein Konto")
            return postfaecher.setdefault(name, mb.SimuliertesPostfach()), name, name + "@example.org"
        setzen = lambda uid: setattr(lokal, "uid", int(uid or 1))  # noqa: E731
        text = mb.automatik_lauf(fabrik, setzen, voll=True)
        pruefe("M1a", "ohne Zuordnung wie bisher: erstes Konto, zwei neue Kundenmails", text == "kunden: 2 neue Kundenmails", text)
        text = mb.automatik_lauf(fabrik, setzen)
        pruefe("M1b", "zweiter Lauf: nichts doppelt", text == "kunden: 0 neue Kundenmails", text)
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

        def kaputt(zweck):
            raise mb.Fehler("keine Verbindung (Test)")
        mb.automatik_lauf(kaputt, setzen)
        pruefe("M2b", "Fehler wird gemeldet und auf der Seite angezeigt", mb.AUTOMATIK["fehler"] and "keine Verbindung" in mb.AUTOMATIK["meldung"], mb.AUTOMATIK["meldung"])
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

        print("M5 Welches Konto wofür")
        with open(konten, "w", encoding="utf-8") as f:
            json.dump({"kunden": {"benutzer": "info@example.org", "passwort": "geheim", "unternehmen_id": 2},
                       "rechnung": {"benutzer": "rechnung@example.org", "passwort": "geheim"},
                       "zweitfirma": {"benutzer": "info@zweit.example", "passwort": "geheim"}}, f)
        pruefe("M5a", "Übersicht zeigt Namen und Adressen, keine Passwörter", "geheim" not in repr(mb.konten_uebersicht()) and
               mb.konten_uebersicht()[0][1] == ("rechnung", "rechnung@example.org"))
        pruefe("M5b", "ohne Zuordnung: erstes Konto für jeden Zweck (bisheriges Verhalten)", mb.konto_fuer("rechnungen_abruf", 1) == "kunden")
        fehler = _fehler(mb.zuordnung_speichern, 2, {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "kunden"}, "Chef")
        pruefe("M5c", "dasselbe Postfach für Kundenmails und Rechnungen wird abgelehnt", fehler and "demselben Postfach" in fehler, str(fehler))
        fehler = _fehler(mb.zuordnung_speichern, 2, {"kunden_abruf": "gibtsnicht"}, "Chef")
        pruefe("M5d", "unbekanntes Konto wird abgelehnt", fehler and "gibtsnicht" in fehler, str(fehler))
        mb.zuordnung_speichern(2, {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung"}, "Chef")
        z2 = mb.zuordnung(2)
        pruefe("M5e", "Zuordnung gespeichert, übrige Mails über den Server-Versand", {k: z2.get(k) for k in ("kunden_abruf", "kunden_senden", "rechnungen_abruf")}
               == {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung"}
               and all(z2.get(k) == "" for k in mb.SERVER_VERSAND), str(z2))
        pruefe("M5f", "Änderung steht im Protokoll (Unternehmen 2)", protokoll and protokoll[-1][1] == "mailkonten" and protokoll[-1][6] == 2, str(protokoll[-1:]))
        pruefe("M5g", "Rechnungen nutzen jetzt ihr eigenes Konto", mb.konto_fuer("rechnungen_abruf", 2) == "rechnung")
        fehler = _fehler(mb.zuordnung_speichern, 3, {"kunden_abruf": "kunden"}, "Chef")
        pruefe("M5h", "ein anderes Unternehmen kann dasselbe Postfach nicht abrufen", fehler and "anderen Unternehmen" in fehler, str(fehler))
        mb.zuordnung_speichern(3, {"kunden_abruf": "zweitfirma", "kunden_senden": "zweitfirma"}, "Chef")
        pruefe("M5i", "nicht benutzter Zweck: kein Konto", mb.konto_fuer("rechnungen_abruf", 3) is None)
        pruefe("M5j", "Abruf-Liste: je Unternehmen seine Postfächer", sorted(mb.abruf_auftraege()) ==
               [(2, "kunden_abruf", "kunden"), (2, "rechnungen_abruf", "rechnung"), (3, "kunden_abruf", "zweitfirma")], str(mb.abruf_auftraege()))
        postfaecher["rechnung"] = mb.SimuliertesPostfach()
        postfaecher["rechnung"].eingang.append(roh("Rechnung 4711"))
        postfaecher["zweitfirma"] = mb.SimuliertesPostfach()
        postfaecher["zweitfirma"].eingang.append(roh("Frage Zweitfirma"))
        nachlauf = []
        text = mb.automatik_lauf(fabrik, setzen, rechnungen_nachlauf=lambda uid: nachlauf.append(uid) or 1)
        pruefe("M5k", "Lauf holt alle zugeordneten Postfächer", "rechnung: 1 neue Mails für Rechnungen, 1 Rechnung(en) erkannt" in text
               and "zweitfirma: 1 neue Kundenmails" in text, text)
        con = dbk.verbinden(db)
        z = {r[0]: (r[1], r[2]) for r in con.execute("SELECT betreff, unternehmen_id, bereich FROM mail_nachrichten")}
        con.close()
        pruefe("M5l", "Rechnungsmail im Bereich Buchhaltung von Unternehmen 2", z.get("Rechnung 4711") == (2, "buchhaltung"), str(z))
        pruefe("M5m", "Mail der Zweitfirma bleibt bei Unternehmen 3", z.get("Frage Zweitfirma") == (3, "auftrag"), str(z))
        pruefe("M5n", "Rechnungserkennung läuft für das richtige Unternehmen", nachlauf == [2], str(nachlauf))
        os.environ["TEST_MODUS"] = "1"
        fehler = _fehler(mb.postfach_fuer, "kunden_abruf", 2)
        pruefe("M5o", "Testbetrieb: nie eine echte Verbindung", fehler and "Testbetrieb" in fehler)
        os.environ.pop("TEST_MODUS", None)
        fehler = _fehler(mb.postfach_fuer, "rechnungen_abruf", 3)
        pruefe("M5p", "kein Konto gewählt: verständliche Meldung", fehler and "Mailkonten" in fehler, str(fehler))

        print("M6 Absender der Server-Mails")
        mb.H["unternehmen"] = lambda: 4
        pruefe("M6a", "noch nichts gespeichert: Server-Mails über den Server-Versand (wie bisher)", mb.versandkonto("tagesmail") is None
               and mb.konto_fuer("kunden_senden", 4) == "kunden")
        with open(konten, "w", encoding="utf-8") as f:
            json.dump({"kunden": {"smtp_host": "smtp.example", "benutzer": "info@example.org", "passwort": "geheim"},
                       "buero": {"smtp_host": "smtp.example", "benutzer": "buero@example.org", "passwort": "geheim", "absender": "Büro <buero@example.org>"}}, f)
        mb.zuordnung_speichern(4, {"kunden_senden": "kunden", "tagesmail": "buero", "zeiten_export": ""}, "Chef")
        cfg = mb.versandkonto("tagesmail")
        pruefe("M6b", "Tagesmail über das gewählte Konto", cfg and cfg["benutzer"] == "buero@example.org")
        pruefe("M6c", "nicht gewählt: Server-Versand", mb.versandkonto("zeiten_export") is None)
        fehler = _fehler(mb.zuordnung_speichern, 4, {"tagesmail": "weg"}, "Chef")
        pruefe("M6d", "unbekanntes Konto als Absender abgelehnt", fehler and "weg" in fehler, str(fehler))
        with open(konten, "w", encoding="utf-8") as f:
            json.dump({"kunden": {"smtp_host": "smtp.example", "benutzer": "info@example.org", "passwort": "geheim"}}, f)
        pruefe("M6e", "Konto aus der Datei entfernt: zurück auf Server-Versand statt Fehler", mb.versandkonto("tagesmail") is None)
        mb.H["unternehmen"] = lambda: int(getattr(lokal, "uid", 1) or 1)

        print("M4 IMAP-Anfragen (ohne Verbindung)")
        import imaplib
        echt = imaplib.IMAP4_SSL
        imaplib.IMAP4_SSL = FalschesImap
        try:
            p = mb.ImapSmtpPostfach({"imap_host": "x", "benutzer": "b", "passwort": "p", "gesendet_ordner": "Gesendete Objekte"})
            list(p.abrufen("INBOX", date(2026, 12, 3)))
            pruefe("M4a", "nur Nachrichten ab einem Tag (englischer Monatsname)", FalschesImap.letzte["suche"] == ("SINCE", "03-Dec-2026"), str(FalschesImap.letzte))
            pruefe("M4b", "Verbindung hat eine Zeitgrenze", FalschesImap.letzte["timeout"] == 60)
            list(p.abrufen("INBOX"))
            pruefe("M4c", "ohne Datum: ganzes Postfach", FalschesImap.letzte["suche"] == ("ALL",))
            list(p.abrufen("Sent"))
            pruefe("M4d", "Gesendet-Ordner aus der Einstellung, in Anführungszeichen", FalschesImap.letzte["ordner"] == '"Gesendete Objekte"', FalschesImap.letzte["ordner"])
            p2 = mb.ImapSmtpPostfach({"imap_host": "x", "benutzer": "b", "passwort": "p", "gesendet_ordner": "Gibtsnicht"})
            try:
                list(p2.abrufen("Sent"))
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
