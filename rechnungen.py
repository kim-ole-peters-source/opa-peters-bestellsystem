#!/usr/bin/env python3
"""AP09 – Lieferantenrechnungen lesen, Positionen zuordnen und Einkaufspreise nach Freigabe übernehmen.

Wege hinein: Hochladen (PDF, E-Rechnung als XML) und der Abruf aus den vorhandenen Postfächern über ``mailbasis.py``
(Bereich ``buchhaltung``). Jede Datei wird nur **einmal** gespeichert (Dokumentablage nach Prüfsumme); die Rechnung bleibt
unverändert und ist später auch für AP10 (Buchhaltung) nutzbar (``rg_rechnungen.dokument_id``).

Lesen (alles lokal, ohne kostenpflichtigen Dienst, ohne neue Python-Pakete):
* E-Rechnung (XRechnung / ZUGFeRD, auch als XML im PDF eingebettet) – am zuverlässigsten
* PDF mit Text – über ``pdftotext`` (falls installiert), sonst ein einfacher eingebauter Leser
* gescannte PDF / Foto – nur wenn ``tesseract`` installiert ist; solche Rechnungen sind immer „bitte prüfen“

Grundsätze
* Erfinde nichts: Was nicht eindeutig ist, geht in die Prüfung. Fehlende Preise werden nie als 0 € gerechnet.
* Pfand, Fracht, Gutschriften und sonstige Zeilen sind nie ein Artikelpreis.
* Der Nettoeinzelpreis ist immer Gesamtpreis netto geteilt durch Menge – so wird ein Rabatt nie doppelt abgezogen.
* Eine Preisänderung läuft ausschließlich über ``stammdaten.bezugszeile_speichern`` (zentrale Funktion aus AP04, mit
  Preisverlauf) und nur nach ausdrücklicher Bestätigung. Eine ältere Rechnung überschreibt nie unbemerkt einen neueren Preis.
* Alles filtert nach ``unternehmen_id``.
"""
import hashlib
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
import base64
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo

import datenbank as dbk
import mailbasis as mab
import stammdaten as stam

BERLIN = ZoneInfo("Europe/Berlin")
MAX_GROESSE = 15 * 1024 * 1024
AUFFALLEND_PROZENT = Decimal("25")          # ab dieser Abweichung nur noch einzeln bestätigen
UNGLAUBLICH_PROZENT = Decimal("100")        # ab hier zusätzlich ausdrückliches „trotzdem“
H = {}

STRUKTUR = """
CREATE TABLE IF NOT EXISTS rg_rechnungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unternehmen_id INTEGER NOT NULL,
    dokument_id INTEGER NOT NULL,
    quelle TEXT NOT NULL DEFAULT 'upload',
    mail_id INTEGER,
    lieferant_id INTEGER,
    lieferant_name TEXT NOT NULL DEFAULT '',
    lieferant_key TEXT NOT NULL DEFAULT '',
    rechnungsnummer TEXT NOT NULL DEFAULT '',
    rechnungsdatum TEXT NOT NULL DEFAULT '',
    art TEXT NOT NULL DEFAULT 'rechnung',
    verfahren TEXT NOT NULL DEFAULT 'text',
    zuverlaessigkeit TEXT NOT NULL DEFAULT 'mittel',
    status TEXT NOT NULL DEFAULT 'neu',
    hinweis TEXT NOT NULL DEFAULT '',
    summe_netto REAL,
    erstellt TEXT NOT NULL,
    erstellt_von TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rg_dokument ON rg_rechnungen(unternehmen_id, dokument_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rg_nummer ON rg_rechnungen(unternehmen_id, lieferant_key, rechnungsnummer)
    WHERE rechnungsnummer <> '' AND lieferant_key <> '';
CREATE TABLE IF NOT EXISTS rg_positionen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rechnung_id INTEGER NOT NULL,
    unternehmen_id INTEGER NOT NULL,
    nr INTEGER NOT NULL DEFAULT 0,
    artikelnr TEXT NOT NULL DEFAULT '',
    beschreibung TEXT NOT NULL DEFAULT '',
    art TEXT NOT NULL DEFAULT 'artikel',
    menge TEXT,
    einheit TEXT NOT NULL DEFAULT '',
    packung_menge TEXT,
    packung_einheit TEXT NOT NULL DEFAULT '',
    einzel_netto TEXT,
    rabatt_prozent TEXT,
    gesamt_netto TEXT,
    netto_je_einheit TEXT,
    je_basis TEXT,
    basis TEXT NOT NULL DEFAULT '',
    product_id INTEGER,
    bezug_id INTEGER,
    konfidenz INTEGER NOT NULL DEFAULT 0,
    match_grund TEXT NOT NULL DEFAULT '',
    vorschlaege TEXT NOT NULL DEFAULT '[]',
    warnungen TEXT NOT NULL DEFAULT '[]',
    blockiert INTEGER NOT NULL DEFAULT 0,
    ocr INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'offen',
    alter_preis REAL,
    neuer_preis REAL,
    abweichung_prozent REAL,
    entschieden_von TEXT NOT NULL DEFAULT '',
    entschieden_am TEXT NOT NULL DEFAULT '',
    fingerprint TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_rgp_rechnung ON rg_positionen(unternehmen_id, rechnung_id, nr);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rgp_fp ON rg_positionen(unternehmen_id, fingerprint) WHERE fingerprint <> '';
CREATE TABLE IF NOT EXISTS rg_zuordnungen (
    unternehmen_id INTEGER NOT NULL,
    lieferant_key TEXT NOT NULL,
    schluessel TEXT NOT NULL,
    product_id INTEGER NOT NULL,
    bezug_id INTEGER,
    von TEXT NOT NULL DEFAULT '',
    am TEXT NOT NULL,
    PRIMARY KEY (unternehmen_id, lieferant_key, schluessel)
);
CREATE TABLE IF NOT EXISTS rg_gesehen (
    unternehmen_id INTEGER NOT NULL,
    dokument_id INTEGER NOT NULL,
    ergebnis TEXT NOT NULL,
    zeit TEXT NOT NULL,
    PRIMARY KEY (unternehmen_id, dokument_id)
);
"""


HINWEIS_LIEFERANT = "Der Lieferant wurde nicht eindeutig erkannt – bitte auswählen. Bis dahin können keine Preise übernommen werden."


class RgFehler(ValueError):
    """Etwas ist nicht möglich. Der Text ist für Menschen gedacht."""


def jetzt():
    return datetime.now(BERLIN).strftime("%Y-%m-%dT%H:%M:%S")


def init(db_pfad, helfer=None):
    H.update(helfer or {})
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            con.executescript(STRUKTUR)
    finally:
        con.close()


# ================================================================ Zahlen

_ZAHL = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d+$|^-?\d+,\d+$|^-?\d+(?:\.\d+)?$")


def zahl(text):
    """'1.234,56' / '12,5' / '12.50' / '3' -> Decimal oder None."""
    t = str(text if text is not None else "").strip().replace("€", "").replace("EUR", "").replace(" ", "")
    if not t or not _ZAHL.match(t):
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def _text(d):
    return None if d is None else format(d, "f")


def _d(wert):
    return None if wert in (None, "") else Decimal(str(wert))


def _iso_datum(text):
    t = str(text or "").strip()
    m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})$", t)
    if m:
        j = int(m.group(3))
        j = j + 2000 if j < 100 else j
        try:
            return datetime(j, int(m.group(2)), int(m.group(1))).strftime("%Y-%m-%d")
        except ValueError:
            return ""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.match(r"^(\d{4})(\d{2})(\d{2})$", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return ""


# ================================================================ Dateien lesen

def _werkzeug(name):
    return shutil.which(name)


def _pdf_mit_poppler(daten):
    exe = _werkzeug("pdftotext")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "r.pdf")
        with open(pfad, "wb") as f:
            f.write(daten)
        try:
            erg = subprocess.run([exe, "-layout", "-enc", "UTF-8", pfad, "-"], capture_output=True, timeout=30)
        except (subprocess.TimeoutExpired, OSError):
            return None
    return erg.stdout.decode("utf-8", "replace") if erg.returncode == 0 else None


_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.S)


def _stroeme(daten):
    """Alle Datenströme eines PDF, soweit mit Bordmitteln entpackbar (Flate, ASCII85)."""
    for m in _STREAM.finditer(daten):
        kopf = daten[max(0, m.start() - 300):m.start()]
        roh = m.group(1)
        try:
            if b"ASCII85Decode" in kopf[-200:]:
                roh = base64.a85decode(roh.strip(), adobe=roh.strip().startswith(b"<~"))
            if b"FlateDecode" in kopf[-200:]:
                roh = zlib.decompress(roh)
        except Exception:
            continue
        yield roh


_TJ = re.compile(rb"\((?:\\.|[^\\()])*\)")


def _pdf_ohne_werkzeug(daten):
    """Einfacher Leser für PDF mit normalem Text (Standardschriften). Keine Spalten garantiert → Zuverlässigkeit „mittel“."""
    zeilen = {}
    for strom in _stroeme(daten):
        if b"BT" not in strom:
            continue
        y, x = 0.0, 0.0
        for teil in re.finditer(rb"(-?[\d.]+)\s+(-?[\d.]+)\s+(?:Td|TD)|(?:-?[\d.]+\s+){4}(-?[\d.]+)\s+(-?[\d.]+)\s+Tm|\[(.*?)\]\s*TJ|(\((?:\\.|[^\\()])*\))\s*Tj", strom, re.S):
            if teil.group(1) is not None:
                x += float(teil.group(1)); y += float(teil.group(2))
            elif teil.group(3) is not None:
                x, y = float(teil.group(3)), float(teil.group(4))
            else:
                roh = teil.group(5) if teil.group(5) is not None else teil.group(6)
                stuecke = _TJ.findall(roh)
                text = b"".join(s[1:-1] for s in stuecke) if teil.group(5) is not None else roh[1:-1]
                text = re.sub(rb"\\(.)", lambda mm: {b"n": b"\n", b"(": b"(", b")": b")", b"\\": b"\\"}.get(mm.group(1), mm.group(1)), text)
                zeilen.setdefault(round(y, 0), []).append((x, text.decode("cp1252", "replace")))
    ausgabe = []
    for y in sorted(zeilen, reverse=True):
        teile = sorted(zeilen[y])
        zeile, letzte = "", None
        for x, t in teile:
            if letzte is not None:
                zeile += "  " if x - letzte > 12 else ""
            zeile += t
            letzte = x + 5.0 * len(t)
        ausgabe.append(zeile)
    return "\n".join(ausgabe)


