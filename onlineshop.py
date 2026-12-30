#!/usr/bin/env python3
"""Öffentlicher Onlineshop (AP06): Produkte, Preise, Termine, Vitrinen-Reservierung, Bestellung.

Alles Rechnen und Prüfen passiert hier auf dem Server. Der Browser schlägt nur vor;
Preise, Rabatte, Optionen, Termine und freie Geräte werden bei der Bestellung neu geprüft.

Aufbau (alle Tabellen neu, additiv, mit ``unternehmen_id``):
  shop_produkte, shop_gruppen, shop_optionen   Verkaufsprodukte mit Größen, Sorten, Extras
  shop_rabatte                                  Mengenrabatte und Aktionen
  shop_sperrtage, shop_einstellungen            Ausnahmen und Regeln
  shop_geraete, shop_reservierungen             Mietgeräte und ihre Belegung
  shop_bestellungen                             jede Bestellung mit Übergabestatus an die Zentrale
  shop_ereignisse                               Zähler für Ratenbegrenzung und einmalige Formularmarken

Geldbeträge sind immer ganze Cent. Verkaufsprodukte (hier) sind getrennt von internen
Warenartikeln (``stamm_artikel``); ``shop_produkte.artikel_id`` kann einen Artikel verknüpfen.
"""

import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

import datenbank as dbk
import termine as term

BERLIN = ZoneInfo("Europe/Berlin")
DB_PFAD = None
GEHEIMNIS = ""
UPLOAD_ORDNER = ""
KB = None                       # kundenbestellungen-Modul, wird von app.py übergeben
_cache = {}

BILD_BREITEN = (480, 960)
POW_BITS = 14                   # Rechenaufgabe für den Bestellabschluss (ca. 1 s auf dem Handy)
MIN_FORMULAR_ALTER = 5          # Sekunden, bevor eine Bestellung angenommen wird
MAX_FORMULAR_ALTER = 2 * 3600
LIMITS = {                      # Art: (Anzahl, Fenster in Sekunden)
    "bestellung_ip": (6, 3600),
    "bestellung_mail": (4, 3600),
    "bestellung_gesamt": (120, 3600),
    "preis_ip": (240, 60),
    "termine_ip": (120, 60),
    "token_ip": (40, 60),
    "versuch_ip": (30, 600),
}
MAX_POSITIONEN = 25
MAX_MENGE_STANDARD = 50
KUNDENTEXT_MAX = 300
ZAHLART = "bei Abholung"


class Fehler(Exception):
    """Eine Anfrage kann nicht erfüllt werden. Der Text ist für Kundinnen und Kunden gedacht."""

    def __init__(self, text, code="ungueltig", alternativen=None):
        super().__init__(text)
        self.code = code
        self.alternativen = alternativen or []


# ---------------------------------------------------------------- Grundlagen

def jetzt():
    return datetime.now(BERLIN).replace(tzinfo=None, microsecond=0)


def init(db_pfad, geheimnis, upload_ordner, kb_modul):
    global DB_PFAD, GEHEIMNIS, UPLOAD_ORDNER, KB
    DB_PFAD, GEHEIMNIS, UPLOAD_ORDNER, KB = db_pfad, str(geheimnis or ""), upload_ordner, kb_modul
    struktur()


def _db():
    return dbk.verbinden(DB_PFAD)


def cache_leeren():
    _cache.clear()


def euro(cent):
    cent = int(cent or 0)
    return f"{cent // 100:,}".replace(",", ".") + f",{abs(cent) % 100:02d} €"


def cent_aus_text(text):
    """'12,50' / '12.5' / '12' -> 1250. Ungültig -> None."""
    roh = str(text or "").strip().replace("€", "").replace(" ", "")
    if not roh:
        return None
    if "," in roh:
        roh = roh.replace(".", "").replace(",", ".")
    try:
        wert = round(float(roh) * 100)
    except ValueError:
        return None
    return int(wert) if 0 <= wert <= 10_000_000 else None


