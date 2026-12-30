#!/usr/bin/env python3
"""Öffentliche Seiten und Schnittstellen des Onlineshops (AP06).

Keine Anmeldung nötig. Es gibt hier ausdrücklich keinen Zugriff auf interne Daten: Das Modul liest nur
``onlineshop.katalog`` (öffentliche Sicht), rechnet Preise und Termine über ``onlineshop`` und nimmt Bestellungen an.

Schnittstellen (alle unter /api/shop/, nur JSON, mit Ratenbegrenzung):
  GET  /api/shop/katalog   öffentliche Produktliste
  POST /api/shop/preis     Warenkorb prüfen und verbindlich berechnen
  POST /api/shop/termine   Abholtage eines Monats für diesen Warenkorb
  GET  /api/shop/marke     Formularmarke mit Rechenaufgabe (Schutz vor automatischen Bestellungen)
  POST /api/shop/bestellen Bestellung abschicken (idempotent über ``vorgang_id``)
"""

import ipaddress
import hashlib
import hmac
import json
import os
import re
import time
from datetime import timedelta

import bestellstand as bst
import onlineshop as op
import shopregeln as sr
import termine as term

H = {}
MAX_BODY = 64 * 1024
EINBETTEN_VON = "https://www.opapeters.de https://opapeters.de"
LOGO = "/static/icons/opa-peters-logo.png"


def init(helfer):
    H.update(helfer)


def esc(w):
    return H["esc"](w)


def ip_der_anfrage(h):
    """Echte Adresse der Kundschaft. Hinter einem vorgeschalteten Webserver steht dort sonst immer dieselbe interne Adresse.

    Nur wenn die Verbindung von einer internen Adresse kommt, wird der letzte Eintrag von X-Forwarded-For gelesen
    (der Eintrag, den unser eigener Vorschaltserver angefügt hat). Von außen lässt sich die Adresse so nicht vortäuschen.
    """
    peer = (h.client_address[0] if getattr(h, "client_address", None) else "") or ""
    try:
        intern = ipaddress.ip_address(peer).is_private or ipaddress.ip_address(peer).is_loopback
    except ValueError:
        intern = False
    if intern:
        weitergeleitet = (h.headers.get("X-Forwarded-For") or "").split(",")
        letzter = weitergeleitet[-1].strip() if weitergeleitet and weitergeleitet[-1].strip() else ""
        if letzter:
            return letzter
    return peer


def _heute():
    return op.jetzt().date()


def _antwort_fehler(h, f, status=400):
    return h.send_json({"ok": False, "fehler": str(f), "code": f.code, "alternativen": f.alternativen}, status)


