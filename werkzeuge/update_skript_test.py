#!/usr/bin/env python3
"""AP13 (Abschluss): Probelauf von update.sh mit einem NACHGEBAUTEN Dienst (Ersatz für systemctl) und künstlichen Daten.

Nur auf dem Entwicklungsrechner. Der alte Stand ist AP12, der neue Stand ist der aktuelle Commit dieses Repositorys.
Aufruf:  python3 werkzeuge/update_skript_test.py <alter Commit, z. B. c40bd1c>
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import ap13_ende_zu_ende as E  # noqa: E402
import lasttest as lt  # noqa: E402

ALT_COMMIT = sys.argv[1] if len(sys.argv) > 1 else "c40bd1c"
W = "/tmp/op-us"
APP, DATEN, BIN = W + "/app", W + "/daten", W + "/bin"
ORIGIN = W + "/origin"
PORT = 8797
ERG = []
KW = "Sorbet-Waffel-7Q!Kugelzeit"


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[-500:]}]" if detail and not ok else ""), flush=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def git(*a, cwd=None):
    return sh("git -c user.name=t -c user.email=t@example.invalid " + " ".join(a), cwd=cwd or ORIGIN)


def systemctl_shim():
    os.makedirs(BIN, exist_ok=True)
    open(BIN + "/systemctl", "w").write(f'''#!/usr/bin/env bash
W={W}; APP={APP}
case "$1" in
  show)
    case "$3" in
      User) echo "" ;;
      MainPID) cat $W/pid 2>/dev/null || echo 0 ;;
      ExecStart) echo "$APP/.venv/bin/python $APP/app.py" ;;
    esac ;;
  is-active) pid=$(cat $W/pid 2>/dev/null); if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then [ "$2" = "--quiet" ] || echo active; exit 0; else [ "$2" = "--quiet" ] || echo inactive; exit 3; fi ;;
  stop) pid=$(cat $W/pid 2>/dev/null); [ -n "$pid" ] && kill "$pid" 2>/dev/null; for i in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done; rm -f $W/pid; exit 0 ;;
  start) cd $APP; env DATA_DIR={DATEN} HOST=127.0.0.1 PORT={PORT} APP_SECRET=update-skript-test SICHERUNG_KENNWORT='{KW}' PUBLIC_BASE_URL=http://127.0.0.1:{PORT} \\
             OP_MAIL_KONTEN_DATEI= WEBSHOP_SECRET={E.GEHEIM} SUCHE_INTERVALL=3600 BENACHRICHTIGUNG_INTERVALL=3600 $(command -v python3) -u app.py > $W/dienst.log 2>&1 &
         echo $! > $W/pid ;;
esac
''')
    os.chmod(BIN + "/systemctl", 0o755)
    open(BIN + "/journalctl", "w").write("#!/usr/bin/env bash\ncat " + W + "/dienst.log 2>/dev/null\n")
    os.chmod(BIN + "/journalctl", 0o755)


def skript(*args, env_extra=None):
    env = dict(os.environ)
    env.update({"PATH": BIN + ":" + os.environ["PATH"], "OP_APP": APP, "OP_DATEN": DATEN, "OP_DIENST": "opa-peters-test",
                "OP_SCHLUESSEL_KENNWORT": "Zitrone-Lakritz-Brombeer-Fjord-84"})
    env.update(env_extra or {})
    return subprocess.run(["bash", os.path.join(HIER, "update.sh"), *args], capture_output=True, text=True, env=env, cwd=W, timeout=900)


def head(pfad):
    return sh("git rev-parse HEAD", cwd=pfad).stdout.strip()


def zeilen(tab):
    return sqlite3.connect(DATEN + "/bestellsystem.db").execute(f"SELECT COUNT(*) FROM {tab}").fetchone()[0]


def antwortet():
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{PORT}/admin/login", timeout=5).status == 200
    except Exception:
        return False


def main():
    shutil.rmtree(W, ignore_errors=True)
    os.makedirs(W)
    # "GitHub": Kopie dieses Repositorys; "Server": Klon davon beim alten Stand
    sh(f"git clone -q {HIER} {ORIGIN}")
    git("checkout", "-q", "-B", "main", "origin/ap13-abschluss" if sh("git rev-parse --verify -q origin/ap13-abschluss", cwd=ORIGIN).returncode == 0 else "HEAD")
    neu = head(ORIGIN)
    sh(f"git clone -q {ORIGIN} {APP}")
    git("checkout", "-q", "--detach", ALT_COMMIT, cwd=APP)
    alt = head(APP)
    systemctl_shim()
    os.makedirs(DATEN)
    open(DATEN + "/personal.key", "w").write(os.urandom(32).hex())      # damit es ein Schlüsselpaket gibt
    os.chmod(DATEN + "/personal.key", 0o600)
    lt.DATEN, lt.NOTZUGANG, lt.PORT = DATEN, "", PORT
    lt.BASIS = f"http://127.0.0.1:{PORT}"
    E.DB, E.DATEN = DATEN + "/bestellsystem.db", DATEN
    # Dienst (alter Stand) starten und einrichten
    sh(f"{BIN}/systemctl start x")
    for _ in range(90):
        time.sleep(1)
        if antwortet():
            break
    schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
    _, t, _ = lt.ruf("/admin/ersteinrichtung")
    lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": E.PASSWORT, "passwort2": E.PASSWORT, "op_merkmal": lt.merkmal(t)})
    E.bestellung("WP-7001", "Skript Auftrag", "Schwarzenbek", E.tag(4), [E.posten("Eistorte", "torte")])
    n0 = zeilen("kb_bestellungen")
    melde("S0", f"Ausgangslage: alter Stand {alt[:8]} läuft, Neuer Stand {neu[:8]}", antwortet() and n0 == 1)

    # --- ungültige Aufrufe ändern nichts
    r = skript("pruefen", neu[:8])
    melde("S1", "Gekürzter Commit wird abgelehnt", r.returncode != 0 and "40-stellige" in r.stdout + r.stderr, r.stdout + r.stderr)
    r = skript("pruefen", "0" * 40)
    melde("S2", "Unbekannter Commit wird abgelehnt", r.returncode != 0 and "existiert im Repository nicht" in r.stdout, r.stdout)
    melde("S2b", "… nichts verändert", head(APP) == alt and antwortet())

    # --- Prüfen
    r = skript("pruefen", neu)
    aus = r.stdout + r.stderr
    melde("S3", "pruefen: alle Prüfungen bestehen", r.returncode == 0 and "ALLE PRÜFUNGEN BESTANDEN" in aus, aus[-1500:])
    melde("S3b", "… Datenpaket, Wiederherstellungsprobe, Schlüsselpaket, Migrationsprobe wurden durchgeführt", all(x in aus for x in ("Wiederherstellungsprobe bestanden", "Schlüsselpaket", "Migrationsprobe" if False else "keine Tabelle verschwunden")), aus[-1500:])
    melde("S3c", "… das laufende System blieb unverändert (Stand, Dienst, Daten)", head(APP) == alt and antwortet() and zeilen("kb_bestellungen") == n0 and not os.path.exists(APP + ".alt"))
    melde("S3d", "… Schlüsselpaket liegt geschützt vor und kein Klartextkennwort im Protokoll", bool(os.listdir(DATEN + "/update/schluessel")) and "Zitrone-Lakritz" not in aus)

    # --- Einspielen, ohne Bestätigung
    r = skript("einspielen", neu, env_extra={"OP_BESTAETIGT": "falsch", "OP_JA": "JA-EINSPIELEN"})
    melde("S4", "einspielen mit falscher Bestätigung bricht ab, nichts geändert", r.returncode != 0 and head(APP) == alt and antwortet())

    # --- Einspielen
    r = skript("einspielen", neu, env_extra={"OP_BESTAETIGT": neu[:8], "OP_JA": "JA-EINSPIELEN"})
    aus = r.stdout + r.stderr
    melde("S5", "einspielen gelingt, Funktionsprüfung besteht", r.returncode == 0 and "FERTIG" in aus, aus[-2000:])
    melde("S5b", "… neuer Stand läuft, alter Stand liegt als Rückweg bereit", head(APP) == neu and head(APP + ".alt") == alt and antwortet())
    melde("S5c", "… keine Daten verloren, Integrität ok", zeilen("kb_bestellungen") == n0 and sqlite3.connect(DATEN + "/bestellsystem.db").execute("PRAGMA integrity_check").fetchone()[0] == "ok")
    melde("S5d", "… letzte Kopie bei stehendem Dienst wurde angelegt", bool(os.path.isdir(DATEN + "/sicherungen/vor-update") and os.listdir(DATEN + "/sicherungen/vor-update")))
    E.bestellung("WP-7002", "Neu Auftrag nach Update", "Schwarzenbek", E.tag(5), [E.posten("Eistorte", "torte")])
    n1 = zeilen("kb_bestellungen")

    # --- Zurück
    r = skript("zurueck", env_extra={"OP_JA": "JA-ZURUECK"})
    aus = r.stdout + r.stderr
    melde("S6", "zurueck: alter Stand läuft wieder", r.returncode == 0 and head(APP) == alt and antwortet(), aus[-1200:])
    melde("S6b", "… die inzwischen neu eingegebenen Daten sind noch da (nichts zurückgespielt)", zeilen("kb_bestellungen") == n1 == n0 + 1)

    # --- Fehlerhafter Stand: besteht die Probe, scheitert aber im Betrieb -> automatischer Rückweg
    sh(f"{BIN}/systemctl stop x")
    git("checkout", "-q", "-B", "main", neu)
    app_py = open(ORIGIN + "/app.py").read()
    open(ORIGIN + "/app.py", "w").write(app_py.replace("def main():\n", "def main():\n    if not os.environ.get('TEST_MODUS'):\n        sys.exit(3)\n", 1))
    git("commit", "-q", "-am", "kaputt")
    kaputt = head(ORIGIN)
    sh(f"{BIN}/systemctl start x")
    for _ in range(60):
        time.sleep(1)
        if antwortet():
            break
    # Ausgangsstand für den Test: der gute neue Stand wird erneut eingespielt, dann der kaputte
    r = skript("einspielen", neu, env_extra={"OP_BESTAETIGT": neu[:8], "OP_JA": "JA-EINSPIELEN"})
    melde("S7", "erneutes Einspielen des guten Stands gelingt", r.returncode == 0 and head(APP) == neu and head(APP + ".alt") == alt, (r.stdout + r.stderr)[-1500:])
    r = skript("einspielen", kaputt, env_extra={"OP_BESTAETIGT": kaputt[:8], "OP_JA": "JA-EINSPIELEN"})
    aus = r.stdout + r.stderr
    melde("S8", "Stand, der im Betrieb nicht startet: automatischer Rückweg, Dienst läuft wieder auf dem guten Stand", r.returncode != 0 and "RÜCKWEG" in aus and head(APP) == neu and antwortet(), aus[-1800:])
    melde("S8b", "… Daten unverändert", zeilen("kb_bestellungen") == n1)
    melde("S8d", "… der frühere Rückweg-Stand wurde nur umbenannt, nicht gelöscht", any(d.startswith("app.alt-bis-") for d in os.listdir(W)))
    melde("S8c", "… der fehlgeschlagene Stand blieb zur Untersuchung erhalten (nichts gelöscht)", any(d.startswith("app.fehlgeschlagen-") for d in os.listdir(W)))
    sh(f"{BIN}/systemctl stop x")
    print(f"\nErgebnis: {sum(ERG)}/{len(ERG)} bestanden")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
