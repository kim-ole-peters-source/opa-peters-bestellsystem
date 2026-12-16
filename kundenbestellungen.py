#!/usr/bin/env python3
"""Externe Kundenbestellungen aus dem Webshop opapeters.de.

Dieses Modul haelt die Bestellungen der Kundschaft voellig getrennt von den
internen Standortbestellungen. Es legt eigene Tabellen an und fasst die
bestehende Logik nicht an.

Aufbau:
  kb_bestellungen   - eine Zeile je Kundenbestellung
  kb_posten         - die bestellten Artikel
  kb_dokumente      - Bestaetigung, Produktionsauftrag und weitere Dateien
"""

import os
import json
import hmac
import hashlib
import sqlite3
import datenbank as dbk
from datetime import datetime, date, timedelta
from urllib.parse import parse_qs, quote_plus, urlencode

DB_PATH = None

# AP07: Haken, die auftraege.py setzt (kein zweiter Auftragsbestand, nur Erweiterung dieses Moduls)
UNTERNEHMEN = lambda: 1    # AP07: wird von auftraege.init auf das Unternehmen der Anfrage gesetzt (Mandantentrennung)
NACH_COMMIT = None     # AP08: Funktion(bestell_id), NACH dem Speichern/Löschen (Abgleich sofort versuchen)
NACH_LOESCHEN = None   # AP08: Funktion(cur, bestell_id), im selben Schreibvorgang; merkt Folgearbeiten vor
SCHUTZ_PRUEFEN = None      # (cursor, bestell_id) -> True, wenn der Auftrag in der Verwaltung geändert wurde und nicht überschrieben werden darf
NACH_SPEICHERN = None      # (cursor, bestell_id, daten, neu) – ergänzt Standort, Rückgabe usw. in derselben Transaktion

# Eine Bestellung ist entweder offen oder erledigt. Mehr braucht es nicht.
STATUS_FOLGE = [
    ("offen", "Offen"),
    ("erledigt", "Erledigt"),
]
STATUS_NAMEN = dict(STATUS_FOLGE)
OFFENE_STATUS = ("offen",)

# Fruehere Zwischenstaende auf die beiden Zustaende abbilden.
ALTE_STATUS = {
    "neu": "offen",
    "gesehen": "offen",
    "produktion": "offen",
    "bereit": "offen",
    "abgeholt": "erledigt",
    "storniert": "erledigt",
}

# Woher ein Auftrag kommt. Der erste Eintrag ist der Standard.
QUELLEN = [
    ("webshop", "Shop", "Bestellung"),
    ("reservierung", "Vitrine", "Reservierung"),
    ("eistonne", "Eistonne", "Anfrage"),
]
QUELLEN_NAMEN = {schluessel: kurz for schluessel, kurz, _ in QUELLEN}
QUELLEN_ART = {schluessel: art for schluessel, _, art in QUELLEN}


def _u():
    try:
        return int(UNTERNEHMEN())
    except Exception:
        return 1


def quelle_name(quelle):
    return QUELLEN_NAMEN.get(quelle, (quelle or "Shop").capitalize())


def quelle_art(quelle):
    """Wie der Vorgang heisst: Bestellung, Reservierung oder Anfrage."""
    return QUELLEN_ART.get(quelle, "Bestellung")


