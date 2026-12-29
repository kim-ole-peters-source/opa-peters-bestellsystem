#!/usr/bin/env python3
"""Unternehmen (Mandanten) für die OPA PETERS Zentrale.

Jeder Datensatz gehört genau einem Unternehmen. Zwischen Unternehmen wird
nichts geteilt und nichts abgeglichen – auch keine Mitarbeiter, Lieferanten,
Kunden oder Artikel (Masterauftrag G4, AP02-3).

Wie es umgesetzt ist
--------------------
* Eine Tabelle ``unternehmen``. Weitere Unternehmen legt der Betreiber im
  Adminbereich an, ohne dass dafür programmiert werden muss (Festlegung FB3).
* Jede Datentabelle bekommt eine Spalte ``unternehmen_id`` – rein additiv.
  Vorhandene Zeilen gehören zu Unternehmen 1, also OPA PETERS Eis
  (Festlegung FB1).
* Welches Unternehmen gerade gilt, entscheidet **ausschließlich die Sitzung**
  auf dem Server. Eine Kennung aus der Adresszeile oder aus einem Formular
  wird nie übernommen – sonst könnte man sie einfach umschreiben.

Was hier noch nicht fertig ist
------------------------------
Die Spalte ist überall vorhanden und wird bei jedem Schreibvorgang gesetzt.
Die vorhandenen Abfragen der Altmodule filtern aber noch nicht alle darauf.
``offene_abfragen()`` zählt, wie viele das noch sind; die Zahl steht in der
Projektdokumentation und wird in AP03 bis AP11 abgebaut, wenn die Module
ohnehin angefasst werden. Solange nur ein Unternehmen besteht, kann daraus
nichts austreten; vor dem Anlegen des zweiten Unternehmens muss die Zahl auf
null sein. Davor warnt ``bereit_fuer_zweites()``.
"""

import json
import os
import re
from datetime import datetime

import datenbank as dbk

# Tabellen, die einem Unternehmen gehören. Reihenfolge wie im Datenmodell.
MANDANTEN_TABELLEN = [
    # Sortiment und Bestellwesen
    "products", "categories", "produkt_haendler", "orders", "order_items",
    "cart_drafts", "pdf_files",
    # Zeiterfassung
    "time_entries", "time_export_logs",
    # Inventur
    "inventuren", "inventur_posten", "inventur_meldungen",
    # Cockpit
    "cockpit_item_states", "cockpit_messages", "push_subscriptions",
    # Kalkulation
    "rezepte", "rezept_zutaten",
    # Kundenbestellungen
    "kb_bestellungen", "kb_posten", "kb_dokumente", "kb_geloescht",
]

# Tabellen der Buchhaltungsdatenbank (Bereich am 29.12.2026 entfernt, Datenbestand bleibt)
MANDANTEN_TABELLEN_BUCHHALTUNG = [
    "buchungen", "belege", "zuordnung", "positionen", "positionen_gelesen",
    "konten", "lieferanten", "quellen", "quellen_gesehen", "quellen_versuche",
    "regeln", "gelernt", "importe", "monate", "anforderungen", "uebersprungen",
    "abhol_protokoll", "protokoll",
]

# Unternehmen 1 ist gesetzt: alle Bestandsdaten gehören dorthin (FB1).
STAMM_UNTERNEHMEN = 1

# Ein zweites Unternehmen wird **nicht** allein deshalb freigeschaltet, weil
# der Zähler der offenen Abfragen auf null steht. Es braucht zusätzlich eine
# ausdrückliche Freigabe des Betreibers, gesetzt als Umgebungsvariable auf dem
# Server. Über das Netz ist sie nicht erreichbar – kein Formular und kein
# direkter Aufruf kann sie setzen.
FREIGABE_VARIABLE = "ZWEITES_UNTERNEHMEN_FREIGEGEBEN"
STAMM_NAME = "OPA PETERS Eis"
STAMM_STANDORTE = ["Schwarzenbek", "Büchen"]

_db_pfad = ""
_bh_pfad = ""


