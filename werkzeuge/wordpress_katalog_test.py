#!/usr/bin/env python3
"""Produktübersicht mit Schnellauswahl im echten Browser, WooCommerce nachgebaut. Optional: --fotos ORDNER, --bilder ORDNER"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

HIER = os.path.dirname(os.path.abspath(__file__))
BASIS = "http://127.0.0.1:8793"
OK = N = 0


def pruefe(nr, text, b, d=""):
    global OK, N
    N += 1
    OK += bool(b)
    print(f"  {'OK    ' if b else 'FEHLER'} {nr} {text}" + ("" if b else f"  [{d}]"))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--fotos")
    a.add_argument("--bilder", default="")
    a = a.parse_args()
    korb = tempfile.NamedTemporaryFile(delete=False).name

    def inhalt():
        return [json.loads(z) for z in open(korb)]

    def senden(**d):
        with urllib.request.urlopen(BASIS + "/?wc-ajax=opk_hinzufuegen", urllib.parse.urlencode(d).encode()) as r:
            return json.load(r)
    p = subprocess.Popen(["php", "-S", "127.0.0.1:8793", os.path.join(HIER, "wordpress_katalog_seite.php")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={**os.environ, "KORB": korb, "BILDER": a.bilder, "PHP_CLI_SERVER_WORKERS": "4", "NO_PROXY": "127.0.0.1"})
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(BASIS + "/katalog.css")
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium"))
            s = br.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
            meldungen = []
            s.on("pageerror", lambda e: meldungen.append(str(e)))
            s.goto(BASIS)
            namen = s.locator(".opk-kachel h3").all_inner_texts()
            pruefe("K1", "alle 16 bestellbaren Torten, ohne Dublette, ohne Obergrenze von 12", len(namen) == 16 == len(set(namen)) and "Vanille Erdbeere" in namen and "Waldbeere – Nougat" in namen, namen)
            pruefe("K2", "Saison, versteckt und Hochzeit nicht gelistet", not {"Weihnachtstorte", "Versteckt", "Hochzeitstorte"} & set(namen))
            pruefe("K3", "Sonderzeichen im Namen sicher dargestellt", 'Mango <Maracuja> & "Kokos"' in namen)
            pruefe("K4", "Direktwege zu allen vier Kategorien, aktuelle markiert", s.locator(".opk-wege a").evaluate_all("l=>l.map(a=>a.getAttribute('href'))") == ["/eistorten/", "/eispralinen/", "/eisvitrinen/", "/eistonne/"]
                   and s.locator(".opk-wege [aria-current]").inner_text() == "Eistorten")
            pruefe("K5", "ausverkauft bleibt sichtbar ohne Kaufknopf; „beliebige“ Größe führt zur Produktseite", s.locator(".opk-kachel", has_text="Ausverkauft").locator(".opk-knopf").count() == 0
                   and s.locator(".opk-kachel", has_text="Beliebige").locator("[data-opk-waehlen]").count() == 0)
            if a.fotos:
                os.makedirs(a.fotos, exist_ok=True)
                s.screenshot(path=a.fotos + "/uebersicht.png")
            erste = s.locator(".opk-kachel").first.locator(".opk-knopf")
            erste.focus()
            s.keyboard.press("Enter")
            d = s.locator("dialog")
            kaufen = d.locator("[data-opk-kaufen]")
            pruefe("K6", "Schnellauswahl per Tastatur; keine Größe vorausgewählt, Kaufen gesperrt", d.is_visible() and d.locator("input:checked").count() == 0 and kaufen.is_disabled())
            pruefe("K7", "Personenzahl und Preis je Größe", d.locator("fieldset label").all_inner_texts()[1].split("\n") == ["20 cm", "8–12 Personen", "45,00 €"], d.locator("fieldset label").all_inner_texts())
            d.get_by_text("20 cm").click()
            d.get_by_label("Menge erhöhen").click()
            pruefe("K8", "Preis folgt Größe und Menge", "90,00 €" in kaufen.inner_text(), kaufen.inner_text())
            if a.fotos:
                s.screenshot(path=a.fotos + "/schnellauswahl.png")
            for _ in range(14):
                s.keyboard.press("Tab")
            pruefe("K9", "Tastaturfokus erreicht die Seite dahinter nicht", s.evaluate("document.activeElement===document.body||!!document.activeElement.closest('dialog')"))
            s.keyboard.press("Escape")
            pruefe("K10", "Escape schließt, Fokus zurück am Auslöser, Seite wieder scrollbar", not d.is_visible() and erste.evaluate("e=>e===document.activeElement") and not s.evaluate("document.documentElement.classList.contains('opk-offen')"))
            s.evaluate("document.cookie='langsam=1'; window.ereignisse=0; document.addEventListener('opk:hinzugefuegt',()=>ereignisse++)")
            s.evaluate("window.scrollTo(0,200)")
            hoehe = s.evaluate("scrollY")
            erste.click()
            d.get_by_text("20 cm").click()
            d.locator("[data-opk-menge]").fill("2")
            kaufen.dblclick()
            s.locator("[data-opk-status] a").wait_for()
            pruefe("K11", "Doppelklick legt genau einmal die richtige Größe und Menge in den Korb", inhalt() == [[500, 2, 5002, {"attribute_pa_groesse": "20-cm"}]], inhalt())
            pruefe("K12", "ohne Neuladen und ohne Sprung; Rückmeldung mit Link zum Warenkorb", s.evaluate("ereignisse") == 1 and abs(s.evaluate("scrollY") - hoehe) < 120
                   and "2 × Waldbeere – Nougat (20 cm)" in s.locator("[data-opk-status]").inner_text(), s.evaluate("scrollY"))
            erste.click()
            d.get_by_text("15 cm").click()
            d.locator("[data-opk-menge]").fill("4")
            kaufen.click()
            s.wait_for_function("document.querySelector('[data-opk-fehler]').textContent")
            pruefe("K13", "Ablehnung durch eine Regel der Webseite: Grund sichtbar, Auswahl bleibt, alter Hinweis nicht vermischt", d.locator("[data-opk-fehler]").inner_text() == "Höchstens 3 Stück an diesem Tag." and d.is_visible() and len(inhalt()) == 1)
            s.route("**/?wc-ajax*", lambda r: r.abort())
            d.locator("[data-opk-menge]").fill("1")
            kaufen.click()
            s.wait_for_function("document.querySelector('[data-opk-fehler]').textContent.includes('Verbindung')")
            pruefe("K14", "Verbindungsabbruch: ehrliche Meldung, erneuter Versuch möglich", kaufen.is_enabled())
            s.unroute("**/?wc-ajax*")
            d.locator("[data-opk-zu]").click()
            zweite = s.locator(".opk-kachel", has_text="Baklava")
            zweite.locator(".opk-knopf").click()
            d.get_by_text("15 cm").click()
            d.locator("[data-opk-menge]").fill("3")
            zu_viel = kaufen.is_disabled()
            pruefe("K15", "nicht verfügbare Größe gesperrt, Höchstmenge beachtet", d.locator("input[type=radio]").nth(1).is_disabled() and zu_viel)
            s.keyboard.press("Escape")
            feld = s.get_by_label("Für wie viele Personen?")
            feld.fill("10")
            sicht = s.locator(".opk-kachel:visible h3").all_inner_texts()
            pruefe("K16", "Filter: nur belegt passende Produkte, Größe genannt, ohne Angaben nicht geraten", "Vanille Erdbeere" not in sicht and len(sicht) == 14 and "Passt für 10: 20 cm" in s.locator(".opk-kachel").first.inner_text(), sicht)
            if a.fotos:
                s.evaluate("scrollTo(0,0)")
                s.screenshot(path=a.fotos + "/filter.png")
            erste.click()
            pruefe("K17", "Filter schlägt vor, wählt aber keine Größe", "passt für 10" in d.inner_text() and d.locator("input:checked").count() == 0)
            s.keyboard.press("Escape")
            feld.fill("12")
            pruefe("K18", "Grenzwert 12 passt zu beiden Größen", "20 cm, 25 cm" in s.locator(".opk-kachel").first.inner_text())
            feld.fill("300")
            leer = "keine einzelne passende Größe" in s.locator("[data-opk-status]").inner_text()
            s.get_by_text("Filter zurücksetzen", exact=True).click()
            pruefe("K19", "kein Treffer wird erklärt; Zurücksetzen zeigt alles", leer and s.locator(".opk-kachel:visible").count() == 16)
            s.goto(BASIS + "/?ohne=1")
            pruefe("K20", "ohne Angaben der Zentrale: kein Filter, keine Personenzahlen, Kauf möglich", s.locator("[data-opk-personen]").count() == 0 and s.locator("[data-opk-waehlen]").count() == 14 and "Personen" not in s.locator(".opk-liste").inner_text())
            s.goto(BASIS + "/?kategorie=eispralinen")
            pruefe("K21", "Pralinen führen zur Produktseite mit Sortenwahl", s.locator(".opk-kachel .opk-knopf").get_attribute("href") == "/produkt/600/" and s.locator("[data-opk-waehlen]").count() == 0)
            breit = []
            for w in (320, 390, 768):
                h = br.new_page(viewport={"width": w, "height": 700}, device_scale_factor=2)
                h.goto(BASIS)
                breit.append(h.evaluate("document.documentElement.scrollWidth"))
                if a.fotos and w == 390:
                    h.screenshot(path=a.fotos + "/telefon.png")
                h.locator("[data-opk-waehlen]").first.click()
                h.locator("dialog").get_by_text("25 cm").click()
                breit.append(h.evaluate("document.querySelector('dialog').scrollWidth"))
                h.locator("[data-opk-kaufen]").scroll_into_view_if_needed()
                if a.fotos and w != 768:
                    h.screenshot(path=f"{a.fotos}/telefon-auswahl-{w}.png")
                klein = h.evaluate("[...document.querySelectorAll('dialog button,dialog fieldset label,.opk-knopf')].filter(e=>{let r=e.getBoundingClientRect();return r.width&&(r.height<44||r.width<44)}).length")
                breit.append(klein * 9999)
                h.close()
            pruefe("K22", "320, 390 und 768 Pixel: kein Querscrollen, Tippflächen mindestens 44 Pixel", all(x <= g for x, g in zip(breit, (320, 320, 0, 390, 390, 0, 768, 768, 0))), breit)
            o = br.new_context(java_script_enabled=False).new_page()
            o.goto(BASIS)
            pruefe("K23", "ohne JavaScript: Knopf führt zur Produktseite, kein toter Filter", o.locator(".opk-knopf").first.get_attribute("href") == "/produkt/500/" and not o.locator(".opk-filter").is_visible())
            pruefe("K24", "keine JavaScript-Fehler", not meldungen, meldungen)
            br.close()
        vorher = len(inhalt())
        antworten = [senden(produkt=x, menge=m) for x, m in ((5201, 1), (520, 1), (5231, 1), (500, 1), (99999, 1), (5001, 0), (5001, -1), (5001, "1.5"), (5001, 1000), ("abc", 1))]
        pruefe("K25", "direkte Anfragen: Saisonsperre am Produkt gilt auch für jede Größe, alles Ungültige abgelehnt", all("fehler" in x for x in antworten) and len(inhalt()) == vorher, antworten)
    finally:
        p.terminate()
        p.wait(timeout=10)
        os.unlink(korb)
    print(f"{OK}/{N}")
    return 0 if OK == N else 1


if __name__ == "__main__":
    sys.exit(main())
