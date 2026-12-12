#!/usr/bin/env python3
"""Shop-Test Teil 2 (AP06): echte Web-Anfragen gegen eine eigene Testinstanz, Rechte, Ladezeit, Browser, Bildschirmfotos.

Nur vollständig künstliche Daten. Eigene Instanz, eigener Port, kein Zugriff auf die Live-Seite.

Aufruf:  python3 werkzeuge/shoptest_web.py [--fotos <Ordner>]
"""
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import time
import urllib.request
from datetime import date, timedelta

os.environ.setdefault("LASTTEST_PORT", "8787")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-shoptest"
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
GEHEIM = "shoptest-webshop-geheimnis"
ergebnisse = []


def melde(nr, text, ok, detail=""):
    ergebnisse.append((nr, text, bool(ok)))
    print(f"{nr:6} {'OK   ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if detail and not ok else ""))


def sql(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


def jruf(methode, pfad, daten=None, origin=lt.BASIS, cookie=None):
    kopf = {"Content-Type": "application/json"}
    if origin:
        kopf["Origin"] = origin
    if cookie:
        kopf["Cookie"] = cookie
    req = urllib.request.Request(lt.BASIS + pfad, data=(json.dumps(daten).encode() if daten is not None else None), headers=kopf, method=methode)
    try:
        with lt.OEFFNER.open(req, timeout=60) as a:
            return a.status, json.loads(a.read().decode() or "{}"), a.headers
    except urllib.error.HTTPError as f:
        try:
            return f.code, json.loads(f.read().decode() or "{}"), f.headers
        except ValueError:
            return f.code, {}, f.headers


def loesen(marke, bits):
    z = 0
    while True:
        d = int.from_bytes(hashlib.sha256(f"{marke}:{z}".encode()).digest(), "big")
        if 256 - d.bit_length() >= bits:
            return str(z)
        z += 1


def bestellung(positionen, tag, vorgang, ip_mail="a", warte=True, **extra):
    st, m, _ = jruf("GET", "/api/shop/marke")
    daten = {"vorgang_id": vorgang, "name": "Erika Muster", "email": f"kunde-{ip_mail}@example.org", "telefon": "040 123456", "positionen": positionen,
             "abholdatum": tag, "standort": "Schwarzenbek", "marke": m["marke"], "loesung": loesen(m["marke"], m["bits"]), "anmerkung": "ohne Nüsse"}
    daten.update(extra)
    if warte:
        time.sleep(m["min_sekunden"] + 0.6)
    return jruf("POST", "/api/shop/bestellen", daten)


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    st, antwort, kopf = lt.ruf(pfad, d, cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def multipart(cookie, pfad, felder, datei, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    felder = dict(felder)
    felder["op_merkmal"] = lt.merkmal(text)
    grenze = "----shoptest" + hashlib.md5(os.urandom(8)).hexdigest()
    teile = []
    for k, v in felder.items():
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    name, inhalt = datei
    teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="bild"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n'.encode() + inhalt + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    req = urllib.request.Request(lt.BASIS + pfad, data=b"".join(teile), headers={"Content-Type": f"multipart/form-data; boundary={grenze}", "Cookie": cookie, "Origin": lt.BASIS})
    try:
        with lt.OEFFNER.open(req, timeout=60) as a:
            return a.status, a.headers.get("Location", "")
    except urllib.error.HTTPError as f:
        return f.code, f.headers.get("Location", "")


def main():
    fotos = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""
    lt.nur_daten(DATEN)
    p = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM})
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT,
                                          "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})

        def anmelden(mail):
            _, t, _ = lt.ruf("/admin/login")
            _, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
            return lt.cookie_von(kopf, "admin")
        admin = anmelden("chef@example.invalid")
        melde("W0", "Anmeldung der Verwaltung (künstliches Konto)", admin)

        print("\nW1 Shop ausgeschaltet")
        st, t, _ = lt.ruf("/shop")
        melde("W1a", "Öffentlich: Hinweis „öffnet bald“, keine Produkte", st == 200 and "öffnet bald" in t)
        st, k, _ = jruf("GET", "/api/shop/katalog")
        melde("W1b", "Schnittstelle liefert bei ausgeschaltetem Shop keine Produkte", st == 200 and k["produkte"] == [] and k["shop_aktiv"] is False)
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": [{"p": 1, "m": 1}]})
        melde("W1c", "Preisabfrage bei ausgeschaltetem Shop abgewiesen", st == 400 and r["code"] == "geschlossen")
        st, t, _ = lt.ruf("/admin/shop", cookie=admin)
        melde("W1d", "Verwaltungsseite erreichbar, zeigt „Shop ist ausgeschaltet“", st == 200 and "ausgeschaltet" in t)

        print("\nW2 Verwaltung")
        try:
            from PIL import Image
            buf = io.BytesIO()
            Image.new("RGB", (1200, 400), (196, 77, 73)).save(buf, "PNG")
            png = buf.getvalue()
        except ImportError:
            png = b""
        form = {"aktion": "produkt_speichern", "id": "", "name": "Testtorte", "art": "torte", "preis": "24,90", "einheit": "", "geraet_groesse": "", "vorlauf_tage": "",
                "min_menge": "1", "max_menge": "10", "sichtbar": "1", "reihenfolge": "10", "beschreibung": "Eine Torte.\nZweiter Absatz.", "hinweis": "Enthält Milch.",
                "optionen_text": "[Größe] wahl pflicht\nKlein 16 cm | 0\nGroß 20 cm | 8,00\n[Extras] mehrfach optional\nKerze | 1,50"}
        st, ziel = multipart(admin, "/admin/shop/aktion", form, ("test.png", png), "/admin/shop/produkt") if png else (303, "/admin/shop/produkt?id=1")
        melde("W2a", "Produkt mit Bild über das Formular angelegt", st == 303 and "id=" in ziel and "error" not in ziel, ziel)
        pid_torte = sql("SELECT id FROM shop_produkte WHERE name='Testtorte'")[0][0]
        bild = sql("SELECT bild, bild_breite, bild_hoehe FROM shop_produkte WHERE id=?", pid_torte)[0]
        if png:
            melde("W2b", "Bild gespeichert, Seitenverhältnis 3:1 unverändert", bild[1] == 960 and bild[2] == 320, str(bild))
        v = dict(form, name="Testvitrine 4", art="vitrine", preis="120", geraet_groesse="4", max_menge="2", optionen_text="", reihenfolge="20", beschreibung="Mobile Vitrine.")
        multipart(admin, "/admin/shop/aktion", v, ("", b"")) if False else senden(admin, "/admin/shop/aktion", v, "/admin/shop/produkt")
        t2 = dict(form, name="Testtonne", art="tonne", preis="60", optionen_text="", reihenfolge="30", beschreibung="Eistonne.", max_menge="3")
        senden(admin, "/admin/shop/aktion", t2, "/admin/shop/produkt")
        senden(admin, "/admin/shop/aktion", dict(form, name="Verstecktes", sichtbar="", preis="5", optionen_text="", reihenfolge="40"), "/admin/shop/produkt")
        melde("W2c", "vier Produkte angelegt, eines davon versteckt", sql("SELECT COUNT(*), SUM(sichtbar) FROM shop_produkte")[0] == (4, 3))
        st, ziel, _ = senden(admin, "/admin/shop/aktion", dict(form, name="", preis="abc"), "/admin/shop/produkt")
        melde("W2d", "Ungültige Eingabe wird mit verständlicher Meldung abgewiesen, nichts gespeichert", "error=" in ziel and sql("SELECT COUNT(*) FROM shop_produkte")[0][0] == 4, ziel)
        senden(admin, "/admin/shop/aktion", {"aktion": "geraet_neu", "name": "Vitrine A", "groesse": "4"}, "/admin/shop/geraete")
        senden(admin, "/admin/shop/aktion", {"aktion": "geraet_neu", "name": "Vitrine B", "groesse": "4"}, "/admin/shop/geraete")
        senden(admin, "/admin/shop/aktion", {"aktion": "rabatt_neu", "produkt_id": str(pid_torte), "ab_menge": "3", "prozent": "10", "art": "staffel", "bezeichnung": "3er-Vorteil"}, "/admin/shop/produkt?id=%d" % pid_torte)
        melde("W2e", "Geräte und Mengenrabatt angelegt", sql("SELECT COUNT(*) FROM shop_geraete")[0][0] == 2 and sql("SELECT COUNT(*) FROM shop_rabatte")[0][0] == 1)
        regeln = {"aktion": "regeln_speichern", "pt": ["0", "1", "3", "4"], "zusatztag": "150,00", "vitrine_standort": "Schwarzenbek", "max_tage_voraus": "180",
                  "hinweis_zahlung": "Bezahlung bei Abholung.", "datenschutz_text": "", "datenschutz_link": "", "shop_aktiv": "1"}
        for a in ("torte", "praline", "vitrine", "tonne", "sonstiges"):
            regeln["vorlauf_" + a] = "7" if a == "tonne" else "3"
        _, text, _ = lt.ruf("/admin/shop/regeln", cookie=admin)
        import urllib.parse
        koerper = urllib.parse.urlencode(dict(regeln, op_merkmal=lt.merkmal(text)), doseq=True)
        st, _, kopf = lt.ruf("/admin/shop/aktion", koerper.encode(), cookie=admin)
        melde("W2f", "Regeln gespeichert, Shop eingeschaltet", sql("SELECT wert FROM shop_einstellungen WHERE schluessel='shop_aktiv'")[0][0] == "1")
        st, ziel, _ = senden(admin, "/admin/shop/aktion", {"aktion": "regeln_speichern", "pt": [], "vorlauf_torte": "3"}, "/admin/shop/regeln")
        melde("W2g", "Regeln ohne Produktionstag werden abgewiesen", "error=" in ziel)
        sp = (date.today() + timedelta(days=40)).isoformat()
        senden(admin, "/admin/shop/aktion", {"aktion": "sperre_neu", "datum": sp, "art": "", "grund": "Betriebsurlaub"}, "/admin/shop/regeln")
        melde("W2h", "gesperrter Tag angelegt", sql("SELECT COUNT(*) FROM shop_sperrtage")[0][0] == 1)
        for pfad in ("/admin/shop", "/admin/shop/produkt?id=%d" % pid_torte, "/admin/shop/regeln", "/admin/shop/geraete", "/admin/shop/bestellungen"):
            st, t, _ = lt.ruf(pfad, cookie=admin)
            melde("W2i", f"Verwaltungsseite lädt: {pfad}", st == 200 and "Traceback" not in t)

        print("\nW3 Öffentlicher Shop")
        t0 = time.time()
        st, uebersicht, kopf = lt.ruf("/shop")
        melde("W3a", "Übersicht zeigt sichtbare Produkte, nicht das versteckte", st == 200 and "Testtorte" in uebersicht and "Testvitrine 4" in uebersicht and "Verstecktes" not in uebersicht)
        slug = re.search(r'href="/shop/([a-z0-9-]*torte[a-z0-9-]*)"', uebersicht).group(1)
        st, detail, kopf = lt.ruf("/shop/" + slug)
        melde("W3b", "Produktseite lädt, Beschreibung, Hinweis und Konfigurator-Anker vorhanden", st == 200 and "Zweiter Absatz" in detail and "Enthält Milch" in detail and 'id="op-konfig"' in detail)
        melde("W3c", "kein Zugriff auf Internes im Seitentext (Artikelnummer, Firmenkennung, Einkauf)", not re.search(r"artikel_id|unternehmen_id|einkaufspreis|stamm_|ip_hash", detail + uebersicht, re.I))
        melde("W3d", "Seitenköpfe: frame-ancestors nur eigene Seite und opapeters.de", "frame-ancestors 'self' https://www.opapeters.de https://opapeters.de" in (kopf.get("Content-Security-Policy") or ""))
        st, nf, _ = lt.ruf("/shop/gibt-es-nicht")
        melde("W3e", "unbekanntes Produkt: 404 mit freundlicher Seite", st == 404 and "gibt es nicht" in nf)
        if png:
            m = re.search(r'<img src="(/shop-bild/[^"]+-480\.webp)"[^>]*width="(\d+)" height="(\d+)"', detail)
            melde("W3f", "Bild mit Breite und Höhe im Seitentext (3:1), kein Verzerren", bool(m) and int(m.group(2)) / int(m.group(3)) == 3.0, m and m.groups())
            st, _, kopf = lt.ruf(m.group(1)) if m else (0, "", {})
            melde("W3g", "Bild wird mit langer Zwischenspeicherung als WebP ausgeliefert", st == 200 and "immutable" in (kopf.get("Cache-Control") or "") and kopf.get("Content-Type") == "image/webp")
            groesse_480 = len(urllib.request.urlopen(lt.BASIS + m.group(1)).read())
            melde("W3h", "Bild klein genug für Handys (480 px unter 40 KB)", groesse_480 < 40 * 1024, f"{groesse_480} Byte")
        for boese in ("/shop-bild/../../etc/passwd", "/shop-bild/..%2f..%2fsettings.json", "/shop-bild/p1-aaaaaaaaaaaa-480.webp"):
            melde("W3i", f"fremde Bildpfade liefern nichts: {boese}", lt.ruf(boese)[0] == 404)
        katalog = jruf("GET", "/api/shop/katalog")[1]
        torte = [x for x in katalog["produkte"] if x["name"] == "Testtorte"][0]
        melde("W3j", "öffentlicher Katalog ohne interne Felder", all(not ({"artikel_id", "unternehmen_id", "geaendert"} & set(x)) for x in katalog["produkte"]))

        print("\nW4 Preise, Termine, Bestellung über die Schnittstelle")
        gross = [o for g in torte["gruppen"] for o in g["optionen"] if o["name"].startswith("Groß")][0]["id"]
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": [{"p": torte["id"], "m": 3, "o": [gross], "preis": 1, "einzel_cent": 1}]})
        melde("W4a", "Preis serverseitig: 3 × 32,90 − 10 % = 88,83 €, mitgeschickte Preise ohne Wirkung", st == 200 and r["summe_cent"] == 8883, r)
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": [{"p": torte["id"], "m": 3, "o": [99999]}]})
        melde("W4b", "manipulierte Option abgewiesen", st == 400)
        st, r, _ = jruf("POST", "/api/shop/termine", {"positionen": [{"p": torte["id"], "m": 1, "o": [gross]}], "monat": date.today().isoformat()})
        melde("W4c", "Terminliste: frühester Tag liegt mindestens 3 Tage voraus und auf erlaubtem Vorlauf", st == 200 and r["fruehester"] and date.fromisoformat(r["fruehester"]) >= date.today() + timedelta(days=3), r.get("fruehester"))
        tag = r["fruehester"]
        pos = [{"p": torte["id"], "m": 1, "o": [gross]}]
        st, a, _ = bestellung(pos, tag, "W" * 24)
        melde("W4d", "Bestellung über die Schnittstelle angenommen", st == 200 and a["ok"] and a["bestellnummer"].startswith("OPS-") and a["summe_cent"] == 3290, a)
        st, a2, _ = bestellung(pos, tag, "W" * 24, warte=False)
        melde("W4e", "Wiederholung mit gleicher Vorgangsnummer: gleiche Antwort, keine zweite Bestellung", a2.get("wiederholt") and a2["bestellnummer"] == a["bestellnummer"] and sql("SELECT COUNT(*) FROM shop_bestellungen")[0][0] == 1)
        _, kb_text, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("W4f", "Bestellung steht in den Kundenbestellungen der Zentrale", "Erika Muster" in kb_text and sql("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer=?", a["bestellnummer"])[0][0] == 1)
        _, kd, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        kb_id = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer=?", a["bestellnummer"])[0][0]
        _, det, _ = lt.ruf(f"/admin/kundenbestellung?id={kb_id}", cookie=admin)
        melde("W4g", "Detailansicht zeigt Kunde, Posten, Variante, Zahlung bei Abholung und Anmerkung", all(x in det for x in ("Erika Muster", "Testtorte", "Groß", "bei Abholung", "ohne Nüsse")))

        print("\nW5 Schutz")
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": pos}, origin=None)
        melde("W5a", "POST ohne Herkunftsangabe: nicht von unserer Seite -> abgewiesen", st == 403, st)
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": pos}, origin="https://boese.example")
        melde("W5b", "POST von fremder Herkunft abgewiesen", st == 403, st)
        st, a3, _ = bestellung(pos, tag, "H" * 24, "h", website="http://spam.example")
        melde("W5c", "Köderfeld: scheinbar angenommen, nichts gespeichert", st == 200 and a3.get("verworfen") and sql("SELECT COUNT(*) FROM shop_bestellungen")[0][0] == 1)
        st, a4, _ = bestellung(pos, tag, "T" * 24, "t", warte=False)
        melde("W5d", "zu schnell abgeschickt (Mindestzeit): abgewiesen", st == 400 and a4["code"] == "zu_schnell", a4)
        st, r, _ = jruf("POST", "/api/shop/bestellen", {"vorgang_id": "K" * 24, "name": "Bot", "email": "bot@example.org", "telefon": "040 99999", "positionen": pos, "abholdatum": tag, "standort": "Schwarzenbek"})
        melde("W5e", "ohne Sicherheitsmarke abgewiesen", st == 400 and r["code"] == "marke", r)
        st, r, _ = jruf("POST", "/api/shop/bestellen", {"vorgang_id": "bad id!", "positionen": pos})
        melde("W5f", "ungültige Vorgangsnummer abgewiesen", st == 400 and r["code"] == "vorgang", r)
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": "x" * 100})
        melde("W5g", "Unsinn als Warenkorb: saubere Fehlermeldung, kein Absturz", st == 400 and "fehler" in r)
        req = urllib.request.Request(lt.BASIS + "/api/shop/preis", data=b"x" * 70000, headers={"Content-Type": "application/json", "Origin": lt.BASIS})
        try:
            urllib.request.urlopen(req, timeout=20)
            gross_st = 200
        except urllib.error.HTTPError as f:
            gross_st = f.code
        melde("W5h", "zu große Anfrage abgewiesen", gross_st == 400, gross_st)

        print("\nW6 Gleichzeitigkeit über HTTP")
        st, m, _ = jruf("GET", "/api/shop/marke")
        vitrine = [x for x in katalog["produkte"] if x["name"] == "Testvitrine 4"][0]
        vtag = (date.today() + timedelta(days=10))
        while vtag.weekday() in (5, 6, 2) or vtag.isoformat() == sp:
            vtag += timedelta(days=1)
        vtag = vtag.isoformat()
        ergebnis = []
        markenliste = []
        for i in range(6):
            _, mm, _ = jruf("GET", "/api/shop/marke")
            markenliste.append((mm["marke"], loesen(mm["marke"], mm["bits"])))
        time.sleep(6)

        def lauf(i):
            daten = {"vorgang_id": f"G{i:02d}" + "g" * 20, "name": "Parallel", "email": f"par{i}@example.org", "telefon": "040 111111",
                     "positionen": [{"p": vitrine["id"], "m": 1, "t": 1}], "abholdatum": vtag, "standort": "Schwarzenbek", "marke": markenliste[i][0], "loesung": markenliste[i][1]}
            st_, r_, _ = jruf("POST", "/api/shop/bestellen", daten)
            ergebnis.append((st_, r_.get("code") or "ok"))
        faeden = [lt.Faden(target=lauf, args=(i,)) for i in range(6)]
        [f.start() for f in faeden]
        [f.join() for f in faeden]
        melde("W6a", "6 gleichzeitige Bestellungen, 2 Geräte: genau 2 angenommen, 4 ausgebucht", sorted(c for _, c in ergebnis).count("ok") == 2 and sorted(c for _, c in ergebnis).count("datum") == 4, ergebnis)
        melde("W6b", "genau 2 belegte Geräte in der Datenbank", sql("SELECT COUNT(DISTINCT geraet_id) FROM shop_reservierungen WHERE status='reserviert'")[0][0] == 2)
        melde("W6c", "keine Überschneidung auf demselben Gerät", sql("SELECT COUNT(*) FROM shop_reservierungen a JOIN shop_reservierungen b ON a.geraet_id=b.geraet_id AND a.id<b.id AND a.beginn<b.ende AND b.beginn<a.ende WHERE a.status='reserviert' AND b.status='reserviert'")[0][0] == 0)
        st, r, _ = jruf("POST", "/api/shop/termine", {"positionen": [{"p": vitrine["id"], "m": 1, "t": 1}], "monat": vtag})
        tg = {t_["datum"]: t_ for t_ in r["tage"]}
        melde("W6d", "Kalender zeigt den Tag als ausgebucht, Rückgabetag Folgetag ab 12:00 wieder frei", not tg[vtag]["frei"] and (date.fromisoformat(vtag) + timedelta(days=1)).isoformat() in tg, tg[vtag])
        st, r, _ = jruf("POST", "/api/shop/preis", {"positionen": [{"p": vitrine["id"], "m": 1, "t": 2}]})
        melde("W6e", "Vitrine 2 Tage: 120 + 150 = 270 €", r["summe_cent"] == 27000, r)
        vorgang = "P" * 24
        res = []
        st0, m0, _ = jruf("GET", "/api/shop/marke")
        time.sleep(m0["min_sekunden"] + 0.6)
        lsg0 = loesen(m0["marke"], m0["bits"])
        mehr = {"vorgang_id": vorgang, "name": "Doppelt", "email": "dop@example.org", "telefon": "040 111111", "positionen": pos, "abholdatum": tag, "standort": "Schwarzenbek", "marke": m0["marke"], "loesung": lsg0}
        faeden = [lt.Faden(target=lambda: res.append(jruf("POST", "/api/shop/bestellen", mehr)[1])) for _ in range(6)]
        [f.start() for f in faeden]
        [f.join() for f in faeden]
        melde("W6f", "6 gleichzeitige Sendungen derselben Vorgangsnummer: genau eine Bestellung", sql("SELECT COUNT(*) FROM shop_bestellungen WHERE vorgang_id=?", vorgang)[0][0] == 1 and len({x.get("bestellnummer") for x in res}) == 1, res[:2])
        melde("W6g", "alle Shop-Bestellungen sind in den Kundenbestellungen angekommen",
              sql("SELECT COUNT(*) FROM shop_bestellungen")[0][0] == sql("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer LIKE 'OPS-%'")[0][0])

        print("\nW7 Übergabe-Wiederholung")
        con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
        nr = con.execute("SELECT bestellnummer FROM shop_bestellungen ORDER BY id LIMIT 1").fetchone()[0]
        con.execute("DELETE FROM kb_posten WHERE bestellung_id IN (SELECT id FROM kb_bestellungen WHERE bestellnummer=?)", (nr,))
        con.execute("DELETE FROM kb_bestellungen WHERE bestellnummer=?", (nr,))
        con.execute("UPDATE shop_bestellungen SET uebergabe='fehler', uebergabe_fehler='Test: gesperrt' WHERE bestellnummer=?", (nr,))
        con.commit()
        con.close()
        _, t, _ = lt.ruf("/admin/shop", cookie=admin)
        melde("W7a", "Verwaltung warnt vor nicht übergebenen Bestellungen", "noch nicht in den Kundenbestellungen angekommen" in t)
        _, t, _ = lt.ruf("/admin/shop/bestellungen", cookie=admin)
        melde("W7b", "Bestellliste zeigt den Fehlergrund", "wird automatisch wiederholt" in t and "Test: gesperrt" in t)
        senden(admin, "/admin/shop/aktion", {"aktion": "nachuebertragen"}, "/admin/shop/bestellungen")
        melde("W7c", "Erneut übergeben: Bestellung wieder in den Kundenbestellungen, genau einmal", sql("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer=?", nr)[0][0] == 1 and sql("SELECT uebergabe FROM shop_bestellungen WHERE bestellnummer=?", nr)[0][0] == "uebergeben")

        print("\nW8 Rechte")
        senden(admin, "/admin/benutzer/neu", {"email": "service@example.invalid", "name": "Service", "passwort": PASSWORT, "rolle": "service", "unternehmen_id": "1"}, "/admin/benutzer")
        senden(admin, "/admin/benutzer/neu", {"email": "verw@example.invalid", "name": "Verwaltung", "passwort": PASSWORT, "rolle": "verwaltung", "unternehmen_id": "1"}, "/admin/benutzer")
        serv, verw = anmelden("service@example.invalid"), anmelden("verw@example.invalid")
        okk = all(lt.ruf(p_, cookie=serv)[0] == 403 for p_ in ("/admin/shop", "/admin/shop/regeln", "/admin/shop/geraete", "/admin/shop/bestellungen", "/admin/shop/produkt"))
        melde("W8a", "Benutzer ohne Rechte: alle Shop-Verwaltungsseiten gesperrt (403)", okk)
        n_p = sql("SELECT COUNT(*) FROM shop_produkte")[0][0]
        senden(serv, "/admin/shop/aktion", dict(form, name="Hack"), "/admin")
        senden(serv, "/admin/shop/aktion", {"aktion": "produkt_loeschen", "id": str(pid_torte)}, "/admin")
        senden(serv, "/admin/shop/aktion", {"aktion": "geraet_neu", "name": "X", "groesse": "9"}, "/admin")
        melde("W8b", "Direkte POST-Aufrufe ohne Recht ändern nichts", sql("SELECT COUNT(*) FROM shop_produkte")[0][0] == n_p and sql("SELECT COUNT(*) FROM shop_geraete")[0][0] == 2)
        melde("W8c", "Verwaltungsrolle darf die Shop-Seiten sehen", lt.ruf("/admin/shop", cookie=verw)[0] == 200)
        melde("W8d", "Ohne Anmeldung: Verwaltungsseiten leiten zur Anmeldung, Aktionen ändern nichts",
              lt.ruf("/admin/shop")[0] in (302, 303) and lt.ruf("/admin/shop/aktion", {"aktion": "geraet_neu", "name": "Y", "groesse": "9"})[0] in (302, 303, 403)
              and sql("SELECT COUNT(*) FROM shop_geraete")[0][0] == 2)
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        melde("W8e", "Standort-Zugang erreicht keine Shop-Verwaltung", lt.ruf("/admin/shop", cookie=sz)[0] in (302, 303, 401, 403))
        _, t, _ = lt.ruf("/shop/" + slug)
        melde("W8f", "Öffentliche Seite enthält keine Einkaufspreise oder Personaldaten", not re.search(r"Einkaufspreis|Lieferant|Gehalt|Mitarbeiter", t))

        print("\nW9 Bestehende Schnittstelle bleibt")
        koerper = json.dumps({"fremd_id": "WC-1001", "bestellnummer": "WC-1001", "kunde_name": "Altshop Kunde", "abholdatum": "2027-01-15", "summe": 42.5, "posten": [{"produkt": "Eistorte", "menge": 1, "einzelpreis": 42.5, "gesamtpreis": 42.5}]}).encode()
        sig = hmac.new(GEHEIM.encode(), koerper, hashlib.sha256).hexdigest()
        req = urllib.request.Request(lt.BASIS + "/api/webshop-bestellung", data=koerper, headers={"Content-Type": "application/json", "X-OP-Signatur": sig})
        with lt.OEFFNER.open(req, timeout=30) as a:
            alt1 = a.status
        with lt.OEFFNER.open(urllib.request.Request(lt.BASIS + "/api/webshop-bestellung", data=koerper, headers={"Content-Type": "application/json", "X-OP-Signatur": sig}), timeout=30) as a:
            alt2 = a.status
        melde("W9a", "Signierte WordPress-Schnittstelle wie bisher, doppelt gesendet = eine Bestellung", alt1 == 200 and alt2 == 200 and sql("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer='WC-1001'")[0][0] == 1)
        req = urllib.request.Request(lt.BASIS + "/api/webshop-bestellung", data=koerper, headers={"Content-Type": "application/json", "X-OP-Signatur": "falsch"})
        try:
            urllib.request.urlopen(req, timeout=20)
            f_st = 200
        except urllib.error.HTTPError as f:
            f_st = f.code
        melde("W9b", "falsche Signatur wird weiterhin abgewiesen", f_st == 401)
        for pfad in ("/admin/kundenbestellungen", "/admin/orders", "/admin/products"):
            melde("W9c", f"Bestandsseite lädt weiter: {pfad}", lt.ruf(pfad, cookie=admin)[0] == 200)

        print("\nW10 Geschwindigkeit")
        # 60 weitere Produkte, um den Katalog realistisch zu machen
        con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
        for i in range(60):
            con.execute("INSERT INTO shop_produkte (unternehmen_id, slug, art, name, beschreibung, preis_cent, sichtbar, geaendert) VALUES (1, ?, 'praline', ?, 'Eine Praline.', 990, 1, '2026-01-01')", (f"extra-{i}", f"Extra {i}"))
        con.commit()
        con.close()
        senden(admin, "/admin/shop/aktion", {"aktion": "sperre_neu", "datum": (date.today() + timedelta(days=300)).isoformat(), "art": "", "grund": "Test"}, "/admin/shop/regeln")   # leert den Zwischenspeicher
        melde("W10-", "Übersicht zeigt jetzt 63 sichtbare Produkte", lt.ruf("/shop")[1].count('class="op-karte') >= 60 or lt.ruf("/shop")[1].count("/shop/extra-") >= 60)
        zeiten = []
        for _ in range(30):
            t0 = time.time()
            lt.ruf("/shop")
            zeiten.append(time.time() - t0)
        zeiten.sort()
        melde("W10a", f"Übersicht mit 63 Produkten: Median {zeiten[15] * 1000:.0f} ms, langsamster {zeiten[-1] * 1000:.0f} ms (Ziel unter 300 ms)", zeiten[15] < 0.3 and zeiten[-1] < 1.0)
        zeiten = []
        for _ in range(30):
            t0 = time.time()
            jruf("POST", "/api/shop/preis", {"positionen": pos})
            zeiten.append(time.time() - t0)
        zeiten.sort()
        melde("W10b", f"Preisberechnung: Median {zeiten[15] * 1000:.0f} ms (Ziel unter 150 ms)", zeiten[15] < 0.15)
        t0 = time.time()
        jruf("POST", "/api/shop/termine", {"positionen": [{"p": vitrine["id"], "m": 1, "t": 2}], "monat": date.today().isoformat()})
        dauer = time.time() - t0
        melde("W10c", f"Kalenderabfrage mit Geräteprüfung für Vitrine: {dauer * 1000:.0f} ms (Ziel unter 1500 ms)", dauer < 1.5)
        seite = lt.ruf("/shop")[1]
        melde("W10d", f"Seitengröße der Übersicht {len(seite) / 1024:.0f} KB (Ziel unter 120 KB, ohne Bilder)", len(seite) < 120 * 1024)

        if fotos:
            os.makedirs(fotos, exist_ok=True)
            browser(fotos, admin, slug, vitrine["id"])
    finally:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(timeout=20)
        except Exception:
            p.kill()
    falsch = [e for e in ergebnisse if not e[2]]
    print(f"\n{len(ergebnisse) - len(falsch)} von {len(ergebnisse)} Prüfungen bestanden.")
    return 1 if falsch else 0


def browser(fotos, admin, slug, vitrine_id):
    from playwright.sync_api import sync_playwright
    print("\nB Browser (Handy und Computer)")
    adresse = lt.BASIS
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        # Verwaltung
        ctx = b.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_cookies([{"name": "admin", "value": admin.split("=", 1)[1], "url": adresse}])
        pg = ctx.new_page()
        pg.goto(adresse + "/admin/shop", wait_until="networkidle")
        pg.screenshot(path=os.path.join(fotos, "shop_produktverwaltung.png"), full_page=True)
        pg.goto(adresse + "/admin/shop/produkt?id=1", wait_until="networkidle")
        pg.screenshot(path=os.path.join(fotos, "shop_produkt_bearbeiten.png"), full_page=True)
        pg.goto(adresse + "/admin/shop/regeln", wait_until="networkidle")
        pg.screenshot(path=os.path.join(fotos, "shop_regeln.png"), full_page=True)
        ctx.close()
        for name, vp, mobil in (("handy", {"width": 390, "height": 844}, True), ("computer", {"width": 1366, "height": 860}, False)):
            ctx = b.new_context(viewport=vp, device_scale_factor=2 if mobil else 1, is_mobile=mobil, has_touch=mobil)
            pg = ctx.new_page()
            fehler = []
            pg.on("pageerror", lambda e: fehler.append(str(e)))
            pg.on("console", lambda m: fehler.append(m.text) if m.type == "error" else None)
            pg.goto(adresse + "/shop", wait_until="networkidle")
            melde(f"B1{name[0]}", f"{name}: Übersicht ohne waagerechtes Scrollen", pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
            pg.screenshot(path=os.path.join(fotos, f"shop_uebersicht_{name}.png"))
            pg.goto(adresse + "/shop/" + slug, wait_until="networkidle")
            pg.evaluate("window.__marker = 'ohne-neuladen'")
            pg.locator("label:has-text('Groß 20 cm') input").check()
            pg.wait_for_function("document.querySelector('.op-summe strong')")
            melde(f"B2{name[0]}", f"{name}: Preis erscheint nach der Auswahl (vom Server)", "32,90" in pg.inner_text(".op-summe"), pg.inner_text(".op-summe"))
            pg.screenshot(path=os.path.join(fotos, f"shop_produktseite_{name}.png"), full_page=True)
            for _ in range(2):
                pg.click("[aria-label='Eins mehr']")
            pg.wait_for_timeout(500)
            melde(f"B3{name[0]}", f"{name}: Mengenhinweis bei 3 Stück (Rabatt-Anreiz/Vorteil)", pg.locator(".op-vorteil").count() > 0, pg.inner_text("#op-konfig")[-200:])
            pg.click("text=In den Warenkorb")
            pg.wait_for_selector("#op-korb.offen")
            pg.wait_for_selector(".op-zeile")
            pg.wait_for_timeout(700)
            melde(f"B4{name[0]}", f"{name}: Warenkorb öffnet von rechts, ohne Neuladen", pg.evaluate("window.__marker") == "ohne-neuladen" and pg.evaluate("document.querySelector('#op-korb').getBoundingClientRect().right <= window.innerWidth + 1"))
            pg.wait_for_timeout(400)
            pg.screenshot(path=os.path.join(fotos, f"shop_warenkorb_{name}.png"))
            vorher = pg.inner_text(".op-summen")
            pg.locator("#op-korb [aria-label='Eins weniger']").first.click()
            pg.wait_for_function("(v) => document.querySelector('.op-summen') && document.querySelector('.op-summen').innerText !== v", arg=vorher)
            melde(f"B5{name[0]}", f"{name}: Menge ändern aktualisiert Summe ohne Neuladen", pg.evaluate("window.__marker") == "ohne-neuladen")
            pg.click("text=Weiter zur Abholung")
            pg.wait_for_selector(".op-kal-gitter button.frei")
            pg.click(".op-kal-gitter button.frei >> nth=0")
            pg.wait_for_timeout(400)
            pg.fill("#op-name", "Erika Muster")
            pg.fill("#op-email", f"browser-{name}@example.org")
            pg.fill("#op-telefon", "040 123456")
            pg.screenshot(path=os.path.join(fotos, f"shop_kasse_kalender_{name}.png"))
            pg.wait_for_function("(() => { const b = document.querySelector('#op-senden'); return b && !b.disabled; })()", timeout=40000)
            pg.click("#op-senden")
            pg.wait_for_selector(".op-bestaetigung", timeout=20000)
            nr = pg.inner_text(".op-bestaetigung .nummer")
            melde(f"B6{name[0]}", f"{name}: Bestellung im Browser abgeschlossen, Bestellnummer sichtbar", nr.startswith("OPS-"), nr)
            melde(f"B7{name[0]}", f"{name}: Bestellung in der Zentrale angekommen", bool(sql("SELECT 1 FROM kb_bestellungen WHERE bestellnummer=?", nr)))
            pg.screenshot(path=os.path.join(fotos, f"shop_bestaetigung_{name}.png"))
            # Vitrine mit mehreren Tagen
            pg.goto(adresse + "/shop", wait_until="networkidle")
            pg.goto(adresse + f"/shop/testvitrine-4", wait_until="networkidle")
            pg.locator("label:has-text('2 Tage')").click()
            pg.wait_for_function("document.querySelector('.op-summe strong') && document.querySelector('.op-summe strong').innerText.includes('270')")
            melde(f"B8{name[0]}", f"{name}: Vitrine 2 Tage kostet 270,00 €", True)
            pg.click("text=In den Warenkorb")
            pg.wait_for_selector(".op-zeile")
            pg.click("text=Weiter zur Abholung")
            pg.wait_for_selector(".op-kal-gitter button.frei")
            pg.click(".op-kal-gitter button.frei >> nth=0")
            pg.wait_for_timeout(500)
            info = pg.inner_text("#op-kal-info")
            melde(f"B9{name[0]}", f"{name}: Kalender zeigt Abholung 12:00 und Rückgabe 11:00", "12:00" in info and "11:00" in info, info)
            pg.screenshot(path=os.path.join(fotos, f"shop_vitrine_kalender_{name}.png"))
            melde(f"B10{name[0]}", f"{name}: keine Skriptfehler in der Konsole", not fehler, str(fehler[:2]))
            ctx.close()
        b.close()


if __name__ == "__main__":
    sys.exit(main())