def init(db_pfad, bh_pfad=""):
    """Legt die Unternehmenstabelle an und ergänzt die Spalten. Additiv."""
    global _db_pfad, _bh_pfad
    _db_pfad = db_pfad
    _bh_pfad = bh_pfad

    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS unternehmen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    kurz TEXT NOT NULL DEFAULT '',
                    aktiv INTEGER NOT NULL DEFAULT 1,
                    erstellt TEXT NOT NULL,
                    design TEXT NOT NULL DEFAULT '{}',
                    einstellungen TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS unternehmen_standorte (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    standort_id TEXT NOT NULL,
                    UNIQUE(standort_id)
                );
                """
            )
            vorhanden = con.execute("SELECT COUNT(*) FROM unternehmen").fetchone()[0]
            if not vorhanden:
                con.execute(
                    "INSERT INTO unternehmen (id, name, kurz, erstellt) VALUES (?,?,?,?)",
                    (STAMM_UNTERNEHMEN, STAMM_NAME, "eis",
                     datetime.now().isoformat(timespec="seconds")),
                )
        _spalten_ergaenzen(con, MANDANTEN_TABELLEN)
    finally:
        con.close()

    if bh_pfad and os.path.exists(bh_pfad):
        con_bh = dbk.verbinden(bh_pfad)
        try:
            _spalten_ergaenzen(con_bh, MANDANTEN_TABELLEN_BUCHHALTUNG)
        finally:
            con_bh.close()


def _spalten_ergaenzen(con, tabellen):
    """Ergänzt ``unternehmen_id`` dort, wo sie fehlt. Bestand = Unternehmen 1."""
    ergaenzt = []
    with dbk.transaktion(con):
        for tabelle in tabellen:
            if not dbk.hat_tabelle(con, tabelle):
                continue
            if dbk.spalte_ergaenzen(
                con, tabelle, "unternehmen_id",
                f"INTEGER NOT NULL DEFAULT {STAMM_UNTERNEHMEN}",
            ):
                ergaenzt.append(tabelle)
            # Auch bei Tabellen, die die Spalte schon von Anfang an haben (frische Datenbank)
            con.execute(
                f"CREATE INDEX IF NOT EXISTS idx_{tabelle}_unt ON {tabelle}(unternehmen_id)"
            )
    return ergaenzt


def spalten_nachziehen(db_pfad):
    """Ergänzt ``unternehmen_id`` an allen schon vorhandenen Mandantentabellen.

    Läuft beim Start vor den ersten Abfragen, damit auch ein Altbestand die
    Spalte hat, bevor ein Modul danach filtert (AP04). Mehrfach ausführbar.
    """
    con = dbk.verbinden(db_pfad)
    try:
        return _spalten_ergaenzen(con, MANDANTEN_TABELLEN)
    finally:
        con.close()


def db():
    return dbk.verbinden(_db_pfad)


# ---------------------------------------------------------------- Unternehmen

def liste(nur_aktive=True):
    con = db()
    try:
        wo = " WHERE aktiv=1" if nur_aktive else ""
        return [dict(z) for z in con.execute(
            f"SELECT * FROM unternehmen{wo} ORDER BY id"
        )]
    finally:
        con.close()


def eines(unternehmen_id):
    con = db()
    try:
        zeile = con.execute(
            "SELECT * FROM unternehmen WHERE id=?", (unternehmen_id,)
        ).fetchone()
        return dict(zeile) if zeile else None
    finally:
        con.close()


def name_von(unternehmen_id):
    eintrag = eines(unternehmen_id)
    return eintrag["name"] if eintrag else ""


def anlegen(name, kurz="", design=None):
    """Ein weiteres Unternehmen. Startet vollständig leer.

    Vorher wird geprüft, ob die Trennung dafür schon tragfähig ist – siehe
    ``bereit_fuer_zweites``. Sonst stünden die Daten des neuen Unternehmens
    in Abfragen, die noch nicht filtern.
    """
    name = str(name or "").strip()
    if not name:
        raise ValueError("Bitte einen Namen für das Unternehmen angeben.")
    bereit, offen, freigabe = bereit_fuer_zweites()
    if not bereit and len(liste(nur_aktive=False)) >= 1:
        gruende = []
        if offen:
            gruende.append(
                f"{offen} Abfragen in den Altmodulen filtern noch nicht nach "
                "Unternehmen (Arbeit läuft in AP03 bis AP11)"
            )
        gruende.extend(OFFENE_LUECKEN)
        if not freigabe:
            gruende.append(
                "die ausdrückliche Freigabe des Betreibers fehlt "
                f"(Umgebungsvariable {FREIGABE_VARIABLE} auf dem Server)"
            )
        raise ValueError(
            "Ein zweites Unternehmen ist nicht freigeschaltet: "
            + " und ".join(gruende) + "."
        )
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO unternehmen (name, kurz, erstellt, design) VALUES (?,?,?,?)",
                (name[:120], str(kurz or "")[:40],
                 datetime.now().isoformat(timespec="seconds"),
                 json.dumps(design or {})),
            )
            return int(con.execute("SELECT last_insert_rowid()").fetchone()[0])
    finally:
        con.close()


def umbenennen(unternehmen_id, name):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE unternehmen SET name=? WHERE id=?", (str(name)[:120], unternehmen_id)
            )
    finally:
        con.close()


# ---------------------------------------------------------------- Standorte

def standort_zuordnen(standort_id, unternehmen_id):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO unternehmen_standorte (unternehmen_id, standort_id)"
                " VALUES (?,?) ON CONFLICT(standort_id)"
                " DO UPDATE SET unternehmen_id=excluded.unternehmen_id",
                (unternehmen_id, standort_id),
            )
    finally:
        con.close()


def unternehmen_von_standort(standort_id):
    """Zu welchem Unternehmen ein Standort gehört. Vorgabe: das Stammunternehmen."""
    if not standort_id:
        return STAMM_UNTERNEHMEN
    con = db()
    try:
        zeile = con.execute(
            "SELECT unternehmen_id FROM unternehmen_standorte WHERE standort_id=?",
            (standort_id,),
        ).fetchone()
        return int(zeile["unternehmen_id"]) if zeile else STAMM_UNTERNEHMEN
    finally:
        con.close()


def standorte_von(unternehmen_id):
    con = db()
    try:
        return [z["standort_id"] for z in con.execute(
            "SELECT standort_id FROM unternehmen_standorte WHERE unternehmen_id=? ORDER BY standort_id",
            (unternehmen_id,),
        )]
    finally:
        con.close()


def standorte_uebernehmen(standort_ids, unternehmen_id=STAMM_UNTERNEHMEN):
    """Ordnet noch nicht zugeordnete Standorte einem Unternehmen zu.

    Bestehende Zuordnungen bleiben unberührt (Festlegung FB1: „Bestehende
    Standortzuordnungen bleiben erhalten").
    """
    con = db()
    try:
        with dbk.transaktion(con):
            for standort_id in standort_ids:
                con.execute(
                    "INSERT OR IGNORE INTO unternehmen_standorte (unternehmen_id, standort_id)"
                    " VALUES (?,?)",
                    (unternehmen_id, standort_id),
                )
    finally:
        con.close()


# ---------------------------------------------------------------- Geltendes Unternehmen

def aus_sitzung(sitzung, erlaubte=None):
    """Welches Unternehmen für diese Sitzung gilt.

    Allein die Sitzung entscheidet. Wird eine Kennung mitgeschickt, die dort
    nicht hinterlegt ist, gilt sie nicht.
    """
    if not sitzung:
        return None
    kennung = sitzung.get("unternehmen_id")
    if kennung is None and sitzung.get("standort"):
        kennung = unternehmen_von_standort(sitzung["standort"])
    if kennung is None:
        return None
    if erlaubte is not None and kennung not in erlaubte:
        return None
    return int(kennung)


def wechsel_erlaubt(rechte):
    """Nur wer Unternehmen verwalten darf, darf auch wechseln (AP02-4)."""
    return "unternehmen.verwalten" in (rechte or set())


# ---------------------------------------------------------------- Abfragen

def bedingung(tabelle, unternehmen_id, alias=""):
    """Die Einschränkung für eine Abfrage: (SQL-Stück, Werte).

    Immer so verwenden, nie die Kennung in den Text einsetzen.
    """
    if tabelle not in MANDANTEN_TABELLEN and tabelle not in MANDANTEN_TABELLEN_BUCHHALTUNG:
        return "1=1", []
    vorne = f"{alias}." if alias else ""
    return f"{vorne}unternehmen_id = ?", [int(unternehmen_id)]


def gehoert_dazu(con, tabelle, zeilen_id, unternehmen_id, spalte="id"):
    """Prüft, ob eine Zeile wirklich diesem Unternehmen gehört.

    Für jede Stelle, an der eine Kennung aus einer Adresse oder einem Formular
    kommt. Ohne diese Prüfung ließe sich eine fremde Kennung einsetzen.
    """
    if tabelle not in MANDANTEN_TABELLEN and tabelle not in MANDANTEN_TABELLEN_BUCHHALTUNG:
        return True
    zeile = con.execute(
        f"SELECT unternehmen_id FROM {tabelle} WHERE {spalte}=?", (zeilen_id,)
    ).fetchone()
    if not zeile:
        return False
    return int(zeile["unternehmen_id"]) == int(unternehmen_id)


# ---------------------------------------------------------------- Fortschritt messen

_SELECT_MUSTER = re.compile(
    r"(?:SELECT|UPDATE|DELETE\s+FROM)\b[^;\"']*?\b(?:FROM|UPDATE|INTO)\s+([a-z_]+)",
    re.I | re.S,
)


def offene_abfragen(dateien=None):
    """Zählt Abfragen auf Mandantentabellen, die noch nicht filtern.

    Eine Hilfszahl für die Entwicklung, kein Sicherheitsmerkmal: sie zeigt,
    wie weit die Umstellung der Altmodule ist. Gibt
    (Anzahl, Zuordnung Datei -> Anzahl) zurück.
    """
    if dateien is None:
        hier = os.path.dirname(os.path.abspath(__file__))
        dateien = [os.path.join(hier, n) for n in
                   ("app.py", "kundenbestellungen.py")]
    alle = set(MANDANTEN_TABELLEN) | set(MANDANTEN_TABELLEN_BUCHHALTUNG)
    je_datei = {}
    gesamt = 0
    for pfad in dateien:
        if not os.path.exists(pfad):
            continue
        anzahl = 0
        text = open(pfad, encoding="utf-8").read()
        for stueck in re.split(r";|\"\"\"|'''", text):
            for treffer in _SELECT_MUSTER.finditer(stueck):
                tabelle = treffer.group(1).lower()
                if tabelle not in alle:
                    continue
                umfeld = stueck[treffer.start():treffer.start() + 600]
                if "unternehmen_id" in umfeld:
                    continue
                anzahl += 1
        if anzahl:
            je_datei[os.path.basename(pfad)] = anzahl
            gesamt += anzahl
    return gesamt, je_datei


# Bekannte Lücken der Unternehmenstrennung, die der Abfragen-Zähler nicht sieht. Solange hier etwas steht, bleibt ein weiteres
# Unternehmen gesperrt. (Bis 29.12.2026 hielten die Abfragen der Buchhaltung den Zähler über null; mit deren Entfernung fiele diese Bremse sonst weg.)
OFFENE_LUECKEN = [
    "der von Hand gestartete Bestellabgleich ist nicht an OPA PETERS Eis gebunden",
]


def freigabe_erteilt():
    """Hat der Betreiber die Freischaltung ausdrücklich erteilt?

    Nur über die Umgebungsvariable auf dem Server. Absichtlich nicht über die
    Oberfläche: eine Einstellung, die sich anklicken lässt, lässt sich auch
    versehentlich oder über einen manipulierten Aufruf setzen.
    """
    wert = os.environ.get(FREIGABE_VARIABLE, "").strip().lower()
    return wert in ("1", "ja", "yes", "true", "freigegeben")


def bereit_fuer_zweites():
    """Darf ein zweites Unternehmen angelegt werden?

    Drei Bedingungen, alle nötig:

    1. Keine Abfrage filtert mehr ohne Unternehmensbezug (Zähler auf null).
    2. Keine bekannte Lücke ist offen (``OFFENE_LUECKEN``).
    3. Der Betreiber hat ausdrücklich freigegeben.

    Der Zähler allein genügt nicht: er ist eine Hilfszahl aus einer
    Textsuche im Programm, kein Sicherheitsnachweis. Vor der Freigabe müssen
    unternehmensübergreifende Zugriffstests bestanden sein.

    Gibt (bereit, offene_anzahl, freigabe) zurück.
    """
    offen, _ = offene_abfragen()
    freigabe = freigabe_erteilt()
    return (offen == 0 and not OFFENE_LUECKEN and freigabe), offen, freigabe
