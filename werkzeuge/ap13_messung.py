#!/usr/bin/env python3
"""AP13: vergleichbare Messung der wichtigsten Seiten mit größeren, künstlichen Datenmengen und gleichzeitigen Benutzern.

    python3 werkzeuge/ap13_messung.py --code <Ordner mit Programmstand> [--gross] [--runden 3] [--ausgabe datei.json]

Gleiche Daten, gleiche Abläufe – nur der Programmstand wechselt (vorher/nachher). Es werden ausschließlich Tabellen und Seiten benutzt,
die es in AP12 und AP13 gibt. Eigene Instanz, eigener Port, nur künstliche Daten.
"""
import json
import os
import shutil
import signal
import sqlite3
import statistics
import sys
import threading
import time

os.environ.setdefault("LASTTEST_PORT", "8795")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-ap13-messung"
T.DATEN, T.DB, T.BH = DATEN, DATEN + "/bestellsystem.db", DATEN + "/buchhaltung/buchhaltung.db"
SEITEN = [
    ("Verwaltung: Übersicht", "/admin"), ("Standort-Liste", "/admin/locations"), ("Interne Bestellungen", "/admin/orders"),
    ("Kundenbestellungen", "/admin/kundenbestellungen"), ("Kundenbestellungen: Kalender", "/admin/kundenbestellungen/kalender"),
    ("Aufträge", "/admin/auftraege"), ("Produktion", "/admin/produktion"), ("Firmenkalender", "/admin/kalender"),
    ("Artikelverwaltung", "/admin/artikel"), ("Lieferanten", "/admin/lieferanten"), ("Rezepte", "/admin/rezepte"),
    ("Inventur", "/admin/inventur"), ("Rechnungen", "/admin/rechnungen"), ("Buchhaltungsassistent", "/admin/buchhaltung"),
    ("Personal", "/admin/personal"), ("Zeitfreigaben", "/admin/personal/freigaben"), ("Globale Suche", "/api/suche?q=Kundschaft"),
    ("Meldungen", "/admin/benachrichtigungen"), ("Öffentlicher Shop", "/shop"),
]


def befuellen(n):
    con = sqlite3.connect(DATEN + "/bestellsystem.db", timeout=60)
    h = "2026-12-14"
    con.executemany("INSERT INTO kb_bestellungen (fremd_id, bestellnummer, eingegangen_am, kunde_name, kunde_email, abholdatum, unternehmen_id, status, standort, produktart) VALUES (?,?,?,?,?,?,1,?,?,?)",
                    [(f"M{i}", f"KB-M-{i}", h, f"Muster Kundschaft {i}", f"k{i}@kunde.invalid", f"2026-12-{10 + i % 20:02d}", ("offen", "abgeholt", "bezahlt")[i % 3], ("schwarzenbek", "buechen")[i % 2], "Torte") for i in range(n)])
    con.executemany("INSERT INTO prod_aufgaben (bestellung_id, schluessel, art, typ, faellig, auto_faellig, erstellt_am, unternehmen_id, status, standort) VALUES (?,?,?,?,?,?,?,1,?,?)",
                    [(i + 1, f"m{i}", f"Messtorte {i}", "herstellung", f"2026-12-{10 + i % 20:02d}", f"2026-12-{10 + i % 20:02d}", h, ("offen", "fertig")[i % 4 == 0], ("schwarzenbek", "buechen")[i % 2]) for i in range(n)])
    con.executemany("INSERT INTO pers_stamm (mitarbeiter_id, unternehmen_id, vorname, nachname, nummer) VALUES (?,1,?,?,?)", [(f"m_x{i}", f"Vor{i}", f"Nach{i}", f"P-{1000 + i}") for i in range(60)])
    con.executemany("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, created_at, unternehmen_id, mitarbeiter_id, freigabe, schicht_status, beginn_utc, ende_utc) VALUES (?,?,?,?,?,?,?,?,?,1,?,?,?,?,?)",
                    [("schwarzenbek", "schwarzenbek", f"m_x{i % 60}", "schwarzenbek", f"2026-{1 + i % 12:02d}-{1 + i % 27:02d}", "08:00", "16:00", 480, h, f"m_x{i % 60}", ("offen", "bestaetigt")[i % 2], "abgeschlossen", "2026-12-10T07:00", "2026-12-10T15:00") for i in range(n * 2)])
    con.executemany("INSERT INTO mail_nachrichten (unternehmen_id, konto, message_id, richtung, bereich, absender, empfaenger, betreff, text, importiert_am, datum) VALUES (1,'auftrag',?,'ein','auftrag','a@k.invalid','b@k.invalid',?,'x',?,?)",
                    [(f"<m{i}@t>", f"Mail Messung {i}", h + " 09:00:00", h) for i in range(n)])
    con.commit()
    con.close()


def zeit(cookie, pfad):
    t0 = time.perf_counter()
    st, _, _ = lt.ruf(pfad, cookie=cookie)
    return (time.perf_counter() - t0) * 1000, st


def main():
    code = sys.argv[sys.argv.index("--code") + 1] if "--code" in sys.argv else HIER
    runden = int(sys.argv[sys.argv.index("--runden") + 1]) if "--runden" in sys.argv else 3
    n = 6000 if "--gross" in sys.argv else 1500
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    pr = lt.starten(code, DATEN, {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""})
    erg = {"code": code, "datensaetze_je_bereich": n, "seiten": {}, "gleichzeitig": {}}
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        befuellen(n)
        time.sleep(3)
        for _ in range(60):      # Suchindex abwarten
            try:
                c = sqlite3.connect(DATEN + "/bestellsystem.db", timeout=30)
                z = c.execute("SELECT COUNT(*) FROM such_dokumente").fetchone()[0]
                c.close()
                if z >= n * 3:
                    break
            except sqlite3.Error:
                pass
            time.sleep(2)
        for name, pfad in SEITEN:
            zeiten, st = [], 0
            for _ in range(runden + 1):
                ms, st = zeit(chef, pfad)
                zeiten.append(ms)
            zeiten = zeiten[1:]      # erster Aufruf wärmt Zwischenspeicher
            erg["seiten"][name] = {"status": st, "mittel_ms": round(statistics.mean(zeiten)), "max_ms": round(max(zeiten))}
        for nutzer in (5, 15):
            alle, fehler = [], [0]

            def arbeiter():
                for name, pfad in SEITEN[:12]:
                    ms, st = zeit(chef, pfad)
                    alle.append(ms)
                    if st >= 500 or st == 0:
                        fehler[0] += 1
            ts = [threading.Thread(target=arbeiter) for _ in range(nutzer)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            alle.sort()
            erg["gleichzeitig"][str(nutzer)] = {"aufrufe": len(alle), "mittel_ms": round(statistics.mean(alle)), "p95_ms": round(alle[int(len(alle) * 0.95) - 1]), "fehler": fehler[0]}
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
    for k, v in erg["seiten"].items():
        print(f"{k:34} {v['status']}  mittel {v['mittel_ms']:6} ms  max {v['max_ms']:6} ms")
    for k, v in erg["gleichzeitig"].items():
        print(f"{k:>2} gleichzeitige Benutzer: {v}")
    if "--ausgabe" in sys.argv:
        json.dump(erg, open(sys.argv[sys.argv.index("--ausgabe") + 1], "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
