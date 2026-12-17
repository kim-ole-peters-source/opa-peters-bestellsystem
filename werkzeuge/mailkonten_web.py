#!/usr/bin/env python3
"""Seite „Mailkonten“ (welches Konto wofür) im laufenden Programm: Anzeige ohne Passwörter, Speichern, Prüfungen, Rechte,
Menüeintrag. Künstliche Daten, Testbetrieb (keine echte Mailverbindung).  Aufruf: python3 werkzeuge/mailkonten_web.py"""
import json
import os
import shutil
import signal
import sqlite3
import sys

os.environ.setdefault("LASTTEST_PORT", "8794")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-mailkonten-web"
T.DATEN, T.DB, T.BH = DATEN, DATEN + "/bestellsystem.db", DATEN + "/buchhaltung/buchhaltung.db"
melde = T.melde


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    konten = DATEN + "/mail_konten.json"
    with open(konten, "w", encoding="utf-8") as f:
        json.dump({"kunden": {"imap_host": "imap.example.invalid", "smtp_host": "smtp.example.invalid", "benutzer": "info@example.invalid",
                              "passwort": "GEHEIM-TEST-123", "absender": "info@example.invalid"},
                   "rechnung": {"imap_host": "imap.example.invalid", "smtp_host": "smtp.example.invalid", "benutzer": "rechnung@example.invalid",
                                "passwort": "GEHEIM-TEST-456"}}, f)
    os.chmod(konten, 0o600)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": konten, "TEST_MODUS": "1", "SMTP_FROM": "absender@example.invalid"})
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW,
                                          "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.konto("service@example.invalid", "service")
        svc = T.anmelden("service@example.invalid")[0]

        st, t, _ = lt.ruf("/admin/mailkonten", cookie=chef)
        melde("W1", "Seite zeigt Zwecke, Konten und Adressen", st == 200 and "Kundenmails abholen" in t and "Antworten an Kunden senden" in t
              and "Lieferantenrechnungen abholen" in t and "rechnung@example.invalid" in t, st)
        melde("W2", "keine Passwörter und keine Serveradressen auf der Seite", "GEHEIM-TEST" not in t and "imap.example.invalid" not in t)
        melde("W3", "Hinweis: noch nicht gespeichert, erstes Konto gilt für alles", "Noch nicht gespeichert" in t)
        melde("W4", "Benachrichtigungen: Absender und Verweis auf Einstellungen und Buchhaltung", "absender@example.invalid" in t
              and 'href="/admin/settings"' in t and 'href="/admin/buchhaltung/einstellungen"' in t)
        st, ort, _ = T.senden(chef, "/admin/mailkonten/speichern", {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "kunden"},
                              "/admin/mailkonten")
        _, t, _ = lt.ruf(ort or "/admin/mailkonten", cookie=chef)
        melde("W5", "gleiches Postfach für Kunden und Rechnungen wird abgelehnt", "demselben Postfach" in t, ort)
        st, ort, _ = T.senden(chef, "/admin/mailkonten/speichern", {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung"},
                              "/admin/mailkonten")
        _, t, _ = lt.ruf(ort or "/admin/mailkonten", cookie=chef)
        con = sqlite3.connect(T.DB)
        gesp = dict(con.execute("SELECT zweck, konto FROM mail_zuordnung").fetchall())
        prot = con.execute("SELECT COUNT(*) FROM sich_protokoll WHERE bereich='mailkonten'").fetchone()[0] \
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='sich_protokoll'").fetchone() else -1
        con.close()
        melde("W6", "Zuordnung gespeichert und angezeigt", gesp == {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung"}
              and "Gespeichert" in t and "Noch nicht gespeichert" not in t, gesp)
        melde("W7", "Änderung im Änderungsprotokoll", prot > 0, prot)
        st, t, _ = lt.ruf("/admin/mailkonten", cookie=svc)
        melde("W8", "Konto ohne Recht sieht die Seite nicht", "Lieferantenrechnungen abholen" not in t, st)
        T.senden(svc, "/admin/mailkonten/speichern", {"kunden_abruf": "rechnung", "kunden_senden": "", "rechnungen_abruf": ""}, "/admin/settings")
        con = sqlite3.connect(T.DB)
        gesp2 = dict(con.execute("SELECT zweck, konto FROM mail_zuordnung").fetchall())
        con.close()
        melde("W9", "Konto ohne Recht kann nichts ändern", gesp2 == gesp, gesp2)
        melde("W10", "ohne Anmeldung gesperrt", lt.ruf("/admin/mailkonten")[0] in (302, 303, 401, 403) and "Lieferantenrechnungen" not in lt.ruf("/admin/mailkonten")[1])
        st, t, _ = lt.ruf("/admin/bereich?b=einstellungen", cookie=chef)
        melde("W11", "Menüeintrag unter Einstellungen", 'href="/admin/mailkonten"' in t, st)
        st, t, _ = lt.ruf("/admin/auftraege/mails", cookie=chef)
        melde("W12", "Seite E-Mails läuft weiter (Testbetrieb: automatischer Abruf aus)", st == 200 and "ausgeschaltet" in t, st)
        st, ort, _ = T.senden(chef, "/admin/auftraege/aktion", {"aktion": "mail_abrufen"}, "/admin/auftraege/mails")
        _, t, _ = lt.ruf(ort or "/admin/auftraege/mails", cookie=chef)
        melde("W13", "Knopf „Postfach jetzt abrufen“: im Testbetrieb keine Verbindung, verständliche Meldung", "Testbetrieb" in t, ort)
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
        shutil.rmtree(DATEN, ignore_errors=True)
    print(f"\nErgebnis: {sum(T.ERG)}/{len(T.ERG)} bestanden")
    return 0 if all(T.ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
