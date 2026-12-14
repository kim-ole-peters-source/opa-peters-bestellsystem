#!/usr/bin/env python3
"""AP12: Bildschirmfotos der neuen Oberfläche mit künstlichen Daten (Suche, Glocke, Meldungen, Einstellungen, Geräte, Handy).

Aufruf:  python3 werkzeuge/ap12_bildschirmfotos.py <Zielordner>
"""
import os
import shutil
import signal
import sys
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
os.environ.setdefault("LASTTEST_PORT", "8799")
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402


def main():
    ziel = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ap12/fotos"
    os.makedirs(ziel, exist_ok=True)
    T.DATEN = "/tmp/op-ap12-fotos"
    T.DB = T.DATEN + "/bestellsystem.db"
    T.BH = T.DATEN + "/buchhaltung/buchhaltung.db"
    shutil.rmtree(T.DATEN, ignore_errors=True)
    os.makedirs(T.DATEN)
    lt.DATEN = T.DATEN
    lt.NOTZUGANG = ""
    umg = {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""}
    pr = lt.starten(HIER, T.DATEN, umg)
    try:
        schl = open(T.DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.warte(lambda: T.sql("SELECT 1 FROM bn_meta WHERE schluessel='erstabgleich:1'"), 30)
        T.warte(lambda: T.sql("SELECT 1 FROM such_meta WHERE schluessel='stand:1'"), 30)
        T.seed()
        import sicherung as sic
        sic.init(T.DATEN, {"bestellsystem": T.DB, "buchhaltung": T.BH})
        from datetime import datetime, timedelta
        sic._historie_ergaenzen({"id": "test-fehler", "zeit": (datetime.now() + timedelta(minutes=5)).isoformat(), "nr": 99, "art": "manuell", "durch": "Test", "erfolg": False, "fehler": "Test", "extern_status": "nicht_eingerichtet"})
        T.sql_w("INSERT INTO sich_protokoll (zeit, wer, unternehmen_id, bereich, objekt, was, quelle) VALUES (?,?,?,?,?,?,?)", datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "Notfallzugang", 1, "sicherheit", "notzugang", "Notfallzugang benutzt", "notzugang-pin")
        T.warte(lambda: T.ereignis("kundenbestellung_neu"), 20)
        T.abgleichen(chef)
        for name, ep in (("iphone", "ok"), ("macbook", "ok"), ("alt", "gone")):
            T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": T.sub(name, ep)})
        T.senden(chef, "/admin/benachrichtigungen/aktion/gelesen", {"id": T.ereignis("kundenbestellung_neu")[0]["id"]}, "/admin/benachrichtigungen")
        gid = T.sql("SELECT id FROM bn_geraete WHERE endpoint LIKE '%/iphone'")[0]["id"]
        T.senden(chef, "/admin/benachrichtigungen/aktion/geraet-test", {"id": gid}, "/admin/benachrichtigungen/einstellungen")
        time.sleep(4)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

            def foto(name, pfad, breite, hoehe, voll=False, vorher=None):
                ctx = b.new_context(viewport={"width": breite, "height": hoehe}, device_scale_factor=1, is_mobile=breite < 600, has_touch=breite < 1000)
                ctx.add_cookies([{"name": "admin", "value": chef.split("=", 1)[1], "url": lt.BASIS}])
                pg = ctx.new_page()
                pg.goto(lt.BASIS + pfad, wait_until="networkidle")
                if vorher:
                    vorher(pg)
                    time.sleep(1.2)
                pg.screenshot(path=os.path.join(ziel, name), full_page=voll)
                ctx.close()

            tippen = lambda text: (lambda pg: (pg.click("#gsuche"), pg.keyboard.type(text, delay=60)))
            foto("01_globale_suche_tippen.png", "/admin", 1440, 900, vorher=tippen("Mül"))
            foto("02_suchergebnisse_gruppiert.png", "/admin", 1440, 900, vorher=tippen("RE-2026"))
            foto("02b_suchseite_alle_treffer.png", "/admin/suche?q=m%C3%BCller", 1440, 900, voll=True)
            foto("03_glocke_mit_zaehler.png", "/admin", 1440, 420)
            foto("04_meldungen_uebersicht.png", "/admin/benachrichtigungen", 1440, 900, voll=True)
            foto("05_persoenliche_einstellungen.png", "/admin/benachrichtigungen/einstellungen", 1440, 900, voll=True)
            foto("06_geraeteverwaltung.png", "/admin/benachrichtigungen/einstellungen#geraete", 1440, 900, voll=True)
            foto("07_handy_suche.png", "/admin", 390, 844, vorher=tippen("Mül"))
            foto("08_handy_meldungen.png", "/admin/benachrichtigungen", 390, 844, voll=True)
            foto("09_handy_einstellungen.png", "/admin/benachrichtigungen/einstellungen", 390, 844, voll=True)
            foto("10_ipad_meldungen.png", "/admin/benachrichtigungen", 820, 1180)
            b.close()
        print("Bildschirmfotos in", ziel, sorted(os.listdir(ziel)))
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)


if __name__ == "__main__":
    main()
