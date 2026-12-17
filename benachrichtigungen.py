#!/usr/bin/env python3
"""AP12 – Benachrichtigungszentrale und Push.

Grundsätze (Auftrag AP12):

* **Keine zweite Aufgabenverwaltung.** Die Zentrale *liest* die vorhandenen offenen Punkte (Kundenaufträge, Änderungswünsche, Mails, Zeiten,
  Produktion, Rechnungen, Kalkulation, Sicherung …) und führt dazu nur ein Verzeichnis „Meldung“ mit eindeutiger Kennung. Ist die Aufgabe in
  ihrem eigenen Bereich erledigt, wird die Meldung automatisch als erledigt markiert – **Lesen erledigt nie eine Aufgabe**.
* **Gelesen ist je Person.** ``bn_gelesen`` gehört zu einer Benutzerin / einem Benutzer; eine Meldung, die wieder auftaucht (neue Fassung),
  ist für alle wieder ungelesen.
* **Kein Doppeltes.** Pro Unternehmen, Art und Schlüssel gibt es genau eine Meldung (UNIQUE). Der Abgleich ist beliebig oft ausführbar.
* **Push ist nur ein Hinweis.** Der Pushtext ist immer ein fester, neutraler Satz (keine Namen, Beträge, Löhne, Diagnosen). Rechte,
  aktives Konto und Einstellung werden beim Planen **und** beim Senden noch einmal geprüft. Ein technischer Sendestatus (``bn_zustellung``) ist
  kein Lesenachweis. Fehler beim Senden berühren nie Bestellungen, Zeiterfassung oder Produktion.
* **Zuverlässig.** Zustellungen stehen in einer eigenen Tabelle (überlebt einen Neustart), mit begrenzten Wiederholungen und Wartezeiten.
"""
import json
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

import datenbank as dbk

DB = ""
DATEN = ""
H = {}
_SPERRE = threading.Lock()
_WECKER = threading.Event()
_STOP = threading.Event()
_LAUF = {"gestartet": False, "letzter_abgleich": 0.0, "letzter_fehler": ""}

MAX_VERSUCHE = 5
WARTEZEITEN_MIN = [1, 5, 15, 60, 240]
MAX_GERAETE_JE_PERSON = 10
ALTER_PUSH_MAX_STUNDEN = 24
ERLEDIGT_AUFBEWAHREN_TAGE = 60
MAX_SUB_BYTES = 4096


_SIM = {"an": False}


def _jetzt():
    """Die aktuelle Zeit. Nur im Testbetrieb darf ein Test sie über die Datei ``bn_jetzt.txt`` vorstellen (Wartezeiten, Uhrzeit der Sammelmeldung)."""
    if _SIM["an"]:
        try:
            with open(os.path.join(DATEN, "bn_jetzt.txt"), encoding="utf-8") as f:
                return datetime.fromisoformat(f.read().strip())
        except (OSError, ValueError):
            pass
    return datetime.now()


def _ts(dt=None):
    return (dt or _jetzt()).strftime("%Y-%m-%d %H:%M:%S")


class Art:
    def __init__(self, titel, push_text, rechte, kritisch=False, push_standard=True, bereich=""):
        self.titel, self.push_text, self.rechte = titel, push_text, tuple(rechte)
        self.kritisch, self.push_standard, self.bereich = kritisch, push_standard, bereich


# Reihenfolge = Reihenfolge in den Einstellungen. Der Pushtext ist absichtlich neutral.
ARTEN = {
    "kundenbestellung_neu": Art("Neue Kundenbestellung", "Eine neue Kundenbestellung ist eingegangen.", ["kundenauftraege.verwalten"], bereich="Verkauf"),
    "aenderungswunsch": Art("Änderungswunsch", "Ein Änderungswunsch wartet auf Freigabe.", ["kundenauftraege.verwalten"], bereich="Verkauf"),
    "rechnungswunsch": Art("Rechnung anfordern", "Eine Rechnung muss erstellt werden.", ["kundenauftraege.verwalten"], bereich="Verkauf"),
    "uebergabe_fehler": Art("Bestellübernahme fehlgeschlagen", "Eine Bestellübernahme ist fehlgeschlagen.", ["kundenauftraege.verwalten"], bereich="Verkauf"),
    "mailversand": Art("E-Mail-Versand braucht Aufmerksamkeit", "Ein E-Mail-Versand braucht Aufmerksamkeit.", ["kundenauftraege.verwalten"], bereich="Verkauf"),
    "mail_bestellung": Art("Neue E-Mail zu einer Bestellung", "Zu einer Bestellung ist eine neue E-Mail eingegangen.", ["kundenauftraege.verwalten"], push_standard=False, bereich="Verkauf"),
    "mail_unzugeordnet": Art("E-Mail ohne Zuordnung", "Eine E-Mail braucht eine Zuordnung.", ["kundenauftraege.verwalten"], bereich="Verkauf"),
    "bestellung_intern": Art("Neue interne Bestellung", "Eine neue interne Bestellung ist eingegangen.", ["bestellungen.verwalten"], bereich="Einkauf"),
    "preisfreigabe": Art("Einkaufspreise warten auf Freigabe", "Einkaufspreise warten auf Freigabe.", ["buchhaltung.verwalten", "einkaufspreise.sehen"], bereich="Einkauf"),
    "kalkulation_unter_ziel": Art("Kalkulation unter dem Zielfaktor", "Eine Kalkulation liegt unter dem Zielfaktor.", ["kalkulation.verwalten", "einkaufspreise.sehen"], bereich="Kalkulation"),
    "produktion_ueberfaellig": Art("Produktionsaufgabe überfällig", "Eine Produktionsaufgabe ist überfällig.", ["produktion.verwalten"], bereich="Produktion"),
    "produktion_konflikt": Art("Konflikt in der Produktion", "In der Produktionsplanung gibt es einen Konflikt.", ["produktion.verwalten"], bereich="Produktion"),
    "zeit_freigabe": Art("Arbeitszeiten bestätigen", "Arbeitszeiten müssen bestätigt werden.", ["personal.zeiten"], bereich="Personal"),
    "arbeitsende_fehlt": Art("Arbeitsende fehlt", "Bei einer Arbeitszeit fehlt das Arbeitsende.", ["personal.zeiten"], bereich="Personal"),
    "sicherung_fehler": Art("Datensicherung fehlgeschlagen", "Eine Datensicherung ist fehlgeschlagen.", ["sicherung.verwalten"], kritisch=True, bereich="Sicherheit"),
    "sicherung_extern": Art("Externe Sicherung fehlgeschlagen", "Die externe Datensicherung ist fehlgeschlagen.", ["sicherung.verwalten"], kritisch=True, bereich="Sicherheit"),
    "schluessel_fehlt": Art("Wiederherstellungsschlüssel fehlt", "Ein Wiederherstellungsschlüssel fehlt.", ["sicherung.verwalten"], kritisch=True, bereich="Sicherheit"),
    "sicherheit_kritisch": Art("Sicherheitsrelevantes Ereignis", "Ein sicherheitsrelevantes Ereignis liegt vor.", ["benutzer.verwalten"], kritisch=True, bereich="Sicherheit"),
}

SICHERHEIT_TAGE = 7
MAIL_TAGE = 3
INTERN_TAGE = 30


# ------------------------------------------------------------------ Grundlagen

def _con():
    return dbk.verbinden(DB)


