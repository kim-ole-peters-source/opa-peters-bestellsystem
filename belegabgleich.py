#!/usr/bin/env python3
"""AP10 – Buchhaltungsassistent: Belege den Bankbewegungen zuordnen und für den Steuerberater bereitstellen.

Das ist eine **Erweiterung der vorhandenen Buchhaltung** (``buchhaltung.py``), keine zweite Software. Sie bleibt Belegvorbereitung:
keine Finanzbuchhaltung, keine Kontierung, keine Umsatzsteuer-Voranmeldung, keine Auswertungen, keine Überweisungen. Der Steuerberater
bleibt für die eigentliche Buchführung zuständig.

Was hier liegt
* Schema-Ergänzungen (nur hinzufügen, mehrfach ausführbar) für Bankdateien, Zuordnungsprotokoll, Monatsstatus, Exportstände.
* Bankimport mit Originaldatei in der gemeinsamen Dokumentablage, sicher gelesen (kein XML mit Entitäten, begrenzte ZIP-Dateien).
* Zuordnung in fünf Klassen mit Begründung; Teil-, Sammel-, Skonto-, Gutschrift- und Vorauszahlungen; Schutz vor doppelter Vergabe.
* Fehlende Belege, Monatsstatus (organisatorisch, kein steuerlicher Abschluss), Steuerberater-Paket als ZIP.
* Gemeinsame Dokumentablage mit AP09 (ein Dokument, viele Verwendungen) und kontrollierte Übernahme des alten Archivs.

Die Buchhaltungsdatei gehört genau einem Unternehmen (``mandant_id``). Alle Seiten, Downloads, Exporte und Hintergrundläufe prüfen das zentral.
"""
import csv
import hashlib
import io
import itertools
import json
import os
import re
import threading
import zipfile
from datetime import datetime

import buchhaltung as bh
import mailbasis as mab

STAMM_UNTERNEHMEN = 1
MAX_BANKDATEI = 15 * 1024 * 1024
MAX_ZIP_EINTRAEGE = 60
MAX_ZIP_ENTPACKT = 60 * 1024 * 1024
MAX_ZEILEN = 200000
KONTEXT = threading.local()
IMPORT_SPERRE = threading.RLock()       # ein Import nach dem anderen (gleiche Datei zweimal gleichzeitig darf nichts doppeln)

KLASSEN = {
    "eindeutig": "eindeutig zugeordnet",
    "bestaetigt": "von Hand bestätigt",
    "wahrscheinlich": "wahrscheinlich – bitte bestätigen",
    "mehrere": "mehrere Belege möglich",
    "keiner": "kein passender Beleg",
    "ohne_beleg": "braucht keinen Beleg",
}
MONATSSTATUS = {
    "in_bearbeitung": "In Bearbeitung",
    "belege_fehlen": "Belege fehlen",
    "vollstaendig": "Vollständig vorbereitet",
    "uebergeben": "An Steuerberater übergeben",
}


class AbgleichFehler(Exception):
    """Verständliche Meldung für die Verwaltung – es wurde nichts geändert."""


class ImportHinweis(AbgleichFehler):
    """Die Datei lässt sich so nicht verarbeiten; der Text sagt, was stattdessen zu tun ist."""


# ---------------------------------------------------------------- Kontext

def setze_benutzer(name):
    KONTEXT.benutzer = (name or "").strip()


def wer():
    return getattr(KONTEXT, "benutzer", "") or "System"


def jetzt():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def euro(cent):
    return bh.betrag_text(cent) if cent is not None else "–"


def datum_de(iso):
    return bh.datum_de(iso) if iso else ""


# ---------------------------------------------------------------- Schema

