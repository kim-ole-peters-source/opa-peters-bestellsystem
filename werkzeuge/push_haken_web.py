#!/usr/bin/env python3
"""Fehlerkorrektur 14.12.2026: Kontrollkästchen und Push-Registrierung (VapidPkHashMismatch).

Nur künstliche Daten, Testmodus, Chromium mit Handy-/Tablet-Nachbildung (iPhone, iPad). Keine echten Push-Sendungen.
NICHT geprüft werden kann hier: echtes Safari (WebKit fehlt in dieser Umgebung), echte Geräte, echter Push-Dienst.

Aufruf:  python3 werkzeuge/push_haken_web.py [Bildordner]
"""
import json
import os
import shutil
import sqlite3
import sys
import urllib.parse

os.environ.setdefault("LASTTEST_PORT", "8798")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-pushhaken"
BILDER = sys.argv[1] if len(sys.argv) > 1 else "/tmp/op-pushhaken-bilder"
KONF = os.path.join(DATEN, "_konf")
ERG = []


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not ok else ""), flush=True)


def schluessel_erzeugen(name):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    priv = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    n = k.public_key().public_numbers()
    import base64
    raw = b"\x04" + n.x.to_bytes(32, "big") + n.y.to_bytes(32, "big")
    return priv, pub, base64.urlsafe_b64encode(raw).decode().rstrip("=")


FAKE = """
(function(){
  var gespeichert = window.__alteSub || null;
  window.__log = {unsub: 0, subscribe: 0, letzterSchluessel: null};
  function b(s){var p='='.repeat((4-s.length%4)%4);var r=atob((s+p).replace(/-/g,'+').replace(/_/g,'/'));var o=new Uint8Array(r.length);for(var i=0;i<r.length;i++)o[i]=r.charCodeAt(i);return o;}
  function mach(schl, ep){ return {endpoint: ep, options:{applicationServerKey: b(schl).buffer},
     unsubscribe: function(){ window.__log.unsub++; gespeichert=null; return Promise.resolve(true); },
     toJSON: function(){ return {endpoint: ep, keys:{p256dh:'BPtestkeyHaken', auth:'authkeyHaken'}}; } }; }
  if (window.__alterSchluessel) gespeichert = mach(window.__alterSchluessel, 'https://push.example.invalid/ok/haken');
  var pm = { getSubscription: function(){ return Promise.resolve(gespeichert); },
     subscribe: function(o){ window.__log.subscribe++;
        if (window.__subscribeFehler) { var e = new Error(window.__subscribeFehler[1]); e.name = window.__subscribeFehler[0]; return Promise.reject(e); }
        var s = new Uint8Array(o.applicationServerKey), t=''; for (var i=0;i<s.length;i++) t+=String.fromCharCode(s[i]);
        window.__log.letzterSchluessel = btoa(t).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');
        gespeichert = mach(window.__log.letzterSchluessel, 'https://push.example.invalid/ok/haken'); return Promise.resolve(gespeichert); } };
  var reg = { pushManager: pm };
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: { ready: Promise.resolve(reg), register: function(){ return Promise.resolve(reg); }, addEventListener: function(){}, getRegistrations: function(){ return Promise.resolve([]); } } });
  window.PushManager = window.PushManager || function(){};
  var N = function(){}; N.permission = 'default'; N.requestPermission = function(){ return Promise.resolve('granted'); };
  window.Notification = N;
})();
"""