def init(db_pfad, daten_verzeichnis, helfer):
    """``helfer``: unternehmen_setzen(uid)->Kontext, aufgaben_offen(), liste_unternehmen(), benutzer(id), rechte_von(person, uid),
    push_konfig()->dict, protokoll(...), test_modus(bool)."""
    global DB, DATEN
    DB, DATEN = db_pfad, daten_verzeichnis
    H.clear()
    H.update(helfer)
    try:
        _SIM["an"] = bool(helfer["push_konfig"]().get("simulation"))
    except Exception:
        _SIM["an"] = False
    con = _con()
    try:
        with dbk.transaktion(con):
            con.executescript("""
            CREATE TABLE IF NOT EXISTS bn_ereignisse (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL, art TEXT NOT NULL, schluessel TEXT NOT NULL,
                titel TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '', link TEXT NOT NULL DEFAULT '',
                erstellt_am TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, erledigt_am TEXT NOT NULL DEFAULT '',
                ohne_push INTEGER NOT NULL DEFAULT 0, UNIQUE (unternehmen_id, art, schluessel));
            CREATE INDEX IF NOT EXISTS bn_ereignisse_offen ON bn_ereignisse (unternehmen_id, erledigt_am, art);
            CREATE TABLE IF NOT EXISTS bn_gelesen (
                benutzer_id INTEGER NOT NULL, ereignis_id INTEGER NOT NULL, version INTEGER NOT NULL DEFAULT 1, gelesen_am TEXT NOT NULL,
                PRIMARY KEY (benutzer_id, ereignis_id));
            CREATE TABLE IF NOT EXISTS bn_einstellungen (
                benutzer_id INTEGER NOT NULL, art TEXT NOT NULL, push INTEGER NOT NULL DEFAULT 1, zusammenfassung TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (benutzer_id, art));
            CREATE TABLE IF NOT EXISTS bn_geraete (
                id INTEGER PRIMARY KEY AUTOINCREMENT, benutzer_id INTEGER NOT NULL, unternehmen_id INTEGER NOT NULL,
                endpoint TEXT NOT NULL UNIQUE, subscription_json TEXT NOT NULL, user_agent TEXT NOT NULL DEFAULT '', bezeichnung TEXT NOT NULL DEFAULT '',
                erstellt_am TEXT NOT NULL, letzter_erfolg_am TEXT NOT NULL DEFAULT '', letzter_fehler TEXT NOT NULL DEFAULT '', fehler_zaehler INTEGER NOT NULL DEFAULT 0,
                aktiv INTEGER NOT NULL DEFAULT 1, widerrufen_am TEXT NOT NULL DEFAULT '', ungueltig_seit TEXT NOT NULL DEFAULT '');
            CREATE INDEX IF NOT EXISTS bn_geraete_person ON bn_geraete (benutzer_id, aktiv);
            CREATE TABLE IF NOT EXISTS bn_zustellung (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ereignis_id INTEGER NOT NULL, geraet_id INTEGER NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'offen', versuche INTEGER NOT NULL DEFAULT 0, naechster_versuch TEXT NOT NULL DEFAULT '',
                letzter_fehler TEXT NOT NULL DEFAULT '', gesendet_am TEXT NOT NULL DEFAULT '', erstellt_am TEXT NOT NULL,
                UNIQUE (ereignis_id, geraet_id, version));
            CREATE INDEX IF NOT EXISTS bn_zustellung_offen ON bn_zustellung (status, naechster_versuch);
            CREATE TABLE IF NOT EXISTS bn_meta (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL DEFAULT '');
            """)
        # additiv und mehrfach ausführbar: mit welchem Server-Schlüssel wurde das Gerät angemeldet? (leer = ältere Anmeldung, unbekannt)
        if "vapid_kennung" not in [r[1] for r in con.execute("PRAGMA table_info(bn_geraete)")]:
            con.execute("ALTER TABLE bn_geraete ADD COLUMN vapid_kennung TEXT NOT NULL DEFAULT ''")
    finally:
        con.close()


def _meta(con, schluessel, standard=""):
    z = con.execute("SELECT wert FROM bn_meta WHERE schluessel=?", (schluessel,)).fetchone()
    return z["wert"] if z else standard


def _meta_setzen(con, schluessel, wert):
    con.execute("INSERT INTO bn_meta (schluessel, wert) VALUES (?,?) ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert", (schluessel, str(wert)))


# ------------------------------------------------------------------ Quellen (lesen nur, ändern nichts)

def _q_aufgaben(con, uid):
    zuordnung = {"neue_bestellung": "kundenbestellung_neu", "aenderung": "aenderungswunsch", "wunsch_haengt": "aenderungswunsch", "rechnung": "rechnungswunsch",
                 "mail_unklar": "mail_unzugeordnet", "nacharbeit": "uebergabe_fehler", "abgleich_fehler": "uebergabe_fehler", "uebergabe": "uebergabe_fehler",
                 "mailversand": "mailversand"}
    erg = []
    for a in H["aufgaben_offen"]():
        art = zuordnung.get(a["art"])
        if not art:
            continue
        # Der Titel der Aufgabe kann Betreffzeilen oder Fehlertexte enthalten – deshalb nur der feste Name der Aufgabenart.
        erg.append({"art": art, "schluessel": (a.get("schluessel") or f"{a['art']}|{a['ziel']}|{a['seit']}")[:180], "titel": a["name"], "detail": str(a.get("seit") or "")[:16], "link": a["ziel"]})
    return erg


def _q_intern(con, uid):
    grenze = (_jetzt() - timedelta(days=INTERN_TAGE)).strftime("%Y-%m-%d")
    return [{"art": "bestellung_intern", "schluessel": str(z["id"]), "titel": f"Interne Bestellung {z['order_number'] or z['id']}", "detail": str(z["created_at"] or "")[:16],
             "link": "/admin/orders"}
            for z in con.execute("SELECT id, order_number, created_at FROM orders WHERE unternehmen_id=? AND (completed_at IS NULL OR completed_at='') AND substr(created_at,1,10)>=? "
                                 "ORDER BY id DESC LIMIT 300", (uid, grenze))]


def _q_mails(con, uid):
    grenze = (_jetzt() - timedelta(days=MAIL_TAGE)).strftime("%Y-%m-%d")
    return [{"art": "mail_bestellung", "schluessel": str(z["id"]), "titel": "Neue E-Mail zu einer Bestellung", "detail": str(z["datum"] or "")[:16],
             "link": f"/admin/auftrag?id={z['bestellung_id']}#mails"}
            for z in con.execute("SELECT id, bestellung_id, datum FROM mail_nachrichten WHERE unternehmen_id=? AND richtung='ein' AND bestellung_id IS NOT NULL "
                                 "AND substr(importiert_am,1,10)>=? ORDER BY id DESC LIMIT 200", (uid, grenze))]


def _q_zeiten(con, uid):
    heute = _jetzt().strftime("%Y-%m-%d")
    erg = []
    for z in con.execute("SELECT work_date, COUNT(*) n FROM time_entries WHERE unternehmen_id=? AND freigabe='offen' AND schicht_status!='laufend' AND work_date<=? "
                         "GROUP BY work_date ORDER BY work_date DESC LIMIT 60", (uid, heute)):
        d = z["work_date"]
        erg.append({"art": "zeit_freigabe", "schluessel": d, "titel": f"Arbeitszeiten vom {d[8:10]}.{d[5:7]}.{d[0:4]} bestätigen", "detail": f"{z['n']} offen", "link": "/admin/personal/freigaben"})
    grenze = (datetime.utcnow() - timedelta(hours=14)).strftime("%Y-%m-%dT%H:%M")
    for z in con.execute("SELECT id, work_date FROM time_entries WHERE unternehmen_id=? AND freigabe!='storniert' AND schicht_status='laufend' AND beginn_utc!='' AND beginn_utc<? "
                         "ORDER BY id DESC LIMIT 60", (uid, grenze)):
        d = z["work_date"] or ""
        erg.append({"art": "arbeitsende_fehlt", "schluessel": str(z["id"]), "titel": "Arbeitsende fehlt" + (f" ({d[8:10]}.{d[5:7]}.)" if len(d) >= 10 else ""), "detail": "", "link": "/admin/personal/freigaben"})
    return erg


