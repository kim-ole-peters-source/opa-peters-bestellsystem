#!/usr/bin/env python3
"""Erzeugt vollständig künstliche Testdaten – ohne jede Produktivdaten.

Aufruf:

    python3 werkzeuge/testdaten.py <verzeichnis>

Das Verzeichnis muss bereits eine vom Programm angelegte (leere) Struktur
enthalten, also einmal gestartet worden sein. Das Werkzeug füllt **jede**
Tabelle mit einer Zeile und schreibt in **jede** Textspalte eine eindeutige
Marke, die mit ``KANARIE-`` beginnt, dazu in jede Binärspalte, in
settings.json und in Dateien. Damit lässt sich beweisen, dass die
Anonymisierung nichts übersieht: nach dem Anonymisieren darf keine Marke mehr
irgendwo im Verzeichnis stehen (``werkzeuge/anonymisierung_pruefen.py``).

Die Marken sehen bewusst wie Personendaten aus (Mailadresse, IBAN, Telefon),
damit auch die Mustersuche der Selbstprüfung angesprochen wird.
"""
import json
import os
import sqlite3
import sys

PRAEFIX = "KANARIE-"


def marke(tabelle, spalte, n=1):
    return f"{PRAEFIX}{tabelle}-{spalte}-{n}"


def fuellen(pfad):
    if not os.path.exists(pfad):
        return 0
    con = sqlite3.connect(pfad)
    angelegt = 0
    try:
        tabs = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for t in tabs:
            spalten = con.execute(f'PRAGMA table_info("{t}")').fetchall()
            namen, werte = [], []
            for _cid, s, typ, _nn, _d, pk in spalten:
                typ = (typ or "").upper()
                if s == "unternehmen_id":
                    wert = 1
                elif s == "id" or s.endswith("_id") and "INT" in typ:
                    wert = 1
                elif "INT" in typ:
                    wert = 1
                elif any(x in typ for x in ("REAL", "NUM", "FLOA", "DOUB")):
                    wert = 1.5
                elif "BLOB" in typ:
                    wert = (marke(t, s) + " anna.test@example.invalid").encode()
                elif s.endswith("_at") or s.endswith("_am") or s in ("erstellt", "created", "updated"):
                    wert = "2026-01-01 10:00:00"
                else:
                    wert = (marke(t, s) + " anna.test@example.invalid DE02120300000000202051 "
                            "+49 40 1234567")
                namen.append(f'"{s}"')
                werte.append(wert)
            try:
                con.execute(
                    f'INSERT OR IGNORE INTO "{t}" ({",".join(namen)}) VALUES ({",".join("?" * len(werte))})',
                    werte)
                angelegt += 1
            except sqlite3.Error as e:
                print(f"  Hinweis: {t} nicht gefüllt ({e})")
        con.commit()
    finally:
        con.close()
    return angelegt


def main(verz):
    n = fuellen(os.path.join(verz, "bestellsystem.db"))
    n += fuellen(os.path.join(verz, "buchhaltung", "buchhaltung.db"))
    einst = os.path.join(verz, "settings.json")
    daten = {}
    if os.path.exists(einst):
        daten = json.load(open(einst, encoding="utf-8"))
    daten["locations"] = [{"id": "x", "name": "Standort",
                           "password": PRAEFIX + "standortpasswort",
                           "contact_email": PRAEFIX + "kontakt@example.invalid"}]
    daten["time_employees"] = [{"name": PRAEFIX + "Mitarbeiter", "hourly_wage": 99.5,
                                "iban": PRAEFIX + "iban"}]
    daten["smtp_password"] = PRAEFIX + "smtp"
    daten["notfall_pin"] = PRAEFIX + "pin"
    json.dump(daten, open(einst, "w", encoding="utf-8"), indent=2)
    for rel in ("uploads", "orders", "order_images", "time_exports",
                os.path.join("buchhaltung", "archiv")):
        p = os.path.join(verz, rel)
        os.makedirs(p, exist_ok=True)
        open(os.path.join(p, PRAEFIX + "datei.txt"), "w").write(PRAEFIX + "inhalt")
    for rel in ("app_secret",):
        open(os.path.join(verz, rel), "w").write(PRAEFIX + "geheim")
    print(f"{n} Tabellen mit Marken gefüllt.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Aufruf: python3 werkzeuge/testdaten.py <verzeichnis>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