def _spalte(con, tabelle, spalte, deklaration):
    if spalte not in {r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")}:
        con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {deklaration}")


def struktur(con):
    """Nur hinzufügen, mehrfach ausführbar. Keine bestehende Tabelle wird umgebaut oder geleert."""
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS bank_dateien (
            id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, doc_id INTEGER, sha256 TEXT NOT NULL,
            dateiname TEXT DEFAULT '', format TEXT DEFAULT '', konto_ids TEXT DEFAULT '', von TEXT DEFAULT '', bis TEXT DEFAULT '',
            neu INTEGER DEFAULT 0, doppelt INTEGER DEFAULT 0, importiert_am TEXT, importiert_von TEXT DEFAULT '',
            UNIQUE (unternehmen_id, sha256)
        );
        CREATE TABLE IF NOT EXISTS abgleich_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, zeit TEXT, benutzer TEXT DEFAULT '',
            aktion TEXT, buchung_id INTEGER, beleg_id INTEGER, betrag INTEGER, vorher TEXT DEFAULT '', nachher TEXT DEFAULT '', grund TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS abgleich_log_buchung ON abgleich_log(buchung_id);
        CREATE TABLE IF NOT EXISTS abgleich_abgelehnt (
            buchung_id INTEGER, beleg_id INTEGER, zeit TEXT, benutzer TEXT DEFAULT '', PRIMARY KEY (buchung_id, beleg_id)
        );
        CREATE TABLE IF NOT EXISTS export_staende (
            id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, monat TEXT NOT NULL, erstellt_am TEXT NOT NULL,
            erstellt_von TEXT DEFAULT '', dateiname TEXT, sha256 TEXT, groesse INTEGER, vollstaendig INTEGER DEFAULT 0, offene INTEGER DEFAULT 0,
            pfad TEXT DEFAULT '', inhalt TEXT DEFAULT ''
        );
        """
    )
    for tabelle, spalte, deklaration in (
        ("belege", "doc_id", "INTEGER"), ("belege", "xml_doc_id", "INTEGER"),
        ("konten", "waehrung", "TEXT DEFAULT 'EUR'"), ("konten", "aktiv", "INTEGER DEFAULT 1"),
        ("buchungen", "wertstellung", "TEXT DEFAULT ''"), ("buchungen", "waehrung", "TEXT DEFAULT 'EUR'"),
        ("buchungen", "referenz", "TEXT DEFAULT ''"), ("buchungen", "rechnungsnr_erkannt", "TEXT DEFAULT ''"),
        ("buchungen", "datei_id", "INTEGER"), ("buchungen", "klasse", "TEXT DEFAULT ''"), ("buchungen", "klasse_grund", "TEXT DEFAULT ''"),
        ("buchungen", "vorschlag_ids", "TEXT DEFAULT ''"), ("buchungen", "ohne_beleg_grund", "TEXT DEFAULT ''"), ("buchungen", "geaendert", "TEXT DEFAULT ''"), ("buchungen", "auto_gesperrt", "INTEGER DEFAULT 0"),
        ("zuordnung", "betrag", "INTEGER"), ("zuordnung", "erlass", "INTEGER DEFAULT 0"), ("zuordnung", "grund", "TEXT DEFAULT ''"),
        ("zuordnung", "bestaetigt_von", "TEXT DEFAULT ''"), ("zuordnung", "bestaetigt_am", "TEXT DEFAULT ''"),
        ("monate", "markiert", "TEXT DEFAULT ''"), ("monate", "markiert_am", "TEXT DEFAULT ''"), ("monate", "markiert_von", "TEXT DEFAULT ''"),
        ("monate", "geaendert_seit", "TEXT DEFAULT ''"), ("monate", "notiz", "TEXT DEFAULT ''"),
    ):
        _spalte(con, tabelle, spalte, deklaration)
    for tabelle in ("buchungen", "belege", "zuordnung", "konten", "importe", "monate", "positionen", "positionen_gelesen", "quellen", "quellen_gesehen",
                    "quellen_versuche", "regeln", "gelernt", "lieferanten", "anforderungen", "uebersprungen", "abhol_protokoll", "protokoll"):
        _spalte(con, tabelle, "unternehmen_id", "INTEGER NOT NULL DEFAULT 1")      # gleiche Ergänzung wie in mandanten.py (hier, damit sie nie fehlt)
    con.execute("CREATE INDEX IF NOT EXISTS belege_doc ON belege(doc_id)")
    if not bh.einstellung(con, "mandant_id"):
        bh.setze_einstellung(con, "mandant_id", STAMM_UNTERNEHMEN)
    if not bh.einstellung(con, "ap10_betrag_v1"):
        _betraege_nachtragen(con)
        bh.setze_einstellung(con, "ap10_betrag_v1", bh.jetzt_text())
    con.commit()


def _betraege_nachtragen(con):
    """Alte Zuordnungen hatten keinen Teilbetrag. Er wird einmal ergänzt (die Zuordnungen selbst bleiben unverändert)."""
    for bu in con.execute("SELECT DISTINCT buchung_id FROM zuordnung WHERE betrag IS NULL").fetchall():
        zeile = con.execute("SELECT betrag FROM buchungen WHERE id=?", (bu["buchung_id"],)).fetchone()
        if not zeile:
            continue
        rest = abs(zeile["betrag"] or 0)
        docs = con.execute("SELECT z.beleg_id, b.betrag, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=? ORDER BY z.beleg_id",
                           (bu["buchung_id"],)).fetchall()
        for d in docs:
            if d["dauer"] or d["betrag"] is None:
                teil = rest if len(docs) == 1 else 0
            else:
                teil = min(rest, abs(d["betrag"]))
            if not d["dauer"]:
                rest = max(0, rest - teil)
            con.execute("UPDATE zuordnung SET betrag=?, erlass=COALESCE(erlass,0) WHERE buchung_id=? AND beleg_id=?", (teil, bu["buchung_id"], d["beleg_id"]))


# ---------------------------------------------------------------- Mandantenbindung

def mandant(con=None):
    eigene = con is None
    con = con or bh.db()
    try:
        wert = bh.einstellung(con, "mandant_id", str(STAMM_UNTERNEHMEN))
    finally:
        if eigene:
            con.close()
    try:
        return int(wert)
    except (TypeError, ValueError):
        return STAMM_UNTERNEHMEN


def mandant_passt(unternehmen_id):
    """Die Buchhaltung gehört genau einem Unternehmen. Für jedes andere ist sie gesperrt."""
    try:
        return int(unternehmen_id) == mandant()
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- Protokoll

def _log(con, aktion, buchung_id=None, beleg_id=None, betrag=None, vorher="", nachher="", grund=""):
    con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, buchung_id, beleg_id, betrag, vorher, nachher, grund) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (mandant(con), jetzt(), wer(), aktion, buchung_id, beleg_id, betrag, str(vorher)[:500], str(nachher)[:500], str(grund)[:500]))
    bh.protokolliere(con, "zuordnung", f"{aktion}: Buchung {buchung_id} Beleg {beleg_id} – {grund or nachher}"[:300])
    if buchung_id:
        _nach_aenderung(con, buchung_id, aktion)


def _nach_aenderung(con, buchung_id, aktion=""):
    """Wurde ein Monat schon als vollständig/übergeben markiert und ändert sich danach etwas, bleibt das nachvollziehbar."""
    if aktion in ("monat_markiert", "export"):
        return
    bu = con.execute("SELECT datum FROM buchungen WHERE id=?", (buchung_id,)).fetchone()
    if not bu or not bu["datum"]:
        return
    monat = bu["datum"][:7]
    m = con.execute("SELECT markiert FROM monate WHERE monat=?", (monat,)).fetchone()
    if m and m["markiert"] in ("vollstaendig", "uebergeben"):
        con.execute("UPDATE monate SET geaendert_seit=? WHERE monat=?", (jetzt(), monat))
        con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, buchung_id, grund) VALUES (?,?,?,?,?,?)",
                    (mandant(con), jetzt(), wer(), "monat_geaendert", buchung_id, f"Änderung nach Markierung „{MONATSSTATUS.get(m['markiert'])}“ ({aktion})"))


def log_zu_buchung(con, buchung_id, limit=40):
    return con.execute("SELECT * FROM abgleich_log WHERE buchung_id=? ORDER BY id DESC LIMIT ?", (buchung_id, limit)).fetchall()


# ---------------------------------------------------------------- Beträge, Vorzeichen, Reste

def _vorzeichen(buchung_betrag, art):
    """+1: der Beleg wird mit dieser Zahlung bezahlt; -1: er mindert die Zahlung (z. B. Gutschrift bei einer Sammelzahlung)."""
    if (buchung_betrag or 0) < 0:
        return 1 if art == "ER" else -1
    return -1 if art == "ER" else 1


def beleg_offen(con, beleg, ausser_buchung=None):
    """Noch nicht zugeordneter Betrag eines Belegs in Cent (None = Betrag unbekannt oder Dauerbeleg ohne Grenze)."""
    if beleg["dauer"] or beleg["betrag"] is None:
        return None
    if ausser_buchung is None:
        z = con.execute("SELECT COALESCE(SUM(COALESCE(betrag,0)+COALESCE(erlass,0)),0) FROM zuordnung WHERE beleg_id=?", (beleg["id"],)).fetchone()[0]
    else:
        z = con.execute("SELECT COALESCE(SUM(COALESCE(betrag,0)+COALESCE(erlass,0)),0) FROM zuordnung WHERE beleg_id=? AND buchung_id != ?", (beleg["id"], ausser_buchung)).fetchone()[0]
    return abs(beleg["betrag"]) - z


def buchung_rest(con, bu):
    """Wie viel der Zahlung ist noch keinem Beleg zugeordnet (Cent, ≥ 0 heißt: es fehlt noch etwas)."""
    belegt = 0
    for z in con.execute("SELECT z.betrag, b.art FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)):
        belegt += _vorzeichen(bu["betrag"], z["art"]) * (z["betrag"] or 0)
    return abs(bu["betrag"] or 0) - belegt


def buchung_zustand(con, bu):
    """-> (zustand, rest_cent). Zustände: ohne_beleg, zugeordnet, unvollstaendig, vorschlag, offen."""
    if bu["status"] == "kein_beleg":
        return "ohne_beleg", 0
    n = con.execute("SELECT COUNT(*) FROM zuordnung WHERE buchung_id=?", (bu["id"],)).fetchone()[0]
    if n:
        rest = buchung_rest(con, bu)
        dauer = con.execute("SELECT 1 FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=? AND b.dauer=1", (bu["id"],)).fetchone()
        if dauer:
            return "zugeordnet", 0
        return ("zugeordnet", 0) if rest == 0 else ("unvollstaendig", rest)
    if bu["status"] == "vorschlag":
        return "vorschlag", abs(bu["betrag"] or 0)
    return "offen", abs(bu["betrag"] or 0)


# ---------------------------------------------------------------- Rechnungsnummer im Verwendungszweck

_NR_MIT_WORT = re.compile(r"(?:rechnung(?:s)?(?:\s*(?:nr|nummer))?\.?|rech\.?|rg\.?|re\.?|inv(?:oice)?\.?|beleg(?:nr)?\.?)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/\.]{3,24})", re.I)
_NR_FORM = re.compile(r"\b([A-Z]{1,4}[- ]?\d{4,}[A-Z0-9\-/]*)\b")


def rechnungsnr_erkennen(zweck):
    zweck = zweck or ""
    for m in _NR_MIT_WORT.finditer(zweck):
        kandidat = m.group(1).strip(" .-/")
        if re.search(r"\d", kandidat) and len(kandidat) >= 4:
            return kandidat[:40]
    m = _NR_FORM.search(zweck.upper())
    return m.group(1).strip()[:40] if m else ""


# ---------------------------------------------------------------- Bankimport

def sicher_xml(daten):
    """XML mit Dokumenttyp-/Entitätsdefinition wird nicht gelesen (Schutz vor Entitäts-Bomben und externen Verweisen)."""
    kopf = daten[:200000].lower()
    if b"<!doctype" in kopf or b"<!entity" in kopf:
        raise AbgleichFehler("Diese XML-Datei enthält Definitionen, die aus Sicherheitsgründen nicht gelesen werden. Bitte die Datei frisch aus dem Online-Banking exportieren.")
    return daten


def zip_pruefen(daten):
    """Begrenzt Anzahl und entpackte Größe, bevor eine ZIP-Datei gelesen wird."""
    try:
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            eintraege = z.infolist()
            if len(eintraege) > MAX_ZIP_EINTRAEGE or sum(e.file_size for e in eintraege) > MAX_ZIP_ENTPACKT:
                raise AbgleichFehler("Die ZIP-Datei ist ungewöhnlich groß oder enthält zu viele Dateien und wird nicht gelesen.")
            for e in eintraege:
                if e.filename.startswith("/") or ".." in e.filename.split("/"):
                    raise AbgleichFehler("Die ZIP-Datei enthält unzulässige Pfade und wird nicht gelesen.")
                if e.filename.lower().endswith(".xml"):
                    sicher_xml(z.read(e))
    except zipfile.BadZipFile:
        raise AbgleichFehler("Die ZIP-Datei ist beschädigt und lässt sich nicht öffnen.")


def format_erkennen(inhalt, dateiname):
    name = (dateiname or "").lower()
    if inhalt[:5] == b"%PDF-" or name.endswith(".pdf"):
        return "pdf"
    if inhalt[:2] == b"PK" or name.endswith(".zip"):
        return "camt-zip"
    if inhalt.lstrip()[:5] == b"<?xml" or name.endswith(".xml"):
        return "camt"
    if name.endswith((".csv", ".txt")) or b";" in inhalt[:2000] or b"," in inhalt[:2000]:
        return "csv"
    return "unbekannt"


PDF_HINWEIS = ("PDF-Kontoauszüge lassen sich nicht zuverlässig auslesen – Layout und Zahlen unterscheiden sich von Bank zu Bank, und ein Lesefehler "
               "würde unbemerkt falsche Beträge ergeben. Bitte im Online-Banking den Export als CAMT (XML, „CAMT.053“) oder als CSV wählen. "
               "Die PDF-Datei können Sie trotzdem als Beleg für den Steuerberater hochladen.")


def kontoauszug_importieren(inhalt, dateiname, konto_name="", benutzer=None, iban=""):
    with IMPORT_SPERRE:
        return _kontoauszug_importieren(inhalt, dateiname, konto_name, benutzer, iban)


def _kontoauszug_importieren(inhalt, dateiname, konto_name="", benutzer=None, iban=""):
    """Liest CSV oder CAMT, legt das **unveränderte Original** in der gemeinsamen Ablage ab und übernimmt die Bewegungen.

    Gleiche Datei zweimal: nichts passiert. Überlappende Zeiträume: schon vorhandene Zahlungen werden nicht doppelt angelegt, gleiche Zahlungen
    desselben Tages (gleicher Betrag, Partner, Zweck) bleiben getrennt, solange sie in einer Datei mehrfach vorkommen.
    -> dict(neu, doppelt, konten, schon_importiert, datei_id, format, von, bis)"""
    if benutzer is not None:
        setze_benutzer(benutzer)
    if len(inhalt) > MAX_BANKDATEI:
        raise AbgleichFehler("Die Datei ist zu groß (mehr als 15 MB).")
    fmt = format_erkennen(inhalt, dateiname)
    if fmt == "pdf":
        raise ImportHinweis(PDF_HINWEIS)
    if fmt == "unbekannt":
        raise ImportHinweis("Das Dateiformat wurde nicht erkannt. Unterstützt werden CSV und CAMT.053 (XML, auch als ZIP).")
    if fmt == "camt-zip":
        zip_pruefen(inhalt)
    elif fmt == "camt":
        sicher_xml(inhalt)
    sha = hashlib.sha256(inhalt).hexdigest()
    con = bh.db()
    try:
        uid = mandant(con)
        vorhanden = con.execute("SELECT * FROM bank_dateien WHERE unternehmen_id=? AND sha256=?", (uid, sha)).fetchone()
        if vorhanden:
            return {"neu": 0, "doppelt": vorhanden["neu"] + vorhanden["doppelt"], "konten": [], "schon_importiert": True, "datei_id": vorhanden["id"],
                    "format": fmt, "von": vorhanden["von"], "bis": vorhanden["bis"]}
    finally:
        con.close()
    try:
        pakete = bh.camt_lesen(inhalt) if fmt in ("camt", "camt-zip") else [("", bh.csv_lesen(inhalt))]
    except AbgleichFehler:
        raise
    except Exception as fehler:
        raise ImportHinweis(f"Die Datei konnte nicht gelesen werden ({fehler}). Bitte den Export aus dem Online-Banking prüfen.")
    if sum(len(b) for _i, b in pakete) > MAX_ZEILEN:
        raise AbgleichFehler("Die Datei enthält zu viele Zeilen.")
    if not any(b for _i, b in pakete):
        raise ImportHinweis("In der Datei wurden keine Buchungen gefunden. Bitte prüfen, ob es der richtige Export ist (Umsätze, nicht nur Saldo).")
    typ = "text/csv" if fmt == "csv" else "application/zip" if fmt == "camt-zip" else "application/xml"
    doc_id, _neu = mab.dokument_ablegen("buchhaltung", inhalt, dateiname or "kontoauszug", typ)
    con = bh.db()
    try:
        con.execute("BEGIN IMMEDIATE")
        uid = mandant(con)
        ergebnis = {"neu": 0, "doppelt": 0, "konten": [], "schon_importiert": False, "format": fmt}
        datei_id = con.execute("INSERT INTO bank_dateien (unternehmen_id, doc_id, sha256, dateiname, format, importiert_am, importiert_von) VALUES (?,?,?,?,?,?,?)",
                               (uid, doc_id, sha, (dateiname or "")[:200], fmt, jetzt(), wer())).lastrowid
        alle_daten = []
        for paket_iban, buchungen in pakete:
            if not buchungen:
                continue
            konto_id = _konto(con, konto_name, iban or paket_iban, fmt)
            ergebnis["konten"].append(konto_id)
            import_id = con.execute("INSERT INTO importe (konto_id, dateiname, neu, doppelt, erstellt) VALUES (?,?,0,0,?)", (konto_id, dateiname, bh.jetzt_text())).lastrowid
            gesehen, neu, doppelt = {}, 0, 0
            for b in buchungen:
                basis = f"{konto_id}|{b['datum']}|{b['betrag']}|{bh.schluessel_text(b['gegenpartei'])}|{bh.schluessel_text(b['zweck'])[:120]}|{b['ref']}"
                gesehen[basis] = gesehen.get(basis, 0) + 1
                schluessel = hashlib.sha1(f"{basis}|{gesehen[basis]}".encode()).hexdigest()
                if con.execute("SELECT 1 FROM buchungen WHERE schluessel=?", (schluessel,)).fetchone():
                    doppelt += 1
                    continue
                con.execute(
                    """INSERT INTO buchungen (konto_id, datum, betrag, gegenpartei, iban_gegen, zweck, schluessel, import_id, erstellt, wertstellung, waehrung,
                       referenz, rechnungsnr_erkannt, datei_id, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (konto_id, b["datum"], b["betrag"], (b["gegenpartei"] or "")[:200], (b["iban_gegen"] or "")[:40], (b["zweck"] or "")[:600], schluessel, import_id,
                     bh.jetzt_text(), b.get("valuta", "") or "", b.get("waehrung", "") or "EUR", (b.get("ref") or b.get("referenz") or "")[:80],
                     rechnungsnr_erkennen(b["zweck"]), datei_id, uid))
                neu += 1
                alle_daten.append(b["datum"])
            con.execute("UPDATE importe SET neu=?, doppelt=? WHERE id=?", (neu, doppelt, import_id))
            ergebnis["neu"] += neu
            ergebnis["doppelt"] += doppelt
        daten_alle = [b["datum"] for _i, buchungen in pakete for b in buchungen if b["datum"]]
        von, bis = (min(daten_alle), max(daten_alle)) if daten_alle else ("", "")
        con.execute("UPDATE bank_dateien SET konto_ids=?, von=?, bis=?, neu=?, doppelt=? WHERE id=?",
                    (",".join(str(k) for k in ergebnis["konten"]), von, bis, ergebnis["neu"], ergebnis["doppelt"], datei_id))
        ergebnis.update({"datei_id": datei_id, "von": von, "bis": bis})
        for monat_neu in {d[:7] for d in alle_daten if d}:
            m = con.execute("SELECT markiert FROM monate WHERE monat=?", (monat_neu,)).fetchone()
            if m and m["markiert"] in ("vollstaendig", "uebergeben") and ergebnis["neu"]:
                con.execute("UPDATE monate SET geaendert_seit=? WHERE monat=?", (jetzt(), monat_neu))
        bh.protokolliere(con, "import", f"Kontoauszug {dateiname} ({fmt}): {ergebnis['neu']} neu, {ergebnis['doppelt']} schon vorhanden, Original in der Ablage (Dokument {doc_id})")
        con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, grund) VALUES (?,?,?,?,?)",
                    (uid, jetzt(), wer(), "import", f"{dateiname}: {ergebnis['neu']} neu, {ergebnis['doppelt']} doppelt"))
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    abgleichen()
    return ergebnis


def _konto(con, name, iban, fmt):
    """Mehrere Bankkonten je Unternehmen: nach IBAN, sonst nach dem gewählten Namen. Eine CSV ohne IBAN braucht eine Kontoauswahl."""
    iban = re.sub(r"\s+", "", iban or "").upper()
    vorhandene = con.execute("SELECT COUNT(*) FROM konten").fetchone()[0]
    if not iban and not (name or "").strip() and vorhandene != 1:
        raise ImportHinweis("Bitte das Bankkonto auswählen oder einen Namen für ein neues Konto eintragen (die Datei enthält keine IBAN).")
    if not iban and not (name or "").strip():
        return con.execute("SELECT id FROM konten LIMIT 1").fetchone()["id"]
    if iban:
        z = con.execute("SELECT id FROM konten WHERE iban=?", (iban,)).fetchone()
        if z:
            return z["id"]
    if name:
        z = con.execute("SELECT id FROM konten WHERE name=?", (name,)).fetchone()
        if z:
            if iban:
                con.execute("UPDATE konten SET iban=? WHERE id=? AND (iban IS NULL OR iban='')", (iban, z["id"]))
            return z["id"]
    name = name or (f"Konto …{iban[-4:]}" if iban else "Bankkonto")
    return con.execute("INSERT INTO konten (name, iban, erstellt, unternehmen_id) VALUES (?,?,?,?)", (name, iban, bh.jetzt_text(), mandant(con))).lastrowid


