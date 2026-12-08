#!/usr/bin/env python3
"""Macht eine Kopie der Betriebsdaten für die Testumgebung unkenntlich.

Aufruf:

    python3 werkzeuge/anonymisieren.py <testdatenverzeichnis>

Arbeitet **nur** auf dem angegebenen Verzeichnis. Die Produktivdaten werden
nicht geöffnet – kopiert wird vorher mit ``VACUUM INTO`` durch das
Einrichtungsskript.

Vorgehen: nicht eine Liste erlaubter Spalten, sondern umgekehrt. Jede
Textspalte, deren Name auf personenbezogene oder frei geschriebene Inhalte
hindeutet, wird ersetzt. Dazu kommt eine Liste von Spalten, die immer ersetzt
werden, auch wenn der Name unauffällig ist. Lieber zu viel unkenntlich machen
als zu wenig – in der Testumgebung wird nichts davon gebraucht.
"""

import json
import os
import re
import sqlite3
import sys

# Spaltennamen, die auf Personenbezug oder Freitext hindeuten
MUSTER = re.compile(
    r"name|email|mail|telefon|tel$|adresse|anschrift|strasse|ort|plz|"
    r"notiz|note|bemerkung|kommentar|text|betreff|subject|von$|an$|"
    r"absender|empfaenger|kunde|besteller|employee|mitarbeiter|"
    r"beschreibung|titel|inhalt|nachricht|unterschrift|iban|bic|"
    r"verwendungszweck|zahlungspartner|partner|lieferant|benutzer|"
    r"passwort|geheim|token|schluessel|browser|datei|dateiname|"
    r"original_name|pfad",
    re.I,
)

# Diese Spalten bleiben, obwohl der Name nach dem Muster passt. Es sind
# Geschäftsdaten ohne Personenbezug – ohne sie wäre die Testumgebung nicht zu
# bedienen (ein Artikel ohne Namen und ohne Einheit ist nicht testbar).
BEHALTEN = {
    ("unternehmen", "name"), ("unternehmen", "kurz"),
    ("categories", "name"), ("categories", "category_key"),
    ("products", "name"), ("products", "package_size"), ("products", "category"),
    ("products", "source"), ("products", "inhalt_einheit"),
    ("products", "artikelnummer"), ("products", "image_filename"),
    ("produkt_haendler", "haendler"), ("produkt_haendler", "artikelnummer"),
    ("produkt_haendler", "inhalt_einheit"),
    ("rezepte", "name"), ("rezepte", "einheit"),
    ("rezept_zutaten", "einheit"),
    ("inventuren", "titel"),
    ("einstellungen", "schluessel"),
    ("konten", "name"),
    ("monate", "monat"),
    ("regeln", "muster"),
}

# Diese Spalten immer leeren: sie können Zugangsdaten oder Geheimnisse
# enthalten, auch wenn der Name harmlos klingt.
GEHEIM = {
    ("einstellungen", "wert"),
    ("quellen", "geheim"), ("quellen", "benutzer"), ("quellen", "passwort"),
}

# Diese Spalten immer ersetzen, auch bei unauffälligem Namen
IMMER = {
    ("time_entries", "note"),
    ("orders", "note"),
    ("order_items", "status_note"),
    ("inventur_meldungen", "frei_text"),
    ("cockpit_messages", "body"),
    ("kb_bestellungen", "kundennotiz"),
    ("kb_bestellungen", "notiz_intern"),
}

# Diese Tabellen werden vollständig geleert: sie enthalten Zugänge, Sitzungen,
# Protokolle oder Mailinhalte, die in einer Testumgebung nichts zu suchen haben.
LEEREN = [
    # Zugang und Geräte – die Testumgebung bekommt eigene Konten
    "sich_benutzer", "sich_benutzer_rollen", "sich_sitzungen",
    "sich_geraete", "sich_codes", "sich_versuche", "sich_protokoll",
    "push_subscriptions",
    # Mailinhalte und Belegbezüge aus der Buchhaltung
    "quellen", "quellen_gesehen", "quellen_versuche", "abhol_protokoll",
    "belege", "zuordnung", "positionen", "positionen_gelesen",
    "uebersprungen", "anforderungen", "gelernt", "protokoll",
    # Kundenbezogene Unterlagen
    "kb_dokumente",
]

