#!/usr/bin/env bash
# Rein LESENDE Bestandsaufnahme des Servers (AP13, Abschluss). Ändert nichts, legt nichts an, startet/stoppt nichts.
#
# Aufruf vom MacBook (ein Befehl, Benutzer und Servername wie beim normalen Login einsetzen):
#   ssh root@IHR-SERVER 'bash -s' < werkzeuge/server_pruefung.sh > server-bericht.txt
# (Bei einem Login mit sudo:  ssh benutzer@IHR-SERVER 'sudo bash -s' < werkzeuge/server_pruefung.sh > server-bericht.txt)
#
# Die Ausgabe enthält KEINE Kennwörter, Schlüssel, Kundendaten oder Mailinhalte: von Datenbanken nur Tabellennamen und Zeilenzahlen,
# von Umgebungsvariablen nur die Namen (Werte nur für unkritische wie PORT), von Schlüsseldateien nur Name, Größe und Rechte.
# Bitte den Bericht vor dem Weitergeben kurz überfliegen.
export LC_ALL=C.UTF-8 2>/dev/null || true
APP="${OP_APP:-/opt/opa-peters/app}"
DATEN="${OP_DATEN:-/var/lib/opa-peters}"
DIENST="${OP_DIENST:-opa-peters}"
KONF="${OP_KONF:-/etc/opa-peters}"

kopf() { printf '\n===== %s =====\n' "$*"; }
{
kopf "Allgemein"
date '+%Y-%m-%d %H:%M:%S %Z'; hostname 2>/dev/null; uname -srm
grep -E '^(PRETTY_NAME|VERSION)=' /etc/os-release 2>/dev/null
uptime -p 2>/dev/null; echo "angemeldet als: $(id -un) (uid $(id -u))"
free -m 2>/dev/null | sed -n '1,2p'
df -hP / "$DATEN" "$(dirname "$APP")" 2>/dev/null | awk '!s[$0]++'

kopf "Werkzeuge vorhanden (für das Einspielen nötig)"
for b in git python3 systemctl runuser unshare ip tar curl journalctl sqlite3 nginx apache2 certbot rsync; do
  printf '%-11s %s\n' "$b" "$(command -v "$b" 2>/dev/null || echo '-')"
done
python3 --version 2>&1; python3 -c 'import sqlite3;print("sqlite",sqlite3.sqlite_version)' 2>&1

kopf "Dienst $DIENST"
systemctl show "$DIENST" -p LoadState -p ActiveState -p SubState -p User -p Group -p WorkingDirectory -p ExecStart -p MainPID -p NRestarts -p ActiveEnterTimestamp -p FragmentPath -p DropInPaths -p EnvironmentFiles 2>&1
echo "--- Unit-Datei (Werte von Environment= werden ausgeblendet)"
systemctl cat "$DIENST" 2>&1 | while IFS= read -r z; do
  case "$z" in
    Environment=*) echo "Environment= [nur Namen:] $(echo "$z" | grep -oE '[A-Za-z_][A-Za-z0-9_]*=' | tr '\n' ' ')";;
    *) echo "$z";;
  esac
done
echo "--- Zeitgesteuerte Aufgaben"
systemctl list-timers --all --no-pager 2>/dev/null | grep -i -E 'opa|peters|NEXT' | head
crontab -l 2>/dev/null | sed -E 's/(pass|secret|token|key)[^ ]*/***/Ig' | head -20

kopf "Umgebung des laufenden Dienstes (nur Namen; unkritische Werte)"
PID="$(systemctl show "$DIENST" -p MainPID --value 2>/dev/null)"
if [ "${PID:-0}" -gt 0 ] 2>/dev/null && [ -r "/proc/$PID/environ" ]; then
  tr '\0' '\n' < "/proc/$PID/environ" | while IFS='=' read -r k v; do
    case "$k" in
      PORT|HOST|DATA_DIR|PUBLIC_BASE_URL|TEST_MODUS|SITZUNG_STUNDEN|BACKUP_*|SICHERUNG_EXTERN) echo "$k=$v";;
      PATH|LANG|LC_*|HOME|USER|LOGNAME|SHELL|PWD|INVOCATION_ID|JOURNAL_STREAM|SYSTEMD_EXEC_PID|MEMORY_PRESSURE_*) ;;
      *) echo "$k=[gesetzt, ${#v} Zeichen]";;
    esac
  done | sort
else
  echo "(Dienst läuft nicht oder Umgebung nicht lesbar)"