# ---------------------------------------------------------------- Bewertung und Klassen

def _sichtbar(con):
    return con.execute("SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt','portal','unsicher') AND bar=0").fetchall()


def _passend(bu, b):
    if bu["betrag"] < 0:
        return b["art"] in ("ER", "GS")
    return b["art"] in ("AR", "GS")


def bekannte_bestaetigte(con):
    """Gelernt wird nur aus **bestätigten** Zuordnungen (von Hand oder bestätigt) – nie aus automatischen: Unsicheres wird so nicht von selbst sicher."""
    bekannt = {}
    for r in con.execute("SELECT bu.gegenpartei, bu.iban_gegen, b.lieferant FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id JOIN belege b ON b.id=z.beleg_id "
                         "WHERE z.art IN ('hand','bestaetigt')"):
        for key in (bh.schluessel_text(r["iban_gegen"] or ""), bh.schluessel_text(r["gegenpartei"] or "")):
            if key:
                bekannt.setdefault(key, set()).update(bh._woerter(r["lieferant"]))
    return bekannt


def _wirksam(con, b):
    """Der Beleg so, wie er jetzt zu vergleichen ist: mit dem noch offenen Betrag (Teilzahlungen sind schon abgezogen)."""
    d = dict(b)
    offen = beleg_offen(con, b)
    d["_offen"] = offen
    if offen is not None:
        d["betrag"] = offen if b["betrag"] is not None else None
    return d


def gruende_fuer(bu, b, bekannt):
    """Verständliche Begründung, warum dieser Beleg vorgeschlagen wird. -> (liste[(zeichen, text)], identitaet, betrag_genau)"""
    liste = []
    zweck = (bu["zweck"] or "") + " " + (bu["gegenpartei"] or "")
    zahl = abs(bu["betrag"] or 0)
    soll = abs(b["betrag"]) if b["betrag"] is not None else None
    identitaet = False
    if bh._nummer_passt(b["rechnungsnr"], zweck):
        liste.append(("ja", f"Die Rechnungsnummer {b['rechnungsnr']} steht im Verwendungszweck."))
        identitaet = True
    elif b["rechnungsnr"] and bu["rechnungsnr_erkannt"] and bh._nur_zeichen(bu["rechnungsnr_erkannt"]) != bh._nur_zeichen(b["rechnungsnr"]):
        liste.append(("nein", f"Im Verwendungszweck steht eine andere Rechnungsnummer ({bu['rechnungsnr_erkannt']}) als auf dem Beleg ({b['rechnungsnr']})."))
    genau = False
    if soll is None:
        liste.append(("hinweis", "Der Rechnungsbetrag konnte nicht gelesen werden."))
    elif zahl == soll:
        liste.append(("ja", f"Der Betrag stimmt genau: {euro(zahl)}."))
        genau = True
    elif soll and 0.96 * soll <= zahl < soll:
        liste.append(("hinweis", f"Die Zahlung ({euro(zahl)}) liegt {100 * (soll - zahl) / soll:.1f} % unter der Rechnung ({euro(soll)}) – Skonto?"))
    elif soll and zahl < soll:
        liste.append(("hinweis", f"Die Zahlung ({euro(zahl)}) ist kleiner als die Rechnung ({euro(soll)}) – Teilzahlung? Es blieben {euro(soll - zahl)} offen."))
    else:
        liste.append(("nein", f"Der Betrag weicht ab: Zahlung {euro(zahl)}, Rechnung {euro(soll)}."))
    lief = bh._woerter(b["lieferant"])
    if lief & bh._woerter(zweck):
        liste.append(("ja", f"Der Zahlungspartner passt zum Lieferanten „{b['lieferant']}“."))
        identitaet = True
    else:
        for key in (bh.schluessel_text(bu["iban_gegen"] or ""), bh.schluessel_text(bu["gegenpartei"] or "")):
            if key and lief & (bekannt or {}).get(key, set()):
                liste.append(("ja", "Früher von Hand bestätigt: Zahlungen an diesen Partner gehörten zu diesem Lieferanten."))
                identitaet = True
                break
        else:
            gegen = bh._woerter(bu["gegenpartei"])
            if lief and gegen and not (gegen & bh.ZAHLDIENSTE):
                liste.append(("nein", f"Der Zahlungspartner „{bu['gegenpartei']}“ passt nicht zum Lieferanten „{b['lieferant']}“."))
    try:
        tage = (datetime.strptime(bu["datum"], "%Y-%m-%d") - datetime.strptime(b["datum"], "%Y-%m-%d")).days
        if tage >= 0:
            liste.append(("ja" if tage <= 45 else "hinweis", f"Die Zahlung kam {tage} Tage nach dem Rechnungsdatum."))
        else:
            liste.append(("hinweis", f"Die Zahlung kam {-tage} Tage vor dem Rechnungsdatum – Vorauszahlung?"))
    except (ValueError, TypeError):
        pass
    return liste, identitaet, genau


def bewertete_kandidaten(con, bu, belege=None, bekannt=None, suche="", passt=None, mit_vergebenen=False):
    """Alle in Frage kommenden Belege mit Punkten und Begründung, beste zuerst."""
    belege = belege if belege is not None else _sichtbar(con)
    bekannt = bekannt if bekannt is not None else bekannte_bestaetigte(con)
    abgelehnt = {r["beleg_id"] for r in con.execute("SELECT beleg_id FROM abgleich_abgelehnt WHERE buchung_id=?", (bu["id"],))}
    schon = {r["beleg_id"] for r in con.execute("SELECT beleg_id FROM zuordnung WHERE buchung_id=?", (bu["id"],))}
    ergebnis = []
    for b in belege:
        if b["dauer"] or b["id"] in schon:
            continue
        if suche:
            text = " ".join([b["lieferant"], b["rechnungsnr"], bh.betrag_text(b["betrag"]), b["original_name"], b["mail_von"] or ""])
            if not (passt(text) if passt else bh.schluessel_text(suche) in bh.schluessel_text(text)):
                continue
        elif b["id"] in abgelehnt or not _passend(bu, b):
            continue
        w = _wirksam(con, b)
        if w["_offen"] is not None and w["_offen"] <= 0 and not mit_vergebenen:
            continue
        p = bh.punkte(bu, w, bekannt)
        if not suche and p < 40:
            continue
        gruende, identitaet, genau = gruende_fuer(bu, w, bekannt)
        ergebnis.append({"punkte": p, "beleg": b, "offen": w["_offen"], "gruende": gruende, "identitaet": identitaet,
                         "genau": genau or (b["betrag"] is None and bool(bh._nummer_passt(b["rechnungsnr"], (bu["zweck"] or "") + " " + (bu["gegenpartei"] or ""))))})
    ergebnis.sort(key=lambda x: (-x["punkte"], x["beleg"]["datum"] or ""))
    return ergebnis


def _sammelzahlung(con, bu, belege, bekannt):
    """Mehrere Rechnungen eines Partners, deren Beträge zusammen genau die Zahlung ergeben (Gutschriften mindern sie)."""
    zweck = (bu["zweck"] or "") + " " + (bu["gegenpartei"] or "")
    zahl = abs(bu["betrag"] or 0)
    kandidaten = []
    for b in belege:
        if b["dauer"] or not _passend(bu, b):
            continue
        offen = beleg_offen(con, b)
        if offen is None or offen <= 0:
            continue
        if bh._woerter(b["lieferant"]) & bh._woerter(zweck) or bh._nummer_passt(b["rechnungsnr"], zweck):
            kandidaten.append((b, offen))
    kandidaten.sort(key=lambda x: x[0]["datum"] or "")
    kandidaten = kandidaten[:10]
    if len(kandidaten) < 2:
        return None
    for groesse in range(2, min(6, len(kandidaten)) + 1):
        for kombi in itertools.combinations(kandidaten, groesse):
            if sum(_vorzeichen(bu["betrag"], b["art"]) * o for b, o in kombi) == zahl:
                alle_nummern = all(bh._nummer_passt(b["rechnungsnr"], zweck) for b, _o in kombi)
                return {"belege": [b for b, _o in kombi], "offen": [o for _b, o in kombi], "alle_nummern": alle_nummern}
    return None


def klassifizieren(con, bu, belege=None, bekannt=None):
    """Ergebnis: dict(klasse, auto, ids, punkte, gruende, betraege). Klassen: eindeutig, wahrscheinlich, mehrere, keiner."""
    belege = belege if belege is not None else _sichtbar(con)
    bekannt = bekannt if bekannt is not None else bekannte_bestaetigte(con)
    zahl = abs(bu["betrag"] or 0)
    kand = bewertete_kandidaten(con, bu, belege, bekannt)
    if kand:
        top = kand[0]
        rivalen = [c for c in kand[1:] if c["punkte"] >= 60 and c["punkte"] >= top["punkte"] - 20]
        sicher = (top["punkte"] >= 80 and top["identitaet"] and top["genau"] and not rivalen
                  and (top["offen"] is None or top["offen"] >= zahl) and not (top["beleg"]["art"] == "GS" and bu["betrag"] < 0))
        if sicher:
            return {"klasse": "eindeutig", "auto": True, "ids": [top["beleg"]["id"]], "punkte": top["punkte"], "gruende": top["gruende"]}
        if rivalen:
            gruppe = [top] + rivalen[:4]
            return {"klasse": "mehrere", "auto": False, "ids": [c["beleg"]["id"] for c in gruppe], "punkte": top["punkte"],
                    "gruende": [("hinweis", f"{len(gruppe)} Belege passen ähnlich gut (z. B. gleicher Betrag bei gleichem Lieferanten) – bitte den richtigen auswählen.")] + top["gruende"]}
        if top["punkte"] >= 40:
            sammel = None
            if not top["genau"]:
                sammel = _sammelzahlung(con, bu, belege, bekannt)
            if not sammel:
                return {"klasse": "wahrscheinlich", "auto": False, "ids": [top["beleg"]["id"]], "punkte": top["punkte"], "gruende": top["gruende"]}
    sammel = _sammelzahlung(con, bu, belege, bekannt)
    if sammel:
        nr = ", ".join(b["rechnungsnr"] or f"Beleg {b['id']}" for b in sammel["belege"])
        gruende = [("ja", f"Sammelzahlung: Die Rechnungen {nr} ergeben zusammen genau {euro(zahl)}.")]
        return {"klasse": "eindeutig" if sammel["alle_nummern"] else "wahrscheinlich", "auto": sammel["alle_nummern"], "ids": [b["id"] for b in sammel["belege"]],
                "punkte": 90 if sammel["alle_nummern"] else 60, "gruende": gruende
                + ([("ja", "Alle Rechnungsnummern stehen im Verwendungszweck.")] if sammel["alle_nummern"] else [("hinweis", "Nicht alle Rechnungsnummern stehen im Verwendungszweck – bitte bestätigen.")])}
    return {"klasse": "keiner", "auto": False, "ids": [], "punkte": 0, "gruende": [("nein", "Kein Beleg passt zu Betrag, Partner und Zweck dieser Zahlung.")]}


def _speichern_klasse(con, bu_id, k):
    status = "offen" if k["klasse"] == "keiner" else "vorschlag"
    con.execute("UPDATE buchungen SET klasse=?, klasse_grund=?, status=?, vorschlag_id=?, vorschlag_ids=?, vorschlag_punkte=? WHERE id=?",
                (k["klasse"], json.dumps(k["gruende"], ensure_ascii=False), status, k["ids"][0] if k["ids"] else None,
                 json.dumps(k["ids"]) if len(k["ids"]) > 1 or k["klasse"] == "mehrere" else "", k["punkte"], bu_id))


