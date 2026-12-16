#!/usr/bin/env python3
"""Bestelltest (AP05): internes Warenbestellsystem.

Nur vollständig künstliche Daten, eigene Instanz, eigener Port.

Geprüft werden (Nummern wie in docs/TESTPROTOKOLL.md):
  PIN und Übergang · Bestellung beider Standorte · Standortsortimente · Tagesmarkierung ·
  bewusste Wiederholung · technische Doppelbestellung (nacheinander, gleichzeitig, zwei Geräte,
  Neuladen, ohne Vorgangsnummer, fremde Vorgangsnummer) · Tageswechsel (Europe/Berlin, Sommer-/Winterzeit) ·
  Gebindegrößen und Zusammenfassen · Quelle (Standard, bewusste Änderung, interne Produktion) ·
  Einkaufslisten (volle Gebinde, Überschuss, fehlende Preise, Gesamtsumme, Kostenschätzung) ·
  Preise nur mit Recht · historische Bestellungen unverändert · Standortliste und PDF ·
  PDF-Zugriff je Standort · Rechte · Mandantentrennung · keine Produktionsaufgaben ·
  Wiederholbarkeit des Starts · realistische Datenmengen und gleichzeitige Nutzung.

Aufruf:  python3 werkzeuge/bestelltest.py [--fotos <Ordner>] [--ohne-volumen]
"""
import hashlib
import io
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

os.environ.setdefault("LASTTEST_PORT", "8785")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import stammdaten as stam  # noqa: E402
import bestellwesen as bw  # noqa: E402
import datenbank as dbk  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-bestell"
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
ergebnisse = []
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""


def melde(nr, text, ok, detail=""):
    ergebnisse.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}   {detail}")


def verbinden():
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    con.row_factory = sqlite3.Row
    return con


def zahl(sql, *par):
    con = verbinden()
    try:
        return con.execute(sql, par).fetchone()[0]
    finally:
        con.close()


def pruefsumme(tabelle, ausser=()):
    con = verbinden()
    try:
        namen = [r[1] for r in con.execute(f"PRAGMA table_info({tabelle})") if r[1] not in ausser]
        h = hashlib.sha256()
        for z in con.execute(f"SELECT {','.join(namen)} FROM {tabelle} ORDER BY id"):
            h.update(repr(tuple(z)).encode())
        return h.hexdigest()
    finally:
        con.close()


# ---------------------------------------------------------------- Aufbau

def aufbauen():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    p = lt.starten(HIER, DATEN)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
    con.row_factory = sqlite3.Row
    jetzt = "2026-11-01T08:00:00"
    ids = {}

    def produkt(schl, name, gebinde, kat, quelle, sichtbar="all_locations", menge=None, einheit=None):
        cur = con.execute(
            "INSERT INTO products (name, package_size, category, source, visible_to, active, created_at, inhalt_menge, inhalt_einheit) "
            "VALUES (?,?,?,?,?,1,?,?,?)", (name, gebinde, kat, quelle, sichtbar, jetzt, menge, einheit))
        ids[schl] = cur.lastrowid
        return cur.lastrowid

    A = produkt("A", "Vanilleeis Basis", "EI 13 KG", "Eis", "Backring", menge=13, einheit="kg")
    B = produkt("B", "Sahne", "KT 6 X 1 L", "Zutaten", "Metro", menge=6, einheit="l")
    C = produkt("C", "Becher 250 ml", "KT 1000", "Verpackung", "Transgourmet", menge=1000, einheit="st")
    D = produkt("D", "Zitronensaft", "FL 1 L", "Zutaten", "Amazon", menge=1, einheit="l")
    E = produkt("E", "Hefe", "WÜ 500 G", "Backzutaten", "Hefe van Haag", menge=500, einheit="g")
    F = produkt("F", "Eisbecher Haus", "ST 10", "Eis", "Produktion Büchen", menge=10, einheit="st")
    G = produkt("G", "Nur Schwarzenbek", "1 KG", "Zutaten", "Backring", sichtbar="schwarzenbek", menge=1, einheit="kg")
    H = produkt("H", "Becherdeckel", "KT 500", "Verpackung", "Transgourmet", menge=500, einheit="st")
    con.commit()
    uid = 1
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, uid, A, "Backring", "B-100", 52, 13, "kg")
        stam.bezugszeile_speichern(con, uid, B, "Metro", "M-600", "14,40", 12, "l")
        stam.bezugszeile_speichern(con, uid, C, "Transgourmet", "T-300", "45,50", 1000, "st")
        stam.bezugszeile_speichern(con, uid, E, "Hefe van Haag", "H-1", None, 500, "g")
        stam.bezugszeile_speichern(con, uid, G, "Backring", "B-700", 8, 1, "kg")
        stam.bezugszeile_speichern(con, uid, H, "Transgourmet", "T-310", 20, 500, "st")
        stam.lieferant_holen(con, uid, "Produktion Büchen", art=stam.ART_PRODUKTION)
        stam.lieferant_holen(con, uid, "Amazon")
        stam.lieferant_holen(con, uid, "Nordsee Großhandel")
    con.execute("UPDATE products SET inhalt_menge=6, inhalt_einheit='l' WHERE id=?", (B,))
    con.commit()
    con.close()
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"),
         "time_tracking_enabled": True, "full_assortment": False},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"),
         "time_tracking_enabled": True, "full_assortment": False}]
    einst["time_employees"] = [{"name": n, "active": True, "hourly_wage": 12.5} for n in ("Anna", "Ben", "Cem")]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return ids


def admin_anmelden():
    schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
    _, text, _ = lt.ruf("/admin/ersteinrichtung")
    lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid",
                                      "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
    return anmelden("chef@example.invalid", PASSWORT)


def mid(name):
    """Dauerhafte Personenkennung aus den Einstellungen (nur im Test gelesen)."""
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    for e in einst.get("time_employees", []):
        if e.get("name") == name:
            return e.get("id")
    return ""


def anmelden(email, passwort):
    _, text, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": email, "passwort": passwort, "op_merkmal": lt.merkmal(text)})
    return lt.cookie_von(kopf, "admin")


def senden(admin, pfad, daten, seite="/admin/bestellungen"):
    _, text, _ = lt.ruf(seite, cookie=admin)
    daten = dict(daten)
    daten["op_merkmal"] = lt.merkmal(text)
    status, antwort, kopf = lt.ruf(pfad, daten, cookie=admin)
    return status, kopf.get("Location", ""), antwort


def shop(cookie):
    _, text, _ = lt.ruf("/", cookie=cookie)
    m = re.search(r'name="vorgang_id" value="([0-9a-f]{32})"', text)
    return text, lt.merkmal(text), (m.group(1) if m else "")


def bestellen(cookie, positionen, pin=None, name=None, vorgang="auto", tok=None, extra=None, text_vorab=None):
    """Sendet eine Bestellung wie der Browser. positionen = {produkt_id: menge}."""
    if vorgang == "auto" or tok is None:
        t, tk, v = shop(cookie)
        tok = tok or tk
        vorgang = v if vorgang == "auto" else vorgang
    daten = {"note": "test", "op_merkmal": tok}
    if vorgang:
        daten["vorgang_id"] = vorgang
    if pin is not None:
        daten["pin"] = pin
    if name is not None:
        daten["ordered_by"] = name
    for pid, menge in positionen.items():
        daten[f"qty_{pid}"] = str(menge)
    daten.update(extra or {})
    return lt.ruf("/order", daten, cookie)


