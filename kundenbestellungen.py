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
import re
import hmac
import hashlib
import sqlite3
import datenbank as dbk
from datetime import datetime, date, timedelta
from urllib.parse import parse_qs, quote_plus, urlencode
import sammelbearbeitung as sb

DB_PATH = None

# AP07: Haken, die auftraege.py setzt (kein zweiter Auftragsbestand, nur Erweiterung dieses Moduls)
UNTERNEHMEN = lambda: 1    # AP07: wird von auftraege.init auf das Unternehmen der Anfrage gesetzt (Mandantentrennung)
NACH_COMMIT = None     # AP08: Funktion(bestell_id), NACH dem Speichern/Löschen (Abgleich sofort versuchen)
NACH_LOESCHEN = None   # AP08: Funktion(cur, bestell_id), im selben Schreibvorgang; merkt Folgearbeiten vor
SCHUTZ_PRUEFEN = None      # (cursor, bestell_id) -> True, wenn der Auftrag in der Verwaltung geändert wurde und nicht überschrieben werden darf
WEBSEITENSTATUS = None     # (cursor, bestell_id, daten) -> True, wenn eine Stornierung oder Reaktivierung der Webseite übernommen wurde
PRODUZIERT = None          # (Verbindung, Aufträge) -> Nummern der Aufträge, deren Produktion vollständig fertig ist (setzt produktion.py)
NACH_SPEICHERN = None      # (cursor, bestell_id, daten, neu) – ergänzt Standort, Rückgabe usw. in derselben Transaktion

# Eine Bestellung ist entweder offen oder erledigt. Mehr braucht es nicht.
STATUS_FOLGE = [
    ("offen", "Offen"),
    ("erledigt", "Erledigt"),
]
STATUS_NAMEN = dict(STATUS_FOLGE)
OFFENE_STATUS = ("offen",)

# Was in der Verwaltung als Stand am Auftrag steht (Vorgabe des Betreibers vom 30.12.2026). Wird nie gespeichert, sondern immer aus
# Produktion, Abholung, Zahlung und Rechnung abgeleitet; „offen/erledigt“ bleibt der gespeicherte Bearbeitungsstand.
STAND_NAMEN = {
    "offen": "Offen",
    "produziert": "Produktion abgeschlossen",
    "abgeholt_bezahlt": "Abgeholt & Bezahlt",
    "abgeholt_rechnung": "Abgeholt + Rechnungsstellung",
    "rechnung_fertig": "Abgeholt, Rechnung erstellt",
    "abgeholt": "Abgeholt",
    "erledigt": "Erledigt",
    "storniert": "Storniert",
}


def stand(e):
    """Schlüssel aus STAND_NAMEN. Eine gewünschte Rechnung hat Vorrang vor „bezahlt“, bis sie erstellt ist."""
    if e.get("storniert"):
        return "storniert"
    if e.get("status") == "erledigt":
        if e.get("abholstatus") != "abgeholt":
            return "erledigt"
        if e.get("rechnung_noetig") and not e.get("rechnung_erledigt_am"):
            return "abgeholt_rechnung"
        if e.get("zahl_bestaetigt") in ("bezahlt", "bereits_bezahlt"):
            return "abgeholt_bezahlt"
        return "rechnung_fertig" if e.get("rechnung_noetig") else "abgeholt"
    return "produziert" if e.get("produziert") else "offen"


def produktion_ergaenzen(con, eintraege):
    """Setzt an jedem Auftrag (mit Posten) ``produziert``."""
    fertig = PRODUZIERT(con, eintraege) if PRODUZIERT and eintraege else set()
    for e in eintraege:
        e["produziert"] = e["id"] in fertig
    return eintraege


def stand_marke(e):
    s = stand(e)
    return f'<span class="kb-marke kb-{s}">{esc(STAND_NAMEN[s])}</span>'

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
    dbk.spalte_ergaenzen(con, "kb_posten", "abholdatum", "TEXT")          # nur gefüllt, wenn der Artikel an einem anderen Tag abgeholt wird als der Auftrag
    cur.execute("CREATE INDEX IF NOT EXISTS kb_posten_bestellung ON kb_posten(bestellung_id)")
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


def an_tag(bedingung):
    """SQL: Der Auftrag oder einer seiner Artikel wird an so einem Tag abgeholt. Die Werte der Bedingung werden zweimal gebraucht.
    Die Artikel hängen am Auftrag der äußeren Abfrage; diese muss wie immer auf unternehmen_id filtern."""
    return (f"(kb_bestellungen.abholdatum {bedingung} OR EXISTS (SELECT 1 FROM kb_posten pt WHERE pt.bestellung_id=kb_bestellungen.id "
            f"AND pt.abholdatum!='' AND pt.abholdatum {bedingung}))")      # unternehmen_id: äußere Abfrage


_UHRZEIT = re.compile(r"(?<![\d.:,])(\d{1,2})(?::(\d{2})(?![\d:])|\.(\d{2})\s*Uhr\b|\s*Uhr\b(?:\s*(\d{2})(?!\d))?)", re.I)
_SPANNE = re.compile(r"(?<![\d.:,])(\d{1,2}(?:\.\d{2})?)\s*(?:-|–|bis)\s*(?=\d{1,2}(?:[.:]\d{2})?\s*Uhr\b)", re.I)


def uhrzeiten(text):
    """Alle eindeutigen Uhrzeiten in einem Text als Minuten seit Mitternacht: 15:30, 15.30 Uhr, 15 Uhr, 15 Uhr 30, 14 bis 16 Uhr.
    „07.01.“ oder „15.50 Euro“ sind keine."""
    treffer = [(int(h), int(a or b or c or 0)) for h, a, b, c in _UHRZEIT.findall(_SPANNE.sub(r"\1 Uhr - ", str(text or "")))]
    return [h * 60 + m for h, m in treffer if h < 24 and m < 60]


def zeit_minuten(wert):
    """Abholzeit eines Auftrags als Minuten seit Mitternacht (bei einer Zeitspanne der Beginn), sonst None.
    Anders als im Fließtext gelten hier auch „15“ und „15.30“ ohne „Uhr“."""
    text = re.sub(r"(?<![\d.:])(\d{1,2})\.(\d{2})(?![\d.])", r"\1:\2", str(wert or "").strip())
    if re.fullmatch(r"\d{1,2}", text):
        text += " Uhr"
    return next(iter(uhrzeiten(text)), None)


def zeit_text(minuten):
    return f"{minuten // 60:02d}:{minuten % 60:02d}"


