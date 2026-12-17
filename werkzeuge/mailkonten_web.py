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
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": konten, "TEST_MODUS": "1", "SMTP_FROM": "absender@example.invalid",
                                         "SMTP_HOST": "smtp.example.invalid", "SMTP_USER": "absender@example.invalid", "SMTP_PASSWORD": "GEHEIM-TEST-789"})
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW,
                                          "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.konto("service@example.invalid", "service")
        svc = T.anmelden("service@example.invalid")[0]

        st, t, _ = lt.ruf("/admin/mailkonten", cookie=chef)
        arten = ("Kundenkommunikation", "Tageszusammenfassung Bestellungen", "Zeiterfassung Monats-Export", "Monatserinnerung Buchhaltung",
                 "Beleg anfordern", "Kundenmails", "Lieferantenrechnungen")
        melde("W1", "Seite zeigt jede Mailart mit Von/An und die Konten", st == 200 and all(a in t for a in arten) and "rechnung@example.invalid" in t
              and "<div>Von</div>" in t and "<div>An</div>" in t and t.count('aria-label="Konto"') == 7 and t.count('aria-label="An"') == 3,
              [a for a in arten if a not in t])
        melde("W2", "keine Passwörter und keine Serveradressen auf der Seite", "GEHEIM-TEST" not in t and "imap.example.invalid" not in t and "smtp.example.invalid" not in t)
        melde("W3", "Anleitung zum Hinzufügen eines Kontos (nur auf dem Server)", "mailkonten_einrichten.sh" in t)
        melde("W4", "bisheriger Absender als Wahl „wie bisher“, Rechnungen anfangs „nicht abholen“, Verweis Buchhaltung",
              "wie bisher (absender@example.invalid)" in t and 'href="/admin/buchhaltung/einstellungen"' in t
              and '<select name="rechnungen_abruf" aria-label="Konto"><option value="">– nicht abholen –</option><option value="kunden">' in t)
        st, ort, _ = T.senden(chef, "/admin/mailkonten/speichern", {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "kunden"},
                              "/admin/mailkonten")
        _, t, _ = lt.ruf(ort or "/admin/mailkonten", cookie=chef)
        melde("W5", "gleiches Postfach für Kunden und Rechnungen wird abgelehnt", "demselben Postfach" in t, ort)
        st, ort, _ = T.senden(chef, "/admin/mailkonten/speichern", {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung",
                                                                    "tagesmail": "kunden", "an_tagesmail": "kaputt"}, "/admin/mailkonten")
        _, t, _ = lt.ruf(ort or "/admin/mailkonten", cookie=chef)
        melde("W5b", "unvollständige Empfängeradresse wird abgelehnt", "sieht unvollständig aus" in t, ort)
        st, ort, _ = T.senden(chef, "/admin/mailkonten/speichern", {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung",
                                                                    "tagesmail": "kunden", "an_tagesmail": "chef@example.invalid",
                                                                    "an_zeiten_export": "lohn@example.invalid", "an_bh_erinnerung": "buchhaltung@example.invalid"},
                              "/admin/mailkonten")
        _, t, _ = lt.ruf(ort or "/admin/mailkonten", cookie=chef)
        con = sqlite3.connect(T.DB)
        gesp = dict(con.execute("SELECT zweck, konto FROM mail_zuordnung").fetchall())
        prot = con.execute("SELECT COUNT(*) FROM sich_protokoll WHERE bereich='mailkonten'").fetchone()[0] \
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='sich_protokoll'").fetchone() else -1
        con.close()
        einst = json.load(open(DATEN + "/settings.json", encoding="utf-8")) if os.path.exists(DATEN + "/settings.json") else {}
        bhcon = sqlite3.connect(T.BH)
        erinn = (bhcon.execute("SELECT wert FROM einstellungen WHERE schluessel='erinnerung_an'").fetchone() or [""])[0]
        bhcon.close()
        melde("W6", "Zuordnung gespeichert und angezeigt", {k: gesp.get(k) for k in ("kunden_abruf", "kunden_senden", "rechnungen_abruf", "tagesmail", "zeiten_export")}
              == {"kunden_abruf": "kunden", "kunden_senden": "kunden", "rechnungen_abruf": "rechnung", "tagesmail": "kunden", "zeiten_export": ""}
              and "Gespeichert" in t, gesp)
        melde("W6b", "Empfänger an den bisherigen Stellen gespeichert (Einstellungen, Buchhaltung)", einst.get("order_email_to") == "chef@example.invalid"
              and einst.get("time_export_email") == "lohn@example.invalid" and erinn == "buchhaltung@example.invalid", (einst.get("order_email_to"), erinn))
        st, ort, _ = T.senden(chef, "/admin/settings", {"whatsapp_number": "0151"}, "/admin/settings")
        einst = json.load(open(DATEN + "/settings.json", encoding="utf-8"))
        _, t, _ = lt.ruf("/admin/settings", cookie=chef)
        melde("W6c", "Einstellungen speichern lässt die Empfänger stehen und verweist auf Mailkonten", einst.get("order_email_to") == "chef@example.invalid"
              and einst.get("time_export_email") == "lohn@example.invalid" and 'href="/admin/mailkonten"' in t, einst.get("order_email_to"))
        melde("W7", "Änderung im Änderungsprotokoll", prot > 0, prot)
        st, t, _ = lt.ruf("/admin/mailkonten", cookie=svc)
        melde("W8", "Konto ohne Recht sieht die Seite nicht", "Lieferantenrechnungen abholen" not in t, st)
        T.senden(svc, "/admin/mailkonten/speichern", {"kunden_abruf": "rechnung", "kunden_senden": "", "rechnungen_abruf": "", "an_tagesmail": "x@example.invalid"}, "/admin/settings")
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