def _body_json(h):
    laenge = int(h.headers.get("Content-Length", 0) or 0)
    if laenge <= 0 or laenge > MAX_BODY:
        raise op.Fehler("Keine oder zu große Anfrage.", "groesse")
    try:
        daten = json.loads(h.rfile.read(laenge).decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        raise op.Fehler("Die Anfrage ist kein gültiges JSON.", "format")
    if not isinstance(daten, dict):
        raise op.Fehler("Die Anfrage hat ein unerwartetes Format.", "format")
    return daten


def _begrenzt(art, ip):
    con = op._db()
    try:
        return op.rate_pruefen(con, art, op.ip_marke(ip))
    finally:
        con.close()


def _preis_antwort(b):
    return {"ok": True, "zeilen": [{k: z[k] for k in ("produkt_id", "name", "art", "menge", "optionen", "miettage", "einzel_cent", "brutto_cent",
                                                       "rabatt_cent", "rabatt_text", "summe_cent", "anreiz")} for z in b["zeilen"]],
            "brutto_cent": b["brutto_cent"], "rabatt_cent": b["rabatt_cent"], "summe_cent": b["summe_cent"]}


# ------------------------------------------------------------ JSON

def api_get(h, path, query):
    uid = H["unternehmen"]()
    if path == "/api/shop/sperrtage":
        # Öffentliche Shop-Verfügbarkeit für OPA PETERS Eis; bewusst kein Mandant aus Query/Cookie.
        try:
            von = query.get("von", [_heute().isoformat()])[0]
            bis = query.get("bis", [(_heute() + timedelta(days=729)).isoformat()])[0]
            con = op._db()
            try:
                return h.send_json({"ok": True, "version": 1, "von": von, "bis": bis, "sperren": op.sperrtage_export(con, 1, von, bis)}, 200)
            finally:
                con.close()
        except op.Fehler as f:
            return _antwort_fehler(h, f)
    if path == "/api/shop/katalog":
        k = op.katalog(uid, _heute())
        if not k["shop_aktiv"] and not h.is_admin():       # solange der Shop aus ist, gibt die Schnittstelle nichts heraus
            k = {**k, "produkte": [], "rabatte": []}
        return h.send_json({"ok": True, **k}, 200)
    if path == "/api/shop/marke":
        if not _begrenzt("token_ip", ip_der_anfrage(h)):
            return h.send_json({"ok": False, "fehler": "Zu viele Anfragen. Bitte kurz warten.", "code": "limit"}, 429)
        marke, bits = op.formular_marke()
        return h.send_json({"ok": True, "marke": marke, "bits": bits, "min_sekunden": op.MIN_FORMULAR_ALTER}, 200)
    return h.send_json({"ok": False, "fehler": "Unbekannte Adresse."}, 404)


def _wordpress_sperrtage(h):
    # Eigener Signatur-Zweck: eine signierte Bestellung ist kein Sperrtage-Abbild.
    try:
        laenge = int(h.headers.get("Content-Length", 0) or 0)
    except (ValueError, TypeError):
        laenge = 0
    if laenge <= 0 or laenge > 256 * 1024:
        return h.send_json({"ok": False, "fehler": "Ungültige Anfragegröße."}, 400)
    roh = h.rfile.read(laenge)
    secret = os.environ.get("WEBSHOP_SECRET", "")
    sig = h.headers.get("X-OP-Sperrtage-Signatur", "")
    if not secret or not re.fullmatch(r"[0-9a-f]{64}", sig) or not hmac.compare_digest(hmac.new(secret.encode("utf-8"), b"op-sperrtage-v1\n" + roh, hashlib.sha256).hexdigest(), sig):
        return h.send_json({"ok": False, "fehler": "Signatur stimmt nicht."}, 401)
    try:
        daten = json.loads(roh)
        con = op._db()
        try:
            anzahl = op.wordpress_sperrtage_ersetzen(con, 1, daten, roh)
        finally:
            con.close()
        return h.send_json({"ok": True, "anzahl": anzahl}, 200)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return h.send_json({"ok": False, "fehler": "Ungültiges JSON."}, 400)
    except op.Fehler as f:
        return _antwort_fehler(h, f, 409 if f.code == "version" else 400)


def _wordpress_abgleich(h):
    """Versionierter Regelstand für den Server der Webseite. Anfrage und Antwort sind signiert, jede mit eigenem Zweck."""
    return _wordpress_signiert(h, sr, sr.abgleich, "Regeln")


def _wordpress_signiert(h, modul, arbeit, kopf):
    try:
        laenge = int(h.headers.get("Content-Length", 0) or 0)
    except (ValueError, TypeError):
        laenge = 0
    if laenge <= 0 or laenge > 2 * 1024 * 1024:
        return h.send_json({"ok": False, "fehler": "Ungültige Anfragegröße."}, 400)
    roh = h.rfile.read(laenge)
    secret = os.environ.get("WEBSHOP_SECRET", "")
    if not modul.anfrage_pruefen(secret, roh, h.headers.get(f"X-OP-{kopf}-Signatur", "")):
        return h.send_json({"ok": False, "fehler": "Signatur stimmt nicht."}, 401)
    try:
        daten = json.loads(roh)
        con = op._db()
        try:
            antwort = arbeit(con, 1, daten, int(time.time() * 1000))
        finally:
            con.close()
    except (UnicodeDecodeError, json.JSONDecodeError):
        return h.send_json({"ok": False, "fehler": "Ungültiges JSON."}, 400)
    except op.Fehler as f:
        return _antwort_fehler(h, f, 409 if f.code in ("version", "zeit") else 400)
    inhalt = json.dumps(antwort, ensure_ascii=False).encode("utf-8")
    h.send_response(200)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Content-Length", str(len(inhalt)))
    h.send_header("Cache-Control", "no-store")
    h.send_header(f"X-OP-{kopf}-Antwort", modul.antwort_signieren(secret, antwort["nonce"], inhalt))
    h.end_headers()
    h.wfile.write(inhalt)


def api_post(h, path):
    if path == "/api/shop/wordpress-bestellstand":
        return _wordpress_signiert(h, bst, bst.stand, "Bestellstand")
    if path == "/api/shop/wordpress-abgleich":
        return _wordpress_abgleich(h)
    if path == "/api/shop/wordpress-sperrtage":
        return _wordpress_sperrtage(h)
    uid = H["unternehmen"]()
    ip = ip_der_anfrage(h)
    try:
        daten = _body_json(h)
        if path in ("/api/shop/preis", "/api/shop/termine") and not op.katalog(uid, _heute())["shop_aktiv"] and not h.is_admin():
            raise op.Fehler("Der Shop ist im Moment geschlossen.", "geschlossen")
        if path == "/api/shop/preis":
            if not _begrenzt("preis_ip", ip):
                raise op.Fehler("Zu viele Anfragen. Bitte kurz warten.", "limit")
            con = op._db()
            try:
                return h.send_json(_preis_antwort(op.preis_berechnen(con, uid, daten.get("positionen"), _heute())), 200)
            finally:
                con.close()
        if path == "/api/shop/termine":
            if not _begrenzt("termine_ip", ip):
                raise op.Fehler("Zu viele Anfragen. Bitte kurz warten.", "limit")
            monat = term.als_tag(daten.get("monat")) or _heute()
            con = op._db()
            try:
                ergebnis = op.abholtage_liste(con, uid, daten.get("positionen"), _heute(), monat, H["get_locations"]())
                berechnung = op.preis_berechnen(con, uid, daten.get("positionen"), _heute())
                ergebnis["rueckgabe_tage"] = max((z["miettage"] for z in berechnung["vitrinen"]), default=0)
                ergebnis["vitrine_standort"] = (ergebnis["standorte"][0] if len(ergebnis["standorte"]) == 1 else op.einstellungen(con, uid)["vitrine_standort"]) if berechnung["vitrinen"] else ""
            finally:
                con.close()
            return h.send_json({"ok": True, **ergebnis}, 200)
        if path == "/api/shop/bestellen":
            con = op._db()
            try:
                aktiv = op.einstellungen(con, uid)["shop_aktiv"] == "1"
            finally:
                con.close()
            if not aktiv:
                raise op.Fehler("Der Shop nimmt im Moment keine Bestellungen an.", "geschlossen")
            antwort = op.bestellen(uid, daten, H["get_locations"](), ip)
            return h.send_json(antwort, 200)
    except op.Fehler as f:
        return _antwort_fehler(h, f, 429 if f.code == "limit" else 400)
    except Exception:       # keine Einzelheiten nach außen
        H["log"]("Shop-Schnittstelle: unerwarteter Fehler bei " + path)
        return h.send_json({"ok": False, "fehler": "Das hat leider nicht geklappt. Bitte versuche es noch einmal.", "code": "intern"}, 500)
    return h.send_json({"ok": False, "fehler": "Unbekannte Adresse."}, 404)


# ------------------------------------------------------------ Bilder

def bild_senden(h, name):
    pfad = op.bild_pfad(name)
    if not pfad:
        h.send_response(404)
        h.end_headers()
        return
    with open(pfad, "rb") as f:
        inhalt = f.read()
    h.send_response(200)
    h.send_header("Content-Type", "image/webp")
    h.send_header("Content-Length", str(len(inhalt)))
    h.send_header("Cache-Control", "public, max-age=31536000, immutable")      # Dateiname enthält eine Prüfsumme
    h.send_header("X-Content-Type-Options", "nosniff")
    h.end_headers()
    h.wfile.write(inhalt)


def _bild_html(p, sizes="(max-width: 640px) 90vw, 320px", lazy=True):
    if p["bild"]:
        b = p["bild"]
        return (f'<img src="/shop-bild/{esc(b)}-480.webp" srcset="/shop-bild/{esc(b)}-480.webp 480w, /shop-bild/{esc(b)}-960.webp 960w" sizes="{sizes}" '
                f'width="{p["bild_breite"] or 960}" height="{p["bild_hoehe"] or 640}" alt="{esc(p["name"])}"{" loading=\"lazy\" decoding=\"async\"" if lazy else ""}>')
    if p.get("bild_url"):
        return f'<img src="{esc(p["bild_url"])}" alt="{esc(p["name"])}"{" loading=\"lazy\" decoding=\"async\"" if lazy else ""}>'
    return f'<div class="op-bildplatz" role="img" aria-label="{esc(p["name"])}"><img src="{LOGO}" alt="" width="96" height="96"></div>'


# ------------------------------------------------------------ Seiten

def _huelle(titel, inhalt, katalog, admin_vorschau, beschreibung=""):
    band = ('<div class="op-vorschau">Vorschau für die Verwaltung – der Shop ist für Kundinnen und Kunden noch ausgeschaltet.</div>'
            if admin_vorschau else "")
    daten = json.dumps({"katalog": katalog}, ensure_ascii=False).replace("</", "<\\/")
    v = H["ASSET_VERSION"]
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titel)} – OPA PETERS</title>
{f'<meta name="description" content="{esc(beschreibung)}">' if beschreibung else ''}
<link rel="icon" href="/static/icons/icon-192.png"><link rel="preload" href="/static/fonts/montserrat-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/static/onlineshop.css?v={v}"></head>
<body>{band}
<header class="op-kopf"><div class="op-kopf-innen">
  <a class="op-marke" href="/shop" aria-label="OPA PETERS Shop"><img src="{LOGO}" alt="" width="44" height="44"><span>OPA PETERS<small>Shop</small></span></a>
  <button class="op-korb-knopf" id="op-korb-auf" type="button" aria-label="Warenkorb öffnen">
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M6 7h12l-1.2 12H7.2L6 7zm3-1a3 3 0 0 1 6 0" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
    <span class="op-korb-zahl" id="op-korb-zahl" hidden>0</span></button>