def _eingebettetes_xml(daten):
    """ZUGFeRD / Factur-X: die Rechnung als XML im PDF."""
    for strom in list(_stroeme(daten)) + [daten]:
        if b"CrossIndustryInvoice" in strom[:4000] or b"<Invoice" in strom[:2000] or b"<CreditNote" in strom[:2000]:
            ab = strom.find(b"<")
            if ab >= 0:
                try:
                    ET.fromstring(strom[ab:])
                    return strom[ab:]
                except ET.ParseError:
                    continue
    return None


def _ocr(daten):
    pdftoppm, tesseract = _werkzeug("pdftoppm"), _werkzeug("tesseract")
    if not (pdftoppm and tesseract):
        return None
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "r.pdf")
        with open(pfad, "wb") as f:
            f.write(daten)
        try:
            subprocess.run([pdftoppm, "-r", "200", "-png", pfad, os.path.join(ordner, "s")], capture_output=True, timeout=120, check=True)
            text = []
            for name in sorted(os.listdir(ordner)):
                if name.endswith(".png"):
                    sprache = "deu" if "deu" in (subprocess.run([tesseract, "--list-langs"], capture_output=True, timeout=20).stdout.decode()) else "eng"
                    erg = subprocess.run([tesseract, os.path.join(ordner, name), "-", "-l", sprache, "--psm", "6"], capture_output=True, timeout=120)
                    text.append(erg.stdout.decode("utf-8", "replace"))
        except (subprocess.SubprocessError, OSError):
            return None
    return "\n".join(text)


def lesen(daten, dateiname="", werkzeuge=True):
    """-> dict(verfahren, text, xml, zuverlaessigkeit). Wirft RgFehler bei unbrauchbaren Dateien."""
    if not daten:
        raise RgFehler("Die Datei ist leer.")
    if len(daten) > MAX_GROESSE:
        raise RgFehler("Die Datei ist zu groß (höchstens 15 MB).")
    name = (dateiname or "").lower()
    if daten[:5] == b"%PDF-":
        xml = _eingebettetes_xml(daten)
        if xml:
            return {"verfahren": "xml", "text": "", "xml": xml, "zuverlaessigkeit": "hoch"}
        text = (_pdf_mit_poppler(daten) if werkzeuge else None)
        verfahren, sicher = "text", "mittel"
        if text is None:
            text, verfahren = _pdf_ohne_werkzeug(daten), "text-einfach"
        if len(re.findall(r"[A-Za-zÄÖÜäöüß]{3,}", text or "")) < 8:
            ocr = _ocr(daten) if werkzeuge else None
            if ocr and len(ocr.strip()) > 40:
                return {"verfahren": "ocr", "text": ocr, "xml": None, "zuverlaessigkeit": "niedrig"}
            raise RgFehler("In dieser PDF-Datei steht kein lesbarer Text (vermutlich ein Scan) und die lokale Texterkennung "
                           "ist nicht eingerichtet. Bitte die Rechnung von Hand bearbeiten.")
        return {"verfahren": verfahren, "text": text, "xml": None, "zuverlaessigkeit": sicher}
    if name.endswith(".xml") or daten.lstrip()[:1] == b"<":
        try:
            ET.fromstring(daten)
        except ET.ParseError:
            raise RgFehler("Die XML-Datei ist keine gültige Rechnung.")
        return {"verfahren": "xml", "text": "", "xml": daten, "zuverlaessigkeit": "hoch"}
    if name.endswith((".png", ".jpg", ".jpeg")):
        raise RgFehler("Fotos werden nicht automatisch gelesen. Bitte als PDF hochladen oder von Hand bearbeiten.")
    raise RgFehler("Dieses Dateiformat wird nicht gelesen (erlaubt: PDF und XML-E-Rechnung).")


# ================================================================ E-Rechnung (XML)

def _ln(tag):
    return tag.rsplit("}", 1)[-1]


def _kinder(el, name):
    return [k for k in el.iter() if _ln(k.tag) == name]


def _erst(el, *pfad):
    """Erstes Element über einen Pfad von Namen (Namensraum egal)."""
    aktuell = [el]
    for name in pfad:
        neu = []
        for a in aktuell:
            neu.extend(k for k in a if _ln(k.tag) == name)
        aktuell = neu
        if not aktuell:
            return None
    return aktuell[0]


def _t(el):
    return (el.text or "").strip() if el is not None else ""


def xml_lesen(xml):
    wurzel = ET.fromstring(xml)
    kopf = {"rechnungsnummer": "", "rechnungsdatum": "", "lieferant": "", "art": "rechnung", "summe_netto": None}
    positionen = []
    wurzel_name = _ln(wurzel.tag)
    if wurzel_name == "CrossIndustryInvoice":                          # ZUGFeRD / Factur-X / XRechnung (CII)
        dok = _erst(wurzel, "ExchangedDocument")
        kopf["rechnungsnummer"] = _t(_erst(dok, "ID")) if dok is not None else ""
        kopf["rechnungsdatum"] = _iso_datum(_t(_erst(dok, "IssueDateTime", "DateTimeString"))) if dok is not None else ""
        if dok is not None and _t(_erst(dok, "TypeCode")) == "381":
            kopf["art"] = "gutschrift"
        verk = _erst(wurzel, "SupplyChainTradeTransaction", "ApplicableHeaderTradeAgreement", "SellerTradeParty")
        kopf["lieferant"] = _t(_erst(verk, "Name")) if verk is not None else ""
        summe = _erst(wurzel, "SupplyChainTradeTransaction", "ApplicableHeaderTradeSettlement",
                      "SpecifiedTradeSettlementHeaderMonetarySummation", "LineTotalAmount")
        kopf["summe_netto"] = zahl(_t(summe))
        for i, pos in enumerate(_kinder(wurzel, "IncludedSupplyChainTradeLineItem"), 1):
            menge_el = _erst(pos, "SpecifiedLineTradeDelivery", "BilledQuantity")
            rabatt = None
            nach = _erst(pos, "SpecifiedLineTradeAgreement", "NetPriceProductTradePrice", "ChargeAmount")
            positionen.append({
                "nr": i, "artikelnr": _t(_erst(pos, "SpecifiedTradeProduct", "SellerAssignedID")),
                "beschreibung": _t(_erst(pos, "SpecifiedTradeProduct", "Name")),
                "menge": zahl(_t(menge_el)), "einheit": (menge_el.get("unitCode") if menge_el is not None else "") or "",
                "einzel": zahl(_t(nach)), "rabatt": rabatt,
                "gesamt": zahl(_t(_erst(pos, "SpecifiedLineTradeSettlement", "SpecifiedTradeSettlementLineMonetarySummation", "LineTotalAmount")))})
    elif wurzel_name in ("Invoice", "CreditNote"):                      # UBL / XRechnung (UBL)
        kopf["rechnungsnummer"] = _t(_erst(wurzel, "ID"))
        kopf["rechnungsdatum"] = _iso_datum(_t(_erst(wurzel, "IssueDate")))
        kopf["art"] = "gutschrift" if wurzel_name == "CreditNote" else "rechnung"
        verk = _erst(wurzel, "AccountingSupplierParty", "Party")
        kopf["lieferant"] = _t(_erst(verk, "PartyName", "Name")) if verk is not None else ""
        kopf["summe_netto"] = zahl(_t(_erst(wurzel, "LegalMonetaryTotal", "LineExtensionAmount")))
        for i, pos in enumerate([k for k in wurzel if _ln(k.tag) in ("InvoiceLine", "CreditNoteLine")], 1):
            menge_el = _erst(pos, "InvoicedQuantity") if _erst(pos, "InvoicedQuantity") is not None else _erst(pos, "CreditedQuantity")
            positionen.append({
                "nr": i, "artikelnr": _t(_erst(pos, "Item", "SellersItemIdentification", "ID")),
                "beschreibung": _t(_erst(pos, "Item", "Name")),
                "menge": zahl(_t(menge_el)), "einheit": (menge_el.get("unitCode") if menge_el is not None else "") or "",
                "einzel": zahl(_t(_erst(pos, "Price", "PriceAmount"))), "rabatt": None,
                "gesamt": zahl(_t(_erst(pos, "LineExtensionAmount")))})
    else:
        raise RgFehler("Diese XML-Datei ist keine bekannte E-Rechnung (erwartet: ZUGFeRD, Factur-X oder XRechnung).")
    for p in positionen:
        p["einheit"] = _UN_ECE.get(p["einheit"].upper(), p["einheit"])
    return kopf, positionen


# UN/ECE-Einheitencodes der E-Rechnung
_UN_ECE = {"KGM": "kg", "GRM": "g", "LTR": "l", "MLT": "ml", "C62": "St", "H87": "St", "PCE": "St", "XPK": "Pg",
           "SA": "Sa", "XSA": "Sa", "XBX": "Kt", "XBG": "Btl", "XPX": "Pg", "XCT": "Kt", "XBO": "Fl", "XPA": "Pg"}


# ================================================================ Text der Rechnung

_PREIS = r"-?\d{1,3}(?:\.\d{3})*,\d{2,4}|-?\d+,\d{2,4}"
_EINH = r"[A-Za-zäöüÄÖÜ\.]{1,10}"
_POS = re.compile(
    rf"(?P<menge>\d+(?:,\d+)?)\s+(?P<einheit>{_EINH})\s+(?P<einzel>{_PREIS})\s+(?:(?P<rabatt>\d+(?:,\d+)?)\s*%\s+)?(?P<gesamt>{_PREIS})\s*(?:€|EUR)?\s*$")
_POS_OHNE_EINHEIT = re.compile(
    rf"(?P<menge>\d+(?:,\d+)?)\s+(?P<einzel>{_PREIS})\s+(?:(?P<rabatt>\d+(?:,\d+)?)\s*%\s+)?(?P<gesamt>{_PREIS})\s*(?:€|EUR)?\s*$")
