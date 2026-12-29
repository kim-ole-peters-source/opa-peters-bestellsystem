#!/usr/bin/env python3
"""Sammelbearbeitung über echte Web-Anfragen gegen eine eigene Wegwerf-Instanz: alle Bereiche und Aktionen, Rechte, Unternehmen,
Standorte, Löschregeln, falsche Eingaben, Bedienung am Computer und am Handy.

Nur künstliche Daten.  Aufruf:  python3 werkzeuge/sammelbearbeitung_web.py [--fotos <Ordner>]
"""
import html
import json
import os
import re
import shutil
import signal
import sys
import time
import urllib.parse
import urllib.request

os.environ.setdefault("LASTTEST_PORT", "8797")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402
import sammelbearbeitung as sb  # noqa: E402

DATEN = "/tmp/op-sammel"
T.DATEN, T.DB = DATEN, DATEN + "/bestellsystem.db"
melde, sql, sql_w, ins = T.melde, T.sql, T.sql_w, T.ins
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
HEUTE = time.strftime("%Y-%m-%d")
GEPRUEFT, MERKMALE = set(), {}


def eins(q, *par):
    z = sql(q, *par)
    return z[0][0] if z else None


def werte(cookie, seite, bereich):
    """Kennungen, die die Seite wirklich zum Auswählen anbietet."""
    _, t, _ = lt.ruf(seite, cookie=cookie)
    return [html.unescape(x)[len(bereich) + 1:] for x in re.findall(r'data-sammel="(' + bereich + r':[^"]*)"', t)]


def sammel(cookie, bereich, aktion, ids, zurueck="/admin", **eingaben):
    if cookie not in MERKMALE:
        MERKMALE[cookie] = next(filter(None, (lt.merkmal(lt.ruf(x, cookie=cookie)[1]) for x in ("/admin/categories", "/admin/benachrichtigungen", "/admin/kundenbestellungen", "/admin/orders", "/admin/konto"))))
    felder = {"bereich": bereich, "aktion": aktion, "id": ids, "zurueck": zurueck, "op_merkmal": MERKMALE[cookie], **eingaben}
    st, text, kopf = lt.ruf(sb.PFAD, urllib.parse.urlencode(felder, doseq=True).encode(), cookie=cookie)
    ort = kopf.get("Location", "")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(ort).query)
    GEPRUEFT.add((bereich, aktion))
    return {"status": st, "ziel": urllib.parse.urlsplit(ort).path, "query": q, "msg": q.get("msg", [""])[0], "error": q.get("error", [""])[0], "text": text}


