#!/usr/bin/env python3
"""Macht eine Kopie der Betriebsdaten für die Testumgebung unkenntlich.

Aufruf:

    python3 werkzeuge/anonymisieren.py <testdatenverzeichnis>

Arbeitet **nur** auf dem angegebenen Verzeichnis, nie auf den Produktivdaten.

Grundsatz: **alles wird ersetzt, außer was ausdrücklich als unbedenklich
geführt ist.** Früher galt das Umgekehrte (ersetzt wurde, was nach Personendaten
*aussah*) – damit rutschten Spalten durch, deren Name harmlos klang, etwa die
Rohdaten einer Webshop-Bestellung, Chat-Nachrichten, der Verwendungszweck einer
Buchung oder der Inhalt gespeicherter PDFs. Jetzt gilt: eine neue oder
unbekannte Textspalte wird ersetzt, bis jemand bewusst entscheidet, sie zu
behalten. Vergessen führt dadurch zu einer unbrauchbar leeren Spalte in der
Testumgebung, nicht zu einer Datenpanne.

Behalten wird nur:
  * Kennungen und Zahlen (Spalten ``id``, ``*_id``, Zahlentypen),
  * Zeitangaben, Status- und Artbezeichnungen, Standort- und Kategorieschlüssel,
  * die in ``BEHALTEN`` einzeln genannten Geschäftsspalten (Artikelnamen und
    ähnliches – ohne sie wäre in der Testumgebung nichts zu bedienen).

Danach prüft sich das Werkzeug selbst, einschließlich einer Mustersuche nach
E-Mail-Adressen, IBAN und Telefonnummern in den **behaltenen** Spalten. Findet
es etwas, endet es mit Fehler, und die Einrichtung bricht ab.
"""

import json
import os
import re
import shutil
import sqlite3
import sys

# ---------------------------------------------------------------- Regeln

# Spalten, die ihrer Art nach unbedenklich sind (ganzer Name muss passen)
UNBEDENKLICH = re.compile(
    r"(?:.*_(?:at|am)"
    r"|created|updated|erstellt|geaendert|abgeschlossen|zeit|zeitpunkt|datum|stichtag"
    r"|monat|abholdatum|abholzeit|start_time|end_time|work_date|export_month|preis_stand"
    r"|status|state|zahlstatus|zahlart|waehrung|item_type|sender_role"
    r"|location|work_location|location_name|buyer_group|standorte|visible_to"
    r"|category|category_key|kategorie|source|quelle|package_size|einheit|inhalt_einheit"
    r"|gebinde|variante|haendler|artikelnummer|order_number|bestellnummer|product_name|produkt)",
    re.I,
)

# Geschäftsspalten ohne Personenbezug, die bewusst bleiben
BEHALTEN = {
    ("unternehmen", "name"), ("unternehmen", "kurz"),
    ("categories", "name"),
    ("products", "name"), ("products", "image_filename"),
    ("rezepte", "name"),
    ("inventuren", "titel"),
    ("inventur_posten", "name"),
    ("konten", "name"),
    ("einstellungen", "schluessel"),
}

# Diese Spalten enthalten Zugangsdaten oder Geheimnisse: immer leeren
GEHEIM = {
    ("einstellungen", "wert"),
    ("sich_benutzer", "totp_geheim"),
}

# Strukturierte Inhalte: auf einen leeren, aber gültigen Wert setzen, damit die
# Anwendung nicht an kaputtem JSON scheitert
JSON_LEER = {
    ("kb_bestellungen", "rohdaten"): "{}",
    ("unternehmen", "design"): "{}",
    ("unternehmen", "einstellungen"): "{}",
    ("monate", "belege"): "[]",
    ("cart_drafts", "cart_json"): "{}",
}

# Diese Tabellen werden vollständig geleert: Zugänge, Sitzungen, Protokolle,
# Mailinhalte, Belege und Kundenunterlagen
LEEREN = [
    "sich_benutzer", "sich_benutzer_rollen", "sich_sitzungen", "sich_geraete",
    "sich_codes", "sich_versuche", "sich_protokoll", "push_subscriptions",
    "quellen", "quellen_gesehen", "quellen_versuche", "abhol_protokoll",
    "belege", "zuordnung", "positionen", "positionen_gelesen", "uebersprungen",
    "anforderungen", "gelernt", "protokoll", "kb_dokumente", "cart_drafts",
]

