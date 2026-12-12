#!/usr/bin/env python3
"""Zentrale Stammdaten aus AP04: Einheiten, Lieferanten, Einkaufspreise.

Alles, was Artikel, Lieferanten, Gebinde und Einkaufspreise betrifft, rechnet
und speichert hier – nicht verteilt über ``app.py``. Die Datei kennt weder
Webserver noch Seiten, nur Datenbankverbindungen und Zahlen.

Grundsätze
* Gerechnet wird mit ``Decimal``. Eine gespeicherte Kommazahl wird über ihre
  Textform gelesen (``12.34`` bleibt ``12.34``), nie über ihre binäre
  Näherung. Gerundet wird erst bei der Anzeige.
* Kilogramm und Liter werden nie gleichgesetzt. Zwischen Gewicht und Volumen
  rechnet nur eine am Artikel hinterlegte Dichte (kg je Liter).
* Jede Preisänderung hinterlässt einen Eintrag in ``einkaufspreis_historie``.
* Alles filtert nach ``unternehmen_id`` – jede Funktion bekommt das Unternehmen
  ausdrücklich übergeben.
"""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo

import datenbank as dbk

BERLIN = ZoneInfo("Europe/Berlin")

# ================================================================ Einheiten

MASSE, VOLUMEN, STUECK, GEBINDE = "masse", "volumen", "stueck", "gebinde"
BASIS = {MASSE: "kg", VOLUMEN: "l", STUECK: "st", GEBINDE: ""}
DIMENSION_NAME = {MASSE: "Gewicht", VOLUMEN: "Volumen", STUECK: "Stück", GEBINDE: "Gebinde"}

# Schlüssel -> (Dimension, Faktor auf die Basis, kanonischer Schlüssel)
_E = {}


def _eintrag(dimension, faktor, kanonisch, *namen):
    for name in namen:
        _E[name] = (dimension, Decimal(faktor), kanonisch)


_eintrag(MASSE, "1", "kg", "kg", "kilo", "kilogramm")
_eintrag(MASSE, "0.001", "g", "g", "gr", "gramm")
_eintrag(VOLUMEN, "1", "l", "l", "li", "ltr", "liter")
_eintrag(VOLUMEN, "0.001", "ml", "ml", "milliliter")
_eintrag(VOLUMEN, "0.01", "cl", "cl")
_eintrag(VOLUMEN, "0.1", "dl", "dl")
_eintrag(STUECK, "1", "st", "st", "stk", "stueck", "stück")
# Verpackungseinheiten: sie haben keinen festen Inhalt. Was in einem Karton
# steckt, steht am Artikel (Gebindegröße), nicht in dieser Tabelle.
for _n in ("gebinde", "karton", "packung", "beutel", "eimer", "dose", "sack", "kasten",
           "flasche", "paket", "rolle", "blech", "pg", "kt", "ki", "bt", "ds", "ei",
           "sa", "fl", "ka", "pk"):
    _eintrag(GEBINDE, "1", {"pg": "packung", "kt": "karton", "ki": "karton", "ka": "karton",
                            "pk": "packung", "bt": "beutel", "ds": "dose", "ei": "eimer",
                            "sa": "sack", "fl": "flasche"}.get(_n, _n), _n)

# Auswahl in den Formularen (Schlüssel, Anzeige)
EINHEIT_AUSWAHL = [("kg", "kg"), ("g", "g"), ("l", "l"), ("ml", "ml"), ("st", "Stück")]
BESTELLEINHEIT_AUSWAHL = [("", "wie Gebinde"), ("karton", "Karton"), ("gebinde", "Gebinde"),
                          ("packung", "Packung"), ("beutel", "Beutel"), ("eimer", "Eimer"),
                          ("sack", "Sack"), ("st", "Stück"), ("kg", "kg"), ("l", "l")]


class EinheitenFehler(ValueError):
    """Eine Umrechnung ist nicht möglich. Der Text ist für Menschen gedacht."""


def dezimal(wert):
    """Zahl als Decimal. Akzeptiert Komma, Tausenderpunkt und gespeicherte Kommazahlen."""
    if wert is None:
        return None
    if isinstance(wert, Decimal):
        return wert
    if isinstance(wert, bool):
        raise ValueError("Keine gültige Zahl.")
    if isinstance(wert, int):
        return Decimal(wert)
    if isinstance(wert, float):
        return Decimal(repr(wert))
    text = str(wert).strip().replace(" ", "").replace("€", "")
    if text == "":
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    try:
        zahl = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"„{wert}“ ist keine gültige Zahl.") from None
    if not zahl.is_finite():
        raise ValueError(f"„{wert}“ ist keine gültige Zahl.")
    return zahl


def runde(wert, stellen):
    if wert is None:
        return None
    return wert.quantize(Decimal(1).scaleb(-stellen), rounding=ROUND_HALF_UP)


def als_kommazahl(wert, stellen=2):
    """Für die Anzeige: 1234.5 -> '1.234,50'."""
    if wert is None:
        return "–"
    zahl = runde(dezimal(wert), stellen)
    text = f"{zahl:,.{stellen}f}"
    return text.replace(",", "§").replace(".", ",").replace("§", ".")


def als_speicherwert(wert, stellen=4):
    """Für die Spalten vom Typ REAL: auf feste Stellen gerundet."""
    zahl = runde(dezimal(wert), stellen)
    return None if zahl is None else float(zahl)


def einheit_info(einheit):
    """-> (Dimension, Faktor, kanonischer Schlüssel) oder None."""
    schluessel = str(einheit or "").strip().lower().rstrip(".")
    return _E.get(schluessel)


def einheit_text(einheit):
    info = einheit_info(einheit)
    if not info:
        return str(einheit or "")
    if info[2] == "st":
        return "Stück"
    return info[2].capitalize() if info[0] == GEBINDE else info[2]


def einheit_basis_alt(einheit):
    """Die frühere Zuordnung aus der Kalkulation (``einheit_basis``).

    Verpackungswörter zählten dort als Stück. Das bleibt für die bestehenden
    Rezepte unverändert; neue Rechnungen nutzen ``umrechnen``.
    """
    info = einheit_info(einheit)
    if not info:
        return (None, 0.0)
    if info[0] == GEBINDE:
        return ("st", 1.0)
    return (BASIS[info[0]], float(info[1]))


def _inhalt(inhalt):
    if not inhalt:
        raise EinheitenFehler("Die Gebindegröße fehlt (Inhalt und Einheit eines Gebindes).")
    menge, einheit = inhalt
    menge = dezimal(menge)
    info = einheit_info(einheit)
    if menge is None or menge <= 0:
        raise EinheitenFehler("Der Inhalt eines Gebindes muss größer als null sein.")
    if not info:
        raise EinheitenFehler(f"Die Einheit „{einheit}“ im Gebinde ist unbekannt.")
    if info[0] == GEBINDE:
        raise EinheitenFehler("Der Inhalt eines Gebindes muss in kg, g, l, ml oder Stück angegeben sein, "
                              "nicht in einer Verpackungseinheit.")
    return menge, einheit