_SUMME_WORT = re.compile(r"\b(summe|zwischensumme|netto|brutto|mwst|ust|umsatzsteuer|zahlbetrag|endbetrag|gesamtbetrag|iban|bic|skonto)\b", re.I)
_SKIP_START = re.compile(r"^\s*(summe|zwischensumme|nettobetrag|netto|brutto|mwst|ust|umsatzsteuer|zahlbetrag|endbetrag|gesamtbetrag|gesamt)\b", re.I)


def _klasse(beschreibung, gesamt, artikelnr):
    b = beschreibung.lower()
    if re.search(r"pfand|leergut|mehrweg", b):
        return "pfand"
    if re.search(r"fracht|versand|transport|liefer(?:ung|kosten)|maut|energiezuschlag|dieselzuschlag|porto", b):
        return "fracht"
    if gesamt is not None and gesamt < 0 or re.search(r"gutschrift|retoure|rückgabe|ruckgabe", b):
        return "gutschrift"
    if re.search(r"rabatt|skonto|bonus|nachlass", b) and not artikelnr:
        return "sonstig"
    return "artikel"


def text_lesen(text):
    """Liest Kopf und Positionen aus dem Text. -> (kopf, positionen). Nichts Unklares wird geraten."""
    zeilen = [z.rstrip() for z in (text or "").splitlines() if z.strip()]
    gesamt_text = "\n".join(zeilen)
    kopf = {"rechnungsnummer": "", "rechnungsdatum": "", "lieferant": "", "art": "rechnung", "summe_netto": None}
    m = re.search(r"(?:rechnungs?\s*-?\s*(?:nummer|nr\.?)|rechnung\s*nr\.?|gutschrifts?\s*-?\s*(?:nummer|nr\.?)|invoice\s*(?:no\.?|number))\s*[:.]?\s*([A-Za-z0-9][A-Za-z0-9\-/\.]{2,30})",
                  gesamt_text, re.I)
    if m:
        kopf["rechnungsnummer"] = m.group(1).rstrip(".")
    m = re.search(r"(?:rechnungsdatum|belegdatum|datum|date)\s*[:.]?\s*(\d{1,2}\.\d{1,2}\.\d{2,4})", gesamt_text, re.I)
    kopf["rechnungsdatum"] = _iso_datum(m.group(1)) if m else ""
    erste = "\n".join(zeilen[:12]).lower()
    if re.search(r"\bgutschrift\b", erste) and not re.search(r"\brechnung\b", erste):
        kopf["art"] = "gutschrift"
    m = re.search(r"(?:nettobetrag|summe\s+netto|gesamtbetrag\s+netto|zwischensumme|warenwert\s+netto|netto\s*summe)\D{0,25}(" + _PREIS + ")", gesamt_text, re.I)
    kopf["summe_netto"] = zahl(m.group(1)) if m else None
    kopf["erste_zeilen"] = zeilen[:8]

    positionen, nr = [], 0
    for zeile in zeilen:
        if _SKIP_START.match(zeile):
            continue
        m = _POS.search(zeile)
        ohne_einheit = False
        if not m:
            m = _POS_OHNE_EINHEIT.search(zeile)
            ohne_einheit = True
            if not m:
                continue
        einheit = "" if ohne_einheit else m.group("einheit").strip(".")
        if einheit and not einheit_info(einheit):
            continue                                # „Menge Wort Preis Preis“, aber das Wort ist keine Einheit → keine Position
        vorne = zeile[:m.start()].strip()
        pos_nr, artikelnr = None, ""
        teile = vorne.split()
        if teile and re.fullmatch(r"\d{1,3}\.?", teile[0]):
            pos_nr = int(teile[0].rstrip("."))
            teile = teile[1:]
        if teile and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-./]{2,19}", teile[0]) and re.search(r"\d", teile[0]) and len(teile) > 1:
            artikelnr, teile = teile[0], teile[1:]
        beschreibung = " ".join(teile).strip()
        if not beschreibung and not artikelnr:
            continue
        nr += 1
        positionen.append({
            "nr": pos_nr or nr, "artikelnr": artikelnr, "beschreibung": beschreibung[:240], "menge": zahl(m.group("menge")),
            "einheit": einheit, "einzel": zahl(m.group("einzel")), "rabatt": zahl(m.group("rabatt")) if m.group("rabatt") else None,
            "gesamt": zahl(m.group("gesamt")), "ohne_einheit": ohne_einheit})
    return kopf, positionen


# ================================================================ Ableiten: Packung, Preise

_PACK_MAL = re.compile(r"(\d+)\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|g|l|ml|cl|ltr|liter|st|stk|stück)\b", re.I)
_PACK_EINZEL = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|l|ml|cl|ltr|liter|st|stk|stück)\b", re.I)


def packung_aus_text(text):
    """-> (menge Decimal, einheit kanonisch, hinweis) oder (None, '', '')."""
    t = text or ""
    m = _PACK_MAL.search(t)
    if m:
        einheit = stam.einheit_info(m.group(3))[2] if stam.einheit_info(m.group(3)) else m.group(3).lower()
        return Decimal(m.group(1)) * zahl(m.group(2).replace(".", ",") if "," not in m.group(2) else m.group(2)), einheit, "Mehrfachpackung"
    treffer = []
    for m in _PACK_EINZEL.finditer(t):
        info = stam.einheit_info(m.group(2))
        if info:
            treffer.append((zahl(m.group(1).replace(".", ",") if "," not in m.group(1) else m.group(1)), info[2]))
    if len(treffer) == 1:
        return treffer[0][0], treffer[0][1], ""
    if len(treffer) > 1:
        return None, "", "mehrere Größen im Text"
    return None, "", ""


def ableiten(p):
    """Berechnet Nettopreis je Einheit der Rechnung und den Preis je kg/l/Stück. Verändert und liefert das Dict (Warnungen, blockiert)."""
    warn, block = [], False
    menge, einzel, gesamt = p.get("menge"), p.get("einzel"), p.get("gesamt")
    rabatt = p.get("rabatt")
    p["warnungen"], p["blockiert"] = warn, False
    p["netto_je_einheit"], p["je_basis"], p["basis"] = None, None, ""
    if p.get("art", "artikel") != "artikel":
        return p
    if menge is None or menge <= 0 or gesamt is None or gesamt <= 0:
        warn.append("Menge oder Gesamtpreis fehlen oder sind unklar – bitte von Hand eintragen.")
        p["blockiert"] = True
        return p
    toleranz = max(Decimal("0.02"), abs(gesamt) * Decimal("0.005"))
    if einzel is not None:
        nach = menge * einzel * (1 - (rabatt or Decimal(0)) / Decimal(100))
        vor = menge * einzel
        if abs(gesamt - nach) <= toleranz:
            pass
        elif abs(gesamt - vor) <= toleranz:
            if rabatt:
                warn.append(f"Rabatt {zahl_text(rabatt)} % steht in der Zeile, ist aber im Gesamtpreis nicht abgezogen oder schon im Einzelpreis enthalten. "
                            "Gerechnet wird mit Gesamtpreis geteilt durch Menge – der Rabatt wird nicht doppelt abgezogen.")
        else:
            warn.append("Menge × Einzelpreis (mit Rabatt) ergibt nicht den Gesamtpreis der Zeile – bitte prüfen.")
            block = True
    else:
        warn.append("Kein Einzelpreis erkannt – gerechnet wird mit Gesamtpreis geteilt durch Menge.")
    netto_je = gesamt / menge
    p["netto_je_einheit"] = netto_je
    info = einheit_info(p.get("einheit")) if p.get("einheit") else None
    pm, pe, hinweis = p.get("packung_menge"), p.get("packung_einheit") or "", ""
    if pm is None:
        pm, pe, hinweis = packung_aus_text(p.get("beschreibung", ""))
        p["packung_menge"], p["packung_einheit"] = pm, pe
        if hinweis == "mehrere Größen im Text":
            warn.append("Im Text stehen mehrere Größen – die Gebindegröße ist nicht eindeutig.")
        elif hinweis == "Mehrfachpackung":
            warn.append("Mehrfachpackung erkannt – bitte Gesamtinhalt prüfen.")
    if info and info[0] in (stam.MASSE, stam.VOLUMEN):               # Preis gilt je kg, g, l, ml
        p["je_basis"] = netto_je / info[1]
        p["basis"] = stam.BASIS[info[0]]
    elif pm is not None and stam.einheit_info(pe) and stam.einheit_info(pe)[0] != stam.GEBINDE:
        pinfo = stam.einheit_info(pe)
        inhalt_basis = pm * pinfo[1]
        if inhalt_basis <= 0:
            warn.append("Gebindegröße ist null – bitte prüfen.")
            block = True
        else:
            p["je_basis"] = netto_je / inhalt_basis
            p["basis"] = stam.BASIS[pinfo[0]]
        if info and info[0] == stam.STUECK:
            warn.append("Einheit „Stück“ auf der Rechnung wird als ein Gebinde gerechnet.")
    elif info and info[0] == stam.STUECK:
        p["je_basis"], p["basis"] = netto_je, "st"
    else:
        warn.append("Gebindegröße nicht erkennbar – Preis kann nicht je kg, Liter oder Stück verglichen werden.")
        block = True
    p["blockiert"] = block
    return p


_EXTRA_EINHEITEN = {"eim", "btl", "pck", "sa", "pal", "set", "stck", "krt", "fass", "tbl", "ds", "bd", "rl", "bl"}


def einheit_info(e):
    """Wie ``stammdaten.einheit_info``, kennt aber zusätzlich übliche Kürzel von Rechnungen (Eim, Btl, Pck …)."""
    info = stam.einheit_info(e)
    if info:
        return info
    if str(e or "").strip().lower().rstrip(".") in _EXTRA_EINHEITEN:
        return (stam.GEBINDE, Decimal(1), "gebinde")
    return None


def zahl_text(d, stellen=2):
    return stam.als_kommazahl(d, stellen)


# ================================================================ Zuordnung

_FUELL = {"prozent", "fett", "pro", "und", "mit", "frisch", "von", "der", "die", "das", "st", "stk", "stueck"}


