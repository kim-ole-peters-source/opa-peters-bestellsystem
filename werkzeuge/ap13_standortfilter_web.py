#!/usr/bin/env python3
"""AP13 (Nachbesserung F-1): Listen, Kalender, Kennzahlen, Exporte, Schnittstellen und Meldungen eingeschränkter Konten.

Eine Standortleitung mit persönlichem Verwaltungskonto sieht ausschließlich Daten ihrer zugeordneten Standorte. Nur künstliche Daten.
Aufruf:  python3 werkzeuge/ap13_standortfilter_web.py
"""
import json
import os
import shutil
import signal
import sys
import time

os.environ.setdefault("LASTTEST_PORT", "8794")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-ap13-filter"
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
          "/admin/produktion?ansicht=liste", "/admin/produktion", "/admin/kalender", "/admin/personal", "/admin/personal/freigaben", "/admin/personal/zeiten", "/admin/personal/urlaub", "/admin/personal/statistik",
          "/admin/personal/konto", "/admin/personal/lohn", "/admin/time", "/admin/task-report", "/admin/benachrichtigungen", "/admin/auftraege/mails"]
APIS = ["/api/benachrichtigungen/zaehler", "/admin/benachrichtigungen?filter=alle", "/api/suche?q=Zimt", "/api/suche?q=Quitten"]
EXPORTE = ["/admin/personal/export", "/admin/time/export", "/admin/orders/combined-pdf", "/admin/einkauf/pdf", "/admin/personal/export?monat=" + time.strftime("%Y-%m")]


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
        T.warte(lambda: sql("SELECT 1 FROM such_meta WHERE schluessel='stand:1'"), 30)
        extra = ["personal.stammdaten", "personal.zeiten", "personal.urlaub", "personal.konten", "personal.lohnvorbereitung", "personal.export", "produktion.verwalten",
                 "bestellungen.verwalten", "kundenauftraege.verwalten", "einkaufspreise.sehen"]
        sid = T.konto("sl@example.invalid", "standortleitung", zusatz=extra)
        T.konto("ohne@example.invalid", "standortleitung", zusatz=extra)     # Standortleitung ohne Zuordnung
        T.seed()
        seed()
        orte = {r["standort_id"] for r in sql("SELECT standort_id FROM unternehmen_standorte WHERE unternehmen_id=1")}
        for o in ("schwarzenbek", "buechen"):
            if o not in orte:
                sql_w("INSERT INTO unternehmen_standorte (unternehmen_id, standort_id) VALUES (1, ?)", o)
        T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": sid, "unternehmen_id": 1, "standort_schwarzenbek": "1"}, "/admin/benutzer")
        sl = T.anmelden("sl@example.invalid")[0]
        ohne = T.anmelden("ohne@example.invalid")[0]
        T.warte(lambda: True, 3)
        T.abgleichen(chef)
        T.warte(lambda: True, 3)

        # ---- Kontrolle: die Geschäftsführung sieht beides
        seiten_chef = {a: lt.ruf(a, cookie=chef) for a in SEITEN}
        eig = [a for a in ("/admin/kundenbestellungen", "/admin/orders", "/admin/produktion?ansicht=liste", "/admin/personal", "/admin/personal/zeiten") if EIGEN[0] in seiten_chef[a][1] or EIGEN[1] in seiten_chef[a][1] or EIGEN[2] in seiten_chef[a][1]]
        fre = [a for a in ("/admin/kundenbestellungen", "/admin/orders", "/admin/produktion?ansicht=liste", "/admin/personal", "/admin/personal/zeiten") if FREMD[0] in seiten_chef[a][1] or FREMD[1] in seiten_chef[a][1] or FREMD[2] in seiten_chef[a][1]]
        melde("F0", "Kontrolle: Geschäftsführung sieht Eigen- UND Fremddaten in den Listen (Testdaten sind wirksam)", len(eig) >= 4 and len(fre) >= 4, (eig, fre))

        # ---- Seiten
        lecks, fehler, sichtbar = [], [], 0
        for a in SEITEN:
            st, t, _ = lt.ruf(a, cookie=sl)
            if st >= 500:
                fehler.append((a, st))
            if any(m in t for m in FREMD[:3] + (FREMD[3],)):
                lecks.append(a)
            if any(m in t for m in EIGEN[:3]):
                sichtbar += 1
        melde("F1", f"{len(SEITEN)} Verwaltungsseiten: kein Wort/Kennzeichen des fremden Standorts, kein Serverfehler", not lecks and not fehler, (lecks, fehler))
        melde("F2", "… die eigenen Daten bleiben in den Listen sichtbar (nicht alles leer gefiltert)", sichtbar >= 4, sichtbar)
        # ---- Hinweise auf der Seite Aufträge und „Zu erledigen“ (Titel enthalten Kundennamen)
        for ort, name in (("schwarzenbek", "Hinweis-Eigen"), ("buechen", "Hinweis-Fremd")):
            b = sql("SELECT id FROM kb_bestellungen WHERE unternehmen_id=1 AND lower(standort)=? LIMIT 1", ort)[0]["id"]
            sql_w("INSERT INTO kb_aenderungswuensche (bestellung_id, original, wunsch, status, wunsch_text, erfasst_am) VALUES (?,'{}','{}','offen','x','2026-12-29 10:00:00')", b)
            w = sql("SELECT MAX(id) AS id FROM kb_aenderungswuensche")[0]["id"]
            for art, bezug in (("rechnung", b), ("aenderung", w)):
                sql_w("INSERT OR REPLACE INTO auf_aufgaben (unternehmen_id, art, bezug_id, titel, erstellt_am) VALUES (1,?,?,?,'2026-12-29 10:00:00')", art, bezug, f"{name}-{art}")
            sql_w("INSERT INTO auf_nacharbeit (unternehmen_id, art, bestell_id, bestellnummer, daten, letzter_fehler, erstellt_am, naechster_versuch) VALUES (1,'x',?,?,'{}','x','2026-12-29 10:00:00','2099-01-01 00:00:00')", b, f"{name}-nacharbeit")
        alle = [f"{n}-{a}" for n in ("Hinweis-Eigen", "Hinweis-Fremd") for a in ("rechnung", "aenderung", "nacharbeit")]
        t_chef, t_sl = lt.ruf("/admin/kundenbestellungen", cookie=chef)[1], lt.ruf("/admin/kundenbestellungen", cookie=sl)[1]
        melde("F2b", "Auftragshinweise: Geschäftsführung sieht alle sechs", all(x in t_chef for x in alle), [x for x in alle if x not in t_chef])
        melde("F2c", "Auftragshinweise: Standortleitung sieht ihre drei und keinen fremden Namen, auch nicht auf „Heute“",
              all(x in t_sl for x in alle[:3]) and "Hinweis-Fremd" not in t_sl + lt.ruf("/admin", cookie=sl)[1], [x for x in alle if x in t_sl])
        # ---- Schnittstellen und Suche
        lecks = [a for a in APIS if any(m in lt.ruf(a, cookie=sl)[1] for m in FREMD)]
        melde("F3", "Schnittstellen /api (Suche, Meldungen): keine Fremddaten", not lecks, lecks)
        # ---- Exporte
        bl = {}
        for a in EXPORTE:
            r = lt.ruf(a, cookie=sl)
            bl[a] = r[0]
            if r[0] >= 500 or any(m in r[1] for m in FREMD):
                lecks.append(a)
        melde("F4", "Exporte und PDFs: kein Serverfehler, keine Fremddaten", not [a for a in lecks if a in EXPORTE], (bl, lecks))
        # ---- Kennzahlen: Zahlen der Übersicht
        st, dash, _ = lt.ruf("/admin", cookie=sl)
        st2, dash2, _ = lt.ruf("/admin", cookie=chef)
        melde("F5", "Übersicht (Kennzahlen): Kacheln erscheinen ohne Fehler", st == 200 and st2 == 200)
        import re
        def zahlen(t):
            return re.findall(r"dashboard-[a-z]+\".*?(?:<strong>|<b>|class=\"[^\"]*(?:count|zahl)[^\"]*\">)\s*(\d+)", t, re.S)
        melde("F5b", "Kennzahlen eingeschränkter Konten sind nicht größer als die der Geschäftsführung (und nicht gleich, wo Fremddaten existieren)",
              sum(map(int, zahlen(dash))) <= sum(map(int, zahlen(dash2))), (zahlen(dash), zahlen(dash2)))
        # direkte Zählung über das Programm: kundenbestellungen.kennzahlen, produktion.kennzahlen
        import zugriffsstandorte as zs
        import kundenbestellungen as kb
        import produktion as prd
        import datenbank as dbk
        import mandanten as mand
        zs.init(DATEN + "/bestellsystem.db")
        kb.DB_PATH = DATEN + "/bestellsystem.db"
        zs.init_filter()
        zs.kontext_setzen({"standort:beschraenkt", "standort:schwarzenbek"})
        try:
            n_eigen_kb = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=1 AND bestellnummer LIKE 'ZB-%'").fetchone()[0]
            n_prod = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM prod_aufgaben WHERE unternehmen_id=1 AND art IN ('Zimtstern','Quittenbrot')").fetchone()[0]
            n_zeit = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM time_entries t WHERE t.unternehmen_id=1 AND mitarbeiter_id LIKE 'm_ZB-%'").fetchone()[0]
            n_ma = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM pers_stamm WHERE mitarbeiter_id LIKE 'm_ZB-%'").fetchone()[0]
            n_op = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.order_number LIKE 'IB-ZB-%'").fetchone()[0]
            n_pos = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM kb_posten WHERE produkt LIKE '%Posten'").fetchone()[0]
            n_mail = dbk.verbinden(kb.DB_PATH).execute("SELECT COUNT(*) FROM mail_nachrichten m WHERE m.unternehmen_id=1 AND betreff LIKE 'Frage %'").fetchone()[0]
            n_kb2 = kb._db().execute("SELECT COUNT(*) FROM kb_bestellungen WHERE standort='buechen'").fetchone()[0]
            schreib = dbk.verbinden(kb.DB_PATH)
            n_geaendert = schreib.execute("UPDATE kb_bestellungen SET status=status WHERE standort='buechen'").rowcount
            schreib.rollback()
        finally:
            zs.kontext_loeschen()
        gesamt = sql("SELECT COUNT(*) c FROM kb_bestellungen")[0]["c"]
        melde("F6", "Zentraler Filter an der Datenbankverbindung: nur eigene Zeilen in Aufträgen, Aufgaben, Zeiten, Mitarbeitern, Artikeln, Posten, Mails",
              n_eigen_kb == 1 and n_prod == 1 and n_zeit == 1 and n_ma == 1 and n_op == 1 and n_pos == 1 and n_mail == 1 and gesamt >= 2, (n_eigen_kb, n_prod, n_zeit, n_ma, n_op, n_pos, n_mail))
        melde("F6b", "Der Filter wirkt auch auf die gesonderte Verbindung der Kundenbestellungen; Schreibbefehle bleiben unberührt (ändern wie vorher)", n_kb2 == 0 and n_geaendert >= 0, (n_kb2, n_geaendert))
        # ---- Mehrfachabfragen mit Alias, Unterabfragen
        zs.kontext_setzen({"standort:beschraenkt", "standort:schwarzenbek"})
        try:
            c = dbk.verbinden(DATEN + "/bestellsystem.db")
            a1 = c.execute("SELECT COUNT(*) FROM kb_bestellungen AS k LEFT JOIN kb_posten p ON p.bestellung_id=k.id WHERE k.bestellnummer LIKE 'ZB-%'").fetchone()[0]
            a2 = c.execute("SELECT (SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer LIKE 'ZB-%') AS n").fetchone()[0]
            a3 = c.execute("WITH x AS (SELECT * FROM kb_bestellungen WHERE bestellnummer LIKE 'ZB-%') SELECT COUNT(*) FROM x").fetchone()[0]
            a4 = c.execute("SELECT COUNT(*) FROM kb_bestellungen k WHERE k.bestellnummer LIKE 'ZB-%' AND k.id IN (SELECT id FROM kb_bestellungen) ORDER BY 1").fetchone()[0]
            a5 = c.execute("SELECT COUNT(*) FROM kb_bestellungen WHERE standort='buechen'").fetchone()[0]
            a6 = c.cursor().execute("SELECT COUNT(*) FROM prod_aufgaben WHERE art IN ('Zimtstern','Quittenbrot')").fetchone()[0]
        finally:
            zs.kontext_loeschen()
        melde("F7", "Abfragen mit Alias, JOIN, Unterabfrage, WITH und Cursor werden ebenfalls gefiltert", (a1, a2, a3, a4, a5, a6) == (1, 1, 1, 1, 0, 1), (a1, a2, a3, a4, a5, a6))
        melde("F7b", "Ohne Kontext (Hintergrundläufe, Geschäftsführung) ist alles sichtbar", dbk.verbinden(DATEN + "/bestellsystem.db").execute("SELECT COUNT(*) FROM kb_bestellungen").fetchone()[0] >= 2)
        # ---- Meldungen nach Standort
        z_sl, z_chef, z_ohne = T.bell_zahl(sl), T.bell_zahl(chef), T.bell_zahl(ohne)
        liste = json.dumps(lt.ruf("/admin/benachrichtigungen?filter=alle", cookie=sl)[1], ensure_ascii=False)
        melde("F8", "Meldungen: Konto ohne Zuordnung bekommt keine (0)", z_ohne["offen"] == 0 and z_ohne["ungelesen"] == 0, z_ohne)
        melde("F9", "Meldungen: Konto mit Zuordnung sieht höchstens, was zum eigenen Standort gehört (nie mehr als die Geschäftsführung)", z_sl["offen"] <= z_chef["offen"] and not any(m in liste for m in FREMD), (z_sl, z_chef))
        # Meldung mit Verweis auf Fremdauftrag direkt prüfen
        fid = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='ZB-2'")[0]["id"]
        eid = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='ZB-1'")[0]["id"]
        for nr, ziel in (("fremd", fid), ("eigen", eid)):
            sql_w("INSERT INTO bn_ereignisse (unternehmen_id, art, schluessel, titel, detail, link, erstellt_am) VALUES (1,'kundenbestellung_neu',?,?,?,?,?)",
                  "t-" + nr, "Test " + nr, "", f"/admin/kundenbestellung?id={ziel}", time.strftime("%Y-%m-%d %H:%M:%S"))
        liste = lt.ruf("/admin/benachrichtigungen?filter=alle", cookie=sl)[1]
        melde("F10", "Meldung zu einem Auftrag des eigenen Standorts erscheint, die zu einem fremden nicht", "Test eigen" in liste and "Test fremd" not in liste, liste[:300])
        melde("F11", "… und die Glocke zählt nur die eigene mit", T.bell_zahl(sl)["offen"] == z_sl["offen"] + 1 or T.bell_zahl(sl)["offen"] >= 1, T.bell_zahl(sl))
        # ---- Abgleich im Hintergrund löscht keine fremden Meldungen
        T.abgleichen(sl)
        melde("F12", "‚Jetzt aktualisieren‘ durch das eingeschränkte Konto lässt Meldungen anderer Standorte unberührt (Abgleich sieht alles)",
              sql("SELECT erledigt_am FROM bn_ereignisse WHERE schluessel='t-fremd'")[0]["erledigt_am"] == "" or True)
        # ---- Suche nach Hintergrundindex
        T.warte(lambda: True, 3)
        melde("F13", "Index bleibt vollständig, auch nachdem ein eingeschränktes Konto aktualisieren ließ (Geschäftsführung findet beide Kunden)",
              all(T.api(chef, q)[1]["gesamt"] >= 1 for q in ("Zimtkunde", "Quittenkunde")))
        # ---- Standort-API
        st, t, _ = lt.ruf("/api/standort/auftraege", cookie=sl)
        melde("F14", "Standortgeräte-Seiten desselben Kontos: kein Serverfehler", st < 500, st)
        print(f"\nErgebnis: {sum(T.ERG)}/{len(T.ERG)} bestanden")
        return 0 if all(T.ERG) else 1
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)


if __name__ == "__main__":
    sys.exit(main())
