#!/usr/bin/env python3
"""AP11 – sucht im Datenordner (und optional weiteren Ordnern) nach Stundenlöhnen im Klartext.

Prüft: settings.json, alle settings_*.json-Kopien (update.sh), Protokolle, Texte, CSV, JSON und HTML-Dateien.
Verändert NICHTS. Gibt aus, WO ein Lohn steht – niemals den Betrag selbst.

Aufruf:  python3 werkzeuge/personaldaten_pruefen.py <Datenordner> [weiterer Ordner ...]
Rückgabewert 0 = nichts gefunden, 1 = Fundstellen (alte Kopien bitte kontrolliert entfernen – das macht das Werkzeug nie selbst).
"""
import json
import os
import re
import sys

MUSTER = re.compile(r'"(?:hourly_wage|stundenlohn|hourly_rate|monatsgehalt)"\s*:\s*"?([0-9]+(?:[.,][0-9]+)?)', re.I)
TEXTENDUNGEN = (".json", ".txt", ".log", ".csv", ".html", ".htm", ".md", ".bak", ".old")


def pruefe_datei(pfad):
    try:
        if os.path.getsize(pfad) > 50 * 1024 * 1024:
            return None
        text = open(pfad, "rb").read().decode("utf-8", "ignore")
    except OSError:
        return None
    treffer = [m for m in MUSTER.finditer(text) if float(m.group(1).replace(",", ".")) > 0]
    return len(treffer) or None


def main(ordner):
    funde = []
    for wurzel_ordner in ordner:
        for wurzel, _o, dateien in os.walk(wurzel_ordner):
            for d in dateien:
                if not (d.endswith(TEXTENDUNGEN) or d.startswith("settings")):
                    continue
                n = pruefe_datei(os.path.join(wurzel, d))
                if n:
                    funde.append((os.path.join(wurzel, d), n))
    if not funde:
        print("Keine Stundenlöhne im Klartext gefunden.")
        return 0
    print("Stundenlöhne im Klartext gefunden in:")
    for pfad, n in sorted(funde):
        print(f"  {pfad}  ({n} Eintrag/Einträge)")
    print("\nHinweis: Alte Sicherungskopien (z. B. settings_<Datum>.json aus update.sh) enthalten die Löhne aus der Zeit VOR der Übernahme.")
    print("Sie werden nicht automatisch gelöscht. Wenn die Übernahme überprüft ist und eine aktuelle Sicherung vorliegt, können sie kontrolliert entfernt werden.")
    return 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
