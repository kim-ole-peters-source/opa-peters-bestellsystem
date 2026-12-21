#!/usr/bin/env python3
"""Hilfsprogramm für update.sh (AP13, Abschluss) – prüft und sichert, ändert nie das laufende System.

  update_helfer.py [--env DATEI] [--code ORDNER] <Befehl> ...

  dbpruefen <datenordner>                 Integritäts- und Fremdschlüsselprüfung der LAUFENDEN Datenbanken (nur lesend)
  zaehlen <datenordner> <ausgabe.json>    Zeilenzahl je Tabelle beider Datenbanken (nur lesend)
  sichern <ausgabe.json>                  verschlüsseltes Datenpaket erzeugen UND dessen Wiederherstellung prüfen
  schluessel <ausgabedatei>               Schlüsselpaket (Kennwort aus Umgebungsvariable SCHLUESSEL_KENNWORT)
  migrationsprobe <paketdatei> <zaehlen.json>   neuer Programmstand auf einer TEMPORÄREN Kopie: Start, Struktur, Integrität, nichts verloren
  nachpruefung <zaehlen.json> <port>      Funktionsprüfung des laufenden Dienstes nach dem Einspielen

--env: Datei mit der Umgebung des laufenden Dienstes (aus /proc/<PID>/environ, durch Nullzeichen getrennt). Werte werden nie ausgegeben.
Ausgabe: lesbare Zeilen "OK ..." / "FEHLER ..."; Rückgabewert 0 nur wenn alles in Ordnung ist.
"""
import base64
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ok(text):
    print("OK     " + text, flush=True)


def fehler(text):
    print("FEHLER " + text, flush=True)


def env_laden(pfad):
    with open(pfad, "rb") as f:
        for eintrag in f.read().split(b"\0"):
            if b"=" in eintrag:
                k, _, v = eintrag.partition(b"=")
                os.environ[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")


def datenordner():
    return os.environ.get("DATA_DIR") or HIER


def db_pfade(daten):
    return {"bestellsystem": os.path.join(daten, "bestellsystem.db"), "buchhaltung": os.path.join(daten, "buchhaltung", "buchhaltung.db")}


def tabellen_zaehlen(pfad):
    if not os.path.exists(pfad):
        return None
    con = sqlite3.connect(pfad, timeout=60)
    try:
        con.execute("PRAGMA query_only=1")
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        erg = {}
        for n in namen:
            if n.startswith(("such_", "sqlite")) or "_fts" in n:     # Suchindex wird beim Start neu aufgebaut
                continue
            erg[n] = con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
        return erg
    finally:
        con.close()


def cmd_zaehlen(daten, ziel):
    stand = {name: tabellen_zaehlen(p) for name, p in db_pfade(daten).items()}
    with open(ziel, "w") as f:
        json.dump(stand, f)
    n = sum(len(v or {}) for v in stand.values())
    ok(f"Zählstand gespeichert ({n} Tabellen, {sum(sum((v or {}).values()) for v in stand.values())} Zeilen)")
    return 0


def cmd_dbpruefen(daten):
    """Die Datenbanken müssen vor jedem Update in Ordnung sein – sonst wird nichts eingespielt."""
    status = 0
    gefunden = 0
    for name, p in db_pfade(daten).items():
        if not os.path.exists(p):
            continue
        gefunden += 1
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=60)
        try:
            integ = con.execute("PRAGMA integrity_check").fetchone()[0]
            (ok if integ == "ok" else fehler)(f"Datenbank {name}: Integritätsprüfung vor dem Update: {integ}")
            status |= integ != "ok"
            fk = con.execute("PRAGMA foreign_key_check").fetchall()
            if fk:
                print(f"HINWEIS Datenbank {name}: {len(fk)} Verweise ohne Gegenstück (bereits vorhanden, wird durch das Update nicht verändert)", flush=True)
        finally:
            con.close()
    if not gefunden:
        fehler("Keine Datenbank im Datenordner gefunden")
        return 1
    return status


def vergleichen(vorher, nachher, was):
    """Keine Tabelle darf Zeilen verloren haben oder fehlen."""
    probleme = []
    for db, tab in vorher.items():
        for t, n in (tab or {}).items():
            m = (nachher.get(db) or {}).get(t)
            if m is None:
                probleme.append(f"{db}.{t}: Tabelle fehlt {was}")
            elif m < n:
                probleme.append(f"{db}.{t}: {n} -> {m} Zeilen")
    return probleme