def auftrag(nr, unternehmen=1, standort="Schwarzenbek", **mehr):
    bid = ins("kb_bestellungen", fremd_id="S" + nr, bestellnummer=nr, eingegangen_am=HEUTE, kunde_name="Kunde " + nr, abholdatum=mehr.pop("abholdatum", HEUTE), abholzeit="12:00",
              unternehmen_id=unternehmen, status="offen", standort=standort, summe=20.0, **mehr)
    ins("kb_posten", bestellung_id=bid, unternehmen_id=unternehmen, produkt="Eistorte 20 cm", menge=1, einzelpreis=20, gesamtpreis=20)
    return bid


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    os.environ["LASTTEST_SERVERLOG"] = DATEN + "/server.log"      # sonst läuft die Röhre voll und das Programm bleibt stehen
    pr = lt.starten(HIER, DATEN, {"COCKPIT_API_TOKEN": "apitoken-test", "SUCHE_INTERVALL": "600", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""})
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.seed()
        for o in ("schwarzenbek", "buechen"):
            if not sql("SELECT 1 FROM unternehmen_standorte WHERE unternehmen_id=1 AND standort_id=?", o):
                sql_w("INSERT INTO unternehmen_standorte (unternehmen_id, standort_id) VALUES (1, ?)", o)

        # ================================================= Kundenaufträge
        print("\nKundenaufträge")
        a = [auftrag(f"SA-{i}") for i in range(1, 9)]
        fremd = auftrag("SA-FREMD", unternehmen=2)
        seite = "/admin/kundenbestellungen?sicht=alle&quelle=alle&suche=SA-"
        da = werte(chef, seite, "auftraege")
        melde("A1", "Auftragsliste: jeder Auftrag ist auswählbar, fremdes Unternehmen erscheint nicht", set(map(str, a)) <= set(da) and str(fremd) not in da, da)
        melde("A2", "Auch Kalender und Tabelle „Alle Aufträge“ bieten die Auswahl", werte(chef, "/admin/kundenbestellungen/kalender", "auftraege") and werte(chef, "/admin/auftraege", "auftraege"))
        r = sammel(chef, "auftraege", "erledigt", a[:3], zurueck=seite + "&msg=alt&error=alt")
        melde("A3", "Drei Aufträge auf einmal erledigt, genaue Meldung", [eins("SELECT status FROM kb_bestellungen WHERE id=?", i) for i in a[:4]] == ["erledigt"] * 3 + ["offen"]
              and r["msg"] == "3 Aufträge als erledigt abgehakt." and not r["error"], r["query"])
        melde("A4", "Danach zurück auf dieselbe Liste mit denselben Filtern, alte Meldung entfernt", r["ziel"] == "/admin/kundenbestellungen" and r["query"].get("suche") == ["SA-"] and r["query"]["msg"] != ["alt"], r)
        r = sammel(chef, "auftraege", "offen", [a[0], a[0], a[0]])
        melde("A5", "Wieder öffnen; derselbe Eintrag dreimal zählt einmal", eins("SELECT status FROM kb_bestellungen WHERE id=?", a[0]) == "offen" and r["msg"].startswith("1 Auftrag "), r)
        orte = [o for o in re.findall(r'<option value="([^"]+)">', lt.ruf(seite, cookie=chef)[1]) if o == "Filiale 2"]
        r = sammel(chef, "auftraege", "standort", a[:2], standort="Filiale 2")
        melde("A6", "Abholort für mehrere Aufträge geändert", orte and [eins("SELECT standort FROM kb_bestellungen WHERE id=?", i) for i in a[:2]] == ["Filiale 2"] * 2, r)
        r = sammel(chef, "auftraege", "standort", a[:2], standort="Mond")
        melde("A7", "Unbekannter Abholort wird abgelehnt, nichts geändert", "Unbekannte Auswahl" in r["error"] and eins("SELECT standort FROM kb_bestellungen WHERE id=?", a[0]) == "Filiale 2", r)
        r = sammel(chef, "auftraege", "blatt", a[:2])
        melde("A8", "Produktionsaufträge als PDF für mehrere Aufträge", eins("SELECT COUNT(*) FROM kb_dokumente WHERE bestellung_id IN (?,?)", *a[:2]) == 2 and not r["error"], r)
        sql_w("UPDATE kb_bestellungen SET rechnung_noetig=1 WHERE id=?", a[3])
        r = sammel(chef, "auftraege", "rechnung", [a[3]])
        melde("A9", "Rechnung als erstellt vermerkt", eins("SELECT rechnung_erledigt_am FROM kb_bestellungen WHERE id=?", a[3]), r)
        r = sammel(chef, "auftraege", "stornieren", a[4:6], grund="Testgrund")
        melde("A10", "Zwei Aufträge storniert, Grund steht im Verlauf", eins("SELECT COUNT(*) FROM kb_bestellungen WHERE storniert=1 AND id IN (?,?)", *a[4:6]) == 2
              and "Testgrund" in lt.ruf(f"/admin/kundenbestellung?id={a[4]}", cookie=chef)[1], r)
        r = sammel(chef, "auftraege", "stornieren", a[4:7])
        melde("A11", "Teilweise nicht möglich: der offene wird storniert, die anderen genannt mit Grund und Nummer", eins("SELECT storniert FROM kb_bestellungen WHERE id=?", a[6]) == 1
              and "1 Auftrag storniert" in r["msg"] and "2 Aufträge nicht geändert" in r["error"] and "SA-5" in r["error"] and "Schon storniert" in r["error"], r)
        r = sammel(chef, "auftraege", "wiederherstellen", a[4:7])
        melde("A12", "Stornierungen gemeinsam zurückgenommen", eins("SELECT COUNT(*) FROM kb_bestellungen WHERE storniert=1") == 0, r)
        r = sammel(chef, "auftraege", "loeschen", a[6:8])
        melde("A13", "Löschen ohne gesetzten Haken: nichts gelöscht", eins("SELECT COUNT(*) FROM kb_bestellungen WHERE id IN (?,?)", *a[6:8]) == 2 and "Es wurde nichts geändert" in r["error"], r)
        r = sammel(chef, "auftraege", "loeschen", a[6:8] + [fremd], sicher="ja")
        melde("A14", "Löschen entfernt genau die ausgewählten; sie sind gegen Wiederkehr aus WordPress vorgemerkt", eins("SELECT COUNT(*) FROM kb_bestellungen WHERE id IN (?,?)", *a[6:8]) == 0
              and eins("SELECT COUNT(*) FROM kb_geloescht WHERE bestellnummer IN ('SA-7','SA-8')") == 2, r)
        melde("A15", "Auftrag des anderen Unternehmens bleibt, auch wenn seine Nummer mitgeschickt wird", eins("SELECT status FROM kb_bestellungen WHERE id=?", fremd) == "offen" and "1 Auftrag nicht geändert" in r["error"], r)
        for ak, extra in (("erledigt", {}), ("stornieren", {}), ("standort", {"standort": "Filiale 2"}), ("blatt", {}), ("rechnung", {})):
            r = sammel(chef, "auftraege", ak, [fremd], **extra)
        z = dict(sql("SELECT status, storniert, standort FROM kb_bestellungen WHERE id=?", fremd)[0])
        melde("A16", "Keine andere Sammelaktion erreicht das andere Unternehmen", z == {"status": "offen", "storniert": 0, "standort": "Schwarzenbek"} and not r["msg"], (z, r))

        # ================================================= Produktion
        print("\nProduktion")
        pa = [ins("prod_aufgaben", bestellung_id=0, schluessel=f"s{i}", art="torte", typ="herstellung", faellig="2027-03-0%d" % (i + 1), auto_faellig="2027-03-0%d" % (i + 1), erstellt_am=HEUTE,
                  unternehmen_id=1, status="offen", standort="Schwarzenbek", details="{}") for i in range(4)]
        pf = ins("prod_aufgaben", bestellung_id=0, schluessel="sf", art="torte", typ="herstellung", faellig="2027-03-01", auto_faellig="2027-03-01", erstellt_am=HEUTE, unternehmen_id=2, status="offen")
        da = werte(chef, "/admin/produktion?ansicht=liste", "produktion")
        melde("P1", "Produktionsliste bietet die Aufgaben zum Auswählen an", set(map(str, pa)) <= set(da) and str(pf) not in da, da)
        st = lambda: [eins("SELECT status FROM prod_aufgaben WHERE id=?", i) for i in pa]  # noqa: E731
        sammel(chef, "produktion", "in_arbeit", pa[:2])
        melde("P2", "In Arbeit", st() == ["in_arbeit", "in_arbeit", "offen", "offen"], st())
        r = sammel(chef, "produktion", "fertig", pa[:2] + [pf])
        melde("P3", "Fertig, fremdes Unternehmen unberührt", st()[:2] == ["fertig"] * 2 and eins("SELECT status FROM prod_aufgaben WHERE id=?", pf) == "offen", r)
        r = sammel(chef, "produktion", "verschieben", pa, datum="2027-04-01", grund="Test")
        fae = [eins("SELECT faellig FROM prod_aufgaben WHERE id=?", i) for i in pa]
        melde("P4", "Verschieben: offene Aufgaben wandern, fertige bleiben (gleiche Regel wie einzeln)", fae[2:] == ["2027-04-01"] * 2 and fae[0] == "2027-03-01" and "2 Aufgaben verschoben" in r["msg"] and "2 Aufgaben nicht" in r["error"], (fae, r))
        r = sammel(chef, "produktion", "verschieben", pa)
        melde("P5", "Verschieben ohne Tag wird abgelehnt", "Neuer Tag" in r["error"] and not r["msg"], r)
        sammel(chef, "produktion", "offen", pa[:2])
        r = sammel(chef, "produktion", "automatisch", pa[2:])
        melde("P6", "Wieder öffnen und Verschiebung zurücknehmen", st()[:2] == ["offen"] * 2 and (r["msg"] or r["error"]), r)
        sammel(chef, "produktion", "stornieren", pa[3:])
        melde("P7", "Stornieren", st()[3] == "storniert")
        ex = [ins("shop_produktionsausnahmen", unternehmen_id=1, datum=f"2027-05-0{i}", typ="frei", grund="x") for i in (1, 2, 3)]
        da = werte(chef, "/admin/produktion/regeln", "ausnahmen")
        r = sammel(chef, "ausnahmen", "loeschen", da[:2])
        melde("P8", "Produktionsfreie Tage gemeinsam entfernt", len(da) >= 3 and eins("SELECT COUNT(*) FROM shop_produktionsausnahmen WHERE id IN (?,?,?)", *ex) == 1, (da, r))

        ue = [auftrag(f"SU-{i}", abholdatum="2027-09-1%d" % i) for i in (1, 2)]
        for i in ue:
            sql_w("DELETE FROM prod_aufgaben WHERE bestellung_id=?", i)
        un = auftrag("SU-9", abholdatum="2027-09-19")
        sql_w("UPDATE kb_posten SET produkt='Etwas Besonderes' WHERE bestellung_id=?", un)
        ein = json.load(open(DATEN + "/settings.json", encoding="utf-8"))
        ein["locations"][2]["name"] = "Produktion"
        json.dump(ein, open(DATEN + "/settings.json", "w", encoding="utf-8"), ensure_ascii=False)
        for n in ("Eins", "Zwei"):
            rq = urllib.request.Request(lt.BASIS + "/api/production-job", headers={"X-API-Key": "apitoken-test", "Content-Type": "application/json"}, data=json.dumps(
                {"section": "eistorten", "customer_name": "Altkunde " + n, "order_text": "Torte", "due_date": "2027-09-20", "note": n, "location": "produktion"}).encode())
            lt.OEFFNER.open(rq, timeout=20).read()
        dau, dal, dar = (werte(chef, "/admin/produktion/uebernahme", b) for b in ("uebernahme", "altplan", "produktarten"))
        r1, r2, r3 = sammel(chef, "uebernahme", "uebernehmen", ue), sammel(chef, "altplan", "uebernehmen", dal), sammel(chef, "produktarten", "zuordnen", dar, art="tonne")
        melde("P9", "Übernahme: Aufträge, alter Plan und Produktarten gemeinsam", set(map(str, ue)) <= set(dau) and eins("SELECT COUNT(DISTINCT bestellung_id) FROM prod_aufgaben WHERE bestellung_id IN (?,?)", *ue) == 2
              and len(dal) == 2 and eins("SELECT COUNT(*) FROM prod_aufgaben WHERE schluessel LIKE 'alt:%'") == 2 and eins("SELECT produktart FROM kb_posten WHERE bestellung_id=?", un) == "tonne", (dau, dal, dar, r1, r2, r3))
        for i in (1, 2):
            rb = auftrag(f"SG-{i}", abholdatum="2026-12-26", rueckgabe=HEUTE + " 11:00")
            sql_w("UPDATE kb_posten SET produkt='Eisvitrine 4', produktart='vitrine' WHERE bestellung_id=?", rb)
        da = werte(chef, "/admin/produktion/rueckgaben", "rueckgaben")
        r1 = sammel(chef, "rueckgaben", "zurueck", da, notiz="ok")
        n1 = eins("SELECT COUNT(*) FROM prod_rueckgaben WHERE storniert_am IS NULL")
        r2 = sammel(chef, "rueckgaben", "ruecknahme", da)
        melde("P10", "Mietrückgaben gemeinsam erfasst und zurückgenommen (Erfassung bleibt nachvollziehbar)", len(da) == 2 and n1 == 2 and eins("SELECT COUNT(*) FROM prod_rueckgaben WHERE storniert_am IS NOT NULL") == 2, (da, n1, r1, r2))

        # ================================================= Onlineshop
        print("\nOnlineshop")
        sp = [ins("shop_produkte", unternehmen_id=1, slug=f"torte-{i}", name=f"Torte {i}", art="torte", preis_cent=2500, sichtbar=0, beschreibung="bleibt") for i in range(4)]
        sf = ins("shop_produkte", unternehmen_id=2, slug="fremd", name="Fremdprodukt", art="torte", preis_cent=1, sichtbar=0)
        da = werte(chef, "/admin/shop", "shop_produkte")
        r = sammel(chef, "shop_produkte", "zeigen", sp[:3] + [sf])
        si = [eins("SELECT sichtbar FROM shop_produkte WHERE id=?", i) for i in sp + [sf]]
        melde("O1", "Shop-Produkte gemeinsam eingeschaltet, sonst unverändert, fremdes Unternehmen unberührt", set(map(str, sp)) <= set(da) and si == [1, 1, 1, 0, 0]
              and eins("SELECT beschreibung FROM shop_produkte WHERE id=?", sp[0]) == "bleibt" and "Diesen Eintrag gibt es nicht" in r["error"], (si, r))
        sammel(chef, "shop_produkte", "verstecken", sp[:1])
        melde("O2", "Verstecken", eins("SELECT sichtbar FROM shop_produkte WHERE id=?", sp[0]) == 0)
        ra = [ins("shop_rabatte", unternehmen_id=1, produkt_id=x, ab_menge=3, prozent=10, bezeichnung="R") for x in (None, None, sp[3])]
        rf = ins("shop_rabatte", unternehmen_id=2, produkt_id=None, ab_menge=3, prozent=10, bezeichnung="F")
        da = werte(chef, "/admin/shop/regeln", "shop_rabatte")
        dp = werte(chef, f"/admin/shop/produkt?id={sp[3]}", "shop_rabatte")
        r = sammel(chef, "shop_rabatte", "loeschen", da + dp + [rf])
        melde("O3", "Rabatte (allgemein und am Produkt) gelöscht, fremder bleibt", set(da + dp) == set(map(str, ra)) and eins("SELECT COUNT(*) FROM shop_rabatte WHERE unternehmen_id=1") == 0
              and eins("SELECT COUNT(*) FROM shop_rabatte WHERE unternehmen_id=2") == 1 and r["error"], (da, dp, r))
        r = sammel(chef, "shop_produkte", "loeschen", sp[1:3])
        melde("O4", "Produkte gemeinsam aus dem Shop entfernt", eins("SELECT COUNT(*) FROM shop_produkte WHERE unternehmen_id=1 AND slug LIKE 'torte-%'") == 2, r)
        for i in (1, 2, 3):
            ins("shop_sperrtage", unternehmen_id=1, datum=f"2027-06-0{i}", art="", grund="g")
        da = werte(chef, "/admin/shop/regeln", "shop_sperrtage")
        sammel(chef, "shop_sperrtage", "loeschen", da[:2])
        melde("O5", "Sperrtage gemeinsam gelöscht", len(da) == 3 and eins("SELECT COUNT(*) FROM shop_sperrtage WHERE unternehmen_id=1") == 1, da)
        for z in ("10:00", "11:00"):
            ins("shop_abholzeiten", unternehmen_id=1, zeiten=z)
        da = werte(chef, "/admin/shop/regeln", "shop_abholzeiten")
        sammel(chef, "shop_abholzeiten", "loeschen", da)
        melde("O6", "Abholzeiten gemeinsam gelöscht", len(da) == 2 and eins("SELECT COUNT(*) FROM shop_abholzeiten") == 0, da)
        ge = [ins("shop_geraete", unternehmen_id=1, name=f"Vitrine {i}", groesse="4", aktiv=1) for i in (1, 2)]
        bl = ins("shop_reservierungen", unternehmen_id=1, geraet_id=ge[0], beginn="2027-07-01T12:00", ende="2027-07-02T11:00", status="blockiert", notiz="Telefon")
        rs = ins("shop_reservierungen", unternehmen_id=1, geraet_id=ge[1], beginn="2027-07-01T12:00", ende="2027-07-02T11:00", status="reserviert", notiz="")
        dg, db_ = werte(chef, "/admin/shop/geraete", "shop_geraete"), werte(chef, "/admin/shop/geraete", "shop_blockaden")
        sammel(chef, "shop_geraete", "stilllegen", dg)
        still = eins("SELECT SUM(aktiv) FROM shop_geraete")
        sammel(chef, "shop_geraete", "aktivieren", dg)
        r = sammel(chef, "shop_blockaden", "aufheben", db_ + [rs])
        melde("O7", "Mietgeräte stillgelegt und wieder aktiviert", still == 0 and eins("SELECT SUM(aktiv) FROM shop_geraete") == 2, dg)
        melde("O8", "Nur Sperren von Hand lassen sich aufheben, echte Reservierungen bleiben", db_ == [str(bl)] and eins("SELECT status FROM shop_reservierungen WHERE id=?", rs) == "reserviert"
              and eins("SELECT status FROM shop_reservierungen WHERE id=?", bl) != "blockiert", (db_, r))
        for i in (1, 2):
            ins("shop_tagesregeln", unternehmen_id=1, typ="menge", art="torte", menge=i, von=f"2027-08-0{i}", bis=f"2027-08-0{i}")
        ins("shop_tagesregeln", unternehmen_id=1, typ="schluss", art="torte", uhrzeit="12:00")
        ins("shop_rabatte", unternehmen_id=1, ab_menge=12, prozent=10, bezeichnung="Stufe", zaehlweise="gruppe", produktart="torte")
        dt, ds = werte(chef, "/admin/shop/mengen", "shop_tagesregeln"), werte(chef, "/admin/shop/mengen", "shop_rabattstufen")
        sammel(chef, "shop_tagesregeln", "loeschen", dt)
        sammel(chef, "shop_rabattstufen", "loeschen", ds)
        melde("O9", "Tagesmengen, Bestellschluss und Rabattstufen gemeinsam gelöscht", len(dt) == 3 and len(ds) == 1 and not eins("SELECT COUNT(*) FROM shop_tagesregeln") and not eins("SELECT COUNT(*) FROM shop_rabatte WHERE unternehmen_id=1"), (dt, ds))
        va = [ins("shop_aktionen", unternehmen_id=1, slug=f"a{i}", name=f"Aktion {i}", status="freigegeben", von="2027-01-01T00:00", bis="2027-02-01T00:00") for i in (1, 2)]
        da = werte(chef, "/admin/shop/aktionen", "shop_aktionen")
        sammel(chef, "shop_aktionen", "beenden", da)
        be = [z[0] for z in sql("SELECT status FROM shop_aktionen")]
        sammel(chef, "shop_aktionen", "entwurf", da)
        en = [z[0] for z in sql("SELECT status FROM shop_aktionen")]
        r = sammel(chef, "shop_aktionen", "freigeben", da)
        melde("O10", "Verkaufsaktionen beenden, Entwurf; Freigabe prüft wie einzeln und lehnt Unvollständiges ab", be == ["beendet"] * 2 and en == ["entwurf"] * 2 and len(da) == len(va) and r["error"] and not r["msg"], (be, en, r))

        # ================================================= Sortiment, Stammdaten, Kalkulation, Einkauf
        print("\nSortiment, Stammdaten, Einkauf")
        ar = [ins("products", name=f"Artikel {i}", package_size="1 kg", source="Lager", created_at=HEUTE, unternehmen_id=1, category="Allgemein", visible_to="__all__") for i in range(4)]
        af = eins("SELECT id FROM products WHERE name='Fremdartikel Nordlicht'")
        lt.ruf("/admin/categories", cookie=chef)
        T.senden(chef, "/admin/add-category", {"name": "Neue Gruppe"}, "/admin/categories")
        T.senden(chef, "/admin/add-category", {"name": "Leere Gruppe"}, "/admin/categories")
        oid = ins("orders", order_number="S-1", location="Schwarzenbek", ordered_by="Anna", pdf_filename="", created_at=HEUTE + " 08:00:00", unternehmen_id=1)
        oi = [ins("order_items", order_id=oid, unternehmen_id=1, product_id=ar[i], product_name=f"Artikel {i}", package_size="1 kg", source="Lager", quantity=2) for i in range(3)]
        da = werte(chef, "/admin/artikel?status=alle", "artikel")
        r = sammel(chef, "artikel", "gruppe", ar[:2] + [af], gruppe="Neue Gruppe")
        melde("S1", "Warengruppe für mehrere Artikel gesetzt, fremder Artikel unberührt", set(map(str, ar)) <= set(da) and [eins("SELECT category FROM products WHERE id=?", i) for i in ar[:2]] == ["Neue Gruppe"] * 2
              and "Neue Gruppe" not in str(eins("SELECT category FROM products WHERE id=?", af)), r)
        sammel(chef, "artikel", "deaktivieren", ar[1:3])
        aus = [eins("SELECT active FROM products WHERE id=?", i) for i in ar]
        sammel(chef, "artikel", "aktivieren", ar[1:3])
        melde("S2", "Artikel deaktiviert und wieder aktiviert", aus == [1, 0, 0, 1] and eins(f"SELECT SUM(active) FROM products WHERE id IN ({','.join(map(str, ar))})") == 4, aus)
        r = sammel(chef, "artikel", "loeschen", [ar[2], ar[3], af])
        melde("S3", "Löschregel bleibt: benutzter Artikel nur deaktiviert, unbenutzter gelöscht, Meldung sagt es", eins("SELECT deleted_at FROM products WHERE id=?", ar[2]) is None and eins("SELECT active FROM products WHERE id=?", ar[2]) == 0
              and eins("SELECT deleted_at FROM products WHERE id=?", ar[3]) and eins("SELECT deleted_at FROM products WHERE id=?", af) is None and "1 Artikel gelöscht" in r["msg"] and "nur deaktiviert" in r["msg"], r)
        da = werte(chef, "/admin/categories", "warengruppen")
        r = sammel(chef, "warengruppen", "loeschen", ["Leere Gruppe", "Neue Gruppe"])
        melde("S4", "Warengruppen: leere gelöscht, Gruppe mit Artikeln bleibt (dort gibt es auch kein Kästchen)", "Leere Gruppe" in da and "Neue Gruppe" not in da and "1 Warengruppe gelöscht" in r["msg"] and "1 Warengruppe nicht" in r["error"], (da, r))
        li = ins("stamm_lieferanten", name="Obsthof", schluessel="obsthof", erstellt=HEUTE, unternehmen_id=1, telefon="0123", bestellinfo="bis 10 Uhr")
        lf = eins("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=2")
        vorher = dict(sql("SELECT * FROM stamm_lieferanten WHERE id=?", li)[0])
        da = werte(chef, "/admin/lieferanten", "lieferanten")
        sammel(chef, "lieferanten", "deaktivieren", [li, lf])
        mitte = dict(sql("SELECT * FROM stamm_lieferanten WHERE id=?", li)[0])
        sammel(chef, "lieferanten", "aktivieren", [li])
        gleich = {k: v for k, v in mitte.items() if k not in ("aktiv", "geaendert")} == {k: v for k, v in vorher.items() if k not in ("aktiv", "geaendert")}
        melde("S5", "Lieferanten: nur der Stand ändert sich, alle Angaben bleiben, fremder unberührt", str(li) in da and mitte["aktiv"] == 0 and gleich and eins("SELECT aktiv FROM stamm_lieferanten WHERE id=?", li) == 1
              and eins("SELECT aktiv FROM stamm_lieferanten WHERE id=?", lf) == 1, (mitte, vorher))
        vh = [ins("stamm_vorschlaege", unternehmen_id=1, art="lieferant_aehnlich", product_id=0, bezug_id=900 + i, text=f"Ähnlich {i}", status="offen", erzeugt=HEUTE) for i in (1, 2)]
        da = werte(chef, "/admin/stammdaten/pruefliste", "hinweise")
        sammel(chef, "hinweise", "ignorieren", vh)
        melde("S6", "Prüfliste: Hinweise gemeinsam ignoriert", set(map(str, vh)) <= set(da) and eins("SELECT COUNT(*) FROM stamm_vorschlaege WHERE status='offen' AND art='lieferant_aehnlich'") == 0, da)
        ph = ins("produkt_haendler", product_id=ar[0], haendler="Obsthof", lieferant_id=li, unternehmen_id=1, inhalt_menge="13", inhalt_einheit="kg", gebinde_geprueft=0, aktiv=1)
        ins("stamm_vorschlaege", unternehmen_id=1, art="gebinde_geraten", product_id=ar[0], bezug_id=ph, text="Gebinde?", status="offen", erzeugt=HEUTE)
        da = werte(chef, "/admin/stammdaten/pruefliste", "gebinde")
        r = sammel(chef, "gebinde", "bestaetigen", da)
        melde("S7", "Prüfliste: Gebindegröße wie angezeigt bestätigt", len(da) == 1 and eins("SELECT gebinde_geprueft FROM produkt_haendler WHERE id=?", ph) == 1 and float(eins("SELECT inhalt_menge FROM produkt_haendler WHERE id=?", ph)) == 13, (da, r))
        re_ = [ins("rezepte", name=n, created_at=HEUTE, unternehmen_id=1) for n in ("Basis", "Vanille", "Alt")]
        ins("rezept_zutaten", rezept_id=re_[1], unterrezept_id=re_[0], menge=1, einheit="l", unternehmen_id=1)
        da, d2 = werte(chef, "/admin/rezepte", "rezepte"), werte(chef, "/admin/kalkulation", "rezepte")
        r = sammel(chef, "rezepte", "loeschen", [re_[0], re_[2]])
        melde("S8", "Rezepte: unbenutztes gelöscht, als Zutat benutztes bleibt mit Begründung", set(map(str, re_)) <= set(da) & set(d2) and eins("SELECT COUNT(*) FROM rezepte WHERE id=?", re_[0]) == 1
              and eins("SELECT COUNT(*) FROM rezepte WHERE id=?", re_[2]) == 0 and "Basis: Diese Sorte ist Zutat" in r["error"], r)
        da = werte(chef, "/admin/kalkulation/auswirkungen", "auswirkungen")
        r0 = sammel(chef, "auswirkungen", "uebernehmen", da)
        r = sammel(chef, "auswirkungen", "gesehen", da)
        melde("S9", "Preisauswirkungen: Übernahme ohne berechenbaren Preis abgelehnt, Kenntnisnahme gespeichert", da and r0["error"] and eins("SELECT COUNT(*) FROM kalk_auswirkungen WHERE status='offen'") == 0, (r0, r))
        da = werte(chef, "/admin/einkauf", "einkauf")
        r = sammel(chef, "einkauf", "erledigt", da)
        melde("S10", "Einkaufsliste: ausgewählte Artikel als bestellt abgehakt", len(da) >= 3 and eins(f"SELECT COUNT(*) FROM order_items WHERE completed_at IS NOT NULL AND id IN ({','.join(map(str, oi))})") == 3, (da, r))
        iv = [ins("inventuren", titel=f"Inv {i}", stichtag=HEUTE, erstellt=HEUTE, status="offen", unternehmen_id=u) for i, u in ((1, 1), (2, 1), (3, 2))]
        da = werte(chef, "/admin/inventur", "inventuren")
        sammel(chef, "inventuren", "loeschen", iv)
        melde("S11", "Inventuren: eigene gelöscht, fremde bleibt", set(map(str, iv[:2])) == set(da) and [z[0] for z in sql("SELECT titel FROM inventuren")] == ["Inv 3"], da)

        # ================================================= Tagesaufgaben, Nachrichten, Meldungen
        print("\nAufgaben, Nachrichten, Meldungen")
        orte = [l["id"] for l in json.load(open(DATEN + "/settings.json", encoding="utf-8"))["locations"]]
        for art, titel in (("tagesaufgaben", "Theke putzen"), ("tagesaufgaben", "Kasse zählen"), ("infos", "Neue Preise"), ("infos", "Urlaub")):
            T.senden(chef, "/admin/aufgaben/neu", {"art": art, "title": titel, "text": "Text bleibt", **{f"standort_{o}": "1" for o in orte}}, "/admin/aufgaben")
        def einst(feld):
            return [e for l in json.load(open(DATEN + "/settings.json", encoding="utf-8"))["locations"] for e in l.get(feld, [])]
        da = werte(chef, "/admin/aufgaben", "tagesaufgaben")
        meine = [x for x in da if "putzen" in x or "kasse" in x.lower()]
        anzahl = len(einst("cockpit_tasks"))
        sammel(chef, "tagesaufgaben", "pausieren", meine)
        aus = [e["active"] for e in einst("cockpit_tasks") if e["title"] in ("Theke putzen", "Kasse zählen")]
        sammel(chef, "tagesaufgaben", "aktivieren", meine)
        an = [e["active"] for e in einst("cockpit_tasks") if e["title"] in ("Theke putzen", "Kasse zählen")]
        melde("T1", "Tagesaufgaben überall pausiert und wieder aktiviert, keine verschwindet", len(meine) == 2 and aus and not any(aus) and all(an) and len(einst("cockpit_tasks")) == anzahl, (da, aus, an))
        vorher_t, weg = einst("cockpit_tasks"), "Theke putzen" if "putzen" in meine[0] else "Kasse zählen"
        sammel(chef, "tagesaufgaben", "loeschen", meine[:1])
        melde("T2", "Eine Tagesaufgabe überall gelöscht, die übrigen bleiben", anzahl - len(einst("cockpit_tasks")) == sum(1 for e in vorher_t if e["title"] == weg) > 0, len(einst("cockpit_tasks")))
        da = werte(chef, "/admin/aufgaben?art=infos", "cockpit")
        sammel(chef, "cockpit", "ausblenden", da[:2])
        infos = einst("cockpit_infos")
        sammel(chef, "cockpit", "zeigen", da[:1])
        melde("T3", "Infos ausgeblendet und wieder angezeigt, Text bleibt", sum(1 for e in infos if not e["active"]) == 2 and all(e["text"] == "Text bleibt" for e in infos if e["title"] in ("Neue Preise", "Urlaub"))
              and sum(1 for e in einst("cockpit_infos") if not e["active"]) == 1, da)
        r = sammel(chef, "cockpit", "loeschen", da[:2] + ["infos|gibtesnicht|x", "kaputt"])
        melde("T4", "Infos gelöscht; unbekannte und kaputte Kennungen werden gemeldet statt etwas zu ändern", len(infos) - len(einst("cockpit_infos")) == 2 and "2 Einträge nicht" in r["error"], r)
        for p, o in (("Anna", "schwarzenbek"), ("Ben", "schwarzenbek"), ("Cora", "buechen")):
            ins("cockpit_messages", location_id=o, location_name=o, recipient_name=p, sender_role="location", sender_name=p, message="Hallo", created_at="29.12.2026 10:00", unternehmen_id=1)
        lt.ruf("/admin/messages?location=buechen&recipient=Cora", cookie=chef)
        da = werte(chef, "/admin/messages?location=buechen&recipient=Cora", "nachrichten")
        r = sammel(chef, "nachrichten", "gelesen", da)
        melde("T5", "Nachrichten gemeinsam als gelesen markiert, nichts gelöscht", len(da) == 2 and eins("SELECT COUNT(*) FROM cockpit_messages WHERE read_by_admin_at IS NULL") == 0 and eins("SELECT COUNT(*) FROM cockpit_messages") == 3, (da, r))
        T.abgleichen(chef)
        T.warte(lambda: eins("SELECT COUNT(*) FROM bn_ereignisse") > 3, 30)
        da = werte(chef, "/admin/benachrichtigungen?filter=alle", "meldungen")
        r1 = sammel(chef, "meldungen", "gelesen", da[:3])
        _, t1, _ = lt.ruf("/admin/benachrichtigungen?filter=alle", cookie=chef)
        r2 = sammel(chef, "meldungen", "ungelesen", da[:3])
        _, t2, _ = lt.ruf("/admin/benachrichtigungen?filter=alle", cookie=chef)
        melde("T6", "Meldungen gemeinsam gelesen und ungelesen", len(da) >= 3 and t1.count("class='bn-gelesen'") - t2.count("class='bn-gelesen'") == 3, (len(da), r1, r2))

        # ================================================= Personal, Geräte, Sitzungen
        print("\nPersonal, Geräte, Sitzungen")
        zeiten = []
        for i in range(3):
            zeiten.append(ins("time_entries", location_id="schwarzenbek", location_name="Schwarzenbek", employee_name=f"Person {i}", work_location="schwarzenbek", work_date="2026-12-2%d" % i, start_time="08:00", end_time="12:00",
                              duration_minutes=240, netto_min=240, created_at=HEUTE, unternehmen_id=1, mitarbeiter_id="m_anna", freigabe="offen", schicht_status="abgeschlossen",
                              beginn_utc=f"2026-12-2{i}T07:00:00+00:00", ende_utc=f"2026-12-2{i}T11:00:00+00:00"))
        da = {x.split("|")[0]: x for x in werte(chef, "/admin/personal/freigaben", "arbeitszeiten")}
        paare = [da.get(str(z), "") for z in zeiten]
        r = sammel(chef, "arbeitszeiten", "bestaetigen", paare[:2], trotz="ja")
        melde("M1", "Arbeitszeiten gemeinsam bestätigt", all(paare) and [eins("SELECT freigabe FROM time_entries WHERE id=?", z) for z in zeiten] == ["bestaetigt", "bestaetigt", "offen"], (paare, r))
        r = sammel(chef, "arbeitszeiten", "stornieren", [paare[2].split("|")[0] + "|999"], grund="Test")
        melde("M2", "Inzwischen geänderte Arbeitszeit (alter Stand) wird nicht überschrieben", r["error"] and eins("SELECT freigabe FROM time_entries WHERE id=?", zeiten[2]) == "offen", r)
        r = sammel(chef, "arbeitszeiten", "stornieren", paare[2:], grund="Test")
        melde("M3", "Arbeitszeit mit Begründung storniert (nicht gelöscht)", eins("SELECT COUNT(*) FROM time_entries WHERE id=?", zeiten[2]) == 1 and eins("SELECT freigabe FROM time_entries WHERE id=?", zeiten[2]) != "offen", r)
        ab = [ins("pers_abwesenheit", unternehmen_id=1, mitarbeiter_id="m_anna", art="unbezahlt", von=f"2026-11-0{i}", bis=f"2026-11-0{i}", status="beantragt") for i in (2, 3, 4)]
        da = werte(chef, "/admin/personal/urlaub?jahr=2026", "abwesenheiten")
        r = sammel(chef, "abwesenheiten", "genehmigen", ab[:2])
        r2 = sammel(chef, "abwesenheiten", "ablehnen", ab[2:])
        r3 = sammel(chef, "abwesenheiten", "zuruecknehmen", ab[:1], grund="doch nicht")
        melde("M4", "Abwesenheiten genehmigt, abgelehnt und mit Begründung zurückgenommen", set(map(str, ab)) <= set(da) and [eins("SELECT status FROM pers_abwesenheit WHERE id=?", i) for i in ab] == ["storniert", "genehmigt", "abgelehnt"], (da, r, r2, r3))
        T.senden(chef, "/admin/personal/aktion/person-neu", {"vorname": "Doris", "nachname": "Probe"}, "/admin/personal")
        T.senden(chef, "/admin/personal/aktion/person-neu", {"vorname": "Emil", "nachname": "Probe"}, "/admin/personal")
        da = [x for x in werte(chef, "/admin/personal", "mitarbeiter")]
        def aktive():
            return sum(1 for e in json.load(open(DATEN + "/settings.json", encoding="utf-8")).get("time_employees", []) if e.get("active"))
        n0 = aktive()
        r = sammel(chef, "mitarbeiter", "deaktivieren", da[:2])
        n1 = aktive()
        sammel(chef, "mitarbeiter", "aktivieren", da[:2])
        melde("M5", "Mitarbeiter gemeinsam deaktiviert und wieder aktiviert, niemand gelöscht", len(da) >= 2 and n0 - n1 == 2 and aktive() == n0, (da, n0, n1, r))
        gk = [f"g{i}" for i in (1, 2)]
        for g in gk:
            ins("sich_geraete", id=g, name="Tablet " + g, art="standort", standort="buechen", erstellt=HEUTE)
        da = werte(chef, "/admin/geraete", "geraete")
        sammel(chef, "geraete", "sperren", gk)
        zu = eins("SELECT COUNT(*) FROM sich_geraete WHERE gesperrt=1 AND id IN ('g1','g2')")
        sammel(chef, "geraete", "freigeben", gk)
        melde("M6", "Geräte gemeinsam gesperrt und freigegeben", set(gk) <= set(da) and zu == 2 and eins("SELECT COUNT(*) FROM sich_geraete WHERE gesperrt=1 AND id IN ('g1','g2')") == 0, da)
        zweite, _ = T.anmelden("chef@example.invalid")
        da = werte(chef, "/admin/sitzungen", "sitzungen")
        sammel(chef, "sitzungen", "beenden", da)
        melde("M7", "Andere Sitzungen beendet, die eigene ist nicht auswählbar und bleibt", da and lt.ruf("/admin/orders", cookie=zweite)[2].get("Location") == "/admin/login" or "/admin/login" in lt.ruf("/admin/orders", cookie=zweite)[1], da)
        melde("M7b", "Eigene Anmeldung besteht weiter", "Bestellungen" in lt.ruf("/admin/orders", cookie=chef)[1])

        # ================================================= Rechte und falsche Eingaben
        print("\nRechte und falsche Eingaben")
        T.konto("leer@example.invalid", "standortleitung", entzug=[r_ for b in ("kundenauftraege.verwalten", "bestellungen.verwalten", "produktion.verwalten", "sortiment.verwalten", "personal.zeiten") for r_ in (b,)])
        leer, _ = T.anmelden("leer@example.invalid")
        x = [auftrag(f"SR-{i}") for i in (1, 2)]
        def alles():
            out = {}
            for tab in ("kb_bestellungen", "prod_aufgaben", "products", "shop_produkte", "time_entries", "stamm_lieferanten", "rezepte", "inventuren", "sich_geraete", "pers_abwesenheit", "order_items"):
                out[tab] = [tuple(z) for z in sql(f"SELECT * FROM {tab} ORDER BY 1")]
            return out
        vorher = alles()
        proben = {"auftraege": x, "produktion": pa, "artikel": ar[:1], "shop_produkte": sp[:1], "arbeitszeiten": paare[1:2], "lieferanten": [li], "rezepte": re_[:1], "geraete": gk, "abwesenheiten": ab[1:2], "mitarbeiter": ["m_anna"]}
        extra = {"standort": "Filiale 2", "sicher": "ja", "grund": "x", "datum": "2027-09-09", "gruppe": "Neue Gruppe", "trotz": "ja"}
        abgelehnt = [(b, k) for b, ids in proben.items() for k in sb.BEREICHE[b]["aktionen"] if "Berechtigung" not in sammel(leer, b, k, ids, **extra)["error"]]
        melde("R1", "Konto ohne die nötigen Rechte: jede Sammelaktion wird abgelehnt und nichts geändert", not abgelehnt and alles() == vorher, abgelehnt)
        melde("R2", "Ohne Recht erscheint auch keine Leiste", 'data-sammel-bereich' not in lt.ruf("/admin/kundenbestellungen", cookie=leer)[1])
        st, t, kopf = lt.ruf(sb.PFAD, {"bereich": "auftraege", "aktion": "loeschen", "id": str(x[0]), "sicher": "ja"}, cookie=chef)
        melde("R3", "Ohne Sicherheitsmerkmal der Seite wird nichts ausgeführt", st == 403 and alles() == vorher, st)
        st, t, kopf = lt.ruf("/login")
        st, t, kopf = lt.ruf(sb.PFAD, {"bereich": "auftraege", "aktion": "loeschen", "id": str(x[0]), "sicher": "ja", "op_merkmal": lt.merkmal(t)})
        melde("R4", "Ohne Anmeldung wird nichts ausgeführt", alles() == vorher, (st, kopf.get("Location")))
        r = [sammel(chef, "auftraege", "explodieren", x), sammel(chef, "/admin/backup", "x", x), sammel(chef, "auftraege", "erledigt", []), sammel(chef, "auftraege", "erledigt", ["1 OR 1=1", "'; DROP TABLE x"]),
             sammel(chef, "auftraege", "erledigt", list(range(100000, 100000 + sb.HOECHSTENS + 1)))]
        for b in (("auftraege", "explodieren"), ("/admin/backup", "x")):
            GEPRUEFT.discard(b)
        melde("R5", "Unbekannte Aktion, leere Auswahl, unsinnige Kennungen und zu viele Einträge: klare Meldung, nichts geändert", all(q["error"] and not q["msg"] for q in r) and alles() == vorher, [q["error"][:80] for q in r])
        ziele = [sammel(chef, "auftraege", "offen", x[:1], zurueck=z)["ziel"] for z in ("https://boese.invalid/admin", "//boese.invalid", "/admin\\@boese.invalid", "/login", "/admin/../login", "/admin/x\r\nSet-Cookie:a=b")]
        melde("R6", "Rücksprung führt nur auf Verwaltungsseiten", set(ziele) == {"/admin"}, ziele)
        T.konto("sl@example.invalid", "standortleitung", zusatz=["kundenauftraege.verwalten", "produktion.verwalten"])
        sid = eins("SELECT id FROM sich_benutzer WHERE email='sl@example.invalid'")
        T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": sid, "unternehmen_id": 1, "standort_schwarzenbek": "1"}, "/admin/benutzer")
        sl, _ = T.anmelden("sl@example.invalid")
        eigen, anders = auftrag("SL-1", standort="schwarzenbek"), auftrag("SL-2", standort="buechen")
        da = werte(sl, "/admin/kundenbestellungen?sicht=alle&suche=SL-", "auftraege")
        r = sammel(sl, "auftraege", "loeschen", [eigen, anders], sicher="ja")
        melde("R7", "Eingeschränktes Konto: eigener Standort wird bearbeitet, fremder bleibt", da == [str(eigen)] and not eins("SELECT 1 FROM kb_bestellungen WHERE id=?", eigen) and eins("SELECT 1 FROM kb_bestellungen WHERE id=?", anders) == 1
              and "1 Auftrag nicht" in r["error"], (da, r))
        e2 = auftrag("SL-3", standort="schwarzenbek")
        r = sammel(sl, "auftraege", "standort", [e2], standort="Filiale 2")
        melde("R8", "Eingeschränktes Konto kann Aufträge nicht an einen fremden Standort verschieben", eins("SELECT standort FROM kb_bestellungen WHERE id=?", e2) == "schwarzenbek", r)
        melde("R9", "Jede Sammelbearbeitung steht im Änderungsprotokoll", eins("SELECT COUNT(*) FROM sich_protokoll WHERE quelle='Sammelbearbeitung'") > 40)
        viele = [auftrag(f"SV-{i}") for i in range(200)]
        t0 = time.time()
        r = sammel(chef, "auftraege", "erledigt", viele)
        dauer = time.time() - t0
        melde("R10", f"200 Aufträge auf einmal erledigt in {dauer:.1f} s", "200 Aufträge" in r["msg"] and dauer < 15, (r, dauer))
        t0 = time.time()
        r = sammel(chef, "auftraege", "stornieren", viele)
        dauer = time.time() - t0
        melde("R11", f"200 Aufträge auf einmal storniert in {dauer:.1f} s", "200 Aufträge" in r["msg"] and dauer < 60, (r, dauer))
        offen = {(b, k) for b, v in sb.BEREICHE.items() for k in v["aktionen"]} - GEPRUEFT
        print("Hier nicht ausgeführt:", ", ".join(f"{b}/{k}" for b, k in sorted(offen)) or "nichts")

        browser(chef)
        print(f"\nErgebnis: {sum(T.ERG)}/{len(T.ERG)} bestanden")
        return 0 if all(T.ERG) else 1
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)


