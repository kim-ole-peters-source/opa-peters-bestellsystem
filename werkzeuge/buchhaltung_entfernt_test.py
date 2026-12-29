#!/usr/bin/env python3
"""Entfernung des Bereichs Buchhaltung (29.12.2026): Umstieg vom alten Stand, Datenerhalt, Sicherung, Rückweg. Nur künstliche Daten.

Aufruf:  python3 werkzeuge/buchhaltung_entfernt_test.py <Ordner mit altem Stand>
         (alter Stand z. B. per: git worktree add /tmp/basis f356911)
"""
import hashlib
import os
import re
import shutil
import signal
import sqlite3
import sys

os.environ.setdefault("LASTTEST_PORT", "8796")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

ALT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/basis"
DATEN = "/tmp/op-buchhaltung-entfernt"
BH = os.path.join(DATEN, "buchhaltung", "buchhaltung.db")
T.DATEN, T.DB = DATEN, DATEN + "/bestellsystem.db"
UMG = {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""}
ALTE_SEITEN = ("", "/auszuege", "/bank", "/belege", "/vorschlaege", "/fehlend", "/lieferanten", "/ablage", "/export", "/einstellungen", "/protokoll", "/status",
               "/datei?id=1", "/beleg?id=1", "/vorschau?id=1", "/export.zip?monat=2026-11", "/bank/vorlage.csv")
ALTE_AKTIONEN = ("/abholen", "/konto/upload", "/beleg/upload", "/buchung/zuordnen", "/monat/abschliessen", "/export/erstellen", "/leeren", "/einstellungen")
ergebnis = []


def melde(nr, text, ok, info=""):
    ergebnis.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + ("" if ok else f"   [{info}]"))


def stoppen(p):
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)


def bh_inhalt():
    """Alle Zeilen aller Tabellen der Buchhaltungsdatenbank (ohne die Spalten zu deuten)."""
    con = sqlite3.connect(BH, timeout=30)
    try:
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {n: con.execute(f'SELECT * FROM "{n}" ORDER BY rowid').fetchall() for n in namen}
    finally:
        con.close()


