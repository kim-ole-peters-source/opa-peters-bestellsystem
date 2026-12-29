#!/usr/bin/env python3
"""AP13 (Abschluss): SCHREIBENDE Zugriffe eingeschränkter Konten.

Eine Standortleitung darf Datensätze fremder Standorte weder ändern noch löschen noch anlegen. Nur künstliche Daten.
Aufruf:  python3 werkzeuge/ap13_schreibrechte_web.py
"""
import json
import os
import shutil
import signal
import sys
import time

os.environ.setdefault("LASTTEST_PORT", "8795")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-ap13-schreib"
T.DATEN, T.DB, T.BH = DATEN, DATEN + "/bestellsystem.db", DATEN + "/buchhaltung/buchhaltung.db"
melde, sql, sql_w, ins = T.melde, T.sql, T.sql_w, T.ins
EIGEN, FREMD = ("Zimtkunde", "Zimtstern", "Zimtfrau", "ZB-1"), ("Quittenkunde", "Quittenbrot", "Quittenmann", "ZB-2")


def seed():
    h = time.strftime("%Y-%m-%d")
    for (kunde, art, person, nr), ort, nrn in ((EIGEN, "schwarzenbek", 1), (FREMD, "buechen", 2)):
        ins("kb_bestellungen", fremd_id="F" + nr, bestellnummer=nr, eingegangen_am=h, kunde_name=kunde, kunde_email=nr.lower() + "@kunde.invalid", abholdatum=h, unternehmen_id=1,
            status="offen", standort=ort, produktart="Torte")
        bid = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer=?", nr)[0]["id"]
        ins("kb_posten", bestellung_id=bid, unternehmen_id=1, produkt=art + " Posten", menge=1, einzelpreis=10, gesamtpreis=10)
        ins("orders", order_number="IB-" + nr, location=ort, ordered_by=person, pdf_filename="", created_at=h + " 08:00:00", unternehmen_id=1)
        oid = sql("SELECT id FROM orders WHERE order_number=?", "IB-" + nr)[0]["id"]
        ins("order_items", order_id=oid, unternehmen_id=1, product_name=art + " Artikel", package_size="1", source="Lager", quantity=3)
        ins("prod_aufgaben", bestellung_id=bid, schluessel="f" + nr, art=art, typ="herstellung", faellig=h, auto_faellig=h, erstellt_am=h, unternehmen_id=1, status="offen", standort=ort)
        ins("pers_stamm", mitarbeiter_id="m_" + nr, unternehmen_id=1, vorname=person, nachname="Filtertest", nummer="F-" + nr)
        sql_w("INSERT INTO pers_standorte (mitarbeiter_id, standort_id) VALUES (?,?)", "m_" + nr, ort)
        ins("time_entries", location_id=ort, location_name=ort, employee_name=person, work_location=ort, work_date=h, start_time="08:00", end_time="16:00", duration_minutes=480, created_at=h,
            unternehmen_id=1, mitarbeiter_id="m_" + nr, freigabe="offen", schicht_status="abgeschlossen", beginn_utc=h + "T07:00", ende_utc=h + "T15:00")
        ins("mail_nachrichten", unternehmen_id=1, konto="auftrag", message_id=f"<{nr}@t>", richtung="ein", bereich="auftrag", absender="a@k.invalid", empfaenger="b@k.invalid",
            betreff="Frage " + art, text="x", bestellung_id=bid, importiert_am=h + " 09:00:00")


SEITEN = ["/admin", "/admin/kundenbestellungen", "/admin/kundenbestellungen/kalender", "/admin/auftraege", "/admin/orders", "/admin/einkauf", "/admin/messages",
          "/admin/produktion?ansicht=liste", "/admin/kalender", "/admin/personal", "/admin/personal/freigaben", "/admin/personal/zeiten", "/admin/personal/urlaub", "/admin/personal/statistik",
          "/admin/personal/konto", "/admin/personal/lohn", "/admin/time", "/admin/task-report", "/admin/benachrichtigungen", "/admin/auftraege/mails"]
APIS = ["/api/benachrichtigungen/zaehler", "/admin/benachrichtigungen?filter=alle", "/api/suche?q=Zimt", "/api/suche?q=Quitten"]
EXPORTE = ["/admin/personal/export", "/admin/time/export", "/admin/orders/combined-pdf", "/admin/einkauf/pdf", "/admin/personal/export?monat=" + time.strftime("%Y-%m")]


