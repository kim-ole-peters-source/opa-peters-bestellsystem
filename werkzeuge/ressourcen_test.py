#!/usr/bin/env python3
"""Prüft die Koordination schwerer Arbeiten (ressourcen.py) und den Wächter – ohne Netz, nur Testordner.

    python werkzeuge/ressourcen_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import ressourcen as r  # noqa: E402

D = "/tmp/op-ressourcen-test"
ERG = []


def pruefe(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"  {'OK  ' if ok else 'FEHLER'} {nr} {text}" + (f"  [{detail}]" if detail and not ok else ""), flush=True)


def main():
    shutil.rmtree(D, ignore_errors=True)
    os.makedirs(D)
    meldungen = []
    r.init(D, {"melden": lambda titel, text: meldungen.append((titel, text))})

    print("R1 nur eine schwere Arbeit zugleich (im Programm)")
    belegt = threading.Event(); los = threading.Event()

    def lang():
        with r.schwer("sicherung") as frei:
            belegt.set(); los.wait(10)
    t = threading.Thread(target=lang); t.start(); belegt.wait(5)
    with r.schwer("mail-abruf", warten=False) as frei:
        pruefe("R1a", "Mailabruf wird während der Sicherung ausgelassen", frei is False)
    pruefe("R1b", "laufende Arbeit ist sichtbar", r.laeuft_gerade() == "sicherung", r.laeuft_gerade())
    start = time.time()
    with r.schwer("wiederherstellungsprobe", warten=True, max_warten=1) as frei:
        pruefe("R1c", "mit Wartezeit: gibt nach der Grenze auf", frei is False and time.time() - start < 3)
    los.set(); t.join()
    with r.schwer("mail-abruf", warten=False) as frei:
        pruefe("R1d", "danach wieder frei", frei is True)

    print("R2 auch zwischen Programmen (Update-Werkzeug neben dem laufenden Dienst)")
    halter = subprocess.Popen([sys.executable, "-c", f"""
import sys, time; sys.path.insert(0, {HIER!r}); import ressourcen as r; r.DATEN = {D!r}
with r.schwer("sicherung", speicher_pruefen=False) as f:
    print("belegt", flush=True); time.sleep(4)
"""], stdout=subprocess.PIPE, text=True)
    halter.stdout.readline()
    with r.schwer("suchindex", warten=False) as frei:
        pruefe("R2a", "fremdes Programm sichert gerade: Suchindex wartet", frei is False)
    halter.wait(10)
    with r.schwer("suchindex", warten=False) as frei:
        pruefe("R2b", "nach dessen Ende frei", frei is True)

    print("R3 Speicherprüfung")
    os.environ["OP_SCHWER_RAM_FREI_MB"] = "99999999"
    with r.schwer("mail-abruf", warten=False) as frei:
        pruefe("R3a", "zu wenig freier Speicher: regelmäßige Arbeit wird ausgelassen", frei is False)
    os.environ["OP_SCHWER_RAM_FREI_MB"] = "1"
    with r.schwer("mail-abruf", warten=False) as frei:
        pruefe("R3b", "genug Speicher: läuft", frei is True)
    with r.schwer("x", warten=False) as frei:
        pass
    pruefe("R3c", "Sperre nach Ausnahme/Ende frei", not r.laeuft_gerade())
    try:
        with r.schwer("absturz", warten=False):
            raise RuntimeError("künstlich")
    except RuntimeError:
        pass
    with r.schwer("danach", warten=False) as frei:
        pruefe("R3d", "Fehler in der Arbeit gibt die Sperre frei", frei is True)

    print("R4 Messen, Warnen, Protokoll")
    m = r.messen()
    pruefe("R4a", "Messung liefert Speicher, Platte, Last", all(k in m for k in ("frei_mb", "frei_gb", "last_5")), str(m)[:200])
    os.environ["OP_WARN_PLATTE_FREI_PROZENT"] = "101"
    os.environ["OP_WARN_RAM_FREI_MB"] = "99999999"
    r.einmal()
    pruefe("R4b", "Warnung bei knapper Platte/knappem Speicher wird gemeldet", len(meldungen) >= 1, str(meldungen))
    n = len(meldungen)
    r.einmal()
    pruefe("R4c", "dieselbe Warnung nicht sofort erneut (höchstens alle 6 Stunden)", len(meldungen) == n)
    log = os.path.join(D, "systemzustand.log")
    pruefe("R4d", "Messprotokoll geschrieben, nur für den Dienst lesbar", os.path.exists(log) and (os.stat(log).st_mode & 0o077) == 0)
    inhalt = open(log).read()
    pruefe("R4e", "Protokoll enthält nur Messwerte (eine JSON-Zeile je Messung)", all(json.loads(z) for z in inhalt.splitlines() if z.strip()))
    g = r.gesundheit(db_pruefen=lambda: True, faeden=[])
    pruefe("R4f", "Gesundheitsprüfung meldet Datenbank ok", isinstance(g, dict) and g.get("ok") is True, str(g)[:200])
    g = r.gesundheit(db_pruefen=lambda: False, faeden=[])
    pruefe("R4g", "Gesundheitsprüfung erkennt Datenbankfehler", g.get("ok") is False, str(g)[:200])

    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