def init(db_pfad):
    """Legt die Tabellen an. Mehrfaches Aufrufen ist unschaedlich."""
    global DB_PATH
    DB_PATH = db_pfad
    con = _db()
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_bestellungen (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quelle TEXT NOT NULL DEFAULT 'webshop',
            fremd_id TEXT NOT NULL,
            bestellnummer TEXT NOT NULL,
            bestellt_am TEXT,
            eingegangen_am TEXT NOT NULL,
            kunde_name TEXT,
            kunde_email TEXT,
            kunde_telefon TEXT,
            kunde_adresse TEXT,
            abholdatum TEXT,
            abholzeit TEXT,
            summe REAL NOT NULL DEFAULT 0,
            waehrung TEXT NOT NULL DEFAULT 'EUR',
            zahlart TEXT,
            zahlstatus TEXT,
            status TEXT NOT NULL DEFAULT 'offen',
            kundennotiz TEXT,
            interne_notiz TEXT,
            rohdaten TEXT,
            geaendert_am TEXT,
            UNIQUE(quelle, fremd_id)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_posten (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bestellung_id INTEGER NOT NULL,
            produkt TEXT NOT NULL,
            variante TEXT,
            menge REAL NOT NULL DEFAULT 1,
            einzelpreis REAL NOT NULL DEFAULT 0,
            gesamtpreis REAL NOT NULL DEFAULT 0,
            hinweis TEXT,
            FOREIGN KEY(bestellung_id) REFERENCES kb_bestellungen(id)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_dokumente (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bestellung_id INTEGER NOT NULL,
            art TEXT NOT NULL,
            titel TEXT NOT NULL,
            dateiname TEXT NOT NULL,
            erstellt_am TEXT NOT NULL,
            FOREIGN KEY(bestellung_id) REFERENCES kb_bestellungen(id)
        )
        """
    )
    # Merkzettel fuer Geloeschtes. Ohne ihn wuerde die Webseite einen
    # geloeschten Vorgang beim naechsten Nachfassen wieder einliefern.
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_geloescht (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quelle TEXT NOT NULL,
            fremd_id TEXT NOT NULL,
            bestellnummer TEXT,
            kunde_name TEXT,
            geloescht_am TEXT NOT NULL,
            UNIQUE(quelle, fremd_id)
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS kb_abholdatum ON kb_bestellungen(abholdatum)")
    cur.execute("CREATE INDEX IF NOT EXISTS kb_status ON kb_bestellungen(status)")

    # Frueher gab es mehr Zwischenstaende. Vorhandene Eintraege nachziehen.
    for alt, neu in ALTE_STATUS.items():
        cur.execute("UPDATE kb_bestellungen SET status=? WHERE status=?", (neu, alt))

    con.commit()
    con.close()


def _db():
    con = sqlite3.connect(DB_PATH, timeout=15, factory=dbk.FilterVerbindung)      # AP13: Standortfilter für eingeschränkte Konten
    con.row_factory = sqlite3.Row
    return con


def geheimnis():
    """Gemeinsamer Schluessel mit der Webseite."""
    return os.environ.get("WEBSHOP_SECRET", "")


def signatur_pruefen(rohdaten, mitgeschickt):
    """Vergleicht die Signatur zeitkonstant. Ohne Schluessel wird abgelehnt."""
    schluessel = geheimnis()
    if not schluessel or not mitgeschickt:
        return False
    erwartet = hmac.new(schluessel.encode("utf-8"), rohdaten, hashlib.sha256).hexdigest()
    return hmac.compare_digest(erwartet, str(mitgeschickt).strip())


def _zahl(wert, standard=0.0):
    try:
        return float(str(wert).replace(",", ".").strip())
    except Exception:
        return standard


def _text(wert):
    if wert is None:
        return ""
    return str(wert).strip()


def _iso_datum(wert):
    """Nimmt gaengige Schreibweisen an und gibt JJJJ-MM-TT zurueck."""
    roh = _text(wert)
    if not roh:
        return ""
    roh = roh.replace("/", "-").replace(".", "-")
    teile = roh.split("T")[0].split(" ")[0].split("-")
    try:
        if len(teile) == 3 and len(teile[0]) == 4:
            return date(int(teile[0]), int(teile[1]), int(teile[2])).isoformat()
        if len(teile) == 3:
            return date(int(teile[2]), int(teile[1]), int(teile[0])).isoformat()
    except Exception:
        return ""
    return ""


def aufnehmen(daten):
    """Speichert eine Bestellung. Eine bereits bekannte wird aktualisiert.

    Rueckgabe: (erfolg, meldung, id)
    """
    fremd_id = _text(daten.get("fremd_id") or daten.get("bestellnummer"))
    if not fremd_id:
        return False, "Es fehlt die Bestellnummer.", None

    posten = daten.get("posten") or []
    if not isinstance(posten, list):
        return False, "Die Positionen haben ein unerwartetes Format.", None

    quelle = _text(daten.get("quelle")) or "webshop"
    jetzt = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Wurde der Vorgang hier bewusst geloescht, kommt er nicht wieder.
    con = _db()
    weg = con.execute(
        "SELECT geloescht_am FROM kb_geloescht WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, _u())
    ).fetchone()
    con.close()
    if weg:
        return True, "Vorgang wurde hier geloescht und wird nicht erneut aufgenommen.", None

    werte = {
        "quelle": quelle,
        "fremd_id": fremd_id,
        "bestellnummer": _text(daten.get("bestellnummer")) or fremd_id,
        "bestellt_am": _text(daten.get("bestellt_am")),
        "kunde_name": _text(daten.get("kunde_name")),
        "kunde_email": _text(daten.get("kunde_email")),
        "kunde_telefon": _text(daten.get("kunde_telefon")),
        "kunde_adresse": _text(daten.get("kunde_adresse")),
        "abholdatum": _iso_datum(daten.get("abholdatum")),
        "abholzeit": _text(daten.get("abholzeit")),
        "summe": _zahl(daten.get("summe")),
        "waehrung": _text(daten.get("waehrung")) or "EUR",
        "zahlart": _text(daten.get("zahlart")),
        "zahlstatus": _text(daten.get("zahlstatus")),
        "kundennotiz": _text(daten.get("kundennotiz")),
        "rohdaten": json.dumps(daten, ensure_ascii=False),
        "geaendert_am": jetzt,
    }

    con = _db()
    cur = con.cursor()
    vorhanden = cur.execute(
        "SELECT id FROM kb_bestellungen WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, _u())
    ).fetchone()

    if vorhanden and SCHUTZ_PRUEFEN and SCHUTZ_PRUEFEN(cur, vorhanden["id"]):
        con.close()
        return True, "Auftrag wurde in der Verwaltung geändert und bleibt unverändert.", vorhanden["id"]

    if vorhanden:
        bestell_id = vorhanden["id"]
        spalten = ", ".join(f"{name}=?" for name in werte if name not in ("quelle", "fremd_id"))
        argumente = [werte[name] for name in werte if name not in ("quelle", "fremd_id")]
        cur.execute(f"UPDATE kb_bestellungen SET {spalten} WHERE id=?", argumente + [bestell_id])
        cur.execute("DELETE FROM kb_posten WHERE bestellung_id=?", (bestell_id,))
        meldung = "Bestellung aktualisiert."
    else:
        werte["eingegangen_am"] = jetzt
        roh_status = _text(daten.get("status"))
        werte["status"] = ALTE_STATUS.get(roh_status, roh_status) if roh_status in ALTE_STATUS or roh_status in STATUS_NAMEN else "offen"
        namen = ", ".join(werte.keys())
        platzhalter = ", ".join("?" for _ in werte)
        cur.execute(
            f"INSERT INTO kb_bestellungen ({namen}) VALUES ({platzhalter})", list(werte.values())
        )
        bestell_id = cur.lastrowid
        meldung = "Bestellung aufgenommen."

    for eintrag in posten:
        if not isinstance(eintrag, dict):
            continue
        cur.execute(
            """
            INSERT INTO kb_posten
                (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, hinweis)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bestell_id,
                _text(eintrag.get("produkt")) or "Ohne Bezeichnung",
                _text(eintrag.get("variante")),
                _zahl(eintrag.get("menge"), 1),
                _zahl(eintrag.get("einzelpreis")),
                _zahl(eintrag.get("gesamtpreis")),
                _text(eintrag.get("hinweis")),
            ),
        )

    if NACH_SPEICHERN:
        NACH_SPEICHERN(cur, bestell_id, daten, meldung.startswith("Bestellung aufgenommen"))
    con.commit()
    con.close()
    if NACH_COMMIT:
        NACH_COMMIT(bestell_id)
    return True, meldung, bestell_id