# Muster für Personendaten, nach denen in den *behaltenen* Spalten gesucht wird
PERSONENMUSTER = {
    "E-Mail-Adresse": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "IBAN": re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b"),
    "Telefonnummer": re.compile(r"(?<![\w-])(?:\+49|0049|0)\d{2,5}[ /]?\d{5,}"),
}


# Textspalten, die interne Schlüssel sind (Standortkennung, Aufgabenkennung);
# sie bleiben, damit die Testumgebung zusammenhängt. Der Zusatzschutz gegen
# verdächtige Werte gilt auch für sie. Externe Kennungen (fremd_id) gehören
# nicht dazu und werden ersetzt.
SCHLUESSEL_TEXT = {"location_id", "item_id", "id"}


def istzahl(typ):
    return any(t in (typ or "").upper() for t in ("INT", "REAL", "NUM", "FLOA", "DOUB"))


def entscheidung(tabelle, spalte, typ):
    """Was geschieht mit dieser Spalte? Standard ist: ersetzen."""
    typ = (typ or "").upper()
    if istzahl(typ):
        return "behalten"
    if spalte in SCHLUESSEL_TEXT:
        return "behalten"
    if "BLOB" in typ:
        return "blob"
    if (tabelle, spalte) in GEHEIM:
        return "leeren"
    if (tabelle, spalte) in JSON_LEER:
        return "json"
    if (tabelle, spalte) in BEHALTEN or UNBEDENKLICH.fullmatch(spalte):
        return "behalten"
    return "ersetzen"


# ---------------------------------------------------------------- Datenbanken

def spalten(con, tabelle):
    return [(r[1], (r[2] or "").upper()) for r in
            con.execute(f'PRAGMA table_info("{tabelle}")').fetchall()]


def tabellen(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )]


def datenbank_anonymisieren(pfad):
    if not os.path.exists(pfad):
        return []
    bericht = []
    name = os.path.basename(pfad)
    con = sqlite3.connect(pfad)
    # Zusatzschutz für bewusst behaltene Textspalten: Werte, die wie
    # Personendaten aussehen oder auffallend lang sind, werden trotzdem ersetzt.
    con.create_function("verdaechtig", 1, lambda w: int(
        isinstance(w, str) and (len(w) > 120 or any(m.search(w) for m in PERSONENMUSTER.values()))))
    try:
        vorhanden = set(tabellen(con))
        for tabelle in sorted(vorhanden & set(LEEREN)):
            anzahl = con.execute(f'SELECT COUNT(*) FROM "{tabelle}"').fetchone()[0]
            con.execute(f'DELETE FROM "{tabelle}"')
            if anzahl:
                bericht.append(f"{name}: {tabelle} geleert ({anzahl} Zeilen)")
        for tabelle in sorted(vorhanden - set(LEEREN)):
            for spalte, typ in spalten(con, tabelle):
                was = entscheidung(tabelle, spalte, typ)
                if was == "behalten":
                    if not istzahl(typ):
                        n = con.execute(
                            f'UPDATE "{tabelle}" SET "{spalte}"=\'Test \' || rowid '
                            f'WHERE verdaechtig("{spalte}")').rowcount
                        if n:
                            bericht.append(f"{name}: {tabelle}.{spalte} verdächtige Werte ersetzt ({n})")
                    continue
                if was == "blob":
                    n = con.execute(
                        f'UPDATE "{tabelle}" SET "{spalte}"=zeroblob(0) WHERE "{spalte}" IS NOT NULL'
                    ).rowcount
                elif was == "leeren":
                    n = con.execute(
                        f'UPDATE "{tabelle}" SET "{spalte}"=\'\' WHERE "{spalte}" IS NOT NULL AND "{spalte}"<>\'\''
                    ).rowcount
                elif was == "json":
                    n = con.execute(
                        f'UPDATE "{tabelle}" SET "{spalte}"=? WHERE "{spalte}" IS NOT NULL AND "{spalte}"<>?',
                        (JSON_LEER[(tabelle, spalte)],) * 2,
                    ).rowcount
                else:
                    n = con.execute(
                        f'UPDATE "{tabelle}" SET "{spalte}"=\'Test \' || rowid '
                        f'WHERE "{spalte}" IS NOT NULL AND "{spalte}"<>\'\''
                    ).rowcount
                if n:
                    bericht.append(f"{name}: {tabelle}.{spalte} {was} ({n} Zeilen)")
        con.commit()
        # Überschriebene Inhalte stehen sonst noch in freien Seiten der Datei:
        # VACUUM schreibt die Datenbank neu und tilgt sie.
        con.execute("PRAGMA secure_delete=ON")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("VACUUM")
    finally:
        con.close()
    for endung in ("-wal", "-shm"):
        if os.path.exists(pfad + endung) and os.path.getsize(pfad + endung) == 0:
            os.remove(pfad + endung)
    return bericht


