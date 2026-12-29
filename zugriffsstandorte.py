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
    "/admin/kundenbestellung/druck": ("kb", "id"),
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
    ("/admin/settings", ["einstellungen.verwalten"]),
    ("/admin/mailkonten", ["einstellungen.verwalten"]),    # welches Mailkonto wofür (keine Zugangsdaten)
    ("/admin/system", ["einstellungen.verwalten"]),        # AP13: Version / Aktualisierungswunsch der Entwicklungsinstanz      # Mailadressen, Tagesmail, WhatsApp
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


# ---------------------------------------------------------------- AP13: Standortfilter für Listen, Kennzahlen, Exporte
# Zentral an der Datenbankverbindung: Für eingeschränkte Konten werden alle LESENDEN Abfragen (SELECT/WITH) dieser Anfrage so
# umgeschrieben, dass die Tabellen nur Zeilen erlaubter Standorte liefern. Dadurch gilt der Filter für Listen, Kalender, Kennzahlen,
# Exporte und Schnittstellen gleichermaßen – auch für Abfragen, die später dazukommen. Datensätze ohne Standort sind unsichtbar.
# Hintergrundläufe (Mail, Index, Meldungen) und Systemabgleiche laufen ohne Kontext und sehen alles.
import contextlib
import re
import threading

_kontext = threading.local()


def kontext_setzen(rechte):
    """Je Anfrage am Anfang aufrufen. ``rechte`` None/leer -> kein Filter."""
    _kontext.erlaubt = erlaubte(rechte) if rechte else None


def kontext_loeschen():
    _kontext.erlaubt = None


def eingeschraenkt():
    """Arbeitet gerade ein Konto, das nur bestimmte Standorte sehen darf?"""
    return getattr(_kontext, "erlaubt", None) is not None


@contextlib.contextmanager
def ohne_filter():
    """Für Systemabgleiche innerhalb einer Anfrage (z. B. „Meldungen jetzt aktualisieren“): sie müssen alles sehen, sonst würden
    sie Einträge anderer Standorte fälschlich als erledigt behandeln. Die ANZEIGE danach bleibt gefiltert."""
    alt = getattr(_kontext, "erlaubt", None)
    _kontext.erlaubt = None
    try:
        yield
    finally:
        _kontext.erlaubt = alt


def _lit(orte):
    return ",".join("'" + str(o).replace("'", "''") + "'" for o in sorted(orte)) or "NULL"


def _bedingungen(o):
    kb = f"(SELECT id FROM kb_bestellungen WHERE standort IN ({o}))"
    pers = f"(SELECT mitarbeiter_id FROM pers_standorte WHERE standort_id IN ({o}))"
    return {
        "kb_bestellungen": f"standort IN ({o})", "shop_bestellungen": f"standort IN ({o})", "prod_aufgaben": f"standort IN ({o})",
        "zeit_ereignisse": f"standort IN ({o})", "time_entries": f"location_id IN ({o})", "orders": f"location IN ({o})",
        "order_items": f"order_id IN (SELECT id FROM orders WHERE location IN ({o}))",
        "kb_posten": f"bestellung_id IN {kb}", "kb_dokumente": f"bestellung_id IN {kb}", "kb_verlauf": f"bestellung_id IN {kb}",
        "kb_aenderungswuensche": f"bestellung_id IN {kb}", "mail_nachrichten": f"bestellung_id IN {kb}",
        "shop_reservierungen": f"bestellung_id IN (SELECT id FROM shop_bestellungen WHERE standort IN ({o}))",
        "pers_standorte": f"standort_id IN ({o})",
        **{t: f"mitarbeiter_id IN {pers}" for t in ("pers_stamm", "pers_verguetung", "pers_log", "pers_abwesenheit", "pers_urlaub_jahr",
                                                    "pers_urlaub_anpassung", "pers_konto_buchung", "pers_konto_monat")},
    }


_SCHLUESSELWOERTER = {"WHERE", "ON", "ORDER", "GROUP", "LEFT", "RIGHT", "INNER", "OUTER", "CROSS", "JOIN", "LIMIT", "UNION", "HAVING", "USING",
                      "SET", "AND", "OR", "EXCEPT", "INTERSECT", "NATURAL", "WINDOW", "FOR"}
_MUSTER = None