def umrechnen(menge, von, nach, inhalt=None, dichte=None):
    """Rechnet ``menge`` von der Einheit ``von`` in ``nach`` um (Decimal).

    ``inhalt`` = (Menge, Einheit) eines Gebindes, nötig bei Karton, Gebinde & Co.
    ``dichte``  = kg je Liter, nötig zwischen Gewicht und Volumen.
    Wirft ``EinheitenFehler`` statt zu raten.
    """
    menge = dezimal(menge)
    if menge is None:
        raise EinheitenFehler("Die Menge fehlt.")
    iv, inn = einheit_info(von), einheit_info(nach)
    if not iv:
        raise EinheitenFehler(f"Die Einheit „{von}“ ist unbekannt.")
    if not inn:
        raise EinheitenFehler(f"Die Einheit „{nach}“ ist unbekannt.")
    if iv[0] == GEBINDE:
        i_menge, i_einheit = _inhalt(inhalt)
        return umrechnen(menge * i_menge, i_einheit, nach, inhalt, dichte)
    if inn[0] == GEBINDE:
        i_menge, i_einheit = _inhalt(inhalt)
        return umrechnen(menge, von, i_einheit, inhalt, dichte) / i_menge
    basis_menge = menge * iv[1]
    if iv[0] == inn[0]:
        return basis_menge / inn[1]
    if {iv[0], inn[0]} == {MASSE, VOLUMEN}:
        d = dezimal(dichte)
        if d is None or d <= 0:
            raise EinheitenFehler(
                "Zwischen Gewicht und Volumen braucht der Artikel eine Dichte (kg je Liter). "
                "Kilogramm und Liter werden nicht gleichgesetzt."
            )
        # kg / (kg je l) = l ; l * (kg je l) = kg
        ergebnis = basis_menge / d if iv[0] == MASSE else basis_menge * d
        return ergebnis / inn[1]
    raise EinheitenFehler(
        f"Zwischen {DIMENSION_NAME[iv[0]]} und {DIMENSION_NAME[inn[0]]} gibt es keine hinterlegte Umrechnung."
    )


def preis_je(gebindepreis, inhalt_menge, inhalt_einheit, ziel_einheit, dichte=None):
    """Preis je ``ziel_einheit`` (Decimal, ungerundet) aus Gebindepreis und Gebindeinhalt."""
    preis = dezimal(gebindepreis)
    if preis is None:
        raise EinheitenFehler("Der Preis fehlt.")
    if preis < 0:
        raise EinheitenFehler("Ein Preis darf nicht negativ sein.")
    im_ziel = umrechnen(inhalt_menge, inhalt_einheit, ziel_einheit, dichte=dichte)
    if im_ziel <= 0:
        raise EinheitenFehler("Der Inhalt eines Gebindes muss größer als null sein.")
    return preis / im_ziel


def gebinde_pruefen(text, menge, einheit):
    """Beurteilt, ob die aus dem Gebindetext abgeleitete Größe verlässlich ist.

    -> (Status, Hinweis); Status: ``sicher`` | ``unsicher`` | ``fehlt``.
    Früher wurde die Größe aus Texten wie „EI 13 KG“ geraten (AP01, D3).
    """
    try:
        m = dezimal(menge)
    except ValueError:
        m = None
    info = einheit_info(einheit)
    if m is None or m <= 0 or not info or info[0] == GEBINDE:
        return ("fehlt", "Inhalt oder Einheit fehlen oder sind unbrauchbar.")
    roh = str(text or "").lower().replace(",", ".")
    if re.search(r"\d\s*[x×*]\s*\d", roh):
        return ("unsicher", "Mehrfachpackung („6 x 1 kg“): bitte Gesamtinhalt des Gebindes prüfen.")
    treffer = [(z, w) for z, w in re.findall(r"(\d+(?:\.\d+)?)\s*([a-zäöüß]+)", roh)
               if (einheit_info(w) or (None,))[0] in (MASSE, VOLUMEN, STUECK)]
    if not treffer:
        return ("unsicher", "Im Gebindetext steht keine Größe mit Einheit – der Inhalt wurde nur geraten.")
    if len(treffer) > 1:
        return ("unsicher", "Im Gebindetext stehen mehrere Größen – bitte den richtigen Inhalt bestätigen.")
    z, w = treffer[0]
    i2 = einheit_info(w)
    gleich = (i2[0] == info[0]) and (dezimal(z) * i2[1] == m * info[1])
    if not gleich:
        return ("unsicher", "Gespeicherter Inhalt und Gebindetext passen nicht zusammen.")
    return ("sicher", "")


# ================================================================ Allgemeines

def jetzt():
    return datetime.now(BERLIN).strftime("%Y-%m-%dT%H:%M:%S")


def schluessel(text):
    text = (text or "").strip().lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(alt, neu)
    return re.sub(r"[^a-z0-9]+", "", text)


def aehnlich(a, b):
    return SequenceMatcher(None, schluessel(a), schluessel(b)).ratio()


ART_LIEFERANT, ART_PRODUKTION, ART_SONSTIGE = "lieferant", "produktion", "sonstige"
ARTEN = [(ART_LIEFERANT, "Lieferant"), (ART_PRODUKTION, "Interne Produktionsstelle"),
         (ART_SONSTIGE, "Sonstige Bezugsquelle")]
HERKUENFTE = {
    "manuell": "von Hand geändert", "kalkulation": "Kalkulation (Preisseite)",
    "preisliste": "Preislisten-Import", "migration": "Übernahme Altbestand",
    "gebinde_bestaetigt": "Gebindegröße bestätigt", "rechnung": "Lieferantenrechnung (AP09)",
    "artikel_neu": "Artikel angelegt",
}

STRUKTUR = """
CREATE TABLE IF NOT EXISTS stamm_lieferanten (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unternehmen_id INTEGER NOT NULL DEFAULT 1,
    name TEXT NOT NULL,
    schluessel TEXT NOT NULL,
    art TEXT NOT NULL DEFAULT 'lieferant',
    ansprechpartner TEXT NOT NULL DEFAULT '',
    telefon TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    adresse TEXT NOT NULL DEFAULT '',
    bestellinfo TEXT NOT NULL DEFAULT '',
    kundennummer TEXT NOT NULL DEFAULT '',
    aktiv INTEGER NOT NULL DEFAULT 1,
    erstellt TEXT NOT NULL,
    geaendert TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_stamm_lieferanten_name
    ON stamm_lieferanten(unternehmen_id, schluessel);
CREATE TABLE IF NOT EXISTS einkaufspreis_historie (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unternehmen_id INTEGER NOT NULL DEFAULT 1,
    product_id INTEGER NOT NULL,
    haendler_zeile_id INTEGER,
    lieferant_id INTEGER,
    lieferant_name TEXT NOT NULL DEFAULT '',
    artikelnummer TEXT NOT NULL DEFAULT '',
    alter_preis REAL,
    neuer_preis REAL,
    inhalt_menge REAL,
    inhalt_einheit TEXT,
    preis_je_basis TEXT,
    basis TEXT,
    zeitpunkt TEXT NOT NULL,
    benutzer TEXT NOT NULL DEFAULT '',
    herkunft TEXT NOT NULL DEFAULT 'manuell',
    beleg_bezug TEXT NOT NULL DEFAULT '',
    bemerkung TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_eph_produkt ON einkaufspreis_historie(unternehmen_id, product_id, id);
CREATE TABLE IF NOT EXISTS stamm_vorschlaege (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unternehmen_id INTEGER NOT NULL DEFAULT 1,
    art TEXT NOT NULL,
    product_id INTEGER NOT NULL DEFAULT 0,
    bezug_id INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'offen',
    erzeugt TEXT NOT NULL,
    entschieden_von TEXT NOT NULL DEFAULT '',
    entschieden_am TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_stamm_vorschlaege_eindeutig
    ON stamm_vorschlaege(unternehmen_id, art, product_id, bezug_id);
CREATE TABLE IF NOT EXISTS stamm_migration (
    schritt TEXT PRIMARY KEY,
    zeit TEXT NOT NULL,
    angelegt INTEGER NOT NULL DEFAULT 0
);
"""


# ================================================================ Lieferanten

def lieferant_holen(con, unternehmen_id, name, art=ART_LIEFERANT, anlegen=True):
    """Der Lieferant mit diesem Namen (Groß-/Kleinschreibung und Leerzeichen egal)."""
    name = (name or "").strip() or "Unbekannt"
    key = schluessel(name) or "unbekannt"
    zeile = con.execute(
        "SELECT * FROM stamm_lieferanten WHERE unternehmen_id=? AND schluessel=?",
        (unternehmen_id, key)).fetchone()
    if zeile or not anlegen:
        return zeile
    con.execute(
        "INSERT INTO stamm_lieferanten (unternehmen_id, name, schluessel, art, erstellt) VALUES (?, ?, ?, ?, ?)",
        (unternehmen_id, name, key, art, jetzt()))
    return con.execute("SELECT * FROM stamm_lieferanten WHERE unternehmen_id=? AND schluessel=?",
                       (unternehmen_id, key)).fetchone()


