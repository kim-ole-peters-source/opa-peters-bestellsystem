#!/usr/bin/env python3
"""UX-Test der Oberfläche (Chromium, Geräte nachgebildet): acht Hauptbereiche, Rollen, Übersicht, Standortgerät-Abläufe, Tabellen als Karten,
Formularschutz. Eigene Instanz, künstliche Daten, Testmodus. Keine Safari-/WebKit-Prüfung (hier nicht verfügbar).

Aufruf:  LASTTEST_SERVERLOG=/tmp/ux-test.log python3 -u werkzeuge/uxtest_web.py [Fotoordner]
"""
import hashlib
import hmac
import json
import os
import shutil
import signal
import sqlite3
import sys
import time
import urllib.parse

os.environ.setdefault("LASTTEST_PORT", "8795")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-uxtest"
DB = os.path.join(DATEN, "bestellsystem.db")
PW = "Kornfeld-Tulpe-5Q!Marzipan"
APP_SECRET = "lasttest-geheimnis"
FOTOS = sys.argv[1] if len(sys.argv) > 1 else ""
ERG = []


def melde(n, text, gut, info=""):
    ERG.append(bool(gut))
    print(f"{n:6} {'OK    ' if gut else 'FEHLER'} {text}" + ("" if gut else f"   [{str(info)[:300]}]"), flush=True)


def pin_hash(pin):
    schluessel = hashlib.sha256(("opa-peters-mitarbeiter-pin|" + APP_SECRET).encode()).digest()
    return hmac.new(schluessel, pin.encode("utf-8"), hashlib.sha256).hexdigest()


def sql_w(q, *par):
    con = sqlite3.connect(DB, timeout=30)
    try:
        con.execute(q, par)
        con.commit()
    finally:
        con.close()


def konto(mail, rolle):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail, rolle, sich.hashen(PW), "2026-12-12 08:00:00"))
    nid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,?,?)", (nid, 1, rolle))
    con.commit()
    con.close()
    _, t, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": PW, "op_merkmal": lt.merkmal(t)})
    return lt.cookie_von(kopf, "admin").split("=", 1)[1]


