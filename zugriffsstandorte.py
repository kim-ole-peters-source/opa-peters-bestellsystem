"""AP13: Standortzuordnung persönlicher Konten (Datensatzrechte).

Bisher kannte ein Verwaltungskonto nur eine Rolle (z. B. Standortleitung), aber keinen Standort.
Diese Datei ergänzt – nur hinzufügend – die Zuordnung eines Kontos zu einem oder mehreren Standorten.

Regeln (bewusst sicher voreingestellt):
- Konten mit der Rolle **Standortleitung** und **ohne** Standortzuordnung sehen **keine** standortbezogenen Datensätze.
- Konten mit Zuordnung (egal welche Rolle) sehen standortbezogene Datensätze nur ihrer Standorte.
- Geschäftsführung und Verwaltung ohne Zuordnung sind nicht eingeschränkt; Produktion und alle übrigen Rollen ohne Zuordnung ebenfalls nicht.
- Datensätze ohne Standort sind für eingeschränkte Konten nicht sichtbar.

Das Ergebnis wird als Markierungen in die Rechtemenge der Sitzung gelegt (``standort:beschraenkt`` und ``standort:<id>``),
damit Suche, Meldungen und Detailseiten dieselbe Auskunft verwenden.
"""
import datenbank as dbk

_db = None
BESCHRAENKT = "standort:beschraenkt"
ROLLEN_STANDARDMAESSIG_EINGESCHRAENKT = {"standortleitung"}


def init(db_pfad):
    global _db
    _db = db_pfad
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            con.execute("""CREATE TABLE IF NOT EXISTS sich_benutzer_standorte (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                benutzer_id INTEGER NOT NULL,
                unternehmen_id INTEGER NOT NULL,
                standort_id TEXT NOT NULL,
                UNIQUE(benutzer_id, unternehmen_id, standort_id))""")
    finally:
        con.close()


def von(benutzer_id, unternehmen_id):
    con = dbk.verbinden(_db)
    try:
        return sorted(r[0] for r in con.execute("SELECT standort_id FROM sich_benutzer_standorte WHERE benutzer_id=? AND unternehmen_id=?", (benutzer_id, unternehmen_id)))
    finally:
        con.close()


def setzen(benutzer_id, unternehmen_id, standorte, erlaubt=None):
    """Ersetzt die Zuordnung. ``erlaubt``: Liste zulässiger Standort-IDs des Unternehmens (Fremdes wird abgewiesen)."""
    wahl = sorted({str(s).strip() for s in standorte if str(s).strip()})
    if erlaubt is not None:
        fremd = [s for s in wahl if s not in set(erlaubt)]
        if fremd:
            raise ValueError("Unbekannter Standort für dieses Unternehmen.")
    con = dbk.verbinden(_db)
    try:
        with dbk.transaktion(con):
            con.execute("DELETE FROM sich_benutzer_standorte WHERE benutzer_id=? AND unternehmen_id=?", (benutzer_id, unternehmen_id))
            for s in wahl:
                con.execute("INSERT INTO sich_benutzer_standorte (benutzer_id, unternehmen_id, standort_id) VALUES (?,?,?)", (benutzer_id, unternehmen_id, s))
    finally:
        con.close()
    return wahl


def markierungen(benutzer_id, unternehmen_id, rolle):
    """Zusätzliche Einträge für die Rechtemenge der Sitzung. Leer = nicht eingeschränkt."""
    if not benutzer_id:
        return set()
    zugeordnet = von(benutzer_id, unternehmen_id)
    if zugeordnet:
        return {BESCHRAENKT} | {f"standort:{s}" for s in zugeordnet}
    if rolle in ROLLEN_STANDARDMAESSIG_EINGESCHRAENKT:
        return {BESCHRAENKT}
    return set()


def erlaubte(rechte):
    """None = nicht eingeschränkt, sonst die Menge erlaubter Standort-IDs (kann leer sein)."""
    if BESCHRAENKT not in rechte:
        return None
    return {r[len("standort:"):] for r in rechte if r.startswith("standort:") and r != BESCHRAENKT}


def standort_ok(rechte, standort):
    """Darf ein Datensatz mit diesem Standort gezeigt werden? Datensätze ohne Standort nur für nicht eingeschränkte Konten."""
    erlaubt = erlaubte(rechte)
    if erlaubt is None:
        return True
    return bool(standort) and str(standort) in erlaubt