def _woerter(text):
    roh = re.sub(r"[^a-z0-9äöüß%]+", " ", str(text or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
    return {w for w in roh.split() if w and w not in _FUELL}


def aehnlich(a, b):
    """Ähnlichkeit zweier Bezeichnungen (0 bis 1): Zeichenfolge und Überdeckung der Wörter. Nur für Vorschläge, nie automatisch."""
    wa, wb = _woerter(a), _woerter(b)
    deckung = (len(wa & wb) / min(len(wa), len(wb))) * 0.9 if wa and wb else 0.0
    return max(stam.aehnlich(a, b), deckung)


def _schluessel_text(beschreibung, packung_text=""):
    return "t:" + stam.schluessel(beschreibung)[:60]


def _quellen(con, uid, lieferant_id):
    return con.execute(
        """SELECT ph.*, p.name AS produkt_name, p.package_size FROM produkt_haendler ph
           JOIN products p ON p.id=ph.product_id AND p.unternehmen_id=ph.unternehmen_id AND p.deleted_at IS NULL
           WHERE ph.unternehmen_id=? AND ph.lieferant_id=?""", (uid, lieferant_id)).fetchall()


def zuordnung_suchen(con, uid, lieferant_id, lieferant_key, p):
    """-> dict(product_id, bezug_id, konfidenz, grund, vorschlaege, warnungen). Eindeutig oder gar nicht – nichts Geratenes."""
    erg = {"product_id": None, "bezug_id": None, "konfidenz": 0, "grund": "", "vorschlaege": [], "warnungen": []}
    quellen = _quellen(con, uid, lieferant_id) if lieferant_id else []
    nummer = (p.get("artikelnr") or "").strip()
    treffer = [q for q in quellen if nummer and (q["artikelnummer"] or "").strip().lower() == nummer.lower()]
    if len({q["product_id"] for q in treffer}) > 1:
        erg["warnungen"].append("Die Artikelnummer gehört bei diesem Lieferanten zu mehreren Artikeln – bitte entscheiden.")
        erg["vorschlaege"] = [{"product_id": q["product_id"], "bezug_id": q["id"], "name": q["produkt_name"], "score": 100} for q in treffer[:5]]
        return erg
    if len(treffer) > 1:
        erg["warnungen"].append("Zu dieser Artikelnummer gibt es mehrere Bezugszeilen – bitte die richtige wählen.")
        erg["vorschlaege"] = [{"product_id": q["product_id"], "bezug_id": q["id"], "name": f"{q['produkt_name']} ({q['inhalt_menge']} {q['inhalt_einheit']})", "score": 100} for q in treffer[:5]]
        return erg
    if len(treffer) == 1:
        q = treffer[0]
        erg.update(product_id=q["product_id"], bezug_id=q["id"], konfidenz=95, grund="Artikelnummer des Lieferanten")
        ahnlich = aehnlich(p.get("beschreibung", ""), q["produkt_name"])
        if ahnlich < 0.35:
            andere = sorted(((aehnlich(p.get("beschreibung", ""), x["produkt_name"]), x) for x in quellen if x["product_id"] != q["product_id"]),
                            key=lambda t: -t[0])
            if andere and andere[0][0] >= 0.7:
                erg["warnungen"].append(f"Artikelnummer und Bezeichnung passen nicht zusammen: Die Nummer gehört zu „{q['produkt_name']}“, "
                                        f"die Bezeichnung ähnelt „{andere[0][1]['produkt_name']}“. Bitte prüfen.")
                erg["konfidenz"] = 40
                erg["vorschlaege"] = [{"product_id": andere[0][1]["product_id"], "bezug_id": andere[0][1]["id"], "name": andere[0][1]["produkt_name"], "score": int(andere[0][0] * 100)}]
        return erg
    # früher bestätigte Zuordnung
    for schluessel in ([f"n:{nummer.lower()}"] if nummer else []) + [_schluessel_text(p.get("beschreibung", ""))]:
        z = con.execute("SELECT * FROM rg_zuordnungen WHERE unternehmen_id=? AND lieferant_key=? AND schluessel=?",
                        (uid, lieferant_key, schluessel)).fetchone()
        if z and con.execute("SELECT 1 FROM products WHERE id=? AND unternehmen_id=? AND deleted_at IS NULL", (z["product_id"], uid)).fetchone():
            erg.update(product_id=z["product_id"], bezug_id=z["bezug_id"], konfidenz=90, grund="früher bestätigte Zuordnung")
            if z["bezug_id"] and not con.execute("SELECT 1 FROM produkt_haendler WHERE id=? AND product_id=? AND unternehmen_id=?",
                                                  (z["bezug_id"], z["product_id"], uid)).fetchone():
                erg.update(bezug_id=None, konfidenz=60, grund="früher bestätigte Zuordnung (Bezugszeile nicht mehr vorhanden)")
            return erg
    # Vorschläge nach Ähnlichkeit – nie automatisch
    kandidaten = sorted(((aehnlich(p.get("beschreibung", ""), f"{q['produkt_name']} {q['package_size'] or ''}"), q) for q in quellen), key=lambda t: -t[0])
    erg["vorschlaege"] = [{"product_id": q["product_id"], "bezug_id": q["id"], "name": f"{q['produkt_name']} ({q['package_size'] or ''})", "score": int(s * 100)}
                          for s, q in kandidaten[:3] if s >= 0.55]
    if erg["vorschlaege"]:
        erg["konfidenz"] = erg["vorschlaege"][0]["score"] // 2
        erg["grund"] = "nur ähnliche Bezeichnung – bitte bestätigen"
    return erg


def preis_vergleich(con, uid, p, bezug_id):
    """Rechnet den neuen Preis auf das Gebinde der Bezugszeile um. -> (alter_preis, neuer_preis, prozent, warnungen, block)"""
    warn, block = [], False
    q = con.execute("SELECT * FROM produkt_haendler WHERE id=? AND unternehmen_id=?", (bezug_id, uid)).fetchone()
    if not q:
        return None, None, None, ["Die gewählte Bezugszeile gibt es nicht mehr."], True
    if p.get("je_basis") is None:
        return q["einkaufspreis"], None, None, ["Es gibt keinen vergleichbaren Preis in der Rechnung."], True
    qinfo = stam.einheit_info(q["inhalt_einheit"]) if q["inhalt_einheit"] else None
    if not qinfo or qinfo[0] == stam.GEBINDE or not q["inhalt_menge"]:
        return q["einkaufspreis"], None, None, ["Die Bezugszeile hat keine Gebindegröße – bitte zuerst in den Artikeldaten ergänzen."], True
    if stam.BASIS[qinfo[0]] != p["basis"]:
        return q["einkaufspreis"], None, None, [f"Die Rechnung rechnet je {_basis_name(p['basis'])}, die Bezugszeile je {_basis_name(stam.BASIS[qinfo[0]])}. "
                                                "Kilogramm und Liter werden nicht gleichgesetzt."], True
    inhalt_basis = stam.dezimal(q["inhalt_menge"]) * qinfo[1]
    neu = (p["je_basis"] * inhalt_basis).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if p.get("packung_menge") and p.get("packung_einheit"):
        pi = stam.einheit_info(p["packung_einheit"])
        if pi and pi[0] != stam.GEBINDE and pi[0] == qinfo[0]:
            rechnung_basis = p["packung_menge"] * pi[1]
            if abs(rechnung_basis - inhalt_basis) > inhalt_basis * Decimal("0.005"):
                warn.append(f"Gebindegröße weicht ab: Rechnung {zahl_text(p['packung_menge'], 3)} {p['packung_einheit']}, "
                            f"Bezugszeile {zahl_text(q['inhalt_menge'], 3)} {q['inhalt_einheit']}. Verglichen wird der Preis je {_basis_name(p['basis'])}.")
    alt = _d(q["einkaufspreis"])
    prozent = None
    if alt and alt > 0:
        prozent = ((neu - alt) / alt * 100).quantize(Decimal("0.01"))
        if abs(prozent) >= AUFFALLEND_PROZENT:
            warn.append(f"Der Preis ändert sich um {zahl_text(prozent)} % – bitte besonders prüfen.")
    elif alt is None:
        warn.append("Bisher war kein Preis hinterlegt.")
    return (float(alt) if alt is not None else None), float(neu), (float(prozent) if prozent is not None else None), warn, block


def _basis_name(b):
    return {"kg": "Kilogramm", "l": "Liter", "st": "Stück"}.get(b, b)


# ================================================================ Rechnung erfassen

def _fingerprint(uid, lieferant_key, rnr, pos):
    roh = "|".join([str(uid), lieferant_key, rnr, str(pos.get("nr")), (pos.get("artikelnr") or ""), stam.schluessel(pos.get("beschreibung", "")),
                    _text(pos.get("menge")) or "", _text(pos.get("gesamt")) or ""])
    return hashlib.sha256(roh.encode()).hexdigest()


def lieferant_erkennen(con, uid, kopf, text, bekannt_id=None):
    """-> (lieferant_id oder None, name). Ein vom Benutzer gewählter Lieferant gilt immer; sonst nur ein eindeutiger Treffer."""
    if bekannt_id:
        z = con.execute("SELECT id, name FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?", (bekannt_id, uid)).fetchone()
        if z:
            return z["id"], z["name"]
    roh = stam.schluessel((text or "")[:1500] + " " + (kopf.get("lieferant") or ""))
    treffer = [z for z in con.execute("SELECT id, name, schluessel FROM stamm_lieferanten WHERE unternehmen_id=? AND aktiv=1 AND art='lieferant'", (uid,)).fetchall()
               if len(z["schluessel"]) >= 4 and z["schluessel"] in roh]
    if len(treffer) == 1:
        return treffer[0]["id"], treffer[0]["name"]
    return None, (kopf.get("lieferant") or "").strip()


def vorlesen(daten, dateiname, werkzeuge=True):
    """Der langsame Teil ohne Datenbank: Datei lesen und zerlegen. -> (gelesen, kopf, positionen, text). Wirft RgFehler."""
    gelesen = lesen(daten, dateiname, werkzeuge)
    if gelesen["xml"] is not None:
        kopf, positionen = xml_lesen(gelesen["xml"])
        text = ""
    else:
        kopf, positionen = text_lesen(gelesen["text"])
        text = gelesen["text"]
    if not positionen and not kopf["rechnungsnummer"]:
        raise RgFehler("In dieser Datei wurde keine Rechnung erkannt (keine Rechnungsnummer, keine Positionen).")
    return gelesen, kopf, positionen, text


LESEN_HOECHSTENS = 240      # Sekunden je Datei


def vorlesen_nebenher(pfad, dateiname):
    """Wie ``vorlesen``, aber in einem eigenen Prozess mit niedrigem Vorrang: Große Scans bremsen dann weder die Datenbank
    noch die Seiten der Zentrale. Wirft RgFehler auch, wenn eine Datei nicht in der Höchstzeit lesbar ist."""
    vorrang = ["nice", "-n", "15"] if shutil.which("nice") else []
    try:
        erg = subprocess.run(vorrang + [sys.executable, os.path.abspath(__file__), "--vorlesen", pfad, dateiname or ""], capture_output=True,
                             timeout=LESEN_HOECHSTENS, cwd=os.path.dirname(os.path.abspath(__file__)))
    except subprocess.TimeoutExpired:
        raise RgFehler("Die Datei ließ sich nicht in angemessener Zeit lesen. Bitte von Hand bearbeiten.")
    if erg.returncode:
        raise RuntimeError("Lesen im Nebenprozess fehlgeschlagen: " + erg.stderr.decode("utf-8", "replace").strip()[-200:])
    art, wert = pickle.loads(erg.stdout)      # Ausgabe des eigenen Programms, keine fremden Daten
    if art == "fehler":
        raise RgFehler(wert)
    return wert


def erfassen(con, uid, daten, dateiname, benutzer="", quelle="upload", lieferant_id=None, mail_id=None, werkzeuge=True, vorab=None, ersatz_lieferant_id=None):
    """Liest eine Rechnungsdatei, legt sie einmalig ab und erzeugt die Positionen. -> (rechnung_id, neu, meldung)

    ``ersatz_lieferant_id`` gilt nur, wenn der Text der Rechnung keinen Lieferanten erkennen lässt (Absender der Mail).
    Wirft RgFehler, wenn die Datei nicht gelesen werden kann (dann wird auch nichts abgelegt)."""
    gelesen, kopf, positionen, text = vorab or vorlesen(daten, dateiname, werkzeuge)
    typ = "application/pdf" if daten[:5] == b"%PDF-" else "application/xml"
    dok_id, _ = mab.dokument_ablegen("buchhaltung", daten, dateiname, typ, con=con)
    vorhanden = con.execute("SELECT id FROM rg_rechnungen WHERE unternehmen_id=? AND dokument_id=?", (uid, dok_id)).fetchone()
    if vorhanden:
        return vorhanden["id"], False, "Diese Datei wurde schon eingelesen."
    lid, lname = lieferant_erkennen(con, uid, kopf, text, lieferant_id)
    if not lid and ersatz_lieferant_id:
        lid, lname = lieferant_erkennen(con, uid, kopf, text, ersatz_lieferant_id)
    lkey = stam.schluessel(lname) if lid else ""
    rnr = (kopf["rechnungsnummer"] or "").strip()
    if rnr and lkey:
        doppelt = con.execute("SELECT id FROM rg_rechnungen WHERE unternehmen_id=? AND lieferant_key=? AND rechnungsnummer=?", (uid, lkey, rnr)).fetchone()
        if doppelt:
            con.execute("INSERT OR REPLACE INTO rg_gesehen (unternehmen_id, dokument_id, ergebnis, zeit) VALUES (?,?,?,?)", (uid, dok_id, f"doppelt:{doppelt['id']}", jetzt()))
            return doppelt["id"], False, f"Rechnung {rnr} von {lname} ist schon erfasst (Nr. {doppelt['id']}). Es wurde nichts doppelt übernommen."
    hinweis = []
    if not lid:
        hinweis.append(HINWEIS_LIEFERANT)
    if not kopf["rechnungsdatum"]:
        hinweis.append("Das Rechnungsdatum wurde nicht erkannt – bitte eintragen, sonst lässt sich nicht prüfen, ob die Rechnung älter als der gespeicherte Preis ist.")
    if not rnr:
        hinweis.append("Die Rechnungsnummer wurde nicht erkannt.")
    if gelesen["verfahren"] == "ocr":
        hinweis.append("Gescannte Rechnung: der Text stammt aus der Texterkennung und kann Fehler enthalten. Jede Position bitte einzeln prüfen.")
    cur = con.execute(
        """INSERT INTO rg_rechnungen (unternehmen_id, dokument_id, quelle, mail_id, lieferant_id, lieferant_name, lieferant_key, rechnungsnummer,
               rechnungsdatum, art, verfahren, zuverlaessigkeit, status, hinweis, summe_netto, erstellt, erstellt_von)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (uid, dok_id, quelle, mail_id, lid, lname, lkey, rnr, kopf["rechnungsdatum"], kopf["art"], gelesen["verfahren"],
         gelesen["zuverlaessigkeit"], "neu", " ".join(hinweis), float(kopf["summe_netto"]) if kopf["summe_netto"] is not None else None,
         jetzt(), benutzer))
    rid = cur.lastrowid
    for p in positionen:
        p["art"] = _klasse(p.get("beschreibung", ""), p.get("gesamt"), p.get("artikelnr"))
        if kopf["art"] == "gutschrift":
            p["art"] = "gutschrift"
        _position_speichern(con, uid, rid, lid, lkey, rnr, p, ocr=gelesen["verfahren"] == "ocr")
    _summenpruefung(con, uid, rid)
    _rechnung_status(con, uid, rid)
    return rid, True, f"Rechnung {rnr or '(ohne Nummer)'} eingelesen: {len(positionen)} Positionen."


def _position_speichern(con, uid, rid, lid, lkey, rnr, p, ocr=False, position_id=None):
    ableiten(p)
    zuordnung = {"product_id": None, "bezug_id": None, "konfidenz": 0, "grund": "", "vorschlaege": [], "warnungen": []}
    alter = neuer = prozent = None
    status = "offen"
    if p["art"] != "artikel":
        status = "ignoriert"
        p["warnungen"] = [{"pfand": "Pfand ist kein Artikelpreis.", "fracht": "Fracht oder Nebenkosten sind kein Artikelpreis.",
                           "gutschrift": "Gutschriften ändern keinen Einkaufspreis.", "sonstig": "Sonstige Zeile – kein Artikelpreis."}[p["art"]]]
    elif lid:
        zuordnung = zuordnung_suchen(con, uid, lid, lkey, p)
        p["warnungen"] = list(p["warnungen"]) + zuordnung["warnungen"]
        if zuordnung["product_id"] and zuordnung["bezug_id"] and not p["blockiert"]:
            alter, neuer, prozent, w, b = preis_vergleich(con, uid, p, zuordnung["bezug_id"])
            p["warnungen"] += w
            p["blockiert"] = p["blockiert"] or b
    else:
        p["warnungen"] = list(p["warnungen"]) + ["Ohne Lieferant keine Zuordnung."]
    if ocr and p["art"] == "artikel":
        p["warnungen"].append("Aus gescanntem Text – bitte vergleichen.")
    p["ocr"] = ocr
    bereit = (p["art"] == "artikel" and zuordnung["product_id"] and zuordnung["bezug_id"] and zuordnung["konfidenz"] >= 90
              and not p["blockiert"] and not p["warnungen"] and not ocr)
    if status == "offen" and bereit:
        status = "bereit"
    fp = _fingerprint(uid, lkey, rnr, p) if rnr and lkey else ""
    felder = (rid, uid, p.get("nr") or 0, p.get("artikelnr") or "", p.get("beschreibung") or "", p["art"], _text(p.get("menge")), p.get("einheit") or "",
              _text(p.get("packung_menge")), p.get("packung_einheit") or "", _text(p.get("einzel")), _text(p.get("rabatt")), _text(p.get("gesamt")),
              _text(p.get("netto_je_einheit")), _text(p.get("je_basis")), p.get("basis") or "", zuordnung["product_id"], zuordnung["bezug_id"],
              zuordnung["konfidenz"], zuordnung["grund"], json.dumps(zuordnung["vorschlaege"], ensure_ascii=False),
              json.dumps(p["warnungen"], ensure_ascii=False), 1 if p["blockiert"] else 0, 1 if ocr else 0, status, alter, neuer, prozent, fp)
    if position_id:
        con.execute("""UPDATE rg_positionen SET nr=?, artikelnr=?, beschreibung=?, art=?, menge=?, einheit=?, packung_menge=?, packung_einheit=?, einzel_netto=?,
                       rabatt_prozent=?, gesamt_netto=?, netto_je_einheit=?, je_basis=?, basis=?, product_id=?, bezug_id=?, konfidenz=?, match_grund=?,
                       vorschlaege=?, warnungen=?, blockiert=?, ocr=?, status=?, alter_preis=?, neuer_preis=?, abweichung_prozent=?
                       WHERE id=? AND unternehmen_id=?""", felder[2:28] + (position_id, uid))
        return position_id
    return con.execute("""INSERT INTO rg_positionen (rechnung_id, unternehmen_id, nr, artikelnr, beschreibung, art, menge, einheit, packung_menge, packung_einheit,
                          einzel_netto, rabatt_prozent, gesamt_netto, netto_je_einheit, je_basis, basis, product_id, bezug_id, konfidenz, match_grund,
                          vorschlaege, warnungen, blockiert, ocr, status, alter_preis, neuer_preis, abweichung_prozent, fingerprint)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", felder).lastrowid


def _summenpruefung(con, uid, rid):
    r = con.execute("SELECT * FROM rg_rechnungen WHERE id=? AND unternehmen_id=?", (rid, uid)).fetchone()
    if r["summe_netto"] is None:
        return
    summe = sum((_d(p["gesamt_netto"]) or Decimal(0)) for p in con.execute("SELECT gesamt_netto FROM rg_positionen WHERE rechnung_id=? AND unternehmen_id=?", (rid, uid)))
    if abs(summe - Decimal(str(r["summe_netto"]))) > Decimal("0.05"):
        con.execute("UPDATE rg_rechnungen SET hinweis=?, zuverlaessigkeit='niedrig' WHERE id=?",
                    ((r["hinweis"] + " " if r["hinweis"] else "") + f"Die erkannten Positionen ergeben {zahl_text(summe)} € netto, die Rechnung nennt "
                     f"{zahl_text(r['summe_netto'])} € netto. Vermutlich fehlt eine Zeile oder eine wurde falsch gelesen – bitte mit dem Original vergleichen.", rid))
        for pid in [z[0] for z in con.execute("SELECT id FROM rg_positionen WHERE rechnung_id=? AND unternehmen_id=? AND status='bereit'", (rid, uid))]:
            con.execute("UPDATE rg_positionen SET status='offen' WHERE id=?", (pid,))


def _rechnung_status(con, uid, rid):
    stati = [z[0] for z in con.execute("SELECT status FROM rg_positionen WHERE rechnung_id=? AND unternehmen_id=?", (rid, uid))]
    if not stati:
        neu = "manuell"
    elif all(s in ("uebernommen", "ignoriert") for s in stati):
        neu = "erledigt"
    elif any(s in ("uebernommen",) for s in stati):
        neu = "teilweise"
    else:
        neu = "neu"
    con.execute("UPDATE rg_rechnungen SET status=? WHERE id=? AND unternehmen_id=?", (neu, rid, uid))


# ================================================================ Lesen für die Seiten

def rechnung(con, uid, rid):
    return con.execute("SELECT * FROM rg_rechnungen WHERE id=? AND unternehmen_id=?", (rid, uid)).fetchone()


def rechnungen(con, uid, status=None, grenze=300):
    sql, arg = "SELECT * FROM rg_rechnungen WHERE unternehmen_id=?", [uid]
    if status:
        sql += " AND status=?"
        arg.append(status)
    return con.execute(sql + " ORDER BY id DESC LIMIT ?", arg + [grenze]).fetchall()


def positionen(con, uid, rid):
    return con.execute("SELECT * FROM rg_positionen WHERE rechnung_id=? AND unternehmen_id=? ORDER BY nr, id", (rid, uid)).fetchall()


def position(con, uid, pid):
    return con.execute("SELECT * FROM rg_positionen WHERE id=? AND unternehmen_id=?", (pid, uid)).fetchone()


def offene_positionen(con, uid, nur_bereit=False):
    stati = ("bereit",) if nur_bereit else ("bereit", "offen")
    return con.execute(
        f"""SELECT p.*, r.rechnungsnummer, r.rechnungsdatum, r.lieferant_name, r.verfahren, r.zuverlaessigkeit FROM rg_positionen p
            JOIN rg_rechnungen r ON r.id=p.rechnung_id AND r.unternehmen_id=p.unternehmen_id
            WHERE p.unternehmen_id=? AND p.art='artikel' AND p.status IN ({','.join('?' * len(stati))}) ORDER BY p.status, r.rechnungsdatum DESC, p.id""",
        (uid,) + stati).fetchall()


def kennzahlen(con, uid):
    z = con.execute("SELECT COUNT(*) FROM rg_positionen WHERE unternehmen_id=? AND art='artikel' AND status IN ('bereit','offen')", (uid,)).fetchone()[0]
    r = con.execute("SELECT COUNT(DISTINCT rechnung_id) FROM rg_positionen WHERE unternehmen_id=? AND art='artikel' AND status IN ('bereit','offen')", (uid,)).fetchone()[0]
    return {"offene_positionen": z, "rechnungen_offen": r}


def dokument(con, uid, rid):
    """(Bytes, Dateiname) der Originalrechnung – nur wenn sie zu diesem Unternehmen gehört."""
    r = rechnung(con, uid, rid)
    if not r:
        raise RgFehler("Diese Rechnung gibt es nicht.")
    d = con.execute("SELECT * FROM doc_ablage WHERE id=? AND bereich='buchhaltung'", (r["dokument_id"],)).fetchone()
    if not d or not os.path.realpath(d["pfad"]).startswith(os.path.realpath(mab.ABLAGE) + os.sep):
        raise RgFehler("Das Dokument ist nicht verfügbar.")
    with open(d["pfad"], "rb") as f:
        return f.read(), d["dateiname"] or "rechnung"


# ================================================================ Entscheidungen

def _offen_pruefen(con, uid, pid):
    p = position(con, uid, pid)
    if not p:
        raise RgFehler("Diese Position gibt es nicht.")
    if p["status"] == "uebernommen":
        raise RgFehler("Diese Position ist schon übernommen.")
    return p


def _daten_von(p):
    return {"nr": p["nr"], "artikelnr": p["artikelnr"], "beschreibung": p["beschreibung"], "art": p["art"], "menge": _d(p["menge"]),
            "einheit": p["einheit"], "packung_menge": _d(p["packung_menge"]), "packung_einheit": p["packung_einheit"],
            "einzel": _d(p["einzel_netto"]), "rabatt": _d(p["rabatt_prozent"]), "gesamt": _d(p["gesamt_netto"])}


def _neu_bewerten(con, uid, pid, product_id=None, bezug_id=None, status=None):
    p = position(con, uid, pid)
    r = rechnung(con, uid, p["rechnung_id"])
    d = _daten_von(p)
    ableiten(d)
    warn = list(d["warnungen"])
    alter = neuer = prozent = None
    blockiert = d["blockiert"]
    pr, bz = product_id if product_id is not None else p["product_id"], bezug_id if bezug_id is not None else p["bezug_id"]
    if d["art"] != "artikel":
        blockiert = True
    if pr and bz and not blockiert:
        alter, neuer, prozent, w, b = preis_vergleich(con, uid, d, bz)
        warn += w
        blockiert = blockiert or b
    elif d["art"] == "artikel" and not (pr and bz):
        warn.append("Noch keine Bezugsquelle gewählt.")
    neu_status = status or ("offen" if p["status"] in ("bereit", "ignoriert") else p["status"])
    con.execute("""UPDATE rg_positionen SET menge=?, einheit=?, packung_menge=?, packung_einheit=?, einzel_netto=?, rabatt_prozent=?, gesamt_netto=?,
                   netto_je_einheit=?, je_basis=?, basis=?, product_id=?, bezug_id=?, warnungen=?, blockiert=?, status=?, alter_preis=?, neuer_preis=?,
                   abweichung_prozent=? WHERE id=? AND unternehmen_id=?""",
                (_text(d["menge"]), d["einheit"], _text(d["packung_menge"]), d["packung_einheit"], _text(d["einzel"]), _text(d["rabatt"]),
                 _text(d["gesamt"]), _text(d["netto_je_einheit"]), _text(d["je_basis"]), d["basis"], pr, bz,
                 json.dumps(warn, ensure_ascii=False), 1 if blockiert else 0, neu_status, alter, neuer, prozent, pid, uid))
    return position(con, uid, pid)


def zuordnen(con, uid, pid, product_id, bezug_id, benutzer):
    """Weist die Position einem vorhandenen Artikel und einer Bezugszeile zu (bewusste Entscheidung)."""
    p = _offen_pruefen(con, uid, pid)
    r = rechnung(con, uid, p["rechnung_id"])
    if not r["lieferant_id"]:
        raise RgFehler("Bitte zuerst den Lieferanten der Rechnung festlegen.")
    q = con.execute("SELECT * FROM produkt_haendler WHERE id=? AND product_id=? AND unternehmen_id=? AND lieferant_id=?",
                    (bezug_id, product_id, uid, r["lieferant_id"])) .fetchone() if bezug_id else None
    if not q:
        raise RgFehler("Diese Bezugszeile gehört nicht zu diesem Artikel und Lieferanten.")
    return _neu_bewerten(con, uid, pid, product_id, bezug_id, status="offen")


def neue_bezugsquelle(con, uid, pid, product_id, benutzer):
    """Der Lieferant bekommt bei einem vorhandenen Artikel eine neue Bezugszeile (bei „Übernehmen“ angelegt)."""
    p = _offen_pruefen(con, uid, pid)
    r = rechnung(con, uid, p["rechnung_id"])
    if not r["lieferant_id"]:
        raise RgFehler("Bitte zuerst den Lieferanten der Rechnung festlegen.")
    if not con.execute("SELECT 1 FROM products WHERE id=? AND unternehmen_id=? AND deleted_at IS NULL", (product_id, uid)).fetchone():
        raise RgFehler("Dieser Artikel gehört nicht zu diesem Unternehmen.")
    if not (p["packung_menge"] or p["basis"] and p["einheit"]):
        raise RgFehler("Für eine neue Bezugsquelle muss die Gebindegröße der Rechnung bekannt sein. Bitte die Position zuerst korrigieren.")
    con.execute("UPDATE rg_positionen SET product_id=?, bezug_id=NULL, status='offen', warnungen=? WHERE id=? AND unternehmen_id=?",
                (product_id, json.dumps(["Neue Bezugsquelle wird beim Übernehmen angelegt."], ensure_ascii=False), pid, uid))
    return position(con, uid, pid)


def neuer_artikel(con, uid, pid, name, kategorie, benutzer):
    """Legt für die Position einen **neuen** Artikel samt Bezugszeile an – nur auf ausdrücklichen Wunsch."""
    p = _offen_pruefen(con, uid, pid)
    r = rechnung(con, uid, p["rechnung_id"])
    name = (name or "").strip()[:120]
    if not name:
        raise RgFehler("Bitte einen Namen für den neuen Artikel angeben.")
    if not r["lieferant_id"]:
        raise RgFehler("Bitte zuerst den Lieferanten der Rechnung festlegen.")
    if p["je_basis"] is None or not p["basis"]:
        raise RgFehler("Für einen neuen Artikel muss die Gebindegröße bekannt sein. Bitte die Position zuerst korrigieren.")
    if not p["packung_menge"]:
        raise RgFehler("Für einen neuen Artikel braucht es die Gebindegröße (z. B. 10 l). Bitte die Position zuerst korrigieren.")
    doppelt = stam.dublette_von(con, uid, name, f"{zahl_text(_d(p['packung_menge']), 3)} {p['packung_einheit']}")
    if doppelt:
        raise RgFehler(f"„{doppelt['name']}“ mit dieser Größe gibt es schon (Nr. {doppelt['id']}). Bitte stattdessen diesen Artikel zuordnen.")
    neu_id = H["artikel_anlegen"](con, uid, name, f"{zahl_text(_d(p['packung_menge']), 3).replace(',000','')} {p['packung_einheit']}".replace(",00", ""),
                                  (kategorie or "").strip()[:60] or "Neu aus Rechnung", r["lieferant_name"], benutzer)
    con.execute("UPDATE rg_positionen SET product_id=?, bezug_id=NULL, status='offen', warnungen=? WHERE id=? AND unternehmen_id=?",
                (neu_id, json.dumps(["Neuer Artikel – Preis und Bezugsquelle werden beim Übernehmen eingetragen."], ensure_ascii=False), pid, uid))
    return position(con, uid, pid)


def korrigieren(con, uid, pid, felder, benutzer):
    """Korrigiert erkannte Werte von Hand (Menge, Einheit, Gesamt, Gebinde, Artikelnummer, Beschreibung). Rechnet neu."""
    p = _offen_pruefen(con, uid, pid)
    sets, werte = [], []
    for name, spalte in (("menge", "menge"), ("gesamt", "gesamt_netto"), ("einzel", "einzel_netto"), ("rabatt", "rabatt_prozent"), ("packung_menge", "packung_menge")):
        if name in felder and str(felder[name]).strip() != "":
            z = zahl(felder[name])
            if z is None or (name != "rabatt" and z <= 0):
                raise RgFehler("Bitte gültige Zahlen eingeben (zum Beispiel 12,50).")
            sets.append(f"{spalte}=?"); werte.append(_text(z))
        elif name in felder and name in ("rabatt",):
            sets.append(f"{spalte}=NULL")
    if "einheit" in felder:
        e = str(felder["einheit"]).strip()
        if e and not einheit_info(e):
            raise RgFehler("Diese Einheit ist unbekannt (zum Beispiel kg, l, St, Kt, Pg).")
        sets.append("einheit=?"); werte.append(e)
    if "packung_einheit" in felder:
        e = str(felder["packung_einheit"]).strip()
        if e:
            info = stam.einheit_info(e)
            if not info or info[0] == stam.GEBINDE:
                raise RgFehler("Die Gebindegröße braucht kg, g, l, ml oder Stück.")
            e = info[2]
        sets.append("packung_einheit=?"); werte.append(e)
    for name in ("artikelnr", "beschreibung"):
        if name in felder:
            sets.append(f"{name}=?"); werte.append(str(felder[name]).strip()[:240])
    if sets:
        con.execute(f"UPDATE rg_positionen SET {', '.join(sets)} WHERE id=? AND unternehmen_id=?", werte + [pid, uid])
    return _neu_bewerten(con, uid, pid, status="offen")


def ignorieren(con, uid, pid, benutzer):
    p = _offen_pruefen(con, uid, pid)
    con.execute("UPDATE rg_positionen SET status='ignoriert', entschieden_von=?, entschieden_am=? WHERE id=? AND unternehmen_id=?", (benutzer, jetzt(), pid, uid))
    _rechnung_status(con, uid, p["rechnung_id"])


def wieder_oeffnen(con, uid, pid, benutzer):
    p = position(con, uid, pid)
    if not p or p["status"] != "ignoriert" or p["art"] != "artikel":
        raise RgFehler("Diese Position lässt sich nicht wieder öffnen.")
    con.execute("UPDATE rg_positionen SET status='offen' WHERE id=? AND unternehmen_id=?", (pid, uid))
    _neu_bewerten(con, uid, pid, status="offen")
    _rechnung_status(con, uid, p["rechnung_id"])


def lieferant_festlegen(con, uid, rid, lieferant_id, benutzer):
    r = rechnung(con, uid, rid)
    if not r:
        raise RgFehler("Diese Rechnung gibt es nicht.")
    l = con.execute("SELECT * FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?", (lieferant_id, uid)).fetchone()
    if not l:
        raise RgFehler("Diesen Lieferanten gibt es nicht.")
    if r["rechnungsnummer"]:
        doppelt = con.execute("SELECT id FROM rg_rechnungen WHERE unternehmen_id=? AND lieferant_key=? AND rechnungsnummer=? AND id<>?",
                              (uid, l["schluessel"], r["rechnungsnummer"], rid)).fetchone()
        if doppelt:
            raise RgFehler(f"Rechnung {r['rechnungsnummer']} von {l['name']} ist schon erfasst (Nr. {doppelt['id']}).")
    con.execute("UPDATE rg_rechnungen SET lieferant_id=?, lieferant_name=?, lieferant_key=? WHERE id=? AND unternehmen_id=?", (l["id"], l["name"], l["schluessel"], rid, uid))
    _alle_neu_bewerten(con, uid, rid)


def kopf_korrigieren(con, uid, rid, rechnungsnummer, rechnungsdatum, benutzer):
    r = rechnung(con, uid, rid)
    if not r:
        raise RgFehler("Diese Rechnung gibt es nicht.")
    datum = _iso_datum(rechnungsdatum) if rechnungsdatum else r["rechnungsdatum"]
    if rechnungsdatum and not datum:
        raise RgFehler("Das Datum bitte als TT.MM.JJJJ eingeben.")
    nummer = (rechnungsnummer or r["rechnungsnummer"]).strip()[:40]
    if nummer and r["lieferant_key"]:
        doppelt = con.execute("SELECT id FROM rg_rechnungen WHERE unternehmen_id=? AND lieferant_key=? AND rechnungsnummer=? AND id<>?",
                              (uid, r["lieferant_key"], nummer, rid)).fetchone()
        if doppelt:
            raise RgFehler(f"Rechnung {nummer} von {r['lieferant_name']} ist schon erfasst (Nr. {doppelt['id']}).")
    con.execute("UPDATE rg_rechnungen SET rechnungsnummer=?, rechnungsdatum=? WHERE id=? AND unternehmen_id=?", (nummer, datum, rid, uid))


def _alle_neu_bewerten(con, uid, rid):
    r = rechnung(con, uid, rid)
    for p in positionen(con, uid, rid):
        if p["status"] in ("uebernommen",):
            continue
        d = _daten_von(p)
        _position_speichern(con, uid, rid, r["lieferant_id"], r["lieferant_key"], r["rechnungsnummer"], d, ocr=bool(p["ocr"]), position_id=p["id"])
    _summenpruefung(con, uid, rid)
    _rechnung_status(con, uid, rid)


def _beleg_text(r, p):
    return f"Rechnung {r['rechnungsnummer'] or '?'} vom {r['rechnungsdatum'] or '?'} (Position {p['nr']}), Beleg-Nr. {r['id']}"


def uebernehmen(con, uid, pid, benutzer, trotzdem=False, nur_sichere=False):
    """Übernimmt den Preis der Position in die Bezugszeile (zentrale Funktion aus AP04). -> Meldung

    Prüft alles noch einmal in der Transaktion. ``trotzdem`` erlaubt das Überschreiben eines neueren Preises und
    außergewöhnliche Preisänderungen – nur für Einzelentscheidungen."""
    p = _offen_pruefen(con, uid, pid)
    r = rechnung(con, uid, p["rechnung_id"])
    if p["art"] != "artikel":
        raise RgFehler("Diese Zeile ist kein Artikel und ändert keinen Preis.")
    if p["status"] == "ignoriert":
        raise RgFehler("Diese Position wurde ignoriert. Bitte zuerst wieder öffnen.")
    if r["art"] == "gutschrift":
        raise RgFehler("Gutschriften ändern keinen Einkaufspreis.")
    if not r["lieferant_id"]:
        raise RgFehler("Der Lieferant der Rechnung ist nicht festgelegt.")
    if not p["product_id"]:
        raise RgFehler("Bitte zuerst einen Artikel zuordnen oder einen neuen Artikel anlegen.")
    if p["ocr"] and nur_sichere:
        raise RgFehler("Gescannte Positionen werden nie gesammelt übernommen.")
    p = _neu_bewerten(con, uid, pid, status=p["status"])        # frische Prüfung gegen den heutigen Stand
    if p["blockiert"]:
        raise RgFehler("Diese Position ist nicht eindeutig (siehe Hinweise). Bitte korrigieren oder ignorieren.")
    if p["je_basis"] is None:
        raise RgFehler("Es gibt keinen verwertbaren Preis in dieser Position.")
    warn = json.loads(p["warnungen"] or "[]")
    if nur_sichere and (warn or p["konfidenz"] < 90 or p["status"] != "bereit" or r["zuverlaessigkeit"] == "niedrig"):
        raise RgFehler("Nur eindeutige Positionen ohne Hinweise werden gesammelt übernommen.")
    bezug = None
    if p["bezug_id"]:
        bezug = con.execute("SELECT * FROM produkt_haendler WHERE id=? AND product_id=? AND unternehmen_id=? AND lieferant_id=?",
                            (p["bezug_id"], p["product_id"], uid, r["lieferant_id"])).fetchone()
        if not bezug:
            raise RgFehler("Die Bezugszeile passt nicht mehr zu Artikel und Lieferant. Bitte neu zuordnen.")
        # ältere Rechnung darf einen neueren Preis nicht unbemerkt überschreiben
        stand = (bezug["preis_stand"] or "")[:10]
        if r["rechnungsdatum"] and stand and r["rechnungsdatum"] < stand and not trotzdem:
            raise RgFehler(f"Diese Rechnung ({r['rechnungsdatum']}) ist älter als der gespeicherte Preis (Stand {stand}). "
                           "Der neuere Preis bleibt. Nur mit ausdrücklichem „Trotzdem übernehmen“ überschreiben.")
        if not r["rechnungsdatum"] and stand and not trotzdem:
            raise RgFehler("Ohne Rechnungsdatum lässt sich nicht prüfen, ob der gespeicherte Preis neuer ist. Bitte das Datum eintragen.")
        if p["abweichung_prozent"] is not None and abs(Decimal(str(p["abweichung_prozent"]))) >= UNGLAUBLICH_PROZENT and not trotzdem:
            raise RgFehler("Der Preis ändert sich um mehr als 100 %. Bitte nur mit „Trotzdem übernehmen“ bestätigen, wenn das stimmt.")
        neu_preis = p["neuer_preis"]
        if neu_preis is None:
            raise RgFehler("Der neue Preis konnte nicht berechnet werden.")
        zeile, geaendert = stam.bezugszeile_speichern(
            con, uid, p["product_id"], r["lieferant_name"], zeile_id=bezug["id"], preis=neu_preis, benutzer=benutzer, herkunft="rechnung",
            stand=r["rechnungsdatum"] or None, bemerkung=f"Rechnungsposition {p['id']}", beleg_bezug=_beleg_text(r, p), lieferant_id=r["lieferant_id"])
    else:                                                          # neue Bezugszeile
        if not p["packung_menge"] or not p["packung_einheit"]:
            raise RgFehler("Für eine neue Bezugsquelle fehlt die Gebindegröße.")
        if p["artikelnr"] and con.execute("SELECT 1 FROM produkt_haendler WHERE unternehmen_id=? AND lieferant_id=? AND artikelnummer=? AND product_id=?",
                                          (uid, r["lieferant_id"], p["artikelnr"], p["product_id"])).fetchone():
            raise RgFehler("Diese Artikelnummer gibt es bei diesem Lieferanten und Artikel schon. Bitte der vorhandenen Bezugszeile zuordnen "
                           "(oder dort die Gebindegröße ändern), statt eine neue anzulegen.")
        gebindepreis = _d(p["netto_je_einheit"])
        if p["einheit"] and (stam.einheit_info(p["einheit"]) or (None,))[0] in (stam.MASSE, stam.VOLUMEN):
            info = stam.einheit_info(p["einheit"])
            gebindepreis = _d(p["je_basis"]) * stam.dezimal(p["packung_menge"]) * stam.einheit_info(p["packung_einheit"])[1]
        zeile, geaendert = stam.bezugszeile_speichern(
            con, uid, p["product_id"], r["lieferant_name"], artikelnummer=p["artikelnr"] or None, preis=gebindepreis,
            inhalt_menge=p["packung_menge"], inhalt_einheit=p["packung_einheit"], benutzer=benutzer, herkunft="rechnung",
            stand=r["rechnungsdatum"] or None, bemerkung=f"Rechnungsposition {p['id']} (neue Bezugsquelle)", beleg_bezug=_beleg_text(r, p),
            lieferant_id=r["lieferant_id"], neue_zeile=True)
    # die tatsächliche Bezugszeile (bei Neuanlage deren neue ID) bleibt in der Position und in der gelernten Zuordnung
    bezug_id = int(zeile["id"]) if zeile is not None else p["bezug_id"]
    if not bezug_id:
        raise RgFehler("Die Bezugsquelle konnte nicht eindeutig festgehalten werden. Es wurde nichts übernommen.")
    cur = con.execute("UPDATE rg_positionen SET status='uebernommen', bezug_id=?, entschieden_von=?, entschieden_am=? "
                      "WHERE id=? AND unternehmen_id=? AND status!='uebernommen'", (bezug_id, benutzer, jetzt(), pid, uid))
    if cur.rowcount != 1:
        raise RgFehler("Diese Position wurde gerade von jemand anderem übernommen.")
    for schluessel in ([f"n:{p['artikelnr'].lower()}"] if p["artikelnr"] else []) + [_schluessel_text(p["beschreibung"])]:
        con.execute("INSERT OR REPLACE INTO rg_zuordnungen (unternehmen_id, lieferant_key, schluessel, product_id, bezug_id, von, am) VALUES (?,?,?,?,?,?,?)",
                    (uid, r["lieferant_key"], schluessel, p["product_id"], bezug_id, benutzer, jetzt()))
    _rechnung_status(con, uid, r["id"])
    return "Preis übernommen." if geaendert else "Der Preis war schon so hinterlegt – nichts geändert."


def sammel_uebernehmen(con, uid, ids, benutzer):
    """Mehrere eindeutige Positionen auf einmal. Jede wird einzeln streng geprüft. -> (übernommen, abgelehnt: [(id, grund)])"""
    ok, nein = 0, []
    for pid in ids:
        try:
            with _Savepoint(con):
                uebernehmen(con, uid, int(pid), benutzer, trotzdem=False, nur_sichere=True)
            ok += 1
        except RgFehler as fehler:
            nein.append((pid, str(fehler)))
        except Exception as fehler:          # technischer Fehler bei einer Position: sie bleibt offen, die anderen laufen weiter
            nein.append((pid, "Technischer Fehler, nichts geändert: " + type(fehler).__name__))
    return ok, nein


class _Savepoint:
    """Eine Position, die scheitert, macht die anderen nicht rückgängig."""
    n = 0

    def __init__(self, con):
        self.con = con
        _Savepoint.n += 1
        self.name = f"sp{_Savepoint.n}"

    def __enter__(self):
        self.con.execute(f"SAVEPOINT {self.name}")

    def __exit__(self, art, wert, spur):
        if art is None:
            self.con.execute(f"RELEASE {self.name}")
        else:
            self.con.execute(f"ROLLBACK TO {self.name}")
            self.con.execute(f"RELEASE {self.name}")
        return False


# ================================================================ Postfach

_FEHLVERSUCHE = {}       # (Unternehmen, Dokument) -> gescheiterte Versuche seit dem Programmstart; der Knopf „aus Mails“ versucht es immer


def aus_mails(con, uid, benutzer="Postfach", grenze=None, einzeln=False, absender_filter=None):
    """Prüft die im Bereich Buchhaltung abgelegten Mailanhänge (PDF, XML) einmalig auf Rechnungen. -> (neu, schon_da, keine_rechnung, fehler)

    ``absender_filter`` (``lieferantenpreise.absender_filter``): nur Anhänge aus Mails dieser Lieferanten. Alle übrigen bleiben unberührt und
    unvermerkt, damit sie noch gelesen werden, wenn der Lieferant später auf die Liste kommt.

    ``einzeln=True`` (automatischer Abruf, ``con`` ohne offene Transaktion): jede Datei in einer eigenen, kurzen Transaktion mit
    Pause dazwischen, höchstens ``grenze`` Dateien je Aufruf. Früher lief alles in EINER Transaktion: nach einem Ausfall wurden
    Dutzende PDFs gelesen, während die Datenbank für alle anderen gesperrt war (21.12.2026: Zentrale nicht erreichbar)."""
    import time as _zeit
    import datenbank as _dbk
    neu = schon = keine = fehler = 0
    geprueft = 0
    for a in con.execute(
            """SELECT a.id, a.dokument_id, a.dateiname, n.id AS mail_id, n.absender, n.richtung, d.pfad FROM mail_anhaenge a
               JOIN mail_nachrichten n ON n.id=a.nachricht_id JOIN doc_ablage d ON d.id=a.dokument_id
               WHERE n.unternehmen_id=? AND n.bereich='buchhaltung' AND d.bereich='buchhaltung'
                 AND (lower(a.dateiname) GLOB '*.pdf' OR lower(a.dateiname) GLOB '*.xml')
               ORDER BY a.id DESC""", (uid,)).fetchall():          # neue Rechnungen zuerst, danach der Rückstand
        lieferant = None
        if absender_filter is not None:
            lieferant = absender_filter(a["absender"]) if a["richtung"] == "ein" else None
            if not lieferant:
                continue
        if con.execute("SELECT 1 FROM rg_gesehen WHERE unternehmen_id=? AND dokument_id=?", (uid, a["dokument_id"])).fetchone() or \
                con.execute("SELECT 1 FROM rg_rechnungen WHERE unternehmen_id=? AND dokument_id=?", (uid, a["dokument_id"])).fetchone():
            schon += 1
            continue
        if not os.path.realpath(a["pfad"]).startswith(os.path.realpath(mab.ABLAGE) + os.sep):
            continue
        if grenze and _FEHLVERSUCHE.get((uid, a["dokument_id"]), 0) >= 3:      # sonst belegten Dateien, die immer scheitern, jeden Abruf
            continue
        if grenze and geprueft >= grenze:
            break
        geprueft += 1
        with open(a["pfad"], "rb") as f:
            daten = f.read()
        vorab = unlesbar = None
        if einzeln:                   # erst lesen (Sekunden bis Minuten), dann die Datenbank kurz sperren
            try:
                vorab = vorlesen_nebenher(a["pfad"], a["dateiname"])
            except RgFehler as f:
                unlesbar = f
            except Exception as f:
                fehler += 1
                _FEHLVERSUCHE[(uid, a["dokument_id"])] = _FEHLVERSUCHE.get((uid, a["dokument_id"]), 0) + 1
                print("Rechnungserkennung:", type(f).__name__, str(f)[:200], flush=True)
                continue
        rahmen = _dbk.transaktion(con) if einzeln else _Savepoint(con)
        try:
            with rahmen:
                try:
                    if unlesbar:
                        raise unlesbar
                    with _Savepoint(con):
                        rid, ist_neu, _ = erfassen(con, uid, daten, a["dateiname"], benutzer, quelle="mail", mail_id=a["mail_id"], vorab=vorab,
                                                    ersatz_lieferant_id=lieferant["id"] if lieferant else None)
                    if ist_neu:
                        neu += 1
                    else:
                        schon += 1
                    con.execute("INSERT OR REPLACE INTO rg_gesehen (unternehmen_id, dokument_id, ergebnis, zeit) VALUES (?,?,?,?)",
                                (uid, a["dokument_id"], f"rechnung:{rid}", jetzt()))
                except RgFehler as f:
                    keine += 1
                    con.execute("INSERT OR REPLACE INTO rg_gesehen (unternehmen_id, dokument_id, ergebnis, zeit) VALUES (?,?,?,?)",
                                (uid, a["dokument_id"], "keine_rechnung: " + str(f)[:150], jetzt()))
        except Exception:
            fehler += 1
            _FEHLVERSUCHE[(uid, a["dokument_id"])] = _FEHLVERSUCHE.get((uid, a["dokument_id"]), 0) + 1
        if einzeln:
            _zeit.sleep(0.2)          # Seitenaufrufe und Bestellungen kommen zwischendurch dran
    return neu, schon, keine, fehler


if __name__ == "__main__" and sys.argv[1:2] == ["--vorlesen"]:
    try:
        with open(sys.argv[2], "rb") as _f:
            _erg = ("ok", vorlesen(_f.read(), sys.argv[3]))
    except RgFehler as _fehler:
        _erg = ("fehler", str(_fehler))
    sys.stdout.buffer.write(pickle.dumps(_erg))