def struktur():
    con = _db()
    try:
        with dbk.transaktion(con):
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS shop_produkte (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    slug TEXT NOT NULL,
                    art TEXT NOT NULL DEFAULT 'sonstiges',
                    name TEXT NOT NULL,
                    beschreibung TEXT NOT NULL DEFAULT '',
                    bild TEXT NOT NULL DEFAULT '',
                    bild_url TEXT NOT NULL DEFAULT '',
                    bild_breite INTEGER NOT NULL DEFAULT 0,
                    bild_hoehe INTEGER NOT NULL DEFAULT 0,
                    preis_cent INTEGER NOT NULL DEFAULT 0,
                    einheit TEXT NOT NULL DEFAULT '',
                    sichtbar INTEGER NOT NULL DEFAULT 0,
                    sichtbar_von TEXT NOT NULL DEFAULT '',
                    sichtbar_bis TEXT NOT NULL DEFAULT '',
                    vorlauf_tage INTEGER,
                    standorte TEXT NOT NULL DEFAULT '[]',
                    abholzeiten TEXT NOT NULL DEFAULT '',
                    hinweis TEXT NOT NULL DEFAULT '',
                    reihenfolge INTEGER NOT NULL DEFAULT 100,
                    artikel_id INTEGER,
                    geraet_groesse TEXT NOT NULL DEFAULT '',
                    min_menge INTEGER NOT NULL DEFAULT 1,
                    max_menge INTEGER NOT NULL DEFAULT 50,
                    geaendert TEXT NOT NULL DEFAULT '',
                    UNIQUE(unternehmen_id, slug)
                );
                CREATE TABLE IF NOT EXISTS shop_gruppen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    produkt_id INTEGER NOT NULL,
                    titel TEXT NOT NULL,
                    typ TEXT NOT NULL DEFAULT 'wahl',
                    pflicht INTEGER NOT NULL DEFAULT 1,
                    reihenfolge INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS shop_optionen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    gruppe_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    aufpreis_cent INTEGER NOT NULL DEFAULT 0,
                    reihenfolge INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS shop_rabatte (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    produkt_id INTEGER,
                    bezeichnung TEXT NOT NULL DEFAULT '',
                    art TEXT NOT NULL DEFAULT 'staffel',
                    ab_menge INTEGER NOT NULL DEFAULT 1,
                    prozent REAL NOT NULL DEFAULT 0,
                    cent_je_stueck INTEGER NOT NULL DEFAULT 0,
                    von TEXT NOT NULL DEFAULT '',
                    bis TEXT NOT NULL DEFAULT '',
                    aktiv INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS shop_sperrtage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    datum TEXT NOT NULL,
                    art TEXT NOT NULL DEFAULT '',
                    grund TEXT NOT NULL DEFAULT '',
                    UNIQUE(unternehmen_id, datum, art)
                );
                CREATE TABLE IF NOT EXISTS shop_wordpress_sperrtage (
                    unternehmen_id INTEGER NOT NULL,
                    datum TEXT NOT NULL,
                    art TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY(unternehmen_id, datum, art)
                );
                CREATE TABLE IF NOT EXISTS shop_wordpress_sperrstand (
                    unternehmen_id INTEGER PRIMARY KEY,
                    revision INTEGER NOT NULL,
                    fingerabdruck TEXT NOT NULL,
                    empfangen_am TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS shop_produktionsausnahmen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    datum TEXT NOT NULL,
                    typ TEXT NOT NULL,
                    art TEXT NOT NULL DEFAULT '',
                    grund TEXT NOT NULL DEFAULT '',
                    UNIQUE(unternehmen_id, datum, typ, art)
                );
                CREATE TABLE IF NOT EXISTS shop_einstellungen (
                    unternehmen_id INTEGER NOT NULL,
                    schluessel TEXT NOT NULL,
                    wert TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (unternehmen_id, schluessel)
                );
                CREATE TABLE IF NOT EXISTS shop_geraete (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    groesse TEXT NOT NULL,
                    aktiv INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS shop_bestellungen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    vorgang_id TEXT NOT NULL UNIQUE,
                    bestellnummer TEXT NOT NULL UNIQUE,
                    erstellt_am TEXT NOT NULL,
                    kunde_name TEXT NOT NULL DEFAULT '',
                    kunde_email TEXT NOT NULL DEFAULT '',
                    kunde_telefon TEXT NOT NULL DEFAULT '',
                    abholdatum TEXT NOT NULL DEFAULT '',
                    standort TEXT NOT NULL DEFAULT '',
                    summe_cent INTEGER NOT NULL DEFAULT 0,
                    rabatt_cent INTEGER NOT NULL DEFAULT 0,
                    zahlart TEXT NOT NULL DEFAULT '',
                    quelle TEXT NOT NULL DEFAULT 'webshop',
                    daten TEXT NOT NULL DEFAULT '{}',
                    uebergabe TEXT NOT NULL DEFAULT 'offen',
                    uebergabe_versuche INTEGER NOT NULL DEFAULT 0,
                    uebergabe_fehler TEXT NOT NULL DEFAULT '',
                    kb_id INTEGER,
                    ip_hash TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS shop_reservierungen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    geraet_id INTEGER NOT NULL,
                    bestellung_id INTEGER,
                    beginn TEXT NOT NULL,
                    ende TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'reserviert',
                    notiz TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS shop_ereignisse (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    art TEXT NOT NULL,
                    schluessel TEXT NOT NULL,
                    zeit REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS shop_abholzeiten (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    unternehmen_id INTEGER NOT NULL,
                    standort TEXT NOT NULL DEFAULT '',
                    art TEXT NOT NULL DEFAULT '',
                    produkt_id INTEGER,
                    wochentage TEXT NOT NULL DEFAULT '',
                    zeiten TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS shop_ereignisse_such ON shop_ereignisse(art, schluessel, zeit);
                CREATE INDEX IF NOT EXISTS shop_reserv_geraet ON shop_reservierungen(geraet_id, beginn, ende);
                CREATE INDEX IF NOT EXISTS shop_best_unt ON shop_bestellungen(unternehmen_id, erstellt_am);
                CREATE INDEX IF NOT EXISTS shop_prod_unt ON shop_produkte(unternehmen_id, sichtbar, reihenfolge);
                """
            )
        for tabelle, spalte, definition in (
                ("shop_bestellungen", "original", "TEXT NOT NULL DEFAULT ''"),
                ("shop_bestellungen", "abholzeit", "TEXT NOT NULL DEFAULT ''"),
                ("shop_bestellungen", "uebergabe_zuletzt", "TEXT NOT NULL DEFAULT ''"),
                ("shop_bestellungen", "uebergabe_naechster", "TEXT NOT NULL DEFAULT ''")):
            vorhanden = {z["name"] for z in con.execute(f"PRAGMA table_info({tabelle})")}
            if spalte not in vorhanden:
                with dbk.transaktion(con):
                    con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {definition}")
        with dbk.transaktion(con):
            sr.struktur(con)
            eri.struktur(con)
    finally:
        con.close()


# ---------------------------------------------------------------- Einstellungen

STANDARD_EINSTELLUNGEN = {
    "produktionstage": ",".join(str(t) for t in term.STANDARD_PRODUKTIONSTAGE),
    "zusatztag_cent": str(term.ZUSATZTAG_CENT),
    "max_tage_voraus": "180",
    "datenschutz_text": "",
    "datenschutz_link": "",
    "hinweis_zahlung": "Bezahlung bei Abholung.",
    "vitrine_standort": "Schwarzenbek",
    "shop_aktiv": "0",
}
for _art, _tage in term.STANDARD_VORLAUF.items():
    STANDARD_EINSTELLUNGEN["vorlauf_" + _art] = str(_tage)


def einstellungen(con, uid):
    werte = dict(STANDARD_EINSTELLUNGEN)
    for z in con.execute("SELECT schluessel, wert FROM shop_einstellungen WHERE unternehmen_id=?", (uid,)):
        if z["schluessel"] in werte:
            werte[z["schluessel"]] = z["wert"]
    return werte


def einstellung_setzen(con, uid, schluessel, wert):
    if schluessel not in STANDARD_EINSTELLUNGEN:
        raise Fehler("Unbekannte Einstellung.")
    with dbk.transaktion(con):
        con.execute("INSERT INTO shop_einstellungen (unternehmen_id, schluessel, wert) VALUES (?,?,?) "
                    "ON CONFLICT(unternehmen_id, schluessel) DO UPDATE SET wert=excluded.wert", (uid, schluessel, str(wert)))
    cache_leeren()


def produktionstage(cfg):
    tage = tuple(sorted({int(t) for t in str(cfg.get("produktionstage", "")).split(",") if t.strip().isdigit() and 0 <= int(t) <= 6}))
    return tage or term.STANDARD_PRODUKTIONSTAGE


def vorlauf_je_art(cfg):
    return {art: int(cfg.get("vorlauf_" + art, term.STANDARD_VORLAUF[art]) or 0) for art, _ in term.ARTEN}


def zusatztag_cent(cfg):
    try:
        return max(0, int(cfg.get("zusatztag_cent", term.ZUSATZTAG_CENT)))
    except ValueError:
        return term.ZUSATZTAG_CENT


def produktionsausnahmen(con, uid, art=None):
    """(frei, zusatz): Mengen von Tagen. ``frei`` = produktionsfrei (Feiertag, Betriebsruhe), ``zusatz`` = zusätzlicher Produktionstag.
    Eintrag ohne Art gilt für alle Produktarten, mit Art nur für diese. Diese Regeln gelten für Shop UND Produktionsplanung.
    Gesetzliche Feiertage sind ohne Eintrag produktionsfrei; ein eingetragener Zusatztag hebt das auf."""
    if art is None:
        zeilen = con.execute("SELECT datum, typ FROM shop_produktionsausnahmen WHERE unternehmen_id=?", (uid,)).fetchall()
    else:
        zeilen = con.execute("SELECT datum, typ FROM shop_produktionsausnahmen WHERE unternehmen_id=? AND (art='' OR art=?)", (uid, art)).fetchall()
    frei = {term.als_tag(z["datum"]) for z in zeilen if z["typ"] == "frei" and term.als_tag(z["datum"])}
    zusatz = {term.als_tag(z["datum"]) for z in zeilen if z["typ"] == "zusatz" and term.als_tag(z["datum"])}
    jahr = jetzt().year
    frei |= {tag for j in range(jahr - 1, jahr + 3) for tag in term.feiertage(j)} - zusatz
    return frei, zusatz


def ausnahme_setzen(con, uid, datum, typ, art="", grund=""):
    tag = term.als_tag(datum)
    if not tag:
        raise Fehler("Bitte ein gültiges Datum angeben.")
    if typ not in ("frei", "zusatz"):
        raise Fehler("Unbekannte Art der Ausnahme.")
    if art and art not in term.ART_NAMEN:
        raise Fehler("Unbekannte Produktart.")
    with dbk.transaktion(con):
        con.execute("INSERT OR IGNORE INTO shop_produktionsausnahmen (unternehmen_id, datum, typ, art, grund) VALUES (?,?,?,?,?)",
                    (uid, tag.isoformat(), typ, art or "", str(grund or "")[:200]))
    cache_leeren()


def ausnahme_loeschen(con, uid, ausnahme_id):
    with dbk.transaktion(con):
        con.execute("DELETE FROM shop_produktionsausnahmen WHERE id=? AND unternehmen_id=?", (ausnahme_id, uid))
    cache_leeren()


def produktionsregeln(con, uid):
    """Eine Quelle für alle Rechner: {tage, vorlauf{art}, frei{art}, zusatz{art}}. Genutzt von Shop und Produktionsplanung."""
    cfg = einstellungen(con, uid)
    return {"tage": produktionstage(cfg), "vorlauf": vorlauf_je_art(cfg),
            "ausnahmen": {art: produktionsausnahmen(con, uid, art) for art, _ in term.ARTEN}}


def sperrtage(con, uid, art=None):
    """Die Vereinigungsmenge beider Quellen. Eine Freigabe löscht nie die andere Quelle."""
    where = "unternehmen_id=?" if art is None else "unternehmen_id=? AND (art='' OR art=?)"
    params = (uid,) if art is None else (uid, art)
    zeilen = con.execute(f"SELECT datum FROM shop_sperrtage WHERE {where} UNION SELECT datum FROM shop_wordpress_sperrtage WHERE {where}", params + params).fetchall()
    return {term.als_tag(z["datum"]) for z in zeilen if term.als_tag(z["datum"])}


def sperrdatum(wert):
    """Streng vollständiges ISO-Datum; nie eine fehlerhafte Eingabe still kürzen."""
    if not isinstance(wert, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", wert):
        raise Fehler("Datum bitte als JJJJ-MM-TT eingeben.")
    try:
        return date.fromisoformat(wert)
    except ValueError:
        raise Fehler("Ungültiger Kalendertag.") from None


def sperrzeitraum(von, bis):
    anfang, ende = sperrdatum(von), sperrdatum(bis)
    if ende < anfang or (ende - anfang).days >= 730:
        raise Fehler("Bitte einen Zeitraum von höchstens 730 Tagen wählen (Ende nicht vor Beginn).")
    return [(anfang + timedelta(days=i)).isoformat() for i in range((ende - anfang).days + 1)]


def sperrtyp(art):
    if not isinstance(art, str) or (art != "" and art not in term.ART_NAMEN):
        raise Fehler("Unbekannte Produktart – bitte neu auswählen.")
    return art


def sperrtage_quellen(con, uid):
    intern = [dict(z) for z in con.execute("SELECT id,datum,art,grund FROM shop_sperrtage WHERE unternehmen_id=? ORDER BY datum,art", (uid,))]
    wordpress = [dict(z) for z in con.execute("SELECT datum,art FROM shop_wordpress_sperrtage WHERE unternehmen_id=? ORDER BY datum,art", (uid,))]
    zeile = con.execute("SELECT empfangen_am,revision FROM shop_wordpress_sperrstand WHERE unternehmen_id=?", (uid,)).fetchone()
    return intern, wordpress, dict(zeile) if zeile else None


def sperrtage_export(con, uid, von, bis):
    """Nur interne, öffentlich buchungsrelevante Daten: keine Gründe, IDs oder Kundendaten."""
    liste = sperrzeitraum(von, bis)
    return [dict(z) for z in con.execute("SELECT datum,art FROM shop_sperrtage WHERE unternehmen_id=? AND datum BETWEEN ? AND ? ORDER BY datum,art", (uid, liste[0], liste[-1]))]


def wordpress_sperrtage_ersetzen(con, uid, daten, rohdaten, jetzt_ms=None):
    """Authentifiziertes, vollständiges Abbild NUR der WP-Sperren. Transaktional,
    monoton versioniert und wiederholsicher. Ein ungültiges Abbild ändert nichts.
    Signatur wird vor Aufruf in shop_oeffentlich geprüft; niemals Kundendaten übergeben.
    """
    jetzt_ms = int(time.time() * 1000) if jetzt_ms is None else jetzt_ms
    if not isinstance(daten, dict) or set(daten) != {"typ", "revision", "sperren"} or daten.get("typ") != "wordpress-sperrtage-v1":
        raise Fehler("Ungültiges Sperrtage-Abbild.")
    rev, rows = daten["revision"], daten["sperren"]
    if type(rev) is not int or abs(rev - jetzt_ms) > 300_000 or not isinstance(rows, list) or len(rows) > 5000:
        raise Fehler("Ungültige oder veraltete Sperrtage-Version.")
    neu = set()
    for z in rows:
        if not isinstance(z, dict) or set(z) != {"datum", "art"}:
            raise Fehler("Ungültiger Sperrtage-Eintrag.")
        neu.add((sperrdatum(z["datum"]).isoformat(), sperrtyp(z["art"])))
    finger = hashlib.sha256(rohdaten).hexdigest()
    with dbk.transaktion(con):
        alt = con.execute("SELECT revision,fingerabdruck FROM shop_wordpress_sperrstand WHERE unternehmen_id=?", (uid,)).fetchone()
        if alt and rev <= alt["revision"]:
            if rev == alt["revision"] and finger == alt["fingerabdruck"]:
                return len(neu)
            raise Fehler("Diese Sperrtage-Version ist bereits überholt; bitte neu synchronisieren.", "version")
        con.execute("DELETE FROM shop_wordpress_sperrtage WHERE unternehmen_id=?", (uid,))
        con.executemany("INSERT INTO shop_wordpress_sperrtage (unternehmen_id,datum,art) VALUES (?,?,?)", [(uid,d,a) for d,a in sorted(neu)])
        con.execute("INSERT INTO shop_wordpress_sperrstand (unternehmen_id,revision,fingerabdruck,empfangen_am) VALUES (?,?,?,?) ON CONFLICT(unternehmen_id) DO UPDATE SET revision=excluded.revision,fingerabdruck=excluded.fingerabdruck,empfangen_am=excluded.empfangen_am", (uid,rev,finger,jetzt().isoformat(timespec="seconds")))
    cache_leeren()
    return len(neu)


# ---------------------------------------------------------------- Produkte

def slug_aus(name):
    roh = str(name or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        roh = roh.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", roh).strip("-")[:60] or "produkt"


def _standorte(wert):
    try:
        liste = json.loads(wert or "[]")
        return [str(x) for x in liste] if isinstance(liste, list) else []
    except ValueError:
        return []


def _produkt_zeile(con, z):
    p = dict(z)
    p["standorte"] = _standorte(p["standorte"])
    gruppen = []
    for g in con.execute("SELECT * FROM shop_gruppen WHERE produkt_id=? ORDER BY reihenfolge, id", (p["id"],)):
        optionen = [dict(o) for o in con.execute(
            "SELECT id, name, aufpreis_cent, personen_von, personen_bis, stueck, wp_id FROM shop_optionen WHERE gruppe_id=? ORDER BY reihenfolge, id", (g["id"],))]
        gruppen.append({"id": g["id"], "titel": g["titel"], "typ": g["typ"], "pflicht": bool(g["pflicht"]), "optionen": optionen})
    p["gruppen"] = gruppen
    return p


def produkt_laden(con, uid, produkt_id=None, slug=None):
    if produkt_id is not None:
        z = con.execute("SELECT * FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt_id, uid)).fetchone()
    else:
        z = con.execute("SELECT * FROM shop_produkte WHERE slug=? AND unternehmen_id=?", (slug, uid)).fetchone()
    return _produkt_zeile(con, z) if z else None


def produkte_liste(con, uid, nur_sichtbar=False, heute=None):
    heute = term.als_tag(heute) or jetzt().date()
    ergebnis = []
    for z in con.execute("SELECT * FROM shop_produkte WHERE unternehmen_id=? ORDER BY reihenfolge, name", (uid,)):
        p = _produkt_zeile(con, z)
        if nur_sichtbar and not ist_sichtbar(p, heute):
            continue
        ergebnis.append(p)
    return ergebnis


def ist_sichtbar(p, heute):
    if not p["sichtbar"]:
        return False
    von, bis = term.als_tag(p["sichtbar_von"]), term.als_tag(p["sichtbar_bis"])
    return not ((von and heute < von) or (bis and heute > bis))


def rabatte_laden(con, uid):
    return [dict(r) for r in con.execute("SELECT * FROM shop_rabatte WHERE unternehmen_id=? ORDER BY produkt_id, ab_menge", (uid,))]


def standorte_aus_form(text):
    return json.dumps([t.strip() for t in re.split(r"[,\n]", str(text or "")) if t.strip()], ensure_ascii=False)


def preis_setzen(con, uid, produkt_id, preis_cent):
    """AP09: ändert ausschließlich den Verkaufspreis eines Shop-Produkts (zentrale Produktverwaltung). -> alter Preis in Cent.

    Wird nur auf ausdrückliche Übernahme einer Preisempfehlung aufgerufen; nach WordPress wird nichts veröffentlicht."""
    z = con.execute("SELECT preis_cent FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt_id, uid)).fetchone()
    if not z:
        raise Fehler("Dieses Produkt gibt es nicht.")
    if not isinstance(preis_cent, int) or preis_cent < 0 or preis_cent > 10_000_000:
        raise Fehler("Ungültiger Preis.")
    con.execute("UPDATE shop_produkte SET preis_cent=?, geaendert=? WHERE id=? AND unternehmen_id=?",
                (preis_cent, jetzt().isoformat(sep=" "), produkt_id, uid))
    cache_leeren()
    return z["preis_cent"]


def produkt_speichern(con, uid, daten, produkt_id=None):
    """Legt ein Produkt an oder ändert es. ``daten`` kommt aus dem Verwaltungsformular (alles Text)."""
    name = str(daten.get("name", "")).strip()[:120]
    if not name:
        raise Fehler("Bitte einen Namen eingeben.")
    art = daten.get("art") if daten.get("art") in term.ART_NAMEN else term.ART_SONSTIGES
    preis = cent_aus_text(daten.get("preis"))
    if preis is None:
        raise Fehler("Bitte einen gültigen Preis eingeben, zum Beispiel 24,90.")
    vorlauf = str(daten.get("vorlauf_tage", "")).strip()
    if vorlauf and not (vorlauf.isdigit() and int(vorlauf) <= 60):
        raise Fehler("Der Vorlauf muss eine ganze Zahl von Tagen sein.")
    for feld in ("sichtbar_von", "sichtbar_bis"):
        if str(daten.get(feld, "")).strip() and not term.als_tag(daten.get(feld)):
            raise Fehler("Datum bitte als JJJJ-MM-TT eingeben.")
    try:
        min_menge = max(1, int(daten.get("min_menge") or 1))
        max_menge = max(min_menge, min(500, int(daten.get("max_menge") or MAX_MENGE_STANDARD)))
    except ValueError:
        raise Fehler("Mengen müssen ganze Zahlen sein.")
    bild_url = str(daten.get("bild_url", "")).strip()
    if bild_url and not re.fullmatch(r"https://(www\.)?opapeters\.de/[^\s\"'<>]{1,300}", bild_url):
        raise Fehler("Die Bildadresse muss mit https://www.opapeters.de/ oder https://opapeters.de/ beginnen (Bild aus der Mediathek der Webseite).")
    groesse = str(daten.get("geraet_groesse", "")).strip()[:20]
    if art == term.ART_VITRINE and not groesse:
        raise Fehler("Für eine Eisvitrine bitte die Gerätegröße angeben (zum Beispiel 4).")
    werte = {
        "art": art, "name": name, "beschreibung": str(daten.get("beschreibung", "")).strip()[:4000],
        "preis_cent": preis, "einheit": str(daten.get("einheit", "")).strip()[:30],
        "sichtbar": 1 if daten.get("sichtbar") else 0,
        "sichtbar_von": str(daten.get("sichtbar_von", "")).strip(), "sichtbar_bis": str(daten.get("sichtbar_bis", "")).strip(),
        "vorlauf_tage": int(vorlauf) if vorlauf else None,
        "standorte": standorte_aus_form(daten.get("standorte")),
        "abholzeiten": str(daten.get("abholzeiten", "")).strip()[:200],
        "hinweis": str(daten.get("hinweis", "")).strip()[:600],
        "reihenfolge": int(daten.get("reihenfolge") or 100) if str(daten.get("reihenfolge") or "100").lstrip("-").isdigit() else 100,
        "bild_url": bild_url, "geraet_groesse": groesse, "min_menge": min_menge, "max_menge": max_menge,
        "geaendert": jetzt().isoformat(sep=" "),
    }
    artikel = str(daten.get("artikel_id", "")).strip()
    werte["artikel_id"] = int(artikel) if artikel.isdigit() else None
    werte.update(sr.produktfelder(daten, jetzt().date(), produkt_laden(con, uid, produkt_id=produkt_id) if produkt_id else None))
    with dbk.transaktion(con):
        if werte.get("wp_id") and con.execute("SELECT 1 FROM shop_produkte WHERE unternehmen_id=? AND wp_id=? AND id!=?", (uid, werte["wp_id"], produkt_id or 0)).fetchone():
            raise Fehler("Diese WordPress-Produktnummer ist schon mit einem anderen Produkt verknüpft.")
        if produkt_id is None:
            basis = slug_aus(daten.get("slug") or name)
            slug, n = basis, 2
            while con.execute("SELECT 1 FROM shop_produkte WHERE unternehmen_id=? AND slug=?", (uid, slug)).fetchone():
                slug, n = f"{basis}-{n}", n + 1
            spalten = ", ".join(["unternehmen_id", "slug"] + list(werte))
            cur = con.execute(f"INSERT INTO shop_produkte ({spalten}) VALUES ({','.join('?' * (len(werte) + 2))})",
                              [uid, slug] + list(werte.values()))
            produkt_id = cur.lastrowid
        else:
            if not con.execute("SELECT 1 FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt_id, uid)).fetchone():
                raise Fehler("Dieses Produkt gibt es nicht.")
            con.execute("UPDATE shop_produkte SET " + ", ".join(f"{k}=?" for k in werte) + " WHERE id=? AND unternehmen_id=?",
                        list(werte.values()) + [produkt_id, uid])
        if "optionen_text" in daten:
            optionen_ersetzen(con, produkt_id, optionen_parsen(daten.get("optionen_text")))
    cache_leeren()
    return produkt_id


def optionen_parsen(text):
    """Text -> Gruppen. Format:  [Größe] wahl pflicht   /   Klein 16 cm | 0   (Zeile je Option).

    Gruppenzeile: ``[Titel]`` danach ``wahl`` oder ``mehrfach`` und ``pflicht`` oder ``optional``.
    Optionszeile: ``Name | Aufpreis`` (Aufpreis in Euro, leer = 0), danach freiwillig ``| 8-12 Personen``, ``| 24 Stück``, ``| Woo 123``.
    """
    gruppen = []
    for zeile in str(text or "").splitlines():
        zeile = zeile.strip()
        if not zeile:
            continue
        m = re.match(r"^\[(.+?)\]\s*(.*)$", zeile)
        if m:
            rest = m.group(2).lower().split()
            gruppen.append({"titel": m.group(1).strip()[:60], "typ": "mehrfach" if "mehrfach" in rest else "wahl",
                            "pflicht": "optional" not in rest, "optionen": []})
            continue
        if not gruppen:
            raise Fehler("Die erste Zeile muss eine Gruppe in eckigen Klammern sein, zum Beispiel [Größe] wahl pflicht.")
        name, preis, *zusatz = zeile.split("|") if "|" in zeile else (zeile, "")
        aufpreis = cent_aus_text(preis) if preis.strip() else 0
        if aufpreis is None:
            raise Fehler(f"Aufpreis in der Zeile „{zeile}“ ist keine gültige Zahl.")
        gruppen[-1]["optionen"].append({"name": name.strip()[:80], "aufpreis_cent": aufpreis, **sr.optionszusatz_lesen(zusatz, zeile)})
    for g in gruppen:
        if not g["optionen"]:
            raise Fehler(f"Die Gruppe „{g['titel']}“ hat keine Optionen.")
    return gruppen


def optionen_als_text(p):
    zeilen = []
    for g in p["gruppen"]:
        zeilen.append(f"[{g['titel']}] {g['typ']} {'pflicht' if g['pflicht'] else 'optional'}")
        for o in g["optionen"]:
            zeilen.append(f"{o['name']} | {o['aufpreis_cent'] / 100:.2f}".replace(".", ",") + sr.optionszusatz_text(o))
    return "\n".join(zeilen)


def optionen_ersetzen(con, produkt_id, gruppen):
    """Ersetzt Gruppen und Optionen. Bereits gespeicherte Bestellungen tragen ihre eigene Kopie der Daten."""
    for g in con.execute("SELECT id FROM shop_gruppen WHERE produkt_id=?", (produkt_id,)).fetchall():
        con.execute("DELETE FROM shop_optionen WHERE gruppe_id=?", (g["id"],))
    con.execute("DELETE FROM shop_gruppen WHERE produkt_id=?", (produkt_id,))
    for i, g in enumerate(gruppen):
        gid = con.execute("INSERT INTO shop_gruppen (produkt_id, titel, typ, pflicht, reihenfolge) VALUES (?,?,?,?,?)",
                          (produkt_id, g["titel"], g["typ"], 1 if g["pflicht"] else 0, i)).lastrowid
        for j, o in enumerate(g["optionen"]):
            con.execute("INSERT INTO shop_optionen (gruppe_id, name, aufpreis_cent, reihenfolge, personen_von, personen_bis, stueck, wp_id) VALUES (?,?,?,?,?,?,?,?)",
                        (gid, o["name"], o["aufpreis_cent"], j, o.get("personen_von"), o.get("personen_bis"), o.get("stueck"), o.get("wp_id")))


def produkt_loeschen(con, uid, produkt_id):
    """Entfernt ein Produkt aus dem Shop. Gespeicherte Bestellungen bleiben unverändert (sie enthalten eine Kopie)."""
    with dbk.transaktion(con):
        if not con.execute("SELECT 1 FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt_id, uid)).fetchone():
            raise Fehler("Dieses Produkt gibt es nicht.")
        optionen_ersetzen(con, produkt_id, [])
        con.execute("DELETE FROM shop_rabatte WHERE produkt_id=? AND unternehmen_id=?", (produkt_id, uid))
        con.execute("DELETE FROM shop_tagesregeln WHERE produkt_id=? AND unternehmen_id=?", (produkt_id, uid))
        con.execute("DELETE FROM shop_aktion_produkte WHERE produkt_id=?", (produkt_id,))
        con.execute("DELETE FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt_id, uid))
    cache_leeren()


def produkt_sichtbar(con, uid, produkt_id, an):
    """Schaltet nur den Haken „im Shop sichtbar“ um. Saison, Preis und alle anderen Angaben bleiben."""
    with dbk.transaktion(con):
        if con.execute("UPDATE shop_produkte SET sichtbar=?, geaendert=? WHERE id=? AND unternehmen_id=?", (1 if an else 0, jetzt().isoformat(sep=" "), produkt_id, uid)).rowcount != 1:
            raise Fehler("Dieses Produkt gibt es nicht.")
    cache_leeren()


def rabatt_speichern(con, uid, daten):
    produkt = str(daten.get("produkt_id", "")).strip()
    if produkt and not con.execute("SELECT 1 FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt, uid)).fetchone():
        raise Fehler("Dieses Produkt gibt es nicht.")
    try:
        ab = max(1, int(daten.get("ab_menge") or 1))
        prozent = float(str(daten.get("prozent") or "0").replace(",", "."))
    except ValueError:
        raise Fehler("Menge und Prozent müssen Zahlen sein.")
    cent = cent_aus_text(daten.get("cent_je_stueck")) if str(daten.get("cent_je_stueck", "")).strip() else 0
    if cent is None or not (0 <= prozent <= 100) or (prozent == 0 and not cent):
        raise Fehler("Bitte entweder Prozent (0–100) oder einen Betrag je Stück angeben.")
    for feld in ("von", "bis"):
        if str(daten.get(feld, "")).strip() and not term.als_tag(daten.get(feld)):
            raise Fehler("Datum bitte als JJJJ-MM-TT eingeben.")
    art = "aktion" if str(daten.get("art")) == "aktion" else "staffel"
    with dbk.transaktion(con):
        con.execute("INSERT INTO shop_rabatte (unternehmen_id, produkt_id, bezeichnung, art, ab_menge, prozent, cent_je_stueck, von, bis, aktiv) "
                    "VALUES (?,?,?,?,?,?,?,?,?,1)",
                    (uid, int(produkt) if produkt else None, str(daten.get("bezeichnung", "")).strip()[:80], art, ab, prozent,
                     cent, str(daten.get("von", "")).strip(), str(daten.get("bis", "")).strip()))
    cache_leeren()


def rabatt_loeschen(con, uid, rabatt_id):
    with dbk.transaktion(con):
        con.execute("DELETE FROM shop_rabatte WHERE id=? AND unternehmen_id=?", (rabatt_id, uid))
    cache_leeren()


def sperrtage_setzen(con, uid, tage, art="", grund=""):
    """Einzeltag, Mehrfachauswahl und Zeitraum benutzen dieselbe Tabelle und Prüfung."""
    art = sperrtyp(art)
    if not isinstance(tage, (tuple, list)) or not tage or len(tage) > 730:
        raise Fehler("Bitte 1 bis 730 Tage auswählen.")
    daten = sorted({sperrdatum(t).isoformat() for t in tage})
    with dbk.transaktion(con):
        cursor = con.executemany("INSERT OR IGNORE INTO shop_sperrtage (unternehmen_id,datum,art,grund) VALUES (?,?,?,?)", [(uid,d,art,str(grund)[:120]) for d in daten])
        anzahl = cursor.rowcount
    cache_leeren()
    return anzahl


def sperrtag_setzen(con, uid, datum, art="", grund=""):
    return sperrtage_setzen(con, uid, [datum], art, grund)


def sperrtag_loeschen(con, uid, sperr_id):
    with dbk.transaktion(con):
        con.execute("DELETE FROM shop_sperrtage WHERE id=? AND unternehmen_id=?", (sperr_id, uid))
    cache_leeren()


# ---------------------------------------------------------------- Bilder

def bild_speichern(con, uid, produkt_id, rohdaten):
    """Speichert ein Produktbild in zwei Größen mit unverändertem Seitenverhältnis (WebP)."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise Fehler("Bilder hochladen geht erst, wenn auf dem Server das Zusatzprogramm Pillow installiert ist (braucht Freigabe). "
                     "Bis dahin kann bei „Bildadresse“ ein Bild aus der Mediathek von opapeters.de eingetragen werden.")
    if not rohdaten or len(rohdaten) > 12 * 1024 * 1024:
        raise Fehler("Das Bild ist leer oder größer als 12 MB.")
    try:
        bild = Image.open(io.BytesIO(rohdaten))
        bild.verify()
        bild = Image.open(io.BytesIO(rohdaten))
        format_ = bild.format
        bild = ImageOps.exif_transpose(bild)
    except Exception:
        raise Fehler("Diese Datei ist kein lesbares Bild (erlaubt: JPG, PNG, WebP).")
    if format_ not in ("JPEG", "PNG", "WEBP"):
        raise Fehler("Erlaubt sind JPG, PNG und WebP.")
    if bild.width * bild.height > 50_000_000:
        raise Fehler("Das Bild hat zu viele Pixel.")
    if bild.mode in ("RGBA", "LA", "P"):
        flaeche = Image.new("RGB", bild.size, (255, 255, 255))
        flaeche.paste(bild.convert("RGBA"), mask=bild.convert("RGBA").split()[-1])
        bild = flaeche
    else:
        bild = bild.convert("RGB")
    marke = hashlib.sha256(rohdaten).hexdigest()[:12]
    basis = f"p{produkt_id}-{marke}"
    ordner = os.path.join(UPLOAD_ORDNER, "shop")
    os.makedirs(ordner, exist_ok=True)
    for breite in BILD_BREITEN:
        kopie = bild.copy()
        if kopie.width > breite:
            kopie = kopie.resize((breite, max(1, round(kopie.height * breite / kopie.width))), Image.LANCZOS)
        kopie.save(os.path.join(ordner, f"{basis}-{breite}.webp"), "WEBP", quality=82, method=4)
    kleinste = min(bild.width, BILD_BREITEN[-1])
    hoehe = max(1, round(bild.height * kleinste / bild.width))
    with dbk.transaktion(con):
        if not con.execute("SELECT 1 FROM shop_produkte WHERE id=? AND unternehmen_id=?", (produkt_id, uid)).fetchone():
            raise Fehler("Dieses Produkt gibt es nicht.")
        con.execute("UPDATE shop_produkte SET bild=?, bild_breite=?, bild_hoehe=? WHERE id=? AND unternehmen_id=?",
                    (basis, kleinste, hoehe, produkt_id, uid))
    cache_leeren()
    return basis


def bild_pfad(name):
    """Sicherer Pfad zu einer ausgelieferten Bilddatei oder None."""
    if not re.fullmatch(r"p\d+-[0-9a-f]{12}-(480|960)\.webp", str(name or "")):
        return None
    pfad = os.path.join(UPLOAD_ORDNER, "shop", name)
    return pfad if os.path.isfile(pfad) else None


# ---------------------------------------------------------------- Geräte und Reservierungen

def geraet_anlegen(con, uid, name, groesse):
    name, groesse = str(name or "").strip()[:60], str(groesse or "").strip()[:20]
    if not name or not groesse:
        raise Fehler("Bitte Name und Größe des Geräts angeben.")
    with dbk.transaktion(con):
        con.execute("INSERT INTO shop_geraete (unternehmen_id, name, groesse, aktiv) VALUES (?,?,?,1)", (uid, name, groesse))


def geraet_aktiv(con, uid, geraet_id, aktiv):
    with dbk.transaktion(con):
        con.execute("UPDATE shop_geraete SET aktiv=? WHERE id=? AND unternehmen_id=?", (1 if aktiv else 0, geraet_id, uid))


def geraete_liste(con, uid):
    return [dict(z) for z in con.execute("SELECT * FROM shop_geraete WHERE unternehmen_id=? ORDER BY groesse, name", (uid,))]


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def freie_geraete(con, uid, groesse, beginn, ende, ausser_bestellung=None):
    """Liste freier Gerät-IDs dieser Größe für den Zeitraum (inklusive Pufferzeit)."""
    puffer = timedelta(minutes=term.PUFFER_MINUTEN)
    ende_p, beginn_m = _iso(ende + puffer), _iso(beginn - puffer)
    frei = []
    for g in con.execute("SELECT id FROM shop_geraete WHERE unternehmen_id=? AND groesse=? AND aktiv=1 ORDER BY id", (uid, groesse)):
        beleg = con.execute(
            "SELECT 1 FROM shop_reservierungen WHERE geraet_id=? AND unternehmen_id=? AND status IN ('reserviert','blockiert') "
            "AND beginn < ? AND ende > ? AND (? IS NULL OR bestellung_id IS NULL OR bestellung_id != ?) LIMIT 1",
            (g["id"], uid, ende_p, beginn_m, ausser_bestellung, ausser_bestellung)).fetchone()
        if not beleg:
            frei.append(g["id"])
    return frei


def geraet_blockieren(con, uid, geraet_id, von_tag, bis_tag, notiz=""):
    """Sperrt ein Gerät von Abholung (12:00) am ersten bis Rückgabe (11:00) nach dem letzten Tag, zum Beispiel für Buchungen außerhalb des Shops."""
    von, bis = term.als_tag(von_tag), term.als_tag(bis_tag)
    if not von or not bis or bis < von:
        raise Fehler("Bitte einen gültigen Zeitraum angeben.")
    beginn, ende = term.mietzeitraum(von, (bis - von).days + 1)
    with dbk.transaktion(con):
        if not con.execute("SELECT 1 FROM shop_geraete WHERE id=? AND unternehmen_id=?", (geraet_id, uid)).fetchone():
            raise Fehler("Dieses Gerät gibt es nicht.")
        con.execute("INSERT INTO shop_reservierungen (unternehmen_id, geraet_id, bestellung_id, beginn, ende, status, notiz) VALUES (?,?,?,?,?,'blockiert',?)",
                    (uid, geraet_id, None, _iso(beginn), _iso(ende), str(notiz)[:120]))


def blockade_loeschen(con, uid, reservierung_id):
    with dbk.transaktion(con):
        con.execute("DELETE FROM shop_reservierungen WHERE id=? AND unternehmen_id=? AND status='blockiert'", (reservierung_id, uid))


# ---------------------------------------------------------------- Positionen prüfen und Preise rechnen

def _position_lesen(roh):
    if not isinstance(roh, dict):
        raise Fehler("Eine Position im Warenkorb ist ungültig.")
    try:
        pid = int(roh.get("p"))
        menge = int(roh.get("m"))
        miettage = int(roh.get("t") or 0)
        optionen = sorted({int(o) for o in (roh.get("o") or [])})
        aktion_id = int(roh.get("a") or 0)
    except (TypeError, ValueError):
        raise Fehler("Eine Position im Warenkorb ist ungültig.")
    return pid, menge, optionen, miettage, aktion_id


def _beste_ermaessigung(rabatte, p, menge, brutto, heute):
    """Der günstigste für die Kundschaft passende Rabatt (kein Stapeln). -> (cent, Bezeichnung)."""
    bester = (0, "")
    for r in rabatte:
        if not r["aktiv"] or r["zaehlweise"] == "gruppe" or (r["produkt_id"] not in (None, p["id"])) or menge < r["ab_menge"]:
            continue
        von, bis = term.als_tag(r["von"]), term.als_tag(r["bis"])
        if (von and heute < von) or (bis and heute > bis):
            continue
        cent = min(brutto, round(brutto * r["prozent"] / 100) + r["cent_je_stueck"] * menge)
        if cent > bester[0]:
            text = r["bezeichnung"] or (f"{r['prozent']:g} % Rabatt" if r["prozent"] else f"{euro(r['cent_je_stueck'])} Rabatt je Stück")
            bester = (cent, text)
    return bester


def _anreiz(rabatte, p, menge, einzel_cent, heute):
    """Hinweis, wenn mehr Menge einen Preisvorteil bringt, sonst ''."""
    aktuell = 0
    kandidaten = []
    for r in rabatte:
        if not r["aktiv"] or r["zaehlweise"] == "gruppe" or r["art"] != "staffel" or r["produkt_id"] not in (None, p["id"]):
            continue
        von, bis = term.als_tag(r["von"]), term.als_tag(r["bis"])
        if (von and heute < von) or (bis and heute > bis):
            continue
        wert = round(einzel_cent * r["ab_menge"] * r["prozent"] / 100) + r["cent_je_stueck"] * r["ab_menge"]
        if r["ab_menge"] <= menge:
            aktuell = max(aktuell, r["prozent"])
        elif r["ab_menge"] <= p["max_menge"]:
            kandidaten.append(r)
    if not kandidaten:
        return ""
    r = min(kandidaten, key=lambda x: x["ab_menge"])
    if r["prozent"] and r["prozent"] > aktuell:
        return f"Noch {r['ab_menge'] - menge} dazu und du sparst {r['prozent']:g} %."
    if r["cent_je_stueck"]:
        return f"Noch {r['ab_menge'] - menge} dazu und du sparst {euro(r['cent_je_stueck'])} je Stück."
    return ""


def zeitpunkt(heute, zeit=None):
    """Der genaue Zeitpunkt zu einem Rechentag: jetzt, wenn es um heute geht, sonst (Vorschau, Tests) der Tagesbeginn."""
    if zeit is not None:
        return zeit
    jetzt_ = jetzt()
    return jetzt_ if heute == jetzt_.date() else datetime(heute.year, heute.month, heute.day)


def preis_berechnen(con, uid, positionen, heute=None, zeit=None):
    """Prüft den Warenkorb und rechnet verbindlich. Wirft ``Fehler`` mit lesbarem Text.

    -> {"zeilen": [...], "brutto_cent", "rabatt_cent", "summe_cent", "vitrinen": [...], "arten": set}
    """
    heute = term.als_tag(heute) or jetzt().date()
    if not isinstance(positionen, list) or not positionen:
        raise Fehler("Der Warenkorb ist leer.")
    if len(positionen) > MAX_POSITIONEN:
        raise Fehler("Der Warenkorb enthält zu viele Positionen.")
    cfg = einstellungen(con, uid)
    zusatz = zusatztag_cent(cfg)
    rabatte = rabatte_laden(con, uid)
    zeilen, arten, vitrinen = [], set(), []
    for roh in positionen:
        pid, menge, optionen, miettage, aktion_id = _position_lesen(roh)
        p = produkt_laden(con, uid, produkt_id=pid)
        if not p or not ist_sichtbar(p, heute):
            raise Fehler("Ein Produkt im Warenkorb ist nicht mehr verfügbar.", "produkt")
        if not (p["min_menge"] <= menge <= p["max_menge"]):
            raise Fehler(f"„{p['name']}“: Die Menge muss zwischen {p['min_menge']} und {p['max_menge']} liegen.")
        gewaehlt, aufpreis = [], 0
        gueltig = {o["id"]: (g, o) for g in p["gruppen"] for o in g["optionen"]}
        for oid in optionen:
            if oid not in gueltig:
                raise Fehler(f"„{p['name']}“: Eine gewählte Option gibt es nicht (mehr).", "option")
        for g in p["gruppen"]:
            treffer = [o for o in g["optionen"] if o["id"] in optionen]
            if g["typ"] == "wahl" and len(treffer) > 1:
                raise Fehler(f"„{p['name']}“: Bei „{g['titel']}“ ist nur eine Auswahl möglich.")
            if g["pflicht"] and not treffer:
                raise Fehler(f"„{p['name']}“: Bitte „{g['titel']}“ auswählen.", "pflicht")
            for o in treffer:
                gewaehlt.append({"gruppe": g["titel"], "name": o["name"], "aufpreis_cent": o["aufpreis_cent"], "stueck": o["stueck"]})
                aufpreis += o["aufpreis_cent"]
        grund = p["preis_cent"] + aufpreis
        if p["art"] == term.ART_VITRINE:
            if miettage not in term.MIETTAGE_ERLAUBT:
                raise Fehler(f"„{p['name']}“: Bitte 1, 2 oder 3 Miettage wählen.", "miettage")
            einzel = term.mietpreis_cent(grund, miettage, zusatz)
        else:
            miettage = 0
            einzel = grund
        brutto = einzel * menge
        rabatt, rabatt_text = _beste_ermaessigung(rabatte, p, menge, brutto, heute)
        zeile = {
            "produkt_id": p["id"], "name": p["name"], "art": p["art"], "menge": menge, "optionen": gewaehlt,
            "option_ids": optionen, "miettage": miettage, "einzel_cent": einzel, "brutto_cent": brutto,
            "rabatt_cent": rabatt, "rabatt_text": rabatt_text, "summe_cent": brutto - rabatt,
            "anreiz": _anreiz(rabatte, p, menge, einzel, heute), "vorlauf_tage": term.vorlauf_tage(p["art"], p["vorlauf_tage"], vorlauf_je_art(cfg)),
            "standorte": p["standorte"], "geraet_groesse": p["geraet_groesse"], "slug": p["slug"],
            "vorlauf_eigen": p["vorlauf_tage"], "stueck_je": sr.stueck_je_einheit(p, gewaehlt),
            "aktion": sr.aktion_fuer_position(con, uid, aktion_id, p["id"], zeitpunkt(heute, zeit)) if aktion_id else None,
        }
        for o in gewaehlt:
            del o["stueck"]
        zeilen.append(zeile)
        arten.add(p["art"])
        if p["art"] == term.ART_VITRINE:
            vitrinen.append(zeile)
    sr.gruppenrabatte(rabatte, zeilen, heute)
    brutto_summe, rabatt_summe = sum(z["brutto_cent"] for z in zeilen), sum(z["rabatt_cent"] for z in zeilen)
    return {"zeilen": zeilen, "brutto_cent": brutto_summe, "rabatt_cent": rabatt_summe,
            "summe_cent": brutto_summe - rabatt_summe, "vitrinen": vitrinen, "arten": arten}


# ---------------------------------------------------------------- Abholzeiten

import re as _re
_ZEIT = _re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def zeiten_parsen(text):
    """'10:00, 11:30' -> ['10:00', '11:30'] (sortiert, ohne Doppelte). Ungültiges -> Fehler."""
    ergebnis = []
    for teil in _re.split(r"[,;\s]+", str(text or "").strip()):
        if not teil:
            continue
        if len(teil) == 4 and teil[1] == ":":
            teil = "0" + teil
        if not _ZEIT.match(teil):
            raise Fehler(f"„{teil}“ ist keine Uhrzeit. Bitte so eintragen: 10:00, 10:30, 11:00")
        ergebnis.append(teil)
    if not ergebnis:
        raise Fehler("Bitte mindestens eine Uhrzeit eintragen.")
    return sorted(set(ergebnis))


def abholzeit_speichern(con, uid, standort, art, produkt_id, wochentage, zeiten_text):
    """Eine Regel: für Standort (leer = alle), Produktart (leer = alle), Produkt (leer = alle), Wochentage (leer = alle) gelten diese Zeiten."""
    zeiten = zeiten_parsen(zeiten_text)
    art = str(art or "").strip()
    if art and art not in term.ART_NAMEN:
        raise Fehler("Unbekannte Produktart.")
    tage = sorted({int(t) for t in re.split(r"[,\s]+", str(wochentage or "")) if t.strip().isdigit() and 0 <= int(t) <= 6})
    pid = int(produkt_id) if str(produkt_id or "").isdigit() else None
    with dbk.transaktion(con):
        if pid is not None and not con.execute("SELECT 1 FROM shop_produkte WHERE id=? AND unternehmen_id=?", (pid, uid)).fetchone():
            raise Fehler("Dieses Produkt gibt es nicht.")
        con.execute("INSERT INTO shop_abholzeiten (unternehmen_id, standort, art, produkt_id, wochentage, zeiten) VALUES (?,?,?,?,?,?)",
                    (uid, str(standort or "").strip()[:80], art, pid, ",".join(map(str, tage)), ",".join(zeiten)))
    cache_leeren()


def abholzeit_loeschen(con, uid, regel_id):
    with dbk.transaktion(con):
        con.execute("DELETE FROM shop_abholzeiten WHERE id=? AND unternehmen_id=?", (regel_id, uid))
    cache_leeren()


def zeitregeln(con, uid):
    return [dict(z) for z in con.execute("SELECT * FROM shop_abholzeiten WHERE unternehmen_id=? ORDER BY id", (uid,))]


def abholzeiten_fuer(regeln, berechnung, standort, wochentag):
    """Zeiten, aus denen die Kundin wählen darf. -> None (keine Vorgabe), [] (Widerspruch) oder ['10:00', ...].

    Je Produkt gilt die genaueste passende Regel (Produkt vor Art vor allgemein, Standort vor allgemein); mehrere Regeln gleicher
    Genauigkeit ergänzen sich. Bei mehreren Produkten gilt nur, was für alle gilt. Vitrinen: immer 12:00.
    """
    if berechnung["vitrinen"]:
        return [f"{term.ABHOL_STUNDE:02d}:00"]
    gesamt = None
    for z in berechnung["zeilen"]:
        treffer = []
        for r in regeln:
            if r["standort"] and r["standort"] != standort:
                continue
            if r["art"] and r["art"] != z["art"]:
                continue
            if r["produkt_id"] is not None and r["produkt_id"] != z["produkt_id"]:
                continue
            if r["wochentage"] and str(wochentag) not in r["wochentage"].split(","):
                continue
            treffer.append(((r["produkt_id"] is not None) * 4 + (r["art"] != "") * 2 + (r["standort"] != "") * 1, r))
        if not treffer:
            continue
        beste = max(t[0] for t in treffer)
        zeiten = set()
        for punkte, r in treffer:
            if punkte == beste:
                zeiten |= set(r["zeiten"].split(","))
        gesamt = zeiten if gesamt is None else gesamt & zeiten
    return None if gesamt is None else sorted(gesamt)


# ---------------------------------------------------------------- Termine

def _bedarf_je_groesse(vitrinen):
    """Je Gerätegröße eine Liste mit den Miettagen **jedes einzelnen Geräts**, längste zuerst.

    Zwei Vitrinen derselben Größe mit 1 und 3 Miettagen ergeben ``[3, 1]``: das erste Gerät wird 3 Tage, das zweite nur
    1 Tag reserviert. Früher galt die längste Dauer für alle Geräte einer Größe und blockierte Geräte unnötig lange.
    """
    bedarf = {}
    for z in vitrinen:
        bedarf.setdefault(z["geraet_groesse"], []).extend([z["miettage"]] * z["menge"])
    return {g: sorted(t, reverse=True) for g, t in bedarf.items()}


def geraete_zuteilen(con, uid, abholtag, tage_liste, groesse, ausser_bestellung=None):
    """Weist jedem gewünschten Gerät ein freies Gerät der Größe zu. -> [(Gerät-ID, Beginn, Ende)] oder None.

    Die längste Dauer zuerst: wer für die längste Dauer frei ist, ist auch für jede kürzere frei.
    """
    benutzt, plan, frei_je_dauer = set(), [], {}
    for tage in tage_liste:
        beginn, ende = term.mietzeitraum(abholtag, tage)
        if tage not in frei_je_dauer:
            frei_je_dauer[tage] = freie_geraete(con, uid, groesse, beginn, ende, ausser_bestellung)
        kandidaten = [g for g in frei_je_dauer[tage] if g not in benutzt]
        if not kandidaten:
            return None
        benutzt.add(kandidaten[0])
        plan.append((kandidaten[0], beginn, ende))
    return plan


def standorte_gemeinsam(zeilen, alle_standorte):
    """Abholorte für den Warenkorb: immer der feste Abholort. Nur ohne diesen Standort gilt, was an den Produkten steht (leer = alle)."""
    namen = [s["name"] for s in alle_standorte]
    if KB is not None and KB.ABHOLORT in namen:
        return [KB.ABHOLORT]
    erlaubt = set(namen)
    for z in zeilen:
        if z["standorte"]:
            erlaubt &= set(z["standorte"])
    return [n for n in namen if n in erlaubt]


def tag_pruefen(con, uid, berechnung, tag, heute, cfg=None, sperren=None, alle_geraete=True, ausnahmen=None, zeit=None, tagesregeln=None, belegt=None):
    """-> (frei, Grund, Alternativen). Prüft Vorlauf, Annahmeschluss, Produktionstage, Sperrtage, Tagesmengen und Geräte für einen Abholtag."""
    cfg = cfg or einstellungen(con, uid)
    prod = produktionstage(cfg)
    tag = term.als_tag(tag)
    maximal = heute + timedelta(days=int(cfg.get("max_tage_voraus") or 180))
    if tag > maximal:
        return False, "Dieser Tag liegt zu weit in der Zukunft.", []
    zeit = zeitpunkt(heute, zeit)
    regeln = sr.regeln_laden(con, uid) if tagesregeln is None else tagesregeln
    vorlauf = vorlauf_je_art(cfg)
    for z in berechnung["zeilen"]:
        gesperrt = sperren[z["art"]] if sperren is not None else sperrtage(con, uid, z["art"])
        frei, zusatz = ausnahmen[z["art"]] if ausnahmen is not None else produktionsausnahmen(con, uid, z["art"])
        ok, grund = sr.tag_erlaubt(regeln, z, tag, zeit, prod, gesperrt, frei, zusatz, vorlauf.get(z["art"]))
        if not ok:
            return False, grund, []
    if any(r["typ"] == "menge" for r in regeln):
        ok, grund = sr.menge_frei(regeln, berechnung["zeilen"], tag, sr.online_belegung(con, uid, tag, tag) if belegt is None else belegt)
        if not ok:
            return False, grund, []
    if berechnung["vitrinen"]:
        gesperrt_rueck = sperren[term.ART_VITRINE] if sperren is not None else sperrtage(con, uid, term.ART_VITRINE)
        for groesse, tage_liste in _bedarf_je_groesse(berechnung["vitrinen"]).items():
            if any(term.rueckgabetag(tag, t) in gesperrt_rueck for t in set(tage_liste)):
                return False, "An diesem Tag wäre die Rückgabe nicht möglich.", []
            if geraete_zuteilen(con, uid, tag, tage_liste, groesse) is None:
                return False, "Diese Vitrine ist an dem Tag ausgebucht.", _alternativen(con, uid, groesse, tage_liste, tag)
    return True, "", []


def _alternativen(con, uid, groesse, tage_liste, abholtag):
    """Andere Vitrinengrößen, die mit denselben Mietdauern wirklich frei sind (nur sichtbare Produkte)."""
    ergebnis = []
    for p in con.execute("SELECT id, name, slug, geraet_groesse FROM shop_produkte WHERE unternehmen_id=? AND art='vitrine' AND sichtbar=1 AND geraet_groesse!=?",
                         (uid, groesse)):
        if geraete_zuteilen(con, uid, abholtag, tage_liste, p["geraet_groesse"]) is not None:
            ergebnis.append({"produkt_id": p["id"], "name": p["name"], "slug": p["slug"]})
    return ergebnis


def abholtage_liste(con, uid, positionen, heute, monat_erster, alle_standorte=None):
    """Tage eines Monats mit Verfügbarkeit für den Warenkorb. Prüft auch die Positionen (Fehler -> Fehler)."""
    berechnung = preis_berechnen(con, uid, positionen, heute)
    cfg = einstellungen(con, uid)
    sperren = {art: sperrtage(con, uid, art) for art, _ in term.ARTEN}
    ausnahmen = {art: produktionsausnahmen(con, uid, art) for art, _ in term.ARTEN}
    regeln = zeitregeln(con, uid)
    tagesregeln = sr.regeln_laden(con, uid)
    gemeinsame = standorte_gemeinsam(berechnung["zeilen"], alle_standorte or [])
    zeiten_je_standort = {st: {str(w): abholzeiten_fuer(regeln, berechnung, st, w) for w in range(7)} for st in gemeinsame}

    def _zeit_ok(datum):
        if not gemeinsame:
            return True
        return any(zeiten_je_standort[st][str(datum.weekday())] != [] for st in gemeinsame)
    tag = term.als_tag(monat_erster).replace(day=1)
    folgemonat = (tag.replace(day=28) + timedelta(days=4)).replace(day=1)
    ende = max(folgemonat, heute + timedelta(days=int(cfg.get("max_tage_voraus") or 180) + 1))
    belegt = sr.online_belegung(con, uid, heute, ende) if any(r["typ"] == "menge" for r in tagesregeln) else {}
    tage, aktuell = [], tag
    while aktuell < folgemonat:
        if aktuell <= heute:
            frei, grund, alt = False, "", []
        else:
            frei, grund, alt = tag_pruefen(con, uid, berechnung, aktuell, heute, cfg, sperren, ausnahmen=ausnahmen, tagesregeln=tagesregeln, belegt=belegt)
            if frei and not _zeit_ok(aktuell):
                frei, grund = False, "Für diese Auswahl gibt es an diesem Wochentag keine gemeinsame Abholzeit."
        tage.append({"datum": aktuell.isoformat(), "frei": frei, "grund": grund, "alternativen": alt})
        aktuell += timedelta(days=1)
    fruehester = None
    suche = heute + timedelta(days=1)
    for _ in range(int(cfg.get("max_tage_voraus") or 180)):
        if tag_pruefen(con, uid, berechnung, suche, heute, cfg, sperren, ausnahmen=ausnahmen, tagesregeln=tagesregeln, belegt=belegt)[0] and _zeit_ok(suche):
            fruehester = suche.isoformat()
            break
        suche += timedelta(days=1)
    return {"monat": tag.isoformat(), "tage": tage, "fruehester": fruehester,
            "standorte": gemeinsame, "zeiten": zeiten_je_standort}


# ---------------------------------------------------------------- Schutz vor Missbrauch

def ip_marke(ip):
    return hmac.new((GEHEIMNIS or "shop").encode(), str(ip or "?").encode(), hashlib.sha256).hexdigest()[:20]


def rate_pruefen(con, art, schluessel, zaehlen=True):
    """True, wenn noch im Limit. Zählt den Aufruf mit."""
    anzahl, fenster = LIMITS[art]
    jetzt_s = time.time()
    con.execute("DELETE FROM shop_ereignisse WHERE zeit < ?", (jetzt_s - 86400,)) if secrets.randbelow(50) == 0 else None
    n = con.execute("SELECT COUNT(*) FROM shop_ereignisse WHERE art=? AND schluessel=? AND zeit>?", (art, schluessel, jetzt_s - fenster)).fetchone()[0]
    if n >= anzahl:
        return False
    if zaehlen:
        con.execute("INSERT INTO shop_ereignisse (art, schluessel, zeit) VALUES (?,?,?)", (art, schluessel, jetzt_s))
        con.commit()
    return True


def formular_marke():
    """Signierte Marke mit Ausgabezeit und Schwierigkeit. -> (Marke, Bits)."""
    nutzlast = f"{int(time.time())}.{secrets.token_hex(8)}.{POW_BITS}"
    signatur = hmac.new(GEHEIMNIS.encode(), nutzlast.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{nutzlast}.{signatur}", POW_BITS


def _fuehrende_nullbits(digest):
    zahl = int.from_bytes(digest, "big")
    return len(digest) * 8 - zahl.bit_length()


def marke_pruefen(con, marke, loesung, jetzt_s=None):
    """Prüft Signatur, Alter, Rechenaufgabe und einmalige Verwendung. Wirft ``Fehler``."""
    jetzt_s = jetzt_s or time.time()
    teile = str(marke or "").split(".")
    if len(teile) != 4 or not teile[0].isdigit() or not teile[2].isdigit():
        raise Fehler("Die Sicherheitsprüfung ist abgelaufen. Bitte die Seite neu laden.", "marke")
    nutzlast = ".".join(teile[:3])
    erwartet = hmac.new(GEHEIMNIS.encode(), nutzlast.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(erwartet, teile[3]):
        raise Fehler("Die Sicherheitsprüfung ist ungültig. Bitte die Seite neu laden.", "marke")
    alter = jetzt_s - int(teile[0])
    if alter < MIN_FORMULAR_ALTER:
        raise Fehler("Das ging etwas zu schnell. Bitte einen Moment warten und noch einmal senden.", "zu_schnell")
    if alter > MAX_FORMULAR_ALTER:
        raise Fehler("Die Sicherheitsprüfung ist abgelaufen. Bitte die Seite neu laden.", "marke")
    bits = int(teile[2])
    if not re.fullmatch(r"\d{1,9}", str(loesung or "")):
        raise Fehler("Die Sicherheitsprüfung fehlt. Bitte die Seite neu laden.", "marke")
    if _fuehrende_nullbits(hashlib.sha256(f"{marke}:{loesung}".encode()).digest()) < bits:
        raise Fehler("Die Sicherheitsprüfung ist nicht bestanden.", "marke")
    if con.execute("SELECT 1 FROM shop_ereignisse WHERE art='marke' AND schluessel=?", (teile[1],)).fetchone():
        raise Fehler("Diese Bestellung wurde schon abgeschickt.", "marke")
    return teile[1]


# ---------------------------------------------------------------- Bestellung

_MAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,200}\.[^@\s.]{2,}$")


def _kundentext(wert, maximal=KUNDENTEXT_MAX):
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(wert or "")).strip()
    return text[:maximal]


def _bestellnummer(con):
    for _ in range(20):
        nr = "OPS-" + jetzt().strftime("%y%m%d") + "-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(4))
        if not con.execute("SELECT 1 FROM shop_bestellungen WHERE bestellnummer=?", (nr,)).fetchone():
            return nr
    raise Fehler("Bestellnummer konnte nicht vergeben werden. Bitte noch einmal versuchen.", "intern")


def _bestellung_antwort(z, wiederholt):
    d = json.loads(z["daten"] or "{}")
    return {"ok": True, "bestellnummer": z["bestellnummer"], "wiederholt": wiederholt, "summe_cent": z["summe_cent"],
            "abholdatum": z["abholdatum"], "abholzeit": z["abholzeit"], "standort": z["standort"], "rueckgabe": d.get("rueckgabe", ""),
            "zahlart": z["zahlart"], "zeilen": d.get("zeilen", [])}


def bestellen(uid, daten, alle_standorte, ip, heute_zeit=None):
    """Nimmt eine Bestellung an. Alles Wichtige steht danach in ``shop_bestellungen`` (auch wenn die Weitergabe scheitert).

    Reihenfolge: Idempotenz (gleiche Vorgangsnummer -> gleiche Antwort) -> Schutzprüfungen -> Prüfung und Preis auf dem
    Server -> Gerätezuteilung und Speichern in einer Transaktion -> Weitergabe an die Kundenbestellungen.
    """
    if not isinstance(daten, dict):
        raise Fehler("Ungültige Daten.")
    zeit = heute_zeit or jetzt()
    heute = zeit.date()
    vorgang = str(daten.get("vorgang_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", vorgang):
        raise Fehler("Die Bestellung ist unvollständig. Bitte die Seite neu laden.", "vorgang")
    con = _db()
    try:
        vorhanden = con.execute("SELECT * FROM shop_bestellungen WHERE vorgang_id=? AND unternehmen_id=?", (vorgang, uid)).fetchone()
        if vorhanden:        # Wiederholung (Doppelklick, schlechte Verbindung): dieselbe Antwort, keine zweite Bestellung
            try:
                _nachuebertragen_eine(con, vorhanden["id"])
            except Exception as exc:
                print("Onlineshop: Übergabe:", exc)
            return _bestellung_antwort(con.execute("SELECT * FROM shop_bestellungen WHERE id=?", (vorhanden["id"],)).fetchone(), True)

        # Köder-Feld: echte Menschen sehen es nicht. Die Antwort sieht nach Erfolg aus, es wird aber nichts gespeichert.
        if str(daten.get("website", "")).strip():
            return {"ok": True, "bestellnummer": "OPS-" + secrets.token_hex(3).upper(), "wiederholt": False, "verworfen": True,
                    "summe_cent": 0, "abholdatum": "", "standort": "", "rueckgabe": "", "zahlart": "", "zeilen": []}

        if not rate_pruefen(con, "versuch_ip", ip_marke(ip)):
            raise Fehler("Zu viele Versuche. Bitte in ein paar Minuten noch einmal probieren.", "limit")
        if not rate_pruefen(con, "bestellung_gesamt", "alle", zaehlen=False):
            raise Fehler("Im Moment gehen sehr viele Bestellungen ein. Bitte versuche es in einigen Minuten noch einmal.", "limit")
        ipm = ip_marke(ip)
        if not rate_pruefen(con, "bestellung_ip", ipm, zaehlen=False):
            raise Fehler("Von diesem Anschluss kamen zu viele Bestellungen. Bitte später noch einmal versuchen.", "limit")

        name = _kundentext(daten.get("name"), 120)
        mail = _kundentext(daten.get("email"), 200).lower()
        telefon = _kundentext(daten.get("telefon"), 40)
        anmerkung = _kundentext(daten.get("anmerkung"), 500)
        if len(name) < 2:
            raise Fehler("Bitte den Namen eingeben.", "name")
        if not _MAIL.match(mail):
            raise Fehler("Bitte eine gültige E-Mail-Adresse eingeben.", "email")
        if len(re.sub(r"\D", "", telefon)) < 5:
            raise Fehler("Bitte eine Telefonnummer für Rückfragen angeben.", "telefon")
        cfg = einstellungen(con, uid)
        if cfg.get("datenschutz_text") and not daten.get("datenschutz"):
            raise Fehler("Bitte den Datenschutzhinweis bestätigen.", "datenschutz")
        if not rate_pruefen(con, "bestellung_mail", hashlib.sha256(mail.encode()).hexdigest()[:20], zaehlen=False):
            raise Fehler("Mit dieser E-Mail-Adresse kamen zu viele Bestellungen. Bitte später noch einmal versuchen.", "limit")
        marke_nr = marke_pruefen(con, daten.get("marke"), daten.get("loesung"))

        with dbk.transaktion(con):
            # nochmals unter der Schreibsperre: eine parallele Anfrage mit derselben Vorgangsnummer
            vorhanden = con.execute("SELECT * FROM shop_bestellungen WHERE vorgang_id=?", (vorgang,)).fetchone()
            if vorhanden:
                antwort = _bestellung_antwort(vorhanden, True)
                bestell_id = None
            else:
                berechnung = preis_berechnen(con, uid, daten.get("positionen"), heute, zeit)
                abholtag = term.als_tag(daten.get("abholdatum"))
                if not abholtag:
                    raise Fehler("Bitte einen Abholtag wählen.", "datum")
                frei, grund, alternativen = tag_pruefen(con, uid, berechnung, abholtag, heute, cfg, zeit=zeit)
                if not frei:
                    raise Fehler(grund or "Dieser Abholtag ist nicht möglich.", "datum", alternativen)
                erlaubte = standorte_gemeinsam(berechnung["zeilen"], alle_standorte)
                standort = _kundentext(daten.get("standort"), 80)
                if not erlaubte:
                    raise Fehler("Für diese Kombination gibt es keinen gemeinsamen Abholort. Bitte getrennt bestellen.", "standort")
                if berechnung["vitrinen"]:
                    standort = erlaubte[0] if len(erlaubte) == 1 else cfg.get("vitrine_standort") or erlaubte[0]
                standort = standort or (erlaubte[0] if len(erlaubte) == 1 else "")
                if standort not in erlaubte:
                    raise Fehler("Bitte einen Abholort wählen.", "standort")
                abholzeit = ""
                zeiten = abholzeiten_fuer(zeitregeln(con, uid), berechnung, standort, abholtag.weekday())
                if zeiten == []:
                    raise Fehler("Für diese Auswahl gibt es an dem Tag keine gemeinsame Abholzeit.", "zeit")
                if zeiten is not None:
                    abholzeit = _kundentext(daten.get("abholzeit"), 5)
                    if berechnung["vitrinen"]:
                        abholzeit = zeiten[0]
                    elif abholzeit not in zeiten:
                        raise Fehler("Bitte eine Abholzeit wählen.", "zeit")
                nummer = _bestellnummer(con)
                rueckgabe = ""
                zuteilung = []
                for groesse, tage_liste in _bedarf_je_groesse(berechnung["vitrinen"]).items():
                    plan = geraete_zuteilen(con, uid, abholtag, tage_liste, groesse)
                    if plan is None:      # kann nur passieren, wenn sich zwischen Prüfung und Zuteilung etwas geändert hat
                        raise Fehler("Diese Vitrine wurde soeben vergeben.", "ausgebucht", _alternativen(con, uid, groesse, tage_liste, abholtag))
                    zuteilung.append((groesse, plan))
                    for _gid, _b, ende in plan:
                        rueckgabe = max(rueckgabe, ende.strftime("%Y-%m-%d %H:%M"))
                quelle = "reservierung" if berechnung["vitrinen"] else ("eistonne" if berechnung["arten"] == {term.ART_TONNE} else "webshop")
                geraete_text = []
                snapshot = {
                    "zeilen": [{k: z[k] for k in ("produkt_id", "name", "art", "menge", "optionen", "miettage", "einzel_cent", "brutto_cent",
                                                  "rabatt_cent", "rabatt_text", "summe_cent", "stueck_je")} for z in berechnung["zeilen"]],
                    "brutto_cent": berechnung["brutto_cent"], "rabatt_cent": berechnung["rabatt_cent"],
                    "anmerkung": anmerkung, "rueckgabe": rueckgabe, "geraete": geraete_text,
                }
                bestell_id = con.execute(
                    "INSERT INTO shop_bestellungen (unternehmen_id, vorgang_id, bestellnummer, erstellt_am, kunde_name, kunde_email, kunde_telefon, "
                    "abholdatum, standort, summe_cent, rabatt_cent, zahlart, quelle, daten, uebergabe, ip_hash, abholzeit, original) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'offen',?,?,?)",
                    (uid, vorgang, nummer, zeit.isoformat(sep=" "), name, mail, telefon, abholtag.isoformat(), standort,
                     berechnung["summe_cent"], berechnung["rabatt_cent"], ZAHLART, quelle, json.dumps(snapshot, ensure_ascii=False), ipm,
                     abholzeit, json.dumps({"name": name, "email": mail, "telefon": telefon, "anmerkung": anmerkung, "positionen": daten.get("positionen"),
                                            "abholdatum": abholtag.isoformat(), "abholzeit": abholzeit, "standort": standort,
                                            "datenschutz_bestaetigt": bool(daten.get("datenschutz")), "eingegangen": zeit.isoformat(sep=" ")},
                                           ensure_ascii=False)[:20000])).lastrowid
                for groesse, plan in zuteilung:
                    for gid, beginn, ende in plan:
                        gname = con.execute("SELECT name FROM shop_geraete WHERE id=?", (gid,)).fetchone()["name"]
                        con.execute("INSERT INTO shop_reservierungen (unternehmen_id, geraet_id, bestellung_id, beginn, ende, status) VALUES (?,?,?,?,?,'reserviert')",
                                    (uid, gid, bestell_id, _iso(beginn), _iso(ende)))
                        geraete_text.append({"geraet": gname, "groesse": groesse, "abholung": _iso(beginn), "rueckgabe": _iso(ende)})
                con.execute("UPDATE shop_bestellungen SET daten=? WHERE id=?", (json.dumps(snapshot, ensure_ascii=False), bestell_id))
                con.execute("INSERT INTO shop_ereignisse (art, schluessel, zeit) VALUES ('marke', ?, ?)", (marke_nr, time.time()))
                for art_, schl_ in (("bestellung_ip", ipm), ("bestellung_mail", hashlib.sha256(mail.encode()).hexdigest()[:20]), ("bestellung_gesamt", "alle")):
                    con.execute("INSERT INTO shop_ereignisse (art, schluessel, zeit) VALUES (?,?,?)", (art_, schl_, time.time()))
                antwort = None
        if bestell_id is None and antwort is not None:
            return antwort
        try:        # Die Bestellung ist verbindlich gespeichert. Eine Störung bei der internen Übergabe betrifft nur uns, nicht die Kundin.
            _nachuebertragen_eine(con, bestell_id)
        except Exception as exc:
            print("Onlineshop: Übergabe:", exc)
        return _bestellung_antwort(con.execute("SELECT * FROM shop_bestellungen WHERE id=?", (bestell_id,)).fetchone(), False)
    finally:
        con.close()


# ---------------------------------------------------------------- Übergabe an die Kundenbestellungen

def _kb_daten(z):
    d = json.loads(z["daten"] or "{}")
    posten = []
    for zeile in d.get("zeilen", []):
        teile = [f"{o['gruppe']}: {o['name']}" for o in zeile.get("optionen", [])]
        if zeile.get("miettage"):
            teile.append(f"{zeile['miettage']} Miettag(e)")
        hinweis = []
        if zeile.get("rabatt_cent"):
            hinweis.append(f"{zeile.get('rabatt_text') or 'Rabatt'}: −{euro(zeile['rabatt_cent'])}")
        posten.append({"produkt": zeile["name"], "produktart": zeile.get("art", ""), "shop_produkt_id": zeile.get("produkt_id"), "stueck_je": zeile.get("stueck_je"), "variante": " · ".join(teile), "menge": zeile["menge"],
                       "einzelpreis": zeile["einzel_cent"] / 100, "gesamtpreis": zeile["summe_cent"] / 100,
                       "hinweis": "; ".join(hinweis)})
    notiz = [d.get("anmerkung", "")] if d.get("anmerkung") else []
    for g in d.get("geraete", []):
        notiz.append(f"Gerät {g['geraet']} ({g['groesse']}): Abholung {g['abholung'].replace('T', ' ')}, Rückgabe {g['rueckgabe'].replace('T', ' ')}")
    return {
        "quelle": z["quelle"], "fremd_id": z["bestellnummer"], "bestellnummer": z["bestellnummer"], "bestellt_am": z["erstellt_am"],
        "kunde_name": z["kunde_name"], "kunde_email": z["kunde_email"], "kunde_telefon": z["kunde_telefon"],
        "abholdatum": z["abholdatum"], "abholzeit": z["abholzeit"] or ("12:00" if z["quelle"] == "reservierung" else ""),
        "summe": z["summe_cent"] / 100, "waehrung": "EUR", "zahlart": z["zahlart"], "zahlstatus": "offen (Zahlung bei Abholung)",
        "kundennotiz": "\n".join(notiz), "posten": posten, "standort": z["standort"], "rueckgabe": d.get("rueckgabe", ""),
        "rabatt_gesamt": z["rabatt_cent"] / 100, "geraete": d.get("geraete", []), "herkunft": "onlineshop-zentrale",
        "unternehmen_id": z["unternehmen_id"], "zahlstatus_art": "offen",
    }


# Wartezeit bis zum nächsten automatischen Versuch (Minuten), je Fehlversuch. Danach alle 3 Stunden, ohne Ende.
WIEDERHOLUNG_MINUTEN = (1, 2, 5, 10, 30, 60, 120)
WIEDERHOLUNG_DANACH = 180
EINGRIFF_AB_VERSUCH = 8          # ab hier hebt die Verwaltung die Störung deutlich hervor

UEBERGABE_TEXTE = {
    "uebergeben": "Übergeben",
    "offen": "Wartet auf Übertragung",
    "fehler": "Übertragung gestört – wird automatisch wiederholt",
    "eingriff": "Übertragung gestört – bitte prüfen",
}


def uebergabe_status(z):
    """-> (Schlüssel, Text) für die Anzeige. Die Bestellung selbst ist in jedem Fall gespeichert."""
    if z["uebergabe"] == "uebergeben":
        return "uebergeben", UEBERGABE_TEXTE["uebergeben"]
    if z["uebergabe"] == "fehler" and (z["uebergabe_versuche"] or 0) >= EINGRIFF_AB_VERSUCH:
        return "eingriff", UEBERGABE_TEXTE["eingriff"]
    return z["uebergabe"], UEBERGABE_TEXTE.get(z["uebergabe"], z["uebergabe"])


def _naechster_versuch(versuche):
    minuten = WIEDERHOLUNG_MINUTEN[versuche - 1] if 0 < versuche <= len(WIEDERHOLUNG_MINUTEN) else WIEDERHOLUNG_DANACH
    return (jetzt() + timedelta(minutes=minuten)).strftime("%Y-%m-%d %H:%M:%S")


def _nachuebertragen_eine(con, bestell_id):
    """Gibt eine Bestellung an die Kundenbestellungen weiter. Ein Fehler wird gemerkt, die Bestellung geht nie verloren.

    Die Weitergabe ist wiederholbar und sicher gegen Doppelungen: Gibt es in den Kundenbestellungen schon einen Auftrag mit
    dieser Bestellnummer, wird er **nicht** noch einmal überschrieben (er könnte inzwischen genehmigt geändert worden sein),
    sondern nur als übergeben vermerkt.
    """
    z = con.execute("SELECT * FROM shop_bestellungen WHERE id=?", (bestell_id,)).fetchone()
    if not z or z["uebergabe"] == "uebergeben":
        return True
    kb_id = None
    try:
        vorhanden = KB.finde(z["quelle"], z["bestellnummer"]) if hasattr(KB, "finde") else None
        if vorhanden:
            kb_id = vorhanden
        else:
            ok, meldung, kb_id = KB.aufnehmen(_kb_daten(z))
            if not ok:
                raise RuntimeError(meldung)
        status, fehler = "uebergeben", ""
    except Exception as exc:        # bewusst breit: jede Störung wird nur vermerkt
        status, fehler, kb_id = "fehler", str(exc)[:300], None
    versuche = (z["uebergabe_versuche"] or 0) + 1
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE shop_bestellungen SET uebergabe=?, uebergabe_fehler=?, uebergabe_versuche=?, kb_id=COALESCE(?, kb_id), "
                        "uebergabe_zuletzt=?, uebergabe_naechster=? WHERE id=? AND uebergabe!='uebergeben'",
                        (status, fehler, versuche, kb_id, jetzt().strftime("%Y-%m-%d %H:%M:%S"),
                         "" if status == "uebergeben" else _naechster_versuch(versuche), bestell_id))
    except Exception as exc:        # zum Beispiel gesperrte Datenbank: der nächste Versuch holt es nach
        print("Onlineshop: Übergabestatus konnte nicht gespeichert werden:", exc)
        return False
    return status == "uebergeben"


def nachuebertragen(uid=None, nur_faellige=False):
    """Versucht noch nicht übergebene Bestellungen erneut. -> (erfolgreich, weiterhin offen).

    ``nur_faellige``: nur solche, deren Wartezeit abgelaufen ist (für die automatische Wiederholung).
    """
    con = _db()
    try:
        bedingung, par = "uebergabe!='uebergeben'", []
        if uid:
            bedingung += " AND unternehmen_id=?"
            par.append(uid)
        if nur_faellige:
            bedingung += " AND (uebergabe_naechster='' OR uebergabe_naechster<=?)"
            par.append(jetzt().strftime("%Y-%m-%d %H:%M:%S"))
        ids = [z["id"] for z in con.execute(f"SELECT id FROM shop_bestellungen WHERE {bedingung} ORDER BY id", par)]
        ok = sum(1 for i in ids if _nachuebertragen_eine(con, i))
        return ok, len(ids) - ok
    finally:
        con.close()


def offene_uebertragungen(uid=None):
    """Alle noch nicht übergebenen Bestellungen für das Verwaltungs-Dashboard (bleiben sichtbar, bis sie übergeben sind)."""
    con = _db()
    try:
        zeilen = con.execute("SELECT id, bestellnummer, erstellt_am, kunde_name, uebergabe, uebergabe_versuche, uebergabe_fehler, uebergabe_naechster, unternehmen_id "
                             "FROM shop_bestellungen WHERE uebergabe!='uebergeben'" + (" AND unternehmen_id=?" if uid else "") + " ORDER BY id", (uid,) if uid else ()).fetchall()
        ergebnis = []
        for z in zeilen:
            d = dict(z)
            d["status"], d["status_text"] = uebergabe_status(z)
            ergebnis.append(d)
        return ergebnis
    finally:
        con.close()


_wiederholer = {"thread": None, "stop": False}


def wiederholer_starten(sekunden=30):
    """Startet die automatische Wiederholung im Hintergrund (ein einziger Hilfsfaden, harmlos mehrfach aufrufbar)."""
    import threading
    if _wiederholer["thread"] and _wiederholer["thread"].is_alive():
        return
    _wiederholer["stop"] = False

    def lauf():
        while not _wiederholer["stop"]:
            time.sleep(sekunden)
            try:
                nachuebertragen(nur_faellige=True)
            except Exception as exc:    # der Hilfsfaden darf nie sterben
                print("Onlineshop: automatische Wiederholung:", exc)
    t = threading.Thread(target=lauf, name="shop-wiederholer", daemon=True)
    _wiederholer["thread"] = t
    t.start()


def bestellungen_liste(con, uid, grenze=100):
    return [dict(z) for z in con.execute("SELECT id, bestellnummer, erstellt_am, kunde_name, abholdatum, standort, summe_cent, uebergabe, uebergabe_fehler, "
                                         "uebergabe_versuche, uebergabe_zuletzt, uebergabe_naechster, abholzeit, quelle FROM shop_bestellungen WHERE unternehmen_id=? ORDER BY id DESC LIMIT ?", (uid, grenze))]


def bestellung_stornieren_geraete(con, uid, bestell_id):
    """Gibt die Geräte einer Bestellung wieder frei (zum Beispiel nach Stornierung durch die Verwaltung)."""
    with dbk.transaktion(con):
        con.execute("UPDATE shop_reservierungen SET status='storniert' WHERE bestellung_id=? AND unternehmen_id=? AND status='reserviert'", (bestell_id, uid))


def geraete_freigeben(bestellnummer):
    """Gibt alle Geräte einer Shop-Bestellung frei (Stornierung oder Löschung des Auftrags). -> Anzahl freigegebener Geräte."""
    con = _db()
    try:
        z = con.execute("SELECT id, unternehmen_id FROM shop_bestellungen WHERE bestellnummer=?", (bestellnummer,)).fetchone()
        if not z:
            return 0
        n = con.execute("SELECT COUNT(*) FROM shop_reservierungen WHERE bestellung_id=? AND status='reserviert'", (z["id"],)).fetchone()[0]
        bestellung_stornieren_geraete(con, z["unternehmen_id"], z["id"])
        return n
    finally:
        con.close()


def geraete_wieder_reservieren(bestellnummer):
    """Macht eine Stornierung rückgängig. Nur wenn die Geräte in der Zwischenzeit nicht vergeben wurden -> (ok, Meldung)."""
    con = _db()
    try:
        z = con.execute("SELECT id, unternehmen_id FROM shop_bestellungen WHERE bestellnummer=?", (bestellnummer,)).fetchone()
        if not z:
            return True, ""
        with dbk.transaktion(con):
            zeilen = con.execute("SELECT r.id, r.geraet_id, r.beginn, r.ende, g.groesse FROM shop_reservierungen r JOIN shop_geraete g ON g.id=r.geraet_id "
                                 "WHERE r.bestellung_id=? AND r.status='storniert'", (z["id"],)).fetchall()
            for r in zeilen:
                b, e = datetime.strptime(r["beginn"], "%Y-%m-%dT%H:%M"), datetime.strptime(r["ende"], "%Y-%m-%dT%H:%M")
                if r["geraet_id"] not in freie_geraete(con, z["unternehmen_id"], r["groesse"], b, e):
                    raise Fehler("Das Gerät wurde in der Zwischenzeit anderweitig vergeben. Die Stornierung kann nicht zurückgenommen werden.", "ausgebucht")
                con.execute("UPDATE shop_reservierungen SET status='reserviert' WHERE id=?", (r["id"],))
        return True, ""
    except Fehler as f:
        return False, str(f)
    finally:
        con.close()


def reservierung_umbuchen(bestellnummer, neuer_abholtag, neue_tage=None):
    """Ändert Abholtag und/oder Miettage einer Shop-Bestellung. Prüft die Verfügbarkeit **neu** (die eigenen Geräte zählen dabei als frei).

    ``neue_tage``: Miettage je Gerät in der Reihenfolge der bisherigen Geräte (mit gleicher Größe), oder ``None`` für unverändert.
    -> (ok, Meldung, Rückgabe). Bei Misserfolg bleibt alles beim Alten.
    """
    con = _db()
    try:
        z = con.execute("SELECT * FROM shop_bestellungen WHERE bestellnummer=?", (bestellnummer,)).fetchone()
        if not z:
            return False, "Zu dieser Bestellung gibt es keine Geräte.", ""
        tag = term.als_tag(neuer_abholtag)
        if not tag:
            return False, "Bitte ein gültiges Datum angeben.", ""
        with dbk.transaktion(con):
            res = con.execute("SELECT r.id, r.geraet_id, r.beginn, r.ende, g.groesse FROM shop_reservierungen r JOIN shop_geraete g ON g.id=r.geraet_id "
                              "WHERE r.bestellung_id=? AND r.status='reserviert' ORDER BY r.id", (z["id"],)).fetchall()
            if not res:
                return False, "Zu dieser Bestellung sind keine Geräte reserviert.", ""
            dauern = []
            for i, r in enumerate(res):
                alt_tage = (datetime.strptime(r["ende"], "%Y-%m-%dT%H:%M").date() - datetime.strptime(r["beginn"], "%Y-%m-%dT%H:%M").date()).days
                t = int(neue_tage[i]) if neue_tage and i < len(neue_tage) else alt_tage
                if t not in term.MIETTAGE_ERLAUBT:
                    return False, "Es sind 1, 2 oder 3 Miettage möglich.", ""
                dauern.append(t)
            sperren = sperrtage(con, z["unternehmen_id"], term.ART_VITRINE)
            if any(term.rueckgabetag(tag, t) in sperren or tag in sperren for t in dauern):
                return False, "An diesem Tag ist Abholung oder Rückgabe gesperrt.", ""
            # Belegung ohne die eigenen Reservierungen prüfen; je Größe wieder die längste Dauer zuerst
            neu_plan, rueck = [], ""
            for groesse in sorted({r["groesse"] for r in res}):
                liste = sorted([dauern[i] for i, r in enumerate(res) if r["groesse"] == groesse], reverse=True)
                plan = geraete_zuteilen(con, z["unternehmen_id"], tag, liste, groesse, ausser_bestellung=z["id"])
                if plan is None:
                    return False, "Zu diesem Termin ist nicht genug Gerät frei.", ""
                neu_plan.extend(plan)
            con.execute("UPDATE shop_reservierungen SET status='storniert' WHERE bestellung_id=? AND status='reserviert'", (z["id"],))
            for gid, b, e in neu_plan:
                con.execute("INSERT INTO shop_reservierungen (unternehmen_id, geraet_id, bestellung_id, beginn, ende, status) VALUES (?,?,?,?,?,'reserviert')",
                            (z["unternehmen_id"], gid, z["id"], _iso(b), _iso(e)))
                rueck = max(rueck, e.strftime("%Y-%m-%d %H:%M"))
            con.execute("UPDATE shop_bestellungen SET abholdatum=? WHERE id=?", (tag.isoformat(), z["id"]))
        return True, "", rueck
    except Fehler as f:
        return False, str(f), ""
    finally:
        con.close()


# ---------------------------------------------------------------- Öffentliche Sicht

def oeffentlich(p, heute, cfg):
    """Nur, was Kundschaft sehen darf. Keine Artikelnummer, keine internen Felder."""
    return {
        "id": p["id"], "slug": p["slug"], "art": p["art"], "name": p["name"], "beschreibung": p["beschreibung"],
        "preis_cent": p["preis_cent"], "einheit": p["einheit"], "hinweis": p["hinweis"], "abholzeiten": p["abholzeiten"],
        "bild": p["bild"], "bild_url": p["bild_url"], "bild_breite": p["bild_breite"], "bild_hoehe": p["bild_hoehe"],
        "min_menge": p["min_menge"], "max_menge": p["max_menge"], "standorte": p["standorte"],
        "vorlauf_tage": term.vorlauf_tage(p["art"], p["vorlauf_tage"], vorlauf_je_art(cfg)),
        "zusatztag_cent": zusatztag_cent(cfg) if p["art"] == term.ART_VITRINE else 0,
        "gruppen": [{**g, "optionen": [{k: o[k] for k in ("id", "name", "aufpreis_cent", "personen_von", "personen_bis")} for o in g["optionen"]]} for g in p["gruppen"]],
        "personen_von": p["personen_von"], "personen_bis": p["personen_bis"], "bild_alt": p["bild_alt"], "lebensmittel": sr.allergenangaben(p),
    }


def katalog(uid, heute=None):
    """Öffentlicher Katalog, kurz zwischengespeichert (die Verwaltung leert den Zwischenspeicher bei jeder Änderung)."""
    heute = term.als_tag(heute) or jetzt().date()
    schluessel = ("katalog", uid, heute.isoformat())
    if schluessel in _cache:
        return _cache[schluessel]
    con = _db()
    try:
        cfg = einstellungen(con, uid)
        ergebnis = {
            "produkte": [oeffentlich(p, heute, cfg) for p in produkte_liste(con, uid, nur_sichtbar=True, heute=heute)],
            "rabatte": [{"produkt_id": r["produkt_id"], "ab_menge": r["ab_menge"], "prozent": r["prozent"], "cent_je_stueck": r["cent_je_stueck"],
                         "bezeichnung": r["bezeichnung"]} for r in rabatte_laden(con, uid) if r["aktiv"] and r["art"] == "staffel" and r["zaehlweise"] != "gruppe"],
            "datenschutz_text": cfg["datenschutz_text"], "datenschutz_link": cfg["datenschutz_link"],
            "hinweis_zahlung": cfg["hinweis_zahlung"], "shop_aktiv": cfg["shop_aktiv"] == "1",
        }
    finally:
        con.close()
    _cache[schluessel] = ergebnis
    return ergebnis


import shopregeln as sr  # noqa: E402  (am Ende: shopregeln nutzt dieses Modul)
import erinnerungen as eri  # noqa: E402  (ebenso)
