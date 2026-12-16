#!/usr/bin/env python3
"""Bestandsaufnahme der Suchfelder und Auswahlmenüs: ruft alle Verwaltungs- und Standortseiten auf (künstliche Daten) und meldet je Seite
Auswahlmenüs (mit Anzahl Einträge, umgebaut oder nicht), Suchfelder (type=search / Suche-Platzhalter), Datalists. Ausgabe: JSON + Tabelle."""
import json
import os
import shutil
import sys

os.environ.setdefault("LASTTEST_PORT", "8796")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import design_pruefung as dp  # noqa: E402

JS = """() => {
  const r = {selects: [], suchfelder: [], datalists: document.querySelectorAll('datalist').length};
  document.querySelectorAll('select').forEach(s => { const n = s.options.length; const umgebaut = !!s.__opAuswahl; if (n >= 6) r.selects.push({name: s.name || s.id || '?', n, umgebaut, alle_zahl: Array.prototype.every.call(s.options, o => /^[\\d:.\\s-]*$/.test(o.textContent))}); });
  document.querySelectorAll('input').forEach(i => { const t = (i.type || 'text'); const ph = (i.placeholder || '') + ' ' + (i.getAttribute('aria-label') || '') + ' ' + (i.name || ''); if (t === 'search' || /such/i.test(ph)) r.suchfelder.push({name: i.name || i.id || '?', ph: (i.placeholder || '').slice(0, 40), kombi: i.getAttribute('role') === 'combobox'}); });
  return r;
}"""


def main():
    ziel = sys.argv[1] if len(sys.argv) > 1 else "/tmp/suche-inventur.json"
    shutil.rmtree(dp.DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""
    lt.nur_daten(dp.DATEN)
    pr = lt.starten(HIER, dp.DATEN)
    erg = []
    try:
        schl = open(os.path.join(dp.DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": dp.PW, "passwort2": dp.PW, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": dp.PW, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin").split("=", 1)[1]
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins").split("=", 1)[1]
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            for seiten, cname, cval in ((dp.VERWALTUNG, "admin", admin), (dp.STANDORT, "standort", sz)):
                ctx = b.new_context(viewport={"width": 1280, "height": 900})
                ctx.add_cookies([{"name": cname, "value": cval, "url": lt.BASIS}])
                for s in seiten:
                    pg = ctx.new_page()
                    try:
                        r = pg.goto(lt.BASIS + s, wait_until="load", timeout=60000)
                        pg.wait_for_timeout(250)
                        d = pg.evaluate(JS)
                        d.update(seite=s, status=r.status if r else 0)
                        erg.append(d)
                    except Exception as e:
                        erg.append({"seite": s, "fehler": str(e)[:80]})
                    pg.close()
                ctx.close()
            b.close()
    finally:
        pr.terminate()
    json.dump(erg, open(ziel, "w"), ensure_ascii=False, indent=1)
    for d in erg:
        if d.get("selects") or d.get("suchfelder"):
            print(d["seite"], "| Menüs:", [(x["name"], x["n"], "umgebaut" if x["umgebaut"] else "bleibt") for x in d["selects"]], "| Suchfelder:", [(x["name"], "Kombi" if x["kombi"] else "Liste") for x in d["suchfelder"]], "| datalists", d["datalists"])


if __name__ == "__main__":
    main()
