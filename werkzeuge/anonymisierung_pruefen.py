#!/usr/bin/env python3
"""Sucht in einem ganzen Verzeichnis nach den Marken aus testdaten.py.

Unabhängig vom Anonymisierer: liest alle Dateien roh (auch die Rohbytes der
Datenbanken) und meldet jede Datei, in der noch eine Marke steht.
Ende mit Fehler, wenn etwas gefunden wird.
"""
import os
import sys

MARKE = b"KANARIE-"


def main(verz):
    treffer = []
    for wurzel, _d, dateien in os.walk(verz):
        for n in dateien:
            p = os.path.join(wurzel, n)
            try:
                if MARKE in open(p, "rb").read():
                    treffer.append(os.path.relpath(p, verz))
            except OSError:
                pass
    if treffer:
        print("MARKEN GEFUNDEN – Anonymisierung unvollständig:")
        for t in treffer:
            print("  ! " + t)
        return 1
    print("Keine Marke mehr im Verzeichnis gefunden.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