def zeit_einheitlich(wert):
    """Eingabe einer Abholzeit: „9 Uhr“, „9.00“ und „9“ werden „09:00“. Zeitspannen und Zusätze bleiben wie geschrieben.
    Ohne erkennbare Uhrzeit -> None."""
    text = " ".join(str(wert or "").split())
    minuten = zeit_minuten(text)
    if minuten is None:
        return None
    return zeit_text(minuten) if re.fullmatch(r"\d{1,2}([:.]\d{2})?(\s*Uhr(\s*\d{2})?)?", text, re.I) else text


ZEIT_GENERELL = "ab 12 Uhr"          # Regel des Betreibers (30.12.2026): ohne vereinbarte Uhrzeit wird am Abholtag ab 12 Uhr abgeholt


ABHOLORT = "Schwarzenbek"            # Regel des Betreibers (30.12.2026): fester Abholort; ändern kann ihn nur die Verwaltung je Auftrag


def zeit_anzeige(auftrag):
    """Abholzeit zum Anzeigen: die vereinbarte Uhrzeit, sonst „ab 12 Uhr“. Ohne Zeit und ohne Abholtag leer. Gespeichert wird nur Vereinbartes."""
    zeit = " ".join(str(auftrag["abholzeit"] or "").split())
    if zeit:
        return f"{zeit} Uhr" if re.fullmatch(r"\d{1,2}[:.]\d{2}", zeit) else zeit
    return ZEIT_GENERELL if auftrag["abholdatum"] else ""


def zeit_offen(wert):
    """„ab 12 Uhr“ (auch von der Webseite so geschickt) ist ein Beginn, kein Termin: Die Abholung ist danach nicht verspätet."""
    return str(wert or "").strip().lower().startswith("ab ")


def zeit_folge(wert):
    """Reihenfolge innerhalb eines Tages; ohne vereinbarte Uhrzeit wie 12 Uhr."""
    m = zeit_minuten(wert)
    return 12 * 60 if m is None else m


# SQL: letzter Abholtag des Auftrags. Erst danach ist er überfällig.
LETZTER_TAG = ("MAX(COALESCE(kb_bestellungen.abholdatum,''), COALESCE((SELECT MAX(pt.abholdatum) FROM kb_posten pt "
               "WHERE pt.bestellung_id=kb_bestellungen.id), ''))")      # unternehmen_id: äußere Abfrage


def posten_tag(posten, auftrag):
    """Abholtag eines Artikels: der eigene, sonst der des Auftrags."""
    return posten["abholdatum"] or auftrag["abholdatum"] or ""


def abholtage(auftrag, posten):
    """Alle Abholtage eines Auftrags, aufsteigend; ohne Datum leer."""
    return sorted({t for t in [auftrag["abholdatum"] or ""] + [posten_tag(p, auftrag) for p in posten] if t})


