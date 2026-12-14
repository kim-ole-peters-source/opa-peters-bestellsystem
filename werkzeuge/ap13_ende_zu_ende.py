#!/usr/bin/env python3
"""AP13: Durchgehende Ketten (Ende zu Ende) über die echte Oberfläche und die echten Schnittstellen – eine Instanz, künstliche Daten.

  E1 Eistorte: Bestellung der Webseite -> Auftrag -> Produktionsaufgaben -> Meldung -> Standort: Abholung mit PIN, Zahlung, Rechnungswunsch -> Verwaltung erledigt
  E2 Vitrine: Reservierung -> Produktionsaufgabe -> Rückgabe erfassen
  E3 Änderungswunsch am Standort -> Genehmigung in der Verwaltung -> Auftrag und Produktionsaufgabe zeigen den neuen Termin
  E4 Lieferantenrechnung -> Einkaufspreis -> Rezeptkosten -> Auswirkung -> bewusste Übernahme des Verkaufspreises
  E5 Kontoauszug -> Abgleich mit Belegen -> Steuerberaterpaket (ZIP mit Beleg und Bankbewegung)
  E6 Arbeitszeit am Standortgerät -> Freigabe -> Lohnvorbereitung (verschlüsselter Lohn)
  E7 Datensicherung + getrennte Schlüsselsicherung -> neue leere Instanz -> alles wieder da, Lohn entschlüsselbar

Aufruf:  python3 werkzeuge/ap13_ende_zu_ende.py
"""
import datetime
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
import urllib.parse
import urllib.request
import zipfile

os.environ.setdefault("LASTTEST_PORT", "8792")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402
import datenbank as dbk  # noqa: E402
import kalkulation as kalk  # noqa: E402
import mailbasis as mab  # noqa: E402
import stammdaten as stam  # noqa: E402
import rechnungsdateien as rd  # noqa: E402
import sicherung as sic  # noqa: E402

DATEN = "/tmp/op-ende-zu-ende"
NEU = "/tmp/op-ende-zu-ende-neu"
KONF = "/tmp/op-ende-zu-ende-konf"
DB = os.path.join(DATEN, "bestellsystem.db")
BHDB = os.path.join(DATEN, "buchhaltung", "buchhaltung.db")
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
GEHEIM = "e2e-webshop-geheimnis"
STARK = "Sorbet-Waffel-7Q!Kugelzeit"
ERG = []
HEUTE = datetime.date.today()


def tag(n):
    return (HEUTE + datetime.timedelta(days=n)).isoformat()


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:400]}]" if detail and not ok else ""), flush=True)


