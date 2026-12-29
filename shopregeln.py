#!/usr/bin/env python3
"""Zentrale Verkaufsregeln für Eistorten und Eispralinen: Tagesmengen, Annahmeschluss, Rabattgruppen, Produktangaben,
Verkaufsaktionen und der versionierte Regelstand für WordPress.

Grundsätze (Projektauftrag Shop-Weiterentwicklung 1.1, Abschnitte 5 und 6):
* Mietgeräte bleiben ganz beim Reservierungssystem der Webseite. Nichts hier wirkt auf Vitrinen, Eistonnen oder deren Belegung.
* Ohne eingetragene Regel ändert sich nichts: keine Grenze, kein Annahmeschluss, bisheriger Vorlauf.
* Rangfolge je Ebene: einzelner Tag vor Zeitraum vor Standard. Gemeint ist immer der **Abholtag**.
* Tagesmengen: Grenze des Produkts und Grenze der Produktgruppe gelten gleichzeitig. Nur Onlinebestellungen zählen.
* Annahmeschluss, je Feld: erst die Produktregeln (Tag, Zeitraum, Standard), dann die Regeln der Gruppe.
  Den Standard-Vorlauf führen weiter das Produktfeld „Vorlauf“ und die Produktionsregeln; er wird hier nicht doppelt gepflegt.
* Pralinen zählen nach Einzelstücken, eine 24er-Box also als 24.
"""

import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta

import datenbank as dbk
import termine as term
import onlineshop as op

ARTEN = (term.ART_TORTE, term.ART_PRALINE)
ONLINE_QUELLEN = ("webshop", "reservierung", "eistonne")       # Vorgänge der Webseite und des Onlineshops
ALLERGENE = [
    ("gluten", "Glutenhaltiges Getreide"), ("krebstiere", "Krebstiere"), ("ei", "Eier"), ("fisch", "Fisch"), ("erdnuss", "Erdnüsse"),
    ("soja", "Soja"), ("milch", "Milch (Laktose)"), ("schalenfruechte", "Schalenfrüchte"), ("sellerie", "Sellerie"), ("senf", "Senf"),
    ("sesam", "Sesam"), ("sulfite", "Schwefeldioxid und Sulfite"), ("lupinen", "Lupinen"), ("weichtiere", "Weichtiere"),
]
ALLERGEN_NAMEN = dict(ALLERGENE)
MAX_REGEL_TAGE = 730
_UHRZEIT = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ZEITPUNKT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


def struktur(con):
    """Additiv und beliebig oft ausführbar."""
    for name, definition in (
            ("zutaten", "TEXT NOT NULL DEFAULT ''"), ("allergene", "TEXT NOT NULL DEFAULT '[]'"), ("spuren", "TEXT NOT NULL DEFAULT '[]'"),
            ("allergene_geprueft", "TEXT NOT NULL DEFAULT ''"), ("bild_alt", "TEXT NOT NULL DEFAULT ''"),
            ("personen_von", "INTEGER"), ("personen_bis", "INTEGER"), ("stueck", "INTEGER NOT NULL DEFAULT 1"),
            ("wp_id", "INTEGER"), ("wp_abgleich", "INTEGER NOT NULL DEFAULT 0")):
        dbk.spalte_ergaenzen(con, "shop_produkte", name, definition)
    for name, definition in (("personen_von", "INTEGER"), ("personen_bis", "INTEGER"), ("stueck", "INTEGER"), ("wp_id", "INTEGER")):
        dbk.spalte_ergaenzen(con, "shop_optionen", name, definition)
    for name, definition in (("zaehlweise", "TEXT NOT NULL DEFAULT 'position'"), ("produktart", "TEXT NOT NULL DEFAULT ''"),
                             ("produkte", "TEXT NOT NULL DEFAULT '[]'"), ("einheit", "TEXT NOT NULL DEFAULT 'menge'")):
        dbk.spalte_ergaenzen(con, "shop_rabatte", name, definition)
    con.execute("""CREATE TABLE IF NOT EXISTS shop_tagesregeln (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL, typ TEXT NOT NULL, art TEXT NOT NULL, produkt_id INTEGER,
        von TEXT NOT NULL DEFAULT '', bis TEXT NOT NULL DEFAULT '', menge INTEGER, vorlauf_tage INTEGER, uhrzeit TEXT, grund TEXT NOT NULL DEFAULT '')""")
    con.execute("CREATE INDEX IF NOT EXISTS shop_tagesregeln_unt ON shop_tagesregeln(unternehmen_id, typ)")
    con.execute("""CREATE TABLE IF NOT EXISTS shop_aktionen (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL, slug TEXT NOT NULL, name TEXT NOT NULL,
        beschreibung TEXT NOT NULL DEFAULT '', bild_url TEXT NOT NULL DEFAULT '', bild_alt TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'entwurf', von TEXT NOT NULL DEFAULT '', bis TEXT NOT NULL DEFAULT '',
        abhol_von TEXT NOT NULL DEFAULT '', abhol_bis TEXT NOT NULL DEFAULT '', vorlauf_tage INTEGER, uhrzeit TEXT NOT NULL DEFAULT '',
        platz_kategorie INTEGER NOT NULL DEFAULT 0, platz_start INTEGER NOT NULL DEFAULT 0, platz_seite INTEGER NOT NULL DEFAULT 0,
        rabatte TEXT NOT NULL DEFAULT '[]', geaendert TEXT NOT NULL DEFAULT '', UNIQUE(unternehmen_id, slug))""")
    con.execute("""CREATE TABLE IF NOT EXISTS shop_aktion_produkte (
        aktion_id INTEGER NOT NULL, produkt_id INTEGER NOT NULL, reihenfolge INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(aktion_id, produkt_id))""")
    con.execute("""CREATE TABLE IF NOT EXISTS shop_regelstand (
        unternehmen_id INTEGER PRIMARY KEY, revision INTEGER NOT NULL, fingerabdruck TEXT NOT NULL, geaendert_am TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS shop_wp_abgleich (
        unternehmen_id INTEGER PRIMARY KEY, gemeldet_ms INTEGER NOT NULL DEFAULT 0, gemeldet_am TEXT NOT NULL DEFAULT '',
        revision INTEGER NOT NULL DEFAULT 0, angewendet_am TEXT NOT NULL DEFAULT '', fehler TEXT NOT NULL DEFAULT '[]',
        katalog_am TEXT NOT NULL DEFAULT '')""")
    con.execute("""CREATE TABLE IF NOT EXISTS shop_wp_katalog (
        unternehmen_id INTEGER NOT NULL, wp_id INTEGER NOT NULL, daten TEXT NOT NULL, PRIMARY KEY(unternehmen_id, wp_id))""")
    for name, definition in (("shop_produkt_id", "INTEGER"), ("wp_produkt_id", "INTEGER"), ("wp_variante_id", "INTEGER"), ("stueck_je", "INTEGER"), ("abholdatum", "TEXT")):
        dbk.spalte_ergaenzen(con, "kb_posten", name, definition)


# ---------------------------------------------------------------- Eingaben lesen

def _ganzzahl(wert, name, klein, gross, leer=None):
    roh = str(wert if wert is not None else "").strip()
    if not roh:
        return leer
    if not re.fullmatch(r"[0-9]{1,7}", roh) or not klein <= int(roh) <= gross:
        raise op.Fehler(f"{name}: Bitte eine ganze Zahl zwischen {klein} und {gross} eingeben.")
    return int(roh)


