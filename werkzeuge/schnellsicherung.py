#!/usr/bin/env python3
"""Legt konsistente Kopien der Datenbanken an – für update.sh.

    python3 werkzeuge/schnellsicherung.py <datenverzeichnis> <zielordner> <stempel>

Verwendet ``VACUUM INTO``: eine laufende Datenbank wird dabei nicht
mittendrin kopiert, die Kopie ist in sich stimmig.
"""

import os
import sqlite3
import sys


def main(daten, ziel, stempel):
    os.makedirs(ziel, exist_ok=True)
    fehler = 0
    for quelle, name in (
        (os.path.join(daten, "bestellsystem.db"), "bestellsystem"),
        (os.path.join(daten, "buchhaltung", "buchhaltung.db"), "buchhaltung"),
    ):
        if not os.path.exists(quelle):
            continue
        pfad = os.path.join(ziel, f"{name}_{stempel}.db")
        try:
            con = sqlite3.connect(quelle)
            try:
                con.execute("VACUUM INTO ?", (pfad,))
            finally:
                con.close()
            print(f"  gesichert: {os.path.basename(pfad)}")
        except Exception as f:
            print(f"  FEHLER bei {name}: {f}")
            fehler += 1
    return 1 if fehler else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
