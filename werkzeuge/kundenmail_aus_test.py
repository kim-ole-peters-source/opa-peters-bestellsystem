#!/usr/bin/env python3
"""Kundenmail-Abschaltung: ausschließlich künstliche Daten und simuliertes Postfach."""
from pathlib import Path
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta
from email.message import EmailMessage
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mailbasis as mb
import kundenbestellungen as kb
import auftraege as au
import benachrichtigungen as bn
import verwaltung_auftraege as va
import verwaltung_mailkonten as vmk
import suche_global as sg

def main():
    count = 0
    def ok(text, condition):
        nonlocal count
        assert condition, text
        count += 1
        print("OK", text)
    with tempfile.TemporaryDirectory(prefix="opa-kundenmail-aus-") as tmp:
        db = str(Path(tmp, "test.db"))
        kb.init(db)
        uid = [1]
        au.init(db, kb, {"unternehmen": lambda: uid[0]})
        mb.init(db, str(Path(tmp, "ablage")), {"unternehmen": lambda: uid[0]})
        accounts = {"kunde": {"unternehmen_id": 1}, "rechnung": {}}
        with patch.object(mb, "konten_laden", return_value=accounts):
            ok("Keine implizite Kundenmail-Abholung bei alter Standardkonfiguration", mb.abruf_auftraege() == [])
            def sql(query, args=()):
                with sqlite3.connect(db) as con:
                    return con.execute(query, args).fetchall()
            sql("INSERT INTO mail_zuordnung(unternehmen_id,zweck,konto) VALUES(1,'kunden_abruf','kunde'),(1,'kunden_senden','kunde'),(1,'rechnungen_abruf','rechnung')")
            ok("Nur Buchhaltung wird geplant", mb.abruf_auftraege() == [(1, "rechnungen_abruf", "rechnung")])
            for zweck in mb.INAKTIVE_KUNDENZWECKE:
                try:
                    mb.postfach_fuer(zweck)
                except mb.Fehler as f:
                    ok("Kundenpostfach gesperrt: " + zweck, "deaktiviert" in str(f))
                else:
                    raise AssertionError(zweck)
            pf = mb.SimuliertesPostfach()
            m = EmailMessage()
            m["From"], m["To"], m["Subject"], m["Message-ID"] = "lieferant@example.invalid", "buchhaltung@example.invalid", "TEST Rechnung", "<rechnung-test@example.invalid>"
            m.set_content("Test für Rechnungsimport")
            pf.eingang.append(m.as_bytes())
            aufrufe, nachlaeufe = [], []
            def fabrik(zweck):
                aufrufe.append(zweck)
                return pf, "rechnung", "buchhaltung@example.invalid"
            with patch.object(mb, "abruf_auftraege", return_value=[(1, "kunden_abruf", "kunde"), (1, "rechnungen_abruf", "rechnung")]):
                meldung = mb.automatik_lauf(fabrik, rechnungen_nachlauf=lambda _: nachlaeufe.append(1) or 1)
            ok("Auch alter Abrufauftrag ignoriert; kein Kunden-Sent-Ordner", aufrufe == ["rechnungen_abruf"])
            ok("Rechnungsimport und Nachlauf bleiben funktionsfähig", "1 neue Mails für Rechnungen" in meldung and nachlaeufe == [1] and sql("SELECT bereich FROM mail_nachrichten") == [("buchhaltung",)])
            mb.zuordnung_speichern(1, {"kunden_abruf": "rechnung", "kunden_senden": "", "rechnungen_abruf": "rechnung"}, "Test")
            ok("Alte Kontenzuordnung bleibt unverändert und inaktiv", sql("SELECT zweck,konto FROM mail_zuordnung WHERE zweck LIKE 'kunden_%' ORDER BY zweck") == [("kunden_abruf", "kunde"), ("kunden_senden", "kunde")])
            vmk.init({"unternehmen": lambda: 1, "an_lesen": lambda: {}, "server_absender": lambda: "",
                      "admin_kopf": lambda *args: "", "admin_meldungen": lambda *args: ""})
            html = vmk.seite(None, {})
            ok("Mailkonten: Kundenabruf/Chat-Versand entfernt, Rechnungsabruf und Tagesmail erhalten",
               'name="kunden_abruf"' not in html and 'name="kunden_senden"' not in html
               and 'name="rechnungen_abruf"' in html and 'name="tagesmail"' in html)
        # Historische Nachrichten und Fehler bleiben als Daten erhalten.
        sql("INSERT INTO mail_nachrichten(unternehmen_id,konto,message_id,richtung,bereich,betreff,importiert_am) VALUES(1,'kunde','alt','ein','auftrag','TEST ALT','2026-12-17')")
        sql("INSERT INTO auf_aufgaben(unternehmen_id,art,bezug_id,titel,erstellt_am) VALUES(1,'mail_unklar',1,'ALT','2026-12-17')")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        alt = (datetime.now() - timedelta(days=8)).strftime("%Y-%m-%d %H:%M:%S")
        sql("INSERT INTO auf_aufgaben(unternehmen_id,art,bezug_id,titel,erstellt_am) VALUES(1,'neue_bestellung',10,'NEU',?),(1,'neue_bestellung',11,'ALT',?),(1,'rechnung',10,'RECHNUNG',?)", (now,alt,now))
        tasks = au.aufgaben_offen()
        ok("Keine Mail-Aufgabe; neue Aufträge bleiben ohne Zeitgrenze, Rechnung bleibt", {e["titel"] for e in tasks} == {"NEU", "ALT", "RECHNUNG"})
        ok("Historische Kundennachricht unverändert gespeichert", sql("SELECT betreff FROM mail_nachrichten WHERE message_id='alt'") == [("TEST ALT",)])
        ok("Alte E-Mail-Benachrichtigungsarten nicht sichtbar", not {"mail_bestellung","mail_unzugeordnet","mailversand"} & set(bn.sichtbare_arten({"kundenauftraege.verwalten"})))
        ok("E-Mail-Verzeichnis aus globaler Suche entfernt", "mails" not in sg.BEREICH)
        ok("Alte E-Mail-Benachrichtigungsquelle liefert nichts", bn._q_mails(None,1) == [])
        # Der zentrale POST-Verteiler akzeptiert auch alte, noch geöffnete Formulare nicht.
        class Admin:
            def darf(self, _): return True
        actions = ["uebernommen", "mail_abrufen_akte", "antworten", "versand_pruefen",
                   "versand_gesendet", "versand_nicht_gesendet", "versand_wiederholen",
                   "versand_nacharbeit", "mail_zuordnen", "mail_ignorieren", "mail_abrufen",
                   "vorlage_speichern", "vorlage_loeschen"]
        with patch.dict(va.H, {"postfach": lambda *_: (_ for _ in ()).throw(AssertionError("Postfachzugriff!"))}):
            for art in actions:
                result = va.aktion(Admin(), "/admin/auftraege/aktion", {"aktion": art, "id": "10"}, "Test")
                assert "deaktiviert" in result[2], art
        ok("Alle 13 alten Aktionen serverseitig wirkungslos", True)
        warnungen = va.auftragshinweise(tasks + [{"art": "uebergabe", "name": "Test Übertragungsfehler", "titel": "FEHLER", "seit": now, "ziel": "/admin/shop/bestellungen"}])
        ok("Echte Fehler und fachliche Hinweise weiter sichtbar", "RECHNUNG" in warnungen and "FEHLER" in warnungen)
        print(f"{count}/{count} Prüfungen bestanden.")
if __name__ == "__main__":
    main()
