#!/usr/bin/env python3
"""Viele Mails auf einmal (erster automatischer Abruf): lesbarer Text statt „kryptischer Zeichen“, Newsletter und automatische
Mails werden aussortiert (nicht gelöscht), EINE Aufgabe/Meldung statt einer je Mail, gesammelt abhaken, zurückholen,
erster Lauf nur die letzten Tage. Künstliche Daten, kein echtes Postfach.  Aufruf: python3 werkzeuge/mailflut_test.py"""
import os
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import auftraege as au  # noqa: E402
import mailbasis as mb  # noqa: E402
import benachrichtigungen as bn  # noqa: E402

ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


def roh(betreff, von="kundin@example.org", text="Hallo", html=None, kopf=None, tage_alt=0):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = von, "info@example.org", betreff, make_msgid(domain="example.org")
    m["Date"] = format_datetime(datetime.now().astimezone() - timedelta(days=tage_alt))
    for k, v in (kopf or {}).items():
        m[k] = v
    if html is None:
        m.set_content(text)
    else:
        m.set_content(html, subtype="html")
    return m.as_bytes()


def offene_aufgabe():
    return [a for a in au.aufgaben_offen() if a["art"] == "mail_unklar"]


def main():
    ordner = tempfile.mkdtemp(prefix="mailflut-")
    os.environ.pop("TEST_MODUS", None)
    try:
        db = os.path.join(ordner, "t.db")
        dbk.einrichten(db)
        kb.init(db)
        au.init(db, kb, {"unternehmen": lambda: 1, "pin_zuordnen": lambda *a: (None, "", 0), "onlineshop": None, "get_locations": lambda: []})
        mb.init(db, os.path.join(ordner, "ablage"), {"unternehmen": lambda: 1})

        print("T Text lesbar")
        newsletter = ('<html><head><style>body{margin:0}.x{color:#fff}</style><title>Angebot</title></head><body>'
                      '<div style="display:none">Vorschau&nbsp;\u034f&zwnj;&nbsp;\u034f&zwnj;&nbsp;\u200b</div>'
                      '<p>Gro&szlig;e&nbsp;Aktion &amp; Rabatt</p><script>var a=1;</script><p>Zweiter&#8203; Absatz</p></body></html>')
        t = mb.html_zu_text(newsletter)
        pruefe("T1", "HTML-Mail: kein Stil-/Skriptcode, Zeichencodes aufgelöst, keine Füllzeichen",
               "margin" not in t and "var a" not in t and "&" not in t.replace("& Rabatt", "") and "\u034f" not in t and "\u200b" not in t and "\u200c" not in t
               and "Große Aktion & Rabatt" in t and "Zweiter Absatz" in t, repr(t))
        pruefe("T2", "Absätze werden Zeilen", "Rabatt\n" in t, repr(t))
        alt = "Hallo&nbsp;Welt &amp; Co\u034f\u034f   \n\n\n\nEnde"
        pruefe("T3", "früher gespeicherter Text wird beim Anzeigen lesbar", mb.lesbar(alt) == "Hallo Welt & Co\n\nEnde", repr(mb.lesbar(alt)))
        pruefe("T4", "normaler Text bleibt unverändert", mb.lesbar("Bitte 2 Torten, 12 € & Kerzen\nDanke") == "Bitte 2 Torten, 12 € & Kerzen\nDanke")
        nid, _, _ = mb.nachricht_einlesen(roh("Nur HTML", html=newsletter), "info")
        con = dbk.verbinden(db)
        gespeichert = con.execute("SELECT text FROM mail_nachrichten WHERE id=?", (nid,)).fetchone()[0]
        pruefe("T5", "beim Einlesen wird der lesbare Text gespeichert", "margin" not in gespeichert and "Große Aktion" in gespeichert, repr(gespeichert))
        mb.ignorieren(nid)

        print("S Aussortieren")
        faelle = [("Newsletter Dezember", "shop@example.net", {"List-Unsubscribe": "<mailto:ab@example.net>"}, "aussortiert"),
                  ("Werbung", "werbung@example.net", {"Precedence": "bulk"}, "aussortiert"),
                  ("Abwesend", "kollege@example.net", {"Auto-Submitted": "auto-replied"}, "aussortiert"),
                  ("Ihr Paket", "noreply@example.net", {}, "aussortiert"),
                  ("Torte für Samstag?", "kundin@example.org", {}, "offen"),
                  ("Frage", "kunde@example.org", {"Auto-Submitted": "no"}, "offen")]
        for betreff, von, kopf, soll in faelle:
            mb.nachricht_einlesen(roh(betreff, von, kopf=kopf), "info")
            z = con.execute("SELECT zuordnung_status, zuordnung_grund FROM mail_nachrichten WHERE betreff=?", (betreff,)).fetchone()
            pruefe(f"S-{betreff}", f"{von} {kopf or ''} -> {soll}", z[0] == soll, tuple(z))
        pruefe("S7", "Aussortiertes zählt nicht als ungeklärt, bleibt aber gespeichert",
               mb.ungeklaerte_anzahl() == 2 and mb.aussortiert_anzahl() == 5, (mb.ungeklaerte_anzahl(), mb.aussortiert_anzahl()))
        gesendet = roh("Unsere Antwort", "info@example.org")
        mb.nachricht_einlesen(gesendet, "info", "auftrag", "aus")
        pruefe("S8", "gesendete Mails stehen nicht in der Liste „ohne Zuordnung“", all(m["richtung"] == "ein" for m in mb.ungeklaerte_mails()))

        print("A EINE Aufgabe und Meldung statt einer je Mail")
        a = offene_aufgabe()
        pruefe("A1", "eine Aufgabe mit Anzahl", len(a) == 1 and a[0]["anzahl"] == 2 and a[0]["titel"] == "2 E-Mails ohne Zuordnung" and a[0]["ziel"] == "/admin/auftraege/mails", a)
        schluessel1 = a[0]["schluessel"]
        bn.H = {"aufgaben_offen": au.aufgaben_offen}
        q = [x for x in bn._q_aufgaben(con, 1) if x["art"] == "mail_unzugeordnet"]
        pruefe("A2", "Benachrichtigung: genau eine, mit diesem Schlüssel", len(q) == 1 and q[0]["schluessel"] == schluessel1, q)
        for i in range(40):
            mb.nachricht_einlesen(roh(f"Alte Mail {i}", f"person{i}@example.org", tage_alt=30 + i), "info")
        a = offene_aufgabe()
        pruefe("A3", "40 weitere Mails: immer noch EINE Meldung (neuer Schlüssel = eine neue Meldung)", len(a) == 1 and a[0]["anzahl"] == 42 and a[0]["schluessel"] != schluessel1)
        schluessel2 = a[0]["schluessel"]
        frage = con.execute("SELECT id FROM mail_nachrichten WHERE betreff='Frage'").fetchone()[0]
        mb.ignorieren(frage)
        pruefe("A4", "„Kein Kundenauftrag“ ändert den Schlüssel nicht (keine neue Meldung)", offene_aufgabe()[0]["schluessel"] == schluessel2)
        mb.nachricht_einlesen(roh("Noch ein Newsletter", "news@example.net"), "info")
        pruefe("A5", "neue aussortierte Mail löst keine Meldung aus", offene_aufgabe()[0]["schluessel"] == schluessel2)
        mb.nachricht_einlesen(roh("Neue Kundenfrage", "neu@example.org"), "info")
        pruefe("A6", "neue Kundenmail: neuer Schlüssel = eine Meldung", offene_aufgabe()[0]["schluessel"] != schluessel2)

        print("B Gesammelt abhaken und zurückholen")
        grenze = (date.today() - timedelta(days=10)).isoformat()
        vorher = mb.ungeklaerte_anzahl()
        n = mb.alle_ignorieren(grenze, "Test")
        pruefe("B1", "alle bis zum Tag als „Kein Kundenauftrag“, neuere bleiben", n == 40 and mb.ungeklaerte_anzahl() == vorher - 40, (n, vorher, mb.ungeklaerte_anzahl()))
        pruefe("B2", "nichts gelöscht", con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE betreff LIKE 'Alte Mail %'").fetchone()[0] == 40)
        pruefe("B3", "ohne gültiges Datum: Fehler statt alles", _fehler(mb.alle_ignorieren, "") is not None)
        eine = con.execute("SELECT id FROM mail_nachrichten WHERE betreff='Alte Mail 3'").fetchone()[0]
        s_vor = offene_aufgabe()[0]["schluessel"]
        mb.zurueckholen(eine)
        pruefe("B4", "Zurückholen: wieder offen", con.execute("SELECT zuordnung_status FROM mail_nachrichten WHERE id=?", (eine,)).fetchone()[0] == "offen")
        pruefe("B5", "Zurückholen einer älteren Mail löst keine neue Meldung aus", offene_aufgabe()[0]["schluessel"] == s_vor)
        ns = con.execute("SELECT id FROM mail_nachrichten WHERE betreff='Werbung'").fetchone()[0]
        mb.zurueckholen(ns)
        pruefe("B6", "automatisch Aussortiertes lässt sich zurückholen", con.execute("SELECT zuordnung_status FROM mail_nachrichten WHERE id=?", (ns,)).fetchone()[0] == "offen")
        pruefe("B7", "Liste zeigt höchstens die gewünschte Zahl", len(mb.ungeklaerte_mails(2)) == 2)

        print("L Erster automatischer Lauf nur die letzten Tage")
        import json
        konten = os.path.join(ordner, "k.json")
        with open(konten, "w") as f:
            json.dump({"kunden": {"imap_host": "x", "smtp_host": "x", "benutzer": "info@example.org", "passwort": "p"}}, f)
        os.chmod(konten, 0o600)
        os.environ["OP_MAIL_KONTEN_DATEI"] = konten
        gefragt = []

        class Pf(mb.SimuliertesPostfach):
            def abrufen(self, o="INBOX", seit=None):
                gefragt.append(seit)
                return []
        pf = Pf()
        fabrik = lambda zweck: (pf, "kunden", "info@example.org")  # noqa: E731
        mb.automatik_lauf(fabrik, None, True)
        mb.automatik_lauf(fabrik, None, False)
        heute = datetime.now().date()
        pruefe("L1", "erster Lauf: 7 Tage, nie das ganze Postfach", gefragt[0] == heute - timedelta(days=7), gefragt)
        pruefe("L2", "danach: 3 Tage", gefragt[-1] == heute - timedelta(days=3), gefragt)
        pruefe("L3", "Knopf „Postfach jetzt abrufen“: 30 Tage", mb.hand_abruf_seit() == heute - timedelta(days=30))
        con.close()
    finally:
        shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


def _fehler(f, *a):
    try:
        f(*a)
    except mb.Fehler as e:
        return str(e)
    return None


if __name__ == "__main__":
    sys.exit(main())
