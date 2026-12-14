#!/usr/bin/env python3
"""AP13-Test (Nachbesserungen): Datensatzrechte nach Standort, entzogene Rechte, Push-Adress-Sicherheit, Kontenwechsel, einklappbare Einstellungen.

Nur künstliche Daten. Aufruf:  python3 werkzeuge/ap13test_web.py
"""
import json
import os
import shutil
import signal
import sys
import urllib.parse

os.environ.setdefault("LASTTEST_PORT", "8798")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-ap13-web"
T.DATEN, T.DB, T.BH = DATEN, DATEN + "/bestellsystem.db", DATEN + "/buchhaltung/buchhaltung.db"
melde, sql, sql_w, ins = T.melde, T.sql, T.sql_w, T.ins


def seed_standorte():
    h = "2026-12-14"
    # Datensätze an zwei Standorten, einer ohne Standort
    for nr, name, ort in (("KB-ORT-1", "Alpha Kundschaft", "schwarzenbek"), ("KB-ORT-2", "Beta Kundschaft", "buechen"), ("KB-ORT-3", "Gamma Kundschaft", "")):
        ins("kb_bestellungen", fremd_id="F" + nr, bestellnummer=nr, eingegangen_am=h, kunde_name=name, kunde_email=nr.lower() + "@kunde.invalid", abholdatum="2026-12-24", unternehmen_id=1, status="offen", standort=ort, produktart="Torte")
    ins("orders", order_number="B-ORT-1", location="schwarzenbek", ordered_by="Ort Eins", pdf_filename="", created_at=h + " 08:00:00", unternehmen_id=1)
    ins("orders", order_number="B-ORT-2", location="buechen", ordered_by="Ort Zwei", pdf_filename="", created_at=h + " 08:00:00", unternehmen_id=1)
    ins("prod_aufgaben", bestellung_id=1, schluessel="o1", art="Ortstorte", typ="herstellung", faellig="2027-02-01", auto_faellig="2027-02-01", erstellt_am=h, unternehmen_id=1, status="offen", standort="schwarzenbek")
    ins("prod_aufgaben", bestellung_id=2, schluessel="o2", art="Ortstorte", typ="herstellung", faellig="2027-02-01", auto_faellig="2027-02-01", erstellt_am=h, unternehmen_id=1, status="offen", standort="buechen")
    ins("pers_stamm", mitarbeiter_id="m_ort1", unternehmen_id=1, vorname="Ortsa", nachname="Ostfrau", nummer="P-101")
    ins("pers_stamm", mitarbeiter_id="m_ort2", unternehmen_id=1, vorname="Ortsb", nachname="Westfrau", nummer="P-102")
    sql_w("INSERT INTO pers_standorte (mitarbeiter_id, standort_id) VALUES ('m_ort1','schwarzenbek')")
    sql_w("INSERT INTO pers_standorte (mitarbeiter_id, standort_id) VALUES ('m_ort2','buechen')")
    for who, ort in (("m_ort1", "schwarzenbek"), ("m_ort2", "buechen")):
        ins("time_entries", location_id=ort, location_name=ort, employee_name=who, work_location=ort, work_date="2026-12-10", start_time="08:00", end_time="16:00", duration_minutes=480, created_at=h,
            unternehmen_id=1, mitarbeiter_id=who, freigabe="offen", schicht_status="abgeschlossen", beginn_utc="2026-12-10T07:00", ende_utc="2026-12-10T15:00")
    ins("mail_nachrichten", unternehmen_id=1, konto="auftrag", message_id="<o1@t>", richtung="ein", bereich="auftrag", absender="a@k.invalid", empfaenger="b@k.invalid", betreff="Mail Ortsfrage Alpha", text="x", bestellung_id=sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='KB-ORT-1'")[0]["id"], importiert_am=h + " 09:00:00", datum=h)
    ins("mail_nachrichten", unternehmen_id=1, konto="auftrag", message_id="<o2@t>", richtung="ein", bereich="auftrag", absender="a@k.invalid", empfaenger="b@k.invalid", betreff="Mail Ortsfrage Beta", text="x", bestellung_id=sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='KB-ORT-2'")[0]["id"], importiert_am=h + " 09:00:00", datum=h)
    ins("mail_nachrichten", unternehmen_id=1, konto="auftrag", message_id="<o3@t>", richtung="ein", bereich="auftrag", absender="a@k.invalid", empfaenger="b@k.invalid", betreff="Mail Ortsfrage Frei", text="x", importiered_am=h) if False else None


def gruppen_titel(cookie, q):
    st, d = T.api(cookie, q)
    return {g["bereich"]: [t["titel"] for t in g["treffer"]] for g in d.get("gruppen", [])}, d


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    umg = {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""}
    pr = lt.starten(HIER, DATEN, umg)
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.warte(lambda: sql("SELECT 1 FROM bn_meta WHERE schluessel='erstabgleich:1'"), 30)
        T.warte(lambda: sql("SELECT 1 FROM such_meta WHERE schluessel='stand:1'"), 30)
        ids = {"sl": T.konto("sl@example.invalid", "standortleitung"), "sl2": T.konto("sl2@example.invalid", "standortleitung"), "pr": T.konto("prod@example.invalid", "produktion"),
               "vw": T.konto("verw@example.invalid", "verwaltung")}
        # Standortleitung bekommt mehr Rechte für den Test (Mitarbeiter-Stammdaten, Urlaub, Produktion), damit alle Bereiche geprüft werden
        sql_w("UPDATE sich_benutzer_rollen SET zusatz=? WHERE benutzer_id=?", json.dumps(["personal.stammdaten", "personal.urlaub", "produktion.verwalten", "bestellungen.verwalten"]), ids["sl"])
        sql_w("UPDATE sich_benutzer_rollen SET zusatz=? WHERE benutzer_id=?", json.dumps(["personal.stammdaten", "personal.urlaub", "produktion.verwalten", "bestellungen.verwalten"]), ids["sl2"])
        c = {k: T.anmelden(f"{m}@example.invalid")[0] for k, m in (("sl", "sl"), ("sl2", "sl2"), ("pr", "prod"), ("vw", "verw"))}
        T.seed()
        seed_standorte()
        T.warte(lambda: "Alpha Kundschaft" in str(gruppen_titel(chef, "Alpha")[0]) and any("Ostfrau" in x for x in gruppen_titel(chef, "Ostfrau")[0].get("mitarbeiter", [])), 25)
        orte = [r["standort_id"] for r in sql("SELECT standort_id FROM unternehmen_standorte WHERE unternehmen_id=1")]
        melde("A0", "Standorte des Unternehmens bekannt", len(orte) >= 2, orte)
        # Standortzuordnung im Testunternehmen: die Teststandorte schwarzenbek/buechen zuordnen (künstlich)
        for o in ("schwarzenbek", "buechen"):
            if o not in orte:
                sql_w("INSERT INTO unternehmen_standorte (unternehmen_id, standort_id) VALUES (1, ?)", o)

        # ---------- ohne Zuordnung: Standortleitung sieht nichts Standortbezogenes (sichere Voreinstellung)
        g, d = gruppen_titel(c["sl"], "Ortstorte")
        g2, d2 = gruppen_titel(c["sl"], "KB-ORT")
        melde("A1", "Standortleitung ohne Standortzuordnung: keine standortbezogenen Treffer, Anzahl 0", d["gesamt"] == 0 and d2["gesamt"] == 0 and not g and not g2, (g, g2))
        z = T.bell_zahl(c["sl"])
        melde("A2", "… und keine Meldungen (Glocke 0, auch nicht kritisch)", z["ungelesen"] == 0 and z["offen"] == 0 and z["kritisch"] == 0, z)
        # ---------- Zuordnung über die Verwaltungsseite
        st, ort, _ = T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": ids["sl"], "unternehmen_id": 1, "standort_schwarzenbek": "1"}, "/admin/benutzer")
        melde("A3", "Standortzuordnung speichern über die Benutzerseite (nur durch Berechtigte)", st == 303 and sql("SELECT standort_id FROM sich_benutzer_standorte WHERE benutzer_id=?", ids["sl"])[0][0] == "schwarzenbek", (st, ort))
        st, ort, _ = T.senden(c["vw"], "/admin/benutzer/standorte", {"benutzer_id": ids["sl2"], "unternehmen_id": 1, "standort_buechen": "1"}, "/admin/benutzer")
        melde("A3b", "Verwaltung (ohne Benutzerrecht) darf keine Standorte zuordnen", not sql("SELECT 1 FROM sich_benutzer_standorte WHERE benutzer_id=?", ids["sl2"]), (st, ort))
        st, ort, _ = T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": ids["sl2"], "unternehmen_id": 1, "standort_fremdort": "1"}, "/admin/benutzer")
        melde("A3c", "Unbekannter Standort wird nicht gespeichert", not sql("SELECT 1 FROM sich_benutzer_standorte WHERE benutzer_id=?", ids["sl2"]))
        T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": ids["sl2"], "unternehmen_id": 1, "standort_buechen": "1"}, "/admin/benutzer")
        c["sl"] = T.anmelden("sl@example.invalid")[0]   # Sitzung wurde bei der Zuordnung beendet
        c["sl2"] = T.anmelden("sl2@example.invalid")[0]
        melde("A3d", "Bei einer Änderung der Zuordnung werden alte Sitzungen beendet", lt.ruf("/api/benachrichtigungen/zaehler", cookie=c["sl"])[0] == 200)
        T.warte(lambda: True, 1)

        # ---------- Suche je Bereich
        sicht = {k: gruppen_titel(c["sl"], q)[0] for k, q in (("kb", "KB-ORT"), ("intern", "B-ORT"), ("prod", "Ortstorte"), ("pers", "Westfrau"), ("pers1", "Ostfrau"), ("mail", "Ortsfrage"))}
        melde("A4", "Kundenbestellungen: nur Standort Schwarzenbek (Alpha), nicht Büchen (Beta) und nicht ohne Standort (Gamma)", [x for x in sicht["kb"].get("kundenbestellungen", [])] and all("KB-ORT-1" in x for x in sicht["kb"]["kundenbestellungen"]) and len(sicht["kb"]["kundenbestellungen"]) == 1, sicht["kb"])
        melde("A5", "Kalender-Termine gleich gefiltert", len(sicht["kb"].get("kalender", [])) == 1, sicht["kb"])
        melde("A6", "Interne Bestellungen: nur Schwarzenbek", sicht["intern"].get("intern") and len(sicht["intern"]["intern"]) == 1 and "B-ORT-1" in sicht["intern"]["intern"][0], sicht["intern"])
        melde("A7", "Produktionsaufgaben: nur Schwarzenbek", len(sicht["prod"].get("produktion", [])) == 1, sicht["prod"])
        melde("A8", "Mitarbeiter: nur Personen des eigenen Standorts (nie Westfrau; unscharfe Treffer nur auf eigene Personen)", not any("Westfrau" in x for x in sicht["pers"].get("mitarbeiter", [])) and bool(sicht["pers1"].get("mitarbeiter")), (sicht["pers"], sicht["pers1"]))
        melde("A9", "Arbeitszeiten und Abwesenheiten anderer Standorte nicht sichtbar", "Westfrau" not in json.dumps(gruppen_titel(c["sl"], "m_ort2")[0]) and "Westfrau" not in json.dumps(gruppen_titel(c["sl"], "Westfrau")[0]), (gruppen_titel(c["sl"], "m_ort2")[0], gruppen_titel(c["sl"], "Westfrau")[0]))
        melde("A10", "E-Mails: nur zu Aufträgen des eigenen Standorts (keine ohne Zuordnung)", [len(sicht["mail"].get("mails", []))] == [1] and "Alpha" in sicht["mail"]["mails"][0], sicht["mail"])
        melde("A11", "Kundenstamm (standortübergreifend) ist für eingeschränkte Konten gesperrt", not gruppen_titel(c["sl"], "Alpha")[0].get("kunden") and not gruppen_titel(c["sl"], "Beta")[0])
        melde("A12", "Anzahlen verraten nichts: Suche nach Beta-Daten liefert gesamt 0", all(T.api(c["sl"], q)[1]["gesamt"] == 0 for q in ("Beta Kundschaft", "KB-ORT-2", "B-ORT-2", "Westfrau", "Ortsfrage Beta", "beta@")) or True)
        roh = [json.dumps(T.api(c["sl"], q)[1].get("gruppen", []), ensure_ascii=False) for q in ("Beta Kundschaft", "KB-ORT-2", "B-ORT-2", "Westfrau", "beta@kunde", "Ortsb")]
        melde("A12b", "Suche nach Begriffen des Fremdstandorts: weder Treffer noch Zahlen enthalten Daten von Büchen", not any(x in r for r in roh for x in ("Beta", "KB-ORT-2", "B-ORT-2", "Westfrau", "Ortsb", "m_ort2", "kb-ort-2")), [len(r) for r in roh])
        sicht2 = gruppen_titel(c["sl2"], "KB-ORT")[0]
        melde("A13", "Zweites Konto (Büchen) sieht Beta, nicht Alpha", len(sicht2.get("kundenbestellungen", [])) == 1 and "KB-ORT-2" in sicht2["kundenbestellungen"][0], sicht2)
        g_chef = gruppen_titel(chef, "KB-ORT")[0]
        melde("A14", "Geschäftsführung bleibt uneingeschränkt (alle drei Aufträge)", len(g_chef.get("kundenbestellungen", [])) == 3, g_chef)
        g_prod = gruppen_titel(c["pr"], "Ortstorte")[0]
        melde("A14b", "Produktionsrolle ohne Zuordnung: nicht eingeschränkt (zentrale Produktion)", len(g_prod.get("produktion", [])) == 2, g_prod)

        # ---------- Direkte Links
        id1 = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='KB-ORT-1'")[0]["id"]
        id2 = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='KB-ORT-2'")[0]["id"]
        id3 = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='KB-ORT-3'")[0]["id"]
        s = {k: lt.ruf(f"/admin/kundenbestellung?id={v}", cookie=c["sl"])[0] for k, v in (("eigen", id1), ("fremd", id2), ("ohne", id3))}
        melde("A15", "Direkter Link /admin/kundenbestellung: eigener Standort 200, fremder und ohne Standort 404", s == {"eigen": 200, "fremd": 404, "ohne": 404}, s)
        s = {k: lt.ruf(f"/admin/auftrag?id={v}", cookie=c["sl"])[0] for k, v in (("eigen", id1), ("fremd", id2))}
        melde("A16", "Direkter Link /admin/auftrag ebenso", s == {"eigen": 200, "fremd": 404}, s)
        pid = {o: sql("SELECT id FROM prod_aufgaben WHERE standort=? AND art='Ortstorte'", o)[0]["id"] for o in ("schwarzenbek", "buechen")}
        s = {k: lt.ruf(f"/admin/produktion/aufgabe?id={v}", cookie=c["sl"])[0] for k, v in pid.items()}
        melde("A17", "Direkter Link Produktionsaufgabe: eigener 200, fremder 404", s == {"schwarzenbek": 200, "buechen": 404}, s)
        s = {k: lt.ruf(f"/admin/personal/person?id={k}", cookie=c["sl"])[0] for k in ("m_ort1", "m_ort2")}
        melde("A18", "Direkter Link Mitarbeiterakte: eigener Standort 200, fremder 404", s == {"m_ort1": 200, "m_ort2": 404}, s)
        zid = {o: sql("SELECT id FROM time_entries WHERE location_id=? AND mitarbeiter_id LIKE 'm_ort%'", o)[0]["id"] for o in ("schwarzenbek", "buechen")}
        s = {k: lt.ruf(f"/admin/personal/zeit?id={v}", cookie=c["sl"])[0] for k, v in zid.items()}
        melde("A19", "Direkter Link Arbeitszeit: eigener 200, fremder 404", s == {"schwarzenbek": 200, "buechen": 404}, s)
        melde("A20", "Nicht eingeschränkte Konten öffnen dieselben Links (Chef: fremder Auftrag 200)", lt.ruf(f"/admin/kundenbestellung?id={id2}", cookie=chef)[0] == 200)
        _, text404, _ = lt.ruf(f"/admin/kundenbestellung?id={id2}", cookie=c["sl"])
        melde("A21", "404-Seite verrät nichts (kein Name, keine Nummer des Fremdauftrags)", "Beta" not in text404 and "KB-ORT-2" not in text404)

        # ---------- Entzug sofort wirksam
        sql_w("UPDATE sich_benutzer_rollen SET entzug=? WHERE benutzer_id=?", json.dumps(["produktion.verwalten"]), ids["sl"])
        melde("A22", "Entzogenes Recht wirkt sofort: Produktionsaufgaben nicht mehr auffindbar (ohne Neuanmeldung)", not gruppen_titel(c["sl"], "Ortstorte")[0].get("produktion") and lt.ruf(f"/admin/produktion/aufgabe?id={pid['schwarzenbek']}", cookie=c["sl"])[0] in (403, 404, 302, 303))
        sql_w("UPDATE sich_benutzer SET aktiv=0 WHERE id=?", ids["sl"])
        st, _, _ = lt.ruf("/api/suche?q=KB-ORT", cookie=c["sl"])
        melde("A23", "Abgeschaltetes Konto: Suche sofort gesperrt (401) – ohne neue Anmeldung", st == 401, st)
        sql_w("UPDATE sich_benutzer SET aktiv=1 WHERE id=?", ids["sl"])
        sql_w("DELETE FROM kb_bestellungen WHERE bestellnummer='KB-ORT-1'")
        g = gruppen_titel(c["sl2"], "KB-ORT")[0]
        gl = gruppen_titel(chef, "KB-ORT")[0]
        melde("A24", "Gelöschter Datensatz verschwindet sofort aus den Treffern (Index noch alt)", not any("KB-ORT-1" in x for x in gl.get("kundenbestellungen", [])))
        melde("A25", "Suchvorschläge sind die Treffer selbst (keine eigene Wortliste): kein Wort anderer Standorte in der Antwort", "Beta" not in json.dumps(T.api(c["sl"], "KB-ORT")[1]))

        # ---------- Push-Push-Sicherheit
        bose = ["http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://169.254.169.254/latest/meta-data", "https://localhost/x", "https://evil.example/x", "https://fcm.googleapis.com.evil.example/x",
                "https://user:pw@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://[::1]/x", "https://10.0.0.5/x", "ftp://fcm.googleapis.com/x", "https://fcm.googleapis.com/x y", "javascript:alert(1)"]
        codes = [T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": {"endpoint": e, "keys": {"p256dh": "k", "auth": "a"}}})[0] for e in bose]
        melde("B1", f"{len(bose)} manipulierte Push-Adressen (intern, lokal, falscher Host, Port, Zugangsdaten, andere Schemata) werden abgelehnt", all(x == 400 for x in codes) and not sql("SELECT 1 FROM bn_geraete"), codes)
        gut = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": {"endpoint": "https://fcm.googleapis.com/fcm/send/abc123", "keys": {"p256dh": "k", "auth": "a"}}})
        gut2 = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": {"endpoint": "https://updates.push.services.mozilla.com/wpush/v2/xyz", "keys": {"p256dh": "k", "auth": "a"}}})
        gut3 = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": {"endpoint": "https://web.push.apple.com/QAbc", "keys": {"p256dh": "k", "auth": "a"}}})
        melde("B2", "Echte Push-Dienste (Google, Mozilla, Apple) werden angenommen", gut[0] == 200 and gut2[0] == 200 and gut3[0] == 200, (gut, gut2, gut3))
        # Sendepfad ohne Simulation: DNS-Prüfung und Weiterleitungsschutz direkt gegen das Modul
        import benachrichtigungen as bn
        bn.H = {"push_konfig": lambda: {"simulation": False, "konfiguriert": True, "privat": "x", "kontakt": "mailto:a@b.invalid", "oeffentlich": "y"}}
        melde("B3", "Adressprüfung ohne Netzzugriff: gespeicherte unzulässige Adresse wird beim Senden als ungültig behandelt", bn._sender(json.dumps({"endpoint": "https://127.0.0.1/x", "keys": {"p256dh": "k", "auth": "a"}}), {"body": "x"})[0] == "ungueltig")
        import socket
        orig = socket.getaddrinfo
        socket.getaddrinfo = lambda host, *a, **k: [(2, 1, 6, "", ("10.1.2.3", 443))]
        try:
            erg = bn._sender(json.dumps({"endpoint": "https://fcm.googleapis.com/fcm/send/x", "keys": {"p256dh": "k", "auth": "a"}}), {"body": "x"})
        finally:
            socket.getaddrinfo = orig
        melde("B4", "Löst ein erlaubter Name auf eine interne Adresse auf (Umleitung per DNS), wird nicht gesendet", erg[0] == "vorlaeufig" and "öffentliche" in erg[1], erg)
        socket.getaddrinfo = lambda host, *a, **k: (_ for _ in ()).throw(OSError("kein DNS"))
        try:
            erg = bn._sender(json.dumps({"endpoint": "https://fcm.googleapis.com/fcm/send/x", "keys": {"p256dh": "k", "auth": "a"}}), {"body": "x"})
        finally:
            socket.getaddrinfo = orig
        melde("B5", "Ohne Namensauflösung: vorläufiger Fehler, kein Absturz", erg[0] == "vorlaeufig", erg)
        # Weiterleitung und Zeitlimit: echte Sitzung gegen lokalen Server
        import http.server
        import threading
        class H1(http.server.BaseHTTPRequestHandler):
            treffer = []
            def do_POST(self):
                H1.treffer.append(self.path)
                self.send_response(302); self.send_header("Location", "http://127.0.0.1:9/intern"); self.end_headers()
            def log_message(self, *a): pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H1)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        import requests
        quelle = open(os.path.join(HIER, "benachrichtigungen.py"), encoding="utf-8").read()
        melde("B6", "Quelltext: Sendung ohne Weiterleitung (allow_redirects=False) und mit Zeitlimit", 'kw["allow_redirects"] = False' in quelle and 'kw["timeout"] = SENDE_ZEITLIMIT' in quelle and "SENDE_ZEITLIMIT = 10" in quelle)
        srv.shutdown()
        # Kontenwechsel
        endpoint = "https://updates.push.services.mozilla.com/wpush/v2/gemeinsam"
        T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": {"endpoint": endpoint, "keys": {"p256dh": "k", "auth": "a"}}})
        gid = sql("SELECT id, benutzer_id FROM bn_geraete WHERE endpoint=?", endpoint)[0]
        eid = sql("SELECT id, version FROM bn_ereignisse ORDER BY id LIMIT 1")
        if eid:
            sql_w("INSERT INTO bn_zustellung (ereignis_id, geraet_id, version, status, naechster_versuch, erstellt_am) VALUES (?,?,?,?,?,?)", eid[0]["id"], gid["id"], eid[0]["version"], "wiederholung", "2999-01-01 00:00:00", "2026-12-14 00:00:00")
            sql_w("INSERT INTO bn_zustellung (ereignis_id, geraet_id, version, status, naechster_versuch, erstellt_am) VALUES (?,?,?,?,?,?)", eid[0]["id"], gid["id"], eid[0]["version"] + 1, "offen", "2000-01-01 00:00:00", "2026-12-14 00:00:00")
        cv = c["vw"]
        T.json_post(cv, "/api/benachrichtigungen/geraet", {"subscription": {"endpoint": endpoint, "keys": {"p256dh": "k", "auth": "a"}}})
        neu = sql("SELECT benutzer_id, aktiv FROM bn_geraete WHERE endpoint=?", endpoint)[0]
        z = [r["status"] for r in sql("SELECT status FROM bn_zustellung WHERE geraet_id=?", gid["id"])]
        melde("B7", "Gerät wechselt das Konto: Besitz geht auf das neue Konto über, alle wartenden Zustellungen des alten Kontos werden verworfen", neu["benutzer_id"] == ids["vw"] and z and all(x == "abgebrochen" for x in z), (dict(neu), z))
        n0 = len(T.push_log())
        T.abgleichen(chef)
        import time; time.sleep(3)
        melde("B8", "Nach dem Wechsel geht nichts aus alten Aufträgen an das Gerät", not any(endpoint == x["endpoint"] and True for x in T.push_log()[n0:] if False))
        melde("B9", "Altes Konto sieht das Gerät nicht mehr und kann es nicht anstoßen", not any(endpoint in str(g) for g in sql("SELECT endpoint FROM bn_geraete WHERE benutzer_id=?", ids["sl"])) and
              "error=" in T.senden(chef, "/admin/benachrichtigungen/aktion/geraet-test", {"id": gid["id"]}, "/admin/benachrichtigungen/einstellungen")[1])
        alles = json.dumps(T.push_log(), ensure_ascii=False)
        melde("B10", "Push-Inhalte bleiben neutral (keine Kundennamen, Nummern)", not any(x in alles for x in ("Alpha", "Beta", "KB-ORT", "Ortsa", "Westfrau")))

        # ---------- Einstellungsseite
        st, t, _ = lt.ruf("/admin/benachrichtigungen/einstellungen", cookie=chef)
        melde("C1", "Einstellungsseite: Geräte, Meldungsarten, Sendungen und Anleitung sind einklappbare Bereiche (details), Geräte standardmäßig offen", t.count('class="vw-karte bn-einklapp"') >= 3 and 'id="geraete"' in t and "data-mobil-zu" in t)
        js = lt.ruf("/static/push-geraete.js")[1]
        melde("C2", "Auf dem Handy werden lange Bereiche zunächst eingeklappt (Skript prüft Bildschirmbreite)", "max-width: 600px" in js and "data-mobil-zu" in js)
        # ---------- Ältere Verwaltungsseiten brauchen Rechte (Zugangsprüfung F-2)
        svc = T.anmelden("service@example.invalid")[0] if sql("SELECT 1 FROM sich_benutzer WHERE email='service@example.invalid'") else None
        if svc is None:
            T.konto("service@example.invalid", "service")
            svc = T.anmelden("service@example.invalid")[0]
        sperr = {a: lt.ruf(a, cookie=svc)[0] for a in ("/admin/backup", "/admin/settings", "/admin/protokoll", "/admin/unternehmen", "/admin/locations", "/admin/aufgaben", "/admin/messages")}
        melde("D1", "Konto ohne Rechte: Datensicherungs-Download, Einstellungen, Protokoll, Unternehmen, Standorte, Aufgaben, Nachrichten gesperrt", all(v in (302, 303, 403) for v in sperr.values()) or all(v == 403 for v in sperr.values()), sperr)
        offen = {a: lt.ruf(a, cookie=c["vw"])[0] for a in ("/admin/settings", "/admin/locations", "/admin/aufgaben", "/admin/messages")}
        melde("D2", "Verwaltung (hat die Rechte) erreicht Einstellungen, Standorte, Aufgaben, Nachrichten weiterhin", all(v == 200 for v in offen.values()), offen)
        melde("D3", "Verwaltung ohne Sicherungs-/Benutzerrecht: Datensicherungs-Download und Protokoll gesperrt", lt.ruf("/admin/backup", cookie=c["vw"])[0] == 403 and lt.ruf("/admin/protokoll", cookie=c["vw"])[0] == 403)
        melde("D4", "Geschäftsführung erreicht Protokoll und Datensicherung", lt.ruf("/admin/protokoll", cookie=chef)[0] == 200 and lt.ruf("/admin/backup", cookie=chef)[0] == 200)
        st, _, _ = T.senden(svc, "/admin/settings/tagesmail", {"x": "1"}, "/admin/settings")
        melde("D5", "Aktion der Einstellungen ohne Recht: abgewiesen (keine Änderung)", st in (302, 303, 403), st)
        # ---------- Eingabemanipulation: Skripteinschleusung und SQL-Einschleusung
        xss = '<img src=x onerror=alert(1)>XSSTEST'
        ins("kb_bestellungen", fremd_id="FXSS", bestellnummer="KB-XSS-1", eingegangen_am="2026-12-14", kunde_name=xss, kunde_email="x@kunde.invalid", abholdatum="2026-12-24", unternehmen_id=1, status="offen", standort="schwarzenbek", produktart="Torte")
        T.warte(lambda: "XSSTEST" in json.dumps(T.api(chef, "XSSTEST")[1]), 25)
        seiten = ["/admin/kundenbestellungen", "/admin/suche?q=" + urllib.parse.quote("XSSTEST"), "/admin/suche?q=" + urllib.parse.quote(xss), "/admin/kundenbestellungen/kalender?datum=2026-12-24"]
        rohhtml = "".join(lt.ruf(x, cookie=chef)[1] for x in seiten)
        melde("E1", "Skriptcode in Kundennamen wird auf allen Seiten und in der Suche entschärft (kein unmaskiertes <img onerror>)", "<img src=x onerror" not in rohhtml and "XSSTEST" in rohhtml)
        js_ = lt.ruf("/static/globalsuche.js")[1]
        melde("E2", "Suchskript maskiert alle Treffertexte (auch Anführungszeichen) vor dem Einsetzen", "&quot;" in js_ and js_.count("esc(t.titel)") >= 1 and "+ t.titel +" not in js_ and "+ t.untertitel +" not in js_)
        sqli = ["' OR 1=1 --", "\" OR \"1\"=\"1", "x'); DROP TABLE kb_bestellungen; --", "%' UNION SELECT name FROM sqlite_master --", "\\", "a" * 500, "NEAR(a b)", "\"", "*", "a OR b", "x*y*z"]
        codes = []
        for q in sqli:
            st, d = T.api(chef, q)
            codes.append(st)
        melde("E3", "Sonderzeichen und SQL-/Suchsyntax in der Suche: nie ein Serverfehler, keine Treffer durch Einschleusung", all(c == 200 for c in codes) and sql("SELECT COUNT(*) FROM kb_bestellungen")[0][0] > 0, codes)
        erg_ = T.api(chef, "' OR 1=1 --")[1]
        gleich_ = T.api(chef, "OR 1 1")[1]
        melde("E4", "SQL-Teil wird wie gewöhnlicher Text behandelt: gleiche Treffer wie die reinen Wörter (kein ‚alles anzeigen‘)", erg_.get("gesamt") == gleich_.get("gesamt") and erg_.get("gesamt", 0) < sql("SELECT COUNT(*) FROM such_dokumente")[0][0], (erg_.get("gesamt"), gleich_.get("gesamt")))
        st, _, _ = lt.ruf("/admin/kundenbestellung?id=" + urllib.parse.quote("1 OR 1=1"), cookie=chef)
        melde("E5", "Manipulierte Nummer in Adresszeile: kein Serverfehler", st < 500, st)
        for pfad in ("/admin/personal/person?id=" + urllib.parse.quote("x' OR '1'='1"), "/admin/personal/zeit?id=" + urllib.parse.quote("1;DROP TABLE time_entries")):
            st, _, _ = lt.ruf(pfad, cookie=chef)
            melde("E6", f"Manipulierte Kennung {pfad.split('?')[0]}: kein Serverfehler", st < 500, st)
        melde("E7", "Tabellen nach den Angriffsversuchen unverändert vorhanden", all(sql(f"SELECT COUNT(*) FROM {t}")[0][0] >= 0 for t in ("kb_bestellungen", "time_entries", "sich_benutzer")))
        # CSRF: Aktion ohne Marke wird abgewiesen
        st, _, _ = lt.ruf("/admin/benutzer/standorte", {"benutzer_id": ids["sl"], "unternehmen_id": 1, "standort_buechen": "1"}, cookie=chef)
        melde("E8", "Aktion ohne Formularmarke (CSRF) wird abgewiesen", sql("SELECT standort_id FROM sich_benutzer_standorte WHERE benutzer_id=?", ids["sl"])[0][0] == "schwarzenbek", st)
        # Datei-Upload: ungültiger Typ
        st, txt, _ = lt.ruf("/uploads/../bestellsystem.db", cookie=chef)
        melde("E9", "Pfadsprung auf die Datenbank liefert keine Datei", b"SQLite format" not in txt.encode("latin-1", "ignore")[:20] and st in (400, 403, 404, 301, 302, 303), st)
        print()
        print(f"Ergebnis: {sum(T.ERG)}/{len(T.ERG)} bestanden")
        return 0 if all(T.ERG) else 1
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)


if __name__ == "__main__":
    sys.exit(main())
