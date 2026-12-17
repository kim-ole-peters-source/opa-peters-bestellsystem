"""Stichtagsregel für historische, nicht zugeordnete Eingangs-Auftragsmails.

Nur OPA PETERS Eis (Stammunternehmen 1). Keine Kundenaufträge, keine
zugeordneten/ausgehenden Nachrichten und keine Buchhaltungsbelege ändern.
"""
from datetime import date

UNTERNEHMEN = 1
STICHTAG = "2026-12-01"


def ist_alt(unternehmen_id, bereich, richtung, datum):
    if unternehmen_id != UNTERNEHMEN or bereich != "auftrag" or richtung != "ein":
        return False
    try:
        return date.fromisoformat(datum[:10]) < date.fromisoformat(STICHTAG)
    except (TypeError, ValueError):
        return False  # Unbekannte Datumswerte nicht versehentlich löschen.


# Nur ein eindeutig altes, unzugeordnetes, eingegangenes Auftrags-Mail.
ALT_SQL = (
    "unternehmen_id=? AND bereich='auftrag' AND richtung='ein' "
    "AND bestellung_id IS NULL AND date(datum) < ?"
)
ALT_PARAMS = (UNTERNEHMEN, STICHTAG)

# NULL/ungültige Datumsangaben bleiben sichtbar (SQL dreiwertige Logik).
SICHTBAR_SQL = (
    "NOT (unternehmen_id=? AND bereich='auftrag' AND richtung='ein' "
    "AND bestellung_id IS NULL AND COALESCE(date(datum) < ?, 0))"
)


def anzahl(con):
    return con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE " + ALT_SQL, ALT_PARAMS).fetchone()[0]


def entfernen(con):
    """Nur innerhalb einer vom Aufrufer abgesicherten Schreibtransaktion.

    Anhangsverweise der betroffenen Mail entfernen; gemeinsam genutzte
    Dokumentdateien/Belege in doc_ablage bleiben bewusst bestehen.
    """
    con.execute(
        "DELETE FROM mail_anhaenge WHERE nachricht_id IN "
        "(SELECT id FROM mail_nachrichten WHERE " + ALT_SQL + ")",
        ALT_PARAMS,
    )
    return con.execute("DELETE FROM mail_nachrichten WHERE " + ALT_SQL, ALT_PARAMS).rowcount
