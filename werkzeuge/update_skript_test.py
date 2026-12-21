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
      User) cat $W/user 2>/dev/null || echo "" ;;
      WorkingDirectory) echo "$APP" ;;
      FragmentPath) echo "$W/unit.service" ;;
      DropInPaths) echo "" ;;
      MainPID) cat $W/pid 2>/dev/null || echo 0 ;;
      ExecStart) echo "$APP/.venv/bin/python $APP/app.py" ;;
    esac ;;
  is-active) pid=$(cat $W/pid 2>/dev/null); if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then [ "$2" = "--quiet" ] || echo active; exit 0; else [ "$2" = "--quiet" ] || echo inactive; exit 3; fi ;;
  stop) pid=$(cat $W/pid 2>/dev/null); [ -n "$pid" ] && kill "$pid" 2>/dev/null; for i in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done; rm -f $W/pid; exit 0 ;;
  start) cd $APP; U=$(cat $W/user 2>/dev/null); if [ -n "$U" ]; then RUN="setpriv --reuid=$U --regid=$U --init-groups"; else RUN=""; fi
         $RUN env DATA_DIR={DATEN} HOST=127.0.0.1 PORT={PORT} APP_SECRET=update-skript-test SICHERUNG_KENNWORT='{KW}' PUBLIC_BASE_URL=http://127.0.0.1:{PORT} \\
             OP_MAIL_KONTEN_DATEI= WORDPRESS_ABGLEICH_URL=http://127.0.0.1:9/nicht-erreichbar WEBSHOP_SECRET={E.GEHEIM} SUCHE_INTERVALL=3600 BENACHRICHTIGUNG_INTERVALL=3600 $(command -v python3) -u app.py > $W/dienst.log 2>&1 &
         echo $! > $W/pid ;;