def lieferant_speichern(con, unternehmen_id, lieferant_id, felder):
    """Legt an (``lieferant_id`` leer) oder ändert. Fehler als ValueError."""
    name = (felder.get("name") or "").strip()
    if not name:
        raise ValueError("Der Firmenname fehlt.")
    art = felder.get("art") or ART_LIEFERANT
    if art not in dict(ARTEN):
        art = ART_LIEFERANT
    key = schluessel(name)
    if not key:
        raise ValueError("Der Name enthält keine Buchstaben oder Ziffern.")
    doppelt = con.execute(
        "SELECT id FROM stamm_lieferanten WHERE unternehmen_id=? AND schluessel=? AND id<>?",
        (unternehmen_id, key, lieferant_id or 0)).fetchone()
    if doppelt:
        raise ValueError("Diesen Lieferanten gibt es schon.")
    werte = [felder.get(k, "").strip() for k in
             ("ansprechpartner", "telefon", "email", "adresse", "bestellinfo", "kundennummer")]
    aktiv = 1 if str(felder.get("aktiv", "1")) == "1" else 0
    if lieferant_id:
        alt = con.execute("SELECT * FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?",
                          (lieferant_id, unternehmen_id)).fetchone()
        if not alt:
            raise ValueError("Der Lieferant wurde nicht gefunden.")
        con.execute(
            "UPDATE stamm_lieferanten SET name=?, schluessel=?, art=?, ansprechpartner=?, telefon=?, email=?, "
            "adresse=?, bestellinfo=?, kundennummer=?, aktiv=?, geaendert=? WHERE id=? AND unternehmen_id=?",
            (name, key, art, *werte, aktiv, jetzt(), lieferant_id, unternehmen_id))
        if alt["name"] != name:
            # Der Freitext in den Händlerzeilen bleibt lesbar und mit dem Namen gleich
            con.execute("UPDATE produkt_haendler SET haendler=? WHERE lieferant_id=? AND unternehmen_id=?",
                        (name, lieferant_id, unternehmen_id))
        return lieferant_id
    cur = con.execute(
        "INSERT INTO stamm_lieferanten (unternehmen_id, name, schluessel, art, ansprechpartner, telefon, email, "
        "adresse, bestellinfo, kundennummer, aktiv, erstellt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (unternehmen_id, name, key, art, *werte, aktiv, jetzt()))
    return cur.lastrowid


# ================================================================ Preise und Historie

def _basis_preis(zeile, kalk_basis, dichte):
    """Preis je Basis der Kalkulation (Decimal) oder (None, Grund)."""
    if zeile["einkaufspreis"] is None:
        return None, "kein Preis"
    try:
        wert = preis_je(zeile["einkaufspreis"], zeile["inhalt_menge"], zeile["inhalt_einheit"],
                        kalk_basis, dichte=dichte)
    except (EinheitenFehler, ValueError) as fehler:
        return None, str(fehler)
    return wert, ""


def _kalk_basis(con, unternehmen_id, produkt, zeilen):
    """Die Einheit, in der das Produkt kalkuliert wird (kg, l oder st)."""
    gesetzt = (produkt["kalk_einheit"] or "").strip().lower() if "kalk_einheit" in produkt.keys() else ""
    info = einheit_info(gesetzt)
    if info and info[0] != GEBINDE:
        return BASIS[info[0]]
    # sonst: wie bisher die Einheit des gespeicherten wirksamen Preises, danach die erste Händlerzeile
    for quelle in [produkt["inhalt_einheit"]] + [z["inhalt_einheit"] for z in zeilen]:
        i = einheit_info(quelle)
        if i and i[0] != GEBINDE:
            return BASIS[i[0]]
    return "st"


KALK_METHODEN = {
    "bevorzugt": "Preis der bevorzugten Bezugsquelle",
    "guenstigster": "Günstigster vergleichbarer Preis",
    "manuell": "Manuell festgelegter Kalkulationspreis",
    "uebernommen": "Bisheriger Preis übernommen (noch nicht geprüft)",
}


def _kalk_setzen(con, unternehmen_id, product_id, zeile, status, grund, preis=None, menge=None, einheit=None, stand=None):
    """Schreibt den Kalkulationspreis am Artikel. ``zeile=None`` und kein Preis: Preis wird geleert (nie stillschweigend weiterverwendet)."""
    if zeile is not None:
        preis, menge, einheit, stand = zeile["einkaufspreis"], zeile["inhalt_menge"], zeile["inhalt_einheit"], zeile["preis_stand"]
    if preis is None:
        con.execute("UPDATE products SET einkaufspreis=NULL, preis_stand=NULL, kalk_status=?, kalk_grund=? "
                    "WHERE id=? AND unternehmen_id=?", (status, grund, product_id, unternehmen_id))
    else:
        con.execute("UPDATE products SET einkaufspreis=?, inhalt_menge=?, inhalt_einheit=?, preis_stand=?, "
                    "kalk_status=?, kalk_grund=? WHERE id=? AND unternehmen_id=?",
                    (preis, menge, einheit, stand, status, grund, product_id, unternehmen_id))


def _wirksamen_preis_neu_intern(con, unternehmen_id, product_id):
    """Bestimmt den Kalkulationspreis des Artikels nach der gewählten Methode.

    * ``bevorzugt`` (Standard): Preis der bevorzugten Bezugsquelle. Eine günstigere
      Quelle wird nur angezeigt, ändert die Kalkulation aber nicht.
    * ``guenstigster``: günstigster *vergleichbarer* Preis je kg, l oder Stück.
    * ``manuell``: ein bewusst festgelegter Preis je Kalkulationseinheit.
    * ``uebernommen``: der Preis aus dem Altbestand bleibt unangetastet, bis jemand wählt.

    Gibt es keinen gültigen Preis (keine aktive Quelle, Preis oder Gebindegröße fehlt),
    wird der Kalkulationspreis **geleert** und mit einer Begründung gekennzeichnet –
    ein früherer Preis wird nicht als aktuell weiterverwendet. Der Preisverlauf bleibt
    unberührt. Verkaufspreise werden nie angefasst.
    """
    produkt = con.execute("SELECT * FROM products WHERE id=? AND unternehmen_id=?",
                          (product_id, unternehmen_id)).fetchone()
    if not produkt:
        return None
    methode = produkt["kalk_methode"] or "bevorzugt"
    if not produkt["kalk_methode"]:
        con.execute("UPDATE products SET kalk_methode='bevorzugt' WHERE id=?", (product_id,))
    if methode == "uebernommen":
        return None
    alle = con.execute("SELECT * FROM produkt_haendler WHERE product_id=? AND unternehmen_id=? ORDER BY id",
                       (product_id, unternehmen_id)).fetchall()
    aktive = [z for z in alle if z["aktiv"]]
    basis = _kalk_basis(con, unternehmen_id, produkt, aktive)
    dichte = produkt["dichte"] if "dichte" in produkt.keys() else None

    if methode == "manuell":
        try:
            wert = dezimal(produkt["kalk_preis_manuell"])
            if wert <= 0:
                raise ValueError
        except (ValueError, TypeError):
            _kalk_setzen(con, unternehmen_id, product_id, None, "fehlt",
                         "Der manuell festgelegte Kalkulationspreis fehlt oder ist ungültig.")
            return None
        _kalk_setzen(con, unternehmen_id, product_id, None, "ok",
                     f"Manuell festgelegt: {als_kommazahl(wert)} € je {einheit_text(basis)}.",
                     preis=float(wert), menge=1.0, einheit=basis, stand=datetime.now(BERLIN).date().isoformat())
        return None

    if methode == "guenstigster":
        bester, bester_wert = None, None
        for z in aktive:
            if z["einkaufspreis"] is None:
                continue
            wert, _ = _basis_preis(z, basis, dichte)
            if wert is not None and (bester_wert is None or wert < bester_wert):
                bester, bester_wert = z, wert
        if bester is None:
            _kalk_setzen(con, unternehmen_id, product_id, None, "fehlt",
                         "Keine aktive Bezugsquelle mit gültigem Preis und eindeutiger Gebindegröße. "
                         "Der letzte bekannte Preis steht im Preisverlauf, wird aber nicht mehr verwendet.")
            return None
        _kalk_setzen(con, unternehmen_id, product_id, bester, "ok",
                     f"Günstigster vergleichbarer Preis: {bester['haendler']} mit "
                     f"{als_kommazahl(bester_wert)} € je {einheit_text(basis)}.")
        return bester

    # bevorzugt
    bevorzugt = next((z for z in alle if z["id"] == produkt["bevorzugt_bezug_id"]), None)
    if bevorzugt is None:
        gueltige = [z for z in aktive if z["einkaufspreis"] is not None]
        if len(aktive) == 1:
            bevorzugt = aktive[0]
            con.execute("UPDATE products SET bevorzugt_bezug_id=? WHERE id=?", (bevorzugt["id"], product_id))
        elif len(gueltige) == 0 and not aktive:
            _kalk_setzen(con, unternehmen_id, product_id, None, "fehlt",
                         "Keine aktive Bezugsquelle vorhanden. Der letzte bekannte Preis steht im Preisverlauf, "
                         "wird aber nicht mehr verwendet.")
            return None
        else:
            _kalk_setzen(con, unternehmen_id, product_id, None, "fehlt",
                         "Es ist keine bevorzugte Bezugsquelle gewählt – bitte eine auswählen.")
            return None
    if not bevorzugt["aktiv"]:
        _kalk_setzen(con, unternehmen_id, product_id, None, "fehlt",
                     f"Die bevorzugte Bezugsquelle „{bevorzugt['haendler']}“ ist nicht mehr aktiv. "
                     "Bitte eine andere bevorzugte Quelle wählen; ein früherer Preis wird nicht weiterverwendet.")
        return None
    wert, grund = _basis_preis(bevorzugt, basis, dichte)
    if wert is None:
        _kalk_setzen(con, unternehmen_id, product_id, None, "fehlt",
                     f"Die bevorzugte Bezugsquelle „{bevorzugt['haendler']}“ hat keinen verwendbaren Preis ({grund}).")
        return None
    _kalk_setzen(con, unternehmen_id, product_id, bevorzugt, "ok",
                 f"Bevorzugte Bezugsquelle „{bevorzugt['haendler']}“: {als_kommazahl(wert)} € je {einheit_text(basis)}.")
    return bevorzugt


# AP09: Rückrufe für die Kalkulation. Vorher: Stand der betroffenen Rezepte festhalten. Nachher: neu rechnen.
VOR_PREISAENDERUNG = []
NACH_PREISAENDERUNG = []


def _preisstand(con, unternehmen_id, product_id):
    z = con.execute("SELECT einkaufspreis, inhalt_menge, inhalt_einheit, kalk_status FROM products WHERE id=? AND unternehmen_id=?",
                    (product_id, unternehmen_id)).fetchone()
    return tuple(z) if z else None


def wirksamen_preis_neu(con, unternehmen_id, product_id, benutzer=""):
    """Bestimmt den Kalkulationspreis des Artikels neu (siehe ``_wirksamen_preis_neu_intern``).

    Ändert sich dabei der wirksame Preis, rechnen alle betroffenen Rezepte neu (AP09, ``kalkulation.py``)."""
    for rueckruf in VOR_PREISAENDERUNG:
        rueckruf(con, unternehmen_id, product_id)
    vorher = _preisstand(con, unternehmen_id, product_id)
    ergebnis = _wirksamen_preis_neu_intern(con, unternehmen_id, product_id)
    if vorher != _preisstand(con, unternehmen_id, product_id):
        for rueckruf in NACH_PREISAENDERUNG:
            rueckruf(con, unternehmen_id, product_id, benutzer)
    return ergebnis



def alternativen(produkt, zeilen):
    """Aktive Bezugsquellen, die je Kalkulationseinheit günstiger sind als der verwendete Preis.

    -> Liste (Name, Preis je Einheit als Decimal, Einheit). Nur zur Anzeige.
    """
    aktive = [z for z in zeilen if z["aktiv"] and z["einkaufspreis"] is not None]
    basis = _kalk_basis(None, None, produkt, aktive)
    dichte = produkt["dichte"] if "dichte" in produkt.keys() else None
    if produkt["einkaufspreis"] is None or not produkt["inhalt_menge"]:
        return []
    try:
        aktuell = preis_je(produkt["einkaufspreis"], produkt["inhalt_menge"], produkt["inhalt_einheit"], basis, dichte=dichte)
    except (EinheitenFehler, ValueError):
        return []
    ergebnis = []
    for z in aktive:
        if z["id"] == produkt["bevorzugt_bezug_id"]:
            continue
        wert, _ = _basis_preis(z, basis, dichte)
        if wert is not None and wert < aktuell:
            ergebnis.append((z["haendler"], wert, basis))
    return sorted(ergebnis, key=lambda x: x[1])


def kalk_einstellen(con, unternehmen_id, product_id, methode, bezug_id=None, manuell=None, benutzer=""):
    """Wählt Kalkulationsmethode, bevorzugte Quelle und ggf. manuellen Preis. Fehler als ValueError."""
    if methode not in KALK_METHODEN or methode == "uebernommen":
        raise ValueError("Unbekannte Kalkulationsmethode.")
    if not con.execute("SELECT 1 FROM products WHERE id=? AND unternehmen_id=?", (product_id, unternehmen_id)).fetchone():
        raise ValueError("Der Artikel wurde nicht gefunden.")
    if bezug_id:
        if not con.execute("SELECT 1 FROM produkt_haendler WHERE id=? AND product_id=? AND unternehmen_id=?",
                           (bezug_id, product_id, unternehmen_id)).fetchone():
            raise ValueError("Die gewählte Bezugsquelle gehört nicht zu diesem Artikel.")
    if methode == "bevorzugt" and not bezug_id:
        raise ValueError("Bitte eine bevorzugte Bezugsquelle auswählen.")
    manuell_text = None
    if methode == "manuell":
        wert = dezimal(manuell)
        if wert <= 0:
            raise ValueError("Der manuelle Kalkulationspreis muss größer als null sein.")
        manuell_text = format(wert.normalize(), "f")
    con.execute("UPDATE products SET kalk_methode=?, bevorzugt_bezug_id=COALESCE(?, bevorzugt_bezug_id), "
                "kalk_preis_manuell=COALESCE(?, kalk_preis_manuell) WHERE id=? AND unternehmen_id=?",
                (methode, bezug_id or None, manuell_text, product_id, unternehmen_id))
    wirksamen_preis_neu(con, unternehmen_id, product_id)
    con.execute("UPDATE stamm_vorschlaege SET status='erledigt', entschieden_von=?, entschieden_am=? "
                "WHERE unternehmen_id=? AND art='kalk_quelle' AND product_id=? AND status='offen'",
                (benutzer, jetzt(), unternehmen_id, product_id))


def historie_schreiben(con, unternehmen_id, product_id, zeile, alter_preis, benutzer, herkunft,
                       bemerkung="", beleg_bezug=""):
    """Ein Eintrag je Änderung: alt, neu, Zeitpunkt, Benutzer, Lieferant, Gebindebezug, Herkunft."""
    je_basis, basis = None, None
    try:
        dichte = con.execute("SELECT dichte FROM products WHERE id=? AND unternehmen_id=?",
                             (product_id, unternehmen_id)).fetchone()
        info = einheit_info(zeile["inhalt_einheit"])
        if info and info[0] != GEBINDE and zeile["einkaufspreis"] is not None:
            basis = BASIS[info[0]]
            je_basis = str(runde(preis_je(zeile["einkaufspreis"], zeile["inhalt_menge"],
                                          zeile["inhalt_einheit"], basis, dichte["dichte"] if dichte else None), 4))
    except (EinheitenFehler, ValueError):
        je_basis, basis = None, None
    lieferant = None
    if zeile["lieferant_id"]:
        lieferant = con.execute("SELECT name FROM stamm_lieferanten WHERE id=?", (zeile["lieferant_id"],)).fetchone()
    con.execute(
        "INSERT INTO einkaufspreis_historie (unternehmen_id, product_id, haendler_zeile_id, lieferant_id, lieferant_name, "
        "artikelnummer, alter_preis, neuer_preis, inhalt_menge, inhalt_einheit, preis_je_basis, basis, zeitpunkt, "
        "benutzer, herkunft, beleg_bezug, bemerkung) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (unternehmen_id, product_id, zeile["id"], zeile["lieferant_id"],
         (lieferant["name"] if lieferant else zeile["haendler"]) or "", zeile["artikelnummer"] or "",
         alter_preis, zeile["einkaufspreis"], zeile["inhalt_menge"], zeile["inhalt_einheit"], je_basis, basis,
         jetzt(), benutzer or "", herkunft, beleg_bezug, bemerkung))


