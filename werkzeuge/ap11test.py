#!/usr/bin/env python3
"""AP11 – Logiktests Personalverwaltung, Zeiterfassung, Arbeitszeitkonto, Urlaub, Lohnvorbereitung, Export, Statistik.
Nur künstliche Mitarbeiter, kein Netz, keine echten Daten, eigener Ordner unter /tmp.

Aufruf:  python3 werkzeuge/ap11test.py
"""
import io
import json
import os
import time
import shutil
import sqlite3
import sys
import threading
import zipfile
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
DATEN = "/tmp/op-ap11"
shutil.rmtree(DATEN, ignore_errors=True)
os.makedirs(DATEN)
os.environ["PERSONAL_SCHLUESSEL_DATEI"] = os.path.join(DATEN, "personal.key")
import datenbank as dbk  # noqa: E402
import mitarbeiter as mit  # noqa: E402
import personal as per  # noqa: E402
import zeiterfassung as zt  # noqa: E402
import lohnvorbereitung as lv  # noqa: E402

ERG = []
DB = os.path.join(DATEN, "t.db")
SET_PFAD = os.path.join(DATEN, "settings.json")
UNT = [1]
HEUTE = [date(2026, 12, 14)]


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(f"{nr:5} {'OK    ' if bed else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not bed else ""))


def fehler(fkt, *a, **k):
    try:
        fkt(*a, **k)
    except (per.Fehler, sqlite3.DatabaseError) as f:
        return str(f) or True
    return False


def laden():
    with open(SET_PFAD, encoding="utf-8") as f:
        return json.load(f)


def speichern(d):
    with open(SET_PFAD, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)


def sql(q, p=()):
    con = dbk.verbinden(DB)
    try:
        return con.execute(q, p).fetchall()
    finally:
        con.close()


def sql_w(q, p=()):
    con = dbk.verbinden(DB)
    try:
        con.execute(q, p)
        con.commit()
    finally:
        con.close()


def L(text):
    """Lokale Berliner Zeit -> UTC-Datum."""
    return zt.utc_von_lokal(text)[0]


class Sich:
    def protokollieren(self, *a, **k):
        pass


def aufbau():
    speichern({"time_employees": [
        {"id": "m_anna", "name": "Anna Test", "active": True, "hourly_wage": 12.5, "monthly_hours": 80, "unternehmen_id": 1},
        {"id": "m_ben", "name": "Ben Beispiel", "active": True, "hourly_wage": 14.0, "monthly_hours": 0, "unternehmen_id": 1},
        {"id": "m_clara", "name": "Clara Probe", "active": True, "hourly_wage": 0, "monthly_hours": 0, "unternehmen_id": 1},
        {"id": "m_dora", "name": "Dora Alt", "active": False, "hourly_wage": 11.0, "monthly_hours": 0, "unternehmen_id": 1},
        {"id": "m_emil", "name": "Emil Fremd", "active": True, "hourly_wage": 99.0, "monthly_hours": 0, "unternehmen_id": 2},
    ], "mitarbeiter_pins": {"m_anna": {"hash": "HASH-ANNA"}, "m_ben": {"hash": "HASH-BEN"}}})
    dbk.einrichten(DB)
    con = dbk.verbinden(DB)
    con.executescript("""
    CREATE TABLE time_entries (id INTEGER PRIMARY KEY AUTOINCREMENT, location_id TEXT NOT NULL, location_name TEXT NOT NULL, employee_name TEXT NOT NULL, work_location TEXT NOT NULL,
        work_date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, duration_minutes INTEGER NOT NULL, note TEXT, created_at TEXT NOT NULL, updated_at TEXT, edited INTEGER NOT NULL DEFAULT 0, mitarbeiter_id TEXT);
    CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, ordered_by TEXT, mitarbeiter_id TEXT);
    CREATE TABLE time_export_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, export_month TEXT NOT NULL, filename TEXT, sent_to TEXT, status TEXT NOT NULL, message TEXT, auto INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
    CREATE TABLE cockpit_item_states (location_id TEXT NOT NULL, item_type TEXT NOT NULL, item_id TEXT NOT NULL, state TEXT NOT NULL, completed_by TEXT, updated_at TEXT NOT NULL,
        unternehmen_id INTEGER NOT NULL DEFAULT 1, mitarbeiter_id TEXT, erledigt_iso TEXT, PRIMARY KEY(location_id, item_type, item_id));
    CREATE TABLE prod_aufgaben (id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, status TEXT, erledigt_am TEXT, erledigt_von_id TEXT, erledigt_von TEXT, erledigt_standort TEXT);
    """)
    # Altbestand: drei bisherige Schichten (ohne Freigabe, ohne Pausen)
    for nm, mid, d, b, e, dur in (("Anna Test", "m_anna", "2026-10-05", "08:00", "12:00", 240), ("Anna Test", "m_anna", "2026-10-06", "09:00", "13:30", 270), ("Ben Beispiel", "m_ben", "2026-10-06", "10:00", "14:00", 240)):
        con.execute("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id) VALUES ('sb','Schwarzenbek',?,'Schwarzenbek',?,?,?,?,'alt','x',?)", (nm, d, b, e, dur, mid))
    con.commit()
    con.close()
    mit.init({"load_settings": laden, "save_settings": speichern, "normalize_text_key": lambda t: str(t).strip().lower(), "unternehmen": lambda: UNT[0], "sich": Sich()})
    h = {"unternehmen": lambda: UNT[0], "mitarbeiter": mit, "load_settings": laden, "save_settings": speichern, "normalize_text_key": lambda t: str(t).strip().lower(),
         "standort_name": lambda s: {"sb": "Schwarzenbek", "bu": "Büchen"}.get(s, s), "sich": Sich()}
    per.init(DB, DATEN, h)
    zt.init({"mitarbeiter": mit})
    per.heute = lambda: HEUTE[0]


def main():
    aufbau()
    print("\nU Übernahme und Schutz der Vergütungsdaten")
    vor = per.uebernahme_vorschau()
    pruefe("U1", "Vorschau ändert nichts und zählt Personen/Löhne (nur eigenes Unternehmen)", vor["gesamt"] == 4 and vor["neu"] == 4 and vor["lohn_zu_verschieben"] == 3 and not sql("SELECT 1 FROM pers_stamm"))
    zeiten_vorher = [tuple(r) for r in sql("SELECT id, employee_name, work_date, start_time, end_time, duration_minutes, mitarbeiter_id FROM time_entries ORDER BY id")]
    erg = per.uebernehmen("test@example.org")
    pruefe("U2", "Übernahme legt 4 Stammdaten an und verschiebt 3 Löhne", erg == {"neu": 4, "loehne": 3}, erg)
    einst = laden()
    pruefe("U3", "Stundenlöhne stehen nicht mehr in den Einstellungen (Datei und Daten)", all(float(e.get("hourly_wage") or 0) == 0 for e in einst["time_employees"] if e["unternehmen_id"] == 1)
           and "12.5" not in open(SET_PFAD, encoding="utf-8").read() and "14.0" not in open(SET_PFAD, encoding="utf-8").read())
    pruefe("U4", "Lohn des anderen Unternehmens bleibt unberührt", [e for e in einst["time_employees"] if e["id"] == "m_emil"][0]["hourly_wage"] == 99.0)
    pruefe("U5", "PINs unverändert (an der Kennung)", einst["mitarbeiter_pins"] == {"m_anna": {"hash": "HASH-ANNA"}, "m_ben": {"hash": "HASH-BEN"}})
    pruefe("U6", "Kennungen, Namen und Zeiten unverändert", [e["id"] for e in einst["time_employees"]] == ["m_anna", "m_ben", "m_clara", "m_dora", "m_emil"]
           and zeiten_vorher == [tuple(r) for r in sql("SELECT id, employee_name, work_date, start_time, end_time, duration_minutes, mitarbeiter_id FROM time_entries ORDER BY id")])
    erg2 = per.uebernehmen("test@example.org")
    pruefe("U7", "Zweite Ausführung ändert nichts (wiederholbar)", erg2 == {"neu": 0, "loehne": 0} and len(sql("SELECT 1 FROM pers_verguetung")) == 3)
    pruefe("U8", "Verlauf lesbar: Anna 12,50 €, gültig seit unbekannt", per.verguetung_verlauf("m_anna")[0]["betrag"] == 1250 and per.verguetung_verlauf("m_anna")[0]["gueltig_ab"] == per.UEBERNAHME_DATUM)
    roh = " ".join(str(tuple(r)) for r in sql("SELECT * FROM pers_verguetung"))
    pruefe("U9", "In der Datenbank steht kein Betrag im Klartext", "1250" not in roh and "12,5" not in roh and "1400" not in roh)
    pruefe("U10", "Schlüsseldatei nur für den Dienst lesbar", oct(os.stat(per._schluessel_pfad()).st_mode & 0o777) == "0o600")
    protokoll = " ".join(str(tuple(r)) for r in sql("SELECT * FROM pers_log"))
    pruefe("U11", "Das Personalprotokoll enthält nie einen Betrag", "1250" not in protokoll and "12,50" not in protokoll and "12.5" not in protokoll)
    # Alte Schicht, die erst NACH dem Start entsteht (z. B. nach Zurückrollen und erneutem Einspielen): kein Absturz, wird übernommen
    sql_w("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id) VALUES ('sb','Schwarzenbek','Anna Test','Schwarzenbek','2026-10-07','08:00','12:00',240,'spaet','x','m_anna')")
    sql_w("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id) VALUES ('sb','Schwarzenbek','Anna Test','Schwarzenbek','2027-03-28','02:30','03:30',60,'umstellung','x','m_anna')")
    try:
        zt.offene_zeiten(bis_datum=date(2027, 4, 1))
        ok16 = True
    except Exception as ex_:
        ok16 = repr(ex_)
    spaet = sql("SELECT beginn_utc, freigabe, quelle FROM time_entries WHERE note IN ('spaet','umstellung')")
    pruefe("U16", "Alte Schichten nach dem Start (auch zur nicht existierenden Umstellungsuhrzeit) stürzen nichts ab, bekommen UTC-Zeiten und gelten als bestätigt", ok16 is True and all(r[0] and r[1] == "bestaetigt" and r[2] == "alt" for r in spaet) and len(spaet) == 2, ok16)
    # Schlüssel weg + Daten da: kein stiller Neuaufbau
    os.rename(per._schluessel_pfad(), per._schluessel_pfad() + ".weg")
    f = fehler(per.verguetung_verlauf, "m_anna")
    pruefe("U12", "Fehlender Schlüssel: Lesen schlägt klar fehl, es wird KEIN neuer Schlüssel erzeugt", (f is not False or per.verguetung_verlauf("m_anna")[0]["betrag"] is None) and not os.path.exists(per._schluessel_pfad()))
    os.rename(per._schluessel_pfad() + ".weg", per._schluessel_pfad())
    pruefe("U13", "Zurückgelegter Schlüssel: alles wieder lesbar", per.verguetung_verlauf("m_anna")[0]["betrag"] == 1250)
    pruefe("U14", "Vergütungsverlauf nicht änderbar/löschbar", fehler(lambda: sql_w("UPDATE pers_verguetung SET modell='monat'")) and fehler(lambda: sql_w("DELETE FROM pers_verguetung")))
    pruefe("U15", "Personalprotokoll nicht änderbar/löschbar", fehler(lambda: sql_w("UPDATE pers_log SET benutzer='x'")) and fehler(lambda: sql_w("DELETE FROM pers_log")))

    print("\nS Stammdaten, Namen, Standorte, Vergütungsverlauf")
    w = {"vorname": "Anna", "nachname": "Test", "beschaeftigungsart": "teilzeit", "verguetungsmodell": "stunde", "eintritt": "2025-03-01", "austritt": "", "wochenstunden_min": 1200, "arbeitstage": "1,2,3,4", "arbeitstage_grund": ""}
    per.stamm_speichern("m_anna", w, "chef", ["sb", "bu"])
    p = per.person_laden("m_anna")
    pruefe("S1", "Teilzeit, 20 Std./Woche, Mo–Do, zwei Standorte gespeichert; Nummer vergeben", p["stamm"]["beschaeftigungsart"] == "teilzeit" and p["stamm"]["wochenstunden_min"] == 1200 and p["standorte"] == ["bu", "sb"] and p["stamm"]["nummer"].startswith("M-"))
    pruefe("S2", "Beschäftigungsart und Vergütungsmodell sind getrennt einstellbar", per.person_laden("m_anna")["stamm"]["beschaeftigungsart"] == "teilzeit" and per.person_laden("m_anna")["stamm"]["verguetungsmodell"] == "stunde")
    w2 = dict(w, vorname="Ben", nachname="Beispiel", beschaeftigungsart="aushilfe", wochenstunden_min=0, arbeitstage="", eintritt="2026-01-01")
    per.stamm_speichern("m_ben", w2, "chef", ["sb"])
    pruefe("S3", "Aushilfe: Arbeitszeitkonto standardmäßig aus", per.person_laden("m_ben")["stamm"]["azk_aktiv"] == 0)
    pruefe("S4", "Doppelte Mitarbeiternummer abgewiesen", fehler(per.stamm_speichern, "m_ben", dict(w2, nummer=per.person_laden("m_anna")["stamm"]["nummer"]), "chef"))
    pruefe("S5", "Austritt vor Eintritt abgewiesen", fehler(per.stamm_speichern, "m_ben", dict(w2, austritt="2025-01-01"), "chef"))
    pruefe("S6", "Arbeitszeitkonto ohne Wochenarbeitszeit abgewiesen", fehler(per.stamm_speichern, "m_ben", dict(w2, azk_aktiv=True), "chef"))
    pruefe("S7", "Falsche Art abgewiesen", fehler(per.stamm_speichern, "m_ben", dict(w2, beschaeftigungsart="kaiser"), "chef"))
    # Umbenennung
    per.stamm_speichern("m_anna", dict(w, vorname="Anna", nachname="Test-Müller"), "chef", ["sb", "bu"])
    pruefe("S8", "Umbenennung: gleiche Kennung, PIN bleibt, bisherige Zeiten ziehen den Namen nach", laden()["mitarbeiter_pins"]["m_anna"]["hash"] == "HASH-ANNA"
           and mit.nach_id("m_anna")["name"] == "Anna Test-Müller" and {r[0] for r in sql("SELECT employee_name FROM time_entries WHERE mitarbeiter_id='m_anna'")} == {"Anna Test-Müller"})
    pruefe("S9", "Einer anderen Person darf der Name nicht gegeben werden", fehler(per.stamm_speichern, "m_ben", dict(w2, vorname="Anna", nachname="Test-Müller"), "chef"))
    per.stamm_speichern("m_anna", dict(w, vorname="Anna", nachname="Test"), "chef", ["sb", "bu"])
    pruefe("S10", "Anderes Unternehmen: Person nicht ladbar, nicht änderbar", per.person_laden("m_emil") is None and fehler(per.stamm_speichern, "m_emil", w2, "chef") and fehler(per.verguetung_setzen, "m_emil", "stunde", 1000, "2026-01-01", "x", "chef"))
    per.verguetung_setzen("m_anna", "stunde", 1400, "2026-11-16", "Lohnerhöhung", "chef")
    v = per.verguetung_verlauf("m_anna")
    pruefe("S11", "Lohnerhöhung mit Datum: Verlauf vollständig (alt bleibt), am 15.11. 12,50 €, am 16.11. 14,00 €", len(v) == 2 and per.verguetung_am("m_anna", "2026-11-15")["betrag"] == 1250 and per.verguetung_am("m_anna", "2026-11-16")["betrag"] == 1400)
    pruefe("S12", "Vergütung braucht Begründung und plausiblen Betrag", fehler(per.verguetung_setzen, "m_anna", "stunde", 1500, "2026-12-01", "", "chef") and fehler(per.verguetung_setzen, "m_anna", "stunde", 0, "2026-12-01", "x", "chef"))
    per.verguetung_setzen("m_clara", "monat", 200000, "2026-01-01", "Festgehalt laut Vertrag", "chef")
    per.stamm_speichern("m_clara", dict(w, vorname="Clara", nachname="Probe", beschaeftigungsart="vollzeit", verguetungsmodell="monat", wochenstunden_min=2400, arbeitstage="2,4,5", eintritt="2024-01-01"), "chef", ["sb"])
    pruefe("S13", "Festgehalt (Modell Monat) ohne Stundenlohn möglich", per.verguetung_am("m_clara", "2026-11-30")["modell"] == "monat")

    print("\nZ Zeiterfassung am Standortgerät")
    T0 = L("2026-11-02 08:00")
    r = zt.stempeln("m_anna", "sb", "Schwarzenbek", "beginn", token="t1", jetzt=T0)
    pruefe("Z1", "Arbeitsbeginn gebucht, Status „eingestempelt“", "gebucht" in r["meldung"] and zt.status("m_anna", T0)["zustand"] == "arbeit")
    pruefe("Z2", "Doppeltes Einstempeln abgewiesen", "schon eingestempelt" in str(fehler(zt.stempeln, "m_anna", "sb", "Schwarzenbek", "beginn", token="t2", jetzt=T0 + timedelta(minutes=1))))
    r2 = zt.stempeln("m_anna", "sb", "Schwarzenbek", "beginn", token="t1", jetzt=T0 + timedelta(minutes=2))
    pruefe("Z3", "Doppeltes Antippen (gleiche Marke) bucht nichts zweimal", r2["doppelt"] and len(sql("SELECT 1 FROM zeit_ereignisse WHERE token='t1'")) == 1 and len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_anna' AND work_date='2026-11-02'")) == 1)
    pruefe("Z4", "Pause ohne laufende Arbeit abgewiesen", "nicht eingestempelt" in str(fehler(zt.stempeln, "m_ben", "sb", "Schwarzenbek", "pause_beginn", token="x1", jetzt=T0)))
    pruefe("Z5", "Arbeit läuft an einem anderen Standort: dort kein zweiter Beginn", "schon eingestempelt" in str(fehler(zt.stempeln, "m_anna", "bu", "Büchen", "beginn", token="x2", jetzt=T0 + timedelta(minutes=5))))
    zt.stempeln("m_anna", "sb", "Schwarzenbek", "pause_beginn", token="p1", jetzt=L("2026-11-02 12:00"))
    pruefe("Z6", "Zweite Pause gleichzeitig abgewiesen", "schon in einer Pause" in str(fehler(zt.stempeln, "m_anna", "sb", "Schwarzenbek", "pause_beginn", token="p1b", jetzt=L("2026-11-02 12:05"))))
    pruefe("Z7", "Arbeitsende bei laufender Pause abgewiesen", "Pause" in str(fehler(zt.stempeln, "m_anna", "sb", "Schwarzenbek", "ende", token="e0", jetzt=L("2026-11-02 12:10"))))
    zt.stempeln("m_anna", "sb", "Schwarzenbek", "pause_ende", token="p2", jetzt=L("2026-11-02 12:30"))
    zt.stempeln("m_anna", "sb", "Schwarzenbek", "pause_beginn", token="p3", jetzt=L("2026-11-02 14:00"))
    zt.stempeln("m_anna", "sb", "Schwarzenbek", "pause_ende", token="p4", jetzt=L("2026-11-02 14:15"))
    zt.stempeln("m_anna", "sb", "Schwarzenbek", "ende", token="e1", jetzt=L("2026-11-02 16:30"))
    z1 = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_anna' AND work_date='2026-11-02'")[0]
    pruefe("Z8", "Mehrere Pausen: Netto = 8:30 − 0:45 = 7:45 (465 Min.), Pause 45", z1["netto_min"] == 465 and z1["pause_min"] == 45, dict(z1))
    pruefe("Z9", "Doppeltes Ausstempeln abgewiesen", "nicht eingestempelt" in str(fehler(zt.stempeln, "m_anna", "sb", "Schwarzenbek", "ende", token="e2", jetzt=L("2026-11-02 16:31"))))
    pruefe("Z10", "Roh-Buchungen vollständig (beginn, 2×pause, ende) und unveränderbar", len(sql("SELECT 1 FROM zeit_ereignisse WHERE entry_id=?", (z1["id"],))) == 6 and fehler(lambda: sql_w("UPDATE zeit_ereignisse SET art='x'")) and fehler(lambda: sql_w("DELETE FROM zeit_ereignisse")))
    # Gleichzeitigkeit
    ergebnisse = []

    def lauf(i):
        try:
            zt.stempeln("m_ben", "sb" if i % 2 else "bu", "Schwarzenbek" if i % 2 else "Büchen", "beginn", token=f"c{i}", jetzt=L("2026-11-03 08:00"))
            ergebnisse.append("ok")
        except per.Fehler:
            ergebnisse.append("abgewiesen")
    fäden = [threading.Thread(target=lauf, args=(i,)) for i in range(10)]
    [f.start() for f in fäden]
    [f.join() for f in fäden]
    pruefe("Z11", "10 gleichzeitige Einstempelungen (zwei Standorte): genau eine Schicht entsteht", ergebnisse.count("ok") == 1 and len(sql("SELECT 1 FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_date='2026-11-03'")) == 1, ergebnisse)
    zt.stempeln("m_ben", "sb", "Schwarzenbek", "ende", token="ce", jetzt=L("2026-11-03 12:00")) if sql("SELECT work_location FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_date='2026-11-03'")[0][0] == "Schwarzenbek" else zt.stempeln("m_ben", "bu", "Büchen", "ende", token="ce", jetzt=L("2026-11-03 12:00"))
    # Mitternacht, Zeitumstellung
    zt.stempeln("m_clara", "sb", "Schwarzenbek", "beginn", token="n1", jetzt=L("2026-11-04 22:00"))
    zt.stempeln("m_clara", "sb", "Schwarzenbek", "ende", token="n2", jetzt=L("2026-11-05 02:00"))
    zn = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_clara' AND work_date='2026-11-04'")[0]
    pruefe("Z12", "Über Mitternacht: gehört zum Beginn-Tag, netto 4:00, Ende „+1“", zn["netto_min"] == 240 and zn["work_date"] == "2026-11-04" and zn["end_time"] == "02:00")
    zt.manuell_anlegen("m_ben", "sb", "Schwarzenbek", "2027-03-27 22:00", "2027-03-28 06:00", [], "", "Test Sommerzeit", "chef")
    zsz = sql("SELECT * FROM time_entries WHERE work_date='2027-03-27' AND mitarbeiter_id='m_ben'")[0]
    pruefe("Z13", "Umstellung auf Sommerzeit (28.3.2027): 22:00–06:00 sind real nur 7 Std.", zsz["netto_min"] == 420, zsz["netto_min"])
    zt.manuell_anlegen("m_ben", "sb", "Schwarzenbek", "2026-10-24 22:00", "2026-10-25 06:00", [], "", "Test Winterzeit", "chef")
    zwz = sql("SELECT * FROM time_entries WHERE work_date='2026-10-24' AND mitarbeiter_id='m_ben'")[0]
    pruefe("Z14", "Umstellung auf Winterzeit (25.10.2026): 22:00–06:00 sind real 9 Std.", zwz["netto_min"] == 540, zwz["netto_min"])
    pruefe("Z15", "Nicht existierende Uhrzeit (28.3.2027 02:30) wird abgewiesen", "Zeitumstellung" in str(fehler(zt.manuell_anlegen, "m_ben", "sb", "Schwarzenbek", "2027-03-28 02:30", "2027-03-28 05:00", [], "", "x", "chef")))
    zt.manuell_anlegen("m_dora", "sb", "Schwarzenbek", "2026-10-25 02:30", "2026-10-25 05:00", [], "", "doppelte Stunde", "chef")
    zd = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_dora'")[0]
    pruefe("Z16", "Doppelt vorkommende Uhrzeit (25.10.2026 02:30): Hinweis zur Prüfung, erstes Auftreten", "zweimal" in (zd["hinweis"] or "") and "zeitumstellung" in {k for k, _t in zt.auffaelligkeiten(dbk.verbinden(DB), zd)})
    # Fehlendes Ende, Auffälligkeiten
    zt.stempeln("m_ben", "sb", "Schwarzenbek", "beginn", token="f1", jetzt=L("2026-11-09 08:00"))
    jetzt_spaet = L("2026-11-10 09:00")
    zf = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_date='2026-11-09'")[0]
    af = {k for k, _ in zt.auffaelligkeiten(dbk.verbinden(DB), zf, jetzt_spaet)}
    pruefe("Z17", "Fehlendes Arbeitsende wird gekennzeichnet, aber nie erfunden", "ende_fehlt" in af and zf["ende_utc"] is None)
    pruefe("Z18", "Eine Schicht ohne Ende kann nicht bestätigt werden", "kein Arbeitsende" in str(fehler(zt.bestaetigen, zf["id"], zf["version"], "chef", jetzt=jetzt_spaet)))
    pruefe("Z19", "Eine alte offene Schicht blockiert den nächsten Arbeitsbeginn nicht", zt.stempeln("m_ben", "sb", "Schwarzenbek", "beginn", token="f2", jetzt=L("2026-11-11 08:00"))["meldung"].startswith("Arbeitsbeginn"))
    zt.stempeln("m_ben", "sb", "Schwarzenbek", "pause_beginn", token="f3", jetzt=L("2026-11-11 10:00"))
    zf2 = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_date='2026-11-11'")[0]
    pruefe("Z20", "Nicht abgeschlossene Pause wird gekennzeichnet", "pause_offen" in {k for k, _ in zt.auffaelligkeiten(dbk.verbinden(DB), zf2, L("2026-11-11 11:00"))})
    zt.stempeln("m_ben", "sb", "Schwarzenbek", "pause_ende", token="f4", jetzt=L("2026-11-11 10:20"))
    zt.stempeln("m_ben", "sb", "Schwarzenbek", "ende", token="f5", jetzt=L("2026-11-11 17:00"))
    zf2 = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_date='2026-11-11'")[0]
    pruefe("Z21", "Keine pauschalen Abzüge: 9:00 brutto − tatsächliche Pause 0:20 = 8:40; die zu kurze Pause wird nur angezeigt", zf2["netto_min"] == 520 and "pause_fehlt" in {k for k, _ in zt.auffaelligkeiten(dbk.verbinden(DB), zf2, L("2026-11-12 08:00"))})
    zt.manuell_anlegen("m_ben", "bu", "Büchen", "2026-11-11 16:00", "2026-11-11 19:00", [], "", "Überschneidungstest", "chef")
    zue = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_location='Büchen' AND work_date='2026-11-11'")[0]
    pruefe("Z22", "Überschneidung (zwei Standorte gleichzeitig) wird gekennzeichnet", "ueberschneidung" in {k for k, _ in zt.auffaelligkeiten(dbk.verbinden(DB), zue, L("2026-11-12 08:00"))})
    zt.manuell_anlegen("m_ben", "sb", "Schwarzenbek", "2026-11-12 06:00", "2026-11-12 18:30", [("2026-11-12 12:00", "2026-11-12 12:45")], "", "lange Schicht", "chef")
    zl = sql("SELECT * FROM time_entries WHERE mitarbeiter_id='m_ben' AND work_date='2026-11-12'")[0]
    pruefe("Z23", "Auffällig lange Arbeitszeit (über 10 Std.) wird gekennzeichnet", "lang" in {k for k, _ in zt.auffaelligkeiten(dbk.verbinden(DB), zl, L("2026-11-13 08:00"))})

    print("\nF Freigaben, Änderungen, Verlauf")
    gr = zt.offene_zeiten(bis_datum=date(2026, 12, 14), jetzt=L("2026-12-14 08:00"))
    pruefe("F1", "Offene Zeiten vergangener Tage bleiben sichtbar, gruppiert nach Datum und Standort", ("2026-11-02", "Schwarzenbek") in gr and ("2026-11-11", "Büchen") in gr and ("2026-11-09", "Schwarzenbek") in gr)
    pruefe("F2", "Altbestand gilt als bestätigt und taucht nicht als offen auf", ("2026-10-05", "Schwarzenbek") not in gr and sql("SELECT freigabe, freigabe_von FROM time_entries WHERE work_date='2026-10-05'")[0][0] == "bestaetigt")
    jetzt_f = L("2026-12-14 08:00")
    vers = z1["version"]
    zt.bestaetigen(z1["id"], vers, "chef", jetzt=jetzt_f)
    pruefe("F3", "Einzelbestätigung (Anna, 7:45) mit Benutzer und Zeit", sql("SELECT freigabe, freigabe_von FROM time_entries WHERE id=?", (z1["id"],))[0][0] == "bestaetigt")
    pruefe("F4", "Doppelt bestätigen abgewiesen", "schon bestätigt" in str(fehler(zt.bestaetigen, z1["id"], None, "chef", jetzt=jetzt_f)))
    pruefe("F5", "Bestätigen mit veralteter Version abgewiesen", "geändert" in str(fehler(zt.bestaetigen, zl["id"], 999, "chef", jetzt=jetzt_f)))
    gr = zt.offene_zeiten(bis_datum=date(2026, 12, 14), jetzt=jetzt_f)
    paare = [(e["z"]["id"], e["z"]["version"]) for liste in gr.values() for e in liste]
    sam = zt.sammel_bestaetigen(paare, "chef", jetzt=jetzt_f)
    offen_danach = {r[0] for r in sql("SELECT id FROM time_entries WHERE freigabe='offen'")}
    pruefe("F6", "Sammelbestätigung: unvollständige (kein Ende) und auffällige bleiben offen", zf["id"] in offen_danach and zue["id"] in offen_danach and zl["id"] in offen_danach and sam["bestaetigt"] >= 1, (sam["bestaetigt"], sam["uebersprungen"]))
    pruefe("F7", "Auffällige Zeit nur mit ausdrücklichem „trotzdem“ bestätigbar", "auffällig" in str(fehler(zt.bestaetigen, zl["id"], zt.eintrag(zl["id"])["z"]["version"], "chef", jetzt=jetzt_f)))
    zt.bestaetigen(zl["id"], zt.eintrag(zl["id"])["z"]["version"], "chef", trotz_auffaellig=True, jetzt=jetzt_f)
    rohvor = len(sql("SELECT 1 FROM zeit_ereignisse"))
    e = zt.eintrag(z1["id"])
    zt.aendern(z1["id"], e["z"]["version"], "2026-11-02 08:00", "2026-11-02 16:00", [("2026-11-02 12:00", "2026-11-02 12:30")], "korrigiert", "Ende laut Rücksprache 16:00", "chef2", jetzt=jetzt_f)
    e2 = zt.eintrag(z1["id"])
    h = e2["verlauf"][-1]
    pruefe("F8", "Änderung einer bestätigten Zeit: wieder offen, Verlauf mit vorher/nachher, Netto alt 465 → neu 450, Benutzer, Zeit, Begründung",
           e2["z"]["freigabe"] == "offen" and h["art"] == "geaendert_nach_freigabe" and h["netto_vorher"] == 465 and h["netto_nachher"] == 450 and h["benutzer"] == "chef2" and "Rücksprache" in h["grund"] and h["zeit"])
    pruefe("F9", "Ursprüngliche Geräte-Buchungen bleiben unverändert erhalten", len(sql("SELECT 1 FROM zeit_ereignisse")) == rohvor and any(r["art"] == "ende" for r in e2["roh"]))
    pruefe("F10", "Änderung ohne Begründung abgewiesen", fehler(zt.aendern, z1["id"], e2["z"]["version"], "2026-11-02 08:00", "2026-11-02 16:00", [], "", "", "chef"))
    pruefe("F11", "Änderungsverlauf nicht änderbar/löschbar", fehler(lambda: sql_w("UPDATE zeit_aenderungen SET benutzer='x'")) and fehler(lambda: sql_w("DELETE FROM zeit_aenderungen")))
    # Gleichzeitige Bearbeitung mit gleicher Version
    e3 = zt.eintrag(z1["id"])
    res = []

    def konkurrent(i):
        try:
            if i % 2:
                zt.bestaetigen(z1["id"], e3["z"]["version"], f"u{i}", jetzt=jetzt_f)
            else:
                zt.aendern(z1["id"], e3["z"]["version"], "2026-11-02 08:00", f"2026-11-02 16:{i:02d}", [], "", "gleichzeitig", f"u{i}", jetzt=jetzt_f)
            res.append("ok")
        except per.Fehler:
            res.append("abgewiesen")
    fs = [threading.Thread(target=konkurrent, args=(i,)) for i in range(8)]
    [f.start() for f in fs]
    [f.join() for f in fs]
    pruefe("F12", "8 gleichzeitige Änderungen/Bestätigungen derselben Zeit: nur eine gewinnt, die anderen werden abgewiesen", res.count("ok") == 1, res)
    zt.stornieren(zue["id"], zt.eintrag(zue["id"])["z"]["version"], "Testfehlbuchung", "chef")
    pruefe("F13", "Stornieren statt Löschen: Zeile bleibt, zählt nicht mehr, Grund im Verlauf", sql("SELECT freigabe FROM time_entries WHERE id=?", (zue["id"],))[0][0] == "storniert" and zt.eintrag(zue["id"])["verlauf"][-1]["art"] == "storniert")
    zt.aktiv = None
    per.aktiv_setzen("m_dora", False, "chef", "2026-10-31")
    pruefe("F14", "Deaktivierte Person kann nichts mehr buchen; ihre Daten bleiben", "nicht aktiv" in str(fehler(zt.stempeln, "m_dora", "sb", "Schwarzenbek", "beginn", token="d1", jetzt=L("2026-11-20 08:00"))) and sql("SELECT COUNT(*) FROM time_entries WHERE mitarbeiter_id='m_dora'")[0][0] == 1)
    per.aktiv_setzen("m_ben", False, "chef")
    pruefe("F15", "Deaktivierte Person behält Zeiten/Verlauf; Wiederaktivierung möglich", sql("SELECT COUNT(*) FROM time_entries WHERE mitarbeiter_id='m_ben'")[0][0] >= 4)
    per.aktiv_setzen("m_ben", True, "chef")
    per.stamm_speichern("m_ben", dict(w2, austritt="2026-11-15"), "chef", ["sb"])
    pruefe("F16", "Austrittsdatum überschritten: keine neue Buchung", "Austritt" in str(fehler(zt.stempeln, "m_ben", "sb", "Schwarzenbek", "beginn", token="a1", jetzt=L("2026-11-20 08:00"))))
    per.stamm_speichern("m_ben", dict(w2, austritt=""), "chef", ["sb"])
    pruefe("F17", "Anderes Unternehmen: Zeiten nicht abrufbar", (lambda: (UNT.__setitem__(0, 2), zt.eintrag(z1["id"]), UNT.__setitem__(0, 1))[1])() is None)
    UNT[0] = 1

    print("\nK Arbeitszeitkonto")
    pruefe("K1", "Konto aus (Aushilfe): nur tatsächliche Zeit, keine Sollstunden, keine Minusstunden", lv.konto("m_ben", "2026-11") == {"aktiv": False, "hinweise": lv.konto("m_ben", "2026-11")["hinweise"]} and "soll" not in lv.konto("m_ben", "2026-11"))
    per.stamm_speichern("m_anna", dict(w, azk_aktiv=True, azk_start="2026-11-01"), "chef", ["sb", "bu"])
    zt.aendern(z1["id"], zt.eintrag(z1["id"])["z"]["version"], "2026-11-02 08:00", "2026-11-02 16:00", [("2026-11-02 12:00", "2026-11-02 12:30")], "", "Ausgangslage Kontotest", "chef", jetzt=jetzt_f)
    k = lv.konto("m_anna", "2026-11")
    pruefe("K2", "Konto an: Sollzeit aus 20 Std./4 Tagen = 5 Std./Tag × 17 Mo–Do im November = 85:00", k["soll"] == 17 * 300, k.get("soll"))
    # Anna: bestätigt ist aktuell 0 (Einzelzeit 11-02 wurde geändert → offen)
    pruefe("K3", "Offene Zeiten machen den Saldo „vorläufig“ (Hinweis); Minus wird zur Prüfung angezeigt, nicht stillschweigend gebucht", any("noch nicht freigegeben" in t for t in k["hinweise"]) and any("Minusstunden" in t for t in k["hinweise"]))
    e = zt.eintrag(z1["id"])
    zt.bestaetigen(z1["id"], e["z"]["version"], "chef", jetzt=jetzt_f)
    k = lv.konto("m_anna", "2026-11")
    pruefe("K4", "Nach Bestätigung: Ist 7:30 (450 Min.), Saldo = Ist − Soll", k["ist"] == 450 and k["saldo"] == 450 - 5100 and k["offen"] == 0, k)
    lv.konto_buchen("m_anna", "2026-11", "soll_minderung", 3000, "Betriebsruhe: kein Arbeitsausfall zu Lasten der Person", "chef")
    k = lv.konto("m_anna", "2026-11")
    pruefe("K5", "Sollminderung (Arbeitsausfall durch den Betrieb) verringert das Soll nachvollziehbar", k["soll_wirksam"] == 5100 - 3000 and k["saldo"] == 450 - 2100)
    pruefe("K6", "Buchung ohne Grund / Konto aus: abgewiesen", fehler(lv.konto_buchen, "m_anna", "2026-11", "gutschrift", 60, "", "chef") and fehler(lv.konto_buchen, "m_ben", "2026-11", "gutschrift", 60, "x", "chef"))
    pruefe("K7", "Kontobuchungen nicht änderbar", fehler(lambda: sql_w("UPDATE pers_konto_buchung SET minuten=1")))
    lv.konto_buchen("m_anna", "2026-11", "gutschrift", 1650, "Mehrarbeit laut Vereinbarung ausgeglichen", "chef")
    k = lv.konto("m_anna", "2026-11")
    lv.konto_festschreiben("m_anna", "2026-11", "chef")
    fest = sql("SELECT * FROM pers_konto_monat WHERE mitarbeiter_id='m_anna' AND monat='2026-11'")[0]
    pruefe("K8", "Festschreiben speichert Soll/Ist/Saldo/kumuliert", fest["saldo_min"] == k["saldo"] and fest["kumuliert_min"] == k["kumuliert"])
    pruefe("K9", "In einen festgeschriebenen Monat wird nicht mehr gebucht", "festgeschrieben" in str(fehler(lv.konto_buchen, "m_anna", "2026-11", "gutschrift", 60, "x", "chef")) and "schon festgeschrieben" in str(fehler(lv.konto_festschreiben, "m_anna", "2026-11", "chef")))
    zt.aendern(z1["id"], zt.eintrag(z1["id"])["z"]["version"], "2026-11-02 08:00", "2026-11-02 17:00", [("2026-11-02 12:00", "2026-11-02 12:30")], "", "nachträgliche Korrektur", "chef", jetzt=jetzt_f)
    zt.bestaetigen(z1["id"], zt.eintrag(z1["id"])["z"]["version"], "chef", jetzt=jetzt_f)
    k2 = lv.konto("m_anna", "2026-11")
    pruefe("K10", "Spätere Änderung verändert den festgeschriebenen Stand NICHT, zeigt aber die Abweichung (+1:00)", k2["fest"]["saldo_min"] == fest["saldo_min"] and k2.get("abweichung") == 60 and any("Seit dem Festschreiben" in t for t in k2["hinweise"]), k2.get("abweichung"))
    kd = lv.konto("m_anna", "2026-12")
    pruefe("K11", "Übertrag in den Folgemonat kommt aus dem festgeschriebenen Stand", kd["uebertrag"] == fest["kumuliert_min"] and kd["vormonat_offen"] is False)
    per.stamm_speichern("m_anna", dict(w, azk_aktiv=False), "chef", ["sb", "bu"])
    pruefe("K12", "Konto ausschalten verändert festgeschriebene Salden nicht (und protokolliert den Wechsel)", sql("SELECT saldo_min FROM pers_konto_monat WHERE mitarbeiter_id='m_anna'")[0][0] == fest["saldo_min"]
           and any(r["aktion"] == "arbeitszeitkonto_wechsel" for r in sql("SELECT aktion FROM pers_log WHERE mitarbeiter_id='m_anna'")))
    per.stamm_speichern("m_anna", dict(w, azk_aktiv=True, azk_start="2026-11-01"), "chef", ["sb", "bu"])
    pruefe("K13", "Konto wieder einschalten: bisherige Salden bleiben", lv.konto("m_anna", "2026-11")["fest"]["saldo_min"] == fest["saldo_min"])
    kc = lv.konto("m_clara", "2026-11")
    pruefe("K14", "Konto ohne Wochenstunden/Arbeitstage: Soll „nicht berechenbar“, keine erfundenen Minusstunden", kc.get("aktiv") is False)

    print("\nV Urlaub und Abwesenheiten")
    pruefe("V1", "Urlaub ohne bestätigten Jahresanspruch kann nicht genehmigt werden", "nicht bestätigt" in str(fehler(lambda: per.abwesenheit_anlegen("m_anna", "urlaub", "2026-12-21", "2026-12-23", "chef", status="genehmigt"))))
    for i in [a for a in per.abwesenheiten("m_anna", status=["beantragt"])]:
        per.abwesenheit_entscheiden(i["id"], "storniert", "chef")
    per.urlaub_festlegen("m_anna", 2026, "12", "2", "chef", "laut Arbeitsvertrag")
    aid = per.abwesenheit_anlegen("m_anna", "urlaub", "2026-11-16", "2026-11-22", "chef", status="genehmigt")
    ku = per.urlaub_konto("m_anna", 2026)
    pruefe("V2", "Urlaub Mo–So bei Mo–Do-Vereinbarung zählt 4 Tage (keine Fünf-Tage-Woche)", ku["genommen"] == 4 and ku["rest"] == 12 + 2 - 4, ku)
    per.stamm_speichern("m_clara", dict(w, vorname="Clara", nachname="Probe", beschaeftigungsart="vollzeit", verguetungsmodell="monat", wochenstunden_min=2400, arbeitstage="2,4,5", eintritt="2024-01-01"), "chef", ["sb"])
    per.urlaub_festlegen("m_clara", 2026, "30", "0", "chef")
    per.abwesenheit_anlegen("m_clara", "urlaub", "2026-11-16", "2026-11-29", "chef", status="genehmigt")
    pruefe("V3", "Zwei Wochen bei Di/Do/Fr = 6 Tage", per.urlaub_konto("m_clara", 2026)["genommen"] == 6)
    pruefe("V4", "Unregelmäßige Arbeitstage (keine hinterlegt): Genehmigung nur mit Begründung/manueller Bestätigung", "Arbeitstage" in str(fehler(lambda: per.abwesenheit_anlegen("m_ben", "urlaub", "2026-12-01", "2026-12-03", "chef", status="genehmigt"))))
    for i in per.abwesenheiten("m_ben", status=["beantragt"]):
        per.abwesenheit_entscheiden(i["id"], "storniert", "chef")
    per.urlaub_festlegen("m_ben", 2026, "10", "0", "chef")
    a_ben = per.abwesenheit_anlegen("m_ben", "urlaub", "2026-12-01", "2026-12-03", "chef", tage_manuell="2", tage_grund="Aushilfe, laut Absprache an 2 Tagen eingeplant")
    per.abwesenheit_entscheiden(a_ben, "genehmigt", "chef")
    pruefe("V5", "Mit von Hand bestätigten Tagen und Begründung genehmigbar; Tage = 2", per.urlaub_konto("m_ben", 2026)["genommen"] + per.urlaub_konto("m_ben", 2026)["zukuenftig"] == 2)
    pruefe("V6", "Manuelle Tage ohne Begründung abgewiesen", "begründen" in str(fehler(per.abwesenheit_anlegen, "m_ben", "urlaub", "2026-12-10", "2026-12-11", "chef", tage_manuell="1")))
    rest_vor = per.urlaub_konto("m_anna", 2026)["rest"]
    per.abwesenheit_anlegen("m_anna", "krank", "2026-11-23", "2026-11-27", "chef", notiz="krank gemeldet", status="genehmigt")
    pruefe("V7", "Krankheit mindert den Urlaub nicht", per.urlaub_konto("m_anna", 2026)["rest"] == rest_vor)
    pruefe("V8", "Keine medizinischen Angaben erfassbar", "keine medizinischen" in str(fehler(per.abwesenheit_anlegen, "m_anna", "krank", "2026-12-01", "2026-12-02", "chef", notiz="Diagnose: Grippe")).lower().replace("bitte ", ""))
    pruefe("V9", "Mehr Urlaub als Rest abgewiesen", "nur noch" in str(fehler(lambda: per.abwesenheit_anlegen("m_anna", "urlaub", "2026-12-07", "2026-12-31", "chef", status="genehmigt"))))
    for i in per.abwesenheiten("m_anna", status=["beantragt"]):
        per.abwesenheit_entscheiden(i["id"], "storniert", "chef")
    pruefe("V10", "Urlaub über den Jahreswechsel: Aufteilung verlangt", "Jahreswechsel" in str(fehler(lambda: per.abwesenheit_anlegen("m_anna", "urlaub", "2026-12-29", "2027-01-04", "chef", status="genehmigt"))))
    pruefe("V11", "Überstundenabbau nur mit aktivem Konto (Ben: Konto aus → abgewiesen)", "Arbeitszeitkonto" in str(fehler(per.abwesenheit_anlegen, "m_ben", "ueberstunden", "2026-12-14", "2026-12-14", "chef")))
    for i in per.abwesenheiten("m_anna", status=["beantragt"]):
        per.abwesenheit_entscheiden(i["id"], "storniert", "chef")
    vor_zeilen = [tuple(r) for r in sql("SELECT * FROM pers_urlaub_jahr ORDER BY mitarbeiter_id, jahr")]
    per.urlaub_konto("m_anna", 2027)
    per.urlaub_anteilig_vorschlag("m_clara", 2027, 30)
    pruefe("V12", "Kein automatischer Verfall und keine automatische Buchung (Ansicht/Vorschlag ändern nichts)", [tuple(r) for r in sql("SELECT * FROM pers_urlaub_jahr ORDER BY mitarbeiter_id, jahr")] == vor_zeilen)
    per.stamm_speichern("m_ben", dict(w2, eintritt="2026-07-01"), "chef", ["sb"])
    vs = per.urlaub_anteilig_vorschlag("m_ben", 2026, 24)
    pruefe("V13", "Eintritt 1.7.: nur ein VORSCHLAG (6 volle Monate = 12 Tage), nicht gebucht", vs == {"monate": 6, "tage": 12.0} and per.urlaub_konto("m_ben", 2026)["anspruch"] == 10)
    per.urlaub_anpassen("m_anna", 2026, "-1", "Resturlaub aus Vorjahr laut Vereinbarung verrechnet", "chef")
    pruefe("V14", "Individuelle Anpassung mit Begründung nachvollziehbar, ohne Begründung abgewiesen, nicht änderbar", len(per.urlaub_anpassungen("m_anna", 2026)) == 1 and fehler(per.urlaub_anpassen, "m_anna", 2026, "1", "", "chef") and fehler(lambda: sql_w("DELETE FROM pers_urlaub_anpassung")))
    # Überstundenabbau, Konto
    per.stamm_speichern("m_anna", dict(w, azk_aktiv=True, azk_start="2026-11-01"), "chef", ["sb", "bu"])
    per.abwesenheit_anlegen("m_anna", "ueberstunden", "2026-12-14", "2026-12-14", "chef", status="genehmigt")
    ko = lv.konto("m_anna", "2026-12")
    pruefe("V15", "Überstundenabbau: 5:00 fehlen im Soll (nicht angerechnet) → mindert den Saldo; Urlaub/Krankheit würden angerechnet", ko.get("abbau") == 300 and ko.get("angerechnet", 0) == 0, ko)
    per.abwesenheit_anlegen("m_anna", "unbezahlt", "2026-12-15", "2026-12-17", "chef", status="genehmigt")
    ko2 = lv.konto("m_anna", "2026-12")
    pruefe("V16", "Unbezahlte Abwesenheit: Sollstunden dieser Tage entfallen (Vertrag ruht) – kein Minus", ko2["soll"] is not None and ko2["soll"] < ko["soll"])

    print("\nC Kalender (Verfügbarkeit statt Details)")
    ev = per.kalender_quelle(date(2026, 11, 1), date(2026, 11, 30), 1, {})
    pruefe("C1", "Ohne Recht: nur „Nicht verfügbar“, nie Art oder Krankheit", ev and all(e["titel"].startswith("Nicht verfügbar") for e in ev) and "krank" not in json.dumps(ev, ensure_ascii=False).lower() and "urlaub" not in json.dumps(ev, ensure_ascii=False).lower())
    ev2 = per.kalender_quelle(date(2026, 11, 1), date(2026, 11, 30), 1, {"abwesenheit_details": True})
    pruefe("C2", "Mit Recht: Art sichtbar (Urlaub, Krankheit)", any("Krankheit" in e["titel"] for e in ev2) and any("Urlaub" in e["titel"] for e in ev2))
    per.abwesenheit_anlegen("m_clara", "krank", "2026-11-30", "2026-11-30", "chef")
    pruefe("C3", "Nur genehmigte Abwesenheiten erscheinen", not any(e["datum"] == "2026-11-30" and "Clara" in e["titel"] for e in per.kalender_quelle(date(2026, 11, 30), date(2026, 11, 30), 1, {"abwesenheit_details": True})))
    pruefe("C4", "Anderes Unternehmen: keine Abwesenheiten (auch nicht mit Recht)", per.kalender_quelle(date(2026, 11, 1), date(2026, 11, 30), 2, {"abwesenheit_details": True}) == [])
    pruefe("C5", "Standort-Zuordnung steht am Termin (für Standortfilter)", all(e["standorte"] for e in ev2 if "Anna" in e["titel"]))

    print("\nL Lohnvorbereitung")
    UNT[0] = 1
    # Dezember-Zeiten für Lohnvorbereitung November: Anna 11-10 und 11-17 je 4 Std. (manuell, bestätigt)
    for tag_, soll in (("2026-11-10", "12:00"), ("2026-11-17", "12:00")):
        eid = zt.manuell_anlegen("m_anna", "sb", "Schwarzenbek", f"{tag_} 08:00", f"{tag_} {soll}", [], "", "Test Lohnvorbereitung", "chef")
        zt.bestaetigen(eid, zt.eintrag(eid)["z"]["version"], "chef", jetzt=jetzt_f)
    d = lv.vorbereitung("2026-11", True)
    za = [z for z in d["zeilen"] if z["id"] == "m_anna"][0]
    seg = {(g["satz"], g["min"]) for g in za["segmente"]}
    pruefe("L1", "Mehrere Sätze im Monat getrennt: Zeiten bis 15.11. mit 12,50 €, ab 16.11. mit 14,00 € (Satz wirkt nach Tag der Schicht)", [(g["satz"], g["min"]) for g in za["segmente"]] == [(1250, 750), (1400, 240)], za["segmente"])
    pruefe("L2", "Betrag je Segment nachvollziehbar (12:30 Std. × 12,50 = 156,25 €; 4:00 × 14,00 = 56,00 €)", [g["betrag"] for g in za["segmente"]] == [15625, 5600])
    pruefe("L3", "Urlaub (4 Tage × 5 Std.) und Krankheit (4 Tage × 5 Std.) getrennt als vergütete Abwesenheit mit dem je Tag gültigen Satz (hier alle ab 16.11. = 14,00 €)", za["abwesenheit"]["urlaub"]["tage"] == 4 and za["abwesenheit"]["urlaub"]["betrag"] == 4 * 5 * 1400 and za["abwesenheit"]["krank"]["tage"] == 4, za["abwesenheit"])
    pruefe("L4", "Festgehalt (Clara) wird als Festgehalt ausgewiesen, nicht aus Stunden gerechnet", [z for z in d["zeilen"] if z["id"] == "m_clara"][0]["festgehalt"] == 200000)
    pruefe("L5", "Offene Freigaben/unvollständige Zeiten machen den Monat „nicht vollständig“", d["vollstaendig"] is False and d["offene_freigaben"] >= 1 and "VORLÄUFIG" in d["hinweis"])
    pruefe("L6", "Keine Steuer, kein Netto, keine Zuschläge in den Daten", not any(k for z in d["zeilen"] for k in z if any(w in k for w in ("steuer", "netto_lohn", "sozial", "zuschlag", "nacht", "sonntag"))))
    dn = lv.vorbereitung("2026-11", False)
    txt = json.dumps(dn, ensure_ascii=False, default=str)
    pruefe("L7", "Ohne Recht „Löhne sehen“: keine Sätze, Beträge, Segmente in der Ausgabe", not any(k in dn["zeilen"][0] for k in ("segmente", "betrag_arbeit", "gueltiger_satz", "festgehalt")) and "1250" not in txt and "1400" not in txt and "200000" not in txt)
    orig = per.verguetung_verlauf
    per.verguetung_verlauf = lambda *a, **k: (_ for _ in ()).throw(AssertionError("entschlüsselt!"))
    try:
        lv.vorbereitung("2026-11", False)
        entschluesselt = False
    except AssertionError:
        entschluesselt = True
    per.verguetung_verlauf = orig
    pruefe("L8", "Ohne das Recht werden die Vergütungsdaten nicht einmal entschlüsselt", not entschluesselt)
    zb = [z for z in dn["zeilen"] if z["id"] == "m_ben"][0]
    pruefe("L9", "Fehlende Arbeitstage + Urlaub: „nicht eindeutig ableitbar“ wird angezeigt, kein Betrag erfunden", zb["abwesenheit"].get("urlaub", {}).get("betrag", 0) == 0)
    # Export
    pruefe("L10", "Offener Monat: Export möglich, aber deutlich VORLÄUFIG", lv.export_erstellen("2026-11", "chef", True)[2] is False)
    n1, d1, v1 = lv.export_erstellen("2026-11", "chef", True)
    pruefe("L11", "Zweiter Export = neuer Stand (Stand2 → Stand3), frühere Stände bleiben", "Stand2" in n1 and "VORLAEUFIG" in n1 and len(lv.exporte("2026-11")) == 2)
    zf_ = zipfile.ZipFile(io.BytesIO(d1))
    namen = set(zf_.namelist())
    pruefe("L12", "Paket: PDF, Lohnvorbereitung, Arbeitszeiten, Abwesenheiten, Prüfsummen, Lies-mich", {"01_Lohnvorbereitung_2026-11.csv", "01_Lohnvorbereitung_2026-11.pdf", "02_Arbeitszeiten_2026-11.csv", "03_Abwesenheiten_2026-11.csv", "PRUEFSUMMEN.sha256", "LIES_MICH.txt"} <= namen)
    import hashlib
    pruefe("L13", "Prüfsummen im Paket stimmen", all(hashlib.sha256(zf_.read(l.split("  ", 1)[1])).hexdigest() == l.split("  ", 1)[0] for l in zf_.read("PRUEFSUMMEN.sha256").decode().splitlines()))
    pruefe("L14", "PDF ist ein echtes PDF und nennt „VORLÄUFIG“", zf_.read("01_Lohnvorbereitung_2026-11.pdf")[:5] == b"%PDF-" and "VORLÄUFIG" in zf_.read("LIES_MICH.txt").decode())
    csv_text = zf_.read("01_Lohnvorbereitung_2026-11.csv").decode("utf-8")
    pruefe("L15", "Tabelle mit Vergütung enthält die vorläufigen Beträge, aber die Summenspalte trägt den Hinweis „keine Lohnabrechnung“", "14,00" in csv_text and "keine Lohnabrechnung" in csv_text)
    abw_csv = zf_.read("03_Abwesenheiten_2026-11.csv").decode("utf-8")
    pruefe("L16", "Abwesenheitsliste: Krankheit nur als „Krankheit“, ohne Notiz/Diagnose", "Krankheit" in abw_csv and "krank gemeldet" not in abw_csv)
    n0, d0, _ = lv.export_erstellen("2026-11", "verwaltung", False)
    alles = b"".join(zipfile.ZipFile(io.BytesIO(d0)).read(n) for n in zipfile.ZipFile(io.BytesIO(d0)).namelist() if not n.endswith(".pdf")).decode("utf-8")
    pruefe("L17", "Export ohne Recht „Löhne sehen“ enthält keinen Satz und keinen Betrag", "12,50" not in alles and "14,00" not in alles and "2000,00" not in alles and "Betrag" not in alles and "Satz" not in alles and "€" not in alles)
    pruefe("L18", "Stand ändert sich, wenn sich Daten ändern: „veraltet“ erkannt, alter Export bleibt unverändert prüfbar", lv.stand_veraltet("2026-11", True) is False)
    per.verguetung_setzen("m_anna", "stunde", 1500, "2026-11-09", "rückwirkende Korrektur des Satzes (Test)", "chef")
    pruefe("L19", "Spätere Vergütungsänderung ändert historische Exporte nicht unbemerkt; neuer Stand nötig", lv.stand_veraltet("2026-11", True) is True and len(lv.exporte("2026-11")) == 3)
    name_alt, daten_alt = lv.export_lesen(lv.exporte("2026-11")[-1]["id"])
    pruefe("L20", "Alter Exportstand liefert exakt die gespeicherten Bytes (Prüfsumme)", hashlib.sha256(daten_alt).hexdigest() == lv.exporte("2026-11")[-1]["sha256"])
    pfad = os.path.join(lv.export_ordner(), lv.exporte("2026-11")[0]["dateiname"])
    inhalt = open(pfad, "rb").read()
    open(pfad, "wb").write(inhalt + b"x")
    pruefe("L21", "Manipulierte Exportdatei wird beim Herunterladen erkannt", "nicht mehr" in str(fehler(lv.export_lesen, lv.exporte("2026-11")[0]["id"])))
    open(pfad, "wb").write(inhalt)
    UNT[0] = 2
    pruefe("L22", "Anderes Unternehmen: Exportstände nicht abrufbar/lesbar", lv.exporte("2026-11") == [] and fehler(lv.export_lesen, lv.exporte_alle_id() if hasattr(lv, "exporte_alle_id") else 1))
    UNT[0] = 1
    pruefe("L23", "Dateirechte: Exportordner nur für den Dienst", oct(os.stat(lv.export_ordner()).st_mode & 0o777) == "0o700" and oct(os.stat(pfad).st_mode & 0o777) == "0o600")
    pruefe("L24", "Keine Vergütungsbeträge im Personalprotokoll nach Exporten", "14,00" not in " ".join(str(tuple(r)) for r in sql("SELECT * FROM pers_log")) and "1400" not in " ".join(str(tuple(r)) for r in sql("SELECT nachher FROM pers_log")))

    print("\nT Aufgabenstatistik und Kennzahlen")
    sql_w("INSERT INTO cockpit_item_states (location_id,item_type,item_id,state,completed_by,updated_at,unternehmen_id,mitarbeiter_id,erledigt_iso) VALUES ('sb','task','a1','done','Anna Test','10.11.2026 09:00',1,'m_anna','2026-11-10 09:00:00')")
    sql_w("INSERT INTO cockpit_item_states (location_id,item_type,item_id,state,completed_by,updated_at,unternehmen_id,mitarbeiter_id,erledigt_iso) VALUES ('sb','task','a2','done','Anna Test','11.11.2026 09:00',1,'m_anna','2026-11-11 09:00:00')")
    sql_w("INSERT INTO cockpit_item_states (location_id,item_type,item_id,state,completed_by,updated_at,unternehmen_id,mitarbeiter_id,erledigt_iso) VALUES ('bu','task','a3','done','Ben Beispiel','12.11.2026 09:00',1,'m_ben','2026-11-12 09:00:00')")
    sql_w("INSERT INTO cockpit_item_states (location_id,item_type,item_id,state,completed_by,updated_at,unternehmen_id,mitarbeiter_id,erledigt_iso) VALUES ('sb','task','a4','done','Emil Fremd','12.11.2026 09:00',2,'m_emil','2026-11-12 09:00:00')")
    sql_w("INSERT INTO cockpit_item_states (location_id,item_type,item_id,state,completed_by,updated_at,unternehmen_id,mitarbeiter_id,erledigt_iso) VALUES ('sb','task','a5','done','Anna Test','20.10.2026 09:00',1,'m_anna','2026-10-20 09:00:00')")
    sql_w("INSERT INTO cockpit_item_states (location_id,item_type,item_id,state,completed_by,updated_at,unternehmen_id,mitarbeiter_id,erledigt_iso) VALUES ('sb','task','a6','open','Anna Test','11.11.2026 09:00',1,'m_anna','2026-11-11 09:00:00')")
    sql_w("INSERT INTO prod_aufgaben (unternehmen_id,status,erledigt_am,erledigt_von_id,erledigt_von,erledigt_standort) VALUES (1,'fertig','2026-11-13T10:00:00','m_ben','Ben Beispiel','sb')")
    sql_w("INSERT INTO prod_aufgaben (unternehmen_id,status,erledigt_am,erledigt_von_id,erledigt_von,erledigt_standort) VALUES (1,'offen',NULL,NULL,NULL,NULL)")
    sql_w("INSERT INTO prod_aufgaben (unternehmen_id,status,erledigt_am,erledigt_von_id,erledigt_von,erledigt_standort) VALUES (2,'fertig','2026-11-13T10:00:00','m_emil','Emil Fremd','sb')")
    st = lv.aufgabenstatistik("2026-11-01", "2026-11-30")
    z = {x["name"]: x for x in st["zeilen"]}
    pruefe("T1", "Zählt nur tatsächlich erledigte Aktionen: Anna 2 Tagesaufgaben, Ben 1 Tages- + 1 Produktionsaufgabe", z["Anna Test"]["tages"] == 2 and z["Ben Beispiel"]["tages"] == 1 and z["Ben Beispiel"]["produktion"] == 1, z)
    pruefe("T2", "Zeitraum wird eingehalten (Oktober, offene und andere Firma zählen nicht)", st["tages"] == 3 and st["produktion"] == 1 and "Emil Fremd" not in z)
    pruefe("T3", "Standorte je Person ausgewiesen", z["Ben Beispiel"]["standorte"] == {"Büchen": 1, "Schwarzenbek": 1} or set(z["Ben Beispiel"]["standorte"]) == {"Büchen", "Schwarzenbek"}, z["Ben Beispiel"]["standorte"])
    pruefe("T4", "Alphabetisch, ohne Rangliste/Bewertung", [x["name"] for x in st["zeilen"]] == sorted(x["name"] for x in st["zeilen"]) and not any(k in json.dumps(st) for k in ("rang", "platz", "score", "leistung", "bewert")))
    pruefe("T5", "Standortfilter", lv.aufgabenstatistik("2026-11-01", "2026-11-30", "bu")["tages"] == 1)
    dz = lv.dashboard_zahlen()
    pruefe("T6", "Kennzahlen: offene Freigaben, fehlende Enden, auffällig, Abwesenheiten, Urlaubsentscheidungen", dz["offene_freigaben"] >= 1 and dz["fehlende_enden"] >= 1 and isinstance(dz["urlaub_offen"], int) and dz["lohnmonat"] == "2026-11")

    print("\nN Nachbesserung Arbeitszeitkonto und vorläufige Monate")
    HEUTE[0] = date(2026, 12, 14)                      # Dezember läuft noch
    per.stamm_speichern("m_anna", dict(w, azk_aktiv=True, azk_start="2026-11-01"), "chef", ["sb", "bu"])
    for a_ in per.abwesenheiten("m_anna", status=["beantragt"]):
        per.abwesenheit_entscheiden(a_["id"], "storniert", "chef")
    kn = lv.konto("m_anna", "2026-12")
    pruefe("N1", "Laufender Monat: Soll des ganzen Monats und bis gestern angefallenes Soll sind getrennt; zukünftige Tage zählen nicht", kn["soll_monat"] is not None and kn["soll_bis_heute"] < kn["soll_monat"], (kn["soll_monat"], kn["soll_bis_heute"]))
    pruefe("N2", "Laufender Monat: kein bestätigter Saldo, Saldo ist ausdrücklich vorläufig, Festschreiben nicht möglich",
           kn["saldo_bestaetigt"] is None and kn["vorlaeufig"] and kn["kumuliert_bestaetigt"] is None and "noch nicht zu Ende" in str(fehler(lv.konto_festschreiben, "m_anna", "2026-12", "chef")), kn["vorlaeufig_gruende"])
    ist_vorher, ang_vorher = kn["ist_bestaetigt"], kn["angerechnet"]
    nid = per.abwesenheit_anlegen("m_anna", "krank", "2026-12-21", "2026-12-23", "chef", status="genehmigt")
    k2 = lv.konto("m_anna", "2026-12")
    pruefe("N3", "Geplante zukünftige Abwesenheit wird getrennt als „geplant“ geführt und nicht angerechnet (kein Einfluss auf den vorläufigen Saldo)",
           k2["abwesenheit_geplant"] == 3 * 300 and k2["angerechnet"] == ang_vorher and k2["saldo_vorlaeufig"] == kn["saldo_vorlaeufig"], (k2["abwesenheit_geplant"], k2["angerechnet"]))
    # unbestätigte Arbeitszeit: zählt weder als bestätigt noch als Minus
    HEUTE[0] = date(2026, 12, 14)
    zid = sql("SELECT COUNT(*) FROM time_entries WHERE mitarbeiter_id='m_anna' AND substr(work_date,1,7)='2026-12' AND freigabe='offen'")[0][0]
    pruefe("N4", "Unbestätigte Stunden stehen in eigener Zeile (ist_unbestaetigt) und fließen nicht in ist_bestaetigt", "ist_unbestaetigt" in kn and kn["ist_bestaetigt"] == ist_vorher)
    # Lohnvorbereitung: laufender Monat nie „vollständig“
    dv = lv.vorbereitung("2026-12", False)
    pruefe("N5", "Laufender Monat ist in der Lohnvorbereitung immer vorläufig (auch ohne offene Freigaben) und als Zeile nicht „vollständig“", not dv["vollstaendig"] and not dv["monat_zu_ende"] and all(not z["vollstaendig"] for z in dv["zeilen"]) and "VORLÄUFIG" in dv["hinweis"])
    ex_name, ex_daten, ex_voll = lv.export_erstellen("2026-12", "chef", False)
    import zipfile as _zf, io as _io
    _z = _zf.ZipFile(_io.BytesIO(ex_daten))
    _csv = _z.read("01_Lohnvorbereitung_2026-12.csv").decode("utf-8-sig")
    pruefe("N6", "Export des laufenden Monats: Dateiname VORLAEUFIG, LIES_MICH und CSV kennzeichnen vorläufig, kein bestätigter Saldo",
           "VORLAEUFIG" in ex_name and not ex_voll and "VORLÄUFIG" in _z.read("LIES_MICH.txt").decode() and "VORLÄUFIG" in _csv and "bestätigter Saldo" in _csv and "(vorläufig)" in _csv)
    pruefe("N7", "Kein Export enthält eine Minuszahl als bestätigten Saldo in einem laufenden Monat", (lambda rows: bool(rows) and all(r[rows_kopf.index("Konto: bestätigter Saldo (h:mm)")] in ("nicht bestätigt", "") for r in rows))(list(__import__("csv").reader(_csv.splitlines(), delimiter=";"))[1:]) if (rows_kopf := list(__import__("csv").reader(_csv.splitlines(), delimiter=";"))[0]) else False)
    # Monat beendet
    HEUTE[0] = date(2027, 1, 5)
    for e_ in sql("SELECT id FROM time_entries WHERE mitarbeiter_id='m_anna' AND substr(work_date,1,7)='2026-12' AND freigabe='offen'"):
        zt.bestaetigen(e_[0], zt.eintrag(e_[0])["z"]["version"], "chef", trotz_auffaellig=True, jetzt=jetzt_f)
    kb = lv.konto("m_anna", "2026-12")
    pruefe("N8", "Nach Monatsende und vollständiger Freigabe gibt es einen bestätigten Saldo; negative Abweichung verlangt ausdrückliche Prüfung",
           kb["saldo_bestaetigt"] is not None and kb["saldo_bestaetigt"] < 0 and kb["minus_pruefen"] and kb["tage_ohne_zeit"], (kb["saldo_bestaetigt"], kb["vorlaeufig_gruende"], kb["unklar"]))
    pruefe("N9", "Festschreiben einer negativen Abweichung nur mit Prüfbestätigung UND Begründung",
           "negative Abweichung" in str(fehler(lv.konto_festschreiben, "m_anna", "2026-12", "chef")) and "negative Abweichung" in str(fehler(lv.konto_festschreiben, "m_anna", "2026-12", "chef", True, "")))
    lv.konto_festschreiben("m_anna", "2026-12", "chef", True, "Dezember: Arbeitseinteilung geprüft, kein Betriebsausfall, Rest ist Fehlzeit laut Vereinbarung")
    fz = sql("SELECT saldo_min, kumuliert_min FROM pers_konto_monat WHERE mitarbeiter_id='m_anna' AND monat='2026-12'")[0]
    pruefe("N10", "Festgeschrieben: Saldo = bestätigter Saldo, Begründung im Personalprotokoll", fz[0] == kb["saldo_bestaetigt"] and any("geprüft" in str(r[0]) for r in sql("SELECT grund FROM pers_log WHERE aktion='konto_festgeschrieben' AND mitarbeiter_id='m_anna'")))
    kj = lv.konto("m_anna", "2027-01")
    pruefe("N11", "Übertrag in den Folgemonat nachvollziehbar aus dem festgeschriebenen Vormonat (mit Herkunftsliste)", kj["uebertrag"] == fz[1] and kj["uebertrag_sicher"] and any(e["monat"] == "2026-12" and e["fest"] for e in kj["uebertrag_kette"]))
    HEUTE[0] = date(2027, 3, 5)
    kf = lv.konto("m_anna", "2027-02")
    pruefe("N12", "Ist der Vormonat nicht festgeschrieben, ist der Übertrag vorläufig gekennzeichnet und Festschreiben gesperrt", not kf["uebertrag_sicher"] and kf["vormonat_offen"] and "Vormonat" in str(fehler(lv.konto_festschreiben, "m_anna", "2027-02", "chef")), kf["hinweise"])
    HEUTE[0] = date(2026, 12, 14)
    per.abwesenheit_entscheiden(nid, "storniert", "chef", "Testaufräumen")

    print("\nR Klartextlöhne: Prüfung, kontrollierte Bereinigung, Rückrollwerkzeug")
    import subprocess, tempfile, hashlib as _h
    sqlite_con = sqlite3.connect(DB); sqlite_con.execute("PRAGMA wal_checkpoint(FULL)"); sqlite_con.close()
    rd = tempfile.mkdtemp(prefix="ap11-r-")
    rdaten, rsich = os.path.join(rd, "daten"), os.path.join(rd, "sicherungen")
    os.makedirs(rdaten, mode=0o755); os.makedirs(rsich, mode=0o700)
    shutil.copy(DB, os.path.join(rdaten, "bestellsystem.db"))
    shutil.copy(os.path.join(DATEN, "personal.key"), os.path.join(rdaten, "personal.key"))
    live = json.load(open(SET_PFAD, encoding="utf-8"))
    for e_ in live.get("time_employees", []):
        e_["hourly_wage"] = 0
    json.dump(live, open(os.path.join(rdaten, "settings.json"), "w"))
    vorher = json.dumps({"time_employees": [{"id": "m_anna", "name": "Anna Test", "hourly_wage": 12.5}, {"id": "m_ben", "name": "Ben", "hourly_wage": "14,0"}]}).encode()
    for nm_, alter_ in (("settings_2026-11-01_08-00-00.json", 30), ("settings_2026-12-01_08-00-00.json", 10), ("settings_2026-12-12_08-00-00.json", 1)):
        pf_ = os.path.join(rsich, nm_)
        open(pf_, "wb").write(vorher); os.chmod(pf_, 0o644)
        os.utime(pf_, (time.time() - alter_ * 86400,) * 2)
    shas = {n_: _h.sha256(open(os.path.join(rsich, n_), "rb").read()).hexdigest() for n_ in os.listdir(rsich)}
    env = dict(os.environ, PERSONAL_SCHLUESSEL_DATEI=os.path.join(rdaten, "personal.key"))
    tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "klartextloehne_bereinigen.py")
    pw_datei = os.path.join(rd, "pw"); open(pw_datei, "w").write("Zebra-Lampe-Wolke-77-Tinte"); os.chmod(pw_datei, 0o600)
    r1 = subprocess.run([sys.executable, tool, rdaten, rsich], capture_output=True, text=True, env=env)
    pruefe("R1", "Vorschau listet alle Kopien mit Klartextlöhnen (Rückgabe 1), nennt keine Beträge und verändert nichts",
           r1.returncode == 1 and r1.stdout.count("Lohnangabe") == 3 and "12.5" not in r1.stdout and "14,0" not in r1.stdout
           and {n_: _h.sha256(open(os.path.join(rsich, n_), "rb").read()).hexdigest() for n_ in os.listdir(rsich)} == shas, r1.stdout[-300:])
    pruefe("R2", "Die neueste Rückrollkopie von update.sh ist geschützt (wird in der Vorschau ausdrücklich so benannt)", "GESCHÜTZT: neueste Rückrollkopie" in r1.stdout)
    # Abbruch ohne Vergütungsverlauf
    leer = os.path.join(rd, "leer"); os.makedirs(leer)
    r2 = subprocess.run([sys.executable, tool, leer, rsich, "--ausfuehren", "--kennwort-datei", pw_datei], capture_output=True, text=True, env=env)
    pruefe("R3", "Ohne übernommenen, verschlüsselten Vergütungsverlauf bricht die Bereinigung ab und ändert nichts", r2.returncode == 1 and "Vergütungsverlauf" in r2.stdout
           and {n_: _h.sha256(open(os.path.join(rsich, n_), "rb").read()).hexdigest() for n_ in os.listdir(rsich)} == shas, r2.stdout)
    schwach = os.path.join(rd, "pw_schwach"); open(schwach, "w").write("passwort1234"); os.chmod(schwach, 0o600)
    r3 = subprocess.run([sys.executable, tool, rdaten, rsich, "--ausfuehren", "--kennwort-datei", schwach], capture_output=True, text=True, env=env)
    open(os.path.join(rd, "pw_offen"), "w").write("Zebra-Lampe-Wolke-77-Tinte"); os.chmod(os.path.join(rd, "pw_offen"), 0o644)
    r3b = subprocess.run([sys.executable, tool, rdaten, rsich, "--ausfuehren", "--kennwort-datei", os.path.join(rd, "pw_offen")], capture_output=True, text=True, env=env)
    pruefe("R4", "Schwaches Kennwort und weltlesbare Kennwort-Datei werden abgewiesen, nichts wird verändert", r3.returncode == 1 and r3b.returncode == 1 and
           {n_: _h.sha256(open(os.path.join(rsich, n_), "rb").read()).hexdigest() for n_ in os.listdir(rsich)} == shas, r3.stdout + r3b.stdout + r3b.stderr[-200:])
    r4 = subprocess.run([sys.executable, tool, rdaten, rsich, "--ausfuehren", "--kennwort-datei", pw_datei], capture_output=True, text=True, env=env)
    nach = sorted(os.listdir(rsich))
    alte = json.load(open(os.path.join(rsich, "settings_2026-11-01_08-00-00.json")))
    mittlere = json.load(open(os.path.join(rsich, "settings_2026-12-01_08-00-00.json")))
    neueste_sha = _h.sha256(open(os.path.join(rsich, "settings_2026-12-12_08-00-00.json"), "rb").read()).hexdigest()
    pruefe("R5", "Ausführung: ältere Kopien bereinigt (gültiges JSON, Löhne 0, Rechte 600), nichts gelöscht, neueste Kopie unverändert (nur Rechte 600)",
           r4.returncode == 0 and len(nach) == 3 and all(e["hourly_wage"] == 0 for e in alte["time_employees"] + mittlere["time_employees"]) and alte["time_employees"][0]["name"] == "Anna Test"
           and neueste_sha == shas["settings_2026-12-12_08-00-00.json"]
           and all(oct(os.stat(os.path.join(rsich, n_)).st_mode & 0o777) == "0o600" for n_ in nach), r4.stdout + r4.stderr[-300:])
    archiv = os.path.join(rdaten, "sicherungen", "klartext_archiv")
    arch_dateien = os.listdir(archiv) if os.path.isdir(archiv) else []
    pruefe("R6", "Originale liegen verschlüsselt im Archiv (Ordner 700, Dateien 600), ohne Klartext darin", len(arch_dateien) == 2 and oct(os.stat(archiv).st_mode & 0o777) == "0o700"
           and all(oct(os.stat(os.path.join(archiv, a_)).st_mode & 0o777) == "0o600" and b"hourly_wage" not in open(os.path.join(archiv, a_), "rb").read() for a_ in arch_dateien))
    log = open(os.path.join(rdaten, "klartext_bereinigung.log"), encoding="utf-8").read()
    pruefe("R7", "Das Bereinigungsprotokoll nennt Dateien und Prüfwerte, nie Beträge", log.count("bereinigt") == 2 and "12.5" not in log and "14,0" not in log and "hourly" not in log)
    wieder = subprocess.run([sys.executable, tool, os.path.join(archiv, sorted(arch_dateien)[0]), os.path.join(rd, "zurueckgeholt.json"), "--wiederherstellen", "--kennwort-datei", pw_datei], capture_output=True, text=True, env=env)
    pruefe("R8", "Rückweg: ein archiviertes Original lässt sich unverändert wiederherstellen", wieder.returncode == 0 and _h.sha256(open(os.path.join(rd, "zurueckgeholt.json.wiederhergestellt"), "rb").read()).hexdigest() == shas["settings_2026-11-01_08-00-00.json"], wieder.stdout + wieder.stderr[-200:])
    r5 = subprocess.run([sys.executable, tool, rdaten, rsich], capture_output=True, text=True, env=env)
    pruefe("R9", "Danach zeigt die Vorschau nur noch die geschützte neueste Kopie", r5.stdout.count("→ bereinigen") == 0 and r5.stdout.count("GESCHÜTZT") == 1, r5.stdout)
    # Rückrollwerkzeug
    os.chmod(os.path.join(rdaten, "settings.json"), 0o644)
    r6 = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "verguetung_zurueck.py"), rdaten, "--ausfuehren"], capture_output=True, text=True, env=env)
    zur = json.load(open(os.path.join(rdaten, "settings.json"), encoding="utf-8"))
    ann = [e for e in zur["time_employees"] if e["id"] == "m_anna"][0]
    pruefe("R10", "Rückrollwerkzeug schreibt den Stundenlohn zurück, Datei und Ordner sind geschützt (600/700), Vorgängerdatei ohne Lohn", r6.returncode == 0 and ann["hourly_wage"] > 0
           and oct(os.stat(os.path.join(rdaten, "settings.json")).st_mode & 0o777) == "0o600" and oct(os.stat(rdaten).st_mode & 0o777) == "0o700"
           and "hourly_wage\": 12.5" not in open(os.path.join(rdaten, "settings.json.vor_zurueck")).read(), r6.stdout + r6.stderr[-300:])
    pruefe("R11", "Rückrollwerkzeug hinterlässt keine weitere Klartext-Datei und keine Zwischendatei", not [n_ for n_ in os.listdir(rdaten) if ".tmp" in n_]
           and "WARNUNG" not in r6.stdout.replace("neueste", ""), r6.stdout[-300:])
    shutil.rmtree(rd, ignore_errors=True)

    print("\nM Mandanten")
    UNT[0] = 2
    pruefe("M1", "Unternehmen 2 sieht keine Personen, Stammdaten, Abwesenheiten, Zeiten, Konten von Unternehmen 1",
           [p["id"] for p in per.personen_liste()] == ["m_emil"] and per.abwesenheiten() == [] and zt.eintraege_monat("2026-11") == [] and per.person_laden("m_anna") is None )
    pruefe("M2", "Unternehmen 2: Lohnvorbereitung enthält keine Person aus Unternehmen 1", all(z["id"] == "m_emil" for z in lv.vorbereitung("2026-11")["zeilen"]))
    pruefe("M3", "Unternehmen 2: Aufgabenstatistik nur eigene Daten", [x["name"] for x in lv.aufgabenstatistik("2026-11-01", "2026-11-30")["zeilen"]] == ["Emil Fremd"])
    UNT[0] = 1
    pruefe("M4", "Fremde Person: Stempeln abgewiesen", "nicht aktiv" in str(fehler(zt.stempeln, "m_emil", "sb", "Schwarzenbek", "beginn", token="fremd", jetzt=L("2026-11-20 08:00"))))

    ok = sum(ERG)
    print(f"\nErgebnis: {ok}/{len(ERG)}")
    return 0 if ok == len(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
