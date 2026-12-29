#!/usr/bin/env python3
"""Abholtag je Artikel (T20): Übernahme, Produktion, Kalender, Listen, Tagesmengen, Bestelllink, Bearbeiten, alte Datenbank.
Nur künstliche Daten.   Aufruf: python3 werkzeuge/abholtage_test.py"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import date, timedelta

os.environ["TZ"] = "Europe/Berlin"          # Eingang und Planung rechnen auf dem Server in deutscher Zeit
time.tzset()
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
import auftraege as au  # noqa: E402
import bestellstand as bs  # noqa: E402
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import onlineshop as op  # noqa: E402
import produktion as pr  # noqa: E402
import shopregeln as sr  # noqa: E402
import verwaltung_auftraege as va  # noqa: E402
from auftragstest import pin_fake  # noqa: E402
from produktionstest import auftrag, faellig, posten, tasks  # noqa: E402

ERG = []


def pruefe(nr, text, b, d=""):
    ERG.append(bool(b))
    print(("  OK     " if b else "  FEHLER ") + f"{nr} {text}" + ("" if b else f"  [{str(d)[:700]}]"))


def tag(n):
    return (date.today() + timedelta(days=n)).isoformat()


def main():
    ordner = tempfile.mkdtemp(prefix="abholtage-")
    db = os.path.join(ordner, "t.db")
    dbk.einrichten(db)
    con = sqlite3.connect(db)          # Bestand von vorher: Tabellen ohne die neue Spalte
    con.executescript("""CREATE TABLE kb_posten (id INTEGER PRIMARY KEY AUTOINCREMENT, bestellung_id INTEGER NOT NULL, produkt TEXT NOT NULL, variante TEXT, menge REAL NOT NULL DEFAULT 1,
        einzelpreis REAL NOT NULL DEFAULT 0, gesamtpreis REAL NOT NULL DEFAULT 0, hinweis TEXT); INSERT INTO kb_posten (bestellung_id, produkt) VALUES (9999, 'Altbestand');""")
    con.close()
    for _ in range(2):                 # zweimal: Umstellung muss wiederholbar sein
        kb.init(db)
        au.init(db, kb, {"unternehmen": lambda: 1, "pin_zuordnen": pin_fake, "get_locations": lambda: [{"id": "sb", "name": "Schwarzenbek"}]})
        op.init(db, "geheim", ordner, kb)
        pr.init(db, {"unternehmen": lambda: 1, "pin_zuordnen": pin_fake, "onlineshop": op}, au)
    con = dbk.verbinden(db)
    pruefe("A1", "alte Datenbank: Spalte ergänzt, vorhandene Artikel unverändert", con.execute("SELECT produkt, abholdatum FROM kb_posten WHERE bestellung_id=9999").fetchone()[:] == ("Altbestand", None))
    torte = op.produkt_speichern(con, 1, {"name": "Eistorte Rot", "art": "torte", "preis": "30", "sichtbar": "1", "wp_id": "500"})
    pral = op.produkt_speichern(con, 1, {"name": "Eispralinen", "art": "praline", "preis": "45", "sichtbar": "1", "wp_id": "600"})
    con.commit()
    t1, t2 = tag(8), tag(15)
    pt = lambda t: {**posten("Eistorte Rot", "torte", "20 cm", 2), "wp_produkt_id": 500, "abholdatum": t}  # noqa: E731
    pp = lambda t: {**posten("Eispralinen 24er", "praline", "", 1), "wp_produkt_id": 600, "stueck_je": 24, "abholdatum": t}  # noqa: E731
    beide = auftrag("77", t1, [pt(t1), pp(t2)])
    nur1 = auftrag("78", t1, [posten("Eistorte Rot", "torte")], name="Nur Eins")
    nur2 = auftrag("79", t2, [posten("Eispralinen 24er", "praline")], name="Nur Zwei")
    e = au.laden(beide)
    pruefe("A2", "nur der abweichende Tag wird am Artikel gespeichert", [p["abholdatum"] for p in e["posten"]] == [None, t2] and kb.abholtage(e, e["posten"]) == [t1, t2], e["posten"])

    print("Produktion")
    offen = [tuple(z) for z in con.execute("SELECT bestell_id, letzter_fehler FROM auf_aktualisierung WHERE status='offen'")]
    pruefe("B0", "Abgleich mit der Produktion ohne Fehler", not offen, offen)
    pruefe("B1", "jeder Artikel wird für seinen eigenen Abholtag geplant", faellig(con, beide, "herstellung") and
           {t["art"]: t["faellig"] for t in tasks(con, beide) if t["typ"] == "herstellung"} == {"torte": faellig(con, nur1, "herstellung"), "praline": faellig(con, nur2, "herstellung")}, tasks(con, beide))
    pruefe("B2", "die Aufgabe nennt den Abholtag des Artikels", {t["art"]: json.loads(t["details"])["abholdatum"] for t in tasks(con, beide)} == {"torte": t1, "praline": t2})
    lang = op.produkt_speichern(con, 1, {"name": "Baklava", "art": "torte", "preis": "35", "sichtbar": "1", "wp_id": "700", "vorlauf_tage": "6"})
    con.commit()
    zeile = lambda **k: {"produkt": "Name der Webseite", "shop_produkt_id": None, "wp_produkt_id": None, **k}  # noqa: E731
    regel = pr.regeln(con, 1)
    pruefe("B5", "Vorlauf je Produkt gilt auch in der Produktion: nach Shopnummer, Webseitennummer und Name, sonst Standard der Art",
           [pr._vorlauf(con, 1, regel, "torte", z) for z in (zeile(shop_produkt_id=lang), zeile(wp_produkt_id=700), zeile(produkt="Baklava"), zeile(), zeile(wp_produkt_id=500, produkt="Baklava"))]
           == [6, 6, 6, regel["vorlauf"]["torte"], regel["vorlauf"]["torte"]])
    ev = [x for x in pr.ereignisse(date.today(), date.today() + timedelta(days=30), {"typ": "abholung"}) if x["typ"] == "abholung"]
    pruefe("B3", "Kalender: zwei Abholungen mit den richtigen Waren", [(x["datum"], x["art"]) for x in ev if x.get("auftrag_id") == beide] == [(t1, "torte"), (t2, "praline")], ev)
    pruefe("B4", "Kalender: ein Auftrag mit einem Tag bleibt ein Eintrag", len([x for x in ev if x.get("auftrag_id") == nur1]) == 1)

    print("Listen und Kennzahlen")
    liste = lambda v, b: sorted(x["bestellnummer"] for x in kb.liste("offen", v, b))  # noqa: E731
    pruefe("C1", "Tagesfilter findet den Auftrag an beiden Tagen, dazwischen nicht", (liste(t1, t1), liste(t2, t2), liste(tag(9), tag(14))) == (["77", "78"], ["77", "79"], []))
    uz = lambda t: sorted(x["bestellnummer"] for x in au.uebersicht({"abhol_von": t, "abhol_bis": t}))  # noqa: E731
    pruefe("C2", "Auftragsübersicht und Tagesliste des Standorts ebenso", uz(t1) == ["77", "78"] and uz(t2) == ["77", "79"] and uz(tag(10)) == []
           and [x["bestellnummer"] for x in au.heutige_abholungen(("sb", "Schwarzenbek"), t2)] == ["77", "79"])
    g = {t.isoformat(): {x["bestellnummer"]: [p["produkt"] for p in x["posten"]] for x in es} for t, es in kb._gruppieren(kb.liste("offen"))}
    pruefe("C3", "Übersicht zeigt je Tag nur dessen Artikel", g[t1]["77"] == ["Eistorte Rot"] and g[t2]["77"] == ["Eispralinen 24er"], g)
    v = kb.kennzahlen()["ueberfaellig"]
    halb = auftrag("80", tag(-1), [pt(tag(-1)), pp(tag(1))])
    auftrag("81", tag(-3), [pt(tag(-3)), pp(tag(-2))])
    k = kb.kennzahlen()
    pruefe("C4", "erst nach dem letzten Abholtag überfällig; Morgen zählt den zweiten Tag mit", k["ueberfaellig"] == v + 1 and k["morgen"] == 1, k)
    kb.aufnehmen({"quelle": "webshop", "fremd_id": "80", "bestellnummer": "80", "kunde_name": "x", "abholdatum": tag(-1), "bestellstatus": "trash", "posten": [pt(tag(-1)), pp(tag(1))]})
    pruefe("C5", "im Shop gelöscht, während noch etwas aussteht: storniert", au.laden(halb)["storniert"] == 1)

    print("Tagesmengen und Bestelllink")
    b = sr.online_belegung(con, 1, date.fromisoformat(t1), date.fromisoformat(t2))
    pruefe("D1", "Tagesmengen zählen je Artikel am richtigen Tag", b[t1]["produkte"] == {torte: 2} and b[t2]["produkte"] == {pral: 24}, b)
    s = bs.stand(con, 1, {"typ": bs.TYP, "nonce": "a" * 32, "id": 77, "bestellnummer": "77", "zeit": 1000}, 1000)
    pruefe("D2", "Bestelllink erhält den abweichenden Tag", [p["abholdatum"] for p in s["posten"]] == ["", t2], s)

    print("Bearbeiten und Ansichten")
    ids = [p["id"] for p in e["posten"]]
    f = lambda i, t: au.posten_aendern(beide, {ids[i]: {"abholdatum": t}}, {}, [], "", "Test")  # noqa: E731
    f(1, tag(16))
    pr.abgleichen(beide)
    pruefe("E1", "Tag am Artikel ändern: Produktion folgt", json.loads([t for t in tasks(con, beide) if t["art"] == "praline"][0]["details"]).get("abholdatum") == tag(16) or
           json.loads([t for t in tasks(con, beide) if t["art"] == "praline"][0]["details_neu"] or "{}").get("abholdatum") == tag(16), tasks(con, beide))
    fehler = ""
    try:
        f(1, "2027-02-30")
    except au.Fehler as x:
        fehler = str(x)
    pruefe("E2", "ungültiger Tag wird abgewiesen", "gültigen Abholtag" in fehler, fehler)
    druck = va.druck_html(None, beide)
    st = va.standort_detail(("sb", "Schwarzenbek"), {"id": [str(beide)]})
    de = date.fromisoformat(tag(16)).strftime("%d.%m.%Y")
    pruefe("E3", "Druck und Standortansicht nennen den Tag am Artikel; Standort wird vor zu früher Bestätigung gewarnt", f"Abholung {de}" in druck and f"Abholung {de}" in st and "mehrere Abholtage" in st)
    f(1, t1)
    pruefe("E4", "zurück auf den Auftragstag: Artikel folgt wieder dem Auftrag", not au.laden(beide)["posten"][1]["abholdatum"] and "mehrere Abholtage" not in va.standort_detail(("sb", "Schwarzenbek"), {"id": [str(beide)]}))
    boese = auftrag("82", t1, [{**pt(None), "abholdatum": x} for x in ("<b>", 5, ["x"], "2027-13-01", None)])
    pruefe("E5", "unbrauchbare Angaben der Webseite werden verworfen", all(not p["abholdatum"] for p in au.laden(boese)["posten"]))
    con.close()
    print(f"\n{sum(ERG)}/{len(ERG)}")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
