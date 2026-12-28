#!/usr/bin/env python3
"""Shop-Abgleich Ende zu Ende: echtes HTTP zwischen dem WordPress-Plugin (nachgebautes WooCommerce) und einer Wegwerf-Zentrale. Nur künstliche Daten."""
import json
import os
import shutil
import subprocess
import sys

os.environ.setdefault("LASTTEST_PORT", "8792")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import lasttest as lt  # noqa: E402

DATEN, GEHEIM = "/tmp/op-shopabgleich", "abgleichtest-geheimnis"


def main():
    import datenbank as dbk
    import onlineshop as op
    import shopregeln as sr
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.nur_daten(DATEN)
    p = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM})
    op.DB_PFAD = os.path.join(DATEN, "bestellsystem.db")
    con = dbk.verbinden(op.DB_PFAD)
    ids = {}

    def torte(preis, **k):
        ids["t"] = op.produkt_speichern(con, 1, {"name": "Torte Eins", "art": "torte", "preis": preis, "beschreibung": "Neuer Text", "sichtbar": "1", "wp_id": "101", "wp_abgleich": "1", "bild_alt": "Bild der Torte",
                                                 "optionen_text": "[Größe] wahl pflicht\n15 cm | 0 | 4-6 Personen | Woo 1011\n20 cm | 8,00 | Woo 1012", **k}, ids.get("t"))

    def tun(was):
        if was == "grund":
            torte("30,00")
            op.produkt_speichern(con, 1, {"name": "Pralinenbox", "art": "praline", "preis": "50,00", "sichtbar": "1", "wp_id": "201", "stueck": "24"})
        elif was == "preis":
            torte("33,00")
        elif was == "preis2":
            torte("34,00")
        elif was == "saison":
            torte("34,00", sichtbar_von="2030-06-01", sichtbar_bis="2030-08-31")
        elif was == "stand":
            return {"lage": sr.abgleich_stand(con, 1)["lage"], "katalog": len(sr.wp_katalog(con, 1))}
        return True
    try:
        php = subprocess.Popen(["php", os.path.join(HIER, "werkzeuge", "wordpress_shopabgleich_test.php")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                               env={**os.environ, "BASIS": lt.BASIS, "GEHEIM": GEHEIM})
        for zeile in php.stdout:
            if zeile.startswith("@@"):
                php.stdin.write(json.dumps(tun(zeile[2:].strip())) + "\n")
                php.stdin.flush()
            else:
                print(zeile, end="")
        return php.wait(timeout=30)
    finally:
        con.close()
        p.terminate()
        p.wait(timeout=20)
        shutil.rmtree(DATEN, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