def finde(quelle, fremd_id):
    """Id eines vorhandenen Auftrags oder None (für die sichere Wiederholung der Übergabe)."""
    con = _db()
    try:
        z = con.execute("SELECT id FROM kb_bestellungen WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, _u())).fetchone()
        return z["id"] if z else None
    finally:
        con.close()


def liste(status=None, von=None, bis=None, suche=None, grenze=300, quelle=None):
    """Bestellungen, neueste zuerst."""
    bedingungen = ["unternehmen_id=?"]
    argumente = [_u()]
    if quelle and quelle != "alle":
        bedingungen.append("quelle=?")
        argumente.append(quelle)
    if status == "offen":
        bedingungen.append("status IN (%s)" % ", ".join("?" for _ in OFFENE_STATUS))
        argumente.extend(OFFENE_STATUS)
    elif status and status != "alle":
        bedingungen.append("status=?")
        argumente.append(status)
    if von:
        bedingungen.append("abholdatum >= ?")
        argumente.append(von)
    if bis:
        bedingungen.append("abholdatum <= ?")
        argumente.append(bis)
    if suche:
        bedingungen.append("op_passt(COALESCE(kunde_name,'')||' '||COALESCE(bestellnummer,'')||' '||COALESCE(kunde_email,'')||' '||COALESCE(kunde_telefon,'')||' '||"
                           "COALESCE(standort,'')||' '||COALESCE(abholdatum,'')||' '||substr(COALESCE(abholdatum,''),9,2)||'.'||substr(COALESCE(abholdatum,''),6,2)||'.'||substr(COALESCE(abholdatum,''),1,4)||' '||COALESCE((SELECT group_concat(COALESCE(p.produkt,'')||' '||COALESCE(p.variante,''), ' ') "
                           "FROM kb_posten p WHERE p.bestellung_id=kb_bestellungen.id), ''), ?)")
        argumente.append(suche)

    wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
    con = _db()
    zeilen = con.execute(
        f"SELECT * FROM kb_bestellungen{wo} ORDER BY eingegangen_am DESC, id DESC LIMIT ?",
        argumente + [grenze],
    ).fetchall()
    ergebnis = [dict(z) for z in zeilen]
    for eintrag in ergebnis:
        eintrag["posten"] = [
            dict(p)
            for p in con.execute(
                "SELECT p.* FROM kb_posten p JOIN kb_bestellungen b ON b.id=p.bestellung_id WHERE p.bestellung_id=? AND b.unternehmen_id=? ORDER BY p.id", (eintrag["id"], _u())
            ).fetchall()
        ]
    con.close()
    return ergebnis


def details(bestell_id):
    con = _db()
    zeile = con.execute("SELECT * FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestell_id, _u())).fetchone()
    if not zeile:
        con.close()
        return None
    eintrag = dict(zeile)
    eintrag["posten"] = [
        dict(p)
        for p in con.execute(
            "SELECT p.* FROM kb_posten p JOIN kb_bestellungen b ON b.id=p.bestellung_id WHERE p.bestellung_id=? AND b.unternehmen_id=? ORDER BY p.id", (bestell_id, _u())
        ).fetchall()
    ]
    eintrag["dokumente"] = [
        dict(d)
        for d in con.execute(
            "SELECT d.* FROM kb_dokumente d JOIN kb_bestellungen b ON b.id=d.bestellung_id WHERE d.bestellung_id=? AND b.unternehmen_id=? ORDER BY d.id", (bestell_id, _u())
        ).fetchall()
    ]
    con.close()
    return eintrag


def status_setzen(bestell_id, neuer_status):
    if neuer_status not in STATUS_NAMEN:
        return False
    con = _db()
    con.execute(
        "UPDATE kb_bestellungen SET status=?, geaendert_am=? WHERE id=? AND unternehmen_id=?",
        (neuer_status, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bestell_id, _u()),
    )
    con.commit()
    con.close()
    return True


def loeschen(bestell_id):
    """Entfernt einen Vorgang samt Posten und Unterlagen.

    Die erzeugten PDFs bleiben auf der Platte liegen; nur die Verweise
    verschwinden. Der Vorgang wird vorgemerkt, damit die Webseite ihn
    beim naechsten Nachfassen nicht wieder einliefert.

    Rueckgabe: (erfolg, beschreibung)
    """
    con = _db()
    eintrag = con.execute(
        "SELECT quelle, fremd_id, bestellnummer, kunde_name FROM kb_bestellungen WHERE id=? AND unternehmen_id=?",
        (bestell_id, _u()),
    ).fetchone()
    if not eintrag:
        con.close()
        return False, ""

    beschreibung = eintrag["bestellnummer"] or str(bestell_id)
    if eintrag["kunde_name"]:
        beschreibung += " von " + eintrag["kunde_name"]

    con.execute(
        """
        INSERT OR REPLACE INTO kb_geloescht
            (quelle, fremd_id, bestellnummer, kunde_name, geloescht_am, unternehmen_id)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            eintrag["quelle"],
            eintrag["fremd_id"],
            eintrag["bestellnummer"],
            eintrag["kunde_name"],
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            _u(),
        ),
    )
    try:      # AP07: offene Aufgaben zu diesem Auftrag schließen (sonst blieben sie für immer offen)
        con.execute("UPDATE auf_aufgaben SET erledigt_am=?, erledigt_von='Löschung' WHERE erledigt_am IS NULL AND ((art IN ('neue_bestellung','rechnung') AND bezug_id=?) OR (art='aenderung' AND bezug_id IN (SELECT id FROM kb_aenderungswuensche WHERE bestellung_id=?)))",
                    (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bestell_id, bestell_id))
        con.execute("UPDATE kb_aenderungswuensche SET status='abgelehnt', kommentar='Auftrag gelöscht' WHERE bestellung_id=? AND status='offen'", (bestell_id,))
    except Exception:
        pass
    if NACH_LOESCHEN:
        NACH_LOESCHEN(con, bestell_id)
    con.execute("DELETE FROM kb_posten WHERE bestellung_id=?", (bestell_id,))
    con.execute("DELETE FROM kb_dokumente WHERE bestellung_id=?", (bestell_id,))
    con.execute("DELETE FROM kb_bestellungen WHERE id=?", (bestell_id,))
    con.commit()
    con.close()
    if NACH_COMMIT:
        NACH_COMMIT(bestell_id)
    return True, beschreibung


def notiz_setzen(bestell_id, notiz):
    con = _db()
    con.execute(
        "UPDATE kb_bestellungen SET interne_notiz=?, geaendert_am=? WHERE id=? AND unternehmen_id=?",
        (notiz, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bestell_id, _u()),
    )
    con.commit()
    con.close()
    return True


def dokument_merken(bestell_id, art, titel, dateiname):
    """Haelt fest, welche Datei zu welcher Bestellung gehoert."""
    con = _db()
    if not con.execute("SELECT 1 FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestell_id, _u())).fetchone():
        con.close()
        return
    con.execute("DELETE FROM kb_dokumente WHERE bestellung_id=? AND art=?", (bestell_id, art))
    con.execute(
        "INSERT INTO kb_dokumente (bestellung_id, art, titel, dateiname, erstellt_am) VALUES (?, ?, ?, ?, ?)",
        (bestell_id, art, titel, dateiname, datetime.now().strftime("%d.%m.%Y %H:%M")),
    )
    con.commit()
    con.close()


def kalender(jahr, monat):
    """Alle Bestellungen eines Monats, nach Abholdatum gebuendelt."""
    erster = date(jahr, monat, 1)
    letzter = date(jahr + (monat == 12), (monat % 12) + 1, 1) - timedelta(days=1)
    con = _db()
    zeilen = con.execute(
        """
        SELECT id, bestellnummer, kunde_name, abholdatum, abholzeit, status, summe, quelle
        FROM kb_bestellungen
        WHERE abholdatum >= ? AND abholdatum <= ? AND unternehmen_id=?
        ORDER BY abholdatum, abholzeit, id
        """,
        (erster.isoformat(), letzter.isoformat(), _u()),
    ).fetchall()
    con.close()

    nach_tag = {}
    for zeile in zeilen:
        eintrag = dict(zeile)
        nach_tag.setdefault(eintrag["abholdatum"], []).append(eintrag)
    return erster, letzter, nach_tag


def ohne_termin():
    """Bestellungen, bei denen kein Abholdatum uebermittelt wurde."""
    con = _db()
    zeilen = con.execute(
        """
        SELECT id, bestellnummer, kunde_name, status, summe, eingegangen_am
        FROM kb_bestellungen
        WHERE (abholdatum IS NULL OR abholdatum = '') AND status != 'erledigt' AND unternehmen_id=?
        ORDER BY eingegangen_am DESC
        """,
        (_u(),),
    ).fetchall()
    con.close()
    return [dict(z) for z in zeilen]


def kennzahlen():
    """Zahlen fuer die Uebersicht, die Kacheln und den Punkt in der Navigation."""
    con = _db()
    heute = date.today()
    wochenende = (heute + timedelta(days=6)).isoformat()
    u = _u()
    eins = lambda sql, args=(): con.execute(sql, args).fetchone()[0] or 0
    werte = {
        "offen": eins("SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND status='offen'", (u,)),
        "heute": eins(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND abholdatum=? AND status='offen'",
            (u, heute.isoformat()),
        ),
        "morgen": eins(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND abholdatum=? AND status='offen'",
            (u, (heute + timedelta(days=1)).isoformat()),
        ),
        "woche": eins(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND abholdatum >= ? AND abholdatum <= ? AND status='offen'",
            (u, heute.isoformat(), wochenende),
        ),
        "wert_offen": eins("SELECT SUM(summe) FROM kb_bestellungen WHERE unternehmen_id=? AND status='offen'", (u,)),
        "ueberfaellig": eins(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND abholdatum != '' AND abholdatum < ? AND status='offen'",
            (u, heute.isoformat()),
        ),
        "ohne_termin": eins(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND (abholdatum IS NULL OR abholdatum='') AND status='offen'", (u,)
        ),
    }
    werte["quellen"] = {
        zeile[0]: zeile[1]
        for zeile in con.execute(
            "SELECT quelle, COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND status='offen' GROUP BY quelle", (_u(),)
        ).fetchall()
    }
    con.close()
    return werte


def naechste_abholungen(anzahl=6):
    """Die naechsten offenen Abholungen, fuer die Startseite der Verwaltung."""
    con = _db()
    zeilen = con.execute(
        """
        SELECT id, bestellnummer, kunde_name, abholdatum, abholzeit, summe, quelle
        FROM kb_bestellungen
        WHERE status='offen' AND abholdatum != '' AND unternehmen_id=?
        ORDER BY abholdatum, abholzeit, id
        LIMIT ?
        """,
        (_u(), anzahl),
    ).fetchall()
    con.close()
    return [dict(z) for z in zeilen]


# ---------------------------------------------------------------------------
# Darstellung
#
# Die Helfer der Hauptanwendung werden bei init_ansicht uebergeben, damit dieses
# Modul nichts aus app.py importieren muss.
# ---------------------------------------------------------------------------

HELFER = {}


def init_ansicht(**helfer):
    HELFER.update(helfer)


def esc(wert):
    import html as _html

    return _html.escape(str(wert if wert is not None else ""))


def _kopf(titel, unter="", aktionen="", reiter=None, aktiv=""):
    funktion = HELFER.get("admin_kopf")
    if funktion:
        return funktion(titel, unter, aktionen, reiter, aktiv)
    return f"<header class='vw-kopf'><div class='vw-kopf-text'><h2>{esc(titel)}</h2></div></header>"


def _meldungen(msg="", error=""):
    funktion = HELFER.get("admin_meldungen")
    return funktion(msg, error) if funktion else ""


REITER = [
    ("liste", "Bestellungen", "/admin/kundenbestellungen"),
    ("kalender", "Kalender", "/admin/kundenbestellungen/kalender"),
]

MONATSNAMEN = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]
WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WOCHENTAGE_LANG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _geld(wert, waehrung="EUR"):
    zeichen = "€" if (waehrung or "EUR").upper() == "EUR" else esc(waehrung)
    return f"{wert:,.2f} {zeichen}".replace(",", "#").replace(".", ",").replace("#", ".")


def _datum_lesbar(iso):
    if not iso:
        return "–"
    try:
        return date.fromisoformat(iso).strftime("%d.%m.%Y")
    except Exception:
        return esc(iso)


def _wann(iso):
    """Sagt in Worten, wie nah ein Termin ist."""
    if not iso:
        return ("ohne Datum", "kein")
    try:
        tag = date.fromisoformat(iso)
    except Exception:
        return (esc(iso), "kein")
    abstand = (tag - date.today()).days
    if abstand < 0:
        return (f"vor {abs(abstand)} Tagen", "vorbei")
    if abstand == 0:
        return ("heute", "heute")
    if abstand == 1:
        return ("morgen", "bald")
    if abstand <= 6:
        return (WOCHENTAGE_LANG[tag.weekday()], "bald")
    return (tag.strftime("%d.%m."), "spaeter")


def _quelle_marke(quelle):
    schluessel = quelle if quelle in QUELLEN_NAMEN else "webshop"
    return f'<span class="kb-quelle kb-q-{esc(schluessel)}">{esc(quelle_name(quelle))}</span>'


def _status_marke(status):
    name = STATUS_NAMEN.get(status, status or "–")
    return f'<span class="kb-marke kb-{esc(status)}">{esc(name)}</span>'


def _posten_kurz(posten, grenze=3):
    if not posten:
        return "–"
    teile = []
    for eintrag in posten[:grenze]:
        menge = eintrag.get("menge") or 1
        menge_text = f"{int(menge)}×" if float(menge).is_integer() else f"{menge}×"
        bezeichnung = eintrag.get("produkt") or ""
        if eintrag.get("variante"):
            bezeichnung += f" ({eintrag['variante']})"
        teile.append(f"{menge_text} {bezeichnung}")
    rest = len(posten) - grenze
    if rest > 0:
        teile.append(f"und {rest} weitere")
    return esc(" · ".join(teile))


def _kachel(zahl, bezeichnung, art="", ziel=""):
    inhalt = (
        f'<span class="kb-kachel-zahl">{esc(zahl)}</span>'
        f'<span class="kb-kachel-text">{esc(bezeichnung)}</span>'
    )
    klasse = f"kb-kachel {art}".strip()
    if ziel:
        return f'<a class="{klasse}" href="{esc(ziel)}">{inhalt}</a>'
    return f'<div class="{klasse}">{inhalt}</div>'


def _zeitraum(filter_name):
    """Gibt (von, bis) fuer die Schnellfilter zurueck."""
    heute = date.today()
    if filter_name == "heute":
        return heute.isoformat(), heute.isoformat()
    if filter_name == "woche":
        return heute.isoformat(), (heute + timedelta(days=6)).isoformat()
    return None, None


def _rueck_query(roh):
    """Filter und Suche der Liste für den Rückweg aus der Einzelansicht – nur bekannte Felder, sauber verschlüsselt."""
    teile = parse_qs(roh or "")
    ok = {}
    if teile.get("sicht", [""])[0] in ("heute", "woche", "offen", "erledigt", "alle"):
        ok["sicht"] = teile["sicht"][0]
    if teile.get("quelle", [""])[0] in QUELLEN_NAMEN:
        ok["quelle"] = teile["quelle"][0]
    if teile.get("suche", [""])[0].strip():
        ok["suche"] = teile["suche"][0][:80]
    return ("?" + urlencode(ok)) if ok else ""


def seite_liste(query_text):
    """Uebersicht aller Kundenbestellungen."""
    sicht = query_text("sicht") or "offen"
    suche = query_text("suche")
    quelle = query_text("quelle") or "alle"
    if quelle != "alle" and quelle not in QUELLEN_NAMEN:
        quelle = "alle"
    werte = kennzahlen()

    von, bis = _zeitraum(sicht)
    if sicht in ("heute", "woche"):
        eintraege = liste(status="offen", von=von, bis=bis, suche=suche, quelle=quelle)
    elif sicht == "erledigt":
        eintraege = liste(status="erledigt", suche=suche, quelle=quelle)
    elif sicht == "alle":
        eintraege = liste(status="alle", suche=suche, quelle=quelle)
    else:
        sicht = "offen"
        eintraege = liste(status="offen", suche=suche, quelle=quelle)

    anhang = f"&quelle={esc(quelle)}" if quelle != "alle" else ""

    # Offene zuerst nach Abholtermin, damit das Dringendste oben steht.
    if sicht != "erledigt":
        eintraege.sort(key=lambda e: (e["abholdatum"] or "9999-99-99", e["abholzeit"] or "", e["id"]))

    kacheln = "".join([
        _kachel(werte["offen"], "offen", "", f"/admin/kundenbestellungen?sicht=offen{anhang}"),
        _kachel(werte["heute"], "heute abzuholen", "kb-betont" if werte["heute"] else "",
                f"/admin/kundenbestellungen?sicht=heute{anhang}"),
        _kachel(werte["woche"], "nächste 7 Tage", "", f"/admin/kundenbestellungen?sicht=woche{anhang}"),
        _kachel(_geld(werte["wert_offen"]), "Wert offen", ""),
    ])

    warnungen = []
    if werte["ueberfaellig"]:
        warnungen.append(
            f'<p class="vw-meldung fehler" role="alert">{werte["ueberfaellig"]} Bestellung(en) '
            f'mit Abholtermin in der Vergangenheit stehen noch offen.</p>'
        )
    if werte["ohne_termin"]:
        warnungen.append(
            f'<p class="vw-meldung fehler" role="alert">{werte["ohne_termin"]} Bestellung(en) '
            f'ohne Abholdatum. Sie erscheinen in keinem Tag im Kalender.</p>'
        )

    filter_knoepfe = [
        ("heute", f'Heute ({werte["heute"]})'),
        ("woche", "Kommende (7 Tage)"),
        ("offen", f'Offen ({werte["offen"]})'),
        ("erledigt", "Erledigt"),
        ("alle", "Archiv (alle)"),
    ]
    chips = "".join(
        f'<a class="vw-chip" aria-pressed="{"true" if schluessel == sicht else "false"}" '
        f'href="/admin/kundenbestellungen?sicht={esc(schluessel)}{anhang}">{esc(name)}</a>'
        for schluessel, name in filter_knoepfe
    )

    quellen_knoepfe = [("alle", "Alle Quellen")]
    for schluessel, kurz, _art in QUELLEN:
        anzahl = werte["quellen"].get(schluessel, 0)
        quellen_knoepfe.append((schluessel, f"{kurz} ({anzahl})"))
    quellen_chips = "".join(
        f'<a class="vw-chip kb-chip-quelle" aria-pressed="{"true" if schluessel == quelle else "false"}" '
        f'href="/admin/kundenbestellungen?sicht={esc(sicht)}'
        f'{"" if schluessel == "alle" else "&quelle=" + esc(schluessel)}">{esc(name)}</a>'
        for schluessel, name in quellen_knoepfe
    )

    zeilen = []
    for eintrag in eintraege:
        wann_text, wann_art = _wann(eintrag["abholdatum"])
        zeit = f' · {esc(eintrag["abholzeit"])}' if eintrag.get("abholzeit") else ""
        telefon = eintrag.get("kunde_telefon")
        telefon_html = f'<small class="vw-klein-block">{esc(telefon)}</small>' if telefon else ""
        ziel = f'/admin/kundenbestellung?id={eintrag["id"]}&rueck=' + quote_plus(f"sicht={sicht}&quelle={quelle}&suche={suche}")     # Suche und Filter bleiben beim Zurückgehen erhalten
        zeilen.append(
            f'<tr class="kb-zeile kb-wann-{wann_art}" onclick="location.href=\'{ziel}\'">'
            f'<td class="kb-spalte-termin"><span class="kb-wann">{esc(wann_text)}</span>'
            f'<small class="vw-klein-block">{_datum_lesbar(eintrag["abholdatum"])}{zeit}</small></td>'
            f'<td><a href="{ziel}"><b>{esc(eintrag["kunde_name"]) or eintrag["bestellnummer"]}</b></a>'
            f'{_quelle_marke(eintrag.get("quelle"))}{telefon_html}</td>'
            f'<td class="kb-spalte-inhalt">{_posten_kurz(eintrag["posten"])}</td>'
            f'<td class="kb-rechts">{_geld(eintrag["summe"], eintrag["waehrung"])}</td>'
            f'<td class="kb-rechts">{_status_marke(eintrag["status"])}</td>'
            f'<td class="kb-pfeil" aria-hidden="true">›</td>'
            "</tr>"
        )

    leer_text = {
        "heute": "Heute ist nichts abzuholen.",
        "woche": "In den nächsten sieben Tagen steht nichts an.",
        "erledigt": "Noch nichts erledigt.",
    }.get(sicht, "Hier ist noch nichts eingegangen.")

    tabelle = (
        '<div class="vw-tabelle-wrap"><table class="vw-tabelle kb-tabelle">'
        "<tr><th>Termin</th><th>Kundschaft</th><th>Inhalt</th>"
        '<th class="kb-rechts">Summe</th><th class="kb-rechts">Stand</th><th></th></tr>'
        + ("".join(zeilen) or f'<tr><td colspan="6">{esc(leer_text)}</td></tr>')
        + "</table></div>"
    )

    kopf = _kopf(
        "Bestellungen und Reservierungen",
        f'{len(eintraege)} angezeigt'
        + ("" if quelle == "alle" else f' · nur {quelle_name(quelle)}'),
        f'<a class="button" href="/admin/kundenbestellungen/kalender">Kalender ansehen</a>',
        REITER,
        "liste",
    )

    suchfeld = (
        '<form method="get" action="/admin/kundenbestellungen" class="kb-suche" role="search">'
        f'<input type="hidden" name="sicht" value="{esc(sicht)}">'
        + (f'<input type="hidden" name="quelle" value="{esc(quelle)}">' if quelle != "alle" else "")
        + f'<input type="search" name="suche" placeholder="Name, Nummer oder E-Mail" value="{esc(suche)}">'
        '<button class="button" type="submit">Suchen</button>'
        + (f'<a class="button" href="/admin/kundenbestellungen?sicht={esc(sicht)}{anhang}">Zurücksetzen</a>' if suche else "")
        + "</form>"
    )

    return (
        f'{_meldungen(query_text("msg"), query_text("error"))}{kopf}'
        f'<div class="kb-kacheln">{kacheln}</div>'
        f'{"".join(warnungen)}'
        f'<div class="kb-filter">{chips}</div>'
        f'<div class="kb-filter kb-filter-quelle">{quellen_chips}</div>{suchfeld}{tabelle}'
    )


def seite_detail(bestell_id, query_text):
    """Alles zu einer Bestellung, mit Unterlagen und Statuswechsel."""
    eintrag = details(bestell_id)
    if not eintrag:
        return None

    posten_teile = []
    for p in eintrag["posten"]:
        variante = p.get("variante")
        variante_html = f'<small class="vw-klein-block">{esc(variante)}</small>' if variante else ""
        menge = int(p["menge"]) if float(p["menge"]).is_integer() else p["menge"]
        posten_teile.append(
            f'<tr><td><b>{esc(p["produkt"])}</b>{variante_html}</td>'
            f'<td class="kb-rechts">{menge}</td>'
            f'<td class="kb-rechts">{_geld(p["einzelpreis"], eintrag["waehrung"])}</td>'
            f'<td class="kb-rechts">{_geld(p["gesamtpreis"], eintrag["waehrung"])}</td></tr>'
        )

    dokumente = "".join(
        f'<a class="kb-datei" href="/orders/{esc(d["dateiname"])}" target="_blank" rel="noopener">'
        f'<span class="kb-datei-art">PDF</span>'
        f'<span><b>{esc(d["titel"])}</b><small class="vw-klein-block">erstellt {esc(d["erstellt_am"])}</small></span></a>'
        for d in eintrag["dokumente"]
    )
    if not dokumente:
        dokumente = '<p class="vw-leer">Noch keine Unterlagen erzeugt.</p>'

    wann_text, wann_art = _wann(eintrag["abholdatum"])
    offen = eintrag["status"] == "offen"
    naechster = "erledigt" if offen else "offen"
    knopf_text = "Als erledigt abhaken" if offen else "Wieder als offen führen"

    adresse = esc(eintrag["kunde_adresse"]).replace("\n", "<br>") if eintrag.get("kunde_adresse") else ""
    telefon = eintrag.get("kunde_telefon")
    email = eintrag.get("kunde_email")

    kontakt = []
    if telefon:
        kontakt.append(f'<a class="button" href="tel:{esc(telefon)}">Anrufen</a>')
    if email:
        kontakt.append(f'<a class="button" href="mailto:{esc(email)}">E-Mail</a>')

    art = quelle_art(eintrag.get("quelle"))
    kopf = _kopf(
        esc(eintrag["kunde_name"]) or f'{art} {eintrag["bestellnummer"]}',
        f'{esc(art)} {esc(eintrag["bestellnummer"])} · {quelle_name(eintrag.get("quelle"))}'
        f' · eingegangen {esc(eintrag["eingegangen_am"][:16])}',
        f'<a class="button" href="/admin/kundenbestellungen{_rueck_query(query_text("rueck"))}">Zurück zur Liste</a>',
    )

    return f"""{_meldungen(query_text('msg'), query_text('error'))}{kopf}

    <div class="kb-leiste kb-wann-{wann_art}">
      <div class="kb-leiste-haupt">
        <span class="kb-leiste-klein">{'Termin' if eintrag.get('quelle') in ('reservierung', 'eistonne') else 'Abholung'}</span>
        <span class="kb-leiste-gross">{esc(wann_text)}</span>
        <span class="kb-leiste-klein">{_datum_lesbar(eintrag["abholdatum"])}{' · ' + esc(eintrag["abholzeit"]) if eintrag.get("abholzeit") else ''}</span>
      </div>
      <div class="kb-leiste-haupt">
        <span class="kb-leiste-klein">Summe</span>
        <span class="kb-leiste-gross">{_geld(eintrag["summe"], eintrag["waehrung"])}</span>
        <span class="kb-leiste-klein">{esc(eintrag["zahlart"]) or "–"}</span>
      </div>
      <div class="kb-leiste-haupt">
        <span class="kb-leiste-klein">Stand</span>
        <span class="kb-leiste-gross">{STATUS_NAMEN.get(eintrag["status"], eintrag["status"])}</span>
        <form method="post" action="/admin/kundenbestellung/status" class="kb-leiste-form">
          <input type="hidden" name="id" value="{eintrag["id"]}">
          <input type="hidden" name="status" value="{naechster}">
          <button class="button{' primary' if offen else ''}" type="submit">{knopf_text}</button>
        </form>
      </div>
    </div>

    <div class="kb-spalten">
      <div class="kb-haupt">
        <section class="kb-block">
          <h3>{'Reserviert' if eintrag.get('quelle') in ('reservierung', 'eistonne') else 'Bestellte Artikel'}</h3>
          <div class="vw-tabelle-wrap"><table class="vw-tabelle">
            <tr><th>Artikel</th><th class="kb-rechts">Menge</th><th class="kb-rechts">Einzeln</th><th class="kb-rechts">Gesamt</th></tr>
            {''.join(posten_teile) or '<tr><td colspan="4">Keine Positionen übermittelt.</td></tr>'}
            <tr class="kb-summenzeile"><td colspan="3"><b>Summe</b></td><td class="kb-rechts"><b>{_geld(eintrag["summe"], eintrag["waehrung"])}</b></td></tr>
          </table></div>
          {f'<div class="kb-kundennotiz"><b>Nachricht der Kundschaft</b><p>{esc(eintrag["kundennotiz"])}</p></div>' if eintrag.get("kundennotiz") else ''}
        </section>

        <section class="kb-block">
          <h3>Unterlagen</h3>
          <div class="kb-dateien">{dokumente}</div>
          <form method="post" action="/admin/kundenbestellung/produktionsauftrag">
            <input type="hidden" name="id" value="{eintrag["id"]}">
            <button class="button" type="submit">{'Auftragsblatt' if eintrag.get('quelle') in ('reservierung', 'eistonne') else 'Produktionsauftrag'} erzeugen</button>
          </form>
        </section>
      </div>

      <div class="kb-neben">
        <section class="kb-block">
          <h3>Kundschaft</h3>
          <p class="kb-name">{esc(eintrag["kunde_name"]) or "–"}</p>
          {f'<p><a href="tel:{esc(telefon)}">{esc(telefon)}</a></p>' if telefon else ''}
          {f'<p><a href="mailto:{esc(email)}">{esc(email)}</a></p>' if email else ''}
          {f'<p class="vw-klein">{adresse}</p>' if adresse else ''}
          <div class="kb-knopfreihe">{''.join(kontakt)}</div>
        </section>

        <section class="kb-block">
          <h3>Zahlung</h3>
          <p>{esc(eintrag["zahlart"]) or "–"}</p>
          <p class="vw-klein">Stand: {esc(eintrag["zahlstatus"]) or "–"}</p>
        </section>

        <section class="kb-block">
          <h3>Interne Notiz</h3>
          <form method="post" action="/admin/kundenbestellung/notiz">
            <input type="hidden" name="id" value="{eintrag["id"]}">
            <textarea name="notiz" rows="4" placeholder="Nur intern sichtbar">{esc(eintrag.get("interne_notiz"))}</textarea>
            <button class="button" type="submit">Notiz speichern</button>
          </form>
        </section>

        <details class="kb-block kb-loeschen">
          <summary>Diesen Vorgang löschen</summary>
          <p class="vw-klein">Entfernt {esc(art)} {esc(eintrag["bestellnummer"])} samt Positionen und
          Unterlagen aus dem System. Das lässt sich nicht rückgängig machen. Bereits erzeugte
          PDFs bleiben auf dem Server liegen.</p>
          <form method="post" action="/admin/kundenbestellung/loeschen"
                onsubmit="return confirm('{esc(art)} {esc(eintrag["bestellnummer"])} wirklich löschen? Das lässt sich nicht rückgängig machen.');">
            <input type="hidden" name="id" value="{eintrag["id"]}">
            <label class="kb-sicher">
              <input type="checkbox" name="sicher" value="ja" required>
              Ja, endgültig löschen
            </label>
            <button class="button kb-knopf-rot" type="submit">Löschen</button>
          </form>
        </details>
      </div>
    </div>
    """


def seite_kalender(query_text):
    """Monatsansicht aller Abholtermine."""
    heute = date.today()
    try:
        jahr = int(query_text("jahr") or heute.year)
        monat = int(query_text("monat") or heute.month)
        if not 1 <= monat <= 12:
            raise ValueError
    except ValueError:
        jahr, monat = heute.year, heute.month

    erster, letzter, nach_tag = kalender(jahr, monat)
    vor_monat = erster - timedelta(days=1)
    nach_monat = letzter + timedelta(days=1)

    zellen = ['<td class="kb-leer"></td>' for _ in range(erster.weekday())]

    tag = erster
    while tag <= letzter:
        termine = nach_tag.get(tag.isoformat(), [])
        inhalt = "".join(
            f'<a class="kb-termin kb-{esc(t["status"])} kb-t-{esc(t.get("quelle") or "webshop")}" '
            f'href="/admin/kundenbestellung?id={t["id"]}" '
            f'title="{quelle_art(t.get("quelle"))} · {esc(t["kunde_name"])} · {_geld(t["summe"])}">'
            f'{esc(t["abholzeit"]) + " " if t.get("abholzeit") else ""}{esc(t["kunde_name"] or t["bestellnummer"])}</a>'
            for t in termine
        )
        klassen = ["kb-tag"]
        if tag == heute:
            klassen.append("kb-heute")
        if tag.weekday() >= 5:
            klassen.append("kb-wochenende")
        if termine:
            klassen.append("kb-hat-termine")
        zellen.append(
            f'<td class="{" ".join(klassen)}"><span class="kb-tagzahl">{tag.day}</span>{inhalt}</td>'
        )
        tag += timedelta(days=1)

    while len(zellen) % 7:
        zellen.append('<td class="kb-leer"></td>')

    wochen = "".join("<tr>" + "".join(zellen[i:i + 7]) + "</tr>" for i in range(0, len(zellen), 7))
    kopfzeile = "".join(f"<th>{t}</th>" for t in WOCHENTAGE)
    gesamt = sum(len(t) for t in nach_tag.values())

    kopf = _kopf(
        "Abholkalender",
        f"{MONATSNAMEN[monat - 1]} {jahr} · {gesamt} Abholung(en)",
        f'<a class="button" href="/admin/kundenbestellungen/kalender?jahr={vor_monat.year}&monat={vor_monat.month}">← {MONATSNAMEN[vor_monat.month - 1]}</a> '
        f'<a class="button" href="/admin/kundenbestellungen/kalender?jahr={heute.year}&monat={heute.month}">Heute</a> '
        f'<a class="button" href="/admin/kundenbestellungen/kalender?jahr={nach_monat.year}&monat={nach_monat.month}">{MONATSNAMEN[nach_monat.month - 1]} →</a>',
        REITER,
        "kalender",
    )

    offene_ohne = ohne_termin()
    hinweis = ""
    if offene_ohne:
        punkte = "".join(
            f'<a class="vw-zeile" href="/admin/kundenbestellung?id={o["id"]}">'
            f'<span><b>{esc(o["kunde_name"]) or esc(o["bestellnummer"])}</b>'
            f'<small>{esc(o["bestellnummer"])} · {_geld(o["summe"])}</small></span>'
            f'<span class="vw-pfeil" aria-hidden="true">›</span></a>'
            for o in offene_ohne[:10]
        )
        hinweis = (
            '<section class="kb-block"><h3>Ohne Abholdatum</h3>'
            '<p class="vw-klein">Diese Bestellungen haben kein Datum übermittelt bekommen und stehen deshalb in keinem Tag.</p>'
            f'<div class="vw-liste">{punkte}</div></section>'
        )

    return (
        f'{_meldungen(query_text("msg"), query_text("error"))}{kopf}'
        f'<div class="vw-tabelle-wrap"><table class="kb-kalender"><tr>{kopfzeile}</tr>{wochen}</table></div>'
        '<p class="kb-kalender-legende">'
        '<span><i style="background:var(--st-best-bg)"></i>Shop-Bestellung</span>'
        '<span><i style="background:var(--op-background)"></i>Vitrinen-Reservierung</span>'
        '<span><i style="background:var(--st-ok-bg)"></i>Eistonne</span></p>'
        f'{hinweis}'
    )


def karte_uebersicht():
    """Karte fuer die Startseite der Verwaltung."""
    werte = kennzahlen()
    naechste = naechste_abholungen(5)

    zeilen = []
    for eintrag in naechste:
        wann_text, wann_art = _wann(eintrag["abholdatum"])
        zeit = f' · {esc(eintrag["abholzeit"])}' if eintrag.get("abholzeit") else ""
        zeilen.append(
            f'<a class="vw-zeile" href="/admin/kundenbestellung?id={eintrag["id"]}">'
            f'<span><b>{esc(eintrag["kunde_name"]) or esc(eintrag["bestellnummer"])}</b>'
            f'{_quelle_marke(eintrag.get("quelle"))}'
            f'<small>{esc(wann_text)} · {_datum_lesbar(eintrag["abholdatum"])}{zeit} · {_geld(eintrag["summe"])}</small></span>'
            f'<span class="vw-pfeil" aria-hidden="true">›</span></a>'
        )

    hinweis = ""
    if werte["ueberfaellig"]:
        hinweis = f'<p class="vw-klein">{werte["ueberfaellig"]} Termin(e) liegen in der Vergangenheit.</p>'
    elif werte["ohne_termin"]:
        hinweis = f'<p class="vw-klein">{werte["ohne_termin"]} Bestellung(en) ohne Abholdatum.</p>'

    return f"""
    <section class="vw-karte">
        <div class="vw-karte-kopf"><h3>Bestellungen und Reservierungen</h3>
          <span class="vw-zahl {'rot' if werte['heute'] else ''}">{werte['offen']}</span></div>
        <p class="vw-klein">{werte['heute']} heute · {werte['woche']} in sieben Tagen · {_geld(werte['wert_offen'])} offen</p>
        <div class="vw-liste">{''.join(zeilen) if zeilen else '<p class="vw-leer">Keine offenen Termine.</p>'}</div>
        {hinweis}
        <div class="vw-karte-fuss">
            <a class="button primary" href="/admin/kundenbestellungen">Alle ansehen</a>
            <a class="button" href="/admin/kundenbestellungen/kalender">Kalender</a>
        </div>
    </section>"""


STIL = """
<style id="kb-stil">
.kb-kacheln{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin:0 0 18px}
.kb-kachel{display:flex;flex-direction:column;gap:2px;padding:16px 18px;border-radius:10px;
  background:var(--op-background);text-decoration:none;color:inherit;border:1px solid transparent;transition:border-color .15s}
a.kb-kachel:hover{border-color:var(--st-best-fg)}
.kb-kachel-zahl{font-family:"Barlow Condensed",sans-serif;font-size:30px;font-weight:700;line-height:1.05;color:var(--op-text)}
.kb-kachel-text{font-size:12px;letter-spacing:.4px;color:var(--st-best-fg)}
.kb-kachel.kb-betont{background:var(--st-best-fg)}
.kb-kachel.kb-betont .kb-kachel-zahl,.kb-kachel.kb-betont .kb-kachel-text{color:#fff}

.kb-filter{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.kb-suche{display:flex;gap:8px;margin:0 0 18px;flex-wrap:wrap}
.kb-suche input[type=search]{flex:1 1 240px;padding:9px 12px;border:1px solid var(--op-border);border-radius:6px}

.kb-marke{display:inline-block;padding:3px 10px;border-radius:30px;font-size:12px;font-weight:700;white-space:nowrap}
.kb-marke.kb-offen{background:var(--st-best-fg);color:#fff}
.kb-marke.kb-erledigt{background:var(--op-border);color:var(--op-muted)}

.kb-quelle{display:inline-block;margin-left:7px;padding:2px 8px;border-radius:4px;font-size:10px;
  font-weight:700;letter-spacing:.6px;text-transform:uppercase;vertical-align:1px;white-space:nowrap}
.kb-quelle.kb-q-webshop{background:var(--st-best-bg);color:var(--st-best-fg)}
.kb-quelle.kb-q-reservierung{background:var(--op-background);color:var(--op-muted)}
.kb-quelle.kb-q-eistonne{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.kb-filter-quelle{margin-top:-6px}
.kb-filter-quelle .vw-chip{font-size:12px}

.kb-tabelle tr.kb-zeile{cursor:pointer}
.kb-tabelle tr.kb-zeile:hover{background:var(--op-background)}
.kb-rechts{text-align:right}
.kb-pfeil{color:var(--op-muted);width:18px;text-align:right}
.kb-wann{font-weight:700}
.kb-zeile.kb-wann-heute .kb-wann{color:var(--st-best-fg)}
.kb-zeile.kb-wann-vorbei .kb-wann{color:var(--st-fehler-fg)}
.kb-zeile.kb-wann-heute{box-shadow:inset 3px 0 0 var(--st-best-fg)}
.kb-zeile.kb-wann-vorbei{box-shadow:inset 3px 0 0 var(--st-fehler-fg)}
.kb-summenzeile td{border-top:2px solid var(--op-border)}

.kb-leiste{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:1px;
  background:var(--op-border);border-radius:10px;overflow:hidden;margin:0 0 18px}
.kb-leiste-haupt{background:var(--op-background);padding:16px 20px;display:flex;flex-direction:column;gap:3px}
.kb-leiste-klein{font-size:11px;letter-spacing:1.2px;text-transform:uppercase;color:var(--op-muted)}
.kb-leiste-gross{font-family:"Barlow Condensed",sans-serif;font-size:26px;font-weight:700;line-height:1.1;color:var(--op-text)}
.kb-leiste.kb-wann-heute .kb-leiste-haupt:first-child .kb-leiste-gross{color:var(--st-best-fg)}
.kb-leiste.kb-wann-vorbei .kb-leiste-haupt:first-child .kb-leiste-gross{color:var(--st-fehler-fg)}
.kb-leiste-form{margin-top:6px}

.kb-spalten{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px;align-items:start}
.kb-block{background:var(--op-background);border-radius:10px;padding:18px 20px;margin-bottom:16px}
.kb-block h3{margin:0 0 12px;font-size:15px;letter-spacing:.3px}
.kb-name{font-size:17px;font-weight:700;margin:0 0 6px}
.kb-knopfreihe{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.kb-kundennotiz{margin-top:14px;padding:12px 14px;background:#fff;border-radius:8px}
.kb-kundennotiz p{margin:4px 0 0}

.kb-loeschen{background:#fff;border:1px solid var(--op-border)}
.kb-loeschen summary{cursor:pointer;font-weight:700;font-size:14px;color:var(--st-fehler-fg);list-style:none}
.kb-loeschen summary::-webkit-details-marker{display:none}
.kb-loeschen summary::before{content:"▸ ";font-size:12px}
.kb-loeschen[open] summary::before{content:"▾ "}
.kb-loeschen p{margin:10px 0}
.kb-sicher{display:flex;align-items:center;gap:8px;margin-bottom:10px;font-size:14px}
.kb-sicher input{width:auto;min-height:0}
.kb-knopf-rot{background:var(--st-fehler-fg) !important;border-color:var(--st-fehler-fg) !important;color:#fff !important}
.kb-knopf-rot:hover{background:var(--st-fehler-fg) !important}

.kb-dateien{display:flex;flex-direction:column;gap:8px;margin-bottom:12px}
.kb-datei{display:flex;align-items:center;gap:12px;padding:10px 12px;background:#fff;border-radius:8px;
  text-decoration:none;color:inherit}
.kb-datei:hover{background:var(--st-best-bg)}
.kb-datei-art{font-size:10px;font-weight:700;letter-spacing:.5px;background:var(--st-best-fg);color:#fff;
  padding:4px 7px;border-radius:4px}

.kb-kalender{width:100%;border-collapse:collapse;table-layout:fixed}
.kb-kalender th{padding:8px 4px;font-size:12px;text-transform:uppercase;letter-spacing:1px;color:var(--st-best-fg)}
.kb-kalender td{border:1px solid var(--op-border);vertical-align:top;height:96px;padding:4px;width:14.28%}
.kb-kalender td.kb-leer{background:var(--op-background)}
.kb-kalender td.kb-wochenende{background:var(--op-background)}
.kb-kalender td.kb-heute{outline:2px solid var(--st-best-fg);outline-offset:-2px}
.kb-tagzahl{display:block;font-size:12px;font-weight:700;color:var(--op-muted);margin-bottom:3px}
.kb-termin{display:block;font-size:11px;line-height:1.3;padding:3px 5px;margin-bottom:3px;border-radius:4px;
  background:var(--st-best-bg);color:var(--op-text);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kb-termin:hover{background:var(--st-best-fg);color:#fff}
.kb-termin.kb-t-reservierung{background:var(--op-background)}
.kb-termin.kb-t-eistonne{background:var(--st-ok-bg)}
.kb-termin.kb-erledigt{background:var(--op-border);color:var(--op-muted);text-decoration:line-through}
.kb-kalender-legende{display:flex;gap:14px;flex-wrap:wrap;margin:10px 0 0;font-size:12px;color:var(--st-best-fg)}
.kb-kalender-legende span{display:flex;align-items:center;gap:6px}
.kb-kalender-legende i{width:12px;height:12px;border-radius:3px;display:inline-block}

@media(max-width:900px){
  .kb-spalten{grid-template-columns:1fr}
}
@media(max-width:700px){
  .kb-kacheln{grid-template-columns:repeat(2,1fr)}
  .kb-kachel{padding:13px 14px}
  .kb-kachel-zahl{font-size:24px}
  .kb-tabelle thead,.kb-tabelle tr:first-child th{display:none}
  .kb-tabelle,.kb-tabelle tbody,.kb-tabelle tr,.kb-tabelle td{display:block;width:auto}
  .kb-tabelle tr.kb-zeile{background:var(--op-background);border-radius:10px;padding:12px 14px;margin-bottom:10px;position:relative}
  .kb-tabelle tr.kb-zeile td{border:0;padding:1px 0}
  .kb-tabelle td.kb-rechts{text-align:left}
  .kb-tabelle td.kb-pfeil{display:none}
  .kb-spalte-inhalt{color:var(--st-best-fg);font-size:13px}
  .kb-kalender td{height:auto;min-height:56px}
  .kb-termin{font-size:10px}
}
</style>
"""


def push_nachricht(bestell_id):
    """Baut die Meldung fuers Handy. Ein Antippen fuehrt direkt zur Bestellung."""
    eintrag = details(bestell_id)
    if not eintrag:
        return {"title": "Neue Kundenbestellung", "body": "", "url": "/admin/kundenbestellungen"}

    teile = []
    for posten in eintrag["posten"][:3]:
        menge = posten.get("menge") or 1
        vorsatz = f"{int(menge)}× " if float(menge).is_integer() else f"{menge}× "
        bezeichnung = posten.get("produkt") or ""
        if posten.get("variante"):
            bezeichnung += f" ({posten['variante']})"
        teile.append(vorsatz + bezeichnung)
    rest = len(eintrag["posten"]) - 3
    if rest > 0:
        teile.append(f"und {rest} weitere")

    abholung = _datum_lesbar(eintrag.get("abholdatum"))
    if eintrag.get("abholzeit"):
        abholung += " " + eintrag["abholzeit"]

    kopf = eintrag.get("kunde_name") or eintrag["bestellnummer"]
    art = quelle_art(eintrag.get("quelle"))
    push_art = {
        "reservierung": "Vitrinen-Reservierung",
        "eistonne": "Eistonnen-Anfrage",
    }.get(eintrag.get("quelle"), "Bestellung")
    termin_wort = "Termin" if eintrag.get("quelle") in ("reservierung", "eistonne") else "Abholung"
    rumpf = " · ".join(filter(None, [
        ", ".join(teile),
        f"{termin_wort} {abholung}" if eintrag.get("abholdatum") else "ohne Datum",
        _geld(eintrag["summe"], eintrag["waehrung"]) if eintrag["summe"] else "",
    ]))

    return {
        "title": f"Neue {push_art} von {kopf}",
        "body": rumpf[:180],
        "url": f"/admin/kundenbestellung?id={eintrag['id']}",
        "tag": f"kundenbestellung-{eintrag['id']}",
        "icon": "/static/icons/icon-192.png",
        "badge": "/static/icons/icon-192.png",
        "details": {
            art: eintrag["bestellnummer"],
            "Kundschaft": eintrag.get("kunde_name") or "–",
            termin_wort: abholung or "ohne Datum",
            "Summe": _geld(eintrag["summe"], eintrag["waehrung"]),
        },
    }