def _q_produktion(con, uid):
    heute = _jetzt().strftime("%Y-%m-%d")
    erg = []
    for z in con.execute("SELECT id, faellig FROM prod_aufgaben WHERE unternehmen_id=? AND status IN ('offen','in_arbeit') AND faellig<? ORDER BY faellig LIMIT 100", (uid, heute)):
        f = z["faellig"] or ""
        erg.append({"art": "produktion_ueberfaellig", "schluessel": str(z["id"]), "titel": f"Produktionsaufgabe überfällig (fällig {f[8:10]}.{f[5:7]}.)" if len(f) >= 10 else "Produktionsaufgabe überfällig",
                    "detail": "", "link": f"/admin/produktion/aufgabe?id={z['id']}"})
    for z in con.execute("SELECT id FROM prod_aufgaben WHERE unternehmen_id=? AND konflikt!='' AND status!='storniert' ORDER BY id LIMIT 100", (uid,)):
        erg.append({"art": "produktion_konflikt", "schluessel": str(z["id"]), "titel": "Konflikt in der Produktionsplanung", "detail": "", "link": f"/admin/produktion/aufgabe?id={z['id']}"})
    return erg


def _q_rechnungen(con, uid):
    return [{"art": "preisfreigabe", "schluessel": str(z["rechnung_id"]), "titel": "Einkaufspreise einer Rechnung warten auf Freigabe", "detail": f"{z['n']} Position(en)",
             "link": f"/admin/rechnungen/ansicht?id={z['rechnung_id']}"}
            for z in con.execute("SELECT rechnung_id, COUNT(*) n FROM rg_positionen WHERE unternehmen_id=? AND art='artikel' AND status IN ('bereit','offen') GROUP BY rechnung_id "
                                 "ORDER BY rechnung_id DESC LIMIT 100", (uid,))]


def _q_kalkulation(con, uid):
    return [{"art": "kalkulation_unter_ziel", "schluessel": str(z["id"]), "titel": f"Kalkulation unter dem Zielfaktor: {z['rezept_name'] or 'Rezept'}", "detail": "",
             "link": f"/admin/kalkulation/rezept?id={z['rezept_id']}"}
            for z in con.execute("SELECT id, rezept_id, rezept_name FROM kalk_auswirkungen WHERE unternehmen_id=? AND status='offen' AND unter_ziel=1 ORDER BY id DESC LIMIT 100", (uid,))]


def _q_system(con, uid):
    erg = []
    st = H["sicherung_status"]()
    fehler, letzte = st.get("letzter_fehler"), st.get("letzte")
    if fehler and (not letzte or str(fehler.get("zeit", "")) > str(letzte.get("zeit", ""))):
        erg.append({"art": "sicherung_fehler", "schluessel": "fehler:" + str(fehler.get("zeit", ""))[:19], "titel": "Die letzte Datensicherung ist fehlgeschlagen",
                    "detail": str(fehler.get("zeit", ""))[:16].replace("T", " "), "link": "/admin/sicherung"})
    elif st.get("warnung"):
        erg.append({"art": "sicherung_fehler", "schluessel": "veraltet" if letzte else "keine", "titel": "Es gibt keine aktuelle Datensicherung", "detail": "", "link": "/admin/sicherung"})
    if st.get("extern_status") == "fehlgeschlagen":
        le = st.get("letzte_extern") or {}
        erg.append({"art": "sicherung_extern", "schluessel": "extern:" + str(le.get("zeit", ""))[:13], "titel": "Die externe Datensicherung ist fehlgeschlagen", "detail": "", "link": "/admin/sicherung"})
    if st.get("schluessel_kritisch"):
        namen = ",".join(sorted(z["name"] for z in st.get("schluessel", []) if z.get("kritisch")))
        erg.append({"art": "schluessel_fehlt", "schluessel": "schluessel:" + namen[:120], "titel": "Ein nötiger Wiederherstellungsschlüssel fehlt", "detail": "", "link": "/admin/sicherung"})
    grenze = (_jetzt() - timedelta(days=SICHERHEIT_TAGE)).strftime("%Y-%m-%dT%H:%M:%S")
    for z in con.execute("SELECT id, zeit FROM sich_protokoll WHERE bereich='sicherheit' AND quelle='notzugang-pin' AND zeit>=? AND (unternehmen_id=? OR unternehmen_id IS NULL) "
                         "ORDER BY id DESC LIMIT 20", (grenze, uid)):
        erg.append({"art": "sicherheit_kritisch", "schluessel": f"notzugang:{z['id']}", "titel": "Der Notfallzugang wurde benutzt", "detail": str(z["zeit"])[:16].replace("T", " "), "link": "/admin/protokoll"})
    try:
        if H["gebremst"]("admin-pin"):
            erg.append({"art": "sicherheit_kritisch", "schluessel": "bremse:" + _jetzt().strftime("%Y%m%d%H"), "titel": "Viele fehlgeschlagene Anmeldungen am Notfallzugang", "detail": "", "link": "/admin/protokoll"})
    except Exception:
        pass
    return erg


QUELLEN = (("aufgaben", _q_aufgaben, ("kundenbestellung_neu", "aenderungswunsch", "rechnungswunsch", "mail_unzugeordnet", "uebergabe_fehler", "mailversand")),
           ("intern", _q_intern, ("bestellung_intern",)), ("mails", _q_mails, ("mail_bestellung",)), ("zeiten", _q_zeiten, ("zeit_freigabe", "arbeitsende_fehlt")),
           ("produktion", _q_produktion, ("produktion_ueberfaellig", "produktion_konflikt")), ("rechnungen", _q_rechnungen, ("preisfreigabe",)),
           ("kalkulation", _q_kalkulation, ("kalkulation_unter_ziel",)),
           ("system", _q_system, ("sicherung_fehler", "sicherung_extern", "schluessel_fehlt", "sicherheit_kritisch")))


# ------------------------------------------------------------------ Abgleich

def abgleichen(uid):
    """Liest alle Quellen und führt das Verzeichnis nach. Eine ausgefallene Quelle lässt ihre bisherigen Meldungen unangetastet."""
    con = _con()
    ergebnis = {"neu": 0, "erledigt": 0, "wieder": 0, "fehler": []}
    try:
        quellen = {}
        with H["unternehmen_setzen"](uid):
            for name, fn, arten in QUELLEN:
                try:
                    items = fn(con, uid)
                    for it in items:
                        it["schluessel"] = str(it["schluessel"])[:180]
                    quellen[name] = (arten, items)
                except Exception as fehler:      # eine Quelle darf den Rest nicht verhindern
                    ergebnis["fehler"].append(f"{name}: {fehler!r}"[:200])
        jetzt = _ts()
        with dbk.transaktion(con):
            erst = _meta(con, f"erstabgleich:{uid}") == ""
            for name, (arten, items) in quellen.items():
                gesehen = set()
                for it in items:
                    gesehen.add((it["art"], it["schluessel"]))
                    z = con.execute("SELECT * FROM bn_ereignisse WHERE unternehmen_id=? AND art=? AND schluessel=?", (uid, it["art"], it["schluessel"])).fetchone()
                    if not z:
                        con.execute("INSERT INTO bn_ereignisse (unternehmen_id, art, schluessel, titel, detail, link, erstellt_am, ohne_push) VALUES (?,?,?,?,?,?,?,?)",
                                    (uid, it["art"], it["schluessel"], it["titel"][:200], it.get("detail", "")[:80], it["link"][:300], jetzt, 1 if erst else 0))
                        ergebnis["neu"] += 1
                    elif z["erledigt_am"]:
                        con.execute("UPDATE bn_ereignisse SET erledigt_am='', version=version+1, erstellt_am=?, titel=?, detail=?, link=?, ohne_push=0 WHERE id=?",
                                    (jetzt, it["titel"][:200], it.get("detail", "")[:80], it["link"][:300], z["id"]))
                        ergebnis["wieder"] += 1
                    elif (z["titel"], z["detail"], z["link"]) != (it["titel"][:200], it.get("detail", "")[:80], it["link"][:300]):
                        con.execute("UPDATE bn_ereignisse SET titel=?, detail=?, link=? WHERE id=?", (it["titel"][:200], it.get("detail", "")[:80], it["link"][:300], z["id"]))
                for art in arten:
                    for z in con.execute("SELECT id, schluessel FROM bn_ereignisse WHERE unternehmen_id=? AND art=? AND erledigt_am=''", (uid, art)).fetchall():
                        if (art, z["schluessel"]) not in gesehen:
                            con.execute("UPDATE bn_ereignisse SET erledigt_am=? WHERE id=?", (jetzt, z["id"]))
                            ergebnis["erledigt"] += 1
            if len(quellen) == len(QUELLEN):
                _meta_setzen(con, f"erstabgleich:{uid}", jetzt)
            alt = (_jetzt() - timedelta(days=ERLEDIGT_AUFBEWAHREN_TAGE)).strftime("%Y-%m-%d %H:%M:%S")
            ids = [r[0] for r in con.execute("SELECT id FROM bn_ereignisse WHERE unternehmen_id=? AND erledigt_am!='' AND erledigt_am<?", (uid, alt))]
            for i in ids:
                con.execute("DELETE FROM bn_gelesen WHERE ereignis_id=?", (i,))
                con.execute("DELETE FROM bn_zustellung WHERE ereignis_id=?", (i,))
                con.execute("DELETE FROM bn_ereignisse WHERE id=?", (i,))
    finally:
        con.close()
    return ergebnis


