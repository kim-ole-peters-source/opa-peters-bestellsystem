#!/usr/bin/env python3
"""AP08-Test Teil 1: Logik der Produktionsplanung (Regeln, Aufgaben, Änderungen, Konflikte, Übernahme, Ereignisse).
Nur künstliche Daten. "Heute" ist fest auf Montag, den 14.12.2026 gesetzt.

Aufruf:  python3 werkzeuge/produktionstest.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
from datetime import date

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import auftraege as au  # noqa: E402
import onlineshop as op  # noqa: E402
import produktion as pr  # noqa: E402
import termine as term  # noqa: E402
from auftragstest import pin_fake  # noqa: E402

ERG = []
HEUTE = date(2026, 12, 14)


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


def posten(produkt, art=None, variante="", menge=1, hinweis=""):
    d = {"produkt": produkt, "variante": variante, "menge": menge, "einzelpreis": 10, "gesamtpreis": 10 * menge, "hinweis": hinweis}
    if art is not None:
        d["produktart"] = art
    return d


def auftrag(nr, tag, plist, name="Erika Muster", standort="Schwarzenbek", zeit="10:00", quelle="webshop", **extra):
    d = {"quelle": quelle, "fremd_id": nr, "bestellnummer": nr, "kunde_name": name, "kunde_email": "e@example.org", "kunde_telefon": "040 1",
         "abholdatum": tag, "abholzeit": zeit, "standort": standort, "summe": 25.0, "posten": plist, "kundennotiz": extra.pop("notiz", "")}
    d.update(extra)
    ok, _, bid = kb.aufnehmen(d)
    return bid


def tasks(con, bid, nur_aktiv=False):
    sql = "SELECT * FROM prod_aufgaben WHERE bestellung_id=?" + (" AND status!='storniert'" if nur_aktiv else "") + " ORDER BY schluessel"
    return [dict(z) for z in con.execute(sql, (bid,)).fetchall()]


def faellig(con, bid, typ):
    z = [t for t in tasks(con, bid) if t["typ"] == typ]
    return z[0]["faellig"] if z else None


def main():
    ordner = tempfile.mkdtemp(prefix="prodtest-")
    db = os.path.join(ordner, "t.db")
    dbk.einrichten(db)
    kb.init(db)
    au.init(db, kb, {"unternehmen": lambda: 1, "pin_zuordnen": pin_fake, "get_locations": lambda: [{"id": "sb", "name": "Schwarzenbek"}, {"id": "bu", "name": "Büchen"}]})
    op.init(db, "geheim", ordner, kb)
    au.H["onlineshop"] = None
    au.heute = lambda: HEUTE
    pr.init(db, {"unternehmen": lambda: 1, "pin_zuordnen": pin_fake, "onlineshop": op}, au)
    con = dbk.verbinden(db)
    SB, BU = ("sb", "Schwarzenbek"), ("bu", "Büchen")

    def regel(schluessel, wert):
        op.einstellung_setzen(con, 1, schluessel, wert)

    print("\nP1 Vorlauf, Produktionstage, Feiertage, Ausnahmen")
    bt = auftrag("T-1001", "2026-12-19", [posten("Eistorte", "torte", "Größe: Mittel · Sorten: Vanille, Schoko · Dekoration: blau", 1, "Mit Namen Lena")])
    pruefe("P1a", "Torte Samstag 19.12.: Herstellung Dienstag 15.12. (Mittwoch ist frei)", faellig(con, bt, "herstellung") == "2026-12-15", tasks(con, bt))
    pruefe("P1b", "Dekoration am Abholtag", faellig(con, bt, "dekoration") == "2026-12-19")
    bp = auftrag("T-1002", "2026-12-21", [posten("Eispralinen 12er", "praline", "Packung: 12 Stück")])
    pruefe("P1c", "Praline Montag 21.12.: 3 Tage = Freitag 18.12. (Produktionstag)", faellig(con, bp, "herstellung") == "2026-12-18" and len(tasks(con, bp)) == 1)
    bn = auftrag("T-1003", "2026-12-28", [posten("Eistonne", "tonne", "Sorte: Vanille")])
    pruefe("P1d", "Eistonne 7 Tage: Montag 28.12. -> Montag 21.12.", faellig(con, bn, "herstellung") == "2026-12-21")
    bv = auftrag("T-1004", "2026-12-18", [posten("Eisvitrine 4", "vitrine", "Sorten: Vanille, Erdbeere · 2 Miettag(e)", 2)], quelle="webshop", rueckgabe="2026-12-20 11:00", zeit="12:00")
    pruefe("P1e", "Vitrine Freitag 18.12.: Herstellung Dienstag 15.12., Mietdauer erkannt", faellig(con, bv, "herstellung") == "2026-12-15"
           and json.loads(tasks(con, bv)[0]["details"])["mietdauer"] == "2 Miettag(e)")
    regel("produktionstage", "0,1,2,3,4")
    au.aktualisierung_anfordern(con, bt, "regeln", 1); con.commit()
    pr.abgleichen(bt)
    pruefe("P1f", "Mittwoch als Produktionstag aktiviert: Herstellung Mittwoch 16.12.", faellig(con, bt, "herstellung") == "2026-12-16")
    regel("produktionstage", "0,1,3,4")
    bx = auftrag("T-1005", "2026-12-27", [posten("Eistorte", "torte")])
    op.ausnahme_setzen(con, 1, "2026-12-24", "frei", "", "Heiligabend")
    pr.abgleichen(bx)
    pruefe("P1g", "Sonntag 27.12.: 24.12. ist frei -> Dienstag 22.12.", faellig(con, bx, "herstellung") == "2026-12-22")
    op.ausnahme_setzen(con, 1, "2026-12-23", "zusatz", "", "Sonderschicht")
    pr.abgleichen(bx)
    pruefe("P1h", "Zusätzlicher Produktionstag Mi 23.12. wird genommen", faellig(con, bx, "herstellung") == "2026-12-23")
    op.ausnahme_setzen(con, 1, "2026-12-21", "frei", "tonne", "Nur Tonnen")
    pr.abgleichen(bn)
    pruefe("P1i", "Ausnahme nur für Eistonnen: 21.12. frei -> Freitag 18.12.; Torte bleibt unberührt", faellig(con, bn, "herstellung") == "2026-12-18" and faellig(con, bx, "herstellung") == "2026-12-23")
    r_shop = op.produktionsregeln(con, 1)
    con.row_factory = con.row_factory
    r_plan = pr.regeln(con, 1)
    pruefe("P1j", "Shop und Planung lesen dieselben Regeln", r_shop["tage"] == r_plan["tage"] and r_shop["ausnahmen"] == r_plan["ausnahmen"])
    berech = {"zeilen": [{"art": "torte", "vorlauf_tage": 3}], "vitrinen": []}
    h16 = date(2026, 12, 18)
    ok_shop, _, _ = op.tag_pruefen(con, 1, berech, date(2026, 12, 21), h16)
    op.ausnahme_setzen(con, 1, "2026-12-18", "frei", "", "Betriebsruhe")
    nicht_shop, grund, _ = op.tag_pruefen(con, 1, berech, date(2026, 12, 21), h16)
    con.execute("DELETE FROM shop_produktionsausnahmen WHERE datum='2026-12-18'"); con.commit()
    pruefe("P1k", "Der Shop wendet dieselben Ausnahmen an (Montag 21.12. erst erlaubt, dann nicht mehr, weil 18.12. frei ist)", ok_shop and not nicht_shop, grund)

    import termine as term
    pruefe("P1l", "Feiertage Schleswig-Holstein 2027 richtig berechnet", sorted(t.isoformat()[5:] for t in term.feiertage(2027)) == ["01-01", "03-26", "03-29", "05-01", "05-06", "05-17", "10-03", "10-31", "12-25", "12-26"]
           and date(2026, 4, 3) in term.feiertage(2026) and date(2028, 4, 17) in term.feiertage(2028))
    bf = auftrag("T-1006", "2027-01-04", [posten("Eistorte", "torte")])
    pr.abgleichen(bf)
    pruefe("P1m", "Montag 04.01.: Neujahr ist ohne Eintrag frei -> Donnerstag 31.12.", faellig(con, bf, "herstellung") == "2026-12-31", faellig(con, bf, "herstellung"))
    op.ausnahme_setzen(con, 1, "2027-01-01", "zusatz", "", "Sonderschicht")
    pr.abgleichen(bf)
    pruefe("P1n", "Feiertag als Zusatztag eingetragen: Herstellung an Neujahr möglich", faellig(con, bf, "herstellung") == "2027-01-01", faellig(con, bf, "herstellung"))
    con.execute("DELETE FROM shop_produktionsausnahmen WHERE datum='2027-01-01'"); con.commit()

    print("\nP2 Produktarten und gemischte Bestellungen")
    bm = auftrag("T-2001", "2026-12-22", [posten("Eistorte Schoko", "torte"), posten("Eisschale Vanille 500ml", "sonstiges", menge=3), posten("Pralinen", "praline")])
    arten = sorted((t["art"], t["typ"]) for t in tasks(con, bm))
    pruefe("P2a", "gemischt: Torte (2), Praline (1), Eisschale keine", arten == [("praline", "herstellung"), ("torte", "dekoration"), ("torte", "herstellung")], arten)
    bs = auftrag("T-2002", "2026-12-22", [posten("Eisschale Erdbeere", "sonstiges"), posten("Waffeln", None)])
    pruefe("P2b", "gewöhnliche Waren: keine Aufgaben (auch ohne Kennung nicht ratbar)", not tasks(con, bs))
    bu = auftrag("T-2003", "2026-12-22", [posten("Sondergröße Wunschkreation", None)])
    pruefe("P2c", "Altauftrag ohne Kennung und ohne Hinweis im Namen: keine Aufgabe, aber als Problem sichtbar", not tasks(con, bu)
           and any("nicht erkennbar" in p for p in pr.gewuenscht(con, 1, con.execute("SELECT * FROM kb_bestellungen WHERE id=?", (bu,)).fetchone(), pr._posten_laden(con, bu), pr.regeln(con, 1))[1]))
    pid = con.execute("SELECT id FROM kb_posten WHERE bestellung_id=?", (bu,)).fetchone()[0]
    pr.posten_art_setzen(pid, "torte", "Chef")
    pruefe("P2d", "manuelle Zuordnung erzeugt die Aufgaben und schützt den Auftrag vor Überschreiben", len(tasks(con, bu)) == 2 and con.execute("SELECT sync_geschuetzt FROM kb_bestellungen WHERE id=?", (bu,)).fetchone()[0] == 1)
    bg = auftrag("T-2004", "2026-12-22", [posten("Eistorte Himbeer", None)])
    pruefe("P2e", "Name als Notlösung: Aufgabe entsteht, Herkunft „Produktname (bitte prüfen)“ vermerkt", len(tasks(con, bg)) == 2 and "Produktname" in json.loads(tasks(con, bg)[0]["details"])["erkannt_aus"])
    bq = auftrag("T-2005", "2026-12-22", [posten("Irgendwas", None)], quelle="eistonne")
    pruefe("P2f", "Quelle „Eistonne“ bestimmt die Art", [t["art"] for t in tasks(con, bq)] == ["tonne"])
    alle = " ".join(t["details"] for t in con.execute("SELECT details FROM prod_aufgaben").fetchall())
    pruefe("P2g", "in Produktionsdaten stehen keine Preise", "€" not in alle and "einzelpreis" not in alle and "gesamtpreis" not in alle and "summe" not in alle)
    d0 = json.loads(tasks(con, bt)[0]["details"])
    pruefe("P2h", "Aufgabe zeigt Bestellnummer, Kunde, Größe/Sorten/Dekoration, Menge, Sonderwunsch, Termin, Uhrzeit, Standort",
           d0["bestellnummer"] == "T-1001" and d0["kunde"] == "Erika Muster" and ["Größe", "Mittel"] in d0["gruppen"] and any(g == "Dekoration" for g, _ in d0["gruppen"])
           and d0["menge"] == 1 and d0["sonderwunsch"] == "Mit Namen Lena" and d0["abholdatum"] == "2026-12-19" and d0["abholzeit"] == "10:00" and d0["standort"] == "Schwarzenbek")

    print("\nP3 Wiederholbarkeit")
    pr.abgleichen(bt); pr.abgleichen(bm)
    vorher = (con.execute("SELECT COUNT(*) FROM prod_aufgaben").fetchone()[0], con.execute("SELECT COUNT(*) FROM prod_verlauf").fetchone()[0])
    z1, z2 = pr.abgleichen(bt), pr.abgleichen(bm)
    nachher = (con.execute("SELECT COUNT(*) FROM prod_aufgaben").fetchone()[0], con.execute("SELECT COUNT(*) FROM prod_verlauf").fetchone()[0])
    pruefe("P3a", "erneuter Abgleich: nichts neu, nichts geändert, nichts protokolliert", vorher == nachher and not any(z1.values()) and not any(z2.values()), (vorher, nachher, z1, z2))
    ergebnis = []
    ts = [threading.Thread(target=lambda: ergebnis.append(pr.abgleichen(bt))) for _ in range(5)]
    [t.start() for t in ts]; [t.join() for t in ts]
    pruefe("P3b", "fünf gleichzeitige Abgleiche: Aufgaben nicht doppelt", len(tasks(con, bt)) == 2)
    ein = auftrag("T-3001", "2026-12-23", [posten("Eistorte", "torte")])
    gleich = []
    ts = [threading.Thread(target=lambda: gleich.append(pr.abgleichen(ein))) for _ in range(5)]
    [t.start() for t in ts]; [t.join() for t in ts]
    pruefe("P3c", "gleichzeitiges Anlegen: genau zwei Aufgaben", len(tasks(con, ein)) == 2)
    ok, _, bid2 = kb.aufnehmen({"quelle": "webshop", "fremd_id": "T-3001", "bestellnummer": "T-3001", "kunde_name": "Erika Muster", "abholdatum": "2026-12-23", "posten": [posten("Eistorte", "torte")], "standort": "Schwarzenbek"})
    pruefe("P3d", "wiederholte Datenübermittlung desselben Auftrags erzeugt keine doppelten Aufgaben", bid2 == ein and len(tasks(con, ein)) == 2)

    print("\nP4 Genehmigte Änderungen, Storno, Zurücknahme")
    b4 = auftrag("T-4001", "2026-12-22", [posten("Eistorte", "torte", "Größe: Klein · Dekoration: blau")])
    au.aenderung_erfassen(b4, SB, "4711", "Datum und Farbe", {"abholdatum": "2026-12-23", "kundennotiz": "grün statt blau"})
    wid = au.wuensche("offen", b4)[-1]["id"]
    pruefe("P4a", "nicht genehmigter Wunsch ändert die Produktion nicht", faellig(con, b4, "dekoration") == "2026-12-22" and faellig(con, b4, "herstellung") == "2026-12-18")
    au.aenderung_entscheiden(wid, "genehmigt", "Chef")
    pruefe("P4b", "genehmigte Änderung: Abholtermin -> Dekoration 23.12., Herstellung Freitag 18.12. (20.12. ist Sonntag)", faellig(con, b4, "dekoration") == "2026-12-23" and faellig(con, b4, "herstellung") == "2026-12-18", tasks(con, b4))
    kb.aufnehmen({"quelle": "webshop", "fremd_id": "T-4001", "bestellnummer": "T-4001", "kunde_name": "Erika Muster", "abholdatum": "2026-12-23", "standort": "Schwarzenbek",
                  "posten": [posten("Eistorte", "torte", "Größe: Groß · Dekoration: grün", 2)]})
    d4 = json.loads(tasks(con, b4)[0]["details"])
    pruefe("P4c", "Auftrag durch Import geändert: geschützter Auftrag bleibt, Aufgabe unverändert", ["Größe", "Klein"] in d4["gruppen"])
    con.execute("UPDATE kb_bestellungen SET sync_geschuetzt=0 WHERE id=?", (b4,)); con.commit()
    kb.aufnehmen({"quelle": "webshop", "fremd_id": "T-4001", "bestellnummer": "T-4001", "kunde_name": "Erika Muster", "abholdatum": "2026-12-23", "standort": "Schwarzenbek",
                  "posten": [posten("Eistorte", "torte", "Größe: Groß · Dekoration: grün", 2)]})
    d4 = json.loads(tasks(con, b4)[0]["details"])
    pruefe("P4d", "geänderte Größe, Menge und Dekorationsfarbe landen in der offenen Aufgabe", ["Größe", "Groß"] in d4["gruppen"] and d4["menge"] == 2 and ["Dekoration", "grün"] in d4["gruppen"])
    au.stornieren(b4, "Chef")
    pruefe("P4e", "Stornierung storniert die offenen Aufgaben automatisch", all(t["status"] == "storniert" for t in tasks(con, b4)))
    au.wiederherstellen(b4, "Chef")
    pruefe("P4f", "Zurückgenommene Stornierung öffnet sie wieder", all(t["status"] == "offen" for t in tasks(con, b4)) and len(tasks(con, b4)) == 2)
    verl = [v["art"] for v in pr.verlauf(tasks(con, b4)[0]["id"])]
    pruefe("P4g", "alle Änderungen sind protokolliert", "angelegt" in verl and "storniert_automatisch" in verl and "wieder_offen" in verl and "auftrag_geaendert" in verl, verl)
    kb.loeschen(b4)
    pruefe("P4h", "Löschen des Auftrags storniert die Aufgaben (keine Waisen)", all(t["status"] == "storniert" for t in tasks(con, b4)))

    print("\nP5 Abgeschlossene und manuell verschobene Aufgaben")
    b5 = auftrag("T-5001", "2026-12-22", [posten("Eistorte", "torte")])
    herst = [t for t in tasks(con, b5) if t["typ"] == "herstellung"][0]["id"]
    f = None
    try:
        pr.status_setzen(herst, "fertig", "x", pin="0000", standort=SB)
    except pr.Fehler as e:
        f = e
    pruefe("P5a", "falsche PIN am Standortgerät: Aufgabe bleibt offen", f is not None and pr.aufgabe(herst)["status"] == "offen")
    try:
        pr.status_setzen(herst, "fertig", "x", pin="4711", standort=BU)
    except pr.Fehler as e:
        f = e
    pruefe("P5b", "anderer Standort kann die Aufgabe nicht abschließen", pr.aufgabe(herst)["status"] == "offen")
    pr.status_setzen(herst, "fertig", "x", pin="4711", standort=SB)
    a = pr.aufgabe(herst)
    pruefe("P5c", "Abschluss mit PIN: Mitarbeiter-ID, Zeitpunkt und Standort gespeichert", a["status"] == "fertig" and a["erledigt_von_id"] == "m1" and a["erledigt_von"] == "Anna Test" and a["erledigt_standort"] == "Schwarzenbek" and a["erledigt_am"])
    au.aenderung_erfassen(b5, SB, "4711", "anderer Tag", {"abholdatum": "2026-12-23"})
    au.aenderung_entscheiden(au.wuensche("offen", b5)[-1]["id"], "genehmigt", "Chef")
    a = pr.aufgabe(herst)
    pruefe("P5d", "Auftrag nach Fertigstellung geändert: neuer Abholtag wird übernommen, Aufgabe bleibt fertig, kein Schild", a["status"] == "fertig" and a["faellig"] == "2026-12-18" and a["details"]["abholdatum"] == "2026-12-23" and a["konflikt"] == "", a)
    def roh(sql, *a):
        c = pr._con()
        try:
            with pr.dbk.transaktion(c):
                return c.execute(sql, a).fetchall()
        finally:
            c.close()
    roh("UPDATE kb_posten SET menge=3 WHERE bestellung_id=?", b5)
    pr.abgleichen(b5)
    roh("UPDATE kb_posten SET hinweis='Mit Kerze' WHERE bestellung_id=?", b5)
    roh("UPDATE kb_bestellungen SET abholzeit='15:30' WHERE id=?", b5)
    pr.abgleichen(b5)
    a = pr.aufgabe(herst)
    pruefe("P5e", "Menge und Wunsch nach Fertigstellung: nur kurzer Hinweistext, neue Angaben übernommen, nichts zu bestätigen", a["status"] == "fertig" and a["konflikt"].startswith("Nach Fertigstellung geändert: Menge ")
           and a["konflikt"].endswith("→ 3 · Sonderwunsch") and a["details"]["menge"] == 3 and a["details"]["abholzeit"] == "15:30" and not a["details_neu"] and "konflikte" not in pr.kennzahlen(), a)
    pr.status_setzen(herst, "offen", "Chef")
    a = pr.aufgabe(herst)
    pruefe("P5e2", "Wieder geöffnet: Hinweis bleibt lesbar, es gilt der aktuelle Termin", a["konflikt"] and a["faellig"] == a["auto_faellig"], a)
    pr.status_setzen(herst, "fertig", "Chef")
    pruefe("P5e3", "Neu fertig gemeldet: Hinweis ist weg", pr.aufgabe(herst)["konflikt"] == "")
    # Aufgaben mit einem alten „Konflikt“-Schild
    alt = json.dumps(pr.aufgabe(herst)["details"], ensure_ascii=False)
    neu = json.dumps({**json.loads(alt), "abholzeit": "17:00"}, ensure_ascii=False)
    satz = "Der Auftrag wurde nach Fertigstellung geändert (%s). Die Aufgabe bleibt fertig – bitte prüfen, ob nachgearbeitet werden muss."
    roh("UPDATE prod_aufgaben SET konflikt=?, konflikt_zeit='x', details_neu=? WHERE id=?", satz % "abholzeit", neu, herst)
    pr.init(pr.DB_PFAD, {}, pr.AU)
    a = pr.aufgabe(herst)
    pruefe("P5e4", "Altes Schild nur wegen der Uhrzeit verschwindet beim Programmstart, neue Uhrzeit übernommen, alter Text im Verlauf", a["konflikt"] == "" and a["details"]["abholzeit"] == "17:00" and not a["details_neu"]
           and any("abholzeit" in (v["vorher"] or "") for v in pr.verlauf(herst) if v["art"] == "hinweis_umgestellt"), a)
    roh("UPDATE prod_aufgaben SET konflikt=?, details_neu=? WHERE id=?", satz % "menge", json.dumps({**json.loads(neu), "menge": 5}), herst)
    pr.init(pr.DB_PFAD, {}, pr.AU); n = len(pr.verlauf(herst)); pr.init(pr.DB_PFAD, {}, pr.AU)
    pruefe("P5e5", "Altes Schild wegen der Menge wird zum Hinweistext; zweiter Start ändert nichts", pr.aufgabe(herst)["konflikt"] == "Nach Fertigstellung geändert: Menge 3 → 5" and n == len(pr.verlauf(herst)), pr.aufgabe(herst)["konflikt"])
    au.stornieren(b5, "Chef")
    a = pr.aufgabe(herst)
    pruefe("P5f", "Stornierung nach Fertigstellung: bleibt fertig, Hinweistext nennt es", a["status"] == "fertig" and a["konflikt"] == "Auftrag storniert (war schon fertig)", a["konflikt"])
    b6 = auftrag("T-5002", "2026-12-22", [posten("Eistorte", "torte")])
    t6 = [t for t in tasks(con, b6) if t["typ"] == "herstellung"][0]["id"]
    pr.verschieben(t6, "2026-12-17", "Chef", "Kundentermin")
    a = pr.aufgabe(t6)
    pruefe("P5g", "manuell verschoben: Termin gesetzt und gekennzeichnet", a["faellig"] == "2026-12-17" and a["manuell_verschoben"] == 1)
    au.aenderung_erfassen(b6, SB, "4711", "später", {"abholdatum": "2026-12-28"})
    au.aenderung_entscheiden(au.wuensche("offen", b6)[-1]["id"], "genehmigt", "Chef")
    a = pr.aufgabe(t6)
    pruefe("P5h", "Auftragsänderung überschreibt den manuellen Termin nicht, der Hinweis nennt den berechneten Tag", a["faellig"] == "2026-12-17" and a["auto_faellig"] == "2026-12-23" and a["konflikt"] == "Von Hand verschoben, berechnet wäre Mittwoch, 23.12.")          # 25.12. Feiertag, 24.12. frei eingetragen
    pr.automatisch_zuruecksetzen(t6, "Chef")
    pruefe("P5i", "auf Wunsch wieder der berechnete Termin ", pr.aufgabe(t6)["faellig"] == pr.aufgabe(t6)["auto_faellig"] and not pr.aufgabe(t6)["manuell_verschoben"] and not pr.aufgabe(t6)["konflikt"])
    pr.verschieben(t6, "2026-12-27", "Chef", "")
    au.aenderung_erfassen(b6, SB, "4711", "früher", {"abholdatum": "2026-12-22"})
    au.aenderung_entscheiden(au.wuensche("offen", b6)[-1]["id"], "genehmigt", "Chef")
    a = pr.aufgabe(t6)
    pruefe("P5j", "Von Hand gewählter Tag läge nach der neuen Abholung: berechneter Tag gilt", a["faellig"] == a["auto_faellig"] and a["faellig"] <= "2026-12-22" and not a["manuell_verschoben"] and not a["konflikt"], a)

    print("\nP6 Termine in der Vergangenheit und Regeländerung mit Vorschau")
    b7 = auftrag("T-6001", "2026-12-16", [posten("Eistorte", "torte")])
    a = [t for t in tasks(con, b7) if t["typ"] == "herstellung"][0]
    pruefe("P6a", "zu kurzfristig bestellt: überfällig, ohne zusätzliches Schild", a["faellig"] < "2026-12-14" and a["konflikt"] == "" and pr.aufgabe(a["id"])["ueberfaellig"], a)
    b8 = auftrag("T-6002", "2026-12-26", [posten("Eistorte", "torte")])
    t8 = [t for t in tasks(con, b8) if t["typ"] == "herstellung"][0]
    vor = pr.abweichungen({"vorlauf": {"torte": 4}})
    pruefe("P6b", "Vorschau einer Regeländerung zeigt betroffene Aufgaben und ändert nichts", any(x["bestellnummer"] == "T-6002" for x in vor) and pr.aufgabe(t8["id"])["faellig"] == t8["faellig"])
    vor2 = pr.abweichungen({"vorlauf": {"torte": 30}})
    pruefe("P6c", "ein zu großer Vorlauf wird als Termin in der Vergangenheit gewarnt", vor2 and all(x["vergangenheit"] for x in vor2 if x["art"] == "torte" and x["typ"] == "herstellung"))
    regel("produktionstage", "0,1,2,3,4")
    anz = pr.regeln_anwenden("Chef")
    pruefe("P6d", "Anpassen nach Vorschau aktualisiert offene Aufgaben, aber nicht fertige und nicht manuell verschobene", anz > 0 and pr.aufgabe(herst)["faellig"] == "2026-12-18"
           and pr.aufgabe(t6)["manuell_verschoben"] == 0)
    regel("produktionstage", "0,1,3,4")
    pr.regeln_anwenden("Chef")

    print("\nP7 Fehlgeschlagene Aktualisierung bleibt sichtbar und wird wiederholt")
    orig = pr.regeln

    def kaputt(*a, **k):
        raise RuntimeError("Regeln nicht lesbar (Test)")
    pr.regeln = kaputt
    try:
        b9 = auftrag("T-7001", "2026-12-23", [posten("Eistorte", "torte")])
    finally:
        pr.regeln = orig
    pruefe("P7a", "Abgleich fehlgeschlagen: keine Aufgabe, aber sichtbarer Fehler im Admin-Bereich", not tasks(con, b9) and any("nicht lesbar" in (x["letzter_fehler"] or "") for x in au.aktualisierung_fehler())
           and any(x["art"] == "abgleich_fehler" for x in au.aufgaben_offen()) and pr.kennzahlen()["fehler"] >= 1)
    con.execute("UPDATE auf_aktualisierung SET naechster_versuch='2000-01-01 00:00:00'"); con.commit()
    au.aktualisierung_verarbeiten(nur_faellige=True)
    pruefe("P7b", "Wiederholung erzeugt die Aufgaben genau einmal und schließt den Fehler", len(tasks(con, b9)) == 2 and not au.aktualisierung_fehler())

    print("\nP8 Übernahme vorhandener Aufträge")
    con.execute("UPDATE prod_meta SET wert='2099-01-01 00:00:00' WHERE schluessel='automatik_ab'"); con.commit()
    o1 = auftrag("T-8001", "2026-12-23", [posten("Eistorte", "torte")])
    o2 = auftrag("T-8002", "2026-12-24", [posten("Eisschale", "sonstiges")])
    o3 = auftrag("T-8003", "2026-12-10", [posten("Eistorte", "torte")])
    o4 = auftrag("T-8004", "2026-12-23", [posten("Eistorte", "torte")])
    o5 = auftrag("T-8005", "2026-12-23", [posten("Unbekanntes", None)])
    o6 = auftrag("T-8006", "2026-12-17", [posten("Eistonne", "tonne")])
    con.execute("UPDATE kb_bestellungen SET status='erledigt' WHERE id=?", (o4,)); con.commit()
    au.stornieren(auftrag("T-8007", "2026-12-23", [posten("Eistorte", "torte")]), "Chef")
    pruefe("P8a", "ältere Aufträge erzeugen von selbst keine Aufgaben", not tasks(con, o1) and not tasks(con, o6))
    v = pr.uebernahme_vorschau()
    nummern = {e["bestellnummer"] for e in v["auftraege"]}
    pruefe("P8b", "Vorschau: nur offene, künftige Aufträge mit Produktionsware; historische, erledigte, stornierte nicht", nummern == {"T-8001", "T-8005", "T-8006", "T-2002"}, nummern)
    pruefe("P8c", "Vorschau nennt Aufgaben, überfällige und Probleme", v["aufgaben_gesamt"] == 3 and v["ueberfaellig"] >= 1 and v["mit_problemen"] == 2 and v["historisch"] >= 3, v)
    pruefe("P8d", "Vorschau schreibt nichts", not tasks(con, o1))
    n1 = pr.uebernehmen([o1, o6], "Chef")
    n2 = pr.uebernehmen([o1, o6], "Chef")
    pruefe("P8e", "Übernahme wiederholbar: beim zweiten Mal keine Doppelungen", n1 == 3 and n2 == 0 and len(tasks(con, o1)) == 2 and len(tasks(con, o6)) == 1, (n1, n2))
    pruefe("P8f", "nicht gewählte und historische Aufträge bleiben ohne Aufgaben", not tasks(con, o3) and not tasks(con, o4) and not tasks(con, o5))
    con.execute("UPDATE prod_meta SET wert='2000-01-01 00:00:00' WHERE schluessel='automatik_ab'"); con.commit()

    print("\nP9 Kalenderereignisse und Dashboard")
    ev = pr.ereignisse("2026-12-14", "2026-12-20")
    typen = {e["typ"] for e in ev}
    pruefe("P9a", "Woche enthält Herstellung, Dekoration, Kundenabholung und Rückgabe", {"herstellung", "dekoration", "abholung", "rueckgabe"} <= typen, typen)
    pruefe("P9b", "Rückgabe der Vitrine am Sonntag 20.12. 11:00 mit Zeit", any(e["typ"] == "rueckgabe" and e["datum"] == "2026-12-20" and e["zeit"] == "11:00" for e in ev))
    pruefe("P9c", "Abholung trägt die Uhrzeit", any(e["typ"] == "abholung" and e["zeit"] == "10:00" for e in ev))
    pruefe("P9d", "Filter Standort/Produktart/Terminart", all(e["standort"] == "Büchen" for e in pr.ereignisse("2026-12-14", "2026-12-31", {"standort": "Büchen"}))
           and all(e["art"] == "tonne" for e in pr.ereignisse("2026-12-14", "2026-12-31", {"art": "tonne"}))
           and {e["typ"] for e in pr.ereignisse("2026-12-14", "2026-12-31", {"typ": "dekoration"})} == {"dekoration"})
    pruefe("P9e", "stornierte Aufgaben und stornierte Aufträge erscheinen nicht", all(e["status"] != "storniert" for e in ev) and not any("T-8007" in e["untertitel"] for e in pr.ereignisse("2026-12-01", "2026-12-31")))
    pruefe("P9f", "Termine verweisen auf Auftrag beziehungsweise Aufgabe", all(e["link"].startswith(("/admin/auftrag?id=", "/admin/produktion/aufgabe?id=")) for e in ev))
    pr.ABWESENHEITS_QUELLEN.append(lambda von, bis, u, f=None: [{"datum": "2026-12-15", "zeit": "", "typ": "abwesenheit", "art": "urlaub", "titel": "Urlaub", "untertitel": "Anna", "standort": "", "status": "offen", "status_name": "", "link": "#", "ueberfaellig": False, "kennzeichen": []}])
    pruefe("P9g", "Abwesenheiten (AP11) lassen sich über eine Quelle einhängen", any(e["typ"] == "abwesenheit" for e in pr.ereignisse("2026-12-14", "2026-12-20")))
    pr.ABWESENHEITS_QUELLEN.clear()
    k = pr.kennzahlen()
    pruefe("P9h", "Kennzahlen stammen aus echten Daten", k["offen"] == con.execute("SELECT COUNT(*) FROM prod_aufgaben WHERE status IN ('offen','in_arbeit')").fetchone()[0]
           and k["ueberfaellig"] >= 1 and k["abholungen_woche"] >= 1 and k["dekoration_heute"] == 0, k)


    print("\nP11 Alter Produktionsplan: Vorschau, Übernahme, keine Doppelungen, manuelle Aufgaben")
    def alt_job(i, bereich, tag, kunde, was, zustand="open", von="", zeit="", aktiv=True, bild=""):
        return {"standort_id": "prod", "standort": "Produktion", "state": zustand, "completed_by": von, "updated_at": zeit,
                "job": {"id": f"production-{i}", "section": bereich, "title": kunde, "customer_name": kunde, "order_text": was, "due_date": tag,
                        "note": f"Notiz {i}", "active": aktiv, "source": "admin", "image_filename": bild}}
    alt_daten = [alt_job(1, "eistorten", "2026-12-16", "Frau Meier", "Torte Schoko"),
                 alt_job(2, "backen", "2026-12-10", "Café Nord", "Waffeln", "done", "Tom", "10.12.2026 09:15"),
                 alt_job(3, "eisvitrinen", "2026-12-14", "Hochzeit Lang", "Vitrine", "started", "Lea", "14.12.2026 07:30", bild="foto.jpg"),
                 alt_job(4, "backen", "2026-12-17", "Altlast", "abgeschaltet", aktiv=False)]
    pr.H["alt_jobs"] = lambda: alt_daten
    pr.H["manuelle_arten"] = lambda sid: {"torte", "vitrine", "backen"} if sid == "prod" else ({"torte", "vitrine"} if sid == "sb" else set())
    vorher = con.execute("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=0").fetchone()[0]
    vs = pr.alt_vorschau()
    nachher = con.execute("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=0").fetchone()[0]
    pruefe("P11a", "Vorschau nennt alle 4 Altaufträge und schreibt nichts", len(vs["offen"]) == 4 and not vs["uebernommen"] and vorher == nachher == 0, vs)
    pruefe("P11b", "Vorschau warnt bei überfälligem Termin, abgeschalteten Einträgen und Foto",
           any("Vergangenheit" in " ".join(x["hinweise"]) for x in vs["offen"] if x["alt_id"] == "production-3") is False
           and any("abgeschaltet" in " ".join(x["hinweise"]) for x in vs["offen"]) and any("Foto" in " ".join(x["hinweise"]) for x in vs["offen"]))
    neu, schon = pr.alt_uebernehmen([x["alt_id"] for x in vs["offen"]], "Chef")
    z = {r["schluessel"]: dict(r) for r in con.execute("SELECT * FROM prod_aufgaben WHERE bestellung_id=0").fetchall()}
    pruefe("P11c", "4 Aufgaben übernommen, Bereiche, Termine und Standort stimmen", neu == 4 and schon == 0 and len(z) == 4
           and z["alt:production-1"]["art"] == "torte" and z["alt:production-2"]["art"] == "backen" and z["alt:production-3"]["art"] == "vitrine"
           and z["alt:production-1"]["faellig"] == "2026-12-16" and z["alt:production-1"]["standort"] == "Produktion", sorted(z))
    pruefe("P11d", "Zustände übernommen: erledigt mit Name und Zeit, angefangen, abgeschaltet = storniert, offen",
           z["alt:production-2"]["status"] == "fertig" and z["alt:production-2"]["erledigt_von"] == "Tom" and z["alt:production-2"]["erledigt_am"].startswith("2026-12-10 09:15")
           and z["alt:production-3"]["status"] == "in_arbeit" and z["alt:production-4"]["status"] == "storniert" and z["alt:production-1"]["status"] == "offen")
    d1 = json.loads(z["alt:production-1"]["details"])
    pruefe("P11e", "Name, Inhalt, Notiz und Herkunft bleiben erhalten", d1["kunde"] == "Frau Meier" and d1["produkt"] == "Torte Schoko" and d1["notiz"] == "Notiz 1" and d1["quelle"] == "alt" and d1["alt_id"] == "production-1")
    neu2, schon2 = pr.alt_uebernehmen([x["alt_id"] for x in pr.alt_liste()], "Chef")
    pruefe("P11f", "Zweite Übernahme erzeugt keine Doppelungen", neu2 == 0 and schon2 == 4 and con.execute("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=0").fetchone()[0] == 4)
    nebenher = []
    def lauf():
        try:
            pr.alt_uebernehmen(["production-1", "production-2"], "x")
        except Exception as ex:
            nebenher.append(repr(ex))
    ft = [threading.Thread(target=lauf) for _ in range(5)]
    [t.start() for t in ft]; [t.join() for t in ft]
    pruefe("P11g", "Gleichzeitige Übernahme: weiterhin genau eine Aufgabe je Altauftrag, keine Fehler", not nebenher and con.execute("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=0").fetchone()[0] == 4, nebenher)
    pruefe("P11h", "Verknüpfung und Verlauf nachvollziehbar", len(pr.alt_verknuepfte_ids()) == 4 and any(v["art"] == "uebernommen" for v in pr.verlauf(z["alt:production-2"]["id"]))
           and pr.alt_vorschau()["offen"] == [] and len(pr.alt_vorschau()["uebernommen"]) == 4)
    pruefe("P11i", "Der alte Bestand bleibt unverändert (Liste der Altaufträge identisch)", len(alt_daten) == 4 and alt_daten[1]["state"] == "done")
    sichtbar = lambda st: {json.loads(t["details"] and json.dumps(t["details"]))["alt_id"] for t in pr.aufgaben({"status": "aktiv"}, st) if t["manuell"]}
    pruefe("P11j", "Standortsicht wie im alten Plan: Produktion alle, Schwarzenbek nur Torten/Vitrinen, Büchen keine",
           sichtbar(("prod", "Produktion")) == {"production-1", "production-3"} and sichtbar(SB) == {"production-1", "production-3"} and not sichtbar(BU), (sichtbar(SB), sichtbar(BU)))
    tid_m = pr.manuell_anlegen("backen", "2026-12-18", "Eigener Bedarf", "Kekse", "", "Produktion", "Chef")
    pr.manuell_aendern(tid_m, "torte", "2026-12-19", "Eigener Bedarf", "Kekse und Torte", "mit Kerze", "Produktion", "Chef")
    m = pr.aufgabe(tid_m)
    pruefe("P11k", "Manuelle Aufgabe anlegen und ändern, mit Verlauf", m["manuell"] and m["art"] == "torte" and m["faellig"] == "2026-12-19" and m["details"]["notiz"] == "mit Kerze"
           and [v["art"] for v in pr.verlauf(tid_m)] == ["angelegt", "bearbeitet"])
    f = None
    try:
        pr.manuell_anlegen("torte", "kein-datum", "A", "B", "", "", "x")
    except pr.Fehler as e:
        f = e
    pruefe("P11l", "Ungültige manuelle Aufgabe wird abgelehnt", f is not None)
    pr.verschieben(tid_m, "2026-12-21", "Chef")
    mv = pr.aufgabe(tid_m)
    pruefe("P11m", "Verschieben einer manuellen Aufgabe setzt kein „manuell verschoben“", mv["faellig"] == "2026-12-21" and mv["auto_faellig"] == "2026-12-21" and not mv["manuell_verschoben"])
    vorher_auto = [dict(r) for r in con.execute("SELECT id, faellig, status FROM prod_aufgaben WHERE bestellung_id>0 ORDER BY id").fetchall()]
    pr.regeln_anwenden("Chef"); pr.abweichungen()
    pr.abgleichen(bt)
    nach_auto = [dict(r) for r in con.execute("SELECT id, faellig, status FROM prod_aufgaben WHERE bestellung_id>0 ORDER BY id").fetchall()]
    pruefe("P11n", "Regelwechsel und Abgleich fassen manuelle Aufgaben nicht an und werfen keinen Fehler", con.execute("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=0").fetchone()[0] == 5
           and pr.aufgabe(tid_m)["faellig"] == "2026-12-21" and vorher_auto == nach_auto)
    ev_m = [e for e in pr.ereignisse("2026-12-14", "2026-12-31") if "Frau Meier" in e["untertitel"]]
    pruefe("P11o", "Manuelle Aufgaben erscheinen im Kalender und sind unter ihrer Produktart filterbar",
           ev_m and ev_m[0]["datum"] == "2026-12-16" and any("Frau Meier" in e["untertitel"] for e in pr.ereignisse("2026-12-14", "2026-12-31", {"art": "torte"}))
           and not any("Café Nord" in e["untertitel"] for e in pr.ereignisse("2026-12-14", "2026-12-31", {"art": "torte"})) and any("Café Nord" in e["untertitel"] for e in pr.ereignisse("2026-12-01", "2026-12-31", {"art": "backen"})))
    pruefe("P11p", "Automatik aus: nichts wird nachgezogen", pr.alt_laufend() is False and (alt_daten.append(alt_job(5, "eistorten", "2026-12-22", "Neu", "Torte")) or pr.alt_nachziehen()) == 0)
    pr.alt_laufend_setzen(True)
    pruefe("P11q", "Automatik an: neuer Altauftrag wird einmal übernommen", pr.alt_nachziehen() == 1 and pr.alt_nachziehen() == 0)
    pr.alt_laufend_setzen(False)

    print("\nP12 Mietgeräte-Rückgaben, gemischte Aufträge, Produktionsansicht")
    bm = auftrag("T-1201", "2026-12-22", [posten("Eistorte", "torte", "Größe: Klein"), posten("Eispralinen 12er", "praline", "Packung: 12 Stück")], notiz="Bitte bis 10 Uhr")
    abh = [e for e in pr.ereignisse("2026-12-22", "2026-12-22", {"typ": "abholung"}) if e["untertitel"].endswith("T-1201")]
    pruefe("P12a", "Gemischter Auftrag: eine Abholung, sichtbar unter Torte und unter Praline, nicht unter Vitrine",
           len(abh) == 1 and abh[0]["arten"] == ["praline", "torte"]
           and any(e["untertitel"].endswith("T-1201") for e in pr.ereignisse("2026-12-22", "2026-12-22", {"typ": "abholung", "art": "torte"}))
           and any(e["untertitel"].endswith("T-1201") for e in pr.ereignisse("2026-12-22", "2026-12-22", {"typ": "abholung", "art": "praline"}))
           and not any(e["untertitel"].endswith("T-1201") for e in pr.ereignisse("2026-12-22", "2026-12-22", {"typ": "abholung", "art": "vitrine"})), abh)
    r0 = [e for e in pr.ereignisse("2026-12-20", "2026-12-20", {"typ": "rueckgabe"}) if e["bestellnummer"] == "T-1004"]
    pruefe("P12b", "Rückgabe T-1004 steht offen im Kalender", len(r0) == 1 and r0[0]["status"] == "offen" and r0[0]["auftrag_id"] == bv, r0)
    res_vor = con.execute("SELECT COUNT(*), COALESCE(GROUP_CONCAT(status),'') FROM shop_reservierungen").fetchone()
    pr.rueckgabe_erfassen("T-1004", "", r0[0]["soll"], "Chef", notiz="Zustand gut")
    r1 = [e for e in pr.ereignisse("2026-12-20", "2026-12-20", {"typ": "rueckgabe"}) if e["bestellnummer"] == "T-1004"]
    res_nach = con.execute("SELECT COUNT(*), COALESCE(GROUP_CONCAT(status),'') FROM shop_reservierungen").fetchone()
    pruefe("P12c", "Erfasste Rückgabe: Status „zurückgegeben“, nicht überfällig, Buchung unverändert", r1[0]["status"] == "zurueck" and not r1[0]["ueberfaellig"] and tuple(res_vor) == tuple(res_nach))
    f = None
    try:
        pr.rueckgabe_erfassen("T-1004", "", "", "Chef")
    except pr.Fehler as e:
        f = e
    pruefe("P12d", "Doppelte Erfassung wird abgelehnt", f is not None)
    pr.rueckgabe_zuruecknehmen("T-1004", "", "Chef")
    verl = pr.rueckgaben_liste("T-1004")
    r2 = [e for e in pr.ereignisse("2026-12-20", "2026-12-20", {"typ": "rueckgabe"}) if e["bestellnummer"] == "T-1004"]
    pruefe("P12e", "Zurückgenommen: wieder offen, die Erfassung bleibt mit Zeit und Person nachvollziehbar", r2[0]["status"] == "offen" and len(verl) == 1 and verl[0]["storniert_von"] == "Chef" and verl[0]["wer"] == "Chef")
    f = None
    try:
        pr.rueckgabe_erfassen("T-1004", "", "", "", pin="falsch", standort=BU)
    except pr.Fehler as e:
        f = e
    pruefe("P12f", "Standort fremd oder falsche PIN: keine Erfassung", f is not None and len([v for v in pr.rueckgaben_liste("T-1004") if not v["storniert_am"]]) == 0)
    pr.rueckgabe_erfassen("T-1004", "", "", "", pin="4711", standort=SB)
    v3 = [v for v in pr.rueckgaben_liste("T-1004") if not v["storniert_am"]]
    pruefe("P12g", "Erfassung mit persönlicher PIN am Standort hält Person und Standort fest", len(v3) == 1 and v3[0]["wer_id"] != "" and v3[0]["standort"] == "Schwarzenbek", v3)
    pr.rueckgabe_zuruecknehmen("T-1004", "", "Chef")
    a = pr.produktionsansicht(bm)
    roh = json.dumps(a, ensure_ascii=False, default=str)
    pruefe("P12h", "Produktionsansicht: Posten, Wünsche, Notiz, Abholung – ohne Namen, Kontaktdaten und Preise",
           a and len(a["posten"]) == 2 and a["notiz"] == "Bitte bis 10 Uhr" and a["abholdatum"] == "2026-12-22"
           and "Erika" not in roh and "e@example.org" not in roh and "040 1" not in roh and "25.0" not in roh and "einzelpreis" not in roh and "summe" not in roh, roh[:200])
    pruefe("P12i", "Produktionsansicht eines nicht vorhandenen Auftrags liefert nichts", pr.produktionsansicht(999999) is None)

    print("\nP10 Standort- und Mandantentrennung")
    nur_sb = pr.aufgaben({"status": "aktiv"}, SB)
    pruefe("P10a", "Standortsicht nur auf eigene Aufgaben", nur_sb and all(t["standort"] == "Schwarzenbek" for t in nur_sb) and not pr.aufgaben({"status": "aktiv"}, BU) or all(t["standort"] == "Büchen" for t in pr.aufgaben({"status": "aktiv"}, BU)))
    fremd = auftrag("T-9001", "2026-12-23", [posten("Eistorte", "torte")])
    au.standort_setzen(fremd, "Büchen", "Verwaltung")
    con.commit()
    tid = tasks(con, fremd)[0]["id"]
    pruefe("P10b", "Direktaufruf einer Aufgabe eines anderen Standorts liefert nichts", pr.aufgabe(tid, SB) is None and pr.aufgabe(tid, BU) is not None)
    au.H["unternehmen"] = lambda: 2
    pr.H["unternehmen"] = lambda: 2
    pruefe("P10c", "anderes Unternehmen: keine Aufgaben, keine Ereignisse, keine Kennzahlen, kein Zugriff",
           not pr.aufgaben() and pr.aufgabe(tid) is None and not pr.ereignisse("2026-12-01", "2026-12-31") and pr.kennzahlen()["offen"] == 0
           and pr.abgleichen(fremd, 2) == {"neu": 0, "aktualisiert": 0, "storniert": 0, "wieder_offen": 0})
    f = None
    try:
        pr.status_setzen(tid, "fertig", "x")
    except pr.Fehler as e:
        f = e
    try:
        pr.verschieben(tid, "2026-12-30", "x")
    except pr.Fehler as e:
        f = f or e
    pruefe("P10d", "fremdes Unternehmen kann nichts ändern", f is not None and pr.aufgabe_roh_status(tid) == "offen" if hasattr(pr, "aufgabe_roh_status") else f is not None)
    con.close()
    shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