def bezugszeile_speichern(con, unternehmen_id, product_id, lieferant_name, artikelnummer=None, preis=None,
                          inhalt_menge=None, inhalt_einheit=None, bestelleinheit=None, benutzer="",
                          herkunft="manuell", stand=None, bemerkung="", zeile_id=None, aktiv=None,
                          gebinde_bestaetigt=None, lieferant_id=None, neue_zeile=False, beleg_bezug=""):
    """Legt eine Bezugszeile (Lieferant – Artikel) an oder ändert sie.

    Das ist der **einzige** Weg, einen Einkaufspreis zu ändern. Er prüft die
    Angaben, schreibt die Historie und berechnet den wirksamen Preis neu.
    Gibt (Zeile, geändert) zurück; Fehler als ``ValueError``.

    ``neue_zeile=True`` (Formular „Neue Bezugsquelle“): legt immer eine eigene
    Zeile an, damit ein Lieferant mit mehreren Gebinden und Nummern möglich ist.
    Ohne das Merkmal gilt die bisherige Regel der Altmodule: eine Zeile je
    Lieferant und Artikel wird aufgefrischt.
    """
    if not con.execute("SELECT 1 FROM products WHERE id=? AND unternehmen_id=?",
                       (product_id, unternehmen_id)).fetchone():
        raise ValueError("Der Artikel wurde nicht gefunden.")
    preis_d = dezimal(preis) if preis not in (None, "") else None
    if preis_d is not None and preis_d < 0:
        raise ValueError("Ein Preis darf nicht negativ sein.")
    menge_d = dezimal(inhalt_menge) if inhalt_menge not in (None, "") else None
    if menge_d is not None and menge_d <= 0:
        raise ValueError("Der Inhalt eines Gebindes muss größer als null sein.")
    if inhalt_einheit not in (None, ""):
        info = einheit_info(inhalt_einheit)
        if not info or info[0] == GEBINDE:
            raise ValueError("Der Inhalt braucht eine Einheit: kg, g, l, ml oder Stück.")
        inhalt_einheit = info[2]
    if lieferant_id:
        lief = con.execute("SELECT * FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?",
                           (lieferant_id, unternehmen_id)).fetchone()
        if not lief:
            raise ValueError("Der Lieferant wurde nicht gefunden.")
    else:
        lief = lieferant_holen(con, unternehmen_id, lieferant_name)
    nummer = str(artikelnummer).strip() if artikelnummer not in (None, "") else None
    stand = stand or datetime.now(BERLIN).date().isoformat()

    zeile = None
    if zeile_id:
        zeile = con.execute("SELECT * FROM produkt_haendler WHERE id=? AND unternehmen_id=? AND product_id=?",
                            (zeile_id, unternehmen_id, product_id)).fetchone()
        if not zeile:
            raise ValueError("Die Bezugszeile wurde nicht gefunden.")
    if nummer:
        fremd = con.execute(
            "SELECT ph.product_id, p.name FROM produkt_haendler ph JOIN products p ON p.id=ph.product_id "
            "WHERE ph.unternehmen_id=? AND ph.lieferant_id=? AND ph.artikelnummer=? AND ph.product_id<>? "
            "AND p.deleted_at IS NULL AND (? IS NULL OR ph.id<>?)",
            (unternehmen_id, lief["id"], nummer, product_id, zeile["id"] if zeile else None, zeile["id"] if zeile else None)).fetchone()
        if fremd:
            raise ValueError(
                f"Die Lieferantenartikelnummer {nummer} von {lief['name']} gehört schon zum Artikel „{fremd['name']}“ "
                f"(Nr. {fremd['product_id']}). Sie wurde nicht umgehängt – bitte bewusst prüfen, ob es derselbe Artikel ist "
                "(dann zusammenführen) oder die Nummer falsch ist.")
    if not zeile and nummer:
        zeile = con.execute(
            "SELECT * FROM produkt_haendler WHERE unternehmen_id=? AND lieferant_id=? AND artikelnummer=? AND product_id=?",
            (unternehmen_id, lief["id"], nummer, product_id)).fetchone()
    if not zeile and neue_zeile:
        vorhanden = con.execute(
            "SELECT 1 FROM produkt_haendler WHERE unternehmen_id=? AND product_id=? AND lieferant_id=? "
            "AND COALESCE(artikelnummer,'')=?", (unternehmen_id, product_id, lief["id"], nummer or "")).fetchone()
        if vorhanden:
            raise ValueError("Diese Bezugsquelle gibt es bei diesem Artikel schon – bitte die bestehende Zeile ändern.")
    elif not zeile:
        zeile = con.execute(
            "SELECT * FROM produkt_haendler WHERE unternehmen_id=? AND product_id=? AND lieferant_id=?",
            (unternehmen_id, product_id, lief["id"])).fetchone() if not zeile_id else None
    be = bestelleinheit if bestelleinheit not in (None,) else None
    if be:
        bi = einheit_info(be)
        if not bi:
            raise ValueError("Die Bestelleinheit ist unbekannt.")
        be = bi[2]

    if zeile:
        alt_preis = zeile["einkaufspreis"]
        alt_menge, alt_einh = zeile["inhalt_menge"], zeile["inhalt_einheit"]
        neu_preis = als_speicherwert(preis_d) if preis_d is not None else alt_preis
        neu_menge = float(menge_d) if menge_d is not None else alt_menge
        neu_einh = inhalt_einheit or alt_einh
        con.execute(
            "UPDATE produkt_haendler SET lieferant_id=?, haendler=?, "
            "artikelnummer=COALESCE(?, artikelnummer), einkaufspreis=?, inhalt_menge=?, inhalt_einheit=?, "
            "bestelleinheit=COALESCE(?, bestelleinheit), preis_stand=?, "
            "aktiv=COALESCE(?, aktiv), gebinde_geprueft=COALESCE(?, gebinde_geprueft), geaendert=?, revision=revision+1 "
            "WHERE id=? AND unternehmen_id=?",
            (lief["id"], lief["name"], nummer, neu_preis, neu_menge, neu_einh, be,
             stand if neu_preis != alt_preis else zeile["preis_stand"],
             None if aktiv is None else int(bool(aktiv)),
             None if gebinde_bestaetigt is None else int(bool(gebinde_bestaetigt)),
             jetzt(), zeile["id"], unternehmen_id))
        geaendert = (neu_preis != alt_preis) or (neu_menge != alt_menge) or (neu_einh != alt_einh)
        neu = con.execute("SELECT * FROM produkt_haendler WHERE id=?", (zeile["id"],)).fetchone()
        if geaendert:
            historie_schreiben(con, unternehmen_id, product_id, neu, alt_preis, benutzer, herkunft, bemerkung, beleg_bezug)
    else:
        cur = con.execute(
            "INSERT INTO produkt_haendler (unternehmen_id, product_id, lieferant_id, haendler, artikelnummer, "
            "einkaufspreis, inhalt_menge, inhalt_einheit, bestelleinheit, preis_stand, aktiv, gebinde_geprueft, geaendert) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (unternehmen_id, product_id, lief["id"], lief["name"], nummer,
             als_speicherwert(preis_d) if preis_d is not None else None,
             float(menge_d) if menge_d is not None else None, inhalt_einheit, be, stand,
             1 if aktiv is None else int(bool(aktiv)), int(bool(gebinde_bestaetigt)), jetzt()))
        neu = con.execute("SELECT * FROM produkt_haendler WHERE id=?", (cur.lastrowid,)).fetchone()
        geaendert = True
        historie_schreiben(con, unternehmen_id, product_id, neu, None, benutzer, herkunft, bemerkung, beleg_bezug)
    prod = con.execute("SELECT bevorzugt_bezug_id FROM products WHERE id=?", (product_id,)).fetchone()
    if prod and not con.execute("SELECT 1 FROM produkt_haendler WHERE id=? AND product_id=? AND aktiv=1",
                                (prod["bevorzugt_bezug_id"], product_id)).fetchone() \
            and con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE product_id=? AND aktiv=1 AND unternehmen_id=?",
                            (product_id, unternehmen_id)).fetchone()[0] == 1 and neu["aktiv"]:
        con.execute("UPDATE products SET bevorzugt_bezug_id=? WHERE id=?", (neu["id"], product_id))
    wirksamen_preis_neu(con, unternehmen_id, product_id)
    return neu, geaendert