# ------------------------------------------------------------------ Sicht je Person

def sichtbare_arten(rechte):
    return [a for a, d in ARTEN.items() if all(r in rechte for r in d.rechte)]


def _standort_ok(rechte, uid, e):
    """AP13: Konten, die auf Standorte beschränkt sind, sehen nur Meldungen, deren Ziel (Detailseite) zu einem erlaubten Standort gehört.
    Meldungen ohne erkennbaren Standortbezug bleiben ihnen verborgen – sonst verrieten Zahl oder Titel Vorgänge anderer Standorte."""
    if not rechte or "standort:beschraenkt" not in rechte:
        return True
    import zugriffsstandorte as zs
    return zs.link_erlaubt(rechte, uid, e["link"] if not isinstance(e, str) else e)


def _bid(benutzer_id):
    return int(benutzer_id or 0)


def liste(uid, benutzer_id, rechte, filter_="offen", art="", grenze=200):
    """Meldungen, die diese Person sehen darf. filter_: alle | ungelesen | offen | erledigt."""
    arten = [a for a in sichtbare_arten(rechte) if not art or a == art]
    if not arten:
        return []
    con = _con()
    try:
        sql = ("SELECT e.*, g.version AS gelesen_version FROM bn_ereignisse e LEFT JOIN bn_gelesen g ON g.ereignis_id=e.id AND g.benutzer_id=? "
               "WHERE e.unternehmen_id=? AND e.art IN (" + ",".join("?" * len(arten)) + ")")
        par = [_bid(benutzer_id), uid] + arten
        if filter_ == "offen":
            sql += " AND e.erledigt_am=''"
        elif filter_ == "erledigt":
            sql += " AND e.erledigt_am!=''"
        elif filter_ == "ungelesen":
            sql += " AND e.erledigt_am='' AND (g.version IS NULL OR g.version!=e.version)"
        sql += " ORDER BY (e.erledigt_am!=''), e.id DESC" + ("" if "standort:beschraenkt" in rechte else " LIMIT ?")
        erg = []
        for z in con.execute(sql, par + ([] if "standort:beschraenkt" in rechte else [int(grenze)])):
            if not _standort_ok(rechte, uid, z):
                continue
            d = dict(z)
            d["gelesen"] = z["gelesen_version"] == z["version"]
            d["offen"] = not z["erledigt_am"]
            d["kritisch"] = ARTEN[z["art"]].kritisch
            d["art_titel"] = ARTEN[z["art"]].titel
            d["bereich"] = ARTEN[z["art"]].bereich
            erg.append(d)
        return erg
    finally:
        con.close()


def zaehler(uid, benutzer_id, rechte):
    """Echte Zahl der ungelesenen, noch offenen Meldungen (Glocke) und der offenen insgesamt."""
    arten = sichtbare_arten(rechte)
    if not arten:
        return {"ungelesen": 0, "offen": 0, "kritisch": 0}
    con = _con()
    try:
        marken = ",".join("?" * len(arten))
        if "standort:beschraenkt" in rechte:     # AP13: je Meldung nach Standort prüfen, nicht pauschal zählen
            offen = ungelesen = kritisch = 0
            for z in con.execute(
                    f"SELECT e.art, e.link, CASE WHEN g.version IS NULL OR g.version!=e.version THEN 1 ELSE 0 END AS ung FROM bn_ereignisse e "
                    f"LEFT JOIN bn_gelesen g ON g.ereignis_id=e.id AND g.benutzer_id=? WHERE e.unternehmen_id=? AND e.erledigt_am='' AND e.art IN ({marken})",
                    [_bid(benutzer_id), uid] + arten):
                if not _standort_ok(rechte, uid, z):
                    continue
                offen += 1
                ungelesen += z["ung"]
                kritisch += 1 if z["art"] in KRITISCH else 0
            return {"ungelesen": ungelesen, "offen": offen, "kritisch": kritisch}
        z = con.execute(
            f"SELECT COUNT(*) offen, SUM(CASE WHEN g.version IS NULL OR g.version!=e.version THEN 1 ELSE 0 END) ungelesen, "
            f"SUM(CASE WHEN e.art IN ({','.join('?' * len(KRITISCH))}) THEN 1 ELSE 0 END) kritisch "
            f"FROM bn_ereignisse e LEFT JOIN bn_gelesen g ON g.ereignis_id=e.id AND g.benutzer_id=? "
            f"WHERE e.unternehmen_id=? AND e.erledigt_am='' AND e.art IN ({marken})", list(KRITISCH) + [_bid(benutzer_id), uid] + arten).fetchone()
        return {"ungelesen": z["ungelesen"] or 0, "offen": z["offen"] or 0, "kritisch": z["kritisch"] or 0}
    finally:
        con.close()


KRITISCH = tuple(a for a, d in ARTEN.items() if d.kritisch)


def ereignis_fuer(uid, benutzer_id, rechte, eid):
    """Eine Meldung – nur, wenn die Person sie sehen darf (Unternehmen und Recht werden hier geprüft)."""
    con = _con()
    try:
        z = con.execute("SELECT * FROM bn_ereignisse WHERE id=? AND unternehmen_id=?", (eid, uid)).fetchone()
    finally:
        con.close()
    if not z or z["art"] not in sichtbare_arten(rechte) or not _standort_ok(rechte, uid, z):
        return None
    return dict(z)


def als_gelesen(uid, benutzer_id, rechte, eid, gelesen=True):
    z = ereignis_fuer(uid, benutzer_id, rechte, eid)
    if not z:
        return False
    con = _con()
    try:
        with dbk.transaktion(con):
            if gelesen:
                con.execute("INSERT INTO bn_gelesen (benutzer_id, ereignis_id, version, gelesen_am) VALUES (?,?,?,?) ON CONFLICT(benutzer_id, ereignis_id) "
                            "DO UPDATE SET version=excluded.version, gelesen_am=excluded.gelesen_am", (_bid(benutzer_id), z["id"], z["version"], _ts()))
            else:
                con.execute("DELETE FROM bn_gelesen WHERE benutzer_id=? AND ereignis_id=?", (_bid(benutzer_id), z["id"]))
    finally:
        con.close()
    return True


def alle_gelesen(uid, benutzer_id, rechte):
    n = 0
    for z in liste(uid, benutzer_id, rechte, "ungelesen", grenze=2000):
        n += als_gelesen(uid, benutzer_id, rechte, z["id"])
    return n


# ------------------------------------------------------------------ Einstellungen je Person

def einstellungen(benutzer_id, rechte=None):
    con = _con()
    try:
        vorhanden = {z["art"]: z for z in con.execute("SELECT * FROM bn_einstellungen WHERE benutzer_id=?", (_bid(benutzer_id),))}
    finally:
        con.close()
    erg = {}
    sichtbar = set(sichtbare_arten(rechte)) if rechte is not None else None
    for a, d in ARTEN.items():
        if sichtbar is not None and a not in sichtbar:
            continue
        z = vorhanden.get(a)
        erg[a] = {"push": bool(z["push"]) if z else d.push_standard, "zusammenfassung": (z["zusammenfassung"] if z else "")}
    return erg


