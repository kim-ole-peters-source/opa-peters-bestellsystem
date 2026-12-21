#!/usr/bin/env bash
# Rein LESENDE Ursachenanalyse für Serverausfälle (Absturz des Programms oder des ganzen Servers).
# Ändert nichts, startet/stoppt nichts. Legt nur den Bericht selbst ab (nur für root lesbar).
#
#   opa-update diagnose                                   (nach dem Einspielen dieses Standes)
#   ssh root@IHR-SERVER 'bash -s' < werkzeuge/server_diagnose.sh > diagnose.txt     (vorher, vom Mac aus)
#
# Der Bericht enthält KEINE Kennwörter, Schlüssel, Kundendaten oder Mailinhalte:
#  - von Programmmeldungen nur Zählungen und Fehlerarten (z. B. "MemoryError"), keine Texte,
#  - von Prozessen nur Name und Verbrauch, nie die Befehlszeile,
#  - aus dem Webserver-Protokoll nur Zählungen je Tag, keine Adressen.
export LC_ALL=C.UTF-8 2>/dev/null || export LC_ALL=C
APP="${OP_APP:-/opt/opa-peters/app}"
DATEN="${OP_DATEN:-/var/lib/opa-peters}"
DIENST="${OP_DIENST:-opa-peters}"
TAGE="${OP_DIAGNOSE_TAGE:-30}"
STEMPEL="$(date +%Y-%m-%d_%H-%M-%S)"
ZIEL="$DATEN/diagnose"
kopf() { printf '\n===== %s =====\n' "$*"; }
hat() { command -v "$1" >/dev/null 2>&1; }