def eigener_tag_text(posten, davor="Abholung "):
    """Hinweis am Artikel, wenn er an einem anderen Tag abgeholt wird als der Auftrag; sonst leer."""
    return f"{davor}{_datum_lesbar(posten['abholdatum'])}" if posten.get("abholdatum") else ""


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
        "SELECT id, rohdaten FROM kb_bestellungen WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, _u())
    ).fetchone()

    geschuetzt = bool(vorhanden and SCHUTZ_PRUEFEN and SCHUTZ_PRUEFEN(cur, vorhanden["id"]))
    if geschuetzt or (vorhanden and vorhanden["rohdaten"] == werte["rohdaten"]):
        # In der Verwaltung geändert, oder die Webseite schickt genau denselben Inhalt noch einmal (stündliches Nachfassen):
        # Inhalt und Folgearbeiten bleiben unberührt. Nur eine Stornierung der Webseite muss immer ankommen.
        bestell_id = vorhanden["id"]
        if not geschuetzt:
            cur.execute("UPDATE kb_bestellungen SET geaendert_am=? WHERE id=?", (jetzt, bestell_id))
        status_neu = bool(WEBSEITENSTATUS and WEBSEITENSTATUS(cur, bestell_id, daten))
        con.commit()
        con.close()
        if status_neu and NACH_COMMIT:
            NACH_COMMIT(bestell_id)
        if geschuetzt:
            return True, "Auftrag wurde in der Verwaltung geändert und bleibt unverändert.", bestell_id
        return True, "Bestellung unverändert.", bestell_id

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
    if von or bis:
        bedingungen.append(an_tag("BETWEEN ? AND ?"))
        argumente += [von or "0000", bis or "9999-12-31"] * 2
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
    produktion_ergaenzen(con, ergebnis)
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
    produktion_ergaenzen(con, [eintrag])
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
            f"SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND {an_tag('=?')} AND status='offen'",
            (u, *[heute.isoformat()] * 2),
        ),
        "morgen": eins(
            f"SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND {an_tag('=?')} AND status='offen'",
            (u, *[(heute + timedelta(days=1)).isoformat()] * 2),
        ),
        "woche": eins(
            f"SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND {an_tag('BETWEEN ? AND ?')} AND status='offen'",
            (u, *[heute.isoformat(), wochenende] * 2),
        ),
        "wert_offen": eins("SELECT SUM(summe) FROM kb_bestellungen WHERE unternehmen_id=? AND status='offen'", (u,)),
        "ueberfaellig": eins(
            f"SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND abholdatum != '' AND {LETZTER_TAG} < ? AND status='offen'",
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
    if filter_name == "morgen":
        morgen = (heute + timedelta(days=1)).isoformat()
        return morgen, morgen
    if filter_name == "woche":
        return heute.isoformat(), (heute + timedelta(days=6)).isoformat()
    return None, None


SICHTEN = ("heute", "morgen", "woche", "offen", "erledigt", "alle")
LISTENPFAD = "/admin/kundenbestellungen"
KALENDERPFAD = LISTENPFAD + "/kalender"


def _filter(query_text):
    sicht = query_text("sicht") or "offen"
    quelle = query_text("quelle") or "alle"
    return dict(sicht=sicht if sicht in SICHTEN else "offen",
                quelle=quelle if quelle in QUELLEN_NAMEN else "alle",
                suche=(query_text("suche") or "").strip()[:80])


def _kalendertag(query_text):
    """Nur darstellbare Monate und einen gültigen Tag im gewählten Monat zulassen."""
    heute = date.today()
    try:
        jahr = int(query_text("jahr") or heute.year)
        monat = int(query_text("monat") or heute.month)
        if not 1900 <= jahr <= 9998:
            raise ValueError
        erster = date(jahr, monat, 1)
    except (ValueError, TypeError, OverflowError):
        erster = heute.replace(day=1)
    try:
        tag = date.fromisoformat(query_text("tag") or "")
        if tag.replace(day=1) != erster:
            tag = None
    except (ValueError, TypeError):
        tag = None
    return erster, tag


def _url(pfad, filter_, **zusatz):
    werte = dict(filter_)
    werte.update(zusatz)
    return pfad + "?" + urlencode({k: v for k, v in werte.items() if v not in (None, "", "alle") or k == "sicht"})


def _rueck_ziel(roh):
    """Rückweg ausschließlich zu einer der beiden internen Ansichten."""
    teile = parse_qs((roh or "")[:2048])
    q = lambda name: teile.get(name, [""])[0]
    filter_ = _filter(q)
    if q("ansicht") == "kalender":
        erster, tag = _kalendertag(q)
        return _url(KALENDERPFAD, filter_, jahr=erster.year, monat=erster.month,
                    tag=tag.isoformat() if tag else None)
    return _url(LISTENPFAD, filter_)


def _rueck_query(roh):
    """Kompatibilität für bisherige Aufrufer der Listen-Rückkehr."""
    ziel = _rueck_ziel(roh)
    return ziel[ziel.index("?"):]


def _detail_ziel(eintrag, filter_, **zusatz):
    return "/admin/kundenbestellung?" + urlencode({"id": eintrag["id"], "rueck": urlencode(dict(filter_, **zusatz))})


def _ansicht_reiter(filter_):
    return [
        ("liste", "Abholtage", _url(LISTENPFAD, filter_)),
        ("kalender", "Kalender", _url(KALENDERPFAD, filter_)),
    ]


def _gefilterte_auftraege(filter_, von=None, bis=None):
    """Ein gemeinsamer Datenbestand für Liste und Kalender. Kein stilles 300er-Limit."""
    sicht = filter_["sicht"]
    fv, fb = _zeitraum(sicht)
    von = max(filter(None, (von, fv)), default=None)
    bis = min(filter(None, (bis, fb)), default=None)
    if von and bis and von > bis:
        return []
    status = sicht if sicht in ("alle", "erledigt") else "offen"
    return liste(status=status, von=von, bis=bis, suche=filter_["suche"],
                 quelle=filter_["quelle"], grenze=-1)


def _als_tag(iso):
    try:
        return date.fromisoformat(iso or "")
    except (ValueError, TypeError):
        return None


def _gruppieren(eintraege, absteigend=False, von=None, bis=None):
    """Nach Abholtag. Ein Auftrag mit mehreren Abholtagen steht an jedem davon, mit den Artikeln dieses Tages."""
    gruppen = {}
    heute = date.today().isoformat()
    for e in eintraege:
        tage = abholtage(e, e.get("posten") or [])
        if len(tage) < 2:
            gruppen.setdefault(_als_tag(e.get("abholdatum")), []).append(e)
            continue
        if e["status"] == "offen" and tage[-1] >= heute:
            tage = [t for t in tage if t >= heute]            # solange noch etwas aussteht, ist der Auftrag nicht überfällig
        for t in [t for t in tage if (not von or t >= von) and (not bis or t <= bis)]:
            gruppen.setdefault(_als_tag(t), []).append(dict(e, posten=[p for p in e["posten"] if posten_tag(p, e) == t] or e["posten"], teil=True))
    tags = sorted((t for t in gruppen if t is not None), reverse=absteigend)
    if None in gruppen:
        tags.append(None)
    return [(t, sorted(gruppen[t], key=lambda e: (zeit_folge(e.get("abholzeit")), e["id"]))) for t in tags]


def _tag_text(tag):
    if tag is None:
        return "Ohne Abholdatum"
    heute = date.today()
    name = "Heute" if tag == heute else "Morgen" if tag == heute + timedelta(days=1) else WOCHENTAGE_LANG[tag.weekday()]
    return f"{name}, {tag.day}. {MONATSNAMEN[tag.month - 1]} {tag.year}"


def _anzahl_text(n):
    return f"{n} Auftrag" if n == 1 else f"{n} Aufträge"


def neu_schild(neu):
    """Schild am neuen Auftrag. neu: Eintrag aus auftraege.neue_auftraege() oder leer."""
    if not neu:
        return ""
    return (' <span class="kb-neu-schild kb-neu-halb">Angesehen, noch nicht gedruckt</span>' if neu["angesehen"]
            else ' <span class="kb-neu-schild">NEU</span>')


def _neu_bereich(eintraege, filter_, knoepfe, skript=""):
    """„Neu eingegangen“ über allen Tagen: zuerst nur Ansehen, danach Drucken und Ablegen. Neueste zuerst."""
    zeilen = []
    for e in sorted(eintraege, key=lambda e: (e["neu"]["seit"] or "", e["id"]), reverse=True):
        name = e.get("kunde_name") or e.get("bestellnummer") or f"Auftrag {e['id']}"
        ziel = esc(_detail_ziel(e, filter_))
        tage = abholtage(e, e.get("posten") or [])
        wann = _tag_text(_als_tag(e.get("abholdatum")))
        wann = "ohne Abholdatum" if not e.get("abholdatum") else f"Abholung {wann[:1].lower() + wann[1:] if wann.startswith(('Heute', 'Morgen')) else wann}"
        wann += ", mehrere Abholtage" if len(tage) > 1 else f", {zeit_anzeige(e)}" if zeit_anzeige(e) and e.get("abholdatum") else ""
        seit = e["neu"]["seit_text"]
        zeilen.append(
            f'<article class="kb-neu-zeile" data-auftrag-id="{int(e["id"])}"><div><a class="kb-neu-name" href="{ziel}">{esc(name)}</a>{neu_schild(e["neu"])}{" " + stand_marke(e) if stand(e) != "offen" else ""}'
            f'<p>{_posten_kurz(e.get("posten", []))}</p><p class="kb-neu-wann">{esc(wann)}{" · eingegangen " + esc(seit) if seit else ""}</p></div>'
            f'<div class="kb-neu-knoepfe">{knoepfe(int(e["id"])) if e["neu"]["angesehen"] else f"""<a class="button primary" href="{ziel}">Ansehen</a>"""}</div></article>')
    return (f'<section class="kb-neu" aria-label="Neu eingegangene Aufträge"><h3>Neu eingegangen ({len(zeilen)})</h3>'
            f'<p class="kb-neu-text">Bleibt hier oben, bis der Auftrag angesehen und gedruckt oder abgelegt ist.</p>{"".join(zeilen)}</section>{skript}')


def _neu_merken(eintraege, neu):
    for e in eintraege:
        e["neu"] = (neu or {}).get(e["id"])
    return eintraege


def _auftragszeile(e, filter_, **zusatz):
    ziel = esc(_detail_ziel(e, filter_, **zusatz))
    name = e.get("kunde_name") or e.get("bestellnummer") or f"Auftrag {e['id']}"
    zeit = f"<span class='kb-zeit'>{esc(zeit_anzeige(e))}</span>" if zeit_anzeige(e) else ""
    ort_name = HELFER.get("ort_name") or str
    ort = f'<span class="kb-ort">{esc(ort_name(e["standort"]))}</span>' if e.get("standort") else ""
    if e.get("teil"):
        ort += '<span class="kb-ort">mehrere Abholtage</span>'
    # Telefonnummern bleiben in der Einzelansicht verfügbar.
    return (
        f'<a class="kb-auftrag" data-auftrag-id="{int(e["id"])}"{sb.zeile("auftraege", int(e["id"]))} href="{ziel}">'
        f'<div class="kb-auftrag-info"><strong class="kb-auftrag-name">{esc(name)}{neu_schild(e.get("neu"))}</strong>'
        f'<span class="kb-auftrag-posten">{_posten_kurz(e.get("posten", []))}</span>'
        f'<div class="kb-auftrag-meta">{zeit}{_quelle_marke(e.get("quelle"))}{ort}</div></div>'
        f'<div class="kb-auftrag-rechts"><strong class="kb-auftrag-summe">{_geld(e["summe"], e["waehrung"])}</strong>'
        f'{stand_marke(e)}</div><span class="kb-auftrag-pfeil" aria-hidden="true">›</span></a>'
    )


def _tagesgruppe(abholtag, eintraege, filter_, **zusatz):
    art = "ohne" if abholtag is None else "heute" if abholtag == date.today() else "normal"
    if abholtag and abholtag < date.today() and any(e["status"] == "offen" and not e.get("storniert") for e in eintraege):
        art = "ueberfaellig"
    return (
        f'<section class="kb-tagesgruppe kb-tag-{art}" data-abholtag="{abholtag.isoformat() if abholtag else ""}">'
        f'<header class="kb-tageskopf"><h3>{esc(_tag_text(abholtag))}</h3>'
        f'<span>{_anzahl_text(len(eintraege))}</span></header>'
        f'<div class="kb-tagesauftraege">{"".join(_auftragszeile(e, filter_, **zusatz) for e in eintraege)}</div></section>'
    )


def _filterbereich(filter_, werte, pfad, **zusatz):
    sicht, quelle, suche = filter_["sicht"], filter_["quelle"], filter_["suche"]
    knoepfe = [
        ("heute", f'Heute ({werte["heute"]})'), ("morgen", f'Morgen ({werte.get("morgen", 0)})'),
        ("woche", "7 Tage"), ("offen", f'Offen ({werte["offen"]})'), ("erledigt", "Erledigt"), ("alle", "Alle"),
    ]
    chips = "".join(
        f'<a class="vw-chip" aria-pressed="{"true" if k == sicht else "false"}" '
        f'href="{esc(_url(pfad, dict(filter_, sicht=k), **zusatz))}">{esc(n)}</a>' for k, n in knoepfe
    )
    quellen = [("alle", "Alle Quellen")] + [(k, n) for k, n, _ in QUELLEN]
    optionen = "".join(
        f'<option value="{esc(k)}"{" selected" if k == quelle else ""}>{esc(n)}</option>' for k, n in quellen
    )
    verborgen = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in zusatz.items() if v is not None)
    formular = (
        f'<form class="kb-suche kb-filterform" method="get" action="{esc(pfad)}" role="search">'
        f'<input type="hidden" name="sicht" value="{esc(sicht)}">{verborgen}'
        f'<div class="kb-suche-feld"><label for="kb-suche-eingabe">Suche</label>'
        f'<input id="kb-suche-eingabe" type="search" name="suche" maxlength="80" placeholder="Name, Nummer, Produkt" value="{esc(suche)}"></div>'
        f'<div class="kb-quelle-feld"><label for="kb-quelle-auswahl">Quelle</label><select id="kb-quelle-auswahl" name="quelle">{optionen}</select></div>'
        '<button class="button" type="submit">Suchen</button>'
        + (f'<a class="button" href="{esc(_url(pfad, dict(filter_, suche="", quelle="alle"), **zusatz))}">Zurücksetzen</a>' if suche or quelle != "alle" else "")
        + '</form>'
    )
    return f'<div class="kb-filter" role="group" aria-label="Bestellfilter">{chips}</div>{formular}'