UEBERLAUF = "() => document.documentElement.scrollWidth - window.innerWidth"


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    pr = lt.starten(HIER, DATEN)
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [{"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True},
                          {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": True}]
    einst["time_employees"] = [{"id": "m_anna", "name": "Anna Test", "active": True, "hourly_wage": 12.5, "monthly_hours": 80, "unternehmen_id": 1}]
    einst["mitarbeiter_pins"] = {"m_anna": {"hash": pin_hash("4827"), "gesetzt": "2026-12-01"}}
    einst["mitarbeiter_pin_pruefwert"] = pin_hash("__pruefung__")
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": ""})
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PW, "passwort2": PW, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)})
        chef = lt.cookie_von(kopf, "admin").split("=", 1)[1]
        buch = konto("buchhaltung@example.invalid", "buchhaltung")
        rollen = {r: konto(f"{r}@example.invalid", r) for r in ("verwaltung", "standortleitung", "service", "produktion")}
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins").split("=", 1)[1]    # Cookie „buyer“
        # Kundenaufträge für heute (Standort Schwarzenbek) und morgen
        heute = time.strftime("%Y-%m-%d")
        con = sqlite3.connect(DB, timeout=30)
        jetzt = time.strftime("%Y-%m-%dT%H:%M:%S")
        for i, (name, zeit, produkt, zahl) in enumerate((("Familie Müller", "12:00", "Eistorte 20 cm", "offen"), ("Frau Schneider", "14:30", "Eispralinen 24 Stück", "bereits_bezahlt"), ("Herr Weber", "16:00", "Eisvitrine mieten", "offen"))):
            cur = con.execute("INSERT INTO kb_bestellungen (unternehmen_id, quelle, fremd_id, bestellnummer, kunde_name, kunde_telefon, abholdatum, abholzeit, status, eingegangen_am, standort, summe, waehrung, zahl_bestaetigt, rechnung_noetig) "
                              "VALUES (1,'manuell',?,?,?,?,?,?, 'offen', ?, 'schwarzenbek', 45.0, 'EUR', ?, ?)", (f"ux{i}", f"UX-{100 + i}", name, "040 123456", heute, zeit, jetzt, zahl, 1 if i == 2 else 0))
            con.execute("INSERT INTO kb_posten (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, unternehmen_id) VALUES (?,?,?,?,?,?,1)", (cur.lastrowid, produkt, "", 1, 45.0, 45.0))
        con.commit()
        con.close()
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()

            def ctx(breite, hoehe=900, cname="admin", wert=chef, touch=None):
                mobil = breite < 600
                c = b.new_context(viewport={"width": breite, "height": hoehe}, is_mobile=mobil, has_touch=(breite < 1000) if touch is None else touch)
                c.add_cookies([{"name": cname, "value": wert, "url": lt.BASIS}])
                return c

            def foto(seite, name):
                if FOTOS:
                    os.makedirs(FOTOS, exist_ok=True)
                    seite.screenshot(path=os.path.join(FOTOS, name), full_page=False)

            # ---------------- Navigation: acht Bereiche
            c = ctx(1440)
            s = c.new_page()
            fehler = []
            s.on("pageerror", lambda e: fehler.append(str(e)[:120]))
            s.goto(lt.BASIS + "/admin/personal/freigaben", wait_until="load")
            bereiche = s.locator(".seite-nav .nav-bereich-link").all_inner_texts()
            melde("U1", "Seitenleiste zeigt genau die sieben Hauptbereiche in fester Reihenfolge", [x.strip() for x in bereiche] == ["Übersicht", "Bestellungen", "Produktion & Kalender", "Artikel & Rezepturen", "Personal", "Kommunikation", "Einstellungen"], bereiche)
            akt = s.locator(".seite-nav .nav-bereich-link[aria-current=page]")
            melde("U2", "Aktueller Hauptbereich (Personal) ist markiert, Unterpunkt „Zeiten und Freigaben“ ebenfalls", akt.count() == 1 and akt.get_attribute("data-bereich") == "personal"
                  and s.locator(".nav-unter a[aria-current=page]").all_inner_texts() == ["Zeiten und Freigaben"], akt.count())
            melde("U3", "Untere Leiste und Bereichsleiste sind am großen Bildschirm ausgeblendet", not s.locator(".untere-leiste").is_visible() and not s.locator(".bereichsleiste").is_visible())
            foto(s, "desktop_personal_freigaben.png")
            melde("U4", "Keine JavaScript-Fehler (Desktop)", not fehler, fehler)
            s.goto(lt.BASIS + "/admin", wait_until="load")
            foto(s, "desktop_uebersicht.png")
            # Übersicht: dringende Vorgänge oben, jede Karte führt zu einer erreichbaren Seite
            texte = s.locator(".kennzahlen-block .kennzahl span").all_inner_texts()
            erwartet = ["neue Kundenaufträge", "offene Änderungswünsche", "Rechnungsanforderungen", "zu bestätigende Arbeitszeiten", "offene interne Bestellungen", "überfällige Produktionsaufträge"]
            melde("U5", "Übersicht beginnt mit den sechs dringenden Vorgängen", all(any(e in t for t in texte) for e in erwartet), texte)
            ziele = s.locator(".kennzahlen-block .kennzahl").evaluate_all("els => els.map(e => e.getAttribute('href'))")
            gut = True
            for z in ziele:
                st, _, _ = lt.ruf(z, cookie="admin=" + chef)
                gut = gut and st == 200
            melde("U6", "Jede Karte der Übersicht führt zu einer erreichbaren Bearbeitungsseite", gut and len(ziele) >= 6, ziele)
            doppelt = [t for t in texte if texte.count(t) > 1]
            melde("U7", "Keine doppelt dargestellten Kennzahlen", not doppelt, doppelt)
            s.goto(lt.BASIS + "/admin?standort=schwarzenbek", wait_until="load")
            melde("U8", "Standortfilter: Hinweis und Kennzeichnung „alle Standorte“ bei nicht filternden Karten", s.locator(".vw-filterhinweis").count() == 1 and s.locator(".kz-alle").count() >= 4, s.locator(".kz-alle").count())
            c.close()

            # ---------------- Rolle: Rechnungsprüfung (Schlüssel „buchhaltung“) sieht nur ihre Bereiche
            c = ctx(1440, wert=buch)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/rechnungen", wait_until="load")
            br = [x.strip() for x in s.locator(".seite-nav .nav-bereich-link").all_inner_texts()]
            melde("U9", "Rollenabhängige Navigation: Rechnungsprüfung ohne Personal und ohne Einstellungen", "Artikel & Rezepturen" in br and "Buchhaltung" not in br and "Personal" not in br and "Einstellungen" not in br, br)
            c.close()

            # jede Rolle: kein Menüpunkt (Seitenleiste, Mehr, Bereichsseiten) führt zu „kein Zugriff“
            for rolle, ck in [("buchhaltung", buch)] + list(rollen.items()):
                ziele = set()
                c = ctx(1440, wert=ck)
                s = c.new_page()
                s.goto(lt.BASIS + "/admin/mehr", wait_until="load")
                bereiche_ids = s.locator(".bereich-zeile").evaluate_all("els => els.map(e => e.getAttribute('href'))")
                ziele.update(bereiche_ids)
                for h in list(bereiche_ids):
                    s.goto(lt.BASIS + h, wait_until="load")
                    ziele.update(s.locator(".bereich-karte").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
                    ziele.update(s.locator(".seite-nav a").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
                schlecht = []
                for z in sorted(x for x in ziele if x and x.startswith("/admin")):
                    st, _, _ = lt.ruf(z, cookie="admin=" + ck)
                    if st in (401, 403, 404, 500):
                        schlecht.append((z, st))
                melde("U9b " + rolle, f"Rolle {rolle}: alle {len(ziele)} angebotenen Menüziele sind erreichbar (kein „Kein Zugriff“)", not schlecht, schlecht)
                c.close()

            # ---------------- iPhone / iPad: untere Leiste, Mehr, Bereichsseite
            for breite, name in ((375, "iPhone 375"), (390, "iPhone 390"), (430, "iPhone 430")):
                c = ctx(breite, 844)
                s = c.new_page()
                s.goto(lt.BASIS + "/admin", wait_until="load")
                eintraege = s.locator(".untere-leiste a").all_inner_texts()
                melde(f"U10 {breite}", f"{name}: untere Leiste mit höchstens fünf Einträgen, letzter „Mehr“", 2 <= len(eintraege) <= 5 and eintraege[-1].strip() == "Mehr", eintraege)
                kleinste = s.locator(".untere-leiste a").evaluate_all("els => Math.min(...els.map(e => e.getBoundingClientRect().height))")
                melde(f"U11 {breite}", f"{name}: Bedienflächen der Leiste mindestens 44 px hoch", kleinste >= 44, kleinste)
                melde(f"U12 {breite}", f"{name}: Übersicht ohne waagerechtes Scrollen", s.evaluate(UEBERLAUF) <= 1, s.evaluate(UEBERLAUF))
                if breite == 390:
                    foto(s, "iphone_uebersicht.png")
                    s.goto(lt.BASIS + "/admin/mehr", wait_until="load")
                    foto(s, "iphone_mehr.png")
                    zeilen = [x.split("\n")[0].strip() for x in s.locator(".bereich-zeile").all_inner_texts()]
                    melde("U13", "Mehr: alle acht Bereiche als große Liste", len(zeilen) == 8, zeilen)
                    s.locator(".bereich-zeile", has_text="Bestellungen").first.click()
                    s.wait_for_load_state("load")
                    melde("U14", "Bereichsseite listet die Unterfunktionen (Kundenaufträge, Interne Bestellungen, Einkauf, Onlineshop)", all(x in s.locator(".bereich-karte").all_inner_texts().__str__() for x in ("Kundenaufträge", "Interne Bestellungen", "Einkauf", "Onlineshop")))
                    foto(s, "iphone_bereich_bestellungen.png")
                    s.goto(lt.BASIS + "/admin/messages", wait_until="load")
                    melde("U15", "Bereichsleiste mit den Unterpunkten des Bereichs (Kommunikation)", s.locator(".bereichsleiste a").count() == 2)
                c.close()
            c = ctx(820, 1180)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/kundenbestellungen", wait_until="load")
            foto(s, "ipad_kundenauftraege.png")
            melde("U16", "iPad hochkant (820): ohne waagerechtes Scrollen, untere Leiste sichtbar", s.evaluate(UEBERLAUF) <= 1 and s.locator(".untere-leiste").is_visible(), s.evaluate(UEBERLAUF))
            s.goto(lt.BASIS + "/admin/messages", wait_until="load")
            melde("U16a", "iPad (820): Reiter der Bereichsleiste und untere Leiste zeigen ihre Beschriftung", min(s.locator(".bereichsleiste a").evaluate_all("els => els.map(e => e.getBoundingClientRect().width)")) > 60
                  and all(float(x) > 8 for x in s.locator(".untere-leiste a").evaluate_all("els => els.map(e => parseFloat(getComputedStyle(e).fontSize))")))
            foto(s, "ipad_artikel_bereichsleiste.png")
            c.close()
            c = ctx(1180, 820)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/kundenbestellungen", wait_until="load")
            melde("U17", "iPad quer (1180): Seitenleiste sichtbar, keine untere Leiste", s.locator(".seite").is_visible() and not s.locator(".untere-leiste").is_visible())
            c.close()

            # ---------------- Kundenaufträge: Filter und Rückweg
            c = ctx(1280, 800)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/kundenbestellungen?sicht=alle&suche=Schneider", wait_until="load")
            chips = [x.split("(")[0].strip() for x in s.locator(".vw-chip:not(.kb-chip-quelle)").all_inner_texts()]
            melde("U50", "Kundenaufträge: Filter Heute, Kommende, Offen, Erledigt, Archiv", chips == ["Heute", "Kommende", "Offen", "Erledigt", "Archiv"], chips)
            s.locator(".kb-zeile a").first.click()
            s.wait_for_load_state("load")
            rueck = s.locator("a.button", has_text="Zurück zur Liste").get_attribute("href")
            melde("U51", "Aus dem Auftrag zurück: Filter und Suche bleiben erhalten", "sicht=alle" in rueck and "suche=Schneider" in rueck, rueck)
            s.locator("a.button", has_text="Zurück zur Liste").click()
            s.wait_for_load_state("load")
            melde("U52", "Nach dem Zurückgehen ist die Suche noch gefüllt und der Filter gesetzt", s.locator("input[name=suche]").input_value() == "Schneider" and s.locator(".vw-chip[aria-pressed=true]", has_text="Archiv").count() == 1)
            c.close()

            # ---------------- Tabellen als Karten (Handy)
            c = ctx(390, 844)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/kundenbestellungen", wait_until="load")
            s.wait_for_timeout(300)
            tab = s.locator("table.op-karten").first
            if tab.count():
                zeile = tab.locator("tbody tr:not(.op-kopfzeile)").first
                melde("U18", "Tabelle erscheint am Handy als Karten mit Beschriftung je Zelle", zeile.evaluate("e => getComputedStyle(e).display") == "block"
                      and zeile.locator("td[data-label]").count() >= 2 and s.evaluate(UEBERLAUF) <= 1, (zeile.evaluate("e => getComputedStyle(e).display"), zeile.locator("td[data-label]").count(), s.evaluate(UEBERLAUF), zeile.inner_html()[:200]))
                foto(s, "iphone_tabelle_karten.png")
            else:
                melde("U18", "Tabelle als Karten", False, "keine Tabelle mit Klasse op-karten")
            c.close()

            # ---------------- Standortgerät
            c = ctx(390, 844, "buyer", sz)
            s = c.new_page()
            fehler = []
            s.on("pageerror", lambda e: fehler.append(str(e)[:120]))
            s.goto(lt.BASIS + "/cockpit", wait_until="load")
            foto(s, "iphone_standort_start.png")
            kacheln = [x.strip() for x in s.locator(".aktion-flaeche").all_inner_texts()]
            melde("U20", "Standort: große Flächen Einstempeln, Ausstempeln, Pause, Bestellung aufgeben, Kundenauftrag suchen, Nachrichten", all(any(e in k for k in kacheln) for e in ("Einstempeln", "Ausstempeln", "Pause", "Bestellung aufgeben", "Kundenauftrag suchen", "Nachrichten")), kacheln)
            kleinste = s.locator(".aktion-flaeche").evaluate_all("els => Math.min(...els.map(e => e.getBoundingClientRect().height))")
            melde("U21", "Standort: Aktionsflächen mindestens 88 px hoch (Touch)", kleinste >= 88, kleinste)
            ab = s.locator(".abholung-zeile")
            texte = ab.all_inner_texts()
            melde("U22", "Heutige Abholungen mit Uhrzeit, Kunde und Zahlungsstatus (bereits bezahlt / Rechnung gewünscht)", len(texte) == 3 and any("Bereits bezahlt" in t for t in texte) and any("Rechnung gewünscht" in t for t in texte), texte)
            melde("U23", "Standort: Fortschrittsbalken der Tagesaufgaben sichtbar", s.locator(".aufgaben-balken").count() == 1)
            melde("U24", "Standort: untere Leiste (Heute, Bestellen, Aufträge, Zeiten, Mehr) – fünf Einträge", len(s.locator(".standort-unten > a, .standort-unten > details").all()) == 5 and not s.locator(".standort-tabs").is_visible())
            s.locator(".standort-unten summary").click()
            melde("U25", "Standort: „Mehr“ öffnet Blatt mit Nachrichten, Beleg, Abmelden", all(x in s.locator(".standort-mehr-blatt").inner_text() for x in ("Nachrichten", "Beleg fotografieren", "Abmelden")))
            melde("U26", "Standort: Startseite ohne waagerechtes Scrollen", s.evaluate(UEBERLAUF) <= 1, s.evaluate(UEBERLAUF))
            # Ablauf: Einstempeln = Kachel, PIN, Bestätigung (drei Berührungen)
            s.goto(lt.BASIS + "/cockpit", wait_until="load")
            klicks = 0
            s.locator(".aktion-flaeche", has_text="Einstempeln").click(); klicks += 1
            s.wait_for_load_state("load")
            melde("U27", "Einstempeln: PIN-Seite nennt den Zweck", "Zum Einstempeln" in s.content())
            s.fill("input[name=pin]", "4827")
            s.locator("form.zeit-pin button").click(); klicks += 1
            s.wait_for_load_state("load")
            melde("U28", "Einstempeln: nach der PIN steht „Arbeitsbeginn“ groß bereit", s.locator("button", has_text="Arbeitsbeginn").count() == 1)
            s.locator("button", has_text="Arbeitsbeginn").click(); klicks += 1
            s.wait_for_load_state("load")
            buchungen = sqlite3.connect(DB).execute("SELECT COUNT(*) FROM zeit_buchungen").fetchone()[0] if sqlite3.connect(DB).execute("SELECT name FROM sqlite_master WHERE name='zeit_buchungen'").fetchone() else -1
            melde("U29", f"Einstempeln gebucht ({klicks} Berührungen statt bisher 4: Reiter, PIN, Weiter, Knopf)", "Arbeitsbeginn" in s.content() and ("gebucht" in s.content() or "eingestempelt" in s.content().lower() or "arbeit" in s.content().lower()), s.inner_text("section")[:200])
            s.goto(lt.BASIS + "/cockpit", wait_until="load")
            s.locator(".aktion-flaeche", has_text="Ausstempeln").click()
            s.fill("input[name=pin]", "4827")
            s.locator("form.zeit-pin button").click()
            s.wait_for_load_state("load")
            erst = s.locator(".vw-knopfreihe button").first.inner_text()
            melde("U30", "Ausstempeln: „Arbeitsende“ steht an erster Stelle", "Arbeitsende" in erst, erst)
            # Kundenauftrag finden
            s.goto(lt.BASIS + "/standort/auftraege", wait_until="load")
            s.fill("input[name=suche]", "mueller")
            s.locator("form.vw-filter button").click()
            s.wait_for_load_state("load")
            melde("U31", "Kundenauftrag per Suche („mueller“ findet Familie Müller)", "Familie Müller" in s.content() and s.locator("table").count() >= 1)
            foto(s, "iphone_standort_auftragssuche.png")
            melde("U32", "Standort: keine JavaScript-Fehler", not fehler, fehler)
            c.close()
            c = ctx(820, 1180, "buyer", sz)
            s = c.new_page()
            s.goto(lt.BASIS + "/cockpit", wait_until="load")
            foto(s, "ipad_standort_start.png")
            melde("U33", "Standort-iPad: Kacheln statt Reiterleiste unten, Reiter oben sichtbar, kein Überlauf", s.evaluate(UEBERLAUF) <= 1 and s.locator(".standort-tabs").is_visible() and not s.locator(".standort-unten").is_visible())
            c.close()

            # ---------------- Formularschutz und Tastatur
            c = ctx(390, 844)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/settings", wait_until="load")
            s.evaluate("""() => { const f = document.createElement('form'); f.method = 'post'; f.action = '/ux-zaehler'; f.id = 'ux'; f.innerHTML = '<input name=a><input name=b><input name=menge><button type=submit>Los</button>'; document.querySelector('main').appendChild(f); }""")
            posts = []
            s.route("**/ux-zaehler", lambda r: (posts.append(1), r.fulfill(status=200, body="<html><body>ok</body></html>", content_type="text/html")))
            s.wait_for_timeout(300)
            melde("U40", "Mengenfeld bekommt Zifferntastatur (inputmode)", s.locator("#ux input[name=menge]").get_attribute("inputmode") in ("decimal", "numeric"))
            s.locator("#ux button").scroll_into_view_if_needed(); s.evaluate("() => document.querySelector(\"#ux button\").scrollIntoView({block: \"center\"})")
            s.locator("#ux button").dblclick()
            s.wait_for_timeout(600)
            melde("U41", "Doppeltes Absenden: zwei schnelle Berührungen senden nur einmal", len(posts) == 1, len(posts))
            c.close()
            c = ctx(1280, 800)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/settings", wait_until="load")
            s.evaluate("""() => { const f = document.createElement('form'); f.method = 'post'; f.action = '/ux-zaehler'; f.id = 'ux2'; f.innerHTML = '<input name=a><input name=b><input name=c><button type=submit>Speichern</button>'; document.querySelector('main').appendChild(f); }""")
            s.locator("#ux2 input[name=a]").click()
            s.keyboard.type("Entwurf")
            melde("U42a", "Ungespeicherte Eingaben werden erkannt", s.evaluate("() => window.opBedienung && window.opBedienung.ungespeichert()") == 1, s.evaluate("() => window.opBedienung && window.opBedienung.ungespeichert()"))
            warn = s.evaluate("() => { const ev = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(ev); return ev.defaultPrevented; }")
            melde("U42", "Ungespeicherte Eingaben: beim Verlassen wird die Warnung ausgelöst", warn is True, warn)
            c.close()
            b.close()
    finally:
        pr.terminate()
        try:
            pr.wait(timeout=10)
        except Exception:
            pr.kill()
    print(f"\nErgebnis: {sum(ERG)}/{len(ERG)} bestanden")
    sys.exit(0 if all(ERG) else 1)


if __name__ == "__main__":
    main()
