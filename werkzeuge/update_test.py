#!/usr/bin/env python3
"""AP13 (Abschluss): Prüfung der Update-Werkzeuge mit künstlichen Daten.

Der "laufende Dienst" ist der alte Stand (AP12) mit Daten; der neue Stand (dieses Repository) prüft und migriert eine KOPIE.
Aufruf:  python3 werkzeuge/update_test.py <Ordner mit dem alten Programmstand>
"""
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
os.environ.setdefault("LASTTEST_PORT", "8796")
import lasttest as lt  # noqa: E402
import ap13_ende_zu_ende as E  # noqa: E402

ALT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ap12code"
DATEN = "/tmp/op-update-live"
ERG = []
KW = "Sorbet-Waffel-7Q!Kugelzeit"


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:400]}]" if detail and not ok else ""), flush=True)


def helfer(*args, env_extra=None):
    umg = dict(os.environ)
    umg.update(env_extra or {})
    r = subprocess.run([sys.executable, os.path.join(HIER, "werkzeuge", "update_helfer.py"), "--env", ENVDATEI, *args], capture_output=True, text=True, env=umg, cwd="/")
    return r.returncode, r.stdout + r.stderr


def main():
    global ENVDATEI
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    ENVDATEI = DATEN + ".environ"
    with open(ENVDATEI, "wb") as f:
        f.write(b"\0".join(f"{k}={v}".encode() for k, v in {"DATA_DIR": DATEN, "SICHERUNG_KENNWORT": KW, "APP_SECRET": "update-test-geheimnis", "PATH": os.environ["PATH"]}.items()))
    os.chmod(ENVDATEI, 0o600)
    p = lt.starten(ALT, DATEN, {"WEBSHOP_SECRET": E.GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "SUCHE_INTERVALL": "3600", "BENACHRICHTIGUNG_INTERVALL": "3600"})
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": E.PASSWORT, "passwort2": E.PASSWORT, "op_merkmal": lt.merkmal(t)})
        E.DB, E.DATEN = DATEN + "/bestellsystem.db", DATEN
        E.bestellung("WP-9001", "Update Auftrag", "Schwarzenbek", E.tag(5), [E.posten("Eistorte", "torte")])
        zaehl = DATEN + ".zaehl.json"
        rc, t = helfer("zaehlen", DATEN, zaehl)
        melde("U1", "Zählstand des laufenden Systems wird gespeichert", rc == 0 and os.path.exists(zaehl), t)
        stand = json.load(open(zaehl))
        melde("U1b", "… enthält den Auftrag", stand["bestellsystem"]["kb_bestellungen"] == 1, stand["bestellsystem"].get("kb_bestellungen"))

        out = DATEN + ".sicherung.json"
        rc, t = helfer("sichern", out)
        melde("U2", "Verschlüsselte Sicherung + Wiederherstellungsprobe gelingen (aus dem neuen Stand heraus, auf den Daten des alten)", rc == 0 and "Wiederherstellungsprobe bestanden" in t, t[-600:])
        paket = json.load(open(out))["pfad"] if rc == 0 else ""
        melde("U2b", "Das Paket ist verschlüsselt (OPSIC1) und nur für den Besitzer lesbar", paket and open(paket, "rb").read(6) == b"OPSIC1" and (os.stat(paket).st_mode & 0o077) == 0, oct(os.stat(paket).st_mode) if paket else "")

        # Schlüsselpaket
        sk = DATEN + ".schluessel.verschluesselt"
        for rest in (sk, sk + "0"):
            if os.path.exists(rest):
                os.remove(rest)          # Überbleibsel eines früheren Laufs
        rc0, t0 = helfer("schluessel", sk + "0", env_extra={"SCHLUESSEL_KENNWORT": "Zitrone-Lakritz-Brombeer-Fjord-84"})
        melde("U3a", "Ohne Schlüsseldateien: kein Fehler, nichts zu sichern", rc0 == 0 and not os.path.exists(sk + "0"), t0)
        with open(DATEN + "/personal.key", "wb") as f:
            f.write(os.urandom(32).hex().encode())
        os.chmod(DATEN + "/personal.key", 0o600)
        rc, t = helfer("schluessel", sk, env_extra={"SCHLUESSEL_KENNWORT": "kurz"})
        melde("U3", "Schwaches Kennwort für das Schlüsselpaket wird abgelehnt", rc != 0 and not os.path.exists(sk), t)
        rc, t = helfer("schluessel", sk, env_extra={"SCHLUESSEL_KENNWORT": "Zitrone-Lakritz-Brombeer-Fjord-84"})
        melde("U3b", "Schlüsselpaket mit starkem Kennwort wird erzeugt und gegengeprüft", rc == 0 and os.path.exists(sk), t)
        melde("U3c", "… Datei nur für den Besitzer lesbar, enthält keine Klartext-Schlüssel", (os.stat(sk).st_mode & 0o077) == 0 and b"app_secret" not in open(sk, "rb").read(), "")

        # Migrationsprobe
        rc, t = helfer("migrationsprobe", paket, zaehl)
        melde("U4", "Migrationsprobe: neuer Stand startet auf der Kopie, Integrität ok, nichts verloren", rc == 0 and "keine Tabelle verschwunden" in t, t[-900:])
        melde("U4b", "… temporäre Kopie wurde gelöscht", "Temporäre Kopie gelöscht" in t and not [d for d in os.listdir("/tmp") if d.startswith("op-migrationsprobe-")], [d for d in os.listdir("/tmp") if d.startswith("op-migrationsprobe-")])
        melde("U4c", "… die laufende (alte) Datenbank blieb unverändert", sqlite3.connect(DATEN + "/bestellsystem.db").execute("SELECT COUNT(*) FROM kb_bestellungen").fetchone()[0] == 1)
        melde("U4d", "… die Probe hat nie Mails/Push/Portale angesprochen (TEST_MODUS, keine Schlüssel für Portale kopiert)", "zugang.key" not in t)

        # Nachprüfung
        rc, t = helfer("nachpruefung", zaehl, str(lt.PORT))
        melde("U5", "Funktionsprüfung nach dem Einspielen besteht beim laufenden Dienst", rc == 0, t)
        c = sqlite3.connect(DATEN + "/bestellsystem.db")
        c.execute("DELETE FROM kb_posten")
        c.commit()
        c.close()
        rc, t = helfer("nachpruefung", zaehl, str(lt.PORT))
        melde("U6", "Gehen Zeilen verloren, schlägt die Funktionsprüfung an (Auslöser für den automatischen Rückweg)", rc != 0 and "kb_posten" in t, t[-300:])
        rc, t = helfer("nachpruefung", zaehl, "1")
        melde("U7", "Antwortet der Dienst nicht, schlägt die Funktionsprüfung an", rc != 0, t[-200:])
        # defektes Paket
        schlecht = DATEN + ".kaputt"
        open(schlecht, "wb").write(b"OPSIC1\n" + b"x" * 200)
        rc, t = helfer("migrationsprobe", schlecht, zaehl)
        melde("U8", "Ein beschädigtes Paket bricht die Migrationsprobe ab (kein Weitermachen)", rc != 0, t[-200:])
    finally:
        p.send_signal(signal.SIGTERM)
        p.wait(30)
    print(f"\nErgebnis: {sum(ERG)}/{len(ERG)} bestanden")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