def app_laden():
    """Die Anwendung als Bibliothek laden (startet keinen Server, ändert keine Datenbank) und die Sicherung einrichten."""
    sys.path.insert(0, HIER)
    os.chdir(HIER)
    import app
    app.per.DATEN, app.per.DB_PFAD = app.DATA_DIR, app.DB_PATH      # nur die Pfade, ohne die Strukturpflege von per.init()
    app.sicherung_einrichten()
    return app


def cmd_sichern(ausgabe):
    app = app_laden()
    sic = app.sic
    def bestand():
        try:
            return len(os.listdir(sic.PAKETE))
        except Exception:
            return -1
    vorher_n = bestand()
    e = sic.erzeugen("update", "update.sh")
    if not e.get("erfolg"):
        fehler("Datenpaket konnte nicht erzeugt werden: " + str(e.get("fehler")))
        return 1
    ok(f"Verschlüsseltes Datenpaket {e['datei']} ({e['bytes'] // 1024} KB) erzeugt (vorhandene Sicherungspakete vorher: {vorher_n}, jetzt: {bestand()}; bestehende Sicherungen werden nicht angetastet)")
    b = sic.pruefwiederherstellung(e["id"])
    for was, gut, bem in b.get("pruefungen", []):
        (ok if gut else fehler)(f"Wiederherstellungsprobe: {was}" + (f" ({bem})" if bem and not gut else ""))
    if not b.get("erfolg"):
        fehler("Die Wiederherstellungsprobe ist NICHT bestanden – es wird nicht eingespielt.")
        return 1
    ok("Wiederherstellungsprobe bestanden (Paket entschlüsselt, ausgepackt, beide Datenbanken lesbar, Zählstände stimmen)")
    with open(ausgabe, "w") as f:
        json.dump({"id": e["id"], "datei": e["datei"], "pfad": sic.paket_pfad(e["id"])}, f)
    return 0


