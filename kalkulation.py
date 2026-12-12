#!/usr/bin/env python3
"""AP09 – Kalkulation: Rezepte, Wareneinsatz, Neuberechnung bei Preisänderungen, Preisvorschläge.

Alles, was Rezepte durchrechnet oder bei einer Preisänderung neu rechnet, steht hier – nicht in ``app.py``.

Grundsätze
* Alle Einkaufspreise sind **Nettopreise**. Verkaufspreise werden brutto eingegeben und gespeichert; die
  Kalkulation rechnet mit dem Nettopreis (Brutto geteilt durch 1 + MwSt). Beides wird getrennt benannt.
* Die Mengen werden über die zentrale Einheitenumrechnung aus AP04 (``stammdaten.umrechnen``) umgerechnet.
  Kilogramm und Liter werden nie gleichgesetzt – dafür braucht der Artikel eine Dichte.
* Ein fehlender Preis wird nie als 0 € gerechnet. Die Kalkulation ist dann „unvollständig“ und sagt, was fehlt.
* Zutaten sind immer zentrale Artikel (``products``) oder ein anderes Rezept (Unterrezept, ``unterrezept_id``).
* Verkaufspreise ändern sich **nie** automatisch. ``preis_uebernehmen`` ist der einzige Weg und schreibt die
  Änderungshistorie. Ein verknüpftes Shop-Produkt wird nur auf ausdrücklichen Wunsch über die zentrale
  Produktverwaltung des Onlineshops angepasst; nach WordPress wird nichts veröffentlicht.
* Alles filtert nach ``unternehmen_id``.
"""
import math
from datetime import datetime
from zoneinfo import ZoneInfo

import datenbank as dbk
import stammdaten as stam

BERLIN = ZoneInfo("Europe/Berlin")
STANDARD_FAKTOR = 4.0
MAX_TIEFE = 6                       # tiefer verschachtelte Unterrezepte gelten als Fehler

STRUKTUR = """
CREATE TABLE IF NOT EXISTS kalk_staende (
    unternehmen_id INTEGER NOT NULL,
    rezept_id INTEGER NOT NULL,
    wareneinsatz REAL,
    je_portion REAL,
    ist_faktor REAL,
    ziel_faktor REAL,
    mindest_brutto REAL,
    empfohlen_brutto REAL,
    verkaufspreis_brutto REAL,
    vollstaendig INTEGER NOT NULL DEFAULT 1,
    stand TEXT NOT NULL,
    PRIMARY KEY (unternehmen_id, rezept_id)
);
CREATE TABLE IF NOT EXISTS kalk_auswirkungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unternehmen_id INTEGER NOT NULL,
    rezept_id INTEGER NOT NULL,
    rezept_name TEXT NOT NULL DEFAULT '',
    ausgeloest_artikel_id INTEGER,
    ausgeloest_artikel TEXT NOT NULL DEFAULT '',
    alt_wareneinsatz REAL,
    neu_wareneinsatz REAL,
    alt_faktor REAL,
    neu_faktor REAL,
    alt_empfohlen REAL,
    neu_empfohlen REAL,
    aktueller_vk REAL,
    ziel_faktor REAL,
    unter_ziel INTEGER NOT NULL DEFAULT 0,
    vollstaendig INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'offen',
    erzeugt TEXT NOT NULL,
    geaendert TEXT NOT NULL DEFAULT '',
    entschieden_von TEXT NOT NULL DEFAULT '',
    entschieden_am TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_kalk_ausw ON kalk_auswirkungen(unternehmen_id, status, rezept_id);
CREATE TABLE IF NOT EXISTS kalk_vk_historie (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unternehmen_id INTEGER NOT NULL,
    rezept_id INTEGER NOT NULL,
    alt_brutto REAL,
    neu_brutto REAL NOT NULL,
    shop_produkt_id INTEGER,
    shop_alt_cent INTEGER,
    shop_neu_cent INTEGER,
    auswirkung_id INTEGER,
    grund TEXT NOT NULL DEFAULT '',
    benutzer TEXT NOT NULL DEFAULT '',
    zeit TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_kalk_vkh ON kalk_vk_historie(unternehmen_id, rezept_id, id);
"""


class KalkFehler(ValueError):
    """Eine Eingabe ist nicht möglich. Der Text ist für Menschen gedacht."""


def jetzt():
    return datetime.now(BERLIN).strftime("%Y-%m-%dT%H:%M:%S")


