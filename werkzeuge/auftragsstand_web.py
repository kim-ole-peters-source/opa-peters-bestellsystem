#!/usr/bin/env python3
"""Stand am Kundenauftrag (30.12.2026) im laufenden Programm: „Produktion abgeschlossen“, „Abgeholt & Bezahlt“, „Abgeholt + Rechnungsstellung“.

Nur künstliche Daten, eigener Port.   Aufruf: python3 werkzeuge/auftragsstand_web.py [--fotos <Ordner>]
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
from datetime import date, timedelta

os.environ.setdefault("LASTTEST_PORT", "8793")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-auftragsstand"
DB = os.path.join(DATEN, "bestellsystem.db")
PW = "Kornfeld-Tulpe-5Q!Marzipan"
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
ERG = []


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if detail != "" and not ok else ""))


def sql(q, *p, schreiben=False):
    con = sqlite3.connect(DB, timeout=30)
    try:
        erg = con.execute(q, p).fetchall()
        if schreiben:
            con.commit()
        return erg
    finally:
        con.close()


def senden(cookie, pfad, daten, seite):
    _, t, _ = lt.ruf(seite, cookie=cookie)
    _, antwort, kopf = lt.ruf(pfad, {**daten, "op_merkmal": lt.merkmal(t)}, cookie=cookie)
    return kopf.get("Location", ""), antwort


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    pr = lt.starten(HIER, DATEN)
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    e = json.load(open(pfad, encoding="utf-8"))
    import auftraege as au
    morgen = (date.fromisoformat(au.heute()) + timedelta(days=1)).isoformat()
    schluessel = hashlib.sha256(b"opa-peters-mitarbeiter-pin|lasttest-geheimnis").digest()

    def ph(pin):
        return hmac.new(schluessel, pin.encode(), hashlib.sha256).hexdigest()
    e["locations"] = [{"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "full_assortment": True}]
    e["time_employees"] = [{"id": "m_anna", "name": "Anna Test", "active": True, "unternehmen_id": 1}]
    e["mitarbeiter_pins"] = {"m_anna": {"hash": ph("4827"), "gesetzt": "2026-12-01"}}
    e["mitarbeiter_pin_pruefwert"] = ph("__pruefung__")
    json.dump(e, open(pfad, "w", encoding="utf-8"), ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": ""})
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Chef", "email": "chef@example.invalid", "passwort": PW, "passwort2": PW, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)})
        chef = lt.cookie_von(kopf, "admin")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")

        def neu(name, art, produkt):
            senden(chef, "/admin/auftraege/aktion", {"aktion": "manuell", "kunde_name": name, "abholdatum": morgen, "standort": "Schwarzenbek", "produktart": art, "produkt": produkt}, "/admin/auftraege")
            bid = sql("SELECT id FROM kb_bestellungen WHERE kunde_name=?", name)[0][0]
            senden(chef, "/admin/auftraege/aktion", {"aktion": "ablegen", "id": bid}, f"/admin/kundenbestellung?id={bid}")      # sonst stünde er unter „Neu eingegangen“
            return bid

        def aufgaben(bid):
            return [z[0] for z in sql("SELECT id FROM prod_aufgaben WHERE bestellung_id=? AND status!='storniert' ORDER BY id", bid)]

        def produktion(aid, status):
            return senden(chef, "/admin/produktion/aktion", {"aktion": "status", "id": aid, "status": status}, "/admin/produktion")

        def stand(bid, sicht="alle"):
            """Schild des Auftrags in Liste, Auftragsakte und gefilterter Auftragsliste – muss überall gleich sein."""
            def text(s):
                m = re.search(r'<span class="kb-marke kb-(\w+)">([^<]*)</span>', s)
                return (m.group(1), m.group(2).replace("&amp;", "&")) if m else None
            _, liste, _ = lt.ruf("/admin/kundenbestellungen?sicht=" + sicht, cookie=chef)
            _, akte, _ = lt.ruf(f"/admin/kundenbestellung?id={bid}", cookie=chef)
            _, tabelle, _ = lt.ruf("/admin/auftraege", cookie=chef)
            drei = {text(liste.split(f'data-auftrag-id="{bid}"', 1)[-1]) if f'data-auftrag-id="{bid}"' in liste else None,
                    text(akte.split("<dt>Stand</dt>", 1)[-1]), text(tabelle.split(f'kundenbestellung?id={bid}"', 1)[-1])}
            return drei.pop() if len(drei) == 1 else drei

        def abholen(bid, vermerk):
            return senden(sz, "/standort/auftrag/abholung", {"id": bid, "abgeholt": "1", "vermerk": vermerk, "pin": "4827"}, f"/standort/auftrag?id={bid}")

        GELB, GRUEN, ROT = ("produziert", "Produktion abgeschlossen"), ("abgeholt_bezahlt", "Abgeholt & Bezahlt"), ("abgeholt_rechnung", "Abgeholt + Rechnungsstellung")
        OFFEN = ("offen", "Offen")

        print("\nP1 Produktion")
        a = neu("Petra Praline", "praline", "Eispralinen Mix-Box (24 Stück)")
        melde("P1a", "neuer Auftrag: Offen", stand(a) == OFFEN and len(aufgaben(a)) == 1, stand(a))
        produktion(aufgaben(a)[0], "in_arbeit")
        melde("P1b", "in Bearbeitung: weiter Offen", stand(a) == OFFEN, stand(a))
        produktion(aufgaben(a)[0], "fertig")
        melde("P1c", "fertig gemeldet: Produktion abgeschlossen, bleibt unter „Offen“ zu finden", stand(a, "offen") == GELB, stand(a, "offen"))
        produktion(aufgaben(a)[0], "offen")
        melde("P1d", "wieder geöffnet: Offen", stand(a) == OFFEN, stand(a))
        produktion(aufgaben(a)[0], "fertig")
        b = neu("Tina Torte", "torte", "Eistorte 20 cm")
        ids = aufgaben(b)
        produktion(ids[0], "fertig")
        melde("P1e", "Torte: nur hergestellt, nicht dekoriert: Offen", len(ids) == 2 and stand(b) == OFFEN, stand(b))
        produktion(ids[1], "fertig")
        melde("P1f", "Torte: auch dekoriert: Produktion abgeschlossen", stand(b) == GELB, stand(b))
        c = neu("Schale Ohne", "sonstiges", "Eisschale")
        melde("P1g", "Auftrag ohne Herstellung bleibt Offen", not aufgaben(c) and stand(c) == OFFEN, stand(c))
        senden(chef, "/admin/auftraege/aktion", {"aktion": "posten", "id": b, "neu_produkt": "Eispralinen Box", "neu_menge": "1", "neu_preis": "0"}, f"/admin/kundenbestellung?id={b}")
        melde("P1h", "neuer Artikel nach dem Fertigmelden: wieder Offen", len(aufgaben(b)) == 3 and stand(b) == OFFEN, (aufgaben(b), stand(b)))
        produktion(aufgaben(b)[2], "fertig")
        sql("INSERT INTO kb_posten (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, unternehmen_id) VALUES (?,'Rätselware','',1,0,0,1)", b, schreiben=True)
        melde("P1i", "Artikel ohne zugeordnete Produktart: nicht als abgeschlossen gemeldet", stand(b) == OFFEN, stand(b))
        sql("DELETE FROM kb_posten WHERE produkt='Rätselware'", schreiben=True)

        print("\nP2 Abholung am Standort")
        auf = {v: neu("Kunde " + v, "praline", "Eispralinen Box") for v in au.VERMERKE}
        for v, soll in (("bezahlt", GRUEN), ("bereits_bezahlt", GRUEN), ("rechnung", ROT), ("bezahlt_rechnung", ROT)):
            produktion(aufgaben(auf[v])[0], "fertig")
            abholen(auf[v], v)
            melde("P2" + "abcd"[list(au.VERMERKE).index(v)], f"„{au.VERMERKE[v][0]}“: {soll[1]}", stand(auf[v], "erledigt") == soll, stand(auf[v], "erledigt"))
        d = neu("Zahlt Vorab", "praline", "Eispralinen Box")
        senden(sz, "/standort/auftrag/abholung", {"id": d, "vermerk": "bezahlt", "pin": "4827"}, f"/standort/auftrag?id={d}")
        melde("P2e", "nur bezahlt, noch nicht abgeholt: nicht grün", stand(d) == OFFEN and sql("SELECT zahl_bestaetigt FROM kb_bestellungen WHERE id=?", d)[0][0] == "bezahlt", stand(d))

        print("\nP3 Darstellung")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            br = p.chromium.launch()
            js = []
            for breite, hoehe, datei in ((1280, 1000, "auftraege-computer.png"), (390, 900, "auftraege-handy.png"), (360, 800, "auftraege-handy-klein.png")):
                k = br.new_context(viewport={"width": breite, "height": hoehe})
                name, wert = chef.split("=", 1)
                k.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
                s = k.new_page()
                s.on("pageerror", lambda x: js.append(str(x)[:150]))
                s.goto(lt.BASIS + "/admin/auftraege")
                farbe = s.locator(".kb-marke.kb-produziert").first.evaluate("e => getComputedStyle(e).backgroundColor")
                s.goto(lt.BASIS + "/admin/kundenbestellungen?sicht=alle")
                f = lambda k: s.locator(".kb-marke.kb-" + k).first.evaluate("e => getComputedStyle(e).backgroundColor")
                melde(f"P3-{breite}", "gelb, grün, rot; kein waagerechtes Scrollen", farbe == f("produziert") == "rgb(246, 201, 69)" and f("abgeholt_bezahlt") == "rgb(36, 96, 60)" and f("abgeholt_rechnung") == "rgb(161, 40, 40)"
                      and s.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1, (farbe, f("abgeholt_bezahlt"), f("abgeholt_rechnung")))
                gebrochen = s.evaluate("""() => [...document.querySelectorAll('.kb-auftrag-rechts .kb-marke')].filter(m => { const t = m.firstChild, o = [];
                    for (const w of t.data.matchAll(/\\S+/g)) { const r = document.createRange(); r.setStart(t, w.index); r.setEnd(t, w.index + w[0].length); if (r.getClientRects().length > 1) o.push(w[0]); } return o.length; }).length""")
                melde(f"P3w{breite}", "kein Wort im Schild wird getrennt", gebrochen == 0, gebrochen)
                if FOTOS:
                    os.makedirs(FOTOS, exist_ok=True)
                    s.locator(".kb-tagesliste").screenshot(path=os.path.join(FOTOS, datei))
            melde("P3z", "keine Skriptfehler", not js, js)
            br.close()

        print("\nP4 Danach")
        senden(chef, "/admin/auftraege/aktion", {"aktion": "rechnung_erledigt", "id": auf["rechnung"]}, f"/admin/kundenbestellung?id={auf['rechnung']}")
        senden(chef, "/admin/auftraege/aktion", {"aktion": "rechnung_erledigt", "id": auf["bezahlt_rechnung"]}, f"/admin/kundenbestellung?id={auf['bezahlt_rechnung']}")
        melde("P4a", "Rechnung erstellt: nicht mehr rot; bezahlt wird grün „Abgeholt & Bezahlt“", stand(auf["rechnung"]) == ("rechnung_fertig", "Abgeholt, Rechnung erstellt") and stand(auf["bezahlt_rechnung"]) == GRUEN,
              (stand(auf["rechnung"]), stand(auf["bezahlt_rechnung"])))
        senden(chef, "/admin/kundenbestellung/status", {"id": a, "status": "erledigt"}, f"/admin/kundenbestellung?id={a}")
        melde("P4b", "von Hand abgehakt: Erledigt", stand(a) == ("erledigt", "Erledigt"), stand(a))
        senden(chef, "/admin/auftraege/aktion", {"aktion": "stornieren", "id": d, "grund": "Test"}, f"/admin/kundenbestellung?id={d}")
        melde("P4c", "storniert: Storniert", stand(d) == ("storniert", "Storniert"), stand(d))
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
    print(f"\n{sum(ERG)} von {len(ERG)} bestanden")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
