#!/usr/bin/env python3
"""Verkaufsregeln über echte Web-Anfragen gegen eine eigene Wegwerf-Instanz: Verwaltungsseiten, Rechte, signierter Abgleich.

Nur künstliche Daten.  Aufruf:  python3 werkzeuge/shopregeln_web.py [--fotos <Ordner>]"""
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request

os.environ.setdefault("LASTTEST_PORT", "8791")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import lasttest as lt  # noqa: E402
import shoptest_web as sw  # noqa: E402

sw.DATEN = "/tmp/op-shopregeln-web"
GEHEIM = "regeltest-geheimnis"
melde = sw.melde


def main():
    import onlineshop  # noqa: F401
    import shopregeln as sr
    fotos = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
    shutil.rmtree(sw.DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""
    lt.nur_daten(sw.DATEN)
    p = lt.starten(HIER, sw.DATEN, {"WEBSHOP_SECRET": GEHEIM})
    try:
        schluessel = open(os.path.join(sw.DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": sw.PASSWORT, "passwort2": sw.PASSWORT,
                                          "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": sw.PASSWORT, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin")

        def senden(seite, **felder):
            _, seitentext, _ = lt.ruf(seite, cookie=admin)
            koerper = urllib.parse.urlencode({**felder, "op_merkmal": lt.merkmal(seitentext)}, doseq=True).encode()
            _, _, k = lt.ruf("/admin/shop/aktion", koerper, cookie=admin)
            return urllib.parse.unquote_plus(k.get("Location", ""))
        produkt = dict(aktion="produkt_speichern", name="Torte Eins", art="torte", preis="30,00", max_menge="50", sichtbar="1", wp_id="101", allergene=["milch", "ei"], spuren=["schalenfruechte"],
                       zutaten="Sahne, Eier", allergene_geprueft="1", bild_alt="Testbild", stueck="1", optionen_text="[Größe] wahl pflicht\nKlein 15 cm | 0 | 4-6 Personen | Woo 1011\nGroß 20 cm | 8,00 | 8-12 Personen | Woo 1012")
        z = senden("/admin/shop/produkt", **produkt)
        _, seite, _ = lt.ruf("/admin/shop/produkt?id=1", cookie=admin)
        melde("R1", "Produkt mit Allergenen, Personenzahl und WordPress-Nummer gespeichert und wieder angezeigt", "id=1" in z and 'value="milch" checked' in seite and "| 8-12 Personen | Woo 1012" in seite
              and "Zuletzt bestätigt" in seite, z)
        senden("/admin/shop/produkt", aktion="produkt_speichern", name="Pralinenbox", art="praline", preis="45,00", max_menge="50", sichtbar="1", stueck="24", wp_id="201")
        melde("R2", "unbekanntes Allergen über ein verändertes Formular abgewiesen", "error" in senden("/admin/shop/produkt", **{**produkt, "name": "X", "wp_id": "", "allergene": ["<b>"]}))

        s = "/admin/shop/mengen"
        senden(s, aktion="tagesmenge_neu", fuer="g:torte", menge="20")
        senden(s, aktion="tagesmenge_neu", fuer="p:1", menge="5", von="2027-02-14", grund="Valentin <script>")
        senden(s, aktion="schluss_neu", fuer="g:torte", uhrzeit="12:00")
        senden(s, aktion="rabattgruppe_neu", produktart="praline", einheit="stueck", ab_menge="251", prozent="5", bezeichnung="Mengenrabatt")
        z = senden(s, aktion="tagesmenge_neu", fuer="p:1", menge="7", von="2027-02-14")
        _, seite, _ = lt.ruf(s, cookie=admin)
        melde("R3", "Regeln angezeigt, Eingaben unschädlich ausgegeben", all(x in seite for x in ("20 Stück", "14.02.2027", "bis 12:00 Uhr", "ab 251 Einzelstücken", "Valentin &lt;script&gt;")))
        melde("R4", "doppelte Tagesregel: verständliche Meldung, nichts gespeichert", "schon eine Regel" in z and len(sw.sql("SELECT id FROM shop_tagesregeln")) == 3, z)
        rid = sw.sql("SELECT id FROM shop_tagesregeln WHERE von='2027-02-14'")[0][0]
        senden(s, aktion="tagesregel_loeschen", nummer=str(rid))
        melde("R5", "Regel gelöscht", len(sw.sql("SELECT id FROM shop_tagesregeln")) == 2)

        z = senden("/admin/shop/verkaufsaktion", aktion="verkaufsaktion_speichern", nummer="", name="Winteraktion", von="2026-12-01T08:00", bis="2035-01-31T18:00", produkte=["1", "2"], platz_kategorie="1", platz_seite="1",
                   beschreibung="Test & Text")
        _, seite, _ = lt.ruf("/admin/shop/verkaufsaktion?id=1", cookie=admin)
        melde("R6", "Aktion als Entwurf mit Vorschau", "id=1" in z and "Entwurf" in seite and "Vorschau" in seite and "Test &amp; Text" in seite and "/aktion/winteraktion/" in seite, z)
        senden("/admin/shop/verkaufsaktion?id=1", aktion="verkaufsaktion_status", nummer="1", status="freigegeben")
        _, seite, _ = lt.ruf("/admin/shop/aktionen", cookie=admin)
        melde("R7", "freigegebene Aktion läuft", ">läuft<" in seite)

        def abruf(daten, signatur=None, zweck=sr.ZWECK_ANFRAGE):
            roh = json.dumps(daten).encode()
            req = urllib.request.Request(lt.BASIS + "/api/shop/wordpress-abgleich", data=roh, headers={"Content-Type": "application/json", "X-OP-Regeln-Signatur": signatur or sr._signatur(GEHEIM, zweck, roh)})
            try:
                with lt.OEFFNER.open(req, timeout=30) as a:
                    return a.status, a.read(), a.headers
            except urllib.error.HTTPError as f:
                return f.code, f.read(), f.headers
        anfrage = lambda **k: {"typ": sr.ABGLEICH_TYP, "zeit": int(time.time() * 1000), "nonce": os.urandom(16).hex(), "stand": {"revision": 0, "fehler": []}, **k}      # noqa: E731
        katalog = [{"wp_id": 101, "name": "Torte Eins", "status": "publish", "preis_cent": 3000, "beschreibung": "", "varianten": [{"wp_id": 1011, "name": "15 cm", "preis_cent": 3000}, {"wp_id": 1012, "name": "20 cm", "preis_cent": 3900}]},
                   {"wp_id": 202, "name": "Eispralinen Nuß", "status": "publish", "preis_cent": 4500, "kategorien": ["Eispralinen"], "varianten": []}]
        a1 = anfrage(katalog=katalog)
        st, roh, k = abruf(a1)
        d = json.loads(roh)
        melde("R8", "signierter Abruf: Antwort gültig unterschrieben und an die Anfrage gebunden", st == 200 and d["ok"] and k["X-OP-Regeln-Antwort"] == sr.antwort_signieren(GEHEIM, a1["nonce"], roh)
              and len(d["regeln"]["produkte"]) == 2 and d["regeln"]["aktionen"][0]["plaetze"] == ["kategorie", "seite"])
        melde("R9", "ohne gültige Signatur, mit fremdem Zweck oder doppelt: abgewiesen und ohne Inhalt",
              [abruf(anfrage(), "0" * 64)[0], abruf(anfrage(), zweck=b"op-sperrtage-v1\n")[0], abruf(a1)[0]] == [401, 401, 409] and b"regeln" not in abruf(anfrage(), "0" * 64)[1])
        _, seite, _ = lt.ruf("/admin/shop/abgleich", cookie=admin)
        melde("R10", "Vergleich zeigt abweichenden Preis und nicht verknüpftes Produkt", "Preis 20 cm" in seite and "38,00 €" in seite and "39,00 €" in seite and "nicht verknüpft" in seite and "Hier übernehmen" in seite)
        z = senden("/admin/shop/abgleich", aktion="wp_uebernehmen", nummer="202", art="praline")
        melde("R11", "Produkt übernommen, Weitergabe noch aus", "Übernommen" in z and sw.sql("SELECT name, art, preis_cent, wp_abgleich FROM shop_produkte WHERE wp_id=202") == [("Eispralinen Nuß", "praline", 4500, 0)], z)
        time.sleep(0.01)
        abruf(anfrage(stand={"revision": d["revision"], "fehler": [{"wp_id": 101, "text": "Preis nicht <b>gesetzt</b>"}]}))
        _, seite, _ = lt.ruf("/admin/shop/abgleich", cookie=admin)
        melde("R12", "Fehlermeldung der Webseite sichtbar und unschädlich", "Torte Eins: Preis nicht &lt;b&gt;gesetzt" in seite)
        s = "/admin/shop/erinnerung"
        _, seite, _ = lt.ruf(s, cookie=admin)
        melde("R16", "Abholerinnerung ab Werk ausgeschaltet, mit Vorschau", ">ausgeschaltet<" in seite and "Erika Muster" in seite and "Eistorte Schoko (20 cm)" in seite)
        z = senden(s, aktion="erinnerung_speichern", an="1", uhrzeit="09:30", betreff="Bis morgen", text="Hallo {name} <b>, {abholtag}: {artikel} {geheim}")
        melde("R17", "unbekannter Platzhalter: Meldung, nichts gespeichert", "geheim" in z and not sw.sql("SELECT * FROM shop_erinnerung"), z)
        senden(s, aktion="erinnerung_speichern", an="1", uhrzeit="09:30", betreff="Bis morgen", text="Hallo {name} <b>, {abholtag}: {artikel}")
        _, seite, _ = lt.ruf(s, cookie=admin)
        melde("R18", "gespeichert, eingeschaltet, Eingaben unschädlich ausgegeben", ">eingeschaltet<" in seite and 'value="09:30"' in seite and "Hallo Erika Muster &lt;b&gt;" in seite and "<b>, " not in seite)
        zu = [lt.ruf(x)[0] for x in ("/admin/shop/erinnerung", "/admin/shop/mengen", "/admin/shop/aktionen", "/admin/shop/verkaufsaktion", "/admin/shop/abgleich")]
        st, _, k = lt.ruf("/admin/shop/aktion", {"aktion": "tagesmenge_neu", "fuer": "g:torte", "menge": "1"})
        melde("R13", "ohne Anmeldung kein Zugriff", all(x in (302, 303, 401, 403) for x in zu) and sw.sql("SELECT menge FROM shop_tagesregeln WHERE typ='menge'") == [(20,)], (zu, st))
        st, oeff, _ = lt.ruf("/api/shop/katalog")
        melde("R14", "öffentliche Schnittstelle verrät keine Tagesmengen", "tagesregeln" not in oeff and "menge\": 20" not in oeff)
        if fotos:
            os.makedirs(fotos, exist_ok=True)
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")
                for name, breite in (("desktop", 1280), ("handy", 390)):
                    c = b.new_context(viewport={"width": breite, "height": 900})
                    n, _, w = admin.partition("=")
                    c.add_cookies([{"name": n, "value": w.split(";")[0], "url": lt.BASIS}])
                    s = c.new_page()
                    for datei, pfad in (("mengen", "/admin/shop/mengen"), ("aktion", "/admin/shop/verkaufsaktion?id=1"), ("abgleich", "/admin/shop/abgleich"), ("erinnerung", "/admin/shop/erinnerung"), ("produkt", "/admin/shop/produkt?id=1")):
                        s.goto(lt.BASIS + pfad)
                        s.screenshot(path=f"{fotos}/{datei}-{name}.png", full_page=True)
                        ueber = s.evaluate("document.documentElement.scrollWidth - innerWidth")
                        melde("R15", f"{datei} {name}: kein seitliches Verschieben", ueber <= 0, ueber)
                b.close()
    finally:
        p.terminate()
        p.wait(timeout=20)
        shutil.rmtree(sw.DATEN, ignore_errors=True)
    n = sum(1 for e in sw.ergebnisse if e[2])
    print(f"\n{n}/{len(sw.ergebnisse)} Prüfungen bestanden.")
    return 0 if n == len(sw.ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