def _spalte(con, tabelle, spalte, definition):
    if spalte not in [z[1] for z in con.execute(f"PRAGMA table_info({tabelle})").fetchall()]:
        con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {definition}")


def struktur(con):
    """Additiv und mehrfach ausführbar. Die Tabellen ``rezepte`` und ``rezept_zutaten`` legt ``app.kalk_init`` an."""
    con.executescript(STRUKTUR)
    _spalte(con, "rezepte", "unternehmen_id", "INTEGER NOT NULL DEFAULT 1")
    _spalte(con, "rezept_zutaten", "unternehmen_id", "INTEGER NOT NULL DEFAULT 1")
    _spalte(con, "rezept_zutaten", "unterrezept_id", "INTEGER")
    _spalte(con, "rezepte", "shop_produkt_id", "INTEGER")
    con.execute("CREATE INDEX IF NOT EXISTS idx_rezz_produkt ON rezept_zutaten(unternehmen_id, product_id)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_rezz_unter ON rezept_zutaten(unternehmen_id, unterrezept_id)")


def init(db_pfad):
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()
    stam.VOR_PREISAENDERUNG.append(_vor_preisaenderung)
    stam.NACH_PREISAENDERUNG.append(_nach_preisaenderung)


# ================================================================ Einstellungen

def standardfaktor(einstellungen=None):
    try:
        wert = float((einstellungen or {}).get("kalk_faktor") or 0)
    except (TypeError, ValueError):
        wert = 0.0
    return wert if wert > 0 else STANDARD_FAKTOR


# ================================================================ Laden

def rezept_holen(con, uid, rezept_id):
    return con.execute("SELECT * FROM rezepte WHERE id=? AND unternehmen_id=?", (rezept_id, uid)).fetchone()


def zutaten_holen(con, uid, rezept_id):
    return con.execute(
        """SELECT z.*, p.name AS produkt_name, p.package_size, p.source, p.einkaufspreis, p.inhalt_menge,
                  p.inhalt_einheit, p.kalk_status, p.kalk_grund, p.dichte, p.preis_stand, p.kalk_methode,
                  r.name AS unterrezept_name
           FROM rezept_zutaten z
           LEFT JOIN products p ON p.id = z.product_id AND p.unternehmen_id = ?
           LEFT JOIN rezepte r ON r.id = z.unterrezept_id AND r.unternehmen_id = ?
           WHERE z.rezept_id=? AND z.unternehmen_id=? ORDER BY z.id""",
        (uid, uid, rezept_id, uid)).fetchall()


# ================================================================ Rechnen

def _f(wert):
    return None if wert is None else float(wert)


def _basis_alt(einheit):
    """Wie bisher: Verpackungswörter zählen in Rezepten als Stück (Bestand bleibt unverändert)."""
    return stam.einheit_basis_alt(einheit)


def _kosten_artikel(z):
    """Kosten einer Zutat aus einem zentralen Artikel. -> (Kosten oder None, Hinweis)."""
    if not z["product_id"] or z["produkt_name"] is None:
        return None, "Artikel fehlt oder gelöscht – bitte einen zentralen Artikel zuordnen"
    if z["einkaufspreis"] is None:
        return None, ("Einkaufspreis fehlt: keine gültige Bezugsquelle mehr (letzter bekannter Preis nur im Preisverlauf)"
                      if z["kalk_status"] == "fehlt" else "kein Einkaufspreis hinterlegt")
    menge_g = z["inhalt_menge"] or 0
    if not menge_g > 0 or not z["inhalt_einheit"]:
        return None, "Inhalt je Gebinde fehlt"
    info = stam.einheit_info(z["einheit"])
    if not info:
        return None, f"Einheit „{z['einheit']}“ unbekannt"
    ziel = z["einheit"]
    if info[0] == stam.GEBINDE:               # Altbestand: Verpackungswort in der Zutat = Stück
        ziel = "st"
    try:
        je_ziel = stam.preis_je(z["einkaufspreis"], menge_g, z["inhalt_einheit"], ziel, dichte=z["dichte"])
        kosten = je_ziel * stam.dezimal(z["menge"] or 0)
    except stam.EinheitenFehler as fehler:
        return None, str(fehler)
    return float(kosten), ""