fi
for f in "$KONF"/*.env "$KONF"/*; do
  [ -f "$f" ] || continue
  echo "Datei $f: $(stat -c '%U:%G %a %s Byte' "$f")  Variablennamen: $(grep -E '^[A-Za-z_][A-Za-z0-9_]*=' "$f" 2>/dev/null | cut -d= -f1 | tr '\n' ' ')"
done

kopf "Programmstand $APP"
if [ -d "$APP/.git" ]; then
  G=(git -c safe.directory='*' -C "$APP")
  echo "Besitzer: $(stat -c '%U:%G' "$APP")"
  echo "HEAD:     $("${G[@]}" rev-parse HEAD 2>&1)"
  echo "Zweig:    $("${G[@]}" rev-parse --abbrev-ref HEAD 2>&1)"
  echo "Eingecheckt am: $("${G[@]}" log -1 --format='%ad  %s' --date=short 2>&1)"
  echo "Remote:   $("${G[@]}" remote -v 2>&1 | head -2 | sed -E 's#//[^@/ ]*@#//***@#')"
  echo "Auf Zweigen (lokal bekannt): $("${G[@]}" branch -r --contains HEAD 2>/dev/null | tr -d ' ' | tr '\n' ' ')"
  echo "Von Hand geänderte Dateien (Namen):"; "${G[@]}" status --porcelain --untracked-files=no 2>&1 | head -20
  echo "Nicht in Git liegende Dateien/Ordner (Namen):"; "${G[@]}" status --porcelain --untracked-files=normal 2>&1 | grep '^??' | head -20
  echo "Letzte Commits:"; "${G[@]}" log -3 --format='  %h %ad %s' --date=short 2>&1
else
  echo "KEIN Git-Ordner unter $APP"; ls -la "$APP" 2>&1 | head -20
fi
echo "--- Dateien im Programmordner (oberste Ebene)"; ls -1 "$APP" 2>&1 | head -60 | tr '\n' ' '; echo
echo "--- Python-Umgebung"
if [ -x "$APP/.venv/bin/python" ]; then
  echo "Python: $("$APP/.venv/bin/python" --version 2>&1) ($(readlink -f "$APP/.venv/bin/python"))"
  "$APP/.venv/bin/python" -m pip list --format=freeze 2>&1 | head -60
else
  echo "keine .venv unter $APP/.venv"
fi
[ -f "$APP/requirements.txt" ] && { echo "--- requirements.txt:"; cat "$APP/requirements.txt"; }
[ -d "$APP.alt" ] && echo "Vorhanden: $APP.alt (früherer Stand: $(git -c safe.directory='*' -C "$APP.alt" rev-parse HEAD 2>/dev/null))"
ls -d "$APP".* 2>/dev/null

kopf "Datenordner $DATEN"
echo "Besitzer: $(stat -c '%U:%G %a' "$DATEN" 2>&1)"
ls -la "$DATEN" 2>&1 | awk '{print $1, $3, $4, $5, $9}' | head -60
echo "--- Größen"; du -sh "$DATEN" "$DATEN"/* 2>/dev/null | sort -h | tail -15
echo "--- Schlüssel- und Geheimnisdateien (nur Name, Besitzer, Rechte, Größe)"
for f in "$DATEN/personal.key" "$DATEN/buchhaltung/zugang.key" "$DATEN/app_secret" "$DATEN/ersteinrichtung.txt" "$KONF/push_private.pem" "$KONF/push_public.pem" "$KONF/mail.env"; do
  if [ -e "$f" ]; then echo "vorhanden: $f $(stat -c '%U:%G %a %s Byte' "$f")"; else echo "fehlt:     $f"; fi
done

kopf "Datenbanken (nur lesend: Struktur und Zeilenzahlen, keine Inhalte)"
python3 - "$DATEN" <<'PY'
import os, sqlite3, sys
daten = sys.argv[1]
for name, pfad in (("bestellsystem", os.path.join(daten, "bestellsystem.db")), ("buchhaltung", os.path.join(daten, "buchhaltung", "buchhaltung.db"))):
    print(f"--- {name}: {pfad}")
    if not os.path.exists(pfad):
        print("   fehlt"); continue
    print(f"   Größe: {os.path.getsize(pfad)//1024} KB, geändert {__import__('time').strftime('%Y-%m-%d %H:%M', __import__('time').localtime(os.path.getmtime(pfad)))}")
    try:
        c = sqlite3.connect(pfad, timeout=20)
        c.execute("PRAGMA query_only=1")
        print("   Journal-Modus:", c.execute("PRAGMA journal_mode").fetchone()[0], "| user_version:", c.execute("PRAGMA user_version").fetchone()[0])
        print("   Schnellprüfung:", c.execute("PRAGMA quick_check").fetchone()[0])
        tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        print(f"   {len(tabs)} Tabellen")
        zeilen = []
        for t in tabs:
            try:
                zeilen.append(f"{t}={c.execute(f'SELECT COUNT(*) FROM \"{t}\"').fetchone()[0]}")
            except Exception as f:
                zeilen.append(f"{t}=FEHLER")
        print("   " + ", ".join(zeilen))
        for t, sp in (("sich_benutzer", "aktiv"), ("sich_benutzer_rollen", "rolle")):
            if t in tabs:
                try:
                    print(f"   {t} nach {sp}:", dict(c.execute(f"SELECT {sp}, COUNT(*) FROM {t} GROUP BY {sp}").fetchall()))
                except Exception:
                    pass
        c.close()
    except Exception as f:
        print("   FEHLER beim Lesen:", type(f).__name__, f)
PY

kopf "Sicherungen"
ls -la "$DATEN/sicherungen" 2>&1 | head -5
echo "Anzahl Pakete: $(ls "$DATEN"/sicherungen/pakete 2>/dev/null | wc -l)"
ls -lat "$DATEN"/sicherungen/pakete 2>/dev/null | head -6 | awk '{print $5, $6, $7, $8, $9}'
for f in $(ls -t "$DATEN"/sicherungen/pakete/* 2>/dev/null | head -2); do echo "$(basename "$f"): Kopf=$(head -c 6 "$f" 2>/dev/null | tr -c 'A-Za-z0-9' '?')"; done
echo "Externe Kopie eingerichtet (Variable SICHERUNG_EXTERN im Dienst): $(tr '\0' '\n' < "/proc/${PID:-1}/environ" 2>/dev/null | grep -c '^SICHERUNG_EXTERN=')"

kopf "Netz und Webserver"
ss -ltn 2>/dev/null | awk 'NR==1 || /LISTEN/' | head -20
for d in nginx apache2 caddy; do printf '%-8s %s\n' "$d" "$(systemctl is-active "$d" 2>/dev/null)"; done
grep -rhoE '^\s*(server_name|proxy_pass|listen)\s+[^;]+' /etc/nginx/sites-enabled /etc/nginx/conf.d 2>/dev/null | sort -u | head -30
grep -rhoE '^\s*(ServerName|ProxyPass)\s+\S+(\s+\S+)?' /etc/apache2/sites-enabled 2>/dev/null | sort -u | head -20
command -v certbot >/dev/null && certbot certificates 2>/dev/null | grep -E 'Certificate Name|Domains|Expiry' | head -12
echo "--- Antworten des Dienstes (lokal)"
P="$(tr '\0' '\n' < "/proc/${PID:-1}/environ" 2>/dev/null | sed -n 's/^PORT=//p')"; P="${P:-8000}"
for pfad in /admin/login /login /shop /api/shop/katalog /manifest.json; do
  printf '%-22s %s\n' "$pfad" "$(python3 -c 'import sys,urllib.request,urllib.error
try: print(urllib.request.urlopen("http://127.0.0.1:"+sys.argv[1]+sys.argv[2],timeout=8).status)
except urllib.error.HTTPError as f: print(f.code)
except Exception as f: print("keine Antwort")' "$P" "$pfad" 2>&1)"
done

kopf "Dienstprotokoll (nur Zählungen, keine Inhalte)"
journalctl -u "$DIENST" --since '-24h' --no-pager 2>/dev/null | wc -l | sed 's/^/Zeilen letzte 24 h: /'
journalctl -u "$DIENST" --since '-24h' --no-pager -p err 2>/dev/null | grep -v '^--' | wc -l | sed 's/^/davon Fehlerzeilen: /'
journalctl -u "$DIENST" --since '-24h' --no-pager 2>/dev/null | grep -oE '[A-Za-z]+(Error|Exception)' | sort | uniq -c | sort -rn | head -8
echo "Neustarts seit Boot: $(systemctl show "$DIENST" -p NRestarts --value 2>/dev/null)"

kopf "Zugang zu GitHub (für das Einspielen)"
if [ -d "$APP/.git" ]; then
  U="$(git -c safe.directory='*' -C "$APP" remote get-url origin 2>/dev/null)"
  case "$U" in git@*|ssh://*) echo "Remote-Art: SSH (Schlüssel des Benutzers $(stat -c %U "$APP/.git"))";; https://*) echo "Remote-Art: HTTPS (Zugangsdaten im Remote-Link: $(echo "$U" | grep -c '@'))";; *) echo "Remote-Art: $U";; esac
  git -c safe.directory='*' -C "$APP" config --get credential.helper 2>/dev/null | sed 's/^/credential.helper: /'
  echo "Erreichbarkeit von GitHub (nur Verbindungstest, nichts wird geladen):"
  timeout 15 git -c safe.directory='*' -C "$APP" ls-remote --heads origin < /dev/null 2>&1 | head -3 | sed -E 's/[0-9a-f]{40}/<Kennung>/'
fi
kopf "Ende der Bestandsaufnahme (es wurde nichts verändert)"
} 2>&1