def dateien(*ordner):
    erg = {}
    for o in ordner:
        for w, _u, namen in os.walk(os.path.join(DATEN, o)):
            for n in namen:
                p = os.path.join(w, n)
                if not re.search(r"\.db(-wal|-shm)?$", n):
                    erg[os.path.relpath(p, DATEN)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return erg


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    print(f"1. Alter Stand ({ALT}) legt Buchhaltungsdaten an")
    p = lt.starten(ALT, DATEN, UMG)
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.konto("rechnung@example.invalid", "buchhaltung")
        T.konto("nurbh@example.invalid", "produktion", zusatz=["buchhaltung.verwalten"])
        melde("A1", "Alter Stand: Bereich Buchhaltung ist da", lt.ruf("/admin/buchhaltung", cookie=chef)[0] == 200)
        con = sqlite3.connect(BH, timeout=30)
        for i in range(1, 4):
            con.execute("INSERT INTO belege (sha256, art, lieferant, rechnungsnr, datum, betrag, status, erstellt, geaendert, original_name, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,1)",
                        (str(i) * 64, "ER", f"Lieferant {i}", f"ALTBELEG-{i}", "2026-11-0%d" % i, 1000 * i, "neu", "2026-11-05", "2026-11-05", f"b{i}.pdf"))
        con.commit()
        con.close()
        os.makedirs(DATEN + "/buchhaltung/archiv/2026-11", exist_ok=True)
        os.makedirs(DATEN + "/buchhaltung/export", exist_ok=True)
        open(DATEN + "/buchhaltung/archiv/2026-11/beleg1.pdf", "wb").write(b"%PDF-1.4 kuenstlicher Beleg")
        open(DATEN + "/buchhaltung/export/Steuerberater_2026-11.zip", "wb").write(b"PK kuenstliches Paket")
        melde("A2", "Alter Stand: Beleg steht im Suchindex", T.warte(lambda: "belege" in T.gruppen(chef, "ALTBELEG-2"), 30))
    finally:
        stoppen(p)
    vor_db, vor_dateien = bh_inhalt(), dateien("buchhaltung", "ablage")

    print("2. Neuer Stand startet auf denselben Daten")
    p = lt.starten(HIER, DATEN, UMG)
    try:
        chef, _ = T.anmelden("chef@example.invalid")
        st, t, _ = lt.ruf("/admin", cookie=chef)
        st2, mehr, _ = lt.ruf("/admin/mehr", cookie=chef)
        melde("B1", "Übersicht und „Mehr“ ohne Buchhaltung", st == st2 == 200 and "/admin/buchhaltung" not in t + mehr and "Buchhaltung" not in t + mehr)
        offen = [s for s in ALTE_SEITEN if lt.ruf("/admin/buchhaltung" + s, cookie=chef)[0] == 200]
        melde("B2", f"Alle {len(ALTE_SEITEN)} früheren Seiten sind weg", not offen, offen)
        antworten = {a: T.senden(chef, "/admin/buchhaltung" + a, {"id": "1", "monat": "2026-11"}, "/admin/settings")[0] for a in ALTE_AKTIONEN}
        melde("B3", "Frühere Aktionen tun nichts mehr (404)", set(antworten.values()) == {404}, antworten)
        melde("B4", "„Beleg fotografieren“ am Standort ist weg", lt.ruf("/beleg", cookie=chef)[0] == 404, lt.ruf("/beleg", cookie=chef)[0])
        st, t, _ = lt.ruf("/admin/rechnungen", cookie=chef)
        melde("B5", "Lieferantenrechnungen laufen weiter und stehen unter Artikel & Rezepturen", st == 200 and "/admin/rechnungen" in lt.ruf("/admin/bereich?b=artikel", cookie=chef)[1], st)
        rp, _ = T.anmelden("rechnung@example.invalid")
        _, t, _ = lt.ruf("/admin/mehr", cookie=rp)
        melde("B6", "Konto mit der früheren Rolle Buchhaltung kann sich anmelden und die Lieferantenrechnungen öffnen", rp and lt.ruf("/admin/rechnungen", cookie=rp)[0] == 200 and "Artikel und Rezepte" in t)
        nb, _ = T.anmelden("nurbh@example.invalid")
        ziele = set(re.findall(r'href="(/admin/bereich\?b=\w+)"', lt.ruf("/admin/mehr", cookie=nb)[1]))
        links = {h for z in ziele for h in re.findall(r'class="bereich-karte" href="([^"]+)"', lt.ruf(z, cookie=nb)[1])}
        melde("B7", "Kein Menüpunkt führt ins Leere (Zusatzrecht ohne Einkaufspreise)", links and all(lt.ruf(h, cookie=nb)[0] == 200 for h in links), links)
        leer = T.warte(lambda: not sqlite3.connect(T.DB, timeout=30).execute("SELECT 1 FROM such_dokumente WHERE bereich='belege'").fetchone(), 30)
        melde("B8", "Belege sind aus der Suche verschwunden", leer and not T.gruppen(chef, "ALTBELEG-2"))
        T.senden(chef, "/admin/sicherung/erzeugen", {"art": "manuell"}, "/admin/sicherung")
    finally:
        stoppen(p)
    melde("C1", f"Buchhaltungsdatenbank unverändert ({len(vor_db)} Tabellen, {sum(map(len, vor_db.values()))} Zeilen)", bh_inhalt() == vor_db)
    melde("C2", f"Alle {len(vor_dateien)} Dateien der Buchhaltung und der Ablage unverändert", dateien("buchhaltung", "ablage") == vor_dateien and len(vor_dateien) >= 2)
    import sicherung as sic
    sic.KENNWORT_AUF_PLATTE = getattr(sic, "KENNWORT_AUF_PLATTE", "") or "Sorbet-Waffel-7Q!Kugelzeit"
    sic.init(DATEN, {"bestellsystem": T.DB, "buchhaltung": BH})
    e = sic.erzeugen("test", "bh")
    b = sic.pruefwiederherstellung(e["id"]) if e.get("erfolg") else {}
    melde("C3", "Datensicherung enthält die Buchhaltungsdaten und lässt sich wiederherstellen", b.get("erfolg") and (b["datenbanken"].get("buchhaltung") or {}).get("belege") == 3, b or e)

    print("3. Rückweg: alter Stand auf denselben Daten")
    p = lt.starten(ALT, DATEN, UMG)
    try:
        chef, _ = T.anmelden("chef@example.invalid")
        st, t, _ = lt.ruf("/admin/buchhaltung/belege?monat=2026-11", cookie=chef)
        melde("D1", "Zurückgerollt ist die Buchhaltung mit allen drei Belegen wieder da", st == 200 and all(f"ALTBELEG-{i}" in t for i in (1, 2, 3)), st)
    finally:
        stoppen(p)

    print("4. Neuinstallation ohne Buchhaltungsdaten")
    shutil.rmtree(DATEN)
    os.makedirs(DATEN)
    p = lt.starten(HIER, DATEN, UMG)
    stoppen(p)
    melde("E1", "Start auf leerem Datenordner legt keine Buchhaltung an", not os.path.exists(DATEN + "/buchhaltung"))
    shutil.rmtree(DATEN, ignore_errors=True)
    print(f"\nErgebnis: {sum(ergebnis)}/{len(ergebnis)} bestanden")
    return 0 if all(ergebnis) else 1


if __name__ == "__main__":
    sys.exit(main())