def _terminwarnungen(werte):
    warnungen = []
    if werte["ueberfaellig"]:
        warnungen.append(f'<p class="vw-meldung fehler" role="alert">{werte["ueberfaellig"]} Bestellung(en) mit Abholtermin in der Vergangenheit stehen noch offen.</p>')
    if werte["ohne_termin"]:
        warnungen.append(f'<p class="vw-meldung fehler" role="alert">{werte["ohne_termin"]} offene Bestellung(en) ohne Abholdatum. In der Ansicht „Offen“ bleiben sie erreichbar.</p>')
    return "".join(warnungen)


def seite_liste(query_text, hinweise="", werkzeuge="", aktionen="", neu=None, neu_knoepfe=None, neu_skript=""):
    """Standard: kompakte Übersicht, nach Abholtag gruppiert. Neue Aufträge (neu) stehen gesammelt darüber und erst danach an ihrem Tag."""
    filter_ = _filter(query_text)
    werte = kennzahlen()
    eintraege = _neu_merken(_gefilterte_auftraege(filter_), neu)
    bereich, uebrig = "", eintraege
    # Wer sucht oder nach Quelle filtert, findet den neuen Auftrag an seinem Tag (mit Schild) – sonst stünde er nicht bei den Treffern.
    if neu and not filter_["suche"] and filter_["quelle"] == "alle":
        frisch = [e for e in (eintraege if filter_["sicht"] in ("offen", "alle") else _neu_merken(liste(status="offen", grenze=-1), neu)) if e["neu"]]
        if frisch:
            bereich = _neu_bereich(frisch, filter_, neu_knoepfe, neu_skript)
            uebrig = [e for e in eintraege if not e["neu"]]
    gruppen = _gruppieren(uebrig, filter_["sicht"] == "erledigt", *_zeitraum(filter_["sicht"]))
    inhalt = "".join(_tagesgruppe(tag, es, filter_) for tag, es in gruppen)
    if not inhalt:
        inhalt = ('<p class="vw-leer kb-keine-auftraege">' + ("Keine weiteren Aufträge für diese Auswahl. Neue Aufträge stehen oben." if len(uebrig) < len(eintraege)
                                                              else "Keine Aufträge für diese Auswahl.") + "</p>")
    kopf = _kopf("Aufträge", _anzahl_text(len(eintraege)),
                  "", _ansicht_reiter(filter_), "liste")
    return (
        f'{_meldungen(query_text("msg"), query_text("error"))}{kopf}'
        f'{_terminwarnungen(werte)}{hinweise}{bereich}'
        f'{_filterbereich(filter_, werte, LISTENPFAD)}'
        f'<div class="kb-tagesliste">{inhalt}</div>'
        f'{werkzeuge}{aktionen}'
    )


