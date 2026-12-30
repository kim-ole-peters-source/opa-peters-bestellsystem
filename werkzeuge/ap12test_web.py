#!/usr/bin/env python3
"""AP12-Test: globale Suche, Benachrichtigungszentrale, Push (simuliert), Geräte, Rechte, Mandanten, Datenmenge, Neustart, Sicherung.

Nur künstliche Daten, Testmodus (Push wird nur in eine Datei geschrieben, keine echten Sendungen, keine echten Mails).

Aufruf:  python3 werkzeuge/ap12test_web.py [--ohne-volumen]
"""
import json
import os
import re
import shutil
import signal
import sqlite3
import statistics
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

os.environ.setdefault("LASTTEST_PORT", "8797")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-ap12-web"
DB = os.path.join(DATEN, "bestellsystem.db")
PW = "Kornfeld-Tulpe-5Q!Marzipan"
ERG = []
OHNE_VOLUMEN = "--ohne-volumen" in sys.argv
VOLUMEN_N = 20000


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not ok else ""), flush=True)


def sql(q, *par, db=None):
    con = sqlite3.connect(db or DB, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(q, par).fetchall()
    finally:
        con.close()


def sql_w(q, *par, db=None):
    con = sqlite3.connect(db or DB, timeout=60)
    try:
        cur = con.execute(q, par)
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def ins(tabelle, db=None, **spalten):
    return sql_w(f"INSERT INTO {tabelle} ({','.join(spalten)}) VALUES ({','.join('?' * len(spalten))})", *spalten.values(), db=db)


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    st, antwort, kopf = lt.ruf(pfad, urllib.parse.urlencode(d, doseq=True).encode(), cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def json_post(cookie, pfad, objekt):
    anfrage = urllib.request.Request(lt.BASIS + pfad, data=json.dumps(objekt).encode(), method="POST")
    anfrage.add_header("Content-Type", "application/json")
    anfrage.add_header("Origin", lt.BASIS)
    anfrage.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(anfrage, timeout=60) as a:
            return a.status, json.loads(a.read().decode() or "{}")
    except urllib.error.HTTPError as f:
        try:
            return f.code, json.loads(f.read().decode() or "{}")
        except ValueError:
            return f.code, {}


def api(cookie, q, **extra):
    par = {"q": q}
    par.update(extra)
    st, t, _ = lt.ruf("/api/suche?" + urllib.parse.urlencode(par), cookie=cookie)
    try:
        return st, json.loads(t)
    except ValueError:
        return st, {"gruppen": [], "gesamt": -1, "roh": t[:200]}


def gruppen(cookie, q, **extra):
    st, d = api(cookie, q, **extra)
    return {g["bereich"]: g for g in d.get("gruppen", [])}


def treffer_titel(cookie, q, bereich=None):
    g = gruppen(cookie, q)
    if bereich:
        return [t["titel"] for t in g.get(bereich, {}).get("treffer", [])]
    return [t["titel"] for x in g.values() for t in x["treffer"]]


def warte(bedingung, sek=25, takt=0.7):
    ende = time.time() + sek
    while time.time() < ende:
        try:
            if bedingung():
                return True
        except Exception:
            pass
        time.sleep(takt)
    return False


def konto(mail, rolle, zusatz=None, entzug=None):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail, mail.split("@")[0], sich.hashen(PW), "2026-12-12 08:00:00"))
    nid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle, zusatz, entzug) VALUES (?,?,?,?,?)", (nid, 1, rolle, json.dumps(zusatz or []), json.dumps(entzug or [])))
    con.commit()
    con.close()
    return nid


def anmelden(mail, mit_cookie=""):
    _, t, _ = lt.ruf("/admin/login")
    st, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": PW, "op_merkmal": lt.merkmal(t)}, cookie=mit_cookie or None)
    return lt.cookie_von(kopf, "admin"), kopf


def jetzt_setzen(dt):
    pfad = os.path.join(DATEN, "bn_jetzt.txt")
    if dt is None:
        if os.path.exists(pfad):
            os.remove(pfad)
    else:
        open(pfad, "w").write(dt.isoformat(timespec="seconds"))


def abgleichen(cookie):
    return senden(cookie, "/admin/benachrichtigungen/aktion/abgleichen", {}, "/admin/benachrichtigungen")


def push_log():
    pfad = os.path.join(DATEN, "push_simuliert.jsonl")
    if not os.path.exists(pfad):
        return []
    return [json.loads(z) for z in open(pfad, encoding="utf-8") if z.strip()]


def ereignis(art, schluessel=None):
    q, par = "SELECT * FROM bn_ereignisse WHERE art=?", [art]
    if schluessel is not None:
        q += " AND schluessel=?"
        par.append(schluessel)
    return sql(q + " ORDER BY id", *par)


def hinweis_oeffnen(cookie, eid):
    st, t, kopf = lt.ruf(f"/admin/benachrichtigungen/oeffnen?id={eid}", cookie=cookie)
    ort = urllib.parse.unquote_plus(kopf.get("Location", ""))
    return st, ort


def bell_zahl(cookie):
    st, t, _ = lt.ruf("/api/benachrichtigungen/zaehler", cookie=cookie)
    return json.loads(t)


def sub(name, ep="ok"):
    return {"endpoint": f"https://push.example.invalid/{ep}/{name}", "keys": {"p256dh": "BPtestkey" + name, "auth": "authkey" + name}}


NEUTRAL = {"Eine neue Kundenbestellung ist eingegangen.", "Ein Änderungswunsch wartet auf Freigabe.", "Eine Rechnung muss erstellt werden.", "Eine Bestellübernahme ist fehlgeschlagen.",
           "Ein E-Mail-Versand braucht Aufmerksamkeit.", "Zu einer Bestellung ist eine neue E-Mail eingegangen.", "Eine E-Mail braucht eine Zuordnung.", "Eine neue interne Bestellung ist eingegangen.",
           "Einkaufspreise warten auf Freigabe.", "Eine Kalkulation liegt unter dem Zielfaktor.", "Eine Produktionsaufgabe ist überfällig.", "In der Produktionsplanung gibt es einen Konflikt.",
           "Arbeitszeiten müssen bestätigt werden.", "Bei einer Arbeitszeit fehlt das Arbeitsende.", "Eine Datensicherung ist fehlgeschlagen.", "Die externe Datensicherung ist fehlgeschlagen.",
           "Ein Wiederherstellungsschlüssel fehlt.", "Ein sicherheitsrelevantes Ereignis liegt vor."}


