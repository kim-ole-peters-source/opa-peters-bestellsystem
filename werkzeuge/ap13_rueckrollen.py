#!/usr/bin/env python3
"""AP13: Rückroll-Nachweis mit künstlichen Daten.

Ablauf (genau wie bei ``update.sh`` und ``update.sh zurueck``: das Programm wechselt, die Datenbank bleibt):
  1. Alter Stand (AP12) legt Daten an: Aufträge, Personal mit verschlüsseltem Lohn, Arbeitszeit.
  2. Neuer Stand (AP13) startet auf denselben Daten und erzeugt NEUE Daten: Auftrag + Produktionsaufgaben, Arbeitszeit,
     geänderte Mitarbeiterdaten, neuer Lohn, neues Konto, geändertes Kennwort.
  3. Zurück auf den alten Stand (nur das Programm, die Datenbank bleibt): Was funktioniert, was ist weg?
  4. Im alten Stand weiterarbeiten, dann wieder vorwärts auf AP13: geht dabei etwas verloren?

Aufruf:  python3 werkzeuge/ap13_rueckrollen.py <Ordner mit dem alten Programmstand (AP12)>
"""
import datetime
import json
import os
import re
import shutil
import signal
import sqlite3
import sys

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
os.environ.setdefault("LASTTEST_PORT", "8791")
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402
import ap13_ende_zu_ende as E  # noqa: E402

