#!/usr/bin/env python3
"""AP09-Nachbesserungen: gezielte Tests (Inventurbewertung, Preisfreigabe, Rechnungsübernahme, Gleichzeitigkeit).

Nur künstliche Daten, kein Postfach, kein Netz. Aufruf:  python3 werkzeuge/ap09nachbesserungstest.py
"""
import hashlib
import os
import shutil
import signal
import sqlite3
import sys
import threading

os.environ.setdefault("LASTTEST_PORT", "8793")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import datenbank as dbk  # noqa: E402
import inventur as invm  # noqa: E402
import kalkulation as kalk  # noqa: E402
import mailbasis as mab  # noqa: E402
import rechnungen as rg  # noqa: E402
import stammdaten as stam  # noqa: E402
import rechnungsdateien as rd  # noqa: E402

DATEN = "/tmp/op-ap09-nb"
ERG = []
U = 1


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(f"{nr:6} {'OK    ' if bed else 'FEHLER'} {text}" + (f"   [{str(detail)[:400]}]" if detail and not bed else ""))


def fehlt_mit(fkt, *arten):
    try:
        fkt()
    except arten:
        return True
    except Exception as f:
        return f"andere Ausnahme: {f!r}"
    return False


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    pr = lt.starten(HIER, DATEN, {"COCKPIT_API_TOKEN": "t"})
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    db = os.path.join(DATEN, "bestellsystem.db")
    mab.ABLAGE = os.path.join(DATEN, "ablage")
    mab.DB_PFAD = db
    mab.H["unternehmen"] = lambda: U
    kalk.init(db)
    kalk.einstellungen_anschluss(lambda: {"kalk_faktor": 4.0})
    invm.init(db)
    rg.init(db, {"artikel_anlegen": lambda con, uid, name, pack, kat, lief, wer: con.execute(
        "INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active) VALUES (?,?,?,?,'',?,?,1)",
        (name, pack, kat, lief, "2026-12-12", uid)).lastrowid})
    con = dbk.verbinden(db)

    def produkt(name, gebinde):
        return con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active) VALUES (?,?,?,?,'',?,?,1)",
                           (name, gebinde, "Zutat", "Test", "2026-12-01T00:00:00", U)).lastrowid

    def quelle(pid, lief, nr, preis, menge, einheit, stand="2026-11-01"):
        z, _ = stam.bezugszeile_speichern(con, U, pid, lief, artikelnummer=nr, preis=preis, inhalt_menge=menge, inhalt_einheit=einheit,
                                          benutzer="T", stand=stand, herkunft="manuell", neue_zeile=True)
        return z

    with dbk.transaktion(con):
        con.execute("INSERT OR IGNORE INTO stamm_lieferanten (unternehmen_id, name, schluessel, art, erstellt) VALUES (1,'Nord GmbH','nordgmbh','lieferant','x')")
        con.execute("INSERT OR IGNORE INTO stamm_lieferanten (unternehmen_id, name, schluessel, art, erstellt) VALUES (1,'Süd AG','suedag','lieferant','x')")
        arts = {n: produkt(n, g) for n, g in (("Sahne", "10 l Eimer"), ("Zucker", "25 kg Sack"), ("Kakao", "1 kg Dose"), ("Milch", "1 l"),
                                              ("Honig", "5 kg Eimer"), ("Mehl", "25 kg Sack"))}
        q = {"Sahne": quelle(arts["Sahne"], "Nord GmbH", "SA-100", 40.0, 10, "l"), "Zucker": quelle(arts["Zucker"], "Nord GmbH", "ZU-250", 30.0, 25, "kg"),
             "Kakao": quelle(arts["Kakao"], "Nord GmbH", "KA-010", 12.0, 1, "kg"), "Milch": quelle(arts["Milch"], "Nord GmbH", "MI-001", 1.0, 1, "l"),
             "Honig": quelle(arts["Honig"], "Nord GmbH", "HO-5", 30.0, 5, "kg"), "Mehl": quelle(arts["Mehl"], "Nord GmbH", "ME-25", 20.0, 25, "kg")}
        con.execute("UPDATE produkt_haendler SET preis_stand='2026-11-01'")
        con.execute("UPDATE products SET preis_stand='2026-11-01'")

    # ================================================================ 1. Inventurbewertung
    print("\nI1 Inventurbewertung")
    zaehler = [0]

    def inventur(*zeilen, status="offen"):
        """zeilen: (produkt, menge, kopie_ek, manuell, inhalt_menge, inhalt_einheit)"""
        zaehler[0] += 1
        with dbk.transaktion(con):
            iid = con.execute("INSERT INTO inventuren (titel, stichtag, standorte, status, notiz, erstellt, abgeschlossen, unternehmen_id) VALUES (?,?,?,?,?,?,?,?)",
                              (f"Test {zaehler[0]}", "2026-12-12", "sb", status, "", "2026-12-12", "", U)).lastrowid
            for pid, menge, kopie, manuell, im, ie in zeilen:
                con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, preis_manuell, "
                            "gezaehlt_von, geaendert, inhalt_menge, inhalt_einheit, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (iid, "sb", pid, "x", "g", "Zutat", menge, kopie, manuell, "T", "2026-12-12", im, ie, U))
        return iid

    def friere(iid, **kw):
        with dbk.transaktion(con):
            return invm.einfrieren(con, U, iid, "Chef", "2026-12-12 20:00", **kw)

    def posten(iid):
        return con.execute("SELECT * FROM inventur_posten WHERE inventur_id=?", (iid,)).fetchall()

    sort = lambda lid: []                       # noqa: E731
    i1 = inventur((arts["Sahne"], 2, 40.0, 0, 10, "l"))
    friere(i1)
    p = posten(i1)[0]
    pruefe("I1a", "gültiger Sortimentspreis: bewertet (2 × 40,00 = 80,00), Grundlage Sortiment mit Preisstand", p["wert"] == 80.0 and p["preis_quelle"] == "sortiment" and p["preis_stand"] == "2026-11-01" and not p["bewertung_hinweis"], dict(p))
    pruefe("I1a2", "Summe gespeichert, keine Lücken", con.execute("SELECT summe_wert, wert_luecken FROM inventuren WHERE id=?", (i1,)).fetchone()[:] == (80.0, 0))

    # deaktivierte Bezugsquelle: der in der Inventur kopierte alte Preis (40) darf NICHT verwendet werden
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, arts["Zucker"], "Nord GmbH", zeile_id=q["Zucker"]["id"], aktiv=False, benutzer="T")
    i2 = inventur((arts["Zucker"], 1, 30.0, 0, 25, "kg"))
    b = invm.pruefung(con, U, con.execute("SELECT * FROM inventuren WHERE id=?", (i2,)).fetchone(), sort)
    pruefe("I1b", "deaktivierte Quelle: Prüfung nennt den Artikel als nicht bewertbar (nicht den alten Preis verwenden)", [n for _, n in b["ohne_preis"]] == ["x"] and b["probleme"] >= 1, b)
    friere(i2)
    p = posten(i2)[0]
    pruefe("I1c", "nach dem Abschluss: kein Wert, kein Preis, Grundlage ‚fehlt‘ mit Begründung, Inventur als unvollständig gekennzeichnet",
           p["wert"] is None and p["einkaufspreis"] is None and p["preis_quelle"] == "fehlt" and p["bewertung_hinweis"] in ("kein_preis", "quelle_inaktiv")
           and con.execute("SELECT wert_luecken FROM inventuren WHERE id=?", (i2,)).fetchone()[0] == 1, dict(p))
    pruefe("I1c2", "Anzeigetext nennt die Lücke verständlich", "nicht bewertet" in invm.grundlage_text(p), invm.grundlage_text(p))
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, arts["Zucker"], "Nord GmbH", zeile_id=q["Zucker"]["id"], aktiv=True, benutzer="T")

    # fehlender aktueller Preis (Preis gelöscht), Kopie im Posten ist veraltet
    with dbk.transaktion(con):
        con.execute("UPDATE produkt_haendler SET einkaufspreis=NULL WHERE id=?", (q["Kakao"]["id"],))
        stam.wirksamen_preis_neu(con, U, arts["Kakao"])
    i3 = inventur((arts["Kakao"], 3, 12.0, 0, 1, "kg"))
    friere(i3)
    p = posten(i3)[0]
    pruefe("I1d", "fehlender aktueller Preis: nie der Kopie-Preis aus dem Posten (12,00), sondern kein Wert", p["wert"] is None and p["einkaufspreis"] is None and p["preis_quelle"] == "fehlt", dict(p))

    # nachträglich geänderte Gebindegröße
    i4 = inventur((arts["Milch"], 5, 1.0, 0, 1, "l"))
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, arts["Milch"], "Nord GmbH", zeile_id=q["Milch"]["id"], inhalt_menge=6, gebinde_bestaetigt=True, benutzer="T")
    b = invm.pruefung(con, U, con.execute("SELECT * FROM inventuren WHERE id=?", (i4,)).fetchone(), sort)
    friere(i4)
    p = posten(i4)[0]
    pruefe("I1e", "Gebindegröße nach dem Zählen geändert (1 l → 6 l): kein Wert, Hinweis ‚Gebindegröße geändert‘", p["wert"] is None and p["bewertung_hinweis"] == "gebinde_geaendert" and b["ohne_preis"], dict(p))

    # unterschiedliche Einheiten
    i5 = inventur((arts["Honig"], 2, 30.0, 0, 5, "kg"))
    with dbk.transaktion(con):
        con.execute("UPDATE products SET inhalt_einheit='l' WHERE id=?", (arts["Honig"],))
    friere(i5)
    p = posten(i5)[0]
    pruefe("I1f", "Einheit des Gebindes nach dem Zählen geändert (kg → l): kein Wert, Hinweis ‚Einheit geändert‘", p["wert"] is None and p["bewertung_hinweis"] == "einheit_geaendert", dict(p))

    # manuell festgelegte Bewertungsgrundlage gewinnt, auch wenn die Quelle fehlt
    i6 = inventur((arts["Kakao"], 2, 11.5, 1, 1, "kg"))
    friere(i6)
    p = posten(i6)[0]
    pruefe("I1g", "von Hand festgelegter Preis (11,50) gilt, Grundlage ‚manuell‘, Wert 23,00", p["preis_quelle"] == "manuell" and p["wert"] == 23.0 and not p["bewertung_hinweis"], dict(p))

    # Methode ‚manuell‘ = Preis je Einheit, nicht je Gebinde
    with dbk.transaktion(con):
        stam.kalk_einstellen(con, U, arts["Mehl"], "manuell", manuell="0.8", benutzer="T")
    i7 = inventur((arts["Mehl"], 2, 20.0, 0, 25, "kg"))
    friere(i7)
    p = posten(i7)[0]
    pruefe("I1h", "Kalkulationspreis je kg (nicht je Gebinde) wird nicht als Gebindepreis verwendet", p["wert"] is None and p["bewertung_hinweis"] == "preis_je_einheit", dict(p))

    # Prüfkennung: Änderung zwischen Prüfseite und Abschluss
    i8 = inventur((arts["Sahne"], 1, 40.0, 0, 10, "l"), (arts["Zucker"], 1, 30.0, 0, 25, "kg"))
    inv8 = con.execute("SELECT * FROM inventuren WHERE id=?", (i8,)).fetchone()
    k0 = invm.pruefung(con, U, inv8, sort)["kennung"]
    with dbk.transaktion(con):
        con.execute("UPDATE produkt_haendler SET aktiv=0 WHERE id=?", (q["Sahne"]["id"],))
        stam.wirksamen_preis_neu(con, U, arts["Sahne"])
    r = fehlt_mit(lambda: friere(i8, sortiment_von=sort, befund_kennung=k0), invm.InvFehler)
    pruefe("I1i", "Preis/Quelle ändert sich zwischen Prüfseite und Abschluss: Abschluss wird abgewiesen, Inventur bleibt offen", r is True
           and con.execute("SELECT status FROM inventuren WHERE id=?", (i8,)).fetchone()[0] == "offen", r)
    k1 = invm.pruefung(con, U, con.execute("SELECT * FROM inventuren WHERE id=?", (i8,)).fetchone(), sort)["kennung"]
    friere(i8, sortiment_von=sort, befund_kennung=k1)
    pruefe("I1j", "mit aktueller Prüfkennung wird abgeschlossen", con.execute("SELECT status FROM inventuren WHERE id=?", (i8,)).fetchone()[0] == "abgeschlossen")
    with dbk.transaktion(con):
        con.execute("UPDATE produkt_haendler SET aktiv=1 WHERE id=?", (q["Sahne"]["id"],))
        stam.wirksamen_preis_neu(con, U, arts["Sahne"])

    # Schutz abgeschlossener Inventuren
    print("\nI2 Schutz abgeschlossener Inventuren")
    offen_id = inventur((arts["Zucker"], 1, 30.0, 0, 25, "kg"))
    fest = i1

    def sql_fehler(abfrage, *par):
        c2 = sqlite3.connect(db, timeout=30)
        try:
            c2.execute(abfrage, par)
            c2.commit()
            return False
        except sqlite3.IntegrityError:
            return True
        finally:
            c2.close()

    zeile_offen = con.execute("SELECT id FROM inventur_posten WHERE inventur_id=?", (offen_id,)).fetchone()[0]
    pruefe("I2a", "Zeile einer offenen Inventur lässt sich nicht in eine abgeschlossene umhängen", sql_fehler("UPDATE inventur_posten SET inventur_id=? WHERE id=?", fest, zeile_offen)
           and con.execute("SELECT inventur_id FROM inventur_posten WHERE id=?", (zeile_offen,)).fetchone()[0] == offen_id)
    pruefe("I2b", "keine neue Zeile in eine abgeschlossene Inventur einfügen", sql_fehler("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, menge, unternehmen_id) VALUES (?,?,?,?,?,?)", fest, "sb", arts["Mehl"], "y", 1, U))
    pruefe("I2c", "Menge einer abgeschlossenen Zeile nicht änderbar", sql_fehler("UPDATE inventur_posten SET menge=99 WHERE inventur_id=?", fest))
    pruefe("I2d", "abgeschlossene Zeile nicht löschbar", sql_fehler("DELETE FROM inventur_posten WHERE inventur_id=?", fest))
    pruefe("I2e", "Meldung in die abgeschlossene Inventur umhängen/einfügen gesperrt", sql_fehler("INSERT INTO inventur_meldungen (inventur_id, location_id, von, zeit, unternehmen_id) VALUES (?,?,?,?,?)", fest, "sb", "x", "y", U))
    pruefe("I2f", "Kopf der abgeschlossenen Inventur (Titel, Notiz, Unternehmen) nicht änderbar", sql_fehler("UPDATE inventuren SET titel='neu' WHERE id=?", fest)
           and sql_fehler("UPDATE inventuren SET unternehmen_id=2 WHERE id=?", fest) and sql_fehler("DELETE FROM inventuren WHERE id=?", fest))
    # historische Inventur ohne Festschreibung bleibt wie sie war
    with dbk.transaktion(con):
        hist = con.execute("INSERT INTO inventuren (titel, stichtag, standorte, status, notiz, erstellt, abgeschlossen, unternehmen_id) VALUES ('Alt 2025','2025-12-31','sb','abgeschlossen','','2025-12-30','2025-12-31 20:00',1)").lastrowid
        con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, gezaehlt_von, geaendert, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (hist, "sb", arts["Sahne"], "Sahne", "10 l", "Zutat", 4, 35.0, "B", "2025-12-31", U))
    vor = [tuple(r) for r in con.execute("SELECT * FROM inventur_posten WHERE inventur_id=?", (hist,))]
    invm.init(db)
    pruefe("I2g", "historische Inventur (ohne Festschreibung) bleibt nach erneutem Start unverändert", [tuple(r) for r in con.execute("SELECT * FROM inventur_posten WHERE inventur_id=?", (hist,))] == vor
           and con.execute("SELECT COALESCE(eingefroren_am,'') FROM inventuren WHERE id=?", (hist,)).fetchone()[0] == "")

    # Gleichzeitigkeit: Zählen während des Abschlusses
    print("\nI3 Gleichzeitiges Zählen und Abschließen")
    with dbk.transaktion(con):
        gid = con.execute("INSERT INTO inventuren (titel, stichtag, standorte, status, notiz, erstellt, abgeschlossen, unternehmen_id) VALUES ('Gleichzeitig','2026-12-12','sb','offen','','2026-12-12','',1)").lastrowid
        for n in range(60):
            pid_n = con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active, einkaufspreis, inhalt_menge, inhalt_einheit, kalk_methode, preis_stand) "
                                "VALUES (?,?,?,?,'',?,?,1,40.0,10,'l','uebernommen','2026-11-01')", (f"Z{n}", "10 l", "Zutat", "Test", "2026-12-01T00:00:00", U)).lastrowid
            con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, gezaehlt_von, geaendert, inhalt_menge, inhalt_einheit, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (gid, "sb", pid_n, f"Z{n}", "10 l", "Zutat", 1, 40.0, "T", "x", 10, "l", U))
    ende = threading.Event()
    fehler = []

    def zaehle():
        c2 = sqlite3.connect(db, timeout=30)
        n = 0
        while not ende.is_set():
            n += 1
            try:
                c2.execute("UPDATE inventur_posten SET menge=?, geaendert=? WHERE inventur_id=? AND name=?", (n % 7 + 1, f"t{n}", gid, f"Z{n % 60}"))
                c2.commit()
            except sqlite3.IntegrityError:
                pass
            except sqlite3.OperationalError as f:
                fehler.append(str(f))
        c2.close()

    ts = [threading.Thread(target=zaehle) for _ in range(3)]
    [t.start() for t in ts]
    import time
    time.sleep(0.3)
    friere(gid)
    stand = [tuple(r) for r in con.execute("SELECT id, menge, einkaufspreis, wert, preis_quelle, geaendert FROM inventur_posten WHERE inventur_id=? ORDER BY id", (gid,))]
    time.sleep(0.5)
    ende.set()
    [t.join() for t in ts]
    nachher = [tuple(r) for r in con.execute("SELECT id, menge, einkaufspreis, wert, preis_quelle, geaendert FROM inventur_posten WHERE inventur_id=? ORDER BY id", (gid,))]
    summe = sum(r[3] for r in nachher if r[3] is not None)
    pruefe("I3a", "Eingaben während des Abschlusses: nach dem Festschreiben ändert sich nichts mehr", stand == nachher)
    pruefe("I3b", "jede Zeile ist konsistent bewertet (Wert = Menge × Preis) und die gespeicherte Summe stimmt",
           all(abs(r[3] - r[1] * r[2]) < 1e-6 for r in nachher) and abs(summe - con.execute("SELECT summe_wert FROM inventuren WHERE id=?", (gid,)).fetchone()[0]) < 1e-6)
    pruefe("I3c", "keine Datenbanksperre bei gleichzeitigem Zählen und Abschluss", not fehler, fehler[:2])

    print("\nI4 Datenmenge: Inventur mit 5000 Artikeln")
    import time as _t
    with dbk.transaktion(con):
        grosse = con.execute("INSERT INTO inventuren (titel, stichtag, standorte, status, notiz, erstellt, abgeschlossen, unternehmen_id) VALUES ('Gross','2026-12-12','sb','offen','','2026-12-12','',1)").lastrowid
        for n in range(5000):
            pid_n = con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active, einkaufspreis, inhalt_menge, inhalt_einheit, kalk_methode, preis_stand) "
                                "VALUES (?,?,?,?,'',?,?,1,12.5,1,'kg','uebernommen','2026-11-01')", (f"G{n}", "1 kg", "Zutat", "Test", "2026-12-01T00:00:00", U)).lastrowid
            con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, gezaehlt_von, geaendert, inhalt_menge, inhalt_einheit, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (grosse, "sb", pid_n, f"G{n}", "1 kg", "Zutat", 2, 12.5, "T", "x", 1, "kg", U))
    t0 = _t.time()
    bf = invm.pruefung(con, U, con.execute("SELECT * FROM inventuren WHERE id=?", (grosse,)).fetchone(), sort)
    t1 = _t.time() - t0
    t0 = _t.time()
    friere(grosse)
    t2 = _t.time() - t0
    summe_g = con.execute("SELECT summe_wert FROM inventuren WHERE id=?", (grosse,)).fetchone()[0]
    pruefe("I4a", f"Prüfung ({t1:.1f} s) und Abschluss ({t2:.1f} s) mit 5000 Artikeln unter 10 Sekunden, Summe 5000 × 2 × 12,50 = 125000", t1 < 10 and t2 < 10 and abs(summe_g - 125000.0) < 1e-6, (t1, t2, summe_g))

    # ================================================================ 2. Verkaufspreisfreigabe
    print("\nV1 Preisfreigabe nur auf aktueller Grundlage")
    with dbk.transaktion(con):
        shop_id = con.execute("SELECT id FROM shop_produkte WHERE unternehmen_id=1 LIMIT 1").fetchone()
        r1 = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, faktor, aktiv, created_at, menge_auto, unternehmen_id) VALUES ('Schoko','10','kg',40,3.0,7,4,1,'2026-12-01',0,1)").lastrowid
        r2 = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, faktor, aktiv, created_at, menge_auto, unternehmen_id) VALUES ('Vanille','10','kg',40,3.0,7,4,1,'2026-12-01',0,1)").lastrowid
        for rid, pid, m, e in ((r1, arts["Sahne"], 4, "l"), (r1, arts["Zucker"], 1.5, "kg"), (r2, arts["Sahne"], 3, "l")):
            con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, menge, einheit, unternehmen_id) VALUES (?,?,?,?,1)", (rid, pid, m, e))
        kalk.stand_aktualisieren(con, U, r1)
        kalk.stand_aktualisieren(con, U, r2)
    kennung = kalk.vorschlag_kennung(con, U, r1)
    erg = kalk.rechnen(con, U, r1)

    def uebernimm(rid, preis=None, **kw):
        with dbk.transaktion(con):
            return kalk.preis_uebernehmen(con, U, rid, preis if preis is not None else kalk.rechnen(con, U, rid)["empfohlen_brutto"], "Chef", **kw)

    vk = lambda rid: con.execute("SELECT verkaufspreis FROM rezepte WHERE id=?", (rid,)).fetchone()[0]       # noqa: E731
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, U, arts["Sahne"], "Nord GmbH", zeile_id=q["Sahne"]["id"], preis=50.0, benutzer="T", herkunft="manuell", stand="2026-12-12")
    r = fehlt_mit(lambda: uebernimm(r1, erg["empfohlen_brutto"], kennung=kennung), kalk.KalkVeraltet)
    pruefe("V1a", "Einkaufspreis hat sich seit der Anzeige geändert: Übernahme wird abgewiesen, Verkaufspreis bleibt", r is True and vk(r1) == 3.0, r)
    k2 = kalk.vorschlag_kennung(con, U, r1)
    pruefe("V1b", "die Kennung des neu berechneten Vorschlags ist eine andere", k2 != kennung)
    erg2 = kalk.rechnen(con, U, r1)
    uebernimm(r1, erg2["empfohlen_brutto"], kennung=k2)
    pruefe("V1c", "mit der aktuellen Kennung wird übernommen und in die Historie geschrieben", abs(vk(r1) - erg2["empfohlen_brutto"]) < 1e-9
           and con.execute("SELECT COUNT(*) FROM kalk_vk_historie WHERE rezept_id=?", (r1,)).fetchone()[0] == 1)
    k3 = kalk.vorschlag_kennung(con, U, r1)
    with dbk.transaktion(con):
        con.execute("UPDATE rezept_zutaten SET menge=2 WHERE rezept_id=? AND product_id=?", (r1, arts["Zucker"]))
    pruefe("V1d", "Rezeptur geändert: alter Vorschlag wird abgewiesen", fehlt_mit(lambda: uebernimm(r1, 9.0, kennung=k3), kalk.KalkVeraltet) is True)
    k4 = kalk.vorschlag_kennung(con, U, r1)
    with dbk.transaktion(con):
        con.execute("UPDATE rezepte SET faktor=5 WHERE id=?", (r1,))
    pruefe("V1e", "Kalkulationsfaktor geändert: alter Vorschlag wird abgewiesen", fehlt_mit(lambda: uebernimm(r1, 9.0, kennung=k4), kalk.KalkVeraltet) is True)
    k5 = kalk.vorschlag_kennung(con, U, r1)
    with dbk.transaktion(con):
        con.execute("UPDATE rezepte SET verkaufspreis=4.0 WHERE id=?", (r1,))
    pruefe("V1f", "Verkaufspreis zwischenzeitlich anders (z. B. von anderem Benutzer): alter Vorschlag wird abgewiesen", fehlt_mit(lambda: uebernimm(r1, 9.0, kennung=k5), kalk.KalkVeraltet) is True)
    if shop_id:
        k6 = kalk.vorschlag_kennung(con, U, r1)
        with dbk.transaktion(con):
            kalk.shop_verknuepfen(con, U, r1, shop_id[0])
        pruefe("V1g", "Shop-Verknüpfung geändert: alter Vorschlag wird abgewiesen", fehlt_mit(lambda: uebernimm(r1, 9.0, kennung=k6), kalk.KalkVeraltet) is True)
    else:
        print("V1g    (kein Shop-Produkt in der Testdatenbank – Fall im Webtest geprüft)")
    # Zuordnung Vorschlag ↔ Rezept
    ausw = con.execute("SELECT id, rezept_id FROM kalk_auswirkungen WHERE status='offen' ORDER BY id").fetchall()
    fremd_a = next((a for a in ausw if a["rezept_id"] == r2), None)
    if fremd_a:
        pruefe("V1h", "Vorschlag eines anderen Rezepts lässt sich nicht für dieses Rezept übernehmen", fehlt_mit(lambda: uebernimm(r1, 9.0, auswirkung_id=fremd_a["id"]), kalk.KalkFehler) is True and vk(r2) == 3.0)
    pruefe("V1i", "ein selbst eingegebener Preis ohne Vorschlag bleibt möglich (mit Historie)", uebernimm(r2, 3.7) is not None and vk(r2) == 3.7)

    # ================================================================ 3. Rechnungsübernahme
    print("\nR1 Neue Bezugsquelle: tatsächliche ID bleibt gespeichert")
    lief_sued = con.execute("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=1 AND name='Süd AG'").fetchone()[0]
    lief_nord = con.execute("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=1 AND name='Nord GmbH'").fetchone()[0]
    pdf_s = rd.rechnung_pdf("Süd AG", "R-4711", "11.12.2026", [("1", "ZS-9", "Zucker fein 25 kg Sack", "2", "Sa", "28,00", "", "56,00")], netto="56,00")
    with dbk.transaktion(con):
        rid_s, neu, _ = rg.erfassen(con, U, pdf_s, "sued.pdf", "Chef")
    ps = rg.positionen(con, U, rid_s)[0]
    with dbk.transaktion(con):
        con.execute("UPDATE rg_positionen SET product_id=?, status='offen' WHERE id=?", (arts["Zucker"], ps["id"]))
        rg._neu_bewerten(con, U, ps["id"], arts["Zucker"], None, status="offen")
    ps = rg.position(con, U, ps["id"])
    anz_vorher = con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE product_id=?", (arts["Zucker"],)).fetchone()[0]
    fehl = None
    try:
        with dbk.transaktion(con):
            rg.uebernehmen(con, U, ps["id"], "Chef", trotzdem=True)
    except rg.RgFehler as f:
        fehl = str(f)
    nz = con.execute("SELECT id FROM produkt_haendler WHERE product_id=? AND lieferant_id=? AND artikelnummer='ZS-9'", (arts["Zucker"], lief_sued)).fetchone()
    pos_danach = rg.position(con, U, ps["id"])
    lern = con.execute("SELECT bezug_id FROM rg_zuordnungen WHERE unternehmen_id=1 AND schluessel='n:zs-9'").fetchone()
    pruefe("R1a", "neue Bezugsquelle wurde angelegt", fehl is None and nz is not None and con.execute("SELECT COUNT(*) FROM produkt_haendler WHERE product_id=?", (arts["Zucker"],)).fetchone()[0] == anz_vorher + 1, fehl)
    pruefe("R1b", "die tatsächliche ID steht dauerhaft in der Rechnungsposition", nz and pos_danach["bezug_id"] == nz["id"], dict(pos_danach) if pos_danach else None)
    pruefe("R1c", "… und in der gelernten Artikelzuordnung", nz and lern and lern["bezug_id"] == nz["id"], dict(lern) if lern else None)
    pdf_s2 = rd.rechnung_pdf("Süd AG", "R-4712", "12.12.2026", [("1", "ZS-9", "Zucker fein 25 kg Sack", "1", "Sa", "29,00", "", "29,00")], netto="29,00")
    with dbk.transaktion(con):
        rid_s2, _, _ = rg.erfassen(con, U, pdf_s2, "sued2.pdf", "Chef")
    p2 = rg.positionen(con, U, rid_s2)[0]
    pruefe("R1d", "die nächste Rechnung wird über die gelernte Zuordnung eindeutig derselben Bezugsquelle zugeordnet", nz and p2["bezug_id"] == nz["id"] and p2["product_id"] == arts["Zucker"], dict(p2))

    print("\nR2 Rechnungsnummern, Wiederholung, Konkurrenz, Fehler, ältere Rechnungen, Gebinde")
    pdf_n1 = rd.rechnung_pdf("Nord GmbH", "R-4711", "11.12.2026", [("1", "SA-100", "Sahne 10 l Eimer", "1", "Eim", "51,00", "", "51,00")], netto="51,00")
    with dbk.transaktion(con):
        rid_n, neu_n, _ = rg.erfassen(con, U, pdf_n1, "nord.pdf", "Chef")
    pruefe("R2a", "gleiche Rechnungsnummer bei anderem Lieferanten ist eine eigene Rechnung (nicht ‚doppelt‘)", neu_n and rid_n != rid_s and con.execute("SELECT COUNT(*) FROM rg_rechnungen WHERE rechnungsnummer='R-4711'").fetchone()[0] == 2)
    with dbk.transaktion(con):
        w = rg.erfassen(con, U, pdf_n1, "nord-nochmal.pdf", "Chef")
    pruefe("R2b", "wiederholter Import derselben Datei: keine zweite Rechnung, keine zweite Ablage", w[1] is False and con.execute("SELECT COUNT(*) FROM rg_rechnungen").fetchone()[0] == 3
           and con.execute("SELECT COUNT(*) FROM doc_ablage WHERE bereich='buchhaltung'").fetchone()[0] == 3)
    orig, _ = rg.dokument(con, U, rid_n)
    pruefe("R2c", "Originalrechnung unverändert", hashlib.sha256(orig).digest() == hashlib.sha256(pdf_n1).digest())

    pn = rg.positionen(con, U, rid_n)[0]
    with dbk.transaktion(con):
        con.execute("UPDATE produkt_haendler SET preis_stand='2026-11-01' WHERE id=?", (q["Sahne"]["id"],))      # Preis stammt wieder aus dem November
    ergebnisse, fehl_t = [], []

    def parallel():
        c2 = dbk.verbinden(db)
        try:
            with dbk.transaktion(c2):
                rg.uebernehmen(c2, U, pn["id"], "T")
            ergebnisse.append("ok")
        except rg.RgFehler:
            ergebnisse.append("abgelehnt")
        except Exception as f:
            fehl_t.append(repr(f))
        finally:
            c2.close()
    hist_vorher = con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE product_id=?", (arts["Sahne"],)).fetchone()[0]
    ts = [threading.Thread(target=parallel) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    hist_nachher = con.execute("SELECT COUNT(*) FROM einkaufspreis_historie WHERE product_id=? AND neuer_preis=51.0", (arts["Sahne"],)).fetchone()[0]
    pruefe("R2d", "gleichzeitige Freigabe derselben Position: genau eine gelingt, ein Preisverlauf-Eintrag, keine technischen Fehler",
           ergebnisse.count("ok") == 1 and hist_nachher == 1 and not fehl_t, (ergebnisse, hist_nachher, fehl_t))

    # ältere Rechnung (Preisstand der Sahne ist jetzt 11.12.)
    pdf_a = rd.rechnung_pdf("Nord GmbH", "R-0001", "01.12.2026", [("1", "SA-100", "Sahne 10 l Eimer", "1", "Eim", "35,00", "", "35,00")], netto="35,00")
    with dbk.transaktion(con):
        rid_a, _, _ = rg.erfassen(con, U, pdf_a, "alt.pdf", "Chef")
    pa = rg.positionen(con, U, rid_a)[0]
    r = fehlt_mit(lambda: dbk_do(con, lambda: rg.uebernehmen(con, U, pa["id"], "T")), rg.RgFehler)
    pruefe("R2e", "ältere Rechnung überschreibt den neueren Preis (51,00) nicht", r is True and con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (q["Sahne"]["id"],)).fetchone()[0] == 51.0, r)

    # abweichende Gebindegröße: 20-l-Fass statt 10-l-Eimer unter derselben Artikelnummer
    pdf_g = rd.rechnung_pdf("Nord GmbH", "R-0002", "12.12.2026", [("1", "SA-100", "Sahne 20 l Fass", "1", "Fass", "90,00", "", "90,00")], netto="90,00")
    with dbk.transaktion(con):
        rid_g, _, _ = rg.erfassen(con, U, pdf_g, "fass.pdf", "Chef")
    pg = rg.positionen(con, U, rid_g)[0]
    w_g = rg.json.loads(pg["warnungen"] or "[]") if hasattr(rg, "json") else []
    r = fehlt_mit(lambda: dbk_do(con, lambda: rg.uebernehmen(con, U, pg["id"], "T", nur_sichere=True)), rg.RgFehler)
    preis_nach = con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (q["Sahne"]["id"],)).fetchone()[0]
    pruefe("R2f", "abweichende Gebindegröße (20 l statt 10 l): Warnung/Blockade, nie gesammelt, Preis (51,00) bleibt", (w_g or pg["blockiert"]) and r is True and preis_nach == 51.0, (w_g, pg["blockiert"], r, preis_nach))

    # Fehler mitten in der Sammelfreigabe
    pdf_m = rd.rechnung_pdf("Nord GmbH", "R-0003", "13.12.2026", [
        ("1", "KA-010", "Kakao 1 kg Dose", "1", "kg", "12,60", "", "12,60"),
        ("2", "MI-001", "Milch 6 l", "1", "St", "6,60", "", "6,60"),
        ("3", "HO-5", "Honig 5 kg Eimer", "1", "Eim", "33,00", "", "33,00")], netto="52,20")
    with dbk.transaktion(con):
        con.execute("UPDATE produkt_haendler SET einkaufspreis=12.0 WHERE id=?", (q["Kakao"]["id"],))       # Kakao hatte keinen Preis (I1d)
        stam.wirksamen_preis_neu(con, U, arts["Kakao"])
    with dbk.transaktion(con):
        rid_m, _, _ = rg.erfassen(con, U, pdf_m, "sammel.pdf", "Chef")
    pm = {p["artikelnr"]: p for p in rg.positionen(con, U, rid_m)}
    original = stam.bezugszeile_speichern

    def kaputt(con_, uid_, pid_, *a, **k):
        if pid_ == arts["Honig"]:
            raise RuntimeError("künstlicher Fehler")
        return original(con_, uid_, pid_, *a, **k)
    stam.bezugszeile_speichern = kaputt
    try:
        with dbk.transaktion(con):
            ok_n, nein = rg.sammel_uebernehmen(con, U, [pm["KA-010"]["id"], pm["HO-5"]["id"]], "Chef")
    finally:
        stam.bezugszeile_speichern = original
    honig_pos = rg.position(con, U, pm["HO-5"]["id"])
    pruefe("R2g", "technischer Fehler bei einer Position: sie bleibt unverändert offen, die andere wird übernommen, kein Abbruch der Sammelfreigabe",
           ok_n == 1 and len(nein) == 1 and "Technischer Fehler" in nein[0][1] and honig_pos["status"] != "uebernommen"
           and con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (q["Honig"]["id"],)).fetchone()[0] == 30.0
           and con.execute("SELECT einkaufspreis FROM produkt_haendler WHERE id=?", (q["Kakao"]["id"],)).fetchone()[0] == 12.6, (ok_n, nein))

    con.close()
    n, ok = len(ERG), sum(ERG)
    print(f"\n==== {ok} von {n} Prüfungen bestanden ====")
    return 0 if ok == n else 1


def dbk_do(con, f):
    with dbk.transaktion(con):
        return f()


if __name__ == "__main__":
    sys.exit(main())