def rechnen_aus(con, uid, rezept, zutaten, faktor_standard, _pfad=()):
    """Rechnet ein Rezept durch. Gibt alles zurück, was eine Seite anzeigen muss.

    Der Aufbau entspricht dem früheren ``app.rezept_rechnen``; neu sind der Nettohinweis, der empfohlene
    Verkaufspreis, die letzte Preisaktualisierung und Unterrezepte.
    """
    ziel_faktor = rezept["faktor"] if rezept["faktor"] else faktor_standard
    posten, wareneinsatz, probleme = [], 0.0, []
    stand_liste = []
    for z in zutaten:
        unter = z["unterrezept_id"] if "unterrezept_id" in z.keys() else None
        zeile = {
            "id": z["id"], "produkt_id": z["product_id"], "unterrezept_id": unter,
            "name": (z["unterrezept_name"] or "– Unterrezept fehlt –") if unter else (z["produkt_name"] or "– gelöschtes Produkt –"),
            "menge": z["menge"], "einheit": z["einheit"], "gebinde": z["package_size"] or "",
            "kosten": None, "hinweis": "", "preis_stand": None, "ist_unterrezept": bool(unter),
        }
        if unter:
            kosten, hinweis = _kosten_unterrezept(con, uid, unter, z, faktor_standard, _pfad + (rezept["id"],))
        else:
            kosten, hinweis = _kosten_artikel(z)
            zeile["preis_stand"] = z["preis_stand"]
            if z["preis_stand"]:
                stand_liste.append(z["preis_stand"])
        zeile["kosten"], zeile["hinweis"] = kosten, hinweis
        if kosten is not None:
            wareneinsatz += kosten
        else:
            probleme.append(f"{zeile['name']}: {hinweis}")
        posten.append(zeile)

    # Hergestellte Menge aus den Zutaten: kg und Liter werden wie bisher addiert, Stück-Zutaten zählen nicht zur Masse.
    menge_aus_zutaten, menge_offen = 0.0, []
    for z in zutaten:
        basis, in_basis = _basis_alt(z["einheit"])[0], float(z["menge"] or 0) * _basis_alt(z["einheit"])[1]
        name = (z["unterrezept_name"] if ("unterrezept_id" in z.keys() and z["unterrezept_id"]) else z["produkt_name"]) or "Zutat"
        if basis in ("kg", "l"):
            menge_aus_zutaten += in_basis
        elif basis == "st":
            menge_offen.append(f"{name} (Stück)")
        else:
            menge_offen.append(f"{name} (Einheit unbekannt)")
    auto_menge = bool(rezept["menge_auto"]) if "menge_auto" in rezept.keys() else False
    menge = menge_aus_zutaten if (auto_menge and menge_aus_zutaten > 0) else (rezept["menge"] or 0)

    portionen = rezept["portionen"] or 0
    je_portion = (wareneinsatz / portionen) if portionen > 0 else None
    mwst = rezept["mwst"] if rezept["mwst"] is not None else 7.0
    vk_brutto = rezept["verkaufspreis"] or 0
    vk_netto = vk_brutto / (1 + mwst / 100) if vk_brutto else 0.0
    ist_faktor = (vk_netto / je_portion) if (je_portion and je_portion > 0 and vk_netto) else None
    mindest_netto = je_portion * ziel_faktor if je_portion else None
    mindest_brutto = mindest_netto * (1 + mwst / 100) if mindest_netto is not None else None
    einsatz_je_einheit = (wareneinsatz / menge) if menge > 0 else None
    vk_einheit_netto = einsatz_je_einheit * ziel_faktor if einsatz_je_einheit is not None else None
    vk_einheit_brutto = vk_einheit_netto * (1 + mwst / 100) if vk_einheit_netto is not None else None
    ist_einheit_brutto = ((vk_brutto * portionen) / menge) if (vk_brutto and portionen > 0 and menge > 0) else None
    if probleme:
        status = "unvollstaendig"
    elif ist_faktor is None:
        status = "offen"
    elif ist_faktor + 0.001 < ziel_faktor:
        status = "unter_ziel"
    else:
        status = "ok"
    empfohlen = empfohlener_preis(mindest_brutto) if (mindest_brutto is not None and not probleme) else None
    return {
        "posten": posten, "wareneinsatz": wareneinsatz, "je_portion": je_portion,
        "vk_brutto": vk_brutto, "vk_netto": vk_netto, "mwst": mwst,
        "ziel_faktor": ziel_faktor, "ist_faktor": ist_faktor,
        "menge": menge, "menge_aus_zutaten": menge_aus_zutaten, "menge_auto": auto_menge, "menge_offen": menge_offen,
        "einsatz_je_einheit": einsatz_je_einheit,
        "vk_einheit_netto": vk_einheit_netto, "vk_einheit_brutto": vk_einheit_brutto, "ist_einheit_brutto": ist_einheit_brutto,
        "mindest_netto": mindest_netto, "mindest_brutto": mindest_brutto, "empfohlen_brutto": empfohlen,
        "abweichung_brutto": (empfohlen - vk_brutto) if (empfohlen is not None and vk_brutto) else None,
        "status": status, "probleme": probleme, "vollstaendig": not probleme,
        "preis_stand": max(stand_liste) if stand_liste else None,
        "luecke_brutto": (mindest_brutto - vk_brutto) if (mindest_brutto is not None and vk_brutto and mindest_brutto > vk_brutto) else None,
        "teuerste": max([p for p in posten if p["kosten"] is not None], key=lambda p: p["kosten"], default=None),
        "netto_hinweis": "Alle Einkaufspreise und Kosten sind netto. Verkaufspreise werden brutto eingegeben; "
                         "gerechnet wird mit dem Nettopreis (ohne MwSt).",
    }