def umschreiben(sql):
    """Der Lese-Filter der Datenbankverbindung (datenbank.LESE_FILTER)."""
    global _MUSTER
    erlaubt = getattr(_kontext, "erlaubt", None)
    if erlaubt is None:
        return sql
    kopf = sql.lstrip()[:6].upper()
    if not (kopf.startswith("SELECT") or kopf.startswith("WITH")):
        return sql
    bed = _bedingungen(_lit(erlaubt))
    if _MUSTER is None:
        _MUSTER = re.compile(r"\b(FROM|JOIN)(\s+)(" + "|".join(sorted(bed.keys() | set(_bedingungen("''").keys()))) + r")\b(?:(\s+AS)?\s+([A-Za-z_]\w*))?", re.I)

    def ersetze(m):
        tabelle = m.group(3).lower()
        alias = m.group(5)
        rest = ""
        if alias and alias.upper() in _SCHLUESSELWOERTER:
            rest, alias = " " + alias, None       # das Wort gehört schon zur nächsten Klausel
        name = alias or m.group(3)
        return f"{m.group(1)}{m.group(2)}(SELECT * FROM {m.group(3)} WHERE {bed[tabelle]}) AS {name}{rest}"
    return _MUSTER.sub(ersetze, sql)


_SCHREIB = re.compile(r"^\s*(UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+(\w+)", re.I)
_INSERT = re.compile(r"^\s*(?:INSERT|REPLACE)(?:\s+OR\s+\w+)?\s+INTO\s+(\w+)", re.I)


def _auf_ebene_0(sql, wort, ab=0):
    """Position des ersten Schlüsselworts außerhalb von Klammern und Texten (oder -1)."""
    tiefe, i, n = 0, ab, len(sql)
    muster = re.compile(wort + r"\b", re.I)
    while i < n:
        c = sql[i]
        if c == "'":
            i = sql.find("'", i + 1)
            if i < 0:
                return -1
        elif c == "(":
            tiefe += 1
        elif c == ")":
            tiefe -= 1
        elif tiefe == 0 and (i == 0 or not (sql[i - 1].isalnum() or sql[i - 1] == "_")) and muster.match(sql, i):
            return i
        i += 1
    return -1


def schreibend_umschreiben(sql):
    """UPDATE/DELETE eines eingeschränkten Kontos wirken nur auf Datensätze erlaubter Standorte."""
    erlaubt = getattr(_kontext, "erlaubt", None)
    if erlaubt is None:
        return sql
    m = _SCHREIB.match(sql)
    if not m:
        return sql
    bed = _bedingungen(_lit(erlaubt))
    tabelle = m.group(2).lower()
    if tabelle not in bed:
        return sql
    kopf, rest = sql[:m.end()], sql[m.end():]
    ende = len(rest)
    for wort in (r"ORDER\s+BY", r"LIMIT", r"RETURNING"):
        p = _auf_ebene_0(rest, wort)
        if p >= 0:
            ende = min(ende, p)
    haupt, schwanz = rest[:ende], rest[ende:]
    w = _auf_ebene_0(haupt, "WHERE")
    zusatz = f"rowid IN (SELECT rowid FROM {m.group(2)} WHERE {bed[tabelle]})"
    if w >= 0:
        haupt = haupt[:w] + "WHERE (" + haupt[w + 5:] + ") AND " + zusatz + " "
    else:
        haupt = haupt + " WHERE " + zusatz + " "
    return kopf + haupt + schwanz


def insert_pruefung(sql):
    erlaubt = getattr(_kontext, "erlaubt", None)
    if erlaubt is None:
        return None
    m = _INSERT.match(sql)
    if not m:
        return None
    bed = _bedingungen(_lit(erlaubt))
    t = m.group(1).lower()
    return (m.group(1), bed[t]) if t in bed else None


def init_filter():
    dbk.LESE_FILTER = umschreiben
    dbk.SCHREIB_FILTER = schreibend_umschreiben
    dbk.SCHREIB_PRUEFUNG = insert_pruefung


def link_erlaubt(rechte, unternehmen_id, link):
    """Meldungen: Ein eingeschränktes Konto sieht nur Meldungen, deren Ziel (Detailseite) zu einem erlaubten Standort gehört."""
    if erlaubte(rechte) is None:
        return True
    from urllib.parse import urlsplit, parse_qs
    t = urlsplit(link or "")
    if t.path not in DETAILSEITEN:
        return False
    return detail_erlaubt(rechte, unternehmen_id, t.path, parse_qs(t.query))
