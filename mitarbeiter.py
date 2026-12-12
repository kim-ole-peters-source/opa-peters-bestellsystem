"""Gemeinsame Grundlage für alle Personen im Betrieb (AP05-Nachbesserung, genutzt von AP07/AP11 und später).

Jede Person bekommt EINE dauerhafte Kennung (``id``), eindeutig je Unternehmen. Namen sind nur Beschriftungen
und dürfen sich ändern. Alles, was sich auf eine Person bezieht (PIN, Bestellungen, Arbeitszeiten, Aufgaben,
spätere Aktionen), hängt an dieser Kennung – nicht am Namen.

Es gibt KEINE zweite Mitarbeiterverwaltung: die Personenliste bleibt ``time_employees`` in den Einstellungen
(Seite Team › Personen). Dieses Modul ergänzt sie nur um die Kennung und um die Umstellung der Verweise.
"""
import uuid

from datenbank import verbinden, transaktion, spalte_ergaenzen

H = {}


def init(helfer):
    H.update(helfer)


def neue_id():
    return "m" + uuid.uuid4().hex[:12]


def _roh_liste(einstellungen):
    """Die gespeicherte Liste, Einträge als Wörterbuch (alte Textformate werden gewandelt)."""
    liste = []
    for e in einstellungen.get("time_employees") or []:
        liste.append(dict(e) if isinstance(e, dict) else {"name": str(e or "").strip(), "active": True})
    return liste


def personen(nur_aktive=False):
    """[{id, name, active, unternehmen_id, ...}] des aktuellen Unternehmens."""
    uid = H["unternehmen"]()
    ergebnis = []
    for e in _roh_liste(H["load_settings"]()):
        if not e.get("name") or not e.get("id"):
            continue
        if int(e.get("unternehmen_id") or 1) != uid:
            continue
        if nur_aktive and not e.get("active", True):
            continue
        ergebnis.append(e)
    return ergebnis


def nach_id(mitarbeiter_id):
    for e in personen():
        if e["id"] == mitarbeiter_id:
            return e
    return None


def id_zu_name(name):
    """Kennung der Person mit diesem Namen (Groß-/Kleinschreibung egal) oder None."""
    schluessel = H["normalize_text_key"](name)
    for e in personen():
        if H["normalize_text_key"](e["name"]) == schluessel:
            return e["id"]
    return None


def ids_vergeben(db_pfad):
    """Beim Start (beliebig oft ausführbar): jede Person bekommt eine Kennung, vorhandene PINs und
    Verweise werden von Namen auf Kennungen umgestellt. Löscht nichts. -> Anzahl Änderungen."""
    einst = H["load_settings"]()
    liste = _roh_liste(einst)
    geaendert = 0
    for e in liste:
        if not e.get("id"):
            e["id"] = neue_id()
            geaendert += 1
        if not e.get("unternehmen_id"):
            e["unternehmen_id"] = H["unternehmen"]()
            geaendert += 1
    namen_zu_id = {H["normalize_text_key"](e["name"]): e["id"] for e in liste if e.get("name")}
    pins = dict(einst.get("mitarbeiter_pins") or {})
    neue_pins = {}
    for schluessel, eintrag in pins.items():
        ziel = schluessel if schluessel in {e["id"] for e in liste} else namen_zu_id.get(schluessel)
        if ziel and ziel not in neue_pins:
            neue_pins[ziel] = eintrag
            if ziel != schluessel:
                geaendert += 1
        else:
            neue_pins[schluessel] = eintrag          # nichts geht verloren (z. B. Person inzwischen gelöscht)
    if geaendert:
        einst["time_employees"] = liste
        einst["mitarbeiter_pins"] = neue_pins
        H["save_settings"](einst)
    con = verbinden(db_pfad)
    try:
        with transaktion(con):
            for tabelle in ("time_entries", "orders"):
                spalte_ergaenzen(con, tabelle, "mitarbeiter_id", "TEXT")
            for tabelle, feld in (("time_entries", "employee_name"), ("orders", "ordered_by")):
                for z in con.execute(f"SELECT DISTINCT {feld} AS n FROM {tabelle} WHERE mitarbeiter_id IS NULL AND {feld} IS NOT NULL").fetchall():
                    mid = namen_zu_id.get(H["normalize_text_key"](z["n"]))
                    if mid:
                        con.execute(f"UPDATE {tabelle} SET mitarbeiter_id=? WHERE mitarbeiter_id IS NULL AND {feld}=?", (mid, z["n"]))
            con.execute("CREATE INDEX IF NOT EXISTS idx_time_entries_mitarbeiter ON time_entries(mitarbeiter_id)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_orders_mitarbeiter ON orders(mitarbeiter_id)")
    finally:
        con.close()
    return geaendert


def umbenennungen_nachziehen(db_pfad, vorher, nachher, wer="System"):
    """Wurde eine Person umbenannt (gleiche Kennung, neuer Name), ziehen Arbeitszeiten und Aufgabenstatistik
    den neuen Namen nach, damit Stundenlohn, Soll-Stunden und Zählungen zusammenbleiben.
    Bestellungen behalten den damaligen Namen (Verlauf), hängen aber über die Kennung an der Person.
    ``vorher``/``nachher``: Listen von Wörterbüchern mit ``id`` und ``name``. -> Anzahl umbenannter Personen."""
    alt = {e["id"]: e["name"] for e in vorher if e.get("id")}
    anzahl = 0
    umbenannt = []
    con = verbinden(db_pfad)
    try:
        with transaktion(con):
            for e in nachher:
                alter = alt.get(e.get("id"))
                if alter and alter != e["name"]:
                    con.execute("UPDATE time_entries SET employee_name=? WHERE mitarbeiter_id=? OR (mitarbeiter_id IS NULL AND employee_name=?)",
                                (e["name"], e["id"], alter))
                    con.execute("UPDATE cockpit_item_states SET completed_by=? WHERE completed_by=? AND unternehmen_id=?",
                                (e["name"], alter, H["unternehmen"]()))
                    con.execute("UPDATE time_entries SET mitarbeiter_id=? WHERE mitarbeiter_id IS NULL AND employee_name=?", (e["id"], e["name"]))
                    umbenannt.append((e["id"], alter, e["name"]))
                    anzahl += 1
    finally:
        con.close()
    for mid_, alter, neu in umbenannt:       # erst nach der Transaktion (das Protokoll nutzt eine eigene Verbindung)
        H["sich"].protokollieren(wer, "Personen", mid_, "Person umbenannt", vorher=alter, nachher=neu,
                                 unternehmen_id=H["unternehmen"](), quelle="AP05")
    return anzahl