def empfohlener_preis(mindest_brutto):
    """Auf volle 10 Cent aufgerundet, damit der Zielfaktor sicher erreicht wird."""
    if mindest_brutto is None:
        return None
    return math.ceil(round(mindest_brutto * 10, 6)) / 10.0


def _kosten_unterrezept(con, uid, unter_id, z, faktor_standard, pfad):
    if unter_id in pfad or len(pfad) >= MAX_TIEFE:
        return None, "Unterrezept verweist auf sich selbst oder ist zu tief verschachtelt"
    sub = rezept_holen(con, uid, unter_id)
    if not sub:
        return None, "Unterrezept nicht gefunden"
    erg = rechnen_aus(con, uid, sub, zutaten_holen(con, uid, unter_id), faktor_standard, pfad)
    if erg["probleme"]:
        return None, f"Unterrezept „{sub['name']}“ ist unvollständig ({erg['probleme'][0]})"
    if not erg["einsatz_je_einheit"]:
        return None, f"Unterrezept „{sub['name']}“ hat keine Menge"
    try:
        in_sub = stam.umrechnen(z["menge"] or 0, z["einheit"], sub["einheit"] or "kg")
    except stam.EinheitenFehler as fehler:
        return None, f"Unterrezept „{sub['name']}“: {fehler}"
    return erg["einsatz_je_einheit"] * float(in_sub), ""


def rechnen(con, uid, rezept_id, einstellungen=None):
    rezept = rezept_holen(con, uid, rezept_id)
    if not rezept:
        return None
    return rechnen_aus(con, uid, rezept, zutaten_holen(con, uid, rezept_id), standardfaktor(einstellungen))


def alle_rechnen(con, uid, einstellungen=None, nur_aktive=False):
    zeilen = con.execute("SELECT * FROM rezepte WHERE unternehmen_id=?" + (" AND aktiv=1" if nur_aktive else "")
                         + " ORDER BY name COLLATE NOCASE", (uid,)).fetchall()
    faktor = standardfaktor(einstellungen)
    return [(r, rechnen_aus(con, uid, r, zutaten_holen(con, uid, r["id"]), faktor)) for r in zeilen]


# ================================================================ Zutaten pflegen

def zutat_pruefen(con, uid, rezept_id, product_id=None, unterrezept_id=None, einheit="kg"):
    """Jede Zutat ist ein zentraler Artikel dieses Unternehmens oder ein anderes Rezept ohne Kreis."""
    if not rezept_holen(con, uid, rezept_id):
        raise KalkFehler("Das Rezept gibt es nicht.")
    if not stam.einheit_info(einheit):
        raise KalkFehler("Die Einheit der Zutat ist unbekannt.")
    if unterrezept_id:
        if int(unterrezept_id) == int(rezept_id):
            raise KalkFehler("Ein Rezept kann nicht sich selbst als Zutat enthalten.")
        if not rezept_holen(con, uid, unterrezept_id):
            raise KalkFehler("Das Unterrezept gibt es nicht.")
        if int(rezept_id) in _unterrezepte_von(con, uid, int(unterrezept_id)):
            raise KalkFehler("Das würde einen Kreis ergeben: das Unterrezept enthält dieses Rezept schon.")
        return
    if not product_id or not con.execute("SELECT 1 FROM products WHERE id=? AND unternehmen_id=? AND deleted_at IS NULL",
                                         (product_id, uid)).fetchone():
        raise KalkFehler("Jede Zutat muss mit einem zentralen Artikel verknüpft sein. Bitte einen Artikel auswählen.")


