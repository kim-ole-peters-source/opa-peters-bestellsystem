#!/usr/bin/env python3
"""Abholerinnerung: eine Mail am Tag vor der Abholung an Kundinnen und Kunden des Onlineshops.

Ab Werk ausgeschaltet. Grundregeln:
- Je Auftrag und Abholtag höchstens eine Mail. Vor dem Verschicken wird der Versand festgehalten; bricht das Programm mittendrin ab,
  geht deshalb eher keine Mail hinaus als zwei.
- Maßgeblich ist der Stand in der Zentrale im Moment des Verschickens: verschobene, stornierte und abgeholte Aufträge erinnern nicht an den alten Tag.
- Eine Terminänderung löst selbst keine Mail aus.
- Nur Bestellungen des Onlineshops (Quelle „webshop“). Vitrinen und Eistonnen behalten ihre eigenen Mails.
- Im Testbetrieb wird nie verschickt. Protokolle enthalten keine Kundendaten."""
import html
import re
import threading
import time
from datetime import timedelta

import datenbank as dbk
import kundenbestellungen as kb
import onlineshop as op

TAKT_SEKUNDEN = 300
VERSUCHE = 4
PAUSE_MINUTEN = 20              # nach einem fehlgeschlagenen Versuch
SCHLUSS = "21:00"               # danach geht am selben Abend nichts mehr hinaus
TEXT_MAX, BETREFF_MAX = 4000, 150
PLATZHALTER = ("name", "abholtag", "abholzeit", "artikel", "bestellnummer")
PFLICHT = ("abholtag", "artikel")
STANDARD = {
    "an": 0, "uhrzeit": "10:00", "betreff": "Morgen ist es so weit: deine Abholung bei OPA PETERS",
    "text": "Hallo {name},\n\nmorgen, am {abholtag}, liegt deine Bestellung {bestellnummer} für dich bereit. Abholung: {abholzeit}.\n\n{artikel}\n\n"
            "Du findest uns in der Lauenburger Straße 29 in Schwarzenbek. Bezahlen kannst du bei der Abholung, bar oder mit Karte.\n\n"
            "Kommt dir etwas dazwischen? Dann melde dich bitte kurz bei uns.\n\nBis morgen\nDein Team von OPA PETERS",
}
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
_lauf = {"thread": None}


def struktur(con):
    con.execute("""CREATE TABLE IF NOT EXISTS shop_erinnerung (
        unternehmen_id INTEGER PRIMARY KEY, an_aus INTEGER NOT NULL DEFAULT 0, uhrzeit TEXT NOT NULL, betreff TEXT NOT NULL, text TEXT NOT NULL,
        geaendert_am TEXT NOT NULL DEFAULT '', geaendert_von TEXT NOT NULL DEFAULT '')""")
    con.execute("""CREATE TABLE IF NOT EXISTS shop_erinnerung_versand (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL, bestellung_id INTEGER NOT NULL, abholtag TEXT NOT NULL,
        status TEXT NOT NULL, versuche INTEGER NOT NULL DEFAULT 1, zeit TEXT NOT NULL, UNIQUE(bestellung_id, abholtag))""")
    con.execute("CREATE INDEX IF NOT EXISTS shop_erinnerung_versand_unt ON shop_erinnerung_versand(unternehmen_id, id)")


# ---------------------------------------------------------------- Einstellungen

def einstellungen(con, uid):
    z = con.execute("SELECT * FROM shop_erinnerung WHERE unternehmen_id=?", (uid,)).fetchone()
    return {"an": z["an_aus"], "uhrzeit": z["uhrzeit"], "betreff": z["betreff"], "text": z["text"]} if z else dict(STANDARD)


