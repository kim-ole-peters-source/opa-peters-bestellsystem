#!/usr/bin/env python3
"""AP07-Test Teil 2: echte Web-Anfragen gegen eine eigene Testinstanz (Verwaltung, Standorte, PIN, Rechte, Anhänge, Browser).

Nur künstliche Daten, Testmodus (kein echter Mailversand). Eigener Port, keine Live-Seite.
Aufruf:  python3 werkzeuge/auftragstest_web.py [--fotos <Ordner>]
"""
import hashlib
import hmac
import html
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import urllib.request
from urllib.parse import parse_qs, urlsplit, urlencode

os.environ.setdefault("LASTTEST_PORT", "8788")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-auftrag"
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
GEHEIM = "auftrag-webshop-geheimnis"
ERG = []
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if detail and not ok else ""))


def sql(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    st, antwort, kopf = lt.ruf(pfad, d, cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def api_auftrag(daten):
    koerper = json.dumps(daten).encode()
    sig = hmac.new(GEHEIM.encode(), koerper, hashlib.sha256).hexdigest()
    req = urllib.request.Request(lt.BASIS + "/api/webshop-bestellung", data=koerper, headers={"Content-Type": "application/json", "X-OP-Signatur": sig})
    with lt.OEFFNER.open(req, timeout=30) as a:
        return a.status


def mid(name):
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    for e in einst.get("time_employees", []):
        if e.get("name") == name:
            return e.get("id")
    return ""


def auftrag(nr, name, standort, tag, zeit, **extra):
    d = {"fremd_id": nr, "bestellnummer": nr, "kunde_name": name, "kunde_email": extra.pop("mail", f"{nr.lower()}@example.org"), "kunde_telefon": "040 5551234",
         "abholdatum": tag, "abholzeit": zeit, "standort": standort, "summe": 30.0,
         "posten": [{"produkt": "Testtorte", "variante": "Groß", "menge": 1, "einzelpreis": 30, "gesamtpreis": 30, "produktart": "torte"}]}
    d.update(extra)
    return api_auftrag(d)


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    p = lt.starten(HIER, DATEN)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": False,
         "cockpit_tasks": [{"id": "t1", "title": "Kühlung prüfen", "active": True}]},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": False}]
    einst["time_employees"] = [{"name": n, "active": True, "hourly_wage": 12.5} for n in ("Anna", "Ben")]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    p = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM, "OP_MAIL_KONTEN_DATEI": ""})
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        bu = lt.anmelden("buechen", "StandortPasswortZwei")
        melde("V0", "Anmeldung Verwaltung und beide Standorte", admin and sz and bu)
        senden(admin, "/admin/bestellungen/pin", {"mid": mid("Anna"), "pin": "4821", "aktion": "setzen"}, "/admin/bestellungen/pins")
        senden(admin, "/admin/bestellungen/pin", {"mid": mid("Ben"), "pin": "7305", "aktion": "setzen"}, "/admin/bestellungen/pins")

        import datetime
        heute = datetime.date.today().isoformat()
        morgen = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
        print("\nV1 Aufträge und Übersicht")
        melde("V1a", "Schnittstelle der Webseite nimmt Auftrag mit Standort an", auftrag("WP-5001", "Anke Abholerin", "Schwarzenbek", heute, "14:00") == 200
              and auftrag("WP-5002", "Bernd Bü", "Büchen", heute, "09:00") == 200 and auftrag("WP-5003", "Carla Später", "Schwarzenbek", morgen, "10:00") == 200
              and auftrag("WP-5004", "Dora Früh", "Schwarzenbek", heute, "08:30") == 200)
        ort = lambda nr: sql("SELECT standort FROM kb_bestellungen WHERE bestellnummer=?", nr)[0][0]
        melde("V1a2", "Abholort ist fest: auch ein mit „Büchen“ gesendeter Auftrag steht in Schwarzenbek", ort("WP-5002") == "Schwarzenbek", ort("WP-5002"))
        b2 = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='WP-5002'")[0][0]
        st_, ziel_, _ = senden(sz, "/admin/auftraege/aktion", {"aktion": "standort", "id": b2, "standort": "Büchen"}, "/cockpit")
        melde("V1a3", "ein Standortgerät kann den Abholort nicht ändern", ort("WP-5002") == "Schwarzenbek", (st_, ziel_))
        senden(admin, "/admin/auftraege/aktion", {"aktion": "standort", "id": b2, "standort": "Büchen"}, f"/admin/kundenbestellung?id={b2}")
        melde("V1a4", "die Verwaltung kann ihn ändern", ort("WP-5002") == "Büchen", ort("WP-5002"))
        auftrag("WP-5002", "Bernd Bü", "Schwarzenbek", heute, "09:00")
        melde("V1a5", "erneute Übergabe durch die Webseite macht die Änderung nicht rückgängig", ort("WP-5002") == "Büchen", ort("WP-5002"))
        _, t, _ = lt.ruf("/admin/auftraege", cookie=admin)
        melde("V1a6", "Erfassen in der Verwaltung: Schwarzenbek ist vorgewählt, Büchen wählbar", re.search(r'<option[^>]*selected[^>]*>\s*Schwarzenbek', t) and "Büchen</option>" in t)
        auftrag("WP-5001", "Anke Abholerin", "Schwarzenbek", heute, "14:00")
        melde("V1b", "doppelt gesendet = ein Auftrag", sql("SELECT COUNT(*) FROM kb_bestellungen WHERE bestellnummer='WP-5001'")[0][0] == 1)
        ids = {r[0]: r[1] for r in sql("SELECT bestellnummer, id FROM kb_bestellungen")}
        for pfad_ in ("/admin/auftraege", "/admin/kundenbestellungen", "/admin/auftraege/mails", "/admin/auftraege/vorlagen", f"/admin/kundenbestellung?id={ids['WP-5001']}"):
            st, t, _ = lt.ruf(pfad_, cookie=admin)
            melde("V1c", f"Verwaltungsseite lädt: {pfad_}", st == 200 and "Traceback" not in t)
        _, t, _ = lt.ruf("/admin/auftraege?suche=Bernd", cookie=admin)
        melde("V1d", "Suche nach Name filtert", "WP-5002" in t and "WP-5001" not in t)
        _, t, _ = lt.ruf("/admin/auftraege?standort_filter=Schwarzenbek&produktart=torte", cookie=admin)
        melde("V1e", "Filter Standort + Produktart", "WP-5001" in t and "WP-5002" not in t)
        _, t, _ = lt.ruf("/admin", cookie=admin)
        melde("V1f", "Startseite zählt 4 neue Aufträge, keine normale Vorgangssammelliste",
              bool(re.search(r'href="/admin/kundenbestellungen"><b>4</b><span>neue Aufträge ansehen</span>', t))
              and "Offene Vorgänge" not in t)
        st, liste, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        def auftragsids(text):
            return list(map(int, re.findall(r'data-auftrag-id="(\d+)"', text)))
        melde("V1g0", "Neu eingegangene Aufträge stehen zuerst alle oben, in keiner Tagesgruppe",
              "Neu eingegangen (4)" in liste and sorted(auftragsids(liste)) == sorted(ids.values()) and not re.findall(r'data-abholtag=', liste))
        for bid_ in ids.values():
            senden(admin, "/admin/auftraege/aktion", {"aktion": "ablegen", "id": bid_}, f"/admin/kundenbestellung?id={bid_}")
        st, liste, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V1g", "Alle vier Aufträge genau einmal in den Tagesgruppen, keine normale Vorgangsliste",
              st == 200 and auftragsids(liste) == [ids[k] for k in ("WP-5004", "WP-5002", "WP-5001", "WP-5003")]
              and re.findall(r'data-abholtag="([^"]*)"', liste) == [heute, morgen]
              and "Offene Vorgänge" not in liste and "Neuer Kundenauftrag" not in liste)
        st, t, _ = lt.ruf("/admin/kundenbestellungen?sicht=morgen", cookie=admin)
        melde("V1h", "Morgen-Filter liefert ausschließlich den morgigen Auftrag", st == 200 and auftragsids(t) == [ids["WP-5003"]])
        dat = datetime.date.fromisoformat(heute)
        kalpfad = "/admin/kundenbestellungen/kalender?" + urlencode({"jahr": dat.year, "monat": dat.month, "tag": heute})
        st, kal, _ = lt.ruf(kalpfad, cookie=admin)
        melde("V1i", "Kalender: Tageszahl 3, drei echte Aufträge, Summe der bestellten Mengen",
              st == 200 and f'data-tag="{heute}" data-anzahl="3"' in kal
              and set(auftragsids(kal)) == {ids[k] for k in ("WP-5001", "WP-5002", "WP-5004")}
              and "Testtorte · Groß</span><strong>3×" in kal)
        link = next((html.unescape(h) for h in re.findall(r'href="([^"]+)"', kal)
                     if h.startswith("/admin/kundenbestellung?") and parse_qs(urlsplit(html.unescape(h)).query).get("id") == [str(ids["WP-5001"])]), "")
        st, detail, _ = lt.ruf(link, cookie=admin) if link else (0, "", {})
        rueck = parse_qs(urlsplit(link).query).get("rueck", [""])[0]
        zurueck = [html.unescape(h) for h in re.findall(r'href="([^"]+)"', detail)
                   if h.startswith("/admin/kundenbestellungen/kalender?")]
        melde("V1j", "Auftrag aus Kalendertag öffnen: Telefon im Detail, Rückkehr zum gewählten Tag",
              st == 200 and "040 5551234" in detail and "040 5551234" not in liste
              and bool(rueck) and any(parse_qs(urlsplit(h).query).get("tag") == [heute] for h in zurueck))
        st, ziel, _ = senden(admin, "/admin/kundenbestellung/notiz",
                             {"id": ids["WP-5001"], "notiz": "Nur Test – Rückweg", "rueck": rueck}, link)
        melde("V1k", "Nach Speichern einer Testnotiz bleibt Kalenderrückkehr erhalten",
              st in (302, 303) and parse_qs(urlsplit(ziel).query).get("rueck") == [rueck])
        senden(admin, "/admin/kundenbestellung/notiz", {"id": ids["WP-5001"], "notiz": "", "rueck": rueck}, link)
        st, _, _ = lt.ruf("/admin/kundenbestellungen/kalender")
        melde("V1l", "Kalender ohne Anmeldung gesperrt", st in (301, 302, 303, 401, 403))

        print("\nV2 Standort: Sicht und Schutz")
        st, t, _ = lt.ruf("/standort/auftraege", cookie=sz)
        i1, i2, i3 = t.find("Dora Früh"), t.find("Anke Abholerin"), t.find("Carla")
        melde("V2a", "Schwarzenbek sieht heutige Abholungen nach Uhrzeit (08:30 vor 14:00), nicht morgen", st == 200 and 0 < i1 < i2 and i3 == -1 and "Bernd" not in t)
        _, t, _ = lt.ruf("/standort/auftraege?suche=Carla", cookie=sz)
        melde("V2b", "Auftrag eines anderen Tages per Suche auffindbar", "Carla Später" in t)
        _, t, _ = lt.ruf("/standort/auftraege?suche=Bernd", cookie=sz)
        melde("V2c", "Auftrag des anderen Standorts nicht auffindbar", "Bernd Bü" not in t)
        st, t, _ = lt.ruf(f"/standort/auftrag?id={ids['WP-5002']}", cookie=sz)
        melde("V2d", "Direktaufruf eines fremden Auftrags: nichts angezeigt", "Bernd" not in t and "gibt es an Ihrem Standort nicht" in t)
        _, t, _ = lt.ruf(f"/standort/auftrag?id={ids['WP-5001']}", cookie=sz)
        melde("V2e", "Detail zeigt Abholung, Telefon, Posten – aber keine E-Mail, keine internen Notizen, keine Einkaufspreise",
              ("Testtorte" in t, "040 5551234" in t, "@example.org" not in t) == (True, True, True) and not re.search(r"Einkauf|Marge|Lieferant", t, re.I), str(("Testtorte" in t, "040 5551234" in t, "@example.org" not in t, len(t), t[t.find("<h2"):t.find("<h2")+300])))
        melde("V2f", "HTML enthält keine versteckten Preis-/Kontaktfelder", not re.search(r'type="hidden"[^>]*(email|einkauf|preis)', t, re.I))
        st, _, _ = lt.ruf("/standort/auftraege")
        melde("V2g", "ohne Anmeldung kein Zugriff", st in (301, 302, 303, 401, 403))
        st, _, _ = lt.ruf("/admin/auftraege", cookie=sz)
        melde("V2h", "Standort-Zugang erreicht die Verwaltung nicht", st in (301, 302, 303, 401, 403))
        st, _, _ = lt.ruf("/admin/auftrag/anhang?id=1", cookie=sz)
        melde("V2i", "Standort-Zugang erreicht keine Anhänge", st in (301, 302, 303, 401, 403))

        print("\nV3 Abholung mit PIN")
        a = ids["WP-5001"]
        st, ziel, _ = senden(sz, "/standort/auftrag/abholung", {"id": a, "abgeholt": "1", "zahlung": "bezahlt", "rechnung": "1", "pin": "0000"}, f"/standort/auftrag?id={a}")
        melde("V3a", "falsche PIN: abgewiesen, nichts gespeichert", "error=" in ziel and sql("SELECT abholstatus FROM kb_bestellungen WHERE id=?", a)[0][0] == "offen")
        st, ziel, _ = senden(bu, "/standort/auftrag/abholung", {"id": a, "abgeholt": "1", "zahlung": "bezahlt", "pin": "4821"}, f"/standort/auftrag?id={ids['WP-5002']}")
        melde("V3b", "anderer Standort kann fremden Auftrag nicht bestätigen", "error=" in ziel and sql("SELECT abholstatus FROM kb_bestellungen WHERE id=?", a)[0][0] == "offen", (st, ziel, sql("SELECT abholstatus FROM kb_bestellungen WHERE id=?", a)))
        st, ziel, _ = senden(sz, "/standort/auftrag/abholung", {"id": a, "abgeholt": "1", "zahlung": "bezahlt", "rechnung": "1", "pin": "4821"}, f"/standort/auftrag?id={a}")
        z = sql("SELECT abholstatus, zahl_bestaetigt, rechnung_noetig, abgeholt_von, abgeholt_von_id, abgeholt_standort FROM kb_bestellungen WHERE id=?", a)[0]
        melde("V3c", "mit richtiger PIN: abgeholt, bezahlt, Rechnung – Person, Standort, Kennung gespeichert", z[:3] == ("abgeholt", "bezahlt", 1) and z[3] == "Anna" and z[4] == mid("Anna") and z[5] == "Schwarzenbek", z)
        _, t, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V3d", "Rechnungsaufgabe sofort im Dashboard", "Rechnung erstellen" in t and "WP-5001" in t)
        melde("V3e", "PIN steht nirgends im Protokoll/Verlauf", "4821" not in json.dumps(sql("SELECT * FROM kb_verlauf")) and "4821" not in json.dumps(sql("SELECT * FROM sich_protokoll")))
        senden(admin, "/admin/auftraege/aktion", {"aktion": "rechnung_erledigt", "id": a}, f"/admin/kundenbestellung?id={a}")
        _, t, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V3f", "nach „Rechnung erstellt“ verschwindet die Aufgabe", "Rechnung erstellen" not in t)

        print("\nV4 Änderungswunsch")
        c = ids["WP-5003"]
        st, ziel, _ = senden(sz, "/standort/auftrag/aenderung", {"id": c, "text": "Kundin möchte später kommen", "f_abholzeit": "15:00", "bemerkung": "wichtig", "pin": "7305"}, f"/standort/auftrag?id={c}")
        melde("V4a", "Wunsch erfasst; Auftrag unverändert", sql("SELECT abholzeit FROM kb_bestellungen WHERE id=?", c)[0][0] == "10:00" and sql("SELECT COUNT(*) FROM kb_aenderungswuensche WHERE status='offen'")[0][0] == 1)
        _, t, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V4b", "Wunsch sofort als Aufgabe", "Änderungswunsch" in t)
        _, t, _ = lt.ruf(f"/admin/kundenbestellung?id={c}", cookie=admin)
        melde("V4c", "Detailseite zeigt Original und Wunsch mit Person", "10:00" in t and "15:00" in t and "Ben" in t)
        wid = sql("SELECT id FROM kb_aenderungswuensche")[0][0]
        form = {"aktion": "entscheiden", "id": c, "wunsch": wid, "entscheidung": "genehmigt", "kommentar": "ok"}
        for k in ("abholdatum", "abholzeit", "kunde_name", "kunde_telefon", "kunde_email", "kundennotiz"):
            form["f_" + k] = {"abholzeit": "15:30"}.get(k, sql(f"SELECT {k} FROM kb_bestellungen WHERE id=?", c)[0][0] or "")
        senden(admin, "/admin/auftraege/aktion", form, f"/admin/kundenbestellung?id={c}")
        melde("V4d", "genehmigt mit Bearbeitung: 15:30 gilt, Verlauf bewahrt Original", sql("SELECT abholzeit, sync_geschuetzt FROM kb_bestellungen WHERE id=?", c)[0] == ("15:30", 1) and '"10:00"' in sql("SELECT vorher FROM kb_verlauf WHERE art='aenderung_genehmigt'")[0][0])
        auftrag("WP-5003", "Carla Später", "Schwarzenbek", morgen, "10:00")
        melde("V4e", "erneute Übergabe der Webseite überschreibt die Änderung nicht", sql("SELECT abholzeit FROM kb_bestellungen WHERE id=?", c)[0][0] == "15:30")
        senden(sz, "/standort/auftrag/aenderung", {"id": c, "text": "Name falsch", "f_kunde_name": "Carla Spät", "pin": "4821"}, f"/standort/auftrag?id={c}")
        w2 = sql("SELECT id FROM kb_aenderungswuensche WHERE status='offen'")[0][0]
        senden(admin, "/admin/auftraege/aktion", {"aktion": "entscheiden", "id": c, "wunsch": w2, "entscheidung": "abgelehnt", "kommentar": "nein"}, f"/admin/kundenbestellung?id={c}")
        melde("V4f", "abgelehnt: Name unverändert", sql("SELECT kunde_name FROM kb_bestellungen WHERE id=?", c)[0][0] == "Carla Später")
        melde("V4g", "keine E-Mail an die Kundschaft entstanden", sql("SELECT COUNT(*) FROM mail_nachrichten WHERE richtung='aus'")[0][0] == 0)

        print("\nV4b Neue Abholzeit: Weg vom Standortgerät bis zur Startseite „Heute“")
        FELDER = ("abholdatum", "abholzeit", "kunde_name", "kunde_telefon", "kunde_email", "kundennotiz")

        def neuer_auftrag(nr, zeit=""):
            auftrag(nr, "Zeit " + nr, "Schwarzenbek", heute, zeit)
            return sql("SELECT id FROM kb_bestellungen WHERE bestellnummer=?", nr)[0][0]

        def feld(seite, name):          # Wert, den die Verwaltung im Formular „Änderungswunsch entscheiden“ sieht
            teil = seite.split('name="aktion" value="entscheiden"', 1)[-1].split("</form>", 1)[0]
            m = re.search(rf'<input name="f_{name}" value="([^"]*)"', teil)
            return html.unescape(m.group(1)) if m else None

        def wunsch_genehmigen(bid, text="", zeit="", **extra):      # genau so, wie es am Bildschirm geht: Formular öffnen, „Genehmigen“ drücken
            _, ziel1, _ = senden(sz, "/standort/auftrag/aenderung", {"id": bid, "text": text, "f_abholzeit": zeit, "pin": "7305"}, f"/standort/auftrag?id={bid}")
            offen = sql("SELECT id FROM kb_aenderungswuensche WHERE bestellung_id=? AND status='offen'", bid)
            if not offen:
                return "", ziel1
            _, seite, _ = lt.ruf(f"/admin/kundenbestellung?id={bid}", cookie=admin)
            f = {"aktion": "entscheiden", "id": bid, "wunsch": offen[0][0], "entscheidung": "genehmigt", "kommentar": ""}
            f.update({"f_" + k: feld(seite, k) or "" for k in FELDER})
            f.update(extra)
            _, ziel2, _ = senden(admin, "/admin/auftraege/aktion", f, f"/admin/kundenbestellung?id={bid}")
            return seite, ziel2

        def zeit_von(bid):
            return sql("SELECT abholzeit FROM kb_bestellungen WHERE id=?", bid)[0][0]

        def heute_zeigt(bid, zeit):
            _, t, _ = lt.ruf("/admin", cookie=admin)
            stueck = [x for x in re.findall(r'<section class="heute-karte".*?</section>|<a class="heute-zeile".*?</a>', t, re.S) if f"/admin/kundenbestellung?id={bid}\"" in x]
            return bool(stueck) and zeit in stueck[0]

        z1 = neuer_auftrag("WP-5101")
        seite, ziel = wunsch_genehmigen(z1, text="Kundin kommt erst um 15:45 Uhr")
        melde("V4h", "Uhrzeit nur im Text: nach dem Genehmigen steht sie im Auftrag", zeit_von(z1) == "15:45", f"{zeit_von(z1)!r} {ziel}")
        melde("V4i", "Formular kennzeichnet, dass die Zeit aus dem Text stammt", "aus dem Text übernommen" in seite)
        melde("V4j", "Meldung nennt, was geändert wurde", "15%3A45" in ziel, ziel)
        z2 = neuer_auftrag("WP-5102")
        wunsch_genehmigen(z2, zeit="9 Uhr")
        melde("V4k", "„9 Uhr“ im Zeitfeld wird als 09:00 gespeichert", zeit_von(z2) == "09:00", repr(zeit_von(z2)))
        z3 = neuer_auftrag("WP-5103", "10:00")
        seite, ziel = wunsch_genehmigen(z3, text="Statt 10 Uhr lieber 14 Uhr oder 15 Uhr")
        w3 = sql("SELECT status FROM kb_aenderungswuensche WHERE bestellung_id=?", z3)[0][0]
        melde("V4l", "mehrere Uhrzeiten im Text: nichts geraten, Wunsch bleibt offen, klare Meldung", zeit_von(z3) == "10:00" and w3 == "offen" and "error=" in ziel, f"{zeit_von(z3)} {w3} {ziel}")
        wid3 = sql("SELECT id FROM kb_aenderungswuensche WHERE bestellung_id=?", z3)[0][0]
        senden(admin, "/admin/auftraege/aktion", {"aktion": "entscheiden", "id": z3, "wunsch": wid3, "entscheidung": "genehmigt", "ohne_feld": "1"}, f"/admin/kundenbestellung?id={z3}")
        melde("V4m", "bewusst ohne Feldänderung abschließen geht weiter", sql("SELECT status FROM kb_aenderungswuensche WHERE id=?", wid3)[0][0] == "genehmigt" and zeit_von(z3) == "10:00")
        _, t, _ = lt.ruf(f"/admin/kundenbestellung?id={z3}", cookie=admin)
        melde("V4n", "Akte zeigt dazu „Im Auftrag wurde nichts geändert“", "Im Auftrag wurde nichts geändert" in t)
        z4 = neuer_auftrag("WP-5104")
        _, ziel = wunsch_genehmigen(z4, zeit="nachmittags")
        melde("V4o", "unlesbare Uhrzeit wird am Standort abgelehnt", "error=" in ziel and not sql("SELECT 1 FROM kb_aenderungswuensche WHERE bestellung_id=?", z4), ziel)
        _, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "direkt", "id": z4, "f_abholzeit": "25:99"}, f"/admin/kundenbestellung?id={z4}")
        melde("V4p", "unmögliche Uhrzeit wird auch in der Verwaltung abgelehnt", "error=" in ziel and not zeit_von(z4), ziel)
        z5 = neuer_auftrag("WP-5105", "14:00 - 16:00")
        _, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "direkt", "id": z5, "f_abholzeit": "14:00 - 16:00", "f_kunde_telefon": "040 1"}, f"/admin/kundenbestellung?id={z5}")
        melde("V4q", "vorhandene Zeitspanne bleibt erhalten", zeit_von(z5) == "14:00 - 16:00" and "error=" not in ziel, ziel)
        z6 = neuer_auftrag("WP-5106", "11 Uhr")
        fehlt = [n for n, b, zt in (("5101", z1, "15:45"), ("5102", z2, "09:00"), ("5106", z6, "11:00")) if not heute_zeigt(b, zt)]
        melde("V4r", "Startseite „Heute“ zeigt die Zeiten, auch ein schon gespeichertes „11 Uhr“", not fehlt, str(fehlt))

        z7, z8, z9 = neuer_auftrag("WP-5107"), neuer_auftrag("WP-5108", "ab 12 Uhr"), neuer_auftrag("WP-5109", "00:01")
        stellen = {"Heute": ("/admin", admin), "Aufträge": ("/admin/kundenbestellungen?sicht=heute", admin), "Akte": (f"/admin/kundenbestellung?id={z7}", admin),
                   "Druck": (f"/admin/kundenbestellung/druck?id={z7}", admin), "Kalender": (f"/admin/kalender?ansicht=tag&datum={heute}", admin),
                   "Standort": (f"/standort/auftrag?id={z7}", sz), "Standortsuche": ("/standort/auftraege", sz), "Tagesübersicht": ("/cockpit", sz)}
        fehlt = {n: lt.ruf(p_, cookie=c_)[0] for n, (p_, c_) in stellen.items() if "ab 12 Uhr" not in lt.ruf(p_, cookie=c_)[1]}
        melde("V4s", "ohne vereinbarte Uhrzeit steht überall „ab 12 Uhr“", not fehlt, str(fehlt))
        _, t, _ = lt.ruf("/admin", cookie=admin)
        melde("V4t", "nichts nachzutragen; „ab 12 Uhr“ gilt nie als verspätet, eine vergangene Uhrzeit schon", "nachtragen" not in t and "Uhrzeit fehlt" not in t
              and heute_zeigt(z7, "ab 12 Uhr") and heute_zeigt(z8, "ab 12 Uhr") and not zeit_von(z7))
        st1, ziel1, _ = senden(sz, "/standort/auftrag/aenderung", {"id": z7, "text": "Bitte mit Kerze", "f_abholzeit": "", "pin": "7305"}, f"/standort/auftrag?id={z7}")
        melde("V4u", "Änderungswunsch am Standort geht ohne Uhrzeit", "error=" not in ziel1 and sql("SELECT 1 FROM kb_aenderungswuensche WHERE bestellung_id=?", z7), ziel1)
        _, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "direkt", "id": z9, "f_abholzeit": ""}, f"/admin/kundenbestellung?id={z9}")
        melde("V4v", "Uhrzeit im Auftrag geleert: wieder „ab 12 Uhr“", zeit_von(z9) == "" and heute_zeigt(z9, "ab 12 Uhr") and "ab+12+Uhr" in ziel, ziel)
        con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)          # die folgenden Abschnitte zählen Aufträge und Vorgänge
        con_.execute("UPDATE kb_bestellungen SET storniert=1, abholdatum='2031-01-15' WHERE bestellnummer LIKE 'WP-51%'")
        con_.execute("UPDATE auf_aufgaben SET erledigt_am='x' WHERE art='aenderung' AND erledigt_am IS NULL")
        con_.execute("UPDATE kb_aenderungswuensche SET status='abgelehnt' WHERE status='offen'")
        con_.commit(); con_.close()

        print("\nV5 Kundenmail-Funktion abgeschaltet, Rechte und alte Daten")
        st, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "mail_abrufen"}, "/admin/auftraege")
        melde("V5a", "Testbetrieb: kein echter Abruf, verständliche Meldung", "error=" in ziel and sql("SELECT COUNT(*) FROM mail_nachrichten")[0][0] == 0)
        st, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "antworten", "id": a, "betreff": "x", "text": "y"}, f"/admin/kundenbestellung?id={a}")
        melde("V5b", "Testbetrieb: kein echter Versand", "error=" in ziel and sql("SELECT COUNT(*) FROM mail_nachrichten WHERE richtung='aus'")[0][0] == 0)
        # Historische Mail und Anhang direkt in Testdatenbank: bleiben erhalten, aber unsichtbar.
        import mailbasis as mb
        import datenbank as dbk
        from email.message import EmailMessage
        mb.DB_PFAD, mb.ABLAGE = os.path.join(DATEN, "bestellsystem.db"), os.path.join(DATEN, "ablage")
        mb.H["unternehmen"] = lambda: 1
        m = EmailMessage(); m["From"] = "anke@example.org"; m["To"] = "info@opapeters.de"; m["Subject"] = "Frage zu WP-5001"; m["Message-ID"] = "<t1@test>"; m["Date"] = "Mon, 14 Dec 2026 09:00:00 +0100"
        m.set_content("<script>alert(1)</script> Hallo"); m.add_attachment(b"%PDF-1.4 x", maintype="application", subtype="pdf", filename="a.pdf")
        mb.nachricht_einlesen(m.as_bytes(), "info")
        m2 = EmailMessage(); m2["From"] = "fremd@example.net"; m2["To"] = "info@opapeters.de"; m2["Subject"] = "Unklare Anfrage"; m2["Message-ID"] = "<t2@test>"; m2.set_content("Hallo"); 
        mb.nachricht_einlesen(m2.as_bytes(), "info")
        _, t, _ = lt.ruf(f"/admin/kundenbestellung?id={a}", cookie=admin)
        melde("V5c", "Historische Mail, Chat und Übernahmebutton sind nicht sichtbar; Kontaktbuttons bleiben", "Frage zu WP-5001" not in t and "E-Mail-Verlauf" not in t and "Neuen Auftrag übernommen" not in t and "mailto:" in t and "tel:" in t)
        aid = sql("SELECT id FROM mail_anhaenge")[0][0]
        st, daten, kopf = lt.ruf(f"/admin/auftrag/anhang?id={aid}", cookie=admin)
        melde("V5d", "Alter Kundenmail-Anhang auch mit Recht nicht mehr über die alte Route abrufbar", st == 403, (st, dict(kopf)))
        st, _, _ = lt.ruf(f"/admin/auftrag/anhang?id={aid}")
        melde("V5e", "Anhang ohne Anmeldung nicht abrufbar", st in (301, 302, 303, 401, 403))
        st, _, _ = lt.ruf("/admin/auftrag/anhang?id=99999", cookie=admin)
        melde("V5f", "unbekannter Anhang: 403 statt Fehlerseite", st == 403)
        _, t, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V5g", "Ungeklärte Mail erzeugt keine Aufgabe im Dashboard", "E-Mail ohne sichere Zuordnung" not in t and "Unklare Anfrage" not in t)
        _, t, _ = lt.ruf("/admin/auftraege/mails", cookie=admin)
        melde("V5h", "Alte Mail-Seite zeigt keine Kundenmails und keine Zuordnung", "Unklare Anfrage" not in t and 'value="mail_zuordnen"' not in t)
        st, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "vorlage_speichern", "vid": "0", "name": "Testvorlage", "betreff": "B {bestellnummer}", "text": "Hallo {kunde_name}"}, "/admin/auftraege")
        melde("V5i", "Alte Aktion kann keine Mailvorlage anlegen", "error=" in ziel and sql("SELECT COUNT(*) FROM mail_vorlagen WHERE name='Testvorlage'")[0][0] == 0)

        print("\nV7 Tagesaufgabe mit PIN")
        st, ziel, _ = senden(sz, "/cockpit/task", {"task_id": "t1", "state": "done", "completed_by": "Ben", "pin": "0000"}, "/cockpit")
        melde("V7a", "falsche PIN: Aufgabe bleibt offen", not sql("SELECT 1 FROM cockpit_item_states WHERE item_id='t1'"))
        senden(sz, "/cockpit/task", {"task_id": "t1", "state": "done", "completed_by": "", "pin": "7305"}, "/cockpit")
        z = sql("SELECT completed_by, mitarbeiter_id, erledigt_iso, location_id FROM cockpit_item_states WHERE item_id='t1'")
        melde("V7b", "richtige PIN: Name, dauerhafte Kennung, Zeit und Standort gespeichert", z and z[0][0] == "Ben" and z[0][1] == mid("Ben") and z[0][2] and z[0][3] == "schwarzenbek", z)
        print("\nV8 Rechte auf den Auftragsseiten (R5) und Mandantentrennung")
        for mail_, rolle_ in (("prod@example.invalid", "produktion"), ("buero@example.invalid", "verwaltung")):
            con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
            con_.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail_, rolle_, sich.hashen(PASSWORT), "2026-12-12 08:00:00"))
            nid_ = con_.execute("SELECT last_insert_rowid()").fetchone()[0]
            con_.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,1,?)", (nid_, rolle_))
            con_.commit(); con_.close()
        ck = {}
        for mail_ in ("prod@example.invalid", "buero@example.invalid"):
            _, t_, _ = lt.ruf("/admin/login")
            _, _, kopf_ = lt.ruf("/admin/login", {"email": mail_, "passwort": PASSWORT, "op_merkmal": lt.merkmal(t_)})
            ck[mail_] = lt.cookie_von(kopf_, "admin")
        melde("V8a", "Zusatzbenutzer können sich anmelden", all(ck.values()))
        a1 = ids["WP-5001"]
        for pfad_ in ("/admin/kundenbestellungen", "/admin/kundenbestellungen/kalender", f"/admin/kundenbestellung?id={a1}", "/admin/auftraege", "/admin/auftraege/mails"):
            st_, t_, _ = lt.ruf(pfad_, cookie=ck["prod@example.invalid"])
            melde("V8b", f"ohne Recht gesperrt (403, kein Inhalt): {pfad_}", st_ == 403 and "Anke" not in t_ and "WP-5001" not in t_)
            st_, t_, _ = lt.ruf(pfad_, cookie=ck["buero@example.invalid"])
            melde("V8c", f"mit Recht erreichbar: {pfad_}", st_ == 200)
        st_, t_, _ = lt.ruf("/admin/kundenbestellung/notiz", {"id": str(a1), "notiz": "Unbefugt"}, cookie=ck["prod@example.invalid"])
        melde("V8d", "Notiz ohne Recht wird nicht gespeichert", (sql("SELECT interne_notiz FROM kb_bestellungen WHERE id=?", a1)[0][0] or "") != "Unbefugt")
        # Fremdes Unternehmen: Auftrag eines anderen Mandanten ist weder sichtbar noch änderbar
        con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
        con_.execute("UPDATE kb_bestellungen SET unternehmen_id=2 WHERE bestellnummer='WP-5003'")
        con_.execute("UPDATE auf_aufgaben SET unternehmen_id=2 WHERE bezug_id=(SELECT id FROM kb_bestellungen WHERE bestellnummer='WP-5003')")      # die Aufgaben gehören zum Unternehmen des Auftrags
        con_.commit(); con_.close()
        fremd = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='WP-5003'")[0][0]
        _, t_, _ = lt.ruf("/admin/auftraege", cookie=admin)
        melde("V8e", "Auftrag eines anderen Unternehmens fehlt in der Übersicht", "WP-5003" not in t_)
        _, t_, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V8f", "... und in der alten Liste", "WP-5003" not in t_ and "Carla" not in t_)
        md = datetime.date.fromisoformat(morgen)
        _, t_, _ = lt.ruf("/admin/kundenbestellungen/kalender?" + urlencode({"jahr": md.year, "monat": md.month, "tag": morgen}), cookie=admin)
        melde("V8f-kal", "Fremder Mandant auch im Kalender unsichtbar und nicht mitgezählt",
              "Carla" not in t_ and fremd not in auftragsids(t_) and f'data-tag="{morgen}" data-anzahl="0"' in t_)

        _, t_, _ = lt.ruf(f"/admin/kundenbestellung?id={fremd}", cookie=admin)
        melde("V8g", "Direktaufruf des fremden Auftrags zeigt nichts", "Carla" not in t_)
        senden(admin, "/admin/kundenbestellung/notiz", {"id": str(fremd), "notiz": "Fremdzugriff"}, "/admin/kundenbestellungen")
        melde("V8h", "fremder Auftrag lässt sich nicht beschreiben", (sql("SELECT interne_notiz FROM kb_bestellungen WHERE id=?", fremd)[0][0] or "") != "Fremdzugriff")
        con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
        con_.execute("UPDATE kb_bestellungen SET unternehmen_id=1 WHERE bestellnummer='WP-5003'")
        con_.commit(); con_.close()
        print("\nV9 Auftragsakte: Kundenaufträge, Änderungswünsche und Rechnungen in einem")
        d4 = ids["WP-5004"]
        akte = f"/admin/kundenbestellung?id={d4}"
        _, t, _ = lt.ruf(akte, cookie=admin)
        melde("V9a", "Akte enthält Bearbeiten, Änderungswünsche, Rechnung/Stand, Verlauf, Druck und Produktionsauftrag",
              all(x in t for x in ("Auftrag bearbeiten", "Änderungswünsche der Standorte", "Auftrag ändern oder stornieren", "Bestellung drucken", "Produktionsauftrag", "Verlauf")))
        st9, _, kopf9 = lt.ruf(f"/admin/auftrag?id={d4}", cookie=admin)
        melde("V9b", "alte Auftragsseite leitet in die Akte um (alte Links bleiben gültig)", st9 in (301, 302, 303, 307) and "/admin/kundenbestellung?id=" in (kopf9.get("Location") or ""))
        st9, _, kopf9 = lt.ruf("/admin/offene-punkte", cookie=admin)
        _, liste9, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("V9c", "Seite „Änderungswünsche und Rechnungen“ gibt es nicht mehr: Umleitung, nur bedarfsbezogene Hinweise in den Kundenaufträgen, keine Vorgangsliste",
              st9 in (301, 302, 303, 307) and "Offene Vorgänge" not in liste9 and "Änderungswünsche und Rechnungen" not in liste9)
        preis_vorher = sql("SELECT summe FROM kb_bestellungen WHERE id=?", d4)[0][0]
        senden(admin, "/admin/auftraege/aktion", {"aktion": "direkt", "id": d4, "f_abholdatum": heute, "f_abholzeit": "16:15", "f_kunde_name": "Dora Früh", "f_kunde_telefon": "040 5559999",
                                                  "f_kunde_email": "dora@example.org", "f_kundennotiz": "Bitte mit Schleife und Beschriftung"}, akte)
        z = sql("SELECT abholzeit, kundennotiz, kunde_telefon, summe, sync_geschuetzt FROM kb_bestellungen WHERE id=?", d4)[0]
        melde("V9d", "Termin, Kontakt und Sonderwunsch direkt im Auftrag ändern: gespeichert, Preis unverändert, vor Neuimport geschützt",
              z[0] == "16:15" and z[1] == "Bitte mit Schleife und Beschriftung" and z[2] == "040 5559999" and z[3] == preis_vorher and z[4] == 1)
        melde("V9e", "Änderung steht mit vorher/nachher im Verlauf", sql("SELECT COUNT(*) FROM kb_verlauf WHERE bestellung_id=? AND art='aenderung_genehmigt' AND bemerkung LIKE '%Direkt%'", d4)[0][0] == 1)
        pid = sql("SELECT id FROM kb_posten WHERE bestellung_id=?", d4)[0][0]
        senden(admin, "/admin/auftraege/aktion", {"aktion": "posten", "id": d4, f"p_{pid}_produkt": "Testtorte", f"p_{pid}_variante": "Klein (12 Stück)", f"p_{pid}_menge": "2",
                                                  f"p_{pid}_hinweis": "Deko: Erdbeeren, Name Dora", "neu_produkt": "", "summe": ""}, akte)
        pz = sql("SELECT variante, menge, hinweis, gesamtpreis FROM kb_posten WHERE id=?", pid)[0]
        melde("V9f", "Größe, Menge und Dekowunsch ändern: gespeichert; Preise und Summe bleiben von allein stehen",
              pz[0] == "Klein (12 Stück)" and pz[1] == 2 and pz[2] == "Deko: Erdbeeren, Name Dora" and pz[3] == 30 and sql("SELECT summe FROM kb_bestellungen WHERE id=?", d4)[0][0] == preis_vorher)
        melde("V9g", "Verlauf „Posten geändert“ und Produktionsabgleich vorgemerkt/erledigt",
              sql("SELECT COUNT(*) FROM kb_verlauf WHERE bestellung_id=? AND art='posten_geaendert'", d4)[0][0] == 1
              and sql("SELECT COUNT(*) FROM auf_aktualisierung WHERE bestell_id=?", d4)[0][0] == 1)
        _, t, _ = lt.ruf(akte, cookie=admin)
        melde("V9h", "Akte zeigt den neuen Dekowunsch, den neuen Termin und den Verlaufseintrag", "Erdbeeren" in t and "16:15" in t and "Posten geändert" in t)
        senden(admin, "/admin/auftraege/aktion", {"aktion": "posten", "id": d4, f"p_{pid}_produkt": "Testtorte", f"p_{pid}_menge": "2", "neu_produkt": "Eispralinen", "neu_variante": "6er",
                                                  "neu_menge": "1", "neu_preis": "9,50", "neu_hinweis": "ohne Nüsse", "summe": "39,50"}, akte)
        n2 = sql("SELECT COUNT(*) FROM kb_posten WHERE bestellung_id=?", d4)[0][0]
        melde("V9i", "Posten hinzufügen und Summe bewusst ändern", n2 == 2 and abs(sql("SELECT summe FROM kb_bestellungen WHERE id=?", d4)[0][0] - 39.5) < 0.001
              and sql("SELECT hinweis FROM kb_posten WHERE produkt='Eispralinen' AND bestellung_id=?", d4)[0][0] == "ohne Nüsse")
        alle = [r[0] for r in sql("SELECT id FROM kb_posten WHERE bestellung_id=?", d4)]
        _, ziel9, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "posten", "id": d4, **{f"p_{i}_weg": "1" for i in alle}}, akte)
        melde("V9j", "Alle Posten entfernen wird abgelehnt (mindestens einer bleibt)", "error=" in ziel9 and sql("SELECT COUNT(*) FROM kb_posten WHERE bestellung_id=?", d4)[0][0] == 2)
        _, ziel9, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "posten", "id": d4, f"p_{alle[-1]}_weg": "1"}, akte)
        melde("V9k", "Einzelnen Posten entfernen: weg, Vorher-Werte im Verlauf", sql("SELECT COUNT(*) FROM kb_posten WHERE bestellung_id=?", d4)[0][0] == 1
              and "entfernt" in (sql("SELECT nachher FROM kb_verlauf WHERE bestellung_id=? AND art='posten_geaendert' ORDER BY id DESC LIMIT 1", d4)[0][0] or ""))
        _, ziel9, _ = senden(admin, "/admin/auftraege/aktion", {"aktion": "posten", "id": d4, f"p_{pid}_menge": "abc"}, akte)
        melde("V9l", "Ungültige Menge wird abgelehnt, nichts verändert", "error=" in ziel9 and sql("SELECT menge FROM kb_posten WHERE id=?", pid)[0][0] == 2)
        st9, druck, kopf9 = lt.ruf(f"/admin/kundenbestellung/druck?id={d4}", cookie=admin)
        melde("V9m", "Bestellung drucken: komplette Seite mit Nummer, Kunde, Termin, Posten, Dekowunsch, Summe; keine anderen Aufträge",
              st9 == 200 and all(x in druck for x in ("WP-5004", "Dora", "16:15", "Erdbeeren", "Klein (12 Stück)", "Summe", "window.print")) and "WP-5001" not in druck and "Anke" not in druck,
              (st9, [x for x in ("WP-5004", "Dora", "16:15", "Erdbeeren", "Klein (12 Stück)", "Summe", "window.print") if x not in druck], "WP-5001" in druck, "Anke" in druck))
        st9, _, _ = lt.ruf(f"/admin/kundenbestellung/druck?id={d4}")
        st9b, t9b, _ = lt.ruf(f"/admin/kundenbestellung/druck?id={d4}", cookie=ck["prod@example.invalid"])
        melde("V9n", "Druckseite nur mit Anmeldung und Recht", st9 in (301, 302, 303, 401, 403) and st9b == 403 and "Dora" not in t9b)
        con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
        con_.execute("UPDATE kb_bestellungen SET unternehmen_id=2 WHERE id=?", (d4,))
        con_.commit(); con_.close()
        st9, t9, kopf9 = lt.ruf(f"/admin/kundenbestellung/druck?id={d4}", cookie=admin)
        stf, zielf, rumpf = senden(admin, "/admin/auftraege/aktion", {"aktion": "direkt", "id": d4, "f_abholzeit": "07:00"}, "/admin/kundenbestellungen")
        melde("V9o", "Fremdes Unternehmen: Druck nicht möglich, Ändern abgelehnt", "Dora" not in t9 and ("error=" in zielf or stf == 403) and sql("SELECT abholzeit FROM kb_bestellungen WHERE id=?", d4)[0][0] == "16:15",
              ("Dora" in t9, st9, stf, zielf[:120], str(rumpf)[:150], sql("SELECT abholzeit FROM kb_bestellungen WHERE id=?", d4)[0][0]))
        con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
        con_.execute("UPDATE kb_bestellungen SET unternehmen_id=1 WHERE id=?", (d4,))
        con_.commit(); con_.close()
        senden(ck["prod@example.invalid"], "/admin/auftraege/aktion", {"aktion": "direkt", "id": d4, "f_abholzeit": "06:00"}, "/admin/kundenbestellungen")
        senden(sz, "/admin/auftraege/aktion", {"aktion": "posten", "id": d4, f"p_{pid}_hinweis": "Standort-Eingriff"}, "/standort/auftraege")
        melde("V9p", "Ohne Recht und als Standortkonto lässt sich der Auftrag nicht ändern",
              sql("SELECT abholzeit FROM kb_bestellungen WHERE id=?", d4)[0][0] == "16:15" and sql("SELECT hinweis FROM kb_posten WHERE id=?", pid)[0][0] != "Standort-Eingriff")
        _, t, _ = lt.ruf(f"/admin/kundenbestellung?id={a}", cookie=admin)
        melde("V9q", "Mailverlauf und Antwortformular entfernt, historische Mails erhalten", "Antwort der Kundschaft" not in t and "Frage zu WP-5001" not in t and 'name="aktion" value="antworten"' not in t and sql("SELECT COUNT(*) FROM mail_nachrichten WHERE message_id IN ('<t1@test>','<t2@test>')")[0][0] == 2)

        print("\nV6 Alte Seiten unverändert")
        for pfad_ in ("/admin/kundenbestellungen", "/admin/kundenbestellung?id=%d" % a, "/admin/orders", "/admin/shop", "/admin/aufgaben", "/admin/personal/zeiten"):
            melde("V6", f"läuft weiter: {pfad_}", lt.ruf(pfad_, cookie=admin)[0] == 200)
        melde("V6b", "alte Zeitseite /admin/time führt auf die neue Personalverwaltung (AP11)", lt.ruf("/admin/time", cookie=admin)[0] in (301, 302, 303, 307))
        if FOTOS:
            browser(FOTOS, admin, sz, ids)
    finally:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(timeout=20)
        except Exception:
            p.kill()
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


