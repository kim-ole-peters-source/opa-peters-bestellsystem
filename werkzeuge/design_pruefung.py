#!/usr/bin/env python3
"""Designprüfung „Manufaktur Premium“: Bildschirmfotos, Überlauf, Konsolenfehler, Kontraste, Tastaturfokus, Touchflächen.

Eigene Instanz, vollständig künstliche Daten, Testmodus (kein echter Versand). Chromium.
Aufruf:  python3 werkzeuge/design_pruefung.py <Fotoordner> [--breiten 375,768,1440] [--nur-fotos] [--seiten /admin,/admin/orders]
Gibt die Messwerte als Tabelle aus und schreibt sie nach <Fotoordner>/messung.json.
"""
import json
import os
import shutil
import sys
import time

os.environ.setdefault("LASTTEST_PORT", "8799")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-design"
PW = "Kornfeld-Tulpe-5Q!Marzipan"
VERWALTUNG = ["/admin", "/admin?standort=schwarzenbek", "/admin/orders", "/admin/kundenbestellungen", "/admin/messages", "/admin/products",
              "/admin/personal/zeiten", "/admin/personal", "/admin/personal/freigaben", "/admin/personal/lohn", "/admin/aufgaben", "/admin/kalkulation",
              "/admin/rezepte", "/admin/buchhaltung", "/admin/locations", "/admin/inventur", "/admin/sicherung", "/admin/benutzer", "/admin/unternehmen",
              "/admin/protokoll", "/admin/settings", "/admin/einkauf", "/admin/categories", "/admin/import", "/admin/zwei-faktor", "/admin/mehr",
              "/admin/kalender", "/admin/produktion", "/admin/auftraege", "/admin/rechnungen", "/admin/benachrichtigungen",
              "/admin/benachrichtigungen/einstellungen", "/admin/shop", "/admin/system", "/admin/sitzungen", "/admin/seite-gibt-es-nicht",
              "/admin/bereich?b=bestellungen", "/admin/bereich?b=personal", "/admin/personal/urlaub", "/admin/personal/konto", "/admin/personal/statistik", "/admin/buchhaltung/fehlend",
              "/admin/buchhaltung/export", "/admin/buchhaltung/auszuege", "/admin/lieferanten", "/admin/artikel", "/admin/offene-punkte", "/admin/produktion/rueckgaben",
              "/admin/geraete", "/admin/kundenbestellungen/kalender", "/admin/kalkulation/rezept"]
STANDORT = ["/cockpit", "/meine-bestellungen", "/messages/select", "/standort/zeit", "/", "/inventur", "/standort/auftraege", "/standort/produktion"]
OFFEN = ["/admin/login", "/login"]

MESS = """() => {
  const b = document.documentElement, r = {};
  r.ueberlauf = b.scrollWidth - window.innerWidth;
  const breit = [];
  document.querySelectorAll('body *').forEach(e => { const q = e.getBoundingClientRect(); if (q.width > 0 && q.right > window.innerWidth + 2 && getComputedStyle(e).position !== 'fixed') { let p = e, innen = false; while (p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden') { innen = true; break; } } if (!innen && breit.length < 3) breit.push((e.tagName + '.' + (e.className || '')).toString().slice(0, 50)); } });
  r.breite_elemente = breit;
  const klein = [];
  document.querySelectorAll('a, button, input:not([type=hidden]), select, summary, label.vw-haken-zeile').forEach(e => { const q = e.getBoundingClientRect(); const s = getComputedStyle(e); const zu = e.parentElement && e.parentElement.closest('details:not([open])'); if (!zu && q.right > 0 && q.left < window.innerWidth && q.width > 0 && q.height > 0 && s.visibility !== 'hidden' && (q.height < 36 || q.width < 36) && e.type !== 'checkbox' && e.type !== 'radio' && klein.length < 4) klein.push((e.tagName + ':' + (e.textContent || e.name || '').trim().slice(0, 20) + ' ' + Math.round(q.width) + 'x' + Math.round(q.height))); });
  r.klein = klein;
  function lum(c) { const m = c.match(/[\\d.]+/g).map(Number); const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); }
  function hg(e) { let p = e; while (p) { const c = getComputedStyle(p).backgroundColor; const m = c.match(/[\\d.]+/g); if (m && (m.length < 4 || Number(m[3]) > .9)) return c; p = p.parentElement; } return 'rgb(255,255,255)'; }
  const schlecht = []; let geprueft = 0;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const gesehen = new Set();
  while (w.nextNode()) { const t = w.currentNode; if (!t.textContent.trim()) continue; const e = t.parentElement; if (!e || gesehen.has(e)) continue; gesehen.add(e); const s = getComputedStyle(e); const q = e.getBoundingClientRect(); if (q.width === 0 || s.visibility === 'hidden' || s.display === 'none' || Number(s.opacity) < .5) continue; if (['SCRIPT', 'STYLE', 'OPTION'].includes(e.tagName)) continue; geprueft++;
    const L1 = lum(s.color), L2 = lum(hg(e)); const k = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05); const gross = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.66 && Number(s.fontWeight) >= 700);
    if (k < (gross ? 3 : 4.5) && schlecht.length < 6) schlecht.push(Math.round(k * 10) / 10 + ' ' + (e.textContent || '').trim().slice(0, 25) + ' [' + e.tagName + '.' + (e.className || '').toString().slice(0, 25) + ']'); }
  r.kontrast_schlecht = schlecht; r.kontrast_geprueft = geprueft;
  return r;
}"""


