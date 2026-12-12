#!/usr/bin/env python3
"""Messung der Bestell- und Verwaltungsseiten mit realistischen Datenmengen (AP05, Abschnitt 11).

Gleiche Daten, gleiche Abläufe – nur der Programmstand wechselt. So sind Messungen vor und
nach einer Optimierung vergleichbar:

    python3 werkzeuge/bestellmessung.py --code <Ordner mit Programmstand> [--runden 3]

Vollständig künstliche Daten (lasttest.daten_erzeugen: 300 Artikel, 2000 offene Bestellungen
mit je 3 Positionen), eigene Instanz, eigener Port.
"""
import os
import shutil
import signal
import statistics
import sys
import time

os.environ.setdefault("LASTTEST_PORT", "8783")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-messung"
SEITEN = [
    ("Verwaltung: offene Bestellungen", "/admin/orders", "admin"),
    ("Verwaltung: Einkaufsliste", "/admin/einkauf", "admin"),
    ("Verwaltung: Übersicht", "/admin", "admin"),
    ("Standort: Shop (Schwarzenbek)", "/", "sz"),
]


def main():
    code = sys.argv[sys.argv.index("--code") + 1] if "--code" in sys.argv else HIER
    runden = int(sys.argv[sys.argv.index("--runden") + 1]) if "--runden" in sys.argv else 3
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""
    os.makedirs(DATEN)
    p = lt.starten(code, DATEN)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=60)
    lt.daten_erzeugen(DATEN)
    p = lt.starten(code, DATEN)
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test", "email": "chef@example.invalid",
                                          "passwort": "Kornfeld-Tulpe-5Q!Marzipan", "passwort2": "Kornfeld-Tulpe-5Q!Marzipan",
                                          "op_merkmal": lt.merkmal(text)})
        _, text, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": "Kornfeld-Tulpe-5Q!Marzipan",
                                             "op_merkmal": lt.merkmal(text)})
        cookies = {"admin": lt.cookie_von(kopf, "admin"), "sz": lt.anmelden("schwarzenbek", "StandortPasswortEins")}
        print(f"Programmstand: {code}")
        for name, pfad, wer in SEITEN:
            zeiten, groesse = [], 0
            for _ in range(runden):
                t0 = time.time()
                status, text, _ = lt.ruf(pfad, cookie=cookies[wer])
                zeiten.append(time.time() - t0)
                groesse = len(text)
            print(f"{name:42} HTTP {status}  Median {statistics.median(zeiten):6.2f} s  (min {min(zeiten):.2f}, max {max(zeiten):.2f})  {groesse / 1024:8.0f} KB")
    finally:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(timeout=30)
        except Exception:
            p.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