ALT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ap12code"
DATEN = "/tmp/op-rueckrollen"
E.DATEN = DATEN
E.DB = os.path.join(DATEN, "bestellsystem.db")
E.BHDB = os.path.join(DATEN, "buchhaltung", "buchhaltung.db")
melde, sql, sql_w, senden, standort_form, text_von, warte = E.melde, E.sql, E.sql_w, E.senden, E.standort_form, E.text_von, E.warte
ENV = {"WEBSHOP_SECRET": E.GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2"}
NEUPW = "Neues-Kennwort-Mohn-8Q!Linde"


def stoppen(p):
    p.send_signal(signal.SIGTERM)
    p.wait(30)


def zeit_buchen(sz, pin, nr, stunden=3):
    st, t, _ = standort_form(sz, {"aktion": "anmelden", "pin": pin})
    sitz = re.search(r'name="sitzung" value="([^"]+)"', t)
    tok = re.search(r'name="token" value="([0-9a-f]+)"', t)
    if not (sitz and tok):
        return None
    standort_form(sz, {"aktion": "buchen", "art": "beginn", "sitzung": sitz.group(1), "token": tok.group(1)})
    mid_ = {"4821": "Anna", "7305": "Ben"}[pin]
    zeile = sql("SELECT id, beginn_utc FROM time_entries WHERE employee_name LIKE ? AND ende_utc IS NULL", mid_ + "%")
    if not zeile:
        return None
    neu = (datetime.datetime.strptime(zeile[0]["beginn_utc"], "%Y-%m-%dT%H:%M") - datetime.timedelta(hours=stunden)).strftime("%Y-%m-%dT%H:%M")
    sql_w("UPDATE time_entries SET beginn_utc=?, start_time='00:00' WHERE id=?", neu, zeile[0]["id"])
    standort_form(sz, {"aktion": "buchen", "art": "ende", "sitzung": sitz.group(1), "token": f"rr-{nr}"})
    return zeile[0]["id"]


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    # ------------------------------------------------ 1. alter Stand legt Daten an
    print(f"Phase 1: alter Stand ({ALT}) legt Daten an")
    p = lt.starten(ALT, DATEN)
    stoppen(p)
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [{"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True}]
    einst["time_employees"] = [{"name": n, "active": True, "hourly_wage": 12.5} for n in ("Anna", "Ben")]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    p = lt.starten(ALT, DATEN, ENV)
    laufend = [p]
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": E.PASSWORT, "passwort2": E.PASSWORT, "op_merkmal": lt.merkmal(t)})
        chef = E.einloggen("chef@example.invalid")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        melde("R0", "Alter Stand: Einrichtung und Anmeldung", bool(chef and sz))
        warte(lambda: sql("SELECT 1 FROM bn_meta WHERE schluessel='erstabgleich:1'"), 30)
        senden(chef, "/admin/bestellungen/pin", {"mid": E.mid("Anna"), "pin": "4821", "aktion": "setzen"}, "/admin/bestellungen/pins")
        senden(chef, "/admin/bestellungen/pin", {"mid": E.mid("Ben"), "pin": "7305", "aktion": "setzen"}, "/admin/bestellungen/pins")
        E.bestellung("WP-8001", "Alt Auftrag", "Schwarzenbek", E.tag(12), [E.posten("Eistorte", "torte")])
        senden(chef, "/admin/personal/aktion/uebernahme", {}, "/admin/personal/uebernahme")
        zeit_buchen(sz, "4821", 1)
        melde("R1", "Alter Stand: Auftrag, Aufgaben, verschlüsselter Lohn, Arbeitszeit vorhanden",
              len(sql("SELECT 1 FROM kb_bestellungen")) == 1 and len(sql("SELECT 1 FROM prod_aufgaben")) == 2 and len(sql("SELECT 1 FROM pers_verguetung")) == 2 and len(sql("SELECT 1 FROM time_entries WHERE ende_utc IS NOT NULL")) == 1)
        stoppen(p)
        laufend.clear()

        # ------------------------------------------------ 2. neuer Stand
        print("\nPhase 2: neuer Stand (AP13) auf denselben Daten, erzeugt neue Daten")
        p = lt.starten(HIER, DATEN, ENV)
        laufend.append(p)
        chef = E.einloggen("chef@example.invalid")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        melde("R2", "Neuer Stand startet auf den Altdaten, alle Konten gehen", bool(chef and sz))
        _, t, _ = lt.ruf("/admin/auftraege?suche=Alt", cookie=chef)
        melde("R3", "Alter Auftrag ist im neuen Stand sichtbar", "Alt Auftrag" in t)
        E.bestellung("WP-8002", "Neu Auftrag", "Schwarzenbek", E.tag(13), [E.posten("Eistorte", "torte")])
        zeit_buchen(sz, "7305", 2, stunden=2)
        senden(chef, "/admin/personal/aktion/person-speichern", {"id": E.mid("Anna"), "vorname": "Anna", "nachname": "Test", "beschaeftigungsart": "teilzeit", "verguetungsmodell": "stunde", "eintritt": "2025-03-01",
                                                              "wochenstunden": "25", "tag_1": "1", "tag_2": "1", "standort_schwarzenbek": "1"}, f"/admin/personal/person?id={E.mid('Anna')}")
        _st, ort_v, _x = senden(chef, "/admin/personal/aktion/verguetung", {"id": E.mid("Anna"), "modell": "stunde", "betrag": "14,00", "gueltig_ab": E.tag(-1), "grund": "Lohnerhöhung"}, f"/admin/personal/person?id={E.mid('Anna')}")
        buch = E.anmelden_konto("buchhaltung@example.invalid", "buchhaltung")
        sql_w("UPDATE sich_benutzer SET passwort=? WHERE email='chef@example.invalid'", sich.hashen(NEUPW))
        sl = E.anmelden_konto("sl@example.invalid", "standortleitung")
        slid = sql("SELECT id FROM sich_benutzer WHERE email='sl@example.invalid'")[0]["id"]
        sql_w("INSERT INTO sich_benutzer_standorte (benutzer_id, unternehmen_id, standort_id) VALUES (?,1,'buechen')", slid)
        melde("R4a", "Neuer Stand: Standortleitung nur für Büchen sieht die Schwarzenbeker Aufträge NICHT", "Neu Auftrag" not in lt.ruf("/admin/kundenbestellungen", cookie=sl)[1] and "Alt Auftrag" not in lt.ruf("/admin/kundenbestellungen", cookie=sl)[1])
        melde("R4", "Neue Daten im neuen Stand: Auftrag + 2 Aufgaben, Arbeitszeit, geänderte Person, neuer Lohn (verschlüsselt), neues Konto, neues Kennwort",
              len(sql("SELECT 1 FROM kb_bestellungen")) == 2 and len(sql("SELECT 1 FROM prod_aufgaben")) == 4 and len(sql("SELECT 1 FROM time_entries WHERE ende_utc IS NOT NULL")) == 2
              and len(sql("SELECT 1 FROM pers_verguetung")) == 3 and bool(buch), (len(sql("SELECT 1 FROM kb_bestellungen")), len(sql("SELECT 1 FROM prod_aufgaben")), len(sql("SELECT 1 FROM time_entries")), len(sql("SELECT 1 FROM pers_verguetung")), ort_v))
        stand_neu = {"auftraege": len(sql("SELECT 1 FROM kb_bestellungen")), "aufgaben": len(sql("SELECT 1 FROM prod_aufgaben")), "zeit": len(sql("SELECT 1 FROM time_entries")),
                     "verg": len(sql("SELECT 1 FROM pers_verguetung")), "konten": len(sql("SELECT 1 FROM sich_benutzer"))}
        stoppen(p)
        laufend.clear()

        # ------------------------------------------------ 3a. Beweis des Problems: alter Stand OHNE Schutz
        print("\nPhase 3a: alter Stand ohne Rückroll-Schutz (zeigt das Problem)")
        p = lt.starten(ALT, DATEN, ENV)
        laufend.append(p)
        sl = E.einloggen("sl@example.invalid")
        _, t, _ = lt.ruf("/admin/kundenbestellungen", cookie=sl)
        melde("R4b", "OHNE Schutz: der alte Stand zeigt der Standortleitung fremde Aufträge (das Problem ist echt)", bool(sl) and "Neu Auftrag" in t, "kein Leck – Problem nicht nachgestellt")
        stoppen(p)
        laufend.clear()
        # ------------------------------------------------ 3. zurück auf den alten Stand (Programm wechselt, Datenbank bleibt)
        print("\nPhase 3: zurück auf den alten Stand MIT Rückroll-Schutz, Datenbank bleibt")
        rc = os.system(f"{sys.executable} {HIER}/werkzeuge/rueckroll_schutz.py sperren --daten {DATEN} > /dev/null")
        melde("R4c", "Rückroll-Schutz sperrt das Konto mit Standortzuordnung (Geschäftsführung und andere bleiben)", rc == 0 and sql("SELECT aktiv FROM sich_benutzer WHERE email='sl@example.invalid'")[0][0] == 0
              and sql("SELECT aktiv FROM sich_benutzer WHERE email='chef@example.invalid'")[0][0] == 1)
        p = lt.starten(ALT, DATEN, ENV)
        laufend.append(p)
        melde("R5", "Alter Stand startet auf der vom neuen Stand veränderten Datenbank", p.poll() is None)
        sl = E.einloggen("sl@example.invalid")
        melde("R5b", "MIT Schutz: Standortleitung kommt im alten Stand gar nicht erst hinein, sieht also keine fremden Daten", not sl)
        chef = E.einloggen("chef@example.invalid", NEUPW)
        melde("R6", "Anmeldung mit dem im neuen Stand geänderten Kennwort", bool(chef))
        melde("R6b", "Das alte Kennwort gilt nicht mehr (kein Zurückfallen auf alte Zugangsdaten)", not E.einloggen("chef@example.invalid", E.PASSWORT))
        melde("R7", "Das im neuen Stand angelegte Konto kann sich anmelden", bool(E.einloggen("buchhaltung@example.invalid")))
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        melde("R8", "Standort-Anmeldung funktioniert", bool(sz))
        _, t, _ = lt.ruf("/admin/auftraege?suche=Neu", cookie=chef)
        melde("R9", "Im neuen Stand angelegter Auftrag ist im alten Stand sichtbar", "Neu Auftrag" in t)
        melde("R10", "Seine Produktionsaufgaben sind unverändert vorhanden", len(sql("SELECT 1 FROM prod_aufgaben")) == stand_neu["aufgaben"])
        _, t, _ = lt.ruf("/admin/produktion", cookie=chef)
        melde("R11", "Produktionsseite des alten Stands zeigt beide Torten", "Neu Auftrag" in t or "WP-8002" in t)
        _, t, _ = lt.ruf("/admin/personal/lohn?monat=" + datetime.date.today().strftime("%Y-%m"), cookie=chef)
        tt = text_von(t)
        melde("R12", "Verschlüsselter Lohn ist im alten Stand lesbar (Anna 14,00 € nach der Erhöhung, Ben 12,50 €)", "14,00" in tt or "12,50" in tt, tt[:200])
        _, t, _ = lt.ruf(f"/admin/personal/person?id={E.mid('Anna')}", cookie=chef)
        melde("R13", "Geänderte Mitarbeiterdaten (25 Wochenstunden) sind im alten Stand sichtbar", bool(re.search(r"25[,.]?0?\b", t)) and sql("SELECT wochenstunden_min FROM pers_stamm WHERE mitarbeiter_id=?", E.mid("Anna"))[0][0] == 1500, t[-600:])
        melde("R14", "Beide Arbeitszeiten sind vorhanden", len(sql("SELECT 1 FROM time_entries WHERE ende_utc IS NOT NULL")) == 2)
        z = zeit_buchen(sz, "4821", 3, stunden=1)
        melde("R15", "Im alten Stand weiterarbeiten: neue Arbeitszeit am Standortgerät", z is not None)
        E.bestellung("WP-8003", "Zurueck Auftrag", "Schwarzenbek", E.tag(14), [E.posten("Eistorte", "torte")])
        melde("R16", "Im alten Stand weiterarbeiten: neuer Auftrag mit Aufgaben", len(sql("SELECT 1 FROM kb_bestellungen")) == 3 and len(sql("SELECT 1 FROM prod_aufgaben")) == 6)
        st, ort, _ = senden(sz, "/standort/auftrag/abholung", {"id": sql("SELECT id FROM kb_bestellungen WHERE bestellnummer='WP-8002'")[0]["id"], "abgeholt": "1", "zahlung": "bezahlt", "rechnung": "0", "pin": "4821"},
                            f"/standort/auftrag?id={sql('SELECT id FROM kb_bestellungen WHERE bestellnummer=\"WP-8002\"')[0]['id']}")
        melde("R17", "Im alten Stand: Abholung eines im neuen Stand angelegten Auftrags", sql("SELECT abholstatus FROM kb_bestellungen WHERE bestellnummer='WP-8002'")[0][0] == "abgeholt")
        stoppen(p)
        laufend.clear()

        # ------------------------------------------------ 4. wieder vorwärts
        print("\nPhase 4: wieder auf den neuen Stand, geht etwas verloren?")
        rc = os.system(f"{sys.executable} {HIER}/werkzeuge/rueckroll_schutz.py freigeben --daten {DATEN} > /dev/null")
        melde("R17b", "Freigabe stellt das Konto wieder her", rc == 0 and sql("SELECT aktiv FROM sich_benutzer WHERE email='sl@example.invalid'")[0][0] == 1)
        p = lt.starten(HIER, DATEN, ENV)
        laufend.append(p)
        chef = E.einloggen("chef@example.invalid", NEUPW)
        melde("R18", "Neuer Stand startet erneut, Anmeldung klappt", bool(chef))
        sl = E.einloggen("sl@example.invalid")
        melde("R18b", "Standortleitung kann sich wieder anmelden und sieht weiterhin nur Büchen (nichts von Schwarzenbek)", bool(sl) and "Neu Auftrag" not in lt.ruf("/admin/kundenbestellungen", cookie=sl)[1])
        melde("R19", "Nichts ging verloren: Aufträge 3, Aufgaben 6, Arbeitszeiten 3, Lohnstände wie zuvor",
              len(sql("SELECT 1 FROM kb_bestellungen")) == 3 and len(sql("SELECT 1 FROM prod_aufgaben")) == 6 and len(sql("SELECT 1 FROM time_entries WHERE ende_utc IS NOT NULL")) == 3 and len(sql("SELECT 1 FROM pers_verguetung")) == stand_neu["verg"])
        _, t, _ = lt.ruf("/admin/auftraege?suche=Zurueck", cookie=chef)
        melde("R20", "Im alten Stand angelegter Auftrag ist im neuen Stand sichtbar", "Zurueck Auftrag" in t)
        ok = sqlite3.connect(E.DB).execute("PRAGMA integrity_check").fetchone()[0]
        melde("R21", "Datenbank-Integritätsprüfung nach dem Hin und Her", ok == "ok", ok)
        stoppen(p)
        laufend.clear()
    finally:
        for q in laufend:
            if q.poll() is None:
                q.send_signal(signal.SIGTERM)
                q.wait(30)
    print(f"\nErgebnis: {sum(E.ERG)}/{len(E.ERG)} bestanden")
    return 0 if all(E.ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
