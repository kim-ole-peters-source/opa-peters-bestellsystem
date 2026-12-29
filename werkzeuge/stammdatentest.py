#!/usr/bin/env python3
"""Stammdatentest (AP04): Übernahme, Einheiten, Preise, Rechte, Mandanten, Gleichzeitigkeit.

Nur vollständig künstliche Daten, eigene Instanz, eigener Port.

Ablauf
  1. Mit dem **alten Programmstand** (``--alt <Ordner mit AP03-Stand>``) entsteht eine
     Altdatenbank mit typischen Schwächen: verschiedene Schreibweisen desselben
     Lieferanten, geratene Gebindegrößen, doppelte Artikel, Bestellungen, Rezepte,
     abgeschlossene Inventuren.
  2. Der neue Stand startet darauf. Geprüft wird: nichts geht verloren, historische
     Daten bleiben bit-genau gleich, zweiter Start erzeugt nichts doppelt.
  3. Funktionstests über die Weboberfläche und direkte Rechenproben.

Aufruf:  python3 werkzeuge/stammdatentest.py --alt /pfad/zum/alten/stand [--gross]
"""
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import sys
import threading
import time
import html

os.environ.setdefault("LASTTEST_PORT", "8781")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import stammdaten as stam  # noqa: E402

DATEN = "/tmp/op-stamm"
ergebnisse = []
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
SPALTEN_VORHER = {}
HISTORISCH = ("orders", "order_items", "inventuren", "inventur_posten", "rezepte", "rezept_zutaten")


def melde(nr, text, ok, detail=""):
    ergebnisse.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}   {detail}")


def verbinden():
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    con.row_factory = sqlite3.Row
    return con


def pruefsumme(tabelle, spalten=None):
    con = verbinden()
    try:
        # Spalten, die AP05 ergänzt (Kalendertag, Vorgangsnummer, Quellenschnappschuss), gehören nicht
        # zum historischen Bestand der Fachdaten und werden beim Start nachgetragen.
        ap05 = {"vorgang_id", "tag", "bestellt_am", "inhalt_pruefsumme", "bewusst_wiederholt", "lieferant_id", "bezug_id",
                "inhalt_menge", "inhalt_einheit", "quelle_urspruenglich", "quelle_geaendert_am", "quelle_geaendert_von", "mitarbeiter_id"}
        # AP09 ergänzt Spalten für das spätere Festschreiben von Inventuren; vorhandene Werte bleiben unberührt.
        ap09 = {"preis_quelle", "preis_stand", "inhalt_menge", "inhalt_einheit", "gebinde_ganz", "lose_menge", "wert",
                "eingefroren_am", "eingefroren_von", "summe_wert", "shop_produkt_id", "unterrezept_id", "bewertung_hinweis", "wert_luecken"}
        namen = [r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")
                 if not (tabelle in ("orders", "order_items") and r[1] in ap05)
                 and not (tabelle in ("inventuren", "inventur_posten", "rezepte", "rezept_zutaten") and r[1] in ap09)]
        # AP13: Ursache der roten Prüfungen gegen ältere Stände: spätere Arbeitspakete ergänzen weitere Spalten (z. B. unternehmen_id,
        # mitarbeiter_id), die in keiner Ausschlussliste standen. Verglichen werden deshalb genau die Spalten, die VOR der Übernahme
        # existierten – ihre Werte müssen unverändert sein; neu hinzugekommene Spalten zählen nicht als Veränderung des Bestands.
        if tabelle in SPALTEN_VORHER:
            namen = [n for n in SPALTEN_VORHER[tabelle] if n in {r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")}]
            fehlend = [n for n in SPALTEN_VORHER[tabelle] if n not in namen]
            if fehlend:
                return "SPALTE-ENTFALLEN:" + ",".join(fehlend)
        if spalten:
            namen = [n for n in namen if n in spalten]
        h = hashlib.sha256()
        for z in con.execute(f"SELECT {','.join(namen)} FROM {tabelle} ORDER BY id"):
            h.update(repr(tuple(z)).encode())
        return h.hexdigest()
    finally:
        con.close()


def zaehlen(*tabellen):
    con = verbinden()
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tabellen}
    finally:
        con.close()


# ---------------------------------------------------------------- Altbestand

def altbestand_anlegen(alt_ordner):
    """Altdatenbank mit dem alten Programmstand anlegen und künstlich füllen."""
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.NOTZUGANG = ""
    p = lt.starten(alt_ordner, DATEN)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
    jetzt = "2026-11-01T08:00:00"

    def produkt(name, gebinde, kat, quelle, aktiv=1, geloescht=None, sichtbar="all_locations"):
        cur = con.execute(
            "INSERT INTO products (name, package_size, category, source, visible_to, active, created_at, deleted_at, artikelnummer, "
            "inhalt_menge, inhalt_einheit) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (name, gebinde, kat, quelle, sichtbar, aktiv, jetzt, geloescht, f"OP-{100000 + con.execute('SELECT COUNT(*) FROM products').fetchone()[0]}", None, None))
        return cur.lastrowid

    def haendler(pid, name, nr, preis, menge, einheit, stand="2026-10-15"):
        con.execute("INSERT INTO produkt_haendler (product_id, haendler, artikelnummer, einkaufspreis, inhalt_menge, inhalt_einheit, preis_stand) "
                    "VALUES (?,?,?,?,?,?,?)", (pid, name, nr, preis, menge, einheit, stand))

    p1 = produkt("Vanilleeis Basis", "EI 13 KG", "Eis", "Backring")
    haendler(p1, "Backring", "B-100", 52.00, 13, "kg")
    con.execute("UPDATE products SET einkaufspreis=52.0, inhalt_menge=13, inhalt_einheit='kg', preis_stand='2026-10-15' WHERE id=?", (p1,))
    p2 = produkt("Schokosauce", "KT 6 X 1 KG", "Zutaten", "backring ")
    haendler(p2, "BACKRING", "B-200", 24.00, 1, "kg")                 # geraten: eigentlich 6 kg
    con.execute("UPDATE products SET einkaufspreis=24.0, inhalt_menge=1, inhalt_einheit='kg' WHERE id=?", (p2,))
    p3 = produkt("Becher 250 ml", "KT 1000", "Verpackung", "Transgourmet")
    haendler(p3, "Transgourmet", "T-300", 45.50, 1000, "st")
    p4 = produkt("Waffelhörnchen", "PG 120 ST", "Zutaten", "Transgourmet")
    haendler(p4, "Transgourmet", "T-400", 18.90, 120, "st")
    p5 = produkt("Vanilleeis Basis", "EI 13 KG", "Eis", "Backring")     # eindeutige Dublette von p1
    p6 = produkt("Sahne", "KT 12 X 1 L", "Zutaten", "Metro")
    haendler(p6, "Metro", "M-600", 14.40, 12, "l")
    p7 = produkt("Sahne", "KT 10 X 1 L", "Zutaten", "Metro")           # widersprüchliche Dublette
    haendler(p7, "Metro", "M-700", 12.00, 10, "l")
    p8 = produkt("Erdbeerpüree", "EI 5 KG", "Zutaten", "Backring Nord")
    haendler(p8, "Backring Nord", "N-800", 30.00, 5, "kg")
    p9 = produkt("Zitronensaft", "FL 1 L", "Zutaten", "Amazon")        # ohne Bezugszeile
    p10 = produkt("Milch", "KT 6 X 1 L", "Zutaten", "Metro")
    haendler(p10, "Metro", "M-1000", 7.5, 6, "l")
    p11 = produkt("Alter Artikel", "1 KG", "Zutaten", "Metro", aktiv=0, geloescht="2026-09-01T10:00:00")
    haendler(p11, "Metro", "M-1100", 5.0, 1, "kg")
    p12 = produkt("Nur Büchen", "1 KG", "Zutaten", "Metro", sichtbar="buechen")
    haendler(p12, "Metro", "M-1200", 6.0, 1, "kg")
    p13 = produkt("Mehlmischung", "SK 1 KG", "Zutaten", "Metro")
    haendler(p13, "Metro", "M-1300", 8.0, 1, "kg")
    haendler(p13, "Transgourmet", "T-1300", 12.0, 1, "kg")
    con.execute("UPDATE products SET einkaufspreis=9.99, inhalt_menge=1, inhalt_einheit='kg' WHERE id=?", (p13,))  # passt zu keiner Zeile
    # Bestellungen, Rezepte, Inventur (historisch)
    for i, pids in enumerate(([p1, p2], [p5, p3]), 1):
        con.execute("INSERT INTO orders (order_number, location, ordered_by, note, pdf_filename, created_at) VALUES (?,?,?,?,?,?)",
                    (f"A-{i}", "schwarzenbek", "Testperson 1", "", f"a{i}.pdf", jetzt))
        oid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        for pid in pids:
            r = con.execute("SELECT name, package_size, category, source FROM products WHERE id=?", (pid,)).fetchone()
            con.execute("INSERT INTO order_items (order_id, product_id, product_name, package_size, category, source, quantity) VALUES (?,?,?,?,?,?,?)",
                        (oid, pid, *r, 2))
    con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, created_at) VALUES ('Vanille',10,'kg',0,0,7,?)", (jetzt,))
    rid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    for pid, menge, ein in ((p1, 5, "kg"), (p10, 2, "l"), (p5, 1, "kg")):
        con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, menge, einheit) VALUES (?,?,?,?)", (rid, pid, menge, ein))
    con.execute("INSERT INTO inventuren (titel, stichtag, standorte, status, erstellt, abgeschlossen) VALUES ('Okt','2026-10-31','schwarzenbek','abgeschlossen',?,?)", (jetzt, jetzt))
    iid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    for pid, preis in ((p1, 52.0), (p2, 24.0)):
        r = con.execute("SELECT name, package_size, category FROM products WHERE id=?", (pid,)).fetchone()
        con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis) VALUES (?,?,?,?,?,?,?,?)",
                    (iid, "schwarzenbek", pid, *r, 3, preis))
    con.commit()
    con.close()
    # zwei Standorte mit Passwort
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    sys.path.insert(0, alt_ordner)
    einst["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": stam_hash("StandortPasswortEins"),
         "time_tracking_enabled": True, "full_assortment": False},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": stam_hash("StandortPasswortZwei"),
         "time_tracking_enabled": True, "full_assortment": False}]
    einst["time_employees"] = [{"name": "Testperson 1", "active": True, "hourly_wage": 0}]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return dict(p1=p1, p2=p2, p3=p3, p4=p4, p5=p5, p6=p6, p7=p7, p8=p8, p9=p9, p10=p10, p11=p11, p12=p12, p13=p13)