def einstellungen_anonymisieren(pfad):
    """Passwörter, Löhne, Namen und Mailadressen aus den Einstellungen entfernen."""
    if not os.path.exists(pfad):
        return []
    with open(pfad, encoding="utf-8") as f:
        daten = json.load(f)
    bericht = []
    for standort in daten.get("locations") or []:
        if isinstance(standort, dict):
            standort["password"] = ""
            for feld in ("contact_name", "contact_email", "contact_phone"):
                if feld in standort:
                    standort[feld] = ""
    bericht.append("Einstellungen: Standort-Passwörter und Kontakte geleert")
    for i, person in enumerate(daten.get("time_employees") or [], start=1):
        if isinstance(person, dict):
            for feld in ("hourly_wage", "monthly_target_hours"):
                if feld in person:
                    person[feld] = 0
            if "name" in person:
                person["name"] = f"Testperson {i}"
            for feld in ("email", "phone", "iban", "address"):
                if feld in person:
                    person[feld] = ""
    bericht.append("Einstellungen: Löhne auf 0, Mitarbeiternamen ersetzt")
    # Alle Felder, die nach Adresse, Geheimnis oder PIN aussehen, auf der obersten
    # Ebene leeren – auch solche, die erst später dazukommen.
    for schluessel in list(daten):
        if re.search(r"mail|pin|pass|secret|token|key|iban|phone|tel|address|whatsapp",
                     schluessel, re.I) and isinstance(daten[schluessel], str):
            daten[schluessel] = ""
    bericht.append("Einstellungen: PIN-Hash, Mailadressen und Geheimnisse geleert")
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, indent=2, ensure_ascii=False)
    return bericht


# Ordner, die gar nicht erst in die Testumgebung kommen
AUSGESCHLOSSEN = ("uploads", "orders", "order_images", "time_exports", "importe",
                  os.path.join("buchhaltung", "archiv"),
                  os.path.join("buchhaltung", "uebersprungen"),
                  os.path.join("buchhaltung", "export"),
                  "sicherungen")


def dateien_entfernen(verzeichnis):
    bericht = []
    for rel in AUSGESCHLOSSEN:
        pfad = os.path.join(verzeichnis, rel)
        if os.path.isdir(pfad):
            anzahl = sum(len(d) for _, _, d in os.walk(pfad))
            shutil.rmtree(pfad, ignore_errors=True)
            os.makedirs(pfad, exist_ok=True)
            if anzahl:
                bericht.append(f"{rel}: {anzahl} Dateien entfernt")
    for rel in (os.path.join("buchhaltung", "zugang.key"), "app_secret",
                "ersteinrichtung.txt", "settings.json.neu",
                "settings.json.vor_zugaengen_zurueck"):
        pfad = os.path.join(verzeichnis, rel)
        if os.path.exists(pfad):
            os.remove(pfad)
            bericht.append(f"{rel} entfernt")
    return bericht


# ---------------------------------------------------------------- Selbstprüfung