def speichern(con, uid, daten, wer=""):
    uhrzeit, betreff = str(daten.get("uhrzeit") or "").strip(), str(daten.get("betreff") or "").strip()
    text = str(daten.get("text") or "").replace("\r\n", "\n").strip()
    if not re.fullmatch(r"(0[6-9]|1\d|20):[0-5]\d", uhrzeit):
        raise op.Fehler("Bitte eine Uhrzeit zwischen 06:00 und 20:59 Uhr eintragen.")
    if not betreff or len(betreff) > BETREFF_MAX or re.search(r"[\r\n]", betreff):
        raise op.Fehler(f"Bitte einen Betreff mit höchstens {BETREFF_MAX} Zeichen in einer Zeile eintragen.")
    if not text or len(text) > TEXT_MAX:
        raise op.Fehler(f"Bitte einen Text mit höchstens {TEXT_MAX} Zeichen eintragen.")
    fremd = [p for p in re.findall(r"\{([^{}]*)\}", betreff + text) if p not in PLATZHALTER]
    if fremd:
        raise op.Fehler(f"Den Platzhalter {{{fremd[0][:40]}}} gibt es nicht.")
    if "{artikel}" in betreff:
        raise op.Fehler("Der Platzhalter {artikel} gehört in den Text, nicht in den Betreff.")
    for p in PFLICHT:
        if "{" + p + "}" not in text:
            raise op.Fehler(f"Im Text fehlt der Platzhalter {{{p}}}.")
    with dbk.transaktion(con):
        con.execute("""INSERT INTO shop_erinnerung (unternehmen_id, an_aus, uhrzeit, betreff, text, geaendert_am, geaendert_von) VALUES (?,?,?,?,?,?,?)
                       ON CONFLICT(unternehmen_id) DO UPDATE SET an_aus=excluded.an_aus, uhrzeit=excluded.uhrzeit, betreff=excluded.betreff, text=excluded.text,
                       geaendert_am=excluded.geaendert_am, geaendert_von=excluded.geaendert_von""",
                    (uid, 1 if str(daten.get("an") or "") == "1" else 0, uhrzeit, betreff, text, op.jetzt().isoformat(" "), str(wer or "")[:100]))


# ---------------------------------------------------------------- Mail bauen

def tag_lesbar(tag):
    return f"{WOCHENTAGE[tag.weekday()]}, {tag.day}. {MONATE[tag.month - 1]} {tag.year}"


def adresse_ok(wert):
    return bool(re.fullmatch(r"[^\s@<>,;\"()]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}", wert or ""))


def _zeit_lesbar(wert):
    wert = " ".join(str(wert or "").split())
    return f"{wert} Uhr" if re.fullmatch(r"\d{1,2}:\d{2}", wert) else wert or "während unserer Öffnungszeiten"


def mail(cfg, auftrag, posten, tag):
    """-> (betreff, text, html). Alle Werte aus dem Auftrag sind Kundeneingaben und werden im HTML-Teil unschädlich gemacht."""
    zeilen = "\n".join(f"- {p['menge']:g} × {' '.join(str(p['produkt']).split())}" + (f" ({' '.join(p['variante'].split())})" if p["variante"] else "") for p in posten)
    werte = {"name": " ".join((auftrag["kunde_name"] or "").split()), "abholtag": tag_lesbar(tag), "abholzeit": _zeit_lesbar(auftrag["abholzeit"]),
             "artikel": zeilen or "- deine Bestellung", "bestellnummer": " ".join((auftrag["bestellnummer"] or "").split())}

    def fuellen(vorlage):       # in einem Durchgang, damit ein Name wie „{artikel}“ nichts auslöst
        return re.sub(r"\{(" + "|".join(PLATZHALTER) + r")\}", lambda m: werte[m.group(1)], vorlage)
    betreff, text = fuellen(cfg["betreff"]), fuellen(cfg["text"]).replace("Hallo ,", "Hallo,")
    absaetze = "".join(f'<p style="margin:0 0 16px">{html.escape(a).replace(chr(10), "<br>")}</p>' for a in re.split(r"\n{2,}", text))
    seite = ('<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"></head><body style="margin:0;padding:24px 12px;background:#F8F5F0">'
             '<div style="max-width:560px;margin:0 auto;background:#FFFFFF;border:1px solid #E4DAD0;border-radius:12px;overflow:hidden;font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:1.5;color:#382629">'
             '<div style="background:#702E35;color:#FFFFFF;padding:18px 24px;font-size:20px;font-weight:bold;letter-spacing:1px">OPA PETERS</div>'
             f'<div style="padding:24px 24px 8px">{absaetze}</div></div></body></html>')
    return betreff, text, seite


BEISPIEL = ({"kunde_name": "Erika Muster", "abholzeit": "14:00", "bestellnummer": "1234"},
            [{"produkt": "Eistorte Schoko", "variante": "20 cm", "menge": 1}, {"produkt": "Eispralinen gemischt", "variante": "24 Stück", "menge": 1}])


# ---------------------------------------------------------------- Verschicken

def _auftrag(con, uid, nummer, tag):
    """Auftrag und seine Artikel für diesen Abholtag, nur wenn jetzt noch erinnert werden soll; sonst None."""
    a = con.execute("SELECT * FROM kb_bestellungen WHERE id=? AND unternehmen_id=? AND quelle='webshop' AND storniert=0 AND status='offen' AND abholstatus!='abgeholt'",
                    (nummer, uid)).fetchone()
    if not a or not adresse_ok((a["kunde_email"] or "").strip()):
        return None
    alle = con.execute("SELECT produkt, variante, menge, abholdatum FROM kb_posten WHERE bestellung_id=? ORDER BY id", (nummer,)).fetchall()
    posten = [p for p in alle if kb.posten_tag(p, a) == tag]
    return (a, posten) if posten or (not alle and a["abholdatum"] == tag) else None


