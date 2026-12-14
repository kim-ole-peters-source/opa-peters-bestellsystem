#!/usr/bin/env python3
"""Rückroll-Schutz für Standortleitungen (AP13, Abschlussauftrag).

Problem: Ältere Programmstände (vor AP13) kennen die Standortzuordnung der Konten nicht. Würde man NUR das Programm
zurückschalten, könnten Standortleitungen mit eingeschränktem Konto plötzlich alle Standorte sehen.

Lösung (keine Datenbankänderung, nichts wird gelöscht):
  sperren   schaltet alle Konten mit Standortzuordnung ab (Anmeldung nicht mehr möglich, Sitzungen beendet) und merkt sich
            in einer Datei, welche das waren.
  freigeben schaltet genau diese Konten wieder frei (nur wenn sie noch abgeschaltet sind – bewusst Abgeschaltetes bleibt aus).
  status    zeigt, was gemerkt ist.

Aufruf:  python3 werkzeuge/rueckroll_schutz.py sperren|freigeben|status [--daten /var/lib/opa-peters]
Geschäftsführung und Konten ohne Zuordnung bleiben unberührt. Die Merkdatei enthält nur Kontonummern, keine Geheimnisse.
"""
import json
import os
import sqlite3
import sys
import time

MERKDATEI = "rueckroll_gesperrt.json"


def _pfade(daten):
    return os.path.join(daten, "bestellsystem.db"), os.path.join(daten, MERKDATEI)


def _gemerkt(pf):
    try:
        with open(pf) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _schreiben(pf, inhalt):
    tmp = pf + ".neu"
    with open(tmp, "w") as f:
        json.dump(inhalt, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, pf)


def sperren(daten):
    db, pf = _pfade(daten)
    con = sqlite3.connect(db, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='sich_benutzer_standorte'").fetchone():
            print("Keine Standortzuordnung vorhanden – nichts zu sperren.")
            return 0
        ids = [r[0] for r in con.execute(
            "SELECT DISTINCT b.id FROM sich_benutzer b JOIN sich_benutzer_standorte s ON s.benutzer_id=b.id WHERE b.aktiv=1")]
        alt = _gemerkt(pf)
        merk = set(alt.get("ids", [])) | set(ids)
        if not merk:
            print("Kein Konto mit Standortzuordnung – nichts zu sperren.")
            return 0
        # erst merken, dann sperren: bricht etwas ab, ist die Liste trotzdem vollständig
        _schreiben(pf, {"ids": sorted(merk), "seit": time.strftime("%Y-%m-%d %H:%M:%S")})
        con.execute("BEGIN IMMEDIATE")
        for i in ids:
            con.execute("UPDATE sich_benutzer SET aktiv=0 WHERE id=?", (i,))
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='sich_sitzungen'").fetchone():
            for i in ids:
                con.execute("DELETE FROM sich_sitzungen WHERE benutzer_id=?", (i,))
        con.commit()
    finally:
        con.close()
    print(f"{len(ids)} Konto/Konten mit Standortzuordnung bis zur Freigabe gesperrt.")
    return 0


def freigeben(daten):
    db, pf = _pfade(daten)
    merk = _gemerkt(pf).get("ids", [])
    if not merk:
        print("Nichts gemerkt – nichts freizugeben.")
        return 0
    con = sqlite3.connect(db, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    n = 0
    try:
        con.execute("BEGIN IMMEDIATE")
        for i in merk:
            n += con.execute("UPDATE sich_benutzer SET aktiv=1 WHERE id=? AND aktiv=0", (i,)).rowcount
        con.commit()
    finally:
        con.close()
    os.replace(pf, pf + ".erledigt")
    print(f"{n} Konto/Konten wieder freigegeben.")
    return 0


def status(daten):
    _, pf = _pfade(daten)
    print(json.dumps(_gemerkt(pf)) if os.path.exists(pf) else "Nichts gemerkt.")
    return 0


def main(argv):
    if not argv or argv[0] not in ("sperren", "freigeben", "status"):
        print(__doc__)
        return 2
    daten = "/var/lib/opa-peters"
    if "--daten" in argv:
        daten = argv[argv.index("--daten") + 1]
    return {"sperren": sperren, "freigeben": freigeben, "status": status}[argv[0]](daten)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