def pruefen(verzeichnis):
    """Sucht nach Resten. Leere Liste heißt: sauber."""
    funde = []
    for name, pfad in (("bestellsystem", os.path.join(verzeichnis, "bestellsystem.db")),
                       ("buchhaltung", os.path.join(verzeichnis, "buchhaltung", "buchhaltung.db"))):
        if not os.path.exists(pfad):
            continue
        con = sqlite3.connect(pfad)
        try:
            for tabelle in tabellen(con):
                if tabelle in LEEREN:
                    n = con.execute(f'SELECT COUNT(*) FROM "{tabelle}"').fetchone()[0]
                    if n:
                        funde.append(f"{name}.{tabelle} ist nicht leer ({n})")
                    continue
                for spalte, typ in spalten(con, tabelle):
                    was = entscheidung(tabelle, spalte, typ)
                    if was == "ersetzen":
                        rest = con.execute(
                            f'SELECT COUNT(*) FROM "{tabelle}" WHERE "{spalte}" IS NOT NULL '
                            f'AND "{spalte}"<>\'\' AND "{spalte}" NOT LIKE \'Test %\''
                        ).fetchone()[0]
                        if rest:
                            funde.append(f"{name}.{tabelle}.{spalte}: {rest} Zeilen nicht ersetzt")
                    elif was == "blob":
                        rest = con.execute(
                            f'SELECT COUNT(*) FROM "{tabelle}" WHERE "{spalte}" IS NOT NULL '
                            f'AND length("{spalte}")>0'
                        ).fetchone()[0]
                        if rest:
                            funde.append(f"{name}.{tabelle}.{spalte}: {rest} Binärinhalte übrig")
                    elif was == "leeren":
                        rest = con.execute(
                            f'SELECT COUNT(*) FROM "{tabelle}" WHERE "{spalte}" IS NOT NULL '
                            f'AND "{spalte}"<>\'\''
                        ).fetchone()[0]
                        if rest:
                            funde.append(f"{name}.{tabelle}.{spalte}: {rest} Geheimnisse übrig")
                    elif was == "json":
                        rest = con.execute(
                            f'SELECT COUNT(*) FROM "{tabelle}" WHERE "{spalte}" IS NOT NULL '
                            f'AND "{spalte}"<>?', (JSON_LEER[(tabelle, spalte)],)
                        ).fetchone()[0]
                        if rest:
                            funde.append(f"{name}.{tabelle}.{spalte}: {rest} Inhalte übrig")
                    elif was == "behalten" and not istzahl(typ):
                        # Mustersuche in den bewusst behaltenen Textspalten
                        for art, muster in PERSONENMUSTER.items():
                            for (wert,) in con.execute(
                                    f'SELECT DISTINCT "{spalte}" FROM "{tabelle}" '
                                    f'WHERE "{spalte}" IS NOT NULL LIMIT 20000'):
                                if isinstance(wert, str) and muster.search(wert):
                                    funde.append(f"{name}.{tabelle}.{spalte}: sieht nach {art} aus")
                                    break
        finally:
            con.close()
    einst = os.path.join(verzeichnis, "settings.json")
    if os.path.exists(einst):
        daten = json.load(open(einst, encoding="utf-8"))
        for standort in daten.get("locations") or []:
            if isinstance(standort, dict) and standort.get("password"):
                funde.append("settings.json: ein Standort hat noch ein Passwort")
        for person in daten.get("time_employees") or []:
            if isinstance(person, dict) and person.get("hourly_wage"):
                funde.append("settings.json: ein Lohn ist noch gesetzt")
        for schluessel, wert in daten.items():
            if isinstance(wert, str) and wert and re.search(
                    r"mail|pin|pass|secret|token|key|iban|phone|tel|address|whatsapp",
                    schluessel, re.I):
                funde.append(f"settings.json: Feld {schluessel} ist nicht leer")
    for rel in AUSGESCHLOSSEN:
        pfad = os.path.join(verzeichnis, rel)
        if os.path.isdir(pfad) and any(files for _, _, files in os.walk(pfad)):
            funde.append(f"{rel} enthält noch Dateien")
    for rel in (os.path.join("buchhaltung", "zugang.key"), "app_secret"):
        if os.path.exists(os.path.join(verzeichnis, rel)):
            funde.append(f"{rel} ist noch da")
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