</div></header>
<main class="op-haupt" id="op-haupt">{inhalt}</main>
<div class="op-schleier" id="op-schleier" hidden></div>
<aside class="op-korb" id="op-korb" role="dialog" aria-modal="true" aria-label="Warenkorb" aria-hidden="true" tabindex="-1">
  <div class="op-korb-kopf"><h2 id="op-korb-titel">Warenkorb</h2><button type="button" class="op-zu" id="op-korb-zu" aria-label="Schließen">×</button></div>
  <div class="op-korb-inhalt" id="op-korb-inhalt"></div>
</aside>
<div class="op-melder" id="op-melder" role="status" aria-live="polite"></div>
<script type="application/json" id="op-daten">{daten}</script>
<script src="/static/onlineshop.js?v={v}" defer></script>
</body></html>""".encode("utf-8")


def seite(h, path, query):
    """Liefert die Seite als (Status, HTML-Bytes) oder None, wenn die Adresse nicht zum Shop gehört."""
    uid = H["unternehmen"]()
    heute = _heute()
    k = op.katalog(uid, heute)
    admin = bool(h.is_admin())
    if not k["shop_aktiv"] and not admin:
        inhalt = '<section class="op-leer"><h1>Der Shop öffnet bald</h1><p>Unsere Eistorten, Eispralinen und Eisvitrinen kannst du bald hier bestellen. Bis dahin erreichst du uns unter <a href="https://www.opapeters.de">www.opapeters.de</a>.</p></section>'
        return 200, _huelle("Shop", inhalt, {"produkte": [], "rabatte": [], "shop_aktiv": False}, False)
    if path in ("/shop", "/shop/"):
        karten = []
        for p in k["produkte"]:
            ab = op.euro(p["preis_cent"])
            karten.append(
                f'<a class="op-karte" href="/shop/{esc(p["slug"])}"><div class="op-karte-bild">{_bild_html(p)}</div>'
                f'<div class="op-karte-text"><h2>{esc(p["name"])}</h2><p class="op-preis">{"ab " if p["gruppen"] or p["art"] == "vitrine" else ""}{ab}</p>'
                f'<span class="op-karte-art">{esc(term.ART_NAMEN.get(p["art"], ""))}</span></div></a>')
        inhalt = ('<section class="op-intro"><h1>Eis zum Bestellen</h1><p>Wähle dein Produkt und deinen Abholtag.</p></section>'
                  f'<section class="op-raster" aria-label="Produkte">{"".join(karten) or "<p>Im Moment sind keine Produkte verfügbar.</p>"}</section>')
        return 200, _huelle("Shop", inhalt, k, admin and not k["shop_aktiv"], "Eistorten, Eispralinen und Eisvitrinen von OPA PETERS bestellen.")
    if path.startswith("/shop/"):
        slug = path[len("/shop/"):].strip("/")
        p = next((x for x in k["produkte"] if x["slug"] == slug), None)
        if not p:
            return 404, _huelle("Nicht gefunden", '<section class="op-leer"><h1>Dieses Produkt gibt es nicht (mehr)</h1><p><a href="/shop">Zur Übersicht</a></p></section>', k, False)
        inhalt = (f'<nav class="op-pfad"><a href="/shop">Alle Produkte</a> › {esc(p["name"])}</nav>'
                  f'<article class="op-detail" data-produkt="{p["id"]}"><div class="op-detail-bild">{_bild_html(p, "(max-width: 800px) 95vw, 520px", lazy=False)}</div>'
                  f'<div class="op-detail-text"><h1>{esc(p["name"])}</h1><p class="op-preis">{"ab " if p["gruppen"] or p["art"] == "vitrine" else ""}{op.euro(p["preis_cent"])}</p>'
                  f'<div class="op-beschreibung">{"".join("<p>" + esc(a) + "</p>" for a in p["beschreibung"].split(chr(10)) if a.strip())}</div>'
                  f'{f"<p class=op-hinweis>{esc(p["hinweis"])}</p>" if p["hinweis"] else ""}'
                  '<div id="op-konfig" class="op-konfig"><noscript><p>Zum Bestellen wird JavaScript benötigt.</p></noscript></div></div></article>')
        return 200, _huelle(p["name"], inhalt, k, admin and not k["shop_aktiv"], (p["beschreibung"] or "")[:150])
    return None


def seite_senden(h, status, html):
    h.send_response(status)
    h.send_header("Content-Type", "text/html; charset=utf-8")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    # Einbetten in die WordPress-Seite erlauben (nur dort), sonst nirgends
    h.send_header("Content-Security-Policy", f"frame-ancestors 'self' {EINBETTEN_VON}")
    h.send_header("Referrer-Policy", "same-origin")
    h.send_header("Content-Length", str(len(html)))
    h.end_headers()
    h.wfile.write(html)