def _svg(d):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>'


_SYMBOL = {
    "anrufen": _svg("M5 4h4l2 5-2.500 1.500a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2"),
    "schreiben": _svg("M4 6h16v12H4zM4 7l8 6 8-6"),
    "drucken": _svg("M7 9V4h10v5M7 17H4v-8h16v8h-3M7 14h10v6H7z"),
}


def seite_detail(bestell_id, query_text, akte=None):
    """Ein Auftrag: oben das Wichtige mit einem großen nächsten Schritt, Seltenes eingeklappt.

    ``akte``: Bausteine aus verwaltung_auftraege.akte_teile (nur mit Recht), sonst leer."""
    akte = akte or {}
    eintrag = details(bestell_id)
    if not eintrag:
        return None

    posten_teile = []
    for p in eintrag["posten"]:
        variante = p.get("variante")
        variante_html = f'<small class="vw-klein-block">{esc(variante)}</small>' if variante else ""
        if p.get("abholdatum"):
            variante_html += f'<small class="vw-klein-block"><b>{eigener_tag_text(p)}</b></small>'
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

    druck = f'/admin/kundenbestellung/druck?id={eintrag["id"]}'
    schnell = "".join([
        f'<a href="tel:{esc(telefon)}">{_SYMBOL["anrufen"]}<span>Anrufen</span></a>' if telefon else "",
        f'<a href="mailto:{esc(email)}">{_SYMBOL["schreiben"]}<span>Schreiben</span></a>' if email else "",
        f'<a href="{druck}" target="_blank" rel="noopener" aria-label="Bestellung drucken">{_SYMBOL["drucken"]}<span>Drucken</span></a>',
    ])

    termin_art = eintrag.get("quelle") in ("reservierung", "eistonne")
    art = quelle_art(eintrag.get("quelle"))
    storniert = akte.get("storniert") or eintrag.get("storniert")
    rueck = esc((query_text("rueck") or "")[:2048])
    kopf = _kopf(
        eintrag["kunde_name"] or f'{art} {eintrag["bestellnummer"]}',
        f'{esc(art)} {esc(eintrag["bestellnummer"])} · {quelle_name(eintrag.get("quelle"))}',
        f'<a class="button" href="{esc(_rueck_ziel(query_text("rueck")))}">Zurück zur Übersicht</a>',
    )
    verborgen = f'<input type="hidden" name="id" value="{eintrag["id"]}"><input type="hidden" name="rueck" value="{rueck}">'

    def angabe(name, wert, klein=""):
        klein_html = f"<small>{klein}</small>" if klein else ""
        return f"<div><dt>{esc(name)}</dt><dd>{wert}{klein_html}</dd></div>"

    def klapp(titel, inhalt, kennung=""):
        k = f' id="{kennung}"' if kennung else ""
        return f'<details class="akte-klapp"{k}><summary>{esc(titel)}</summary><div>{inhalt}</div></details>'

    uhr = f", {esc(zeit_anzeige(eintrag))}" if zeit_anzeige(eintrag) else ""
    ort = akte.get("standort") or eintrag.get("standort") or ""
    zahlung = akte.get("zahlung") or eintrag.get("zahlstatus") or ""
    if storniert:
        schritt = '<p class="akte-hinweis fehler">Dieser Auftrag ist storniert.</p>'
    else:
        if offen:
            hinweis = ""
        elif akte.get("abgeholt"):
            hinweis = ""
        else:
            hinweis = '<p class="akte-hinweis ok">Dieser Auftrag ist erledigt.</p>'
        hinweis += akte.get("abholvermerk", "")
        schritt = (f'{hinweis}<form method="post" action="/admin/kundenbestellung/status" class="akte-schritt">{verborgen}'
                   f'<input type="hidden" name="status" value="{naechster}">'
                   f'<button class="button{" primary" if offen else ""}" type="submit">{knopf_text}</button></form>')
    notiz = f'<div class="kb-kundennotiz"><b>Wunsch der Kundschaft</b><p>{esc(eintrag["kundennotiz"])}</p></div>' if eintrag.get("kundennotiz") else ""
    if (eintrag.get("interne_notiz") or "").strip():
        notiz += f'<div class="kb-kundennotiz"><b>Interne Notiz</b><p>{esc(eintrag["interne_notiz"])}</p></div>'
    keine_posten = '<tr><td colspan="4">Keine Positionen übermittelt.</td></tr>'

    kundschaft = (f'<p class="kb-name">{esc(eintrag["kunde_name"]) or "–"}</p>'
                  + (f'<p><a href="tel:{esc(telefon)}">{esc(telefon)}</a></p>' if telefon else "")
                  + (f'<p><a href="mailto:{esc(email)}">{esc(email)}</a></p>' if email else "")
                  + (f'<p class="vw-klein">{adresse}</p>' if adresse else "")
                  + f'<p class="vw-klein">Eingegangen {esc(eintrag["eingegangen_am"][:16])}</p>')
    unterlagen = (f'<div class="kb-dateien">{dokumente}</div><form method="post" action="/admin/kundenbestellung/produktionsauftrag">{verborgen}'
                  f'<button class="button" type="submit">{"Auftragsblatt" if termin_art else "Produktionsauftrag"} erzeugen</button></form>')
    notizfeld = (f'<form method="post" action="/admin/kundenbestellung/notiz">{verborgen}'
                 f'<textarea name="notiz" rows="4" aria-label="Interne Notiz" placeholder="Nur intern sichtbar">{esc(eintrag.get("interne_notiz"))}</textarea>'
                 '<button class="button" type="submit">Notiz speichern</button></form>')
    frage = esc(f'{art} {eintrag["bestellnummer"]} wirklich löschen? Das lässt sich nicht rückgängig machen.')
    loeschen_html = (f'<p class="vw-klein">Entfernt {esc(art)} {esc(eintrag["bestellnummer"])} samt Positionen und Unterlagen aus dem System. '
                     'Das lässt sich nicht rückgängig machen. Bereits erzeugte PDFs bleiben auf dem Server liegen.</p>'
                     f'<form method="post" action="/admin/kundenbestellung/loeschen" data-confirm="{frage}">{verborgen}'
                     '<label class="kb-sicher"><input type="checkbox" name="sicher" value="ja" required> Ja, endgültig löschen</label>'
                     '<button class="button kb-knopf-rot" type="submit">Löschen</button></form>')
    bereiche = "".join([
        klapp("Auftrag ändern oder stornieren", akte["aendern"]) if akte.get("aendern") else "",
        klapp("Kontakt und Adresse", kundschaft),
        klapp("Interne Notiz", notizfeld),
        klapp("Produktionsauftrag und Unterlagen", unterlagen),
        klapp("Änderungswünsche der Standorte", akte["wuensche"]) if akte.get("wuensche") else "",
        klapp("Verlauf", akte["verlauf"]) if akte.get("verlauf") else "",
        klapp("Diesen Vorgang löschen", loeschen_html),
    ])

    return f"""{_meldungen(query_text('msg'), query_text('error'))}{kopf}
    <div class="akte">
      {akte.get("dringend", "")}
      <section class="akte-karte">
        <dl class="akte-angaben">
          {angabe("Termin" if termin_art else "Abholung", f'<span class="akte-wann kb-wann-{wann_art}">{wann_text[:1].upper() + wann_text[1:]}{uhr}</span>', _datum_lesbar(eintrag["abholdatum"]))}
          {angabe("Ort", esc(HELFER["ort_name"](ort) if HELFER.get("ort_name") else ort) or "Noch nicht festgelegt")}
          {angabe("Zahlung", _geld(eintrag["summe"], eintrag["waehrung"]), " · ".join(x for x in (esc(eintrag["zahlart"]), esc(zahlung)) if x))}
          {angabe("Stand", stand_marke(eintrag))}
        </dl>
        <div class="vw-tabelle-wrap"><table class="vw-tabelle">
          <tr><th>{'Reserviert' if termin_art else 'Bestellt'}</th><th class="kb-rechts">Menge</th><th class="kb-rechts">Einzeln</th><th class="kb-rechts">Gesamt</th></tr>
          {''.join(posten_teile) or keine_posten}
        </table></div>
        {notiz}
        {schritt}
        <div class="akte-schnell">{schnell}</div>
      </section>
      <div class="akte-bereiche">{bereiche}</div>
    </div>
    """