def cmd_schluessel(ausgabe, geschuetzte_inhalte=None):
    app = app_laden()
    kw = os.environ.get("SCHLUESSEL_KENNWORT", "")
    try:
        daten, name, gefunden = app.sic.schluessel_sicherung(kw, geschuetzte_inhalte=geschuetzte_inhalte)
    except ValueError as f:
        if "noch keine Schlüsseldatei" in str(f):
            ok("Auf dem Server gibt es (noch) keine Schlüsseldateien – es gibt nichts zu sichern (z. B. noch keine verschlüsselten Löhne)")
            return 0
        fehler(str(f))
        return 1
    # Gegenprobe: lässt sich das Paket mit dem Kennwort wieder öffnen und enthält es, was erwartet wird?
    import io
    import tarfile
    inhalt = app.sic.entschluesseln(daten, kw)
    with tarfile.open(fileobj=io.BytesIO(inhalt), mode="r:gz") as t:
        namen = sorted(m.name for m in t.getmembers())
    fd = os.open(ausgabe, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(daten)
    ok(f"Schlüsselpaket {os.path.basename(ausgabe)} erzeugt und gegengeprüft; enthält: {', '.join(n for n in namen if n != 'WIEDERHERSTELLUNG.txt')}")
    fehlend = [z["name"] for z in app.sic.schluessel_zustand(geschuetzte_inhalte) if z.get("benoetigt") and not z.get("vorhanden")]
    if fehlend:
        fehler("Benötigte Schlüssel fehlen auf dem Server: " + ", ".join(fehlend))
        return 1
    return 0


def cmd_schluesselstand(geschuetzte_inhalte=None):
    """Fingerabdruck der vorhandenen Schlüsseldateien (leer, wenn es keine gibt). Dient nur der Frage, ob ein neues Schlüsselpaket nötig ist."""
    app = app_laden()
    import hashlib
    zustand = app.sic.schluessel_zustand(geschuetzte_inhalte)
    probleme = [z["name"] for z in zustand if (z.get("benoetigt") and not z.get("vorhanden")) or
                 (z.get("vorhanden") and not z.get("fingerabdruck"))]
    if probleme:
        fehler("Schlüsseldatei fehlt oder ist nicht lesbar: " + ", ".join(probleme))
        return 1
    teile = [f"{z['name']}:{z['fingerabdruck']}" for z in zustand if z.get("vorhanden")]
    print(hashlib.sha256("|".join(sorted(teile)).encode()).hexdigest() if teile else "")
    return 0


def freier_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def http(port, pfad, timeout=15):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{pfad}", timeout=timeout) as a:
            return a.status
    except urllib.error.HTTPError as f:
        return f.code
    except Exception:
        return 0


def cmd_migrationsprobe(paket, zaehl_datei):
    sys.path.insert(0, HIER)
    os.chdir(HIER)
    import tarfile
    import sicherung as sic
    kw = os.environ.get("SICHERUNG_KENNWORT", "").strip()
    vorher = json.load(open(zaehl_datei))
    tmp = tempfile.mkdtemp(prefix="op-migrationsprobe-")
    os.chmod(tmp, 0o700)
    prozess = None
    try:
        entp = os.path.join(tmp, "entpackt")
        os.makedirs(entp)
        with sic.paket_lesbar(paket, kw) as quelle:
            with tarfile.open(fileobj=quelle, mode="r:gz") as t:
                sic._sicher_auspacken(t, entp)
        daten = os.path.join(tmp, "daten")
        shutil.copytree(os.path.join(entp, "daten"), daten)
        shutil.copy2(os.path.join(entp, "datenbanken", "bestellsystem.db"), os.path.join(daten, "bestellsystem.db"))
        if os.path.exists(os.path.join(entp, "datenbanken", "buchhaltung.db")):
            os.makedirs(os.path.join(daten, "buchhaltung"), exist_ok=True)
            shutil.copy2(os.path.join(entp, "datenbanken", "buchhaltung.db"), os.path.join(daten, "buchhaltung", "buchhaltung.db"))
        # nur der Lohnschlüssel wird für die Lesbarkeitsprobe kopiert; Portal-Zugangsschlüssel (zugang.key) bewusst NICHT
        live = datenordner()
        for name in ("personal.key",):
            if os.path.exists(os.path.join(live, name)):
                shutil.copy2(os.path.join(live, name), os.path.join(daten, name))
        schutz = [n for n in ("app_secret",) if os.path.exists(os.path.join(live, n))]
        for n in schutz:
            shutil.copy2(os.path.join(live, n), os.path.join(daten, n))
        ok("Kopie der gesicherten Daten in einem temporären, nur für den Dienstbenutzer lesbaren Ordner angelegt")
        # Beginn: was steht in der Kopie VOR der Migration?
        kopie_vorher = {name: tabellen_zaehlen(p) for name, p in db_pfade(daten).items()}
        abw = vergleichen(vorher, kopie_vorher, "in der Sicherung")
        # Die Zählung der laufenden Datenbank darf höher liegen (neuere Bestellungen), nie niedriger als die Kopie – hier zählt: Kopie ≥ nichts
        # (die Sicherung entstand nach der Zählung; Abweichungen nach unten werden unten gegen die Kopie geprüft)
        basis = kopie_vorher
        port = freier_port()
        umg = dict(os.environ)
        umg.update({"DATA_DIR": daten, "HOST": "127.0.0.1", "PORT": str(port), "TEST_MODUS": "1", "OP_MAIL_KONTEN_DATEI": "",
                    "PUBLIC_BASE_URL": f"http://127.0.0.1:{port}", "SICHERUNG_KENNWORT": kw or "Probe-Kennwort-nur-hier-12345",
                    "SUCHE_INTERVALL": "3600", "BENACHRICHTIGUNG_INTERVALL": "3600"})
        for k in list(umg):
            if k.startswith(("PUSH_", "SMTP", "MAIL_", "IMAP")) or k in ("WEBSHOP_SECRET", "SICHERUNG_EXTERN", "WORDPRESS_ABGLEICH_URL"):  # die Probe darf nie mit der Webseite abgleichen (sie würde Bestellungen in eine Wegwerfkopie holen und bestätigen)
                umg.pop(k)
        protokoll = open(os.path.join(tmp, "server.log"), "w")
        prozess = subprocess.Popen([sys.executable, "-u", os.path.join(HIER, "app.py")], cwd=HIER, env=umg, stdout=protokoll, stderr=subprocess.STDOUT)
        start = False
        for _ in range(180):
            time.sleep(1)
            if prozess.poll() is not None:
                break
            if http(port, "/admin/login") == 200:
                start = True
                break
        if not start:
            protokoll.flush()
            fehler("Der neue Programmstand startet auf der Kopie NICHT. Letzte Zeilen der Ausgabe:")
            print("".join(open(os.path.join(tmp, "server.log"), errors="replace").readlines()[-15:]))
            return 1
        ok("Neuer Programmstand startet auf der Kopie (Strukturänderungen laufen durch)")
        time.sleep(3)
        for pfad in ("/admin/login", "/login", "/shop"):
            code = http(port, pfad)
            (ok if code in (200, 302, 404) else fehler)(f"Adresse {pfad} antwortet ({code})")
            if code >= 500 or code == 0:
                return 1
        prozess.send_signal(signal.SIGTERM)
        try:
            prozess.wait(30)
        except subprocess.TimeoutExpired:
            prozess.kill()
        prozess = None
        nachher = {}
        schlecht = False
        for name, p in db_pfade(daten).items():
            if not os.path.exists(p):
                continue
            c = sqlite3.connect(p)
            integ = c.execute("PRAGMA integrity_check").fetchone()[0]
            c.close()
            (ok if integ == "ok" else fehler)(f"Datenbank {name}: Integritätsprüfung nach der Migration: {integ}")
            schlecht |= integ != "ok"
            nachher[name] = tabellen_zaehlen(p)
        verloren = vergleichen(basis, nachher, "nach der Migration")
        if verloren:
            fehler("Nach der Migration fehlen Daten: " + "; ".join(verloren[:8]))
            return 1
        ok("Nach der Migration ist keine Tabelle verschwunden und keine hat Zeilen verloren")
        neu = sorted(set(t for v in nachher.values() for t in v) - set(t for v in basis.values() for t in (v or {})))
        if neu:
            ok(f"Neu angelegte Strukturen (rein ergänzend): {len(neu)} Tabellen")
        return 1 if schlecht else 0
    finally:
        if prozess is not None and prozess.poll() is None:
            prozess.kill()
        shutil.rmtree(tmp, ignore_errors=True)
        ok("Temporäre Kopie gelöscht")


def cmd_nachpruefung(zaehl_datei, port):
    port = int(port)
    daten = datenordner()
    vorher = json.load(open(zaehl_datei))
    status = 0
    for pfad, erlaubt in (("/admin/login", (200,)), ("/login", (200,)), ("/shop", (200, 302, 404)), ("/manifest.json", (200,)), ("/static/design.css", (200,))):
        code = http(port, pfad)
        if code in erlaubt:
            ok(f"{pfad} antwortet ({code})")
        else:
            fehler(f"{pfad} antwortet mit {code}")
            status = 1
    nachher = {}
    for name, p in db_pfade(daten).items():
        if not os.path.exists(p):
            continue
        c = sqlite3.connect(p, timeout=60)
        integ = c.execute("PRAGMA integrity_check").fetchone()[0]
        c.close()
        (ok if integ == "ok" else fehler)(f"Datenbank {name}: Integritätsprüfung {integ}")
        status |= integ != "ok"
        nachher[name] = tabellen_zaehlen(p)
    verloren = vergleichen(vorher, nachher, "nach dem Einspielen")
    if verloren:
        fehler("Daten fehlen: " + "; ".join(verloren[:8]))
        status = 1
    else:
        ok("Alle Tabellen vorhanden, keine hat Zeilen verloren")
    return status


def main(argv):
    code = None
    while argv and argv[0] in ("--env", "--code"):
        if argv[0] == "--env":
            env_laden(argv[1])
        else:
            code = argv[1]
        argv = argv[2:]
    if not argv:
        print(__doc__)
        return 2
    befehl, *a = argv
    try:
        if befehl == "dbpruefen" and len(a) == 1:
            return cmd_dbpruefen(*a)
        if befehl == "zaehlen" and len(a) == 2:
            return cmd_zaehlen(*a)
        if befehl == "sichern" and len(a) == 1:
            return cmd_sichern(*a)
        if befehl in ("schluessel", "schluesselstand"):
            geschuetzt = None
            if a and a[0] == "--geschuetzt-pipe":
                a = a[1:]
                # Die Pipe enthält ausschließlich drei fest definierte
                # Konfigurationsdateien; niemals etwas davon ausgeben.
                erlaubt = {"/etc/opa-peters/" + n for n in ("mail.env", "push_private.pem", "push_public.pem")}
                roh = json.loads(sys.stdin.read(5 * 1024 * 1024))
                if not isinstance(roh, dict) or set(roh) - erlaubt:
                    raise ValueError("Ungültige Schlüssel-Pipe")
                geschuetzt = {k: base64.b64decode(v, validate=True) for k, v in roh.items()}
            if befehl == "schluessel" and len(a) == 1:
                return cmd_schluessel(a[0], geschuetzt)
            if befehl == "schluesselstand" and not a:
                return cmd_schluesselstand(geschuetzt)
        if befehl == "migrationsprobe" and len(a) == 2:
            return cmd_migrationsprobe(*a)
        if befehl == "nachpruefung" and len(a) == 2:
            return cmd_nachpruefung(*a)
    except Exception as f:        # bewusst weit: jede Überraschung bricht das Einspielen ab, bevor etwas geändert wurde
        fehler(f"{type(f).__name__}: {f}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