def main():
    from playwright.sync_api import sync_playwright
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(KONF)
    os.makedirs(BILDER, exist_ok=True)
    priv, pub, pub_text = schluessel_erzeugen("neu")
    _, _, alt_text = schluessel_erzeugen("alt")
    open(os.path.join(KONF, "push_private.pem"), "wb").write(priv)
    open(os.path.join(KONF, "push_public.pem"), "wb").write(pub)
    T.DATEN = DATEN
    T.DB = os.path.join(DATEN, "bestellsystem.db")
    T.BH = os.path.join(DATEN, "buchhaltung", "buchhaltung.db")
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    umgebung = {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": "",
                "PUSH_VAPID_PRIVATE_KEY_FILE": os.path.join(KONF, "push_private.pem"), "PUSH_VAPID_PUBLIC_KEY_FILE": os.path.join(KONF, "push_public.pem")}
    pr = lt.starten(HIER, DATEN, umgebung)
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        melde("P0", "Anmeldung der Geschäftsführung", bool(chef))

        # ---------------------------------------------------------------- Server: Schlüsselvergleich
        st, t, _ = lt.ruf("/api/benachrichtigungen/konfig", cookie=chef)
        k = json.loads(t)
        melde("P1", "Konfiguration nennt den öffentlichen Schlüssel und eine Kennung (nie den privaten)", k.get("publicKey") == pub_text and len(k.get("kennung", "")) == 12 and "privat" not in t.lower(), t[:200])
        sub = lambda ep: {"endpoint": f"https://push.example.invalid/ok/{ep}", "keys": {"p256dh": "BPtestkey" + ep, "auth": "authkey" + ep}}
        st, d = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("g1"), "applicationServerKey": pub_text})
        z = T.sql("SELECT * FROM bn_geraete WHERE endpoint LIKE '%/g1'")
        melde("P2", "Anmeldung mit passendem Schlüssel wird angenommen und mit Kennung gespeichert", st == 200 and z and z[0]["vapid_kennung"] == k["kennung"] and z[0]["aktiv"] == 1, (st, d))
        st, d = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("g2"), "applicationServerKey": alt_text})
        melde("P3", "Anmeldung mit ALTEM Schlüssel wird abgewiesen, Meldung nennt VapidPkHashMismatch, nichts gespeichert",
              st == 400 and "VapidPkHashMismatch" in json.dumps(d) and not T.sql("SELECT 1 FROM bn_geraete WHERE endpoint LIKE '%/g2'"), (st, d))
        st, d = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("g3")})
        melde("P4", "Ältere Browserseiten ohne Schlüsselangabe funktionieren weiter (Abwärtsverträglichkeit)", st == 200, (st, d))

        # ---------------------------------------------------------------- Bestand: veraltete Anmeldungen
        T.sql_w("UPDATE bn_geraete SET vapid_kennung='altaltalt123' WHERE endpoint LIKE '%/g1'")
        import benachrichtigungen as bn
        bn.DATEN = DATEN
        os.environ["DATA_DIR"] = DATEN
        # Der Server markiert beim Planen von Zustellungen; hier die Funktion im Server-Prozess auslösen: Meldung erzeugen
        T.ins("kb_bestellungen", fremd_id="WC-1", bestellnummer="KB-2026-0001", eingegangen_am="2026-12-14", kunde_name="Testkunde", kunde_email="x@kunde.invalid", abholdatum="2026-12-24", unternehmen_id=1)
        ok = T.warte(lambda: T.sql("SELECT aktiv, ungueltig_seit, letzter_fehler FROM bn_geraete WHERE endpoint LIKE '%/g1'")[0]["ungueltig_seit"] != "", 40)
        z = T.sql("SELECT * FROM bn_geraete WHERE endpoint LIKE '%/g1'")[0]
        melde("P5", "Gerät mit altem Schlüssel wird als ungültig gekennzeichnet (nicht gelöscht) und trägt den Fehlercode", ok and z["aktiv"] == 0 and "VapidPkHashMismatch" in z["letzter_fehler"], dict(z))
        st, t, _ = lt.ruf("/admin/benachrichtigungen/einstellungen", cookie=chef)
        melde("P6", "Geräteliste zeigt den Fehlercode zum ungültigen Gerät", "VapidPkHashMismatch" in t and "ungültig" in t)
        vorher = z["id"]
        st, d = T.json_post(chef, "/api/benachrichtigungen/geraet", {"subscription": sub("g1"), "applicationServerKey": pub_text})
        z = T.sql("SELECT * FROM bn_geraete WHERE endpoint LIKE '%/g1'")
        melde("P7", "Neuanmeldung ersetzt den veralteten Eintrag (gleiche Zeile, wieder aktiv, aktuelle Kennung, Fehler gelöscht, kein Duplikat)",
              st == 200 and len(z) == 1 and z[0]["id"] == vorher and z[0]["aktiv"] == 1 and z[0]["vapid_kennung"] == k["kennung"] and z[0]["letzter_fehler"] == "" and z[0]["ungueltig_seit"] == "", [dict(x) for x in z])

        # ---------------------------------------------------------------- Fehlercodes des Push-Dienstes
        class R:  # nachgebaute Antwort eines Push-Dienstes
            def __init__(s, code, text):
                s.status_code, s.text = code, text

        class E(Exception):
            def __init__(s, code, text):
                s.response = R(code, text)
        st_, c = bn.push_dienst_code(E(400, '{"errno":401,"error":"Bad Request","message":"VapidPkHashMismatch","token":"GEHEIM123"}'))
        txt = bn.push_fehlertext(st_, c)
        melde("P8", "Fehlercode VapidPkHashMismatch (Status 400) wird erkannt, Text enthält Code und Hinweis, aber keine Zugangsdaten", (st_, c) == (400, "VapidPkHashMismatch") and "GEHEIM123" not in txt and "Bad Request" not in txt and "neu anmelden" in txt, txt)
        st_, c = bn.push_dienst_code(E(403, "<html>BadJwtToken Authorization: vapid t=SECRET k=KEY</html>"))
        txt = bn.push_fehlertext(st_, c)
        melde("P9", "Anderer Code (BadJwtToken, 403) verständlich, Zugangsdaten nicht im Text", c == "BadJwtToken" and "SECRET" not in txt and "vapid t=" not in txt, txt)
        st_, c = bn.push_dienst_code(E(500, "interner Fehler"))
        melde("P10", "Unbekannter Fehler: nur Status, kein Rohtext", (st_, c) == (500, "") and "interner" not in bn.push_fehlertext(st_, c), bn.push_fehlertext(st_, c))

        # ---------------------------------------------------------------- Browser
        T.konto("verwaltung@example.invalid", "verwaltung")
        verw, _ = T.anmelden("verwaltung@example.invalid")
        host = lt.BASIS
        with sync_playwright() as p:
            cr = p.chromium.launch()
            geraete = {"Desktop": {"viewport": {"width": 1280, "height": 900}}, "iPhone 13": dict(p.devices["iPhone 13"]), "iPad (gen 7)": dict(p.devices["iPad (gen 7)"])}
            for gname, opts in geraete.items():
                opts = {k2: v for k2, v in opts.items() if k2 != "default_browser_type"}
                ctx = cr.new_context(**opts)
                ctx.add_cookies([{"name": "op_admin" if False else c.split("=")[0], "value": c.split("=", 1)[1], "url": host} for c in chef.split("; ") if "=" in c])
                seite = ctx.new_page()
                seite.goto(host + "/admin/benachrichtigungen/einstellungen")
                seite.evaluate("document.querySelectorAll('details').forEach(d=>d.setAttribute('open',''))")   # auf dem Handy sind Bereiche zunächst eingeklappt – wie beim Antippen aufklappen
                boxen = seite.query_selector_all(".vw-haken-zeile input[type=checkbox]")
                info = [seite.evaluate("e=>{const s=getComputedStyle(e);const r=e.getBoundingClientRect();return {app:s.appearance,w:r.width,h:r.height,rand:parseFloat(s.borderTopWidth)||0,bg:s.backgroundColor,an:e.checked}}", b) for b in boxen]
                gut = bool(info) and seite.query_selector(".vw-haken-zeile input:visible") is not None and all((i["app"] != "none" or i["rand"] >= 1) and i["w"] >= 18 and i["h"] >= 18 for i in info)
                melde(f"H1 {gname}", f"Kontrollkästchen der Einstellungen sichtbar ({len(info)} Stück, eigene Darstellung mit sichtbarem Rand, ≥ 18 px)", gut, info[:2])
                # Zustände eindeutig: Aussehen von angehakt und leer unterscheidet sich
                if len(boxen) >= 2:
                    sichtbar = [b for b in boxen if b.is_visible()]
                    an = next((b for b in sichtbar if b.is_checked()), None)
                    aus = next((b for b in sichtbar if not b.is_checked()), None)
                    if an and aus:
                        a = an.screenshot()
                        b_ = aus.screenshot()
                        melde(f"H2 {gname}", "Angehakt und leer sehen verschieden aus (Bildvergleich)", a != b_)
                seite.screenshot(path=os.path.join(BILDER, f"einstellungen_{gname.split()[0].lower()}.png"), full_page=True)
                ctx.close()

            # Speichern und Neuladen (Desktop)
            ctx = cr.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_cookies([{"name": c.split("=")[0], "value": c.split("=", 1)[1], "url": host} for c in chef.split("; ") if "=" in c])
            s = ctx.new_page()
            s.goto(host + "/admin/benachrichtigungen/einstellungen")
            namen = [b.get_attribute("name") for b in s.query_selector_all(".vw-haken-zeile input[type=checkbox]")]
            melde("H3", "Es gibt Push- und Zusammenfassungs-Kästchen", any(n.startswith("push_") for n in namen) and any(n.startswith("zus_") for n in namen), namen[:4])
            ziel_an = [n for n in namen if n.startswith("push_")][:3]
            ziel_aus = [n for n in namen if n.startswith("push_")][3:5]
            for n in namen:
                b = s.query_selector(f"input[name='{n}']")
                soll = n in ziel_an or n == [x for x in namen if x.startswith("zus_")][0]
                if b.is_checked() != soll:
                    b.click()   # echtes Anklicken wie ein Mensch
            s.click("form button[type=submit]:has-text('peichern')")
            s.wait_for_load_state()
            s.goto(host + "/admin/benachrichtigungen/einstellungen")
            nach = {n: s.query_selector(f"input[name='{n}']").is_checked() for n in namen}
            erw = {n: (n in ziel_an or n == [x for x in namen if x.startswith('zus_')][0]) for n in namen}
            melde("H4", "Gesetzte und entfernte Häkchen werden gespeichert und nach dem Neuladen genauso angezeigt", nach == erw, {n: (nach[n], erw[n]) for n in namen if nach[n] != erw[n]})
            bid = T.sql("SELECT id FROM sich_benutzer WHERE email='chef@example.invalid'")[0]["id"]
            db = {r["art"]: (r["push"], r["zusammenfassung"]) for r in T.sql("SELECT * FROM bn_einstellungen WHERE benutzer_id=?", bid)}
            melde("H5", "Datenbank enthält genau die gesetzten Push-Häkchen", all((db.get(n[5:], (None,))[0] == 1) == (n in ziel_an) for n in namen if n.startswith("push_")), db)
            s.screenshot(path=os.path.join(BILDER, "einstellungen_gespeichert.png"), full_page=True)

            # Alle Kästchen und Auswahlkreise im Verwaltungssystem
            seiten = ["/admin", "/admin/benachrichtigungen", "/admin/benachrichtigungen/einstellungen", "/admin/orders", "/admin/auftraege", "/admin/produktion", "/admin/kalender",
                      "/admin/rechnungen", "/admin/buchhaltung", "/admin/personal", "/admin/stammdaten", "/admin/artikel", "/admin/lieferanten", "/admin/shop", "/admin/shop/produkte",
                      "/admin/sicherheit", "/admin/benutzer", "/admin/system", "/admin/kalkulation", "/admin/inventur", "/admin/kunden", "/admin/mails", "/admin/einstellungen"]
            schlecht, gesamt, besucht = [], 0, 0
            for pf in seiten:
                try:
                    r = s.goto(host + pf)
                except Exception:
                    continue
                if not r or r.status != 200:
                    continue
                besucht += 1
                for b in s.query_selector_all("input[type=checkbox], input[type=radio]"):
                    d = s.evaluate("e=>{const c=getComputedStyle(e);const r=e.getBoundingClientRect();return {rand:parseFloat(c.borderTopWidth)||0,app:c.appearance,w:r.width,h:r.height,vis:c.visibility,op:c.opacity,dis:c.display,pos:c.position,name:e.name,type:e.type,cls:e.className,par:e.parentElement.className}}", b)
                    if d["dis"] == "none" or d["vis"] == "hidden" or d["type"] == "hidden":
                        continue
                    # absichtlich unsichtbare Schalter (Klappschalter) werden an Größe 0/Position erkannt – hier nur die sichtbaren prüfen
                    if (d["w"] == 0 and d["h"] == 0) or str(d["op"]) == "0":
                        continue
                    gesamt += 1
                    if d["app"] == "none" and d["rand"] < 1 and not str(d["par"]).startswith("vw-schalter"):
                        schlecht.append((pf, d["name"], d["cls"], d["par"], d["app"], d["w"]))
            melde("H6", f"Alle sichtbaren Kontrollkästchen/Auswahlkreise auf {besucht} Verwaltungsseiten ({gesamt} Stück) haben eine sichtbare Darstellung", gesamt > 0 and not schlecht, schlecht[:5])
            ctx.close()

            # ---------------------------------------------------------------- Push-Knopf mit nachgebautem Browser-Push
            def neue_seite(alt=None, fehler=None, geraet=None):
                o = {"viewport": {"width": 1280, "height": 900}}
                if geraet:
                    o = {kk: v for kk, v in dict(p.devices[geraet]).items() if kk != "default_browser_type"}
                c = cr.new_context(**o)
                c.add_cookies([{"name": x.split("=")[0], "value": x.split("=", 1)[1], "url": host} for x in chef.split("; ") if "=" in x])
                pg = c.new_page()
                pre = ""
                if alt:
                    pre += f"window.__alterSchluessel={json.dumps(alt)};"
                if fehler:
                    pre += f"window.__subscribeFehler={json.dumps(fehler)};"
                pg.add_init_script(pre + FAKE)
                return c, pg

            for gname in ("Desktop", "iPhone 13", "iPad (gen 7)"):
                c, pg = neue_seite(alt=alt_text, geraet=None if gname == "Desktop" else gname)
                pg.goto(host + "/admin/benachrichtigungen/einstellungen")
                pg.wait_for_function("document.getElementById('push-an') && !document.getElementById('push-an').disabled", timeout=15000)
                tx = pg.inner_text("#push-status")
                melde(f"J1 {gname}", "Vorhandene Anmeldung mit altem Schlüssel wird erkannt (Hinweis, Knopf „erneuern“)", "früheren Server-Schlüssel" in tx and "erneuern" in pg.inner_text("#push-an"), tx)
                pg.click("#push-an")
                pg.wait_for_function("window.__log.subscribe>=1", timeout=15000)
                lg = pg.evaluate("window.__log")
                melde(f"J2 {gname}", "Alte Anmeldung wird abgemeldet und mit dem aktuellen Schlüssel neu angelegt", lg["unsub"] == 1 and lg["subscribe"] == 1 and lg["letzterSchluessel"] == pub_text, lg)
                T.warte(lambda: T.sql("SELECT 1 FROM bn_geraete WHERE endpoint LIKE '%/haken' AND vapid_kennung=?", k["kennung"]), 15)
                melde(f"J3 {gname}", "Server hat die Neuanmeldung mit aktueller Kennung gespeichert", bool(T.sql("SELECT 1 FROM bn_geraete WHERE endpoint LIKE '%/haken' AND vapid_kennung=? AND aktiv=1", k["kennung"])))
                T.sql_w("DELETE FROM bn_geraete WHERE endpoint LIKE '%/haken'")
                c.close()
            # passende Anmeldung: kein Erneuern-Hinweis
            c, pg = neue_seite(alt=pub_text)
            pg.goto(host + "/admin/benachrichtigungen/einstellungen")
            pg.wait_for_function("!document.getElementById('push-an').disabled", timeout=15000)
            melde("J4", "Passende Anmeldung: kein Hinweis auf veralteten Schlüssel", "früheren" not in pg.inner_text("#push-status"), pg.inner_text("#push-status"))
            c.close()
            # Fehlermeldungen
            for name, meld, erwartet in (("AbortError", "Registration failed - push service error", "AbortError"), ("InvalidStateError", "x", "InvalidStateError"), ("Error", "VapidPkHashMismatch from https://fcm.example.invalid/wpush/v2/GEHEIMTOKEN", "VapidPkHashMismatch")):
                c, pg = neue_seite(fehler=[name, meld])
                pg.goto(host + "/admin/benachrichtigungen/einstellungen")
                pg.wait_for_function("!document.getElementById('push-an').disabled", timeout=15000)
                pg.click("#push-an")
                pg.wait_for_function("document.getElementById('push-status').textContent.indexOf('nicht geklappt')>=0", timeout=15000)
                tx = pg.inner_text("#push-status")
                melde(f"J5 {name}", "Fehlercode wird verständlich angezeigt, keine Adresse/Zugangsdaten", erwartet in tx and "GEHEIMTOKEN" not in tx and "https://" not in tx, tx)
                c.close()
            cr.close()
    finally:
        pr.terminate()
        try:
            pr.wait(timeout=10)
        except Exception:
            pr.kill()
    n, ok = len(ERG), sum(ERG)
    print(f"\nErgebnis: {ok}/{n} bestanden")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