def einstellungen_speichern(benutzer_id, rechte, werte):
    """werte: {art: {"push": bool, "zusammenfassung": ""|"taeglich"}} – Arten ohne Recht werden ignoriert. Offene Aufgaben bleiben unberührt."""
    erlaubt = set(sichtbare_arten(rechte))
    con = _con()
    try:
        with dbk.transaktion(con):
            for a, w in werte.items():
                if a not in erlaubt:
                    continue
                zus = "taeglich" if w.get("zusammenfassung") == "taeglich" else ""
                con.execute("INSERT INTO bn_einstellungen (benutzer_id, art, push, zusammenfassung) VALUES (?,?,?,?) ON CONFLICT(benutzer_id, art) "
                            "DO UPDATE SET push=excluded.push, zusammenfassung=excluded.zusammenfassung", (_bid(benutzer_id), a, 1 if w.get("push") else 0, zus))
    finally:
        con.close()


# ------------------------------------------------------------------ Geräte

class GeraetFehler(Exception):
    pass


def _gerät_name(ua):
    ua = ua or ""
    system = "iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Mac" if "Macintosh" in ua else "Android" if "Android" in ua else "Windows" if "Windows" in ua else "Linux" if "Linux" in ua else "Gerät"
    programm = "Edge" if "Edg/" in ua else "Chrome" if ("Chrome" in ua or "CriOS" in ua) else "Firefox" if "Firefox" in ua else "Safari" if "Safari" in ua else "Browser"
    return f"{system} · {programm}"


# ---- AP13: Push-Adressen sind Fremdeingaben – der Server ruft sie später selbst auf. Nur bekannte Push-Dienste der Browser-Hersteller.
ERLAUBTE_PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
ERLAUBTE_PUSH_ENDUNGEN = (".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")
SENDE_ZEITLIMIT = 10  # Sekunden je Sendung (Verbindung und Antwort)


def _test_host(host):
    k = H["push_konfig"]() if H else {}
    return bool(k.get("simulation")) and host.endswith(".invalid")


def endpoint_pruefen(endpoint):
    """Gibt den bereinigten Endpunkt zurück oder wirft GeraetFehler. Prüft nur die Adresse (ohne Netzzugriff)."""
    from urllib.parse import urlsplit
    ep = str(endpoint or "").strip()
    if not ep or len(ep) > 1000 or any(c in ep for c in " \t\r\n\\") or any(ord(c) < 33 or ord(c) > 126 for c in ep):
        raise GeraetFehler("Die Push-Adresse dieses Geräts ist ungültig.")
    t = urlsplit(ep)
    host = (t.hostname or "").lower().rstrip(".")
    if t.scheme != "https" or not host or t.username or t.password or (t.port not in (None, 443)) or t.fragment:
        raise GeraetFehler("Die Push-Adresse dieses Geräts ist nicht zulässig.")
    import ipaddress
    try:
        ipaddress.ip_address(host.strip("[]"))
        raise GeraetFehler("Die Push-Adresse dieses Geräts ist nicht zulässig.")
    except ValueError:
        pass
    if not (host in ERLAUBTE_PUSH_HOSTS or any(host.endswith(e) for e in ERLAUBTE_PUSH_ENDUNGEN) or _test_host(host)):
        raise GeraetFehler("Dieser Push-Dienst ist nicht zugelassen.")
    return ep


def _oeffentliche_adresse(host):
    """Vor dem Senden: löst den Namen auf und verweigert interne, lokale und reservierte Adressen (Schutz vor Umleitung auf interne Ziele)."""
    import ipaddress
    import socket
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


def kennung(oeffentlicher_schluessel):
    """Kurze, unkritische Kennung des öffentlichen Push-Schlüssels (Vergleich von Anmeldung und Server). Der Schlüssel selbst ist öffentlich, die Kennung verrät nichts Geheimes."""
    import hashlib
    return hashlib.sha256(str(oeffentlicher_schluessel or "").encode()).hexdigest()[:12] if oeffentlicher_schluessel else ""


def _aktuelle_kennung():
    try:
        return kennung(H["push_konfig"]().get("oeffentlich"))
    except Exception:
        return ""


CODE_HINWEISE = {
    "VapidPkHashMismatch": "Das Gerät wurde mit einem anderen Server-Schlüssel angemeldet. Bitte unter Benachrichtigungen → Einstellungen „Push auf diesem Gerät neu anmelden“ wählen.",
    "UnauthorizedRegistration": "Die Anmeldung dieses Geräts gehört zu einem anderen Server-Schlüssel. Bitte neu anmelden.",
    "BadJwtToken": "Der Push-Dienst lehnt die Server-Kennung ab (Uhrzeit des Servers oder Schlüssel prüfen).",
    "ExpiredJwt": "Die Server-Kennung ist abgelaufen (Uhrzeit des Servers prüfen).",
    "InvalidRegistration": "Die Anmeldung des Geräts ist ungültig. Bitte neu anmelden.",
    "BadAuthorizationHeader": "Der Push-Dienst lehnt die Server-Kennung ab.",
    "BadEncryptionHeader": "Die Verschlüsselung der Anmeldung passt nicht. Bitte Gerät neu anmelden.",
}
# Diese Codes bedeuten: Die Anmeldung wird nie wieder funktionieren – das Gerät muss sich neu anmelden.
CODES_NEU_ANMELDEN = {"VapidPkHashMismatch", "UnauthorizedRegistration", "InvalidRegistration", "BadEncryptionHeader"}


def push_dienst_code(exc):
    """-> (HTTP-Status oder None, Fehlercode des Push-Dienstes oder ""). Es wird nur ein kurzes Wort ohne Sonderzeichen übernommen – nie Header, Adressen oder Schlüssel."""
    import re
    antwort = getattr(exc, "response", None)
    status = getattr(antwort, "status_code", None)
    text = ""
    try:
        text = (getattr(antwort, "text", "") or "")[:400]
    except Exception:
        text = ""
    code = ""
    for wort in re.findall(r"[A-Za-z][A-Za-z0-9_]{5,60}", text):
        if wort in CODE_HINWEISE:
            code = wort
            break
    if not code:
        m = re.search(r'"(?:reason|error|code)"\s*:\s*"([A-Za-z][A-Za-z0-9_ .-]{2,60})"', text)
        code = re.sub(r"[^A-Za-z0-9_ .-]", "", m.group(1)) if m else ""
    return status, code


def push_fehlertext(status, code):
    teil = f"Status {status or 'unbekannt'}" + (f", Code {code}" if code else "")
    hinweis = CODE_HINWEISE.get(code, "")
    return f"Push-Dienst lehnt ab ({teil})." + (f" {hinweis}" if hinweis else "")