def browser(fotos, admin, standort, ids):
    from playwright.sync_api import sync_playwright
    os.makedirs(fotos, exist_ok=True)
    print("\nB Browser")
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        def sitzung(name, cookie, breite, hoehe, seiten):
            ctx = b.new_context(viewport={"width": breite, "height": hoehe})
            ctx.add_cookies([{"name": cookie.split("=")[0], "value": cookie.split("=", 1)[1].split(";")[0], "url": lt.BASIS}])
            pg = ctx.new_page()
            for datei, pfad in seiten:
                pg.goto(lt.BASIS + pfad)
                pg.wait_for_load_state("networkidle")
                pg.screenshot(path=os.path.join(fotos, f"{datei}_{name}.png"), full_page=True)
                melde("B", f"Seite {pfad} ohne Fehler ({name})", "Traceback" not in pg.content())
            ctx.close()
        sitzung("computer", admin, 1280, 900, [("auftraege_uebersicht", "/admin/auftraege"), ("auftrag_detail", f"/admin/kundenbestellung?id={ids['WP-5003']}"), ("offene_vorgaenge", "/admin/kundenbestellungen"), ("mails_zuordnung", "/admin/auftraege/mails"), ("dashboard", "/admin")])
        sitzung("handy", standort, 390, 800, [("standort_auftraege", "/standort/auftraege"), ("standort_auftrag", f"/standort/auftrag?id={ids['WP-5001']}")])
        b.close()


if __name__ == "__main__":
    sys.exit(main())