def abgleichen(nur_buchung=None):
    """Offene Zahlungen prüfen: Regeln, Dauerbelege, dann Klassen. Nur eindeutige Fälle werden von selbst zugeordnet. -> Anzahl automatisch zugeordnet"""
    con = bh.db()
    zugeordnet = 0
    try:
        con.execute("BEGIN IMMEDIATE")
        belege = _sichtbar(con)
        dauer = [b for b in belege if b["dauer"] and b["dauer_muster"]]
        bekannt = bekannte_bestaetigte(con)
        sql = "SELECT * FROM buchungen WHERE status IN ('offen','vorschlag')" + (" AND id=?" if nur_buchung else "")
        for bu in con.execute(sql, (nur_buchung,) if nur_buchung else ()).fetchall():
            regel = bh.regel_passt(con, bu)
            if regel:
                con.execute("UPDATE buchungen SET status='kein_beleg', regel_id=?, vorschlag_id=NULL, vorschlag_ids='', klasse='ohne_beleg', "
                            "ohne_beleg_grund=COALESCE(NULLIF(ohne_beleg_grund,''),'Regel: keine Belege für diesen Partner') WHERE id=?", (regel, bu["id"]))
                rg_ = con.execute("SELECT name FROM regeln WHERE id=?", (regel,)).fetchone()
                con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, buchung_id, vorher, nachher, grund) VALUES (?,?,?,?,?,?,?,?)",
                            (mandant(con), jetzt(), "automatisch (Regel)", "ohne_beleg", bu["id"], bu["status"], "kein_beleg",
                             f"Regel „{rg_['name'] if rg_ else regel}“: für diesen Zahlungspartner werden keine Einzelbelege verlangt"))
                continue
            text = bh.schluessel_text(bu["gegenpartei"] + " " + bu["zweck"])
            treffer = next((b for b in dauer if bh.schluessel_text(b["dauer_muster"]) and bh.schluessel_text(b["dauer_muster"]) in text), None)
            if treffer:
                _zuordnen_intern(con, bu, [(treffer, abs(bu["betrag"]), 0)], "dauer", "Dauerbeleg")
                zugeordnet += 1
                continue
            k = klassifizieren(con, bu, belege, bekannt)
            if k["auto"] and bu["auto_gesperrt"]:
                k = {**k, "auto": False, "klasse": "wahrscheinlich", "gruende": k["gruende"] + [("hinweis", "Diese Zahlung wurde von Hand bearbeitet – deshalb nur Vorschlag, keine automatische Zuordnung.")]}
            if k["auto"]:
                beleg_map = {b["id"]: b for b in belege}
                teile = []
                rest = abs(bu["betrag"])
                for bid in sorted(k["ids"], key=lambda i: 0 if _vorzeichen(bu["betrag"], beleg_map[i]["art"]) < 0 else 1):
                    b = beleg_map[bid]
                    offen = beleg_offen(con, b)
                    teil = offen if offen is not None else rest
                    teile.append((b, teil, 0))
                try:
                    _zuordnen_intern(con, bu, teile, "auto", "; ".join(t for _z, t in k["gruende"])[:300])
                    con.execute("UPDATE buchungen SET klasse='eindeutig', klasse_grund=? WHERE id=?", (json.dumps(k["gruende"], ensure_ascii=False), bu["id"]))
                    zugeordnet += 1
                    continue
                except AbgleichFehler:
                    k = {**k, "klasse": "wahrscheinlich", "auto": False}
            alt = (bu["klasse"], bu["vorschlag_id"])
            _speichern_klasse(con, bu["id"], k)
            if (k["klasse"], k["ids"][0] if k["ids"] else None) != alt and k["ids"]:
                con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, buchung_id, beleg_id, grund) VALUES (?,?,?,?,?,?,?)",
                            (mandant(con), jetzt(), "System", "vorschlag", bu["id"], k["ids"][0], f"{KLASSEN[k['klasse']]} ({k['punkte']} Punkte)"))
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return zugeordnet


# ---------------------------------------------------------------- Zuordnen, lösen, korrigieren