def geraet_registrieren(benutzer_id, uid, subscription, user_agent="", bezeichnung="", schluessel_des_geraets=""):
    if not benutzer_id:
        raise GeraetFehler("Push gibt es nur mit einem persönlichen Konto.")
    keys = (subscription or {}).get("keys")
    if not isinstance(keys, dict) or not keys.get("p256dh") or not keys.get("auth") or not isinstance((subscription or {}).get("endpoint"), str):
        raise GeraetFehler("Die Push-Anmeldung dieses Geräts ist unvollständig.")
    endpoint = endpoint_pruefen(subscription.get("endpoint"))
    aktuell = _aktuelle_kennung()
    if schluessel_des_geraets and aktuell and kennung(schluessel_des_geraets) != aktuell:
        raise GeraetFehler("Diese Anmeldung gehört zu einem früheren Server-Schlüssel (VapidPkHashMismatch) und kann nicht verwendet werden. "
                           "Bitte die Seite neu laden und das Gerät erneut anmelden.")
    daten = json.dumps({"endpoint": endpoint, "keys": {"p256dh": str(keys["p256dh"]), "auth": str(keys["auth"])}}, separators=(",", ":"))
    if len(daten) > MAX_SUB_BYTES:
        raise GeraetFehler("Die Push-Anmeldung ist zu groß.")
    name = (str(bezeichnung or "").strip() or _gerät_name(user_agent))[:60]
    con = _con()
    try:
        with dbk.transaktion(con):
            z = con.execute("SELECT * FROM bn_geraete WHERE endpoint=?", (endpoint,)).fetchone()
            if not z:
                n = con.execute("SELECT COUNT(*) FROM bn_geraete WHERE benutzer_id=?", (benutzer_id,)).fetchone()[0]
                if n >= MAX_GERAETE_JE_PERSON:
                    raise GeraetFehler(f"Mehr als {MAX_GERAETE_JE_PERSON} Geräte sind nicht vorgesehen. Bitte erst ein altes Gerät entfernen.")
                cur = con.execute("INSERT INTO bn_geraete (benutzer_id, unternehmen_id, endpoint, subscription_json, user_agent, bezeichnung, erstellt_am, vapid_kennung) VALUES (?,?,?,?,?,?,?,?)",
                                  (benutzer_id, uid, endpoint, daten, (user_agent or "")[:300], name, _ts(), aktuell))
                return cur.lastrowid
            # derselbe Browser, anderes Konto oder erneute Anmeldung: Besitz wechselt, alter Zustellungsstand wird zurückgesetzt.
            # AP13: Wechselt das Konto, werden alle noch wartenden Zustellungen verworfen – sie waren für den früheren Besitzer geplant.
            if z["benutzer_id"] != benutzer_id or z["unternehmen_id"] != uid:
                con.execute("UPDATE bn_zustellung SET status='abgebrochen', letzter_fehler='Gerät wechselte das Konto' WHERE geraet_id=? AND status IN ('offen','wiederholung')", (z["id"],))
            con.execute("UPDATE bn_geraete SET benutzer_id=?, unternehmen_id=?, subscription_json=?, user_agent=?, bezeichnung=?, aktiv=1, widerrufen_am='', ungueltig_seit='', "
                        "letzter_fehler='', fehler_zaehler=0, vapid_kennung=?, erstellt_am=CASE WHEN benutzer_id!=? OR aktiv=0 THEN ? ELSE erstellt_am END WHERE id=?",
                        (benutzer_id, uid, daten, (user_agent or "")[:300], name, aktuell, benutzer_id, _ts(), z["id"]))
            return z["id"]
    finally:
        con.close()


def geraete(benutzer_id):
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT id, bezeichnung, user_agent, erstellt_am, letzter_erfolg_am, letzter_fehler, fehler_zaehler, aktiv, widerrufen_am, ungueltig_seit, vapid_kennung "
                                             "FROM bn_geraete WHERE benutzer_id=? ORDER BY id", (benutzer_id,))]
    finally:
        con.close()


def _geraet_von(con, benutzer_id, gid):
    z = con.execute("SELECT * FROM bn_geraete WHERE id=? AND benutzer_id=?", (gid, benutzer_id)).fetchone()
    if not z:
        raise GeraetFehler("Dieses Gerät gehört nicht zu Ihrem Konto.")
    return z


def geraet_entfernen(benutzer_id, gid):
    con = _con()
    try:
        with dbk.transaktion(con):
            z = _geraet_von(con, benutzer_id, gid)
            con.execute("DELETE FROM bn_zustellung WHERE geraet_id=?", (z["id"],))
            con.execute("DELETE FROM bn_geraete WHERE id=?", (z["id"],))
    finally:
        con.close()


def geraet_entfernen_nach_endpoint(benutzer_id, endpoint):
    con = _con()
    try:
        with dbk.transaktion(con):
            z = con.execute("SELECT id FROM bn_geraete WHERE endpoint=? AND benutzer_id=?", (endpoint, benutzer_id)).fetchone()
            if z:
                con.execute("DELETE FROM bn_zustellung WHERE geraet_id=?", (z["id"],))
                con.execute("DELETE FROM bn_geraete WHERE id=?", (z["id"],))
            return bool(z)
    finally:
        con.close()


def geraet_widerrufen(benutzer_id, gid):
    """Pausiert das Gerät: es bekommt keine Push-Nachrichten mehr (bleibt aber in der Liste). Die Browser-Erlaubnis selbst nimmt nur der Browser zurück."""
    con = _con()
    try:
        with dbk.transaktion(con):
            z = _geraet_von(con, benutzer_id, gid)
            con.execute("UPDATE bn_geraete SET aktiv=0, widerrufen_am=? WHERE id=?", (_ts(), z["id"]))
            con.execute("UPDATE bn_zustellung SET status='abgebrochen', letzter_fehler='Push widerrufen' WHERE geraet_id=? AND status IN ('offen','wiederholung')", (z["id"],))
    finally:
        con.close()


def ungueltige_entfernen(benutzer_id):
    con = _con()
    try:
        with dbk.transaktion(con):
            ids = [r[0] for r in con.execute("SELECT id FROM bn_geraete WHERE benutzer_id=? AND ungueltig_seit!=''", (benutzer_id,))]
            for i in ids:
                con.execute("DELETE FROM bn_zustellung WHERE geraet_id=?", (i,))
                con.execute("DELETE FROM bn_geraete WHERE id=?", (i,))
        return len(ids)
    finally:
        con.close()


def alle_geraete_einer_person_sperren(benutzer_id):
    """Beim Abschalten eines Kontos: keine Push-Nachrichten mehr (zusätzlich zur Prüfung beim Senden)."""
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE bn_geraete SET aktiv=0, widerrufen_am=? WHERE benutzer_id=? AND aktiv=1", (_ts(), benutzer_id))
    finally:
        con.close()


# ------------------------------------------------------------------ Senden

def push_bereit():
    k = H["push_konfig"]()
    return bool(k.get("simulation") or k.get("konfiguriert"))


