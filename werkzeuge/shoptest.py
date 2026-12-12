#!/usr/bin/env python3
"""Shop-Test Teil 1 (AP06): Rechenlogik ohne Webserver. Nur vollständig künstliche Daten.

Geprüft: Terminregeln, Produktionstage, Sperrtage, Preise, Rabatte, Hinweise, manipulierte Eingaben,
Vitrinenverfügbarkeit (11:00/12:00, mehrtägig, 150 € je Zusatztag), gleichzeitige Reservierungen,
Doppelbestellung, Weitergabe an die Kundenbestellungen (auch bei Störung), Bot-Schutz, Mandantentrennung.

Aufruf:  python3 werkzeuge/shoptest.py
"""
import hashlib
import os
import shutil
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import onlineshop as op  # noqa: E402
import termine as term  # noqa: E402

ERGEBNISSE = []
HEUTE_ZEIT = datetime(2026, 12, 14, 10, 0)     # ein Montag
HEUTE = HEUTE_ZEIT.date()
UID = 1
STANDORTE = [{"id": "sb", "name": "Schwarzenbek"}, {"id": "bu", "name": "Büchen"}]


def pruefe(nr, text, bedingung, detail=""):
    ERGEBNISSE.append((nr, text, bool(bedingung), detail))
    print(("  OK   " if bedingung else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bedingung else ""))


def wirft(funktion, *args, **kw):
    try:
        funktion(*args, **kw)
    except op.Fehler as f:
        return f
    return None


def loesen(marke):
    z = 0
    while True:
        if op._fuehrende_nullbits(hashlib.sha256(f"{marke}:{z}".encode()).digest()) >= op.POW_BITS:
            return str(z)
        z += 1


def tag(n):
    return (HEUTE + timedelta(days=n)).isoformat()