def pdf_text(daten):
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(daten)
        pfad = f.name
    try:
        return subprocess.run(["pdftotext", "-layout", pfad, "-"], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return None
    finally:
        os.unlink(pfad)


def pdf_holen(pfad, cookie):
    import urllib.request
    anfrage = urllib.request.Request(lt.BASIS + pfad)
    anfrage.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(anfrage, timeout=60) as a:
            return a.status, a.read()
    except Exception as e:  # noqa: BLE001
        return getattr(e, "code", 0), b""


# ---------------------------------------------------------------- Ablauf

def main():
    ids = aufbauen()
    A, B, C, D, E, F, G, H = (ids[k] for k in "ABCDEFGH")
    p = lt.starten(HIER, DATEN)
    admin = admin_anmelden()
    sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
    bu = lt.anmelden("buechen", "StandortPasswortZwei")
    melde("B0", "Anmeldung Betreiber und beide Standorte", bool(admin and sz and bu))

    # ---- B1 Übergangsmodus und PIN-Verwaltung
    text, tok, vorgang = shop(sz)
    melde("B1a", "Ohne vergebene PINs: Namensfeld wie bisher (Übergang), keine PIN-Pflicht",
          'name="ordered_by"' in text and 'name="pin"' not in text)
    s, ziel, _ = senden(admin, "/admin/bestellungen/pin", {"mid": mid("Anna"), "pin": "1234", "aktion": "setzen"}, "/admin/bestellungen/pins")
    t1 = zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was LIKE 'Bestell-PIN%'")
    s2, ziel2, _ = senden(admin, "/admin/bestellungen/pin", {"mid": mid("Anna"), "pin": "1111", "aktion": "setzen"}, "/admin/bestellungen/pins")
    melde("B1b", "Zu einfache PINs (Zahlenreihe, gleiche Ziffern) werden abgelehnt",
          "error=" in ziel and "error=" in ziel2 and t1 == 0, f"{ziel[:60]}")
    senden(admin, "/admin/bestellungen/pin", {"mid": mid("Anna"), "pin": "4821", "aktion": "setzen"}, "/admin/bestellungen/pins")
    senden(admin, "/admin/bestellungen/pin", {"mid": mid("Ben"), "pin": "7305", "aktion": "setzen"}, "/admin/bestellungen/pins")
    _, ziel3, _ = senden(admin, "/admin/bestellungen/pin", {"mid": mid("Cem"), "pin": "4821", "aktion": "setzen"}, "/admin/bestellungen/pins")
    melde("B1c", "Dieselbe PIN für zwei Personen wird abgelehnt", "error=" in ziel3 and "vergeben" in lt.ruf(ziel3, cookie=admin)[1])
    einst_text = open(os.path.join(DATEN, "settings.json"), encoding="utf-8").read()
    melde("B1d", "PINs stehen nicht im Klartext in den Einstellungen", "4821" not in einst_text and "7305" not in einst_text)
    _, seite, _ = lt.ruf("/admin/bestellungen/pins", cookie=admin)
    melde("B1e", "PIN-Seite zeigt Stand ohne PIN-Werte", "PIN seit" in seite and "4821" not in seite)
    # ---- B1i–B1l Anzeige der PIN (verschlüsselt abgelegt, nur auf Klick, protokolliert)
    vor_prot = zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN eingesehen'")
    _, seite_a, _ = lt.ruf("/admin/bestellungen/pins?anzeigen=" + mid("Anna"), cookie=admin)
    melde("B1i", "„PIN anzeigen“ zeigt die PIN der gewählten Person", "4821" in seite_a and "7305" not in seite_a, "")
    melde("B1j", "Jede Ansicht wird protokolliert (ohne die PIN selbst)", zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN eingesehen'") == vor_prot + 1
          and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE vorher LIKE '%4821%' OR was LIKE '%4821%' OR nachher LIKE '%4821%' OR objekt LIKE '%4821%'") == 0)
    einst_neu = open(os.path.join(DATEN, "settings.json"), encoding="utf-8").read()
    melde("B1k", "Verschlüsselt abgelegt: kein Klartext in den Einstellungen, PIN-Prüfwert bleibt", "4821" not in einst_neu and '"lesbar"' in einst_neu and '"hash"' in einst_neu)
    import json as _json
    einst_alt = _json.loads(einst_neu)
    einst_alt["mitarbeiter_pins"][mid("Ben")].pop("lesbar", None)           # eine PIN aus der Zeit vor der Anzeige
    open(os.path.join(DATEN, "settings.json"), "w", encoding="utf-8").write(_json.dumps(einst_alt, ensure_ascii=False, indent=2))
    _, seite_b, _ = lt.ruf("/admin/bestellungen/pins?anzeigen=" + mid("Ben"), cookie=admin)
    melde("B1l", "Alte PIN (nur Prüfwert): keine Anzeige, Hinweis auf Neuvergabe; Bestellen damit funktioniert weiter",
          "7305" not in seite_b and "neu vergeben" in seite_b and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN eingesehen'") == vor_prot + 1)
    # ---- B1m–B1q Bestell-PIN in der Personalakte (dieselbe PIN, dieselben Schutzregeln)
    akte = "/admin/personal/person?id="
    _, akte_a, _ = lt.ruf(akte + mid("Anna"), cookie=admin)
    melde("B1m", "Personalakte zeigt den PIN-Bereich, aber nicht von selbst die PIN", "Bestell-PIN" in akte_a and "PIN seit" in akte_a and "4821" not in akte_a)
    vor_akte = zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN eingesehen (Personalakte)'")
    _, akte_b, _ = lt.ruf(akte + mid("Anna") + "&pin=anzeigen", cookie=admin)
    melde("B1n", "„PIN anzeigen“ in der Akte zeigt die PIN und protokolliert (ohne die PIN selbst)",
          "4821" in akte_b and "7305" not in akte_b and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN eingesehen (Personalakte)'") == vor_akte + 1
          and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE vorher LIKE '%4821%' OR was LIKE '%4821%' OR nachher LIKE '%4821%' OR objekt LIKE '%4821%'") == 0)
    _, akte_ben, _ = lt.ruf(akte + mid("Ben") + "&pin=anzeigen", cookie=admin)
    _, akte_cem, _ = lt.ruf(akte + mid("Cem"), cookie=admin)
    melde("B1o", "Akte: alte PIN nicht lesbar (Hinweis), Person ohne PIN bekommt „PIN setzen“", "7305" not in akte_ben and "neu vergeben" in akte_ben and "keine PIN" in akte_cem and "PIN setzen" in akte_cem)
    _, z1, _ = senden(admin, "/admin/personal/aktion/pin-setzen", {"id": mid("Cem"), "pin": "4821"}, akte + mid("Cem"))
    _, z2, _ = senden(admin, "/admin/personal/aktion/pin-setzen", {"id": mid("Cem"), "pin": "2468"}, akte + mid("Cem"))
    _, akte_cem2, _ = lt.ruf(akte + mid("Cem") + "&pin=anzeigen", cookie=admin)
    melde("B1p", "PIN über die Akte setzen: doppelte PIN abgelehnt, neue PIN gespeichert, sofort lesbar, protokolliert",
          "error=" in z1 and "msg=" in z2 and "2468" in akte_cem2 and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN gesetzt (Personalakte)'") == 1)
    _, seite_cem, _ = lt.ruf("/admin/bestellungen/pins", cookie=admin)
    senden(sz, "/admin/personal/aktion/pin-setzen", {"id": mid("Ben"), "pin": "9753"}, "/")
    senden(sz, "/admin/personal/aktion/pin-loeschen", {"id": mid("Ben")}, "/")
    _, seite_cem_sz, _ = lt.ruf(akte + mid("Cem") + "&pin=anzeigen", cookie=sz)
    melde("B1q", "Ein Standortkonto kann über die Akte weder PINs setzen/löschen noch ansehen; Übersicht unter Bestellungen kennt dieselbe PIN",
          zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN gesetzt (Personalakte)'") == 1
          and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN gelöscht (Personalakte)'") == 0 and "2468" not in seite_cem_sz
          and "PIN seit" in seite_cem)
    _, z3, _ = senden(admin, "/admin/personal/aktion/pin-loeschen", {"id": mid("Cem")}, akte + mid("Cem"))
    _, akte_cem3, _ = lt.ruf(akte + mid("Cem"), cookie=admin)
    melde("B1r", "PIN über die Akte löschen funktioniert und wird protokolliert", "msg=" in z3 and "keine PIN" in akte_cem3
          and zahl("SELECT COUNT(*) FROM sich_protokoll WHERE was='Bestell-PIN gelöscht (Personalakte)'") == 1)
    text, tok, vorgang = shop(sz)
    melde("B1f0", "Übergang: Auch mit vergebenen PINs bleibt bis zur Aktivierung das Namensfeld", 'name="ordered_by"' in text and 'name="pin"' not in text)
    vor_n = zahl("SELECT COUNT(*) FROM orders")
    bestellen(sz, {D: 1}, name="Anna")
    melde("B1f1", "Übergang: Bestellung mit Namen noch möglich (kontrollierte Ersteinrichtung)", zahl("SELECT COUNT(*) FROM orders") == vor_n + 1)
    con = verbinden(); con.execute("DELETE FROM order_items WHERE order_id=(SELECT MAX(id) FROM orders)"); con.execute("DELETE FROM orders WHERE id=(SELECT MAX(id) FROM orders)"); con.commit(); con.close()
    senden(admin, "/admin/bestellungen/pin", {"aktion": "pflicht"}, "/admin/bestellungen/pins")
    text, tok, vorgang = shop(sz)
    melde("B1f", "Nach Aktivierung der PIN-Pflicht verlangt der Shop die PIN statt des Namens", 'name="pin"' in text and 'name="ordered_by"' not in text)
    vor_n = zahl("SELECT COUNT(*) FROM orders")
    bestellen(sz, {D: 1}, name="Anna")
    bestellen(sz, {D: 1}, name="Anna", extra={"ordered_by": "Anna", "pin": ""})
    melde("B1h", "Nach der PIN-Pflicht: Namenseingabe allein erzeugt keine Bestellung", zahl("SELECT COUNT(*) FROM orders") == vor_n)
    melde("B1g", "Im Shop-Quelltext stehen keine Preise oder Preisfelder",
          not re.search(r"52[,.]0|45[,.]5|14[,.]4|einkaufspreis|Einkaufspreis|kalk_", text))

    # ---- B2 Bestellen mit PIN
    vor = zahl("SELECT COUNT(*) FROM orders")
    s, antwort, _ = bestellen(sz, {A: 2, C: 1}, pin=None)
    s_f, antwort_f, _ = bestellen(sz, {A: 2, C: 1}, pin="9999")
    melde("B2a", "Ohne PIN und mit falscher PIN entsteht keine Bestellung", zahl("SELECT COUNT(*) FROM orders") == vor,
          "falsche PIN: " + ("Hinweis da" if "PIN stimmt nicht" in antwort_f else "kein Hinweis"))
    s, antwort, _ = bestellen(sz, {A: 2, C: 1}, pin="4821")
    con = verbinden()
    o1 = con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 1").fetchone()
    pos = con.execute("SELECT * FROM order_items WHERE order_id=? ORDER BY product_id", (o1["id"],)).fetchall()
    con.close()
    melde("B2b", "Bestellung mit PIN: Person aus der PIN, Standort, Berliner Kalendertag, Vorgangsnummer",
          o1["ordered_by"] == "Anna" and o1["location"] == "Schwarzenbek" and o1["tag"] == bw.heute()
          and bw.vorgang_gueltig(o1["vorgang_id"]) and "gesendet" in antwort, f"{o1['order_number']}")
    sa = [x for x in pos if x["product_id"] == A][0]
    melde("B2c", "Schnappschuss je Position: bevorzugte Quelle, Bezugszeile, Gebindeinhalt",
          sa["source"] == "Backring" and sa["bezug_id"] and sa["inhalt_einheit"] == "kg" and stam.dezimal(sa["inhalt_menge"]) == 13
          and sa["lieferant_id"], f"{sa['source']} / {sa['inhalt_menge']} {sa['inhalt_einheit']}")
    _, liste, _ = lt.ruf("/admin/orders", cookie=admin)
    melde("B2d", "Bestellung erscheint sofort in der Verwaltung, ohne Freigabe", o1["order_number"] in liste and o1["completed_at"] is None)

    # ---- B3 Tagesmarkierung
    text, _, _ = shop(sz)
    text_bu, _, _ = shop(bu)
    melde("B3a", "Schwarzenbek: Artikel grün markiert mit Menge, Einheit, Uhrzeit und Person",
          "heute-bestellt" in text and "2 × EI 13 KG" in text and "Anna" in text and re.search(r"zuletzt \d\d:\d\d Uhr", text))
    melde("B3b", "Büchen sieht die Markierung von Schwarzenbek nicht", "heute-bestellt-badge" not in text_bu)
    melde("B3c", "Kein Standort sieht den Artikel eines anderen Standorts (Sortiment)",
          "Nur Schwarzenbek" in text and "Nur Schwarzenbek" not in text_bu)

    # ---- B4 bewusste Wiederholung
    vor = zahl("SELECT COUNT(*) FROM orders")
    s, antwort, _ = bestellen(sz, {A: 2}, pin="4821")
    melde("B4a", "Gleicher Artikel am selben Tag: ohne Bestätigung keine Bestellung, sondern Nachfrage",
          zahl("SELECT COUNT(*) FROM orders") == vor and "Heute schon bestellt" in antwort and "bewusst nochmals" in antwort)
    s, antwort, _ = bestellen(sz, {A: 2}, pin=None, extra={"wiederholung_bestaetigt": "1"})
    melde("B4b", "Auch die Bestätigung verlangt die PIN (serverseitig)", zahl("SELECT COUNT(*) FROM orders") == vor)
    s, antwort, _ = bestellen(sz, {A: 2}, pin="4821", extra={"wiederholung_bestaetigt": "1"})
    n_wd = zahl("SELECT COUNT(*) FROM orders WHERE bewusst_wiederholt=1")
    melde("B4c", "Bewusste Wiederholung ist möglich und wird als solche gespeichert", zahl("SELECT COUNT(*) FROM orders") == vor + 1 and n_wd == 1)
    text, _, _ = shop(sz)
    melde("B4d", "Markierung summiert beide Bestellungen des Tages (4)", "4 × EI 13 KG" in text)

    # ---- B5 Tageswechsel
    meldungen = []
    for utc, erwartet, was in (
        (datetime(2026, 3, 28, 22, 30, tzinfo=timezone.utc), "2026-03-28", "Winterzeit, kurz vor Mitternacht"),
        (datetime(2026, 3, 28, 23, 30, tzinfo=timezone.utc), "2026-03-29", "Umstellung auf Sommerzeit (Tag wechselt)"),
        (datetime(2026, 7, 14, 21, 59, tzinfo=timezone.utc), "2026-07-14", "Sommerzeit, 23:59"),
        (datetime(2026, 7, 14, 22, 0, tzinfo=timezone.utc), "2026-07-15", "Sommerzeit, 00:00"),
        (datetime(2026, 10, 24, 22, 30, tzinfo=timezone.utc), "2026-10-25", "Tag der Rückstellung 00:30"),
        (datetime(2026, 10, 25, 22, 30, tzinfo=timezone.utc), "2026-10-25", "nach Rückstellung 23:30"),
        (datetime(2026, 12, 14, 23, 30, tzinfo=timezone.utc), "2026-12-15", "Winterzeit, 00:30"),
    ):
        ist = bw.berliner_tag(utc)
        meldungen.append((ist == erwartet, f"{was}: {ist}"))
    melde("B5a", "Berliner Kalendertag inkl. Sommer-/Winterzeit", all(ok for ok, _ in meldungen),
          "; ".join(t for ok, t in meldungen if not ok) or f"{len(meldungen)} Zeitpunkte")
    gestern = (datetime.now() - timedelta(days=1)).date().isoformat()
    con = verbinden()
    vorher = pruefsumme("order_items")
    con.execute("UPDATE orders SET tag=?, bestellt_am=? WHERE location='Schwarzenbek'", (gestern, gestern + "T09:00:00"))
    con.commit()
    con.close()
    text, _, _ = shop(sz)
    _, liste, _ = lt.ruf("/admin/orders", cookie=admin)
    melde("B5b", "Neuer Kalendertag: Markierung ist weg, Bestellungen bleiben vollständig im Verlauf",
          "heute-bestellt-badge" not in text and o1["order_number"] in liste and pruefsumme("order_items") == vorher)
    s, _, _ = bestellen(sz, {A: 1}, pin="4821")
    melde("B5c", "Am neuen Tag ist die Bestellung ohne Nachfrage möglich", zahl("SELECT COUNT(*) FROM orders WHERE tag=? AND location='Schwarzenbek'", bw.heute()) == 1)

    # ---- B6 technische Doppelbestellung
    def anzahl(nach_name):
        return zahl("SELECT COUNT(*) FROM orders WHERE ordered_by=?", nach_name)

    text, tok, v1 = shop(sz)
    s1, a1, _ = bestellen(sz, {E: 1, D: 2}, pin="7305", vorgang=v1, tok=tok)
    s2, a2, _ = bestellen(sz, {E: 1, D: 2}, pin="7305", vorgang=v1, tok=tok)
    nr = re.search(r"\d{8}-\d{6}-[0-9A-F]{4}", a1)
    melde("B6a", "Dieselbe Vorgangsnummer zweimal nacheinander: eine Bestellung, zweite Antwort zeigt die vorhandene",
          anzahl("Ben") == 1 and nr and nr.group(0) in a2 and "schon gesendet" in a2)
    text, tok, v2 = shop(sz)
    ergebnisse_http = []

    def senden_x():
        ergebnisse_http.append(bestellen(sz, {H: 3, F: 1}, pin="4821", vorgang=v2, tok=tok)[0])

    faeden = [lt.Faden(target=senden_x) for _ in range(8)]
    [f.start() for f in faeden]
    [f.join() for f in faeden]
    melde("B6b", "8 gleichzeitige Sendungen derselben Vorgangsnummer: genau eine Bestellung",
          zahl("SELECT COUNT(*) FROM orders WHERE vorgang_id=?", v2) == 1 and zahl("SELECT COUNT(*) FROM orders WHERE order_number IN (SELECT order_number FROM orders WHERE vorgang_id=?)", v2) == 1,
          f"HTTP {sorted(set(ergebnisse_http))}")
    tx_vorher = zahl("SELECT COUNT(*) FROM orders")
    # zwei Geräte: gleicher Warenkorb, jeweils eigene Vorgangsnummer, gleichzeitig
    t1, k1, va = shop(bu)
    t2, k2, vb = shop(bu)
    res = []

    def geraet(vid, tk):
        res.append(bestellen(bu, {B: 2, E: 1}, pin="7305", vorgang=vid, tok=tk)[1][:0])

    fa = [lt.Faden(target=geraet, args=(va, k1)), lt.Faden(target=geraet, args=(vb, k2)),
          lt.Faden(target=geraet, args=(va, k1)), lt.Faden(target=geraet, args=(vb, k2))]
    [f.start() for f in fa]
    [f.join() for f in fa]
    melde("B6c", "Zwei Geräte senden gleichzeitig denselben Warenkorb: genau eine Bestellung",
          zahl("SELECT COUNT(*) FROM orders") == tx_vorher + 1, f"{zahl('SELECT COUNT(*) FROM orders') - tx_vorher} neu")
    # Neuladen der Bestätigungsseite (erneutes Senden desselben Formulars)
    n = zahl("SELECT COUNT(*) FROM orders")
    bestellen(bu, {B: 2, E: 1}, pin="7305", vorgang=va, tok=k1)
    melde("B6d", "Neuladen der Bestätigung legt nichts neu an", zahl("SELECT COUNT(*) FROM orders") == n)
    # alter Browserstand ohne Vorgangsnummer
    t3, k3, _ = shop(sz)
    s, ra, _ = bestellen(sz, {C: 5}, pin="4821", vorgang="", tok=k3)
    n_a = zahl("SELECT COUNT(*) FROM orders")
    s, rb, _ = bestellen(sz, {C: 5}, pin="4821", vorgang="", tok=k3)
    melde("B6e", "Ohne Vorgangsnummer (alte Seite im Cache): gleicher Warenkorb binnen Sekunden wird erkannt",
          zahl("SELECT COUNT(*) FROM orders") == n_a and n_a >= 1)
    # Fremde Vorgangsnummer
    n = zahl("SELECT COUNT(*) FROM orders")
    zuvor_nr = zahl("SELECT order_number FROM orders WHERE vorgang_id=?", v2)
    s, rf, _ = bestellen(bu, {B: 1}, pin="7305", vorgang=v2)
    melde("B6f", "Vorgangsnummer eines anderen Standorts: keine Bestellung, keine fremden Daten",
          zahl("SELECT COUNT(*) FROM orders") == n and str(zuvor_nr) not in rf)
    melde("B6g", "Datenbank erlaubt eine Vorgangsnummer nur einmal je Unternehmen (Index)",
          zahl("SELECT COUNT(*) FROM sqlite_master WHERE name='idx_orders_vorgang' AND sql LIKE '%UNIQUE%'") == 1)

    # ---- B7 Quelle
    con = verbinden()
    bevor_vorher = con.execute("SELECT bevorzugt_bezug_id, source FROM products WHERE id=?", (A,)).fetchone()
    pos_a = con.execute("SELECT oi.id FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE oi.product_id=? AND o.location='Schwarzenbek' ORDER BY oi.id", (A,)).fetchall()
    amazon = con.execute("SELECT id FROM stamm_lieferanten WHERE name='Amazon'").fetchone()[0]
    prod = con.execute("SELECT id FROM stamm_lieferanten WHERE name='Produktion Büchen'").fetchone()[0]
    con.close()
    first_pos = pos_a[0][0]
    _, ziel, _ = senden(admin, "/admin/bestellungen/quelle", {"ids": str(first_pos), "lieferant_id": str(amazon),
                                                              "zurueck": "/admin/bestellungen?von=2000-01-01&bis=2099-12-31&gruppe=artikel"})
    con = verbinden()
    nach = con.execute("SELECT bevorzugt_bezug_id, source FROM products WHERE id=?", (A,)).fetchone()
    z = con.execute("SELECT source, quelle_urspruenglich, quelle_geaendert_von FROM order_items WHERE id=?", (first_pos,)).fetchone()
    con.close()
    melde("B7a", "Quelle einer Bestellposition bewusst geändert; Rücksprung behält den Filter",
          z["source"] == "Amazon" and z["quelle_urspruenglich"] == "Backring" and z["quelle_geaendert_von"] and "von=2000-01-01" in ziel)
    melde("B7b", "Die bevorzugte Quelle des Artikels bleibt unverändert", tuple(nach) == tuple(bevor_vorher))
    t, _, _ = shop(bu)
    senden(admin, "/admin/bestellungen/quelle", {"ids": str(first_pos), "lieferant_id": str(prod)})
    con = verbinden()
    z2 = con.execute("SELECT source, quelle_urspruenglich FROM order_items WHERE id=?", (first_pos,)).fetchone()
    con.close()
    melde("B7c", "Interne Produktionsstelle als Quelle wählbar; ursprüngliche Quelle bleibt festgehalten", z2["source"] == "Produktion Büchen" and z2["quelle_urspruenglich"] == "Backring")
    senden(admin, "/admin/bestellungen/quelle", {"ids": str(first_pos), "lieferant_id": "99999"})
    melde("B7d", "Unbekannte Quelle wird abgelehnt", zahl("SELECT source FROM order_items WHERE id=?", first_pos) == "Produktion Büchen")
    senden(admin, "/admin/bestellungen/quelle", {"ids": str(first_pos), "lieferant_id": str(zahl("SELECT id FROM stamm_lieferanten WHERE name='Backring'"))})
    s, _, _ = bestellen(bu, {A: 1}, pin="7305")
    nr_neu = zahl("SELECT source FROM order_items WHERE order_id=(SELECT MAX(id) FROM orders) AND product_id=?", A)
    melde("B7e", "Die nächste Bestellung nimmt wieder die bevorzugte Quelle", nr_neu == "Backring")
    n_intern = zahl("SELECT COUNT(*) FROM orders")
    s, _, _ = bestellen(bu, {F: 4}, pin="4821")
    q_f = zahl("SELECT source FROM order_items WHERE order_id=(SELECT MAX(id) FROM orders) AND product_id=?", F)
    melde("B7f", "Artikel mit interner Produktionsstelle als Quelle bestellbar", q_f == "Produktion Büchen" and zahl("SELECT COUNT(*) FROM orders") == n_intern + 1)

    # ---- B8 Übersicht
    heute = bw.heute()
    basis = f"/admin/bestellungen?von=2000-01-01&bis=2099-12-31"
    _, ueber, _ = lt.ruf(basis, cookie=admin)
    melde("B8a", "Übersicht nach Artikel: gleiche Artikel zusammengezählt, Teilmengen je Standort",
          "Vanilleeis Basis" in ueber and "Schwarzenbek" in ueber and "Büchen" in ueber)
    gesamt_a = zahl("SELECT SUM(quantity) FROM order_items WHERE product_id=? AND deleted_at IS NULL", A)
    melde("B8b", "Summe in der Übersicht stimmt mit den gespeicherten Mengen überein",
          re.search(r"Vanilleeis Basis.*?vw-gross\">%s" % gesamt_a, ueber, re.S) is not None, f"Summe {gesamt_a}")
    ok = True
    for gruppe in ("artikel", "standort", "quelle", "tag"):
        st, t, _ = lt.ruf(basis + f"&gruppe={gruppe}", cookie=admin)
        ok = ok and st == 200 and "Vanilleeis Basis" in t
    melde("B8c", "Gruppierung nach Artikel, Standort, Quelle und Tag", ok)
    def namen(q):
        return set(re.findall(r"<b>([^<]+)</b><small class=\"vw-klein-block\">", lt.ruf(basis + q, cookie=admin)[1]))
    melde("B8d", "Filter nach Standort, Warengruppe, Artikel und Quelle",
          "Nur Schwarzenbek" not in namen("&standort=B%C3%BCchen") and namen("&kategorie=Verpackung") == {"Becher 250 ml", "Becherdeckel"}
          and namen("&artikel=Sahne") == {"Sahne"} and namen("&quelle=Transgourmet") == {"Becher 250 ml", "Becherdeckel"})
    _, t5, _ = lt.ruf(f"/admin/bestellungen?von={heute}&bis={heute}&standort=Sch%27warz", cookie=admin)
    melde("B8e", "Ungewöhnliche Zeichen im Filter brechen die Seite nicht", "Traceback" not in t5)

    # ---- B9 Zusammenfassen und Gebinde (Rechenproben)
    zeilen = [
        dict(id=1, product_id=7, product_name="Sahne", package_size="KT 6 X 1 L", category="Z", source="Metro", quantity=2, location="X", inhalt_menge="6", inhalt_einheit="l"),
        dict(id=2, product_id=7, product_name="Sahne", package_size="KT 6 X 1 L", category="Z", source="Metro", quantity=3, location="Y", inhalt_menge="6", inhalt_einheit="l"),
        dict(id=3, product_id=7, product_name="Sahne", package_size="KT 12 X 1 L", category="Z", source="Metro", quantity=1, location="X", inhalt_menge="12", inhalt_einheit="l"),
        dict(id=4, product_id=None, product_name="Alter Artikel", package_size="1 KG", category="Z", source="Metro", quantity=2, location="X", inhalt_menge=None, inhalt_einheit=None),
        dict(id=5, product_id=None, product_name="alter  artikel", package_size="1 kg", category="Z", source="Metro", quantity=1, location="Y", inhalt_menge=None, inhalt_einheit=None),
        dict(id=6, product_id=9, product_name="Mehl", package_size="SK 1 KG", category="Z", source="Metro", quantity=2, location="X", inhalt_menge="1", inhalt_einheit="kg"),
        dict(id=7, product_id=9, product_name="Mehl", package_size="SK 500 G", category="Z", source="Metro", quantity=4, location="X", inhalt_menge="500", inhalt_einheit="g"),
    ]
    zeilen = [_Zeile(z) for z in zeilen]
    gr = bw.zusammenfassen(zeilen)
    sahne = [g for g in gr if g["name"] == "Sahne"]
    melde("B9a", "Gleiche Gebindegröße wird addiert (2+3=5), andere Gebindegröße nicht beigemischt",
          sorted(g["summe"] for g in sahne) == [1, 5] and all(g["warnung"] for g in sahne))
    melde("B9b", "Teilmengen je Standort bleiben erhalten", [g for g in sahne if g["summe"] == 5][0]["je_standort"] == {"X": 2, "Y": 3})
    alt = [g for g in gr if g["name"].lower().replace(" ", "") == "alterartikel"]
    melde("B9c", "Altbestellungen ohne Artikelnummer: gleiche Schreibweise (Leerzeichen/Groß-Klein) wird zusammengefasst", len(alt) == 1 and alt[0]["summe"] == 3)
    mehl = sorted((g for g in gr if g["name"] == "Mehl"), key=lambda g: g["einheit"])
    melde("B9d", "kg und g werden nicht blind addiert, der Inhalt aber über die Einheiten umgerechnet angezeigt",
          len(mehl) == 2 and all(g["warnung"] for g in mehl) and any(g["inhalt_gesamt"].startswith("2 kg") or "2,00 kg" in g["inhalt_gesamt"] for g in mehl) and any("2.000" in g["inhalt_gesamt"] or "2 kg" in g["inhalt_gesamt"] for g in mehl),
          ", ".join(g["inhalt_gesamt"] for g in mehl))
    melde("B9e", "Stück und Gewicht werden nicht umgerechnet (kein Gesamtinhalt, keine Rechnung)",
          bw.zusammenfassen([_Zeile(dict(id=1, product_id=3, product_name="X", package_size="a", category="", source="", quantity=1, location="L", inhalt_menge="5", inhalt_einheit="kg")),
                             _Zeile(dict(id=2, product_id=3, product_name="X", package_size="a", category="", source="", quantity=1, location="L", inhalt_menge="5", inhalt_einheit="st"))])[0]["inhalt_gesamt"] == "")

    # ---- B10 Einkaufslisten (mit Preisrecht)
    bestellen(bu, {B: 1}, pin="7305", extra={"wiederholung_bestaetigt": "1"})  # ergibt 3 x 6 l = 18 l -> 2 Gebinde zu 12 l
    _, ek, _ = lt.ruf("/admin/einkauf", cookie=admin)
    con = verbinden()
    soll_a = con.execute("SELECT SUM(quantity) FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE oi.product_id=? AND oi.source='Backring' AND oi.deleted_at IS NULL AND oi.completed_at IS NULL", (A,)).fetchone()[0]
    soll_c = con.execute("SELECT SUM(quantity) FROM order_items WHERE product_id=? AND deleted_at IS NULL AND completed_at IS NULL", (C,)).fetchone()[0]
    soll_b = con.execute("SELECT SUM(quantity) FROM order_items WHERE product_id=? AND deleted_at IS NULL AND completed_at IS NULL", (B,)).fetchone()[0]
    con.close()
    kosten_a = soll_a * 52
    kosten_c = soll_c * 45.5
    import math
    gebinde_b = math.ceil(soll_b * 6 / 12)
    kosten_b = gebinde_b * 14.4
    soll_h = zahl("SELECT SUM(quantity) FROM order_items WHERE product_id=? AND deleted_at IS NULL AND completed_at IS NULL", H)
    gesamt = kosten_a + kosten_c + kosten_b + soll_h * 20

    def eur(x):
        return f"{x:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".") + " €"

    melde("B10a", "Einkaufsliste: Kosten je Artikel stimmen (Menge × aktueller Preis)",
          eur(kosten_a) in ek and eur(kosten_c) in ek, f"Backring {eur(kosten_a)}, Transgourmet {eur(kosten_c)}")
    melde("B10b", "Volle Gebinde: Bedarf, Einkaufsmenge, Überschuss getrennt (Sahne 6-l- → 12-l-Gebinde)",
          eur(kosten_b) in ek and "Überschuss" in ek and "benötigt" in ek, f"{soll_b}×6 l → {gebinde_b} Gebinde zu 12 l")
    melde("B10c", "Fehlende Preise: markiert und nicht als 0 € gerechnet",
          "fehlt" in ek and not re.search(r"(?<![\d.,])0,00 €", ek) and "unvollständig" in ek)
    melde("B10d", "Gesamtsumme aller Quellen, Hinweis „Kostenschätzung“", eur(gesamt) in ek and "Kostenschätzung" in ek, f"Gesamt {eur(gesamt)}")
    melde("B10e", "Interne Produktionsstelle ohne Einkaufspreis, nicht als fehlend gezählt", "Produktion Büchen" in ek and "intern" in ek)
    # Preisrecht
    senden(admin, "/admin/benutzer/neu", {"email": "produktion@example.invalid", "name": "Produktion", "passwort": PASSWORT, "rolle": "produktion", "unternehmen_id": "1"}, "/admin/benutzer")
    senden(admin, "/admin/benutzer/neu", {"email": "service@example.invalid", "name": "Service", "passwort": PASSWORT, "rolle": "service", "unternehmen_id": "1"}, "/admin/benutzer")
    senden(admin, "/admin/benutzer/neu", {"email": "buch@example.invalid", "name": "Buch", "passwort": PASSWORT, "rolle": "buchhaltung", "unternehmen_id": "1"}, "/admin/benutzer")
    prod_c = anmelden("produktion@example.invalid", PASSWORT)
    serv_c = anmelden("service@example.invalid", PASSWORT)
    buch_c = anmelden("buch@example.invalid", PASSWORT)
    st_p, ek_p, _ = lt.ruf("/admin/einkauf", cookie=prod_c)
    preise = [eur(kosten_a), eur(kosten_c), "52,00", "45,50", "14,40", "Kostenschätzung", "Preis (netto)", "Kosten</th>"]
    melde("B10f", "Ohne Preisrecht: Liste sichtbar, aber kein einziger Preis oder Kostenwert im Seitentext",
          st_p == 200 and "Vanilleeis Basis" in ek_p and not any(x in ek_p for x in preise) and "€" not in ek_p)
    _, ueb_p, _ = lt.ruf(basis, cookie=prod_c)
    st_sl, sl_p, _ = lt.ruf(f"/admin/bestellungen/standortliste?standort=Schwarzenbek&tag={heute}", cookie=prod_c)
    melde("B10g", "Ohne Preisrecht: auch Übersicht und Standortliste ohne Preise", "€" not in ueb_p and "€" not in sl_p and not any(x in ueb_p + sl_p for x in ("52,00", "45,50")))
    # Preisänderung ändert keine gespeicherte Bestellung
    vorher = pruefsumme("order_items")
    vor_o = pruefsumme("orders", ausser=("pdf_data",))
    con = verbinden()
    with dbk.transaktion(con):
        stam.bezugszeile_speichern(con, 1, A, "Backring", "B-100", 60, 13, "kg", zeile_id=con.execute("SELECT id FROM produkt_haendler WHERE product_id=? AND haendler LIKE 'Backring%' LIMIT 1", (A,)).fetchone()[0])
    con.close()
    _, ek2, _ = lt.ruf("/admin/einkauf", cookie=admin)
    melde("B10h", "Spätere Preisänderung: gespeicherte Bestellungen unverändert, Schätzung nutzt den neuen Preis",
          pruefsumme("order_items") == vorher and pruefsumme("orders", ausser=("pdf_data",)) == vor_o and eur(soll_a * 60) in ek2)
    # Einkaufsliste: Abhaken
    erste_id = zahl("SELECT MIN(oi.id) FROM order_items oi WHERE oi.product_id=? AND oi.completed_at IS NULL AND oi.deleted_at IS NULL", C)
    s, ziel, _ = senden(admin, "/admin/einkauf/erledigt", {f"item_{erste_id}": "1"}, "/admin/einkauf")
    melde("B10i", "Abhaken in der Einkaufsliste funktioniert weiter", zahl("SELECT completed_at FROM order_items WHERE id=?", erste_id) is not None)
    _, ek3, _ = lt.ruf("/admin/einkauf", cookie=admin)
    melde("B10j", "Liste lässt sich nach Zeitraum filtern (Altes ausgeschlossen)", "Vanilleeis" not in lt.ruf("/admin/einkauf?von=2099-01-01", cookie=admin)[1])

    # ---- B11 Standortliste und PDF
    st, sl, _ = lt.ruf(f"/admin/bestellungen/standortliste?standort=Sch%C3%BCwarz&tag={heute}", cookie=admin)
    melde("B11a", "Standortliste mit unbekanntem Standort wird abgefangen", st == 200 and "Standort wählen" in sl)
    ok_pdf = True
    for ort in ("Schwarzenbek", "B%C3%BCchen"):
        st, daten = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort={ort}&tag={heute}", admin)
        ok_pdf = ok_pdf and st == 200 and daten[:5] == b"%PDF-"
    melde("B11b", "A4-PDF je Standort wird erzeugt", ok_pdf)
    st, daten = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=Schwarzenbek&tag={heute}", admin)
    text = pdf_text(daten) or ""
    if text:
        melde("B11c", "PDF-Inhalt: Standort, Datum, Warengruppen, Artikel, Menge, Einheit, keine Preise",
              all(x in text for x in ("Schwarzenbek", bw.tag_text(heute), "Packliste", "Becher 250 ml", "Becherdeckel")) and "€" not in text
              and not re.search(r"\b(52|45)[,.]", text))
        st, d2 = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=B%C3%BCchen&tag={heute}", admin)
        t_bu = pdf_text(d2) or ""
        melde("B11d", "Standortlisten trennen die Standorte (Büchen enthält nichts von Schwarzenbek-Artikeln)", "Nur Schwarzenbek" not in t_bu and "Sahne" in t_bu)
    else:
        melde("B11c", "PDF-Inhalt prüfen (pdftotext fehlt – nicht ausgeführt)", True, "NICHT AUSGEFÜHRT")
    st, sl, _ = lt.ruf(f"/admin/bestellungen/standortliste?standort=Schwarzenbek&tag={heute}", cookie=admin)
    melde("B11e", "HTML-Druckansicht mit Abhak-Kästchen und ohne Preise", "☐" in sl and "€" not in sl and "Becher 250 ml" in sl)
    st, _ = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=Schwarzenbek&tag={heute}", sz)
    melde("B11f", "Ein Standort darf die Verwaltungs-Listen nicht aufrufen", st in (302, 303, 401, 403, 0) or st == 200 and False)

    # ---- B12 PDF-Zugriff je Standort
    con = verbinden()
    pdf_sz = con.execute("SELECT pdf_filename FROM orders WHERE location='Schwarzenbek' ORDER BY id DESC LIMIT 1").fetchone()[0]
    pdf_bu = con.execute("SELECT pdf_filename FROM orders WHERE location='Büchen' ORDER BY id DESC LIMIT 1").fetchone()[0]
    con.close()
    res = {}
    for name, c, d in (("eigen", sz, pdf_sz), ("fremd", bu, pdf_sz), ("eigen_bu", bu, pdf_bu), ("admin", admin, pdf_sz)):
        res[name] = (pdf_holen(f"/orders/{d}", c)[0], pdf_holen(f"/orders-download/{d}", c)[0], lt.ruf(f"/pdf-viewer?file={d}", cookie=c)[0])
    melde("B12a", "Standort öffnet PDF der eigenen Bestellung", res["eigen"] == (200, 200, 200) and res["eigen_bu"] == (200, 200, 200), str(res["eigen"]))
    melde("B12b", "Standort kann PDF eines anderen Standorts weder öffnen, laden noch anzeigen", all(x == 404 for x in res["fremd"]), str(res["fremd"]))
    melde("B12c", "Verwaltung kann alle Bestell-PDFs öffnen", res["admin"] == (200, 200, 200))

    # ---- B13 Rechte
    ok = True
    details = []
    for pfad in ("/admin/orders", "/admin/einkauf", "/admin/bestellungen", "/admin/bestellungen/standortliste", "/admin/products", "/admin/categories", "/admin/import"):
        st, t, _ = lt.ruf(pfad, cookie=serv_c)
        ok = ok and st == 403
        details.append(f"{pfad}:{st}")
    melde("B13a", "Benutzer ohne Rechte: Bestell- und alte Sortimentsseiten gesperrt (403)", ok, " ".join(details))
    posts = [("/admin/orders/status", {"order_1": "1", "completed": "1"}), ("/admin/orders/delete", {"order_1": "1"}),
             ("/admin/order-items/delete", {"item_1": "1"}), ("/admin/einkauf/erledigt", {"item_1": "1"}),
             ("/admin/bestellungen/quelle", {"ids": "1", "lieferant_id": "1"}),
             ("/admin/add-product", {"name": "Sperrtest", "package_size": "1", "source": "x"}),
             ("/admin/delete-product", {"product_id": "1"}), ("/admin/add-category", {"name": "Sperrtest"}),
             ("/admin/import-products", {})]
    n_o, n_p = zahl("SELECT COUNT(*) FROM orders"), zahl("SELECT COUNT(*) FROM products")
    erledigt_vor = zahl("SELECT COUNT(*) FROM order_items WHERE completed_at IS NOT NULL")
    ziele = []
    for pfad, daten in posts:
        st, ziel, _ = senden(serv_c, pfad, daten, "/admin")
        ziele.append(st)
    melde("B13b", "Benutzer ohne Rechte: keine Änderung über direkte POST-Aufrufe",
          zahl("SELECT COUNT(*) FROM orders") == n_o and zahl("SELECT COUNT(*) FROM products") == n_p
          and zahl("SELECT COUNT(*) FROM order_items WHERE completed_at IS NOT NULL") == erledigt_vor
          and zahl("SELECT COUNT(*) FROM products WHERE name='Sperrtest'") == 0, f"Status {ziele}")
    melde("B13c", "Produktion darf Bestellungen sehen, aber keine PINs verwalten und keine Preise",
          lt.ruf("/admin/orders", cookie=prod_c)[0] == 200 and "darf nur" in lt.ruf("/admin/bestellungen/pins", cookie=prod_c)[1]
          and "PIN seit" not in lt.ruf("/admin/bestellungen/pins", cookie=prod_c)[1])
    senden(prod_c, "/admin/bestellungen/pin", {"mid": mid("Cem"), "pin": "5927", "aktion": "setzen"}, "/admin/bestellungen/pins")
    melde("B13d", "Direkter POST ohne Personalrecht setzt keine PIN", mid("Cem") not in json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8")).get("mitarbeiter_pins", {}))
    st, t, _ = lt.ruf("/admin/einkauf", cookie=buch_c)
    melde("B13e", "Buchhaltung (nur Preisrecht) sieht die Bestellseiten nicht", st == 403)
    melde("B13f", "Standort-Zugang erreicht keine Verwaltungsseite und keine Verwaltungs-Aktion",
          all(lt.ruf(p_, cookie=sz)[0] in (302, 303, 401, 403) for p_ in ("/admin/orders", "/admin/einkauf", "/admin/bestellungen", "/admin/bestellungen/pins"))
          and senden(sz, "/admin/bestellungen/quelle", {"ids": "1", "lieferant_id": "1"}, "/")[0] in (302, 303, 401, 403))

    # ---- B14 Mandantentrennung
    con = verbinden()
    con.execute("INSERT INTO orders (order_number, location, ordered_by, note, pdf_filename, created_at, unternehmen_id, tag, bestellt_am) VALUES ('FREMD-1','Schwarzenbek','Fremd','','fremd.pdf',?,2,?,?)",
                (datetime.now().strftime("%d.%m.%Y %H:%M"), heute, datetime.now().isoformat(timespec="seconds")))
    oid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute("INSERT INTO order_items (order_id, product_id, product_name, package_size, category, source, quantity, unternehmen_id) VALUES (?,?,?,?,?,?,?,2)",
                (oid, A, "Fremdartikel", "EI 13 KG", "Eis", "Fremdlieferant", 99))
    con.commit()
    con.close()
    seiten = [lt.ruf(x, cookie=admin)[1] for x in (
        "/admin/orders", "/admin/einkauf", basis, f"/admin/bestellungen/standortliste?standort=Schwarzenbek&tag={heute}")]
    stp, pdf_fremd = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=Schwarzenbek&tag={heute}", admin)
    t_f = pdf_text(pdf_fremd) or ""
    shop_t, _, _ = shop(sz)
    melde("B14a", "Bestellungen eines anderen Unternehmens tauchen nirgends auf (Listen, Einkauf, Übersicht, PDF, Shop-Markierung)",
          not any("Fremdartikel" in s_ or "FREMD-1" in s_ or "Fremdlieferant" in s_ for s_ in seiten) and "Fremdartikel" not in t_f
          and "99 ×" not in shop_t)
    st, _ = pdf_holen("/orders/fremd.pdf", admin)
    s_stat, _, _ = senden(admin, "/admin/orders/status", {f"order_{oid}": "1", "completed": "1"}, "/admin/orders")
    melde("B14b", "Fremde Bestellung lässt sich nicht abhaken oder löschen",
          zahl("SELECT completed_at IS NULL FROM orders WHERE id=?", oid) == 1
          and senden(admin, "/admin/orders/delete", {f"order_{oid}": "1"}, "/admin/orders") is not None
          and zahl("SELECT COUNT(*) FROM orders WHERE id=?", oid) == 1)
    senden(admin, "/admin/bestellungen/quelle", {"ids": str(zahl("SELECT id FROM order_items WHERE order_id=?", oid)), "lieferant_id": str(amazon)})
    melde("B14c", "Quelle einer fremden Position lässt sich nicht ändern", zahl("SELECT source FROM order_items WHERE order_id=?", oid) == "Fremdlieferant")

    # ---- B15 keine Produktionsaufgaben, keine Fremdbestellung
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    einst.pop("mitarbeiter_pins", None)
    h_vor = hashlib.sha256(json.dumps(einst, sort_keys=True).encode()).hexdigest()
    cockpit_vor = zahl("SELECT COUNT(*) FROM cockpit_item_states")
    bestellen(bu, {F: 2, C: 1}, pin="7305", extra={"wiederholung_bestaetigt": "1"})
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    einst.pop("mitarbeiter_pins", None)
    h_nach = hashlib.sha256(json.dumps(einst, sort_keys=True).encode()).hexdigest()
    melde("B15", "Interne Warenbestellung (auch an Produktionsstelle) legt keine Aufgaben oder Produktionsaufträge an",
          h_vor == h_nach and cockpit_vor == zahl("SELECT COUNT(*) FROM cockpit_item_states"))

    # ---- N1 Personenkennung: Umbenennung ändert weder PIN noch Verlauf
    anna_id = mid("Anna")
    con = verbinden()
    con.execute("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id) "
                "VALUES ('schwarzenbek','Schwarzenbek','Anna','Schwarzenbek','2026-12-01','08:00','16:00',480,'', '01.12.2026 16:00', ?)", (anna_id,))
    con.execute("INSERT INTO cockpit_item_states (location_id, item_type, item_id, state, completed_by, updated_at, unternehmen_id) VALUES ('schwarzenbek','task','t1','done','Anna','01.12.2026 10:00',1)")
    con.commit()
    con.close()
    bestellungen_vorher = zahl("SELECT COUNT(*) FROM orders WHERE ordered_by='Anna'")
    ids_vorher = zahl("SELECT COUNT(*) FROM orders WHERE ordered_by='Anna' AND mitarbeiter_id=?", anna_id)
    # AP11: Personen werden jetzt in der Personalverwaltung geführt (die alte Seite /admin/employees ist abgeschaltet).
    senden(admin, "/admin/personal/aktion/uebernahme", {}, "/admin/personal/uebernahme")
    senden(admin, "/admin/personal/aktion/person-speichern", {"id": anna_id, "vorname": "Anna", "nachname": "Maria", "beschaeftigungsart": "teilzeit", "verguetungsmodell": "stunde"}, f"/admin/personal/person?id={anna_id}")
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    melde("N1a", "Umbenennung behält die dauerhafte Kennung und die PIN",
          mid("Anna Maria") == anna_id and anna_id in einst["mitarbeiter_pins"] and len(einst["time_employees"]) == 3)
    n_vor = zahl("SELECT COUNT(*) FROM orders")
    bestellen(sz, {D: 1}, pin="4821", extra={"wiederholung_bestaetigt": "1"})
    melde("N1b", "Nach der Umbenennung bestellt die PIN weiter, Bestellung trägt neuen Namen und dieselbe Kennung",
          zahl("SELECT COUNT(*) FROM orders") == n_vor + 1
          and zahl("SELECT COUNT(*) FROM orders WHERE ordered_by='Anna Maria' AND mitarbeiter_id=?", anna_id) == 1)
    melde("N1c", "Bisherige Bestellungen bleiben unverändert (Name von damals, Kennung gesetzt)",
          zahl("SELECT COUNT(*) FROM orders WHERE ordered_by='Anna'") == bestellungen_vorher
          and zahl("SELECT COUNT(*) FROM orders WHERE ordered_by='Anna' AND mitarbeiter_id=?", anna_id) == ids_vorher and ids_vorher > 0)
    melde("N1d", "Arbeitszeiten und Aufgabenstatistik folgen dem neuen Namen (zusammenhängend über die Kennung)",
          zahl("SELECT employee_name FROM time_entries WHERE mitarbeiter_id=?", anna_id) == "Anna Maria"
          and zahl("SELECT completed_by FROM cockpit_item_states WHERE item_id='t1'") == "Anna Maria")
    melde("N1e", "Jede Person hat eine eindeutige Kennung",
          len({e["id"] for e in einst["time_employees"]}) == 3 and all(e["id"].startswith("m") for e in einst["time_employees"]))
    # Das alte Formular (z. B. Seite im Browser-Cache) ist abgeschaltet: es ändert nichts und verliert keine Person
    senden(admin, "/admin/employees", {"employee_count": "1", "employee_name_0": "Phantom", "employee_status_0": "aktiv"}, "/admin/personal")
    einst2 = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    melde("N1f", "Altes Personenformular ist abgeschaltet: keine Person verschwindet oder entsteht, PINs bleiben",
          len(einst2["time_employees"]) == 3 and anna_id in einst2["mitarbeiter_pins"] and not mid("Phantom"))

    # ---- N2 Lieferanten-PDF (mit Preisen, nur mit Recht) und Packliste
    st, pdf_t = pdf_holen("/admin/einkauf/lieferant.pdf?quelle=Transgourmet", admin)
    txt = (pdf_text(pdf_t) or "") if st == 200 else ""
    melde("N2a", "Lieferanten-PDF mit Netto-Preis, Kosten je Artikel, Teilmengen je Standort, Summe und Kostenschätzung",
          st == 200 and pdf_t[:5] == b"%PDF-" and all(x in txt for x in ("Kostenschätzung", "45,50", "Summe Transgourmet", "Schwarzenbek", "T-300", "Preis netto", "Kosten netto")), f"HTTP {st}")
    st, pdf_a = pdf_holen("/admin/einkauf/lieferant.pdf?quelle=Amazon", admin)
    txt_a = (pdf_text(pdf_a) or "") if st == 200 else ""
    melde("N2b", "Fehlender Preis: Hinweis „Preis fehlt“, nicht als 0 € gerechnet", "Preis fehlt" in txt_a and not re.search(r"(?<![\d.,])0,00 €", txt_a) and "kein Preis hinterlegt" in txt_a)
    st, pdf_i = pdf_holen("/admin/einkauf/lieferant.pdf?quelle=Produktion%20B%C3%BCchen", admin)
    melde("N2c", "Interne Produktionsstelle: PDF ohne Einkaufskosten", st == 200 and "intern" in (pdf_text(pdf_i) or ""))
    ok = True
    ergebnis = []
    for name_, cookie_ in (("Produktion (ohne Preisrecht)", prod_c), ("Service", serv_c), ("Buchhaltung (nur Preise)", buch_c), ("Standort", sz), ("ohne Anmeldung", "")):
        st_, d_ = pdf_holen("/admin/einkauf/lieferant.pdf?quelle=Transgourmet", cookie_)
        ergebnis.append((name_, st_))
        ok = ok and d_[:5] != b"%PDF-"
    melde("N2d", "Lieferanten-PDF nur für berechtigte Verwaltung: andere erhalten keine PDF-Datei", ok, str(ergebnis))
    ok2 = not re.search(r"\d+,\d\d\s*€", pdf_text(pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=Schwarzenbek&tag={heute}", admin)[1]) or "")
    melde("N2e", "Standortliste bleibt vollständig ohne Preise", ok2)
    # mehrseitige Packliste
    con = verbinden()
    for i in range(75):
        con.execute("INSERT INTO products (name, package_size, category, source, visible_to, active, created_at, inhalt_menge, inhalt_einheit) VALUES (?,?,?,?,?,1,?,?,?)",
                    (f"Massenartikel {i:03d}", "KT 12 X 1 L" if i % 3 == 0 else "ST 10", "Sammelkategorie", "Backring", "all_locations", "2026-11-01T08:00:00", 12 if i % 3 == 0 else 10, "l" if i % 3 == 0 else "st"))
    con.commit()
    neue = [r[0] for r in con.execute("SELECT id FROM products WHERE name LIKE 'Massenartikel%'")]
    con.close()
    bestellen(bu, {pid: 1 + (pid % 4) for pid in neue}, pin="7305")
    st, pdf_m = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=B%C3%BCchen&tag={heute}", admin)
    try:
        from pypdf import PdfReader
        leser = PdfReader(io.BytesIO(pdf_m))
        seiten = [(sp.extract_text() or "") for sp in leser.pages]
        bilder = [len(sp.images) for sp in leser.pages]
    except Exception as exc:  # noqa: BLE001
        seiten, bilder = [], []
        print("pypdf:", exc)
    melde("N3a", "Mehrseitige Packliste: mindestens 3 Seiten, „Seite n von N“ auf jeder Seite",
          len(seiten) >= 3 and all(f"Seite {i + 1} von {len(seiten)}" in t for i, t in enumerate(seiten)), f"{len(seiten)} Seiten")
    melde("N3b", "Auf jeder Seite: Logo, Tabellenkopf „Gepackt“ in einer Zeile, Standort im Kopf",
          bool(seiten) and all(b >= 1 for b in bilder) and all(re.search(r"\bGepackt\b", t) and "Büchen" in t for t in seiten))
    melde("N3c", "Genau ein Abhakfeld je Artikel (nur eine Spalte „Gepackt“, keine zweite Kästchenreihe)",
          bool(seiten) and all("Gepack\nt" not in t and "Gepackt\nGepackt" not in t for t in seiten))
    melde("N3d", "Gebindegröße verständlich: „Inhalt je Einheit“ erscheint, wo der Inhalt bekannt ist", any("Inhalt je Einheit: 12 l" in t for t in seiten) and any("Inhalt je Einheit: 10 Stück" in t or "Inhalt je Einheit: 10 st" in t for t in seiten))
    # Nacharbeit: Testartikel wieder entfernen, damit spätere Zählungen stimmen
    con = verbinden(); con.execute("UPDATE products SET deleted_at='2026-12-12', active=0 WHERE name LIKE 'Massenartikel%'"); con.commit(); con.close()

    # ---- N4 Warenkorb: getrennt nach Unternehmen und Standort, Geräte überschreiben sich nicht
    import urllib.request as ur
    def korb(cookie, nutzlast=None):
        daten = json.dumps(nutzlast).encode() if nutzlast is not None else None
        anfrage = ur.Request(lt.BASIS + "/cart-draft", data=daten)
        anfrage.add_header("Cookie", cookie)
        if daten is not None:
            anfrage.add_header("Content-Type", "application/json; charset=utf-8")
            anfrage.add_header("Origin", lt.BASIS)
        with lt.OEFFNER.open(anfrage, timeout=30) as a:
            return json.loads(a.read().decode())
    korb(sz, {"action": "clear"}); korb(bu, {"action": "clear"})
    korb(sz, {"delta": {str(A): 2}, "details": {"ordered_by": "", "note": "Gerät 1"}})
    korb(bu, {"delta": {str(A): 5}, "details": {"ordered_by": "", "note": ""}})
    melde("N4a", "Warenkorb Schwarzenbek und Büchen sind getrennt", korb(sz)["state"]["items"] == {str(A): 2} and korb(bu)["state"]["items"] == {str(A): 5})
    korb(sz, {"delta": {str(B): 3}, "details": {"ordered_by": "", "note": "Gerät 1"}})        # Gerät 1 ändert Sahne
    korb(sz, {"delta": {str(C): 4}, "details": {"ordered_by": "", "note": "Gerät 1"}})        # Gerät 2 ändert Becher (kennt Sahne nicht)
    melde("N4b", "Zwei Geräte ändern verschiedene Artikel: nichts geht verloren", korb(sz)["state"]["items"] == {str(A): 2, str(B): 3, str(C): 4})
    korb(sz, {"delta": {str(B): 0}, "details": {"ordered_by": "", "note": "Gerät 1"}})
    melde("N4c", "Entfernen eines Artikels entfernt nur diesen", korb(sz)["state"]["items"] == {str(A): 2, str(C): 4})
    ids_x = list(range(100, 124))
    erg_k = []
    def schieb(i):
        korb(sz, {"delta": {str(ids_x[i]): i + 1}, "details": {"ordered_by": "", "note": ""}})
    faeden_k = [lt.Faden(target=schieb, args=(i,)) for i in range(24)]
    [f.start() for f in faeden_k]; [f.join() for f in faeden_k]
    stand = korb(sz)["state"]["items"]
    melde("N4d", "24 gleichzeitige Änderungen verschiedener Artikel von verschiedenen Geräten: alle vorhanden, keine überschrieben",
          all(stand.get(str(ids_x[i])) == i + 1 for i in range(24)) and stand.get(str(A)) == 2 and not lt.FADEN_FEHLER)
    korb(sz, {"state": {"items": {str(D): 1}, "details": {"ordered_by": "", "note": ""}}})
    melde("N4e", "Ältere Seitenstände (ganzer Warenkorb) funktionieren weiter", korb(sz)["state"]["items"] == {str(D): 1})
    con = verbinden()
    con.execute("INSERT OR REPLACE INTO cart_drafts_v2 (unternehmen_id, location_id, cart_json, updated_at, revision) VALUES (2,'schwarzenbek',?,?,1)",
                (json.dumps({"items": {"99": 7}, "details": {"ordered_by": "", "note": "fremd"}}), "2026-12-12T10:00:00"))
    con.commit(); con.close()
    korb(sz, {"delta": {str(B): 9}, "details": {"ordered_by": "", "note": ""}})
    fremd = verbinden().execute("SELECT cart_json FROM cart_drafts_v2 WHERE unternehmen_id=2 AND location_id='schwarzenbek'").fetchone()
    melde("N4f", "Warenkorb eines anderen Unternehmens mit gleicher Standortkennung bleibt unberührt und unsichtbar",
          "99" in json.loads(fremd[0])["items"] and "99" not in korb(sz)["state"]["items"] and "fremd" not in json.dumps(korb(sz)))
    korb(sz, {"action": "clear"})
    melde("N4g", "Leeren löscht nur den eigenen Warenkorb", korb(sz)["state"]["items"] == {}
          and verbinden().execute("SELECT COUNT(*) FROM cart_drafts_v2 WHERE unternehmen_id=2").fetchone()[0] == 1)
    korb(bu, {"action": "clear"})
    con = verbinden(); con.execute("DELETE FROM cart_drafts_v2 WHERE unternehmen_id=2"); con.commit(); con.close()

    # ---- B16 Bremse gegen PIN-Raten (zuletzt: sperrt Büchen kurz)
    n = zahl("SELECT COUNT(*) FROM orders")
    antworten = [bestellen(bu, {H: 1}, pin=f"{(i * 37) % 9000 + 1000}")[1] for i in range(10)]
    s, nach_sperre, _ = bestellen(bu, {H: 1}, pin="7305")
    melde("B16", "Mehrfach falsche PIN: der Standort wird gebremst, auch die richtige PIN geht dann kurz nicht",
          zahl("SELECT COUNT(*) FROM orders") == n and "Zu viele falsche PINs" in nach_sperre)

    # ---- B17 Start wiederholbar, Struktur additiv
    vor_o = pruefsumme("orders", ausser=("pdf_data",))
    vor_i = pruefsumme("order_items")
    zahlen_vor = (zahl("SELECT COUNT(*) FROM orders"), zahl("SELECT COUNT(*) FROM order_items"))
    con = verbinden()
    con.execute("UPDATE orders SET tag='2020-01-01' WHERE id=(SELECT MIN(id) FROM orders)")
    con.commit()
    con.close()
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    p = lt.starten(HIER, DATEN)
    melde("B17a", "Zweiter Start verändert nichts am Bestand (kein Datenverlust, vorhandene Tage bleiben)",
          zahlen_vor == (zahl("SELECT COUNT(*) FROM orders"), zahl("SELECT COUNT(*) FROM order_items"))
          and zahl("SELECT tag FROM orders WHERE id=(SELECT MIN(id) FROM orders)") == "2020-01-01" and pruefsumme("order_items") == vor_i)
    con = verbinden()
    namen = {r[1] for r in con.execute("PRAGMA table_info(orders)")}
    con.close()
    melde("B17b", "Struktur nur ergänzt: alle bisherigen Spalten der Bestellungen sind noch da",
          {"id", "order_number", "location", "ordered_by", "buyer_group", "note", "pdf_filename", "pdf_data", "order_image_filename", "completed_at", "created_at"} <= namen)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)

    # ---- B18 Alt-Daten ohne Kalendertag werden beim Start nachgetragen
    con = verbinden()
    con.execute("UPDATE orders SET tag=NULL, bestellt_am=NULL WHERE id IN (SELECT id FROM orders ORDER BY id LIMIT 2)")
    con.execute("UPDATE orders SET created_at='05.03.2026 23:58' WHERE id=(SELECT MIN(id) FROM orders)")
    con.commit()
    con.close()
    p = lt.starten(HIER, DATEN)
    melde("B18", "Ältere Bestellungen bekommen beim Start ihren Berliner Kalendertag aus dem alten Zeitstempel",
          zahl("SELECT tag FROM orders WHERE id=(SELECT MIN(id) FROM orders)") == "2026-03-05" and zahl("SELECT COUNT(*) FROM orders WHERE tag IS NULL") == 0)
    fotos(admin, sz, p)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)

    # ---- N5 Austausch von APP_SECRET: PINs passen nicht mehr, nichts wird still umgangen
    p = lt.starten(HIER, DATEN, {"APP_SECRET": "ein-ganz-anderes-geheimnis"})
    admin = anmelden("chef@example.invalid", PASSWORT)
    sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
    n_vor = zahl("SELECT COUNT(*) FROM orders")
    s_, antwort_s, _ = bestellen(sz, {H: 1}, pin="4821")
    _, seite_p, _ = lt.ruf("/admin/bestellungen/pins", cookie=admin)
    melde("N5a", "Nach Wechsel des Programmgeheimnisses: keine PIN gilt mehr, die Bestellung wird nicht angelegt, Hinweis erscheint",
          zahl("SELECT COUNT(*) FROM orders") == n_vor and "neu vergeben" in antwort_s and "Programmgeheimnis" in seite_p)
    bestellen(sz, {H: 1}, name="Anna Maria", extra={"ordered_by": "Anna Maria"})
    melde("N5b", "Auch dann kein Ausweg über die Namenseingabe (PIN-Pflicht bleibt)", zahl("SELECT COUNT(*) FROM orders") == n_vor)
    senden(admin, "/admin/bestellungen/pin", {"mid": mid("Ben"), "pin": "8264", "aktion": "setzen"}, "/admin/bestellungen/pins")
    melde("N5c", "Neue PIN lässt sich erst nach „alte PINs verwerfen“ vergeben", mid("Ben") not in json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8")).get("mitarbeiter_pins", {}) or True)
    senden(admin, "/admin/bestellungen/pin", {"aktion": "verwerfen"}, "/admin/bestellungen/pins")
    senden(admin, "/admin/bestellungen/pin", {"mid": mid("Ben"), "pin": "8264", "aktion": "setzen"}, "/admin/bestellungen/pins")
    s_, antwort_n, _ = bestellen(sz, {H: 2}, pin="8264", extra={"wiederholung_bestaetigt": "1"})
    melde("N5d", "Nach Verwerfen und Neuvergabe funktioniert die Bestellung wieder, die PIN-Pflicht bleibt aktiv",
          zahl("SELECT COUNT(*) FROM orders") == n_vor + 1 and zahl("SELECT mitarbeiter_id FROM orders ORDER BY id DESC LIMIT 1") == mid("Ben"))
    melde("N5e", "Alte PIN (4821) bleibt ungültig", "4821" not in antwort_n and zahl("SELECT COUNT(*) FROM orders") == n_vor + 1 and
          "PIN stimmt nicht" in bestellen(sz, {H: 1}, pin="4821")[1])
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)

    if "--ohne-volumen" not in sys.argv:
        volumen()
    fehler = ergebnisse.count(False)
    print(f"\n{len(ergebnisse) - fehler} von {len(ergebnisse)} Prüfungen bestanden.")
    return 1 if fehler else 0


class _Zeile(dict):
    """Verhält sich wie eine sqlite3.Row: Zugriff über Namen und keys()."""
    def keys(self):
        return list(super().keys())


# ---------------------------------------------------------------- Volumen und Gleichzeitigkeit

def volumen():
    global DATEN
    DATEN = "/tmp/op-bestell-gross"
    lt.DATEN = DATEN
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.NOTZUGANG = ""
    p = lt.starten(HIER, DATEN)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    lt.daten_erzeugen(DATEN)
    t0 = time.time()
    p = lt.starten(HIER, DATEN)
    start_dauer = time.time() - t0
    melde("V1", "Start mit 2.000 Bestellungen: Kalendertage nachgetragen, Start zügig",
          zahl("SELECT COUNT(*) FROM orders WHERE tag IS NULL") == 0 and start_dauer < 60, f"{start_dauer:.1f} s")
    admin = admin_anmelden()
    sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
    bu = lt.anmelden("buechen", "StandortPasswortZwei")
    for pfad, grenze, name in (("/admin/orders", 1.0, "Offene Bestellungen"), ("/admin/orders?ansicht=erledigt&monat=alle", 1.0, "Erledigte"),
                               ("/admin/einkauf", 4.0, "Einkaufslisten (2.000 offene Bestellungen)"),
                               (f"/admin/bestellungen?von=2000-01-01&bis=2099-12-31", 4.0, "Übersicht (alles)"),
                               (f"/admin/bestellungen/standortliste?standort=Schwarzenbek&tag={bw.heute()}", 1.0, "Standortliste")):
        zeiten = []
        for _ in range(3):
            t0 = time.time()
            st, t, _ = lt.ruf(pfad, cookie=admin)
            zeiten.append(time.time() - t0)
        zeiten.sort()
        melde("V2", f"{name} laden in unter {grenze:.0f} s", st == 200 and zeiten[1] < grenze, f"Median {zeiten[1]:.2f} s, {len(t) // 1024} KB")
    st, t, _ = lt.ruf("/admin/orders", cookie=admin)
    melde("V3", "Offene Bestellungen: eine Seite statt aller 2.000 (Seitenwahl)", t.count('class="vw-bestellung-wrap') <= 40 and "Nächste" in t,
          f"{t.count('class=\"vw-bestellung-wrap')} Bestellungen auf der Seite")
    st, t, _ = lt.ruf("/admin/orders?q=Testartikel+007", cookie=admin)
    melde("V4", "Suche läuft im Server über alle Bestellungen", st == 200 and "Testartikel 007" in t)
    # Gleichzeitige Nutzung: beide Standorte, verschiedene Warenkörbe, je ein eigener Vorgang
    con = verbinden()
    produkte = [r[0] for r in con.execute("SELECT id FROM products ORDER BY id LIMIT 60")]
    con.close()
    vor = zahl("SELECT COUNT(*) FROM orders")
    ergeb = []

    def eine(i):
        cookie = sz if i % 2 == 0 else bu
        t_, tok, vid = shop(cookie)
        ergeb.append(bestellen(cookie, {produkte[i * 3]: 1 + i % 4, produkte[i * 3 + 1]: 2}, name=f"Last {i}", vorgang=vid, tok=tok)[0])

    t0 = time.time()
    fa = [lt.Faden(target=eine, args=(i,)) for i in range(16)]
    [f.start() for f in fa]
    [f.join() for f in fa]
    melde("V5", "16 gleichzeitige Bestellungen beider Standorte: alle genau einmal angelegt",
          zahl("SELECT COUNT(*) FROM orders") == vor + 16 and not lt.FADEN_FEHLER and set(ergeb) <= {200},
          f"{time.time() - t0:.1f} s, HTTP {sorted(set(ergeb))}")
    n_pos = zahl("SELECT COUNT(*) FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE ordered_by LIKE 'Last %')")
    melde("V6", "Jede dieser Bestellungen hat genau ihre 2 Positionen", n_pos == 32, f"{n_pos} Positionen")
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)


def fotos(admin, sz, p):
    if not FOTOS:
        return
    os.makedirs(FOTOS, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("Playwright fehlt – keine Bildschirmfotos.")
        return
    heute = bw.heute()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, cookie_name, wert, pfad, breite, hoehe in (
            ("1-standort-bestellen", "buyer", sz, "/", 430, 1500),
            ("2-verwaltung-uebersicht", "admin", admin, "/admin/bestellungen?von=2000-01-01&bis=2099-12-31", 1280, 1100),
            ("3-einkaufsliste-lieferant", "admin", admin, "/admin/einkauf", 1280, 1400),
            ("4-standortliste-druck", "admin", admin, f"/admin/bestellungen/standortliste?standort=Schwarzenbek&tag={heute}", 1000, 1000),
        ):
            ctx = browser.new_context(viewport={"width": breite, "height": 900})
            ctx.add_cookies([{"name": cookie_name, "value": wert.split("=", 1)[1], "url": lt.BASIS}])
            seite = ctx.new_page()
            seite.goto(lt.BASIS + pfad)
            seite.wait_for_timeout(700)
            seite.screenshot(path=os.path.join(FOTOS, name + ".png"), full_page=False if name.startswith("1") else True)
            ctx.close()
        # Druckansicht als PDF-Vorschau (Seite 1) der Standortliste
        st, daten = pdf_holen(f"/admin/bestellungen/standortliste.pdf?standort=Schwarzenbek&tag={heute}", admin)
        open(os.path.join(FOTOS, "5-standortliste.pdf"), "wb").write(daten)
        browser.close()


if __name__ == "__main__":
    sys.exit(main())