def _produktionsuebersicht(eintraege):
    """Mengen nach tatsächlich gespeicherter Produktbezeichnung und Variante."""
    mengen = {}
    for e in eintraege:
        if e.get("storniert"):
            continue
        for p in e.get("posten", []):
            key = (p.get("produkt") or "Ohne Bezeichnung", p.get("variante") or "")
            mengen[key] = mengen.get(key, 0) + float(p.get("menge") or 0)
    if not mengen:
        return ""
    zeilen = "".join(
        f'<li><span>{esc(produkt)}{(" · " + esc(variante)) if variante else ""}</span>'
        f'<strong>{esc(_zahltext(menge))}×</strong></li>'
        for (produkt, variante), menge in sorted(mengen.items(), key=lambda item: (item[0][0].casefold(), item[0][1].casefold()))
    )
    return f'<section class="kb-mengen"><h3>Bestellte Mengen am ausgewählten Tag (ohne Stornos)</h3><ul>{zeilen}</ul></section>'


def _zahltext(wert):
    return f"{int(wert)}" if float(wert).is_integer() else f"{wert:g}".replace(".", ",")


def seite_kalender(query_text, hinweise="", werkzeuge="", neu=None):
    """Monatsraster mit echten Auftragszahlen; ausgewählter Tag darunter."""
    heute = date.today()
    filter_ = _filter(query_text)
    erster, tag = _kalendertag(query_text)
    letzter = date(erster.year + (erster.month == 12), erster.month % 12 + 1, 1) - timedelta(days=1)
    vor_monat = erster - timedelta(days=1)
    nach_monat = letzter + timedelta(days=1)
    werte = kennzahlen()
    auftraege = _neu_merken(_gefilterte_auftraege(filter_, erster.isoformat(), letzter.isoformat()), neu)
    tage = {t: es for t, es in _gruppieren(auftraege) if t is not None and erster <= t <= letzter}
    if tag is None:
        tag = heute if erster <= heute <= letzter else erster
        # Der heutige Tag ist bewusst ausgewählt, auch wenn dort nichts ansteht.
    zusatz = dict(jahr=erster.year, monat=erster.month, tag=tag.isoformat())
    zellen = ['<span class="kb-kal-leerzelle" aria-hidden="true"></span>'] * erster.weekday()
    lauf = erster
    while lauf <= letzter:
        es = tage.get(lauf, [])
        n = len(es)
        klassen = ["kb-kal-tag"]
        if lauf == tag:
            klassen.append("ist-ausgewaehlt")
        if lauf == heute:
            klassen.append("ist-heute")
        if n:
            klassen.append("hat-auftraege")
        if lauf < heute and any(e["status"] == "offen" and not e.get("storniert") for e in es):
            klassen.append("hat-rueckstand")
        ziel = esc(_url(KALENDERPFAD, filter_, jahr=erster.year, monat=erster.month, tag=lauf.isoformat()))
        label = f"{_tag_text(lauf)}, {_anzahl_text(n)}"
        aktuell = ' aria-current="date"' if lauf == tag else ""
        zellen.append(
            f'<a class="{" ".join(klassen)}" data-tag="{lauf.isoformat()}" data-anzahl="{n}" href="{ziel}#kb-tagesdetails" '
            f'aria-label="{esc(label)}"{aktuell}>'
            f'<span class="kb-kal-zahl">{lauf.day}</span>'
            f'<span class="kb-kal-anzahl">{n if n else "–"}</span></a>'
        )
        lauf += timedelta(days=1)
    while len(zellen) % 7:
        zellen.append('<span class="kb-kal-leerzelle" aria-hidden="true"></span>')
    kopf = _kopf("Abholkalender", f"{_anzahl_text(sum(map(len, tage.values())))} im Monat",
                  "", _ansicht_reiter(filter_), "kalender")
    vor = esc(_url(KALENDERPFAD, filter_, jahr=vor_monat.year, monat=vor_monat.month))
    nach = esc(_url(KALENDERPFAD, filter_, jahr=nach_monat.year, monat=nach_monat.month))
    jetzt = esc(_url(KALENDERPFAD, filter_, jahr=heute.year, monat=heute.month, tag=heute.isoformat()))
    tagekopf = "".join(f'<span class="kb-kal-wochentag">{t}</span>' for t in WOCHENTAGE)
    kalender_html = (
        '<section class="kb-kal-karte" aria-label="Monatskalender">'
        '<div class="kb-kal-kopf">'
        f'<a class="kb-kal-pfeil" href="{vor}" aria-label="Vorheriger Monat">‹</a>'
        f'<h3>{MONATSNAMEN[erster.month-1]} {erster.year}</h3>'
        f'<a class="kb-kal-pfeil" href="{nach}" aria-label="Nächster Monat">›</a></div>'
        f'<div class="kb-kal-heute"><a class="button" href="{jetzt}">Heute</a><span>Anzahl der Aufträge je Tag</span></div>'
        f'<div class="kb-kal-raster">{tagekopf}{"".join(zellen)}</div></section>'
    )
    tag_auftraege = tage.get(tag, [])
    detail = (
        _tagesgruppe(tag, tag_auftraege, filter_, ansicht="kalender", **zusatz)
        + _produktionsuebersicht(tag_auftraege)
        if tag_auftraege else
        f'<section class="kb-tagesgruppe"><header class="kb-tageskopf"><h3>{esc(_tag_text(tag))}</h3><span>0 Aufträge</span></header><p class="vw-leer">Keine Aufträge für diesen Tag und Filter.</p></section>'
    )
    return (
        f'{_meldungen(query_text("msg"), query_text("error"))}{kopf}'
        f'{_terminwarnungen(werte)}{hinweise}{werkzeuge}'
        f'{_filterbereich(filter_, werte, KALENDERPFAD, **zusatz)}'
        f'{kalender_html}<div id="kb-tagesdetails" class="kb-tagesdetails">{detail}</div>'
    )