def _unterrezepte_von(con, uid, rezept_id, gesehen=None):
    gesehen = gesehen if gesehen is not None else set()
    for z in con.execute("SELECT DISTINCT unterrezept_id FROM rezept_zutaten WHERE rezept_id=? AND unternehmen_id=? "
                         "AND unterrezept_id IS NOT NULL", (rezept_id, uid)).fetchall():
        if z[0] not in gesehen:
            gesehen.add(z[0])
            _unterrezepte_von(con, uid, z[0], gesehen)
    return gesehen


def zutaten_ohne_artikel(con, uid):
    """Prüfliste: Zutaten ohne gültigen zentralen Artikel (Altbestand)."""
    return con.execute(
        """SELECT z.id, z.rezept_id, r.name AS rezept_name, z.product_id FROM rezept_zutaten z
           JOIN rezepte r ON r.id=z.rezept_id AND r.unternehmen_id=z.unternehmen_id
           LEFT JOIN products p ON p.id=z.product_id AND p.unternehmen_id=z.unternehmen_id
           WHERE z.unternehmen_id=? AND z.unterrezept_id IS NULL AND (p.id IS NULL OR p.deleted_at IS NOT NULL)
           ORDER BY r.name""", (uid,)).fetchall()


# ================================================================ Stände und Auswirkungen

def _stand_schreiben(con, uid, rezept_id, erg):
    con.execute(
        """INSERT INTO kalk_staende (unternehmen_id, rezept_id, wareneinsatz, je_portion, ist_faktor, ziel_faktor,
               mindest_brutto, empfohlen_brutto, verkaufspreis_brutto, vollstaendig, stand)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(unternehmen_id, rezept_id) DO UPDATE SET wareneinsatz=excluded.wareneinsatz,
               je_portion=excluded.je_portion, ist_faktor=excluded.ist_faktor, ziel_faktor=excluded.ziel_faktor,
               mindest_brutto=excluded.mindest_brutto, empfohlen_brutto=excluded.empfohlen_brutto,
               verkaufspreis_brutto=excluded.verkaufspreis_brutto, vollstaendig=excluded.vollstaendig, stand=excluded.stand""",
        (uid, rezept_id, erg["wareneinsatz"], erg["je_portion"], erg["ist_faktor"], erg["ziel_faktor"], erg["mindest_brutto"],
         erg["empfohlen_brutto"], erg["vk_brutto"], 1 if erg["vollstaendig"] else 0, jetzt()))


def betroffene_rezepte(con, uid, product_id):
    """Alle Rezepte, die den Artikel enthalten – direkt oder über Unterrezepte. -> Liste von Rezept-IDs."""
    direkt = [z[0] for z in con.execute("SELECT DISTINCT rezept_id FROM rezept_zutaten WHERE unternehmen_id=? AND product_id=?",
                                        (uid, product_id)).fetchall()]
    gesamt, offen = [], list(direkt)
    while offen:
        rid = offen.pop(0)
        if rid in gesamt:
            continue
        gesamt.append(rid)
        offen.extend(z[0] for z in con.execute("SELECT DISTINCT rezept_id FROM rezept_zutaten WHERE unternehmen_id=? AND unterrezept_id=?",
                                               (uid, rid)).fetchall())
    return [r for r in gesamt if con.execute("SELECT 1 FROM rezepte WHERE id=? AND unternehmen_id=? AND aktiv=1", (r, uid)).fetchone()]


def stand_sicherstellen(con, uid, rezept_id, einstellungen=None):
    if not con.execute("SELECT 1 FROM kalk_staende WHERE unternehmen_id=? AND rezept_id=?", (uid, rezept_id)).fetchone():
        erg = rechnen(con, uid, rezept_id, einstellungen)
        if erg is not None:
            _stand_schreiben(con, uid, rezept_id, erg)