def historie(con, unternehmen_id, product_id, grenze=200):
    return con.execute(
        "SELECT * FROM einkaufspreis_historie WHERE unternehmen_id=? AND product_id=? ORDER BY id DESC LIMIT ?",
        (unternehmen_id, product_id, grenze)).fetchall()


# ================================================================ Verwendung, Warnungen

def verwendung(con, unternehmen_id, product_id):
    """Wo wird der Artikel gebraucht? Grundlage für das Löschverbot."""
    def zahl(sql, *wer):
        return int(con.execute(sql, wer).fetchone()[0])
    return {
        "bestellungen": zahl("SELECT COUNT(*) FROM order_items WHERE product_id=? AND unternehmen_id=?",
                             product_id, unternehmen_id),
        "rezepte": zahl("SELECT COUNT(*) FROM rezept_zutaten WHERE product_id=? AND unternehmen_id=?",
                        product_id, unternehmen_id),
        "inventuren": zahl("SELECT COUNT(DISTINCT inventur_id) FROM inventur_posten WHERE product_id=? AND unternehmen_id=?",
                           product_id, unternehmen_id),
    }


def wird_verwendet(con, unternehmen_id, product_id):
    return sum(verwendung(con, unternehmen_id, product_id).values()) > 0


def warnungen(produkt, zeilen):
    """Verständliche Hinweise zu unvollständigen oder widersprüchlichen Artikeldaten.

    -> Liste von (Schwere, Text); Schwere ``fehler`` oder ``warnung``.
    """
    ergebnis = []
    aktive = [z for z in zeilen if z["aktiv"]]
    if not aktive:
        ergebnis.append(("fehler", "Kein Lieferant oder keine Bezugsquelle hinterlegt."))
    if aktive and all(z["einkaufspreis"] is None for z in aktive):
        ergebnis.append(("warnung", "Es ist noch kein Einkaufspreis eingetragen."))
    dichte = produkt["dichte"] if "dichte" in produkt.keys() else None
    gesetzt = (produkt["kalk_einheit"] or "") if "kalk_einheit" in produkt.keys() else ""
    basis = _kalk_basis(None, None, produkt, aktive)
    for z in aktive:
        if z["einkaufspreis"] is None:
            continue
        name = z["haendler"]
        if z["inhalt_menge"] is None or not z["inhalt_einheit"]:
            ergebnis.append(("fehler", f"{name}: Gebindegröße fehlt – der Preis je Einheit ist nicht berechenbar."))
            continue
        try:
            preis_je(z["einkaufspreis"], z["inhalt_menge"], z["inhalt_einheit"], basis, dichte=dichte)
        except (EinheitenFehler, ValueError) as fehler:
            ergebnis.append(("fehler", f"{name}: {fehler}"))
        if not z["gebinde_geprueft"]:
            status, hinweis = gebinde_pruefen(produkt["package_size"], z["inhalt_menge"], z["inhalt_einheit"])
            if status != "sicher":
                ergebnis.append(("warnung", f"{name}: Gebindegröße noch nicht bestätigt. {hinweis}"))
    preise = {}
    for z in aktive:
        wert, _ = _basis_preis(z, basis, dichte) if z["einkaufspreis"] is not None else (None, "")
        if wert is not None:
            preise[z["haendler"]] = wert
    if len(preise) > 1 and max(preise.values()) > 3 * min(preise.values()) > 0:
        ergebnis.append(("warnung", "Die Preise der Lieferanten liegen sehr weit auseinander – bitte Gebindegrößen prüfen."))
    if not gesetzt and aktive:
        pass  # die Kalkulationseinheit folgt dann dem Gebinde; kein Fehler
    if "kalk_status" in produkt.keys():
        if produkt["kalk_status"] == "fehlt":
            ergebnis.append(("fehler", "Kein gültiger Kalkulationspreis: " + (produkt["kalk_grund"] or "")))
        elif produkt["kalk_methode"] == "uebernommen":
            ergebnis.append(("warnung", "Der Kalkulationspreis stammt unverändert aus dem Altbestand – bitte bevorzugte Bezugsquelle wählen."))
    if not (produkt["category"] or "").strip():
        ergebnis.append(("warnung", "Keine Kategorie gewählt."))
    return ergebnis