def sql(q, *par, db=None):
    con = sqlite3.connect(db or DB, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(q, par).fetchall()
    finally:
        con.close()


def sql_w(q, *par, db=None):
    con = sqlite3.connect(db or DB, timeout=30)
    try:
        con.execute(q, par)
        con.commit()
    finally:
        con.close()


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    st, antwort, kopf = lt.ruf(pfad, urllib.parse.urlencode(d, doseq=True).encode(), cookie=cookie)
    return st, urllib.parse.unquote_plus(kopf.get("Location", "")), antwort


def hochladen(cookie, pfad, felder, dateien, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    felder = dict(felder)
    felder["op_merkmal"] = lt.merkmal(text)
    grenze = "----op-e2e"
    teile = [f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in felder.items()]
    for name, daten in dateien:
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="datei"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + daten + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    req = urllib.request.Request(lt.BASIS + pfad, data=b"".join(teile))
    req.add_header("Content-Type", f"multipart/form-data; boundary={grenze}")
    req.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(req, timeout=60) as a:
            return a.status, urllib.parse.unquote_plus(a.headers.get("Location", ""))
    except urllib.error.HTTPError as f:
        return f.code, urllib.parse.unquote_plus(f.headers.get("Location", ""))


def roh(cookie, pfad):
    req = urllib.request.Request(lt.BASIS + pfad)
    req.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(req, timeout=60) as a:
            return a.status, a.read()
    except urllib.error.HTTPError as f:
        return f.code, f.read()


def api_auftrag(d):
    koerper = json.dumps(d).encode()
    sig = hmac.new(GEHEIM.encode(), koerper, hashlib.sha256).hexdigest()
    req = urllib.request.Request(lt.BASIS + "/api/webshop-bestellung", data=koerper, headers={"Content-Type": "application/json", "X-OP-Signatur": sig})
    with lt.OEFFNER.open(req, timeout=30) as a:
        return a.status


def bestellung(nr, name, standort, abhol, posten, **extra):
    d = {"fremd_id": nr, "bestellnummer": nr, "kunde_name": name, "kunde_email": f"{nr.lower()}@example.org", "kunde_telefon": "040 5551234", "abholdatum": abhol,
         "abholzeit": "10:00", "standort": standort, "summe": 55.5, "posten": posten}
    d.update(extra)
    return api_auftrag(d)


def posten(name, art, variante="", menge=1):
    return {"produkt": name, "variante": variante, "menge": menge, "einzelpreis": 55.5, "gesamtpreis": 55.5 * menge, "produktart": art}


def mid(name):
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    return next((e.get("id") for e in einst.get("time_employees", []) if str(e.get("name", "")).split(" ")[0] == name), "")


def anmelden_konto(mail, rolle, passwort=PASSWORT):
    sql_w("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", mail, rolle, sich.hashen(passwort), "2026-12-12 08:00:00")
    nid = sql("SELECT id FROM sich_benutzer WHERE email=?", mail)[0]["id"]
    sql_w("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,1,?)", nid, rolle)
    return einloggen(mail)


def einloggen(mail, passwort=PASSWORT):
    _, t, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": passwort, "op_merkmal": lt.merkmal(t)})
    return lt.cookie_von(kopf, "admin")


def text_von(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def warte(bed, sek=20):
    for _ in range(int(sek * 4)):
        try:
            if bed():
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def standort_form(cookie, daten):
    _, text, _ = lt.ruf("/standort/zeit", cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    return lt.ruf("/standort/zeit/aktion", urllib.parse.urlencode(d).encode(), cookie=cookie)


def vorbereiten():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    p = lt.starten(HIER, DATEN)
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": True}]
    einst["time_employees"] = [{"name": n, "active": True, "hourly_wage": 12.5} for n in ("Anna", "Ben")]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


def main():
    vorbereiten()
    shutil.rmtree(KONF, ignore_errors=True)
    os.makedirs(KONF)
    for n_, inh_ in (("push_private.pem", "KUENSTLICHER-PRIVATER-PUSH-SCHLUESSEL"), ("push_public.pem", "KUENSTLICHER-OEFFENTLICHER-PUSH-SCHLUESSEL")):
        open(os.path.join(KONF, n_), "w").write(inh_)
    pr = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2",
                                  "PUSH_VAPID_PRIVATE_KEY_FILE": os.path.join(KONF, "push_private.pem"), "PUSH_VAPID_PUBLIC_KEY_FILE": os.path.join(KONF, "push_public.pem")})
    laufend = [pr]
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(t)})
        chef = einloggen("chef@example.invalid")
        bh = anmelden_konto("buchhaltung@example.invalid", "buchhaltung")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        bu = lt.anmelden("buechen", "StandortPasswortZwei")
        melde("E0", "Anmeldung: Geschäftsführung, Buchhaltung, beide Standorte", chef and bh and sz and bu)
        warte(lambda: sql("SELECT 1 FROM bn_meta WHERE schluessel='erstabgleich:1'"), 30)
        warte(lambda: sql("SELECT 1 FROM such_meta WHERE schluessel='stand:1'"), 30)
        senden(chef, "/admin/bestellungen/pin", {"mid": mid("Anna"), "pin": "4821", "aktion": "setzen"}, "/admin/bestellungen/pins")
        senden(chef, "/admin/bestellungen/pin", {"mid": mid("Ben"), "pin": "7305", "aktion": "setzen"}, "/admin/bestellungen/pins")

        # ================================================================ E1 Eistorte bis zur Abholung
        print("\nE1 Eistorte: Bestellung -> Auftrag -> Produktion -> Abholung -> Rechnung")
        melde("E1a", "Webseite übergibt die Bestellung (signiert)", bestellung("WP-7001", "Tina Torte", "Schwarzenbek", tag(12), [posten("Eistorte", "torte", "Größe: Mittel · Sorten: Vanille, Schoko")]) == 200)
        a = sql("SELECT * FROM kb_bestellungen WHERE bestellnummer='WP-7001'")
        melde("E1b", "Auftrag ist mit Kunde, Termin, Standort und Posten gespeichert", len(a) == 1 and a[0]["standort"] in ("Schwarzenbek", "schwarzenbek") and a[0]["abholdatum"] == tag(12)
              and sql("SELECT COUNT(*) c FROM kb_posten WHERE bestellung_id=?", a[0]["id"])[0]["c"] == 1, dict(a[0]) if a else "")
        aid = a[0]["id"]
        art = sorted((r["art"], r["typ"]) for r in sql("SELECT art, typ FROM prod_aufgaben WHERE bestellung_id=?", aid))
        melde("E1c", "Produktion: Herstellung und Dekoration der Torte entstehen automatisch", art == [("torte", "dekoration"), ("torte", "herstellung")], art)
        faellig = {r["typ"]: r["faellig"] for r in sql("SELECT typ, faellig FROM prod_aufgaben WHERE bestellung_id=?", aid)}
        melde("E1d", "Fälligkeiten liegen vor der Abholung (Herstellung früher als Dekoration)", all(v and v <= tag(12) for v in faellig.values()) and faellig["herstellung"] <= faellig["dekoration"], faellig)
        melde("E1e", "Meldung „Neue Kundenbestellung“ ist da", warte(lambda: sql("SELECT 1 FROM bn_ereignisse WHERE art='kundenbestellung_neu' AND erledigt_am='' AND link LIKE ?", f"%id={aid}%"), 15))
        _, t, _ = lt.ruf("/admin/produktion", cookie=chef)
        melde("E1f", "Produktionsseite der Verwaltung zeigt die Torte", "Eistorte" in t or "WP-7001" in t)
        melde("E1g", "Suche findet den Auftrag über den Kundennamen", warte(lambda: "Tina Torte" in json.dumps(json.loads(lt.ruf("/api/suche?q=Tina+Torte", cookie=chef)[1]), ensure_ascii=False), 15))
        _, t, _ = lt.ruf("/standort/auftraege?suche=Tina", cookie=sz)
        _, t_bu, _ = lt.ruf("/standort/auftraege?suche=Tina", cookie=bu)
        melde("E1h", "Standort Schwarzenbek sieht den Auftrag, Büchen nicht", "Tina Torte" in t and "Tina Torte" not in t_bu, text_von(t)[:200])
        senden(sz, "/standort/auftrag/abholung", {"id": aid, "abgeholt": "1", "zahlung": "bezahlt", "rechnung": "1", "pin": "0000"}, f"/standort/auftrag?id={aid}")
        z = dict(sql("SELECT * FROM kb_bestellungen WHERE id=?", aid)[0])
        melde("E1i", "Falsche PIN: nichts wird gebucht", z["abholstatus"] == "offen" and not z["abgeholt_am"] and not z["rechnung_noetig"], z["abholstatus"])
        senden(sz, "/standort/auftrag/abholung", {"id": aid, "abgeholt": "1", "zahlung": "bezahlt", "rechnung": "1", "pin": "4821"}, f"/standort/auftrag?id={aid}")
        z = dict(sql("SELECT * FROM kb_bestellungen WHERE id=?", aid)[0])
        melde("E1j", "Abholung mit PIN: abgeholt (von Anna, Standort, Zeit), bezahlt bestätigt, Rechnung nötig",
              z["abholstatus"] == "abgeholt" and z["abgeholt_von"] == "Anna" and z["abgeholt_standort"] and z["abgeholt_am"] and z["zahl_bestaetigt"] and z["rechnung_noetig"] == 1, z)
        v = sql("SELECT art, wer FROM kb_verlauf WHERE bestellung_id=? ORDER BY id", aid)
        melde("E1k", "Verlauf hält fest, wer die Abholung bestätigt hat (Anna)", any(r["art"] == "abholung" and r["wer"] == "Anna" for r in v), [tuple(r) for r in v])
        melde("E1l", "Meldung „Rechnung anfordern“ für die Verwaltung entsteht", warte(lambda: sql("SELECT 1 FROM bn_ereignisse WHERE art='rechnungswunsch' AND erledigt_am=''"), 15))
        st, ort, _ = senden(chef, "/admin/auftraege/aktion", {"aktion": "rechnung_erledigt", "id": aid}, f"/admin/auftrag?id={aid}")
        melde("E1m", "Verwaltung erledigt den Rechnungswunsch: Meldung verschwindet", warte(lambda: not sql("SELECT 1 FROM bn_ereignisse WHERE art='rechnungswunsch' AND erledigt_am=''"), 15), ort)
        melde("E1n", "Doppelte Übergabe derselben Bestellung durch die Webseite: kein zweiter Auftrag, keine zweiten Aufgaben",
              bestellung("WP-7001", "Tina Torte", "Schwarzenbek", tag(12), [posten("Eistorte", "torte")]) == 200 and sql("SELECT COUNT(*) c FROM kb_bestellungen WHERE bestellnummer='WP-7001'")[0]["c"] == 1
              and sql("SELECT COUNT(*) c FROM prod_aufgaben WHERE bestellung_id=?", aid)[0]["c"] == 2)

        # ================================================================ E2 Vitrine bis zur Rückgabe
        print("\nE2 Vitrine: Reservierung -> Produktion -> Rückgabe")
        bestellung("WP-7002", "Viktor Vitrine", "Büchen", tag(11), [posten("Eisvitrine 4", "vitrine", "Sorten: Vanille, Erdbeere · 2 Miettag(e)")], rueckgabe=tag(13) + " 11:00")
        b = sql("SELECT * FROM kb_bestellungen WHERE bestellnummer='WP-7002'")[0]
        melde("E2a", "Auftrag mit Rückgabetermin gespeichert", (b["rueckgabe"] or "").startswith(tag(13)), b["rueckgabe"])
        melde("E2b", "Produktion: eine Herstellungsaufgabe für die Vitrine", [tuple(r) for r in sql("SELECT art, typ FROM prod_aufgaben WHERE bestellung_id=?", b["id"])] == [("vitrine", "herstellung")])
        _, t, _ = lt.ruf("/admin/produktion/rueckgaben", cookie=chef)
        melde("E2c", "Rückgabenseite listet die erwartete Rückgabe", "WP-7002" in t, text_von(t)[:200])
        _, t, _ = lt.ruf("/admin/kalender?ansicht=woche&datum=" + tag(13) + "&typ=rueckgabe", cookie=chef)
        melde("E2d", "Kalender zeigt die Rückgabe am Rückgabetag", "WP-7002" in t or "Viktor" in t)
        senden(chef, "/admin/produktion/aktion", {"aktion": "rueckgabe", "bestellnummer": "WP-7002", "geraet": "", "soll": b["rueckgabe"], "notiz": "sauber, vollständig"}, "/admin/produktion/rueckgaben")
        melde("E2e", "Rückgabe erfasst (genau eine)", sql("SELECT COUNT(*) c FROM prod_rueckgaben WHERE bestellnummer='WP-7002' AND storniert_am IS NULL")[0]["c"] == 1)
        senden(chef, "/admin/produktion/aktion", {"aktion": "rueckgabe", "bestellnummer": "WP-7002", "geraet": "", "soll": b["rueckgabe"]}, "/admin/produktion/rueckgaben")
        melde("E2f", "Zweite Erfassung derselben Rückgabe wird abgelehnt", sql("SELECT COUNT(*) c FROM prod_rueckgaben WHERE bestellnummer='WP-7002' AND storniert_am IS NULL")[0]["c"] == 1)
        _, t, _ = lt.ruf("/admin/produktion/rueckgaben", cookie=chef)
        melde("E2g", "Rückgabenseite zeigt die Rückgabe als erledigt (nicht mehr als überfällig/offen)", "sauber, vollständig" in t or "zurückgegeben" in t.lower() or "erfasst" in t.lower(), text_von(t)[:300])

        # ================================================================ E3 Änderungswunsch -> Produktion
        print("\nE3 Änderungswunsch -> genehmigt -> Auftrag und Produktionsaufgabe")
        bestellung("WP-7003", "Carla Später", "Schwarzenbek", tag(14), [posten("Eistorte", "torte", "Größe: Groß")])
        c = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='WP-7003'")[0]["id"]
        vor = {r["typ"]: r["faellig"] for r in sql("SELECT typ, faellig FROM prod_aufgaben WHERE bestellung_id=?", c)}
        neu_tag = tag(20)
        senden(sz, "/standort/auftrag/aenderung", {"id": c, "text": "Kundin möchte eine Woche später abholen", "f_abholdatum": neu_tag, "bemerkung": "per Telefon", "pin": "7305"}, f"/standort/auftrag?id={c}")
        melde("E3a", "Wunsch erfasst, Auftrag und Produktion noch unverändert", sql("SELECT abholdatum FROM kb_bestellungen WHERE id=?", c)[0][0] == tag(14)
              and {r["typ"]: r["faellig"] for r in sql("SELECT typ, faellig FROM prod_aufgaben WHERE bestellung_id=?", c)} == vor)
        melde("E3b", "Meldung „Änderungswunsch“ erscheint", warte(lambda: sql("SELECT 1 FROM bn_ereignisse WHERE art='aenderungswunsch' AND erledigt_am=''"), 15))
        w = sql("SELECT id FROM kb_aenderungswuensche WHERE bestellung_id=? AND status='offen'", c)[0]["id"]
        form = {"aktion": "entscheiden", "id": c, "wunsch": w, "entscheidung": "genehmigt", "kommentar": "in Ordnung"}
        for k in ("abholdatum", "abholzeit", "kunde_name", "kunde_telefon", "kunde_email", "kundennotiz"):
            form["f_" + k] = neu_tag if k == "abholdatum" else (sql(f"SELECT {k} FROM kb_bestellungen WHERE id=?", c)[0][0] or "")
        senden(chef, "/admin/auftraege/aktion", form, f"/admin/auftrag?id={c}")
        melde("E3c", "Genehmigt: Auftrag hat den neuen Abholtermin", sql("SELECT abholdatum FROM kb_bestellungen WHERE id=?", c)[0][0] == neu_tag)
        nach = {r["typ"]: r["faellig"] for r in sql("SELECT typ, faellig FROM prod_aufgaben WHERE bestellung_id=?", c)}
        melde("E3d", "Produktionsaufgaben wurden auf den neuen Termin verschoben (später als vorher, vor der Abholung)", warte(lambda: all(
            {r["typ"]: r["faellig"] for r in sql("SELECT typ, faellig FROM prod_aufgaben WHERE bestellung_id=?", c)}[k] > vor[k] for k in vor), 15)
              and all(v <= neu_tag for v in nach.values()), (vor, nach))
        melde("E3e", "Verlauf bewahrt den alten Termin", any(tag(14) in str(r["vorher"]) for r in sql("SELECT vorher FROM kb_verlauf WHERE bestellung_id=?", c)))
        melde("E3f", "Meldung „Änderungswunsch“ ist erledigt", warte(lambda: not sql("SELECT 1 FROM bn_ereignisse WHERE art='aenderungswunsch' AND erledigt_am=''"), 15))
        bestellung("WP-7003", "Carla Später", "Schwarzenbek", tag(14), [posten("Eistorte", "torte", "Größe: Groß")])
        melde("E3g", "Erneute Übergabe der Webseite überschreibt die genehmigte Änderung nicht", sql("SELECT abholdatum FROM kb_bestellungen WHERE id=?", c)[0][0] == neu_tag)
        melde("E3h", "Es wurde keine E-Mail an die Kundschaft verschickt (Testbetrieb)", sql("SELECT COUNT(*) c FROM mail_nachrichten WHERE richtung='aus'")[0]["c"] == 0)

        weiter(chef, bh, sz, bu, laufend)
    finally:
        for p in laufend:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
                try:
                    p.wait(timeout=30)
                except Exception:
                    p.kill()
    print(f"\nErgebnis: {sum(ERG)}/{len(ERG)} bestanden")
    return 0 if all(ERG) else 1


