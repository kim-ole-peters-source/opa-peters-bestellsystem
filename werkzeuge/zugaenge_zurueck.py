#!/usr/bin/env python3
"""Stellt nach einem Rückrollen die Anmeldung wieder her.

Hintergrund in einem Satz: Der neue Stand speichert Standort-Passwörter und
die Verwaltungs-PIN verschlüsselt (als „Hash"). Der alte Stand kann damit
nichts anfangen. Wird also der alte Programmstand wieder eingespielt, käme
niemand mehr herein. Dieses Werkzeug holt die alten Werte aus der Sicherung
zurück, die ``update.sh`` unmittelbar vor dem Einspielen angelegt hat.

Es ändert **nur** die Anmeldefelder. Bestellungen, Arbeitszeiten, Artikel und
Buchhaltung bleiben unangetastet – neu entstandene Geschäftsdaten gehen also
nicht verloren.

Aufruf (macht normalerweise ``./update.sh zurueck`` selbst):

    python3 werkzeuge/zugaenge_zurueck.py <datenverzeichnis> <sicherungsordner>
    python3 werkzeuge/zugaenge_zurueck.py <datenverzeichnis> <sicherungsordner> --pruefen
"""

import glob
import json
import os
import shutil
import sys

# Nur diese Felder werden angefasst
FELDER_STANDORT = ("password",)
FELDER_OBEN = ("admin_pin", "admin_pin_hash")


# So fängt ein verschlüsseltes Passwort des neuen Stands an
HASH_ANFANG = "pbkdf2$"


def ist_hash(wert):
    return isinstance(wert, str) and wert.startswith(HASH_ANFANG)


def jüngste_sicherung(ordner):
    treffer = sorted(glob.glob(os.path.join(ordner, "settings_*.json")), reverse=True)
    return treffer[0] if treffer else ""


def lade(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def main(daten, sicherungen, nur_pruefen=False):
    jetzt_pfad = os.path.join(daten, "settings.json")
    if not os.path.exists(jetzt_pfad):
        print("Keine settings.json gefunden – nichts zu tun.")
        return 0
    quelle = jüngste_sicherung(sicherungen)
    if not quelle:
        print("WARNUNG: In " + sicherungen + " liegt keine gesicherte settings.json.")
        print("Die Anmeldung kann nicht automatisch zurückgeholt werden.")
        print("Dann müssen die Standort-Passwörter im alten Stand neu gesetzt werden.")
        return 1

    jetzt = lade(jetzt_pfad)
    alt = lade(quelle)

    # Was ist überhaupt betroffen?
    betroffen = []
    for standort in jetzt.get("locations") or []:
        if isinstance(standort, dict) and ist_hash(standort.get("password")):
            betroffen.append(standort.get("name") or standort.get("id") or "?")
    pin_betroffen = ist_hash(jetzt.get("admin_pin")) or bool(jetzt.get("admin_pin_hash"))

    if not betroffen and not pin_betroffen:
        print("Die Anmeldedaten liegen noch im alten Format – nichts zu tun.")
        return 0

    print(f"Gesicherte Fassung: {os.path.basename(quelle)}")
    if betroffen:
        print("Betroffene Standorte: " + ", ".join(betroffen))
    if pin_betroffen:
        print("Betroffen: Zugang zur Verwaltung")
    if nur_pruefen:
        print("(nur geprüft, nichts geändert)")
        return 0

    # Sicherheitskopie des aktuellen Stands, damit auch dieser Schritt umkehrbar ist
    shutil.copy2(jetzt_pfad, jetzt_pfad + ".vor_zugaengen_zurueck")

    alte_standorte = {s.get("id"): s for s in (alt.get("locations") or [])
                      if isinstance(s, dict)}
    zurueckgeholt = []
    for standort in jetzt.get("locations") or []:
        if not isinstance(standort, dict):
            continue
        alter = alte_standorte.get(standort.get("id"))
        if not alter:
            continue
        for feld in FELDER_STANDORT:
            if feld in alter and ist_hash(standort.get(feld)):
                standort[feld] = alter[feld]
                zurueckgeholt.append(standort.get("name") or standort.get("id"))

    for feld in FELDER_OBEN:
        if feld in alt:
            jetzt[feld] = alt[feld]
        elif feld in jetzt:
            del jetzt[feld]

    temp = jetzt_pfad + ".neu"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(jetzt, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, jetzt_pfad)

    print("")
    print("Zurückgeholt: " + (", ".join(sorted(set(zurueckgeholt))) or "keine Standorte"))
    print("Der Zugang zur Verwaltung ist wieder wie vor der Aktualisierung.")
    print("Geschäftsdaten wurden nicht verändert.")
    if jetzt.get("admin_pin"):
        print("")
        print("ACHTUNG: Damit gilt wieder die alte Verwaltungs-PIN. War das die")
        print("unsichere Standard-PIN, dann ist sie jetzt wieder in Kraft.")
        print("Bitte so bald wie möglich im alten Stand ändern oder den neuen")
        print("Stand wieder einspielen.")
    print("Die Fassung von vorher liegt als settings.json.vor_zugaengen_zurueck daneben.")
    fehlend = [n for n in betroffen if n not in set(zurueckgeholt)]
    if fehlend:
        print("")
        print("ACHTUNG: Für diese Standorte war in der Sicherung kein Passwort:")
        for n in fehlend:
            print("  - " + n)
        print("Diese Passwörter bitte im alten Stand von Hand neu setzen.")
    return 0


if __name__ == "__main__":
    argumente = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(argumente) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(argumente[0], argumente[1], "--pruefen" in sys.argv))