def _zuordnen_intern(con, bu, teile, art, grund="", erlaeuterung=""):
    """teile: [(beleg_row, betrag_cent, erlass_cent)]. Prüft Überzuordnung und schreibt Zuordnung + Protokoll."""
    zahl = abs(bu["betrag"] or 0)
    neue_ids = {b["id"] for b, _x, _y in teile}
    summe = 0
    for z in con.execute("SELECT z.beleg_id, z.betrag, b.art FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)).fetchall():
        if z["beleg_id"] not in neue_ids:
            summe += _vorzeichen(bu["betrag"], z["art"]) * (z["betrag"] or 0)
    for b, betrag, erlass in teile:
        if betrag < 0 or erlass < 0:
            raise AbgleichFehler("Beträge dürfen nicht negativ sein.")
        if not b["dauer"]:
            offen = beleg_offen(con, b, ausser_buchung=bu["id"])
            if offen is not None and betrag + erlass > offen:
                andere = con.execute("SELECT buchung_id, betrag FROM zuordnung WHERE beleg_id=? AND buchung_id != ?", (b["id"], bu["id"])).fetchall()
                wo = ", ".join(f"Buchung {a['buchung_id']} ({euro(a['betrag'])})" for a in andere) or "–"
                raise AbgleichFehler(f"Der Beleg {b['rechnungsnr'] or b['id']} ({b['lieferant']}) ist schon zugeordnet. Offen sind nur noch {euro(max(offen, 0))} – bereits vergeben an: {wo}.")
        summe += _vorzeichen(bu["betrag"], b["art"]) * betrag
    if summe > zahl:
        raise AbgleichFehler(f"Die Belege ergeben {euro(summe)}, die Zahlung beträgt aber nur {euro(zahl)}.")
    for b, betrag, erlass in teile:
        vorher = con.execute("SELECT betrag, erlass FROM zuordnung WHERE buchung_id=? AND beleg_id=?", (bu["id"], b["id"])).fetchone()
        con.execute(
            """INSERT INTO zuordnung (buchung_id, beleg_id, art, punkte, erstellt, betrag, erlass, grund, bestaetigt_von, bestaetigt_am)
               VALUES (?,?,?,100,?,?,?,?,?,?)
               ON CONFLICT(buchung_id, beleg_id) DO UPDATE SET art=excluded.art, betrag=excluded.betrag, erlass=excluded.erlass, grund=excluded.grund,
                   bestaetigt_von=excluded.bestaetigt_von, bestaetigt_am=excluded.bestaetigt_am""",
            (bu["id"], b["id"], art, bh.jetzt_text(), betrag, erlass, grund[:300], "" if art in ("auto", "dauer") else wer(), "" if art in ("auto", "dauer") else jetzt()))
        if b["betrag"] is None and not b["dauer"]:
            con.execute("UPDATE belege SET betrag=?, notiz=TRIM(notiz || ' Betrag aus der Zahlung übernommen.') WHERE id=?", (betrag, b["id"]))
        con.execute("UPDATE belege SET status='geprueft' WHERE id=? AND status='neu'", (b["id"],))
        con.execute("DELETE FROM abgleich_abgelehnt WHERE buchung_id=? AND beleg_id=?", (bu["id"], b["id"]))
        _log(con, {"auto": "auto_zugeordnet", "dauer": "auto_zugeordnet"}.get(art, "zugeordnet"), bu["id"], b["id"], betrag,
             vorher=(euro(vorher["betrag"]) if vorher else ""), nachher=euro(betrag) + (f" + Differenz {euro(erlass)}" if erlass else ""), grund=grund)
    con.execute("UPDATE buchungen SET status='zugeordnet', vorschlag_id=NULL, vorschlag_ids='', klasse=?, geaendert=? WHERE id=?",
                ("eindeutig" if art in ("auto", "dauer") else "bestaetigt", jetzt(), bu["id"]))


def zuordnen(buchung_id, beleg_ids, art="hand", betraege=None, erlass=None, grund="", benutzer=None):
    """Von Hand oder per Bestätigung zuordnen. Ohne Beträge: jeder Beleg bekommt seinen offenen Betrag, solange die Zahlung reicht (Teilzahlung,
    Sammelzahlung). ``erlass`` {beleg_id: cent} nimmt eine Differenz bewusst als Skonto/Abzug hin (Begründung nötig)."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    betraege, erlass = betraege or {}, erlass or {}
    con = bh.db()
    try:
        con.execute("BEGIN IMMEDIATE")
        bu = con.execute("SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone()
        if not bu:
            raise AbgleichFehler("Diese Zahlung gibt es nicht.")
        if not beleg_ids:
            raise AbgleichFehler("Bitte mindestens einen Beleg auswählen.")
        belege = []
        for bid in beleg_ids:
            b = con.execute("SELECT * FROM belege WHERE id=?", (int(bid),)).fetchone()
            if not b:
                raise AbgleichFehler("Ein ausgewählter Beleg existiert nicht.")
            belege.append(b)
        belege.sort(key=lambda b: 0 if _vorzeichen(bu["betrag"], b["art"]) < 0 else 1)
        # was die Zahlung schon für ANDERE Belege deckt (Zuordnungen zu den hier angegebenen Belegen werden ersetzt, zählen also nicht)
        ids_neu = {int(x["id"]) for x in belege}
        belegt_andere = sum(_vorzeichen(bu["betrag"], z["art"]) * (z["betrag"] or 0)
                            for z in con.execute("SELECT z.beleg_id, z.betrag, b.art FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (buchung_id,))
                            if z["beleg_id"] not in ids_neu)
        bereits = abs(bu["betrag"] or 0) - belegt_andere
        rest = bereits
        teile = []
        for b in belege:
            sign = _vorzeichen(bu["betrag"], b["art"])
            offen = beleg_offen(con, b, ausser_buchung=buchung_id)
            if offen is not None and offen <= 0 and sign > 0 and b["id"] not in betraege:
                andere = con.execute("SELECT buchung_id, betrag FROM zuordnung WHERE beleg_id=? AND buchung_id != ?", (b["id"], buchung_id)).fetchall()
                wo = ", ".join(f"Buchung {a['buchung_id']} ({euro(a['betrag'])})" for a in andere) or "–"
                raise AbgleichFehler(f"Der Beleg {b['rechnungsnr'] or b['id']} ({b['lieferant']}) ist schon zugeordnet und hat keinen offenen Betrag mehr – bereits vergeben an: {wo}.")
            if b["id"] in betraege:
                teil = int(betraege[b["id"]])
            elif offen is not None:
                teil = offen if sign < 0 else min(rest, max(offen, 0))
            else:
                teil = rest if sign > 0 else 0
            ers = int(erlass.get(b["id"], 0))
            if ers > 0 and not (grund or "").strip():
                raise AbgleichFehler("Für eine Differenz (z. B. Skonto) bitte eine kurze Begründung eintragen.")
            rest += -sign * teil
            teile.append((b, max(teil, 0), ers))
        _zuordnen_intern(con, bu, teile, art, grund)
        k = buchung_rest(con, con.execute("SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone())
        con.commit()
    except AbgleichFehler:
        con.rollback()
        raise
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    abgleichen()            # andere offene Zahlungen neu bewerten: der offene Betrag dieser Belege hat sich geändert
    return {"rest": k}


def bestaetigen(buchung_id, benutzer=None, skonto=False, grund=""):
    """Den angezeigten Vorschlag übernehmen (ein Beleg oder mehrere)."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    con = bh.db()
    try:
        bu = con.execute("SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone()
        if not bu:
            raise AbgleichFehler("Diese Zahlung gibt es nicht.")
        ids = json.loads(bu["vorschlag_ids"]) if bu["vorschlag_ids"] else ([bu["vorschlag_id"]] if bu["vorschlag_id"] else [])
        if not ids:
            raise AbgleichFehler("Es gibt keinen Vorschlag zu bestätigen.")
        if bu["klasse"] == "mehrere" and len(ids) > 1:
            raise AbgleichFehler("Mehrere Belege passen – bitte den richtigen Beleg auswählen.")
        erlass = {}
        if skonto and len(ids) == 1:
            b = con.execute("SELECT * FROM belege WHERE id=?", (ids[0],)).fetchone()
            offen = beleg_offen(con, b, ausser_buchung=buchung_id)
            if offen is not None and 0 < offen - abs(bu["betrag"]) <= 0.05 * abs(b["betrag"] or 0):
                erlass[b["id"]] = offen - abs(bu["betrag"])
    finally:
        con.close()
    return zuordnen(buchung_id, ids, art="bestaetigt", erlass=erlass, grund=grund or ("Skonto" if erlass else ""))


def loesen(buchung_id, beleg_id=None, grund="", benutzer=None):
    """Zuordnung lösen. Das Paar wird für die Automatik gesperrt, damit es nicht von selbst wiederkommt."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    con = bh.db()
    try:
        con.execute("BEGIN IMMEDIATE")
        zeilen = con.execute("SELECT * FROM zuordnung WHERE buchung_id=?" + (" AND beleg_id=?" if beleg_id else ""), (buchung_id, beleg_id) if beleg_id else (buchung_id,)).fetchall()
        if not zeilen:
            raise AbgleichFehler("Hier ist nichts zugeordnet.")
        for z in zeilen:
            con.execute("DELETE FROM zuordnung WHERE buchung_id=? AND beleg_id=?", (buchung_id, z["beleg_id"]))
            con.execute("INSERT OR REPLACE INTO abgleich_abgelehnt (buchung_id, beleg_id, zeit, benutzer) VALUES (?,?,?,?)", (buchung_id, z["beleg_id"], jetzt(), wer()))
            _log(con, "geloest", buchung_id, z["beleg_id"], z["betrag"], vorher=f"{z['betrag']}+{z['erlass'] or 0} ({z['art']})", nachher="", grund=grund)
        con.execute("UPDATE buchungen SET auto_gesperrt=1 WHERE id=?", (buchung_id,))
        if not con.execute("SELECT 1 FROM zuordnung WHERE buchung_id=?", (buchung_id,)).fetchone():
            con.execute("UPDATE buchungen SET status='offen', regel_id=NULL, klasse='', vorschlag_id=NULL, vorschlag_ids='' WHERE id=?", (buchung_id,))
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    abgleichen()


def korrigieren(buchung_id, alter_beleg_id, neue_beleg_ids, grund="", benutzer=None):
    """Falsche Zuordnung ersetzen: der alte Beleg wird gelöst (und für diese Zahlung gesperrt), die neuen werden bestätigt."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    loesen(buchung_id, alter_beleg_id, grund or "korrigiert")
    zuordnen(buchung_id, neue_beleg_ids, art="hand", grund=grund or "korrigiert")
    con = bh.db()
    try:
        _log(con, "korrigiert", buchung_id, alter_beleg_id, None, vorher=f"Beleg {alter_beleg_id}", nachher=f"Beleg {neue_beleg_ids}", grund=grund)
        con.commit()
    finally:
        con.close()


def ohne_beleg(buchung_id, grund, regel_muster="", benutzer=None):
    """Zahlung bewusst als „braucht keinen eigenen Beleg“ markieren – nur mit Begründung."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    grund = (grund or "").strip()
    if len(grund) < 3:
        raise AbgleichFehler("Bitte einen Grund angeben (z. B. „Privatentnahme“, „Bankgebühr“, „Umbuchung“).")
    con = bh.db()
    try:
        con.execute("BEGIN IMMEDIATE")
        bu = con.execute("SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone()
        if not bu:
            raise AbgleichFehler("Diese Zahlung gibt es nicht.")
        for z in con.execute("SELECT * FROM zuordnung WHERE buchung_id=?", (buchung_id,)).fetchall():
            _log(con, "geloest", buchung_id, z["beleg_id"], z["betrag"], vorher=f"{z['betrag']} ({z['art']})", grund="wird als „ohne Beleg“ markiert")
        con.execute("DELETE FROM zuordnung WHERE buchung_id=?", (buchung_id,))
        regel_id = None
        if regel_muster.strip():
            regel_id = con.execute("INSERT INTO regeln (name, muster, erstellt) VALUES (?,?,?)", (regel_muster.strip(), regel_muster.strip(), bh.jetzt_text())).lastrowid
        con.execute("UPDATE buchungen SET status='kein_beleg', klasse='ohne_beleg', ohne_beleg_grund=?, notiz=?, regel_id=?, vorschlag_id=NULL, vorschlag_ids='' WHERE id=?",
                    (grund[:300], grund[:300], regel_id, buchung_id))
        _log(con, "ohne_beleg", buchung_id, None, None, vorher=bu["status"], nachher="kein_beleg", grund=grund + (f" (Regel „{regel_muster.strip()}“)" if regel_muster.strip() else ""))
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    if regel_muster.strip():
        abgleichen()


def ohne_beleg_aufheben(buchung_id, benutzer=None):
    if benutzer is not None:
        setze_benutzer(benutzer)
    con = bh.db()
    try:
        con.execute("UPDATE buchungen SET status='offen', klasse='', ohne_beleg_grund='', regel_id=NULL, auto_gesperrt=1 WHERE id=? AND status='kein_beleg'", (buchung_id,))
        _log(con, "ohne_beleg_aufgehoben", buchung_id, None, None, vorher="kein_beleg", nachher="offen")
        con.commit()
    finally:
        con.close()
    abgleichen()


# ---------------------------------------------------------------- Listen

def bewegungen(monat="", konto_id=None, partner="", zustand="", suche="", limit=500):
    """Bankbewegungen mit Zustand und Rest. Filter: Monat, Konto, Zahlungspartner, Zuordnungszustand, Suche."""
    con = bh.db()
    try:
        sql, par = "SELECT bu.*, k.name AS konto_name FROM buchungen bu LEFT JOIN konten k ON k.id=bu.konto_id WHERE 1=1", []
        if monat:
            sql += " AND substr(bu.datum,1,7)=?"
            par.append(monat)
        if konto_id:
            sql += " AND bu.konto_id=?"
            par.append(int(konto_id))
        sql += " ORDER BY bu.datum DESC, bu.id DESC"
        zeilen = []
        p, s = bh.schluessel_text(partner), bh.schluessel_text(suche)
        for bu in con.execute(sql, par):
            if p and p not in bh.schluessel_text(bu["gegenpartei"]):
                continue
            if s and s not in bh.schluessel_text(" ".join([bu["gegenpartei"], bu["zweck"], bu["rechnungsnr_erkannt"] or "", bu["referenz"] or "", bh.betrag_text(bu["betrag"])])):
                continue
            z, rest = buchung_zustand(con, bu)
            if zustand and z != zustand:
                continue
            zeilen.append({"bu": bu, "zustand": z, "rest": rest})
            if len(zeilen) >= limit:
                break
        return zeilen
    finally:
        con.close()


def fehlende_belege(monat="", konto_id=None, partner="", suche=""):
    """Alle Zahlungen mit fehlendem oder unvollständigem Beleg, größte Beträge zuerst, mit früheren Versuchen und offenem Betrag."""
    con = bh.db()
    try:
        ergebnis = []
        for z in bewegungen(monat, konto_id, partner, "", suche, limit=5000):
            if z["zustand"] in ("ohne_beleg", "zugeordnet"):
                continue
            bu = z["bu"]
            versuche = con.execute("SELECT zeit, aktion, beleg_id, grund FROM abgleich_log WHERE buchung_id=? AND aktion IN ('vorschlag','geloest','korrigiert','zugeordnet','auto_zugeordnet') "
                                   "ORDER BY id DESC LIMIT 6", (bu["id"],)).fetchall()
            ergebnis.append({**z, "versuche": versuche})
        ergebnis.sort(key=lambda r: -r["rest"])
        return ergebnis
    finally:
        con.close()


# ---------------------------------------------------------------- Dokumente: Verwendung und gemeinsame Ablage

def dokument_verwendung(doc_id):
    """Wofür dasselbe Dokument gebraucht wird: Beleg der Buchhaltung, Lieferantenrechnung (AP09), Preisänderungen, Zahlungen, Exporte."""
    import datenbank as dbk
    ergebnis = {"belege": [], "rechnung": None, "preise": 0, "zahlungen": [], "exporte": 0}
    con = bh.db()
    try:
        for b in con.execute("SELECT * FROM belege WHERE doc_id=?", (doc_id,)).fetchall():
            ergebnis["belege"].append(b)
            for z in con.execute("SELECT z.*, bu.datum, bu.gegenpartei, bu.betrag AS bbetrag FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=?", (b["id"],)):
                ergebnis["zahlungen"].append(z)
        for r in con.execute("SELECT id, inhalt FROM export_staende"):
            try:
                if doc_id in json.loads(r["inhalt"] or "{}").get("docs", []):
                    ergebnis["exporte"] += 1
            except ValueError:
                continue
    finally:
        con.close()
    if mab.DB_PFAD:
        c2 = dbk.verbinden(mab.DB_PFAD)
        try:
            r = c2.execute("SELECT id, lieferant_name, rechnungsnummer, rechnungsdatum, status FROM rg_rechnungen WHERE dokument_id=?", (doc_id,)).fetchone() \
                if dbk.hat_tabelle(c2, "rg_rechnungen") else None
            if r:
                ergebnis["rechnung"] = r
                ergebnis["preise"] = c2.execute("SELECT COUNT(*) FROM rg_positionen WHERE rechnung_id=? AND status='uebernommen'", (r["id"],)).fetchone()[0]
        finally:
            c2.close()
    return ergebnis


def archiv_lage():
    """Wie viele Belege des alten Archivs sind schon in der gemeinsamen Ablage? (Nur Zählung, nichts wird verändert.)"""
    con = bh.db()
    try:
        alle = con.execute("SELECT COUNT(*) FROM belege WHERE datei != '' AND datei NOT LIKE 'doc:%'").fetchone()[0]
        uebernommen = con.execute("SELECT COUNT(*) FROM belege WHERE datei != '' AND datei NOT LIKE 'doc:%' AND doc_id IS NOT NULL").fetchone()[0]
        neu = con.execute("SELECT COUNT(*) FROM belege WHERE datei LIKE 'doc:%'").fetchone()[0]
        return {"alt_gesamt": alle, "alt_uebernommen": uebernommen, "alt_offen": alle - uebernommen, "neu_in_ablage": neu}
    finally:
        con.close()


def archiv_uebernehmen(benutzer=None, nur_pruefen=False):
    """Kontrollierte Übernahme des alten Belegarchivs in die gemeinsame Ablage: lesen, Prüfsumme gegen den gespeicherten Wert prüfen, ablegen,
    verknüpfen. Die alten Dateien und alle Zuordnungen bleiben unverändert; nichts wird gelöscht. -> dict(uebernommen, schon, fehlt, abweichend)"""
    if benutzer is not None:
        setze_benutzer(benutzer)
    bilanz = {"uebernommen": 0, "schon": 0, "fehlt": [], "abweichend": []}
    con = bh.db()
    try:
        for b in con.execute("SELECT * FROM belege WHERE datei != '' AND datei NOT LIKE 'doc:%' ORDER BY id").fetchall():
            if b["doc_id"]:
                bilanz["schon"] += 1
                continue
            pfad = os.path.realpath(os.path.join(bh.ARCHIV, b["datei"]))
            if not pfad.startswith(os.path.realpath(bh.ARCHIV) + os.sep) or not os.path.isfile(pfad):
                bilanz["fehlt"].append(b["id"])
                continue
            with open(pfad, "rb") as f:
                daten = f.read()
            if hashlib.sha256(daten).hexdigest() != b["sha256"]:
                bilanz["abweichend"].append(b["id"])
                continue
            if nur_pruefen:
                bilanz["uebernommen"] += 1
                continue
            typ = b["mime"] or {".pdf": "application/pdf", ".xml": "application/xml"}.get(os.path.splitext(pfad)[1].lower(), "application/octet-stream")
            doc_id, _n = mab.dokument_ablegen("buchhaltung", daten, b["original_name"] or os.path.basename(pfad), typ)
            xml_doc = None
            if b["xml_datei"] and not b["xml_datei"].startswith("doc:"):
                xp = os.path.realpath(os.path.join(bh.ARCHIV, b["xml_datei"]))
                if xp.startswith(os.path.realpath(bh.ARCHIV) + os.sep) and os.path.isfile(xp):
                    with open(xp, "rb") as f:
                        xml_doc, _n2 = mab.dokument_ablegen("buchhaltung", f.read(), os.path.basename(xp), "application/xml")
            con.execute("UPDATE belege SET doc_id=?, xml_doc_id=COALESCE(?, xml_doc_id) WHERE id=?", (doc_id, xml_doc, b["id"]))
            bilanz["uebernommen"] += 1
        if not nur_pruefen:
            _log(con, "archiv_uebernommen", None, None, None, nachher=f"{bilanz['uebernommen']} übernommen, {len(bilanz['fehlt'])} Datei fehlt, {len(bilanz['abweichend'])} Prüfsumme abweichend")
        con.commit()
    finally:
        con.close()
    return bilanz


def rechnungen_abgleichen(benutzer="System"):
    """Ein Dokument, eine Ablage: Rechnungen aus AP09 werden als Belege der Buchhaltung sichtbar (für die Zahlungszuordnung), und Belege der Buchhaltung
    werden für die Preispflege (AP09) eingelesen. Nichts wird doppelt abgelegt – beide verweisen auf dasselbe Dokument. -> (zu_belegen, zu_rechnungen)"""
    import datenbank as dbk
    import rechnungen as rg
    if not mab.DB_PFAD:
        return 0, 0
    uid = mandant()
    zu_belegen = zu_rechnungen = 0
    c2 = dbk.verbinden(mab.DB_PFAD)
    try:
        rechnungen = c2.execute("SELECT r.id, r.dokument_id, d.pfad, d.dateiname FROM rg_rechnungen r JOIN doc_ablage d ON d.id=r.dokument_id "
                                "WHERE r.unternehmen_id=? AND d.bereich='buchhaltung'", (uid,)).fetchall()
    finally:
        c2.close()
    con = bh.db()
    try:
        bekannt = {r["doc_id"] for r in con.execute("SELECT doc_id FROM belege WHERE doc_id IS NOT NULL")}
        shas = {r["sha256"] for r in con.execute("SELECT sha256 FROM belege")}
    finally:
        con.close()
    for r in rechnungen:
        if r["dokument_id"] in bekannt:
            continue
        pfad = os.path.realpath(r["pfad"])
        if not pfad.startswith(os.path.realpath(mab.ABLAGE) + os.sep) or not os.path.isfile(pfad):
            continue
        with open(pfad, "rb") as f:
            daten = f.read()
        if hashlib.sha256(daten).hexdigest() in shas:
            _verknuepfen(hashlib.sha256(daten).hexdigest(), r["dokument_id"])
            continue
        endung = os.path.splitext(r["dateiname"] or "")[1].lower()
        mime = "application/pdf" if daten[:5] == b"%PDF-" else "application/xml"
        bid, neu, _g = bh.beleg_anlegen(daten, r["dateiname"] or f"rechnung{endung}", mime, "Rechnungen (Preispflege)", None, None, "auto", True, vorgaben={"ohne_pruefung": True})
        if bid and neu:
            zu_belegen += 1
    con = bh.db()
    try:
        offene = con.execute("SELECT * FROM belege WHERE doc_id IS NOT NULL AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND art IN ('ER','GS') AND bar=0 "
                             "AND (lower(datei) LIKE '%.pdf' OR lower(datei) LIKE '%.xml')").fetchall()
    finally:
        con.close()
    c2 = dbk.verbinden(mab.DB_PFAD)
    try:
        vorhanden = {r["dokument_id"] for r in c2.execute("SELECT dokument_id FROM rg_rechnungen WHERE unternehmen_id=?", (uid,))}
        gesehen = {r["dokument_id"] for r in c2.execute("SELECT dokument_id FROM rg_gesehen WHERE unternehmen_id=?", (uid,))}
        for b in offene:
            if b["doc_id"] in vorhanden or b["doc_id"] in gesehen:
                continue
            pfad = bh.beleg_pfad(b)
            if not pfad:
                continue
            with open(pfad, "rb") as f:
                daten = f.read()
            try:
                with dbk.transaktion(c2):
                    rid, neu, _m = rg.erfassen(c2, uid, daten, b["original_name"] or os.path.basename(pfad), benutzer, quelle="buchhaltung")
                    c2.execute("INSERT OR REPLACE INTO rg_gesehen (unternehmen_id, dokument_id, ergebnis, zeit) VALUES (?,?,?,?)", (uid, b["doc_id"], f"rechnung:{rid}", jetzt()))
                if neu:
                    zu_rechnungen += 1
            except rg.RgFehler as f:
                with dbk.transaktion(c2):
                    c2.execute("INSERT OR REPLACE INTO rg_gesehen (unternehmen_id, dokument_id, ergebnis, zeit) VALUES (?,?,?,?)", (uid, b["doc_id"], "keine_rechnung: " + str(f)[:150], jetzt()))
            except Exception:
                continue
    finally:
        c2.close()
    return zu_belegen, zu_rechnungen


def _verknuepfen(sha, doc_id):
    con = bh.db()
    try:
        con.execute("UPDATE belege SET doc_id=? WHERE sha256=? AND doc_id IS NULL", (doc_id, sha))
        con.commit()
    finally:
        con.close()


# ---------------------------------------------------------------- Monatsstatus

def monat_zahlen(monat, konto_id=None):
    con = bh.db()
    try:
        z = {"gesamt": 0, "zugeordnet": 0, "ohne_beleg": 0, "unvollstaendig": 0, "vorschlag": 0, "offen": 0, "offen_betrag": 0}
        sql, par = "SELECT * FROM buchungen WHERE substr(datum,1,7)=?", [monat]
        if konto_id:
            sql += " AND konto_id=?"
            par.append(int(konto_id))
        for bu in con.execute(sql, par).fetchall():
            zustand, rest = buchung_zustand(con, bu)
            z["gesamt"] += 1
            z[zustand] += 1
            if zustand in ("offen", "vorschlag", "unvollstaendig"):
                z["offen_betrag"] += rest
        z["fehlend"] = z["offen"] + z["vorschlag"] + z["unvollstaendig"]
        z["fortschritt"] = round(100 * (z["zugeordnet"] + z["ohne_beleg"]) / z["gesamt"]) if z["gesamt"] else 0
        return z
    finally:
        con.close()


def monat_status(monat):
    z = monat_zahlen(monat)
    con = bh.db()
    try:
        m = con.execute("SELECT * FROM monate WHERE monat=?", (monat,)).fetchone()
    finally:
        con.close()
    markiert = (m["markiert"] if m else "") or ""
    geaendert = (m["geaendert_seit"] if m else "") or ""
    if z["gesamt"] == 0:
        status = "in_bearbeitung"
    elif z["fehlend"]:
        status = "belege_fehlen"
    elif markiert == "uebergeben" and not geaendert:
        status = "uebergeben"
    elif markiert in ("vollstaendig", "uebergeben") and not geaendert:
        status = "vollstaendig"
    else:
        status = "in_bearbeitung"
    return {"monat": monat, "status": status, "text": MONATSSTATUS[status], "zahlen": z, "markiert": markiert, "markiert_am": (m["markiert_am"] if m else "") or "",
            "geaendert_seit": geaendert, "notiz": (m["notiz"] if m else "") or "",
            "hinweis": ("Seit der Markierung wurde etwas geändert – bitte erneut prüfen und das Paket neu erstellen." if geaendert else "")}


def monat_markieren(monat, wert, benutzer=None, notiz=""):
    """Organisatorischer Status. ``vollstaendig`` geht nur ohne offene Zahlungen; ``uebergeben`` hält fest, dass das Paket weitergegeben wurde. Kein steuerlicher Abschluss."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    if wert not in ("", "vollstaendig", "uebergeben"):
        raise AbgleichFehler("Unbekannter Status.")
    z = monat_zahlen(monat)
    if wert in ("vollstaendig", "uebergeben") and z["fehlend"]:
        raise AbgleichFehler(f"Der Monat ist noch nicht vollständig: {z['fehlend']} Zahlung(en) ohne vollständigen Beleg. Erst zuordnen oder begründet als „ohne Beleg“ markieren.")
    if wert in ("vollstaendig", "uebergeben") and not z["gesamt"]:
        raise AbgleichFehler("In diesem Monat gibt es noch keine Bankbewegungen.")
    con = bh.db()
    try:
        vorher = con.execute("SELECT markiert FROM monate WHERE monat=?", (monat,)).fetchone()
        con.execute("""INSERT INTO monate (monat, markiert, markiert_am, markiert_von, geaendert_seit, notiz) VALUES (?,?,?,?,'',?)
                       ON CONFLICT(monat) DO UPDATE SET markiert=excluded.markiert, markiert_am=excluded.markiert_am, markiert_von=excluded.markiert_von,
                       geaendert_seit='', notiz=CASE WHEN excluded.notiz != '' THEN excluded.notiz ELSE monate.notiz END,
                       abgeschlossen_am=CASE WHEN excluded.markiert='uebergeben' THEN excluded.markiert_am ELSE NULL END""",
                    (monat, wert, jetzt(), wer(), notiz[:300]))
        con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, grund, vorher, nachher) VALUES (?,?,?,?,?,?,?)",
                    (mandant(con), jetzt(), wer(), "monat_markiert", f"Monat {monat}", (vorher["markiert"] if vorher else "") or "in Bearbeitung", wert or "in Bearbeitung"))
        con.commit()
    finally:
        con.close()