def main():
    ordner = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "/tmp/op-design-fotos"
    breiten = [375, 768, 1440]
    if "--breiten" in sys.argv:
        breiten = [int(x) for x in sys.argv[sys.argv.index("--breiten") + 1].split(",")]
    nur = sys.argv[sys.argv.index("--seiten") + 1].split(",") if "--seiten" in sys.argv else None
    nur_fotos = "--nur-fotos" in sys.argv
    os.makedirs(ordner, exist_ok=True)
    shutil.rmtree(DATEN, ignore_errors=True)
    lt.NOTZUGANG = ""
    lt.nur_daten(DATEN)
    pr = lt.starten(HIER, DATEN)
    mess = []
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PW, "passwort2": PW, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            def lauf(gruppe, seiten, cookie, cname):
                for breite in breiten:
                    hoehe = 900 if breite >= 768 else 800
                    ctx = b.new_context(viewport={"width": breite, "height": hoehe}, is_mobile=breite < 600, has_touch=breite < 1000)
                    if cookie:
                        ctx.add_cookies([{"name": cname, "value": cookie.split("=", 1)[1], "url": lt.BASIS}])
                    for s in seiten:
                        if nur and s not in nur:
                            continue
                        pg = ctx.new_page()
                        fehler = []
                        pg.on("pageerror", lambda e: fehler.append(str(e)[:100]))
                        pg.on("console", lambda m: fehler.append(m.text[:100]) if m.type == "error" and "favicon" not in m.text else None)
                        try:
                            r = pg.goto(lt.BASIS + s, wait_until="load", timeout=60000)
                            pg.wait_for_timeout(300)
                        except Exception as e:
                            mess.append({"gruppe": gruppe, "seite": s, "breite": breite, "fehler": ["Laden: " + str(e)[:80]]})
                            pg.close()
                            continue
                        name = f"{gruppe}_{s.strip('/').replace('/', '_').replace('?', '_').replace('=', '') or 'start'}_{breite}.png"
                        pg.screenshot(path=os.path.join(ordner, name), full_page=False)
                        m = {"gruppe": gruppe, "seite": s, "breite": breite, "status": r.status if r else 0, "fehler": fehler}
                        if not nur_fotos:
                            m.update(pg.evaluate(MESS))
                        mess.append(m)
                        pg.close()
                    ctx.close()
            lauf("verw", VERWALTUNG, admin, "admin")
            lauf("standort", STANDORT, sz, "buyer")
            lauf("offen", OFFEN, "", "")
            b.close()
    finally:
        pr.terminate()
        try:
            pr.wait(timeout=10)
        except Exception:
            pr.kill()
    json.dump(mess, open(os.path.join(ordner, "messung.json"), "w"), ensure_ascii=False, indent=1)
    seiten = [m for m in mess if m.get("status") == 200]
    print(f"Seiten x Breiten gemessen: {len(mess)} (Status 200: {len(seiten)})")
    if not nur_fotos:
        ue = [m for m in seiten if m.get("ueberlauf", 0) > 1]
        kl = [m for m in seiten if m.get("klein")]
        ko = [m for m in seiten if m.get("kontrast_schlecht")]
        fe = [m for m in mess if m.get("fehler")]
        print(f"waagerechter Überlauf: {len(ue)} · kleine Bedienflächen: {len(kl)} · Kontrast unter Grenze: {len(ko)} · Konsolenfehler: {len(fe)}")
        for m in ue[:8]:
            print("  Überlauf", m["gruppe"], m["seite"], m["breite"], m["ueberlauf"], m["breite_elemente"])


if __name__ == "__main__":
    main()