esac
''')
    os.chmod(BIN + "/systemctl", 0o755)
    open(BIN + "/journalctl", "w").write("#!/usr/bin/env bash\ncat " + W + "/dienst.log 2>/dev/null\n")
    os.chmod(BIN + "/journalctl", 0o755)


def skript(*args, env_extra=None, exe=None, stdin=None):
    env = dict(os.environ)
    env.update({"PATH": BIN + ":" + os.environ["PATH"], "OP_APP": APP, "OP_DATEN": DATEN, "OP_DIENST": "opa-peters-test",
                "OP_SCHLUESSEL_KENNWORT": "Zitrone-Lakritz-Brombeer-Fjord-84", "OP_TESTLAUF": "1", "OP_DIENSTBENUTZER_ERWARTET": "",
                "OP_SKRIPTDIR": W + "/skripte", "OP_INSTALLZIEL": BIN + "/opa-update", "OP_OHNE_SITZUNG": "1", "OP_STANDARDQUELLE": ORIGIN})
    env.update(env_extra or {})
    # Nur Entwicklungsumgebung: das Zertifikatspaket des Netzzugangs liegt unter /root und wäre für den Dienstbenutzer unlesbar
    ca = W + "/ca.crt"
    for k in ("PIP_CERT", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS"):
        if env.get(k, "").startswith("/root/"):
            if not os.path.exists(ca):
                shutil.copy(env[k], ca)
                os.chmod(ca, 0o644)
            env[k] = ca
    for k in [k for k, v in env.items() if v is None]:
        env.pop(k)
    befehl = ["bash", os.path.join(HIER, "update.sh"), *args] if exe is None else [exe, *args]
    return subprocess.run(befehl, capture_output=True, text=True, env=env, cwd=W, timeout=900, stdin=stdin)


def head(pfad):
    return sh("git rev-parse HEAD", cwd=pfad).stdout.strip()


def zeilen(tab):
    return sqlite3.connect(DATEN + "/bestellsystem.db").execute(f"SELECT COUNT(*) FROM {tab}").fetchone()[0]


def antwortet():
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{PORT}/admin/login", timeout=5).status == 200
    except Exception:
        return False


def phase_b(neu):
    """Echtnaher Aufbau: Dienstbenutzer opa-peters-app, root-eigener (geschützter) Programmordner, Ein-Befehl-Aufruf."""
    sh("id opa-peters-app >/dev/null 2>&1 || useradd -r -M -s /usr/sbin/nologin opa-peters-app")
    open(W + "/unit.service", "w").write("[Service]\nUser=opa-peters-app\nExecStart=x\n")
    open(W + "/user", "w").write("opa-peters-app")
    sh(f"chown -R opa-peters-app:opa-peters-app {DATEN}; chmod 755 {W}; chown -R root:root {APP}; chmod -R go-w {APP}; chown root:opa-peters-app {APP} {APP}/.git; chmod 710 {APP}/.git")   # wie auf dem echten Server: .git für den Dienstbenutzer nicht lesbar
    sh(f"git -C {APP} -c safe.directory='*' remote set-url origin {APP}")      # wie auf dem echten Server: origin zeigt auf den Programmordner selbst
    sh(f"{BIN}/systemctl start x")
    for _ in range(90):
        time.sleep(1)
        if antwortet():
            break
    git("checkout", "-q", "-B", "main", neu)
    open(ORIGIN + "/docs/UPDATE_PROBE.md", "w").write("harmlose Änderung für den Update-Test\n")
    git("add", "-A")
    git("commit", "-q", "-m", "harmlos")
    neu2 = head(ORIGIN)
    ziel = BIN + "/opa-update"
    r = skript("installieren")
    melde("B1", "installieren legt den Ein-Befehl-Aufruf an (nur root, Modus 750)", r.returncode == 0 and oct(os.stat(ziel).st_mode & 0o777) == "0o750", r.stdout + r.stderr)
    n_vorher = zeilen("kb_bestellungen")
    sicher_vorher = len(os.listdir(DATEN + "/sicherungen/pakete")) if os.path.isdir(DATEN + "/sicherungen/pakete") else 0
    # falscher Dienstbenutzer erwartet -> Abbruch ohne Änderung
    r = skript("aktualisieren", neu2, exe=ziel, env_extra={"OP_DIENSTBENUTZER_ERWARTET": "anderer-benutzer", "OP_BESTAETIGT": neu2[:8], "OP_JA": "JA-EINSPIELEN"})
    melde("B2", "Dienst läuft unter anderem Benutzer als erwartet: Abbruch, nichts geändert", r.returncode != 0 and "erwartet wird" in r.stdout and head(APP) == neu and antwortet(), r.stdout[-800:])
    # noch keine Freigabe-Markierung bei GitHub: ohne Angabe wird nichts eingespielt
    r = skript(exe=ziel, env_extra={"OP_DIENSTBENUTZER_ERWARTET": None})
    melde("B2a", "Ohne Freigabe-Markierung: Hinweis auf fehlende Freigabe, nichts geändert", r.returncode != 0 and "noch keine Version zum Einspielen freigegeben" in r.stdout and head(APP) == neu and antwortet(), (r.stdout + r.stderr)[-600:])
    git("tag", "-f", "freigabe", neu2)                       # die Freigabe: die Markierung zeigt auf den freigegebenen Stand
    # Ohne Testlauf-Kennzeichen werden vorbelegte Bestätigungen ignoriert (Freigabe muss getippt werden) – hier ohne Eingabe
    r = skript(exe=ziel, env_extra={"OP_DIENSTBENUTZER_ERWARTET": None, "OP_TESTLAUF": None, "OP_JA": "JA-EINSPIELEN"}, stdin=subprocess.DEVNULL)
    melde("B3", "Ohne eigene Bestätigung (Eingabe fehlt) wird NICHT eingespielt, auch wenn Umgebungsvariablen gesetzt sind", r.returncode != 0 and head(APP) == neu and antwortet() and not os.path.exists(APP + ".neu.fertig"), (r.stdout + r.stderr)[-800:])
    # das installierte Skript veralten lassen: es muss das des Commits nehmen
    open(ziel, "a").write("\n# veraltet\n")
    r = skript(exe=ziel, env_extra={"OP_DIENSTBENUTZER_ERWARTET": None, "OP_JA": "JA-EINSPIELEN"})        # der Befehl ohne jede Angabe: nimmt die freigegebene Version
    aus = r.stdout + r.stderr
    melde("B4", "Der eine Befehl (ohne Angaben) gelingt vollständig", r.returncode == 0 and "FERTIG" in aus and head(APP) == neu2 and antwortet(), aus[-2500:])
    melde("B4b", "… nutzt das Skript des freigegebenen Commits", "Update-Skript der freigegebenen Version" in aus)
    melde("B4c", "… Datenbankprüfung, Sicherung, Wiederherstellungsprobe, Startprobe liefen", all(x in aus for x in ("Integritätsprüfung vor dem Update", "Verschlüsseltes Datenpaket", "Wiederherstellungsprobe bestanden", "Neuer Programmstand startet auf der Kopie")), aus[-2500:])
    melde("B4d", "… Programmordner gehört root und ist für den Dienstbenutzer schreibgeschützt", sh(f"stat -c %U {APP}").stdout.strip() == "root" and sh(f"runuser -u opa-peters-app -- test -w {APP}").returncode != 0 and sh(f"runuser -u opa-peters-app -- test -w {APP}/app.py").returncode != 0)
    melde("B4d2", "… .git bleibt für den Dienstbenutzer unlesbar wie bisher (Rechte unverändert)", sh(f"runuser -u opa-peters-app -- ls {APP}/.git").returncode != 0 and sh(f"stat -c %a {APP}/.git").stdout.strip() == "710", sh(f"stat -c %a {APP}/.git").stdout)
    melde("B4d3", "… die GitHub-Adresse (origin) im neuen Stand zeigt auf die Quelle, nicht auf den Programmordner", sh(f"git -C {APP} -c safe.directory='*' config --get remote.origin.url").stdout.strip() == ORIGIN, sh(f"git -C {APP} -c safe.directory='*' config --get remote.origin.url").stdout)
    melde("B4d4", "… 'Das ist neu' zeigt die Änderungen, es wurde nur EINE Bestätigung verlangt", "Das ist neu gegenüber dem jetzigen Stand" in aus and "ersten 8 Zeichen" not in aus)
    melde("B4m", "… der installierte Befehl wurde auf das Skript der eingespielten Version erneuert", open(ziel).read() == sh(f"git -C {ORIGIN} show {neu2}:update.sh").stdout, "")
    melde("B4e", "… der Dienst läuft weiter als opa-peters-app", sh(f"ps -o user= -p $(cat {W}/pid)").stdout.strip().startswith("opa-peters"), sh(f"ps -o user= -p $(cat {W}/pid)").stdout)
    melde("B4f", "… systemd-Einrichtung unverändert, Protokolldatei vorhanden", "systemd-Einrichtung ist unverändert" in aus and any(f.startswith("lauf_einspielen_") for f in os.listdir(DATEN + "/update")))
    melde("B4g", "… keine Daten verloren, vorhandene Sicherungen bleiben, neue kam dazu", zeilen("kb_bestellungen") == n_vorher and len(os.listdir(DATEN + "/sicherungen/pakete")) > sicher_vorher)
    melde("B4h", "… keine Kennwörter im Protokoll", "Zitrone-Lakritz" not in aus and KW not in aus)
    # zweite Freigabe: die Schlüssel sind unverändert, es wird kein neues Kennwort verlangt; danach „bereits aktuell“
    open(ORIGIN + "/docs/UPDATE_PROBE.md", "a").write("zweite harmlose Änderung\n")
    git("add", "-A")
    git("commit", "-q", "-m", "harmlos-zwei")
    neu3 = head(ORIGIN)
    git("tag", "-f", "freigabe", neu3)
    r = skript(exe=ziel, env_extra={"OP_DIENSTBENUTZER_ERWARTET": None, "OP_JA": "JA-EINSPIELEN", "OP_SCHLUESSEL_KENNWORT": None}, stdin=subprocess.DEVNULL)
    aus3 = r.stdout + r.stderr
    melde("B4i", "Zweites Update: gelingt ohne Kennwortabfrage, weil die Schlüssel unverändert sind", r.returncode == 0 and "Ein neues Kennwort ist nicht nötig" in aus3 and head(APP) == neu3 and antwortet(), aus3[-1500:])
    r = skript(exe=ziel, env_extra={"OP_DIENSTBENUTZER_ERWARTET": None, "OP_JA": "JA-EINSPIELEN"})
    melde("B4j", "Ist die freigegebene Version schon eingespielt: freundlicher Hinweis, nichts passiert", r.returncode == 0 and "bereits auf der freigegebenen Version" in r.stdout and head(APP) == neu3, r.stdout[-400:])
    # geschützte Sitzung: der Befehl startet tmux mit eigenem Namen, hängt sich beim nächsten Mal wieder ein (-A)
    open(BIN + "/tmux", "w").write('#!/usr/bin/env bash\necho "$@" > ' + W + '/tmux_args\n')
    os.chmod(BIN + "/tmux", 0o755)
    skript(exe=ziel, env_extra={"OP_OHNE_SITZUNG": None, "OP_SITZUNG_ERZWINGEN": "1"})
    args = open(W + "/tmux_args").read() if os.path.exists(W + "/tmux_args") else ""
    melde("B4k", "Der Befehl läuft in einer geschützten Sitzung (tmux, wieder einhängbar)", "new-session -A -s opa-update" in args and "bash" in args and "abschluss" in args, args[:300])
    os.remove(BIN + "/tmux")
    # Eingabe: versehentlich getippte Pfeiltasten (Steuerzeichen) stören die Bestätigung nicht
    r = subprocess.run(["bash", "-c", 'source <(sed -n "/^frage()/,/^}/p" "$1"); printf "\\x1b[B\\x1b[B\\x1b[AJA-EINSPIELEN  \\n" | { frage "" v; echo "[$v]"; }', "x", HIER + "/update.sh"], capture_output=True, text=True)
    melde("B4l", "Pfeiltasten-Steuerzeichen und Leerzeichen werden aus der Bestätigung entfernt", "[JA-EINSPIELEN]" in r.stdout, r.stdout + r.stderr)
    r = skript("zurueck", env_extra={"OP_DIENSTBENUTZER_ERWARTET": None, "OP_JA": "JA-ZURUECK"})
    melde("B5", "Rückweg als Dienstbenutzer-Aufbau: alter Stand läuft wieder, Daten bleiben", r.returncode == 0 and head(APP) == neu2 and antwortet() and zeilen("kb_bestellungen") == n_vorher, (r.stdout + r.stderr)[-800:])
    # beschädigte Datenbank blockiert
    schlecht = W + "/schlecht"
    os.makedirs(schlecht, exist_ok=True)
    shutil.copy(DATEN + "/bestellsystem.db", schlecht + "/bestellsystem.db")
    with open(schlecht + "/bestellsystem.db", "r+b") as f:
        f.seek(8192)
        f.write(os.urandom(4096))
    r = subprocess.run([sys.executable, HIER + "/werkzeuge/update_helfer.py", "dbpruefen", schlecht], capture_output=True, text=True)
    melde("B6", "Beschädigte Datenbank: Datenbankprüfung schlägt an (kein Update)", r.returncode != 0, r.stdout[-300:])
    r = subprocess.run([sys.executable, HIER + "/werkzeuge/update_helfer.py", "dbpruefen", DATEN], capture_output=True, text=True)
    melde("B6b", "Gesunde Datenbank: Prüfung besteht", r.returncode == 0, r.stdout[-300:])
    sh(f"{BIN}/systemctl stop x")


def main():
    shutil.rmtree(W, ignore_errors=True)
    os.makedirs(W)
    # "GitHub": Kopie dieses Repositorys; "Server": Klon davon beim alten Stand
    sh(f"git clone -q {HIER} {ORIGIN}")
    git("checkout", "-q", "-B", "main", "HEAD")      # der aktuell ausgecheckte Stand dieses Repositorys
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
    r = skript("einspielen", neu, env_extra={"OP_JA": "NEIN"})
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
    phase_b(neu)
    print(f"\nErgebnis: {sum(ERG)}/{len(ERG)} bestanden")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