def _uhrzeit(wert):
    roh = str(wert or "").strip()
    if re.fullmatch(r"\d:[0-5]\d", roh):
        roh = "0" + roh
    if roh and not _UHRZEIT.match(roh):
        raise op.Fehler("Die Uhrzeit bitte als HH:MM eingeben, zum Beispiel 12:00.")
    return roh


def _codes(wert):
    liste = wert if isinstance(wert, (list, tuple)) else re.split(r"[,\s]+", str(wert or ""))
    codes = [str(c).strip() for c in liste if str(c).strip()]
    unbekannt = [c for c in codes if c not in ALLERGEN_NAMEN]
    if unbekannt:
        raise op.Fehler("Unbekanntes Allergen: " + ", ".join(unbekannt[:3]))
    return [c for c, _ in ALLERGENE if c in codes]


def _jsonliste(wert):
    try:
        liste = json.loads(wert or "[]")
    except (ValueError, TypeError):
        return []
    return liste if isinstance(liste, list) else []


def personen(von, bis):
    """-> (von, bis) oder (None, None). Nur „bis“ oder nur „von“ allein gilt als genau diese Zahl."""
    v, b = _ganzzahl(von, "Personen", 1, 500), _ganzzahl(bis, "Personen", 1, 500)
    v, b = (v if v is not None else b), (b if b is not None else v)
    if v is not None and b < v:
        raise op.Fehler("Personenzahl: „bis“ darf nicht kleiner als „von“ sein.")
    return v, b


def produktfelder(daten, heute, alt=None):
    """Zusätzliche Produktangaben aus dem Formular. Fehlt ein Feld ganz, bleibt der gespeicherte Wert unberührt."""
    werte = {}
    if "zutaten" in daten:
        werte["zutaten"] = str(daten["zutaten"] or "").strip()[:4000]
    if "bild_alt" in daten:
        werte["bild_alt"] = str(daten["bild_alt"] or "").strip()[:200]
    if "personen_von" in daten or "personen_bis" in daten:
        werte["personen_von"], werte["personen_bis"] = personen(daten.get("personen_von"), daten.get("personen_bis"))
    if "stueck" in daten:
        werte["stueck"] = _ganzzahl(daten["stueck"], "Stück je Einheit", 1, 1000, 1)
    if "wp_id" in daten:
        werte["wp_id"] = _ganzzahl(daten["wp_id"], "Produktnummer in WordPress", 1, 9_999_999)
        werte["wp_abgleich"] = 1 if daten.get("wp_abgleich") and werte["wp_id"] else 0
    if "allergene" in daten or "spuren" in daten:
        werte["allergene"] = json.dumps(_codes(daten.get("allergene")))
        werte["spuren"] = json.dumps([c for c in _codes(daten.get("spuren")) if c not in _codes(daten.get("allergene"))])
        werte["allergene_geprueft"] = heute.isoformat() if daten.get("allergene_geprueft") else ""
        if werte["allergene_geprueft"] and alt and alt["allergene_geprueft"] and all(werte.get(k, alt[k]) == alt[k] for k in ("zutaten", "allergene", "spuren")):
            werte["allergene_geprueft"] = alt["allergene_geprueft"]          # nichts geändert: Das Datum der Prüfung bleibt
    return werte


def allergenangaben(p):
    """Was Kundschaft lesen darf. Ohne bestätigte Prüfung gibt es keine Aussage, auch nicht „keine Allergene“."""
    if not p.get("allergene_geprueft"):
        return {"geprueft": False, "zutaten": "", "allergene": [], "spuren": []}
    return {"geprueft": True, "zutaten": p.get("zutaten") or "",
            "allergene": [ALLERGEN_NAMEN[c] for c in _jsonliste(p.get("allergene")) if c in ALLERGEN_NAMEN],
            "spuren": [ALLERGEN_NAMEN[c] for c in _jsonliste(p.get("spuren")) if c in ALLERGEN_NAMEN]}


# ---------------------------------------------------------------- Optionen: Personen, Stück, WordPress-Nummer

def optionszusatz_lesen(teile, zeile):
    """Zusätze einer Optionszeile nach Name und Aufpreis: „8-12 Personen“, „24 Stück“, „Woo 1234“."""
    zusatz = {}
    for teil in teile:
        teil = teil.strip()
        if not teil:
            continue
        m = re.fullmatch(r"(\d{1,3})(?:\s*(?:-|–|bis)\s*(\d{1,3}))?\s*(?:Personen|Person|Pers\.?)", teil, re.I)
        if m:
            zusatz["personen_von"], zusatz["personen_bis"] = personen(m.group(1), m.group(2) or m.group(1))
            continue
        m = re.fullmatch(r"(\d{1,4})\s*(?:Stück|Stueck|Stk\.?)", teil, re.I)
        if m:
            zusatz["stueck"] = _ganzzahl(m.group(1), "Stück", 1, 1000)
            continue
        m = re.fullmatch(r"Woo\s*#?\s*(\d{1,7})", teil, re.I)
        if m:
            zusatz["wp_id"] = int(m.group(1))
            continue
        raise op.Fehler(f"Der Zusatz „{teil}“ in der Zeile „{zeile}“ ist unbekannt. Möglich sind zum Beispiel „8-12 Personen“ und „24 Stück“.")
    return zusatz


def optionszusatz_text(o):
    teile = []
    if o.get("personen_von"):
        teile.append(personentext(o["personen_von"], o["personen_bis"]))
    if o.get("stueck"):
        teile.append(f"{o['stueck']} Stück")
    if o.get("wp_id"):
        teile.append(f"Woo {o['wp_id']}")
    return "".join(" | " + t for t in teile)


def personentext(von, bis):
    if not von:
        return ""
    return f"{von} Personen" if von == bis else f"{von}-{bis} Personen"


def groessen(p):
    """Alle Größen eines Produkts mit ihren belegten Personenzahlen. Ohne eigene Angabe steht dort None, nie ein geschätzter Wert."""
    liste = [{"option_id": o["id"], "name": o["name"], "preis_cent": p["preis_cent"] + o["aufpreis_cent"], "personen_von": o.get("personen_von"),
              "personen_bis": o.get("personen_bis")} for g in p["gruppen"] if g["typ"] == "wahl" and g["pflicht"]
             for o in g["optionen"] if any(x.get("personen_von") for x in g["optionen"])]
    if liste:
        return liste
    return [{"option_id": None, "name": p["name"], "preis_cent": p["preis_cent"], "personen_von": p.get("personen_von"), "personen_bis": p.get("personen_bis")}]


def passende_groessen(p, anzahl):
    """Freiwilliger Filter: Größen, deren belegte Spanne die Personenzahl enthält."""
    return [g for g in groessen(p) if g["personen_von"] and g["personen_von"] <= int(anzahl) <= g["personen_bis"]]


def stueck_je_einheit(p, gewaehlte):
    """Einzelstücke in einer Einheit: Angabe der gewählten Option (24er-Box), sonst Angabe am Produkt, sonst 1."""
    zahlen = [int(o["stueck"]) for o in gewaehlte if o.get("stueck")]
    return max(zahlen) if zahlen else max(1, int(p.get("stueck") or 1))


# ---------------------------------------------------------------- Regeln je Tag

def regeln_laden(con, uid, typ=None):
    return [dict(z) for z in con.execute("SELECT * FROM shop_tagesregeln WHERE unternehmen_id=? AND (? IS NULL OR typ=?) "
                                         "ORDER BY typ, art, COALESCE(produkt_id,0), von, bis, id", (uid, typ, typ))]


