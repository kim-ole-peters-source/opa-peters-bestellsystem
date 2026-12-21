#!/usr/bin/env python3
"""AP12 – Globale Suche.

Aufbau (keine zweite Datenhaltung):

* Der **Suchindex** (``such_dokumente`` + FTS5-Tabelle ``such_fts`` mit Trigramm-Zerlegung) enthält je Datensatz nur *Suchtext* – er wird aus den
  vorhandenen Tabellen abgeleitet und regelmäßig nachgeführt (neu, geändert, deaktiviert, gelöscht). Die Quelle bleibt die Wahrheit.
* **Rechte werden bei jeder Suche neu geprüft**, nicht im Index: nur Bereiche, für die die Person *alle* nötigen Rechte hat, werden überhaupt
  abgefragt – unberechtigte Bereiche liefern weder Treffer noch Zahlen noch Vorschläge. Das Unternehmen kommt aus der Sitzung, nie aus der Anfrage.
* Jeder Treffer wird **vor der Anzeige live aus der Quelle gelesen**; was inzwischen gelöscht, deaktiviert oder in einem anderen Unternehmen ist,
  fällt weg. Die Anzeige enthält nie Beträge, Löhne, Telefonnummern, E-Mail-Adressen, Einkaufspreise oder Nachrichtentexte.
* Teilbegriffe, Groß-/Kleinschreibung, Umlaute und Ersatzschreibweisen (ä/ae/a), Nummern mit und ohne Trennzeichen und kleine Tippfehler werden gefunden.
"""
import hashlib
import re
import sqlite3
import threading
import time
from datetime import datetime

import datenbank as dbk
import zugriffsstandorte as zs

DB = ""
BH_DB = ""
H = {}
_SPERRE = threading.Lock()
_LAUF = {"gestartet": False, "letzter": 0.0, "laeuft": False, "fehler": ""}
INTERVALL = 20.0
MIN_LAENGE = 2
MAX_LAENGE = 80
MAX_WOERTER = 6
JE_BEREICH_KURZ = 5
JE_BEREICH_SEITE = 30


