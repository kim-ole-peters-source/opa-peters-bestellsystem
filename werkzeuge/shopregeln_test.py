#!/usr/bin/env python3
"""Prüfung der zentralen Verkaufsregeln (Shop-Weiterentwicklung, Phase 2). Nur künstliche Daten, eigene Wegwerf-Datenbank.

Nummern Txx = Abnahmetests des Projektauftrags. Alle Mengen, Preise, Rabatte und Uhrzeiten sind Testwerte.

Aufruf:  python3 werkzeuge/shopregeln_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from datetime import date, datetime

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import onlineshop as op  # noqa: E402
import shopregeln as sr  # noqa: E402
from shoptest import loesen  # noqa: E402

ERGEBNISSE = []
U = 1
ZEIT = datetime(2026, 12, 14, 10, 0)      # Montag
HEUTE = ZEIT.date()
ORTE = [{"id": "sb", "name": "Schwarzenbek"}]


def pruefe(nr, text, bedingung, detail=""):
    ERGEBNISSE.append(bool(bedingung))
    print(("  OK   " if bedingung else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if not bedingung else ""))


def wirft(funktion, *a, **k):
    try:
        funktion(*a, **k)
    except op.Fehler as f:
        return f
    return None


def main():
    ordner = tempfile.mkdtemp(prefix="shopregeln-")
    db = os.path.join(ordner, "t.db")
    dbk.einrichten(db)
    kb.init(db)
    import auftraege as au
    au.init(db, kb, {"unternehmen": lambda: U, "get_locations": lambda: ORTE, "pin_zuordnen": lambda *a, **k: None})
    op.init(db, "testgeheimnis", ordner, kb)
    op.struktur()                                   # zweimal: muss unschädlich sein
    con = dbk.verbinden(db)
    for art in ("torte", "praline"):
        op.einstellung_setzen(con, U, "vorlauf_" + art, "2")
    op.einstellung_setzen(con, U, "produktionstage", "0,1,2,3,4,5,6")
    groessen = "[Größe] wahl pflicht\nKlein 15 cm | 0 | 4-6 Personen | Woo 1011\nMittel 20 cm | 10,00 | 8-12 Personen | Woo 1012\nGroß 25 cm | 18,00 | Woo 1013"

    def neu(name, art="torte", **k):
        return op.produkt_speichern(con, U, {"name": name, "art": art, "preis": "30,00", "sichtbar": "1", "max_menge": "500", **k})
    a = neu("Torte A", optionen_text=groessen, wp_id="101")
    b, c = neu("Torte B", wp_id="102"), neu("Torte C")
    mix = neu("Pralinen Mix", "praline", preis="45,00", optionen_text="[Box] wahl pflicht\n24er | 0 | 24 Stück | Woo 2011\n48er | 44,00 | 48 Stück | Woo 2012", wp_id="201")
    einzeln = neu("Praline einzeln", "praline", preis="1,90", wp_id="202")
    vit = op.produkt_speichern(con, U, {"name": "Testvitrine", "art": "vitrine", "preis": "120", "sichtbar": "1", "geraet_groesse": "4"})
    pa, pm = op.produkt_laden(con, U, a), op.produkt_laden(con, U, mix)
    k15, k20, k25 = [o["id"] for o in pa["gruppen"][0]["optionen"]]
    b24, b48 = [o["id"] for o in pm["gruppen"][0]["optionen"]]

    def frei(positionen, tag, zeit=ZEIT):
        r = op.preis_berechnen(con, U, positionen, zeit.date(), zeit)
        return op.tag_pruefen(con, U, r, tag, zeit.date(), zeit=zeit)[0]

    print("\nProduktangaben")
    pruefe("T35a", "Personenzahlen je Größe gespeichert, fehlende bleiben leer",
           [(g["personen_von"], g["personen_bis"]) for g in sr.groessen(pa)] == [(4, 6), (8, 12), (None, None)], sr.groessen(pa))
    pruefe("T35b", "Filter 10 Personen: nur 20 cm; 14 Personen: nichts (25 cm hat keine belegte Angabe)",
           [g["name"] for g in sr.passende_groessen(pa, 10)] == ["Mittel 20 cm"] and not sr.passende_groessen(pa, 14))
    text = op.optionen_als_text(pa)
    pruefe("P1", "Größen, Personen und WordPress-Nummer überstehen Speichern und erneutes Bearbeiten", op.optionen_als_text({"gruppen": op.optionen_parsen(text)}) == text, text)
    pruefe("P2", "unbekannter Zusatz wird erklärt, nicht verschluckt", wirft(op.optionen_parsen, "[Größe] wahl\nKlein | 0 | 5 Leute") is not None)
    neu_id = neu("Torte Allergen", allergene="milch,ei", spuren="schalenfruechte,milch", zutaten="Sahne, Ei")
    pruefe("P3", "Allergene ohne bestätigte Prüfung: keinerlei Aussage nach außen", sr.allergenangaben(op.produkt_laden(con, U, neu_id)) == {"geprueft": False, "zutaten": "", "allergene": [], "spuren": []})
    op.produkt_speichern(con, U, {"name": "Torte Allergen", "art": "torte", "preis": "30", "allergene": "milch,ei", "spuren": "schalenfruechte,milch", "zutaten": "Sahne, Ei", "allergene_geprueft": "1"}, neu_id)
    ang = sr.allergenangaben(op.produkt_laden(con, U, neu_id))
    pruefe("P4", "bestätigt: Allergene und Spuren getrennt, nichts doppelt", ang["geprueft"] and ang["allergene"] == ["Eier", "Milch (Laktose)"] and ang["spuren"] == ["Schalenfrüchte"], ang)
    op.produkt_speichern(con, U, {"name": "Torte Allergen", "art": "torte", "preis": "31"}, neu_id)
    pruefe("P5", "Speichern ohne diese Felder lässt sie unverändert", sr.allergenangaben(op.produkt_laden(con, U, neu_id)) == ang)
    pruefe("P6", "falsches Allergen, falsche Personenzahl und doppelte WordPress-Nummer abgewiesen",
           wirft(neu, "x", allergene="staub") and wirft(neu, "x", personen_von="8", personen_bis="4") and wirft(neu, "x", wp_id="101"))

    print("\nMengenrabatt über mehrere Sorten")
    def rabatt(**k):
        return sr.rabattgruppe_speichern(con, U, {"produktart": "praline", "einheit": "stueck", "prozent": "5", **k})
    rabatt(ab_menge="251")
    preis = lambda pos: op.preis_berechnen(con, U, pos, HEUTE)         # noqa: E731
    r250 = preis([{"p": einzeln, "m": 250}])
    r251 = preis([{"p": einzeln, "m": 251}])
    pruefe("T15a", "250 Pralinen: kein Rabatt, 251: genau 5 %", r250["rabatt_cent"] == 0 and r251["rabatt_cent"] == (251 * 190 * 5 + 50) // 100, (r250["rabatt_cent"], r251["rabatt_cent"]))
    pruefe("T15b", "Hinweis kurz vor der Stufe", r250["zeilen"][0]["anreiz"] == "Noch 1 Stück bis 5 % Mengenrabatt.", r250["zeilen"][0]["anreiz"])
    gem = preis([{"p": mix, "m": 3, "o": [b48]}, {"p": mix, "m": 4, "o": [b24]}, {"p": einzeln, "m": 10}])           # 144 + 96 + 10 = 250
    gem2 = preis([{"p": mix, "m": 3, "o": [b48]}, {"p": mix, "m": 4, "o": [b24]}, {"p": einzeln, "m": 11}])          # 251
    pruefe("T15c", "Boxen zählen mit Inhalt, Sorten und Boxgrößen zusammen: 250 nein, 251 ja", gem["rabatt_cent"] == 0 and gem2["rabatt_cent"] == round(gem2["brutto_cent"] * 0.05 + 1e-9), (gem["rabatt_cent"], gem2))
    pruefe("T15d", "Summe der Positionsrabatte = Gesamtrabatt auf den Cent", sum(z["rabatt_cent"] for z in gem2["zeilen"]) == gem2["rabatt_cent"] and gem2["summe_cent"] == gem2["brutto_cent"] - gem2["rabatt_cent"])
    schlecht = [(n, betraege) for n in range(1, 40) for betraege in ([33] * n, [101, 7, 999][:n % 3 + 1]) if sum(sr.rabatt_anteile(betraege, 7.5)) != (sum(betraege) * 750 + 5000) // 10000]
    pruefe("T15e", "Verteilung ohne Rundungsrest", not schlecht, schlecht[:2])
    misch = preis([{"p": einzeln, "m": 300}, {"p": a, "m": 1, "o": [k15]}, {"p": vit, "m": 1, "t": 1}])
    pruefe("T14a", "Torte und Vitrine erhalten den Pralinenrabatt nicht", [z["rabatt_cent"] > 0 for z in misch["zeilen"]] == [True, False, False])
    rabatt(ab_menge="500", prozent="8")
    pruefe("T15f", "mehrere Stufen: es gilt nur die höchste erreichte", preis([{"p": einzeln, "m": 500}])["rabatt_cent"] == 500 * 190 * 8 // 100)
    op.rabatt_speichern(con, U, {"produkt_id": einzeln, "ab_menge": "1", "prozent": "6"})
    pruefe("T15g", "Einzelrabatt und Gruppenrabatt werden nie addiert, der bessere gilt", preis([{"p": einzeln, "m": 300}])["rabatt_cent"] == 300 * 190 * 6 // 100 and preis([{"p": einzeln, "m": 500}])["rabatt_cent"] == 500 * 190 * 8 // 100)
    pruefe("T15h", "gleiche Stufe im selben Zeitraum abgewiesen", (wirft(rabatt, ab_menge="251") or op.Fehler("")).code == "ueberschneidung")
    sr.rabattgruppe_speichern(con, U, {"produktart": "torte", "einheit": "menge", "ab_menge": "3", "prozent": "5", "von": "2026-12-14", "bis": "2026-12-20"})
    t3 = [{"p": a, "m": 1, "o": [k15]}, {"p": a, "m": 1, "o": [k25]}, {"p": b, "m": 1}]
    pruefe("T14b", "verschiedene Torten und Größen zählen zusammen", preis(t3)["rabatt_cent"] == round((3000 + 4800 + 3000) * 0.05))
    pruefe("T15i", "Zeitgrenze: letzter Tag ja, Tag danach nein", op.preis_berechnen(con, U, t3, date(2026, 12, 20))["rabatt_cent"] > 0 and op.preis_berechnen(con, U, t3, date(2026, 12, 21))["rabatt_cent"] == 0)
    pruefe("P7", "Gruppenstufen stehen nicht als Einzelrabatt im öffentlichen Katalog", all(r["ab_menge"] not in (251, 500) for r in op.katalog(U, HEUTE)["rabatte"]))

    print("\nAnnahmeschluss")
    def regel(**k):
        return sr.regel_speichern(con, U, k)
    ta = [{"p": a, "m": 1, "o": [k15]}]
    fr = lambda h, m=0, s=0: datetime(2026, 12, 18, h, m, s)        # noqa: E731   Freitag
    so = date(2026, 12, 20)
    pruefe("T34a", "ohne Uhrzeit wie bisher: Freitagabend für Sonntag (2 Tage Vorlauf)", frei(ta, so, fr(23, 59)))
    regel(typ="schluss", art="torte", uhrzeit="12:00")
    pruefe("T34b", "Schluss 12:00: Freitag 11:59:59 ja, 12:00 nein, 12:01 nein", frei(ta, so, fr(11, 59, 59)) and not frei(ta, so, fr(12)) and not frei(ta, so, fr(12, 1)))
    pruefe("T34c", "danach ist Montag der nächste Tag", frei(ta, date(2026, 12, 21), fr(12)))
    pruefe("T34d", "gilt nur für Torten: Pralinen und Vitrinen unverändert", frei([{"p": einzeln, "m": 1}], so, fr(15)) and "ausgebucht" in op.tag_pruefen(con, U, preis([{"p": vit, "m": 1, "t": 1}]), date(2026, 12, 21), fr(1).date(), zeit=fr(15))[1])
    regel(typ="schluss", produkt_id=str(b), uhrzeit="15:00")
    tb = [{"p": b, "m": 1}]
    pruefe("T34e", "Produktregel geht vor Gruppenregel", frei(tb, so, fr(14)) and not frei(tb, so, fr(15)))
    regel(typ="schluss", art="torte", von="2026-12-19", bis="2026-12-24", vorlauf_tage="4")
    regel(typ="schluss", art="torte", von="2026-12-20", ohne_uhrzeit="1", vorlauf_tage="2")
    pruefe("T34f", "Tag vor Zeitraum vor Standard, je Feld getrennt",
           frei(ta, so, fr(18)) and not frei(ta, date(2026, 12, 21), fr(8)) and frei(ta, date(2026, 12, 22), fr(11)) and not frei(ta, date(2026, 12, 22), fr(12)))
    d31 = lambda h: datetime(2026, 12, 31, h, 0)                    # noqa: E731
    pruefe("T34g", "Jahreswechsel: 31.12. vor 12 Uhr für den 02.01., danach nicht", frei(ta, date(2027, 1, 2), d31(11)) and not frei(ta, date(2027, 1, 2), d31(12)))
    pruefe("T34h", "Zeitumstellung (31.10.2027): Freitag 11 Uhr ja, 12 Uhr nein", frei(ta, date(2027, 10, 31), datetime(2027, 10, 29, 11)) and not frei(ta, date(2027, 10, 31), datetime(2027, 10, 29, 12)))
    f1, f2 = wirft(regel, typ="schluss", art="torte", von="2026-12-24", bis="2026-12-26", uhrzeit="10:00"), wirft(regel, typ="schluss", art="torte", von="2026-12-20", uhrzeit="9:00")
    pruefe("T11a", "überlappende Zeiträume und zweiter Eintrag für denselben Tag werden verständlich abgewiesen", f1 and f2 and "2026-12-19 bis 2026-12-24" in str(f1) and f1.code == f2.code == "ueberschneidung", (f1, f2))
    regel(typ="schluss", art="praline", uhrzeit="00:00")
    r0 = [r for r in sr.regeln_laden(con, U, "schluss") if r["art"] == "praline" and not r["von"]]
    pruefe("P15", "Bestellschluss 0 Uhr bedeutet Tageswechsel: der letzte Bestelltag zählt ganz", [r["uhrzeit"] for r in r0] == [""], r0)
    sr.regel_loeschen(con, U, r0[0]["id"])
    pruefe("P8", "Standard-Vorlauf wird nicht doppelt gepflegt; Regeln für Vitrinen gibt es nicht",
           wirft(regel, typ="schluss", art="torte", vorlauf_tage="3") and wirft(regel, typ="schluss", art="vitrine", uhrzeit="12:00") and wirft(regel, typ="menge", produkt_id=str(vit), menge="1"))
    pruefe("P9", "ungültige Eingaben abgewiesen", all(wirft(regel, **k) for k in (
        dict(typ="schluss", art="torte", uhrzeit="25:00"), dict(typ="menge", art="torte", menge="-1"), dict(typ="menge", art="torte", menge="viele"),
        dict(typ="menge", art="torte", menge=""), dict(typ="menge", art="torte", menge="5", bis="2026-12-20"), dict(typ="menge", art="torte", menge="5", von="2026-02-30"),
        dict(typ="menge", art="torte", menge="5", von="2026-12-20", bis="2026-12-19"), dict(typ="x", art="torte"))))

    print("\nTagesmengen")
    tag = date(2027, 1, 20)
    auftrag = [0]

    def web(positionen, quelle="webshop", abhol=tag, **k):
        auftrag[0] += 1
        ok, _, bid = kb.aufnehmen({"quelle": quelle, "fremd_id": k.pop("nr", f"W{auftrag[0]}"), "abholdatum": abhol.isoformat(), "posten": positionen, "summe": 1, **k})
        return bid
    wp = lambda pid, menge, var=0: {"produkt": "beliebiger Name", "menge": menge, "wp_produkt_id": pid, "wp_variante_id": var}      # noqa: E731
    regel(typ="menge", art="torte", menge="20")
    regel(typ="menge", produkt_id=str(a), menge="5")
    pruefe("T10a", "Produktgrenze 5: fünf ja (Größen zusammen), sechs nein trotz freier Gruppe", frei([{"p": a, "m": 3, "o": [k15]}, {"p": a, "m": 2, "o": [k25]}], tag)
           and not frei([{"p": a, "m": 3, "o": [k15]}, {"p": a, "m": 3, "o": [k25]}], tag))
    pruefe("T10b", "Gruppengrenze 20: 20 gemischte ja, 21 nein", frei([{"p": a, "m": 5, "o": [k15]}, {"p": b, "m": 9}, {"p": c, "m": 6}], tag) and not frei([{"p": a, "m": 5, "o": [k15]}, {"p": b, "m": 9}, {"p": c, "m": 7}], tag))
    regel(typ="menge", art="torte", menge="3", von="2027-01-18", bis="2027-01-24")
    regel(typ="menge", art="torte", menge="8", von="2027-01-20")
    drei, vier, acht, neun = ([{"p": b, "m": n}] for n in (3, 4, 8, 9))
    pruefe("T11b", "Tag (8) vor Zeitraum (3) vor Standard (20)", frei(acht, tag) and not frei(neun, tag) and frei(drei, date(2027, 1, 21)) and not frei(vier, date(2027, 1, 21)) and frei(neun, date(2027, 1, 25)))
    for r in sr.regeln_laden(con, U, "menge"):
        if r["von"]:
            sr.regel_loeschen(con, U, r["id"])
    # T39: 12 gültige Onlinetorten und 5 von Hand erfasste
    o1 = web([wp(102, 7)], nr="ON1", bestellstatus="processing")
    o2 = web([wp(101, 2, 1011), wp(101, 3, 1013)], bestellstatus="processing")
    art = lambda bid: [z[0] for z in con.execute("SELECT produktart FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bid,))] + [con.execute("SELECT produktart FROM kb_bestellungen WHERE id=?", (bid,)).fetchone()[0]]      # noqa: E731
    fern = date(2027, 6, 1)
    pruefe("P13", "Produktart kommt vom verknüpften Produkt, nicht aus dem Namen; mitgeschickte bleibt, fremde Nummer ändert nichts",
           art(o1) == ["torte", "torte"] and art(web([{**wp(102, 1), "produktart": "praline"}], abhol=fern)) == ["praline", "praline"] and art(web([wp(987654, 1)], abhol=fern)) == [None, "sonstiges"]
           and art(web([wp(102, 1), wp(202, 1)], abhol=fern)) == ["torte", "praline", "gemischt"], art(o1))
    web([wp(102, 5)], quelle="telefon")
    storno = web([wp(102, 4)], bestellstatus="processing", nr="ST")
    kb.aufnehmen({"quelle": "webshop", "fremd_id": "ST", "abholdatum": tag.isoformat(), "posten": [wp(102, 4)], "summe": 1, "bestellstatus": "cancelled"})
    stand = sr.online_belegung(con, U, tag, tag)[tag.isoformat()]
    pruefe("T39a", "12 Onlinetorten gezählt; Telefonauftrag und Storno zählen nicht", stand["arten"] == {"torte": 12} and storno, stand)
    pruefe("T39b", "8 weitere möglich, die neunte nicht", frei(acht, tag) and not frei(neun, tag))
    kb.aufnehmen({"quelle": "webshop", "fremd_id": "ON1", "abholdatum": tag.isoformat(), "posten": [wp(102, 7)], "summe": 1, "bestellstatus": "completed"})
    pruefe("T39c", "erneute Übertragung zählt nicht doppelt", sr.online_belegung(con, U, tag, tag)[tag.isoformat()]["arten"]["torte"] == 12)
    zeile = con.execute("SELECT id FROM kb_posten WHERE bestellung_id=?", (o1,)).fetchone()["id"]
    au.posten_aendern(o1, {zeile: {"menge": "9"}}, None, [], "", "Test")
    pruefe("T39d", "in der Verwaltung von 7 auf 9 geändert: 14 zählen, 6 weitere möglich", sr.online_belegung(con, U, tag, tag)[tag.isoformat()]["arten"]["torte"] == 14
           and frei([{"p": b, "m": 6}], tag) and not frei([{"p": b, "m": 7}], tag))
    pruefe("T10c", "Produktgrenze berücksichtigt vorhandene Bestellungen (5 von 5 belegt)", not frei(ta, tag) and frei(ta, date(2027, 1, 21)), o2)
    web([{"produkt": "Torte A", "menge": 1}])
    pruefe("P10", "Posten ohne Produktnummer wird als unklar gemeldet, nicht nach dem Namen geraten", sr.online_belegung(con, U, tag, tag)[tag.isoformat()]["unklar"] == 1)
    regel(typ="menge", art="praline", menge="100", von="2027-01-20")
    web([wp(201, 2, 2011), wp(202, 10)])
    pruefe("T10d", "Pralinen nach Einzelstücken: 2 × 24 + 10 belegt, 42 frei", frei([{"p": einzeln, "m": 42}], tag) and not frei([{"p": einzeln, "m": 43}], tag) and not frei([{"p": mix, "m": 1, "o": [b48]}], tag))
    regel(typ="menge", art="torte", von="2027-01-20", unbegrenzt="1")
    pruefe("P11", "Tagesausnahme „ohne Grenze“ hebt den Standard auf; Altaufträge bleiben unverändert", frei([{"p": b, "m": 60}], tag) and con.execute("SELECT menge FROM kb_posten WHERE id=?", (zeile,)).fetchone()[0] == 9)
    pruefe("P14", "Tagesmenge: Zahl oder „unbegrenzt“, nicht beides und nicht keines", wirft(regel, typ="menge", art="torte", von="2027-08-01", menge="5", unbegrenzt="1") and wirft(regel, typ="menge", art="torte", von="2027-08-01"))
    pruefe("P12", "Vitrinen sind von keiner Tagesmenge betroffen", "verfügbar" not in op.tag_pruefen(con, U, preis([{"p": vit, "m": 1, "t": 1}]), tag, HEUTE, zeit=ZEIT)[1])
    letzter = date(2027, 1, 27)
    regel(typ="menge", art="torte", menge="0", von="2027-01-26")
    regel(typ="menge", produkt_id=str(c), menge="1", von="2027-01-27")
    liste = op.abholtage_liste(con, U, [{"p": c, "m": 1}], HEUTE, date(2027, 1, 1), ORTE)
    pruefe("P13", "Kalender zeigt Grenze 0 als nicht verfügbar, ohne interne Zahlen im Text",
           (lambda t: not t["frei"] and not any(ch.isdigit() for ch in t["grund"]))(next(t for t in liste["tage"] if t["datum"] == "2027-01-26")))
    # T12: zwei gleichzeitige Käufe des letzten Platzes
    marken = [op.formular_marke()[0] for _ in range(6)]
    loesungen = [loesen(m) for m in marken]
    time.sleep(op.MIN_FORMULAR_ALTER + 1.2)
    ergebnis, los = [], threading.Event()

    def kaufen(i):
        los.wait()
        try:
            op.bestellen(U, {"vorgang_id": f"parallel{i}" + "x" * 12, "name": "Test Person", "email": f"p{i}@example.org", "telefon": "040 12345", "standort": "Schwarzenbek",
                             "positionen": [{"p": c, "m": 1}], "abholdatum": letzter.isoformat(), "marke": marken[i], "loesung": loesungen[i]}, ORTE, f"9.9.9.{i}", ZEIT)
            ergebnis.append("ok")
        except op.Fehler as f:
            ergebnis.append(f.code)
        except Exception as f:      # noqa: BLE001
            ergebnis.append("Ausnahme " + repr(f))
    faeden = [threading.Thread(target=kaufen, args=(i,)) for i in range(6)]
    [f.start() for f in faeden]
    los.set()
    [f.join() for f in faeden]
    pruefe("T12", "6 gleichzeitige Käufe des letzten Platzes: genau eine Zusage", ergebnis.count("ok") == 1 and ergebnis.count("datum") == 5, ergebnis)
    pruefe("T12b", "auch danach zählt der Verkauf genau einmal", sr.online_belegung(con, U, letzter, letzter)[letzter.isoformat()]["produkte"] == {c: 1})

    print("\nVerkaufsaktionen")
    saison = neu("Saisontorte", sichtbar_von="2027-06-01", sichtbar_bis="2027-08-31")
    ak = lambda **k: {"name": "Winteraktion", "von": "2026-12-15T08:00", "bis": "2026-12-20T18:00", "produkte": [str(b), str(saison)], "platz_kategorie": "1", **k}     # noqa: E731
    aid = sr.aktion_speichern(con, U, ak())
    lauf = datetime(2026, 12, 16, 9, 0)
    pruefe("T36a", "Entwurf ist nirgends sichtbar", not any(sr.aktionen_sichtbar(con, U, lauf, p) for p in ("kategorie", "start", "seite")))
    sr.aktion_status_setzen(con, U, aid, "freigegeben")
    sicht = lambda z: [p for p in ("kategorie", "start", "seite") if sr.aktionen_sichtbar(con, U, z, p)]       # noqa: E731
    pruefe("T36b", "nur der gewählte Platz", sicht(lauf) == ["kategorie"], sicht(lauf))
    sr.aktion_speichern(con, U, ak(platz_kategorie="", platz_start="1", platz_seite="1"), aid)
    pruefe("T36c", "andere Kombination einzeln schaltbar", sicht(lauf) == ["start", "seite"], sicht(lauf))
    grenzen = [sicht(datetime(2026, 12, t, h, m)) != [] for t, h, m in ((15, 7, 59), (15, 8, 0), (20, 17, 59), (20, 18, 0))]
    pruefe("T36d", "Beginn und Ende wirken minutengenau von selbst", grenzen == [False, True, True, False], grenzen)
    pruefe("T36e", "keine doppelte Produktanlage; Saisonprodukt außerhalb der Saison nicht in der Aktion", sr.aktionen_sichtbar(con, U, lauf, "start")[0]["produkte"] == [b])
    uebera = lambda z, p=b: wirft(op.preis_berechnen, con, U, [{"p": p, "m": 1, "a": aid}], z.date(), z)       # noqa: E731
    pruefe("T36f", "abgelaufene oder künftige Aktion nicht mehr bestellbar, normales Produkt weiterhin",
           uebera(datetime(2026, 12, 20, 18, 0)).code == "aktion" and uebera(datetime(2026, 12, 15, 7, 0)).code == "aktion" and uebera(lauf) is None and preis(tb)["summe_cent"] == 3000)
    pruefe("T37a", "Aktion gibt Saisonprodukt nicht frei, fremdes Produkt wird abgewiesen", uebera(lauf, saison).code == "produkt" and wirft(op.preis_berechnen, con, U, [{"p": c, "m": 1, "a": aid}], lauf.date(), lauf).code == "aktion")
    for r in sr.regeln_laden(con, U):
        sr.regel_loeschen(con, U, r["id"])
    sr.aktion_speichern(con, U, ak(platz_start="1", abhol_von="2026-12-19", abhol_bis="2026-12-23", uhrzeit="10:00", vorlauf_tage="1"), aid)
    pos = [{"p": b, "m": 1, "a": aid}]
    pruefe("T37b", "Abholfenster und Annahmeschluss der Aktion gelten zusätzlich, der normale Vorlauf (2 Tage) bleibt",
           not frei(pos, date(2026, 12, 18), datetime(2026, 12, 16, 9)) and not frei(pos, date(2026, 12, 24), datetime(2026, 12, 16, 9))
           and not frei(pos, date(2026, 12, 19), datetime(2026, 12, 18, 9)) and frei(pos, date(2026, 12, 19), datetime(2026, 12, 17, 9, 59))
           and not frei(pos, date(2026, 12, 19), datetime(2026, 12, 17, 10)) and frei(tb, date(2026, 12, 24), datetime(2026, 12, 16, 9)))
    op.sperrtag_setzen(con, U, "2026-12-21", "torte", "Test")
    regel(typ="menge", produkt_id=str(b), menge="0", von="2026-12-22")
    pruefe("T37c", "Sperrtag und Tagesmenge gelten auch in der Aktion", not frei(pos, date(2026, 12, 21), datetime(2026, 12, 16, 9)) and not frei(pos, date(2026, 12, 22), datetime(2026, 12, 16, 9)))
    f = wirft(sr.aktion_status_setzen, con, U, sr.aktion_speichern(con, U, {"name": "Winteraktion", "von": "2026-12-20T17:00", "bis": "2026-12-22T18:00", "produkte": [str(c)], "platz_start": "1"}), "freigegeben")
    pruefe("T37d", "zwei Startseitenbanner zur gleichen Zeit abgewiesen; gleicher Name bekommt eigene Adresse", f and f.code == "ueberschneidung" and len({x["slug"] for x in sr.aktionen_liste(con, U)}) == 2)
    pruefe("T37e", "Freigabe ohne Produkt, Ende oder Platz abgewiesen; Vitrine nicht möglich",
           all(wirft(sr.aktion_status_setzen, con, U, sr.aktion_speichern(con, U, ak(**k)), "freigegeben") for k in (dict(produkte=[]), dict(bis=""), dict(platz_kategorie="")))
           and wirft(sr.aktion_speichern, con, U, ak(produkte=[str(vit)])))
    pruefe("T37f", "eine freigegebene Aktion lässt sich nicht ungültig speichern", wirft(sr.aktion_speichern, con, U, ak(produkte=[]), aid) and sr.aktion_laden(con, U, aid)["produkte"])

    print("\nRegelstand für WordPress")
    rev, finger, daten = sr.regelstand(con, U)
    pruefe("T22a", "unveränderter Inhalt behält die Revision", sr.regelstand(con, U)[:2] == (rev, finger))
    pruefe("T22b", "nur verknüpfte Torten und Pralinen, keine Vitrinen, keine Kundendaten", {p["wp_id"] for p in daten["produkte"]} == {101, 102, 201, 202} and "Test Person" not in json.dumps(daten) and "example.org" not in json.dumps(daten))
    op.preis_setzen(con, U, b, 3300)
    con.commit()
    rev2, _, d2 = sr.regelstand(con, U)
    pruefe("T22c", "Preisänderung erhöht die Revision um eins", rev2 == rev + 1 and next(p for p in d2["produkte"] if p["wp_id"] == 102)["preis_cent"] == 3300)
    ms = [1_800_000_000_000]

    def ruf(revision=0, fehler=(), katalog=None, versatz=1000, **k):
        ms[0] += versatz
        return sr.abgleich(con, U, {"typ": sr.ABGLEICH_TYP, "zeit": ms[0], "nonce": "ab" * 16, "stand": {"revision": revision, "fehler": list(fehler)}, "katalog": katalog, **k}, ms[0])
    abbild = [{"wp_id": 101, "name": "Torte A", "status": "publish", "preis_cent": 3000, "beschreibung": "", "varianten": [
                  {"wp_id": 1011, "name": "15 cm", "preis_cent": 3000}, {"wp_id": 1012, "name": "20 cm", "preis_cent": 4100}, {"wp_id": 1014, "name": "30 cm", "preis_cent": 9000}]},
              {"wp_id": 301, "name": "Neue Torte | Nuß", "status": "publish", "preis_cent": None, "beschreibung": "Schön.", "bild_url": "https://opapeters.de/wp-content/x.jpg",
               "varianten": [{"wp_id": 3012, "name": "20 cm", "preis_cent": 4550}, {"wp_id": 3011, "name": "15 cm", "preis_cent": 3505}]}]
    antwort = ruf(katalog=abbild)
    pruefe("T22d", "Abruf liefert den Regelstand; vorher galt der Stand als ausstehend", antwort["revision"] == rev2 and antwort["regeln"] == d2 and sr.abgleich_stand(con, U)["lage"] == "ausstehend")
    ruf(rev2, [{"wp_id": 102, "text": "Produkt nicht gefunden"}])
    pruefe("T22e", "Fehler der Webseite sind sichtbar", sr.abgleich_stand(con, U)["lage"] == "fehler" and sr.abgleich_stand(con, U)["fehler"][0]["wp_id"] == 102)
    ruf(rev2)
    pruefe("T22f", "danach aktuell; das Abbild bleibt ohne neue Lieferung erhalten", sr.abgleich_stand(con, U)["lage"] == "aktuell" and len(sr.wp_katalog(con, U)) == 2)
    pruefe("T22g", "Wiederholung, alte Uhrzeit und falsches Format abgewiesen", all(wirft(ruf, **k) for k in (
        dict(versatz=0), dict(nonce="kurz"), dict(typ="x"), dict(katalog="x"), dict(katalog=[{"wp_id": "1"}]), dict(katalog=[{"wp_id": 5, "preis_cent": -1}])))
        and wirft(sr.abgleich, con, U, {"typ": sr.ABGLEICH_TYP, "zeit": ms[0], "nonce": "ab" * 16, "stand": {"revision": 0}}, ms[0] + 400_000).code == "zeit")
    unt = sr.unterschiede(op.produkt_laden(con, U, a), sr.wp_katalog(con, U)[0])
    pruefe("T22h", "Abweichungen je Größe benannt, fehlende Zuordnung sichtbar", [u[0] for u in unt] == ["Preis 20 cm", "Größe 30 cm"], unt)
    n = con.execute("SELECT COUNT(*) FROM shop_produkte").fetchone()[0]
    x = op.produkt_laden(con, U, sr.aus_wordpress_anlegen(con, U, 301, "torte"))
    pruefe("T22i", "Produkt übernommen: Preise je Größe genau, verknüpft, Rückschreiben aus, keine Personenzahl erfunden",
           [g["preis_cent"] for g in sr.groessen(x)] == [3505] and [x["preis_cent"] + o["aufpreis_cent"] for o in x["gruppen"][0]["optionen"]] == [4550, 3505]
           and x["wp_id"] == 301 and not x["wp_abgleich"] and all(o["personen_von"] is None for o in x["gruppen"][0]["optionen"]) and not sr.unterschiede(x, sr.wp_katalog(con, U)[1]), x)
    pruefe("T22j", "zweite Übernahme legt nichts doppelt an", wirft(sr.aus_wordpress_anlegen, con, U, 301, "torte") and con.execute("SELECT COUNT(*) FROM shop_produkte").fetchone()[0] == n + 1)
    roh = b'{"a":1}'
    sig = sr._signatur("geheim", sr.ZWECK_ANFRAGE, roh)
    pruefe("P14", "Signatur: richtig ja; falscher Zweck, anderer Inhalt, leeres Geheimnis nein", sr.anfrage_pruefen("geheim", roh, sig) and not sr.anfrage_pruefen("geheim", roh, sr._signatur("geheim", b"", roh))
           and not sr.anfrage_pruefen("geheim", roh + b" ", sig) and not sr.anfrage_pruefen("", roh, sr._signatur("", sr.ZWECK_ANFRAGE, roh)))
    pruefe("P15", "andere Firma sieht nichts", not sr.regelstand(con, 2)[2]["produkte"] and not sr.wp_katalog(con, 2) and not sr.aktionen_liste(con, 2))
    con.close()
    shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{sum(ERGEBNISSE)}/{len(ERGEBNISSE)} Prüfungen bestanden.")
    return 0 if all(ERGEBNISSE) else 1


if __name__ == "__main__":
    sys.exit(main())
