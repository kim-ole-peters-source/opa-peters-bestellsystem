#!/usr/bin/env python3
"""Gegentest: das ECHTE WordPress-Plugin (PHP, mit Testdoubles statt WordPress) gegen die ECHTE Zentrale.

Prüft, dass beide Seiten dieselbe Unterschrift rechnen und der automatische Abgleich nach einem Ausfall
alle Bestellungen aus der Ausgangsliste des Plugins nachlädt. Nur künstliche Daten, nur 127.0.0.1.

    python werkzeuge/wordpress_bestelluebertragung_gegentest.py
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta

os.environ.setdefault("LASTTEST_PORT", "8794")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-gegentest"
WP_DB = "/tmp/op-gegentest-wp.sqlite"
WP_PORT = 8795
GEHEIM = "gegentest-geheimnis-nur-kuenstlich-abcdefghijklmnop"
ERG = []


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if detail and not ok else ""), flush=True)


def wp(abfrage):
    con = sqlite3.connect(WP_DB, timeout=30)
    try:
        return con.execute(abfrage).fetchall()
    finally:
        con.close()


def zentrale(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


def warte(bed, s):
    ende = time.time() + s
    while time.time() < ende:
        try:
            if bed():
                return True
        except sqlite3.Error:
            pass
        time.sleep(1)
    return bed()


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    for f in (WP_DB, WP_DB + "-wal", WP_DB + "-shm"):
        if os.path.exists(f):
            os.remove(f)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    umg = dict(os.environ, OPBU_TEST_DB=WP_DB, OPBU_TEST_GEHEIM=GEHEIM)
    php = subprocess.Popen(["php", "-d", "variables_order=EGPCS", "-S", f"127.0.0.1:{WP_PORT}", os.path.join(HIER, "werkzeuge", "wordpress_bestelluebertragung_router.php")],
                           env=umg, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = None
    try:
        time.sleep(1)
        # Das Plugin muss denselben Schlüssel haben: im Prüfstand über die Umgebung
        jetzt = datetime.now().replace(microsecond=0)
        print("G1 Zentrale aus: 30 Bestellungen auf der Webseite")
        for i in range(30):
            d = {"quelle": ["webshop", "reservierung", "eistonne"][i % 3], "fremd_id": str(7000 + i), "bestellnummer": f"G-{7000 + i}",
                 "bestellt_am": (jetzt - timedelta(minutes=300 - i * 10)).isoformat(sep=" "), "kunde_name": f"Kundin {i}", "kunde_email": f"g{i}@example.invalid",
                 "abholdatum": (jetzt + timedelta(days=4)).date().isoformat(), "summe": 40.0 + i,
                 "posten": [{"produkt": "Eistorte Schoko", "menge": 1, "einzelpreis": 40.0 + i, "gesamtpreis": 40.0 + i}]}
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{WP_PORT}/testhilfe/senden?zentrale=aus", data=json.dumps(d).encode(), method="POST"), timeout=10).read()
        melde("G1", "Plugin hält 30 Sendungen offen", wp("SELECT COUNT(*) FROM wp_opbu_ausgang WHERE status='offen'")[0][0] == 30)

        print("G2 Zentrale startet: automatischer Abgleich gegen das echte Plugin")
        p = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "SUCHE_INTERVALL": "3600", "BENACHRICHTIGUNG_INTERVALL": "3600",
                                     "WORDPRESS_ABGLEICH_URL": f"http://127.0.0.1:{WP_PORT}/wp-json/opa-peters/v1/abgleich",
                                     "OP_ABGLEICH_START_SEKUNDEN": "3", "OP_ABGLEICH_TAKT_SEKUNDEN": "6"})
        ok = warte(lambda: zentrale("SELECT COUNT(*) FROM kb_bestellungen")[0][0] >= 30 and wp("SELECT COUNT(*) FROM wp_opbu_ausgang WHERE status<>'bestaetigt'")[0][0] == 0, 120)
        melde("G2a", "alle 30 in der Zentrale und im Plugin bestätigt", ok,
              f"Zentrale {zentrale('SELECT COUNT(*) FROM kb_bestellungen')[0][0]}, offen im Plugin {wp('SELECT COUNT(*) FROM wp_opbu_ausgang WHERE status<>' + chr(39) + 'bestaetigt' + chr(39))[0][0]}")
        melde("G2b", "keine Dublette", not zentrale("SELECT quelle, fremd_id FROM kb_bestellungen GROUP BY quelle, fremd_id HAVING COUNT(*)>1"))
        melde("G2c", "Quellen erhalten (Webshop, Reservierung, Eistonne)",
              sorted(r[0] for r in zentrale("SELECT DISTINCT quelle FROM kb_bestellungen")) == ["eistonne", "reservierung", "webshop"])
        warte(lambda: not zentrale("SELECT 1 FROM kb_abgleich_laeufe WHERE status='laeuft'"), 60)
        lauf = zentrale("SELECT status, neu, vorhanden, fehlgeschlagen FROM kb_abgleich_laeufe ORDER BY id")
        melde("G2d", "Abgleichläufe erfolgreich, ohne Fehler", lauf and all(r[0] == "erfolgreich" and not r[3] for r in lauf), str(lauf[:3]))

        print("G3 Unterschrift: Python und PHP")
        os.environ["WORDPRESS_ABGLEICH_URL"] = f"http://127.0.0.1:{WP_PORT}/wp-json/opa-peters/v1/abgleich"
        os.environ["WEBSHOP_SECRET"] = GEHEIM
        import bestellabgleich as abg
        r = abg._anfrage("GET", "bestellungen", {"von": jetzt.date().isoformat(), "bis": jetzt.date().isoformat(), "seite": 1, "pro_seite": 10})
        melde("G3a", "Zeitraumabfrage mit gültiger Unterschrift in beide Richtungen", r.get("ok") and r.get("gesamt", 0) >= 1, str(r)[:120])
        os.environ["WEBSHOP_SECRET"] = "falscher-schluessel-0000000000000000"
        try:
            abg._anfrage("GET", "status")
            melde("G3b", "falscher Schlüssel wird vom Plugin abgewiesen", False)
        except abg.AbgleichFehler as f:
            melde("G3b", "falscher Schlüssel wird vom Plugin abgewiesen", "401" in str(f), str(f))
    finally:
        if p:
            p.terminate()
            p.wait(timeout=30)
        php.terminate()
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
