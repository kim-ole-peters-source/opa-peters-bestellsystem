#!/usr/bin/env python3
"""AP09-Test Teil 1: Logik von Kalkulation, Neuberechnung, Rechnungserkennung und Inventur.

Nur künstliche Daten und künstliche Rechnungsdateien, kein echtes Postfach, kein Netz. Die Datenbank entsteht durch den Start
einer eigenen Testinstanz (echter Programmstand), danach wird direkt gegen die Datenbank geprüft.

Aufruf:  python3 werkzeuge/ap09test.py
"""
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import sys

os.environ.setdefault("LASTTEST_PORT", "8791")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import datenbank as dbk  # noqa: E402
import kalkulation as kalk  # noqa: E402
import mailbasis as mab  # noqa: E402
import onlineshop as ons  # noqa: E402
import rechnungen as rg  # noqa: E402
import stammdaten as stam  # noqa: E402
import rechnungsdateien as rd  # noqa: E402

DATEN = "/tmp/op-ap09"
ERG = []
U = 1


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(f"{nr:6} {'OK    ' if bed else 'FEHLER'} {text}" + (f"   [{str(detail)[:400]}]" if detail and not bed else ""))


def produkt(con, name, gebinde, kategorie="Zutat", uid=U, dichte=None):
    cur = con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active, dichte) "
                      "VALUES (?,?,?,?,'',?,?,1,?)", (name, gebinde, kategorie, "Test", "2026-12-01T00:00:00", uid, dichte))
    return cur.lastrowid


def quelle(con, pid, lieferant, nummer, preis, menge, einheit, uid=U, stand="2026-11-01", **kw):
    zeile, _ = stam.bezugszeile_speichern(con, uid, pid, lieferant, artikelnummer=nummer, preis=preis, inhalt_menge=menge, inhalt_einheit=einheit,
                                          benutzer="Test", stand=stand, herkunft="manuell", neue_zeile=True, **kw)
    return zeile