def ebene(r):
    return "standard" if not r["von"] else ("tag" if r["von"] == r["bis"] else "zeitraum")


def _ueberlappt(a_von, a_bis, b_von, b_bis):
    return a_von <= b_bis and b_von <= a_bis


def regel_speichern(con, uid, daten):
    """Eine Tagesmenge (typ „menge“) oder ein Annahmeschluss (typ „schluss“) für Gruppe oder Produkt.

    Standard: ohne Datum. Ein einzelner Tag darf in einem Zeitraum liegen und geht dann vor. Zwei gleichrangige Regeln für
    denselben Tag werden abgewiesen, damit nie der Zufall entscheidet. Ein neuer Standard ersetzt den bisherigen."""
    typ = str(daten.get("typ") or "")
    if typ not in ("menge", "schluss"):
        raise op.Fehler("Unbekannte Regel.")
    pid = _ganzzahl(daten.get("produkt_id"), "Produkt", 1, 9_999_999)
    art = str(daten.get("art") or "").strip()
    von, bis = str(daten.get("von") or "").strip(), str(daten.get("bis") or "").strip()
    if bis and not von:
        raise op.Fehler("Bitte auch den Beginn des Zeitraums angeben.")
    if von:
        bis = bis or von
        op.sperrzeitraum(von, bis)          # prüft Format, Reihenfolge und Länge
    menge = vorlauf = uhr = None
    if typ == "menge":
        menge = _ganzzahl(daten.get("menge"), "Tagesmenge", 0, 1_000_000)
        if (menge is None) == (not str(daten.get("unbegrenzt") or "")):
            raise op.Fehler("Bitte entweder eine Tagesmenge eingeben oder „unbegrenzt“ wählen.")
    else:
        vorlauf = _ganzzahl(daten.get("vorlauf_tage"), "Vorlauf", 0, 60)
        roh = str(daten.get("uhrzeit") or "").strip()
        uhr = "" if str(daten.get("ohne_uhrzeit") or "") or roh in ("00:00", "24:00") else (_uhrzeit(roh) or None)      # 0 Uhr = Tageswechsel, der ganze letzte Tag zählt
        if not von and vorlauf is not None:
            raise op.Fehler("Der Standard-Vorlauf wird am Produkt oder unter Produktion › Regeln gepflegt. Hier bitte nur die Uhrzeit eintragen.")
        if vorlauf is None and uhr is None:
            raise op.Fehler("Bitte einen Vorlauf oder eine Uhrzeit angeben.")
    with dbk.transaktion(con):
        if pid is not None:
            p = con.execute("SELECT art FROM shop_produkte WHERE id=? AND unternehmen_id=?", (pid, uid)).fetchone()
            if not p:
                raise op.Fehler("Dieses Produkt gibt es nicht.")
            art = p["art"]
        if art not in ARTEN:
            raise op.Fehler("Diese Regeln gibt es nur für Eistorten und Eispralinen. Vitrinen und Anfragen behalten ihre eigenen Regeln.")
        neu = {"von": von, "bis": bis}
        for r in regeln_laden(con, uid, typ):
            if r["art"] != art or r["produkt_id"] != pid or ebene(r) != ebene(neu):
                continue
            if ebene(neu) == "standard":
                con.execute("DELETE FROM shop_tagesregeln WHERE id=?", (r["id"],))
            elif _ueberlappt(von, bis, r["von"], r["bis"]):
                wann = r["von"] if r["von"] == r["bis"] else f"{r['von']} bis {r['bis']}"
                raise op.Fehler(f"Für {wann} gibt es hier schon eine Regel derselben Art. Bitte diese zuerst löschen oder einen anderen Zeitraum wählen.", "ueberschneidung")
        rid = con.execute("INSERT INTO shop_tagesregeln (unternehmen_id, typ, art, produkt_id, von, bis, menge, vorlauf_tage, uhrzeit, grund) "
                          "VALUES (?,?,?,?,?,?,?,?,?,?)", (uid, typ, art, pid, von, bis, menge, vorlauf, uhr, str(daten.get("grund") or "").strip()[:120])).lastrowid
    op.cache_leeren()
    return rid


def regel_loeschen(con, uid, regel_id):
    with dbk.transaktion(con):
        con.execute("DELETE FROM shop_tagesregeln WHERE id=? AND unternehmen_id=?", (regel_id, uid))
    op.cache_leeren()


def _passend(regeln, typ, art, produkt_id, tag):
    """Die Regeln einer Ebene (Produkt oder Gruppe) in Rangfolge: Tag, Zeitraum, Standard."""
    t = tag.isoformat()
    rang = {"tag": 0, "zeitraum": 1, "standard": 2}
    return sorted((r for r in regeln if r["typ"] == typ and r["art"] == art and r["produkt_id"] == produkt_id
                   and (not r["von"] or r["von"] <= t <= r["bis"])), key=lambda r: rang[ebene(r)])


def grenze(regeln, art, produkt_id, tag):
    """Tagesgrenze eines Produkts (oder mit produkt_id=None der Gruppe). None = keine Grenze."""
    treffer = _passend(regeln, "menge", art, produkt_id, tag)
    return treffer[0]["menge"] if treffer else None


def annahmeschluss(regeln, art, produkt_id, tag, vorlauf_produkt, vorlauf_gruppe):
    """-> (Vorlauf in Tagen, Uhrzeit oder ''). Je Feld gewinnt die erste Regel mit einer Angabe."""
    vorlauf = uhr = None
    for pid, standard in ((produkt_id, vorlauf_produkt), (None, vorlauf_gruppe)):
        for r in _passend(regeln, "schluss", art, pid, tag):
            if vorlauf is None and r["vorlauf_tage"] is not None:
                vorlauf = r["vorlauf_tage"]
            if uhr is None and r["uhrzeit"] is not None:
                uhr = r["uhrzeit"]
        if vorlauf is None and standard not in (None, ""):
            vorlauf = int(standard)
    return int(vorlauf or 0), uhr or ""


def tag_erlaubt(regeln, z, tag, zeit, produktionstage, gesperrt, frei, zusatz, vorlauf_gruppe):
    """Vorlauf, Annahmeschluss und Aktionsfenster einer Warenkorbzeile für einen Abholtag. -> (erlaubt, Grund)

    Stichtag ist der Produktionstag (Abholtag minus Vorlauf, zurückgerechnet auf einen Produktionstag). Mit Uhrzeit kann an diesem
    Tag bis kurz vor der Uhrzeit bestellt werden, ab der Uhrzeit nicht mehr."""
    if z["art"] in ARTEN:
        vorlauf, uhr = annahmeschluss(regeln, z["art"], z.get("produkt_id"), tag, z.get("vorlauf_eigen", z["vorlauf_tage"]), vorlauf_gruppe)
    else:
        vorlauf, uhr = z["vorlauf_tage"], ""
    pruefungen = [(vorlauf, uhr)]
    a = z.get("aktion")
    if a:
        if (a["abhol_von"] and tag.isoformat() < a["abhol_von"]) or (a["abhol_bis"] and tag.isoformat() > a["abhol_bis"]):
            return False, f"„{a['name']}“ kann an diesem Tag nicht abgeholt werden."
        if a["vorlauf_tage"] is not None or a["uhrzeit"]:       # nur strenger, nie großzügiger: beide Prüfungen müssen passen
            pruefungen.append((max(vorlauf, a["vorlauf_tage"] or 0), a["uhrzeit"]))
    for v, u in pruefungen:
        ok, grund = term.abholtag_erlaubt(tag, zeit.date(), v, produktionstage, gesperrt, frei, zusatz)
        if not ok:
            return False, grund
        if u and zeit.strftime("%H:%M") >= u and term.produktionstag_fuer(tag, v, produktionstage, frei, zusatz) == zeit.date():
            return False, f"Für diesen Tag war der Bestellschluss heute um {u} Uhr."
    return True, ""