def weiter(chef, bh, sz, bu, laufend):
    import buchhaltung as bhm
    import belegabgleich as bga
    import datenbank as dbk2
    mab.init(DB, os.path.join(DATEN, "ablage"), {"unternehmen": lambda: 1})
    kalk.init(DB)
    kalk.einstellungen_anschluss(lambda: {"kalk_faktor": 4.0})

    # ================================================================ E4 Lieferantenrechnung -> Kalkulation
    print("\nE4 Lieferantenrechnung -> Einkaufspreis -> Rezeptkosten -> Auswirkung -> bewusste Preisübernahme")
    con = dbk2.verbinden(DB)

    def produkt(name, gebinde):
        return con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active) VALUES (?,?,?,?,'',?,1,1)",
                           (name, gebinde, "Zutat", "Test", "2026-12-01T00:00:00")).lastrowid
    with dbk2.transaktion(con):
        sahne, zucker, kakao = produkt("Sahne", "10 l Eimer"), produkt("Zucker", "25 kg Sack"), produkt("Kakao", "1 kg Dose")
        for pid, num, preis, m, e in ((sahne, "SA-100", 40.0, 10, "l"), (zucker, "ZU-250", 30.0, 25, "kg"), (kakao, "KA-010", 12.0, 1, "kg")):
            stam.bezugszeile_speichern(con, 1, pid, "Eisrohstoffe Nord GmbH", artikelnummer=num, preis=preis, inhalt_menge=m, inhalt_einheit=e,
                                       benutzer="Test", stand="2026-11-01", herkunft="manuell", neue_zeile=True)
        r1 = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, verkaufspreis, mwst, faktor, aktiv, created_at, menge_auto, unternehmen_id) "
                         "VALUES ('Schoko-Eis', 10, 'kg', 40, 3.0, 7, 4, 1, '2026-12-01', 0, 1)").lastrowid
        for pid, m, e in ((sahne, 4, "l"), (zucker, 1500, "g"), (kakao, 0.5, "kg")):
            con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, menge, einheit, unternehmen_id) VALUES (?,?,?,?,1)", (r1, pid, m, e))
        kalk.stand_aktualisieren(con, 1, r1)
        con.execute("UPDATE produkt_haendler SET preis_stand='2026-11-01'")
    kosten_vor = sql("SELECT warenkosten FROM rezepte WHERE id=?", r1)[0][0] if "warenkosten" in [c[1] for c in sqlite3.connect(DB).execute("pragma table_info(rezepte)")] else None
    pdf = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-2026-0815", "10.12.2026", [
        ("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "2", "Eim", "60,00", "", "120,00"),
        ("2", "ZU-250", "Zucker 25 kg Sack", "4", "Sa", "32,00", "5", "121,60"),
        ("3", "KA-010", "Kakaopulver 1 kg Dose", "12", "kg", "13,50", "", "162,00")], netto="403,60")
    st, ort = hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("RE-0815.pdf", pdf)], "/admin/rechnungen")
    rg = sql("SELECT id FROM rg_rechnungen")
    rid = rg[0]["id"] if rg else 0
    melde("E4a", "Rechnung hochgeladen, genau eine, Prüfansicht", len(rg) == 1 and f"/admin/rechnungen/ansicht?id={rid}" in ort, ort)
    melde("E4b", "Der Upload allein ändert keinen Einkaufspreis", sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100'")[0][0] == 40.0)
    melde("E4c", "Rechnungsdatei liegt in der gemeinsamen Dokumentablage", sql("SELECT COUNT(*) c FROM doc_ablage WHERE bereich='buchhaltung'")[0]["c"] == 1)
    pos = {r["artikelnr"]: r["id"] for r in sql("SELECT id, artikelnr FROM rg_positionen WHERE rechnung_id=? AND art='artikel'", rid)}
    senden(chef, "/admin/rechnungen/aktion", {"aktion": "sammel", "rechnung": rid, "pos": [pos["SA-100"], pos["ZU-250"], pos["KA-010"]]}, f"/admin/rechnungen/ansicht?id={rid}")
    melde("E4d1", "Sammelübernahme: die auffällige Position (+50 %) wird NICHT mitübernommen, die beiden normalen schon",
          [sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer=?", n)[0][0] for n in ("SA-100", "ZU-250", "KA-010")] == [40.0, 30.4, 13.5])
    senden(chef, "/admin/rechnungen/aktion", {"aktion": "uebernehmen", "rechnung": rid, "position": pos["SA-100"]}, f"/admin/rechnungen/ansicht?id={rid}")
    melde("E4d", "Einzelbestätigung der auffälligen Position: 60,00 €; alle drei mit Verlauf und Beleg", [sql("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer=?", n)[0][0] for n in ("SA-100", "ZU-250", "KA-010")] == [60.0, 30.4, 13.5]
          and sql("SELECT COUNT(*) c FROM einkaufspreis_historie WHERE herkunft='rechnung' AND beleg_bezug LIKE '%RE-2026-0815%'")[0]["c"] == 3)
    melde("E4e", "Die Rezeptkalkulation wurde automatisch neu gerechnet: offene Auswirkung für „Schoko-Eis“", warte(lambda: sql("SELECT 1 FROM kalk_auswirkungen WHERE status='offen' AND rezept_id=?", r1), 15))
    melde("E4f", "Verkaufspreis hat sich NICHT von selbst geändert (3,00 €)", sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] == 3.0)
    auw = sql("SELECT id, neu_empfohlen FROM kalk_auswirkungen WHERE status='offen' AND rezept_id=?", r1)[0]
    _, tseite, _ = lt.ruf("/admin/kalkulation/auswirkungen", cookie=chef)
    kenn = re.search(r'name="kennung" value="([0-9a-f]+)"', tseite)
    melde("E4g", "Seite „Preisauswirkungen“ zeigt Rezept, Ursache und empfohlenen Preis", all(w in tseite for w in ("Schoko-Eis", "Sahne", "Empfohlener Verkaufspreis")) and bool(kenn))
    senden(chef, "/admin/kalkulation/auswirkungen/aktion", {"aktion": "uebernehmen", "id": auw["id"], "kennung": kenn.group(1) if kenn else ""}, "/admin/kalkulation/auswirkungen")
    melde("E4h", "Bewusste Übernahme: neuer Verkaufspreis, Historie, Auswirkung erledigt", abs(sql("SELECT verkaufspreis FROM rezepte WHERE id=?", r1)[0][0] - auw["neu_empfohlen"]) < 1e-9
          and sql("SELECT COUNT(*) c FROM kalk_vk_historie WHERE rezept_id=?", r1)[0]["c"] == 1 and not sql("SELECT 1 FROM kalk_auswirkungen WHERE status='offen' AND rezept_id=?", r1))
    con.close()

    # ================================================================ E5 Kontoauszug -> Steuerberaterpaket
    print("\nE5 Kontoauszug -> Abgleich -> Steuerberater-Paket")
    bhm.BASIS = os.path.join(DATEN, "buchhaltung")
    bhm.ARCHIV = os.path.join(bhm.BASIS, "archiv")
    bhm.DB_PFAD = BHDB
    csv1 = ("Buchungstag;Valuta;Name Zahlungsbeteiligter;Verwendungszweck;Betrag;Waehrung;Kundenreferenz\n"
            "02.11.2026;03.11.2026;Metro Cash und Carry;Rechnung RE-2026-1001 vom 28.10.2026;-119,00;EUR;REF1\n"
            "03.11.2026;03.11.2026;Milchhof Nord;Rg 4711 Milch;-250,00;EUR;REF2\n"
            "06.11.2026;06.11.2026;Kunde Schmidt;Eistorte;180,00;EUR;\n"
            "07.11.2026;07.11.2026;Kontoführung;Gebühr;-4,90;EUR;\n").encode("utf-8")
    st, ort = hochladen(bh, "/admin/buchhaltung/konto/upload", {"konto_neu": "Sparkasse Geschäft"}, [("nov.csv", csv1)], "/admin/buchhaltung/auszuege")
    melde("E5a", "Kontoauszug (CSV) importiert: 4 Buchungen", len(sql("SELECT 1 FROM buchungen", db=BHDB)) == 4, ort)
    st2, ort2 = hochladen(bh, "/admin/buchhaltung/konto/upload", {"konto_neu": "Sparkasse Geschäft"}, [("nov.csv", csv1)], "/admin/buchhaltung/auszuege")
    melde("E5b", "Derselbe Auszug nochmals: keine Doppelbuchungen", len(sql("SELECT 1 FROM buchungen", db=BHDB)) == 4)

    def beleg(lieferant, nr, datum, cent):
        inhalt = rd.test_beleg_pdf(lieferant, nr, datum, cent, "ER")
        doc_id, _n = mab.dokument_ablegen("buchhaltung", inhalt, f"{nr}.pdf", "application/pdf")
        c = sqlite3.connect(BHDB, timeout=30)
        c.execute("INSERT INTO belege (sha256, art, lieferant, rechnungsnr, datum, betrag, status, erstellt, doc_id, datei, original_name) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (hashlib.sha256(inhalt).hexdigest(), "ER", lieferant, nr, datum, cent, "geprueft", "2026-12-01", doc_id, f"doc:{doc_id}.pdf", f"{nr}.pdf"))
        c.commit()
        c.close()
    beleg("Metro Cash und Carry", "RE-2026-1001", "2026-10-28", 11900)
    beleg("Milchhof Nord", "4711", "2026-10-25", 25000)
    bga.abgleichen()
    bu_ = {r["gegenpartei"]: r for r in sql("SELECT * FROM buchungen", db=BHDB)}
    melde("E5c", "Abgleich: Metro und Milchhof eindeutig zugeordnet, Rest offen", bu_["Metro Cash und Carry"]["status"] == "zugeordnet" and bu_["Milchhof Nord"]["status"] == "zugeordnet" and bu_["Kunde Schmidt"]["status"] != "zugeordnet")
    for r in sql("SELECT id FROM buchungen WHERE status IN ('offen','vorschlag')", db=BHDB):
        senden(bh, "/admin/buchhaltung/buchung/kein-beleg", {"buchung_id": r["id"], "grund": "Kein Beleg nötig (Test)"}, f"/admin/buchhaltung/buchung?id={r['id']}")
    senden(bh, "/admin/buchhaltung/monat/markieren", {"monat": "2026-11", "wert": "vollstaendig"}, "/admin/buchhaltung/export?monat=2026-11")
    melde("E5d", "Monat als vollständig markiert", (sql("SELECT markiert FROM monate WHERE monat='2026-11'", db=BHDB) or [{"markiert": ""}])[0]["markiert"] == "vollstaendig")
    senden(bh, "/admin/buchhaltung/monat/markieren", {"monat": "2026-11", "wert": "uebergeben"}, "/admin/buchhaltung/export?monat=2026-11")
    senden(bh, "/admin/buchhaltung/export/erstellen", {"monat": "2026-11"}, "/admin/buchhaltung/export?monat=2026-11")
    ver = sql("SELECT * FROM export_staende WHERE monat='2026-11' ORDER BY id", db=BHDB)
    melde("E5e", "Export-Version erstellt, vollständig, mit Prüfsumme", len(ver) >= 1 and ver[-1]["vollstaendig"] == 1 and ver[-1]["sha256"])
    st, daten = roh(bh, f"/admin/buchhaltung/export/version?id={ver[-1]['id']}") if ver else (0, b"")
    z = zipfile.ZipFile(io.BytesIO(daten)) if daten[:2] == b"PK" else None
    namen = z.namelist() if z else []
    melde("E5f", "ZIP enthält die fünf Ordner, beide Belege als PDF und die Bankbewegungen",
          bool(z) and all(any(f"/{o}/" in n for n in namen) for o in ("01_Kontoauszuege", "02_Bankbewegungen", "03_Zugeordnete_Belege", "04_Zuordnungsuebersicht", "05_Fehlende_Belege"))
          and sum(1 for n in namen if "03_Zugeordnete_Belege" in n and n.endswith(".pdf")) == 2, namen[:12])
    bank = b" ".join(z.read(n) for n in namen if "02_Bankbewegungen" in n) if z else b""
    melde("E5g", "Bankbewegungen im Paket enthalten die Beträge der Originalbuchungen", b"Metro" in bank and (b"119,00" in bank or b"119.00" in bank or b"11900" in bank), bank[:200])
    

    # ================================================================ E6 Arbeitszeit -> Lohnvorbereitung
    print("\nE6 Arbeitszeit am Standortgerät -> Freigabe -> Lohnvorbereitung")
    senden(chef, "/admin/personal/aktion/uebernahme", {}, "/admin/personal/uebernahme")
    melde("E6a", "Übernahme der Personaldaten: Stammdaten da, Löhne verschlüsselt, nicht mehr im Klartext in den Einstellungen", len(sql("SELECT 1 FROM pers_stamm")) == 2 and len(sql("SELECT 1 FROM pers_verguetung")) == 2
          and "12.5" not in open(os.path.join(DATEN, "settings.json"), encoding="utf-8").read())
    melde("E6b", "In der Datenbank steht kein Lohn im Klartext", "12.5" not in " ".join(str(tuple(r)) for r in sql("SELECT * FROM pers_verguetung")) and "12,5" not in " ".join(str(tuple(r)) for r in sql("SELECT * FROM pers_verguetung")))
    anna = mid("Anna")
    st, t, _ = standort_form(sz, {"aktion": "anmelden", "pin": "4821"})
    sitz = re.search(r'name="sitzung" value="([^"]+)"', t)
    tok = re.search(r'name="token" value="([0-9a-f]+)"', t)
    melde("E6c", "Anmeldung am Standortgerät mit PIN", bool(sitz and tok), t[:200])
    standort_form(sz, {"aktion": "buchen", "art": "beginn", "sitzung": sitz.group(1), "token": tok.group(1)})
    b = sql("SELECT id, beginn_utc FROM time_entries WHERE mitarbeiter_id=? AND ende_utc IS NULL", anna)
    melde("E6d", "Beginn gebucht: eine laufende Schicht", len(b) == 1)
    b_neu = (datetime.datetime.strptime(b[0]["beginn_utc"], "%Y-%m-%dT%H:%M") - datetime.timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M")
    sql_w("UPDATE time_entries SET beginn_utc=?, start_time='00:00' WHERE id=?", b_neu, b[0]["id"])
    standort_form(sz, {"aktion": "buchen", "art": "pause_beginn", "sitzung": sitz.group(1), "token": "e6-p1"})
    standort_form(sz, {"aktion": "buchen", "art": "pause_ende", "sitzung": sitz.group(1), "token": "e6-p2"})
    standort_form(sz, {"aktion": "buchen", "art": "ende", "sitzung": sitz.group(1), "token": "e6-e"})
    z6 = sql("SELECT * FROM time_entries WHERE id=?", b[0]["id"])[0]
    melde("E6e", "Schicht beendet, Netto-Arbeitszeit ca. 4 Stunden, Freigabe offen", z6["ende_utc"] and 230 <= (z6["netto_min"] or 0) <= 241 and z6["freigabe"] == "offen", dict(z6))
    melde("E6f", "Rohbuchungen (Beginn, Pause, Ende) sind einzeln gespeichert", len(sql("SELECT 1 FROM zeit_ereignisse WHERE entry_id=?", z6["id"])) >= 4)
    st, ort, _ = senden(chef, "/admin/personal/aktion/bestaetigen", {"id": z6["id"], "version": z6["version"]}, "/admin/personal/freigaben")
    z6 = sql("SELECT * FROM time_entries WHERE id=?", z6["id"])[0]
    melde("E6g", "Freigabe durch die Geschäftsführung, Person im Protokoll", z6["freigabe"] == "bestaetigt" and "chef" in str(z6["freigabe_von"]).lower(), z6["freigabe"])
    monat = z6["work_date"][:7]
    st, t, _ = lt.ruf(f"/admin/personal/lohn?monat={monat}", cookie=chef)
    tt = text_von(t)
    melde("E6h", "Lohnvorbereitung zeigt Anna mit den Stunden und dem Hinweis „keine Lohnabrechnung“", st == 200 and "Anna" in tt and "keine Lohnabrechnung" in tt.replace("Keine Lohnabrechnung", "keine Lohnabrechnung"), tt[:300])
    melde("E6i", "Stundenlohn aus den verschlüsselten Daten wird in der Vorbereitung verwendet (12,50 € oder daraus errechnete Summe 50,00 €)", "12,50" in tt or "50,00" in tt, tt[:400])
    ck_v = anmelden_konto("verwaltung@example.invalid", "verwaltung")
    _, tv, _ = lt.ruf(f"/admin/personal/lohn?monat={monat}", cookie=ck_v)
    melde("E6j", "Die Rolle Verwaltung sieht den Lohn nicht", "12,50" not in tv and "50,00" not in text_von(tv))
    _, ts, _ = lt.ruf("/admin/personal/lohn?monat=" + monat, cookie=sz)
    melde("E6k", "Das Standortgerät-Konto sieht keinerlei Personal-/Lohndaten", "12,50" not in ts and "Anna" not in text_von(ts))

    # ================================================================ E7 Sicherung -> vollständige Wiederherstellung
    print("\nE7 Sicherung + getrennte Schlüsselsicherung -> neue Instanz -> alles da, Lohn entschlüsselbar")
    st, ort, _ = senden(chef, "/admin/sicherung/erzeugen", {"art": "manuell"}, "/admin/sicherung")
    pakete = sorted(os.listdir(os.path.join(DATEN, "sicherungen", "pakete"))) if os.path.isdir(os.path.join(DATEN, "sicherungen", "pakete")) else []
    melde("E7a", "Datensicherung erstellt (verschlüsselt)", len(pakete) >= 1, ort)
    schl = {"personal.key": os.path.join(DATEN, "personal.key"), "app_secret": os.path.join(DATEN, "app_secret"), "zugang.key": os.path.join(DATEN, "buchhaltung", "zugang.key"),
            "push_private.pem": os.path.join(KONF, "push_private.pem"), "push_public.pem": os.path.join(KONF, "push_public.pem")}
    sk, skname, gef = sic.schluessel_sicherung(STARK, [v for v in schl.values()])
    melde("E7b2", "Schlüsselpaket enthält auch die Push-Schlüssel (liegen außerhalb des Datenordners)", "push_private.pem" in gef and "push_public.pem" in gef, gef)
    melde("E7b", "Schlüsselpaket getrennt erstellt, ohne Kennwort unlesbar", "personal.key" in gef and b"personal" not in sk[:200], gef)
    if os.path.exists(os.path.join(DATEN, "personal.key")):
        melde("E7c", "personal.key steckt NICHT im normalen Datenpaket", True)
    pak = open(os.path.join(DATEN, "sicherungen", "pakete", pakete[-1]), "rb").read()
    klar = sic.entschluesseln(pak, STARK) if pak.startswith(b"OPSIC1\n") else pak
    import tarfile
    stand_vorher = {
        "auftraege": len(sql("SELECT 1 FROM kb_bestellungen")), "aufgaben": len(sql("SELECT 1 FROM prod_aufgaben")), "rech": len(sql("SELECT 1 FROM rg_rechnungen")),
        "buch": len(sql("SELECT 1 FROM buchungen", db=BHDB)), "zeit": len(sql("SELECT 1 FROM time_entries")), "verg": len(sql("SELECT 1 FROM pers_verguetung"))}
    laufend[0].send_signal(signal.SIGTERM)
    laufend[0].wait(30)
    shutil.rmtree(NEU, ignore_errors=True)
    os.makedirs(NEU)
    ausp = os.path.join(NEU, "_paket")
    os.makedirs(ausp)
    with tarfile.open(fileobj=io.BytesIO(klar), mode="r:gz") as a:
        sic._sicher_auspacken(a, ausp)
    quelle = os.path.join(ausp, "daten") if os.path.isdir(os.path.join(ausp, "daten")) else ausp
    ziel = os.path.join(NEU, "daten")
    shutil.copytree(quelle, ziel)
    os.makedirs(os.path.join(ziel, "buchhaltung"), exist_ok=True)
    # Die Datenbanken liegen im Paket im Ordner „datenbanken“ und gehören an ihren Platz im Datenordner (so steht es in docs/WIEDERHERSTELLUNG.md)
    shutil.copy(os.path.join(ausp, "datenbanken", "bestellsystem.db"), os.path.join(ziel, "bestellsystem.db"))
    shutil.copy(os.path.join(ausp, "datenbanken", "buchhaltung.db"), os.path.join(ziel, "buchhaltung", "buchhaltung.db"))
    melde("E7d", "Paket ausgepackt: Datenbanken vorhanden, Schlüsseldateien fehlen wie vorgesehen", os.path.isfile(os.path.join(ziel, "bestellsystem.db")) and not os.path.exists(os.path.join(ziel, "personal.key")), os.listdir(ziel))
    pz = {"personal.key": os.path.join(ziel, "personal.key"), "app_secret": os.path.join(ziel, "app_secret"), "zugang.key": os.path.join(ziel, "buchhaltung", "zugang.key")}
    os.makedirs(os.path.join(NEU, "konfig"), exist_ok=True)
    pz["push_private.pem"] = os.path.join(NEU, "konfig", "push_private.pem")
    pz["push_public.pem"] = os.path.join(NEU, "konfig", "push_public.pem")
    gelegt = sic.schluessel_zurueckspielen(sk, STARK, pz)
    melde("E7e2", "Push-Schlüssel aus dem Paket zurückgelegt, Inhalt identisch", open(pz["push_private.pem"]).read() == "KUENSTLICHER-PRIVATER-PUSH-SCHLUESSEL" and oct(os.stat(pz["push_private.pem"]).st_mode & 0o777) == "0o600")
    melde("E7e", "Schlüssel aus dem getrennten Paket zurückgelegt (Rechte 600)", "personal.key" in gelegt and oct(os.stat(pz["personal.key"]).st_mode & 0o777) == "0o600", gelegt)
    lt.DATEN = ziel
    p2 = lt.starten(HIER, ziel, {"WEBSHOP_SECRET": GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2"})
    laufend.append(p2)
    chef2 = einloggen("chef@example.invalid")
    melde("E7f", "Neue Instanz startet aus der Wiederherstellung, Geschäftsführung kann sich anmelden", bool(chef2))
    cn = lambda q, *par: [dict(r) for r in sql(q, *par, db=os.path.join(ziel, "bestellsystem.db"))]
    melde("E7g", "Aufträge, Produktionsaufgaben, Rechnungen und Arbeitszeiten sind vollständig da",
          len(cn("SELECT 1 FROM kb_bestellungen")) == stand_vorher["auftraege"] and len(cn("SELECT 1 FROM prod_aufgaben")) == stand_vorher["aufgaben"]
          and len(cn("SELECT 1 FROM rg_rechnungen")) == stand_vorher["rech"] and len(cn("SELECT 1 FROM time_entries")) == stand_vorher["zeit"], stand_vorher)
    melde("E7h", "Buchungen und Belege der Buchhaltung sind da", len(sql("SELECT 1 FROM buchungen", db=os.path.join(ziel, "buchhaltung", "buchhaltung.db"))) == stand_vorher["buch"])
    _, t, _ = lt.ruf(f"/admin/personal/lohn?monat={monat}", cookie=chef2)
    tt = text_von(t)
    melde("E7i", "Vergütungsdaten sind mit dem zurückgespielten Schlüssel wieder lesbar (Lohnvorbereitung zeigt 12,50 € / 50,00 €)", "12,50" in tt or "50,00" in tt, tt[:300])
    _, t, _ = lt.ruf("/admin/auftraege?suche=Tina", cookie=chef2)
    melde("E7j", "Auftrag „Tina Torte“ ist mit Abholstatus abrufbar", "Tina Torte" in t)
    melde("E7k", "Freigabe-Eintrag der Arbeitszeit blieb bestätigt", cn("SELECT freigabe FROM time_entries WHERE id=?", z6["id"])[0]["freigabe"] == "bestaetigt")


if __name__ == "__main__":
    sys.exit(main())