# ------------------------------------------------------------------ Detailseiten (direkte Links)
# Adresse -> (Art des Datensatzes, Name des Adressparameters). Für eingeschränkte Konten wird vor dem Öffnen geprüft,
# ob der Datensatz zu einem erlaubten Standort gehört (Suchtreffer sind nur ein Weg dorthin; Links lassen sich auch tippen).
DETAILSEITEN = {
    "/admin/kundenbestellung": ("kb", "id"),
    "/admin/auftrag": ("kb", "id"),
    "/admin/produktion/auftrag": ("kb", "id"),
    "/admin/produktion/aufgabe": ("prod", "id"),
    "/admin/personal/zeit": ("zeit", "id"),
    "/admin/personal/person": ("pers", "id"),
}
_ABFRAGEN = {
    "kb": "SELECT standort FROM kb_bestellungen WHERE unternehmen_id=? AND id=?",
    "prod": "SELECT standort FROM prod_aufgaben WHERE unternehmen_id=? AND id=?",
    "zeit": "SELECT location_id FROM time_entries WHERE unternehmen_id=? AND id=?",
}


def detail_erlaubt(rechte, unternehmen_id, pfad, query):
    """True, wenn das Konto diese Detailseite öffnen darf. Nicht eingeschränkte Konten: immer True."""
    erlaubt = erlaubte(rechte)
    if erlaubt is None or pfad not in DETAILSEITEN:
        return True
    art, parameter = DETAILSEITEN[pfad]
    wert = ((query.get(parameter) or [""])[0] if isinstance(query.get(parameter), list) else str(query.get(parameter) or "")).strip()
    if not wert:
        return True  # keine Auswahl: die Seite zeigt nur ihre eigene (gefilterte) Übersicht
    con = dbk.verbinden(_db)
    try:
        if art == "pers":
            orte = [r[0] for r in con.execute("SELECT standort_id FROM pers_standorte WHERE mitarbeiter_id=?", (wert,))]
        else:
            if not wert.isdigit():
                return False
            zeile = con.execute(_ABFRAGEN[art], (unternehmen_id, int(wert))).fetchone()
            orte = [zeile[0]] if zeile else []
        return any(o and str(o) in erlaubt for o in orte)
    finally:
        con.close()


# ---------------------------------------------------------------- AP13: Rechte für ältere Verwaltungsseiten
# Diese Seiten stammen aus der Zeit vor der Rechteverwaltung (AP02) und prüften nur „angemeldet“.
# Sie stehen hier an einer zentralen Stelle (Präfix -> verlangte Rechte) und werden für Aufruf UND Aktion geprüft.
ALTSEITEN_RECHTE = (
    ("/admin/backup", ["sicherung.verwalten"]),            # lädt die komplette Datensicherung herunter
    ("/admin/settings", ["einstellungen.verwalten"]),      # Mailadressen, Tagesmail, WhatsApp
    ("/admin/cockpit-content", ["einstellungen.verwalten"]),
    ("/admin/push/test", ["einstellungen.verwalten"]),
    ("/admin/locations", ["einstellungen.verwalten"]),
    ("/admin/location/", ["einstellungen.verwalten"]),
    ("/admin/aufgaben", ["einstellungen.verwalten"]),      # Tagesaufgaben der Standorte
    ("/admin/unternehmen", ["einstellungen.verwalten"]),
    ("/admin/protokoll", ["benutzer.verwalten"]),          # Änderungsprotokoll: wer hat was geändert
    ("/admin/messages", ["bestellungen.verwalten"]),       # Nachrichten an die Standorte
    ("/admin/visibility", ["sortiment.verwalten"]),
    ("/admin/inventur/", ["inventur.verwalten"]),
    ("/admin/kalkulation/", ["kalkulation.verwalten"]),
)


def altseiten_recht(path):
    """Verlangte Rechte einer älteren Seite oder []. Eine bereits genauere Prüfung (Personal, Buchhaltung ...) hat Vorrang und steht vorher."""
    for vorsilbe, rechte in ALTSEITEN_RECHTE:
        if path == vorsilbe.rstrip("/") or path.startswith(vorsilbe):
            return list(rechte)
    return []