# ================================================================ Dubletten und Zusammenführen

def dublette_von(con, unternehmen_id, name, package_size, ausser_id=0):
    """Ein bereits vorhandener, noch nicht gelöschter Artikel mit gleichem Namen und Gebinde."""
    key_n, key_p = schluessel(name), schluessel(package_size)
    for p in con.execute(
            "SELECT id, name, package_size FROM products WHERE unternehmen_id=? AND deleted_at IS NULL AND id<>?",
            (unternehmen_id, ausser_id or 0)):
        if schluessel(p["name"]) == key_n and schluessel(p["package_size"]) == key_p:
            return p
    return None


def artikel_zusammenfuehren(con, unternehmen_id, behalten_id, entfernen_id, benutzer=""):
    """Führt zwei *eindeutig identische* Artikel zusammen. Nichts geht verloren.

    * Bezugszeilen und Rezeptzutaten wandern zum behaltenen Artikel.
    * Alte Bestellungen und abgeschlossene Inventuren bleiben unverändert (sie
      tragen eigene Namens- und Preiskopien).
    * Der entfernte Artikel wird deaktiviert und verweist auf den behaltenen.
    """
    a = con.execute("SELECT * FROM products WHERE id=? AND unternehmen_id=?", (behalten_id, unternehmen_id)).fetchone()
    b = con.execute("SELECT * FROM products WHERE id=? AND unternehmen_id=?", (entfernen_id, unternehmen_id)).fetchone()
    if not a or not b or a["id"] == b["id"]:
        raise ValueError("Die beiden Artikel wurden nicht gefunden.")
    if (schluessel(a["name"]), schluessel(a["package_size"]), schluessel(a["category"])) != \
       (schluessel(b["name"]), schluessel(b["package_size"]), schluessel(b["category"])):
        raise ValueError("Die Artikel sind nicht eindeutig identisch (Name, Gebinde und Kategorie müssen gleich sein). "
                         "Bitte von Hand prüfen.")
    if b["deleted_at"] or a["deleted_at"]:
        raise ValueError("Ein Artikel ist bereits gelöscht.")
    with dbk.transaktion(con):
        for z in con.execute("SELECT * FROM produkt_haendler WHERE product_id=? AND unternehmen_id=?",
                             (entfernen_id, unternehmen_id)).fetchall():
            # Nur eine wirklich gleiche Zeile (gleicher Lieferant, gleiche Lieferantennummer, gleiches Gebinde)
            # wird als Doppel stillgelegt. Andere Gebinde oder Nummern desselben Lieferanten bleiben aktiv.
            gleich = con.execute(
                "SELECT id FROM produkt_haendler WHERE product_id=? AND unternehmen_id=? AND lieferant_id IS ? "
                "AND COALESCE(artikelnummer,'')=? AND inhalt_menge IS ? AND inhalt_einheit IS ?",
                (behalten_id, unternehmen_id, z["lieferant_id"], z["artikelnummer"] or "",
                 z["inhalt_menge"], z["inhalt_einheit"])).fetchone()
            if gleich:
                con.execute("UPDATE produkt_haendler SET aktiv=0, geaendert=?, revision=revision+1 WHERE id=?", (jetzt(), z["id"]))
            con.execute("UPDATE produkt_haendler SET product_id=?, revision=revision+1 WHERE id=?", (behalten_id, z["id"]))
        con.execute("UPDATE einkaufspreis_historie SET product_id=? WHERE product_id=? AND unternehmen_id=?",
                    (behalten_id, entfernen_id, unternehmen_id))
        con.execute("UPDATE rezept_zutaten SET product_id=? WHERE product_id=? AND unternehmen_id=?",
                    (behalten_id, entfernen_id, unternehmen_id))
        con.execute("UPDATE products SET active=0, zusammengefuehrt_in=?, deleted_at=? WHERE id=? AND unternehmen_id=?",
                    (behalten_id, jetzt(), entfernen_id, unternehmen_id))
        wirksamen_preis_neu(con, unternehmen_id, behalten_id)
        con.execute(
            "UPDATE stamm_vorschlaege SET status='erledigt', entschieden_von=?, entschieden_am=? "
            "WHERE unternehmen_id=? AND art='artikel_dublette' AND status='offen' AND "
            "((product_id=? AND bezug_id=?) OR (product_id=? AND bezug_id=?))",
            (benutzer, jetzt(), unternehmen_id, behalten_id, entfernen_id, entfernen_id, behalten_id))