def stam_hash(pw):
    import sicherheit as sich
    return sich.hashen(pw)


def admin_anmelden():
    schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
    _, text, _ = lt.ruf("/admin/ersteinrichtung")
    lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid",
                                      "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
    return anmelden("chef@example.invalid", PASSWORT)


def anmelden(email, passwort):
    _, text, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": email, "passwort": passwort, "op_merkmal": lt.merkmal(text)})
    return lt.cookie_von(kopf, "admin")


def senden(admin, pfad, daten, seite=None):
    """POST mit frischem Sicherheitsmerkmal. -> (Status, Ziel der Umleitung)."""
    _, text, _ = lt.ruf(seite or "/admin/artikel", cookie=admin)
    daten = dict(daten)
    daten["op_merkmal"] = lt.merkmal(text)
    status, _, kopf = lt.ruf(pfad, daten, cookie=admin)
    return status, kopf.get("Location", "")


def main():
    gross = "--gross" in sys.argv
    alt = sys.argv[sys.argv.index("--alt") + 1] if "--alt" in sys.argv else ""
    if not alt:
        print("Bitte --alt <Ordner mit dem Stand vor AP04> angeben.")
        return 2
    ids = altbestand_anlegen(alt)
    # Die alten Startschritte (z. B. Inhalt aus dem Gebindetext vorbelegen) laufen im alten Stand einmal durch;
    # erst danach gilt der Zustand als „vorher“.
    p_alt = lt.starten(alt, DATEN)
    p_alt.send_signal(signal.SIGTERM)
    p_alt.wait(timeout=30)
    vorher_zahl = zaehlen("products", "produkt_haendler", "orders", "order_items", "rezepte", "rezept_zutaten",
                          "inventuren", "inventur_posten")
    con_v = verbinden()
    for t_ in HISTORISCH:
        SPALTEN_VORHER[t_] = [r[1] for r in con_v.execute(f"PRAGMA table_info({t_})")]
    con_v.close()
    vorher_hash = {t: pruefsumme(t) for t in HISTORISCH}
    neue_spalten = {}
    vorher_ph = pruefsumme("produkt_haendler", {"id", "product_id", "haendler", "artikelnummer", "einkaufspreis",
                                               "inhalt_menge", "inhalt_einheit", "preis_stand"})
    vorher_prod = pruefsumme("products", {"id", "name", "package_size", "category", "source", "visible_to", "active",
                                         "deleted_at", "artikelnummer", "einkaufspreis", "inhalt_menge",
                                         "inhalt_einheit", "preis_stand"})

    prozess = lt.starten(HIER, DATEN)
    try:
        # ------------------------------------------------ Übernahme
        con = verbinden()
        melde("M1", "Neuer Stand startet auf der Altdatenbank", prozess.poll() is None)
        nachher_zahl = zaehlen(*vorher_zahl.keys())
        melde("M2", "Zählstände von Artikeln, Bezugszeilen, Bestellungen, Rezepten, Inventuren unverändert",
              nachher_zahl == vorher_zahl, f"{nachher_zahl}")
        gleich = all(pruefsumme(t) == vorher_hash[t] for t in HISTORISCH)
        melde("M3", "Bestellungen, Posten, Rezepte, Zutaten, Inventuren: Inhalt bit-genau unverändert", gleich, str([t for t in HISTORISCH if pruefsumme(t) != vorher_hash[t]]))
        melde("M3b", "Artikel und Bezugszeilen: alle bisherigen Werte unverändert (nur neue Spalten kamen dazu)",
              pruefsumme("produkt_haendler", {"id", "product_id", "haendler", "artikelnummer", "einkaufspreis",
                                              "inhalt_menge", "inhalt_einheit", "preis_stand"}) == vorher_ph
              and pruefsumme("products", {"id", "name", "package_size", "category", "source", "visible_to", "active",
                                          "deleted_at", "artikelnummer", "einkaufspreis", "inhalt_menge",
                                          "inhalt_einheit", "preis_stand"}) == vorher_prod)
        lief = {r["name"]: r for r in con.execute("SELECT * FROM stamm_lieferanten")}
        namen = sorted(lief)
        melde("M4", "Schreibweisen „Backring“, „BACKRING“, „backring “ ergeben einen Lieferanten",
              sum(1 for n in namen if stam.schluessel(n) == "backring") == 1, str(namen))
        melde("M4b", "Alle Lieferanten aus Händlerzeilen und Artikelquellen angelegt",
              {"Transgourmet", "Metro", "Amazon", "Backring Nord"} <= set(namen))
        ohne = con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE lieferant_id IS NULL").fetchone()[0]
        melde("M5", "Jede Bezugszeile ist einem Lieferanten zugeordnet", ohne == 0, f"{ohne} ohne")
        hist = con.execute("SELECT COUNT(*), COUNT(DISTINCT haendler_zeile_id) FROM einkaufspreis_historie WHERE herkunft='migration'").fetchone()
        mit_preis = con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE einkaufspreis IS NOT NULL").fetchone()[0]
        melde("M6", "Preishistorie beginnt mit genau einem Eintrag je Bezugszeile mit Preis", hist[0] == hist[1] == mit_preis, f"{hist[0]}/{mit_preis}")
        vs = {(r["art"], r["product_id"], r["bezug_id"]) for r in con.execute("SELECT * FROM stamm_vorschlaege")}
        gebinde_geraten = {v[1] for v in vs if v[0] == "gebinde_geraten"}
        melde("M7", "Prüfliste: „6 X 1 KG“ und „KT 1000“ sind als geraten markiert, „EI 13 KG“ und „PG 120 ST“ nicht",
              ids["p2"] in gebinde_geraten and ids["p3"] in gebinde_geraten
              and ids["p1"] not in gebinde_geraten and ids["p4"] not in gebinde_geraten, str(sorted(gebinde_geraten)))
        dubl = {(v[1], v[2]) for v in vs if v[0] == "artikel_dublette"}
        melde("M8", "Prüfliste: identische und widersprüchliche Dubletten erkannt, nichts automatisch zusammengeführt",
              (ids["p1"], ids["p5"]) in dubl and (ids["p6"], ids["p7"]) in dubl
              and con.execute("SELECT COUNT(*) FROM products WHERE zusammengefuehrt_in IS NOT NULL").fetchone()[0] == 0)
        melde("M8b", "Prüfliste: ähnliche Lieferantennamen (Backring / Backring Nord) nur als Vorschlag",
              any(v[0] == "lieferant_aehnlich" for v in vs))
        # zweiter Start
        con.close()
        prozess.send_signal(signal.SIGTERM)
        prozess.wait(timeout=30)
        neu_zahl = zaehlen("stamm_lieferanten", "einkaufspreis_historie", "stamm_vorschlaege")
        prozess = lt.starten(HIER, DATEN)
        neu_zahl2 = zaehlen("stamm_lieferanten", "einkaufspreis_historie", "stamm_vorschlaege")
        melde("M9", "Zweiter Start (Wiederholbarkeit): keine doppelten Lieferanten, Historieneinträge oder Vorschläge",
              neu_zahl == neu_zahl2, f"{neu_zahl} -> {neu_zahl2}")
        melde("M9b", "Historische Daten nach zweitem Start weiterhin unverändert",
              all(pruefsumme(t) == vorher_hash[t] for t in HISTORISCH))

        # ------------------------------------------------ Rechenproben (Einheiten)
        D = stam.dezimal
        e = []
        e.append(stam.umrechnen(500, "g", "kg") == D("0.5"))
        e.append(stam.umrechnen("2,5", "l", "ml") == D("2500"))
        e.append(stam.umrechnen(2, "karton", "kg", inhalt=(6, "kg")) == D("12"))
        e.append(stam.umrechnen(3, "kg", "karton", inhalt=(6, "kg")) == D("0.5"))
        e.append(stam.umrechnen(1, "gebinde", "g", inhalt=("2,5", "kg")) == D("2500"))
        e.append(stam.umrechnen(1, "kg", "l", dichte="1,25") == D("0.8"))
        e.append(stam.umrechnen(2, "l", "kg", dichte="1,25") == D("2.5"))
        melde("E1", "Umrechnung g/kg, ml/l, Karton und Gebinde mit Inhalt, kg/l mit Dichte", all(e), str(e))
        fehler = 0
        for args in ((1, "kg", "l", {}), (1, "l", "kg", {}), (1, "karton", "kg", {}), (1, "st", "kg", {}),
                     (1, "kg", "stueck", {}), (1, "xyz", "kg", {}), (1, "kg", "l", {"dichte": 0}), (1, "karton", "kg", {"inhalt": (1, "karton")})):
            try:
                stam.umrechnen(args[0], args[1], args[2], **args[3])
            except stam.EinheitenFehler:
                fehler += 1
        melde("E2", "kg↔l ohne Dichte, Karton ohne Inhalt, Stück↔kg, unbekannte Einheit, Dichte 0: jeweils ein Fehler",
              fehler == 8, f"{fehler}/8")
        melde("E3", "Dezimalrechnung exakt: 0,1 + 0,2 = 0,3; 19,99 × 3 = 59,97",
              D("0,1") + D("0,2") == D("0.3") and D("19,99") * 3 == D("59.97"))
        rund = [stam.runde(D("2.675"), 2) == D("2.68"), stam.runde(D("1.005"), 2) == D("1.01"), stam.runde(D("0.125"), 2) == D("0.13")]
        melde("E4", "Kaufmännische Rundung (2,675 → 2,68; 1,005 → 1,01)", all(rund))
        melde("E5", "Preis je Einheit: 52 € je 13 kg = 4 €/kg; 7 € je 2,5 kg = 2,80 €/kg; 3 € je 3 kg exakt 1",
              stam.preis_je(52, 13, "kg", "kg") == 4 and stam.preis_je(7, "2,5", "kg", "kg") == D("2.8")
              and stam.preis_je(3, 3, "kg", "kg") == 1)
        try:
            stam.dezimal("abc")
            ok = False
        except ValueError:
            ok = True
        melde("E6", "Ungültige Zahl wird abgelehnt statt still 0", ok)
        melde("E7", "Gebindetext-Prüfung: „EI 13 KG“ sicher; „6 x 1 kg“, „KT 1000“, „1 KG 5 L“ unsicher",
              stam.gebinde_pruefen("EI 13 KG", 13, "kg")[0] == "sicher"
              and stam.gebinde_pruefen("6 x 1 kg", 1, "kg")[0] == "unsicher"
              and stam.gebinde_pruefen("KT 1000", 1000, "st")[0] == "unsicher"
              and stam.gebinde_pruefen("1 KG 5 L", 1, "kg")[0] == "unsicher"
              and stam.gebinde_pruefen("PG 120 ST", 120, "st")[0] == "sicher")

        # ------------------------------------------------ Weboberfläche
        admin = admin_anmelden()
        melde("F0", "Anmeldung (künstliches Konto)", bool(admin))
        st, text, _ = lt.ruf("/admin/artikel", cookie=admin)
        melde("F1", "Artikelliste lädt", st == 200 and "Vanilleeis Basis" in text and "Traceback" not in text)
        _, t_q, _ = lt.ruf("/admin/artikel?q=M-600", cookie=admin)
        melde("F1b", "Suche findet über die Lieferantenartikelnummer", "Sahne" in t_q and "Waffelh" not in t_q)
        _, t_k, _ = lt.ruf("/admin/artikel?lief=" + str(lief["Transgourmet"]["id"]), cookie=admin)
        melde("F1c", "Lieferantenfilter", "Waffelh" in t_k and "Sahne" not in t_k)
        _, t_o, _ = lt.ruf("/admin/artikel?standort=buechen", cookie=admin)
        melde("F1d", "Standortfilter (Artikel nur für Büchen ist enthalten)", "Nur Büchen" in t_o)
        _, t_s, _ = lt.ruf("/admin/artikel?standort=schwarzenbek", cookie=admin)
        melde("F1e", "Standortfilter: Artikel nur für Büchen fehlt bei Schwarzenbek", "Nur Büchen" not in t_s)
        _, t_i, _ = lt.ruf("/admin/artikel?status=inaktiv", cookie=admin)
        melde("F1f", "Gelöschter Artikel erscheint nirgends in der Artikelliste", "Alter Artikel" not in t_i and "Alter Artikel" not in text)
        _, t_w, _ = lt.ruf("/admin/artikel?warn=1", cookie=admin)
        melde("F1g", "Filter „nur mit Hinweisen“: Zitronensaft (ohne Bezugszeile) und Schokosauce (Gebinde geraten)",
              "Zitronensaft" in t_w and "Schokosauce" in t_w and "Waffelh" not in t_w)
        _, t_d, _ = lt.ruf(f"/admin/artikel/detail?id={ids['p9']}", cookie=admin)
        melde("F2", "Warnung bei fehlenden Daten: „Kein Lieferant oder keine Bezugsquelle“", "Kein Lieferant oder keine Bezugsquelle" in t_d)
        _, t_d2, _ = lt.ruf(f"/admin/artikel/detail?id={ids['p2']}", cookie=admin)
        melde("F2b", "Warnung bei geratener Gebindegröße mit Hinweis „Mehrfachpackung“", "Gebindegröße noch nicht bestätigt" in t_d2 and "Mehrfachpackung" in t_d2)
        _, t_d1, _ = lt.ruf(f"/admin/artikel/detail?id={ids['p1']}", cookie=admin)
        melde("F3", "Preis je Einheit sichtbar und exakt (52 € / 13 kg = 4,00 € / kg)", "4,00 € / kg" in t_d1)

        # Neuer Artikel über das bestehende Formular
        st, ziel = senden(admin, "/admin/add-product", {"name": "Pistazienpaste", "package_size": "EI 2 KG", "category_Zutaten": "1",
                                                        "category": "Zutaten", "source": "Metro", "einkaufspreis": "40,00",
                                                        "inhalt_menge": "2", "inhalt_einheit": "kg"}, "/admin/products")
        con = verbinden()
        neu = con.execute("SELECT * FROM products WHERE name='Pistazienpaste'").fetchone()
        melde("F4", "Artikel anlegen: Artikel, Lieferant, Bezugszeile und Historie „Artikel angelegt“ entstehen",
              neu is not None and con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE product_id=? AND lieferant_id IS NOT NULL", (neu["id"] if neu else 0,)).fetchone()[0] == 1
              and con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE product_id=? AND herkunft='artikel_neu'", (neu["id"] if neu else 0,)).fetchone()[0] == 1,
              ziel)
        st, ziel = senden(admin, "/admin/add-product", {"name": "pistazienpaste ", "package_size": "ei 2 kg", "category": "Zutaten",
                                                        "source": "Metro"}, "/admin/products")
        melde("F5", "Schutz vor doppelten Artikeln (gleicher Name und Gebinde, andere Schreibweise)",
              con.execute("SELECT COUNT(*) FROM products WHERE LOWER(TRIM(name))='pistazienpaste' AND deleted_at IS NULL").fetchone()[0] == 1
              and "schon" in ziel, ziel[:120])
        st, ziel = senden(admin, "/admin/lieferanten/speichern", {"name": " metro", "art": "lieferant", "aktiv": "1"}, "/admin/lieferanten")
        melde("F5b", "Schutz vor doppelten Lieferanten", con.execute("SELECT COUNT(*) FROM stamm_lieferanten WHERE schluessel='metro'").fetchone()[0] == 1)

        # Mehrere Lieferanten, verschiedene Gebinde
        pid = ids["p1"]
        tg = lief["Transgourmet"]["id"]
        senden(admin, "/admin/artikel/bezug", {"product_id": pid, "lieferant_id": tg, "artikelnummer": "T-VAN", "preis": "17,50",
                                               "inhalt_menge": "5", "inhalt_einheit": "kg", "bestelleinheit": "eimer"},
               f"/admin/artikel/detail?id={pid}")
        con.close()
        con = verbinden()
        zs = con.execute("SELECT * FROM produkt_haendler WHERE product_id=? ORDER BY id", (pid,)).fetchall()
        p = con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        melde("F6", "Zwei Lieferanten je Artikel mit eigener Nummer, Preis, Gebinde und Bestelleinheit",
              len(zs) == 2 and {z["haendler"] for z in zs} == {"Backring", "Transgourmet"}
              and any(z["bestelleinheit"] == "eimer" and z["artikelnummer"] == "T-VAN" for z in zs))
        melde("K1", "Standard = bevorzugte Quelle: günstigere Transgourmet-Zeile (3,50 €/kg) ändert die Kalkulation nicht (bleibt Backring 4,00)",
              abs(p["einkaufspreis"] - 52.0) < 1e-9 and p["inhalt_menge"] == 13)
        _, t_alt, _ = lt.ruf(f"/admin/artikel/detail?id={pid}", cookie=admin)
        melde("K1b", "Die Artikelseite zeigt, was verwendet wird, warum – und die günstigere Alternative nur als Hinweis",
              "Bevorzugte Bezugsquelle" in t_alt and "Günstiger wäre" in t_alt and "Transgourmet (3,50" in t_alt)
        senden(admin, "/admin/artikel/kalkulation", {"product_id": pid, "methode": "guenstigster"}, f"/admin/artikel/detail?id={pid}")
        con.close()
        con = verbinden()
        p = con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        melde("F6b", "Methode „günstigster vergleichbarer Preis“ bewusst gewählt: Backring 52/13 = 4,00 gegen Transgourmet 17,50/5 = 3,50 → 3,50",
              abs(p["einkaufspreis"] - 17.5) < 1e-9 and p["inhalt_menge"] == 5 and "Günstigster" in p["kalk_grund"])
        senden(admin, "/admin/artikel/kalkulation", {"product_id": pid, "methode": "manuell", "manuell": "3,33"}, f"/admin/artikel/detail?id={pid}")
        con.close()
        con = verbinden()
        p = con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        melde("K2", "Manueller Kalkulationspreis: 3,33 € je kg wird verwendet, Begründung nennt „Manuell“, Bezugszeilen bleiben unberührt",
              abs(p["einkaufspreis"] - 3.33) < 1e-9 and "Manuell" in p["kalk_grund"]
              and con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE product_id=? AND einkaufspreis IN (52.0, 17.5)", (pid,)).fetchone()[0] == 2)
        bez = con.execute("SELECT id FROM produkt_haendler WHERE product_id=? AND haendler='Backring'", (pid,)).fetchone()[0]
        senden(admin, "/admin/artikel/kalkulation", {"product_id": pid, "methode": "manuell", "manuell": "0"}, f"/admin/artikel/detail?id={pid}")
        senden(admin, "/admin/artikel/kalkulation", {"product_id": pid, "methode": "bevorzugt", "bezug_id": "99999"}, f"/admin/artikel/detail?id={pid}")
        senden(admin, "/admin/artikel/kalkulation", {"product_id": pid, "methode": "guenstigster"}, f"/admin/artikel/detail?id={pid}")
        con.close()
        con = verbinden()
        p = con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        melde("K2b", "Ungültige Wahl (Preis 0, fremde Bezugsquelle) wird abgewiesen; danach wieder günstigster Preis",
              abs(p["einkaufspreis"] - 17.5) < 1e-9)
        trans = [z for z in zs if z["haendler"] == "Transgourmet"][0]
        senden(admin, "/admin/artikel/bezug", {"product_id": pid, "zeile_id": trans["id"], "stand": trans["revision"],
                                               "lieferant_id": tg, "artikelnummer": "T-VAN", "preis": "22,50",
                                               "inhalt_menge": "5", "inhalt_einheit": "kg", "bestelleinheit": "eimer",
                                               "aktiv": "1", "bestaetigt": "1", "bemerkung": "Preiserhöhung"},
               f"/admin/artikel/detail?id={pid}")
        con.close()
        con = verbinden()
        p = con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        melde("F7", "Preisänderung: Transgourmet 22,50/5 kg = 4,50 → Backring (4,00) wird wieder günstigster", abs(p["einkaufspreis"] - 52.0) < 1e-9 and p["inhalt_menge"] == 13)
        h = con.execute("SELECT * FROM einkaufspreis_historie WHERE haendler_zeile_id=? ORDER BY id", (trans["id"],)).fetchall()
        melde("F8", "Preisverlauf: 2 Einträge, alt/neu, Zeitpunkt, Benutzer, Lieferant, Gebindebezug, Herkunft, je Einheit",
              len(h) == 2 and h[1]["alter_preis"] == 17.5 and h[1]["neuer_preis"] == 22.5 and h[1]["benutzer"] == "chef@example.invalid"
              and h[1]["lieferant_name"] == "Transgourmet" and h[1]["inhalt_menge"] == 5 and h[1]["inhalt_einheit"] == "kg"
              and h[1]["herkunft"] == "manuell" and h[1]["zeitpunkt"][:4] == "2026" and h[1]["preis_je_basis"] == "4.5000" and h[1]["bemerkung"] == "Preiserhöhung",
              str(dict(h[1]) if len(h) > 1 else ""))
        _, t_h, _ = lt.ruf(f"/admin/artikel/detail?id={pid}", cookie=admin)
        melde("F8b", "Preisverlauf und beide Lieferanten stehen auf der Artikelseite", "Preiserhöhung" in t_h and "17,50" in t_h and "22,50" in t_h)
        senden(admin, "/admin/artikel/bezug", {"product_id": pid, "zeile_id": trans["id"], "stand": trans["revision"],
                                               "lieferant_id": tg, "preis": "1,00", "inhalt_menge": "5", "inhalt_einheit": "kg"},
               f"/admin/artikel/detail?id={pid}")
        con.close()
        con = verbinden()
        melde("F9", "Gleichzeitige Bearbeitung: veralteter Formularstand wird abgelehnt, Preis bleibt 22,50",
              con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (trans["id"],)).fetchone()[0] == 22.5)

        # Gewicht/Volumen
        pm = ids["p10"]                                        # Milch, Gebinde in l
        _, t_m, _ = lt.ruf(f"/admin/artikel/detail?id={pm}", cookie=admin)
        melde("F10", "Milch in Litern: Preis je Liter 1,25 € (7,50/6)", "1,25 € / l" in t_m)
        mt = lief["Metro"]["id"]
        senden(admin, "/admin/artikel/bezug", {"product_id": pm, "lieferant_id": mt, "artikelnummer": "M-KG", "preis": "5,00",
                                               "inhalt_menge": "5", "inhalt_einheit": "kg"}, f"/admin/artikel/detail?id={pm}")
        _, t_m2, _ = lt.ruf(f"/admin/artikel/detail?id={pm}", cookie=admin)
        con.close()
        con = verbinden()
        melde("F11", "Widerspruch: Zeile in kg bei Artikel in Litern ohne Dichte → Fehlerhinweis, Zeile fließt nicht in den Preis ein",
              "Dichte" in t_m2 and abs(con.execute("SELECT einkaufspreis FROM products WHERE id=?", (pm,)).fetchone()[0] - 7.5) < 1e-9)
        senden(admin, "/admin/artikel/kalkulation", {"product_id": pm, "methode": "guenstigster"}, f"/admin/artikel/detail?id={pm}")
        senden(admin, "/admin/artikel/einstellungen", {"product_id": pm, "kalk_einheit": "l", "dichte": "1,03"}, f"/admin/artikel/detail?id={pm}")
        con.close()
        con = verbinden()
        pm_row = con.execute("SELECT * FROM products WHERE id=?", (pm,)).fetchone()
        # 5,00 € je 5 kg = 1,00 €/kg = 1,03 €/l  <  1,25 €/l  -> kg-Zeile gewinnt
        melde("F12", "Mit Dichte 1,03: 5 € je 5 kg = 1,03 €/l, günstiger als 1,25 €/l → wirksam ist die kg-Zeile",
              pm_row["dichte"] == "1.03" and abs(pm_row["einkaufspreis"] - 5.0) < 1e-9 and pm_row["inhalt_einheit"] == "kg")
        st, ziel = senden(admin, "/admin/artikel/einstellungen", {"product_id": pm, "kalk_einheit": "l", "dichte": "-2"}, f"/admin/artikel/detail?id={pm}")
        melde("F12b", "Ungültige Dichte wird abgelehnt", "error=" in ziel)
        # Rezept
        import importlib
        os.environ["DATA_DIR"] = DATEN
        rz = con.execute("SELECT * FROM rezept_zutaten WHERE rezept_id=1 ORDER BY id").fetchall()
        _, t_r, _ = lt.ruf("/admin/rezepte", cookie=admin)
        melde("F13", "Rezeptseite lädt nach den Preisänderungen ohne Fehler", "Traceback" not in t_r and "Internal Server Error" not in t_r)

        # Historische Daten nach all diesen Änderungen
        melde("F14", "Nach Preisänderungen, neuen Lieferanten, neuen Artikeln: Bestellungen, Posten, Inventuren, Rezepte unverändert",
              all(pruefsumme(t) == vorher_hash[t] for t in HISTORISCH))

        # Gebinde bestätigen
        _, t_p, _ = lt.ruf("/admin/stammdaten/pruefliste", cookie=admin)
        melde("F15", "Prüfliste zeigt geratene Gebinde, Dubletten und ähnliche Lieferanten", "Gebindegrößen prüfen" in t_p and "Schokosauce" in t_p and "Zusammenführen" in t_p and "Backring Nord" in t_p)
        zeile2 = con.execute("SELECT id FROM produkt_haendler WHERE product_id=? ORDER BY id", (ids["p2"],)).fetchone()[0]
        senden(admin, "/admin/stammdaten/gebinde-bestaetigen", {"vorschlag_id": "0", "zeile_id": zeile2, "inhalt_menge": "6", "inhalt_einheit": "kg"}, "/admin/stammdaten/pruefliste")
        con.close()
        con = verbinden()
        z2 = con.execute("SELECT * FROM produkt_haendler WHERE id=?", (zeile2,)).fetchone()
        melde("F16", "Gebinde bestätigen: Inhalt 6 kg, geprüft, Historie „Gebindegröße bestätigt“, Preis je kg 4,00",
              z2["inhalt_menge"] == 6 and z2["gebinde_geprueft"] == 1
              and con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE haendler_zeile_id=? AND herkunft='gebinde_bestaetigt'", (zeile2,)).fetchone()[0] == 1
              and con.execute("SELECT COUNT(*) FROM stamm_vorschlaege WHERE art='gebinde_geraten' AND bezug_id=? AND status='offen'", (zeile2,)).fetchone()[0] == 0)

        # Kalkulation: Altbestand nicht überschrieben
        pm13 = con.execute("SELECT * FROM products WHERE id=?", (ids["p13"],)).fetchone()
        pm1 = con.execute("SELECT kalk_methode FROM products WHERE id=?", (ids["p4"],)).fetchone()
        melde("K3", "Altbestand: bisheriger Kalkulationspreis 9,99 € (passt zu keiner Zeile) bleibt unverändert, Methode „übernommen“, Eintrag in der Prüfliste",
              abs(pm13["einkaufspreis"] - 9.99) < 1e-9 and pm13["kalk_methode"] == "uebernommen" and pm13["kalk_status"] == "pruefen"
              and con.execute("SELECT COUNT(*) FROM stamm_vorschlaege WHERE art='kalk_quelle' AND product_id=? AND status='offen'", (ids["p13"],)).fetchone()[0] == 1)
        _, t_p13, _ = lt.ruf(f"/admin/artikel/detail?id={ids['p13']}", cookie=admin)
        melde("K3b", "Die Artikelseite warnt: Kalkulationspreis stammt aus dem Altbestand", "aus dem Altbestand" in t_p13)
        senden(admin, "/admin/artikel/kalkulation", {"product_id": ids["p13"], "methode": "bevorzugt",
                                                      "bezug_id": con.execute("SELECT id FROM produkt_haendler WHERE product_id=? AND haendler='Metro'", (ids["p13"],)).fetchone()[0]},
               f"/admin/artikel/detail?id={ids['p13']}")
        con.close()
        con = verbinden()
        melde("K3c", "Nach bewusster Wahl der bevorzugten Quelle: Preis 8,00, Prüflisten-Eintrag erledigt",
              abs(con.execute("SELECT einkaufspreis FROM products WHERE id=?", (ids["p13"],)).fetchone()[0] - 8.0) < 1e-9
              and con.execute("SELECT COUNT(*) FROM stamm_vorschlaege WHERE art='kalk_quelle' AND product_id=? AND status='offen'", (ids["p13"],)).fetchone()[0] == 0)

        # Eindeutige Artikelzuordnung
        waffel = ids["p4"]
        tg_id = lief["Transgourmet"]["id"]
        senden(admin, "/admin/artikel/bezug", {"product_id": waffel, "lieferant_id": tg_id, "artikelnummer": "T-300", "preis": "1,00",
                                               "inhalt_menge": "1", "inhalt_einheit": "kg"}, f"/admin/artikel/detail?id={waffel}")
        con.close()
        con = verbinden()
        becher_zeile = con.execute("SELECT * FROM produkt_haendler WHERE artikelnummer='T-300'").fetchall()
        melde("K4", "Eine Lieferantennummer, die schon zu einem anderen Artikel gehört, wird nicht umgehängt (Fehler mit Hinweis, nichts geändert)",
              len(becher_zeile) == 1 and becher_zeile[0]["product_id"] == ids["p3"] and becher_zeile[0]["einkaufspreis"] == 45.5
              and con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE product_id=?", (waffel,)).fetchone()[0] == 1)
        _, t_k4, _ = lt.ruf(f"/admin/artikel/detail?id={waffel}", cookie=admin)

        # Zusammenführen
        senden(admin, "/admin/artikel/bezug", {"product_id": ids["p5"], "lieferant_id": lief["Backring"]["id"], "artikelnummer": "B-ALT",
                                               "preis": "20,00", "inhalt_menge": "5", "inhalt_einheit": "kg"}, f"/admin/artikel/detail?id={ids['p5']}")
        vorher_ph_p5 = con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE product_id=?", (ids["p5"],)).fetchone()[0]
        st, ziel = senden(admin, "/admin/stammdaten/zusammenfuehren", {"vorschlag_id": "0", "behalten": ids["p6"], "entfernen": ids["p7"]}, "/admin/stammdaten/pruefliste")
        melde("F17", "Widersprüchliche Dubletten (Sahne 12 x 1 L / 10 x 1 L) lassen sich nicht zusammenführen", "error=" in ziel
              and con.execute("SELECT deleted_at FROM products WHERE id=?", (ids["p7"],)).fetchone()[0] is None)
        st, ziel = senden(admin, "/admin/stammdaten/zusammenfuehren", {"vorschlag_id": "0", "behalten": ids["p1"], "entfernen": ids["p5"]}, "/admin/stammdaten/pruefliste")
        con.close()
        con = verbinden()
        alt5 = con.execute("SELECT * FROM products WHERE id=?", (ids["p5"],)).fetchone()
        melde("F18", "Identische Dubletten zusammengeführt: Zutat wandert, entfernter Artikel verweist auf den behaltenen",
              alt5["zusammengefuehrt_in"] == ids["p1"] and alt5["active"] == 0 and alt5["deleted_at"]
              and con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE product_id=?", (ids["p5"],)).fetchone()[0] == 0
              and con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE product_id=?", (ids["p1"],)).fetchone()[0] == 2, ziel[:100])
        bz = con.execute("SELECT artikelnummer, aktiv, inhalt_menge FROM produkt_haendler WHERE product_id=? AND haendler='Backring' ORDER BY artikelnummer", (ids["p1"],)).fetchall()
        melde("K5", "Zusammenführen: zwei Gebinde/Nummern desselben Lieferanten (B-100 mit 13 kg, B-ALT mit 5 kg) bleiben beide aktiv erhalten",
              [(z["artikelnummer"], z["aktiv"], z["inhalt_menge"]) for z in bz] == [("B-100", 1, 13.0), ("B-ALT", 1, 5.0)], str([tuple(z) for z in bz]))
        melde("F18b", "Zusammenführen ändert alte Bestellungen und Inventuren nicht",
              pruefsumme("orders") == vorher_hash["orders"] and pruefsumme("order_items") == vorher_hash["order_items"]
              and pruefsumme("inventuren") == vorher_hash["inventuren"] and pruefsumme("inventur_posten") == vorher_hash["inventur_posten"])

        # Löschen verwendeter Artikel
        st, ziel = senden(admin, "/admin/delete-product", {"id": ids["p3"]}, "/admin/products")      # in Bestellung A-2
        r3 = con.execute("SELECT active, deleted_at FROM products WHERE id=?", (ids["p3"],)).fetchone()
        con.close()
        con = verbinden()
        r3 = con.execute("SELECT active, deleted_at FROM products WHERE id=?", (ids["p3"],)).fetchone()
        melde("F19", "Verwendeter Artikel wird nicht gelöscht, nur deaktiviert", r3["deleted_at"] is None and r3["active"] == 0)
        st, ziel = senden(admin, "/admin/delete-product", {"id": ids["p9"]}, "/admin/products")       # unverwendet
        con.close()
        con = verbinden()
        r9 = con.execute("SELECT deleted_at FROM products WHERE id=?", (ids["p9"],)).fetchone()
        melde("F20", "Unverwendeter Artikel kann wie bisher gelöscht werden", r9["deleted_at"] is not None)
        ZUSAMMENGEFUEHRT = [t for t in HISTORISCH if t != "rezept_zutaten"]   # Zutaten wandern beim Zusammenführen bewusst
        melde("F20b", "Nach Löschen und Deaktivieren: Bestellungen, Posten, Inventuren, Rezepte unverändert (Zutaten nur wie beim Zusammenführen gewollt)",
              all(pruefsumme(t) == vorher_hash[t] for t in ZUSAMMENGEFUEHRT))

        # Fehlende Einkaufspreise (kein stilles Weiterverwenden)
        pist = con.execute("SELECT id FROM products WHERE name='Pistazienpaste'").fetchone()[0]
        con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, menge, einheit, unternehmen_id) VALUES (1, ?, 0.5, 'kg', 1)", (pist,))
        con.commit()
        zl = con.execute("SELECT * FROM produkt_haendler WHERE product_id=?", (pist,)).fetchone()
        hist_vorher = con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE product_id=?", (pist,)).fetchone()[0]
        p_vorher = con.execute("SELECT einkaufspreis FROM products WHERE id=?", (pist,)).fetchone()[0]
        _, t_r1, _ = lt.ruf("/admin/kalkulation/rezept?id=1", cookie=admin)
        senden(admin, "/admin/artikel/bezug", {"product_id": pist, "zeile_id": zl["id"], "stand": zl["revision"], "lieferant_id": zl["lieferant_id"],
                                               "artikelnummer": zl["artikelnummer"] or "", "preis": "40", "inhalt_menge": "2", "inhalt_einheit": "kg"},
               f"/admin/artikel/detail?id={pist}")      # Zeile bleibt aktiv? -> aktiv fehlt im Formular = Zeile wird stillgelegt
        con.close()
        con = verbinden()
        pn = con.execute("SELECT * FROM products WHERE id=?", (pist,)).fetchone()
        _, t_pn, _ = lt.ruf(f"/admin/artikel/detail?id={pist}", cookie=admin)
        _, t_r2, _ = lt.ruf("/admin/kalkulation/rezept?id=1", cookie=admin)
        melde("K6", "Keine aktive Bezugsquelle mehr: Kalkulationspreis wird geleert (nicht als gültig weiterverwendet), Status „fehlt“, Begründung vorhanden",
              p_vorher is not None and pn["einkaufspreis"] is None and pn["kalk_status"] == "fehlt" and pn["kalk_grund"], str(dict(pn)["kalk_grund"])[:80])
        melde("K6b", "Warnung auf der Artikelseite und Kennzeichnung im Rezept („Einkaufspreis fehlt“)",
              "Kein gültiger Kalkulationspreis" in t_pn and "Einkaufspreis fehlt" in t_r2 and "Einkaufspreis fehlt" not in t_r1)
        melde("K6c", "Historische Preise bleiben erhalten (Preisverlauf nicht verkürzt, Bezugszeile mit Preis noch da)",
              con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE product_id=?", (pist,)).fetchone()[0] >= hist_vorher
              and con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (zl["id"],)).fetchone()[0] == 40.0)
        zl2 = con.execute("SELECT * FROM produkt_haendler WHERE id=?", (zl["id"],)).fetchone()
        senden(admin, "/admin/artikel/bezug", {"product_id": pist, "zeile_id": zl["id"], "stand": zl2["revision"], "lieferant_id": zl["lieferant_id"],
                                               "artikelnummer": zl["artikelnummer"] or "", "preis": "40", "inhalt_menge": "2", "inhalt_einheit": "kg", "aktiv": "1"},
               f"/admin/artikel/detail?id={pist}")
        con.close()
        con = verbinden()
        pn = con.execute("SELECT * FROM products WHERE id=?", (pist,)).fetchone()
        melde("K6d", "Wird die Bezugsquelle wieder aktiv, gilt wieder der Preis (40 € je 2 kg)", pn["einkaufspreis"] == 40.0 and pn["kalk_status"] == "ok")

        # Lieferantenseite
        _, t_l, _ = lt.ruf("/admin/lieferanten", cookie=admin)
        melde("F21", "Lieferantenliste: Backring (zusammengelegt) und Transgourmet", "Backring" in t_l and "Transgourmet" in t_l)
        st, ziel = senden(admin, "/admin/lieferanten/speichern", {"id": mt, "name": "Metro Großmarkt", "art": "lieferant",
                                                                  "ansprechpartner": "Frau Muster", "telefon": "040 0000", "email": "bestellung@example.invalid",
                                                                  "bestellinfo": "Mo bis Do bis 12 Uhr", "aktiv": "1"}, "/admin/lieferanten")
        con.close()
        con = verbinden()
        melde("F22", "Lieferant bearbeiten: Kontakt, Bestellinfo; Name zieht in die Bezugszeilen nach",
              con.execute("SELECT ansprechpartner FROM stamm_lieferanten WHERE id=?", (mt,)).fetchone()[0] == "Frau Muster"
              and con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE lieferant_id=? AND haendler='Metro Großmarkt'", (mt,)).fetchone()[0] >= 3)
        senden(admin, "/admin/lieferanten/speichern", {"name": "Eisproduktion Büchen", "art": "produktion", "aktiv": "1"}, "/admin/lieferanten")
        melde("F23", "Interne Produktionsstelle als Bezugsquelle anlegbar", con.execute("SELECT COUNT(*) FROM stamm_lieferanten WHERE art='produktion'").fetchone()[0] == 1)
        _, t_ld, _ = lt.ruf(f"/admin/lieferanten/detail?id={mt}", cookie=admin)
        melde("F24", "Lieferantendetail zeigt zugeordnete Artikel mit Lieferantennummer, Gebinde und Preis", "M-600" in t_ld and "Sahne" in t_ld and "14,40" in t_ld)

        # ------------------------------------------------ Rechte
        for k in ("einkauf", "service"):
            pass
        senden(admin, "/admin/benutzer/neu", {"email": "service@example.invalid", "name": "Service", "passwort": PASSWORT,
                                              "rolle": "service", "unternehmen_id": "1"}, "/admin/benutzer")
        senden(admin, "/admin/benutzer/neu", {"email": "produktion@example.invalid", "name": "Produktion", "passwort": PASSWORT,
                                              "rolle": "produktion", "unternehmen_id": "1"}, "/admin/benutzer")
        schlecht = []
        for mail in ("service@example.invalid", "produktion@example.invalid"):
            c = anmelden(mail, PASSWORT)
            if not c:
                schlecht.append(mail + " keine Anmeldung")
                continue
            for pfad in ("/admin/artikel", f"/admin/artikel/detail?id={pid}", "/admin/lieferanten", "/admin/stammdaten/pruefliste",
                         "/admin/preisliste", "/admin/kalkulation/preise"):
                s, t, _ = lt.ruf(pfad, cookie=c)
                if s != 403 or "4,50" in t or "22,50" in t:
                    schlecht.append(f"{mail} {pfad}: {s}")
            vor = con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (trans["id"],)).fetchone()[0]
            st, ziel = senden(c, "/admin/artikel/bezug", {"product_id": pid, "zeile_id": trans["id"], "stand": "", "lieferant_id": tg, "preis": "0,01",
                                                          "inhalt_menge": "5", "inhalt_einheit": "kg"}, "/admin")
            st2, ziel2 = senden(c, "/admin/kalkulation/preise/speichern", {f"preis_{pid}": "0,01"}, "/admin")
            con.close()
            con = verbinden()
            nach = con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (trans["id"],)).fetchone()[0]
            if nach != vor:
                schlecht.append(f"{mail}: Preis änderbar")
        melde("R1", "Benutzer ohne Recht (Service, Produktion): keine Artikel-, Lieferanten-, Preisseiten, keine Preisänderung", not schlecht, "; ".join(schlecht[:3]))
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        schlecht = []
        for pfad in ("/admin/artikel", "/admin/lieferanten", f"/admin/artikel/detail?id={pid}", "/admin/preisliste"):
            s, t, kopf = lt.ruf(pfad, cookie=sz)
            if s == 200 and "Einkaufspreis" in t:
                schlecht.append(pfad)
        _, shop, _ = lt.ruf("/", cookie=sz)
        _, suche, _ = lt.ruf("/standort/auftraege", cookie=sz)
        melde("R2", "Standortpersonal sieht keine Artikel-/Preisseiten und keine Einkaufspreise im Bestellbereich",
              not schlecht and "22,50" not in shop and "17,50" not in shop and "Einkaufspreis" not in shop and "Einkaufspreis" not in suche, "; ".join(schlecht))
        melde("R2b", "Der Bestellbereich des Standorts zeigt keinen für Büchen reservierten Artikel bei Schwarzenbek",
              "Nur Büchen" not in shop)
        bu = lt.anmelden("buechen", "StandortPasswortZwei")
        _, shop_b, _ = lt.ruf("/", cookie=bu)
        melde("R3", "Standortzuordnung: Artikel „Nur Büchen“ erscheint in Büchen", "Nur Büchen" in shop_b)

        # Rechte in der Seite selbst (ohne Rolle, die Sortiment, aber keine Preise hat): direkter Aufruf mit Spielhandler
        import verwaltung_stammdaten as vst
        c2 = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db")); c2.row_factory = sqlite3.Row

        class Handler:
            def __init__(self, rechte): self.rechte = rechte
            def darf(self, r): return r in self.rechte
            def is_admin(self): return False          # ohne Sammelleiste (dort geprüft: sammelbearbeitung_web)

        vst.init({"esc": lambda x: html.escape(str(x if x is not None else ""), quote=True), "admin_kopf": lambda *a, **k: "",
                  "db": lambda: sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30),
                  "unternehmen": lambda: 1, "get_locations": lambda: [{"id": "schwarzenbek", "name": "Schwarzenbek"}, {"id": "buechen", "name": "Büchen"}],
                  "product_visible_location_keys": lambda t: ["schwarzenbek", "buechen"] if t in ("all_locations", "") else str(t).split(","),
                  "product_has_category": lambda a, b: b in str(a), "get_all_categories": lambda a=True: [{"name": "Zutaten"}, {"name": "Eis"}]})
        orig_db = vst.H["db"]
        def db_row():
            c = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30); c.row_factory = sqlite3.Row; return c
        vst.H["db"] = db_row
        s_ohne = vst.seite_artikel_detail(Handler({"sortiment.verwalten"}), {"id": [str(pid)]})
        l_ohne = vst.seite_lieferant_detail(Handler({"sortiment.verwalten"}), {"id": [str(mt)]})
        a_ohne = vst.seite_artikel(Handler({"sortiment.verwalten"}), {})
        melde("R4", "Ohne „Einkaufspreise sehen“ stehen Preise, Preisverlauf und Preisformulare nicht im Seitentext",
              all(x not in s_ohne for x in ("22,50", "17,50", "4,50", "Preisverlauf", 'name="preis"', "€ /"))
              and "14,40" not in l_ohne and "€ /" not in a_ohne)
        s_mit = vst.seite_artikel_detail(Handler({"sortiment.verwalten", "einkaufspreise.sehen"}), {"id": [str(pid)]})
        melde("R4b", "Mit dem Recht erscheinen Preise und Verlauf", "22,50" in s_mit and "Preisverlauf" in s_mit)

        # ------------------------------------------------ Mandantentrennung
        con.close()
        con = verbinden()
        con.execute("INSERT INTO products (name, package_size, category, source, visible_to, active, created_at, artikelnummer, unternehmen_id) "
                    "VALUES ('Fremdartikel','1 KG','Zutaten','Fremd','all_locations',1,'2026-11-01T00:00:00','OP-999999',2)")
        fid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.execute("INSERT INTO stamm_lieferanten (unternehmen_id, name, schluessel, erstellt) VALUES (2,'Fremdlieferant','fremdlieferant','2026-11-01')")
        flid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.execute("INSERT INTO produkt_haendler (unternehmen_id, product_id, lieferant_id, haendler, einkaufspreis, inhalt_menge, inhalt_einheit) VALUES (2,?,?,?,9.99,1,'kg')", (fid, flid, "Fremdlieferant"))
        con.execute("INSERT INTO einkaufspreis_historie (unternehmen_id, product_id, lieferant_name, neuer_preis, zeitpunkt) VALUES (2,?,'Fremdlieferant',9.99,'2026-11-01T00:00:00')", (fid,))
        con.commit()
        _, t_f, _ = lt.ruf("/admin/artikel?status=alle", cookie=admin)
        _, t_fl, _ = lt.ruf("/admin/lieferanten", cookie=admin)
        _, t_fd, _ = lt.ruf(f"/admin/artikel/detail?id={fid}", cookie=admin)
        _, t_fld, _ = lt.ruf(f"/admin/lieferanten/detail?id={flid}", cookie=admin)
        _, t_pl, _ = lt.ruf("/admin/stammdaten/pruefliste", cookie=admin)
        melde("T1", "Mandantentrennung: Artikel, Lieferanten, Details und Preise des anderen Unternehmens sind unsichtbar",
              "Fremdartikel" not in t_f and "Fremdlieferant" not in t_fl and "Fremdartikel" not in t_fd and "9,99" not in t_fd
              and "nicht gefunden" in t_fd and "nicht gefunden" in t_fld and "Fremd" not in t_pl)
        senden(admin, "/admin/artikel/bezug", {"product_id": fid, "lieferant_id": flid, "preis": "0,01", "inhalt_menge": "1", "inhalt_einheit": "kg"}, "/admin/artikel")
        senden(admin, "/admin/lieferanten/speichern", {"id": flid, "name": "Gekapert", "art": "lieferant", "aktiv": "1"}, "/admin/lieferanten")
        senden(admin, "/admin/artikel/einstellungen", {"product_id": fid, "kalk_einheit": "kg", "dichte": "2"}, "/admin/artikel")
        st, ziel = senden(admin, "/admin/stammdaten/zusammenfuehren", {"vorschlag_id": "0", "behalten": ids["p1"], "entfernen": fid}, "/admin/stammdaten/pruefliste")
        con.close()
        con = verbinden()
        melde("T2", "Mandantentrennung: Änderungen an Artikeln/Lieferanten des anderen Unternehmens werden abgewiesen",
              con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE unternehmen_id=2").fetchone()[0] == 9.99
              and con.execute("SELECT name FROM stamm_lieferanten WHERE id=?", (flid,)).fetchone()[0] == "Fremdlieferant"
              and con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE unternehmen_id=2").fetchone()[0] == 1
              and con.execute("SELECT dichte FROM products WHERE id=?", (fid,)).fetchone()[0] is None
              and con.execute("SELECT deleted_at FROM products WHERE id=?", (fid,)).fetchone()[0] is None)
        # gleicher Lieferantenname in zwei Unternehmen ist erlaubt
        try:
            con.execute("INSERT INTO stamm_lieferanten (unternehmen_id, name, schluessel, erstellt) VALUES (2,'Metro Großmarkt','metrogrossmarkt','x')")
            con.commit()
            ok = True
        except sqlite3.Error:
            ok = False
        melde("T3", "Derselbe Lieferantenname darf in zwei Unternehmen getrennt existieren (Eindeutigkeit gilt je Unternehmen)", ok)
        # Stammdaten gehören ins Unternehmen: Artikel-Liste von Standort-Seite nicht mit Fremdartikel
        _, shop, _ = lt.ruf("/", cookie=sz)
        melde("T4", "Der Bestellbereich der Standorte zeigt keinen Artikel des anderen Unternehmens", "Fremdartikel" not in shop)
        con.close()

        # ------------------------------------------------ Gleichzeitigkeit
        con = verbinden()
        pids = [r[0] for r in con.execute("SELECT id FROM products WHERE deleted_at IS NULL AND unternehmen_id=1 AND id IN (SELECT product_id FROM produkt_haendler) LIMIT 12")]
        con.close()
        fehler_liste = []
        resultate = []

        def schreiber(i, pid_):
            try:
                st_, ziel_ = senden(admin, "/admin/artikel/bezug", {"product_id": pid_, "lieferant_id": tg, "artikelnummer": f"GL-{i}",
                                                                    "preis": f"{10 + i},00", "inhalt_menge": "2", "inhalt_einheit": "kg"},
                                    f"/admin/artikel/detail?id={pid_}")
                resultate.append(st_)
            except Exception as exc:
                fehler_liste.append(repr(exc))
        faeden = [lt.Faden(target=schreiber, args=(i, pid_)) for i, pid_ in enumerate(pids)]
        for f in faeden: f.start()
        for f in faeden: f.join()
        con = verbinden()
        angelegt = con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE artikelnummer LIKE 'GL-%'").fetchone()[0]
        hist = con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE artikelnummer LIKE 'GL-%'").fetchone()[0]
        melde("G1", "Gleichzeitige Preispflegen an verschiedenen Artikeln: alle gespeichert, je eine Historie, kein Fehler",
              angelegt == len(pids) and hist == len(pids) and not fehler_liste and not lt.FADEN_FEHLER, f"{angelegt}/{hist} {fehler_liste[:1]}")
        # 8 gleichzeitige Änderungen derselben Zeile mit demselben Formularstand: genau eine gewinnt
        z = con.execute("SELECT * FROM produkt_haendler WHERE artikelnummer='GL-0'").fetchone()
        con.close()
        gleich = []

        def streiter(i):
            st_, ziel_ = senden(admin, "/admin/artikel/bezug", {"product_id": z["product_id"], "zeile_id": z["id"], "stand": z["revision"],
                                                                "lieferant_id": tg, "artikelnummer": "GL-0", "preis": f"{100 + i},00",
                                                                "inhalt_menge": "2", "inhalt_einheit": "kg", "aktiv": "1"},
                                f"/admin/artikel/detail?id={z['product_id']}")
            gleich.append("error=" not in ziel_)
        faeden = [lt.Faden(target=streiter, args=(i,)) for i in range(8)]
        for f in faeden: f.start()
        for f in faeden: f.join()
        con = verbinden()
        n = con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE haendler_zeile_id=?", (z["id"],)).fetchone()[0]
        melde("G2", "8 gleichzeitige Änderungen derselben Zeile mit gleichem Stand: genau eine wird übernommen, sieben abgewiesen",
              sum(gleich) == 1 and n == 2, f"übernommen={sum(gleich)}, Historie={n}")
        # gleichzeitig dasselbe Produkt anlegen
        ergebnis = []

        def anleger():
            _, ziel_ = senden(admin, "/admin/add-product", {"name": "Zimtstangen", "package_size": "BT 250 G", "category": "Zutaten", "source": "Metro"}, "/admin/products")
            ergebnis.append(ziel_)
        faeden = [lt.Faden(target=anleger) for _ in range(6)]
        for f in faeden: f.start()
        for f in faeden: f.join()
        melde("G3", "6 gleichzeitige Anlagen desselben Artikels: genau ein Artikel entsteht",
              con.execute("SELECT COUNT(*) FROM products WHERE name='Zimtstangen'").fetchone()[0] == 1)
        melde("G4", "Während der gleichzeitigen Änderungen blieben historische Daten unverändert", all(pruefsumme(t) == vorher_hash[t] for t in ZUSAMMENGEFUEHRT))
        con.close()

        # ------------------------------------------------ Umfang
        if gross:
            con = verbinden()
            con.execute("BEGIN")
            for i in range(5000):
                cur = con.execute("INSERT INTO products (name, package_size, category, source, visible_to, active, created_at, artikelnummer, unternehmen_id) "
                                  "VALUES (?,?,?,?,?,1,'2026-11-01T00:00:00',?,1)",
                                  (f"Massenartikel {i:04d}", f"EI {1 + i % 9} KG", ["Eis", "Zutaten", "Verpackung"][i % 3], ["Backring", "Metro", "Transgourmet"][i % 3],
                                   "all_locations", f"OP-{200000 + i}"))
                for k, lname in enumerate(("Backring", "Metro")):
                    con.execute("INSERT INTO produkt_haendler (unternehmen_id, product_id, lieferant_id, haendler, artikelnummer, einkaufspreis, inhalt_menge, inhalt_einheit, gebinde_geprueft) "
                                "VALUES (1,?,?,?,?,?,?,'kg',1)", (cur.lastrowid, lief["Backring"]["id"] if k == 0 else mt, lname, f"X-{i}-{k}", 10 + i % 50, 1 + i % 9))
            con.commit()
            con.close()
            zeiten = []
            for pfad in ("/admin/artikel", "/admin/artikel?q=Massen&page=2", "/admin/artikel?kat=Eis&seite=3", "/admin/artikel?warn=1",
                         "/admin/lieferanten", f"/admin/artikel/detail?id={ids['p1']}"):
                t0 = time.time()
                s, _, _ = lt.ruf(pfad, cookie=admin)
                zeiten.append((pfad, s, round(time.time() - t0, 2)))
            melde("P1", "Mit 5000 zusätzlichen Artikeln (10000 Bezugszeilen) laden Liste, Suche, Filter und Detail unter 3 Sekunden",
                  all(s == 200 and d < 3.0 for _, s, d in zeiten), str(zeiten))
        else:
            print("P1     ÜBERSPRUNGEN Lastprobe mit 5000 Artikeln (mit --gross)")
        if "--fotos" in sys.argv:
            ordner = sys.argv[sys.argv.index("--fotos") + 1]
            os.makedirs(ordner, exist_ok=True)
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
                for name, pfad, w, h in (
                        ("artikel_liste_computer.png", "/admin/artikel", 1440, 900),
                        ("artikel_detail_computer.png", f"/admin/artikel/detail?id={pid}", 1440, 1300),
                        ("artikel_detail_iphone.png", f"/admin/artikel/detail?id={pid}", 390, 844),
                        ("lieferanten_computer.png", "/admin/lieferanten", 1440, 900),
                        ("pruefliste_computer.png", "/admin/stammdaten/pruefliste", 1440, 1100),
                        ("artikel_liste_ipad.png", "/admin/artikel?warn=1", 820, 1180)):
                    ctx = br.new_context(viewport={"width": w, "height": h}, is_mobile=w < 600, has_touch=w < 1000)
                    ctx.add_cookies([{"name": "admin", "value": admin.split("=", 1)[1], "url": lt.BASIS}])
                    pg = ctx.new_page()
                    pg.goto(lt.BASIS + pfad, wait_until="networkidle")
                    pg.screenshot(path=os.path.join(ordner, name), full_page=h > 1000)
                    ctx.close()
                br.close()
            print("Bildschirmfotos in", ordner)
    finally:
        prozess.send_signal(signal.SIGTERM)
        try:
            prozess.wait(timeout=30)
        except Exception:
            prozess.kill()
        # Hat der Server Fehler ins Protokoll geschrieben?
    ok = sum(ergebnisse)
    print(f"\n==== {ok} von {len(ergebnisse)} Prüfungen bestanden ====")
    return 0 if ok == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