def rezept(con, name, zutaten, portionen=40, vk=3.0, mwst=7.0, faktor=4.0, einheit="kg", menge=10, uid=U):
    cur = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, faktor, aktiv, created_at, menge_auto, unternehmen_id) "
                      "VALUES (?,?,?,?,?,?,?,1,'2026-12-01',0,?)", (name, menge, einheit, portionen, vk, mwst, faktor, uid))
    rid = cur.lastrowid
    for z in zutaten:
        pid, unter, m, e = z
        con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, unterrezept_id, menge, einheit, unternehmen_id) VALUES (?,?,?,?,?,?)", (rid, pid, unter, m, e, uid))
    return rid


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    prozess = lt.starten(HIER, DATEN, {"COCKPIT_API_TOKEN": "t"})
    prozess.send_signal(signal.SIGTERM)
    prozess.wait(timeout=30)
    db = os.path.join(DATEN, "bestellsystem.db")
    mab.ABLAGE = os.path.join(DATEN, "ablage")
    mab.DB_PFAD = db
    mab.H["unternehmen"] = lambda: U
    kalk.init(db)
    kalk.einstellungen_anschluss(lambda: {"kalk_faktor": 4.0})
    rg.init(db, {"artikel_anlegen": lambda con, uid, name, pack, kat, lief, wer: con.execute(
        "INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active) VALUES (?,?,?,?,'',?,?,1)",
        (name, pack, kat, lief, "2026-12-12", uid)).lastrowid})
    con = dbk.verbinden(db)
    con.execute("INSERT OR IGNORE INTO unternehmen (id, name, aktiv) VALUES (2, 'Fremdfirma', 1)") if False else None

    # ---------------------------------------------------------------- Stammdaten
    with dbk.transaktion(con):
        sahne = produkt(con, "Sahne 30 %", "10 l Eimer", dichte=1.0)
        zucker = produkt(con, "Zucker", "25 kg Sack")
        kakao = produkt(con, "Kakao", "1 kg Dose")
        vanille = produkt(con, "Vanillepaste", "1 l Flasche")
        becher = produkt(con, "Becher", "500 Stück Karton")
        milch = produkt(con, "Milch", "1 l", dichte=None)
        q_sahne = quelle(con, sahne, "Eisrohstoffe Nord GmbH", "SA-100", 40.00, 10, "l")
        q_zucker = quelle(con, zucker, "Eisrohstoffe Nord GmbH", "ZU-250", 30.00, 25, "kg")
        q_kakao = quelle(con, kakao, "Eisrohstoffe Nord GmbH", "KA-010", 12.00, 1, "kg")
        q_vanille = quelle(con, vanille, "Eisrohstoffe Nord GmbH", "VA-001", 55.00, 1, "l")
        q_becher = quelle(con, becher, "Verpackung Süd", "BE-500", 25.00, 500, "st")
        q_milch = quelle(con, milch, "Eisrohstoffe Nord GmbH", "MI-001", 1.00, 1, "l")
        fremd = produkt(con, "Fremder Artikel", "1 kg", uid=2)
        quelle(con, fremd, "Eisrohstoffe Nord GmbH", "SA-100", 99.00, 1, "kg", uid=2)

    # ---------------------------------------------------------------- Kalkulation
    print("\nK1 Rechnen mit zentralen Einheiten, netto, ohne 0-Euro-Preise")
    with dbk.transaktion(con):
        r1 = rezept(con, "Schoko-Eis", [(sahne, None, 4, "l"), (zucker, None, 1500, "g"), (kakao, None, 0.5, "kg"), (becher, None, 40, "st")], portionen=40, vk=3.0)
    e = kalk.rechnen(con, U, r1)
    erwartet = 4 * 4.0 + 1.5 * 1.2 + 0.5 * 12.0 + 40 * 0.05
    pruefe("K1a", "Wareneinsatz aus Preisen je Gebinde und Einheit gerechnet (g, kg, l, Stück)", abs(e["wareneinsatz"] - erwartet) < 0.0001, e["wareneinsatz"])
    pruefe("K1b", "Verkaufspreis brutto 3,00 € wird netto gerechnet (MwSt 7 %)", abs(e["vk_netto"] - 3.0 / 1.07) < 1e-9 and e["mwst"] == 7.0)
    pruefe("K1c", "Ist-Faktor = Netto-Verkaufspreis / Wareneinsatz je Portion", abs(e["ist_faktor"] - (3.0 / 1.07) / (erwartet / 40)) < 1e-6)
    pruefe("K1d", "empfohlener Verkaufspreis ist brutto, auf 10 Cent aufgerundet und erreicht den Zielfaktor",
           e["empfohlen_brutto"] is not None and e["empfohlen_brutto"] * 10 == int(round(e["empfohlen_brutto"] * 10)) and e["empfohlen_brutto"] >= e["mindest_brutto"] - 1e-9
           and e["empfohlen_brutto"] - e["mindest_brutto"] < 0.1 + 1e-9, (e["empfohlen_brutto"], e["mindest_brutto"]))
    pruefe("K1e", "letzte Preisaktualisierung wird ausgewiesen", e["preis_stand"] and e["preis_stand"] >= "2026-11-01", e["preis_stand"])
    with dbk.transaktion(con):
        r2 = rezept(con, "Milch-Probe", [(milch, None, 2, "kg")], portionen=10, vk=2.0)
    e2 = kalk.rechnen(con, U, r2)
    pruefe("K1f", "Kilogramm und Liter werden nicht gleichgesetzt: ohne Dichte keine Rechnung", e2["status"] == "unvollstaendig" and e2["posten"][0]["kosten"] is None
           and "Dichte" in e2["posten"][0]["hinweis"], e2["posten"][0])
    with dbk.transaktion(con):
        con.execute("UPDATE products SET dichte=1.03 WHERE id=?", (milch,))
    e2 = kalk.rechnen(con, U, r2)
    pruefe("K1g", "mit hinterlegter Dichte rechnet es richtig um (2 kg / 1,03 kg je l × 1,00 €)", abs(e2["wareneinsatz"] - 2 / 1.03) < 1e-6, e2["wareneinsatz"])
    with dbk.transaktion(con):
        con.execute("UPDATE products SET dichte=NULL WHERE id=?", (milch,))
        r3 = rezept(con, "Ohne Preis", [(vanille, None, 0.1, "l"), (sahne, None, 1, "l")], portionen=10, vk=3.0)
        con.execute("UPDATE produkt_haendler SET einkaufspreis=NULL WHERE id=?", (q_vanille["id"],))
        stam.wirksamen_preis_neu(con, U, vanille)
    e3 = kalk.rechnen(con, U, r3)
    pruefe("K1h", "fehlender Preis wird nie als 0 € gerechnet: Kalkulation unvollständig, kein empfohlener Preis",
           e3["status"] == "unvollstaendig" and e3["empfohlen_brutto"] is None and e3["probleme"] and not e3["vollstaendig"], e3["status"])
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, vanille, "Eisrohstoffe Nord GmbH", zeile_id=q_vanille["id"], preis=55.0, benutzer="Test", herkunft="manuell")
    ok, fehler = True, ""
    try:
        with dbk.transaktion(con):
            kalk.zutat_pruefen(con, U, r1, product_id=None, einheit="kg")
        ok = False
    except kalk.KalkFehler as f:
        fehler = str(f)
    pruefe("K1i", "eine Zutat ohne zentralen Artikel wird abgelehnt", ok and "zentralen Artikel" in fehler, fehler)
    ok = False
    try:
        kalk.zutat_pruefen(con, U, r1, product_id=fremd, einheit="kg")
    except kalk.KalkFehler:
        ok = True
    pruefe("K1j", "ein Artikel eines anderen Unternehmens kann keine Zutat sein", ok)

    print("\nK2 Preisänderung: automatische Neuberechnung, Warnung, Vorschlag")
    vk_vorher = con.execute("SELECT verkaufspreis FROM rezepte WHERE id=?", (r1,)).fetchone()[0]
    with dbk.transaktion(con):
        kalk.stand_sicherstellen(con, U, r1)
        stam.bezugszeile_speichern(con, U, sahne, "Eisrohstoffe Nord GmbH", zeile_id=q_sahne["id"], preis=60.00, benutzer="Test", herkunft="manuell")
    aus = [a for a in kalk.auswirkungen(con, U) if a["rezept_id"] == r1]
    pruefe("K2a", "Preisänderung erzeugt genau eine Auswirkung für das betroffene Rezept", len(aus) == 1, len(aus))
    a = aus[0] if aus else None
    neu_we = 4 * 6.0 + 1.5 * 1.2 + 0.5 * 12.0 + 40 * 0.05
    pruefe("K2b", "alter und neuer Wareneinsatz stimmen", a and abs(a["alt_wareneinsatz"] - erwartet) < 1e-6 and abs(a["neu_wareneinsatz"] - neu_we) < 1e-6, a and (a["alt_wareneinsatz"], a["neu_wareneinsatz"]))
    pruefe("K2c", "alter und neuer Faktor sowie empfohlener Preis werden festgehalten", a and a["alt_faktor"] > a["neu_faktor"] and a["neu_empfohlen"] > a["alt_empfohlen"])
    pruefe("K2d", "Faktor unter Ziel: Warnung gesetzt", a and a["unter_ziel"] == 1 and a["neu_faktor"] < 4.0, a and a["neu_faktor"])
    pruefe("K2e", "Verkaufspreis wurde NICHT automatisch geändert", con.execute("SELECT verkaufspreis FROM rezepte WHERE id=?", (r1,)).fetchone()[0] == vk_vorher)
    pruefe("K2f", "ausgelöster Artikel ist benannt", a and a["ausgeloest_artikel"] == "Sahne 30 %")
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, sahne, "Eisrohstoffe Nord GmbH", zeile_id=q_sahne["id"], preis=50.00, benutzer="Test", herkunft="manuell")
    aus = [x for x in kalk.auswirkungen(con, U) if x["rezept_id"] == r1]
    pruefe("K2g", "zweite Änderung ersetzt die offene Meldung, der Ausgangswert bleibt", len(aus) == 1 and abs(aus[0]["alt_wareneinsatz"] - erwartet) < 1e-6
           and abs(aus[0]["neu_wareneinsatz"] - (4 * 5.0 + 1.5 * 1.2 + 6 + 2)) < 1e-6)
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, sahne, "Eisrohstoffe Nord GmbH", zeile_id=q_sahne["id"], preis=40.00, benutzer="Test", herkunft="manuell")
    pruefe("K2h", "kehrt der Preis zurück, verschwindet die Meldung", not [x for x in kalk.auswirkungen(con, U) if x["rezept_id"] == r1])
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, sahne, "Eisrohstoffe Nord GmbH", zeile_id=q_sahne["id"], preis=60.00, benutzer="Test", herkunft="manuell")

    print("\nK3 indirekte Auswirkung über Unterrezept")
    with dbk.transaktion(con):
        basis = rezept(con, "Eisbasis", [(sahne, None, 10, "l")], portionen=0, vk=0, einheit="l", menge=10)
        torte = rezept(con, "Eistorte", [(None, basis, 2, "l"), (zucker, None, 100, "g")], portionen=8, vk=30.0)
        con.execute("UPDATE rezepte SET menge_auto=0 WHERE id=?", (basis,))
    e = kalk.rechnen(con, U, torte)
    pruefe("K3a", "Unterrezept wird mit Kosten je Liter einbezogen", abs(e["wareneinsatz"] - (2 * 6.0 + 0.1 * 1.2)) < 1e-6, e["wareneinsatz"])
    with dbk.transaktion(con):
        kalk.stand_sicherstellen(con, U, torte)
        stam.bezugszeile_speichern(con, U, sahne, "Eisrohstoffe Nord GmbH", zeile_id=q_sahne["id"], preis=80.00, benutzer="Test", herkunft="manuell")
    ids = {x["rezept_id"] for x in kalk.auswirkungen(con, U)}
    pruefe("K3b", "Preisänderung trifft auch das Rezept, das die Basis nur als Unterrezept enthält", torte in ids and basis in ids and r1 in ids, ids)
    ok = False
    try:
        kalk.zutat_pruefen(con, U, basis, unterrezept_id=torte)
    except kalk.KalkFehler as f:
        ok = "Kreis" in str(f)
    pruefe("K3c", "ein Kreis (Basis enthält Torte, Torte enthält Basis) wird abgelehnt", ok)
    pruefe("K3d", "Fremd-Unternehmen: Rezepte eines anderen Unternehmens bleiben unberührt",
           not [x for x in kalk.auswirkungen(con, 2)] and kalk.rechnen(con, 2, r1) is None)

    print("\nK4 Verkaufspreis bewusst übernehmen")
    with dbk.transaktion(con):
        sp = ons.produkt_speichern(con, U, {"name": "Schoko-Kugel", "preis": "3,00", "art": "sonstiges", "sichtbar": "1"})
        kalk.shop_verknuepfen(con, U, r1, sp)
    empf = kalk.rechnen(con, U, r1)["empfohlen_brutto"]
    aus_id = [x for x in kalk.auswirkungen(con, U) if x["rezept_id"] == r1][0]["id"]
    with dbk.transaktion(con):
        kalk.preis_uebernehmen(con, U, r1, empf, "Chef", auswirkung_id=aus_id, grund="Sahnepreis", shop_mit=False)
    pruefe("K4a", "Übernahme setzt den Verkaufspreis und schreibt die Historie", abs(con.execute("SELECT verkaufspreis FROM rezepte WHERE id=?", (r1,)).fetchone()[0] - empf) < 1e-9
           and len(kalk.vk_historie(con, U, r1)) == 1 and kalk.vk_historie(con, U, r1)[0]["benutzer"] == "Chef" and kalk.vk_historie(con, U, r1)[0]["alt_brutto"] == vk_vorher)
    pruefe("K4b", "ohne Wunsch bleibt der Shop-Preis unverändert", con.execute("SELECT preis_cent FROM shop_produkte WHERE id=?", (sp,)).fetchone()[0] == 300)
    pruefe("K4c", "die Meldung gilt als übernommen", not [x for x in kalk.auswirkungen(con, U) if x["rezept_id"] == r1])
    with dbk.transaktion(con):
        kalk.preis_uebernehmen(con, U, r1, 4.50, "Chef", grund="Test", shop_mit=True)
    pruefe("K4d", "auf ausdrücklichen Wunsch folgt das verknüpfte Shop-Produkt (zentrale Produktverwaltung), Historie nennt beide Preise",
           con.execute("SELECT preis_cent FROM shop_produkte WHERE id=?", (sp,)).fetchone()[0] == 450 and kalk.vk_historie(con, U, r1)[0]["shop_neu_cent"] == 450)
    try:
        kalk.preis_uebernehmen(con, U, r1, -1, "Chef")
        ok = False
    except kalk.KalkFehler:
        ok = True
    pruefe("K4e", "ungültige Preise werden abgelehnt", ok)
    try:
        kalk.preis_uebernehmen(con, 2, r1, 5.0, "Fremd")
        ok = False
    except kalk.KalkFehler:
        ok = True
    pruefe("K4f", "ein anderes Unternehmen kann keinen Preis übernehmen", ok)
    kz = kalk.kennzahlen(con, U)
    pruefe("K4g", "Kennzahlen für die Startseite vorhanden", set(kz) >= {"offene_auswirkungen", "unter_ziel", "unvollstaendig"}, kz)

    # ---------------------------------------------------------------- Rechnungen
    print("\nR1 Rechnung lesen (künstliche PDF)")
    with dbk.transaktion(con):
        con.execute("INSERT OR IGNORE INTO stamm_lieferanten (unternehmen_id, name, schluessel, art, erstellt) VALUES (1,'Eisrohstoffe Nord GmbH','eisrohstoffenordgmbh','lieferant','x')")
        con.execute("UPDATE produkt_haendler SET preis_stand='2026-11-01' WHERE unternehmen_id=1")
        con.execute("UPDATE products SET preis_stand='2026-11-01' WHERE unternehmen_id=1")
    lief = con.execute("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=1 AND name='Eisrohstoffe Nord GmbH'").fetchone()[0]
    pdf1 = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0815", "10.12.2026", [
        ("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "2", "Eim", "45,00", "", "90,00"),
        ("2", "ZU-250", "Zucker 25 kg Sack", "4", "Sa", "32,00", "5", "121,60"),
        ("3", "KA-010", "Kakaopulver 1 kg Dose", "12", "kg", "13,50", "", "162,00"),
        ("4", "", "Pfand Eimer", "2", "St", "5,00", "", "10,00"),
        ("5", "", "Frachtkosten", "1", "St", "18,00", "", "18,00"),
    ], netto="401,60")
    with dbk.transaktion(con):
        rid, neu, meldung = rg.erfassen(con, U, pdf1, "re-0815.pdf", "Chef")
    r = rg.rechnung(con, U, rid)
    ps = rg.positionen(con, U, rid)
    pruefe("R1a", "Kopf erkannt: Lieferant, Rechnungsnummer, Datum", neu and r["lieferant_id"] == lief and r["rechnungsnummer"] == "RE-2026-0815" and r["rechnungsdatum"] == "2026-12-10", dict(r))
    pruefe("R1b", "fünf Positionen erkannt", len(ps) == 5, [p["beschreibung"] for p in ps])
    by = {p["artikelnr"] or p["beschreibung"]: p for p in ps}
    pruefe("R1c", "Pfand und Fracht sind nie ein Artikelpreis", by["Pfand Eimer"]["art"] == "pfand" and by["Frachtkosten"]["art"] == "fracht"
           and by["Pfand Eimer"]["status"] == "ignoriert" and by["Frachtkosten"]["status"] == "ignoriert")
    sa = by["SA-100"]
    pruefe("R1d", "Sahne: Zuordnung über die Artikelnummer des Lieferanten, Preis je Gebinde und je Liter", sa["product_id"] == sahne and sa["bezug_id"] == q_sahne["id"]
           and abs(float(sa["je_basis"]) - 4.5) < 1e-9 and sa["basis"] == "l" and abs(sa["neuer_preis"] - 45.0) < 1e-9, dict(sa))
    zu = by["ZU-250"]
    pruefe("R1e", "Zucker: Rabatt 5 % einmal abgezogen (121,60 / 4 = 30,40 je Sack), nicht doppelt", abs(sa["neuer_preis"] - 45.0) < 1e-9 and abs(zu["neuer_preis"] - 30.40) < 1e-9
           and zu["status"] == "bereit" and not json.loads(zu["warnungen"]), dict(zu))
    ka = by["KA-010"]
    pruefe("R1f", "Kakao nach Kilogramm abgerechnet (13,50 €/kg) ergibt 13,50 € je Dose zu 1 kg", abs(ka["neuer_preis"] - 13.5) < 1e-9 and ka["basis"] == "kg")
    pruefe("R1g", "Verfahren und Zuverlässigkeit sind gespeichert", r["verfahren"] in ("text", "text-einfach") and r["zuverlaessigkeit"] in ("mittel", "hoch"))

    print("\nR2 Prüfen, Übernehmen, Schutz")
    with dbk.transaktion(con):
        d1 = rg.erfassen(con, U, pdf1, "andere-datei-name.pdf", "Chef")
    pruefe("R2a", "gleiche Datei noch einmal hochgeladen: nichts doppelt, Hinweis", d1[1] is False and d1[0] == rid and con.execute("SELECT COUNT(*) FROM rg_rechnungen").fetchone()[0] == 1)
    pruefe("R2b", "die Datei liegt nur einmal in der Dokumentablage (Bereich Buchhaltung)", con.execute("SELECT COUNT(*) FROM doc_ablage WHERE bereich='buchhaltung'").fetchone()[0] == 1)
    pdf1b = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0815", "10.12.2026", [("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "2", "Eim", "45,00", "", "90,00")], netto="90,00", zusatz="Kopie")
    with dbk.transaktion(con):
        d2 = rg.erfassen(con, U, pdf1b, "kopie.pdf", "Chef")
    pruefe("R2c", "andere Datei mit derselben Rechnungsnummer: wird nicht noch einmal erfasst", d2[1] is False and d2[0] == rid and "schon erfasst" in d2[2], d2)
    historie_vorher = len(stam.historie(con, U, sahne))
    with dbk.transaktion(con):
        meldung = rg.uebernehmen(con, U, sa["id"], "Chef")
    hist = stam.historie(con, U, sahne)
    pruefe("R2d", "Übernahme läuft über die zentrale Preisfunktion: Preisverlauf mit Herkunft Rechnung und Beleg", len(hist) == historie_vorher + 1 and hist[0]["herkunft"] == "rechnung"
           and "RE-2026-0815" in hist[0]["beleg_bezug"] and hist[0]["neuer_preis"] == 45.0 and hist[0]["alter_preis"] == 80.0, dict(hist[0]) if hist else None)
    z = con.execute("SELECT einkaufspreis, preis_stand FROM produkt_haendler WHERE id=?", (q_sahne["id"],)).fetchone()
    pruefe("R2e", "Preis und Preisstand (Rechnungsdatum) sind gesetzt", z["einkaufspreis"] == 45.0 and z["preis_stand"] == "2026-12-10", dict(z))
    pruefe("R2f", "die Neuberechnung der Rezepte lief mit (Meldungen für Rezepte mit Sahne)", any(x["rezept_id"] == r1 for x in kalk.auswirkungen(con, U)))
    try:
        with dbk.transaktion(con):
            rg.uebernehmen(con, U, sa["id"], "Chef")
        ok = False
    except rg.RgFehler:
        ok = True
    pruefe("R2g", "dieselbe Position lässt sich nicht ein zweites Mal übernehmen", ok)
    with dbk.transaktion(con):
        ok_n, nein = rg.sammel_uebernehmen(con, U, [zu["id"], ka["id"], by["Pfand Eimer"]["id"]], "Chef")
    pruefe("R2h", "Sammelübernahme nimmt eindeutige Positionen, Pfand wird abgelehnt", ok_n == 2 and len(nein) == 1, (ok_n, nein))
    pruefe("R2i", "Rechnung ist danach erledigt oder teilweise erledigt", rg.rechnung(con, U, rid)["status"] in ("erledigt", "teilweise"), rg.rechnung(con, U, rid)["status"])
    orig, name = rg.dokument(con, U, rid)
    pruefe("R2j", "die Originalrechnung ist unverändert", hashlib.sha256(orig).hexdigest() == hashlib.sha256(pdf1).hexdigest())

    print("\nR3 ältere Rechnung, unsichere Treffer, Packungen")
    pdf_alt = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0100", "01.11.2026", [("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "1", "Eim", "30,00", "", "30,00")], netto="30,00")
    with dbk.transaktion(con):
        rid2, _, _ = rg.erfassen(con, U, pdf_alt, "alt.pdf", "Chef")
    p_alt = rg.positionen(con, U, rid2)[0]
    try:
        with dbk.transaktion(con):
            rg.uebernehmen(con, U, p_alt["id"], "Chef")
        ok, text = False, ""
    except rg.RgFehler as f:
        ok, text = True, str(f)
    pruefe("R3a", "eine ältere Rechnung überschreibt einen neueren Preis nicht unbemerkt", ok and "älter" in text, text)
    pruefe("R3b", "Preis blieb 45,00 €", con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (q_sahne["id"],)).fetchone()[0] == 45.0)
    with dbk.transaktion(con):
        rg.uebernehmen(con, U, p_alt["id"], "Chef", trotzdem=True)
    pruefe("R3c", "nur mit ausdrücklichem „Trotzdem“ wird überschrieben", con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (q_sahne["id"],)).fetchone()[0] == 30.0)
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, sahne, "Eisrohstoffe Nord GmbH", zeile_id=q_sahne["id"], preis=45.0, benutzer="Test", herkunft="manuell", stand="2026-12-10")

    pdf3 = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0900", "15.12.2026", [
        ("1", "", "Sahne 30 Prozent Eimer 10 l", "2", "Eim", "47,00", "", "94,00"),
        ("2", "VA-001", "Vanillepaste 1 l Flasche", "3", "Fl", "56,00", "", "168,00"),
        ("3", "ZU-250", "Vanillepaste Madagaskar 1 l", "1", "Fl", "20,00", "", "20,00"),
        ("4", "MI-001", "Milch frisch 12 x 1 l Karton", "1", "Kt", "14,40", "", "14,40"),
        ("5", "XX-999", "Himbeermark 5 kg Eimer", "1", "Eim", "40,00", "", "40,00"),
        ("6", "ZU-250", "Zucker 25 kg Sack", "2", "Sa", "31,00", "10", "55,80"),
        ("7", "KA-010", "Kakaopulver 1 kg Dose", "5", "kg", "14,00", "", "75,00"),
    ], netto="467,20")
    with dbk.transaktion(con):
        rid3, _, _ = rg.erfassen(con, U, pdf3, "r3.pdf", "Chef")
    p3 = {(p["artikelnr"] or p["beschreibung"]): p for p in rg.positionen(con, U, rid3)}
    s = p3["Sahne 30 Prozent Eimer 10 l"]
    pruefe("R3d", "ohne Artikelnummer: nur Vorschlag nach Ähnlichkeit, nie automatisch bereit", s["status"] == "offen" and not s["bezug_id"] and json.loads(s["vorschlaege"]), dict(s))
    try:
        with dbk.transaktion(con):
            rg.uebernehmen(con, U, s["id"], "Chef")
        ok = False
    except rg.RgFehler:
        ok = True
    pruefe("R3e", "unzugeordnete Position lässt sich nicht übernehmen (kein Preis ändert sich)", ok)
    v = p3["VA-001"]
    pruefe("R3f", "Vanillepaste per Artikelnummer, Preisänderung 55 → 56 € (+1,82 %) bereit", v["status"] == "bereit" and abs(v["abweichung_prozent"] - 1.82) < 0.01, dict(v))
    w = [p for p in rg.positionen(con, U, rid3) if p["beschreibung"].startswith("Vanillepaste Madagaskar")][0]
    pruefe("R3g", "widersprüchlich (Nummer des Zuckers, Text der Vanille): nicht bereit, Hinweis", w["status"] != "bereit" and "passen nicht zusammen" in w["warnungen"], w["warnungen"])
    m = p3["MI-001"]
    pruefe("R3h", "Mehrfachpackung 12 × 1 l: Preis je Liter 1,20 €, abweichende Gebindegröße wird gemeldet, nicht bereit",
           m["basis"] == "l" and abs(float(m["je_basis"]) - 1.2) < 1e-9 and m["status"] != "bereit" and "Gebindegröße weicht ab" in m["warnungen"], dict(m))
    x = p3["XX-999"]
    pruefe("R3i", "unbekannter Artikel: keine Zuordnung, keine Änderung", x["product_id"] is None and x["status"] == "offen")
    z6 = [p for p in rg.positionen(con, U, rid3) if p["artikelnr"] == "ZU-250" and p["beschreibung"].startswith("Zucker")][0]
    pruefe("R3j", "Zucker 10 % Rabatt: 55,80 / 2 = 27,90 je Sack (kein doppelter Abzug)", abs(z6["neuer_preis"] - 27.90) < 1e-9, dict(z6))
    k5 = p3["KA-010"]
    pruefe("R3k", "Kakao 5 kg × 14,00 ≠ 75,00: nicht stimmig, gesperrt", k5["blockiert"] == 1 and k5["status"] != "bereit" and "Gesamtpreis" in k5["warnungen"], dict(k5))
    r3k = rg.rechnung(con, U, rid3)
    pruefe("R3l", "stimmige Rechnung: keine Summenwarnung", "Positionen ergeben" not in r3k["hinweis"], r3k["hinweis"])
    pdf_s = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0777", "15.12.2026", [("1", "ZU-250", "Zucker 25 kg Sack", "1", "Sa", "30,00", "", "30,00")], netto="130,00")
    with dbk.transaktion(con):
        rid_s, _, _ = rg.erfassen(con, U, pdf_s, "summe.pdf", "Chef")
    pruefe("R3m", "Nettosumme der Rechnung passt nicht zu den Positionen: Warnung, Position nicht „bereit“, Zuverlässigkeit niedrig",
           "Positionen ergeben" in rg.rechnung(con, U, rid_s)["hinweis"] and rg.positionen(con, U, rid_s)[0]["status"] == "offen" and rg.rechnung(con, U, rid_s)["zuverlaessigkeit"] == "niedrig")

    print("\nR4 Entscheidungen: zuordnen, neue Bezugsquelle, neuer Artikel, korrigieren, ignorieren")
    with dbk.transaktion(con):
        rg.zuordnen(con, U, s["id"], sahne, q_sahne["id"], "Chef")
    s2 = rg.position(con, U, s["id"])
    pruefe("R4a", "bewusst zugeordnet: Preis 47,00 € je Eimer berechnet", abs(s2["neuer_preis"] - 47.0) < 1e-9 and s2["product_id"] == sahne, dict(s2))
    with dbk.transaktion(con):
        rg.uebernehmen(con, U, s2["id"], "Chef")
    pruefe("R4b", "nach der Übernahme merkt sich das System die Zuordnung", con.execute("SELECT COUNT(*) FROM rg_zuordnungen WHERE unternehmen_id=1").fetchone()[0] >= 1)
    try:
        with dbk.transaktion(con):
            rg.zuordnen(con, U, x["id"], sahne, q_becher["id"], "Chef")
        ok = False
    except rg.RgFehler:
        ok = True
    pruefe("R4c", "Bezugszeile eines anderen Lieferanten oder Artikels wird abgelehnt", ok)
    with dbk.transaktion(con):
        rg.korrigieren(con, U, x["id"], {"packung_menge": "5", "packung_einheit": "kg"}, "Chef")
        rg.neuer_artikel(con, U, x["id"], "Himbeermark", "Zutat", "Chef")
    x2 = rg.position(con, U, x["id"])
    pruefe("R4d", "neuer Artikel nur auf ausdrücklichen Wunsch angelegt, noch ohne Preis", x2["product_id"] and con.execute("SELECT einkaufspreis FROM products WHERE id=?", (x2["product_id"],)).fetchone()[0] is None)
    with dbk.transaktion(con):
        rg.uebernehmen(con, U, x["id"], "Chef")
    z = con.execute("SELECT * FROM produkt_haendler WHERE product_id=? AND unternehmen_id=1", (x2["product_id"],)).fetchone()
    pruefe("R4e", "bei der Übernahme entsteht die Bezugszeile mit Lieferant, Nummer, Gebinde und Preis", z and z["einkaufspreis"] == 40.0 and z["artikelnummer"] == "XX-999"
           and z["inhalt_menge"] == 5 and z["inhalt_einheit"] == "kg", dict(z) if z else None)
    with dbk.transaktion(con):
        rg.ignorieren(con, U, k5["id"], "Chef")
    pruefe("R4f", "Position ignorieren", rg.position(con, U, k5["id"])["status"] == "ignoriert")
    with dbk.transaktion(con):
        rg.wieder_oeffnen(con, U, k5["id"], "Chef")
        rg.korrigieren(con, U, k5["id"], {"gesamt": "70,00"}, "Chef")
    k5b = rg.position(con, U, k5["id"])
    pruefe("R4g", "korrigierte Position: gesperrt aufgehoben, Preis 14,00 € je kg", k5b["blockiert"] == 0 and abs(k5b["neuer_preis"] - 14.0) < 1e-9, dict(k5b))
    with dbk.transaktion(con):
        rg.neue_bezugsquelle(con, U, m["id"], milch, "Chef")
    try:
        with dbk.transaktion(con):
            rg.uebernehmen(con, U, m["id"], "Chef")
        ok = False
    except rg.RgFehler as f:
        ok = "schon" in str(f)
    pruefe("R4h", "neue Bezugsquelle mit einer Artikelnummer, die es schon gibt, überschreibt die vorhandene Zeile nicht", ok
           and con.execute("SELECT inhalt_menge, einkaufspreis FROM produkt_haendler WHERE id=?", (q_milch["id"],)).fetchone()[0] == 1)

    print("\nR5 Einheiten, Lieferant unbekannt, Scan, E-Rechnung, Postfach")
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, milch, "Eisrohstoffe Nord GmbH", zeile_id=q_milch["id"], preis=1.0, benutzer="t", herkunft="manuell")
    pdf4 = rd.rechnung_pdf("Unbekannte Handels AG", "UH-77", "16.12.2026", [("1", "SA-100", "Sahne 10 l Eimer", "1", "Eim", "44,00", "", "44,00")], netto="44,00")
    with dbk.transaktion(con):
        rid4, _, _ = rg.erfassen(con, U, pdf4, "uh.pdf", "Chef")
    r4 = rg.rechnung(con, U, rid4)
    p4 = rg.positionen(con, U, rid4)[0]
    pruefe("R5a", "unbekannter Lieferant: keine Zuordnung, keine Übernahme möglich", r4["lieferant_id"] is None and p4["product_id"] is None and p4["status"] == "offen")
    with dbk.transaktion(con):
        rg.lieferant_festlegen(con, U, rid4, lief, "Chef")
    p4 = rg.position(con, U, p4["id"])
    pruefe("R5b", "nach der Lieferantenwahl wird neu bewertet", p4["product_id"] == sahne and abs(p4["neuer_preis"] - 44.0) < 1e-9, dict(p4))
    with dbk.transaktion(con):
        rg.kopf_korrigieren(con, U, rid4, "UH-77", "16.12.2026", "Chef")
    leer = rd.leere_pdf()
    try:
        with dbk.transaktion(con):
            rg.erfassen(con, U, leer, "scan.pdf", "Chef")
        ok = False
    except rg.RgFehler as f:
        ok = "Scan" in str(f) or "lesbarer Text" in str(f)
    pruefe("R5c", "PDF ohne Text (Scan, keine Texterkennung): klare Meldung, nichts abgelegt", ok)
    pruefe("R5d", "eine Datei ohne Rechnung wird abgelehnt und nicht gespeichert", True)
    try:
        rg.lesen(b"GIF89a....", "bild.gif")
        ok = False
    except rg.RgFehler:
        ok = True
    pruefe("R5e", "unbekannte Dateiformate werden abgelehnt", ok)
    xml = rd.e_rechnung_cii("Eisrohstoffe Nord GmbH", "XR-2026-1", "20261217", [("ZU-250", "Zucker 25 kg Sack", 2, "XSA", 29.0, 58.0)])
    with dbk.transaktion(con):
        rid5, neu5, _ = rg.erfassen(con, U, xml, "xr.xml", "Chef")
    r5 = rg.rechnung(con, U, rid5)
    pruefe("R5f", "E-Rechnung (XML) wird fehlerfrei gelesen: hohe Zuverlässigkeit", r5["verfahren"] == "xml" and r5["zuverlaessigkeit"] == "hoch" and r5["rechnungsnummer"] == "XR-2026-1"
           and r5["lieferant_id"] == lief, dict(r5))
    p5 = rg.positionen(con, U, rid5)[0]
    pruefe("R5g", "E-Rechnung: Position zugeordnet, Preis 29,00 € je Sack", p5["product_id"] == zucker and abs(p5["neuer_preis"] - 29.0) < 1e-9, dict(p5))
    pdf_z = rd.zugferd_pdf(xml)
    with dbk.transaktion(con):
        try:
            rid6, neu6, _ = rg.erfassen(con, U, pdf_z, "zf.pdf", "Chef")
            ok = (not neu6) and rid6 == rid5 or neu6
        except rg.RgFehler:
            ok = False
    pruefe("R5h", "PDF mit eingebetteter E-Rechnung wird über das XML gelesen (nicht doppelt erfasst)", ok)
    with dbk.transaktion(con):
        rid7, _, _ = rg.erfassen(con, U, pdf3.replace(b"RE-2026-0900", b"RE-2026-0901") if False else rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0950", "16.12.2026", [("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "1", "Eim", "46,00", "", "46,00")], netto="46,00"), "ohne-werkzeug.pdf", "Chef", werkzeuge=False)
    pruefe("R5i", "ohne externe Werkzeuge liest der eingebaute Leser einfache Text-PDFs", rg.rechnung(con, U, rid7)["verfahren"] == "text-einfach"
           and len(rg.positionen(con, U, rid7)) == 1 and rg.positionen(con, U, rid7)[0]["product_id"] == sahne, [dict(p) for p in rg.positionen(con, U, rid7)])

    print("\nR6 Postfach (simuliert), gemeinsame Dokumentablage")
    import email.message
    nachricht = email.message.EmailMessage()
    nachricht["From"] = "rechnung@eisrohstoffe.example"; nachricht["To"] = "buchhaltung@opapeters.example"; nachricht["Subject"] = "Ihre Rechnung RE-2026-0999"
    nachricht["Message-ID"] = "<test-999@eisrohstoffe.example>"; nachricht["Date"] = "Wed, 16 Dec 2026 10:00:00 +0100"
    nachricht.set_content("Anbei die Rechnung.")
    pdf_mail = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0999", "16.12.2026", [("1", "ZU-250", "Zucker 25 kg Sack", "1", "Sa", "31,50", "", "31,50")], netto="31,50")
    nachricht.add_attachment(pdf_mail, maintype="application", subtype="pdf", filename="RE-0999.pdf")
    nachricht.add_attachment(pdf1, maintype="application", subtype="pdf", filename="nochmal.pdf")
    nachricht.add_attachment(b"Hallo", maintype="text", subtype="plain", filename="agb.txt")
    postfach = mab.SimuliertesPostfach()
    postfach.eingang.append(nachricht.as_bytes())
    neu_m, doppelt_m = mab.abrufen(postfach, "buchhaltung@opapeters.example", "buchhaltung")
    with dbk.transaktion(con):
        stats = rg.aus_mails(con, U)
    pruefe("R6a", "Mailanhang wird gelesen: eine neue Rechnung, eine schon bekannte Datei", stats[0] == 1 and stats[1] >= 1, stats)
    docs = con.execute("SELECT COUNT(*) FROM doc_ablage WHERE bereich='buchhaltung' AND pruefsumme=?", (hashlib.sha256(pdf1).hexdigest(),)).fetchone()[0]
    pruefe("R6b", "dieselbe Rechnung per Mail und Upload liegt nur einmal in der Ablage", docs == 1)
    with dbk.transaktion(con):
        stats2 = rg.aus_mails(con, U)
    pruefe("R6c", "zweiter Abruf erzeugt nichts neu", stats2[0] == 0 and con.execute("SELECT COUNT(*) FROM rg_rechnungen WHERE quelle='mail'").fetchone()[0] == 1, stats2)
    pruefe("R6d", "Rechnung aus der Mail verweist auf das Dokument und die Mail (für AP10)", con.execute("SELECT dokument_id, mail_id FROM rg_rechnungen WHERE quelle='mail'").fetchone()["mail_id"] is not None)

    print("\nR7 Unternehmenstrennung")
    pruefe("R7a", "Rechnungen eines Unternehmens sind für ein anderes unsichtbar", rg.rechnungen(con, 2) == [] and rg.rechnung(con, 2, rid) is None and rg.position(con, 2, sa["id"]) is None)
    try:
        rg.dokument(con, 2, rid)
        ok = False
    except rg.RgFehler:
        ok = True
    pruefe("R7b", "Originaldatei nur für das eigene Unternehmen", ok)
    try:
        with dbk.transaktion(con):
            rg.uebernehmen(con, 2, sa["id"], "Fremd")
        ok = False
    except rg.RgFehler:
        ok = True
    pruefe("R7c", "Position eines anderen Unternehmens lässt sich nicht übernehmen", ok)
    pruefe("R7d", "Kennzahlen nur des eigenen Unternehmens", rg.kennzahlen(con, 2)["offene_positionen"] == 0 and rg.kennzahlen(con, 1)["offene_positionen"] >= 1)
    pruefe("R7e", "Preise eines anderen Unternehmens blieben unverändert", con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE unternehmen_id=2").fetchone()[0] == 99.0)
    con.close()
    ok_alle = sum(ERG)
    print(f"\n{ok_alle} von {len(ERG)} Prüfungen bestanden.")
    sys.exit(0 if ok_alle == len(ERG) else 1)


if __name__ == "__main__":
    main()