def stand_aktualisieren(con, uid, rezept_id, einstellungen=None):
    """Nach einer Änderung am Rezept selbst (Zutat, Menge, Faktor): neuer Ausgangsstand für spätere Preisänderungen."""
    erg = rechnen(con, uid, rezept_id, einstellungen if einstellungen is not None else _EINSTELLUNGEN["holen"]())
    if erg is not None:
        _stand_schreiben(con, uid, rezept_id, erg)


_EINSTELLUNGEN = {"holen": lambda: {}}


def einstellungen_anschluss(holen):
    """``app.py`` gibt hier die Funktion, die die Einstellungen liefert (für den Standardfaktor)."""
    _EINSTELLUNGEN["holen"] = holen


def _vor_preisaenderung(con, uid, product_id):
    """Vor einer Preisänderung: Stand der betroffenen Rezepte festhalten, falls noch keiner da ist."""
    if not con.execute("SELECT 1 FROM rezept_zutaten WHERE unternehmen_id=? AND product_id=? LIMIT 1", (uid, product_id)).fetchone():
        return
    einst = _EINSTELLUNGEN["holen"]()
    for rid in betroffene_rezepte(con, uid, product_id):
        stand_sicherstellen(con, uid, rid, einst)


def _nach_preisaenderung(con, uid, product_id, benutzer=""):
    if not con.execute("SELECT 1 FROM rezept_zutaten WHERE unternehmen_id=? AND product_id=? LIMIT 1", (uid, product_id)).fetchone():
        return
    neu_berechnen(con, uid, product_id)


def neu_berechnen(con, uid, product_id):
    """Rechnet alle betroffenen Rezepte neu und hält die Auswirkungen fest. -> Liste der Auswirkungs-IDs."""
    einst = _EINSTELLUNGEN["holen"]()
    faktor = standardfaktor(einst)
    artikel = con.execute("SELECT name FROM products WHERE id=? AND unternehmen_id=?", (product_id, uid)).fetchone()
    ids = []
    for rid in betroffene_rezepte(con, uid, product_id):
        rezept = rezept_holen(con, uid, rid)
        neu = rechnen_aus(con, uid, rezept, zutaten_holen(con, uid, rid), faktor)
        alt = con.execute("SELECT * FROM kalk_staende WHERE unternehmen_id=? AND rezept_id=?", (uid, rid)).fetchone()
        geaendert = (alt is None or abs((alt["wareneinsatz"] or 0) - neu["wareneinsatz"]) > 0.00005
                     or bool(alt["vollstaendig"]) != neu["vollstaendig"])
        _stand_schreiben(con, uid, rid, neu)
        if not geaendert or alt is None:
            continue
        unter = 1 if (neu["ist_faktor"] is not None and neu["ist_faktor"] + 0.001 < neu["ziel_faktor"]) else 0
        offen = con.execute("SELECT * FROM kalk_auswirkungen WHERE unternehmen_id=? AND rezept_id=? AND status='offen'",
                            (uid, rid)).fetchone()
        if offen:
            basis_we, basis_f, basis_e = offen["alt_wareneinsatz"], offen["alt_faktor"], offen["alt_empfohlen"]
        else:
            basis_we, basis_f, basis_e = alt["wareneinsatz"], alt["ist_faktor"], alt["empfohlen_brutto"]
        if offen and basis_we is not None and abs(basis_we - neu["wareneinsatz"]) <= 0.00005 and neu["vollstaendig"]:
            con.execute("UPDATE kalk_auswirkungen SET status='zurueck', geaendert=? WHERE id=?", (jetzt(), offen["id"]))
            continue
        werte = (neu["wareneinsatz"], neu["ist_faktor"], neu["empfohlen_brutto"], neu["vk_brutto"], neu["ziel_faktor"],
                 unter, 1 if neu["vollstaendig"] else 0)
        if offen:
            con.execute("UPDATE kalk_auswirkungen SET neu_wareneinsatz=?, neu_faktor=?, neu_empfohlen=?, aktueller_vk=?, "
                        "ziel_faktor=?, unter_ziel=?, vollstaendig=?, ausgeloest_artikel_id=?, ausgeloest_artikel=?, geaendert=? WHERE id=?",
                        werte + (product_id, artikel["name"] if artikel else "", jetzt(), offen["id"]))
            ids.append(offen["id"])
        else:
            cur = con.execute(
                """INSERT INTO kalk_auswirkungen (unternehmen_id, rezept_id, rezept_name, ausgeloest_artikel_id, ausgeloest_artikel,
                       alt_wareneinsatz, alt_faktor, alt_empfohlen, neu_wareneinsatz, neu_faktor, neu_empfohlen, aktueller_vk,
                       ziel_faktor, unter_ziel, vollstaendig, status, erzeugt) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'offen',?)""",
                (uid, rid, rezept["name"], product_id, artikel["name"] if artikel else "",
                 basis_we, basis_f, basis_e) + werte + (jetzt(),))
            ids.append(cur.lastrowid)
    return ids