# ================================================================ Prüfliste

def vorschlag_anlegen(con, unternehmen_id, art, product_id, bezug_id, text):
    cur = con.execute(
        "INSERT OR IGNORE INTO stamm_vorschlaege (unternehmen_id, art, product_id, bezug_id, text, erzeugt) "
        "VALUES (?,?,?,?,?,?)", (unternehmen_id, art, product_id, bezug_id, text, jetzt()))
    return cur.rowcount


def vorschlag_entscheiden(con, unternehmen_id, vorschlag_id, status, benutzer):
    con.execute(
        "UPDATE stamm_vorschlaege SET status=?, entschieden_von=?, entschieden_am=? "
        "WHERE id=? AND unternehmen_id=? AND status='offen'",
        (status, benutzer, jetzt(), vorschlag_id, unternehmen_id))


def gebinde_bestaetigen(con, unternehmen_id, zeile_id, menge, einheit, benutzer):
    """Die Gebindegröße einer Bezugszeile prüfen und bestätigen (oder korrigieren)."""
    z = con.execute("SELECT * FROM produkt_haendler WHERE id=? AND unternehmen_id=?",
                    (zeile_id, unternehmen_id)).fetchone()
    if not z:
        raise ValueError("Die Bezugszeile wurde nicht gefunden.")
    with dbk.transaktion(con):
        bezugszeile_speichern(con, unternehmen_id, z["product_id"], z["haendler"], zeile_id=zeile_id,
                              inhalt_menge=menge, inhalt_einheit=einheit, benutzer=benutzer,
                              herkunft="gebinde_bestaetigt", gebinde_bestaetigt=True, lieferant_id=z["lieferant_id"],
                              bemerkung="Gebindegröße bestätigt")
        con.execute(
            "UPDATE stamm_vorschlaege SET status='erledigt', entschieden_von=?, entschieden_am=? "
            "WHERE unternehmen_id=? AND art='gebinde_geraten' AND bezug_id=? AND status='offen'",
            (benutzer, jetzt(), unternehmen_id, zeile_id))


# ================================================================ Struktur und Übernahme

def _spalten(con):
    for tabelle, spalte, definition in (
        ("produkt_haendler", "lieferant_id", "INTEGER"),
        ("produkt_haendler", "bestelleinheit", "TEXT"),
        ("produkt_haendler", "gebinde_geprueft", "INTEGER NOT NULL DEFAULT 0"),
        ("produkt_haendler", "aktiv", "INTEGER NOT NULL DEFAULT 1"),
        ("produkt_haendler", "geaendert", "TEXT"),
        ("produkt_haendler", "revision", "INTEGER NOT NULL DEFAULT 0"),
        ("products", "kalk_einheit", "TEXT"),
        ("products", "bestelleinheit", "TEXT"),
        ("products", "dichte", "TEXT"),
        ("products", "zusammengefuehrt_in", "INTEGER"),
        ("products", "kalk_methode", "TEXT"),          # bevorzugt | guenstigster | manuell | uebernommen
        ("products", "bevorzugt_bezug_id", "INTEGER"),  # bevorzugte Bezugsquelle (produkt_haendler.id)
        ("products", "kalk_preis_manuell", "TEXT"),     # manueller Kalkulationspreis je Kalkulationseinheit
        ("products", "kalk_status", "TEXT"),            # ok | fehlt | pruefen
        ("products", "kalk_grund", "TEXT"),             # verständliche Begründung des Kalkulationspreises
    ):
        dbk.spalte_ergaenzen(con, tabelle, spalte, definition)


def init(db_pfad):
    """Beim Programmstart: Struktur anlegen und Altbestand übernehmen. Mehrfach ausführbar."""
    con = dbk.verbinden(db_pfad)
    try:
        con.executescript(STRUKTUR)
        _spalten(con)
        con.execute("CREATE INDEX IF NOT EXISTS idx_ph_lieferant ON produkt_haendler(unternehmen_id, lieferant_id)")
        con.commit()
        return uebernehmen(con)
    finally:
        con.close()


_ZAEHLER = ("products", "produkt_haendler", "order_items", "orders", "rezepte", "rezept_zutaten",
            "inventuren", "inventur_posten")


def uebernehmen(con):
    """Übernimmt den Altbestand in die zentrale Struktur (AP04, Abschnitt 8).

    * Lieferanten aus den Freitexten, zusammengelegt nur bei gleichem Namen
      (Groß-/Kleinschreibung und Leerzeichen egal). Ähnliche Namen kommen als
      Vorschlag in die Prüfliste, nie automatisch zusammen.
    * Erste Einträge der Preishistorie aus dem letzten bekannten Stand.
    * Prüfliste: geratene Gebindegrößen, mögliche Dubletten.
    Nichts wird gelöscht oder überschrieben; die Zählstände werden vorher und
    nachher verglichen. Doppelt ausgeführt entsteht nichts doppelt.
    """
    vorher = dbk.zaehlstand(con, nur=set(_ZAEHLER))
    angelegt = {"lieferanten": 0, "historie": 0, "vorschlaege": 0}
    with dbk.transaktion(con):
        for unternehmen in [r[0] for r in con.execute("SELECT DISTINCT unternehmen_id FROM products").fetchall()]:
            _lieferanten_uebernehmen(con, unternehmen, angelegt)
            _historie_beginnen(con, unternehmen, angelegt)
            _pruefliste_fuellen(con, unternehmen, angelegt)
            _kalk_uebernehmen(con, unternehmen, angelegt)
        nachher = dbk.zaehlstand(con, nur=set(_ZAEHLER))
        if vorher != nachher:
            raise RuntimeError(f"Übernahme abgebrochen: Zählstände weichen ab ({vorher} gegen {nachher}).")
        con.execute("INSERT OR REPLACE INTO stamm_migration (schritt, zeit, angelegt) VALUES (?, ?, ?)",
                    ("uebernahme_v1", jetzt(), sum(angelegt.values())))
    return angelegt