# Diese Spalten auf einen festen Platzhalter setzen statt auf "Test <id>"
NULLEN = {
    ("sich_benutzer", "totp_geheim"),
}


def spalten(con, tabelle):
    return [(r[1], (r[2] or "").upper()) for r in
            con.execute(f"PRAGMA table_info({tabelle})").fetchall()]


def tabellen(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )]


def datenbank_anonymisieren(pfad):
    if not os.path.exists(pfad):
        return []
    bericht = []
    con = sqlite3.connect(pfad)
    try:
        vorhanden = set(tabellen(con))
        for tabelle in sorted(vorhanden & set(LEEREN)):
            anzahl = con.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]
            con.execute(f"DELETE FROM {tabelle}")
            if anzahl:
                bericht.append(f"{os.path.basename(pfad)}: {tabelle} geleert ({anzahl} Zeilen)")
        for tabelle in sorted(vorhanden):
            if tabelle in LEEREN:
                continue
            for spalte, typ in spalten(con, tabelle):
                if spalte in ("id", "unternehmen_id") or spalte.endswith("_id"):
                    continue
                if (tabelle, spalte) in GEHEIM:
                    geaendert = con.execute(
                        f"UPDATE {tabelle} SET {spalte}='' "
                        f"WHERE {spalte} IS NOT NULL AND {spalte} <> ''"
                    ).rowcount
                    if geaendert:
                        bericht.append(
                            f"{os.path.basename(pfad)}: {tabelle}.{spalte} "
                            f"geleert (Geheimnis, {geaendert} Zeilen)"
                        )
                    continue
                if (tabelle, spalte) in BEHALTEN:
                    continue
                treffer = MUSTER.search(spalte) or (tabelle, spalte) in IMMER
                if not treffer:
                    continue
                if "INT" in typ or "REAL" in typ or "NUMERIC" in typ:
                    continue
                if (tabelle, spalte) in NULLEN:
                    con.execute(f"UPDATE {tabelle} SET {spalte}=''")
                    bericht.append(f"{os.path.basename(pfad)}: {tabelle}.{spalte} geleert")
                    continue
                geaendert = con.execute(
                    f"UPDATE {tabelle} SET {spalte} = 'Test ' || {tabelle}.rowid "
                    f"WHERE {spalte} IS NOT NULL AND {spalte} <> ''"
                ).rowcount
                if geaendert:
                    bericht.append(
                        f"{os.path.basename(pfad)}: {tabelle}.{spalte} ersetzt ({geaendert} Zeilen)"
                    )
        con.commit()
    finally:
        con.close()
    return bericht


def einstellungen_anonymisieren(pfad):
    """Passwörter, Löhne und Mailadressen aus den Einstellungen entfernen."""
    if not os.path.exists(pfad):
        return []
    bericht = []
    with open(pfad, encoding="utf-8") as f:
        daten = json.load(f)
    for standort in daten.get("locations") or []:
        if isinstance(standort, dict):
            standort["password"] = ""
            standort["contact_name"] = ""
    bericht.append("Einstellungen: Standort-Passwörter und Kontakte geleert")
    for person in daten.get("time_employees") or []:
        if isinstance(person, dict):
            person["hourly_wage"] = 0
            person["monthly_target_hours"] = 0
            if person.get("name"):
                person["name"] = "Testperson"
    bericht.append("Einstellungen: Löhne auf 0, Mitarbeiternamen ersetzt")
    for feld in ("admin_pin_hash", "order_email_to", "time_export_email",
                 "central_email_hint", "whatsapp_number"):
        if feld in daten:
            daten[feld] = ""
    bericht.append("Einstellungen: PIN-Hash und Mailadressen geleert")
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, indent=2, ensure_ascii=False)
    return bericht


