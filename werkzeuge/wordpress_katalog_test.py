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
            namen = s.locator(".opkat-kachel h3").all_inner_texts()
            pruefe("K1", "alle 16 bestellbaren Torten, ohne Dublette, ohne Obergrenze von 12", len(namen) == 16 == len(set(namen)) and "Vanille Erdbeere" in namen and "Waldbeere – Nougat" in namen, namen)
            pruefe("K2", "Saison, versteckt und Hochzeit nicht gelistet", not {"Weihnachtstorte", "Versteckt", "Hochzeitstorte"} & set(namen))
            pruefe("K3", "Sonderzeichen im Namen sicher dargestellt", 'Mango <Maracuja> & "Kokos"' in namen)
            pruefe("K4", "Direktwege zu allen vier Kategorien, aktuelle markiert", s.locator(".opkat-wege a").evaluate_all("l=>l.map(a=>a.getAttribute('href'))") == ["/eistorten/", "/eispralinen/", "/eisvitrinen/", "/eistonne/"]
                   and s.locator(".opkat-wege [aria-current]").inner_text() == "Eistorten")
            pruefe("K5", "ausverkauft bleibt sichtbar ohne Kaufknopf; „beliebige“ Größe führt zur Produktseite", s.locator(".opkat-kachel", has_text="Ausverkauft").locator(".opkat-knopf").count() == 0
                   and s.locator(".opkat-kachel", has_text="Beliebige").locator("[data-opkat-waehlen]").count() == 0)
            if a.fotos:
                os.makedirs(a.fotos, exist_ok=True)
                s.screenshot(path=a.fotos + "/uebersicht.png")
            erste = s.locator(".opkat-kachel").first.locator(".opkat-knopf")
            erste.focus()
            s.keyboard.press("Enter")
            d = s.locator("dialog")
            kaufen = d.locator("[data-opkat-kaufen]")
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
            pruefe("K10", "Escape schließt, Fokus zurück am Auslöser, Seite wieder scrollbar", not d.is_visible() and erste.evaluate("e=>e===document.activeElement") and not s.evaluate("document.documentElement.classList.contains('opkat-offen')"))
            s.evaluate("document.cookie='langsam=1'; window.ereignisse=0; document.addEventListener('opk:hinzugefuegt',()=>ereignisse++)")
            s.evaluate("window.scrollTo(0,200)")
            hoehe = s.evaluate("scrollY")
            erste.click()
            d.get_by_text("20 cm").click()
            d.locator("[data-opkat-menge]").fill("2")
            kaufen.dblclick()
            s.locator("[data-opkat-status] a").wait_for()
            pruefe("K11", "Doppelklick legt genau einmal die richtige Größe und Menge in den Korb", inhalt() == [[500, 2, 5002, {"attribute_pa_groesse": "20-cm"}]], inhalt())
            pruefe("K12", "ohne Neuladen und ohne Sprung; Rückmeldung mit Link zum Warenkorb", s.evaluate("ereignisse") == 1 and abs(s.evaluate("scrollY") - hoehe) < 120
                   and "2 × Waldbeere – Nougat (20 cm)" in s.locator("[data-opkat-status]").inner_text(), s.evaluate("scrollY"))
            erste.click()
            d.get_by_text("15 cm").click()
            d.locator("[data-opkat-menge]").fill("4")
            kaufen.click()
            s.wait_for_function("document.querySelector('[data-opkat-fehler]').textContent")
            pruefe("K13", "Ablehnung durch eine Regel der Webseite: Grund sichtbar, Auswahl bleibt, alter Hinweis nicht vermischt", d.locator("[data-opkat-fehler]").inner_text() == "Höchstens 3 Stück an diesem Tag." and d.is_visible() and len(inhalt()) == 1)
            s.route("**/?wc-ajax*", lambda r: r.abort())
            d.locator("[data-opkat-menge]").fill("1")
            kaufen.click()
            s.wait_for_function("document.querySelector('[data-opkat-fehler]').textContent.includes('Verbindung')")
            pruefe("K14", "Verbindungsabbruch: ehrliche Meldung, erneuter Versuch möglich", kaufen.is_enabled())
            s.unroute("**/?wc-ajax*")
            d.locator("[data-opkat-zu]").click()
            zweite = s.locator(".opkat-kachel", has_text="Baklava")
            zweite.locator(".opkat-knopf").click()
            d.get_by_text("15 cm").click()
            d.locator("[data-opkat-menge]").fill("3")
            zu_viel = kaufen.is_disabled()
            pruefe("K15", "nicht verfügbare Größe gesperrt, Höchstmenge beachtet", d.locator("input[type=radio]").nth(1).is_disabled() and zu_viel)
            s.keyboard.press("Escape")
            feld = s.get_by_label("Für wie viele Personen?")
            feld.fill("10")
            sicht = s.locator(".opkat-kachel:visible h3").all_inner_texts()
            pruefe("K16", "Filter: nur belegt passende Produkte, Größe genannt, ohne Angaben nicht geraten", "Vanille Erdbeere" not in sicht and len(sicht) == 14 and "Passt für 10: 20 cm" in s.locator(".opkat-kachel").first.inner_text(), sicht)
            if a.fotos:
                s.evaluate("scrollTo(0,0)")
                s.screenshot(path=a.fotos + "/filter.png")
            erste.click()
            pruefe("K17", "Filter schlägt vor, wählt aber keine Größe", "passt für 10" in d.inner_text() and d.locator("input:checked").count() == 0)
            s.keyboard.press("Escape")
            feld.fill("12")
            pruefe("K18", "Grenzwert 12 passt zu beiden Größen", "20 cm, 25 cm" in s.locator(".opkat-kachel").first.inner_text())
            feld.fill("300")
            leer = "keine einzelne passende Größe" in s.locator("[data-opkat-status]").inner_text()
            s.get_by_text("Filter zurücksetzen", exact=True).click()
            pruefe("K19", "kein Treffer wird erklärt; Zurücksetzen zeigt alles", leer and s.locator(".opkat-kachel:visible").count() == 16)
            s.goto(BASIS + "/?ohne=1")
            pruefe("K20", "ohne Angaben der Zentrale: kein Filter, keine Personenzahlen, Kauf möglich", s.locator("[data-opkat-personen]").count() == 0 and s.locator("[data-opkat-waehlen]").count() == 14 and "Personen" not in s.locator(".opkat-liste").inner_text())
            s.goto(BASIS + "/?kategorie=eispralinen")
            pruefe("K21", "Pralinen führen zur Produktseite mit Sortenwahl", s.locator(".opkat-kachel .opkat-knopf").get_attribute("href") == "/produkt/600/" and s.locator("[data-opkat-waehlen]").count() == 0)
            breit = []
            for w in (320, 390, 768):
                h = br.new_page(viewport={"width": w, "height": 700}, device_scale_factor=2)
                h.goto(BASIS)
                breit.append(h.evaluate("document.documentElement.scrollWidth"))
                if a.fotos and w == 390:
                    h.screenshot(path=a.fotos + "/telefon.png")
                h.locator("[data-opkat-waehlen]").first.click()
                h.locator("dialog").get_by_text("25 cm").click()
                breit.append(h.evaluate("document.querySelector('dialog').scrollWidth"))
                h.locator("[data-opkat-kaufen]").scroll_into_view_if_needed()
                if a.fotos and w != 768:
                    h.screenshot(path=f"{a.fotos}/telefon-auswahl-{w}.png")
                klein = h.evaluate("[...document.querySelectorAll('dialog button,dialog fieldset label,.opkat-knopf')].filter(e=>{let r=e.getBoundingClientRect();return r.width&&(r.height<44||r.width<44)}).length")
                breit.append(klein * 9999)
                h.close()
            pruefe("K22", "320, 390 und 768 Pixel: kein Querscrollen, Tippflächen mindestens 44 Pixel", all(x <= g for x, g in zip(breit, (320, 320, 0, 390, 390, 0, 768, 768, 0))), breit)
            o = br.new_context(java_script_enabled=False).new_page()
            o.goto(BASIS)
            pruefe("K23", "ohne JavaScript: Knopf führt zur Produktseite, kein toter Filter", o.locator(".opkat-knopf").first.get_attribute("href") == "/produkt/500/" and not o.locator(".opkat-filter").is_visible())
            pruefe("K24", "keine JavaScript-Fehler", not meldungen, meldungen)
            print("Aktionen")
            c = br.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
            t = c.new_page()
            t.on("pageerror", lambda e: meldungen.append(str(e)))
            platz = lambda w: c.add_cookies([{"name": "plaetze", "value": w, "url": BASIS}])  # noqa: E731
            t.goto(BASIS + "/?platz=start")
            pruefe("A1", "Startseite: nur die laufende Aktion, mit Link zur Aktionsseite; Aktion ohne kaufbares Produkt wirbt nicht", t.locator(".opkat-banner").count() == 1 and t.locator(".opkat-banner a").get_attribute("href") == "/aktion/valentin/" and "Valentin <3 1" in t.inner_text(".opkat-banner"), t.locator(".opkat-banner").all_inner_texts())
            if a.fotos:
                t.screenshot(path=a.fotos + "/aktion-startseite.png")
            t.goto(BASIS + "/?platz=kategorie&nur=1")
            pruefe("A2", "Shopkategorie: Produkte in der Reihenfolge der Aktion, Saisonprodukt fehlt, Pralinen zur Sortenwahl", t.locator(".opkat-kachel h3").all_inner_texts() == ["Himbeere – Weiße Schokolade", "Waldbeere – Nougat", "Mix-Box 24"] and t.locator("[data-opkat-waehlen]").count() == 2, t.locator(".opkat-kachel h3").all_inner_texts())
            sicht = []
            for w in ("start", "kategorie", "seite", "kategorie-seite"):
                platz(w)
                sicht.append([bool(t.goto(BASIS + "/?nur=1&platz=start") and t.locator(".opkat-banner").count()), bool(t.goto(BASIS + "/?nur=1&platz=kategorie") and t.locator(".opkat-kachel").count()), t.goto(BASIS + "/aktion/valentin/").status == 200])
            pruefe("A3", "jeder Platz einzeln schaltbar", sicht == [[True, False, False], [False, True, False], [False, False, True], [False, True, True]], sicht)
            c.clear_cookies()
            t.goto(BASIS + "/aktion/valentin/")
            if a.fotos:
                t.screenshot(path=a.fotos + "/aktion-seite.png")
            t.locator("[data-opkat-waehlen]").first.click()
            t.locator("dialog").get_by_text("20 cm").click()
            t.locator("[data-opkat-kaufen]").click()
            t.locator("[data-opkat-status] a").wait_for()
            pruefe("A4", "Kauf von der Aktionsseite merkt sich die Aktion", inhalt()[-1] == [502, 1, 5022, {"attribute_pa_groesse": "20-cm"}, {"opw_aktion": 1}], inhalt()[-1])
            v = t.goto(BASIS + "/aktion/vorbei/")
            pruefe("A5", "abgelaufene Aktion: verständlich, kein Kauf, Wege ins Sortiment, nicht für Suchmaschinen", v.status == 200 and "beendet" in t.inner_text("main") and t.locator(".opkat-kachel").count() == 0 and t.locator(".opkat-wege a").count() == 4 and "noindex" in v.headers["x-robots"])
            pruefe("A6", "künftige oder unbekannte Aktion verrät nichts", [t.goto(BASIS + "/aktion/" + x).status for x in ("kommt/", "gibtsnicht/")] == [404, 404])
            vorher = len(inhalt())
            antworten = [senden(produkt=x, menge=1, aktion=n) for x, n in ((5001, 2), (5001, 3), (5031, 1), (5001, 77))]
            pruefe("A7", "abgelaufene, künftige, fremde Aktion: direkte Anfrage abgelehnt", all("nicht mehr gültig" in x["fehler"][0] for x in antworten) and len(inhalt()) == vorher, antworten)
            t.goto(BASIS + "/?platz=start")
            t.evaluate("document.querySelector('.opkat-banner').dataset.opkatEnde = Date.now()/1000 - 1; document.querySelector('.opkat-banner').id='x'")
            html = t.content()
            t.route("**/alt", lambda r: r.fulfill(body=html, content_type="text/html"))
            t.goto(BASIS + "/alt")
            pruefe("A8", "alte Seite aus dem Zwischenspeicher: abgelaufener Banner wird ausgeblendet", t.locator("#x").count() == 1 and not t.locator("#x").is_visible())
            m = br.new_page(viewport={"width": 360, "height": 760}, device_scale_factor=2)
            quer = []
            for w in ("/?platz=start", "/aktion/valentin/"):
                m.goto(BASIS + w)
                quer.append(m.evaluate("document.documentElement.scrollWidth"))
                if a.fotos:
                    m.screenshot(path=a.fotos + "/aktion-telefon" + ("-seite" if "aktion" in w else "") + ".png")
            pruefe("A9", "360 Pixel: kein Querscrollen; keine JavaScript-Fehler", quer == [360, 360] and not meldungen, (quer, meldungen))
            def neu(art, v=False, **e):
                return BASIS + "/neu/" + art + "?" + urllib.parse.urlencode({"e": json.dumps(e), **({"v": 1} if v else {})})
            g = br.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
            g.on("pageerror", lambda e: meldungen.append(str(e)))
            alles = {k: "1" for k in ("shopseite", "direktwahl", "produktseite", "leiste")}
            leer = []
            for e in ({}, {**alles, "modus": "aus"}, {**alles, "modus": "verwalter"}, {"modus": "alle"}):
                for art in ("shop/", "start/", "produkt/500"):
                    g.goto(neu(art, **e))
                    leer.append(g.locator(".opkat, .opkat-leiste").count() == 0 and g.locator("#bisher").count() == 1)
            pruefe("N1", "ab Werk, Aus, Vorschau für Fremde und ohne Schalter: Webseite unverändert", all(leer), leer)
            g.goto(neu("shop/", True, **alles, modus="verwalter"))
            pruefe("N2", "Vorschau: Verwalter sehen die Bestellübersicht", g.locator("#opkat-shop h1").text_content() == "Bestellen & Mieten")
            e = {**alles, "modus": "alle", "ausser": "522, x,-3", "torte_transport": "Erste <b>Zeile</b>\nZweite", "torte_aufbewahrung": "Kalt"}
            g.goto(neu("shop/", **e))
            namen = g.locator(".opkat-kachel h3").all_inner_texts()
            pruefe("N3", "Bestellübersicht: Torten und Pralinen, Hochzeitstorte ausgenommen, Kategorien nur einmal", "Mix-Box 24" in namen and "Baklava" in namen and "Hochzeitstorte" not in namen and g.locator(".opkat-wege").count() == 1, namen)
            pruefe("N4", "Vitrinen, Tonnen und Hochzeiten als Anfrage, nicht im Warenkorb", g.locator(".opkat-anfragen a").evaluate_all("l=>l.map(a=>a.getAttribute('href'))") == ["/eisvitrinen/#reservieren", "/eistonne/", "/eis-fuer-hochzeiten/"])
            g.locator("[data-opkat-waehlen]").first.click()
            g.locator("dialog[open]").get_by_text("20 cm").click()
            g.locator("dialog[open] [data-opkat-kaufen]").click()
            g.locator("[data-opkat-status] a").first.wait_for()
            pruefe("N5", "Schnellauswahl auf der Bestellübersicht legt die gewählte Größe in den Korb", inhalt()[-1][:3] == [502, 1, 5022], inhalt()[-1])          # oben steht die laufende Aktion
            g.goto(neu("shop/", **e) + "&s=torte")
            pruefe("N6", "Suche bleibt wie bisher", g.locator("#opkat-shop").count() == 0)
            if a.fotos:
                g.goto(neu("shop/", **e))
                g.screenshot(path=a.fotos + "/shopseite.png", full_page=True)
            g.goto(neu("start/", **e))
            pruefe("N7", "Startseite: vier Direktkacheln mit direktem Ziel, KI-Bild gekennzeichnet", g.locator(".opkat-direkt a").evaluate_all("l=>l.map(a=>a.getAttribute('href'))") == ["/eistorten/", "/eispralinen/", "/eisvitrinen/", "/eistonne/"]
                   and g.locator(".opkat-direkt small").count() == 1 and "KI" in g.locator(".opkat-direkt li").nth(1).inner_text())
            if a.fotos:
                g.screenshot(path=a.fotos + "/direktkacheln.png")
            g.goto(neu("produkt/500", **e))
            titel = g.locator(".opkat-info summary").all_inner_texts()
            g.get_by_text("Transport", exact=True).click()
            pruefe("N8", "Produktseite: Angaben und Texte der Produktart, ohne Auszeichnung aus dem Textfeld", titel == ["Für wie viele Personen?", "Zutaten und Allergene", "Transport", "Aufbewahrung", "Abholung und Bezahlung"] and "Erste Zeile" in g.locator(".opkat-info").inner_text(), titel)
            anders = []
            for w in ("produkt/522", "produkt/600"):
                g.goto(neu(w, **e))
                anders.append(g.locator(".opkat-info summary").all_inner_texts())
            g.goto(neu("produkt/500", **e) + "&schon=1")
            anders.append(g.locator(".opkat-info").count())
            pruefe("N9", "ausgenommenes Produkt ohne Angaben, Pralinen ohne Tortentext, kein doppelter Block", anders == [[], ["Zutaten und Allergene", "Abholung und Bezahlung"], 0], anders)
            pruefe("N10", "Leiste nur auf Telefonen", not g.locator(".opkat-leiste").is_visible())
            breiten = []
            for b in (320, 390):
                h = br.new_page(viewport={"width": b, "height": 700}, device_scale_factor=2)
                for w in ("shop/", "start/", "produkt/500"):
                    h.goto(neu(w, **e))
                    breiten.append(h.evaluate("document.documentElement.scrollWidth") == b and h.locator(".opkat-leiste a").count() == 4 and h.locator(".opkat-leiste").is_visible() and h.evaluate("getComputedStyle(document.body).paddingBottom") == "53px")
                    if a.fotos and b == 390:
                        h.screenshot(path=a.fotos + "/telefon-" + w.split("/")[0] + ".png")
                h.close()
            g.goto(neu("start/", **e) + "&kasse=1")
            pruefe("N11", "320 und 390 Pixel: kein Querscrollen, Leiste verdeckt nichts, an der Kasse keine Leiste", all(breiten) and g.locator(".opkat-leiste").count() == 0 and not meldungen, (breiten, meldungen))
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
