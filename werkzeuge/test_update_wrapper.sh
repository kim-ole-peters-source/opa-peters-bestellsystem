#!/bin/bash
# OPA PETERS Zentrale – Aktualisierung der ENTWICKLUNGSINSTANZ (AP13).
#
# Dieses Skript wird von testumgebung.sh einmalig nach /usr/local/sbin/opa-test-update KOPIERT und gehört dann root. Es wird nie aus dem
# GitHub-Arbeitsordner ausgeführt: Was aus GitHub kommt, läuft ausschließlich unter dem eigenen, eingeschränkten Benutzer der Testinstanz.
# Root erledigt hier nur das, was Root braucht: den Dienst neu starten und die Ergebnisdatei lesen/schreiben lassen.
#
# Auslöser:  (a) systemd-Pfadüberwachung, sobald die Verwaltungsseite „System“ eine Anforderung schreibt, oder
#            (b) der Betreiber von Hand:  sudo opa-test-update <40-stellige Commit-Kennung> | zurueck
# Es gibt keine Befehlseingabe von außen: nur eine Commit-Kennung aus genau 40 Hexziffern oder das Wort „zurueck“ wird akzeptiert.
set -u
umask 077
BENUTZER="opatest"
BASIS="/srv/opa-peters-test"
APP="$BASIS/app"
VENV="$BASIS/venv"
DATEN="$BASIS/daten"
UPD="$DATEN/update"
ANFORDERUNG="$UPD/anforderung"
STAND="$UPD/stand.json"
DIENST="opa-peters-test"
PORT="8099"
LOG="/var/log/opa-peters-test-update.log"
SPERRE="/run/opa-test-update.lock"

sc() { systemctl "$@" 9>&-; }          # die Sperre nicht an gestartete Dienste weitergeben
als() { runuser -u "$BENUTZER" -- env HOME="$BASIS/home" "$@"; }
log() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$LOG" >&2; }
[ "$(id -u)" = "0" ] || { echo "Nur als root (der Betreiber)."; exit 1; }
exec 9>"$SPERRE"; flock -n 9 || { log "Es läuft schon eine Aktualisierung."; exit 1; }

# ---- Auftrag lesen und streng prüfen (Quelle: Argument ODER Anforderungsdatei des Dienstbenutzers)
AKTION=""; SHA=""; VON="betreiber"
if [ $# -ge 1 ]; then
  case "$1" in
    zurueck) AKTION="zurueck" ;;
    *) if [[ "$1" =~ ^[0-9a-f]{40}$ ]]; then AKTION="aktualisieren"; SHA="$1"; fi ;;
  esac
elif [ -f "$ANFORDERUNG" ] && [ ! -L "$ANFORDERUNG" ]; then
  Z="$(head -c 2000 "$ANFORDERUNG")"
  if   grep -qx 'aktion=zurueck' <<<"$Z"; then AKTION="zurueck"
  elif grep -qx 'aktion=aktualisieren' <<<"$Z"; then
    SHA="$(grep -E '^sha=[0-9a-f]{40}$' <<<"$Z" | head -1 | cut -c5-)"
    [ -n "$SHA" ] && AKTION="aktualisieren"
  fi
  VON="$(grep -E '^von=[A-Za-z0-9@._-]{1,80}$' <<<"$Z" | head -1 | cut -c5-)"; VON="${VON:-unbekannt}"
  als rm -f -- "$ANFORDERUNG"                      # gelöscht wird als Dienstbenutzer (kein Root-Zugriff auf frei gelegte Verweise)
else
  exit 0
fi
[ -n "$AKTION" ] || { log "Ungültige Anforderung verworfen."; exit 1; }

ergebnis() {   # status meldung commit commit_vorher
  local json; json="$(python3 -I - "$1" "$2" "$3" "$4" "$AKTION" <<'PY'
import json, sys, time
s, m, c, v, a = sys.argv[1:6]
print(json.dumps({"status": s, "meldung": m[:280], "commit": c, "commit_vorher": v, "aktion": a, "zeit": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False))
PY
)"
  als mkdir -p "$UPD"
  printf '%s\n' "$json" | als tee "$STAND.neu" >/dev/null && als mv -f "$STAND.neu" "$STAND"
  log "Ergebnis: $1 – $2"
}
git_als() { als git -C "$APP" "$@"; }
VORHER="$(git_als rev-parse HEAD 2>/dev/null || true)"

dienst_pruefen() {   # Funktionstest: Dienst aktiv, Anmeldeseite und Startseite antworten, Testmodus eingeschaltet
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 2
    sc is-active --quiet "$DIENST" || continue
    if python3 -I - "$PORT" <<'PY'
import sys, urllib.request
p = sys.argv[1]
try:
    a = urllib.request.urlopen(f"http://127.0.0.1:{p}/admin/login", timeout=8)
    t = a.read(200000).decode("utf-8", "replace")
    sys.exit(0 if a.status == 200 and ("TEST" in t.upper()) else 3)
except Exception:
    sys.exit(2)
PY
    then return 0; fi
  done
  return 1
}

