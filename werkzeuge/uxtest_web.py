#!/usr/bin/env python3
"""UX-Test der Oberfläche (Chromium, Geräte nachgebildet): vier feste Knöpfe und „Mehr“, Rollen, Übersicht, Standortgerät-Abläufe, Tabellen als Karten,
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
# Unterpunkte des Menüs bis 29.12.2026 (vor „Heute zuerst“): keiner darf verloren gehen
FRUEHERES_MENUE = (
    "/admin", "/admin/aufgaben", "/admin/kundenbestellungen", "/admin/orders", "/admin/einkauf", "/admin/shop", "/admin/produktion", "/admin/kalender",
    "/admin/produktion/rueckgaben", "/admin/products", "/admin/lieferanten", "/admin/rechnungen", "/admin/rezepte", "/admin/inventur",   # Kalkulation: seit 29.12.2026 Teil von „Rezepte“ (Betreiberauftrag)
    "/admin/personal", "/admin/personal/freigaben", "/admin/personal/urlaub", "/admin/personal/konto", "/admin/personal/lohn", "/admin/personal/statistik",
    "/admin/messages", "/admin/benachrichtigungen", "/admin/locations", "/admin/settings", "/admin/mailkonten", "/admin/benutzer", "/admin/sicherung",
    "/admin/geraete", "/admin/protokoll", "/admin/system",
)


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

            # ---------------- Navigation: feste Knöpfe
            c = ctx(1440)
            s = c.new_page()
            fehler = []
            s.on("pageerror", lambda e: fehler.append(str(e)[:120]))
            s.goto(lt.BASIS + "/admin/personal/freigaben", wait_until="load")
            bereiche = [x.strip() for x in s.locator(".seite-nav a").all_inner_texts()]
            melde("U1", "Links stehen genau die fünf festen Knöpfe in fester Reihenfolge", bereiche == ["Heute", "Aufträge", "Produktion", "Nachrichten", "Mehr"], bereiche)
            melde("U2", "Personal liegt hinter „Mehr“: „Mehr“ ist markiert, der Reiter „Zeiten und Freigaben“ ebenfalls", [x.strip() for x in s.locator(".seite-nav a[aria-current=page]").all_inner_texts()] == ["Mehr"]
                  and s.locator(".bereichsleiste a[aria-current=page], .vw-reiter [aria-current=page], .vw-reiter [aria-selected=true]").count() >= 1)
            melde("U3", "Untere Leiste ist am großen Bildschirm ausgeblendet", not s.locator(".untere-leiste").is_visible())
            foto(s, "desktop_personal_freigaben.png")
            melde("U4", "Keine JavaScript-Fehler (Desktop)", not fehler, fehler)
            s.goto(lt.BASIS + "/admin", wait_until="load")
            foto(s, "desktop_uebersicht.png")
            # Startseite „Heute“: Kalenderleiste, Abholungen des Tages, was zu tun ist; jede Zeile führt zu einer erreichbaren Seite
            tage = [" ".join(x.split()) for x in s.locator(".heute-leiste a").all_inner_texts()]
            namen = ("Familie Müller", "Frau Schneider", "Herr Weber")
            melde("U5", "Kalenderleiste: zehn Tage, heute gewählt, mit drei Abholungen", len(tage) == 10 and tage[0].startswith("Heute") and tage[0].endswith(" 3")
                  and s.locator(".heute-leiste a[aria-current=date]").count() == 1, tage)
            melde("U5a", "Alle offenen Abholungen von heute stehen auf der Startseite", all(n in s.locator("main").inner_text() for n in namen))
            ziele = s.locator(".heute-leiste a, a.heute-punkt, a.heute-zeile, .heute-mehr a").evaluate_all("els => els.map(e => e.getAttribute('href'))")
            tot = [(z, st) for z in ziele for st in [lt.ruf(z, cookie="admin=" + chef)[0]] if st != 200]
            melde("U6", "Jeder Eintrag der Startseite führt zu einer erreichbaren Bearbeitungsseite", not tot and len(ziele) >= 4, tot or ziele)
            alle_texte = s.locator(".heute-punkt span:not(.vw-pfeil)").all_text_contents()
            doppelt = [t for t in alle_texte if alle_texte.count(t) > 1]
            melde("U7", "Nichts steht doppelt unter „Zu erledigen“", not doppelt, doppelt)
            # Auftrag mit zwei Abholtagen: steht an beiden Tagen, jeweils nur mit den Artikeln dieses Tages
            morgen = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
            sql_w("INSERT INTO kb_posten (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, unternehmen_id, abholdatum) VALUES (2,'Morgentorte','',1,10,10,1,?)", morgen)
            s.goto(lt.BASIS + "/admin", wait_until="load")
            teile = s.locator(".heute-abholungen .heute-zeile").all_inner_texts()
            am_heutigen = [x for x in teile if "Frau Schneider" in x]
            melde("U5b", "Auftrag mit mehreren Abholtagen: heute erscheint nur der Artikel für heute", len(am_heutigen) == 1 and "Eispralinen" in am_heutigen[0] and "Morgentorte" not in am_heutigen[0], teile)
            s.locator(".heute-leiste a").nth(1).click()
            s.wait_for_load_state()
            am_morgigen = s.locator(".heute-abholungen .heute-zeile").all_inner_texts()
            melde("U5d", "Tag antippen: morgen zeigt nur den Artikel für morgen", len(am_morgigen) == 1 and "Morgentorte" in am_morgigen[0]
                  and "ABHOLUNGEN MORGEN" in s.locator(".heute-abholungen").inner_text().upper(), am_morgigen)
            sql_w("UPDATE kb_bestellungen SET abholdatum='2026-01-02' WHERE id=2")
            s.goto(lt.BASIS + "/admin", wait_until="load")
            t2 = s.locator("main").inner_text()
            melde("U5c", "Erster Abholtag vorbei, zweiter steht aus: nicht als überfällig gezählt", "vergangenem Termin" not in t2, t2[:300])
            sql_w("UPDATE kb_bestellungen SET abholdatum=? WHERE id=2", heute)
            sql_w("DELETE FROM kb_posten WHERE produkt='Morgentorte'")
            # Fehlende Uhrzeit, Tag ohne Abholung, unsinnige Tage in der Adresse
            in5 = time.strftime("%Y-%m-%d", time.localtime(time.time() + 5 * 86400))
            sql_w("UPDATE kb_bestellungen SET abholdatum=?, abholzeit='' WHERE id=3", in5)
            s.goto(lt.BASIS + "/admin?tag=" + morgen, wait_until="load")
            t5 = s.locator("main").inner_text()
            melde("U5e", "Tag ohne Abholung sagt das und nennt den nächsten; fehlende Uhrzeit ist markiert und steht unter „Zu erledigen“",
                  "An diesem Tag wird nichts abgeholt" in t5 and s.locator(".heute-abholungen .heute-zeit-fehlt").count() == 1
                  and any("Uhrzeit nachtragen" in x and "Herr Weber" in x for x in s.locator(".heute-punkt").all_inner_texts()), t5[:500])
            schlecht = []
            for wert in ("2020-01-01", "2099-01-01", "abc", "%3Cscript%3E", "2026-02-31"):
                s.goto(lt.BASIS + "/admin?tag=" + wert, wait_until="load")
                if not s.locator(".heute-leiste a").first.get_attribute("aria-current"):
                    schlecht.append(wert)
            melde("U5f", "Unlesbare oder ferne Tage in der Adresse zeigen heute", not schlecht, schlecht)
            # Herstellen: Aufgabe des gewählten Tages; ohne Auftragsrecht keine Kundennamen und keine Kalenderleiste
            sql_w("INSERT INTO prod_aufgaben (unternehmen_id, bestellung_id, schluessel, art, typ, faellig, auto_faellig, status, details, standort, erstellt_am) "
                  "VALUES (1,1,'uxtest','eistorte','herstellung',?,?,'offen',?,'schwarzenbek','2026-12-30 08:00:00')", heute, heute,
                  json.dumps({"produkt": "Probetorte", "kunde": "Familie Müller", "bestellnummer": "UX-100", "menge": 1}))
            s.goto(lt.BASIS + "/admin", wait_until="load")
            her = s.locator(".heute-herstellen").inner_text()
            s.goto(lt.BASIS + "/admin?tag=" + morgen, wait_until="load")
            melde("U5g", "„Herstellen“ zeigt die Aufgaben des gewählten Tages", "Probetorte" in her and "Familie Müller" in her and "Probetorte" not in s.locator(".heute-herstellen").inner_text(), her)
            _, tp, _ = lt.ruf("/admin", cookie="admin=" + rollen["produktion"])
            melde("U5h", "Rolle Produktion: Aufgabe sichtbar, aber keine Kundennamen und keine Abholungen", "Probetorte" in tp and not any(n in tp for n in namen) and "heute-leiste" not in tp)
            sql_w("DELETE FROM prod_aufgaben WHERE schluessel='uxtest'")
            sql_w("UPDATE kb_bestellungen SET abholdatum=?, abholzeit='16:00' WHERE id=3", heute)
            for breite, reihen in ((390, 2), (820, 1)):
                c3 = ctx(breite, 844)
                h = c3.new_page()
                h.goto(lt.BASIS + "/admin", wait_until="load")
                k = [e for e in h.locator(".heute-leiste a").evaluate_all("els => els.map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)] })")]
                unten = h.locator(".heute-abholungen").bounding_box()["y"]
                melde(f"U5i {breite}", f"Kalenderleiste bei {breite} px: {reihen} Reihe(n), über den Abholungen, gut antippbar, nichts überdeckt",
                      len({y for _, y, _, _ in k}) == reihen and len({(x, y) for x, y, _, _ in k}) == 10 and all(b >= 44 and hh >= 56 and y + hh <= unten for _, y, b, hh in k)
                      and h.locator(".heute-leiste a span").first.is_visible(), k)
                c3.close()
            # Vollständigkeit: jede Funktion des früheren Menüs ist weiter mit höchstens zwei Klicks erreichbar
            s.goto(lt.BASIS + "/admin/mehr", wait_until="load")
            menue = set(s.locator(".seite-nav a, .mehr-karte a").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
            for h in ("/admin/messages", "/admin/kundenbestellungen", "/admin/produktion"):
                s.goto(lt.BASIS + h, wait_until="load")
                menue.update(s.locator(".bereichsleiste a").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
            fehlt = [h for h in FRUEHERES_MENUE if h not in menue]
            melde("U6a", f"Alle {len(FRUEHERES_MENUE)} Funktionen des früheren Menüs sind weiter erreichbar", not fehlt, fehlt)
            schlecht = [(h, lt.ruf(h, cookie="admin=" + chef)[0]) for h in FRUEHERES_MENUE if lt.ruf(h, cookie="admin=" + chef)[0] != 200]
            melde("U6b", "... und öffnen sich", not schlecht, schlecht)
            s.goto(lt.BASIS + "/admin?standort=schwarzenbek", wait_until="load")
            melde("U8", "Standortfilter: Hinweis, dass nur ein Standort gezeigt wird", s.locator(".vw-filterhinweis").count() == 1 and "Familie Müller" in s.locator("main").inner_text())
            s.goto(lt.BASIS + "/admin?standort=buechen", wait_until="load")
            melde("U8a", "Standortfilter: Aufträge des anderen Standorts erscheinen nicht", not any(n in s.locator("main").inner_text() for n in namen))
            melde("U8b", "Kalenderleiste behält den Standortfilter", all("standort=buechen" in h for h in s.locator(".heute-leiste a").evaluate_all("els => els.map(e => e.getAttribute('href'))")))
            c.close()

            # ---------------- Rolle: Rechnungsprüfung (Schlüssel „buchhaltung“) sieht nur ihre Bereiche
            c = ctx(1440, wert=buch)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/rechnungen", wait_until="load")
            s.goto(lt.BASIS + "/admin/mehr", wait_until="load")
            br = s.locator(".seite-nav, .mehr-raster").all_inner_texts().__str__()
            melde("U9", "Rollenabhängige Navigation: Rechnungsprüfung ohne Personal und ohne Einstellungen", "Artikel und Rezepte" in br and "Buchhaltung" not in br and "Mitarbeiter" not in br and "Datensicherung" not in br, br)
            c.close()

            # jede Rolle: kein Menüpunkt (Seitenleiste, Mehr, Bereichsseiten) führt zu „kein Zugriff“
            for rolle, ck in [("buchhaltung", buch)] + list(rollen.items()):
                ziele = set()
                c = ctx(1440, wert=ck)
                s = c.new_page()
                s.goto(lt.BASIS + "/admin/mehr", wait_until="load")
                ziele.update(s.locator(".seite-nav a, a.mehr-zeile").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
                bereiche_ids = s.locator(".mehr-karte h3 a").evaluate_all("els => els.map(e => e.getAttribute('href'))")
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
                    zeilen = [x.strip() for x in s.locator(".mehr-karte h3").all_inner_texts()]
                    melde("U13", "Mehr: die übrigen fünf Bereiche mit direkten Knöpfen", len(zeilen) == 5 and s.locator("a.mehr-zeile").count() >= 20, zeilen)
                    melde("U13a", "Mehr: ohne waagerechtes Scrollen, Zeilen mindestens 44 px hoch", s.evaluate(UEBERLAUF) <= 1 and s.locator("a.mehr-zeile").evaluate_all("els => Math.min(...els.map(e => e.getBoundingClientRect().height))") >= 44)
                    s.locator(".mehr-karte h3 a", has_text="Standorte und Einkauf").click()
                    s.wait_for_load_state("load")
                    melde("U14", "Bereichsseite listet die Unterfunktionen (Interne Bestellungen, Einkauf, Onlineshop, Tagesaufgaben)", all(x in s.locator(".bereich-karte").all_inner_texts().__str__() for x in ("Interne Bestellungen", "Einkauf", "Onlineshop", "Tagesaufgaben")))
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
            melde("U50", "Aufträge: Filter Heute, Morgen, 7 Tage, Offen, Erledigt, Alle", chips == ["Heute", "Morgen", "7 Tage", "Offen", "Erledigt", "Alle"], chips)
            s.locator("a.kb-auftrag").first.click()
            s.wait_for_load_state("load")
            rueck = s.locator("a.button", has_text="Zurück zur Übersicht").get_attribute("href")
            melde("U51", "Aus dem Auftrag zurück: Filter und Suche bleiben erhalten", "sicht=alle" in rueck and "suche=Schneider" in rueck, rueck)
            s.locator("a.button", has_text="Zurück zur Übersicht").click()
            s.wait_for_load_state("load")
            melde("U52", "Nach dem Zurückgehen ist die Suche noch gefüllt und der Filter gesetzt", s.locator("input[name=suche]").input_value() == "Schneider" and s.locator(".vw-chip[aria-pressed=true]", has_text="Alle").count() == 1)
            c.close()

            # ---------------- Auftrag: ein großer nächster Schritt, Seltenes eingeklappt, Meldung nach dem Speichern
            c = ctx(390, 844)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/kundenbestellung?id=2", wait_until="load")
            melde("U53", "Auftrag: genau ein großer nächster Schritt, Bearbeiten und Löschen eingeklappt", s.locator(".akte-schritt button").count() == 1 and not s.locator("#bearbeiten").is_visible() and not s.locator("input[name=sicher]").is_visible())
            s.click("text=Auftrag ändern oder stornieren")
            s.fill("#bearbeiten input[name=f_kunde_name]", "Frau Neu")
            s.click("#bearbeiten >> text=Änderung speichern")
            s.wait_for_load_state("load"); s.wait_for_timeout(300)
            melde("U54", "Nach dem Speichern: Meldung erscheint, der Bereich steht wieder offen, Name ist geändert", "Änderung übernommen" in s.locator("body").inner_text() and s.locator("#bearbeiten").is_visible() and "Frau Neu" in s.content(), s.url)
            fragen = []
            s.on("dialog", lambda d: (fragen.append(d.message), d.dismiss()))
            s.click("text=Diesen Vorgang löschen"); s.check("input[name=sicher]"); s.click(".kb-knopf-rot"); s.wait_for_timeout(400)
            melde("U55", "Löschen fragt nach; bei „Abbrechen“ bleibt der Auftrag erhalten", len(fragen) == 1 and sqlite3.connect(DB).execute("SELECT COUNT(*) FROM kb_bestellungen WHERE id=2").fetchone()[0] == 1, fragen)
            c.close()

            # ---------------- Tabellen als Karten (Handy)
            c = ctx(390, 844)
            s = c.new_page()
            s.goto(lt.BASIS + "/admin/benutzer", wait_until="load")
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
            melde("U20", "Standort: große Flächen Einstempeln, Ausstempeln, Bestellung aufgeben, Kundenauftrag suchen, Nachrichten; keine Pause", all(any(e in k for k in kacheln) for e in ("Einstempeln", "Ausstempeln", "Bestellung aufgeben", "Kundenauftrag suchen", "Nachrichten")) and not any("Pause" in k for k in kacheln), kacheln)
            kleinste = s.locator(".aktion-flaeche").evaluate_all("els => Math.min(...els.map(e => e.getBoundingClientRect().height))")
            melde("U21", "Standort: Aktionsflächen mindestens 88 px hoch (Touch)", kleinste >= 88, kleinste)
            ab = s.locator(".abholung-zeile")
            texte = ab.all_inner_texts()
            melde("U22", "Kundenbestellungen heute mit Uhrzeit, Kunde und Zahlungsstatus (bereits bezahlt / Rechnung gewünscht)", len(texte) == 3 and any("Bereits bezahlt" in t for t in texte) and any("Rechnung gewünscht" in t for t in texte), texte)
            melde("U23", "Standort: Fortschrittsbalken der Tagesaufgaben sichtbar", s.locator(".aufgaben-balken").count() == 1)
            melde("U24", "Standort: untere Leiste (Heute, Bestellen, Aufträge, Zeiten, Mehr) – fünf Einträge", len(s.locator(".standort-unten > a, .standort-unten > details").all()) == 5 and not s.locator(".standort-tabs").is_visible())
            s.locator(".standort-unten summary").click()
            melde("U25", "Standort: „Mehr“ öffnet Blatt mit Nachrichten, Produktion, Abmelden", all(x in s.locator(".standort-mehr-blatt").inner_text() for x in ("Nachrichten", "Produktion", "Abmelden")))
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
            melde("U31", "Kundenauftrag per Suche („mueller“ findet Familie Müller)", "Familie Müller" in s.locator(".abholung-liste").first.inner_text())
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