# ---------------------------------------------------------------- Steuerberater-Paket

def _dateiname_sicher(text, laenge=60):
    text = re.sub(r"[^\w.\- ]", "_", text or "", flags=re.UNICODE).strip(" ._")
    return (text or "datei")[:laenge]


def _csv(kopf, zeilen):
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";", lineterminator="\r\n")
    w.writerow(kopf)
    w.writerows(zeilen)
    return ("﻿" + puffer.getvalue()).encode("utf-8")


def _zahl_de(cent):
    return f"{(cent or 0) / 100:.2f}".replace(".", ",")


def steuerberater_paket(monat, benutzer=None, firma=""):
    """Monats-ZIP: 01_Kontoauszuege, 02_Bankbewegungen, 03_Zugeordnete_Belege, 04_Zuordnungsuebersicht, 05_Fehlende_Belege.
    Originale unverändert, jedes Dokument nur einmal, jede Bewegung bis zum Beleg nachvollziehbar. Unvollständige Monate sind als solche gekennzeichnet.
    -> (zip_bytes, dateiname, info)"""
    if benutzer is not None:
        setze_benutzer(benutzer)
    if not re.match(r"^\d{4}-\d{2}$", monat or ""):
        raise AbgleichFehler("Bitte einen Monat im Format JJJJ-MM wählen.")
    erstellt = datetime.now()
    con = bh.db()
    try:
        zahlen = monat_zahlen(monat)
        konten = {r["id"]: r for r in con.execute("SELECT * FROM konten")}
        buchungen = con.execute("SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", (monat,)).fetchall()
        vollstaendig = zahlen["fehlend"] == 0 and zahlen["gesamt"] > 0
        suffix = "" if vollstaendig else "_UNVOLLSTAENDIG"
        wurzel = f"Buchhaltung_{_dateiname_sicher(firma or 'Unternehmen', 30)}_{monat}{suffix}/"
        zip_name = f"Steuerberater_{monat}{suffix}_erstellt_{erstellt.strftime('%Y-%m-%d_%H%M%S')}.zip"
        puffer = io.BytesIO()
        namen, pruefsummen, doc_je_beleg, doc_dateien = set(), [], {}, {}

        def eindeutig(ordner, name):
            basis, endung = os.path.splitext(name)
            n, kandidat = 2, name
            while f"{ordner}{kandidat}" in namen:
                kandidat = f"{basis}_{n}{endung}"
                n += 1
            namen.add(f"{ordner}{kandidat}")
            return kandidat

        with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
            def schreibe(pfad_im_zip, daten):
                z.writestr(wurzel + pfad_im_zip, daten)
                pruefsummen.append((pfad_im_zip, hashlib.sha256(daten).hexdigest(), len(daten)))

            # 01 Kontoauszüge: die unveränderten Originale
            datei_ids = sorted({b["datei_id"] for b in buchungen if b["datei_id"]})
            for d in con.execute(f"SELECT * FROM bank_dateien WHERE id IN ({','.join('?' * len(datei_ids)) or 'NULL'}) ORDER BY id", datei_ids).fetchall():
                pfad = bh.doc_pfad(d["doc_id"])
                if pfad:
                    with open(pfad, "rb") as f:
                        daten = f.read()
                    name = eindeutig("01_Kontoauszuege/", f"{_dateiname_sicher(d['dateiname'], 80)}")
                    schreibe("01_Kontoauszuege/" + name, daten)
            # 03 Belege (jedes Dokument nur einmal)
            zuordnungen = {}
            for zu in con.execute("SELECT z.*, b.lieferant, b.rechnungsnr, b.betrag AS belegbetrag, b.datum AS belegdatum, b.art AS belegart, b.dauer, b.id AS bid FROM zuordnung z JOIN belege b ON b.id=z.beleg_id "
                                  "WHERE z.buchung_id IN (SELECT id FROM buchungen WHERE substr(datum,1,7)=?)", (monat,)).fetchall():
                zuordnungen.setdefault(zu["buchung_id"], []).append(zu)
            gebraucht = sorted({zu["beleg_id"] for lst in zuordnungen.values() for zu in lst})
            fehlende_dateien = []
            for bid in gebraucht:
                b = con.execute("SELECT * FROM belege WHERE id=?", (bid,)).fetchone()
                pfad = bh.beleg_pfad(b)
                if not pfad:
                    fehlende_dateien.append(bid)
                    continue
                schluessel = b["doc_id"] or f"b{bid}"
                if schluessel in doc_dateien:
                    doc_je_beleg[bid] = doc_dateien[schluessel]
                    continue
                with open(pfad, "rb") as f:
                    daten = f.read()
                endung = os.path.splitext(pfad)[1] or os.path.splitext(b["datei"] or "")[1] or ".pdf"
                name = eindeutig("03_Zugeordnete_Belege/", f"BELEG-{bid:05d}_{_dateiname_sicher(b['lieferant'], 30)}_{_dateiname_sicher(b['rechnungsnr'], 25)}{endung}")
                schreibe("03_Zugeordnete_Belege/" + name, daten)
                doc_dateien[schluessel] = name
                doc_je_beleg[bid] = name
                xml = bh.beleg_pfad(b, xml=True)
                if xml:
                    with open(xml, "rb") as f:
                        schreibe("03_Zugeordnete_Belege/" + os.path.splitext(name)[0] + ".xml", f.read())
            if not doc_dateien:
                schreibe("03_Zugeordnete_Belege/KEINE_BELEGDATEIEN.txt", "In diesem Monat sind keine Belegdateien zugeordnet (oder sie waren nicht lesbar).\r\nSiehe 04_Zuordnungsuebersicht und 05_Fehlende_Belege.".encode("utf-8"))
            if not datei_ids:
                schreibe("01_Kontoauszuege/KEINE_DATEIEN.txt", "Für diesen Monat liegen keine importierten Bankdateien vor.".encode("utf-8"))
            # 02 Bewegungen und 04 Zuordnungsübersicht
            bewegung_zeilen, uebersicht, fehlend = [], [], []
            for nr, bu in enumerate(buchungen, 1):
                zustand, rest = buchung_zustand(con, bu)
                lst = zuordnungen.get(bu["id"], [])
                dateien = ", ".join(doc_je_beleg.get(zu["beleg_id"], f"(Datei fehlt: Beleg {zu['beleg_id']})") for zu in lst)
                text = {"zugeordnet": "Beleg zugeordnet", "ohne_beleg": "braucht keinen Beleg", "unvollstaendig": "TEILWEISE belegt", "vorschlag": "BELEG FEHLT (nur Vorschlag)", "offen": "BELEG FEHLT"}[zustand]
                hinweise = []
                if zustand == "unvollstaendig":
                    hinweise.append(f"offen: {euro(rest)}")
                if zustand == "ohne_beleg":
                    hinweise.append(f"Grund: {bu['ohne_beleg_grund'] or bu['notiz'] or 'Regel'}")
                konto = konten.get(bu["konto_id"])
                bewegung_zeilen.append([nr, konto["name"] if konto else "", datum_de(bu["datum"]), datum_de(bu["wertstellung"]), _zahl_de(bu["betrag"]), bu["waehrung"] or "EUR",
                                        bu["gegenpartei"], bu["zweck"], bu["rechnungsnr_erkannt"], bu["referenz"], text, dateien, _zahl_de(rest) if rest else "", "; ".join(hinweise)])
                if lst:
                    for zu in lst:
                        diff = []
                        if zu["erlass"]:
                            diff.append(f"Differenz/Skonto {euro(zu['erlass'])} ({zu['grund'] or 'ohne Begründung'})")
                        offen_beleg = None if zu["dauer"] or zu["belegbetrag"] is None else abs(zu["belegbetrag"]) - sum(
                            (x["betrag"] or 0) + (x["erlass"] or 0) for x in con.execute("SELECT betrag, erlass FROM zuordnung WHERE beleg_id=?", (zu["beleg_id"],)))
                        if offen_beleg:
                            diff.append(f"Teilzahlung – Beleg noch offen: {euro(offen_beleg)}")
                        if len(lst) > 1:
                            diff.append(f"Sammelzahlung ({len(lst)} Belege)")
                        if zu["belegart"] == "GS":
                            diff.append("Gutschrift")
                        uebersicht.append([nr, datum_de(bu["datum"]), _zahl_de(bu["betrag"]), bu["gegenpartei"], zu["beleg_id"], doc_je_beleg.get(zu["beleg_id"], ""),
                                           zu["lieferant"], zu["rechnungsnr"], datum_de(zu["belegdatum"]), _zahl_de(zu["belegbetrag"]) if zu["belegbetrag"] is not None else "",
                                           _zahl_de(zu["betrag"]), {"auto": "automatisch", "dauer": "Dauerbeleg", "hand": "von Hand", "bestaetigt": "bestätigt"}.get(zu["art"], zu["art"]),
                                           _zahl_de(rest) if rest else "", "; ".join(diff)])
                else:
                    uebersicht.append([nr, datum_de(bu["datum"]), _zahl_de(bu["betrag"]), bu["gegenpartei"], "", "", "", "", "", "", "", text, _zahl_de(rest) if rest else "", "; ".join(hinweise)])
                if zustand in ("offen", "vorschlag", "unvollstaendig"):
                    fehlend.append((rest, [nr, datum_de(bu["datum"]), konto["name"] if konto else "", _zahl_de(bu["betrag"]), bu["gegenpartei"], bu["zweck"][:200],
                                           _zahl_de(rest), "teilweise belegt" if zustand == "unvollstaendig" else "kein Beleg", bu["notiz"] or ""]))
            fehlend.sort(key=lambda x: -x[0])

            # 06 Vorgänge ohne separaten Beleg: wer hat wann mit welcher Begründung entschieden
            ohne_zeilen = []
            for nr, bu in enumerate(buchungen, 1):
                if bu["status"] != "kein_beleg":
                    continue
                lg = con.execute("SELECT * FROM abgleich_log WHERE buchung_id=? AND aktion='ohne_beleg' ORDER BY id DESC LIMIT 1", (bu["id"],)).fetchone()
                konto = konten.get(bu["konto_id"])
                ohne_zeilen.append([nr, konto["name"] if konto else "", datum_de(bu["datum"]), bu["gegenpartei"], _zahl_de(bu["betrag"]), bu["waehrung"] or "EUR", bu["zweck"][:200],
                                    bu["ohne_beleg_grund"] or (lg["grund"] if lg else "") or "(keine Begründung gespeichert)",
                                    lg["benutzer"] if lg and lg["benutzer"] else "(nicht protokolliert)", lg["zeit"] if lg else "(nicht protokolliert)",
                                    "Regel" if bu["regel_id"] else "von Hand"])
            kopf_o = ["Bewegung Nr.", "Konto", "Buchungsdatum", "Zahlungspartner", "Betrag", "Währung", "Verwendungszweck", "Begründung (kein separater Beleg)",
                      "Entschieden von", "Entscheidungszeitpunkt", "Art der Entscheidung"]
            schreibe(f"06_Vorgaenge_ohne_Beleg/Vorgaenge_ohne_Beleg_{monat}.csv", _csv(kopf_o, ohne_zeilen))

            # 04 Verrechnung je Zahlung: Zahlbetrag = Rechnungen − Gutschriften (angerechnet) + offener Rest; Skonto/Differenz getrennt
            verr_zeilen = []
            for nr, bu in enumerate(buchungen, 1):
                lst = zuordnungen.get(bu["id"], [])
                if not lst or bu["status"] == "kein_beleg":
                    continue
                zahl = abs(bu["betrag"] or 0)
                rechn = sum((zu["betrag"] or 0) for zu in lst if zu["belegart"] != "GS")
                gut = sum((zu["betrag"] or 0) for zu in lst if zu["belegart"] == "GS")
                erl = sum((zu["erlass"] or 0) for zu in lst)
                rest = zahl - (rechn - gut)
                gs_belege = ", ".join(f"{zu['rechnungsnr'] or zu['bid']} ({_zahl_de(zu['betrag'])})" for zu in lst if zu["belegart"] == "GS")
                stimmt = "ja" if rest >= 0 and rest == buchung_rest(con, bu) and (rechn - gut + rest) == zahl else "NEIN"
                verr_zeilen.append([nr, datum_de(bu["datum"]), bu["gegenpartei"], _zahl_de(zahl), _zahl_de(rechn), _zahl_de(gut), gs_belege, _zahl_de(erl),
                                    _zahl_de(rechn - gut), _zahl_de(rest), stimmt,
                                    "Rechnungen − Gutschriften = angerechnete Zahlung; Skonto/Differenz mindert nur den Rechnungsbetrag, nicht die Zahlung"])
            kopf_v = ["Bewegung Nr.", "Datum", "Zahlungspartner", "Zahlungsbetrag", "Angerechnet auf Rechnungen", "Verrechnete Gutschriften (abgezogen)", "Gutschrift(en)",
                      "Bestätigte Differenz/Skonto (zusätzlich zum Rechnungsbetrag)", "Zuordnung gesamt (Rechnungen − Gutschriften)", "Offener Rest der Zahlung", "Rechnung stimmt (Zahlung = Zuordnung + Rest)", "Erläuterung"]
            schreibe(f"04_Zuordnungsuebersicht/Verrechnung_{monat}.csv", _csv(kopf_v, verr_zeilen))

            # 04 Belegverlauf: Teilzahlungen eines Belegs über alle Monate
            verlauf = []
            for bid in gebraucht:
                b = con.execute("SELECT * FROM belege WHERE id=?", (bid,)).fetchone()
                alle = con.execute("SELECT z.*, bu.datum AS bdatum, bu.gegenpartei AS bpartner FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=? ORDER BY bu.datum, bu.id", (bid,)).fetchall()
                if len(alle) < 2 and not any(a["erlass"] for a in alle):
                    continue
                summe = 0
                for a in alle:
                    summe += (a["betrag"] or 0) + (a["erlass"] or 0)
                    verlauf.append([bid, b["lieferant"], b["rechnungsnr"], "Gutschrift" if b["art"] == "GS" else "Rechnung", _zahl_de(abs(b["betrag"])) if b["betrag"] is not None else "",
                                    datum_de(a["bdatum"]), a["bdatum"][:7], "ja" if a["bdatum"][:7] == monat else "anderer Monat", a["bpartner"], _zahl_de(a["betrag"]), _zahl_de(a["erlass"]),
                                    _zahl_de(abs(b["betrag"]) - summe) if b["betrag"] is not None else ""])
            kopf_l = ["Beleg-ID", "Lieferant/Kunde", "Rechnungsnr.", "Art", "Belegbetrag", "Zahlungsdatum", "Zahlungsmonat", "In diesem Monat", "Zahlungspartner", "Angerechnet", "Differenz/Skonto", "Beleg danach noch offen"]
            schreibe(f"04_Zuordnungsuebersicht/Belegverlauf_Teilzahlungen_{monat}.csv", _csv(kopf_l, verlauf))
            kopf_b = ["Nr.", "Konto", "Buchungsdatum", "Wertstellung", "Betrag", "Währung", "Zahlungspartner", "Verwendungszweck", "Rechnungsnr. (erkannt)", "Bankreferenz", "Status", "Beleg-Datei(en)", "Offener Betrag", "Hinweis"]
            schreibe(f"02_Bankbewegungen/Bankbewegungen_{monat}.csv", _csv(kopf_b, bewegung_zeilen))
            kopf_u = ["Bewegung Nr.", "Buchungsdatum", "Betrag Zahlung", "Zahlungspartner", "Beleg-ID", "Beleg-Datei im Paket", "Lieferant/Kunde", "Rechnungsnr.", "Rechnungsdatum", "Rechnungsbetrag",
                      "Zugeordneter Betrag", "Art der Zuordnung", "Offener Rest der Zahlung", "Hinweise (Teilzahlung, Differenz, Sammelzahlung)"]
            schreibe(f"04_Zuordnungsuebersicht/Zuordnungsuebersicht_{monat}.csv", _csv(kopf_u, uebersicht))
            kopf_f = ["Bewegung Nr.", "Datum", "Konto", "Betrag", "Zahlungspartner", "Verwendungszweck", "Offener Betrag", "Art", "Notiz"]
            schreibe(f"05_Fehlende_Belege/Fehlende_Belege_{monat}.csv", _csv(kopf_f, [f[1] for f in fehlend]))
            try:
                pdf = bh._pdf_liste(f"Fehlende Belege {monat}", f"{len(fehlend)} Zahlung(en) ohne vollständigen Beleg · Stand {erstellt.strftime('%d.%m.%Y %H:%M')}",
                                    ["Nr.", "Datum", "Betrag", "Zahlungspartner", "Verwendungszweck", "Offen", "Art"],
                                    [[f[1][0], f[1][1], f[1][3], f[1][4], f[1][5], f[1][6], f[1][7]] for f in fehlend], [12, 22, 24, 55, 95, 24, 35])
                schreibe(f"05_Fehlende_Belege/Fehlende_Belege_{monat}.pdf", pdf)
                pdf2 = bh._pdf_liste(f"Zuordnungsübersicht {monat}", f"Stand {erstellt.strftime('%d.%m.%Y %H:%M')}",
                                     ["Nr.", "Datum", "Betrag", "Partner", "Beleg", "Rechnungsnr.", "Zugeordnet", "Art", "Hinweis"],
                                     [[u[0], u[1], u[2], u[3], u[5], u[7], u[10], u[11], u[13]] for u in uebersicht], [10, 20, 22, 45, 55, 28, 22, 24, 60])
                schreibe(f"04_Zuordnungsuebersicht/Zuordnungsuebersicht_{monat}.pdf", pdf2)
                pdf3 = bh._pdf_liste(f"Vorgänge ohne separaten Beleg {monat}",
                                     f"{len(ohne_zeilen)} Bankbewegung(en) bewusst ohne eigenen Beleg · Stand {erstellt.strftime('%d.%m.%Y %H:%M')} · bitte stichprobenartig prüfen",
                                     ["Nr.", "Datum", "Partner", "Betrag", "Verwendungszweck", "Begründung", "Entschieden von", "Zeitpunkt"],
                                     [[o[0], o[2], o[3], o[4], o[6], o[7], o[8], o[9]] for o in ohne_zeilen], [10, 20, 40, 20, 65, 55, 32, 32])
                schreibe(f"06_Vorgaenge_ohne_Beleg/Vorgaenge_ohne_Beleg_{monat}.pdf", pdf3)
                pdf4 = bh._pdf_liste(f"Verrechnung der Zahlungen {monat}",
                                     "Zahlung = Rechnungen − Gutschriften + offener Rest · Skonto/Differenz getrennt ausgewiesen",
                                     ["Nr.", "Datum", "Partner", "Zahlung", "Rechnungen", "Gutschriften", "Skonto/Diff.", "Zuordnung ges.", "Rest", "stimmt"],
                                     [[v[0], v[1], v[2], v[3], v[4], v[5], v[7], v[8], v[9], v[10]] for v in verr_zeilen], [10, 20, 55, 22, 24, 24, 22, 28, 20, 14])
                schreibe(f"04_Zuordnungsuebersicht/Verrechnung_{monat}.pdf", pdf4)
                pdf5 = bh._pdf_liste(f"Belegverlauf – Teilzahlungen {monat}", "Alle Zahlungen eines Belegs, auch aus anderen Monaten",
                                     ["Beleg", "Lieferant", "Rechnungsnr.", "Art", "Belegbetrag", "Zahlung am", "Monat", "Angerechnet", "Skonto", "danach offen"],
                                     [[v[0], v[1], v[2], v[3], v[4], v[5], v[7], v[9], v[10], v[11]] for v in verlauf], [12, 45, 30, 20, 24, 22, 24, 24, 20, 24])
                schreibe(f"04_Zuordnungsuebersicht/Belegverlauf_Teilzahlungen_{monat}.pdf", pdf5)
            except Exception:
                pass            # ohne PDF-Werkzeug bleibt es bei den CSV-Dateien
            status = "VOLLSTÄNDIG vorbereitet" if vollstaendig else f"UNVOLLSTÄNDIG – {zahlen['fehlend']} Zahlung(en) ohne vollständigen Beleg" if zahlen["gesamt"] else "KEINE Bankbewegungen in diesem Monat"
            lies = [f"Belegpaket {monat}" + (f" – {firma}" if firma else ""), "",
                    f"Erstellt: {erstellt.strftime('%d.%m.%Y %H:%M:%S')} von {wer()}",
                    f"Stand der Vorbereitung: {status}",
                    f"Bankbewegungen: {zahlen['gesamt']} · zugeordnet: {zahlen['zugeordnet']} · ohne Beleg nötig: {zahlen['ohne_beleg']} · teilweise belegt: {zahlen['unvollstaendig']} · offen: {zahlen['offen'] + zahlen['vorschlag']}",
                    "", "Inhalt:",
                    "  01_Kontoauszuege        die Bankdateien unverändert, so wie sie importiert wurden",
                    "  02_Bankbewegungen       alle Bewegungen des Monats mit Status und Beleg-Datei",
                    "  03_Zugeordnete_Belege   die zugeordneten Originalbelege (jedes Dokument nur einmal)",
                    "  04_Zuordnungsuebersicht welche Zahlung zu welchem Beleg gehört (mit Teilzahlungen, Differenzen, Sammelzahlungen)",
                    "  05_Fehlende_Belege      Zahlungen ohne oder mit unvollständigem Beleg",
                    "  06_Vorgaenge_ohne_Beleg Zahlungen, die bewusst ohne separaten Beleg geführt werden – mit Begründung, Benutzer und Zeitpunkt (bitte prüfen)",
                    "  04 – Verrechnung_*      je Zahlung: Rechnungen − Gutschriften + offener Rest = Zahlungsbetrag; Skonto/Differenz getrennt",
                    "  04 – Belegverlauf_*     Teilzahlungen eines Belegs über mehrere Monate",
                    "  Pruefsummen.txt         SHA-256 jeder Datei im Paket", "",
                    "Hinweise:", "  Das ist eine Vorbereitung der Belege, keine Buchführung. Eine Kontierung oder Steuerberechnung ist nicht enthalten.",
                    "  Es wird keine Konformität mit DATEV oder GoBD behauptet; die steuerliche Prüfung liegt beim Steuerberater.",
                    "  „Vollständig vorbereitet“ heißt nur: zu jeder Zahlung ist ein Beleg zugeordnet oder bewusst keiner verlangt. Das ist NICHT gleichbedeutend mit steuerrechtlicher Vollständigkeit.",
                    f"  Vorgänge ohne separaten Beleg in diesem Monat: {len(ohne_zeilen)} (siehe 06_Vorgaenge_ohne_Beleg) – diese Entscheidungen hat der Betrieb getroffen, nicht das Programm; bitte prüfen."]
            if fehlende_dateien:
                lies.append(f"  ACHTUNG: Für {len(fehlende_dateien)} zugeordnete(n) Beleg(e) war die Datei nicht lesbar (Beleg-ID {', '.join(map(str, fehlende_dateien[:10]))}).")
            if not vollstaendig:
                lies.insert(3, "*** DIESER MONAT IST NICHT VOLLSTÄNDIG – siehe 05_Fehlende_Belege ***")
            z.writestr(wurzel + "LIES_MICH.txt", "\n".join(lies).encode("utf-8"))
            z.writestr(wurzel + "Pruefsummen.txt", "\n".join(f"{h}  {p}  ({g} Bytes)" for p, h, g in pruefsummen).encode("utf-8"))
        daten = puffer.getvalue()
        info = {"monat": monat, "vollstaendig": vollstaendig, "offene": zahlen["fehlend"], "zahlen": zahlen, "belege": len(doc_dateien), "dateien": len(pruefsummen) + 2,
                "dateiname": zip_name, "belege_ids": gebraucht, "fehlende_dateien": fehlende_dateien}
        return daten, zip_name, info
    finally:
        con.close()


