#!/usr/bin/env python3
"""Bestelllink im echten Browser, Stand aus einer echten Wegwerf-Zentrale, WooCommerce nachgebaut. Nur künstliche Daten, keine Mails. Optional: --fotos ORDNER"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

os.environ.setdefault("LASTTEST_PORT", "8795")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import lasttest as lt  # noqa: E402

DATEN, GEHEIM, WP = "/tmp/op-bestelllink", "bestelllink-geheimnis", "http://127.0.0.1:8796"
OK = N = 0


def pruefe(nr, text, b, d=""):
    global OK, N
    N += 1
    OK += bool(b)
    print(f"  {'OK    ' if b else 'FEHLER'} {nr} {text}" + ("" if b else f"  [{str(d)[:900]}]"))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--fotos")
    a = a.parse_args()
    import auftraege as au
    import bestellstand as bst
    import datenbank as dbk
    import kundenbestellungen as kb
    from playwright.sync_api import sync_playwright
    os.environ["NO_PROXY"] = "127.0.0.1"
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.nur_daten(DATEN)
    zentrale = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM})
    db = os.path.join(DATEN, "bestellsystem.db")
    kb.DB_PATH = db
    au.init(db, kb)
    ordner = tempfile.mkdtemp(prefix="opb")
    abhol = (date.today() + timedelta(days=4)).isoformat()
    wp_posten = [[500, 5001, 2, "Waldbeere – Nougat, 20 cm"], [600, 0, 1, "Mix-Box <24>"], [610, 0, 1, "Alte Sorte"], [900, 0, 1, "Mobile Eisvitrine"]]
    lage = {"optionen": {"opb_modus": "ein", "woocommerce_email_from_address": "test@example.invalid"}, "bestellungen": {
        "41": {"status": "on-hold", "summe": 154, "meta": {"_opr2_pickup_date": abhol, "_opr2_pickup_location": "Schwarzenbek"}, "posten": wp_posten},
        "42": {"status": "on-hold", "summe": 20, "meta": {"_opr2_pickup_date": (date.today() - timedelta(days=92)).isoformat()}, "posten": wp_posten[:1]}}}

    def setze(**k):
        jetzt = json.load(open(ordner + "/lage.json")) if os.path.exists(ordner + "/lage.json") else lage
        for w in ("zentrale_aus", "verfaelscht"):
            jetzt.pop(w, None)
        jetzt["optionen"].update(k.pop("optionen", {}))
        jetzt.update(k)
        json.dump(jetzt, open(ordner + "/lage.json", "w"))
        for f in glob.glob(ordner + "/t_*"):
            os.remove(f)
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def hole(weg):
        return oeffner.open(WP + weg, timeout=20).read().decode()
    php = None
    try:
        ok, _, bid = kb.aufnehmen({"quelle": "webshop", "fremd_id": "41", "bestellnummer": "41", "abholdatum": abhol, "abholzeit": "ab 12 Uhr", "standort": "Schwarzenbek", "summe": 154, "kunde_name": "Geheim Name",
                                   "kunde_email": "kunde@example.invalid", "kundennotiz": "Geheime Notiz", "posten": [{"produkt": "Waldbeere – Nougat", "variante": "20 cm", "menge": 2, "hinweis": "interner Hinweis"}, {"produkt": "Mix-Box <24>", "menge": 1, "abholdatum": "2099-03-04"}]})
        setze()
        php = subprocess.Popen(["php", "-S", "127.0.0.1:8796", os.path.join(HIER, "werkzeuge", "wordpress_bestelllink_seite.php")], stdout=subprocess.DEVNULL, stderr=open(ordner + "/php.log", "w"),
                               env={**os.environ, "ORDNER": ordner, "GEHEIM": GEHEIM, "BASIS": lt.BASIS})
        for _ in range(50):
            try:
                hole("/bild.svg")
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        print("Schnittstelle der Zentrale")

        def abruf(daten, signatur=None, zweck=bst.ZWECK_ANFRAGE):
            roh = json.dumps(daten).encode()
            q = urllib.request.Request(lt.BASIS + "/api/shop/wordpress-bestellstand", data=roh, headers={"Content-Type": "application/json", "X-OP-Bestellstand-Signatur": signatur or bst.sr._signatur(GEHEIM, zweck, roh)})
            try:
                with oeffner.open(q, timeout=20) as r:
                    return r.status, r.read(), r.headers
            except urllib.error.HTTPError as f:
                return f.code, f.read(), f.headers
        frage = lambda **k: {"typ": bst.TYP, "zeit": int(time.time() * 1000), "nonce": os.urandom(16).hex(), "id": 41, "bestellnummer": "41", **k}  # noqa: E731
        f1 = frage()
        st, roh, kopf = abruf(f1)
        d = json.loads(roh)
        pruefe("Z1", "signierter Abruf mit signierter Antwort", st == 200 and d["gefunden"] and d["status"] == "offen" and kopf["X-OP-Bestellstand-Antwort"] == bst.antwort_signieren(GEHEIM, f1["nonce"], roh), (st, d))
        pruefe("Z2", "keine Angaben zur Person, keine Hinweise", not any(x in roh.decode() for x in ("Geheim", "example.invalid", "Hinweis", "kunde")), roh)
        pruefe("Z3", "falsche Signatur, fremder Zweck, alte Zeit abgewiesen", [abruf(frage(), "0" * 64)[0], abruf(frage(), zweck=b"op-shopregeln-v1\n")[0], abruf(frage(zeit=1))[0]] == [401, 401, 409])
        pruefe("Z4", "fremde Bestellnummer: nichts gefunden, keine Daten", json.loads(abruf(frage(bestellnummer="40"))[1]).keys() == {"ok", "version", "nonce", "gefunden"})
        print("Mail und Link")
        link = hole("/link?id=41")
        m = hole("/mail?art=customer_on_hold_order")
        pruefe("L1", "Knopf nur in Kundenmails, nicht beim Betrieb", link in m and hole("/mail?art=customer_on_hold_order&betrieb=1") == "" and hole("/mail?art=new_order") == "" and "Meine Bestellung ansehen: " + link in hole("/mail?art=customer_on_hold_order&text=1"), m)
        setze(optionen={"opb_modus": "aus"})
        pruefe("L2", "ausgeschaltet: kein Knopf, Link führt nirgendwohin", hole("/mail?art=customer_on_hold_order") == "" and hole(link[len(WP):]) == "NORMALE SEITE")
        setze(optionen={"opb_modus": "ein"})
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium"))

            def neu(breite=1100):
                c = br.new_context(viewport={"width": breite, "height": 900}, device_scale_factor=2)
                return c, c.new_page()
            c, s = neu()
            foto = lambda s, n: a.fotos and s.screenshot(path=os.path.join(a.fotos, n + ".png"), full_page=True)  # noqa: E731
            r = s.goto(link)
            kopf = r.headers
            text = s.inner_text("main")
            pruefe("L3", "Bestellung sichtbar, Schlüssel nicht mehr in der Adresse", "Bestätigt" in text and s.url == WP + "/?opa-bestellung=ansehen" and "2 × Waldbeere – Nougat, 20 cm" in text and "Mix-Box <24>" in text and "154,00 €" in text and "ab 12 Uhr" in text, (s.url, text))
            pruefe("A1b", "abweichender Abholtag steht am Artikel, sonst nirgends", text.count("Abholung 04.03.2099") == 1 and "Mix-Box <24> Abholung 04.03.2099" in " ".join(text.split()), text)
            pruefe("L4", "nicht zwischenspeichern, nicht in Suchmaschinen, keine Weitergabe der Adresse", "no-store" in kopf["cache-control"] and "noindex" in kopf["x-robots-tag"] and kopf["referrer-policy"] == "no-referrer", kopf)
            pruefe("L5", "keine Skripte, Cookie für Skripte unlesbar", s.locator("script").count() == 0 and s.evaluate("document.cookie").find("opa_bestellung") < 0 and any(x["name"] == "opa_bestellung" and x["httpOnly"] and x["sameSite"] == "Lax" for x in c.cookies()))
            pruefe("L6", "vor der Abholung kein erneutes Bestellen", s.locator("form").count() == 0)
            foto(s, "bestelllink-bestaetigt")
            c2, s2 = neu()
            schlecht = [link[:-1] + ("0" if link[-1] != "0" else "1"), link.replace("41-", "42-"), hole("/link?id=42"), WP + "/?opa-bestellung=ansehen", WP + "/?opa-bestellung=41", WP + "/?opa-bestellung=99-" + "a" * 64, WP + "/?opa-bestellung[]=x"]
            antworten = [(s2.goto(x).status, s2.inner_text("main")) for x in schlecht]
            pruefe("L7", "falscher, fremder, abgelaufener, unbekannter Link: immer dieselbe Antwort", {x[0] for x in antworten} == {404} and len({x[1] for x in antworten}) == 1, antworten)
            anfragen = open(ordner + "/anfragen").read()
            s.reload()
            pruefe("L8", "Neuladen belastet die Zentrale nicht", open(ordner + "/anfragen").read() == anfragen and "Geheim" not in anfragen)
            print("Aktueller Stand")
            con = dbk.verbinden(db)
            pid = con.execute("SELECT id FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bid,)).fetchone()[0]
            con.close()
            au.posten_aendern(bid, {pid: {"menge": "3"}}, None, [], "199", "Test")
            setze()
            s.reload()
            text = s.inner_text("main")
            pruefe("A1", "in der Zentrale geänderte Menge und Summe erscheinen", "3 × Waldbeere" in text and "199,00 €" in text, text)
            setze(zentrale_aus=1)
            s.reload()
            text = s.inner_text("main")
            pruefe("A2", "Zentrale aus: Hinweis und Stand vom Bestelleingang", "gerade nicht abrufbar" in text and "2 × Waldbeere" in text and "154,00 €" in text, text)
            con = dbk.verbinden(db)
            con.execute("UPDATE kb_bestellungen SET abholstatus='abgeholt' WHERE id=?", (bid,))
            con.commit()
            setze(verfaelscht=1)
            s.reload()
            pruefe("A3", "verfälschte Antwort wird nicht geglaubt", "gerade nicht abrufbar" in s.inner_text("main") and "Abgeschlossen" not in s.inner_text("main"))
            print("Erneut bestellen")
            setze()
            s.reload()
            text = s.inner_text(".nochmal")
            pruefe("E1", "nach der Abholung: Torte und Box bestellbar, alte Sorte benannt, Vitrine nicht dabei", "Abgeholt" in s.inner_text("main") and s.locator(".artikel form").count() == 2 and "Alte Sorte" in text and "Zurzeit nicht bestellbar" in text and "Eisvitrine" not in text, text)
            vorher = json.load(open(ordner + "/lage.json"))["bestellungen"]
            s.get_by_role("button", name="Waldbeere – Nougat, 20 cm erneut bestellen").click()
            s.locator(".gut").wait_for()
            korb = lambda s: json.loads(s.request.get(WP + "/korb").text())  # noqa: E731
            pruefe("E2", "genau diese Größe und Menge im Warenkorb, ohne alten Termin", korb(s) == {"500-5001": {"quantity": 2, "attr": {"attribute_groesse": "20 cm"}}}, korb(s))
            foto(s, "bestelllink-erneut-rechner")
            s.reload()
            pruefe("E3", "Neuladen legt nichts noch einmal hinein", korb(s)["500-5001"]["quantity"] == 2 and s.locator(".gut").count() == 0)
            s.get_by_role("button", name="Alle verfügbaren Produkte erneut bestellen").click()
            text = s.inner_text("main")
            pruefe("E4", "alle: vorhandener Korb bleibt, neue Menge genannt, Nichtverfügbares genannt", {k: v["quantity"] for k, v in korb(s).items()} == {"500-5001": 4, "600-0": 1} and "jetzt 4 im Warenkorb" in text and "Zurzeit nicht bestellbar: Alte Sorte" in text, (korb(s), text))
            pruefe("E5", "alte Bestellung unverändert", json.load(open(ordner + "/lage.json"))["bestellungen"] == vorher)
            s.request.post(WP + "/?opa-bestellung=ansehen", form={"marke": "falsch", "position": "alle"})
            s2.request.post(WP + "/?opa-bestellung=ansehen", form={"marke": "x", "position": "alle"})
            pruefe("E6", "ohne gültige Formularmarke oder ohne Link passiert nichts", korb(s)["500-5001"]["quantity"] == 4 and not korb(s2))
            s.request.post(WP + "/?opa-bestellung=ansehen", form={"marke": s.locator("[name=marke]").first.get_attribute("value"), "position": "14"})
            pruefe("E7", "Vitrine lässt sich auch mit gebasteltem Aufruf nicht übernehmen", set(korb(s)) == {"500-5001", "600-0"}, korb(s))
            c3, t = neu(360)
            t.goto(link)
            quer = t.evaluate("document.documentElement.scrollWidth-innerWidth")
            klein = t.locator("main button:visible, main a:visible").evaluate_all("l=>l.filter(e=>e.getBoundingClientRect().height<44).length")
            pruefe("E8", "Telefon 360 Pixel: nichts ragt heraus, Knöpfe groß genug", quer <= 0 and klein == 0, (quer, klein))
            foto(t, "bestelllink-telefon")
            print("Sperren und Storno")
            con.execute("UPDATE kb_bestellungen SET storniert=1 WHERE id=?", (bid,))
            con.commit()
            con.close()
            setze()
            s.reload()
            pruefe("S1", "storniert: klar benannt, kein erneutes Bestellen", "Storniert" in s.inner_text("main") and s.locator("form").count() == 0)
            hole("/aktion?was=opb_neu")
            neuer = hole("/link?id=41")
            pruefe("S2", "erneuert: alter Link und offene Seite ungültig, neuer gilt", neuer != link and s.reload().status == 404 and s2.goto(link).status == 404 and s2.goto(neuer).status == 200)
            hole("/aktion?was=opb_sperren")
            pruefe("S3", "gesperrt: kein Link, kein Knopf in der Mail", hole("/link?id=41") == "" and hole("/mail?art=customer_completed_order") == "" and s2.reload().status == 404)
            hole("/aktion?was=opb_neu")
            pruefe("S4", "nach dem Sperren wird kein früherer Link wieder gültig", hole("/link?id=41") not in ("", link, neuer) and s2.goto(neuer).status == 404)
            br.close()
        warn = [z for z in open(ordner + "/php.log") if any(w in z for w in ("Warning", "Fatal", "Notice", "Deprecated"))]
        pruefe("W1", "keine PHP-Warnung", not warn, warn[:4])
    finally:
        if php:
            php.terminate()
        zentrale.terminate()
        zentrale.wait(timeout=20)
        shutil.rmtree(DATEN, ignore_errors=True)
        shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{OK}/{N} bestanden")
    return OK != N


if __name__ == "__main__":
    sys.exit(main())