def zustand():
    """Alles, was ein Angriff ändern könnte, als vergleichbarer Text – getrennt nach Standort."""
    q = {
        "kb": "SELECT id,status,interne_notiz,standort,abholdatum,storniert,rechnung_erledigt_am,produktionsstatus FROM kb_bestellungen WHERE standort='%s' ORDER BY id",
        "kbp": "SELECT p.id,p.produkt,p.menge FROM kb_posten p JOIN kb_bestellungen b ON b.id=p.bestellung_id WHERE b.standort='%s' ORDER BY p.id",
        "ord": "SELECT id,location,completed_at,order_number FROM orders WHERE location='%s' ORDER BY id",
        "itm": "SELECT i.id,i.product_name,i.quantity,i.completed_at,i.deleted_at FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.location='%s' ORDER BY i.id",
        "prod": "SELECT id,status,faellig,standort FROM prod_aufgaben WHERE standort='%s' ORDER BY id",
        "zeit": "SELECT id,freigabe,start_time,end_time,duration_minutes,work_location FROM time_entries WHERE work_location='%s' ORDER BY id",
        "pers": "SELECT mitarbeiter_id,vorname,nachname,austritt FROM pers_stamm WHERE mitarbeiter_id LIKE '%%%s' ORDER BY 1",
    }
    out = {}
    for ort, nr in (("schwarzenbek", "ZB-1"), ("buechen", "ZB-2")):
        for k, v in q.items():
            try:
                sq = v % (nr if k == "pers" else ort)
                out[(ort, k)] = [tuple(r) for r in sql(sq)]
            except Exception as e:      # Spaltenname weicht ab: als Hinweis festhalten
                out[(ort, k)] = ["FEHLER " + str(e)]
    return out


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    pr = lt.starten(HIER, DATEN, {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""})
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.warte(lambda: sql("SELECT 1 FROM bn_meta WHERE schluessel='erstabgleich:1'"), 30)
        extra = ["personal.stammdaten", "personal.zeiten", "personal.urlaub", "personal.konten", "personal.lohnvorbereitung", "personal.export", "produktion.verwalten",
                 "bestellungen.verwalten", "kundenauftraege.verwalten", "einkaufspreise.sehen"]
        sid = T.konto("sl@example.invalid", "standortleitung", zusatz=extra)
        T.seed()
        seed()
        for o in ("schwarzenbek", "buechen"):
            if not sql("SELECT 1 FROM unternehmen_standorte WHERE unternehmen_id=1 AND standort_id=?", o):
                sql_w("INSERT INTO unternehmen_standorte (unternehmen_id, standort_id) VALUES (1, ?)", o)
        T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": sid, "unternehmen_id": 1, "standort_schwarzenbek": "1"}, "/admin/benutzer")
        sl = T.anmelden("sl@example.invalid")[0]
        T.warte(lambda: True, 3)

        kbF = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='ZB-2'")[0]["id"]
        kbE = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='ZB-1'")[0]["id"]
        oF = sql("SELECT id FROM orders WHERE order_number='IB-ZB-2'")[0]["id"]
        oE = sql("SELECT id FROM orders WHERE order_number='IB-ZB-1'")[0]["id"]
        iF = sql("SELECT id FROM order_items WHERE order_id=?", oF)[0]["id"]
        iE = sql("SELECT id FROM order_items WHERE order_id=?", oE)[0]["id"]
        pF = sql("SELECT id FROM prod_aufgaben WHERE schluessel='fZB-2'")[0]["id"]
        zF = sql("SELECT id FROM time_entries WHERE mitarbeiter_id='m_ZB-2'")[0]["id"]
        zE = sql("SELECT id FROM time_entries WHERE mitarbeiter_id='m_ZB-1'")[0]["id"]

        def post(pfad, daten, seite=None):
            return T.senden(sl, pfad, daten, seite or f"/admin/kundenbestellung?id={kbE}")[0]

        vorher = zustand()
        fremd_vorher = {k: v for k, v in vorher.items() if k[0] == "buechen"}
        melde("S0", "Ausgangslage: Fremd- und Eigendaten vorhanden, Abfragen ohne Fehler", all(v and not str(v[0]).startswith("FEHLER") for v in vorher.values()), [k for k, v in vorher.items() if not v or str(v[0]).startswith("FEHLER")])

        # ---- Angriffe auf den fremden Standort (Büchen): jeder Befehl wird versucht, danach darf sich NICHTS geändert haben
        angriffe = [
            ("/admin/kundenbestellung/status", {"id": kbF, "status": "erledigt"}),
            ("/admin/kundenbestellung/notiz", {"id": kbF, "notiz": "FREMDNOTIZ"}),
            ("/admin/kundenbestellung/loeschen", {"id": kbF}),
            ("/admin/kundenbestellung/produktionsauftrag", {"id": kbF}),
            ("/admin/orders/status", {"order_%d" % oF: "1", "completed": "1"}),
            ("/admin/order-items/status", {"item_%d" % iF: "1", "completed": "1"}),
            ("/admin/order-items/delete", {"item_%d" % iF: "1"}),
            ("/admin/orders/delete", {"order_%d" % oF: "1"}),
            ("/admin/auftraege/aktion", {"aktion": "stornieren", "id": kbF, "grund": "x"}),
            ("/admin/auftraege/aktion", {"aktion": "standort", "id": kbF, "standort": "schwarzenbek"}),
            ("/admin/auftraege/aktion", {"aktion": "rechnung_erledigt", "id": kbF}),
            ("/admin/produktion/aktion", {"aktion": "status", "id": pF, "status": "erledigt"}),
            ("/admin/produktion/aktion", {"aktion": "verschieben", "id": pF, "datum": "2031-01-01", "grund": "x"}),
            ("/admin/personal/aktion/stornieren", {"id": zF, "version": "x", "grund": "x"}),
            ("/admin/personal/aktion/bestaetigen", {"id": zF, "version": "x"}),
            ("/admin/personal/aktion/aendern", {"id": zF, "beginn": "01:00", "ende": "02:00", "grund": "x"}),
            ("/admin/time/delete", {"id": zF}),
            ("/admin/time/update", {"id": zF, "start_time": "01:00", "end_time": "02:00"}),
            ("/admin/personal/aktion/person-speichern", {"id": "m_ZB-2", "vorname": "Gekapert", "nachname": "X", "standort_schwarzenbek": "1"}),
            ("/admin/personal/aktion/aktiv", {"id": "m_ZB-2", "aktiv": "0"}),
        ]
        for pfad, daten in angriffe:
            try:
                post(pfad, daten)
            except Exception as e:
                pass
        T.warte(lambda: True, 1)
        nachher = zustand()
        geaendert = [k for k in fremd_vorher if fremd_vorher[k] != nachher[k]]
        melde("S1", f"{len(angriffe)} schreibende Befehle gegen den fremden Standort: kein Datensatz von Büchen wurde geändert oder gelöscht", not geaendert, geaendert)
        melde("S1b", "… auch nicht indirekt (Notiz, Stornierung, Zuordnung zu eigenem Standort)",
              "FREMDNOTIZ" not in str(nachher) and not sql("SELECT 1 FROM pers_standorte WHERE mitarbeiter_id='m_ZB-2' AND standort_id='schwarzenbek'"), None)

        # ---- Positivkontrolle: gleiche Befehle am eigenen Standort wirken
        vor_eigen = {k: v for k, v in zustand().items() if k[0] == "schwarzenbek"}
        post("/admin/kundenbestellung/notiz", {"id": kbE, "notiz": "EIGENNOTIZ"})
        post("/admin/order-items/status", {"item_%d" % iE: "1", "completed": "1"})
        post("/admin/personal/aktion/aendern", {"id": zE, "beginn": "09:00", "ende": "15:00", "grund": "Test"})
        nach_eigen = {k: v for k, v in zustand().items() if k[0] == "schwarzenbek"}
        aend = [k[1] for k in vor_eigen if vor_eigen[k] != nach_eigen[k]]
        melde("S2", "Positivkontrolle: dieselben Befehle am EIGENEN Standort funktionieren weiterhin", "kb" in aend and "itm" in aend, aend)

        # ---- Anlegen für fremden Standort
        n0 = sql("SELECT COUNT(*) c FROM kb_bestellungen")[0]["c"]
        m0 = sql("SELECT COUNT(*) c FROM kb_bestellungen WHERE standort='buechen'")[0]["c"]
        post("/admin/auftraege/aktion", {"aktion": "manuell", "kunde_name": "Fremdanlage", "standort": "buechen", "abholdatum": time.strftime("%Y-%m-%d"), "produkt": "Torte"})
        m1 = sql("SELECT COUNT(*) c FROM kb_bestellungen WHERE standort='buechen'")[0]["c"]
        melde("S3", "Ein eingeschränktes Konto kann keinen Auftrag für einen fremden Standort anlegen", m1 == m0, (m0, m1))

        # ---- Konto ohne Zuordnung und Standortgerät-Pfade: keine Schreibrechte auf irgendeinen Standort
        T.konto("ohne@example.invalid", "standortleitung", zusatz=extra)
        ohne = T.anmelden("ohne@example.invalid")[0]
        v = zustand()
        T.senden(ohne, "/admin/kundenbestellung/notiz", {"id": kbE, "notiz": "OHNENOTIZ"}, f"/admin/kundenbestellung?id={kbE}")
        T.senden(ohne, "/admin/order-items/delete", {"item_%d" % iE: "1"}, f"/admin/kundenbestellung?id={kbE}")
        melde("S4", "Standortleitung OHNE Zuordnung ändert nichts (weder eigener noch fremder Standort)", zustand() == v and "OHNENOTIZ" not in str(zustand()), None)

        # ---- Geschäftsführung unverändert: darf alles
        T.senden(chef, "/admin/kundenbestellung/notiz", {"id": kbF, "notiz": "CHEFNOTIZ"}, f"/admin/kundenbestellung?id={kbF}")
        melde("S5", "Geschäftsführung (nicht eingeschränkt) kann weiterhin alle Standorte bearbeiten", "CHEFNOTIZ" in str(zustand()), None)
        print(f"\nErgebnis: {sum(T.ERG)}/{len(T.ERG)} bestanden")
        return 0 if all(T.ERG) else 1
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)


if __name__ == "__main__":
    sys.exit(main())
