#!/usr/bin/env python3
"""Test der durchsuchbaren Auswahlfelder (Rezept/Kalkulator, Mindestbestand, Rechnungszuordnung), der Relevanz-Sortierung und der globalen Suche
an den echten Bedienoberflächen (Chromium; Handy- und Tablet-Größe nachgebildet). Eigene Instanz, künstliche Daten, Testmodus.

Aufruf:  python3 -u werkzeuge/suchtest_web.py [Fotoordner]
"""
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.parse

os.environ.setdefault("LASTTEST_PORT", "8797")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-suchtest"
PW = "Kornfeld-Tulpe-5Q!Marzipan"
FOTOS = sys.argv[1] if len(sys.argv) > 1 else ""
ok = alle = 0


def melde(n, text, gut, info=""):
    global ok, alle
    alle += 1
    ok += bool(gut)
    print(f"{n:5} {'OK    ' if gut else 'FEHLER'} {text}" + ("" if gut else f"   {str(info)[:300]}"), flush=True)


MEHL = ["Weizenmehl Type 550", "Dinkelmehl Type 630", "Mandelmehl", "Roggenvollkornmehl", "Mehl glutenfrei", "Weizenmehl Type 405", "Mehlmischung Brot"]
ANDERE = ["Vanille Schoten Bourbon", "Haselnuss gemahlen", "Zucker fein", "Milch 3,5 %", "Sahne 30 %", "Kakao Röstkaffee-Mix", "Süßrahmbutter", "Straßburger Käse"]


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""
    lt.nur_daten(DATEN)
    db = os.path.join(DATEN, "bestellsystem.db")
    con = sqlite3.connect(db, timeout=30)
    uid = con.execute("SELECT MIN(unternehmen_id) FROM products").fetchone()[0] or 1
    jetzt = time.strftime("%Y-%m-%dT%H:%M:%S")
    ids = {}

    def neu(name, pack="25 kg", nummer="", firma=None, preis=None, unternehmen=None):
        cur = con.execute("INSERT INTO products (name, package_size, category, source, created_at, unternehmen_id, artikelnummer, einkaufspreis, active) VALUES (?,?,?,?,?,?,?,?,1)",
                          (name, pack, "Trockenwaren", "Großhandel", jetzt, unternehmen or uid, nummer, preis))
        ids[name] = cur.lastrowid
        if firma:
            con.execute("INSERT INTO produkt_haendler (product_id, haendler, artikelnummer, einkaufspreis, unternehmen_id) VALUES (?,?,?,?,?)", (cur.lastrowid, firma, nummer, preis, unternehmen or uid))
        return cur.lastrowid

    for i, n in enumerate(MEHL):
        neu(n, "25 kg" if i % 2 == 0 else "10 kg", nummer=f"MH-{100 + i}", firma="Mühle Nord" if i % 2 == 0 else "Bäckerbedarf Süd", preis=12.5 + i)
    for n in ANDERE:
        neu(n, "1 kg", nummer="X-" + str(len(ids)), firma="Großmarkt", preis=3.0)
    neu("Weizenmehl Type 550", "5 kg", nummer="MH-900", firma="Hofmühle", preis=9.0)            # gleichnamiger Artikel
    for i in range(300):
        neu(f"Testmehl Sorte {i:03d}", "1 kg", nummer=f"TM-{i:03d}", preis=1.0)               # große Treffermenge
    fremd = neu("Fremdmehl Geheim", "1 kg", nummer="FR-1", unternehmen=uid + 1, preis=99.0)    # anderes Unternehmen
    con.execute("INSERT INTO rezepte (name, menge, einheit, created_at, aktiv) VALUES ('Mehlprobe', 10, 'kg', ?, 1)", (jetzt,))
    rez = con.execute("SELECT MAX(id) FROM rezepte").fetchone()[0]
    try:
        con.execute("UPDATE rezepte SET unternehmen_id=? WHERE id=?", (uid, rez))
    except sqlite3.OperationalError:
        pass
    con.commit()

    pr = lt.starten(HIER, DATEN)
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PW, "passwort2": PW, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin").split("=", 1)[1]
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            for gname, vp, mobil in (("Computer", {"width": 1280, "height": 900}, False), ("iPhone", {"width": 390, "height": 844}, True), ("iPad", {"width": 820, "height": 1180}, True)):
                ctx = b.new_context(viewport=vp, is_mobile=mobil, has_touch=mobil)
                ctx.add_cookies([{"name": "admin", "value": admin, "url": lt.BASIS}])
                seite = ctx.new_page()
                posts = []
                seite.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
                fehler = []
                seite.on("pageerror", lambda e: fehler.append(str(e)[:120]))
                seite.goto(lt.BASIS + f"/admin/kalkulation/rezept?id={rez}", wait_until="load")
                k = gname + " "
                eing = seite.locator(".op-auswahl-eingabe").first
                melde("S1 " + k, "Zutatenauswahl ist ein Suchfeld (kein gewöhnliches Menü)", eing.count() == 1 and seite.locator("select[name=product_id].op-auswahl-versteckt").count() == 1)

                def treffer(text, alle=False):
                    eing.fill("")
                    eing.fill(text)
                    seite.wait_for_timeout(120)
                    if alle:
                        for _ in range(12):
                            n0 = seite.locator(".op-auswahl-liste .op-auswahl-eintrag").count()
                            seite.locator(".op-auswahl-liste").evaluate("e => { e.scrollTop = e.scrollHeight; }")
                            seite.wait_for_timeout(120)
                            if seite.locator(".op-auswahl-liste .op-auswahl-eintrag").count() == n0:
                                break
                    return [t.strip().split(" · ")[0] for t in seite.locator(".op-auswahl-liste .op-auswahl-eintrag b").all_inner_texts()]

                t1 = treffer("Mehl", alle=True)
                melde("S2 " + k, "„Mehl“ findet Wortanfang, Mitte und Ende (alle 7 Sorten, auch hinter 300 weiteren Treffern erreichbar)", all(m in t1 for m in MEHL) and all(m in t1 for m in ["Weizenmehl Type 550", "Dinkelmehl Type 630", "Mandelmehl", "Roggenvollkornmehl", "Mehl glutenfrei"]), t1[:6])
                rangs = t1[:3]
                melde("S3 " + k, "Wortanfang vor „mitten im Wort“ (Mehl … vor Weizenmehl), danach alphabetisch", rangs[0].lower().startswith("mehl") and t1.index("Mehl glutenfrei") < t1.index("Mandelmehl") < t1.index("Weizenmehl Type 550"), t1[:6])
                melde("S4 " + k, "Anzahl der Treffer wird angezeigt", "Treffer" in seite.locator(".op-auswahl-zahl").inner_text(), seite.locator(".op-auswahl-zahl").inner_text())
                melde("S5 " + k, "Treffer werden hervorgehoben", seite.locator(".op-auswahl-liste mark").count() > 0)
                a, b2 = sorted(treffer("mehl type 550", True)), sorted(treffer("TYPE 550 MEHL", True))
                melde("S6 " + k, "„Mehl Type 550“ = „TYPE 550 MEHL“ (Reihenfolge und Schreibweise egal)", a == b2 and "Weizenmehl Type 550" in a and "Dinkelmehl Type 630" not in a, (a, b2))
                melde("S7 " + k, "Tippfehler: Weiznmehl → Weizenmehl", "Weizenmehl Type 550" in treffer("Weiznmehl"), treffer("Weiznmehl")[:3])
                melde("S8 " + k, "Tippfehler: Vanile → Vanille", any("Vanille" in x for x in treffer("Vanile")))
                melde("S9 " + k, "Tippfehler: Haselnus → Haselnuss", any("Haselnuss" in x for x in treffer("Haselnus")))
                melde("S10 " + k, "Umlaute: „Suessrahm“ findet Süßrahmbutter, „strassburger“ findet Straßburger, „roestkaffee“ findet Röstkaffee",
                      any("Süßrahm" in x for x in treffer("suessrahm")) and any("Straßburger" in x for x in treffer("strassburger")) and any("Röstkaffee" in x for x in treffer("roestkaffee")))
                melde("S11 " + k, "Artikelnummer (Lieferant) wird gefunden, auch ohne Bindestrich", any("Dinkelmehl" in x for x in treffer("MH-101")) and any("Dinkelmehl" in x for x in treffer("mh101")))
                melde("S12 " + k, "Lieferant wird durchsucht („Hofmühle“)", treffer("Hofmühle") == ["Weizenmehl Type 550"], treffer("Hofmuehle"))
                tn = treffer("qqqxyz")
                melde("S13 " + k, "Kein Treffer: verständlicher Hinweis", tn == [] and "Kein Treffer" in seite.locator(".op-auswahl-leer").inner_text())
                treffer("Weizenmehl Type 550")
                eintraege = seite.locator(".op-auswahl-liste .op-auswahl-eintrag")
                infos = [eintraege.nth(i).locator("small").inner_text() for i in range(eintraege.count())]
                melde("S14 " + k, "Gleichnamige Artikel sind unterscheidbar (Packung, Lieferant, Nummer, Preis)", eintraege.count() == 2 and len(set(infos)) == 2 and all("Art.-Nr." in i and "Lieferant" in i and "netto" in i for i in infos), infos)
                treffer("testmehl")
                anz0 = seite.locator(".op-auswahl-liste .op-auswahl-eintrag").count()
                seite.locator(".op-auswahl-liste").evaluate("e => { e.scrollTop = e.scrollHeight; }")
                seite.wait_for_timeout(200)
                seite.locator(".op-auswahl-liste").evaluate("e => { e.scrollTop = e.scrollHeight; }")
                seite.wait_for_timeout(200)
                anz1 = seite.locator(".op-auswahl-liste .op-auswahl-eintrag").count()
                melde("S15 " + k, "Große Treffermenge (300): Liste lädt beim Scrollen nach, nichts bleibt unerreichbar", anz0 <= 60 and anz1 > anz0, (anz0, anz1))
                tx = treffer("fremdmehl")
                melde("S16 " + k, "Artikel eines anderen Unternehmens erscheinen nicht", tx == [])
                # Auswahl per Tastatur: Enter wählt, schickt NICHT ab
                treffer("Mandelmehl")
                posts.clear()
                eing.press("ArrowDown") if False else None
                eing.press("Enter")
                seite.wait_for_timeout(250)
                wert = seite.locator("select[name=product_id]").evaluate("e => e.value")
                melde("S17 " + k, "Enter wählt den Artikel (richtige interne ID) und sendet das Formular nicht ab", wert == str(ids["Mandelmehl"]) and not posts and eing.input_value().startswith("Mandelmehl"), (wert, ids["Mandelmehl"], posts))
                # Freitext darf nicht gültig sein
                eing.fill("Weizen")
                seite.wait_for_timeout(100)
                wert2 = seite.locator("select[name=product_id]").evaluate("e => e.value")
                melde("S18 " + k, "Freitext ohne Auswahl: Wert leer (kein ungültiger Artikel möglich)", wert2 == "")
                seite.locator("form:has(select[name=product_id]) input[name=menge]").fill("2")
                posts.clear()
                zahl0 = con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE rezept_id=?", (rez,)).fetchone()[0]
                seite.locator("form:has(select[name=product_id]) button[type=submit]").click()
                seite.wait_for_timeout(500)
                melde("S19 " + k, "Absenden mit Freitext statt Auswahl: es wird nichts gespeichert (kein ungültiger Artikel)", con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE rezept_id=?", (rez,)).fetchone()[0] == zahl0, posts)
                # Auswahl per Klick/Tippen
                treffer("Roggenvollkorn")
                eintrag = seite.locator(".op-auswahl-liste .op-auswahl-eintrag").first
                eintrag.tap() if mobil else eintrag.click()
                seite.wait_for_timeout(200)
                wert3 = seite.locator("select[name=product_id]").evaluate("e => e.value")
                melde("S20 " + k, "Auswahl per " + ("Tippen" if mobil else "Mausklick"), wert3 == str(ids["Roggenvollkornmehl"]), wert3)
                vorher = con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE rezept_id=?", (rez,)).fetchone()[0]
                seite.locator("form:has(select[name=product_id]) input[name=menge]").fill("2")
                seite.locator("form:has(select[name=product_id]) button[type=submit]").click()
                seite.wait_for_load_state("load")
                seite.wait_for_timeout(500)
                row = con.execute("SELECT product_id FROM rezept_zutaten WHERE rezept_id=? ORDER BY id DESC LIMIT 1", (rez,)).fetchone()
                nachher = con.execute("SELECT COUNT(*) FROM rezept_zutaten WHERE rezept_id=?", (rez,)).fetchone()[0]
                melde("S21 " + k, "Speichern: richtiger Artikel (ID) wird der Zutat zugeordnet", nachher == vorher + 1 and row and row[0] == ids["Roggenvollkornmehl"], (vorher, nachher, row and row[0]))
                if gname == "Computer" and FOTOS:
                    os.makedirs(FOTOS, exist_ok=True)
                    seite.goto(lt.BASIS + f"/admin/kalkulation/rezept?id={rez}")
                    seite.locator(".op-auswahl-eingabe").first.fill("mehl")
                    seite.wait_for_timeout(200)
                    seite.screenshot(path=os.path.join(FOTOS, "suche_rezept_computer.png"))
                if mobil and FOTOS:
                    seite.goto(lt.BASIS + f"/admin/kalkulation/rezept?id={rez}")
                    seite.locator(".op-auswahl-eingabe").first.fill("mehl")
                    seite.wait_for_timeout(200)
                    seite.screenshot(path=os.path.join(FOTOS, f"suche_rezept_{gname.lower()}.png"))
                melde("S22 " + k, "Keine Skriptfehler auf der Seite", not fehler, fehler)
                ctx.close()
            # neu angelegt / geändert: bei neuem Seitenaufruf sofort in der Auswahl
            neu("Kokosmehl Bio", "1 kg", nummer="KM-1", preis=4.0)
            con.execute("UPDATE products SET name='Hirsemehl neu benannt' WHERE id=?", (ids["Zucker fein"],))
            con.commit()
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_cookies([{"name": "admin", "value": admin, "url": lt.BASIS}])
            seite = ctx.new_page()
            seite.goto(lt.BASIS + f"/admin/kalkulation/rezept?id={rez}")
            e2 = seite.locator(".op-auswahl-eingabe").first
            e2.fill("kokosmehl"); seite.wait_for_timeout(120)
            n1 = [x.split(" · ")[0] for x in seite.locator(".op-auswahl-liste .op-auswahl-eintrag b").all_inner_texts()]
            e2.fill("hirsemehl"); seite.wait_for_timeout(120)
            n2 = [x.split(" · ")[0] for x in seite.locator(".op-auswahl-liste .op-auswahl-eintrag b").all_inner_texts()]
            e2.fill("zucker fein"); seite.wait_for_timeout(120)
            n3 = [x.split(" · ")[0] for x in seite.locator(".op-auswahl-liste .op-auswahl-eintrag b").all_inner_texts()]
            melde("S23", "Neu angelegter und umbenannter Artikel sind sofort auswählbar; alter Name nicht mehr", "Kokosmehl Bio" in n1 and "Hirsemehl neu benannt" in n2 and "Hirsemehl neu benannt" not in n3, (n1, n2, n3))
            # Preise nur dort, wo die Seite sie ohnehin zeigt: Mindestbestand-Auswahl enthält keinen Preis
            ctx.close()
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_cookies([{"name": "admin", "value": admin, "url": lt.BASIS}])
            seite = ctx.new_page()
            lok = ["schwarzenbek"]
            if lok:
                seite.goto(lt.BASIS + f"/admin/location?id={lok[0]}&tab=mindestbestand", wait_until="load")
                html = seite.content()
                melde("S24", "Mindestbestand: Produktauswahl durchsuchbar, ohne Einkaufspreise in den Optionen", seite.locator(".op-auswahl-eingabe").count() >= 1 and "netto" not in html.split("op-auswahl")[0][-0:] and 'data-info="' in html and "netto\"" not in html and " netto" not in "".join(seite.locator("option[data-info]").evaluate_all("els => els.map(e => e.getAttribute('data-info'))")), html.count("op-auswahl"))
            ctx.close()
            # globale Suche: Reihenfolge und Rechte
            _, txt, _ = lt.ruf("/api/suche?q=" + urllib.parse.quote("mehl"), cookie="admin=" + admin)
            try:
                dat = json.loads(txt)
            except Exception:
                dat = {"gruppen": []}
            art = next((g for g in dat["gruppen"] if g["bereich"] == "artikel"), None)
            titel = [x["titel"] for x in art["treffer"]] if art else []
            melde("S25", "Globale Suche „mehl“: Artikel gefunden, Wortanfang-Treffer zuerst", bool(titel) and titel[0].lower().startswith("mehl"), titel[:5])
            _, txt, _ = lt.ruf("/api/suche?q=" + urllib.parse.quote("fremdmehl"), cookie="admin=" + admin)
            melde("S26", "Globale Suche zeigt keinen Artikel eines anderen Unternehmens", "Fremdmehl" not in txt)
            _, txt, _ = lt.ruf("/api/suche?q=" + urllib.parse.quote("hofmuehle"), cookie="admin=" + admin)
            melde("S27", "Globale Suche findet Artikel über den Lieferanten", "Weizenmehl" in txt, txt[:200])
            # Kundenbestellungen / Aufträge / interne Bestellungen: serverseitige Suche mit denselben Regeln
            con.execute("INSERT INTO kb_bestellungen (unternehmen_id, quelle, fremd_id, bestellnummer, kunde_name, kunde_email, kunde_telefon, abholdatum, status, eingegangen_am) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (uid, "manuell", "f4711", "KB-4711", "Jürgen Müller-Lüdenscheidt", "jm@example.invalid", "040 123456", "2026-12-24", "offen", jetzt))
            bid = con.execute("SELECT MAX(id) FROM kb_bestellungen").fetchone()[0]
            con.execute("INSERT INTO kb_posten (bestellung_id, produkt, menge) VALUES (?,?,1)", (bid, "Erdbeertorte Sahne"))
            con.commit()
            def kb(q, pfad="/admin/kundenbestellungen"):
                _, t, _ = lt.ruf(pfad + "?suche=" + urllib.parse.quote(q) + "&q2=" + urllib.parse.quote(q), cookie="admin=" + admin)
                return t
            for q, name in (("mueller", "Teilwort + Umlaut (ue)"), ("lüdensch", "Teilwort mitten im Nachnamen"), ("jürgen müller", "mehrere Begriffe"), ("4711", "Bestellnummer"), ("040123456", "Telefonnummer ohne Leerzeichen"),
                            ("erdbeertorte", "bestelltes Produkt"), ("24.12.", "Abholdatum deutsch"), ("muelle lüdenscheid", "Tippfehler/fehlender Buchstabe")):
                melde("S28", f"Kundenbestellungen finden „{q}“ ({name})", "KB-4711" in kb(q) or "Jürgen" in kb(q), q)
            melde("S29", "Kundenbestellungen: Unsinn findet nichts", "KB-4711" not in kb("qqqxyz"))
            # Standortbeschränkung: ein Standortgerät findet nur Aufträge des eigenen Standorts, auch über die Suche
            for fid, nr, name, ort in (("f1", "KB-5001", "Zimtschnecke Eigen", "schwarzenbek"), ("f2", "KB-5002", "Zimtschnecke Fremd", "buechen")):
                con.execute("INSERT INTO kb_bestellungen (unternehmen_id, quelle, fremd_id, bestellnummer, kunde_name, abholdatum, status, eingegangen_am, standort) VALUES (?,?,?,?,?,?,?,?,?)",
                            (uid, "manuell", fid, nr, name, "2026-12-24", "offen", jetzt, ort))
            con.commit()
            sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
            _, ts, _ = lt.ruf("/standort/auftraege?suche=zimtschnecke", cookie=sz)
            melde("S30", "Standortgerät: Suche findet nur Aufträge des eigenen Standorts (KB-5001 ja, KB-5002 nein)", "KB-5001" in ts and "KB-5002" not in ts, ts[:160])
            _, ta, _ = lt.ruf("/admin/auftraege?suche=zimtschnecke", cookie="admin=" + admin)
            melde("S31", "Verwaltung findet beide (Suche über alle Standorte)", "KB-5001" in ta and "KB-5002" in ta)
            b.close()
    finally:
        pr.terminate()
        con.close()
    print(f"\nErgebnis: {ok}/{alle} bestanden")
    return 0 if ok == alle else 1


if __name__ == "__main__":
    sys.exit(main())