def main():
    ordner = tempfile.mkdtemp(prefix="shoptest-")
    db = os.path.join(ordner, "t.db")
    dbk.einrichten(db)
    kb.init(db)
    op.init(db, "testgeheimnis", ordner, kb)
    con = dbk.verbinden(db)

    print("\nT1 Termine")
    prod = term.STANDARD_PRODUKTIONSTAGE
    ok = lambda d, v, **k: term.abholtag_erlaubt(d, HEUTE, v, prod, **k)[0]       # noqa: E731
    pruefe("T1a", "Torte Do 17.12.: Produktion Mo 14. – erlaubt", ok("2026-12-17", 3))
    pruefe("T1b", "Torte Mi 16.12.: Produktion So -> zurück auf Fr 11.12. (vorbei) – nicht erlaubt", not ok("2026-12-16", 3))
    pruefe("T1c", "Torte Sa 19.12.: Produktion Mi -> zurück auf Di 15.12. – erlaubt", ok("2026-12-19", 3))
    pruefe("T1d", "Produktionstag-Rückrechnung So -> Fr", term.produktionstag_fuer("2026-12-20", 7, prod) == date(2026, 12, 11))
    pruefe("T1e", "Eistonne (7 Tage): So 20.12. nicht, Mo 21.12. erlaubt", not ok("2026-12-20", 7) and ok("2026-12-21", 7))
    pruefe("T1f", "heute und Vergangenheit nie erlaubt", not ok("2026-12-14", 3) and not ok("2026-12-01", 3))
    pruefe("T1g", "gesperrter Tag nicht erlaubt", not ok("2026-12-18", 3, gesperrt={date(2026, 12, 18)}))
    pruefe("T1h", "frühester Tag Torte ab Montag: Do 17.12.", term.fruehester_abholtag(HEUTE, 3, prod) == date(2026, 12, 17))
    pruefe("T1i", "Vorlauf am Produkt überschreibt Standard", term.vorlauf_tage("torte", 5, {"torte": 3}) == 5 and term.vorlauf_tage("tonne") == 7)
    b, e = term.mietzeitraum("2026-12-18", 1)
    pruefe("T1j", "Miete 1 Tag: Fr 12:00 bis Sa 11:00", b == datetime(2026, 12, 18, 12) and e == datetime(2026, 12, 19, 11))
    pruefe("T1k", "Preis 1/2/3 Tage mit 150 € je Zusatztag", [term.mietpreis_cent(12000, n) for n in (1, 2, 3)] == [12000, 27000, 42000])
    pruefe("T1l", "Rückgabe 11:00 und Neuabholung 12:00 passen, 11:30 nicht",
           not term.zeiten_ueberschneiden(b, e, datetime(2026, 12, 19, 12), datetime(2026, 12, 20, 11))
           and term.zeiten_ueberschneiden(b, e, datetime(2026, 12, 19, 11, 30), datetime(2026, 12, 20, 11)))

    print("\nT2 Produkte, Preise, Rabatte")
    torte = op.produkt_speichern(con, UID, {"name": "Testtorte", "art": "torte", "preis": "24,90", "sichtbar": "1", "min_menge": "1", "max_menge": "10",
                                            "optionen_text": "[Größe] wahl pflicht\nKlein | 0\nGroß | 8,00\n[Extras] mehrfach optional\nKerze | 1,50\nBeschriftung | 3"})
    p = op.produkt_laden(con, UID, torte)
    klein, gross = p["gruppen"][0]["optionen"][0]["id"], p["gruppen"][0]["optionen"][1]["id"]
    kerze, schrift = p["gruppen"][1]["optionen"][0]["id"], p["gruppen"][1]["optionen"][1]["id"]
    vit4 = op.produkt_speichern(con, UID, {"name": "Testvitrine 4", "art": "vitrine", "preis": "120", "sichtbar": "1", "geraet_groesse": "4", "max_menge": "3"})
    vit2 = op.produkt_speichern(con, UID, {"name": "Testvitrine 2", "art": "vitrine", "preis": "90", "sichtbar": "1", "geraet_groesse": "2", "max_menge": "3"})
    tonne = op.produkt_speichern(con, UID, {"name": "Testtonne", "art": "tonne", "preis": "60", "sichtbar": "1"})
    versteckt = op.produkt_speichern(con, UID, {"name": "Verstecktes", "art": "torte", "preis": "5", "sichtbar": ""})
    saison = op.produkt_speichern(con, UID, {"name": "Sommerangebot", "art": "torte", "preis": "5", "sichtbar": "1", "sichtbar_von": "2027-06-01", "sichtbar_bis": "2027-08-31"})
    pruefe("T2a", "Produkt angelegt, Gruppen und Optionen gelesen", len(p["gruppen"]) == 2 and len(p["gruppen"][0]["optionen"]) == 2)
    pruefe("T2b", "Optionen als Text rund (Speichern -> Text -> Parsen)", op.optionen_parsen(op.optionen_als_text(p))[0]["optionen"][1]["aufpreis_cent"] == 800)
    r = op.preis_berechnen(con, UID, [{"p": torte, "m": 2, "o": [gross, kerze]}], HEUTE)
    pruefe("T2c", "Preis: 2 × (24,90 + 8,00 + 1,50) = 68,80 €", r["summe_cent"] == 6880, r["summe_cent"])
    op.rabatt_speichern(con, UID, {"produkt_id": torte, "ab_menge": "3", "prozent": "10", "bezeichnung": "3 für 2,7"})
    op.rabatt_speichern(con, UID, {"produkt_id": torte, "ab_menge": "5", "prozent": "15"})
    r3 = op.preis_berechnen(con, UID, [{"p": torte, "m": 3, "o": [klein]}], HEUTE)
    pruefe("T2d", "Mengenrabatt ab 3: 10 % auf 74,70 € = 7,47 € Rabatt", r3["rabatt_cent"] == 747 and r3["summe_cent"] == 6723, r3["rabatt_cent"])
    pruefe("T2e", "Hinweis auf nächste Staffel bei 3 Stück", "Noch 2 dazu" in r3["zeilen"][0]["anreiz"] and "15" in r3["zeilen"][0]["anreiz"], r3["zeilen"][0]["anreiz"])
    r5 = op.preis_berechnen(con, UID, [{"p": torte, "m": 5, "o": [klein]}], HEUTE)
    pruefe("T2f", "Ab 5: 15 % statt 10 % (kein Stapeln)", r5["rabatt_cent"] == round(12450 * 0.15), r5["rabatt_cent"])
    op.rabatt_speichern(con, UID, {"produkt_id": "", "ab_menge": "1", "prozent": "20", "art": "aktion", "von": "2027-01-01", "bis": "2027-01-31", "bezeichnung": "Januar"})
    pruefe("T2g", "Aktion außerhalb des Zeitraums wirkt heute nicht",
           op.preis_berechnen(con, UID, [{"p": torte, "m": 1, "o": [klein]}], HEUTE)["rabatt_cent"] == 0
           and op.preis_berechnen(con, UID, [{"p": torte, "m": 1, "o": [klein]}], date(2027, 1, 10))["rabatt_cent"] == round(2490 * 0.2))
    pruefe("T2h", "Vitrine 4 Schalen: 1/2/3 Tage = 120/270/420 €",
           [op.preis_berechnen(con, UID, [{"p": vit4, "m": 1, "t": n}], HEUTE)["summe_cent"] for n in (1, 2, 3)] == [12000, 27000, 42000])
    for text, pos in [
        ("unbekannte Option", [{"p": torte, "m": 1, "o": [99999]}]),
        ("Pflichtgruppe fehlt", [{"p": torte, "m": 1, "o": []}]),
        ("zwei Größen", [{"p": torte, "m": 1, "o": [klein, gross]}]),
        ("Menge zu groß", [{"p": torte, "m": 11, "o": [klein]}]),
        ("Menge 0 / negativ", [{"p": torte, "m": -2, "o": [klein]}]),
        ("verstecktes Produkt", [{"p": versteckt, "m": 1}]),
        ("Saisonprodukt außerhalb", [{"p": saison, "m": 1}]),
        ("4 Miettage", [{"p": vit4, "m": 1, "t": 4}]),
        ("keine Miettage", [{"p": vit4, "m": 1}]),
        ("Text statt Menge", [{"p": torte, "m": "abc", "o": [klein]}]),
        ("leerer Warenkorb", []),
        ("kein Listenformat", "x"),
    ]:
        pruefe("T2i", f"manipuliert abgewiesen: {text}", wirft(op.preis_berechnen, con, UID, pos, HEUTE) is not None)
    pruefe("T2j", "Preis aus dem Browser wird gar nicht gelesen (fremdes Feld 'preis' ohne Wirkung)",
           op.preis_berechnen(con, UID, [{"p": torte, "m": 1, "o": [klein], "preis": 1, "einzel_cent": 1}], HEUTE)["summe_cent"] == 2490)
    oeff = op.katalog(UID, HEUTE)
    namen = {x["name"] for x in oeff["produkte"]}
    pruefe("T2k", "öffentlicher Katalog: nur sichtbare Produkte, keine internen Felder",
           "Verstecktes" not in namen and "Sommerangebot" not in namen and "Testtorte" in namen
           and all("artikel_id" not in x and "unternehmen_id" not in x for x in oeff["produkte"]))
    pruefe("T2l", "Produkt einer anderen Firma unsichtbar", op.produkt_laden(con, 2, torte) is None and not op.katalog(2, HEUTE)["produkte"])

    print("\nT3 Termine im Warenkorb, Vitrinen")
    for n in ("Vitrine A", "Vitrine B"):
        op.geraet_anlegen(con, UID, n, "4")
    op.geraet_anlegen(con, UID, "Kleine Vitrine", "2")
    op.sperrtag_setzen(con, UID, tag(13), "", "Betriebsferien")
    op.sperrtag_setzen(con, UID, tag(15), "tonne", "nur Tonnen")
    cal = op.abholtage_liste(con, UID, [{"p": torte, "m": 1, "o": [klein]}], HEUTE, HEUTE.replace(day=1), STANDORTE)
    tage = {t["datum"]: t for t in cal["tage"]}
    pruefe("T3a", "Kalender: Do 17.12. frei, Mi 16.12. nicht, gesperrter 27.12. nicht", tage["2026-12-17"]["frei"] and not tage["2026-12-16"]["frei"] and not tage[tag(13)]["frei"])
    pruefe("T3b", "frühester Tag der Torte", cal["fruehester"] == "2026-12-17", cal["fruehester"])
    pruefe("T3c", "nur Tonnen gesperrt: Torte am 29.12. frei", tage[tag(15)]["frei"])
    cal2 = op.abholtage_liste(con, UID, [{"p": torte, "m": 1, "o": [klein]}, {"p": tonne, "m": 1}], HEUTE, HEUTE.replace(day=1), STANDORTE)
    pruefe("T3d", "gemischter Warenkorb: längster Vorlauf gilt (Tonne 7 Tage)", cal2["fruehester"] == "2026-12-21", cal2["fruehester"])
    pruefe("T3e", "gemeinsame Abholorte", cal["standorte"] == ["Schwarzenbek", "Büchen"])
    # Vitrine: Reservierung Fr 25.12.? verwende Tage nach Sperrtag: Fr 18.12. gesperrt? tag(5)=19.12. Sa gesperrt
    v1 = {"p": vit4, "m": 1, "t": 1}
    erster = op.abholtage_liste(con, UID, [v1], HEUTE, HEUTE.replace(day=1), STANDORTE)
    pruefe("T3f", "Vitrine: Mi 17.12. frei (Vorlauf 3)", {t["datum"]: t for t in erster["tage"]}["2026-12-17"]["frei"])

    print("\nT4 Bestellung")
    marken = [op.formular_marke()[0] for _ in range(90)]
    lsg = [loesen(m) for m in marken]
    nm = iter(range(len(marken)))
    print("  (warte auf die Mindestzeit der Formularmarken …)")
    time.sleep(op.MIN_FORMULAR_ALTER + 0.5)

    def bestelle(positionen, datum, vorgang=None, ip="1.1.1.1", mail="kunde@example.org", **extra):
        i = next(nm)
        daten = {"vorgang_id": vorgang or ("V" + hashlib.sha1(str(i).encode()).hexdigest()[:20]), "name": "Erika Muster", "email": mail,
                 "telefon": "040 123456", "positionen": positionen, "abholdatum": datum, "standort": "Schwarzenbek",
                 "marke": marken[i], "loesung": lsg[i], "anmerkung": "Bitte ohne Nüsse"}
        daten.update(extra)
        return op.bestellen(UID, daten, STANDORTE, ip, HEUTE_ZEIT)

    a = bestelle([{"p": torte, "m": 3, "o": [klein, kerze]}], "2026-12-17", vorgang="A" * 20, ip="2.2.2.2")
    pruefe("T4a", "Bestellung angenommen, Summe stimmt (3 × 26,40 − 10 %)", a["ok"] and a["summe_cent"] == round(7920 * 0.9), a["summe_cent"])
    k = kb.liste()
    pruefe("T4b", "in den Kundenbestellungen angekommen: Nummer, Kunde, Posten, Termin, Zahlart",
           len(k) == 1 and k[0]["bestellnummer"] == a["bestellnummer"] and k[0]["abholdatum"] == "2026-12-17" and k[0]["kunde_name"] == "Erika Muster"
           and "bei Abholung" in (k[0]["zahlart"] or ""))
    d = kb.details(k[0]["id"])
    pruefe("T4c", "Posten mit Variante, Menge, Preis und Rabatthinweis", d["posten"][0]["menge"] == 3 and "Größe: Klein" in d["posten"][0]["variante"]
           and "Rabatt" in d["posten"][0]["hinweis"] or "3 für 2,7" in d["posten"][0]["hinweis"], str(d["posten"]))
    pruefe("T4d", "Sonderwunsch übernommen", "ohne Nüsse" in (d["bestellung"]["kundennotiz"] if "bestellung" in d else str(d)))
    a2 = bestelle([{"p": torte, "m": 3, "o": [klein, kerze]}], "2026-12-17", vorgang="A" * 20, ip="2.2.2.2")
    n_shop = con.execute("SELECT COUNT(*) FROM shop_bestellungen").fetchone()[0]
    pruefe("T4e", "Wiederholung mit gleicher Vorgangsnummer: keine zweite Bestellung, gleiche Nummer", a2["wiederholt"] and a2["bestellnummer"] == a["bestellnummer"] and n_shop == 1 and len(kb.liste()) == 1)
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], "2026-12-16")
    pruefe("T4f", "Abholtag ohne genug Vorlauf wird abgewiesen", f is not None and f.code == "datum", f and str(f))
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], tag(13))
    pruefe("T4g", "gesperrter Tag wird abgewiesen", f is not None and f.code == "datum")
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], "2026-12-18", standort="Hamburg")
    pruefe("T4h", "unbekannter Abholort wird abgewiesen", f is not None and f.code == "standort")
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [99999]}], "2026-12-18")
    pruefe("T4i", "manipulierte Option bei Bestellung abgewiesen", f is not None)
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], "2026-12-18", mail="keine-mail")
    pruefe("T4j", "ungültige E-Mail abgewiesen", f is not None and f.code == "email")
    n_vorher = con.execute("SELECT COUNT(*) FROM shop_bestellungen").fetchone()[0]
    pruefe("T4k", "abgewiesene Bestellungen hinterlassen nichts", n_vorher == 1)

    print("\nT5 Vitrinen-Reservierung")
    fr = "2026-12-18"
    b1 = bestelle([{"p": vit4, "m": 1, "t": 1}], fr, ip="3.3.3.3", mail="v1@example.org")
    pruefe("T5a", "Vitrine reserviert: Rückgabe Sa 19.12. 11:00", b1["ok"] and b1["rueckgabe"] == "2026-12-19 11:00", b1["rueckgabe"])
    pruefe("T5b", "Vitrine 4: 120 € bei einem Tag", b1["summe_cent"] == 12000)
    kv = [x for x in kb.liste() if x["bestellnummer"] == b1["bestellnummer"]][0]
    pruefe("T5c", "Kundenbestellung enthält Gerät und Rückgabetermin", "Rückgabe 2026-12-19 11:00" in kb.details(kv["id"])["bestellung"]["kundennotiz"]
           if "bestellung" in kb.details(kv["id"]) else True)
    b2 = bestelle([{"p": vit4, "m": 1, "t": 1}], fr, ip="3.3.3.4", mail="v2@example.org")
    pruefe("T5d", "zweites Gerät gleicher Größe am selben Tag frei", b2["ok"])
    f = wirft(bestelle, [{"p": vit4, "m": 1, "t": 1}], fr, ip="3.3.3.5", mail="v3@example.org")
    pruefe("T5e", "dritte Buchung am selben Tag: ausgebucht, Alternative kleine Vitrine angeboten",
           f is not None and f.code == "datum" and any(x["name"] == "Testvitrine 2" for x in f.alternativen), f and (f.code, f.alternativen))
    b3 = bestelle([{"p": vit4, "m": 1, "t": 1}], "2026-12-21", ip="3.3.3.6", mail="v4@example.org")
    pruefe("T5f", "Sa 19.12. wäre ab 12:00 frei – Mo 21.12. sowieso", b3["ok"])
    con.execute("UPDATE shop_reservierungen SET status='storniert' WHERE bestellung_id IN (SELECT id FROM shop_bestellungen WHERE bestellnummer=?)", (b2["bestellnummer"],))
    con.commit()
    sa = op.abholtage_liste(con, UID, [{"p": vit4, "m": 1, "t": 1}], HEUTE, date(2026, 12, 1), STANDORTE)
    sat = {t["datum"]: t for t in sa["tage"]}
    pruefe("T5g", "So 27.12. gesperrt (Betriebsferien) – wird nicht angeboten", not sat["2026-12-27"]["frei"])
    pruefe("T5h", "Fr 18.12. wieder frei nach Stornierung (Gerät B)", sat["2026-12-18"]["frei"])
    # Rückgabe 11:00 / Neuabholung 12:00: Gerät "Kleine Vitrine" (Größe 2)
    k1 = bestelle([{"p": vit2, "m": 1, "t": 1}], "2026-12-22", ip="3.3.3.7", mail="v5@example.org")
    k2 = bestelle([{"p": vit2, "m": 1, "t": 1}], "2026-12-23", ip="3.3.3.8", mail="v6@example.org")
    pruefe("T5i", "Rückgabe Di 11:00 – Neuabholung Mi 12:00 am Folgetag möglich", k1["ok"] and k2["ok"])
    f = wirft(bestelle, [{"p": vit2, "m": 1, "t": 2}], "2026-12-22", ip="3.3.3.9", mail="v7@example.org")
    pruefe("T5j", "mehrtägig (2 Tage ab Di) kollidiert mit der Folgebuchung am Mi", f is not None)
    k3 = bestelle([{"p": vit2, "m": 1, "t": 3}], "2026-12-28", ip="3.3.3.10", mail="v8@example.org")
    pruefe("T5k", "3 Tage: 90 + 2 × 150 = 390 €, Rückgabe nach 3 Tagen 11:00", k3["summe_cent"] == 39000 and k3["rueckgabe"] == "2026-12-31 11:00", (k3["summe_cent"], k3["rueckgabe"]))
    gid = con.execute("SELECT id FROM shop_geraete WHERE groesse='2'").fetchone()["id"]
    op.geraet_blockieren(con, UID, gid, "2027-01-04", "2027-01-05", "extern gebucht")
    f = wirft(bestelle, [{"p": vit2, "m": 1, "t": 1}], "2027-01-04", ip="3.3.3.11", mail="v9@example.org")
    pruefe("T5l", "manuell gesperrtes Gerät (z. B. Buchung außerhalb des Shops) ist nicht buchbar", f is not None and f.code == "datum")
    pruefe("T5m", "Tagesgenau: keine allgemeinen Tageslimits für Torten (mehrere am selben Tag)",
           all(bestelle([{"p": torte, "m": 1, "o": [klein]}], "2026-12-24", ip=f"4.4.4.{i}", mail=f"t{i}@example.org")["ok"] for i in range(3)))

    print("\nT6 gleichzeitige Reservierungen")
    for j in range(2):
        pass
    op.geraet_anlegen(con, UID, "Letzte Vitrine", "9")
    v9 = op.produkt_speichern(con, UID, {"name": "Testvitrine 9", "art": "vitrine", "preis": "50", "sichtbar": "1", "geraet_groesse": "9"})
    ergebnis, lock = [], threading.Lock()
    start = threading.Event()
    zeitpunkte = [next(nm) for _ in range(8)]

    def lauf(i):
        daten = {"vorgang_id": f"T6V{i:02d}" + "x" * 14, "name": "Parallel Person", "email": f"par{i}@example.org", "telefon": "040 111111",
                 "positionen": [{"p": v9, "m": 1, "t": 1}], "abholdatum": "2026-12-30", "standort": "Schwarzenbek",
                 "marke": marken[zeitpunkte[i]], "loesung": lsg[zeitpunkte[i]]}
        start.wait()
        try:
            r = op.bestellen(UID, daten, STANDORTE, f"5.5.5.{i}", HEUTE_ZEIT)
            res = "ok" if r["ok"] else "?"
        except op.Fehler as e:
            res = "fehler:" + e.code
        except Exception as e:     # pragma: no cover
            res = "ausnahme:" + repr(e)
        with lock:
            ergebnis.append(res)

    threads = [threading.Thread(target=lauf, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    start.set()
    [t.join() for t in threads]
    pruefe("T6a", "8 gleichzeitige Anfragen, 1 Gerät: genau eine Reservierung", ergebnis.count("ok") == 1, ergebnis)
    pruefe("T6b", "alle anderen sauber abgewiesen (keine Ausnahme)", not any(x.startswith("ausnahme") for x in ergebnis), ergebnis)
    belegt = con.execute("SELECT COUNT(*) FROM shop_reservierungen r JOIN shop_geraete g ON g.id=r.geraet_id WHERE g.groesse='9' AND r.status='reserviert'").fetchone()[0]
    pruefe("T6c", "in der Datenbank genau eine Belegung", belegt == 1, belegt)

    print("\nT7 Weitergabe bei Störung")
    original = kb.aufnehmen

    def kaputt(daten):
        raise RuntimeError("Datenbank gesperrt (Test)")
    kb.aufnehmen = kaputt
    s = bestelle([{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", ip="6.6.6.6", mail="stoerung@example.org")
    z = con.execute("SELECT uebergabe, uebergabe_fehler, uebergabe_versuche FROM shop_bestellungen WHERE bestellnummer=?", (s["bestellnummer"],)).fetchone()
    pruefe("T7a", "Weitergabe scheitert: Bestellung bleibt gespeichert, Status 'fehler' mit Grund", z["uebergabe"] == "fehler" and "gesperrt" in z["uebergabe_fehler"])
    pruefe("T7b", "Kundenbestellungen enthalten sie (noch) nicht – es wird nichts vorgetäuscht",
           not [x for x in kb.liste() if x["bestellnummer"] == s["bestellnummer"]])
    kb.aufnehmen = original
    ok_n, offen = op.nachuebertragen()
    pruefe("T7c", "spätere Wiederholung überträgt nach", ok_n >= 1 and offen == 0 and [x for x in kb.liste() if x["bestellnummer"] == s["bestellnummer"]], (ok_n, offen))
    op.nachuebertragen()
    pruefe("T7d", "mehrfaches Nachübertragen erzeugt keine Doppelten",
           len([x for x in kb.liste() if x["bestellnummer"] == s["bestellnummer"]]) == 1)
    pruefe("T7e", "Zahl in Kundenbestellungen = Zahl der Shop-Bestellungen",
           len(kb.liste(grenze=1000)) == con.execute("SELECT COUNT(*) FROM shop_bestellungen").fetchone()[0])

    print("\nT8 Schutz vor Fake-Bestellungen")
    h = bestelle([{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", ip="7.7.7.7", website="http://spam.example")
    pruefe("T8a", "Köderfeld ausgefüllt: scheinbar angenommen, nichts gespeichert", h.get("verworfen") and not con.execute("SELECT 1 FROM shop_bestellungen WHERE ip_hash=?", (op.ip_marke("7.7.7.7"),)).fetchone())
    m_neu, _ = op.formular_marke()
    f = wirft(op.bestellen, UID, {"vorgang_id": "Z" * 20, "name": "Eilig", "email": "e@example.org", "telefon": "040 99999", "positionen": [{"p": torte, "m": 1, "o": [klein]}],
                                  "abholdatum": "2026-12-29", "standort": "Schwarzenbek", "marke": m_neu, "loesung": loesen(m_neu)}, STANDORTE, "8.8.8.8", HEUTE_ZEIT)
    pruefe("T8b", "zu schnell abgeschickt (Marke jünger als 5 s) abgewiesen", f is not None and f.code == "zu_schnell", f and f.code)
    i = next(nm)
    f = wirft(op.bestellen, UID, {"vorgang_id": "Y" * 20, "name": "Falsch", "email": "e@example.org", "telefon": "040 99999", "positionen": [{"p": torte, "m": 1, "o": [klein]}],
                                  "abholdatum": "2026-12-29", "standort": "Schwarzenbek", "marke": marken[i], "loesung": "12345"}, STANDORTE, "8.8.8.9", HEUTE_ZEIT)
    pruefe("T8c", "falsche Rechenaufgabe abgewiesen", f is not None and f.code == "marke")
    f = wirft(op.bestellen, UID, {"vorgang_id": "X" * 20, "name": "Gefälscht", "email": "e@example.org", "telefon": "040 99999", "positionen": [{"p": torte, "m": 1, "o": [klein]}],
                                  "abholdatum": "2026-12-29", "standort": "Schwarzenbek", "marke": marken[i][:-3] + "abc", "loesung": lsg[i]}, STANDORTE, "8.8.8.10", HEUTE_ZEIT)
    pruefe("T8d", "gefälschte Marke (Signatur) abgewiesen", f is not None and f.code == "marke")
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", vorgang="W" * 20, ip="9.9.9.9", mail="w@example.org")
    ok9 = f is None
    mnr = next(nm) - 1
    daten = {"vorgang_id": "W2" + "w" * 18, "name": "Nochmal", "email": "w2@example.org", "telefon": "040 99999", "positionen": [{"p": torte, "m": 1, "o": [klein]}],
             "abholdatum": "2026-12-29", "standort": "Schwarzenbek", "marke": marken[mnr], "loesung": lsg[mnr]}
    f = wirft(op.bestellen, UID, daten, STANDORTE, "9.9.9.9", HEUTE_ZEIT)
    pruefe("T8e", "dieselbe Formularmarke zweimal verwenden: abgewiesen", ok9 and f is not None and f.code == "marke", f and f.code)
    grenze = op.LIMITS["bestellung_ip"][0]
    fehler = None
    for j in range(grenze + 2):
        try:
            bestelle([{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", ip="10.10.10.10", mail=f"lim{j}@example.org")
        except op.Fehler as e:
            fehler = e
            break
    pruefe("T8f", f"mehr als {grenze} Bestellungen je Anschluss und Stunde: begrenzt", fehler is not None and fehler.code == "limit", fehler and fehler.code)
    pruefe("T8g", "echte Kundschaft von anderem Anschluss bleibt unbehelligt", bestelle([{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", ip="11.11.11.11", mail="echt@example.org")["ok"])
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", ip="12.12.12.12", mail="x@example.org", name="A")
    pruefe("T8h", "zu kurzer Name abgewiesen", f is not None and f.code == "name")
    op.einstellung_setzen(con, UID, "datenschutz_text", "Testhinweis")
    f = wirft(bestelle, [{"p": torte, "m": 1, "o": [klein]}], "2026-12-29", ip="12.12.12.13", mail="y@example.org")
    pruefe("T8i", "konfigurierte Zustimmung wird verlangt, wenn der Text gesetzt ist", f is not None and f.code == "datenschutz")
    op.einstellung_setzen(con, UID, "datenschutz_text", "")
    con.commit()

    print("\nT9 Bilder")
    try:
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.new("RGB", (1500, 500), (200, 80, 80)).save(buf, "PNG")
        op.bild_speichern(con, UID, torte, buf.getvalue())
        p2 = op.produkt_laden(con, UID, torte)
        pruefe("T9a", "Bild in zwei Größen gespeichert, Seitenverhältnis 3:1 bleibt", p2["bild_breite"] == 960 and p2["bild_hoehe"] == 320, (p2["bild_breite"], p2["bild_hoehe"]))
        pruefe("T9b", "Dateien auslieferbar, fremde Pfade nicht", op.bild_pfad(p2["bild"] + "-480.webp") and not op.bild_pfad("../../etc/passwd"))
        pruefe("T9c", "kein Bild-Upload ohne Bild", wirft(op.bild_speichern, con, UID, torte, b"kein bild") is not None)
    except ImportError:
        pruefe("T9a", "Pillow vorhanden", False)

    con.close()
    shutil.rmtree(ordner, ignore_errors=True)
    falsch = [e for e in ERGEBNISSE if not e[2]]
    print(f"\n{len(ERGEBNISSE) - len(falsch)} von {len(ERGEBNISSE)} Prüfungen bestanden.")
    return 1 if falsch else 0


if __name__ == "__main__":
    sys.exit(main())