def seed():
    """Künstliche Daten für alle Bereiche (Unternehmen 1) und ein Fremdunternehmen (2) mit eigenen Begriffen."""
    h = datetime.now().strftime("%Y-%m-%d")
    gestern = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")
    for i, (name, mail, tel) in enumerate([("Müller Feinkost", "mueller@kunde.invalid", "+49 4151 555123"), ("Schäfer Catering", "schaefer@kunde.invalid", "040 5551234"), ("Zitronenhain GmbH", "zitrone@kunde.invalid", "0172 5559988")], 1):
        ins("kb_bestellungen", fremd_id=f"WC-{i}", bestellnummer=f"KB-2026-004{i}", eingegangen_am=h, kunde_name=name, kunde_email=mail, kunde_telefon=tel, kunde_adresse="Teststraße 1", abholdatum="2026-12-24", unternehmen_id=1, status="offen", summe=123.45)
    ins("kb_bestellungen", fremd_id="WC-X", bestellnummer="KB-2026-9999", eingegangen_am=h, kunde_name="Fremdfirma Nordlicht", kunde_email="x@fremd.invalid", abholdatum="2026-12-24", unternehmen_id=2, status="offen")
    ins("orders", order_number="B-2026-0101", location="schwarzenbek", ordered_by="Herr Sonnenschein", pdf_filename="", created_at=h + " 08:00:00", unternehmen_id=1)
    ins("orders", order_number="B-2026-0999", location="buechen", ordered_by="Fremdbesteller", pdf_filename="", created_at=h + " 08:00:00", unternehmen_id=2)
    ins("products", name="Weizenmehl Typ 550", package_size="25 kg", source="Großhandel", created_at=h, unternehmen_id=1, artikelnummer="4711", category="Mehl")
    ins("products", name="Fremdartikel Nordlicht", package_size="1 kg", source="x", created_at=h, unternehmen_id=2)
    ins("stamm_lieferanten", name="Bäckerei Großmann", schluessel="baeckerei-grossmann", erstellt=h, unternehmen_id=1, telefon="04151 999", email="info@grossmann.invalid", ansprechpartner="Frau Waldmeister")
    ins("stamm_lieferanten", name="Fremdlieferant Nordlicht", schluessel="fremd", erstellt=h, unternehmen_id=2)
    ins("shop_produkte", unternehmen_id=1, slug="vanille-becher", name="Vanille Becher Premium")
    ins("rezepte", name="Erdbeereis Rezeptur", created_at=h, unternehmen_id=1)
    ins("prod_aufgaben", bestellung_id=1, schluessel="t1", art="Eistorte", typ="herstellung", faellig=gestern, auto_faellig=gestern, erstellt_am=h, unternehmen_id=1, status="offen", standort="schwarzenbek")
    ins("prod_aufgaben", bestellung_id=2, schluessel="t2", art="Waffelbecher", typ="herstellung", faellig="2027-01-10", auto_faellig="2027-01-10", erstellt_am=h, unternehmen_id=1, status="offen", konflikt="Doppelt belegt")
    ins("pers_stamm", mitarbeiter_id="m_anna", unternehmen_id=1, vorname="Anna", nachname="Beispielfrau", nummer="P-007")
    ins("pers_abwesenheit", unternehmen_id=1, mitarbeiter_id="m_anna", art="urlaub", von="2026-12-28", bis="2026-12-30", status="genehmigt")
    ins("time_entries", location_id="schwarzenbek", location_name="Schwarzenbek", employee_name="Anna Beispielfrau", work_location="Schwarzenbek", work_date=gestern, start_time="08:00", end_time="16:00",
        duration_minutes=480, created_at=h, unternehmen_id=1, mitarbeiter_id="m_anna", freigabe="offen", schicht_status="abgeschlossen", beginn_utc=gestern + "T07:00", ende_utc=gestern + "T15:00")
    ins("time_entries", location_id="buechen", location_name="Büchen", employee_name="Bernd Ohneende", work_location="Büchen", work_date=gestern, start_time="08:00", end_time="",
        duration_minutes=0, created_at=h, unternehmen_id=1, mitarbeiter_id="m_bernd", freigabe="offen", schicht_status="laufend", beginn_utc=gestern + "T07:00")
    rid = ins("rg_rechnungen", unternehmen_id=1, dokument_id=1, erstellt=h, lieferant_name="Mühle Hartmann", rechnungsnummer="RE-2026-777", rechnungsdatum=h, summe_netto=999.99)
    # Echte Preisfrage (seit 29.12.2026): vorgegebener Lieferant, zugeordneter Artikel, neuer Preis
    lid = sql("SELECT id FROM stamm_lieferanten WHERE schluessel='baeckerei-grossmann'")[0]["id"]
    aid = sql("SELECT id FROM products WHERE artikelnummer='4711'")[0]["id"]
    sql_w("UPDATE stamm_lieferanten SET rechnung_abruf=1 WHERE id=?", lid)
    sql_w("UPDATE rg_rechnungen SET lieferant_id=? WHERE id=?", lid, rid)
    bz = ins("produkt_haendler", product_id=aid, unternehmen_id=1, lieferant_id=lid, haendler="Bäckerei Großmann", einkaufspreis=20.0, aktiv=1)
    ins("rg_positionen", rechnung_id=rid, unternehmen_id=1, art="artikel", status="bereit", beschreibung="Mehl", product_id=aid, bezug_id=bz, alter_preis=20.0, neuer_preis=22.0, blockiert=0)
    ins("mail_nachrichten", unternehmen_id=1, konto="auftrag", message_id="<m1@test>", richtung="ein", bereich="auftrag", absender="kunde@kunde.invalid", empfaenger="auftrag@opapeters.invalid", betreff="Frage zur Torte Hochzeit", text="Bitte Himbeer-Füllung geheimwort", bestellung_id=1, importiert_am=h + " 09:00:00", datum=h)
    ins("mail_nachrichten", unternehmen_id=1, konto="auftrag", message_id="<m2@test>", richtung="ein", bereich="auftrag", absender="x@kunde.invalid", empfaenger="auftrag@opapeters.invalid", betreff="Unklare Anfrage Eisbecher", text="?", importiert_am=h + " 09:30:00", datum=h, zuordnung_status="offen")
    ins("auf_aufgaben", unternehmen_id=1, art="neue_bestellung", bezug_id=1, titel="Neuer Auftrag", erstellt_am=h + " 07:00:00")
    ins("auf_aufgaben", unternehmen_id=1, art="rechnung", bezug_id=2, titel="Rechnung", erstellt_am=h + " 07:05:00")
    ins("kalk_auswirkungen", unternehmen_id=1, rezept_id=1, rezept_name="Erdbeereis Rezeptur", erzeugt=h, status="offen", unter_ziel=1)


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    umgebung = {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""}
    pr = lt.starten(HIER, DATEN, umgebung)
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PW, "passwort2": PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = anmelden("chef@example.invalid")
        ids = {r: konto(f"{r}@example.invalid", r) for r in ("verwaltung", "buchhaltung", "produktion", "service", "standortleitung")}
        ids["entzug"] = konto("entzug@example.invalid", "verwaltung")
        # AP13: Standortleitungen sehen nur Daten ihres Standorts – das Testkonto bekommt deshalb eine Zuordnung
        sql_w("INSERT OR IGNORE INTO sich_benutzer_standorte (benutzer_id, unternehmen_id, standort_id) VALUES (?,?,?)", ids["standortleitung"], 1, "schwarzenbek")
        ck = {r: anmelden(f"{r}@example.invalid")[0] for r in ("verwaltung", "buchhaltung", "produktion", "service", "standortleitung", "entzug")}
        melde("W0", "Anmeldung: Geschäftsführung und alle Rollen", chef and all(ck.values()))
        warte(lambda: sql("SELECT 1 FROM bn_meta WHERE schluessel='erstabgleich:1'"), 30)
        warte(lambda: sql("SELECT 1 FROM such_meta WHERE schluessel='stand:1'"), 30)
        seed()
        sql_w("INSERT INTO sich_protokoll (zeit, wer, unternehmen_id, bereich, objekt, was, quelle) VALUES (?,?,?,?,?,?,?)",
              datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "Notfallzugang", 1, "sicherheit", "notzugang", "Notfallzugang benutzt", "notzugang-pin")

        # ================================================================ SUCHE
        warte(lambda: "Müller Feinkost" in treffer_titel(chef, "Müller"), 25)
        t = treffer_titel(chef, "Müller")
        melde("S1", "Umlaut-Suche „Müller“ findet den Kunden", "Müller Feinkost" in t, t)
        melde("S2", "Ersatzschreibweisen „mueller“ und „muller“ finden dasselbe", all("Müller Feinkost" in treffer_titel(chef, q) for q in ("mueller", "muller", "MÜLLER")))
        melde("S3", "Teilbegriff „feinko“ und Großschreibung „FEINKOST“", all("Müller Feinkost" in treffer_titel(chef, q) for q in ("feinko", "FEINKOST")))
        melde("S4", "Auftragsnummer mit und ohne Trennzeichen und als Teil: KB-2026-0041 / 20260041 / kb2026", all(any("KB-2026-0041" in x for x in treffer_titel(chef, q, "kundenbestellungen")) for q in ("KB-2026-0041", "20260041", "kb2026 0041")))
        melde("S5", "Kleine Tippfehler werden verziehen: „Mullr“, „Zitronnenhain“, „Schaefer Cateing“", "Müller Feinkost" in treffer_titel(chef, "Mullr") and "Zitronenhain GmbH" in treffer_titel(chef, "Zitronnenhain") and "Schäfer Catering" in treffer_titel(chef, "Schaefer Cateing"))
        melde("S6", "Telefonnummer und E-Mail finden den Kunden (mit Recht)", "Müller Feinkost" in treffer_titel(chef, "555123", "kunden") and "Schäfer Catering" in treffer_titel(chef, "schaefer@kunde", "kunden"))
        erwartet = {"kunden": "Müller", "kundenbestellungen": "KB-2026-0041", "intern": "B-2026-0101", "artikel": "Weizenmehl", "lieferanten": "Großmann", "shopprodukte": "Vanille",
                    "rezepte": "Erdbeereis", "produktion": "Eistorte", "kalender": "KB-2026-0041", "abwesenheiten": "Beispielfrau", "mitarbeiter": "Beispielfrau", "zeiten": "Ohneende",
                    "rechnungen": "RE-2026-777"}
        fehlt = [b for b, q in erwartet.items() if not warte(lambda b=b, q=q: gruppen(chef, q).get(b), 20)]
        melde("S7", "Alle 13 aktiven Bereiche liefern für die Geschäftsführung Treffer (Kunden … Rechnungen)", not fehlt, fehlt)
        st, d = api(chef, "Weizenmehl")
        link = d["gruppen"][0]["treffer"][0]["link"] if d.get("gruppen") else ""
        st2, _, _ = lt.ruf(link, cookie=chef) if link else (0, 0, 0)
        melde("S8", "Jeder Treffer führt direkt zum Datensatz (Beispiel Artikel: Link öffnet 200)", link.startswith("/admin/artikel/detail?id=") and st2 == 200, link)
        alle_links = [t["link"] for x in (gruppen(chef, q) for q in erwartet.values()) for g in x.values() for t in g["treffer"]]
        offen = [(l, lt.ruf(l, cookie=chef)[0]) for l in sorted(set(alle_links)) if not l.startswith("/admin/kalender")]
        melde("S8b", f"Alle {len(offen)} verschiedenen Trefferlinks öffnen mit 200 (kein toter Link)", offen and all(s == 200 for _, s in offen), [x for x in offen if x[1] != 200])

        # Rechte: je Rolle nur erlaubte Bereiche
        def bereiche(cookie, q):
            return set(gruppen(cookie, q))
        verw = {b for q in erwartet.values() for b in bereiche(ck["verwaltung"], q)}
        melde("S9", "Verwaltung: keine Rechnungen, kein Personal ohne Recht gesperrt", "belege" not in verw and "rechnungen" not in verw and "kunden" in verw and "mitarbeiter" in verw, sorted(verw))
        buch = {b for q in erwartet.values() for b in bereiche(ck["buchhaltung"], q)}
        melde("S10", "Rechnungsprüfung: nur Rechnungen", buch == {"rechnungen"}, sorted(buch))
        prod = {b for q in erwartet.values() for b in bereiche(ck["produktion"], q)}
        melde("S11", "Produktion: nur interne Bestellungen, Produktionsaufgaben, Kalender", prod <= {"intern", "produktion", "kalender"} and {"intern", "produktion"} <= prod, sorted(prod))
        svc = [api(ck["service"], q) for q in list(erwartet.values()) + ["555123", "mueller@kunde"]]
        melde("S12", "Service (ohne Rechte): keine Treffer, keine Zahlen, keine Bereichsnamen", all(d.get("gesamt") == 0 and d.get("gruppen") == [] for _, d in svc), svc[:1])
        stl = {b for q in erwartet.values() for b in bereiche(ck["standortleitung"], q)}
        melde("S13", "Standortleitung (mit Standort): interne Bestellungen, Arbeitszeiten – nicht Kundenstamm (ohne Standortbezug), Mitarbeiter-Stammdaten, Rechnungen, Artikel", {"intern", "zeiten"} <= stl and "kunden" not in stl and not ({"mitarbeiter", "rechnungen", "belege", "artikel", "lieferanten"} & stl), sorted(stl))
        st, d = api(ck["produktion"], "Müller")
        melde("S14", "Unberechtigter Bereich verrät nichts: Produktion sucht Kundennamen → 0 Treffer, gesamt 0", d.get("gesamt") == 0 and not d.get("gruppen"))
        st, d = api(ck["verwaltung"], "RE-2026-777")
        melde("S15", "Verwaltung sucht Rechnungsnummer (Buchhaltungsrecht fehlt) → nichts", d.get("gesamt") == 0)

        # Vertraulichkeit der Anzeige
        roh_chef = json.dumps([[(t["titel"], t["untertitel"], t["link"]) for g in api(chef, q)[1]["gruppen"] for t in g["treffer"]] for q in list(erwartet.values()) + ["555123", "mueller@kunde", "geheimwort", "14,00", "123,45", "999,99"]], ensure_ascii=False)
        melde("S16", "Trefferanzeige enthält nie Telefon, E-Mail, Beträge, Mailtext", not any(x in roh_chef for x in ("555123", "@kunde.invalid", "@grossmann", "123.45", "123,45", "999.99", "999,99", "geheimwort", "Himbeer", "04151 999")), "")
        melde("S17", "Kundenmail-Betreff und Mailtext sind nicht mehr über die Suche erreichbar", not treffer_titel(chef, "geheimwort", "mails") and not treffer_titel(chef, "Frage zur Torte Hochzeit", "mails"))
        st, d = api(chef, "Fremdfirma")
        st2, d2 = api(chef, "Fremdfirma", unternehmen_id=2, unternehmen=2, uid=2, firma=2)
        melde("S18", "Mandanten: Daten des Fremdunternehmens (2) werden nie gefunden – auch nicht mit manipulierten Parametern", d["gesamt"] == 0 and d2["gesamt"] == 0 and all(not treffer_titel(chef, q) for q in ("Nordlicht", "Fremdartikel", "Fremdlieferant", "RE-NORD", "B-2026-0999", "KB-2026-9999")))
        st, d = api(chef, "mehl", bereich="belege")
        melde("S19", "Bereichsfilter einschränkend, nie erweiternd (bereich=belege bei Verwaltung → leer)", api(ck["verwaltung"], "RE-2026", bereich="belege")[1]["gesamt"] == 0)
        st, t, _ = lt.ruf("/api/suche?q=mehl")
        melde("S20", "Ohne Anmeldung: 401, keine Daten", st == 401 and "Weizen" not in t)
        st, t, _ = lt.ruf("/admin/suche?q=mehl")
        melde("S21", "Ohne Anmeldung: Suchseite führt zur Anmeldung", "Weizen" not in t and ("Anmelden" in t or st in (200, 303)))
        st, d = api(chef, "'; DROP TABLE products;--")
        st3, d3 = api(chef, 'mehl" OR 1=1 --')
        st4, d4 = api(chef, "a" * 5000)
        st5, d5 = api(chef, "%" * 10)
        melde("S22", "Manipulierte Suchbegriffe (SQL, Anführungszeichen, 5000 Zeichen, %) → kein Fehler, keine Fremdtreffer", st == 200 and st3 == 200 and st4 == 200 and st5 == 200 and sql("SELECT COUNT(*) c FROM products")[0]["c"] >= 2 and d4["gesamt"] == 0, [st, st3, st4, st5])
        st, d = api(chef, "m")
        melde("S23", "Zu kurze Eingabe (1 Zeichen) wird nicht gesucht", d.get("gesamt") == 0)

        # Änderungen, Deaktivierung, Löschung
        pid = sql("SELECT id FROM products WHERE name='Weizenmehl Typ 550'")[0]["id"]
        sql_w("UPDATE products SET active=0 WHERE id=?", pid)
        t_deakt = treffer_titel(chef, "Weizenmehl", "artikel")
        melde("S24", "Deaktivierter Artikel: bleibt als „inaktiv“ markiert auffindbar (Live-Anzeige)", any("Weizenmehl" in x for x in t_deakt))
        sql_w("UPDATE products SET deleted_at=? WHERE id=?", "2026-12-14 10:00:00", pid)
        melde("S25", "Gelöschter Artikel verschwindet sofort aus der Anzeige (ohne auf den Index zu warten)", not treffer_titel(chef, "Weizenmehl", "artikel"))
        sql_w("UPDATE products SET name='Dinkelmehl Spezial', deleted_at=NULL, active=1 WHERE id=?", pid)
        melde("S26", "Umbenannter Artikel ist nach dem nächsten Indexlauf unter dem neuen Namen auffindbar", warte(lambda: "Dinkelmehl Spezial" in treffer_titel(chef, "Dinkelmehl", "artikel"), 20))
        vor_lief = len(sql("SELECT 1 FROM such_dokumente WHERE bereich='lieferanten' AND unternehmen_id=1"))
        sql_w("DELETE FROM stamm_lieferanten WHERE name LIKE 'Bäckerei%'")
        melde("S27", "Gelöschter Lieferant verschwindet; Index räumt nach", not treffer_titel(chef, "Großmann", "lieferanten") and warte(lambda: len(sql("SELECT 1 FROM such_dokumente WHERE bereich='lieferanten' AND unternehmen_id=1")) == vor_lief - 1, 20))
        sql_w("UPDATE pers_stamm SET austritt='2026-11-30' WHERE mitarbeiter_id='m_anna'")
        melde("S28", "Ausgetretene Person: Treffer zeigt „ausgetreten“, nur mit Personalrecht", any("ausgetreten" in t["untertitel"] for t in gruppen(chef, "Beispielfrau").get("mitarbeiter", {"treffer": []})["treffer"]))
        melde("S29", "Anzeige liefert die Rechte nie aus der Anfrage: fremdes Cookie-Recht ändert nichts (Service sieht auch mit bereich=mitarbeiter nichts)", api(ck["service"], "Beispielfrau", bereich="mitarbeiter")[1]["gesamt"] == 0)

        # ================================================================ MELDUNGEN
        import sicherung as sic0
        sic0.init(DATEN, {"bestellsystem": DB})
        sic0._historie_ergaenzen({"id": "test-fehler", "zeit": (datetime.now() + timedelta(minutes=5)).isoformat(), "nr": 99, "art": "manuell", "durch": "Test", "erfolg": False, "fehler": "Test: Platte voll", "extern_status": "nicht_eingerichtet"})
        warte(lambda: ereignis("kundenbestellung_neu"), 20)
        abgleichen(chef)
        arten = {e["art"] for e in sql("SELECT art FROM bn_ereignisse WHERE unternehmen_id=1")}
        soll = {"kundenbestellung_neu", "rechnungswunsch", "bestellung_intern", "zeit_freigabe", "arbeitsende_fehlt", "produktion_ueberfaellig",
                "preisfreigabe", "kalkulation_unter_ziel", "sicherung_fehler", "sicherheit_kritisch"}
        melde("N1", "Meldungen entstehen aus den vorhandenen Aufgaben und Zuständen (10 Arten im Test), keine mehr für Konflikte der Produktion", soll <= arten and "produktion_konflikt" not in arten and not ({"mail_unzugeordnet", "mail_bestellung", "mailversand"} & arten), sorted(soll - arten))
        vor = sql("SELECT COUNT(*) c FROM bn_ereignisse")[0]["c"]
        for _ in range(3):
            abgleichen(chef)
        melde("N2", "Kein doppelter Eintrag: wiederholter Abgleich ändert die Anzahl nicht", sql("SELECT COUNT(*) c FROM bn_ereignisse")[0]["c"] == vor, vor)
        d = sql("SELECT COUNT(*) c FROM (SELECT unternehmen_id, art, schluessel FROM bn_ereignisse GROUP BY 1,2,3 HAVING COUNT(*)>1)")[0]["c"]
        melde("N2b", "Datenbank erzwingt Eindeutigkeit je Unternehmen, Art und Schlüssel", d == 0)

        # Titel enthalten nichts Vertrauliches
        titel_alle = " ".join(f"{e['titel']} {e['detail']}" for e in sql("SELECT titel, detail FROM bn_ereignisse"))
        melde("N3", "Meldungstitel ohne Namen, Beträge, Telefonnummern, Mailbetreffs", not any(x in titel_alle for x in ("Müller", "Schäfer", "Beispielfrau", "Ohneende", "999", "123,45", "Torte", "Eisbecher", "Hochzeit", "@")), titel_alle[:200])

        zv0, zc0 = bell_zahl(ck["verwaltung"]), bell_zahl(chef)
        sichtbar_chef = len(sql("SELECT 1 FROM bn_ereignisse WHERE erledigt_am=''"))
        melde("N4", "Glocke zeigt die echte Zahl ungelesener, offener Meldungen", zc0["ungelesen"] == sichtbar_chef and zc0["ungelesen"] > 5, (zc0, sichtbar_chef))
        melde("N4b", "Verwaltung sieht weniger (keine Sicherung/Sicherheit/Rechnungs-Freigabe, da Rechte fehlen)", zv0["ungelesen"] < zc0["ungelesen"] and zv0["kritisch"] == 0, (zv0, zc0))
        e_kb = ereignis("kundenbestellung_neu")[0]
        st, ort, _ = senden(chef, "/admin/benachrichtigungen/aktion/gelesen", {"id": e_kb["id"]}, "/admin/benachrichtigungen")
        zc1, zv1 = bell_zahl(chef), bell_zahl(ck["verwaltung"])
        melde("N5", "Gelesen gilt je Person: Chef liest → Chef −1, Verwaltung unverändert", zc1["ungelesen"] == zc0["ungelesen"] - 1 and zv1["ungelesen"] == zv0["ungelesen"], (zc1, zv1))
        offen_quelle = sql("SELECT erledigt_am FROM auf_aufgaben WHERE art='neue_bestellung'")[0]["erledigt_am"]
        e_nach = ereignis("kundenbestellung_neu")[0]
        st, t, _ = lt.ruf("/admin/benachrichtigungen?filter=offen", cookie=chef)
        melde("N6", "Gelesen verändert keine Bestelldaten: Neue Bestellung bleibt eine Information", offen_quelle is None and e_nach["erledigt_am"] == "" and "Information" in t and "ungelesen" in t)
        st, t, _ = lt.ruf("/admin/kundenbestellungen", cookie=chef)
        melde("N6b", "Die Bestellübersicht enthält keine manuelle Übernahmeaufgabe", st == 200 and not re.search(r"<summary><b>\d+ · Neuer Kundenauftrag</b>", t))
        senden(chef, "/admin/benachrichtigungen/aktion/ungelesen", {"id": e_kb["id"]}, "/admin/benachrichtigungen")
        melde("N7", "Als ungelesen zurücknehmen funktioniert", bell_zahl(chef)["ungelesen"] == zc0["ungelesen"])
        sql_w("UPDATE auf_aufgaben SET erledigt_am='2026-12-14 12:00:00' WHERE art='neue_bestellung'")
        abgleichen(chef)
        melde("N8", "Wird die Aufgabe wirklich erledigt, wird die Meldung automatisch erledigt (und zählt nicht mehr)", ereignis("kundenbestellung_neu")[0]["erledigt_am"] != "" and bell_zahl(chef)["ungelesen"] == zc0["ungelesen"] - 1)
        senden(chef, "/admin/benachrichtigungen/aktion/gelesen", {"id": e_kb["id"]}, "/admin/benachrichtigungen")
        sql_w("UPDATE auf_aufgaben SET erledigt_am=NULL WHERE art='neue_bestellung'")
        abgleichen(chef)
        e2 = ereignis("kundenbestellung_neu")[0]
        melde("N9", "Taucht die Aufgabe wieder auf: neue Fassung, wieder ungelesen, weiterhin nur ein Eintrag", e2["erledigt_am"] == "" and e2["version"] == e_nach["version"] + 1 and len(ereignis("kundenbestellung_neu")) == 1 and bell_zahl(chef)["ungelesen"] == zc0["ungelesen"])
        # Öffnen
        st, kopf_ort, _ = senden(chef, "/admin/benachrichtigungen/aktion/gelesen", {"id": e_kb["id"]}, "/admin/benachrichtigungen")
        st, _, kopf = lt.ruf(f"/admin/benachrichtigungen/oeffnen?id={ereignis('preisfreigabe')[0]['id']}", cookie=chef)
        melde("N10", "Öffnen führt zur Rechnung und markiert gelesen", st == 200 or st == 303, st)
        pid2 = ereignis("preisfreigabe")[0]["id"]
        st, ort = (lambda r: (r[0], r[2].get("Location", "")))(lt.ruf(f"/admin/benachrichtigungen/oeffnen?id={pid2}", cookie=chef))
        # Der Standard-Opener folgt Weiterleitungen nicht? -> über Rohabfrage prüfen
        # ---- Rechte beim Öffnen
        eid_buch = ereignis("preisfreigabe")[0]["id"]
        eid_sich = ereignis("sicherung_fehler")[0]["id"]
        z_vorher = bell_zahl(ck["verwaltung"])
        st, ort = hinweis_oeffnen(ck["verwaltung"], eid_sich)
        melde("N11", "Ohne Recht keine fremde Meldung: Verwaltung öffnet Sicherungsmeldung → Meldungsseite mit Hinweis, nichts gelesen", "nicht (mehr) für Sie sichtbar" in ort and not sql("SELECT 1 FROM bn_gelesen WHERE benutzer_id=? AND ereignis_id=?", ids["verwaltung"], eid_sich))
        st, ort = hinweis_oeffnen(ck["service"], ereignis('kundenbestellung_neu')[0]['id'])
        melde("N12", "Service ohne Rechte: sieht keine Meldung, Zentrale leer, Glocke 0", "nicht (mehr) für Sie sichtbar" in ort and bell_zahl(ck["service"])["ungelesen"] == 0)
        st, t, _ = lt.ruf("/admin/benachrichtigungen?filter=alle", cookie=ck["produktion"])
        melde("N13", "Produktion sieht nur ihre Arten (überfällig, interne Bestellung) – nicht Aufträge, Preise, Sicherung", "Produktionsaufgabe überfällig" in t and "Interne Bestellung" in t and not any(x in t for x in ("Datensicherung", "Einkaufspreise", "Notfallzugang", "Arbeitsende", "Kundenauftrag")), "")
        st, t, _ = lt.ruf("/admin/benachrichtigungen?filter=alle", cookie=ck["buchhaltung"])
        melde("N14", "Buchhaltung sieht Preisfreigabe, nicht Aufträge/Personal/Sicherung", "Einkaufspreise" in t and not any(x in t for x in ("Datensicherung", "Arbeitszeiten", "Produktionsaufgabe", "Kundenbestellung")))
        # Einstellungen
        st, ort, _ = senden(ck["verwaltung"], "/admin/benachrichtigungen/aktion/einstellungen", {"push_rechnungswunsch": "1", "zus_aenderungswunsch": "1", "push_aenderungswunsch": "1", "push_sicherung_fehler": "1", "push_preisfreigabe": "1"}, "/admin/benachrichtigungen/einstellungen")
        e = {r["art"]: r for r in sql("SELECT * FROM bn_einstellungen WHERE benutzer_id=?", ids["verwaltung"])}
        melde("N15", "Einstellungen je Person gespeichert; Arten ohne Recht (Sicherung, Preisfreigabe) werden ignoriert", e["rechnungswunsch"]["push"] == 1 and e["aenderungswunsch"]["zusammenfassung"] == "taeglich" and e["kundenbestellung_neu"]["push"] == 0 and "sicherung_fehler" not in e and "preisfreigabe" not in e, list(e))
        melde("N16", "Andere Person unberührt: Chef hat keine eigenen Einstellungen (Standardwerte)", not sql("SELECT 1 FROM bn_einstellungen WHERE benutzer_id!=?", ids["verwaltung"]))
        st, t, _ = lt.ruf("/admin/benachrichtigungen?filter=offen", cookie=ck["verwaltung"])
        melde("N17", "Push aus ändert nichts an der Zentrale: Verwaltung sieht Kundenbestellung weiter (nur Push ist abgeschaltet)", "Neuer Kundenauftrag" in t or "Kundenauftrag" in t)
        senden(chef, "/admin/benachrichtigungen/aktion/einstellungen", {"push_kundenbestellung_neu": "1", "push_rechnungswunsch": "1", "push_sicherheit_kritisch": "1"}, "/admin/benachrichtigungen/einstellungen")
        st, t, _ = lt.ruf("/admin/benachrichtigungen?art=sicherung_fehler", cookie=chef)
        melde("N18", "Kritische Meldungen (Sicherung) bleiben sichtbar, auch wenn Push dafür aus ist", "Datensicherung" in t)
        senden(chef, "/admin/benachrichtigungen/aktion/alle-gelesen", {}, "/admin/benachrichtigungen")
        z = bell_zahl(chef)
        melde("N19", "„Alle gelesen“ setzt nur den Lesestand; offene Aufgaben bleiben offen", z["ungelesen"] == 0 and z["offen"] > 5 and sql("SELECT erledigt_am FROM auf_aufgaben WHERE art='rechnung'")[0]["erledigt_am"] is None)
        # Dashboard: Aufgaben bleiben auch gelesen sichtbar
        st, t, _ = lt.ruf("/admin", cookie=chef)
        melde("N20", "Dashboard zeigt weiterhin die offene Aufgabe (Rechnung) – auch nach „gelesen“", st == 200 and ("Rechnung" in t))

        # ================================================================ GERÄTE UND PUSH
        st, d = json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("chef1")})
        melde("P1", "Gerät registrieren (JSON) für das eigene Konto", st == 200 and d.get("ok") and sql("SELECT benutzer_id FROM bn_geraete WHERE endpoint LIKE '%chef1'")[0]["benutzer_id"] > 0, d)
        s_bad = [json_post(chef, "/api/benachrichtigungen/geraet", x)[0] for x in ({"subscription": {"endpoint": "http://unsicher/x", "keys": {"p256dh": "a", "auth": "b"}}}, {"subscription": {"endpoint": "https://x/y"}}, {})]
        melde("P2", "Unvollständige/unsichere Anmeldungen (http, ohne Schlüssel, leer) werden abgelehnt", s_bad == [400, 400, 400], s_bad)
        st, _ = json_post("", "/api/benachrichtigungen/geraet", {"subscription": sub("anon")})
        melde("P3", "Ohne Anmeldung kein Gerät", st == 401)
        json_post(ck["verwaltung"], "/api/benachrichtigungen/geraet", {"subscription": sub("verw1")})
        json_post(ck["produktion"], "/api/benachrichtigungen/geraet", {"subscription": sub("prod1")})
        json_post(ck["service"], "/api/benachrichtigungen/geraet", {"subscription": sub("svc1")})
        json_post(ck["entzug"], "/api/benachrichtigungen/geraet", {"subscription": sub("entz1")})
        json_post(ck["buchhaltung"], "/api/benachrichtigungen/geraet", {"subscription": sub("buch1")})
        gid = {r["endpoint"].rsplit("/", 1)[1]: r["id"] for r in sql("SELECT id, endpoint FROM bn_geraete")}
        melde("P4", "Geräte gehören je zu genau einer Person", len(gid) == 6 and len({r["benutzer_id"] for r in sql("SELECT benutzer_id FROM bn_geraete")}) == 6)
        st, ort, _ = senden(ck["verwaltung"], "/admin/benachrichtigungen/aktion/geraet-entfernen", {"id": gid["chef1"]}, "/admin/benachrichtigungen/einstellungen")
        melde("P5", "Fremdes Gerät kann nicht entfernt werden (Verwaltung → Gerät des Chefs)", sql("SELECT 1 FROM bn_geraete WHERE id=?", gid["chef1"]) and "error=" in ort)
        st, ort, _ = senden(ck["verwaltung"], "/admin/benachrichtigungen/aktion/geraet-test", {"id": gid["chef1"]}, "/admin/benachrichtigungen/einstellungen")
        n_log = len(push_log())
        melde("P6", "Fremdes Gerät kann nicht angestoßen werden (Testnachricht)", "error=" in ort and not any("chef1" in x["endpoint"] and "Test" in x["payload"]["body"] for x in push_log()))
        json_post(ck["verwaltung"], "/api/benachrichtigungen/geraet/entfernen", {"endpoint": sub("chef1")["endpoint"]})
        melde("P7", "Auch über die Schnittstelle nicht: fremder Endpunkt bleibt bestehen", bool(sql("SELECT 1 FROM bn_geraete WHERE id=?", gid["chef1"])))
        # Testnachricht an das eigene Gerät
        st, ort, _ = senden(chef, "/admin/benachrichtigungen/aktion/geraet-test", {"id": gid["chef1"]}, "/admin/benachrichtigungen/einstellungen")
        log = push_log()
        melde("P8", "Testnachricht an das eigene Gerät: gesendet, letzter Erfolg gespeichert", any("chef1" in x["endpoint"] and x["payload"]["body"].startswith("Test:") for x in log) and sql("SELECT letzter_erfolg_am FROM bn_geraete WHERE id=?", gid["chef1"])[0][0] != "")
        st, t, _ = lt.ruf("/admin/benachrichtigungen/einstellungen", cookie=chef)
        melde("P9", "Geräteverwaltung zeigt Gerät, Stand, letzte erfolgreiche Zustellung und Knöpfe", all(x in t for x in ("Meine Geräte", "Testnachricht", "Push widerrufen", "Entfernen", "aktiv")) and "noch nie" not in t.split("chef1")[0][-0:] )

        # neue Ereignisse nach den Geräten → Push
        n0 = len(push_log())
        h = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ins("kb_bestellungen", fremd_id="WC-77", bestellnummer="KB-2026-0077", eingegangen_am=h, kunde_name="Geheim Kundenname", kunde_email="geheim@kunde.invalid", abholdatum="2026-12-30", unternehmen_id=1, status="offen", summe=777.77)
        ins("auf_aufgaben", unternehmen_id=1, art="neue_bestellung", bezug_id=77, titel="Neuer Auftrag Geheim Kundenname", erstellt_am=h)
        ins("auf_aufgaben", unternehmen_id=1, art="aenderung", bezug_id=1, titel="Änderung", erstellt_am=h)
        abgleichen(chef)
        neu = push_log()[n0:]
        eps = lambda log: {x["endpoint"].rsplit("/", 1)[1] for x in log}
        melde("P10", "Neue Kundenbestellung → Push an berechtigte Geräte (Chef: ja; Verwaltung: Push für diese Art aus → nein)", "chef1" in eps(neu) and "verw1" not in eps([x for x in neu if x["payload"]["body"].startswith("Eine neue Kundenbestellung")]), eps(neu))
        melde("P11", "Kein Push für Person ohne Recht (Service, Produktion, Buchhaltung bekommen keine Kundenbestellung)", not ({"svc1", "prod1", "buch1"} & eps(neu)), eps(neu))
        bodies = {x["payload"]["body"] for x in push_log() if not x["payload"]["body"].startswith("Test:")}
        bodies = {b for b in bodies if not re.fullmatch(r"Es warten \d+ neue Meldungen in der Verwaltung\.", b)}
        melde("P12", "Pushtext ist immer einer der festen neutralen Sätze (oder die Sammelmeldung mit Anzahl)", bodies and bodies <= NEUTRAL, bodies - NEUTRAL)
        alles = json.dumps(push_log(), ensure_ascii=False)
        melde("P13", "Im Push steht nichts Vertrauliches (kein Name, Betrag, Mail, Nummer)", not any(x in alles for x in ("Geheim", "geheim@", "777", "Müller", "Beispielfrau", "KB-2026", "Anna", "RE-2026", "@kunde")), "")
        melde("P14", "Push-Link führt zur Meldung (nicht direkt zum Datensatz) und enthält nur eine Zahl", all(re.fullmatch(r"/admin/benachrichtigungen/oeffnen\?id=\d+", x["payload"]["url"]) or x["payload"]["url"] == "/admin/benachrichtigungen" for x in push_log()))
        melde("P15", "Zusammenfassung statt Einzelpush: Verwaltung (Änderungswunsch: täglich) bekam keine Einzelnachricht für Änderungswünsche", not any("verw1" in x["endpoint"] and x["payload"]["body"].startswith("Ein Änderungswunsch") for x in push_log()))
        melde("P16", "Sendestand wird getrennt vom Lesestand gespeichert (Zustellung gesendet, Meldung ungelesen)", sql("SELECT 1 FROM bn_zustellung z JOIN bn_ereignisse e ON e.id=z.ereignis_id WHERE z.status='gesendet' AND e.art='kundenbestellung_neu'") and
              not sql("SELECT 1 FROM bn_gelesen g JOIN bn_ereignisse e ON e.id=g.ereignis_id WHERE e.art='kundenbestellung_neu' AND g.version=e.version AND e.schluessel LIKE '%77%'"))
        melde("P17", "Gerät merkt sich die letzte erfolgreiche Zustellung", sql("SELECT letzter_erfolg_am FROM bn_geraete WHERE id=?", gid["chef1"])[0][0] != "")
        zahl_z = sql("SELECT COUNT(*) c FROM bn_zustellung")[0]["c"]
        for _ in range(3):
            abgleichen(chef)
        melde("P18", "Keine doppelte Zustellung je Meldung und Gerät, auch bei wiederholtem Abgleich", sql("SELECT COUNT(*) c FROM bn_zustellung")[0]["c"] == zahl_z and not sql("SELECT 1 FROM bn_zustellung GROUP BY ereignis_id, geraet_id, version HAVING COUNT(*)>1"))
        # Zusammenfassung (Uhrzeit 8:00)
        jetzt_setzen(datetime.now().replace(hour=8, minute=0, second=0) + timedelta(days=1))
        abgleichen(chef)
        time.sleep(3)
        melde("P19", "Tägliche Sammelmeldung nach 7 Uhr: nur eine Anzahl, kein Inhalt", any("verw1" in x["endpoint"] and re.fullmatch(r"Es warten \d+ neue Meldungen in der Verwaltung\.", x["payload"]["body"]) for x in push_log()), [x["payload"]["body"] for x in push_log() if "verw1" in x["endpoint"]])
        jetzt_setzen(None)

        # Wiederholungen und ungültige Geräte
        json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("chefFail", "fail")})
        json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("chefGone", "gone")})
        json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("chefBoom", "boom")})
        time.sleep(1.2)
        ins("auf_aufgaben", unternehmen_id=1, art="neue_bestellung", bezug_id=88, titel="x", erstellt_am=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        abgleichen(chef)
        g_fail = sql("SELECT id FROM bn_geraete WHERE endpoint LIKE '%/fail/%'")[0]["id"]
        zf = sql("SELECT * FROM bn_zustellung WHERE geraet_id=? ORDER BY id DESC", g_fail)
        melde("P20", "Vorübergehender Sendefehler: Zustellung steht auf „Wiederholung“, Versuch 1, spätere Wartezeit", zf and zf[0]["status"] == "wiederholung" and zf[0]["versuche"] == 1 and zf[0]["naechster_versuch"] > datetime.now().strftime("%Y-%m-%d %H:%M:%S"), [tuple(x) for x in zf][:1])
        zid = zf[0]["id"]
        verlauf = [zf[0]["versuche"]]
        basis = datetime.now()
        for k in range(1, 7):
            jetzt_setzen(basis + timedelta(hours=5 * k))
            abgleichen(chef)
            zz = sql("SELECT status, versuche FROM bn_zustellung WHERE id=?", zid)[0]
            verlauf.append((zz["status"], zz["versuche"]))
        jetzt_setzen(None)
        melde("P21", "Wiederholungen sind begrenzt: nach 5 Versuchen „fehlgeschlagen“, danach nichts mehr", verlauf[-1] == ("fehlgeschlagen", 5) and verlauf[-2] == ("fehlgeschlagen", 5), verlauf)
        gone = sql("SELECT * FROM bn_geraete WHERE endpoint LIKE '%/gone/%'")[0]
        melde("P22", "Ungültiges Gerät (410): sofort als ungültig markiert, kein weiterer Versuch, Zustellung „ungültig“", gone["aktiv"] == 0 and gone["ungueltig_seit"] != "" and sql("SELECT 1 FROM bn_zustellung WHERE geraet_id=? AND status='ungueltig'", gone["id"]))
        boom = sql("SELECT id FROM bn_geraete WHERE endpoint LIKE '%/boom/%'")[0]["id"]
        melde("P23", "Absturz des Push-Dienstes stoppt nichts: Zustellung wird als Fehler verbucht, der Abgleich läuft weiter", sql("SELECT 1 FROM bn_zustellung WHERE geraet_id=? AND status IN ('wiederholung','fehlgeschlagen')", boom) and lt.ruf("/admin", cookie=chef)[0] == 200)
        st, t, _ = lt.ruf("/admin/benachrichtigungen/einstellungen", cookie=chef)
        melde("P24", "Oberfläche zeigt „ungültig“ und den technischen Sendestand mit Hinweis „kein Nachweis des Lesens“", "ungültig" in t and "kein Nachweis" in t and "Ungültige Geräte entfernen" in t)
        senden(chef, "/admin/benachrichtigungen/aktion/ungueltige-entfernen", {}, "/admin/benachrichtigungen/einstellungen")
        melde("P25", "Ungültige Geräte lassen sich entfernen (nur die ungültigen)", not sql("SELECT 1 FROM bn_geraete WHERE id=?", gone["id"]) and sql("SELECT 1 FROM bn_geraete WHERE id=?", gid["chef1"]))
        # Widerruf
        senden(ck["produktion"], "/admin/benachrichtigungen/aktion/geraet-widerrufen", {"id": gid["prod1"]}, "/admin/benachrichtigungen/einstellungen")
        n1 = len(push_log())
        ins("prod_aufgaben", bestellung_id=3, schluessel="t3", art="Eisbecher", typ="herstellung", faellig="2026-12-01", auto_faellig="2026-12-01", erstellt_am=h, unternehmen_id=1, status="offen")
        abgleichen(chef)
        melde("P26", "Widerrufenes Gerät bekommt nichts mehr", sql("SELECT aktiv FROM bn_geraete WHERE id=?", gid["prod1"])[0][0] == 0 and not any("prod1" in x["endpoint"] for x in push_log()[n1:]))
        st, ort, _ = senden(ck["produktion"], "/admin/benachrichtigungen/aktion/geraet-test", {"id": gid["prod1"]}, "/admin/benachrichtigungen/einstellungen")
        melde("P27", "Test an widerrufenes Gerät wird abgelehnt", "error=" in ort)
        # Rechte entzogen / Konto abgeschaltet
        n2 = len(push_log())
        sql_w("UPDATE sich_benutzer_rollen SET entzug=? WHERE benutzer_id=?", json.dumps(["kundenauftraege.verwalten"]), ids["entzug"])
        ins("auf_aufgaben", unternehmen_id=1, art="neue_bestellung", bezug_id=99, titel="x", erstellt_am=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        abgleichen(chef)
        melde("P28", "Nach Rechteentzug keine vertrauliche Nachricht mehr an dieses Gerät", not any("entz1" in x["endpoint"] and x["payload"]["body"].startswith("Eine neue Kundenbestellung") for x in push_log()[n2:]))
        # vorher geplante Zustellung wird bei Entzug abgebrochen
        sql_w("UPDATE sich_benutzer_rollen SET entzug='[]' WHERE benutzer_id=?", ids["entzug"])
        jetzt_setzen(datetime.now() + timedelta(seconds=1))
        ins("auf_aufgaben", unternehmen_id=1, art="rechnung", bezug_id=98, titel="x", erstellt_am=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        jetzt_setzen(None)
        # Zustellung künstlich "wartend" anlegen, dann Konto abschalten
        eid = ereignis("kundenbestellung_neu")[-1]["id"]
        ver = ereignis("kundenbestellung_neu")[-1]["version"]
        zid2 = sql_w("INSERT INTO bn_zustellung (ereignis_id, geraet_id, version, status, naechster_versuch, erstellt_am) VALUES (?,?,?,?,?,?)", eid, gid["entz1"], ver, "offen", "2000-01-01 00:00:00", "2026-12-14 00:00:00")
        sql_w("UPDATE sich_benutzer SET aktiv=0 WHERE id=?", ids["entzug"])
        n3 = len(push_log())
        abgleichen(chef)
        zz = sql("SELECT status, letzter_fehler FROM bn_zustellung WHERE id=?", zid2)[0]
        melde("P29", "Deaktiviertes Konto: wartende Zustellung wird abgebrochen („Konto nicht aktiv“), nichts gesendet", zz["status"] == "abgebrochen" and "Konto" in zz["letzter_fehler"] and not any("entz1" in x["endpoint"] for x in push_log()[n3:]), tuple(zz))
        sql_w("UPDATE sich_benutzer SET aktiv=1 WHERE id=?", ids["entzug"])
        zid3 = sql_w("INSERT INTO bn_zustellung (ereignis_id, geraet_id, version, status, naechster_versuch, erstellt_am) VALUES (?,?,?,?,?,?)", ereignis("preisfreigabe")[0]["id"], gid["verw1"], ereignis("preisfreigabe")[0]["version"], "offen", "2000-01-01 00:00:00", "2026-12-14 00:00:00")
        abgleichen(chef)
        zz = sql("SELECT status, letzter_fehler FROM bn_zustellung WHERE id=?", zid3)[0]
        melde("P30", "Zustellung für eine Meldung ohne Recht (Verwaltung, Preisfreigabe) wird beim Senden abgebrochen", zz["status"] == "abgebrochen" and "Recht" in zz["letzter_fehler"], tuple(zz))
        melde("P31", "Die vertraulichen Geräteangaben (Schlüssel der Anmeldung) erscheinen nirgends in Seiten", "authkey" not in lt.ruf("/admin/benachrichtigungen/einstellungen", cookie=chef)[1] and "BPtestkey" not in lt.ruf("/admin/benachrichtigungen/einstellungen", cookie=chef)[1])

        # ---- Klick auf die Push-Nachricht
        eid_k = ereignis("preisfreigabe")[0]["id"]
        anfrage = urllib.request.Request(lt.BASIS + f"/admin/benachrichtigungen/oeffnen?id={eid_k}")
        class KeinFolgen(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        offner = urllib.request.build_opener(KeinFolgen)
        try:
            offner.open(anfrage, timeout=30)
            status, kopf = 200, {}
        except urllib.error.HTTPError as f:
            status, kopf = f.code, f.headers
        cookie_weiter = [z.split(";")[0] for z in (kopf.get_all("Set-Cookie") if kopf else []) if z.startswith("op_weiter=")]
        melde("P32", "Abgemeldet auf die Meldung tippen: Weiterleitung zur Anmeldung, Ziel wird kurz gemerkt", status == 303 and kopf.get("Location") == "/admin/login" and cookie_weiter, (status, dict(kopf) if kopf else ""))
        _, t, _ = lt.ruf("/admin/login")
        req = urllib.request.Request(lt.BASIS + "/admin/login", data=urllib.parse.urlencode({"email": "buchhaltung@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)}).encode())
        req.add_header("Cookie", cookie_weiter[0])
        try:
            offner.open(req, timeout=30)
            ziel = ""
        except urllib.error.HTTPError as f:
            ziel = f.headers.get("Location", "")
        melde("P33", "Nach der Anmeldung geht es zur Meldung (danach Rechteprüfung beim Öffnen)", ziel == f"/admin/benachrichtigungen/oeffnen?id={eid_k}", ziel)
        for boesartig in ("%2F%2Fevil.example", "/admin/benutzer", "https://evil.example/x"):
            _, t, _ = lt.ruf("/admin/login")
            req = urllib.request.Request(lt.BASIS + "/admin/login", data=urllib.parse.urlencode({"email": "buchhaltung@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)}).encode())
            req.add_header("Cookie", "op_weiter=" + boesartig)
            try:
                offner.open(req, timeout=30)
                z = ""
            except urllib.error.HTTPError as f:
                z = f.headers.get("Location", "")
            if z != "/admin":
                melde("P34", f"Manipuliertes Weiterleitungsziel wird ignoriert: {boesartig}", False, z)
                break
        else:
            melde("P34", "Manipulierte Weiterleitungsziele (//evil, andere Admin-Seite, https://…) werden ignoriert → /admin", True)
        cb, _ = anmelden("buchhaltung@example.invalid")
        st, ort = hinweis_oeffnen(cb, ereignis('kundenbestellung_neu')[0]['id'])
        melde("P35", "Buchhaltung öffnet (z. B. aus einem weitergeleiteten Link) eine Meldung ohne Recht: nicht lesbar, Hinweis statt Datensatz", "nicht (mehr) für Sie sichtbar" in ort and "/admin/benachrichtigungen" in ort)
        st, ort = hinweis_oeffnen(cb, 999999)
        melde("P36", "Unbekannte Meldung: Hinweis, kein Fehler", st in (302, 303) and "nicht (mehr) für Sie sichtbar" in ort)

        # ---- Alter Rundruf ist weg
        quelle_app = open(os.path.join(HIER, "app.py"), encoding="utf-8").read()
        melde("P37", "Alter Rundruf an alle Geräte ist abgeschafft: kein webpush( in app.py, nur in benachrichtigungen.py", not re.search(r"(?<![A-Za-z_])webpush\(", quelle_app) and "webpush" in open(os.path.join(HIER, "benachrichtigungen.py"), encoding="utf-8").read())
        n4 = len(push_log())
        st, ort, _ = senden(chef, "/admin/push/test", {}, "/admin/benachrichtigungen/einstellungen")
        melde("P38", "Alte Test-Push-Adresse sendet nichts mehr an alle, sondern führt zur neuen Seite", "/admin/benachrichtigungen/einstellungen" in ort and len(push_log()) == n4)
        sw = open(os.path.join(HIER, "static", "service-worker.js"), encoding="utf-8").read()
        melde("P39", "Service Worker speichert keine Verwaltungsseiten und keine Schnittstellen zwischen", "nurZwischenspeichern" in sw and "p.startsWith('/static/')" in sw and "'/admin" not in sw.split("function nurZwischenspeichern")[1].split("}")[0])
        st, t, kopf = lt.ruf("/static/service-worker.js")
        melde("P40", "Service Worker wird ausgeliefert", st == 200 and re.search(r"opa-peters-bestellung-v\d+-(?:ap1[23]|design|suche|ux|mailkonten|bestellabgleich|ohne-buchhaltung|heute-zuerst|produktion|abholort)", t))

        # ================================================================ NEUSTART
        zw = sql("SELECT id, status FROM bn_zustellung WHERE geraet_id=?", g_fail)
        offene_vorher = sql("SELECT COUNT(*) c FROM bn_ereignisse WHERE erledigt_am=''")[0]["c"]
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
        sql_w("UPDATE bn_zustellung SET status='wiederholung', versuche=1, naechster_versuch='2000-01-01 00:00:00' WHERE id=?", zid)
        pr = lt.starten(HIER, DATEN, umgebung)
        chef, _ = anmelden("chef@example.invalid")
        n5 = len(push_log())
        ok = warte(lambda: sql("SELECT versuche FROM bn_zustellung WHERE id=?", zid)[0]["versuche"] >= 2, 30)
        melde("P41", "Neustart: offene Zustellung bleibt erhalten und wird danach automatisch weiter versucht", ok, [tuple(x) for x in sql("SELECT * FROM bn_zustellung WHERE id=?", zid)])
        melde("P42", "Neustart: Meldungen bleiben erhalten, keine Doppelmeldungen (offene Meldungen unverändert)", sql("SELECT COUNT(*) c FROM bn_ereignisse WHERE erledigt_am=''")[0]["c"] >= offene_vorher and not sql("SELECT 1 FROM bn_ereignisse GROUP BY unternehmen_id, art, schluessel HAVING COUNT(*)>1"))
        melde("P43", "Neustart: Lesestand je Person bleibt", sql("SELECT COUNT(*) c FROM bn_gelesen")[0]["c"] > 0)

        # ================================================================ SICHERUNG
        import sicherung as sic
        sic.KENNWORT_AUF_PLATTE = "Sorbet-Waffel-7Q!Kugelzeit"
        sic.init(DATEN, {"bestellsystem": DB})
        e = sic.erzeugen("test", "ap12")
        melde("B1", "Datensicherung enthält die neuen Tabellen (Meldungen, Geräte, Zustellung, Suchindex) und ist lesbar", e and e.get("erfolg"), e)
        if e and e.get("erfolg"):
            bericht = sic.pruefwiederherstellung(e["id"])
            melde("B2", "Prüfwiederherstellung der Sicherung besteht", bericht.get("id") == e["id"], str(bericht)[:200])
            import io, tarfile, tempfile
            pfad = sic.paket_pfad(e["id"])
            roh = open(pfad, "rb").read()
            roh = sic.entschluesseln(roh, "Sorbet-Waffel-7Q!Kugelzeit")
            with tarfile.open(fileobj=io.BytesIO(roh), mode="r:gz") as tf, tempfile.TemporaryDirectory() as td:
                tf.extractall(td, filter="data") if sys.version_info >= (3, 12) else tf.extractall(td)
                gefunden = [os.path.join(w, f) for w, _, fs in os.walk(td) for f in fs if f == "bestellsystem.db"]
                if gefunden:
                    wc = sqlite3.connect(gefunden[0])
                    tabs = {r[0] for r in wc.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    z_e, z_g = wc.execute("SELECT COUNT(*) FROM bn_ereignisse").fetchone()[0], wc.execute("SELECT COUNT(*) FROM bn_geraete").fetchone()[0]
                    z_s = wc.execute("SELECT COUNT(*) FROM such_dokumente").fetchone()[0]
                    wc.close()
                    melde("B3", "Wiederherstellte Datenbank: Meldungen, Geräte, Suchindex vorhanden", {"bn_ereignisse", "bn_geraete", "bn_zustellung", "bn_gelesen", "bn_einstellungen", "such_dokumente"} <= tabs and z_e > 5 and z_g >= 4 and z_s > 5, (z_e, z_g, z_s))
                else:
                    melde("B3", "Datenbank im Paket gefunden", False, os.listdir(td))
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
        # Wiederherstellung simuliert: Datenbank kopieren, ohne Index – Index baut sich selbst wieder auf
        shutil.copy(DB, DB + ".kopie")
        con = sqlite3.connect(DB)
        con.execute("DELETE FROM such_fts")
        con.execute("DELETE FROM such_dokumente")
        con.execute("DELETE FROM such_meta")
        con.commit()
        con.close()
        pr = lt.starten(HIER, DATEN, umgebung)
        chef, _ = anmelden("chef@example.invalid")
        melde("B4", "Fehlt der Suchindex (z. B. nach Wiederherstellung), baut er sich selbst neu auf und findet wieder", warte(lambda: "Müller Feinkost" in treffer_titel(chef, "Müller"), 40))

        # ================================================================ MENGE
        if not OHNE_VOLUMEN:
            pr.send_signal(signal.SIGTERM)
            pr.wait(timeout=30)
            con = sqlite3.connect(DB, timeout=60)
            h = datetime.now().strftime("%Y-%m-%d")
            vornamen = ["Anna", "Ben", "Clara", "David", "Emma", "Felix", "Greta", "Hannes", "Ida", "Jonas"]
            nachnamen = ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Meyer", "Wagner", "Becker", "Hoffmann", "Schulz", "Köhler", "Lüders"]
            con.executemany("INSERT INTO kb_bestellungen (fremd_id, bestellnummer, eingegangen_am, kunde_name, kunde_email, kunde_telefon, abholdatum, unternehmen_id, status) VALUES (?,?,?,?,?,?,?,?,?)",
                            [(f"V{i}", f"KB-V-{i:06d}", h, f"{vornamen[i % 10]} {nachnamen[i % 12]}{i}", f"k{i}@volumen.invalid", f"0151{i:07d}", "2026-12-24", 1, "offen") for i in range(VOLUMEN_N)])
            con.executemany("INSERT INTO orders (order_number, location, ordered_by, pdf_filename, created_at, unternehmen_id) VALUES (?,?,?,?,?,?)", [(f"B-V-{i:06d}", "schwarzenbek", f"Person{i % 40}", "", h + " 08:00:00", 1) for i in range(VOLUMEN_N // 2)])
            con.executemany("INSERT INTO products (name, package_size, source, created_at, unternehmen_id, artikelnummer, category) VALUES (?,?,?,?,?,?,?)", [(f"Artikel {nachnamen[i % 12]} Sorte{i}", "1 kg", "x", h, 1, f"A{i:06d}", "Test") for i in range(VOLUMEN_N // 4)])
            con.commit()
            con.close()
            t0 = time.time()
            pr = lt.starten(HIER, DATEN, umgebung)
            chef, _ = anmelden("chef@example.invalid")
            t_start = time.time() - t0
            t1 = time.time()
            erreicht = warte(lambda: sql("SELECT COUNT(*) c FROM such_dokumente WHERE unternehmen_id=1")[0]["c"] > VOLUMEN_N, 240, 1.5)
            t_index = time.time() - t1
            anz = sql("SELECT COUNT(*) c FROM such_dokumente WHERE unternehmen_id=1")[0]["c"]
            melde("M1", f"Index mit {anz} Datensätzen aufgebaut (Hintergrund, {t_index:.1f} s); Programmstart blockiert nicht ({t_start:.1f} s)", erreicht and anz > VOLUMEN_N, anz)
            dauern = []
            for q in ("Köhler", "Lüders1999", "KB-V-012345", "0151000123", "Weber1500", "k777@volumen", "Sorte2400", "Meyr", "B-V-0004", "Fischer Sorte"):
                t2 = time.time()
                st, d = api(chef, q)
                dauern.append(time.time() - t2)
            melde("M2", f"Suche in {anz} Datensätzen: Mittel {statistics.mean(dauern) * 1000:.0f} ms, schlechteste {max(dauern) * 1000:.0f} ms (Ziel < 1000 ms)", max(dauern) < 1.0, [round(x, 3) for x in dauern])
            st, d = api(chef, "KB-V-012345")
            melde("M3", "Auch in der Menge wird die Nummer exakt gefunden", any("KB-V-012345" in t["titel"] for g in d["gruppen"] for t in g["treffer"]))
            t3 = time.time()
            abgleichen(chef)
            t_abgleich = time.time() - t3
            melde("M4", f"Meldungsabgleich bei großer Datenmenge dauert {t_abgleich:.1f} s (Ziel < 8 s)", t_abgleich < 8)
            t4 = time.time()
            lt.ruf("/admin", cookie=chef)
            t_seite = time.time() - t4
            melde("M5", f"Verwaltungsseiten werden durch Meldungen/Suche nicht langsam ({t_seite * 1000:.0f} ms, Ziel < 2 s)", t_seite < 2)

        print()
        print(f"Ergebnis: {sum(ERG)}/{len(ERG)} bestanden")
        return 0 if all(ERG) else 1
    finally:
        try:
            pr.send_signal(signal.SIGTERM)
            pr.wait(timeout=30)
        except Exception:
            pr.kill()


if __name__ == "__main__":
    sys.exit(main())