# ---------------------------------------------------------------- Belegung durch Onlinebestellungen

def online_belegung(con, uid, von, bis):
    """Bestellte Einzelstücke je Abholtag aus gültigen Onlinebestellungen.

    -> {tag: {"produkte": {id: n}, "arten": {art: n}, "unklar": n}}
    Es zählt der aktuelle Stand des Auftrags (auch nach einer Bearbeitung in der Verwaltung), jeder Auftrag genau einmal.
    Stornierte und gelöschte zählen nicht, ebenso wenig Aufträge aus anderen Quellen (Telefon, Laden).
    „unklar“: Posten ohne eindeutige Produktnummer; sie werden nicht nach dem Namen geraten."""
    ergebnis = {}
    produkte = {z["id"]: dict(z) for z in con.execute("SELECT id, art, stueck, wp_id FROM shop_produkte WHERE unternehmen_id=?", (uid,))}
    nach_wp = {p["wp_id"]: p["id"] for p in produkte.values() if p["wp_id"]}
    varianten = {}
    for z in con.execute("SELECT o.wp_id, o.stueck, g.produkt_id FROM shop_optionen o JOIN shop_gruppen g ON g.id=o.gruppe_id "
                         "JOIN shop_produkte p ON p.id=g.produkt_id WHERE p.unternehmen_id=? AND o.wp_id IS NOT NULL", (uid,)):
        varianten[z["wp_id"]] = (z["produkt_id"], z["stueck"])

    def zaehlen(tag, pid, art, stueck):
        t = ergebnis.setdefault(tag, {"produkte": {}, "arten": {}, "unklar": 0})
        t["produkte"][pid] = t["produkte"].get(pid, 0) + stueck
        t["arten"][art] = t["arten"].get(art, 0) + stueck

    if dbk.hat_tabelle(con, "kb_bestellungen") and "storniert" in dbk.spalten(con, "kb_bestellungen"):
        marken = ",".join("?" * len(ONLINE_QUELLEN))
        for z in con.execute(
                "SELECT COALESCE(NULLIF(p.abholdatum,''), b.abholdatum) AS abholdatum, b.quelle, p.menge, p.produktart, p.shop_produkt_id, p.wp_produkt_id, p.wp_variante_id, p.stueck_je FROM kb_posten p "
                f"JOIN kb_bestellungen b ON b.id=p.bestellung_id WHERE b.unternehmen_id=? AND b.quelle IN ({marken}) AND b.storniert=0 "
                "AND COALESCE(NULLIF(p.abholdatum,''), b.abholdatum) BETWEEN ? AND ?", (uid, *ONLINE_QUELLEN, von.isoformat(), bis.isoformat())):
            v_pid, v_stueck = varianten.get(z["wp_variante_id"], (None, None))
            pid = z["shop_produkt_id"] or v_pid or nach_wp.get(z["wp_produkt_id"])
            if pid not in produkte:
                if z["quelle"] == "webshop":
                    ergebnis.setdefault(z["abholdatum"], {"produkte": {}, "arten": {}, "unklar": 0})["unklar"] += 1
                continue
            p = produkte[pid]
            if p["art"] in ARTEN:
                je = z["stueck_je"] or v_stueck or p["stueck"] or 1
                zaehlen(z["abholdatum"], pid, p["art"], int(round(float(z["menge"] or 0) * je)))
        # Bestellungen dieses Shops, die noch nicht bei den Kundenaufträgen angekommen sind
        rest = ("AND uebergabe!='uebergeben' AND NOT EXISTS (SELECT 1 FROM kb_bestellungen b WHERE b.unternehmen_id=s.unternehmen_id AND b.quelle=s.quelle "
                "AND b.fremd_id=s.bestellnummer)")
    else:
        rest = ""
    for z in con.execute(f"SELECT abholdatum, daten FROM shop_bestellungen s WHERE unternehmen_id=? AND abholdatum BETWEEN ? AND ? {rest}",
                         (uid, von.isoformat(), bis.isoformat())):
        for zeile in json.loads(z["daten"] or "{}").get("zeilen", []):
            if zeile.get("art") in ARTEN:
                zaehlen(z["abholdatum"], zeile["produkt_id"], zeile["art"], int(zeile["menge"]) * int(zeile.get("stueck_je") or 1))
    return ergebnis


def bedarf(zeilen):
    """Einzelstücke des Warenkorbs je Produkt und je Gruppe."""
    produkte, arten, namen = {}, {}, {}
    for z in zeilen:
        if z["art"] in ARTEN:
            n = z["menge"] * z["stueck_je"]
            produkte[(z["art"], z["produkt_id"])] = produkte.get((z["art"], z["produkt_id"]), 0) + n
            arten[z["art"]] = arten.get(z["art"], 0) + n
            namen[z["produkt_id"]] = z["name"]
    return produkte, arten, namen


def menge_frei(regeln, zeilen, tag, belegt):
    """Produktgrenze und Gruppengrenze gleichzeitig. -> (frei, Grund). Der Grund nennt keine internen Zahlen."""
    tagesstand = belegt.get(tag.isoformat(), {"produkte": {}, "arten": {}})
    produkte, arten, namen = bedarf(zeilen)
    for (art, pid), n in produkte.items():
        g = grenze(regeln, art, pid, tag)
        if g is not None and tagesstand["produkte"].get(pid, 0) + n > g:
            return False, f"„{namen[pid]}“ ist in dieser Menge an diesem Tag nicht mehr verfügbar."
    for art, n in arten.items():
        g = grenze(regeln, art, None, tag)
        if g is not None and tagesstand["arten"].get(art, 0) + n > g:
            return False, f"{'Eistorten' if art == term.ART_TORTE else 'Eispralinen'} sind in dieser Menge an diesem Tag nicht mehr verfügbar."
    return True, ""


# ---------------------------------------------------------------- Mengenrabatte über mehrere Positionen