def karte_uebersicht():
    """Karte fuer die Startseite der Verwaltung."""
    werte = kennzahlen()
    naechste = naechste_abholungen(5)

    zeilen = []
    for eintrag in naechste:
        wann_text, wann_art = _wann(eintrag["abholdatum"])
        zeit = f" · {esc(zeit_anzeige(eintrag))}" if zeit_anzeige(eintrag) else ""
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

.kb-quelle{display:inline-block;margin-left:7px;padding:2px 8px;border-radius:4px;font-size:10px;
  font-weight:700;letter-spacing:.6px;text-transform:uppercase;vertical-align:1px;white-space:nowrap}
.kb-quelle.kb-q-webshop{background:var(--st-best-bg);color:var(--st-best-fg)}
.kb-quelle.kb-q-reservierung{background:var(--op-background);color:var(--op-muted)}
.kb-quelle.kb-q-eistonne{background:var(--st-ok-bg);color:var(--st-ok-fg)}
.kb-filter-quelle{margin-top:-6px}
.kb-filter-quelle .vw-chip{font-size:12px}

.kb-zellenwert{min-width:0;max-width:100%;overflow-wrap:anywhere;white-space:normal}
.kb-kundenkopf{display:flex;flex-wrap:wrap;align-items:center;gap:4px 7px;min-width:0}
.kb-kundenkopf a{min-width:0;overflow-wrap:anywhere;white-space:normal}
.kb-kundenkopf .kb-quelle{margin-left:0;flex:0 0 auto}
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

/* Aufträge: keine responsiv umgebauten Tabellen mehr. Echte Tagesgruppen mit einer
   zusammenhängenden, tastaturbedienbaren Auftragszeile und frei umbrechenden Texten. */