def auswirkungen(con, uid, status="offen"):
    return con.execute("SELECT * FROM kalk_auswirkungen WHERE unternehmen_id=? AND status=? "
                       "ORDER BY unter_ziel DESC, id DESC", (uid, status)).fetchall()


def auswirkung_erledigen(con, uid, auswirkung_id, benutzer, status="gesehen"):
    cur = con.execute("UPDATE kalk_auswirkungen SET status=?, entschieden_von=?, entschieden_am=? "
                      "WHERE id=? AND unternehmen_id=? AND status='offen'", (status, benutzer, jetzt(), auswirkung_id, uid))
    if cur.rowcount != 1:
        raise KalkFehler("Diese Meldung ist schon erledigt oder gehört nicht zu diesem Unternehmen.")


def kennzahlen_offen(con, uid):
    return con.execute("SELECT COUNT(*) FROM kalk_auswirkungen WHERE unternehmen_id=? AND status='offen'", (uid,)).fetchone()[0]


def kennzahlen(con, uid):
    """Für die Startseite der Verwaltung."""
    offen = con.execute("SELECT COUNT(*) FROM kalk_auswirkungen WHERE unternehmen_id=? AND status='offen'", (uid,)).fetchone()[0]
    einst = _EINSTELLUNGEN["holen"]()
    unter, unvollst = 0, 0
    for _, erg in alle_rechnen(con, uid, einst, nur_aktive=True):
        unter += erg["status"] == "unter_ziel"
        unvollst += erg["status"] == "unvollstaendig"
    return {"offene_auswirkungen": offen, "unter_ziel": unter, "unvollstaendig": unvollst}


# ================================================================ Verkaufspreis übernehmen

class KalkVeraltet(KalkFehler):
    """Der angezeigte Preisvorschlag stimmt nicht mehr mit den heutigen Grundlagen überein."""


def vorschlag_kennung(con, uid, rezept_id, erg=None):
    """Fingerabdruck dessen, worauf ein Preisvorschlag beruht: Warenkosten (also Einkaufspreise, Mengen und Unterrezepte),
    Faktoren, empfohlener und aktueller Verkaufspreis, Vollständigkeit und das verknüpfte Shop-Produkt."""
    import hashlib
    rezept = rezept_holen(con, uid, rezept_id)
    if not rezept:
        return ""
    if erg is None:
        erg = rechnen(con, uid, rezept_id, _EINSTELLUNGEN["holen"]())
    shop = rezept["shop_produkt_id"] if "shop_produkt_id" in rezept.keys() else None
    teile = (rezept_id, uid, f"{(erg['wareneinsatz'] or 0):.4f}", f"{(erg['empfohlen_brutto'] or 0):.2f}", f"{(erg['ziel_faktor'] or 0):.4f}",
             f"{(rezept['verkaufspreis'] or 0):.2f}", int(bool(erg["vollstaendig"])), shop or 0)
    return hashlib.sha256(repr(teile).encode()).hexdigest()[:16]


