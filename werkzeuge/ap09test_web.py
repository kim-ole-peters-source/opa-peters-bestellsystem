#!/usr/bin/env python3
"""AP09-Test Teil 2: echte Web-Anfragen gegen eine eigene Testinstanz.

Rechte je Rolle, Direktaufrufe, Rechnungen hochladen und prüfen, Preisauswirkungen, Rezepte, Inventur (Zählen, Prüfung, Abschluss,
Festschreiben, Export), Gleichzeitigkeit und Unternehmenstrennung. Nur künstliche Daten, Testmodus (kein echter Mailversand).

Aufruf:  python3 werkzeuge/ap09test_web.py [--fotos <Ordner>]
"""
import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import threading
import urllib.parse
import urllib.request

os.environ.setdefault("LASTTEST_PORT", "8792")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402
import datenbank as dbk  # noqa: E402
import kalkulation as kalk  # noqa: E402
import mailbasis as mab  # noqa: E402
import rechnungen as rg  # noqa: E402
import stammdaten as stam  # noqa: E402
import inventur as invm  # noqa: E402
import rechnungsdateien as rd  # noqa: E402

DATEN = "/tmp/op-ap09-web"
DB = os.path.join(DATEN, "bestellsystem.db")
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
ERG = []
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not ok else ""))


def sql(abfrage, *par):
    con = sqlite3.connect(DB, timeout=30)
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