def falten(text):
    """'Müller GmbH, Nr. 2,5' -> 'muller gmbh nr 25'  (Umlaute und Ersatzschreibweisen werden gleich behandelt)."""
    t = (text or "").lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("é", "e"), ("è", "e"), ("á", "a"), ("à", "a"), ("ç", "c"), ("ñ", "n"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        t = t.replace(alt, neu)
    t = re.sub(r"(\d)[.,](\d)", r"\1\2", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    for a, b in (("ae", "a"), ("oe", "o"), ("ue", "u")):
        t = t.replace(a, b)
    return t


def _datum_de(iso):
    s = str(iso or "")[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[0:4]}" if re.match(r"\d{4}-\d{2}-\d{2}$", s) else ""


def _dazu_datum(*werte):
    """Datum als ISO und als TT.MM.JJJJ findbar machen."""
    return " ".join(w for v in werte for w in (str(v or ""), _datum_de(v)) if w)


def _text(*teile):
    roh = " ".join(str(t) for t in teile if t not in (None, ""))
    f = falten(roh)
    kompakt = f.replace(" ", "")
    return f + (" " + kompakt if kompakt != f and len(kompakt) <= 160 else "")


def levenshtein(a, b, maximum):
    if abs(len(a) - len(b)) > maximum:
        return maximum + 1
    if a == b:
        return 0
    vor = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        akt = [i]
        for j, cb in enumerate(b, 1):
            akt.append(min(vor[j] + 1, akt[j - 1] + 1, vor[j - 1] + (ca != cb)))
        if min(akt) > maximum:
            return maximum + 1
        vor = akt
    return vor[-1]


def _con():
    return dbk.verbinden(DB)


def _bh_con():
    c = sqlite3.connect(BH_DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


# ------------------------------------------------------------------ Bereiche
# Jeder Bereich: Schlüssel, Titel, Gruppe, nötige Rechte, Erzeuger (Suchtext), Anzeige (live)

def _b_kunden(con, uid):
    for z in con.execute("SELECT MAX(id) id, kunde_name, kunde_email, GROUP_CONCAT(DISTINCT kunde_telefon) tel, GROUP_CONCAT(DISTINCT kunde_adresse) adr FROM kb_bestellungen "
                         "WHERE unternehmen_id=? AND kunde_name!='' GROUP BY lower(trim(kunde_name)), lower(trim(kunde_email))", (uid,)):
        yield str(z["id"]), _text(z["kunde_name"], z["kunde_email"], z["tel"], z["adr"])


def _a_kunden(con, uid, ids):
    erg = {}
    for z in con.execute(f"SELECT id, kunde_name, bestellnummer, abholdatum, (SELECT COUNT(*) FROM kb_bestellungen k2 WHERE k2.unternehmen_id=k.unternehmen_id AND lower(trim(k2.kunde_name))=lower(trim(k.kunde_name)) "
                         f"AND lower(trim(k2.kunde_email))=lower(trim(k.kunde_email))) n FROM kb_bestellungen k WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids]):
        erg[str(z["id"])] = (z["kunde_name"], f"{z['n']} Auftrag/Aufträge · zuletzt {z['bestellnummer'] or ''}", f"/admin/kundenbestellung?id={z['id']}")
    return erg


def _b_kundenbestellungen(con, uid):
    for z in con.execute("SELECT id, bestellnummer, fremd_id, kunde_name, kunde_email, kunde_telefon, abholdatum, produktart FROM kb_bestellungen WHERE unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["bestellnummer"], z["fremd_id"], z["kunde_name"], z["kunde_email"], z["kunde_telefon"], _dazu_datum(z["abholdatum"]), z["produktart"])
    for z in con.execute("SELECT id, bestellnummer, kunde_name, kunde_email, kunde_telefon, abholdatum FROM shop_bestellungen WHERE unternehmen_id=? AND uebergabe!='uebergeben'", (uid,)):
        yield "s" + str(z["id"]), _text(z["bestellnummer"], z["kunde_name"], z["kunde_email"], z["kunde_telefon"], _dazu_datum(z["abholdatum"]), "shop")


def _a_kundenbestellungen(con, uid, ids):
    erg = {}
    kb = [i for i in ids if not i.startswith("s")]
    if kb:
        for z in con.execute(f"SELECT id, bestellnummer, kunde_name, abholdatum, status, storniert FROM kb_bestellungen WHERE unternehmen_id=? AND id IN ({','.join('?' * len(kb))})", [uid] + [int(i) for i in kb]):
            erg[str(z["id"])] = (f"{z['bestellnummer'] or 'Auftrag'} · {z['kunde_name'] or ''}", f"Abholung {_datum_de(z['abholdatum'])} · {'storniert' if z['storniert'] else z['status']}", f"/admin/kundenbestellung?id={z['id']}")
    sh = [i[1:] for i in ids if i.startswith("s") and i[1:].isdigit()]
    if sh:
        for z in con.execute(f"SELECT id, bestellnummer, kunde_name, abholdatum FROM shop_bestellungen WHERE unternehmen_id=? AND uebergabe!='uebergeben' AND id IN ({','.join('?' * len(sh))})", [uid] + [int(i) for i in sh]):
            erg["s" + str(z["id"])] = (f"{z['bestellnummer']} · {z['kunde_name'] or ''}", f"Shop-Bestellung, noch nicht übergeben · Abholung {_datum_de(z['abholdatum'])}", "/admin/shop/bestellungen")
    return erg


def _b_intern(con, uid):
    for z in con.execute("SELECT id, order_number, location, ordered_by, note, created_at FROM orders WHERE unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["order_number"], H["standort_name"](z["location"]), z["ordered_by"], _dazu_datum(str(z["created_at"] or "")[:10]))


def _a_intern(con, uid, ids):
    erg = {}
    for z in con.execute(f"SELECT id, order_number, location, ordered_by, created_at, completed_at FROM orders WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids]):
        fertig = bool(z["completed_at"])
        erg[str(z["id"])] = (f"Bestellung {z['order_number'] or z['id']}", f"{H['standort_name'](z['location'])} · {str(z['created_at'] or '')[:10]} · {'erledigt' if fertig else 'offen'}",
                             "/admin/orders?ansicht=erledigt" if fertig else "/admin/orders")
    return erg


def _b_artikel(con, uid):
    bezug = {}
    for h in con.execute("SELECT product_id, haendler, artikelnummer FROM produkt_haendler WHERE unternehmen_id=?", (uid,)):
        bezug.setdefault(h["product_id"], []).extend(x for x in (h["haendler"], h["artikelnummer"]) if x)   # Lieferant und Lieferantennummer (keine Preise)
    for z in con.execute("SELECT id, name, artikelnummer, package_size, category, source FROM products WHERE unternehmen_id=? AND deleted_at IS NULL AND zusammengefuehrt_in IS NULL", (uid,)):
        yield str(z["id"]), _text(z["name"], z["artikelnummer"], z["package_size"], z["category"], z["source"], *bezug.get(z["id"], []))


def _a_artikel(con, uid, ids):
    return {str(z["id"]): (z["name"], " · ".join(x for x in (z["category"], z["package_size"], "inaktiv" if not z["active"] else "") if x), f"/admin/artikel/detail?id={z['id']}")
            for z in con.execute(f"SELECT id, name, category, package_size, active FROM products WHERE unternehmen_id=? AND deleted_at IS NULL AND zusammengefuehrt_in IS NULL AND id IN ({','.join('?' * len(ids))})",
                                 [uid] + [int(i) for i in ids])}


def _b_lieferanten(con, uid):
    for z in con.execute("SELECT id, name, ansprechpartner, telefon, email, kundennummer FROM stamm_lieferanten WHERE unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["name"], z["ansprechpartner"], z["telefon"], z["email"], z["kundennummer"])


def _a_lieferanten(con, uid, ids):
    return {str(z["id"]): (z["name"], "inaktiv" if not z["aktiv"] else (z["ansprechpartner"] or "Lieferant"), f"/admin/lieferanten/detail?id={z['id']}")
            for z in con.execute(f"SELECT id, name, ansprechpartner, aktiv FROM stamm_lieferanten WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_shopprodukte(con, uid):
    for z in con.execute("SELECT id, name, slug, art, beschreibung FROM shop_produkte WHERE unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["name"], z["slug"], z["art"], (z["beschreibung"] or "")[:200])


def _a_shopprodukte(con, uid, ids):
    return {str(z["id"]): (z["name"], f"{z['art']} · {'sichtbar' if z['sichtbar'] else 'ausgeblendet'}", f"/admin/shop/produkt?id={z['id']}")
            for z in con.execute(f"SELECT id, name, art, sichtbar FROM shop_produkte WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_rezepte(con, uid):
    for z in con.execute("SELECT id, name, notiz FROM rezepte WHERE unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["name"])


def _a_rezepte(con, uid, ids):
    return {str(z["id"]): (z["name"], "Rezeptur" + ("" if z["aktiv"] else " · inaktiv"), f"/admin/kalkulation/rezept?id={z['id']}")
            for z in con.execute(f"SELECT id, name, aktiv FROM rezepte WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_produktion(con, uid):
    for z in con.execute("SELECT p.id, p.art, p.typ, p.faellig, p.standort, k.bestellnummer FROM prod_aufgaben p LEFT JOIN kb_bestellungen k ON k.id=p.bestellung_id WHERE p.unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["art"], z["typ"], z["bestellnummer"], H["standort_name"](z["standort"]), _dazu_datum(z["faellig"]))


def _a_produktion(con, uid, ids):
    return {str(z["id"]): (f"{z['art'] or z['typ'] or 'Aufgabe'}{' · ' + z['bestellnummer'] if z['bestellnummer'] else ''}", f"fällig {_datum_de(z['faellig'])} · {z['status']}", f"/admin/produktion/aufgabe?id={z['id']}")
            for z in con.execute(f"SELECT p.id, p.art, p.typ, p.faellig, p.status, k.bestellnummer FROM prod_aufgaben p LEFT JOIN kb_bestellungen k ON k.id=p.bestellung_id "
                                 f"WHERE p.unternehmen_id=? AND p.id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_kalender(con, uid):
    for z in con.execute("SELECT id, bestellnummer, abholdatum, abholzeit, produktart FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND abholdatum!=''", (uid,)):
        yield "a" + str(z["id"]), _text("Abholung Termin", z["bestellnummer"], _dazu_datum(z["abholdatum"]), z["abholzeit"], z["produktart"])


def _a_kalender(con, uid, ids):
    erg = {}
    a = [i[1:] for i in ids if i[0] == "a" and i[1:].isdigit()]
    if a:
        for z in con.execute(f"SELECT id, bestellnummer, abholdatum, abholzeit FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND id IN ({','.join('?' * len(a))})", [uid] + [int(i) for i in a]):
            erg["a" + str(z["id"])] = (f"Abholung {z['bestellnummer'] or ''}", f"{_datum_de(z['abholdatum'])} {z['abholzeit'] or ''}".strip(), f"/admin/kalender?ansicht=tag&datum={z['abholdatum']}")
    return erg


def _b_abwesenheiten(con, uid):
    for z in con.execute("SELECT a.id, a.art, a.von, a.bis, s.vorname, s.nachname FROM pers_abwesenheit a JOIN pers_stamm s ON s.mitarbeiter_id=a.mitarbeiter_id AND s.unternehmen_id=a.unternehmen_id "
                         "WHERE a.unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text("Abwesenheit", z["art"], z["vorname"], z["nachname"], _dazu_datum(z["von"]), _dazu_datum(z["bis"]))


def _a_abwesenheiten(con, uid, ids):
    try:
        import personal as _per
        arten = dict(_per.ABWESENHEITSARTEN)
    except Exception:
        arten = {}
    return {str(z["id"]): (f"{arten.get(z['art'], z['art'])}: {z['vorname']} {z['nachname']}", f"{_datum_de(z['von'])} – {_datum_de(z['bis'])} · {z['status']}", f"/admin/personal/urlaub?person={z['mitarbeiter_id']}")
            for z in con.execute(f"SELECT a.id, a.art, a.von, a.bis, a.status, a.mitarbeiter_id, s.vorname, s.nachname FROM pers_abwesenheit a JOIN pers_stamm s ON s.mitarbeiter_id=a.mitarbeiter_id AND s.unternehmen_id=a.unternehmen_id "
                                 f"WHERE a.unternehmen_id=? AND a.id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_mitarbeiter(con, uid):
    for z in con.execute("SELECT mitarbeiter_id, vorname, nachname, nummer FROM pers_stamm WHERE unternehmen_id=?", (uid,)):
        yield str(z["mitarbeiter_id"]), _text(z["vorname"], z["nachname"], z["nummer"])


def _a_mitarbeiter(con, uid, ids):
    return {str(z["mitarbeiter_id"]): (f"{z['vorname']} {z['nachname']}".strip(), "Mitarbeiter" + (" · ausgetreten" if z["austritt"] else ""), f"/admin/personal/person?id={z['mitarbeiter_id']}")
            for z in con.execute(f"SELECT mitarbeiter_id, vorname, nachname, austritt FROM pers_stamm WHERE unternehmen_id=? AND mitarbeiter_id IN ({','.join('?' * len(ids))})", [uid] + list(ids))}


def _b_zeiten(con, uid):
    for z in con.execute("SELECT id, employee_name, work_date, work_location FROM time_entries WHERE unternehmen_id=? AND freigabe!='storniert'", (uid,)):
        yield str(z["id"]), _text("Arbeitszeit", z["employee_name"], _dazu_datum(z["work_date"]), z["work_location"])


def _a_zeiten(con, uid, ids):
    return {str(z["id"]): (f"Arbeitszeit {z['employee_name'] or ''}", f"{_datum_de(z['work_date'])} · {z['work_location'] or ''} · {'bestätigt' if z['freigabe'] == 'bestaetigt' else 'offen'}", f"/admin/personal/zeit?id={z['id']}")
            for z in con.execute(f"SELECT id, employee_name, work_date, work_location, freigabe FROM time_entries WHERE unternehmen_id=? AND freigabe!='storniert' AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_rechnungen(con, uid):
    for z in con.execute("SELECT id, lieferant_name, rechnungsnummer, rechnungsdatum FROM rg_rechnungen WHERE unternehmen_id=?", (uid,)):
        yield str(z["id"]), _text(z["lieferant_name"], z["rechnungsnummer"], _dazu_datum(z["rechnungsdatum"]))


def _a_rechnungen(con, uid, ids):
    return {str(z["id"]): (f"Rechnung {z['rechnungsnummer'] or z['id']}", f"{z['lieferant_name'] or ''} · {_datum_de(z['rechnungsdatum'])}", f"/admin/rechnungen/ansicht?id={z['id']}")
            for z in con.execute(f"SELECT id, lieferant_name, rechnungsnummer, rechnungsdatum FROM rg_rechnungen WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


def _b_belege(uid):
    bh = _bh_con()
    try:
        for z in bh.execute("SELECT id, lieferant, rechnungsnr, datum, mail_betreff, original_name, art FROM belege WHERE unternehmen_id=?", (uid,)):
            yield str(z["id"]), _text(z["lieferant"], z["rechnungsnr"], z["mail_betreff"], z["original_name"], z["art"], _dazu_datum(z["datum"]))
    finally:
        bh.close()


def _a_belege(uid, ids):
    bh = _bh_con()
    try:
        return {str(z["id"]): (f"Beleg {z['rechnungsnr'] or z['original_name'] or z['id']}", f"{z['lieferant'] or ''} · {_datum_de(z['datum'])}", f"/admin/buchhaltung/belegdetail?id={z['id']}")
                for z in bh.execute(f"SELECT id, lieferant, rechnungsnr, datum, original_name FROM belege WHERE unternehmen_id=? AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}
    finally:
        bh.close()


def _b_mails(con, uid):
    for z in con.execute("SELECT id, absender, empfaenger, betreff, text, datum FROM mail_nachrichten WHERE unternehmen_id=? AND bereich='auftrag'", (uid,)):
        yield str(z["id"]), _text(z["absender"], z["empfaenger"], z["betreff"], (z["text"] or "")[:1500], _dazu_datum(str(z["datum"] or "")[:10]))


def _a_mails(con, uid, ids):
    # Anzeige nur: Betreff und Datum – nie Absender-Adresse oder Text.
    return {str(z["id"]): (z["betreff"] or "(ohne Betreff)", f"E-Mail · {str(z['datum'] or '')[:10]}", f"/admin/auftrag?id={z['bestellung_id']}#mails" if z["bestellung_id"] else f"/admin/auftraege/mails#m{z['id']}")
            for z in con.execute(f"SELECT id, betreff, datum, bestellung_id FROM mail_nachrichten WHERE unternehmen_id=? AND bereich='auftrag' AND id IN ({','.join('?' * len(ids))})", [uid] + [int(i) for i in ids])}


KB, SORT_, PROD, PERS, BUCH = "kundenauftraege.verwalten", "sortiment.verwalten", "produktion.verwalten", "personal", "buchhaltung"
# (Schlüssel, Titel, Gruppe, nötige Rechte, Erzeuger, Anzeige, Quelle ist die Buchhaltungsdatenbank?)
BEREICHE = [
    ("kunden", "Kunden", "Verkauf", (KB,), _b_kunden, _a_kunden, False),
    ("kundenbestellungen", "Kundenbestellungen", "Verkauf", (KB,), _b_kundenbestellungen, _a_kundenbestellungen, False),
    ("intern", "Interne Bestellungen", "Einkauf", ("bestellungen.verwalten",), _b_intern, _a_intern, False),
    ("artikel", "Artikel", "Sortiment", (SORT_,), _b_artikel, _a_artikel, False),
    ("lieferanten", "Lieferanten", "Einkauf", (SORT_,), _b_lieferanten, _a_lieferanten, False),
    ("shopprodukte", "Shop-Produkte", "Sortiment", (SORT_,), _b_shopprodukte, _a_shopprodukte, False),
    ("rezepte", "Rezepturen", "Kalkulation", ("kalkulation.verwalten", "einkaufspreise.sehen"), _b_rezepte, _a_rezepte, False),
    ("produktion", "Produktionsaufgaben", "Produktion", (PROD,), _b_produktion, _a_produktion, False),
    ("kalender", "Kalendertermine", "Produktion", (PROD,), _b_kalender, _a_kalender, False),
    ("abwesenheiten", "Urlaub und Abwesenheiten", "Personal", ("personal.urlaub",), _b_abwesenheiten, _a_abwesenheiten, False),
    ("mitarbeiter", "Mitarbeiter", "Personal", ("personal.stammdaten",), _b_mitarbeiter, _a_mitarbeiter, False),
    ("zeiten", "Arbeitszeiten", "Personal", ("personal.zeiten",), _b_zeiten, _a_zeiten, False),
    ("rechnungen", "Rechnungen", "Buchhaltung", ("buchhaltung.verwalten", "einkaufspreise.sehen"), _b_rechnungen, _a_rechnungen, False),
    ("belege", "Belege", "Buchhaltung", ("buchhaltung.verwalten",), _b_belege, _a_belege, True),
]
BEREICH = {b[0]: b for b in BEREICHE}


def _qs(ids):
    return ",".join("?" * len(ids))


def _ss_kundenbestellungen(con, uid, ids):
    erg = {}
    kb = [int(i) for i in ids if not i.startswith("s") and i.isdigit()]
    if kb:
        for z in con.execute(f"SELECT id, standort FROM kb_bestellungen WHERE unternehmen_id=? AND id IN ({_qs(kb)})", [uid] + kb):
            erg[str(z["id"])] = [z["standort"]]
    sh = [int(i[1:]) for i in ids if i.startswith("s") and i[1:].isdigit()]
    if sh:
        for z in con.execute(f"SELECT id, standort FROM shop_bestellungen WHERE unternehmen_id=? AND id IN ({_qs(sh)})", [uid] + sh):
            erg["s" + str(z["id"])] = [z["standort"]]
    return erg


def _ss_kalender(con, uid, ids):
    a = [int(i[1:]) for i in ids if i[:1] == "a" and i[1:].isdigit()]
    return {"a" + str(z["id"]): [z["standort"]] for z in con.execute(f"SELECT id, standort FROM kb_bestellungen WHERE unternehmen_id=? AND id IN ({_qs(a)})", [uid] + a)} if a else {}


def _ss_mails(con, uid, ids):
    n = [int(i) for i in ids if i.isdigit()]
    return {str(z["id"]): [z["standort"]] for z in con.execute(
        f"SELECT m.id, k.standort FROM mail_nachrichten m LEFT JOIN kb_bestellungen k ON k.id=m.bestellung_id AND k.unternehmen_id=m.unternehmen_id WHERE m.unternehmen_id=? AND m.id IN ({_qs(n)})", [uid] + n)} if n else {}


def _ss_intern(con, uid, ids):
    n = [int(i) for i in ids if i.isdigit()]
    return {str(z["id"]): [z["location"]] for z in con.execute(f"SELECT id, location FROM orders WHERE unternehmen_id=? AND id IN ({_qs(n)})", [uid] + n)} if n else {}


def _ss_produktion(con, uid, ids):
    n = [int(i) for i in ids if i.isdigit()]
    return {str(z["id"]): [z["standort"]] for z in con.execute(f"SELECT id, standort FROM prod_aufgaben WHERE unternehmen_id=? AND id IN ({_qs(n)})", [uid] + n)} if n else {}


def _ss_zeiten(con, uid, ids):
    n = [int(i) for i in ids if i.isdigit()]
    return {str(z["id"]): [z["location_id"]] for z in con.execute(f"SELECT id, location_id FROM time_entries WHERE unternehmen_id=? AND id IN ({_qs(n)})", [uid] + n)} if n else {}


def _ss_mitarbeiter(con, uid, ids):
    erg = {i: [] for i in ids}
    for z in con.execute(f"SELECT mitarbeiter_id, standort_id FROM pers_standorte WHERE mitarbeiter_id IN ({_qs(ids)})", list(ids)):
        erg.setdefault(z["mitarbeiter_id"], []).append(z["standort_id"])
    return erg


def _ss_abwesenheiten(con, uid, ids):
    n = [int(i) for i in ids if i.isdigit()]
    erg = {}
    if n:
        for z in con.execute(f"SELECT a.id, (SELECT GROUP_CONCAT(standort_id) FROM pers_standorte p WHERE p.mitarbeiter_id=a.mitarbeiter_id) s FROM pers_abwesenheit a WHERE a.unternehmen_id=? AND a.id IN ({_qs(n)})", [uid] + n):
            erg[str(z["id"])] = (z["s"] or "").split(",") if z["s"] else []
    return erg


# Datensatzrechte: Bereiche mit Standortbezug und ihre Standortauskunft. Für eingeschränkte Konten (zugriffsstandorte) gilt:
# nur Datensätze eines erlaubten Standorts, Datensätze ohne Standort nie; der Kundenstamm (standortübergreifend) gar nicht.
STANDORT_QUELLE = {"kundenbestellungen": _ss_kundenbestellungen, "kalender": _ss_kalender, "mails": _ss_mails, "intern": _ss_intern,
                   "produktion": _ss_produktion, "zeiten": _ss_zeiten, "mitarbeiter": _ss_mitarbeiter, "abwesenheiten": _ss_abwesenheiten}
OHNE_STANDORTBEZUG_GESPERRT = {"kunden"}


def erlaubte_bereiche(rechte, uid):
    """Nur Bereiche, für die ALLE nötigen Rechte vorliegen (und – bei Belegen – das Unternehmen der Buchhaltung gehört)."""
    erg = []
    for b in BEREICHE:
        if not all(r in rechte for r in b[3]):
            continue
        if b[6] and not H["buchhaltung_erlaubt"](uid):
            continue
        if b[0] in OHNE_STANDORTBEZUG_GESPERRT and zs.erlaubte(rechte) is not None:
            continue
        erg.append(b[0])
    return erg


# ------------------------------------------------------------------ Index

def init(db_pfad, bh_pfad, helfer):
    global DB, BH_DB
    DB, BH_DB = db_pfad, bh_pfad
    H.clear()
    H.update(helfer)
    con = _con()
    try:
        with dbk.transaktion(con):
            con.executescript("""
            CREATE TABLE IF NOT EXISTS such_dokumente (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL, bereich TEXT NOT NULL, obj_id TEXT NOT NULL, hash TEXT NOT NULL,
                UNIQUE (unternehmen_id, bereich, obj_id));
            CREATE TABLE IF NOT EXISTS such_meta (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL DEFAULT '');
            """)
            con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS such_fts USING fts5(text, tokenize='trigram')")
    finally:
        con.close()


def _bereich_aktualisieren(con, uid, b):
    schl, _t, _g, _r, erzeuger, _a, bh = b
    quelle = list(erzeuger(uid)) if bh else list(erzeuger(con, uid))
    neu = {oid: (hashlib.md5(t.encode()).hexdigest(), t) for oid, t in quelle}
    vorhanden = {z["obj_id"]: (z["id"], z["hash"]) for z in con.execute("SELECT id, obj_id, hash FROM such_dokumente WHERE unternehmen_id=? AND bereich=?", (uid, schl))}
    stand = {"neu": 0, "geaendert": 0, "entfernt": 0}
    with dbk.transaktion(con):
        for oid, (zid, h) in vorhanden.items():
            if oid not in neu:
                con.execute("DELETE FROM such_fts WHERE rowid=?", (zid,))
                con.execute("DELETE FROM such_dokumente WHERE id=?", (zid,))
                stand["entfernt"] += 1
        for oid, (h, t) in neu.items():
            if oid in vorhanden:
                zid, alt = vorhanden[oid]
                if alt != h:
                    con.execute("DELETE FROM such_fts WHERE rowid=?", (zid,))
                    con.execute("INSERT INTO such_fts (rowid, text) VALUES (?,?)", (zid, t))
                    con.execute("UPDATE such_dokumente SET hash=? WHERE id=?", (h, zid))
                    stand["geaendert"] += 1
            else:
                cur = con.execute("INSERT INTO such_dokumente (unternehmen_id, bereich, obj_id, hash) VALUES (?,?,?,?)", (uid, schl, oid, h))
                con.execute("INSERT INTO such_fts (rowid, text) VALUES (?,?)", (cur.lastrowid, t))
                stand["neu"] += 1
    return stand


def aktualisieren(uid=None, bereiche=None):
    """Führt den Index nach (neu / geändert / entfernt). Jeder Bereich für sich; ein Fehler in einem Bereich stoppt die anderen nicht."""
    gesamt = {"neu": 0, "geaendert": 0, "entfernt": 0, "fehler": []}
    with _SPERRE, zs.ohne_filter():      # AP13: der Index enthält alles, gefiltert wird erst bei der Anzeige (Standort je Treffer)
        _LAUF["laeuft"] = True
        con = _con()
        try:
            for u in ([uid] if uid else H["unternehmen_liste"]()):
                for b in BEREICHE:
                    if bereiche and b[0] not in bereiche:
                        continue
                    try:
                        with H["unternehmen_setzen"](u):
                            s = _bereich_aktualisieren(con, u, b)
                        for k in ("neu", "geaendert", "entfernt"):
                            gesamt[k] += s[k]
                    except Exception as fehler:
                        gesamt["fehler"].append(f"{b[0]}: {fehler!r}"[:160])
                with dbk.transaktion(con):
                    con.execute("INSERT INTO such_meta (schluessel, wert) VALUES (?,?) ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert", (f"stand:{u}", datetime.now().isoformat(timespec="seconds")))
        finally:
            con.close()
            _LAUF["laeuft"] = False
            _LAUF["letzter"] = time.time()
            _LAUF["fehler"] = "; ".join(gesamt["fehler"])[:300]
    return gesamt


def hat_index(uid):
    con = _con()
    try:
        return bool(con.execute("SELECT 1 FROM such_meta WHERE schluessel=?", (f"stand:{uid}",)).fetchone())
    finally:
        con.close()


def _im_hintergrund():
    if _LAUF["laeuft"] or time.time() - _LAUF["letzter"] < INTERVALL:
        return
    threading.Thread(target=lambda: aktualisieren(), name="suchindex", daemon=True).start()


def starten(intervall=None):
    global INTERVALL
    if _LAUF["gestartet"]:
        return
    _LAUF["gestartet"] = True
    if intervall:
        INTERVALL = float(intervall)

    def lauf():
        while True:
            beginn = time.time()
            try:
                import ressourcen
                with ressourcen.schwer("suchindex", warten=False) as frei:
                    if frei:          # sonst (Sicherung läuft, wenig Speicher): beim nächsten Durchgang
                        aktualisieren()
            except Exception as fehler:
                _LAUF["fehler"] = repr(fehler)[:200]
            # Nie mehr als etwa 1/6 der Zeit für die Nachführung verbrauchen (bei großen Datenmengen wird der Abstand länger).
            time.sleep(max(INTERVALL, 5 * (time.time() - beginn)))

    threading.Thread(target=lauf, name="suchindex-lauf", daemon=True).start()


# ------------------------------------------------------------------ Suche

def _woerter(q):
    return [w for w in falten(q[:MAX_LAENGE]).split() if w][:MAX_WOERTER]


def _fts_kandidaten(con, uid, bereich, woerter, grenze):
    """Alle Wörter müssen als Teilstück vorkommen (Trigramm-Index; Wörter unter 3 Zeichen über LIKE)."""
    lang = [w for w in woerter if len(w) >= 3]
    kurz = [w for w in woerter if len(w) < 3]
    par = []
    if lang:
        # Erst der Trigramm-Index (liefert wenige Zeilennummern), danach erst Unternehmen, Bereich und kurze Wörter.
        match = " AND ".join('"' + w.replace('"', '') + '"' for w in lang)
        sql = ("SELECT d.obj_id FROM such_dokumente d JOIN such_fts f ON f.rowid=d.id "
               "WHERE d.id IN (SELECT rowid FROM such_fts WHERE text MATCH ?) AND d.unternehmen_id=? AND d.bereich=?")
        par = [match, uid, bereich]
    else:
        sql = "SELECT d.obj_id FROM such_dokumente d JOIN such_fts f ON f.rowid=d.id WHERE d.unternehmen_id=? AND d.bereich=?"
        par = [uid, bereich]
    for w in kurz:
        sql += " AND f.text LIKE ?"
        par.append("%" + w + "%")
    sql = sql.replace("SELECT d.obj_id FROM", "SELECT d.obj_id, f.text FROM", 1)
    sql += " ORDER BY d.id DESC LIMIT ?"
    zeilen = con.execute(sql, par + [max(grenze, 2000)]).fetchall()
    # Kandidaten nach Relevanz vorsortieren (Wortanfang vor „mitten im Wort“, dann alphabetisch), damit gute Treffer nicht durch
    # die Obergrenze verdrängt werden. Die endgültige Reihenfolge ergibt sich später aus Titel und Zusatzzeile (rang()).
    def vor(z):
        tw = z[1].split()
        return (0 if all(any(x.startswith(w) for x in tw) for w in woerter) else 1, z[1])
    zeilen.sort(key=vor)
    return [z[0] for z in zeilen[:grenze]]


def _fuzzy_kandidaten(con, uid, bereich, woerter, grenze):
    """Tippfehler: Kandidaten über gemeinsame Trigramme, dann Wortvergleich mit Levenshtein (höchstens 1 bzw. 2 Abweichungen)."""
    # Bei höchstens n Abweichungen bleibt von n+1 Teilstücken mindestens eines unversehrt – darüber findet der Trigramm-Index
    # die Kandidaten schnell (statt über alle Trigramme eines Wortes zu mischen).
    teile_je_wort = []
    for w in woerter:
        if len(w) < 4:
            continue
        toleranz = 1 if len(w) <= 6 else 2
        n = toleranz + 1
        if len(w) >= 3 * n:
            schritt = len(w) / n
            teile = {w[int(i * schritt):int((i + 1) * schritt)] for i in range(n)}
        else:
            teile = {w[i:i + 3] for i in range(len(w) - 2)}
        teile_je_wort.append(teile)
    if not teile_je_wort:
        return []
    match = " AND ".join("(" + " OR ".join('"' + t.replace('"', '') + '"' for t in sorted(teile)) + ")" for teile in teile_je_wort)
    zeilen = con.execute("SELECT d.obj_id, f.text FROM such_dokumente d JOIN such_fts f ON f.rowid=d.id WHERE d.id IN (SELECT rowid FROM such_fts WHERE text MATCH ?) AND d.unternehmen_id=? AND d.bereich=? LIMIT 400",
                         (match, uid, bereich)).fetchall()
    erg = []
    for z in zeilen:
        tokens = set(z["text"].split())
        ok = True
        for w in woerter:
            toleranz = 0 if len(w) <= 3 else 1 if len(w) <= 6 else 2
            if not any(w in t or levenshtein(w, t[:len(w) + 1] if len(t) > len(w) + 1 and toleranz else t, toleranz) <= toleranz for t in tokens):
                ok = False
                break
        if ok:
            erg.append(z["obj_id"])
        if len(erg) >= grenze:
            break
    return erg


def rang(titel, untertitel, woerter):
    """Relevanz eines Treffers (kleiner = besser): 0 Titel exakt · 2 Wortanfang im Titel · 3 mitten im Titel · 4 nur in weiteren Feldern."""
    t = falten(titel)
    if t.replace(" ", "") == "".join(woerter):
        return 0
    tw = t.split()
    stufe = 2
    for w in woerter:
        if any(x.startswith(w) for x in tw):
            continue
        stufe = max(stufe, 3 if w in t.replace(" ", "") else 4)
    return stufe


def suchen(uid, rechte, q, je_bereich=JE_BEREICH_KURZ, nur_bereich=""):
    """-> {"q", "gruppen": [{"bereich","titel","gruppe","treffer":[{"titel","untertitel","link"}],"mehr"}], "gesamt"}"""
    q = (q or "").strip()[:MAX_LAENGE]
    woerter = _woerter(q)
    ergebnis = {"q": q, "gruppen": [], "gesamt": 0}
    if len(falten(q).replace(" ", "")) < MIN_LAENGE or not woerter:
        return ergebnis
    erlaubt = erlaubte_bereiche(rechte, uid)
    if nur_bereich:
        erlaubt = [b for b in erlaubt if b == nur_bereich]
    if not erlaubt:
        return ergebnis
    if not hat_index(uid):
        aktualisieren(uid)
    else:
        _im_hintergrund()
    con = _con()
    try:
        for schl in erlaubt:
            b = BEREICH[schl]
            erlaubt_ort = zs.erlaubte(rechte)
            grenze = max(je_bereich * 3 + 1, 150) if erlaubt_ort is None else 400   # genug Kandidaten, damit die Relevanz-Sortierung greift

            def _freigegeben(kandidaten, schl=schl, erlaubt_ort=erlaubt_ort):
                """Datensatzrechte: eingeschränkte Konten bekommen nur Treffer ihrer Standorte (bevor irgendetwas gezählt oder angezeigt wird)."""
                if erlaubt_ort is None:
                    return kandidaten
                if schl not in STANDORT_QUELLE or not kandidaten:
                    return []
                orte = STANDORT_QUELLE[schl](con, uid, kandidaten)
                return [i for i in kandidaten if any(o and str(o) in erlaubt_ort for o in orte.get(i, []))]

            ids = _freigegeben(_fts_kandidaten(con, uid, schl, woerter, grenze))
            if len(ids) < je_bereich:
                for i in _freigegeben(_fuzzy_kandidaten(con, uid, schl, woerter, grenze)):
                    if i not in ids:
                        ids.append(i)
            if not ids:
                continue
            with H["unternehmen_setzen"](uid):
                live = b[5](uid, ids) if b[6] else b[5](con, uid, ids)
            treffer = [{"titel": live[i][0], "untertitel": live[i][1], "link": live[i][2]} for i in ids if i in live]
            treffer.sort(key=lambda t: (rang(t["titel"], t["untertitel"], woerter), falten(t["titel"])))   # Relevanz, dann alphabetisch
            if not treffer:
                continue
            mehr = len(treffer) > je_bereich
            ergebnis["gruppen"].append({"bereich": schl, "titel": b[1], "gruppe": b[2], "treffer": treffer[:je_bereich], "mehr": mehr})
            ergebnis["gesamt"] += min(len(treffer), je_bereich)
    finally:
        con.close()
    return ergebnis