def faellige(con, uid, zeit):
    """Nummern der Aufträge, für die jetzt eine Erinnerung hinaus soll."""
    morgen, heute = (zeit.date() + timedelta(days=1)).isoformat(), zeit.date().isoformat()
    grenze = (zeit - timedelta(minutes=PAUSE_MINUTEN)).isoformat(" ")
    return [z["id"] for z in con.execute(
        f"""SELECT id FROM kb_bestellungen WHERE unternehmen_id=? AND quelle='webshop' AND storniert=0 AND status='offen' AND abholstatus!='abgeholt'
            AND {kb.an_tag('=?')} AND substr(COALESCE(bestellt_am,''),1,10)<>?
            AND NOT EXISTS (SELECT 1 FROM shop_erinnerung_versand v WHERE v.bestellung_id=kb_bestellungen.id AND v.abholtag=?
                            AND NOT (v.status='fehler' AND v.versuche<? AND v.zeit<=?)) ORDER BY id""",
        (uid, morgen, morgen, heute, morgen, VERSUCHE, grenze)) if _auftrag(con, uid, z["id"], morgen)]


def verschicken(con, uid, senden, zeit=None):
    """Ein Durchgang für ein Unternehmen. ``senden(an, betreff, text, html)`` wirft bei jedem Fehler. -> (gesendet, fehlgeschlagen)"""
    zeit = zeit or op.jetzt()
    cfg = einstellungen(con, uid)
    if not cfg["an"] or not cfg["uhrzeit"] <= zeit.strftime("%H:%M") < SCHLUSS:
        return 0, 0
    tag, jetzt, gut, schlecht = zeit.date() + timedelta(days=1), zeit.isoformat(" "), 0, 0
    for nummer in faellige(con, uid, zeit):
        with dbk.transaktion(con):          # erst festhalten, dann senden
            treffer = _auftrag(con, uid, nummer, tag.isoformat())
            frei = treffer and con.execute(
                """INSERT INTO shop_erinnerung_versand (unternehmen_id, bestellung_id, abholtag, status, versuche, zeit) VALUES (?,?,?,'laeuft',1,?)
                   ON CONFLICT(bestellung_id, abholtag) DO UPDATE SET status='laeuft', versuche=versuche+1, zeit=excluded.zeit WHERE status='fehler'""",
                (uid, nummer, tag.isoformat(), jetzt)).rowcount == 1
        if not frei:
            continue
        try:
            senden(treffer[0]["kunde_email"].strip(), *mail(cfg, *treffer, tag))
            stand, gut = "gesendet", gut + 1
        except Exception as f:              # nie Adresse oder Inhalt protokollieren
            stand, schlecht = "fehler", schlecht + 1
            print(f"Abholerinnerung: Auftrag {nummer} nicht verschickt ({type(f).__name__})", flush=True)
        with dbk.transaktion(con):
            con.execute("UPDATE shop_erinnerung_versand SET status=? WHERE bestellung_id=? AND abholtag=?", (stand, nummer, tag.isoformat()))
    return gut, schlecht


def protokoll(con, uid, anzahl=30):
    return con.execute("SELECT v.*, b.bestellnummer FROM shop_erinnerung_versand v LEFT JOIN kb_bestellungen b ON b.id=v.bestellung_id AND b.unternehmen_id=v.unternehmen_id "
                       "WHERE v.unternehmen_id=? ORDER BY v.id DESC LIMIT ?", (uid, anzahl)).fetchall()


def durchgang(oeffnen, kontext, senden, bereit):
    """Alle Unternehmen mit eingeschalteter Erinnerung. ``bereit()``: Mailversand eingerichtet und kein Testbetrieb."""
    con = oeffnen()
    try:
        for uid in [z["unternehmen_id"] for z in con.execute("SELECT unternehmen_id FROM shop_erinnerung WHERE an_aus=1")]:
            with kontext(uid):
                if bereit():
                    verschicken(con, uid, senden)
    finally:
        con.close()


def automatik_starten(oeffnen, kontext, senden, bereit):
    if _lauf["thread"] and _lauf["thread"].is_alive():
        return

    def schleife():
        while True:
            time.sleep(TAKT_SEKUNDEN)
            try:
                durchgang(oeffnen, kontext, senden, bereit)
            except Exception as f:          # der Hilfsfaden darf nie sterben
                print("Abholerinnerung:", type(f).__name__, flush=True)
    _lauf["thread"] = threading.Thread(target=schleife, name="abholerinnerung", daemon=True)
    _lauf["thread"].start()
