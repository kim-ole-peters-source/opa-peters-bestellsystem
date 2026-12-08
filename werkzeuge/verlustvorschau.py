#!/usr/bin/env python3
"""Zeigt vor dem Einspielen einer Sicherung, was dabei verloren gehen würde.

Eine alte Sicherung einzuspielen heißt: der heutige Datenbestand wird ersetzt.
Alles, was seit dem Zeitpunkt der Sicherung entstanden ist – Bestellungen,
Arbeitszeiten, Buchungen –, ist danach weg. Dieses Werkzeug rechnet das vorher
aus, damit die Entscheidung bewusst fällt.

    python3 werkzeuge/verlustvorschau.py <datenverzeichnis> <sicherungspaket> [kennwort]

Es verändert nichts. Es liest nur.
"""

import os
import sqlite3
import sys
import tempfile

# Diese Tabellen sind das Tagesgeschäft – hier zählt jede Zeile
GESCHAEFT = {
    "orders": "Warenbestellungen",
    "order_items": "Bestellpositionen",
    "time_entries": "Arbeitszeiten",
    "kb_bestellungen": "Kundenbestellungen",
    "kb_positionen": "Kundenbestellpositionen",
    "inventuren": "Inventuren",
    "inventur_meldungen": "Inventurmeldungen",
    "buchungen": "Buchungen",
    "belege": "Belege",
    "products": "Artikel",
    "rezepte": "Rezepte",
}


def zaehle(pfad):
    if not os.path.exists(pfad):
        return {}
    stand = {}
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        vorhanden = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        for tabelle in vorhanden & set(GESCHAEFT):
            stand[tabelle] = con.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]
    finally:
        con.close()
    return stand


def jüngster_eintrag(pfad, tabelle, spalte="created_at"):
    if not os.path.exists(pfad):
        return ""
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        spalten = {r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")}
        if spalte not in spalten:
            return ""
        wert = con.execute(f"SELECT MAX({spalte}) FROM {tabelle}").fetchone()[0]
        return wert or ""
    except sqlite3.Error:
        return ""
    finally:
        con.close()


def paket_auspacken(paket, kennwort, ziel):
    """Packt das Paket in einen Arbeitsordner aus. Nutzt dieselbe geprüfte
    Funktion wie das Programm selbst, damit keine Datei aus dem Ordner
    herausgeschrieben werden kann."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import sicherung as sic
    with open(paket, "rb") as f:
        daten = f.read()
    if daten[:7] == b"OPSIC1\n":
        if not kennwort:
            print("Dieses Paket ist verschlüsselt. Bitte das Kennwort mit angeben:")
            print("  python3 werkzeuge/verlustvorschau.py <daten> <paket> <kennwort>")
            return False
        try:
            daten = sic.entschluesseln(daten, kennwort)
        except Exception:
            print("Das Kennwort passt nicht zu diesem Paket.")
            return False
        paket = os.path.join(ziel, "paket.tar.gz")
        with open(paket, "wb") as f:
            f.write(daten)
    auspacken = os.path.join(ziel, "inhalt")
    os.makedirs(auspacken, exist_ok=True)
    import tarfile
    try:
        with tarfile.open(paket, "r:gz") as archiv:
            sic._sicher_auspacken(archiv, auspacken)
    except Exception as fehler:
        print(f"Das Paket konnte nicht geöffnet werden: {fehler}")
        return False
    return True


def main(daten_dir, paket, kennwort=""):
    with tempfile.TemporaryDirectory(prefix="op-vorschau-") as arbeit:
        if not paket_auspacken(paket, kennwort, arbeit):
            return 2
        # Die Datenbanken im Paket finden
        gefunden = {}
        for wurzel, _, dateien in os.walk(os.path.join(arbeit, "inhalt")):
            for d in dateien:
                if d in ("bestellsystem.db", "buchhaltung.db"):
                    gefunden[d] = os.path.join(wurzel, d)

        paare = [
            ("bestellsystem.db", os.path.join(daten_dir, "bestellsystem.db")),
            ("buchhaltung.db", os.path.join(daten_dir, "buchhaltung", "buchhaltung.db")),
        ]

        print("")
        print("Vergleich: was liegt heute da, was liegt in der Sicherung?")
        print("")
        print(f"{'':<26}{'heute':>10}{'Sicherung':>12}{'Unterschied':>14}")
        print("-" * 62)
        verlust_gesamt = 0
        zeilen = 0
        for name, jetzt_pfad in paare:
            if name not in gefunden:
                continue
            jetzt = zaehle(jetzt_pfad)
            alt = zaehle(gefunden[name])
            for tabelle in sorted(set(jetzt) | set(alt)):
                a, b = jetzt.get(tabelle, 0), alt.get(tabelle, 0)
                if a == 0 and b == 0:
                    continue
                unterschied = b - a
                hinweis = ""
                if unterschied < 0:
                    hinweis = f"  {-unterschied} gehen verloren"
                    verlust_gesamt += -unterschied
                elif unterschied > 0:
                    hinweis = f"  {unterschied} kommen zurück"
                print(f"{GESCHAEFT[tabelle]:<26}{a:>10}{b:>12}{hinweis:>14}")
                zeilen += 1

        if not zeilen:
            print("  (nichts zu vergleichen – enthält das Paket Datenbanken?)")
            return 2

        print("")
        for tabelle, beschriftung in (("orders", "Letzte Bestellung"),
                                      ("time_entries", "Letzte Arbeitszeit")):
            heute = jüngster_eintrag(paare[0][1], tabelle)
            sicher = jüngster_eintrag(gefunden.get("bestellsystem.db", ""), tabelle)
            if heute or sicher:
                print(f"{beschriftung}: heute {heute or '–'}, in der Sicherung {sicher or '–'}")

        print("")
        if verlust_gesamt:
            print("=" * 62)
            print(f"ACHTUNG: Beim Einspielen gehen insgesamt {verlust_gesamt} Einträge")
            print("verloren, die seit dieser Sicherung entstanden sind.")
            print("")
            print("Vorher unbedingt eine Sicherung des HEUTIGEN Stands anlegen:")
            print("  cd /opt/opa-peters/app && sudo ./update.sh")
            print("  (oder in der Verwaltung unter Sicherheit > Datensicherung)")
            print("=" * 62)
            return 1
        print("Es geht nichts verloren: die Sicherung ist mindestens so vollständig")
        print("wie der heutige Stand.")
        return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ""))