def export_festhalten(monat, daten, dateiname, info, benutzer=None):
    """Speichert die erzeugte Version (Zeitpunkt, Prüfsumme, Vollständigkeit) – so ist jede Version später identifizierbar."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    ordner = os.path.join(bh.BASIS, "export")
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, dateiname)
    with open(pfad, "wb") as f:
        f.write(daten)
    os.chmod(pfad, 0o640)
    con = bh.db()
    try:
        con.execute("INSERT INTO export_staende (unternehmen_id, monat, erstellt_am, erstellt_von, dateiname, sha256, groesse, vollstaendig, offene, pfad, inhalt) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (mandant(con), monat, jetzt(), wer(), dateiname, hashlib.sha256(daten).hexdigest(), len(daten), 1 if info["vollstaendig"] else 0, info["offene"], dateiname,
                     json.dumps({"belege_ids": info["belege_ids"], "docs": [d for d in _doc_ids(info["belege_ids"])]})))
        con.execute("INSERT INTO abgleich_log (unternehmen_id, zeit, benutzer, aktion, grund) VALUES (?,?,?,?,?)",
                    (mandant(con), jetzt(), wer(), "export", f"{dateiname} ({'vollständig' if info['vollstaendig'] else str(info['offene']) + ' offen'})"))
        con.commit()
    finally:
        con.close()


def _doc_ids(beleg_ids):
    if not beleg_ids:
        return []
    con = bh.db()
    try:
        return [r["doc_id"] for r in con.execute(f"SELECT doc_id FROM belege WHERE id IN ({','.join('?' * len(beleg_ids))}) AND doc_id IS NOT NULL", beleg_ids)]
    finally:
        con.close()


def export_staende(monat=None):
    con = bh.db()
    try:
        return con.execute("SELECT * FROM export_staende" + (" WHERE monat=?" if monat else "") + " ORDER BY id DESC", (monat,) if monat else ()).fetchall()
    finally:
        con.close()


def export_datei(stand_id):
    """Eine früher erzeugte Version – nur aus dem Exportordner, nur mit gültiger Prüfsumme."""
    con = bh.db()
    try:
        s = con.execute("SELECT * FROM export_staende WHERE id=?", (int(stand_id),)).fetchone()
    finally:
        con.close()
    if not s:
        raise AbgleichFehler("Diese Version gibt es nicht.")
    ordner = os.path.realpath(os.path.join(bh.BASIS, "export"))
    pfad = os.path.realpath(os.path.join(ordner, s["pfad"]))
    if not pfad.startswith(ordner + os.sep) or not os.path.isfile(pfad):
        raise AbgleichFehler("Die Datei dieser Version ist nicht mehr vorhanden.")
    with open(pfad, "rb") as f:
        daten = f.read()
    if hashlib.sha256(daten).hexdigest() != s["sha256"]:
        raise AbgleichFehler("Die Datei dieser Version stimmt nicht mehr mit ihrer Prüfsumme überein und wird nicht ausgegeben.")
    return daten, s["dateiname"]


# ---------------------------------------------------------------- Weitere Handgriffe

def ablehnen(buchung_id, benutzer=None):
    """Vorschlag verwerfen: die vorgeschlagenen Belege werden für diese Zahlung gesperrt und die Zahlung neu bewertet."""
    if benutzer is not None:
        setze_benutzer(benutzer)
    con = bh.db()
    try:
        bu = con.execute("SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone()
        if not bu:
            raise AbgleichFehler("Diese Zahlung gibt es nicht.")
        ids = json.loads(bu["vorschlag_ids"]) if bu["vorschlag_ids"] else ([bu["vorschlag_id"]] if bu["vorschlag_id"] else [])
        if not ids:
            raise AbgleichFehler("Es gibt keinen Vorschlag zu verwerfen.")
        for bid in ids:
            con.execute("INSERT OR REPLACE INTO abgleich_abgelehnt (buchung_id, beleg_id, zeit, benutzer) VALUES (?,?,?,?)", (buchung_id, bid, jetzt(), wer()))
            _log(con, "abgelehnt", buchung_id, bid, None, vorher=KLASSEN.get(bu["klasse"], ""), grund="Vorschlag verworfen")
        con.execute("UPDATE buchungen SET auto_gesperrt=1 WHERE id=?", (buchung_id,))
        con.commit()
    finally:
        con.close()
    abgleichen()


def notiz_speichern(buchung_id, text, benutzer=None):
    if benutzer is not None:
        setze_benutzer(benutzer)
    con = bh.db()
    try:
        alt = con.execute("SELECT notiz FROM buchungen WHERE id=?", (buchung_id,)).fetchone()
        if not alt:
            raise AbgleichFehler("Diese Zahlung gibt es nicht.")
        con.execute("UPDATE buchungen SET notiz=? WHERE id=?", ((text or "").strip()[:500], buchung_id))
        _log(con, "notiz", buchung_id, None, None, vorher=alt["notiz"] or "", nachher=(text or "").strip()[:500])
        con.commit()
    finally:
        con.close()


def beleg_hochladen_und_zuordnen(buchung_id, inhalt, dateiname, benutzer=None):
    """Beleg direkt zur Zahlung hochladen: ablegen (gemeinsame Ablage), lesen, zuordnen. -> (beleg_id, neu, meldung)"""
    if benutzer is not None:
        setze_benutzer(benutzer)
    endung = os.path.splitext(dateiname or "")[1].lower()
    mime = {".pdf": "application/pdf", ".xml": "application/xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(endung)
    if not mime:
        raise AbgleichFehler("Erlaubt sind PDF, XML, JPG, PNG und WEBP.")
    if len(inhalt) > 11 * 1024 * 1024:
        raise AbgleichFehler("Die Datei ist zu groß (mehr als 11 MB).")
    if mime == "application/xml":
        sicher_xml(inhalt)
    bid, neu, grund = bh.beleg_anlegen(inhalt, dateiname, mime, "Upload zur Zahlung", None, None, "auto", True, vorgaben={"ohne_pruefung": True})
    if not bid:
        raise AbgleichFehler(f"Die Datei wurde nicht als Beleg übernommen: {grund}")
    zuordnen(buchung_id, [bid], art="hand", grund="direkt hochgeladen")
    return bid, neu, "Beleg übernommen und zugeordnet." if neu else "Dieser Beleg war schon vorhanden und wurde zugeordnet."


def kontoauszuege():
    con = bh.db()
    try:
        konten = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM konten")}
        liste = []
        for d in con.execute("SELECT * FROM bank_dateien ORDER BY id DESC").fetchall():
            namen = ", ".join(konten.get(int(k), "?") for k in (d["konto_ids"] or "").split(",") if k.isdigit())
            liste.append({"d": d, "konten": namen})
        return liste
    finally:
        con.close()


def auszug_datei(datei_id):
    """Das unveränderte Original einer Bankdatei."""
    con = bh.db()
    try:
        d = con.execute("SELECT * FROM bank_dateien WHERE id=?", (int(datei_id),)).fetchone()
    finally:
        con.close()
    if not d:
        raise AbgleichFehler("Diese Bankdatei gibt es nicht.")
    pfad = bh.doc_pfad(d["doc_id"])
    if not pfad:
        raise AbgleichFehler("Die Datei ist nicht mehr in der Ablage vorhanden.")
    with open(pfad, "rb") as f:
        return f.read(), d["dateiname"] or "kontoauszug"