def preis_uebernehmen(con, uid, rezept_id, neu_brutto, benutzer, auswirkung_id=None, grund="", shop_mit=False, kennung=None):
    """Übernimmt einen Verkaufspreis **bewusst**. Schreibt die Historie. ``shop_mit`` passt ein verknüpftes
    Shop-Produkt über die zentrale Produktverwaltung des Onlineshops an (nie nach WordPress).

    ``kennung`` (aus ``vorschlag_kennung`` beim Anzeigen) schützt vor veralteten Vorschlägen: Hat sich seither etwas an
    Einkaufspreisen, Rezeptur, Faktor, Verkaufspreis oder Shop-Verknüpfung geändert, wird nichts übernommen
    (``KalkVeraltet``); die Seite zeigt dann die neu berechneten Werte. Ohne Kennung gilt nur ein vom Menschen selbst
    eingegebener Preis."""
    rezept = rezept_holen(con, uid, rezept_id)
    if not rezept:
        raise KalkFehler("Das Rezept gibt es nicht.")
    if auswirkung_id:
        a = con.execute("SELECT rezept_id, status FROM kalk_auswirkungen WHERE id=? AND unternehmen_id=?", (auswirkung_id, uid)).fetchone()
        if not a or a["rezept_id"] != rezept_id:
            raise KalkFehler("Der Preisvorschlag gehört nicht zu diesem Rezept.")
        if a["status"] != "offen":
            raise KalkFehler("Dieser Preisvorschlag ist schon erledigt.")
    if kennung is not None and kennung != vorschlag_kennung(con, uid, rezept_id):
        raise KalkVeraltet("Seit der Anzeige hat sich etwas geändert (Einkaufspreise, Rezeptur, Faktor, Verkaufspreis oder Shop-Verknüpfung). "
                           "Es wurde nichts übernommen. Bitte die neu berechnete Empfehlung ansehen und erneut bestätigen.")
    try:
        neu = round(float(neu_brutto), 2)
    except (TypeError, ValueError):
        raise KalkFehler("Bitte einen gültigen Preis angeben.")
    if neu <= 0 or neu > 100000:
        raise KalkFehler("Der Verkaufspreis muss größer als null sein.")
    alt = rezept["verkaufspreis"]
    shop_alt = shop_neu = None
    shop_id = rezept["shop_produkt_id"] if "shop_produkt_id" in rezept.keys() else None
    if shop_mit:
        if not shop_id:
            raise KalkFehler("Dieses Rezept ist mit keinem Shop-Produkt verknüpft.")
        import onlineshop as ons
        shop_neu = int(round(neu * 100))
        shop_alt = ons.preis_setzen(con, uid, shop_id, shop_neu)
    con.execute("UPDATE rezepte SET verkaufspreis=? WHERE id=? AND unternehmen_id=?", (neu, rezept_id, uid))
    con.execute("INSERT INTO kalk_vk_historie (unternehmen_id, rezept_id, alt_brutto, neu_brutto, shop_produkt_id, shop_alt_cent, "
                "shop_neu_cent, auswirkung_id, grund, benutzer, zeit) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (uid, rezept_id, alt, neu, shop_id if shop_mit else None, shop_alt, shop_neu, auswirkung_id,
                 (grund or "")[:300], benutzer or "", jetzt()))
    erg = rechnen(con, uid, rezept_id, _EINSTELLUNGEN["holen"]())
    _stand_schreiben(con, uid, rezept_id, erg)
    if auswirkung_id:
        auswirkung_erledigen(con, uid, auswirkung_id, benutzer, "uebernommen")
    else:
        con.execute("UPDATE kalk_auswirkungen SET status='uebernommen', entschieden_von=?, entschieden_am=? "
                    "WHERE unternehmen_id=? AND rezept_id=? AND status='offen'", (benutzer, jetzt(), uid, rezept_id))
    return erg


def vk_historie(con, uid, rezept_id=None, grenze=100):
    if rezept_id:
        return con.execute("SELECT h.*, r.name AS rezept_name FROM kalk_vk_historie h LEFT JOIN rezepte r ON r.id=h.rezept_id "
                           "WHERE h.unternehmen_id=? AND h.rezept_id=? ORDER BY h.id DESC LIMIT ?", (uid, rezept_id, grenze)).fetchall()
    return con.execute("SELECT h.*, r.name AS rezept_name FROM kalk_vk_historie h LEFT JOIN rezepte r ON r.id=h.rezept_id "
                       "WHERE h.unternehmen_id=? ORDER BY h.id DESC LIMIT ?", (uid, grenze)).fetchall()


def shop_verknuepfen(con, uid, rezept_id, shop_produkt_id):
    """Verknüpft ein Rezept mit einem Shop-Produkt (oder löst die Verknüpfung mit ``None``)."""
    if not rezept_holen(con, uid, rezept_id):
        raise KalkFehler("Das Rezept gibt es nicht.")
    if shop_produkt_id and not con.execute("SELECT 1 FROM shop_produkte WHERE id=? AND unternehmen_id=?",
                                           (shop_produkt_id, uid)).fetchone():
        raise KalkFehler("Dieses Shop-Produkt gibt es nicht.")
    con.execute("UPDATE rezepte SET shop_produkt_id=? WHERE id=? AND unternehmen_id=?", (shop_produkt_id or None, rezept_id, uid))