def dateien_entfernen(verzeichnis):
    """Dokumente und Bilder gar nicht erst in die Testumgebung lassen."""
    import shutil
    bericht = []
    for rel in ("uploads", "orders", "order_images", "time_exports", "importe",
                os.path.join("buchhaltung", "archiv"),
                os.path.join("buchhaltung", "uebersprungen"),
                os.path.join("buchhaltung", "export"),
                "sicherungen"):
        pfad = os.path.join(verzeichnis, rel)
        if os.path.isdir(pfad):
            anzahl = sum(len(d) for _, _, d in os.walk(pfad))
            shutil.rmtree(pfad, ignore_errors=True)
            os.makedirs(pfad, exist_ok=True)
            if anzahl:
                bericht.append(f"{rel}: {anzahl} Dateien entfernt")
    for name in ("zugang.key",):
        pfad = os.path.join(verzeichnis, "buchhaltung", name)
        if os.path.exists(pfad):
            os.remove(pfad)
            bericht.append(f"buchhaltung/{name} entfernt")
    for name in ("app_secret", "ersteinrichtung.txt"):
        pfad = os.path.join(verzeichnis, name)
        if os.path.exists(pfad):
            os.remove(pfad)
            bericht.append(f"{name} entfernt")
    return bericht


def pruefen(verzeichnis):
    """Sucht nach Resten: gibt Funde zurück, leer heißt sauber."""
    funde = []
    for name, pfad in (("bestellsystem", os.path.join(verzeichnis, "bestellsystem.db")),
                       ("buchhaltung", os.path.join(verzeichnis, "buchhaltung", "buchhaltung.db"))):
        if not os.path.exists(pfad):
            continue
        con = sqlite3.connect(pfad)
        try:
            for tabelle in tabellen(con):
                if tabelle in LEEREN:
                    anzahl = con.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]
                    if anzahl:
                        funde.append(f"{name}.{tabelle} ist nicht leer ({anzahl})")
                    continue
                for spalte, typ in spalten(con, tabelle):
                    if spalte in ("id", "unternehmen_id") or spalte.endswith("_id"):
                        continue
                    if "INT" in typ or "REAL" in typ or "NUMERIC" in typ:
                        continue
                    if (tabelle, spalte) in GEHEIM:
                        rest = con.execute(
                            f"SELECT COUNT(*) FROM {tabelle} WHERE {spalte} IS NOT NULL "
                            f"AND {spalte} <> ''"
                        ).fetchone()[0]
                        if rest:
                            funde.append(f"{name}.{tabelle}.{spalte}: {rest} Zeilen nicht geleert")
                        continue
                    if (tabelle, spalte) in BEHALTEN:
                        continue
                    if not (MUSTER.search(spalte) or (tabelle, spalte) in IMMER):
                        continue
                    if (tabelle, spalte) in NULLEN:
                        continue
                    rest = con.execute(
                        f"SELECT COUNT(*) FROM {tabelle} WHERE {spalte} IS NOT NULL "
                        f"AND {spalte} <> '' AND {spalte} NOT LIKE 'Test %'"
                    ).fetchone()[0]
                    if rest:
                        funde.append(f"{name}.{tabelle}.{spalte}: {rest} Zeilen nicht ersetzt")
        finally:
            con.close()
    einst = os.path.join(verzeichnis, "settings.json")
    if os.path.exists(einst):
        text = open(einst, encoding="utf-8").read()
        for standort in json.loads(text).get("locations") or []:
            if isinstance(standort, dict) and standort.get("password"):
                funde.append("settings.json: ein Standort hat noch ein Passwort")
        for person in json.loads(text).get("time_employees") or []:
            if isinstance(person, dict) and person.get("hourly_wage"):
                funde.append("settings.json: ein Lohn ist noch gesetzt")
    return funde


def main(verzeichnis):
    bericht = []
    bericht += datenbank_anonymisieren(os.path.join(verzeichnis, "bestellsystem.db"))
    bericht += datenbank_anonymisieren(
        os.path.join(verzeichnis, "buchhaltung", "buchhaltung.db"))
    bericht += einstellungen_anonymisieren(os.path.join(verzeichnis, "settings.json"))
    bericht += dateien_entfernen(verzeichnis)
    for zeile in bericht:
        print("  " + zeile)
    funde = pruefen(verzeichnis)
    print("")
    if funde:
        print("NICHT SAUBER – es sind Reste geblieben:")
        for f in funde:
            print("  ! " + f)
        return 1
    print("Prüfung: keine personenbezogenen Reste gefunden.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Aufruf: python3 werkzeuge/anonymisieren.py <testdatenverzeichnis>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