def _sender(sub_json, payload):
    """-> ("ok"|"ungueltig"|"vorlaeufig", Fehlertext). Im Testbetrieb wird nur simuliert und in eine Datei geschrieben."""
    k = H["push_konfig"]()
    sub = json.loads(sub_json)
    daten = json.dumps(payload, ensure_ascii=False)
    if k.get("simulation"):
        ep = sub.get("endpoint", "")
        with open(os.path.join(DATEN, "push_simuliert.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"zeit": _ts(), "endpoint": ep, "payload": payload}, ensure_ascii=False) + "\n")
        if "/gone" in ep:
            return "ungueltig", "Das Gerät ist nicht mehr erreichbar (410)."
        if "/boom" in ep:
            raise RuntimeError("simulierter Absturz des Push-Dienstes")
        if "/fail" in ep:
            return "vorlaeufig", "Vorübergehender Fehler beim Senden (simuliert)."
        return "ok", ""
    if not k.get("konfiguriert"):
        return "vorlaeufig", "Push ist auf dem Server nicht eingerichtet."
    try:
        from pywebpush import WebPushException, webpush
    except Exception:
        return "vorlaeufig", "Die Push-Bibliothek fehlt."
    try:
        ep = endpoint_pruefen(sub.get("endpoint"))
    except GeraetFehler:
        return "ungueltig", "Die gespeicherte Push-Adresse ist nicht zulässig."
    from urllib.parse import urlsplit
    if not _oeffentliche_adresse(urlsplit(ep).hostname):
        return "vorlaeufig", "Die Push-Adresse wird nicht auf eine öffentliche Adresse aufgelöst."
    try:
        import requests

        class _KeineWeiterleitung(requests.Session):
            def request(self, *a, **kw):  # noqa: D401 – Weiterleitungen werden nie verfolgt, jede Sendung hat ein Zeitlimit
                kw["allow_redirects"] = False
                kw["timeout"] = SENDE_ZEITLIMIT
                return super().request(*a, **kw)

        sitzung = _KeineWeiterleitung()
        sitzung.trust_env = False
        webpush(subscription_info=sub, data=daten, vapid_private_key=k["privat"], vapid_claims={"sub": k["kontakt"]}, ttl=3600 * 12, timeout=SENDE_ZEITLIMIT, requests_session=sitzung)
        return "ok", ""
    except WebPushException as exc:
        status, code = push_dienst_code(exc)
        if status and 300 <= status < 400:
            return "ungueltig", "Der Push-Dienst leitet um – das wird nicht verfolgt."
        if status in (404, 410):
            return "ungueltig", f"Das Gerät ist nicht mehr erreichbar ({status})."
        if code in CODES_NEU_ANMELDEN:
            # veraltete Anmeldung (z. B. anderer Server-Schlüssel): nie wieder versuchen, Gerät muss neu anmelden
            return "ungueltig", push_fehlertext(status, code)
        return "vorlaeufig", push_fehlertext(status, code) if (status or code) else "Senden nicht möglich (Status unbekannt)."
    except Exception as exc:
        return "vorlaeufig", f"Senden nicht möglich ({type(exc).__name__})."


def _payload(art=None, text="", ereignis_id=None, tag=""):
    if art is not None:
        text = ARTEN[art].push_text
    return {"title": "OPA PETERS", "body": text, "url": f"/admin/benachrichtigungen/oeffnen?id={ereignis_id}" if ereignis_id else "/admin/benachrichtigungen",
            "tag": tag or (f"bn-{art}" if art else "bn"), "icon": "/static/icons/icon-192.png", "badge": "/static/icons/icon-192.png"}


def _person_rechte(person_cache, benutzer_id, uid):
    """(aktiv?, Rechte) – je Lauf einmal je Person und Unternehmen. Hier wird bei jedem Senden **neu** geprüft."""
    schl = (benutzer_id, uid)
    if schl not in person_cache:
        p = H["benutzer"](benutzer_id)
        person_cache[schl] = (bool(p and p.get("aktiv")), set(H["rechte_von"](p, uid)) if p and p.get("aktiv") else set())
    return person_cache[schl]


def veraltete_anmeldungen_markieren():
    """Geräte, die mit einem ANDEREN Server-Schlüssel angemeldet wurden, können nie Push erhalten (VapidPkHashMismatch). Sie werden als ungültig gekennzeichnet,
    ihre wartenden Zustellungen verworfen; mit einer Neuanmeldung (gleiche Adresse) wird der Eintrag ersetzt und wieder aktiv. Nichts wird gelöscht."""
    aktuell = _aktuelle_kennung()
    if not aktuell:
        return 0
    con = _con()
    try:
        with dbk.transaktion(con):
            ids = [r[0] for r in con.execute("SELECT id FROM bn_geraete WHERE aktiv=1 AND vapid_kennung!='' AND vapid_kennung!=?", (aktuell,))]
            for i in ids:
                con.execute("UPDATE bn_geraete SET aktiv=0, ungueltig_seit=?, letzter_fehler=? WHERE id=?",
                            (_ts(), "Veraltete Anmeldung (Code VapidPkHashMismatch): " + CODE_HINWEISE["VapidPkHashMismatch"], i))
                con.execute("UPDATE bn_zustellung SET status='abgebrochen', letzter_fehler='Veraltete Anmeldung' WHERE geraet_id=? AND status IN ('offen','wiederholung')", (i,))
        return len(ids)
    finally:
        con.close()


def zustellungen_planen():
    """Legt für jedes aktive Gerät, das eine neue Meldung bekommen darf, genau eine Zustellung an."""
    if not push_bereit():
        return 0
    veraltete_anmeldungen_markieren()
    con = _con()
    angelegt = 0
    try:
        grenze = (_jetzt() - timedelta(hours=ALTER_PUSH_MAX_STUNDEN)).strftime("%Y-%m-%d %H:%M:%S")
        ereignisse = con.execute("SELECT * FROM bn_ereignisse WHERE erledigt_am='' AND ohne_push=0 AND erstellt_am>=?", (grenze,)).fetchall()
        gs = con.execute("SELECT * FROM bn_geraete WHERE aktiv=1").fetchall()
        if not ereignisse or not gs:
            return 0
        cache, einst = {}, {}
        with dbk.transaktion(con):
            for g in gs:
                aktiv, rechte = _person_rechte(cache, g["benutzer_id"], g["unternehmen_id"])
                if not aktiv:
                    continue
                if g["benutzer_id"] not in einst:
                    einst[g["benutzer_id"]] = einstellungen(g["benutzer_id"], rechte)
                for e in ereignisse:
                    if e["unternehmen_id"] != g["unternehmen_id"] or e["erstellt_am"] < g["erstellt_am"]:
                        continue
                    if not _standort_ok(rechte, g["unternehmen_id"], e):
                        continue
                    s = einst[g["benutzer_id"]].get(e["art"])
                    if not s or not s["push"] or s["zusammenfassung"]:
                        continue
                    if con.execute("SELECT 1 FROM bn_gelesen WHERE benutzer_id=? AND ereignis_id=? AND version=?", (g["benutzer_id"], e["id"], e["version"])).fetchone():
                        continue
                    cur = con.execute("INSERT OR IGNORE INTO bn_zustellung (ereignis_id, geraet_id, version, status, naechster_versuch, erstellt_am) VALUES (?,?,?,?,?,?)",
                                      (e["id"], g["id"], e["version"], "offen", _ts(), _ts()))
                    angelegt += cur.rowcount
    finally:
        con.close()
    return angelegt


def zustellungen_senden(jetzt=None, grenze=100):
    """Verarbeitet fällige Zustellungen. Jede wird unmittelbar vor dem Senden noch einmal auf Gerät, Konto, Recht, Einstellung und Lesestand geprüft."""
    jetzt = jetzt or _jetzt()
    con = _con()
    erg = {"gesendet": 0, "abgebrochen": 0, "wiederholt": 0, "fehlgeschlagen": 0, "ungueltig": 0}
    try:
        faellig = con.execute("SELECT z.*, e.art, e.link, e.version AS ev, e.erledigt_am, e.unternehmen_id AS eu FROM bn_zustellung z JOIN bn_ereignisse e ON e.id=z.ereignis_id "
                              "WHERE z.status IN ('offen','wiederholung') AND z.naechster_versuch<=? ORDER BY z.id LIMIT ?", (_ts(jetzt), grenze)).fetchall()
        cache = {}
        for z in faellig:
            g = con.execute("SELECT * FROM bn_geraete WHERE id=?", (z["geraet_id"],)).fetchone()
            grund = ""
            if not g or not g["aktiv"]:
                grund = "Gerät nicht mehr aktiv"
            elif z["erledigt_am"] or z["ev"] != z["version"]:
                grund = "Meldung ist erledigt"
            elif g["unternehmen_id"] != z["eu"]:
                grund = "anderes Unternehmen"
            else:
                aktiv, rechte = _person_rechte(cache, g["benutzer_id"], g["unternehmen_id"])
                s = einstellungen(g["benutzer_id"], rechte).get(z["art"])
                if not aktiv:
                    grund = "Konto nicht aktiv"
                elif not s or not _standort_ok(rechte, g["unternehmen_id"], z["link"]):
                    grund = "Recht entzogen"
                elif not s["push"] or s["zusammenfassung"]:
                    grund = "Push abgeschaltet"
                elif con.execute("SELECT 1 FROM bn_gelesen WHERE benutzer_id=? AND ereignis_id=? AND version=?", (g["benutzer_id"], z["ereignis_id"], z["version"])).fetchone():
                    grund = "schon gelesen"
            if grund:
                con.execute("UPDATE bn_zustellung SET status='abgebrochen', letzter_fehler=? WHERE id=?", (grund, z["id"]))
                con.commit()
                erg["abgebrochen"] += 1
                continue
            try:
                status, fehler = _sender(g["subscription_json"], _payload(art=z["art"], ereignis_id=z["ereignis_id"]))
            except Exception as ausnahme:      # ein Sendefehler darf nie etwas anderes aufhalten
                status, fehler = "vorlaeufig", f"Senden nicht möglich ({type(ausnahme).__name__})."
            _ergebnis_buchen(con, z, g, status, fehler, jetzt, erg)
    finally:
        con.close()
    return erg


def _ergebnis_buchen(con, z, g, status, fehler, jetzt, erg):
    with dbk.transaktion(con):
        if status == "ok":
            con.execute("UPDATE bn_zustellung SET status='gesendet', versuche=versuche+1, gesendet_am=?, letzter_fehler='' WHERE id=?", (_ts(jetzt), z["id"]))
            con.execute("UPDATE bn_geraete SET letzter_erfolg_am=?, fehler_zaehler=0, letzter_fehler='' WHERE id=?", (_ts(jetzt), g["id"]))
            erg["gesendet"] += 1
        elif status == "ungueltig":
            con.execute("UPDATE bn_zustellung SET status='ungueltig', versuche=versuche+1, letzter_fehler=? WHERE id=?", (fehler[:300], z["id"]))
            con.execute("UPDATE bn_geraete SET aktiv=0, ungueltig_seit=?, letzter_fehler=? WHERE id=?", (_ts(jetzt), fehler[:300], g["id"]))
            con.execute("UPDATE bn_zustellung SET status='abgebrochen', letzter_fehler='Gerät ungültig' WHERE geraet_id=? AND status IN ('offen','wiederholung')", (g["id"],))
            erg["ungueltig"] += 1
        else:
            versuche = z["versuche"] + 1
            con.execute("UPDATE bn_geraete SET fehler_zaehler=fehler_zaehler+1, letzter_fehler=? WHERE id=?", (fehler[:300], g["id"]))
            if versuche >= MAX_VERSUCHE:
                con.execute("UPDATE bn_zustellung SET status='fehlgeschlagen', versuche=?, letzter_fehler=? WHERE id=?", (versuche, fehler[:300], z["id"]))
                erg["fehlgeschlagen"] += 1
            else:
                warte = WARTEZEITEN_MIN[min(versuche - 1, len(WARTEZEITEN_MIN) - 1)]
                con.execute("UPDATE bn_zustellung SET status='wiederholung', versuche=?, letzter_fehler=?, naechster_versuch=? WHERE id=?",
                            (versuche, fehler[:300], _ts(jetzt + timedelta(minutes=warte)), z["id"]))
                erg["wiederholt"] += 1


def test_senden(benutzer_id, gid):
    """Test auf das eigene Gerät. -> (ok, Text)"""
    con = _con()
    try:
        g = _geraet_von(con, benutzer_id, gid)
        if not g["aktiv"]:
            return False, "Dieses Gerät ist pausiert oder nicht mehr gültig. Bitte auf dem Gerät Push neu aktivieren."
        status, fehler = _sender(g["subscription_json"], _payload(text="Test: Push funktioniert auf diesem Gerät.", tag="bn-test"))
        z = {"id": 0, "versuche": 0}
        with dbk.transaktion(con):
            if status == "ok":
                con.execute("UPDATE bn_geraete SET letzter_erfolg_am=?, fehler_zaehler=0, letzter_fehler='' WHERE id=?", (_ts(), g["id"]))
            elif status == "ungueltig":
                con.execute("UPDATE bn_geraete SET aktiv=0, ungueltig_seit=?, letzter_fehler=? WHERE id=?", (_ts(), fehler[:300], g["id"]))
            else:
                con.execute("UPDATE bn_geraete SET fehler_zaehler=fehler_zaehler+1, letzter_fehler=? WHERE id=?", (fehler[:300], g["id"]))
        return status == "ok", ("Test gesendet. Er sollte gleich auf dem Gerät erscheinen." if status == "ok" else fehler)
    finally:
        con.close()


def zusammenfassungen_senden(jetzt=None):
    """Täglich höchstens eine Sammel-Nachricht je Person (nach 07:00), nur für Arten mit eingestellter Zusammenfassung. Nur eine Zahl, kein Inhalt."""
    jetzt = jetzt or _jetzt()
    if jetzt.hour < 7 or not push_bereit():
        return 0
    heute = jetzt.strftime("%Y-%m-%d")
    con = _con()
    n = 0
    try:
        personen = {}
        for g in con.execute("SELECT * FROM bn_geraete WHERE aktiv=1"):
            personen.setdefault((g["benutzer_id"], g["unternehmen_id"]), []).append(g)
        cache = {}
        for (bid, uid), gs in personen.items():
            if _meta(con, f"zusammenfassung:{bid}") == heute:
                continue
            aktiv, rechte = _person_rechte(cache, bid, uid)
            if not aktiv:
                continue
            arten = [a for a, s in einstellungen(bid, rechte).items() if s["zusammenfassung"] == "taeglich"]
            if not arten:
                continue
            offen = con.execute("SELECT COUNT(*) FROM bn_ereignisse e LEFT JOIN bn_gelesen g ON g.ereignis_id=e.id AND g.benutzer_id=? WHERE e.unternehmen_id=? AND e.erledigt_am='' "
                                "AND (g.version IS NULL OR g.version!=e.version) AND e.art IN (" + ",".join("?" * len(arten)) + ")", [bid, uid] + arten).fetchone()[0]
            with dbk.transaktion(con):
                _meta_setzen(con, f"zusammenfassung:{bid}", heute)
            if not offen:
                continue
            for g in gs:
                status, fehler = _sender(g["subscription_json"], _payload(text=f"Es warten {offen} neue Meldungen in der Verwaltung.", tag="bn-zusammenfassung"))
                with dbk.transaktion(con):
                    if status == "ok":
                        con.execute("UPDATE bn_geraete SET letzter_erfolg_am=?, fehler_zaehler=0 WHERE id=?", (_ts(jetzt), g["id"]))
                        n += 1
                    elif status == "ungueltig":
                        con.execute("UPDATE bn_geraete SET aktiv=0, ungueltig_seit=?, letzter_fehler=? WHERE id=?", (_ts(jetzt), fehler[:300], g["id"]))
    finally:
        con.close()
    return n


def zustellstatus(benutzer_id):
    """Technischer Sendestand der letzten Zustellungen an die Geräte dieser Person (kein Lesenachweis)."""
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT z.status, z.versuche, z.letzter_fehler, z.gesendet_am, z.geraet_id, e.art FROM bn_zustellung z JOIN bn_ereignisse e ON e.id=z.ereignis_id "
                                             "JOIN bn_geraete g ON g.id=z.geraet_id WHERE g.benutzer_id=? ORDER BY z.id DESC LIMIT 20", (benutzer_id,))]
    finally:
        con.close()


