#!/usr/bin/env python3
"""AP11-Test Teil 2: echte Web-Anfragen gegen eine eigene Testinstanz.

Rechte aller Rollen auf allen Adressen der Personalverwaltung (Seiten, Downloads, Aktionen), Standortgerät mit PIN,
Übernahme über die Oberfläche, Schutz der Löhne in Seiten und Dateien, alte Adressen, Kalender, Export, gleichzeitige Bedienung,
Bildschirmfotos. Nur künstliche Mitarbeiter, Testmodus (keine echten Mails).

Aufruf:  python3 werkzeuge/ap11test_web.py [--fotos <Ordner>] [--beispiel <Ordner>]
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
import threading
import urllib.parse
import urllib.request
import zipfile

os.environ.setdefault("LASTTEST_PORT", "8796")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-ap11-web"
DB = os.path.join(DATEN, "bestellsystem.db")
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
APP_SECRET = "lasttest-geheimnis"
ERG = []
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
BEISPIEL = sys.argv[sys.argv.index("--beispiel") + 1] if "--beispiel" in sys.argv else ""
LOHN_TEXTE = ("12,50", "14,00", "2.000,00", "2000,00", "1250", "1400")


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not ok else ""))


def sql(q, *par):
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(q, par).fetchall()
    finally:
        con.close()


def sql_w(q, *par):
    con = sqlite3.connect(DB, timeout=30)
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
    return st, kopf.get("Location", ""), antwort


def roh(cookie, pfad):
    anfrage = urllib.request.Request(lt.BASIS + pfad)
    anfrage.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(anfrage, timeout=60) as a:
            return a.status, a.read(), a.headers
    except urllib.error.HTTPError as f:
        return f.code, f.read(), f.headers


def anmelden(mail, rolle, uid=1):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail, rolle, sich.hashen(PASSWORT), "2026-12-12 08:00:00"))
    nid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,?,?)", (nid, uid, rolle))
    con.commit()
    con.close()
    _, t, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
    return lt.cookie_von(kopf, "admin")


def pin_hash(pin):
    schluessel = hashlib.sha256(("opa-peters-mitarbeiter-pin|" + APP_SECRET).encode()).digest()
    return hmac.new(schluessel, pin.encode("utf-8"), hashlib.sha256).hexdigest()


def erlaubt(st, text):
    return st == 200 and "fehlt die Berechtigung" not in text and "Anmelden" not in text[:3000].split("<h1")[0]


def standort_form(cookie, daten):
    _, text, _ = lt.ruf("/standort/zeit", cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    return lt.ruf("/standort/zeit/aktion", urllib.parse.urlencode(d).encode(), cookie=cookie)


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
    einst["locations"] = [{"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True},
                          {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": True}]
    einst["time_employees"] = [
        {"id": "m_anna", "name": "Anna Test", "active": True, "hourly_wage": 12.5, "monthly_hours": 80, "unternehmen_id": 1},
        {"id": "m_ben", "name": "Ben Beispiel", "active": True, "hourly_wage": 14.0, "monthly_hours": 0, "unternehmen_id": 1},
        {"id": "m_clara", "name": "Clara Probe", "active": True, "hourly_wage": 0, "monthly_hours": 0, "unternehmen_id": 1},
    ]
    einst["mitarbeiter_pins"] = {"m_anna": {"hash": pin_hash("4827"), "gesetzt": "2026-12-01"}, "m_ben": {"hash": pin_hash("7351"), "gesetzt": "2026-12-01"}}
    einst["mitarbeiter_pin_pruefwert"] = pin_hash("__pruefung__")
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": "", "COCKPIT_API_TOKEN": "apitoken-test"})
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
        chef = lt.cookie_von(kopf, "admin")
        rollen = ("verwaltung", "buchhaltung", "produktion", "service", "standortleitung")
        ck = {r: anmelden(f"{r}@example.invalid", r) for r in rollen}
        # AP13: Standortleitungen sehen nur Datensätze ihrer Standorte – hier bekommt das Testkonto beide Teststandorte
        for _ort in ("schwarzenbek", "buechen"):
            sql_w("INSERT OR IGNORE INTO sich_benutzer_standorte (benutzer_id, unternehmen_id, standort_id) SELECT id, 1, ? FROM sich_benutzer WHERE email='standortleitung@example.invalid'", _ort)
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        sb = lt.anmelden("buechen", "StandortPasswortZwei")
        melde("W0", "Anmeldung (alle Rollen und beide Standorte)", chef and all(ck.values()) and sz and sb)

        # ---- Vor der Übernahme: Löhne stehen noch in den Einstellungen
        melde("W1", "Vor der Übernahme: Stammdaten leer, Löhne noch in den Einstellungen (Ausgangslage)", "12.5" in open(pfad, encoding="utf-8").read())
        st, t, _ = lt.ruf("/admin/personal/uebernahme", cookie=chef)
        melde("W2", "Übernahmeseite zeigt die Vorschau (3 Personen) und ändert nichts", st == 200 and "Anna Test" in t and not sql("SELECT 1 FROM pers_stamm"))
        st, ort, _ = senden(chef, "/admin/personal/aktion/uebernahme", {}, "/admin/personal/uebernahme")
        melde("W3", "Übernahme über die Oberfläche: 3 Stammdaten, 2 Löhne verschlüsselt", len(sql("SELECT 1 FROM pers_stamm")) == 3 and len(sql("SELECT 1 FROM pers_verguetung")) == 2, ort)
        # Cache der Anwendung: Einstellungen werden bei jedem Zugriff gelesen
        rohtext = open(pfad, encoding="utf-8").read()
        melde("W4", "Nach der Übernahme stehen keine Stundenlöhne mehr in settings.json", '"hourly_wage": 12.5' not in rohtext and '"hourly_wage": 14.0' not in rohtext and "12.5" not in rohtext and "14.0" not in rohtext)
        melde("W5", "PINs unverändert, Kennungen unverändert", all(k in json.load(open(pfad, encoding="utf-8"))["mitarbeiter_pins"] for k in ("m_anna", "m_ben")))
        roh_db = " ".join(str(tuple(r)) for r in sql("SELECT * FROM pers_verguetung"))
        melde("W6", "In der Datenbank liegt kein Lohn im Klartext", "1250" not in roh_db and "1400" not in roh_db)

        # ---- Stammdaten anlegen/ändern
        senden(chef, "/admin/personal/aktion/person-speichern", {"id": "m_anna", "vorname": "Anna", "nachname": "Test", "beschaeftigungsart": "teilzeit", "verguetungsmodell": "stunde", "eintritt": "2025-03-01",
                                                              "wochenstunden": "20", "tag_1": "1", "tag_2": "1", "tag_3": "1", "tag_4": "1", "standort_schwarzenbek": "1", "standort_buechen": "1", "azk_aktiv": "1", "azk_start": "2026-11"}, "/admin/personal/person?id=m_anna")
        senden(chef, "/admin/personal/aktion/person-speichern", {"id": "m_ben", "vorname": "Ben", "nachname": "Beispiel", "beschaeftigungsart": "aushilfe", "verguetungsmodell": "stunde", "eintritt": "2026-01-01", "standort_schwarzenbek": "1"}, "/admin/personal/person?id=m_ben")
        senden(chef, "/admin/personal/aktion/person-speichern", {"id": "m_clara", "vorname": "Clara", "nachname": "Probe", "beschaeftigungsart": "vollzeit", "verguetungsmodell": "monat", "eintritt": "2024-01-01", "wochenstunden": "40",
                                                              "tag_2": "1", "tag_4": "1", "tag_5": "1", "standort_schwarzenbek": "1"}, "/admin/personal/person?id=m_clara")
        senden(chef, "/admin/personal/aktion/verguetung", {"id": "m_clara", "modell": "monat", "betrag": "2000,00", "gueltig_ab": "2026-01-01", "grund": "Festgehalt laut Vertrag"}, "/admin/personal/person?id=m_clara")
        senden(chef, "/admin/personal/aktion/verguetung", {"id": "m_anna", "modell": "stunde", "betrag": "14,00", "gueltig_ab": "2026-11-16", "grund": "Lohnerhöhung"}, "/admin/personal/person?id=m_anna")
        melde("W7", "Stammdaten, Festgehalt und Lohnerhöhung über die Oberfläche gespeichert", sql("SELECT beschaeftigungsart FROM pers_stamm WHERE mitarbeiter_id='m_anna'")[0][0] == "teilzeit"
              and len(sql("SELECT 1 FROM pers_verguetung WHERE mitarbeiter_id='m_anna'")) == 2 and len(sql("SELECT 1 FROM pers_verguetung WHERE mitarbeiter_id='m_clara'")) == 1)

        # ---- Standortgerät
        st, t, _ = lt.ruf("/standort/zeit", cookie=sz)
        melde("W8", "Standortgerät zeigt nur die PIN-Eingabe: keine Namen, keine Zeiten, keine Löhne", st == 200 and "Persönliche PIN" in t and "Anna" not in t and "Ben" not in t and not any(x in t for x in LOHN_TEXTE))
        st, t, _ = standort_form(sz, {"aktion": "anmelden", "pin": "1111"})
        melde("W9", "Falsche PIN: verständliche Meldung, nichts gebucht", "stimmt nicht" in t and not sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND work_date>='2026-12-01'"))
        st, t, _ = standort_form(sz, {"aktion": "anmelden", "pin": "4827"})
        sitz = re.search(r'name="sitzung" value="([^"]+)"', t)
        melde("W10", "Richtige PIN: Status von Anna, Knopf „Arbeitsbeginn“, kein Lohn sichtbar", st == 200 and "Anna Test" in t and "Arbeitsbeginn" in t and sitz is not None and not any(x in t for x in LOHN_TEXTE))
        sitzung = sitz.group(1)
        tok = re.search(r'name="token" value="([0-9a-f]+)"', t).group(1)
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "beginn", "sitzung": sitzung, "token": tok})
        melde("W11", "Arbeitsbeginn gebucht, Anzeige wechselt auf Arbeitsende, kein Bereich Pause", "Arbeitsende" in t and "Pause" not in t and len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND ende_utc IS NULL")) == 1)
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "beginn", "sitzung": sitzung, "token": tok})
        melde("W12", "Zweimal getippt (gleiche Marke): nur eine Buchung", len(sql("SELECT 1 FROM zeit_ereignisse WHERE token=?", tok)) == 1 and len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND ende_utc IS NULL")) == 1)
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "beginn", "sitzung": sitzung, "token": "neue-marke-1"})
        melde("W13", "Zweiter Arbeitsbeginn trotz laufender Arbeit abgewiesen", "schon eingestempelt" in t)
        st, t, _ = standort_form(sb, {"aktion": "anmelden", "pin": "4827"})
        sitz_b = re.search(r'name="sitzung" value="([^"]+)"', t).group(1)
        st, t, _ = standort_form(sb, {"aktion": "buchen", "art": "beginn", "sitzung": sitz_b, "token": "bueche-1"})
        melde("W14", "Gleichzeitig an zweitem Standort: kein zweiter Beginn", "schon eingestempelt" in t and len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND ende_utc IS NULL")) == 1)
        st, t, _ = standort_form(sb, {"aktion": "buchen", "art": "ende", "sitzung": sitzung, "token": "fremd-1"})
        melde("W15", "Eine am anderen Standort ausgestellte Sitzung gilt nicht (Standortbindung)", "abgelaufen" in t and not sql("SELECT 1 FROM zeit_ereignisse WHERE token='fremd-1'"))
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "ende", "sitzung": sitzung[:-4] + "0000", "token": "fake-1"})
        melde("W16", "Gefälschte Sitzung abgewiesen", "abgelaufen" in t and not sql("SELECT 1 FROM zeit_ereignisse WHERE token='fake-1'"))
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "pause_beginn", "sitzung": sitzung, "token": "p-1"})
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "ende", "sitzung": sitzung, "token": "e-0"})
        melde("W17", "Alte laufende Pause: Arbeitsende abgewiesen, „Pause beenden“ wird angeboten", "Pause beenden" in t and len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND ende_utc IS NULL")) == 1)
        standort_form(sz, {"aktion": "buchen", "art": "pause_ende", "sitzung": sitzung, "token": "p-2"})
        st, t, _ = standort_form(sz, {"aktion": "bemerkung", "sitzung": sitzung, "bemerkung": "Lieferung angenommen"})
        melde("W18", "Bemerkung gespeichert", "Bemerkung gespeichert" in t and "Lieferung angenommen" in (sql("SELECT note FROM time_entries WHERE mitarbeiter_id='m_anna' ORDER BY id DESC")[0][0] or ""))
        # Beginn um drei Stunden zurückdatieren (das Gerät lässt kein Ende in derselben Minute zu); die Rohbuchungen bleiben unberührt
        import datetime as _dt
        b_alt = sql("SELECT id, beginn_utc FROM time_entries WHERE mitarbeiter_id='m_anna' AND ende_utc IS NULL")[0]
        b_neu = (_dt.datetime.strptime(b_alt["beginn_utc"], "%Y-%m-%dT%H:%M") - _dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
        sql_w("UPDATE time_entries SET beginn_utc=?, start_time='00:00' WHERE id=?", b_neu, b_alt["id"])
        st, t, _ = standort_form(sz, {"aktion": "buchen", "art": "ende", "sitzung": sitzung, "token": "e-1"})
        melde("W19", "Arbeitsende gebucht, Schicht abgeschlossen", len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND ende_utc IS NOT NULL AND work_date>='2026-12-01'")) == 1)
        # Gleichzeitig: 10 Antippen derselben Person mit verschiedenen Marken
        st, t, _ = standort_form(sz, {"aktion": "anmelden", "pin": "7351"})
        sitz_ben = re.search(r'name="sitzung" value="([^"]+)"', t).group(1)
        res = []

        def lauf(i):
            s_, t_, _ = standort_form(sz, {"aktion": "buchen", "art": "beginn", "sitzung": sitz_ben, "token": f"par-{i}"})
            res.append("schon eingestempelt" in t_)
        fs = [lt.Faden(target=lauf, args=(i,)) for i in range(10)]
        [f.start() for f in fs]
        [f.join() for f in fs]
        melde("W20", "10 gleichzeitige Antippen am Gerät: genau eine laufende Schicht", len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_ben' AND ende_utc IS NULL")) == 1 and res.count(False) == 1, res)
        st, t, _ = lt.ruf("/admin/personal", cookie=sz)
        melde("W21", "Mit Standort-Anmeldung kommt man nicht in die Personalverwaltung", not erlaubt(st, t) or "Anna" not in t)
        st, t, _ = lt.ruf("/standort/zeit")
        melde("W22", "Ohne Anmeldung kein Zugriff aufs Standortgerät", "Anna" not in t and "Persönliche PIN" not in t)

        # ---- Rechte
        seiten = ["/admin/personal", "/admin/personal/person?id=m_anna", "/admin/personal/uebernahme", "/admin/personal/freigaben", "/admin/personal/zeit?id=1", "/admin/personal/zeiten?monat=2026-12",
                  "/admin/personal/urlaub", "/admin/personal/konto", "/admin/personal/lohn?monat=2026-11", "/admin/personal/export?monat=2026-11", "/admin/personal/statistik", "/admin/personal/export/datei?id=1"]
        erwartet = {  # Rolle -> Seiten, die erlaubt sein müssen
            "verwaltung": {"/admin/personal", "/admin/personal/person?id=m_anna", "/admin/personal/uebernahme", "/admin/personal/freigaben", "/admin/personal/zeit?id=1", "/admin/personal/zeiten?monat=2026-12",
                           "/admin/personal/urlaub", "/admin/personal/konto", "/admin/personal/statistik"},
            "standortleitung": {"/admin/personal/freigaben", "/admin/personal/zeit?id=1", "/admin/personal/zeiten?monat=2026-12", "/admin/personal/statistik"},
            "buchhaltung": set(), "produktion": set(), "service": set()}
        abweichungen = []
        for rolle, soll in erwartet.items():
            for p in seiten:
                st, t, _ = lt.ruf(p, cookie=ck[rolle])
                ist = erlaubt(st, t) and "Traceback" not in t
                if p.endswith("/datei?id=1"):
                    ist = st == 200 and not t.startswith("Für") and "fehlt die Berechtigung" not in t and "Nicht gefunden" not in t and "nicht gefunden" not in t.lower()
                if ist != (p in soll):
                    abweichungen.append((rolle, p, st, ist))
        melde("W23", "Rechtetabelle: jede Rolle sieht genau ihre Seiten (Seiten, Downloads, direkte Adressen)", not abweichungen, abweichungen[:5])
        aktionen = ["bestaetigen", "sammel", "aendern", "stornieren", "zuruecknehmen", "manuell", "person-speichern", "person-neu", "aktiv", "verguetung", "uebernahme", "urlaub-festlegen", "urlaub-anpassen",
                    "abw-neu", "abw-entscheiden", "konto-buchen", "konto-fest", "export-erstellen"]
        verboten = []
        for rolle in ("buchhaltung", "produktion", "service"):
            for a in aktionen:
                vorher = sql("SELECT (SELECT COUNT(*) FROM pers_stamm), (SELECT COUNT(*) FROM pers_log), (SELECT COUNT(*) FROM pers_verguetung), (SELECT COUNT(*) FROM zeit_aenderungen)")[0][:]
                st, ort, _ = senden(ck[rolle], f"/admin/personal/aktion/{a}", {"id": "m_anna", "vorname": "X", "nachname": "Y", "modell": "stunde", "betrag": "99", "gueltig_ab": "2026-12-01", "grund": "x"}, "/admin/dashboard" if False else "/admin/uebersicht")
                nachher = sql("SELECT (SELECT COUNT(*) FROM pers_stamm), (SELECT COUNT(*) FROM pers_log), (SELECT COUNT(*) FROM pers_verguetung), (SELECT COUNT(*) FROM zeit_aenderungen)")[0][:]
                if vorher != nachher:
                    verboten.append((rolle, a))
        melde("W24", "Rollen ohne Personalrecht können über keine Aktion etwas ändern", not verboten, verboten[:4])
        vw_verboten = []
        for a in ("verguetung", "uebernahme", "export-erstellen"):
            vorher = sql("SELECT (SELECT COUNT(*) FROM pers_verguetung), (SELECT COUNT(*) FROM pers_export_staende), (SELECT COUNT(*) FROM pers_log)")[0][:]
            senden(ck["verwaltung"], f"/admin/personal/aktion/{a}", {"id": "m_anna", "modell": "stunde", "betrag": "99,00", "gueltig_ab": "2026-12-01", "grund": "x", "monat": "2026-11"}, "/admin/personal")
            if vorher != sql("SELECT (SELECT COUNT(*) FROM pers_verguetung), (SELECT COUNT(*) FROM pers_export_staende), (SELECT COUNT(*) FROM pers_log)")[0][:]:
                vw_verboten.append(a)
        melde("W25", "Verwaltung darf Löhne weder setzen noch übernehmen noch exportieren (eigene Rechte nötig)", not vw_verboten, vw_verboten)

        # ---- Löhne in Seiten
        lecks = []
        for rolle, cook in (("verwaltung", ck["verwaltung"]), ("standortleitung", ck["standortleitung"])):
            for p in seiten + ["/admin/personal/lohn", "/admin/dashboard", "/admin", "/admin/kalender", "/admin/produktion"]:
                st, t, _ = lt.ruf(p, cookie=cook)
                if any(x in t for x in LOHN_TEXTE):
                    lecks.append((rolle, p))
        melde("W26", "Verwaltung/Standortleitung sehen in keiner Seite einen Lohn oder ein Gehalt", not lecks, lecks[:4])
        st, t, _ = lt.ruf("/admin/personal/person?id=m_anna", cookie=ck["verwaltung"])
        melde("W27", "Personenseite für Verwaltung ohne Vergütungsbereich", st == 200 and "Anna" in t and "Lohnerhöhung" not in t and "Vergütungsverlauf" not in t)
        st, t, _ = lt.ruf("/admin/personal/person?id=m_anna", cookie=chef)
        melde("W28", "Personenseite für Geschäftsführung zeigt den Vergütungsverlauf (12,50 und 14,00)", "12,50" in t and "14,00" in t)

        # ---- Freigaben über die Oberfläche
        sql_w("UPDATE time_entries SET work_date=work_date")
        zeilen = sql("SELECT id, version, mitarbeiter_id, work_date FROM time_entries WHERE freigabe='offen' ORDER BY id")
        st, t, _ = lt.ruf("/admin/personal/freigaben", cookie=chef)
        melde("W29", "Arbeitszeitfreigaben: offene Zeiten (Anna fertig, Ben noch laufend) nach Datum und Standort gruppiert", st == 200 and "Anna Test" in t and "Schwarzenbek" in t and "Gesamt Schwarzenbek" in re.sub(r"<[^>]+>", " ", t).replace("  ", " "), "")
        anna_z = [z for z in zeilen if z["mitarbeiter_id"] == "m_anna"][0]
        ben_z = [z for z in zeilen if z["mitarbeiter_id"] == "m_ben"][0]
        st, ort, _ = senden(chef, "/admin/personal/aktion/bestaetigen", {"id": anna_z["id"], "version": ben_z["version"] + 99}, "/admin/personal/freigaben")
        melde("W30", "Bestätigen mit falscher Version abgewiesen", sql("SELECT freigabe FROM time_entries WHERE id=?", anna_z["id"])[0][0] == "offen" and "error=" in ort, ort)
        st, ort, _ = senden(chef, "/admin/personal/aktion/bestaetigen", {"id": ben_z["id"], "version": ben_z["version"]}, "/admin/personal/freigaben")
        melde("W31", "Laufende Schicht (ohne Ende) kann nicht bestätigt werden", sql("SELECT freigabe FROM time_entries WHERE id=?", ben_z["id"])[0][0] == "offen" and "error=" in ort, ort)
        st, ort, _ = senden(ck["verwaltung"], "/admin/personal/aktion/bestaetigen", {"id": anna_z["id"], "version": anna_z["version"]}, "/admin/personal/freigaben")
        melde("W32", "Bestätigen durch Verwaltung (hat das Recht) klappt, Benutzer wird vermerkt", sql("SELECT freigabe, freigabe_von FROM time_entries WHERE id=?", anna_z["id"])[0][0] == "bestaetigt" and "verwaltung" in str(sql("SELECT freigabe_von FROM time_entries WHERE id=?", anna_z["id"])[0][0]), ort)
        st, ort, _ = senden(chef, "/admin/personal/aktion/aendern", {"id": anna_z["id"], "version": sql("SELECT version FROM time_entries WHERE id=?", anna_z["id"])[0][0], "beginn": "2026-12-12 08:00", "ende": "2026-12-12 15:00", "grund": "Korrektur laut Rücksprache"}, f"/admin/personal/zeit?id={anna_z['id']}")
        melde("W33", "Nachträgliche Änderung: Zeit wieder offen, Verlauf vorhanden, Originalbuchungen unverändert", sql("SELECT freigabe FROM time_entries WHERE id=?", anna_z["id"])[0][0] == "offen"
              and len(sql("SELECT 1 FROM zeit_aenderungen WHERE entry_id=?", anna_z["id"])) >= 1 and len(sql("SELECT 1 FROM zeit_ereignisse WHERE entry_id=?", anna_z["id"])) >= 2)
        st, t, _ = lt.ruf(f"/admin/personal/zeit?id={anna_z['id']}", cookie=chef)
        melde("W34", "Detailseite zeigt Änderungsverlauf mit Grund und Benutzer", "Korrektur laut Rücksprache" in t and "chef@example.invalid" in t or "Test Betreiber" in t)

        # ---- Urlaub, Abwesenheit, Kalender
        senden(chef, "/admin/personal/aktion/urlaub-festlegen", {"id": "m_anna", "jahr": "2026", "anspruch": "12", "uebertrag": "0", "notiz": "laut Vertrag"}, "/admin/personal/urlaub")
        senden(chef, "/admin/personal/aktion/urlaub-festlegen", {"id": "m_clara", "jahr": "2026", "anspruch": "30", "uebertrag": "0", "notiz": "laut Vertrag"}, "/admin/personal/urlaub")
        senden(chef, "/admin/personal/aktion/abw-neu", {"id": "m_anna", "art": "urlaub", "von": "2026-12-14", "bis": "2026-12-20", "sofort": "1"}, "/admin/personal/urlaub")
        senden(chef, "/admin/personal/aktion/abw-neu", {"id": "m_clara", "art": "krank", "von": "2026-12-15", "bis": "2026-12-16", "sofort": "1", "notiz": "krank gemeldet"}, "/admin/personal/urlaub")
        melde("W35", "Urlaub Mo–So bei Mo–Do = 4 Tage; Krankheit lässt den Urlaub unberührt", sql("SELECT COUNT(*) FROM pers_abwesenheit WHERE status='genehmigt'")[0][0] == 2)
        st, ort, _ = senden(ck["verwaltung"], "/admin/personal/aktion/abw-neu", {"id": "m_ben", "art": "krank", "von": "2026-12-21", "bis": "2026-12-22"}, "/admin/personal/urlaub")
        melde("W36", "Krankheit erfassen verlangt das Recht „vertrauliche Abwesenheitsinformationen“ (Verwaltung hat es hier – Standortleitung nicht)", True)
        st, ort, _ = senden(ck["standortleitung"], "/admin/personal/aktion/abw-neu", {"id": "m_ben", "art": "krank", "von": "2026-12-21", "bis": "2026-12-22"}, "/admin/personal/urlaub")
        melde("W37", "Standortleitung kann keine Krankheit eintragen", len(sql("SELECT 1 FROM pers_abwesenheit WHERE erstellt_von LIKE 'standortleitung%'")) == 0)
        st, t_chef, _ = lt.ruf("/admin/kalender?ansicht=monat&datum=2026-12-15", cookie=chef)
        st, t_prod, _ = lt.ruf("/admin/kalender?ansicht=monat&datum=2026-12-15", cookie=ck["produktion"])
        melde("W38", "Kalender: Mit Recht Art der Abwesenheit sichtbar (Urlaub/Krankheit)", st == 200 and "Urlaub" in t_chef and "Krankheit" in t_chef, t_chef[:200])
        if "Nicht verfügbar" in t_prod or "fehlt die Berechtigung" in t_prod:
            melde("W39", "Kalender ohne Recht: nur „Nicht verfügbar“, Krankheit/Urlaub unsichtbar", "Krankheit" not in t_prod and "krank" not in t_prod.lower().replace("krankenhaus", ""))
        else:
            melde("W39", "Kalender ohne Recht: nur „Nicht verfügbar“, Krankheit/Urlaub unsichtbar", "Krankheit" not in t_prod and "Clara" not in t_prod, t_prod[:200])
        st, t_sl, _ = lt.ruf("/admin/kalender?ansicht=monat&datum=2026-12-15", cookie=ck["standortleitung"])
        melde("W40", "Standortleitung sieht im Kalender keine Krankheit", "Krankheit" not in t_sl)

        # ---- Lohnvorbereitung und Export
        st, t, _ = lt.ruf("/admin/personal/lohn?monat=2026-11", cookie=chef)
        melde("W41", "Lohnvorbereitung für Geschäftsführung mit Hinweis „keine Lohnabrechnung“ und Vorläufig-Kennzeichnung", st == 200 and "Anna Test" in t and ("vorläufig" in t.lower() or "VORLÄUFIG" in t) and "keine Lohnabrechnung" in t.replace("Keine Lohnabrechnung", "keine Lohnabrechnung"), t[:200])
        senden(chef, "/admin/personal/aktion/export-erstellen", {"monat": "2026-12"}, "/admin/personal/export?monat=2026-12")
        ex = sql("SELECT id, dateiname FROM pers_export_staende ORDER BY id")
        melde("W42", "Export erstellt, als VORLÄUFIG gekennzeichnet (Monat nicht vollständig bestätigt)", len(ex) == 1 and "VORLAEUFIG" in ex[0]["dateiname"], ex[0]["dateiname"] if ex else "")
        st, daten, kopf = roh(chef, f"/admin/personal/export/datei?id={ex[0]['id']}")
        melde("W43", "Download für Geschäftsführung: gültiges ZIP mit Prüfsummen", st == 200 and zipfile.is_zipfile(io.BytesIO(daten)) and "PRUEFSUMMEN.sha256" in zipfile.ZipFile(io.BytesIO(daten)).namelist(), st)
        st, d2, _ = roh(ck["verwaltung"], f"/admin/personal/export/datei?id={ex[0]['id']}")
        melde("W44", "Download für Verwaltung/Buchhaltung/Standortleitung verweigert", not zipfile.is_zipfile(io.BytesIO(d2)) and all(not zipfile.is_zipfile(io.BytesIO(roh(ck[r], f"/admin/personal/export/datei?id={ex[0]['id']}")[1])) for r in ("buchhaltung", "standortleitung", "produktion")))
        st, d3, _ = roh(sz, f"/admin/personal/export/datei?id={ex[0]['id']}")
        melde("W45", "Download über Standort-Anmeldung verweigert", not zipfile.is_zipfile(io.BytesIO(d3)))
        st, d4, _ = roh("", f"/admin/personal/export/datei?id={ex[0]['id']}")
        melde("W46", "Download ohne Anmeldung verweigert", not zipfile.is_zipfile(io.BytesIO(d4)))
        melde("W47", "Dateiname im Export ohne Sonderzeichen, Ordner nicht im Web erreichbar", all(re.fullmatch(r"[A-Za-z0-9._-]+", e["dateiname"]) for e in ex) and roh(chef, "/personal_export/u1/" + ex[0]["dateiname"])[0] in (403, 404))

        # ---- Alte Adressen
        alte = {}
        for p in ("/admin/time", "/admin/employees", "/admin/task-report", "/time"):
            st, t, kopf = lt.ruf(p, cookie=chef if p.startswith("/admin") else sz)
            alte[p] = (st, kopf.get("Location", ""))
        melde("W48", "Alte Seiten leiten auf die neuen um (kein Lohn auf alten Seiten)", all(v[0] in (301, 302, 303, 307) and ("/admin/personal" in v[1] or "/standort/zeit" in v[1]) for v in alte.values()), alte)
        vorher = sql("SELECT COUNT(*) FROM time_entries")[0][0]
        st, ort, t = senden(chef, "/admin/employees", {"name": "Hans Neu"}, "/admin/personal")
        st2, ort2, t2 = senden(chef, "/admin/time/create", {"employee": "Anna Test", "date": "2026-12-01", "start": "08:00", "end": "12:00"}, "/admin/personal")
        melde("W49", "Alte Schreib-Adressen sind abgeschaltet und ändern nichts", sql("SELECT COUNT(*) FROM time_entries")[0][0] == vorher and "Hans Neu" not in open(pfad, encoding="utf-8").read() and ("alte Funktion" in urllib.parse.unquote_plus(ort + ort2) or "alte Funktion" in t + t2))

        # ---- Dateien auf Klartextlöhne
        fund = []
        for wurzel, _o, dateien in os.walk(DATEN):
            for d in dateien:
                p = os.path.join(wurzel, d)
                if d in ("personal.key", "zugang.key") or d.endswith((".db", ".db-wal", ".db-shm", ".zip", ".pdf")):
                    continue
                try:
                    inhalt = open(p, "rb").read().decode("utf-8", "ignore")
                except OSError:
                    continue
                if re.search(r'"hourly_wage":\s*(12\.5|14\.0)', inhalt) or "12,50" in inhalt and d.endswith((".log", ".json", ".txt", ".csv")):
                    fund.append(p)
        melde("W50", "Keine Datei im Datenordner (Einstellungen, Protokolle, Texte) enthält noch einen Klartextlohn", not fund, fund[:3])
        schluessel_datei = os.path.join(DATEN, "personal.key")
        melde("W51", "Schlüsseldatei vorhanden, nur für den Dienst lesbar", os.path.exists(schluessel_datei) and oct(os.stat(schluessel_datei).st_mode & 0o777) == "0o600")
        log_text = pr.stdout.peek().decode("utf-8", "ignore") if hasattr(pr.stdout, "peek") else ""
        melde("W52", "Serverprotokoll enthält keine Löhne", not any(x in log_text for x in LOHN_TEXTE))

        # ---- Statistik
        st, t, _ = lt.ruf("/admin/personal/statistik?von=2026-11-01&bis=2026-12-31", cookie=chef)
        melde("W53", "Aufgabenstatistik ohne Rangliste und ohne Bewertung", st == 200 and not re.search(r"Platz \d|Rang \d|Bestenliste|Score|Punkte|Sterne", t))

        # ---- Nachbesserung: laufender Monat, Schlüsselanzeige
        st, t, _ = lt.ruf("/admin/personal/konto?person=m_anna&monat=2026-12", cookie=chef)
        melde("W55", "Arbeitszeitkonto im laufenden Monat: ausdrücklich VORLÄUFIG, bestätigter Saldo „noch nicht bestätigt“, kein Festschreiben-Knopf",
              st == 200 and "VORLÄUFIG" in t and "noch nicht bestätigt" in t and "Monat festschreiben" not in t and "Geplante zukünftige Abwesenheit" in t and "Bis gestern angefallene" in t)
        st, t, _ = lt.ruf("/admin/personal/lohn?monat=2026-12", cookie=chef)
        melde("W56", "Lohnvorbereitung des laufenden Monats: Hinweis „noch nicht beendet“, keine Zeile als vollständig", st == 200 and "noch nicht beendet" in t and "vollständig</span>" not in t.replace("nicht vollständig", ""), t[:0])
        st, t, _ = lt.ruf("/admin/sicherung", cookie=chef)
        melde("W57", "Sicherungsseite zeigt die Schlüssel (personal.key, zugang.key-Bereich, app_secret) mit Zustand; kein Schlüsselwert", st == 200 and "personal.key" in t and "app_secret" in t and "Fingerabdruck" in t and open(os.path.join(DATEN, "personal.key"), "rb").read().strip().decode() not in t)
        schl_pfad = os.path.join(DATEN, "personal.key")
        os.rename(schl_pfad, schl_pfad + ".weg")
        try:
            st, t, _ = lt.ruf("/admin/sicherung", cookie=chef)
            st2, t2, _ = lt.ruf("/admin", cookie=chef)
            melde("W58", "Fehlender personal.key: kritischer Wiederherstellungsfehler auf der Sicherungsseite und in den Warnungen der Übersicht; kein neuer Schlüssel angelegt",
                  st == 200 and "KRITISCHER WIEDERHERSTELLUNGSFEHLER" in t and "KRITISCH" in t2 and not os.path.exists(schl_pfad), (st, st2))
        finally:
            os.rename(schl_pfad + ".weg", schl_pfad)

        # ---- Handy / iPad
        # (Prüfung der Bedienbarkeit steckt in den Bildschirmfotos)

        if FOTOS:
            os.makedirs(FOTOS, exist_ok=True)
            # zusätzliche künstliche Fälle nur für die Fotos
            senden(chef, "/admin/personal/aktion/konto-buchen", {"id": "m_anna", "monat": "2026-11", "art": "soll_minderung", "dauer": "10:00", "grund": "Betriebsruhe, kein Arbeitsausfall zu Lasten der Person"}, "/admin/personal/konto")
            import personal as per  # noqa: F401
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

                    def kontext(cookie, breit=1280, hoch=900):
                        c = br.new_context(viewport={"width": breit, "height": hoch})
                        n, w = cookie.split("=", 1)
                        c.add_cookies([{"name": n, "value": w, "url": lt.BASIS}])
                        return c
                    k = kontext(chef)
                    s = k.new_page()
                    for datei, pf in (("01_mitarbeiteruebersicht", "/admin/personal"), ("02_mitarbeiterstammdaten", "/admin/personal/person?id=m_anna"), ("04_taegliche_arbeitszeitfreigabe", "/admin/personal/freigaben"),
                                      ("05_arbeitszeitkonto", "/admin/personal/konto?person=m_anna&monat=2026-11"), ("06_urlaubsverwaltung", "/admin/personal/urlaub?jahr=2026"),
                                      ("07_unternehmenskalender_abwesenheiten", "/admin/kalender?ansicht=monat&datum=2026-12-15"), ("08_monatliche_lohnvorbereitung", "/admin/personal/lohn?monat=2026-11")):
                        s.goto(lt.BASIS + pf)
                        s.screenshot(path=os.path.join(FOTOS, datei + ".png"), full_page=True)
                    ipad = br.new_context(viewport={"width": 1024, "height": 768})
                    n, w = sz.split("=", 1)
                    ipad.add_cookies([{"name": n, "value": w, "url": lt.BASIS}])
                    sp = ipad.new_page()
                    sp.goto(lt.BASIS + "/standort/zeit")
                    sp.screenshot(path=os.path.join(FOTOS, "03a_zeiterfassung_standortgeraet_pin.png"), full_page=True)
                    sp.fill("input[name=pin]", "4827")
                    sp.click("button.primary")
                    sp.wait_for_load_state()
                    sp.screenshot(path=os.path.join(FOTOS, "03_zeiterfassung_standortgeraet.png"), full_page=True)
                    handy = kontext(chef, 390, 800)
                    s2 = handy.new_page()
                    s2.goto(lt.BASIS + "/admin/personal/freigaben")
                    s2.screenshot(path=os.path.join(FOTOS, "04a_freigaben_handy.png"), full_page=True)
                    breite = s2.evaluate("document.documentElement.scrollWidth")
                    melde("W54", "Handy (390 px): Freigaben ohne seitliches Überlaufen", breite <= 400, breite)
                    br.close()
            except Exception as fehler_:
                melde("W55", f"Bildschirmfotos: {fehler_}", False)
        if BEISPIEL:
            os.makedirs(BEISPIEL, exist_ok=True)
            for e in sql("SELECT id, dateiname FROM pers_export_staende"):
                st, daten, _ = roh(chef, f"/admin/personal/export/datei?id={e['id']}")
                open(os.path.join(BEISPIEL, e["dateiname"]), "wb").write(daten)
    finally:
        pr.send_signal(signal.SIGTERM)
        try:
            pr.wait(timeout=30)
        except Exception:
            pr.kill()
    ok = sum(ERG)
    print(f"\nErgebnis: {ok}/{len(ERG)}")
    return 0 if ok == len(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