zurueck_auf() {   # Programmstand zurücksetzen (Daten bleiben unverändert; Änderungen der Datenbank sind nur hinzufügend)
  git_als checkout -q --detach "$1" && als "$VENV/bin/pip" install -q --only-binary=:all: -r "$APP/requirements.txt" >/dev/null 2>&1
  sc restart "$DIENST"
}

log "Auftrag: $AKTION ${SHA:-} (von $VON)"
if [ "$AKTION" = "zurueck" ]; then
  ZIEL="$(als cat "$UPD/vorheriger_stand" 2>/dev/null | head -c 40)"
  [[ "$ZIEL" =~ ^[0-9a-f]{40}$ ]] || { ergebnis fehlgeschlagen "Es ist kein vorheriger Stand gemerkt." "$VORHER" "$VORHER"; exit 1; }
  SHA="$ZIEL"
fi

# ---- 1  Sicherung der Testdaten (konsistente Kopie, als Dienstbenutzer)
log "1/5 Sicherung der Testdaten"
STEMPEL="$(date +%F_%H-%M-%S)"
als mkdir -p "$DATEN/sicherungen"
als "$VENV/bin/python" "$APP/werkzeuge/schnellsicherung.py" "$DATEN" "$DATEN/sicherungen" "$STEMPEL" >>"$LOG" 2>&1 \
  || { ergebnis fehlgeschlagen "Die Sicherung der Testdaten ist fehlgeschlagen – nichts verändert." "$VORHER" "$VORHER"; exit 1; }

# ---- 2  Stand holen (nur als Dienstbenutzer; Root führt nichts aus GitHub aus)
log "2/5 Stand holen"
git_als fetch -q origin || { ergebnis fehlgeschlagen "GitHub nicht erreichbar oder Zugang fehlt – nichts verändert." "$VORHER" "$VORHER"; exit 1; }
git_als cat-file -e "${SHA}^{commit}" 2>/dev/null || { ergebnis fehlgeschlagen "Diese Commit-Kennung gibt es im Repository nicht – nichts verändert." "$SHA" "$VORHER"; exit 1; }
if [ "$AKTION" = "aktualisieren" ]; then
  # nur Stände, die auf einem Zweig des Repositorys liegen (kein „verwaister“ Commit)
  [ -n "$(git_als branch -r --contains "$SHA" 2>/dev/null)" ] || { ergebnis fehlgeschlagen "Dieser Commit gehört zu keinem Zweig des Repositorys – abgelehnt." "$SHA" "$VORHER"; exit 1; }
fi
git_als diff --quiet || { ergebnis fehlgeschlagen "Im Arbeitsordner liegen lokale Änderungen – abgebrochen." "$SHA" "$VORHER"; exit 1; }
git_als checkout -q --detach "$SHA" || { ergebnis fehlgeschlagen "Umschalten fehlgeschlagen." "$SHA" "$VORHER"; exit 1; }

# ---- 3  Pakete (ohne Root; nur fertige Pakete, es läuft kein Installationsskript fremden Codes)
log "3/5 Pakete"
if ! als "$VENV/bin/pip" install -q --only-binary=:all: -r "$APP/requirements.txt" >>"$LOG" 2>&1; then
  zurueck_auf "$VORHER"; ergebnis fehlgeschlagen "Pakete konnten nicht installiert werden – alter Stand wiederhergestellt." "$SHA" "$VORHER"; exit 1
fi
for f in app.py; do
  als "$VENV/bin/python" -m py_compile "$APP/$f" || { zurueck_auf "$VORHER"; ergebnis fehlgeschlagen "Programmprüfung fehlgeschlagen – alter Stand wiederhergestellt." "$SHA" "$VORHER"; exit 1; }
done

# ---- 4  Neustart und Funktionstest
log "4/5 Neustart und Funktionstest"
sc restart "$DIENST"
if ! dienst_pruefen; then
  log "Funktionstest fehlgeschlagen – kehre zum alten Stand zurück"
  zurueck_auf "$VORHER"
  dienst_pruefen && R="alter Stand läuft wieder" || R="auch der alte Stand antwortet nicht – bitte prüfen"
  ergebnis fehlgeschlagen "Der neue Stand hat den Funktionstest nicht bestanden ($R)." "$SHA" "$VORHER"; exit 1
fi

# ---- 5  Ergebnis festhalten
log "5/5 Ergebnis"
[ -n "$VORHER" ] && [ "$VORHER" != "$SHA" ] && printf '%s\n' "$VORHER" | als tee "$UPD/vorheriger_stand" >/dev/null
ergebnis ok "Aktualisiert und Funktionstest bestanden." "$SHA" "$VORHER"