# ------------------------------------------------------------------ Lauf

def einmal(uid=None):
    """Ein kompletter Durchgang: abgleichen → planen → senden → Zusammenfassungen. Wirft nie nach außen."""
    import zugriffsstandorte as _zs
    erg = {"fehler": []}
    with _SPERRE, _zs.ohne_filter():     # AP13: der Abgleich muss alles sehen (sonst würden fremde Meldungen als erledigt gelten); die Anzeige bleibt gefiltert
        try:
            for u in ([uid] if uid else H["unternehmen_liste"]()):
                a = abgleichen(u)
                erg.setdefault("abgleich", []).append(a)
                erg["fehler"] += a["fehler"]
            erg["geplant"] = zustellungen_planen()
            erg["gesendet"] = zustellungen_senden()
            zusammenfassungen_senden()
        except Exception as fehler:
            erg["fehler"].append(repr(fehler)[:200])
            _LAUF["letzter_fehler"] = repr(fehler)[:200]
        _LAUF["letzter_abgleich"] = time.time()
    return erg


def anstossen():
    """Sofort einen Durchgang anstoßen (wird von Stellen aufgerufen, die etwas Neues angelegt haben). Blockiert nie."""
    _WECKER.set()


def starten(intervall=None):
    if _LAUF["gestartet"]:
        return
    _LAUF["gestartet"] = True
    wartezeit = float(intervall or os.environ.get("BENACHRICHTIGUNG_INTERVALL") or 30)

    def lauf():
        time.sleep(2)
        while not _STOP.is_set():
            try:
                einmal()
            except Exception as fehler:
                _LAUF["letzter_fehler"] = repr(fehler)[:200]
            _WECKER.wait(wartezeit)
            _WECKER.clear()

    threading.Thread(target=lauf, name="benachrichtigungen", daemon=True).start()


def lauf_status():
    return dict(_LAUF)