def rabattgruppe_speichern(con, uid, daten):
    """Eine Stufe: ab so vielen Stück (alle Sorten und Größen der Gruppe zusammen) gilt dieser Prozentsatz."""
    art = str(daten.get("produktart") or "").strip()
    if art not in ARTEN:
        raise op.Fehler("Mengenrabatte über mehrere Sorten gibt es für Eistorten und Eispralinen.")
    ab = _ganzzahl(daten.get("ab_menge"), "ab Menge", 1, 100_000)
    if ab is None:
        raise op.Fehler("Bitte die Menge angeben, ab der der Rabatt gilt.")
    try:
        prozent = round(float(str(daten.get("prozent") or "0").replace(",", ".")), 2)
    except ValueError:
        raise op.Fehler("Der Prozentsatz muss eine Zahl sein.")
    if not 0 < prozent <= 100:
        raise op.Fehler("Der Prozentsatz muss zwischen 0 und 100 liegen.")
    von, bis = str(daten.get("von") or "").strip(), str(daten.get("bis") or "").strip()
    for wert in (von, bis):
        if wert:
            op.sperrdatum(wert)
    if von and bis and bis < von:
        raise op.Fehler("Das Ende liegt vor dem Beginn.")
    einheit = "stueck" if str(daten.get("einheit")) == "stueck" else "menge"
    roh = daten.get("produkte") or []
    ids = sorted({int(x) for x in (roh if isinstance(roh, (list, tuple)) else [roh]) if str(x).isdigit()})
    with dbk.transaktion(con):
        for pid in ids:
            p = con.execute("SELECT art FROM shop_produkte WHERE id=? AND unternehmen_id=?", (pid, uid)).fetchone()
            if not p or p["art"] != art:
                raise op.Fehler("Ein ausgewähltes Produkt gehört nicht zu dieser Produktgruppe.")
        for r in con.execute("SELECT * FROM shop_rabatte WHERE unternehmen_id=? AND zaehlweise='gruppe' AND aktiv=1 AND produktart=? AND ab_menge=?", (uid, art, ab)):
            if _jsonliste(r["produkte"]) == ids and r["einheit"] == einheit and _ueberlappt(von or "0", bis or "9", r["von"] or "0", r["bis"] or "9"):
                raise op.Fehler("Für diese Gruppe gibt es ab dieser Menge im selben Zeitraum schon eine Stufe.", "ueberschneidung")
        rid = con.execute("INSERT INTO shop_rabatte (unternehmen_id, produkt_id, bezeichnung, art, ab_menge, prozent, cent_je_stueck, von, bis, aktiv, zaehlweise, "
                          "produktart, produkte, einheit) VALUES (?,NULL,?,'staffel',?,?,0,?,?,1,'gruppe',?,?,?)",
                          (uid, str(daten.get("bezeichnung") or "").strip()[:80], ab, prozent, von, bis, art, json.dumps(ids), einheit)).lastrowid
    op.cache_leeren()
    return rid