def browser(chef):
    print("\nBedienung im Browser")
    from playwright.sync_api import sync_playwright
    sql_w("DELETE FROM kb_bestellungen WHERE bestellnummer LIKE 'SV-%'")
    for i, (n, u) in enumerate((("Familie Müller", "10:00"), ("Frau Schneider", "12:30"), ("Herr Weber", "15:00"), ("Café Seeblick", "16:00"))):
        sql_w("UPDATE kb_bestellungen SET kunde_name=?, abholzeit=? WHERE id=?", n, u, auftrag(f"BR-{i}"))
    T.senden(chef, "/admin/aufgaben/neu", {"art": "infos", "title": "Neue Info", "text": "x", "standort_filiale1": "1"}, "/admin/aufgaben")
    liste = "/admin/kundenbestellungen?sicht=alle&suche=BR-"
    with sync_playwright() as p:
        b = p.chromium.launch()

        def ctx(breite, hoehe):
            c = b.new_context(viewport={"width": breite, "height": hoehe}, is_mobile=breite < 600, has_touch=breite < 600)
            c.add_cookies([{"name": "admin", "value": chef.split("=", 1)[1], "url": lt.BASIS}])
            return c

        def foto(s, name):
            if FOTOS:
                os.makedirs(FOTOS, exist_ok=True)
                s.screenshot(path=os.path.join(FOTOS, name))

        fehler = []
        for breite, hoehe, name in ((1360, 860, "computer"), (390, 844, "handy")):
            s = ctx(breite, hoehe).new_page()
            s.on("pageerror", lambda e: fehler.append(str(e)[:150]))
            s.goto(lt.BASIS + liste, wait_until="load")
            k = s.locator(".op-sammel-wahl input")
            leiste = s.locator(".op-sammel-leiste")
            melde("B1", f"{name}: Kästchen an jedem Auftrag, Leiste noch verborgen", k.count() == 4 and not leiste.is_visible(), k.count())
            k.nth(0).check()
            k.nth(1).check()
            s.mouse.move(2, 2)
            s.wait_for_timeout(400)
            foto(s, f"auftraege_{name}.png")
            melde("B2", f"{name}: Leiste zeigt die Anzahl", "2 Aufträge ausgewählt" in leiste.inner_text(), leiste.inner_text())
            q = leiste.bounding_box()
            ueber = s.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            frei = s.evaluate("(() => { const l = document.querySelector('.op-sammel-leiste'); return [...l.querySelectorAll('button')].every(k => { const r = k.getBoundingClientRect(); const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return k.contains(e); }); })()")
            melde("B3", f"{name}: Leiste passt auf den Bildschirm, wird von nichts verdeckt, nichts ragt seitlich heraus", q["x"] >= 0 and q["x"] + q["width"] <= breite + 1 and ueber <= 1 and frei, (q, ueber, frei))
            leiste.locator("[data-sammel-mehr]").click()
            dialog = s.locator(".op-sammel-dialog[open]")
            melde("B4", f"{name}: Fenster mit weiteren Aktionen", dialog.is_visible() and all(x in dialog.inner_text().lower() for x in ("2 aufträge bearbeiten", "stornieren", "endgültig löschen")), dialog.inner_text())
            foto(s, f"auftraege_aktionen_{name}.png")
            dialog.locator("[data-sammel-zu]").click()
            s.locator("[data-sammel-auf]").click()
            melde("B5", f"{name}: Aufheben leert die Auswahl", not leiste.is_visible() and s.locator(".op-sammel-wahl input:checked").count() == 0)
            s.locator(".op-sammel-alle input").check()
            melde("B6", f"{name}: Alle auswählen", "4 Aufträge ausgewählt" in leiste.inner_text())
            if name == "computer":
                k.nth(3).uncheck()
                leiste.get_by_role("button", name="Als erledigt abhaken").click()
                s.wait_for_url("**msg=**")
                melde("B7", "Klick erledigt drei Aufträge, Meldung sichtbar, Filter bleibt", "3 Aufträge als erledigt abgehakt." in s.locator("main").inner_text() and "BR-" in s.url
                      and eins("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer LIKE 'BR-%' AND status='erledigt'") == 3, s.url)
            else:
                s.on("dialog", lambda d: d.dismiss())
                leiste.locator("[data-sammel-mehr]").click()
                s.locator(".op-sammel-dialog form", has=s.locator("input[value=stornieren]")).locator("button").click()
                s.wait_for_timeout(400)
                melde("B8", "Rückfrage mit „Abbrechen“ ändert nichts", eins("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer LIKE 'BR-%' AND storniert=1") == 0)

            s2 = ctx(breite, hoehe).new_page()
            s2.on("pageerror", lambda e: fehler.append(str(e)[:150]))
            schlecht = []
            for adresse, bereich, bild in (("/admin/produktion?ansicht=liste", "produktion", "produktion"), ("/admin/shop", "shop_produkte", "shop"), ("/admin/artikel?status=alle", "artikel", "artikel"), ("/admin/lieferanten", "lieferanten", ""),
                                           ("/admin/rezepte", "rezepte", ""), ("/admin/aufgaben", "tagesaufgaben", ""), ("/admin/aufgaben?art=infos", "cockpit", ""), ("/admin/benachrichtigungen?filter=alle", "meldungen", ""),
                                           ("/admin/personal", "mitarbeiter", ""), ("/admin/personal/urlaub?jahr=2026", "abwesenheiten", ""), ("/admin/geraete", "geraete", ""), ("/admin/shop/geraete", "shop_geraete", ""),
                                           ("/admin/shop/regeln", "shop_sperrtage", ""), ("/admin/auftraege", "auftraege", ""), ("/admin/produktion/regeln", "ausnahmen", "")):
                s2.goto(lt.BASIS + adresse, wait_until="load")
                n = s2.locator(f'[data-sammel^="{bereich}:"]').count()
                box = s2.locator(".op-sammel-wahl input")
                huelle = s2.locator(f'[data-sammel-bereich="{bereich}"]')
                if not n or box.count() < n:
                    schlecht.append((adresse, "Kästchen", n, box.count()))
                    continue
                box.first.check()
                spalten = s2.evaluate("[...document.querySelectorAll('table')].every(t => { const z = [...t.rows].filter(r => r.closest('table') === t).map(r => [...r.cells].reduce((a, c) => a + c.colSpan, 0)); return new Set(z).size <= 1; })")
                ueber = s2.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                if not huelle.locator(".op-sammel-leiste").is_visible() or not spalten or ueber > 1:
                    schlecht.append((adresse, huelle.locator(".op-sammel-leiste").is_visible(), spalten, ueber))
                if bild:
                    s2.wait_for_timeout(400)
                    foto(s2, f"{bild}_{name}.png")
            melde("B9", f"{name}: 15 weitere Seiten zeigen Kästchen, Leiste und unverschobene Spalten", not schlecht, schlecht)
        # interne Bestellungen: vorhandene Sammelleiste, jetzt mit „Alle auswählen“
        for i in range(3):
            ins("orders", order_number=f"BR-I{i}", location="Schwarzenbek", ordered_by="Anna", pdf_filename="", created_at=HEUTE + " 08:00:00", unternehmen_id=1)
        s.goto(lt.BASIS + "/admin/orders", wait_until="load")
        s.locator("#vwAlleBestellungen").check()
        melde("B10", "Interne Bestellungen: „Alle auf dieser Seite auswählen“", s.locator("#vwSammelLeiste").is_visible() and s.locator(".vw-bestell-check:not(:checked)").count() == 0)
        # Suche blendet Zeilen aus: nichts Unsichtbares bleibt ausgewählt
        for i in range(8):
            ins("rezepte", name=f"Sorte {i}", created_at=HEUTE, unternehmen_id=1)
        s2.goto(lt.BASIS + "/admin/rezepte", wait_until="load")
        s2.locator(".op-sammel-alle input").check()
        s2.locator("#rezeptSuche").fill("Sorte 3")
        s2.wait_for_timeout(700)
        w = s2.locator("[data-sammel-zahl]").inner_text()
        melde("B11", "Suche nach dem Auswählen: ausgeblendete Einträge werden nicht heimlich mitbearbeitet", w.startswith("1 Sorte"), w)
        for adresse, bild in (("/admin/shop", "shop_handy.png"), ("/admin/rezepte", "rezepte_handy.png")):
            s2.goto(lt.BASIS + adresse, wait_until="load")
            s2.locator(".op-sammel-wahl input").first.check()
            s2.locator(".op-sammel-alle").evaluate("e => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 80)")
            s2.wait_for_timeout(400)
            foto(s2, bild)
        melde("B12", "Keine Fehler im Browser", not fehler, fehler)
        b.close()


if __name__ == "__main__":
    sys.exit(main())
