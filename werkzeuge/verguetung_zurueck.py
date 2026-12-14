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
    # Die neue Datei wird von Anfang an nur für den Eigentümer lesbar angelegt (nie kurz weltlesbar) und atomar ersetzt
    tmp = einst_pfad + ".tmp-zurueck"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(einst, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, einst_pfad)
    os.chmod(einst_pfad, 0o600)
    os.chmod(daten, 0o700)
    # Prüfung: außer settings.json (die der alte Stand zwingend braucht) darf nirgends eine Klartext-Lohndatei neu entstanden sein
    import re
    muster = re.compile(r'"(?:hourly_wage|stundenlohn|hourly_rate|monatsgehalt)"\s*:\s*"?([0-9]+(?:[.,][0-9]+)?)', re.I)
    ungeschuetzt = []
    for wurzel, _o, dateien in os.walk(daten):
        for n in dateien:
            p = os.path.join(wurzel, n)
            if p == einst_pfad or not n.endswith((".json", ".txt", ".log", ".bak", ".tmp-zurueck", ".vor_zurueck")):
                continue
            try:
                if any(float(m.group(1).replace(",", ".")) > 0 for m in muster.finditer(open(p, "rb").read().decode("utf-8", "ignore"))) or (os.stat(p).st_mode & 0o077 and n.startswith("settings")):
                    ungeschuetzt.append(p)
            except OSError:
                pass
    if ungeschuetzt:
        print("WARNUNG: Weitere Dateien mit Klartextlöhnen oder zu weiten Rechten gefunden (bitte mit klartextloehne_bereinigen.py prüfen):")
        for p in ungeschuetzt:
            print("  ", p)
    print(f"Zurückgeschrieben. Vorheriger Stand: {os.path.basename(sicher)} (enthält KEINE Löhne, kann nach Prüfung gelöscht werden).")
    print("Hinweis: Diese Datei enthält jetzt wieder Klartextlöhne – wie vor AP11 (nur für den Dienstbenutzer lesbar, Rechte 600, Ordner 700). Nach erneuter Umstellung auf AP11 die Übernahme wiederholen.")
    print("Es wurde keine weitere Klartext-Kopie angelegt; die Vorgängerdatei .vor_zurueck enthält keine Löhne.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