def rabatt_anteile(betraege, prozent):
    """Rabatt auf die Summe, kaufmännisch auf den Cent gerundet und ohne Rundungsrest auf die Positionen verteilt."""
    punkte = int(round(prozent * 100))
    gesamt = (sum(betraege) * punkte + 5000) // 10000
    anteile = [b * punkte // 10000 for b in betraege]
    reihenfolge = sorted(range(len(betraege)), key=lambda i: (-(betraege[i] * punkte % 10000), i))
    for i in reihenfolge[:gesamt - sum(anteile)]:
        anteile[i] += 1
    return anteile


def gruppenrabatte(rabatte, zeilen, heute):
    """Setzt je Position den besseren Vorteil: bisheriger Einzelrabatt oder Gruppenrabatt. Es wird nie addiert.

    Mehrere Stufen derselben Gruppe: Es gilt nur die höchste erreichte."""
    t = heute.isoformat()
    gueltig = [r for r in rabatte if r["zaehlweise"] == "gruppe" and r["aktiv"] and (not r["von"] or r["von"] <= t) and (not r["bis"] or t <= r["bis"])]
    beste, hinweise = {}, {}
    for r in gueltig:
        ids = _jsonliste(r["produkte"])
        treffer = [i for i, z in enumerate(zeilen) if z["art"] == r["produktart"] and (not ids or z["produkt_id"] in ids)]
        if not treffer:
            continue
        menge = sum(zeilen[i]["menge"] * (zeilen[i]["stueck_je"] if r["einheit"] == "stueck" else 1) for i in treffer)
        if menge >= r["ab_menge"]:
            anteile = rabatt_anteile([zeilen[i]["brutto_cent"] for i in treffer], r["prozent"])
            for i, cent in zip(treffer, anteile):
                if i not in beste or r["prozent"] > beste[i][0]:
                    beste[i] = (r["prozent"], cent, r["bezeichnung"] or f"{r['prozent']:g} % Mengenrabatt".replace(".", ","))
        else:
            for i in treffer:
                if i not in hinweise or r["ab_menge"] < hinweise[i][0]:
                    hinweise[i] = (r["ab_menge"], r["prozent"], r["ab_menge"] - menge)
    for i, z in enumerate(zeilen):
        if i in beste and beste[i][1] > z["rabatt_cent"]:
            z["rabatt_cent"], z["rabatt_text"] = beste[i][1], beste[i][2]
            z["summe_cent"] = z["brutto_cent"] - z["rabatt_cent"]
            z["anreiz"] = ""
        if i in hinweise and hinweise[i][1] > (beste[i][0] if i in beste else 0) and not z["anreiz"]:
            z["anreiz"] = f"Noch {hinweise[i][2]} Stück bis {hinweise[i][1]:g} % Mengenrabatt.".replace(".", ",", hinweise[i][1] != int(hinweise[i][1]))


# ---------------------------------------------------------------- Verkaufsaktionen

AKTION_TEXTE = {"entwurf": "Entwurf", "geplant": "geplant", "aktiv": "läuft", "abgelaufen": "abgelaufen", "beendet": "beendet"}


def _zeitpunkt(wert, name):
    roh = str(wert or "").strip().replace(" ", "T")[:16]
    if not roh:
        return ""
    try:
        if not _ZEITPUNKT.match(roh):
            raise ValueError
        datetime.fromisoformat(roh)
    except ValueError:
        raise op.Fehler(f"{name}: Bitte Datum und Uhrzeit angeben.") from None
    return roh


def aktion_laden(con, uid, aktion_id=None, slug=None):
    z = con.execute("SELECT * FROM shop_aktionen WHERE unternehmen_id=? AND " + ("id=?" if aktion_id is not None else "slug=?"),
                    (uid, aktion_id if aktion_id is not None else slug)).fetchone()
    return _aktion(con, z) if z else None


def _aktion(con, z):
    a = dict(z)
    a["produkte"] = [x["produkt_id"] for x in con.execute("SELECT produkt_id FROM shop_aktion_produkte WHERE aktion_id=? ORDER BY reihenfolge, produkt_id", (a["id"],))]
    a["rabatte"] = _jsonliste(a["rabatte"])
    return a


def aktionen_liste(con, uid):
    return [_aktion(con, z) for z in con.execute("SELECT * FROM shop_aktionen WHERE unternehmen_id=? ORDER BY von DESC, id DESC", (uid,)).fetchall()]


def aktion_stand(a, zeit):
    """entwurf, geplant, aktiv, abgelaufen oder beendet. Start und Ende wirken von selbst; das Ende selbst zählt nicht mehr dazu."""
    if a["status"] != "freigegeben":
        return a["status"]
    t = zeit.strftime("%Y-%m-%dT%H:%M")
    if t < a["von"]:
        return "geplant"
    return "aktiv" if t < a["bis"] else "abgelaufen"


def aktion_speichern(con, uid, daten, aktion_id=None):
    """Speichert immer als Entwurf oder behält die Freigabe, wenn die Aktion schon freigegeben ist (dann gelten deren Prüfungen)."""
    name = str(daten.get("name") or "").strip()[:120]
    if not name:
        raise op.Fehler("Bitte einen Namen für die Aktion eingeben.")
    bild = str(daten.get("bild_url") or "").strip()
    if bild and not re.fullmatch(r"https://(www\.)?opapeters\.de/[^\s\"'<>]{1,300}", bild):
        raise op.Fehler("Die Bildadresse muss aus der Mediathek von opapeters.de stammen.")
    werte = {"name": name, "beschreibung": str(daten.get("beschreibung") or "").strip()[:2000], "bild_url": bild,
             "bild_alt": str(daten.get("bild_alt") or "").strip()[:200],
             "von": _zeitpunkt(daten.get("von"), "Beginn"), "bis": _zeitpunkt(daten.get("bis"), "Ende"),
             "abhol_von": str(daten.get("abhol_von") or "").strip(), "abhol_bis": str(daten.get("abhol_bis") or "").strip(),
             "vorlauf_tage": _ganzzahl(daten.get("vorlauf_tage"), "Vorlauf der Aktion", 0, 60), "uhrzeit": "" if str(daten.get("uhrzeit") or "").strip() in ("00:00", "24:00") else _uhrzeit(daten.get("uhrzeit")),
             "platz_kategorie": 1 if daten.get("platz_kategorie") else 0, "platz_start": 1 if daten.get("platz_start") else 0,
             "platz_seite": 1 if daten.get("platz_seite") else 0, "geaendert": op.jetzt().isoformat(sep=" ")}
    for feld in ("abhol_von", "abhol_bis"):
        if werte[feld]:
            op.sperrdatum(werte[feld])
    if werte["von"] and werte["bis"] and werte["bis"] <= werte["von"]:
        raise op.Fehler("Das Ende der Aktion muss nach dem Beginn liegen.")
    if werte["abhol_von"] and werte["abhol_bis"] and werte["abhol_bis"] < werte["abhol_von"]:
        raise op.Fehler("Der letzte Abholtag liegt vor dem ersten.")
    zahlen = lambda feld: list(dict.fromkeys(int(x) for x in (daten.get(feld) if isinstance(daten.get(feld), (list, tuple)) else [daten.get(feld)]) if str(x or "").isdigit()))  # noqa: E731
    produkte, rabatte = zahlen("produkte"), zahlen("rabatte")
    with dbk.transaktion(con):
        for pid in produkte:
            p = con.execute("SELECT art FROM shop_produkte WHERE id=? AND unternehmen_id=?", (pid, uid)).fetchone()
            if not p or p["art"] not in ARTEN:
                raise op.Fehler("In einer Aktion sind nur vorhandene Eistorten und Eispralinen möglich.")
        for rid in rabatte:
            if not con.execute("SELECT 1 FROM shop_rabatte WHERE id=? AND unternehmen_id=? AND zaehlweise='gruppe'", (rid, uid)).fetchone():
                raise op.Fehler("Ein ausgewählter Mengenrabatt existiert nicht mehr.")
        werte["rabatte"] = json.dumps(rabatte)
        if aktion_id is None:
            basis = op.slug_aus(daten.get("slug") or name)
            slug, n = basis, 2
            while con.execute("SELECT 1 FROM shop_aktionen WHERE unternehmen_id=? AND slug=?", (uid, slug)).fetchone():
                slug, n = f"{basis}-{n}", n + 1
            aktion_id = con.execute(f"INSERT INTO shop_aktionen (unternehmen_id, slug, {', '.join(werte)}) VALUES ({','.join('?' * (len(werte) + 2))})",
                                    [uid, slug] + list(werte.values())).lastrowid
        elif not con.execute("UPDATE shop_aktionen SET " + ", ".join(f"{k}=?" for k in werte) + " WHERE id=? AND unternehmen_id=?",
                             list(werte.values()) + [aktion_id, uid]).rowcount:
            raise op.Fehler("Diese Aktion gibt es nicht.")
        con.execute("DELETE FROM shop_aktion_produkte WHERE aktion_id=?", (aktion_id,))
        con.executemany("INSERT INTO shop_aktion_produkte (aktion_id, produkt_id, reihenfolge) VALUES (?,?,?)", [(aktion_id, pid, i) for i, pid in enumerate(produkte)])
        if con.execute("SELECT status FROM shop_aktionen WHERE id=?", (aktion_id,)).fetchone()["status"] == "freigegeben":
            _freigabe_pruefen(con, uid, aktion_laden(con, uid, aktion_id))
    op.cache_leeren()
    return aktion_id


def _freigabe_pruefen(con, uid, a):
    if not a["von"] or not a["bis"]:
        raise op.Fehler("Für die Freigabe braucht die Aktion Beginn und Ende.")
    if not a["produkte"]:
        raise op.Fehler("Für die Freigabe braucht die Aktion mindestens ein Produkt.")
    if not (a["platz_kategorie"] or a["platz_start"] or a["platz_seite"]):
        raise op.Fehler("Bitte mindestens einen Platz auswählen: Shopkategorie, Startseite oder eigene Seite.")
    if a["platz_start"]:
        for b in aktionen_liste(con, uid):
            if b["id"] != a["id"] and b["status"] == "freigegeben" and b["platz_start"] and a["von"] < b["bis"] and b["von"] < a["bis"]:
                raise op.Fehler(f"In dieser Zeit steht schon „{b['name']}“ auf der Startseite. Dort ist nur ein Banner gleichzeitig möglich.", "ueberschneidung")


def aktion_status_setzen(con, uid, aktion_id, status):
    if status not in ("entwurf", "freigegeben", "beendet"):
        raise op.Fehler("Unbekannter Stand.")
    with dbk.transaktion(con):
        a = aktion_laden(con, uid, aktion_id)
        if not a:
            raise op.Fehler("Diese Aktion gibt es nicht.")
        if status == "freigegeben":
            _freigabe_pruefen(con, uid, a)
        con.execute("UPDATE shop_aktionen SET status=?, geaendert=? WHERE id=?", (status, op.jetzt().isoformat(sep=" "), aktion_id))
    op.cache_leeren()


def aktion_fuer_position(con, uid, aktion_id, produkt_id, zeit):
    """Prüft, ob eine Warenkorbposition gerade über diese Aktion bestellt werden darf."""
    a = aktion_laden(con, uid, aktion_id)
    if not a or produkt_id not in a["produkte"] or aktion_stand(a, zeit) != "aktiv":
        raise op.Fehler("Diese Aktion ist nicht mehr gültig. Das Produkt findest du im normalen Sortiment.", "aktion")
    return a


def aktionen_sichtbar(con, uid, zeit, platz):
    """Laufende Aktionen für einen Platz („kategorie“, „start“, „seite“), nur mit Produkten, die gerade angeboten werden."""
    ergebnis = []
    for a in aktionen_liste(con, uid):
        if aktion_stand(a, zeit) != "aktiv" or not a["platz_" + platz]:
            continue
        a["produkte"] = [pid for pid in a["produkte"] if (lambda p: p and op.ist_sichtbar(p, zeit.date()))(op.produkt_laden(con, uid, pid))]
        if a["produkte"]:
            ergebnis.append(a)
    return ergebnis


# ---------------------------------------------------------------- Versionierter Regelstand für WordPress

ZWECK_ANFRAGE = b"op-shopregeln-v1\n"
ZWECK_ANTWORT = b"op-shopregeln-antwort-v1\n"
ABGLEICH_TYP = "shopregeln-v1"
ZEITFENSTER_MS = 300_000


def regeldaten(con, uid):
    """Alles, was WordPress zum Anzeigen und Prüfen braucht. Ohne Uhrzeit des Abrufs, damit gleicher Inhalt gleich bleibt.

    Nur für den Server der Webseite (signiert), nicht öffentlich: Es stehen Tagesgrenzen darin. Kundendaten kommen nicht vor."""
    cfg = op.einstellungen(con, uid)
    produkte = []
    for p in op.produkte_liste(con, uid):
        if p["art"] not in ARTEN or not p["wp_id"]:
            continue
        produkte.append({
            "id": p["id"], "wp_id": p["wp_id"], "uebernehmen": bool(p["wp_abgleich"]), "art": p["art"], "name": p["name"], "beschreibung": p["beschreibung"],
            "hinweis": p["hinweis"], "preis_cent": p["preis_cent"], "bild_url": p["bild_url"], "bild_alt": p["bild_alt"], "sichtbar": bool(p["sichtbar"]),
            "sichtbar_von": p["sichtbar_von"], "sichtbar_bis": p["sichtbar_bis"], "vorlauf_tage": p["vorlauf_tage"], "min_menge": p["min_menge"],
            "max_menge": p["max_menge"], "stueck": p["stueck"], "personen_von": p["personen_von"], "personen_bis": p["personen_bis"],
            "lebensmittel": allergenangaben(p), "reihenfolge": p["reihenfolge"],
            "varianten": [{"wp_id": o["wp_id"], "name": o["name"], "preis_cent": p["preis_cent"] + o["aufpreis_cent"], "personen_von": o["personen_von"],
                           "personen_bis": o["personen_bis"], "stueck": o["stueck"]} for g in p["gruppen"] for o in g["optionen"] if o["wp_id"]]})
    bekannt = {p["id"] for p in produkte}
    frei_zusatz = {art: [sorted(t.isoformat() for t in menge) for menge in op.produktionsausnahmen(con, uid, art)] for art in ARTEN}
    rabatte = [{"id": r["id"], "bezeichnung": r["bezeichnung"], "art": r["produktart"], "produkte": _jsonliste(r["produkte"]), "einheit": r["einheit"],
                "ab_menge": r["ab_menge"], "prozent": r["prozent"], "von": r["von"], "bis": r["bis"]}
               for r in op.rabatte_laden(con, uid) if r["aktiv"] and r["zaehlweise"] == "gruppe"]
    aktionen = [{"id": a["id"], "slug": a["slug"], "name": a["name"], "beschreibung": a["beschreibung"], "bild_url": a["bild_url"], "bild_alt": a["bild_alt"],
                 "von": a["von"], "bis": a["bis"], "abhol_von": a["abhol_von"], "abhol_bis": a["abhol_bis"], "vorlauf_tage": a["vorlauf_tage"],
                 "uhrzeit": a["uhrzeit"], "plaetze": [k for k in ("kategorie", "start", "seite") if a["platz_" + k]],
                 "produkte": [pid for pid in a["produkte"] if pid in bekannt], "rabatte": a["rabatte"]}
                for a in sorted(aktionen_liste(con, uid), key=lambda a: a["id"]) if a["status"] == "freigegeben"]
    return {
        "zeitzone": "Europe/Berlin",
        "produktionstage": list(op.produktionstage(cfg)), "vorlauf": {art: op.vorlauf_je_art(cfg)[art] for art in ARTEN},
        "max_tage_voraus": int(cfg.get("max_tage_voraus") or 180),
        "ausnahmen": {art: {"frei": fz[0], "zusatz": fz[1]} for art, fz in frei_zusatz.items()},
        "sperren": [dict(z) for z in con.execute("SELECT DISTINCT datum, art FROM shop_sperrtage WHERE unternehmen_id=? AND art IN ('',?,?) ORDER BY datum, art", (uid, *ARTEN))],
        "tagesregeln": [{k: r[k] for k in ("typ", "art", "produkt_id", "von", "bis", "menge", "vorlauf_tage", "uhrzeit")} for r in regeln_laden(con, uid)
                        if r["produkt_id"] is None or r["produkt_id"] in bekannt],
        "produkte": produkte, "rabatte": rabatte, "aktionen": aktionen,
    }


def regelstand(con, uid):
    """-> (Revision, Fingerabdruck, Daten). Die Revision steigt genau dann um eins, wenn sich der Inhalt geändert hat."""
    with dbk.transaktion(con):
        daten = regeldaten(con, uid)
        finger = hashlib.sha256(json.dumps(daten, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        alt = con.execute("SELECT revision, fingerabdruck FROM shop_regelstand WHERE unternehmen_id=?", (uid,)).fetchone()
        if alt and alt["fingerabdruck"] == finger:
            return alt["revision"], finger, daten
        revision = (alt["revision"] if alt else 0) + 1
        con.execute("INSERT INTO shop_regelstand (unternehmen_id, revision, fingerabdruck, geaendert_am) VALUES (?,?,?,?) ON CONFLICT(unternehmen_id) "
                    "DO UPDATE SET revision=excluded.revision, fingerabdruck=excluded.fingerabdruck, geaendert_am=excluded.geaendert_am",
                    (uid, revision, finger, op.jetzt().isoformat(sep=" ")))
    return revision, finger, daten


def _signatur(geheimnis, zweck, inhalt):
    return hmac.new(geheimnis.encode("utf-8"), zweck + inhalt, hashlib.sha256).hexdigest()


def anfrage_pruefen(geheimnis, roh, signatur):
    return bool(geheimnis) and bool(re.fullmatch(r"[0-9a-f]{64}", signatur or "")) and hmac.compare_digest(_signatur(geheimnis, ZWECK_ANFRAGE, roh), signatur)


def antwort_signieren(geheimnis, nonce, inhalt):
    """Bindet die Antwort an genau diese Anfrage; eine ältere Antwort lässt sich nicht unterschieben."""
    return _signatur(geheimnis, ZWECK_ANTWORT, nonce.encode("ascii") + b"\n" + inhalt)


def _wp_eintrag(z, tiefe=0):
    if not isinstance(z, dict) or type(z.get("wp_id")) is not int or not 0 < z["wp_id"] < 10_000_000:
        raise op.Fehler("Ungültiger Eintrag im Produktabbild.")
    preis = z.get("preis_cent")
    if preis is not None and (type(preis) is not int or not 0 <= preis <= 10_000_000):
        raise op.Fehler("Ungültiger Preis im Produktabbild.")
    e = {"wp_id": z["wp_id"], "name": str(z.get("name") or "")[:200], "status": str(z.get("status") or "")[:20], "preis_cent": preis}
    if not tiefe:
        varianten = z.get("varianten") or []
        if not isinstance(varianten, list) or len(varianten) > 100:
            raise op.Fehler("Ungültige Varianten im Produktabbild.")
        e.update(beschreibung=str(z.get("beschreibung") or "")[:4000], bild_url=str(z.get("bild_url") or "")[:300],
                 kategorien=[str(k)[:80] for k in (z.get("kategorien") or [])[:20]], varianten=[_wp_eintrag(v, 1) for v in varianten])
    return e


def abgleich(con, uid, daten, jetzt_ms):
    """Ein Aufruf der Webseite: meldet, was dort angewendet ist, liefert auf Wunsch das Produktabbild und holt den Regelstand.

    Schreibt nur Meldung und Abbild. Produkte, Preise und Regeln der Zentrale ändert ein Aufruf von außen nie."""
    if not isinstance(daten, dict) or daten.get("typ") != ABGLEICH_TYP:
        raise op.Fehler("Unbekannte Anfrage.")
    ms, nonce, stand = daten.get("zeit"), daten.get("nonce"), daten.get("stand")
    if type(ms) is not int or abs(ms - jetzt_ms) > ZEITFENSTER_MS:
        raise op.Fehler("Die Anfrage ist abgelaufen. Bitte die Uhrzeit des Servers prüfen.", "zeit")
    if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise op.Fehler("Ungültige Anfragenummer.")
    if not isinstance(stand, dict) or type(stand.get("revision")) is not int or not isinstance(stand.get("fehler") or [], list):
        raise op.Fehler("Ungültige Standmeldung.")
    katalog = daten.get("katalog")
    if katalog is not None:
        if not isinstance(katalog, list) or len(katalog) > 500:
            raise op.Fehler("Ungültiges Produktabbild.")
        katalog = {e["wp_id"]: e for e in (_wp_eintrag(z) for z in katalog)}
    fehler = [{"wp_id": f.get("wp_id") if type(f.get("wp_id")) is int else None, "text": str(f.get("text") or "")[:200]}
              for f in (stand.get("fehler") or [])[:50] if isinstance(f, dict)]
    zeit = op.jetzt().isoformat(sep=" ")
    with dbk.transaktion(con):
        alt = con.execute("SELECT * FROM shop_wp_abgleich WHERE unternehmen_id=?", (uid,)).fetchone()
        if alt and ms <= alt["gemeldet_ms"]:
            raise op.Fehler("Diese Anfrage wurde schon verarbeitet.", "version")
        neu_angewendet = stand["revision"] > 0 and (not alt or alt["revision"] != stand["revision"])
        con.execute("INSERT INTO shop_wp_abgleich (unternehmen_id, gemeldet_ms, gemeldet_am, revision, angewendet_am, fehler) VALUES (?,?,?,?,?,?) "
                    "ON CONFLICT(unternehmen_id) DO UPDATE SET gemeldet_ms=excluded.gemeldet_ms, gemeldet_am=excluded.gemeldet_am, revision=excluded.revision, "
                    "angewendet_am=excluded.angewendet_am, fehler=excluded.fehler",
                    (uid, ms, zeit, stand["revision"], zeit if neu_angewendet else (alt["angewendet_am"] if alt else ""), json.dumps(fehler, ensure_ascii=False)))
        if katalog is not None:
            con.execute("DELETE FROM shop_wp_katalog WHERE unternehmen_id=?", (uid,))
            con.executemany("INSERT INTO shop_wp_katalog (unternehmen_id, wp_id, daten) VALUES (?,?,?)",
                            [(uid, i, json.dumps(e, ensure_ascii=False)) for i, e in katalog.items()])
            con.execute("UPDATE shop_wp_abgleich SET katalog_am=? WHERE unternehmen_id=?", (zeit, uid))
        revision, finger, regeln = regelstand(con, uid)
    return {"ok": True, "version": 1, "nonce": nonce, "revision": revision, "fingerabdruck": finger, "regeln": regeln}


def abgleich_stand(con, uid):
    """Für die Verwaltung: Was gilt hier, was hat die Webseite übernommen, was fehlt?"""
    revision, _, _ = regelstand(con, uid)
    z = con.execute("SELECT * FROM shop_wp_abgleich WHERE unternehmen_id=?", (uid,)).fetchone()
    s = dict(z) if z else {"gemeldet_am": "", "revision": 0, "angewendet_am": "", "fehler": "[]", "katalog_am": ""}
    s["fehler"] = _jsonliste(s["fehler"])
    s["revision_hier"] = revision
    s["geaendert_am"] = con.execute("SELECT geaendert_am FROM shop_regelstand WHERE unternehmen_id=?", (uid,)).fetchone()["geaendert_am"]
    alter = (op.jetzt() - datetime.fromisoformat(s["gemeldet_am"])) if s["gemeldet_am"] else None
    s["lage"] = ("nie" if alter is None else "alt" if alter > timedelta(hours=2) else "fehler" if s["fehler"] else
                 "aktuell" if s["revision"] == revision else "ausstehend")
    return s


def wp_katalog(con, uid):
    return [json.loads(z["daten"]) for z in con.execute("SELECT daten FROM shop_wp_katalog WHERE unternehmen_id=? ORDER BY wp_id", (uid,))]


def unterschiede(p, w):
    """Felder, in denen Zentrale und Webseite voneinander abweichen: [(Feld, Zentrale, Webseite)]."""
    glatt = lambda t: re.sub(r"\s+", " ", str(t or "")).strip()      # noqa: E731
    liste = []
    if glatt(p["name"]) != glatt(w["name"]):
        liste.append(("Name", p["name"], w["name"]))
    if glatt(p["beschreibung"]) != glatt(w["beschreibung"]):
        liste.append(("Beschreibung", p["beschreibung"][:80], w["beschreibung"][:80]))
    je = {o["wp_id"]: o for g in p["gruppen"] for o in g["optionen"] if o["wp_id"]}
    if w["varianten"]:
        for v in w["varianten"]:
            if v["wp_id"] not in je:
                liste.append((f"Größe {v['name']}", "nicht zugeordnet", op.euro(v["preis_cent"])))
            elif v["preis_cent"] is not None and p["preis_cent"] + je[v["wp_id"]]["aufpreis_cent"] != v["preis_cent"]:
                liste.append((f"Preis {v['name']}", op.euro(p["preis_cent"] + je[v["wp_id"]]["aufpreis_cent"]), op.euro(v["preis_cent"])))
    elif w["preis_cent"] is not None and w["preis_cent"] != p["preis_cent"]:
        liste.append(("Preis", op.euro(p["preis_cent"]), op.euro(w["preis_cent"])))
    return liste


def euro_text(cent):
    return f"{cent // 100},{cent % 100:02d}"


def aus_wordpress_anlegen(con, uid, wp_id, art):
    """Übernimmt ein vorhandenes Produkt der Webseite einmalig in die Zentrale: verknüpft, noch nicht freigegeben zum Zurückschreiben.

    Ein schon verknüpftes Produkt wird nie ein zweites Mal angelegt. Personenzahlen, Boxinhalt und Allergene bleiben leer, bis sie jemand einträgt."""
    if art not in ARTEN:
        raise op.Fehler("Übernehmen lassen sich nur Eistorten und Eispralinen.")
    with dbk.transaktion(con):
        z = con.execute("SELECT daten FROM shop_wp_katalog WHERE unternehmen_id=? AND wp_id=?", (uid, wp_id)).fetchone()
        if not z:
            raise op.Fehler("Dieses Produkt ist im Abbild der Webseite nicht enthalten.")
        if con.execute("SELECT 1 FROM shop_produkte WHERE unternehmen_id=? AND wp_id=?", (uid, wp_id)).fetchone():
            raise op.Fehler("Dieses Produkt ist schon verknüpft.")
        w = json.loads(z["daten"])
        preise = [v["preis_cent"] for v in w["varianten"] if v["preis_cent"] is not None]
        if len(preise) != len(w["varianten"]) or (not w["varianten"] and w["preis_cent"] is None):
            raise op.Fehler("Auf der Webseite fehlt ein Preis. Bitte dort ergänzen und neu abgleichen.")
        grund = min(preise) if preise else w["preis_cent"]
        sauber = lambda t: re.sub(r"[|\[\]\r\n]+", " ", t).strip()    # noqa: E731
        zeilen = ["[Größe] wahl pflicht"] + [f"{sauber(v['name'])} | {euro_text(v['preis_cent'] - grund)} | Woo {v['wp_id']}" for v in w["varianten"]]
        bild = w["bild_url"] if re.fullmatch(r"https://(www\.)?opapeters\.de/[^\s\"'<>]{1,300}", w["bild_url"]) else ""
        return op.produkt_speichern(con, uid, {
            "name": w["name"], "art": art, "preis": euro_text(grund), "beschreibung": w["beschreibung"], "bild_url": bild,
            "sichtbar": "1" if w["status"] == "publish" else "", "max_menge": "500", "wp_id": str(wp_id),
            "optionen_text": "\n".join(zeilen) if w["varianten"] else ""})