.kb-tagesliste,.kb-tagesdetails{display:grid;gap:14px;min-width:0;margin:0 0 20px}
.kb-tagesgruppe{min-width:0;border:1px solid var(--op-border);border-radius:var(--radius-xl,12px);background:var(--op-surface);overflow-wrap:anywhere;box-shadow:var(--shadow-tiny)}
.kb-tageskopf{display:flex;align-items:center;justify-content:space-between;gap:6px 12px;flex-wrap:wrap;padding:12px 16px;background:var(--op-brand);color:#fff;border-radius:var(--radius-xl,12px) var(--radius-xl,12px) 0 0}
.kb-tageskopf h3{margin:0;color:inherit;font-family:inherit;font-size:15px;font-weight:700;letter-spacing:0;text-transform:none;min-width:0}
.kb-tageskopf span{font-size:12px;font-weight:600;white-space:nowrap}
.kb-tag-ueberfaellig .kb-tageskopf,.kb-tag-ohne .kb-tageskopf{background:var(--st-fehler-bg);color:var(--st-fehler-fg);border-bottom:1px solid var(--st-fehler-rand)}
.kb-tag-heute .kb-tageskopf{background:var(--op-primary)}
.kb-tagesauftraege{min-width:0}
.kb-neu,.kb-neu-hinweis{background:var(--op-rose);border:2px solid var(--op-pfirsich);border-radius:var(--radius-xl,12px);padding:18px;margin:0 0 20px}
.kb-neu h3{margin:0;font-size:26px}
.kb-neu .kb-neu-text{margin:2px 0 12px;font-size:14px;color:var(--op-muted)}
.kb-neu-zeile{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px 16px;align-items:center;background:var(--op-surface);border-radius:var(--radius-lg,12px);padding:14px 16px;margin-top:8px;overflow-wrap:anywhere}
.kb-neu-zeile p{margin:4px 0 0;font-size:14px;color:var(--op-text)}
.kb-neu-zeile p.kb-neu-wann{font-size:13px;color:var(--op-muted)}
.kb-neu-name{font-size:16px;font-weight:700;color:var(--op-brand);text-decoration:none;margin-right:6px}
.kb-neu-name:hover{text-decoration:underline}
.kb-neu-schild{display:inline-block;padding:2px 9px;border-radius:4px;background:var(--op-text);color:var(--op-surface);border:2px solid var(--op-text);font-size:11px;font-weight:700;letter-spacing:.6px;vertical-align:1px}
.kb-neu-schild.kb-neu-halb{background:var(--op-surface);color:var(--op-text);letter-spacing:0}
.kb-neu-knoepfe{display:flex;gap:8px}
.kb-neu-hinweis{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px 16px;align-items:center}
.kb-neu-hinweis p{margin:0;font-weight:600}
@media(max-width:700px){
  .kb-neu,.kb-neu-hinweis{padding:14px}
  .kb-neu-zeile,.kb-neu-hinweis{grid-template-columns:minmax(0,1fr)}
  .kb-neu-knoepfe>*{flex:1 1 0;min-width:0}
  .kb-neu-knoepfe .button{width:100%}
}
a.kb-auftrag{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,max-content) 18px;gap:12px;align-items:center;padding:13px 16px;min-width:0;min-height:60px;color:var(--op-text);text-decoration:none;border-bottom:1px solid var(--op-border)}
a.kb-auftrag:last-child{border-bottom:0;border-radius:0 0 var(--radius-xl,12px) var(--radius-xl,12px)}
a.kb-auftrag:hover{background:var(--op-background)}
a.kb-auftrag:focus-visible{outline-offset:-3px}
.kb-auftrag-info,.kb-auftrag-rechts{display:flex;flex-direction:column;gap:5px;min-width:0;max-width:100%}
.kb-auftrag-name{display:block;color:var(--op-brand);font-weight:700;font-size:15px;line-height:1.35;overflow-wrap:anywhere;white-space:normal}
.kb-auftrag-posten{display:block;font-size:13px;line-height:1.4;color:var(--op-text);overflow-wrap:anywhere;white-space:normal}
.kb-auftrag-meta{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;min-width:0;font-size:12px;color:var(--op-muted)}
.kb-auftrag-meta .kb-quelle{margin:0;white-space:normal;overflow-wrap:anywhere}
.kb-zeit{font-weight:600}
.kb-auftrag-rechts{align-items:flex-end;text-align:right}
.kb-auftrag-summe{font-size:15px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;white-space:normal}
.kb-auftrag-pfeil{color:var(--op-muted);font-size:24px;text-align:right}
.kb-auftrag-rechts .kb-marke{max-width:100%;overflow-wrap:anywhere;white-space:normal;font-size:11px}
.kb-filterform{display:flex;align-items:flex-end;gap:8px;min-width:0}
.kb-filterform>div{min-width:0;display:grid;gap:4px}
.kb-suche-feld{flex:1 1 200px}
.kb-quelle-feld{flex:0 1 145px}
.kb-filterform input[type=search],.kb-filterform select{margin:0;width:100%;max-width:100%;min-width:0;min-height:44px}
.kb-filterform .button{min-height:44px;margin:0}
.kb-filter .vw-chip{min-height:40px;padding:6px 11px;max-width:100%;white-space:normal}
.kb-keine-auftraege,.kb-tagesgruppe>.vw-leer{padding:14px}
.kb-kal-karte{min-width:0;max-width:100%;border:1px solid var(--op-border);border-radius:var(--radius-xl,12px);background:var(--op-surface);padding:14px;margin:0 0 18px}
.kb-kal-kopf{display:grid;grid-template-columns:44px minmax(0,1fr) 44px;gap:8px;align-items:center;margin-bottom:8px;text-align:center}
.kb-kal-kopf h3{font-size:18px;margin:0;line-height:1.25;overflow-wrap:anywhere}
a.kb-kal-pfeil{display:grid;place-items:center;min-height:44px;border:1px solid var(--op-border);border-radius:8px;text-decoration:none;font-size:28px;line-height:1;color:var(--op-brand)}
.kb-kal-heute{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;justify-content:space-between;margin-bottom:12px;font-size:12px;color:var(--op-muted)}
.kb-kal-heute .button{margin:0;min-height:38px}
.kb-kal-raster{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px;min-width:0}
.kb-kal-wochentag{text-align:center;font-size:12px;font-weight:600;color:var(--op-muted);padding:4px 0}
a.kb-kal-tag{display:flex;flex-direction:column;justify-content:center;align-items:center;min-width:0;min-height:66px;gap:4px;padding:4px 1px;border:1px solid var(--op-border);border-radius:8px;background:var(--op-background);color:var(--op-text);font-variant-numeric:tabular-nums;text-decoration:none;line-height:1.15}
.kb-kal-tag .kb-kal-zahl{font-size:15px;font-weight:700}
.kb-kal-tag .kb-kal-anzahl{font-size:12px;font-weight:600;color:var(--op-muted);overflow-wrap:anywhere;max-width:100%;text-align:center}
a.kb-kal-tag.hat-auftraege{background:var(--op-selected);border-color:var(--op-primary)}
a.kb-kal-tag.hat-auftraege .kb-kal-anzahl{color:var(--op-brand)}
a.kb-kal-tag.hat-rueckstand{border-color:var(--st-fehler-fg)}
a.kb-kal-tag.ist-heute{box-shadow:inset 0 0 0 1px var(--op-primary)}
a.kb-kal-tag.ist-ausgewaehlt{background:var(--op-brand);color:#fff;border-color:var(--op-brand);box-shadow:none}
a.kb-kal-tag.ist-ausgewaehlt .kb-kal-anzahl{color:#fff}
.kb-kal-leerzelle{min-width:0}
.kb-tagesdetails{scroll-margin-top:12px}
.kb-mengen{padding:14px 16px;border:1px solid var(--op-border);background:var(--op-surface);border-radius:var(--radius-xl,12px);min-width:0}
.kb-mengen h3{font-size:15px;margin:0 0 8px}
.kb-mengen ul{margin:0;padding:0;list-style:none}
.kb-mengen li{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--op-border)}
.kb-mengen li:last-child{border:0}
.kb-mengen li span{min-width:0;overflow-wrap:anywhere}
.kb-mengen li strong{flex:0 0 auto;white-space:nowrap}
@media(max-width:700px){
  .kb-tageskopf{padding:10px 12px}
  .kb-tageskopf h3{font-size:14px}
  a.kb-auftrag{grid-template-columns:minmax(0,1fr) minmax(0,max-content) 12px;gap:6px;padding:12px 10px}
  .kb-auftrag-name{font-size:14px}
  .kb-auftrag-summe{font-size:13px}
  .kb-auftrag-rechts{max-width:140px}
  .kb-auftrag-rechts .kb-marke{padding:3px 7px;border-radius:12px;text-align:center;line-height:1.35}
  .kb-auftrag-pfeil{font-size:20px}
  .kb-filterform{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  .kb-filterform .kb-suche-feld{grid-column:1/-1}
  .kb-filterform .kb-quelle-feld{min-width:0}
  .kb-filterform .button{width:100%;white-space:normal}
  .kb-filter{gap:6px}
  .kb-filter .vw-chip{padding:5px 9px;min-height:40px}
  .kb-kal-karte{padding:9px}
  .kb-kal-raster{gap:3px}
  a.kb-kal-tag{min-height:52px;padding:3px 1px;gap:3px}
  .kb-kal-tag .kb-kal-zahl{font-size:14px}
  .kb-kal-tag .kb-kal-anzahl{font-size:11px}
  .kb-kal-wochentag{font-size:11px}
  .kb-tagesliste,.kb-tagesdetails{gap:12px}
}
@media(max-width:360px){
  .kb-kal-karte{padding:6px}
  .kb-kal-raster{gap:2px}
  .kb-kal-tag{border-radius:5px!important}
  .kb-auftrag-meta{font-size:11px}
}

@media(max-width:900px){
  .kb-spalten{grid-template-columns:1fr}
}
@media(max-width:700px){
  .kb-kacheln{grid-template-columns:repeat(2,1fr)}
  .kb-kachel{padding:13px 14px}
  .kb-kachel-zahl{font-size:24px}
  .kb-kacheln{min-width:0}
  .kb-suche input[type=search]{min-width:0;max-width:100%}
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
    abholung = f"{abholung} {zeit_anzeige(eintrag)}".strip()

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