def sql_schreiben(abfrage, *par):
    con = sqlite3.connect(DB, timeout=30)
    try:
        con.execute(abfrage, par)
        con.commit()
    finally:
        con.close()


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    st, antwort, kopf = lt.ruf(pfad, urllib.parse.urlencode(d, doseq=True).encode(), cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def hochladen(cookie, pfad, felder, dateien, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    felder = dict(felder)
    felder["op_merkmal"] = lt.merkmal(text)
    grenze = "----op-ap09-test"
    teile = []
    for k, v in felder.items():
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for name, daten in dateien:
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="datei"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + daten + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    req = urllib.request.Request(lt.BASIS + pfad, data=b"".join(teile))
    req.add_header("Content-Type", f"multipart/form-data; boundary={grenze}")
    req.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(req, timeout=60) as a:
            return a.status, a.headers.get("Location", ""), a.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as f:
        return f.code, f.headers.get("Location", ""), f.read().decode("utf-8", "replace")


def anmelden(mail, rolle):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail, rolle, sich.hashen(PASSWORT), "2026-12-12 08:00:00"))
    nid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,1,?)", (nid, rolle))
    con.commit()
    con.close()
    _, t, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
    return lt.cookie_von(kopf, "admin")


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    pr = lt.starten(HIER, DATEN)
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": True}]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": "", "COCKPIT_API_TOKEN": "apitoken-test"})
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
        chef = lt.cookie_von(kopf, "admin")
        ck = {r: anmelden(f"{r}@example.invalid", r) for r in ("verwaltung", "buchhaltung", "produktion", "service", "standortleitung")}
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        bu = lt.anmelden("buechen", "StandortPasswortZwei")
        melde("W0", "Anmeldung Verwaltung (alle Rollen) und beide Standorte", chef and all(ck.values()) and sz and bu)

        # ---- Testdaten über die echten Module (dieselbe Datenbank wie die Instanz)
        mab.init(DB, os.path.join(DATEN, "ablage"), {"unternehmen": lambda: 1})
        kalk.init(DB)
        kalk.einstellungen_anschluss(lambda: {"kalk_faktor": 4.0})
        con = dbk.verbinden(DB)

        def produkt(name, gebinde, uid=1):
            return con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active) VALUES (?,?,?,?,'',?,?,1)",
                               (name, gebinde, "Zutat", "Test", "2026-12-01T00:00:00", uid)).lastrowid
        with dbk.transaktion(con):
            sahne, zucker, kakao = produkt("Sahne", "10 l Eimer"), produkt("Zucker", "25 kg Sack"), produkt("Kakao", "1 kg Dose")
            ohne_preis = produkt("Waffelbecher", "200 Stück Karton")
            fremd = produkt("Fremdartikel", "1 kg", uid=2)
            for pid, num, preis, m, e in ((sahne, "SA-100", 40.0, 10, "l"), (zucker, "ZU-250", 30.0, 25, "kg"), (kakao, "KA-010", 12.0, 1, "kg")):
                stam.bezugszeile_speichern(con, 1, pid, "Eisrohstoffe Nord GmbH", artikelnummer=num, preis=preis, inhalt_menge=m, inhalt_einheit=e,
                                           benutzer="Test", stand="2026-11-01", herkunft="manuell", neue_zeile=True)
            r1 = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, faktor, aktiv, created_at, menge_auto, unternehmen_id) "
                             "VALUES ('Schoko-Eis', 10, 'kg', 40, 3.0, 7, 4, 1, '2026-12-01', 0, 1)").lastrowid
            for pid, m, e in ((sahne, 4, "l"), (zucker, 1500, "g"), (kakao, 0.5, "kg")):
                con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, menge, einheit, unternehmen_id) VALUES (?,?,?,?,1)", (r1, pid, m, e))
            r_fremd = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, aktiv, created_at, unternehmen_id) VALUES ('Fremdrezept', 1, 'kg', 1, 1, 7, 1, '2026-12-01', 2)").lastrowid
            kalk.stand_aktualisieren(con, 1, r1)
            lief = con.execute("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=1").fetchone()[0]
            con.execute("UPDATE produkt_haendler SET preis_stand='2026-11-01'")
        melde("W0b", "Testdaten angelegt", sahne and r1)

        print("\nW1 Rechte je Rolle (Seiten)")
        seiten = {
            "/admin/rechnungen": {"geschaeftsfuehrung", "buchhaltung"},
            "/admin/kalkulation/auswirkungen": {"geschaeftsfuehrung", "verwaltung"},
            "/admin/rezepte": {"geschaeftsfuehrung", "verwaltung"},
            f"/admin/kalkulation/rezept?id={r1}": {"geschaeftsfuehrung", "verwaltung"},
            "/admin/rezepte": {"geschaeftsfuehrung", "verwaltung"},
            "/admin/inventur": {"geschaeftsfuehrung", "verwaltung", "produktion", "standortleitung"},
        }
        cookies = {"geschaeftsfuehrung": chef, **ck}
        for seite, erlaubt in seiten.items():
            for rolle, c in cookies.items():
                st, t, _ = lt.ruf(seite, cookie=c)
                soll = rolle in erlaubt
                melde("W1a", f"{seite} für {rolle}: {'erlaubt' if soll else 'gesperrt'}", (st == 200) if soll else (st in (403, 302)), st)
        st, _, kopf = lt.ruf("/admin/rechnungen")
        melde("W1b", "ohne Anmeldung: keine Rechnungsseite", st in (302, 303), st)
        st, _, _ = lt.ruf("/admin/rechnungen", cookie=sz)
        melde("W1c", "angemeldeter Standort sieht die Rechnungen nicht", st in (302, 303, 403), st)
        st, _, _ = lt.ruf("/admin/kalkulation/auswirkungen", cookie=sz)
        melde("W1d", "angemeldeter Standort sieht keine Preisauswirkungen", st in (302, 303, 403), st)
        st, _, _ = lt.ruf("/admin/inventur", cookie=sz)
        melde("W1e", "angemeldeter Standort sieht nicht die Inventur der Verwaltung", st in (302, 303, 403), st)

        print("\nW2 Rechnung hochladen, prüfen, übernehmen")
        pdf = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0815", "10.12.2026", [
            ("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "2", "Eim", "45,00", "", "90,00"),
            ("2", "ZU-250", "Zucker 25 kg Sack", "4", "Sa", "32,00", "5", "121,60"),
            ("3", "KA-010", "Kakaopulver 1 kg Dose", "12", "kg", "13,50", "", "162,00"),
            ("4", "", "Pfand Eimer", "2", "St", "5,00", "", "10,00"),
            ("5", "", "Frachtkosten", "1", "St", "18,00", "", "18,00")], netto="401,60")
        st, ort, _ = hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("RE-0815.pdf", pdf)], "/admin/rechnungen")
        rid = sql("SELECT id FROM rg_rechnungen")[0][0] if sql("SELECT id FROM rg_rechnungen") else 0
        melde("W2a", "Upload legt genau eine Rechnung an und führt zur Prüfansicht", rid and f"/admin/rechnungen/ansicht?id={rid}" in ort, ort)
        _, t, _ = lt.ruf(f"/admin/rechnungen/ansicht?id={rid}", cookie=chef)
        melde("W2b", "Prüfansicht: Lieferant, Rechnungsnummer, Artikel, Packung, alter und neuer Preis, Abweichung, Sicherheit",
              all(w in t for w in ("RE-2026-0815", "Eisrohstoffe Nord GmbH", "SA-100", "10 l", "40,00 €", "45,00 €", "12,5", "95 %", "Preis je Gebinde")), re.sub("<[^>]+>", " ", t)[:300])
        melde("W2c", "Pfand und Fracht stehen als „kein Artikelpreis“ da", t.count("kein Artikelpreis") >= 2 or t.count("ignoriert") >= 2)
        melde("W2d", "kein Preis hat sich durch den Upload geändert", sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100'")[0][0] == 40.0)
        st, ort, _ = hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("andere.pdf", pdf)], "/admin/rechnungen")
        melde("W2e", "dieselbe Datei erneut: keine zweite Rechnung, Hinweis", sql("SELECT COUNT(*) FROM rg_rechnungen")[0][0] == 1 and "schon" in urllib.parse.unquote_plus(ort), ort)
        melde("W2f", "Datei liegt nur einmal in der Dokumentablage", sql("SELECT COUNT(*) FROM doc_ablage WHERE bereich='buchhaltung'")[0][0] == 1)
        pos = {r[1]: r[0] for r in sql("SELECT id, artikelnr FROM rg_positionen WHERE rechnung_id=? AND art='artikel'", rid)}
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "uebernehmen", "rechnung": rid, "position": pos["SA-100"]}, f"/admin/rechnungen/ansicht?id={rid}")
        h = sql("SELECT herkunft, beleg_bezug, neuer_preis FROM einkaufspreis_historie WHERE neuer_preis=45.0")
        melde("W2g", "Einzelübernahme: Preis 45,00 €, Verlauf mit Herkunft Rechnung und Beleg", sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100'")[0][0] == 45.0
              and h and h[0][0] == "rechnung" and "RE-2026-0815" in h[0][1], h)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "sammel", "rechnung": rid, "pos": [pos["ZU-250"], pos["KA-010"]]}, f"/admin/rechnungen/ansicht?id={rid}")
        melde("W2h", "Sammelübernahme zweier angehakter Positionen", sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='ZU-250'")[0][0] == 30.40
              and sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='KA-010'")[0][0] == 13.5, sql("SELECT artikelnummer, einkaufspreis FROM produkt_haendler"))
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "uebernehmen", "rechnung": rid, "position": pos["SA-100"]}, f"/admin/rechnungen/ansicht?id={rid}")
        melde("W2i", "zweites Übernehmen derselben Position wird abgewiesen", "error=" in ort, ort)
        st, kopf_t, kopf_h = None, None, None
        req = urllib.request.Request(lt.BASIS + f"/admin/rechnungen/dokument?id={rid}", headers={"Cookie": chef})
        with lt.OEFFNER.open(req, timeout=30) as a:
            roh, disp = a.read(), a.headers.get("Content-Disposition", "")
        melde("W2j", "Originalrechnung unverändert und als Download", hashlib.sha256(roh).digest() == hashlib.sha256(pdf).digest() and "attachment" in disp, disp)
        st, _, _ = lt.ruf(f"/admin/rechnungen/dokument?id={rid}", cookie=ck["verwaltung"])
        melde("W2k", "Originalrechnung für Rolle ohne Buchhaltungsrecht gesperrt", st == 403, st)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "mail_abrufen"}, "/admin/rechnungen")
        melde("W2l", "Postfach im Testbetrieb: keine echte Verbindung, klare Meldung", "Testbetrieb" in urllib.parse.unquote_plus(ort), ort)
        st, ort, _ = hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("kaputt.pdf", b"%PDF-1.4 kaputt"), ("text.txt", b"hallo")], "/admin/rechnungen")
        melde("W2m", "unlesbare und fremde Dateien werden abgelehnt, nichts gespeichert", sql("SELECT COUNT(*) FROM rg_rechnungen")[0][0] == 1, ort)
        sql_schreiben("UPDATE rg_positionen SET beschreibung='<script>alert(1)</script>' WHERE rechnung_id=? AND artikelnr='KA-010'", rid)
        _, t, _ = lt.ruf(f"/admin/rechnungen/ansicht?id={rid}", cookie=chef)
        melde("W2n", "XSS: Texte aus Rechnungen erscheinen maskiert", "<script>alert(1)" not in t and "&lt;script&gt;alert(1)" in t)
        t_in = re.sub(r"<[^>]+>", " ", lt.ruf("/admin/rechnungen?ansicht=alle", cookie=chef)[1])
        melde("W2o", "Liste zeigt die Rechnung", "RE-2026-0815" in t_in)

        print("\nW3 Preisänderung → Auswirkungen auf Rezepte")
        with dbk.transaktion(con):
            stam.bezugszeile_speichern(con, 1, sahne, "Eisrohstoffe Nord GmbH", zeile_id=sql("SELECT id FROM produkt_haendler WHERE artikelnummer='SA-100'")[0][0],
                                       preis=60.0, benutzer="Test", herkunft="manuell", stand="2026-12-12")
        _, t, _ = lt.ruf("/admin/kalkulation/auswirkungen", cookie=chef)
        melde("W3a", "Seite zeigt Rezept, Ursache, alte und neue Kosten und Faktor, empfohlenen Preis", all(w in t for w in ("Schoko-Eis", "Sahne", "vorher", "jetzt", "Warenkosten", "Empfohlener Verkaufspreis")), re.sub("<[^>]+>", " ", t)[:300])
        melde("W3b", "Warnung bei Unterschreiten des Wunschfaktors", "Unter dem gewünschten Faktor" in t)
        melde("W3c", "Verkaufspreis unverändert", sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] == 3.0)
        _, t, _ = lt.ruf("/admin", cookie=chef)
        melde("W3d", "Startseite: Karte mit offenen Prüfungen und Rezepten unter dem Wunschfaktor", all(w in t for w in ("Rezepte unter dem Wunschfaktor", "Rezepte mit neuen Kosten", "Neue Lieferantenpreise")))
        _, t, _ = lt.ruf("/admin", cookie=ck["produktion"])
        melde("W3e", "Startseite für Produktion: keine Kalkulationskarte", "Rezepte unter dem Wunschfaktor" not in t)
        aid = sql("SELECT id, neu_empfohlen FROM kalk_auswirkungen WHERE status='offen'")[0]
        st, ort, _ = senden(ck["buchhaltung"], "/admin/kalkulation/auswirkungen/aktion", {"aktion": "uebernehmen", "id": aid[0]}, "/admin/rechnungen")
        melde("W3f", "Rolle ohne Kalkulationsrecht kann keinen Preis übernehmen", sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] == 3.0, ort)
        _, tseite, _ = lt.ruf("/admin/kalkulation/auswirkungen", cookie=chef)
        kenn = re.search(r'name="kennung" value="([0-9a-f]+)"', tseite)
        melde("W3g0", "Vorschlagskarte trägt eine Prüfkennung und zeigt den aktuellen Stand", bool(kenn) and "jetzt" in tseite.lower())
        senden(chef, "/admin/kalkulation/auswirkungen/aktion", {"aktion": "uebernehmen", "id": aid[0], "kennung": "0000000000000000"}, "/admin/kalkulation/auswirkungen")
        melde("W3g1", "veraltete/falsche Kennung: nichts übernommen, Verkaufspreis bleibt", sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] == 3.0 and sql("SELECT status FROM kalk_auswirkungen WHERE id=?", aid[0])[0][0] == "offen")
        st, ort, _ = senden(chef, "/admin/kalkulation/auswirkungen/aktion", {"aktion": "uebernehmen", "id": aid[0], "kennung": kenn.group(1) if kenn else ""}, "/admin/kalkulation/auswirkungen")
        melde("W3g", "bewusste Übernahme: Preis neu, Historie, Meldung erledigt", abs(sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] - aid[1]) < 1e-9
              and sql("SELECT COUNT(*) FROM kalk_vk_historie WHERE rezept_id=?", r1)[0][0] == 1 and not sql("SELECT 1 FROM kalk_auswirkungen WHERE status='offen'"))
        sql_schreiben("UPDATE rezepte SET verkaufspreis=3.0 WHERE id=?", r1)

        print("\nW4 Rezeptseite")
        _, t, _ = lt.ruf(f"/admin/kalkulation/rezept?id={r1}", cookie=chef)
        melde("W4a", "Rezept: Artikel, Menge, Netto-Einkaufspreis, Kosten, Wareneinsatz, Faktor, Empfehlung, Preisstand",
              all(w in t for w in ("Einkaufspreis (netto)", "Verkaufspreis-Empfehlung", "Faktor tatsächlich", "Empfohlener Verkaufspreis", "Preisstand", "netto")))
        st, ort, _ = senden(chef, "/admin/kalkulation/zutat/speichern", {"rezept_id": r1, "product_id": fremd, "menge": "1", "einheit": "kg"}, f"/admin/kalkulation/rezept?id={r1}")
        melde("W4b", "Artikel eines anderen Unternehmens wird nicht als Zutat angenommen", "error=" in ort and not sql("SELECT 1 FROM rezept_zutaten WHERE product_id=?", fremd), ort)
        st, ort, _ = senden(chef, "/admin/kalkulation/zutat/speichern", {"rezept_id": r1, "menge": "1", "einheit": "kg"}, f"/admin/kalkulation/rezept?id={r1}")
        melde("W4c", "Zutat ohne zentralen Artikel wird abgelehnt", "error=" in ort)
        st, ort, _ = senden(chef, "/admin/kalkulation/zutat/speichern", {"rezept_id": r_fremd, "product_id": sahne, "menge": "1", "einheit": "kg"}, "/admin/rezepte")
        melde("W4d", "in ein Rezept eines anderen Unternehmens lässt sich nichts schreiben", not sql("SELECT 1 FROM rezept_zutaten WHERE rezept_id=?", r_fremd))
        senden(chef, "/admin/kalkulation/rezept/loeschen", {"rezept_id": r_fremd}, "/admin/rezepte")
        melde("W4e", "fremdes Rezept lässt sich nicht löschen", sql("SELECT COUNT(*) FROM rezepte WHERE id=?", r_fremd)[0][0] == 1)
        st, ort, _ = senden(chef, "/admin/kalkulation/zutat/speichern", {"rezept_id": r1, "product_id": ohne_preis, "menge": "10", "einheit": "st"}, f"/admin/kalkulation/rezept?id={r1}")
        _, t, _ = lt.ruf(f"/admin/kalkulation/rezept?id={r1}", cookie=chef)
        melde("W4f", "Artikel ohne Preis: Kalkulation unvollständig, keine Empfehlung, nie 0 €", "Noch nicht rechenbar" in t and "Kalkulation unvollständig" in t)
        sql_schreiben("DELETE FROM rezept_zutaten WHERE product_id=?", ohne_preis)
        st, ort, _ = senden(chef, "/admin/kalkulation/rezept/speichern", {"rezept_id": r1, "name": "Schoko-Eis", "menge": "10", "einheit": "kg", "portionen": "40", "verkaufspreis": "3,50", "mwst": "7", "faktor": "", "menge_auto": ""}, f"/admin/kalkulation/rezept?id={r1}")
        melde("W4g", "von Hand geänderter Verkaufspreis steht in der Änderungshistorie", sql("SELECT COUNT(*) FROM kalk_vk_historie WHERE rezept_id=? AND grund='von Hand geändert'", r1)[0][0] == 1)
        sql_schreiben("UPDATE rezepte SET verkaufspreis=3.0 WHERE id=?", r1)
        st, ort, _ = senden(ck["buchhaltung"], "/admin/kalkulation/rezept/preis", {"rezept_id": r1, "neu_preis": "9,99"}, "/admin/rechnungen")
        melde("W4h", "Rolle ohne Recht: direkter POST auf die Preisübernahme ändert nichts", sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] == 3.0)

        print("\nW5 Inventur: Zählen, Unterbrechung, Prüfung, Abschluss")
        sql_schreiben("UPDATE products SET visible_to=''")
        st, ort, _ = senden(chef, "/admin/inventur/neu", {"titel": "Test-Inventur", "stichtag": "2026-12-12", "standort_schwarzenbek": "1", "standort_buechen": "1", "notiz": ""}, "/admin/inventur")
        iid = sql("SELECT id FROM inventuren WHERE titel='Test-Inventur'")[0][0]
        melde("W5a", "Inventur angelegt, zwei Standorte", sql("SELECT standorte FROM inventuren WHERE id=?", iid)[0][0] == "schwarzenbek,buechen" and sql("SELECT unternehmen_id FROM inventuren WHERE id=?", iid)[0][0] == 1)
        _, t, _ = lt.ruf("/inventur", cookie=sz)
        melde("W5b", "Zählseite: Gebinde-Angabe, Suche, Filter „nur nicht gezählt“, Gruppenwahl, Fortschritt", all(w in t for w in ("Gebinde: 10 l Eimer", "data-inv-suche", "data-inv-nur-offen", "data-inv-gruppenwahl", "data-inv-balken")), re.sub("<[^>]+>", " ", t)[:200])
        melde("W5c", "Zählseite zeigt keine Einkaufspreise", "40,00" not in t and "60,00" not in t and "€" not in re.sub(r'value="[^"]*"', "", t))
        melde("W5d", "Feld für lose Menge nur bei bekanntem Inhalt (Sahne, Zucker, Kakao ja; Waffelbecher nein)", (lambda n: {"Kakao", "Sahne", "Zucker"} <= set(n) and "Waffelbecher" not in n)(re.findall(r'aria-label="Lose Menge ([^"]+?) in', t)), re.findall(r'aria-label="Lose Menge ([^"]+?) in', t))
        z = senden(sz, "/inventur/menge", {"inventur_id": iid, "location_id": "schwarzenbek", "product_id": sahne, "menge": "2", "lose": "5", "von": "Anna"}, "/inventur")
        row = sql("SELECT menge, gebinde_ganz, lose_menge, unternehmen_id FROM inventur_posten WHERE product_id=? AND inventur_id=?", sahne, iid)
        melde("W5e", "2 Eimer + 5 l lose = 2,5 Gebinde, beides gespeichert", row and abs(row[0][0] - 2.5) < 1e-9 and row[0][1] == 2 and row[0][2] == 5 and row[0][3] == 1, row)
        senden(sz, "/inventur/menge", {"inventur_id": iid, "location_id": "schwarzenbek", "product_id": ohne_preis, "menge": "3", "lose": "7", "von": "Anna"}, "/inventur")
        melde("W5f", "lose Menge ohne bekannten Inhalt wird abgelehnt (nichts gespeichert)", not sql("SELECT 1 FROM inventur_posten WHERE product_id=? AND inventur_id=?", ohne_preis, iid))
        senden(sz, "/inventur/menge", {"inventur_id": iid, "location_id": "schwarzenbek", "product_id": ohne_preis, "menge": "3", "von": "Anna"}, "/inventur")
        senden(sz, "/inventur/menge", {"inventur_id": iid, "location_id": "schwarzenbek", "product_id": zucker, "menge": "-4", "von": "Anna"}, "/inventur")
        melde("W5g", "negative Menge wird abgelehnt", not sql("SELECT 1 FROM inventur_posten WHERE product_id=? AND inventur_id=?", zucker, iid))
        _, t, _ = lt.ruf("/inventur", cookie=sz)
        melde("W5h", "unterbrochen und später weitergemacht: Eingaben sind wieder da (2 Eimer, 5 l, 3 Karton)", 'value="2"' in t and 'value="5"' in t and 'value="3"' in t)
        if FOTOS:
            try:
                from playwright.sync_api import sync_playwright
                os.makedirs(FOTOS, exist_ok=True)
                with sync_playwright() as pw:
                    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
                    ctx2 = br.new_context(viewport={"width": 820, "height": 1100})
                    n2, w2 = sz.split("=", 1)
                    ctx2.add_cookies([{"name": n2, "value": w2, "url": lt.BASIS}])
                    s2 = ctx2.new_page()
                    s2.goto(lt.BASIS + "/inventur")
                    s2.screenshot(path=os.path.join(FOTOS, "inventur_tablet.png"), full_page=True)
                    br.close()
            except Exception as fehler:
                melde("W5h2", f"Tablet-Bildschirmfoto: {fehler}", False)
        st, _, _ = senden(sz, "/inventur/menge", {"inventur_id": iid, "location_id": "buechen", "product_id": sahne, "menge": "9", "von": "Anna"}, "/inventur")
        melde("W5i", "Standort Schwarzenbek kann nicht für Büchen zählen", not sql("SELECT 1 FROM inventur_posten WHERE location_id='buechen' AND inventur_id=?", iid))
        # gleichzeitig
        ergebnisse = []

        def zaehle(n):
            c = lt.anmelden("buechen", "StandortPasswortZwei")
            for pid in (sahne, zucker, kakao):
                s_, _, _ = senden(c, "/inventur/menge", {"inventur_id": iid, "location_id": "buechen", "product_id": pid, "menge": str(n), "von": f"T{n}"}, "/inventur")
                ergebnisse.append(s_)
        faeden = [threading.Thread(target=zaehle, args=(n,)) for n in range(1, 5)]
        [f.start() for f in faeden]
        [f.join() for f in faeden]
        n_posten = sql("SELECT COUNT(*) FROM inventur_posten WHERE location_id='buechen' AND inventur_id=?", iid)[0][0]
        melde("W5j", "gleichzeitige Eingaben: je Artikel genau eine Zeile, keine Fehler", n_posten == 3 and all(s_ in (200, 302) for s_ in ergebnisse), (n_posten, set(ergebnisse)))
        _, t, _ = lt.ruf("/admin/inventur", cookie=chef)
        melde("W5k", "Verwaltung sieht die Inventur samt Warenwert", "Test-Inventur" in t and "Warenwert" in t)
        _, t, _ = lt.ruf(f"/admin/inventur/ansicht?id={iid}", cookie=chef)
        melde("W5l", "Inventurdokument: Standort, Datum, Gruppe, Artikel, Menge, Gebinde, EK je Gebinde, Wert, lose Menge", all(w in t for w in ("Schwarzenbek", "12.12.2026", "Sahne", "10 l Eimer", "EK je Gebinde", "Wert", "lose")))
        _, t, _ = lt.ruf(f"/admin/inventur/ansicht?id={iid}", cookie=ck["produktion"])
        melde("W5m", "Rolle ohne Einkaufspreis-Recht: Mengen ja, aber keine Preise und Werte", "Sahne" in t and "EK je Gebinde" not in t and "Warenwert" not in t and "60,00" not in t and "Wert</th>" not in t, re.sub("<[^>]+>", " ", t)[:300])
        _, roh, _ = lt.ruf(f"/admin/inventur/export.csv?id={iid}", cookie=ck["produktion"])
        melde("W5n", "CSV für diese Rolle ohne Preisspalten", "Sahne" in roh and "EK je Gebinde" not in roh and "Bewertungsgrundlage" not in roh and "60,00" not in roh, roh[:200])
        st, ort, _ = senden(ck["produktion"], "/admin/inventur/preise", {"inventur_id": iid, "standort": "schwarzenbek", f"ekp_{sql('SELECT id FROM inventur_posten WHERE product_id=?', sahne)[0][0]}": "1"}, f"/admin/inventur/ansicht?id={iid}")
        melde("W5o", "Preise eintragen ohne Recht wird abgelehnt", (sql("SELECT preis_manuell FROM inventur_posten WHERE product_id=? AND inventur_id=?", sahne, iid)[0][0] or 0) == 0)
        # Abschlussprüfung
        _, t, _ = lt.ruf(f"/admin/inventur/pruefung?id={iid}", cookie=chef)
        melde("W5p", "Prüfung vor dem Abschluss nennt nicht gezählte Artikel, fehlende Preise und nicht fertig gemeldete Standorte",
              all(w in t for w in ("noch nicht fertig gemeldet", "nicht gezählt", "Waffelbecher")) and ("nicht bewerten" in t or "ohne Einkaufspreis" in t) and 'name="bestaetigt"' in t)
        st, ort, _ = senden(chef, "/admin/inventur/status", {"inventur_id": iid, "aktion": "abschliessen"}, f"/admin/inventur/pruefung?id={iid}")
        melde("W5q", "Abschluss ohne Bestätigung der offenen Punkte wird abgewiesen", sql("SELECT status FROM inventuren WHERE id=?", iid)[0][0] == "offen" and "pruefung" in ort, ort)
        senden(sz, "/inventur/fertig", {"inventur_id": iid, "location_id": "schwarzenbek", "von": "Anna"}, "/inventur")
        melde("W5r", "Standort meldet fertig", sql("SELECT COUNT(*) FROM inventur_meldungen WHERE inventur_id=? AND unternehmen_id=1", iid)[0][0] == 1)
        vorher_preis = sql("SELECT einkaufspreis FROM products WHERE id=?", sahne)[0][0]
        _, tp, _ = lt.ruf(f"/admin/inventur/pruefung?id={iid}", cookie=chef)
        bk = re.search(r'name="befund_kennung" value="([0-9a-f]+)"', tp)
        senden(chef, "/admin/inventur/status", {"inventur_id": iid, "aktion": "abschliessen", "bestaetigt": "1", "befund_kennung": "falsch"}, f"/admin/inventur/pruefung?id={iid}")
        melde("W5r2", "Abschluss mit veralteter Prüfkennung wird abgewiesen, Inventur bleibt offen", sql("SELECT status FROM inventuren WHERE id=?", iid)[0][0] == "offen")
        st, ort, _ = senden(chef, "/admin/inventur/status", {"inventur_id": iid, "aktion": "abschliessen", "bestaetigt": "1", "befund_kennung": bk.group(1) if bk else ""}, f"/admin/inventur/pruefung?id={iid}")
        inv = sql("SELECT status, eingefroren_am, summe_wert FROM inventuren WHERE id=?", iid)[0]
        melde("W5s", "Abschluss mit Bestätigung: festgeschrieben, Summe gespeichert", inv[0] == "abgeschlossen" and inv[1] and inv[2] is not None, inv)
        fest = sql("SELECT product_id, menge, einkaufspreis, preis_quelle, wert, inhalt_menge, inhalt_einheit FROM inventur_posten WHERE inventur_id=? ORDER BY id", iid)
        sahne_z = [r for r in sql("SELECT product_id, menge, einkaufspreis, preis_quelle, wert, inhalt_menge, inhalt_einheit FROM inventur_posten WHERE inventur_id=? AND location_id='schwarzenbek' ORDER BY id", iid) if r[0] == sahne]
        melde("W5t", "Sahne: Menge 2,5 × 60,00 € = 150,00 €, Grundlage Sortiment, Inhalt 10 l festgehalten", sahne_z and abs(sahne_z[0][4] - 150.0) < 1e-6 and sahne_z[0][3] == "sortiment" and sahne_z[0][5] == 10, sahne_z)
        melde("W5u", "Artikel ohne Preis: Grundlage „fehlt“, kein Wert (nicht 0 €)", [r for r in fest if r[0] == ohne_preis][0][3:5] == ("fehlt", None), [r for r in fest if r[0] == ohne_preis])
        with dbk.transaktion(con):
            stam.bezugszeile_speichern(con, 1, sahne, "Eisrohstoffe Nord GmbH", zeile_id=sql("SELECT id FROM produkt_haendler WHERE artikelnummer='SA-100'")[0][0], preis=99.0, benutzer="Test", herkunft="manuell", stand="2026-12-13")
        melde("W5v", "spätere Preisänderung verändert die abgeschlossene Inventur nicht", sql("SELECT wert, einkaufspreis FROM inventur_posten WHERE inventur_id=? AND product_id=? AND location_id='schwarzenbek'", iid, sahne)[0] == (150.0, 60.0))
        _, t, _ = lt.ruf(f"/admin/inventur/ansicht?id={iid}", cookie=chef)
        melde("W5w", "Ansicht zeigt weiter 150,00 € und die Bewertungsgrundlage", "150,00 €" in t and "Einkaufspreis Sortiment" in t and "festgeschrieben" in t and "99,00" not in t)
        st, ort, _ = senden(chef, "/admin/inventur/status", {"inventur_id": iid, "aktion": "oeffnen"}, f"/admin/inventur/ansicht?id={iid}")
        melde("W5x", "Wieder öffnen einer festgeschriebenen Inventur ist gesperrt", sql("SELECT status FROM inventuren WHERE id=?", iid)[0][0] == "abgeschlossen" and "error=" in ort, ort)
        st, ort, _ = senden(chef, "/admin/inventur/status", {"inventur_id": iid, "aktion": "loeschen"}, f"/admin/inventur/ansicht?id={iid}")
        melde("W5y", "Löschen einer festgeschriebenen Inventur ist gesperrt", sql("SELECT COUNT(*) FROM inventuren WHERE id=?", iid)[0][0] == 1)
        senden(chef, "/admin/inventur/menge", {"inventur_id": iid, "location_id": "schwarzenbek", "product_id": sahne, "menge": "99", "von": "Chef"}, f"/admin/inventur/zaehlen?id={iid}&standort=schwarzenbek")
        senden(sz, "/inventur/menge", {"inventur_id": iid, "location_id": "schwarzenbek", "product_id": kakao, "menge": "7", "von": "Anna"}, "/inventur")
        melde("W5z", "Menge ändern oder neu zählen nach dem Abschluss ist gesperrt (Verwaltung und Standort)", sql("SELECT menge FROM inventur_posten WHERE inventur_id=? AND product_id=? AND location_id='schwarzenbek'", iid, sahne)[0][0] == 2.5
              and not sql("SELECT 1 FROM inventur_posten WHERE inventur_id=? AND product_id=? AND location_id='schwarzenbek'", iid, kakao), sql("SELECT product_id, location_id, menge FROM inventur_posten WHERE inventur_id=?", iid))
        try:
            sql_schreiben("UPDATE inventur_posten SET menge=1 WHERE inventur_id=?", iid)
            ok = False
        except sqlite3.IntegrityError:
            ok = True
        melde("W5za", "auch ein direkter Schreibversuch in der Datenbank wird abgewiesen (Schreibschutz)", ok)
        _, roh, _ = lt.ruf(f"/admin/inventur/export.csv?id={iid}", cookie=chef)
        melde("W5zb", "Export mit Standort, Gruppe, Artikel, Gebinde, Menge, Preis, Bewertungsgrundlage, Wert, Summen", all(w in roh for w in ("Standort", "Warengruppe", "Sahne", "10 l Eimer", "EK je Gebinde netto", "Bewertungsgrundlage", "150,00", "Summe", "festgeschrieben")), roh[:300])

        print("\nW6 Bestand und Mandanten")
        con2 = sqlite3.connect(DB, timeout=30)
        con2.execute("INSERT INTO inventuren (id, titel, stichtag, standorte, status, notiz, erstellt, abgeschlossen, unternehmen_id) VALUES (900,'Alt-Inventur 2025','2025-12-31','schwarzenbek','abgeschlossen','','2025-12-30','2025-12-31 20:00',1)")
        con2.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, gezaehlt_von, geaendert, unternehmen_id) VALUES (900,'schwarzenbek',?,'Sahne','10 l Eimer','Zutat',4,35.0,'Ben','2025-12-31',1)", (sahne,))
        con2.execute("INSERT INTO inventuren (id, titel, stichtag, standorte, status, notiz, erstellt, abgeschlossen, unternehmen_id) VALUES (901,'Fremde Inventur','2026-12-01','schwarzenbek','offen','','2026-12-01','',2)")
        con2.commit(); con2.close()
        vor = sql("SELECT menge, einkaufspreis, wert FROM inventur_posten WHERE inventur_id=900")
        invm.init(DB)
        melde("W6a", "alte, schon abgeschlossene Inventur bleibt unverändert (Menge, Preis, kein nachträglicher Wert)", sql("SELECT menge, einkaufspreis, wert FROM inventur_posten WHERE inventur_id=900") == vor == [(4.0, 35.0, None)], vor)
        _, t, _ = lt.ruf("/admin/inventur/ansicht?id=900", cookie=chef)
        melde("W6b", "alte Inventur wird mit ihrem alten Preis angezeigt (4 × 35,00 € = 140,00 €)", "140,00 €" in t and "35,00 €" in t, re.sub("<[^>]+>", " ", t)[:200])
        _, t, _ = lt.ruf("/admin/inventur", cookie=chef)
        melde("W6c", "Inventur eines anderen Unternehmens fehlt in der Liste", "Fremde Inventur" not in t and "Alt-Inventur 2025" in t)
        st, t, _ = lt.ruf("/admin/inventur/ansicht?id=901", cookie=chef)
        melde("W6d", "Direktaufruf der fremden Inventur zeigt nichts", st in (302, 303) or "Fremde Inventur" not in t, st)
        senden(chef, "/admin/inventur/status", {"inventur_id": 901, "aktion": "abschliessen", "bestaetigt": "1"}, "/admin/inventur")
        senden(chef, "/admin/inventur/status", {"inventur_id": 901, "aktion": "loeschen"}, "/admin/inventur")
        melde("W6e", "fremde Inventur lässt sich weder abschließen noch löschen", sql("SELECT status FROM inventuren WHERE id=901")[0][0] == "offen")
        st, t, _ = lt.ruf("/admin/inventur/export.csv?id=901", cookie=chef)
        melde("W6f", "Export einer fremden Inventur liefert nichts", st in (302, 303) or "Fremde" not in t)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "uebernehmen", "rechnung": 9999, "position": 9999}, "/admin/rechnungen")
        melde("W6g", "unbekannte Rechnungsposition: saubere Meldung statt Fehler", st in (302, 303) and "error=" in ort)
        for pf in ("/admin/rechnungen", f"/admin/rechnungen/ansicht?id={rid}", "/admin/rechnungen?ansicht=alle", "/admin/kalkulation/rezept?id=neu", "/admin/kalkulation/auswirkungen", f"/admin/kalkulation/rezept?id={r1}", "/admin/rezepte", "/admin/inventur", f"/admin/inventur/ansicht?id={iid}", "/admin"):
            st, t, _ = lt.ruf(pf, cookie=chef)
            melde("W6h", f"lädt ohne Fehler: {pf}", st == 200 and "Traceback" not in t)

        if FOTOS:
            os.makedirs(FOTOS, exist_ok=True)
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
                    ctx = br.new_context(viewport={"width": 1280, "height": 900})
                    name, wert = chef.split("=", 1)
                    ctx.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
                    seite = ctx.new_page()
                    for datei, pf in (("rezeptverwaltung", f"/admin/kalkulation/rezept?id={r1}"), ("kalkulationsuebersicht", "/admin/rezepte"), ("rechnungsanalyse", f"/admin/rechnungen/ansicht?id={rid}"),
                                      ("preisfreigabe", "/admin/kalkulation/auswirkungen"), ("inventur_abschluss", f"/admin/inventur/ansicht?id={iid}"), ("inventur_pruefung", f"/admin/inventur/pruefung?id={iid}")):
                        seite.goto(lt.BASIS + pf)
                        seite.screenshot(path=os.path.join(FOTOS, datei + ".png"), full_page=True)
                    br.close()
            except Exception as fehler:
                melde("W7", f"Bildschirmfotos: {fehler}", False)
        con.close()
    except BaseException:
        import traceback
        traceback.print_exc()
        ERG.append(False)
    finally:
        pr.send_signal(signal.SIGTERM)
        try:
            pr.wait(timeout=30)
        except Exception:
            pr.kill()
        if not all(ERG):
            try:
                print("--- Serverprotokoll (Ende) ---")
                print(pr.stdout.read()[-3500:])
            except Exception:
                pass
    ok = sum(ERG)
    print(f"\n{ok} von {len(ERG)} Prüfungen bestanden.")
    sys.exit(0 if ok == len(ERG) else 1)


if __name__ == "__main__":
    main()