bericht() {
kopf "Allgemein"
date '+%Y-%m-%d %H:%M:%S %Z'; uname -srm
grep -E '^PRETTY_NAME=' /etc/os-release 2>/dev/null
echo "Läuft seit: $(uptime -p 2>/dev/null) (seit $(uptime -s 2>/dev/null))"
echo "Prozessorkerne: $(nproc 2>/dev/null)  Modell: $(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2 | xargs)"
echo "Virtualisierung: $(systemd-detect-virt 2>/dev/null || echo unbekannt)"
free -m 2>/dev/null
echo "swappiness=$(cat /proc/sys/vm/swappiness 2>/dev/null)  overcommit_memory=$(cat /proc/sys/vm/overcommit_memory 2>/dev/null)"
swapon --show 2>/dev/null || echo "(kein Swap eingerichtet)"
echo "Last: $(cat /proc/loadavg 2>/dev/null)"
for p in memory io cpu; do [ -r /proc/pressure/$p ] && echo "Druck ($p): $(tr '\n' ' ' < /proc/pressure/$p)"; done

kopf "Neustarts des GESAMTEN Servers (letzte $TAGE Tage)"
if [ -d /var/log/journal ]; then echo "Systemprotokoll: dauerhaft gespeichert (/var/log/journal)"; else echo "ACHTUNG: Systemprotokoll wird NICHT dauerhaft gespeichert – frühere Starts sind nicht nachvollziehbar."; fi
journalctl --list-boots --no-pager 2>/dev/null | tail -20
echo "--- last (reboot/shutdown)"
last -x -F reboot shutdown 2>/dev/null | head -20
echo "--- Ende der vorherigen Starts (sauber heruntergefahren oder abrupt?)"
for b in -1 -2 -3 -4 -5 -6 -7 -8; do
  zeilen="$(journalctl -b "$b" -n 60 --no-pager -o short-iso 2>/dev/null)" || continue
  [ -n "$zeilen" ] || continue
  ende="$(printf '%s\n' "$zeilen" | tail -1 | cut -c1-25)"
  if printf '%s\n' "$zeilen" | grep -qE 'Journal stopped|System is (powering down|rebooting)|Reached target .*(Shutdown|Power-Off|Reboot)|systemd-shutdown'; then
    echo "Start $b: endete $ende – SAUBER heruntergefahren (Neustart/Ausschalten wurde ausgelöst)"
  else
    echo "Start $b: endete $ende – ABRUPT (kein Herunterfahren protokolliert: Absturz, Einfrieren, harter Neustart durch Anbieter)"
    printf '%s\n' "$zeilen" | grep -E 'kernel:|systemd\[1\]:' | grep -vE 'audit' | tail -8 | sed 's/^/      /'
  fi
done

kopf "Speichermangel (OOM-Killer) und Kernelfehler (letzte $TAGE Tage)"
journalctl -k --since "-${TAGE}d" --no-pager -o short-iso 2>/dev/null \
  | grep -iE 'out of memory|oom-kill|oom_reaper|Killed process|invoked oom-killer|blocked for more than|hung_task|soft lockup|I/O error|EXT4-fs error|Remounting filesystem read-only|segfault' \
  | sed -E 's/(Killed process [0-9]+ \()([^)]*)\).*(total-vm:[0-9]+kB).*(anon-rss:[0-9]+kB).*/\1\2) \3 \4/' | tail -60
echo "--- Zählung"
echo "OOM-Ereignisse: $(journalctl -k --since "-${TAGE}d" --no-pager 2>/dev/null | grep -ciE 'invoked oom-killer|Out of memory')"
echo "Beendete Prozesse nach Name:"
journalctl -k --since "-${TAGE}d" --no-pager 2>/dev/null | grep -oE 'Killed process [0-9]+ \([^)]*\)' | sed -E 's/.*\((.*)\)/\1/' | sort | uniq -c | sort -rn

kopf "Programmdienst $DIENST"
systemctl show "$DIENST" -p ActiveState -p SubState -p Result -p NRestarts -p ExecMainStartTimestamp -p ExecMainStatus -p MemoryCurrent -p MemoryPeak -p MemoryHigh -p MemoryMax -p TasksCurrent -p Restart -p RestartUSec -p OOMScoreAdjust -p DropInPaths 2>/dev/null
echo "--- Starts, Stopps, Abbrüche (nur Meldungen von systemd)"
journalctl -u "$DIENST" --since "-${TAGE}d" --no-pager -o short-iso _PID=1 2>/dev/null \
  | grep -E 'Started|Stopped|Stopping|Main process exited|Failed with result|code=killed|status=9|oom|Scheduled restart|start request repeated' | tail -60
echo "--- Programmfehler je Tag (nur Anzahl)"
journalctl -u "$DIENST" --since "-${TAGE}d" --no-pager -o short-iso 2>/dev/null | grep -E 'Traceback' | cut -c1-10 | sort | uniq -c
echo "--- Fehlerarten (nur Name)"
journalctl -u "$DIENST" --since "-${TAGE}d" --no-pager -o cat 2>/dev/null | grep -oE '^[A-Za-z_.]*(Error|Exception|Exit|Interrupt)\b' | sort | uniq -c | sort -rn | head -15
echo "--- Hinweise auf Datenbanksperren / Speicher / Serverwarnungen (Anzahl)"
for m in 'database is locked' 'MemoryError' 'Cannot allocate memory' 'No space left' 'SERVERWARNUNG' 'zwischengespeichert'; do
  printf '%-28s %s\n' "$m" "$(journalctl -u "$DIENST" --since "-${TAGE}d" --no-pager -o cat 2>/dev/null | grep -c "$m")"
done
pid="$(systemctl show -p MainPID --value "$DIENST" 2>/dev/null)"
if [ "${pid:-0}" -gt 0 ] 2>/dev/null; then
  echo "Programm jetzt: $(grep -E 'VmRSS|VmHWM|Threads' /proc/$pid/status 2>/dev/null | tr -s ' \t' ' ' | tr '\n' ' ')"
fi

kopf "Prozesse mit dem größten Speicherverbrauch (ohne Befehlszeilen)"
ps -eo pid,user:14,rss,pcpu,etime,nlwp,comm --sort=-rss 2>/dev/null | head -15

kopf "Festplatte"
df -hP 2>/dev/null | grep -vE 'tmpfs|udev|overlay'
df -iP / "$DATEN" 2>/dev/null | awk '!s[$0]++'
echo "--- Datenordner"
du -sh "$DATEN"/* 2>/dev/null | sort -rh | head -20
echo "--- Datenbanken"
ls -la "$DATEN"/*.db "$DATEN"/*.db-wal "$DATEN"/*/*.db 2>/dev/null | awk '{print $5, $9}'
echo "--- Sicherungen"
ls -1 "$DATEN/sicherungen/pakete" 2>/dev/null | wc -l | sed 's/^/Anzahl Pakete: /'
du -sh "$DATEN/sicherungen/pakete" "$DATEN/sicherungen/vor-update" "$DATEN/sicherungen/pruefstand" "$DATEN/update" 2>/dev/null
ls -1d "$APP".alt* "$APP".fehlgeschlagen-* "$APP".neu 2>/dev/null | while read -r d; do echo "$(du -sh "$d" 2>/dev/null)"; done
echo "--- Systemprotokoll: $(journalctl --disk-usage 2>/dev/null)"
du -sh /var/log 2>/dev/null

kopf "Verlauf der Datensicherungen (Zeit, Größe, Dauer, Erfolg)"
python3 - "$DATEN/sicherungen/historie.json" <<'PY' 2>/dev/null
import json, sys
try:
    h = json.load(open(sys.argv[1]))
except Exception as f:
    print("nicht lesbar:", type(f).__name__); sys.exit()
for e in (h if isinstance(h, list) else h.get("eintraege", []))[:20]:
    print(str(e.get("zeit", ""))[:19], f'{int(e.get("bytes") or 0)/1e6:9.1f} MB', f'{e.get("dauer_s", "?")} s', "ok" if e.get("erfolg") else "FEHLER " + str(e.get("fehler", ""))[:80], e.get("art", ""))
PY

kopf "Ein- und Ausgabe der Platte und Speicher (5 Sekunden)"
hat vmstat && vmstat -w 1 5
hat iostat && iostat -x 1 2 | tail -20

kopf "Zeitgesteuerte Arbeiten"
systemctl list-timers --all --no-pager 2>/dev/null | head -25
ls -1 /etc/cron.d 2>/dev/null | sed 's/^/cron.d: /'
crontab -l 2>/dev/null | grep -v '^#' | sed 's/^/root-crontab: /'

kopf "Webserver nginx"
systemctl is-active nginx 2>/dev/null
nginx -T 2>/dev/null | grep -E 'client_max_body_size|proxy_read_timeout|proxy_connect_timeout|proxy_send_timeout|worker_processes|worker_connections' | sort | uniq -c
for f in /var/log/nginx/error.log /var/log/nginx/error.log.1; do
  [ -r "$f" ] || continue
  echo "--- $f: Ereignisse je Tag (Zeitüberschreitung / nicht erreichbar / zu groß)"
  grep -E 'upstream timed out|connect\(\) failed|Connection refused|client intended to send too large|no live upstreams' "$f" | cut -c1-10 | sort | uniq -c | tail -20
done
for f in /var/log/nginx/access.log /var/log/nginx/access.log.1; do
  [ -r "$f" ] || continue
  echo "--- $f: Antworten 502/503/504 und 413 an die Bestellschnittstelle je Tag"
  grep -E '"POST /api/webshop-bestellung' "$f" | awk '{print substr($4,2,11), $9}' | grep -E ' (413|502|503|504)$' | sort | uniq -c | tail -20
done

kopf "SSH-Erreichbarkeit"
systemctl is-active ssh 2>/dev/null || systemctl is-active sshd 2>/dev/null
for u in ssh sshd; do
  n="$(journalctl -u $u --since "-${TAGE}d" --no-pager 2>/dev/null | grep -cE 'Failed password|Invalid user|authentication failure')"
  [ "$n" -gt 0 ] 2>/dev/null && echo "Fehlgeschlagene Anmeldeversuche ($u, $TAGE Tage): $n"
done
journalctl -u ssh -u sshd --since "-${TAGE}d" --no-pager -o short-iso 2>/dev/null | grep -iE 'error|timeout|MaxStartups|drop|beyond' | cut -c1-120 | tail -10

kopf "Updates (opa-update)"
ls -1t "$DATEN/update"/lauf_*.log 2>/dev/null | head -10 | while read -r f; do
  printf '%s  %s\n' "$(basename "$f")" "$(grep -hE 'ABBRUCH|RÜCKWEG|FERTIG|ALLE PRÜFUNGEN BESTANDEN' "$f" | tail -1 | cut -c1-120)"
done

kopf "Serverwächter des Programms (letzte Messungen, falls vorhanden)"
tail -5 "$DATEN/systemzustand.log" 2>/dev/null || echo "(noch nicht vorhanden – kommt mit diesem Update)"
if [ -r "$DATEN/systemzustand.log" ]; then
  echo "--- niedrigster freier Arbeitsspeicher je Tag (MB)"
  python3 - "$DATEN/systemzustand.log" <<'PY' 2>/dev/null
import json, sys
tage = {}
for z in open(sys.argv[1]):
    try:
        m = json.loads(z)
    except Exception:
        continue
    t = m.get("zeit", "")[:10]
    tage[t] = min(tage.get(t, 10**9), m.get("frei_mb", 10**9)), max(tage.get(t, (0, 0))[1] if t in tage else 0, m.get("programm_mb", 0))
for t, (frei, prog) in sorted(tage.items()):
    print(t, "min. frei:", frei, "MB   max. Programm:", prog, "MB")
PY
fi

kopf "AUSWERTUNG (automatisch, bitte mit den Abschnitten oben prüfen)"
boots="$(journalctl --list-boots --no-pager 2>/dev/null | awk -v d="$(date -d "-${TAGE} days" +%Y-%m-%d 2>/dev/null)" '$4>=d' | wc -l)"
oom="$(journalctl -k --since "-${TAGE}d" --no-pager 2>/dev/null | grep -ciE 'invoked oom-killer|Out of memory')"
neustarts="$(systemctl show -p NRestarts --value "$DIENST" 2>/dev/null)"
echo "Starts des Servers in $TAGE Tagen: ${boots:-unbekannt}"
echo "Speichermangel-Ereignisse (Kernel): ${oom:-0}"
echo "Automatische Neustarts des Programms seit dem letzten Serverstart: ${neustarts:-unbekannt}"
[ "$(swapon --show 2>/dev/null | wc -l)" -le 1 ] && echo "Kein Swap: Bei Speicherspitzen gibt es keinen Puffer – der Kernel beendet sofort Prozesse."
echo "Hinweis: 'ABRUPT' beendete Starts + OOM-Ereignisse kurz davor = Server durch Speichermangel blockiert."
echo "         OOM-Ereignisse OHNE Neustart des Servers = nur das Programm war betroffen."
}

if [ "$(id -u)" != 0 ]; then echo "Bitte als root ausführen (sudo), sonst fehlen Systemprotokolle."; fi
mkdir -p "$ZIEL" 2>/dev/null && chmod 700 "$ZIEL" 2>/dev/null
if [ -w "$ZIEL" ]; then
  ( umask 077; bericht 2>&1 | tee "$ZIEL/diagnose_$STEMPEL.txt" )
  echo
  echo "Bericht gespeichert: $ZIEL/diagnose_$STEMPEL.txt"
else
  bericht 2>&1
fi
