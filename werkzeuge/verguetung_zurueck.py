#!/usr/bin/env python3
"""AP11 – Rückrollen: schreibt die zuletzt gültigen Stundenlöhne aus dem verschlüsselten Verlauf zurück in settings.json (altes Format).

Nur nötig, wenn der Stand vor AP11 wiederhergestellt wird (./update.sh zurueck), denn der alte Programmstand liest Stundenlöhne aus den Einstellungen.
Ohne --ausfuehren wird nur angezeigt, WIE VIELE Personen betroffen wären (nie Beträge). Der Verlauf in der Datenbank bleibt unverändert erhalten.

Aufruf:  python3 werkzeuge/verguetung_zurueck.py <Datenordner> [--ausfuehren]
Der Schlüssel personal.key muss im Datenordner liegen (oder in PERSONAL_SCHLUESSEL_DATEI).
"""
import json
import os
import sys
from datetime import date

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    daten = sys.argv[1]
    ausfuehren = "--ausfuehren" in sys.argv
    import personal as per
    db = os.path.join(daten, "bestellsystem.db")
    einst_pfad = os.path.join(daten, "settings.json")
    einst = json.load(open(einst_pfad, encoding="utf-8"))
    aktuell = [1]
    per.init(db, daten, {"unternehmen": lambda: aktuell[0], "standort_name": lambda s: s})
    liste = einst.get("time_employees") or []
    heute = date.today().isoformat()
    geaendert = 0
    for e in liste:
        if not isinstance(e, dict) or not e.get("id"):
            continue
        aktuell[0] = int(e.get("unternehmen_id") or 1)
        try:
            satz = per.verguetung_am(e["id"], heute)
        except per.Fehler as f:
            print("Abbruch:", f)
            return 1
        if satz and satz["modell"] == "stunde" and satz["betrag"]:
            geaendert += 1
            if ausfuehren:
                e["hourly_wage"] = round(satz["betrag"] / 100, 2)
    print(f"{geaendert} Person(en) mit Stundenlohn im Verlauf.")
    if not ausfuehren:
        print("Nichts geändert. Zum Zurückschreiben: --ausfuehren (vorher Sicherung anlegen!).")
        return 0
    sicher = einst_pfad + ".vor_zurueck"
    os.replace(einst_pfad, sicher)
    os.chmod(sicher, 0o600)
    json.dump(einst, open(einst_pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    os.chmod(einst_pfad, 0o600)
    print(f"Zurückgeschrieben. Vorheriger Stand: {os.path.basename(sicher)} (enthält KEINE Löhne, kann nach Prüfung gelöscht werden).")
    print("Hinweis: Diese Datei enthält jetzt wieder Klartextlöhne – wie vor AP11. Nach erneuter Umstellung auf AP11 die Übernahme wiederholen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