def _lieferanten_uebernehmen(con, unternehmen, angelegt):
    haeufig = {}
    namen = [r[0] for r in con.execute(
        "SELECT haendler FROM produkt_haendler WHERE unternehmen_id=? AND lieferant_id IS NULL", (unternehmen,))]
    namen += [r[0] for r in con.execute(
        "SELECT source FROM products WHERE unternehmen_id=? AND TRIM(COALESCE(source,''))<>''", (unternehmen,))]
    for n in namen:
        n = (n or "").strip()
        if n:
            haeufig.setdefault(schluessel(n), {}).setdefault(n, 0)
            haeufig[schluessel(n)][n] += 1
    for key, varianten in haeufig.items():
        if not key:
            continue
        if con.execute("SELECT 1 FROM stamm_lieferanten WHERE unternehmen_id=? AND schluessel=?",
                       (unternehmen, key)).fetchone():
            continue
        anzeige = max(varianten, key=lambda n: (varianten[n], n))
        con.execute("INSERT INTO stamm_lieferanten (unternehmen_id, name, schluessel, art, erstellt) VALUES (?,?,?,?,?)",
                    (unternehmen, anzeige, key, ART_LIEFERANT, jetzt()))
        angelegt["lieferanten"] += 1
    zuordnung = {r["schluessel"]: r["id"] for r in con.execute(
        "SELECT id, schluessel FROM stamm_lieferanten WHERE unternehmen_id=?", (unternehmen,))}
    for z in con.execute("SELECT id, haendler FROM produkt_haendler WHERE unternehmen_id=? AND lieferant_id IS NULL",
                         (unternehmen,)).fetchall():
        lid = zuordnung.get(schluessel(z["haendler"]) or "")
        if lid:
            con.execute("UPDATE produkt_haendler SET lieferant_id=? WHERE id=?", (lid, z["id"]))
    # ähnliche, aber nicht gleiche Namen: nur Vorschlag
    liste = con.execute("SELECT id, name FROM stamm_lieferanten WHERE unternehmen_id=? ORDER BY id", (unternehmen,)).fetchall()
    for i, a in enumerate(liste):
        for b in liste[i + 1:]:
            ka, kb = schluessel(a["name"]), schluessel(b["name"])
            if (ka in kb or kb in ka or aehnlich(a["name"], b["name"]) >= 0.8) and ka != kb:
                angelegt["vorschlaege"] += vorschlag_anlegen(
                    con, unternehmen, "lieferant_aehnlich", a["id"], b["id"],
                    f"„{a['name']}“ und „{b['name']}“ sind vielleicht derselbe Lieferant. Nicht automatisch zusammengelegt.")


def _historie_beginnen(con, unternehmen, angelegt):
    for z in con.execute(
            "SELECT * FROM produkt_haendler WHERE unternehmen_id=? AND einkaufspreis IS NOT NULL AND id NOT IN "
            "(SELECT haendler_zeile_id FROM einkaufspreis_historie WHERE haendler_zeile_id IS NOT NULL)",
            (unternehmen,)).fetchall():
        historie_schreiben(con, unternehmen, z["product_id"], z, None, "System", "migration",
                           "Erster bekannter Stand aus dem Altbestand")
        stand = z["preis_stand"]
        if stand and re.match(r"\d{4}-\d{2}-\d{2}", str(stand)):
            con.execute("UPDATE einkaufspreis_historie SET zeitpunkt=? WHERE id=last_insert_rowid()",
                        (str(stand)[:10] + "T00:00:00",))
        angelegt["historie"] += 1


def _kalk_uebernehmen(con, unternehmen, angelegt):
    """Kalkulationsmethode für den Altbestand festlegen, **ohne einen Preis zu ändern**.

    Passt der bisherige Kalkulationspreis genau zu einer Bezugsquelle, wird diese als bevorzugte
    Quelle eingetragen (der Preis bleibt dadurch gleich). Passt er zu keiner oder zu mehreren
    unterschiedlichen, bleibt der Preis unverändert stehen (Methode „übernommen“) und der Artikel
    kommt mit einem Vorschlag in die Prüfliste.
    """
    for p in con.execute("SELECT * FROM products WHERE unternehmen_id=? AND kalk_methode IS NULL", (unternehmen,)).fetchall():
        zeilen = con.execute("SELECT * FROM produkt_haendler WHERE product_id=? AND unternehmen_id=? AND aktiv=1 "
                             "ORDER BY id", (p["id"], unternehmen)).fetchall()
        if p["einkaufspreis"] is None:
            wahl = zeilen[0]["id"] if len(zeilen) == 1 else None
            con.execute("UPDATE products SET kalk_methode='bevorzugt', bevorzugt_bezug_id=?, kalk_status=NULL WHERE id=?",
                        (wahl, p["id"]))
            continue
        passend = [z for z in zeilen if z["einkaufspreis"] == p["einkaufspreis"]
                   and z["inhalt_menge"] == p["inhalt_menge"] and z["inhalt_einheit"] == p["inhalt_einheit"]]
        if len(passend) == 1:
            con.execute("UPDATE products SET kalk_methode='bevorzugt', bevorzugt_bezug_id=?, kalk_status='ok', "
                        "kalk_grund=? WHERE id=?",
                        (passend[0]["id"], f"Aus dem Altbestand übernommen: der bisherige Preis stammt von „{passend[0]['haendler']}“.",
                         p["id"]))
        else:
            con.execute("UPDATE products SET kalk_methode='uebernommen', kalk_status='pruefen', kalk_grund=? WHERE id=?",
                        ("Der bisherige Kalkulationspreis wurde unverändert übernommen. Er lässt sich keiner Bezugsquelle "
                         "eindeutig zuordnen – bitte bevorzugte Quelle wählen.", p["id"]))
            if p["deleted_at"] is None:
                angelegt["vorschlaege"] += vorschlag_anlegen(
                    con, unternehmen, "kalk_quelle", p["id"], 0,
                    f"„{p['name']}“: Der bisherige Kalkulationspreis passt zu keiner einzelnen Bezugsquelle. "
                    "Er bleibt unverändert, bis die bevorzugte Quelle gewählt ist.")


def _pruefliste_fuellen(con, unternehmen, angelegt):
    produkte = {p["id"]: p for p in con.execute(
        "SELECT * FROM products WHERE unternehmen_id=? AND deleted_at IS NULL", (unternehmen,))}
    for z in con.execute("SELECT * FROM produkt_haendler WHERE unternehmen_id=? AND gebinde_geprueft=0 AND aktiv=1",
                         (unternehmen,)).fetchall():
        p = produkte.get(z["product_id"])
        if not p:
            continue
        status, hinweis = gebinde_pruefen(p["package_size"], z["inhalt_menge"], z["inhalt_einheit"])
        if status != "sicher":
            angelegt["vorschlaege"] += vorschlag_anlegen(
                con, unternehmen, "gebinde_geraten", p["id"], z["id"],
                f"{p['name']} · {z['haendler']}: Gebindetext „{p['package_size']}“, gespeichert "
                f"{z['inhalt_menge'] if z['inhalt_menge'] is not None else '–'} {z['inhalt_einheit'] or ''}. {hinweis}")
        else:
            con.execute("UPDATE produkt_haendler SET gebinde_geprueft=1 WHERE id=?", (z["id"],))
    nach_name = {}
    for p in produkte.values():
        nach_name.setdefault(schluessel(p["name"]), []).append(p)
    for gruppe in nach_name.values():
        if len(gruppe) < 2:
            continue
        gruppe.sort(key=lambda p: p["id"])
        for i, a in enumerate(gruppe):
            for b in gruppe[i + 1:]:
                identisch = (schluessel(a["package_size"]) == schluessel(b["package_size"])
                             and schluessel(a["category"]) == schluessel(b["category"]))
                text = (f"„{a['name']}“ gibt es doppelt (Nr. {a['id']} und {b['id']}). "
                        + ("Name, Gebinde und Kategorie sind gleich – Zusammenführen ist möglich."
                           if identisch else
                           "Gebinde oder Kategorie unterscheiden sich – bitte von Hand prüfen, nicht automatisch zusammenführen."))
                angelegt["vorschlaege"] += vorschlag_anlegen(con, unternehmen, "artikel_dublette", a["id"], b["id"], text)
