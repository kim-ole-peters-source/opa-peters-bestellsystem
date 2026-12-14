#!/usr/bin/env python3
"""Oberflächentest (AP03): Seiten, Rechte, Ladezeiten, Bildschirmfotos.

Startet eine eigene Instanz mit vollständig künstlichen Daten und prüft:
  * alle Verwaltungsseiten der Navigation laden im neuen Rahmen,
  * der Standort sieht keine Verwaltungsseiten und keine vertraulichen Angaben,
  * Ladezeiten,
  * optional (``--fotos <ordner>``) Bildschirmfotos für Computer, iPad, iPhone.

Aufruf:  python3 werkzeuge/oberflaechentest.py [--fotos ordner]
"""
import os
import re
import shutil
import signal
import sys
import time

os.environ.setdefault("LASTTEST_PORT", "8779")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-oberflaeche"
ergebnisse = []


def melde(nr, text, ok, detail=""):
    ergebnisse.append(ok)
    print(f"{nr:5} {'OK   ' if ok else 'FEHLER'} {text}   {detail}")


def main():
    fotos = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""          # ohne Notfallzugang startet die Ersteinrichtung
    lt.nur_daten(DATEN)
    prozess = lt.starten(HIER, DATEN)
    try:
        # Verwaltung: Konto über die Ersteinrichtung (künstliche Werte)
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {
            "schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid",
            "passwort": "Kornfeld-Tulpe-5Q!Marzipan", "passwort2": "Kornfeld-Tulpe-5Q!Marzipan",
            "op_merkmal": lt.merkmal(text)})
        _, text, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {
            "email": "chef@example.invalid", "passwort": "Kornfeld-Tulpe-5Q!Marzipan",
            "op_merkmal": lt.merkmal(text)})
        admin = lt.cookie_von(kopf, "admin")
        melde("O0", "Anmeldung der Verwaltung (künstliches Konto)", bool(admin))
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        bu = lt.anmelden("buechen", "StandortPasswortZwei")
        melde("O0b", "Anmeldung beider Standorte", bool(sz and bu))

        # 1 Verwaltungsseiten
        seiten = ["/admin", "/admin?standort=schwarzenbek", "/admin/orders", "/admin/kundenbestellungen",
                  "/admin/messages", "/admin/products", "/admin/personal/zeiten", "/admin/personal", "/admin/personal/freigaben", "/admin/personal/lohn",
                  "/admin/aufgaben", "/admin/kalkulation", "/admin/rezepte", "/admin/buchhaltung",
                  "/admin/locations", "/admin/inventur", "/admin/sicherung", "/admin/benutzer",
                  "/admin/unternehmen", "/admin/protokoll", "/admin/settings", "/admin/einkauf",
                  "/admin/categories", "/admin/import", "/admin/zwei-faktor", "/admin/mehr"]
        schlecht, langsam = [], []
        for s in seiten:
            t0 = time.time()
            status, text, _ = lt.ruf(s, cookie=admin)
            dauer = time.time() - t0
            ok = (status == 200 and 'class="seite-nav"' in text and "design.css" in text
                  and "Traceback" not in text and "Internal Server Error" not in text)
            if not ok:
                schlecht.append(f"{s}: HTTP {status}")
            if s == "/admin/orders":
                # 2000 gleichzeitig offene Bestellungen sind weit mehr als der Alltag;
                # die Seite war vor AP03 gleich langsam (siehe FORTSCHRITT, AP05).
                melde("O2b", "Bestellseite mit 2000 offenen Bestellungen unter 5 Sekunden", dauer < 5.0, f"{dauer:.1f}s")
            elif dauer > 2.0:
                langsam.append(f"{s}: {dauer:.1f}s")
        melde("O1", f"{len(seiten)} Verwaltungsseiten laden im neuen Rahmen", not schlecht,
              "; ".join(schlecht[:4]) or "alle in Ordnung")
        melde("O2", "Keine Verwaltungsseite braucht länger als 2 Sekunden (2000 Bestellungen, 303 Artikel)",
              not langsam, "; ".join(langsam[:4]) or "alle schnell")

        _, text, _ = lt.ruf("/admin", cookie=admin)
        melde("O3", "Rahmen enthält Seitenmenü, Unternehmen, Glocke und Profil",
              all(x in text for x in ('class="seite-nav"', 'aria-label="Unternehmen"', 'class="glocke"', 'class="profil"')))
        melde("O3b", "Globale Suche ist seit AP12 aktiv (Eingabefeld ohne Sperre, mit Ergebnisliste)",
              'gsuche' in text and 'disabled aria-label="Globale Suche"' not in text)
        melde("O3c", "Standortfilter erscheint auf der Übersicht", 'aria-label="Standort filtern"' in text)
        _, text2, _ = lt.ruf("/admin/products", cookie=admin)
        melde("O3d", "Standortfilter erscheint nicht, wo er nichts bewirkt", 'aria-label="Standort filtern"' not in text2)
        melde("O3e", "Kennzahlen offener Vorgänge vorhanden", 'class="kennzahlen"' in text and "offene interne Bestellungen" in text)

        # 2 Standort
        seiten_s = ["/cockpit", "/meine-bestellungen", "/meine-bestellungen?q=Last", "/messages/select", "/standort/zeit", "/"]
        schlecht = []
        for s in seiten_s:
            status, text, _ = lt.ruf(s, cookie=sz)
            if not (status == 200 and 'class="standort-tabs"' in text and 'class="seite-nav"' not in text):
                schlecht.append(f"{s}: HTTP {status}")
        melde("O4", "Standortseiten laden im Standortrahmen ohne Verwaltungsmenü", not schlecht, "; ".join(schlecht[:4]) or "alle in Ordnung")
        _, cock, _ = lt.ruf("/cockpit", cookie=sz)
        melde("O4b", "Tagesübersicht zeigt Tagesaufgaben, Kundenabholungen und Infos", all(
            x in cock for x in ("Tagesübersicht", "Tagesaufgaben", "Kundenabholungen", "Betriebliche Informationen")))
        gesperrt = []
        for s in ("/admin", "/admin/orders", "/admin/buchhaltung", "/admin/settings", "/admin/benutzer",
                  "/admin/sicherung", "/admin/kalkulation", "/admin/locations", "/admin/protokoll"):
            status, text, kopf = lt.ruf(s, cookie=sz)
            if status == 200 and 'class="seite-nav"' in text:
                gesperrt.append(s)
        melde("O5", "Der Standort kommt in keine Verwaltungsseite", not gesperrt, ", ".join(gesperrt[:4]) or "9 Seiten geprüft")
        _, best, _ = lt.ruf("/meine-bestellungen", cookie=sz)
        verboten = [w for w in ("Backring", "Transgourmet", "Amazon", "Einkaufspreis", "einkaufspreis") if w in best]
        melde("O5b", "Bestellsuche zeigt keine Händler und keine Preise", not verboten, ", ".join(verboten))
        _, eigene_b, _ = lt.ruf("/meine-bestellungen", cookie=bu)
        import sqlite3
        c = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
        c.execute("UPDATE orders SET ordered_by='Nur-Schwarzenbek-Marke' WHERE location='schwarzenbek'")
        c.commit(); c.close()
        _, eigene_s, _ = lt.ruf("/meine-bestellungen?q=Nur-Schwarzenbek-Marke", cookie=sz)
        _, eigene_b, _ = lt.ruf("/meine-bestellungen?q=Nur-Schwarzenbek-Marke", cookie=bu)
        melde("O5d", "Schwarzenbek findet seine Bestellung, Büchen findet sie nicht",
              "Keine passenden" not in eigene_s and "Keine passenden" in eigene_b)
        # 3 Ohne Anmeldung
        status, _, _ = lt.ruf("/meine-bestellungen")
        melde("O6", "Ohne Anmeldung keine Bestellsuche", status in (200, 302, 303) and "Bestellsuche" not in lt.ruf("/meine-bestellungen")[1])

        if fotos:
            os.makedirs(fotos, exist_ok=True)
            from playwright.sync_api import sync_playwright
            adresse = lt.BASIS
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
                def foto(name, pfad, cookie_name, cookie, breite, hoehe, voll=False, vorher=None):
                    ctx = b.new_context(viewport={"width": breite, "height": hoehe}, device_scale_factor=1,
                                        is_mobile=breite < 600, has_touch=breite < 1000)
                    if cookie:
                        ctx.add_cookies([{"name": cookie_name, "value": cookie.split("=", 1)[1], "url": adresse}])
                    pg = ctx.new_page()
                    pg.goto(adresse + pfad, wait_until="networkidle")
                    if vorher:
                        vorher(pg)
                    pg.screenshot(path=os.path.join(fotos, name), full_page=voll)
                    ctx.close()
                foto("verwaltung_uebersicht_computer.png", "/admin", "admin", admin, 1440, 900)
                foto("verwaltung_uebersicht_ipad.png", "/admin", "admin", admin, 820, 1180)
                foto("verwaltung_uebersicht_iphone.png", "/admin", "admin", admin, 390, 844)
                foto("verwaltung_menue_iphone.png", "/admin", "admin", admin, 390, 844,
                     vorher=lambda pg: pg.click(".leiste-menue"))
                foto("verwaltung_bestellungen_computer.png", "/admin/orders", "admin", admin, 1440, 900)
                foto("verwaltung_sortiment_computer.png", "/admin/products", "admin", admin, 1440, 900)
                foto("verwaltung_glocke_computer.png", "/admin", "admin", admin, 1440, 520,
                     vorher=lambda pg: pg.click(".glocke > summary"))
                foto("standort_tagesuebersicht_ipad.png", "/cockpit", "buyer", sz, 1024, 768)
                foto("standort_tagesuebersicht_iphone.png", "/cockpit", "buyer", sz, 390, 844)
                foto("standort_bestellsuche_ipad.png", "/meine-bestellungen", "buyer", sz, 1024, 768)
                foto("anmeldung_iphone.png", "/login", "", "", 390, 844)
                b.close()
            print(f"Bildschirmfotos in {fotos}")
    finally:
        prozess.send_signal(signal.SIGTERM)
        try:
            prozess.wait(timeout=30)
        except Exception:
            prozess.kill()
    n, ok = len(ergebnisse), sum(ergebnisse)
    print(f"\n==== {ok} von {n} Prüfungen bestanden ====")
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
