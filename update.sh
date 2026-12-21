#!/usr/bin/env bash
# update.sh – kontrolliertes Einspielen eines FREIGEGEBENEN Programmstands (AP13, Abschlussauftrag).
#
#   opa-update                              DER EINE BEFEHL: holt die FREIGEGEBENE Version von GitHub (Markierung "freigabe"), holt das Skript dieser Version,
#                                           führt alle Prüfungen aus (Datenbankprüfung, verschlüsselte Sicherung, Wiederherstellungsprobe, Schlüsselpaket,
#                                           isolierte Startprobe) und schaltet erst nach Ihrer Eingabe von JA-EINSPIELEN um; bei Fehlern automatischer Rückweg.
#                                           Läuft in einer geschützten Sitzung: reißt die Verbindung ab, genügt danach erneut "opa-update".
#   opa-update pruefen                      alle Prüfungen, ändert am laufenden System NICHTS
#   opa-update zurueck                      schaltet das PROGRAMM auf den vorigen Stand zurück; die Daten bleiben unangetastet
#   opa-update status                       zeigt Stand, Dienst, letzte Berichte (ändert nichts)
#   ./update.sh installieren                kopiert dieses Skript nach /usr/local/sbin/opa-update (nur einmal nötig)
#   opa-update aktualisieren <Commit>       wie ohne Zusatz, aber mit einer bestimmten vollständigen, 40-stelligen Kennung statt der Freigabe-Markierung
#   opa-update diagnose                     rein lesende Ursachenanalyse bei Ausfällen (Speicher, Neustarts, Protokolle); Bericht unter $DATEN/diagnose
#   opa-update stabilitaet                  zeigt Vorschlag für Neustart-Regeln und Speichergrenze des Dienstes; richtet sie erst nach JA-STABIL ein
#
# Freigegeben ist, worauf die Markierung "freigabe" bei GitHub zeigt. Sie wird erst nach Ihrer ausdrücklichen Freigabe gesetzt. Kein "git pull", kein Branchname.
#
# Das Skript ändert nie die Datenbank von Hand. Der laufende Stand wird erst umgeschaltet, wenn
#   1. der neue Stand fertig, mit festen Paketversionen, aufgebaut und geprüft ist,
#   2. ein verschlüsseltes Datenpaket erzeugt UND seine Wiederherstellung erfolgreich geprobt wurde,
#   3. ein getrenntes, verschlüsseltes Schlüsselpaket erzeugt und gegengeprüft wurde,
#   4. die Strukturänderungen an einer TEMPORÄREN KOPIE der Daten ohne Netzzugang erfolgreich liefen (nichts verloren, Integrität ok).
set -uo pipefail
trap '' HUP        # ein abgerissener Verbindungsaufbau (SSH) darf ein laufendes Update nie mitten im Umschalten beenden

APP="${OP_APP:-/opt/opa-peters/app}"
DATEN="${OP_DATEN:-/var/lib/opa-peters}"
DIENST="${OP_DIENST:-opa-peters}"
SICHER="$DATEN/sicherungen"
UPD="$DATEN/update"
NEU="$APP.neu"
ALT="$APP.alt"
STEMPEL="$(date +%Y-%m-%d_%H-%M-%S)"
SKRIPTDIR="${OP_SKRIPTDIR:-/var/lib/opa-update-skripte}"      # nur für root: hier liegt das aus dem freigegebenen Commit geholte Skript
ERWARTET="${OP_DIENSTBENUTZER_ERWARTET-opa-peters-app}"       # der Dienst muss unter diesem Benutzer laufen (leer = nicht prüfen, nur für Testläufe)
# Die Bestätigungen JA-EINSPIELEN / Commit-Anfang kann nur ein Testlauf vorbelegen – im Echtbetrieb tippt sie immer der Betreiber selbst.
FREIGABE_TAG="${OP_FREIGABE_TAG:-freigabe}"                    # die Markierung bei GitHub, die den freigegebenen Stand bezeichnet
STANDARDQUELLE="${OP_STANDARDQUELLE:-https://github.com/kim-ole-peters-source/opa-peters-bestellsystem}"
QUELLE="${OP_QUELLE:-}"
if [ -z "${OP_TESTLAUF:-}" ]; then unset OP_JA OP_BESTAETIGT; fi
MERKER="$DATEN/.letzter_stand"
AKTUELL="$DATEN/.aktueller_stand"

rot()   { printf '\033[31m%s\033[0m\n' "$*"; }
gruen() { printf '\033[32m%s\033[0m\n' "$*"; }
schritt() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
abbruch() { rot "ABBRUCH: $*"; rot "Am laufenden System wurde nichts verändert."; exit 1; }

# ------------------------------------------------------------------ Hilfen
brauche_root() {
  if [ "$(id -u)" != 0 ] && [ -z "${OP_OHNE_ROOT:-}" ]; then
    echo "Bitte mit sudo ausführen:  sudo ./update.sh $*"; exit 1
  fi
}

# Befehl als Benutzer des Dienstes ausführen (kein root, wenn es einen eigenen Benutzer gibt)
als() {
  if [ -n "${BAUBENUTZER:-}" ] && [ "$(id -u)" = 0 ]; then
    runuser -u "$BAUBENUTZER" -- "$@"
  else
    "$@"
  fi
}
# Befehl als Besitzer des Repositorys (hat die Zugangsdaten zu GitHub)
alsgit() {
  if [ -n "${GITBENUTZER:-}" ] && [ "$(id -u)" = 0 ] && [ "$GITBENUTZER" != root ]; then
    runuser -u "$GITBENUTZER" -- "$@"
  else
    "$@"
  fi
}

logstart() {   # alles, was auf dem Bildschirm steht, wird zusätzlich in eine Protokolldatei geschrieben (nie Kennwörter: sie werden nicht ausgegeben)
  mkdir -p "$UPD"; chmod 700 "$UPD"
  LOG="$UPD/lauf_${CMD}_$STEMPEL.log"
  exec > >(tee -a "$LOG") 2>&1
  echo "Protokoll: $LOG"
}

maskiert() { sed 's#//[^@/]*@#//***@#' <<<"$1"; }   # Zugangsdaten in einer Adresse nie ausgeben

frage() {   # frage "Text" Variable – verwirft vorher versehentlich getippte Zeichen (z. B. Pfeiltasten) und entfernt Steuerzeichen aus der Antwort
  local x="" antwort=""
  if [ -t 0 ]; then
    while read -r -t 0.2 -n 1000 x 2>/dev/null; do :; done
  fi
  read -r -p "$1" antwort
  antwort="$(printf '%s' "$antwort" | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | tr -d '[:space:]')"
  printf -v "$2" '%s' "$antwort"
}

sitzung_starten() {   # läuft in einer geschützten tmux-Sitzung, die einen Verbindungsabbruch übersteht (beim nächsten Aufruf hängt man sich wieder ein)
  [ -z "${OP_IN_SITZUNG:-}${TMUX:-}${STY:-}${OP_OHNE_SITZUNG:-}" ] || return 0
  { [ -t 0 ] && [ -t 1 ]; } || [ -n "${OP_SITZUNG_ERZWINGEN:-}" ] || return 0
  command -v tmux >/dev/null || { rot "Hinweis: 'tmux' fehlt – das Update läuft ohne geschützte Sitzung. Reißt die Verbindung ab, vor dem Umschalten einfach neu starten."; return 0; }
  echo "Das Update läuft in einer geschützten Sitzung. Reißt Ihre Verbindung ab, geben Sie danach einfach wieder  opa-update  ein."
  local befehl; befehl="$(printf '%q ' env OP_IN_SITZUNG=1 bash "$0" "$@")"
  exec tmux new-session -A -s opa-update "$befehl; $(printf '%q ' bash "$0" abschluss)"
}

quelle_ermitteln() {   # woher kommt die freigegebene Version? Nie der Programmordner selbst; Adresse wird nie ausgegeben (kann Zugangsdaten enthalten)
  [ -z "${QUELLE:-}" ] || return 0
  local kandidaten=() k u gespeichert="$SKRIPTDIR/quelle.txt"
  [ -n "${OP_QUELLE:-}" ] && kandidaten+=("$OP_QUELLE")
  [ -s "$gespeichert" ] && kandidaten+=("$(head -1 "$gespeichert")")
  u="$(git -C "$APP" -c safe.directory='*' config --get remote.origin.url 2>/dev/null || true)"; [ -n "$u" ] && kandidaten+=("$u")
  if [ -d "$ALT" ]; then u="$(git -C "$ALT" -c safe.directory='*' config --get remote.origin.url 2>/dev/null || true)"; [ -n "$u" ] && kandidaten+=("$u"); fi
  kandidaten+=("$STANDARDQUELLE")
  for k in "${kandidaten[@]}"; do
    case "$k" in "$APP"|"$APP"/*|"$APP".*|"$ALT"|"$ALT"/*|"$NEU"|"$NEU"/*) continue;; esac
    if alsgit git -c safe.directory='*' ls-remote --exit-code "$k" HEAD >/dev/null 2>&1; then QUELLE="$k"; break; fi
  done
  [ -n "${QUELLE:-}" ] || abbruch "GitHub ist nicht erreichbar, oder die Adresse des Repositorys ist unbekannt. Bitte Internetverbindung des Servers prüfen."
  mkdir -p "$SKRIPTDIR"; chmod 700 "$SKRIPTDIR"
  ( umask 077; printf '%s\n' "$QUELLE" > "$gespeichert" )
  export OP_QUELLE="$QUELLE"
}

holen() {   # holt alle Zweige und Markierungen von GitHub in den Programmordner (nur die Git-Ablage, nie die Programmdateien)
  quelle_ermitteln
  alsgit git -C "$APP" -c safe.directory='*' fetch --quiet --prune --force "$QUELLE" '+refs/heads/*:refs/remotes/origin/*' '+refs/tags/*:refs/tags/*' \
    || abbruch "GitHub ist nicht erreichbar (Abholen der Version)."
}

commit_bestimmen() {   # ohne Angabe: der freigegebene Stand (Markierung bei GitHub)
  if [ -z "$COMMIT" ]; then
    COMMIT="$(alsgit git -C "$APP" -c safe.directory='*' rev-parse --verify --quiet "refs/tags/$FREIGABE_TAG^{commit}" || true)"
    [ -n "$COMMIT" ] || abbruch "Es ist noch keine Version zum Einspielen freigegeben (bei GitHub fehlt die Markierung '$FREIGABE_TAG'). Die Freigabe erteilen Sie im Gespräch mit Claude."
    echo "Freigegebene Version bei GitHub: ${COMMIT:0:12}"
  fi
  [[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || abbruch "Der Commit muss die vollständige 40-stellige Kennung sein (nicht gekürzt, kein Branchname)."
  alsgit git -C "$APP" -c safe.directory='*' cat-file -e "$COMMIT^{commit}" 2>/dev/null || abbruch "Dieser Commit existiert im Repository nicht."
}

selbst_aktualisieren() {   # nimmt IMMER das update.sh des freigegebenen Commits – so ist das Skript nie älter als der Stand, den es einspielt
  [ -z "${OP_SELBST:-}" ] || return 0
  umgebung_ermitteln
  [ -d "$APP/.git" ] || abbruch "$APP ist kein Git-Ordner."
  schritt "Vorab  Freigegebene Version von GitHub holen"
  holen
  commit_bestimmen
  local aktuell; aktuell="$(alsgit git -C "$APP" -c safe.directory='*' rev-parse HEAD)"
  if [ "$aktuell" = "$COMMIT" ]; then
    gruen "Ihr Server läuft bereits auf der freigegebenen Version (${COMMIT:0:12}). Es gibt nichts zu aktualisieren."
    exit 0
  fi
  mkdir -p "$SKRIPTDIR"; chmod 700 "$SKRIPTDIR"
  local ziel="$SKRIPTDIR/update_${COMMIT:0:12}_$STEMPEL.sh"
  git -C "$APP" -c safe.directory='*' show "$COMMIT:update.sh" > "$ziel" 2>/dev/null || abbruch "In diesem Stand liegt kein update.sh."
  [ -s "$ziel" ] && bash -n "$ziel" || abbruch "Das update.sh dieses Standes ist unbrauchbar."
  chmod 700 "$ziel"
  if cmp -s "$ziel" "$0"; then
    rm -f "$ziel"
  else
    echo "Es wird das Update-Skript der freigegebenen Version ${COMMIT:0:12} verwendet (Prüfsumme $(sha256sum "$ziel" | cut -c1-16))."
    OP_SELBST=1 exec bash "$ziel" einspielen "$COMMIT"
  fi
}

cmd_installieren() {
  local ziel="${OP_INSTALLZIEL:-/usr/local/sbin/opa-update}"
  mkdir -p "$(dirname "$ziel")"
  install -m 750 -o root -g root "$0" "$ziel" || abbruch "Installation nach $ziel misslungen."
  gruen "Installiert: $ziel"
  echo "Künftig genügt nach dem Anmelden am Server:  opa-update"
}

abschluss() {   # Ende der geschützten Sitzung: erst nach bewusster Eingabe schließen (zufällig vorher getippte Tasten werden verworfen), damit das Ergebnis lesbar bleibt
  echo
  while read -r -t 0.3 -n 1000 _ 2>/dev/null; do :; done
  read -r -p "Zum Schließen Enter drücken: " _
}

dienst_aktiv() { systemctl is-active --quiet "$DIENST"; }

umgebung_ermitteln() {
  DIENSTBENUTZER="$(systemctl show -p User --value "$DIENST" 2>/dev/null || true)"
  GITBENUTZER="$(stat -c %U "$APP/.git" 2>/dev/null || echo root)"
  if [ -n "$DIENSTBENUTZER" ] && [ "$DIENSTBENUTZER" != root ]; then
    BAUBENUTZER="$DIENSTBENUTZER"
  else
    BAUBENUTZER=""
  fi
  PORT_DIENST=8000
  local pid
  pid="$(systemctl show -p MainPID --value "$DIENST" 2>/dev/null || echo 0)"
  if [ "${pid:-0}" -gt 0 ] 2>/dev/null && [ -r "/proc/$pid/environ" ]; then
    PORT_DIENST="$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^PORT=//p' | head -1)"
    PORT_DIENST="${PORT_DIENST:-8000}"
  fi
}

wiederherstellen_umgebung() {   # Umgebung des LAUFENDEN Dienstes (Kennwörter u. a.) – nur in einer geschützten Temp-Datei, nie ausgegeben
  local pid
  pid="$(systemctl show -p MainPID --value "$DIENST" 2>/dev/null || echo 0)"
  [ "${pid:-0}" -gt 0 ] 2>/dev/null || abbruch "Der Dienst '$DIENST' läuft nicht – die Prüfungen brauchen den laufenden Betrieb."
  TMPD="$(mktemp -d /tmp/op-update.XXXXXX)"
  chmod 700 "$TMPD"
  [ -n "$BAUBENUTZER" ] && chown "$BAUBENUTZER" "$TMPD"
  ENVF="$TMPD/environ"
  cat "/proc/$pid/environ" > "$ENVF" 2>/dev/null || abbruch "Die Umgebung des Dienstes ist nicht lesbar (/proc/$pid/environ)."
  chmod 600 "$ENVF"
  [ -n "$BAUBENUTZER" ] && chown "$BAUBENUTZER" "$ENVF"
  trap 'rm -rf "$TMPD"' EXIT
}

http_code() { python3 - "$1" <<'PY'
import sys, urllib.request, urllib.error
try:
    print(urllib.request.urlopen(sys.argv[1], timeout=10).status)
except urllib.error.HTTPError as f:
    print(f.code)
except Exception:
    print(0)
PY
}

warte_auf_dienst() {   # bis zu 150 Sekunden
  local i
  for i in $(seq 1 75); do
    [ "$(http_code "http://127.0.0.1:$PORT_DIENST/admin/login")" = 200 ] && return 0
    sleep 2
  done
  return 1
}

# ------------------------------------------------------------------ status
cmd_status() {
  echo "Programm:   $APP"
  echo "  Stand:    $(git -C "$APP" rev-parse HEAD 2>/dev/null || echo unbekannt)"
  echo "  Vorher:   $( [ -d "$ALT" ] && git -C "$ALT" rev-parse HEAD 2>/dev/null || echo 'kein vorheriger Stand abgelegt')"
  echo "Dienst:     $DIENST ($(systemctl is-active "$DIENST" 2>/dev/null || true))"
  echo "Daten:      $DATEN"
  ls -1t "$UPD"/pruefbericht_* 2>/dev/null | head -3 | sed 's/^/Bericht:    /'
  [ -f "$DATEN/rueckroll_gesperrt.json" ] && echo "ACHTUNG: Konten mit Standortzuordnung sind wegen eines Rückschritts gesperrt (werden beim nächsten Einspielen freigegeben)."
  return 0
}

# ------------------------------------------------------------------ Vorbereitung (gemeinsam für pruefen und einspielen)
vorpruefung() {
  schritt "1/7  Voraussetzungen"
  [ -d "$APP/.git" ] || abbruch "$APP ist kein Git-Ordner."
  [ -d "$DATEN" ] || abbruch "Datenordner $DATEN fehlt."
  for b in git python3 systemctl tar; do command -v "$b" >/dev/null || abbruch "Programm '$b' fehlt."; done
  dienst_aktiv || abbruch "Der Dienst '$DIENST' läuft nicht."
  umgebung_ermitteln
  local ausf
  ausf="$(systemctl show -p ExecStart --value "$DIENST" 2>/dev/null || true)"
  case "$ausf" in *"$APP"*) ;; *) abbruch "Der Dienst startet nicht aus $APP (ExecStart: ${ausf:0:160}). Bitte erst klären.";; esac
  if [ -z "$BAUBENUTZER" ]; then
    rot "Hinweis: Der Dienst läuft als root. Aufbau und Prüfungen laufen deshalb ebenfalls als root (nur fertige Pakete, keine Installationsprogramme)."
  else
    echo "Aufbau und Prüfungen laufen als Benutzer '$BAUBENUTZER' (nicht als root)."
  fi
  local frei_kb
  frei_kb="$(df -Pk "$DATEN" | awk 'NR==2{print $4}')"
  [ "$frei_kb" -gt 2000000 ] || abbruch "Zu wenig freier Platz auf dem Datenträger (< 2 GB)."
  frei_kb="$(df -Pk "$(dirname "$APP")" | awk 'NR==2{print $4}')"
  [ "$frei_kb" -gt 1000000 ] || abbruch "Zu wenig freier Platz für den neuen Stand (< 1 GB)."
  # Arbeitsspeicher: Sicherung, Wiederherstellungsprobe und Startprobe laufen NEBEN dem Betrieb. Bei zu wenig freiem Speicher
  # lieber abbrechen, als den Server in den Speichermangel zu treiben (18.12.2026: Abbrüche durch Speichermangel).
  local verf swapfrei
  verf="$(awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 0)"
  swapfrei="$(awk '/^SwapFree:/{print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 0)"
  echo "Arbeitsspeicher frei verfügbar: ${verf} MB, Auslagerung frei: ${swapfrei} MB"
  [ "${verf:-0}" -ge "${OP_UPDATE_RAM_MIN_MB:-350}" ] || abbruch "Zu wenig freier Arbeitsspeicher (${verf} MB). Bitte später erneut versuchen oder erst 'opa-update diagnose' ausführen."
  if [ -n "$(alsgit git -C "$APP" -c safe.directory='*' status --porcelain --untracked-files=no)" ]; then
    abbruch "Im Programmordner gibt es von Hand geänderte Dateien. Bitte zuerst klären:  git -C $APP status"
  fi
  ok_zeile "Dienst läuft, Platz ist ausreichend, Programmordner ist unverändert"
  einrichtung_pruefen
  wiederherstellen_umgebung
  mkdir -p "$UPD/schluessel"; chmod 700 "$UPD"
  [ -n "$BAUBENUTZER" ] && chown -R "$BAUBENUTZER" "$UPD"

  schritt "2/7  Freigegebenen Stand prüfen"
  holen
  commit_bestimmen
  local zweige
  zweige="$(alsgit git -C "$APP" -c safe.directory='*' branch -r --contains "$COMMIT" 2>/dev/null | tr -d ' ' | tr '\n' ' ')"
  [ -n "$zweige" ] || abbruch "Dieser Commit liegt auf keinem Zweig bei GitHub (nicht veröffentlicht)."
  AKTUELLER="$(alsgit git -C "$APP" -c safe.directory='*' rev-parse HEAD)"
  echo "Neuer Stand : $(alsgit git -C "$APP" -c safe.directory='*' log -1 --format='%h  %ad  %s' --date=short "$COMMIT")"
  echo "Jetziger    : ${AKTUELLER:0:12}"
  if [ "$AKTUELLER" = "$COMMIT" ]; then abbruch "Dieser Stand ist bereits eingespielt."; fi
  if alsgit git -C "$APP" -c safe.directory='*' merge-base --is-ancestor "$AKTUELLER" "$COMMIT" 2>/dev/null; then
    echo "Das ist neu gegenüber dem jetzigen Stand ($(alsgit git -C "$APP" -c safe.directory='*' rev-list --count "$AKTUELLER..$COMMIT") Änderungen, zuletzt):"
    alsgit git -C "$APP" -c safe.directory='*' log --format='   - %s' -n 8 "$AKTUELLER..$COMMIT"
  else
    rot "Hinweis: Der neue Stand baut NICHT auf dem jetzigen auf (Rückschritt oder anderer Zweig)."
  fi
  ok_zeile "Die Version ist vollständig, liegt bei GitHub und wurde geprüft"
}

ok_zeile() { gruen "OK     $*"; }

einrichtung_pruefen() {   # liest die bestehende systemd-Einrichtung nur; verändert nie eine Unit-Datei
  schritt "Einrichtung des Dienstes (systemd, Benutzer, Verzeichnisse)"
  if [ -n "$ERWARTET" ] && [ "${DIENSTBENUTZER:-}" != "$ERWARTET" ]; then
    abbruch "Der Dienst '$DIENST' läuft als '${DIENSTBENUTZER:-root}', erwartet wird '$ERWARTET'. Bitte erst klären (Unit-Datei wird von diesem Skript nie geändert)."
  fi
  if [ -n "$BAUBENUTZER" ]; then
    id "$BAUBENUTZER" >/dev/null 2>&1 || abbruch "Der Dienstbenutzer '$BAUBENUTZER' existiert nicht."
    als test -w "$DATEN" || abbruch "Der Dienstbenutzer '$BAUBENUTZER' darf den Datenordner $DATEN nicht beschreiben."
    mkdir -p "$SICHER"; als test -w "$SICHER" || abbruch "Der Dienstbenutzer '$BAUBENUTZER' darf den Sicherungsordner $SICHER nicht beschreiben."
    ok_zeile "Dienstbenutzer '$BAUBENUTZER' existiert und darf Daten und Sicherungen schreiben"
  fi
  local wd
  wd="$(systemctl show -p WorkingDirectory --value "$DIENST" 2>/dev/null || true)"
  case "$wd" in ""|"$APP"|"$APP"/*|"[not set]") ;; *) abbruch "Das Arbeitsverzeichnis des Dienstes ($wd) liegt nicht im Programmordner $APP.";; esac
  local dd
  dd="$(tr '\0' '\n' < "/proc/$(systemctl show -p MainPID --value "$DIENST")/environ" 2>/dev/null | sed -n 's/^DATA_DIR=//p' | head -1)"
  if [ -n "$dd" ] && [ "$(readlink -f "$dd")" != "$(readlink -f "$DATEN")" ]; then
    abbruch "Der Dienst benutzt DATA_DIR=$dd, das Skript aber $DATEN (OP_DATEN)."
  fi
  [ -n "$dd" ] || rot "Hinweis: Dem Dienst ist kein DATA_DIR gesetzt – Daten würden im Programmordner liegen."
  # Fingerabdruck der Unit-Dateien: nach dem Einspielen muss er derselbe sein
  UNITSUMME="$( { systemctl show -p FragmentPath -p DropInPaths --value "$DIENST" 2>/dev/null | tr ' ' '\n' | grep '^/' | sort | xargs -r sha256sum; } 2>/dev/null | sha256sum | cut -c1-16)"
  echo "systemd-Einrichtung (Prüfsumme der Unit-Dateien): $UNITSUMME – sie wird nicht verändert."
  ok_zeile "Einrichtung stimmt (Dienst, Benutzer, Arbeitsverzeichnis, Datenordner)"
}

aufbau() {
  schritt "3/7  Neuen Stand aufbauen (feste Paketversionen)"
  if [ -e "$NEU" ]; then
    echo "Ein unfertiger Aufbau einer früheren Prüfung liegt in $NEU – er wird ersetzt (er war nie in Betrieb)."
    rm -rf "$NEU"
  fi
  mkdir -p "$NEU"
  [ -n "$BAUBENUTZER" ] && chown "$BAUBENUTZER" "$NEU"
  # Der Programmordner gehört (geschützt) einem anderen Benutzer: die Ausnahme muss auch für die von git gestarteten Unterprogramme gelten
  printf '[safe]\n\tdirectory = *\n' > "$TMPD/gitconfig"; chmod 644 "$TMPD/gitconfig"
  # Das Klonen macht root: der Ordner .git des Programms ist geschützt und für den Dienstbenutzer nicht lesbar. Danach gehört der neue Ordner dem Bau-Benutzer.
  env GIT_CONFIG_GLOBAL="$TMPD/gitconfig" git clone --quiet --no-checkout "$APP" "$NEU" || abbruch "Neuer Stand konnte nicht angelegt werden."
  env GIT_CONFIG_GLOBAL="$TMPD/gitconfig" git -C "$NEU" checkout --quiet --detach "$COMMIT" || abbruch "Der Commit konnte nicht ausgecheckt werden."
  git -C "$NEU" -c safe.directory='*' remote set-url origin "$QUELLE" || abbruch "Die GitHub-Adresse (origin) konnte im neuen Stand nicht gesetzt werden."   # nie der Programmordner selbst
  [ -z "$BAUBENUTZER" ] || chown -R "$BAUBENUTZER" "$NEU"
  [ "$(git -C "$NEU" -c safe.directory='*' rev-parse HEAD)" = "$COMMIT" ] || abbruch "Der aufgebaute Stand entspricht nicht dem Commit."
  # Dateien, die nicht in Git liegen (z. B. lokale Einstellungen), übernehmen – außer Umgebung und Zwischenspeicher
  local mitgenommen=0 f
  while IFS= read -r f; do
    case "$f" in .venv/*|*/__pycache__/*|__pycache__/*|*.pyc) continue;; esac
    [ -e "$APP/$f" ] || continue
    mkdir -p "$NEU/$(dirname "$f")"; cp -a "$APP/$f" "$NEU/$f"; mitgenommen=$((mitgenommen+1))
  done < <(git -C "$APP" -c safe.directory='*' ls-files --others --exclude-standard 2>/dev/null)
  [ "$mitgenommen" -eq 0 ] || echo "Nicht in Git liegende Dateien übernommen: $mitgenommen"
  [ -f "$NEU/requirements.lock" ] || abbruch "requirements.lock fehlt in diesem Stand (feste Paketversionen sind Pflicht)."
  local basis
  basis="$(readlink -f "$APP/.venv/bin/python" 2>/dev/null || true)"
  [ -x "$basis" ] || basis="$(command -v python3)"
  als "$basis" -m venv "$NEU/.venv" || abbruch "Python-Umgebung konnte nicht angelegt werden."
  als "$NEU/.venv/bin/python" -m pip install --quiet --disable-pip-version-check --no-input --only-binary=:all: -r "$NEU/requirements.lock" \
    || abbruch "Die festen Paketversionen ließen sich nicht installieren (Python-Version des Servers: $("$basis" --version 2>&1))."
  als "$NEU/.venv/bin/python" -m pip check >/dev/null || abbruch "pip check meldet Unstimmigkeiten bei den Paketen."
  als "$NEU/.venv/bin/python" -I - <<'PY' || abbruch "Ein nötiges Paket lässt sich nicht laden."
import PIL, reportlab, openpyxl, pywebpush, pypdf, cryptography, xlrd, pypdfium2  # noqa
PY
  (cd "$NEU" && als "$NEU/.venv/bin/python" -m py_compile ./*.py werkzeuge/*.py) || abbruch "Programmdateien sind nicht fehlerfrei übersetzbar."
  # Der neue Programmordner bekommt EIGENTÜMER und RECHTE des jetzigen (geschützt: der Dienstbenutzer darf dort nichts ändern, wenn er es auch bisher nicht durfte).
  chown -R "$(stat -c %u:%g "$APP")" "$NEU"
  chmod -R go-w "$NEU"
  [ ! -d "$APP/.git" ] || chmod "$(stat -c %a "$APP/.git")" "$NEU/.git"   # der Schutz von .git (z. B. nicht lesbar für den Dienstbenutzer) bleibt wie bisher
  if [ -n "$BAUBENUTZER" ] && [ "$(stat -c %U "$NEU")" != "$BAUBENUTZER" ]; then
    if als test -w "$NEU" || als test -w "$NEU/app.py"; then abbruch "Der Dienstbenutzer dürfte im neuen Programmordner schreiben, obwohl er das bisher nicht darf."; fi
    ok_zeile "Programmordner ist geschützt (Besitzer $(stat -c %U "$NEU"), Dienstbenutzer '$BAUBENUTZER' kann dort nichts verändern) – die Proben laufen genau so"
  fi
  ok_zeile "Neuer Stand liegt in $NEU, Pakete exakt wie in requirements.lock, alle Dateien übersetzbar (läuft noch NICHT)"
  PY_NEU="$NEU/.venv/bin/python"
  HELFER=(als "$PY_NEU" "$NEU/werkzeuge/update_helfer.py" --env "$ENVF")
}

schluessel_helfer() {
  local befehl="$1"; shift
  # Nur die fest benannten, von systemd verwendeten Serverdateien als
  # root lesen. Ausschließlich eine anonyme Pipe an den Dienstbenutzer,
  # keine Ausgaben, keine temporären Klartextdateien, kein chmod/chown.
  python3 -I - <<'PYKEY' | "${HELFER[@]}" "$befehl" --geschuetzt-pipe "$@"
import base64, json, os, stat, sys
quellen = {}
for name in ("mail.env", "push_private.pem", "push_public.pem"):
    pfad = "/etc/opa-peters/" + name
    try:
        fd = os.open(pfad, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        continue
    except OSError:
        sys.exit("Geschützte Serverkonfiguration nicht lesbar: " + name)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > 1024 * 1024:
            sys.exit("Unerwartete Serverkonfigurationsdatei: " + name)
        daten = f.read(1024 * 1024 + 1)
        if len(daten) > 1024 * 1024:
            sys.exit("Serverkonfigurationsdatei zu groß: " + name)
        quellen[pfad] = base64.b64encode(daten).decode("ascii")
json.dump(quellen, sys.stdout)
PYKEY
}

sicherungen() {
  schritt "4/7  Zählstand, verschlüsselte Datensicherung und Wiederherstellungsprobe"
  echo "(Ihre Daten werden gesichert und die Sicherung wird testweise wiederhergestellt – das dauert einige Minuten.)"
  "${HELFER[@]}" dbpruefen "$DATEN" || abbruch "Die Datenbankprüfung der LAUFENDEN Daten meldet Fehler. Es wird nichts eingespielt."
  "${HELFER[@]}" zaehlen "$DATEN" "$TMPD/zaehlen_vorher.json" || abbruch "Zählstand misslungen."
  "${HELFER[@]}" sichern "$TMPD/sicherung.json" || abbruch "Datensicherung oder Wiederherstellungsprobe misslungen."
  PAKET="$("$PY_NEU" -c 'import json,sys;print(json.load(open(sys.argv[1]))["pfad"])' "$TMPD/sicherung.json")"

  schritt "5/7  Schlüsselpaket (getrennt von den Daten, mit eigenem Kennwort)"
  local stand stand_datei="$UPD/schluessel/stand.sha256" vorhandenes
  stand="$(schluessel_helfer schluesselstand)" || abbruch "Schlüsselbestand konnte nicht sicher geprüft werden."
  if [ -n "$stand" ] && ! [[ "$stand" =~ ^[0-9a-f]{64}$ ]]; then abbruch "Ungültiger Schlüssel-Fingerabdruck."; fi
  vorhandenes="$(ls -1t "$UPD"/schluessel/*.verschluesselt 2>/dev/null | head -1 || true)"
  SCHLUESSELPAKET="$UPD/schluessel/opa-peters-schluessel_$STEMPEL.tar.gz.verschluesselt"
  if [ -z "$stand" ]; then
    ok_zeile "Es gibt noch keine Schlüsseldateien zu sichern – ein Schlüsselpaket ist nicht nötig"
  elif [ -n "$vorhandenes" ] && [ -f "$stand_datei" ] && [ "$(cat "$stand_datei")" = "$stand" ]; then
    SCHLUESSELPAKET="$vorhandenes"
    ok_zeile "Die Schlüssel sind unverändert seit dem letzten Schlüsselpaket ($(basename "$vorhandenes")). Ein neues Kennwort ist nicht nötig."
  else
    local kw="${OP_SCHLUESSEL_KENNWORT:-}" kw2 versuch=0
    while :; do
      if [ -z "${OP_SCHLUESSEL_KENNWORT:-}" ]; then
        echo "Bitte ein EIGENES, langes Kennwort für das Schlüsselpaket wählen (mindestens 20 Zeichen, mehrere Wörter) und im Passwortmanager ablegen."
        if [ -t 0 ]; then while read -r -t 0.2 -n 1000 kw 2>/dev/null; do :; done; fi
        read -r -s -p "Kennwort: " kw; echo; read -r -s -p "Wiederholen: " kw2; echo
        echo "   (eingegeben: ${#kw} und ${#kw2} Zeichen)"
        if [ "$kw" != "$kw2" ]; then rot "Die beiden Eingaben sind nicht gleich."; kw=""; fi
      fi
      if [ -n "$kw" ] && SCHLUESSEL_KENNWORT="$kw" schluessel_helfer schluessel "$SCHLUESSELPAKET"; then break; fi
      versuch=$((versuch+1))
      [ -z "${OP_SCHLUESSEL_KENNWORT:-}" ] && [ "$versuch" -lt 3 ] || abbruch "Schlüsselpaket misslungen."
      rot "Bitte noch einmal ($versuch von 3 Versuchen)."
    done
    unset kw kw2
    ( umask 077; printf '%s\n' "$stand" > "$stand_datei" )
    [ -n "$BAUBENUTZER" ] && chown "$BAUBENUTZER" "$stand_datei"
  fi
}

migrationsprobe() {
  schritt "6/7  Strukturänderungen an einer temporären KOPIE der Daten ausprobieren"
  echo "(Der neue Stand startet probeweise auf einer Kopie Ihrer Daten. Ihre echten Daten bleiben unberührt.)"
  local isol=""
  if command -v unshare >/dev/null && command -v ip >/dev/null && [ "$(id -u)" = 0 ]; then
    isol="ja"
    echo "Die Probe läuft ohne Netzzugang (eigener Netzwerkbereich): sie kann keine Mails senden und keine Portale erreichen."
    local u="${BAUBENUTZER:-root}"
    unshare -n sh -c 'ip link set lo up 2>/dev/null; exec runuser -u "$1" -- "$2" "$3" --env "$4" migrationsprobe "$5" "$6"' sh \
      "$u" "$PY_NEU" "$NEU/werkzeuge/update_helfer.py" "$ENVF" "$PAKET" "$TMPD/zaehlen_vorher.json"
  else
    rot "Hinweis: Netzabschottung nicht möglich – die Probe läuft im Testbetrieb (TEST_MODUS: keine Mails, kein Push, keine Portale)."
    "${HELFER[@]}" migrationsprobe "$PAKET" "$TMPD/zaehlen_vorher.json"
  fi
  [ $? -eq 0 ] || abbruch "Die Migrationsprobe ist NICHT bestanden. Der neue Stand wird nicht eingespielt."
}

bericht() {
  mkdir -p "$UPD"
  BERICHT="$UPD/pruefbericht_$STEMPEL.txt"
  {
    echo "Prüfbericht vom $STEMPEL"
    echo "Neuer Stand: $COMMIT"
    echo "systemd-Prüfsumme (Unit-Dateien): ${UNITSUMME:-unbekannt}"
    echo "Datenpaket:  $(basename "$PAKET")"
    echo "Schlüsselpaket: $(basename "$SCHLUESSELPAKET")"
    echo "Ergebnis: alle Prüfungen bestanden (Aufbau, Datensicherung, Wiederherstellungsprobe, Schlüsselpaket, Migrationsprobe)"
  } > "$BERICHT"
  [ -n "$BAUBENUTZER" ] && chown "$BAUBENUTZER" "$BERICHT"
}

# ------------------------------------------------------------------ pruefen
cmd_pruefen() {
  MODUS=pruefen
  vorpruefung; aufbau; sicherungen; migrationsprobe; bericht
  schritt "7/7  Ergebnis"
  gruen "ALLE PRÜFUNGEN BESTANDEN – am laufenden System wurde nichts verändert."
  echo "Prüfbericht:      $BERICHT"
  echo "Schlüsselpaket:   $SCHLUESSELPAKET   (bitte auf den eigenen Rechner kopieren, siehe Einspielplan)"
  echo "Eingespielt wird erst mit:  opa-update   (nach Ihrer Freigabe)"
}

# ------------------------------------------------------------------ Umschalten
schalten_zurueck() {   # $1 = Grund. Programm auf $ALT zurück, Daten unberührt.
  rot "RÜCKWEG: $1"
  systemctl stop "$DIENST" 2>/dev/null || true
  if [ -f "$APP/werkzeuge/rueckroll_schutz.py" ]; then
    als "${PY_RUECK:-python3}" "$APP/werkzeuge/rueckroll_schutz.py" sperren --daten "$DATEN" || rot "WARNUNG: Rückroll-Schutz konnte nicht gesetzt werden – Konten mit Standortzuordnung bitte prüfen."
  fi
  mv "$APP" "$APP.fehlgeschlagen-$STEMPEL" && mv "$ALT" "$APP" || { rot "Umschalten nicht möglich – bitte melden. Der Stand liegt in $APP.fehlgeschlagen-$STEMPEL und $ALT."; return 1; }
  systemctl start "$DIENST"
  if warte_auf_dienst; then gruen "Der vorherige Stand läuft wieder. Die Daten wurden NICHT verändert (nichts zurückgespielt)."
  else rot "Der vorherige Stand antwortet nicht – bitte sofort melden (Datenpaket: $PAKET)."; return 1; fi
}

cmd_einspielen() {
  MODUS=einspielen
  START_ZEIT=$(date +%s)
  echo
  echo "UPDATE IN 7 SCHRITTEN (etwa 8 bis 12 Minuten). Ihr Betrieb läuft bis Schritt 7 ganz normal weiter."
  echo "Es wird nichts umgeschaltet, bevor alles geprüft ist und Sie es ausdrücklich bestätigen."
  vorpruefung; aufbau; sicherungen; migrationsprobe; bericht
  schritt "7/7  Umschalten"
  gruen "Alle Prüfungen bestanden."
  # Einmalige, ausdrücklich bestätigte Bereinigung nur beim Übergang vom
  # tatsächlich geprüften Produktivstand. Nicht Teil einer Strukturmigration.
  local altmail_bereinigung=""
  if [ "$AKTUELLER" = "f24b44538f4d77ff84638283c029d5eeeef41c91" ] && [ -f "$NEU/werkzeuge/altmails_bereinigen.py" ]; then
    schritt "Vorschau: alte unzugeordnete Auftragsmails (OPA PETERS Eis)"
    als "$PY_NEU" "$NEU/werkzeuge/altmails_bereinigen.py" --datenbank "$DATEN/bestellsystem.db" || abbruch "Vorschau der Altmail-Bereinigung fehlgeschlagen."
    echo "Mit JA-EINSPIELEN bestätigen Sie auch: ausschließlich diese alten, unzugeordneten Eingangs-Auftragsmails vor 01.12.2026 nach erfolgreicher Funktionsprüfung bereinigen."
    echo "Kundenaufträge, zugeordnete Nachrichten, neue Nachrichten, Buchhaltung und STRATO-Originale bleiben erhalten."
    altmail_bereinigung=ja
  fi
  local ja="${OP_JA:-}"
  if [ -z "$ja" ]; then
    echo "Version, die jetzt eingespielt wird: ${COMMIT:0:12}  ($(alsgit git -C "$APP" -c safe.directory='*' log -1 --format='%ad  %s' --date=short "$COMMIT"))"
    frage "Jetzt wird der Dienst für ca. 1–2 Minuten angehalten und der neue Stand eingespielt. Zum Fortfahren JA-EINSPIELEN eintippen: " ja
  fi
  [ "$ja" = "JA-EINSPIELEN" ] || abbruch "Nicht bestätigt."
  local start
  start="$(date '+%Y-%m-%d %H:%M:%S')"
  echo "Dienst wird angehalten …"
  systemctl stop "$DIENST" || abbruch "Der Dienst ließ sich nicht anhalten."
  sleep 2
  dienst_aktiv && { systemctl start "$DIENST"; abbruch "Der Dienst läuft noch – Umschalten abgebrochen, Dienst wieder gestartet."; }
  # letzte, vollständig konsistente Kopie bei stehendem Dienst + endgültiger Zählstand
  als "$PY_NEU" "$NEU/werkzeuge/schnellsicherung.py" "$DATEN" "$SICHER/vor-update" "$STEMPEL" || { systemctl start "$DIENST"; abbruch "Letzte Kopie misslungen – Dienst wieder gestartet."; }
  chmod -R go-rwx "$SICHER/vor-update" 2>/dev/null || true
  "${HELFER[@]}" zaehlen "$DATEN" "$TMPD/zaehlen_final.json" || { systemctl start "$DIENST"; abbruch "Zählstand misslungen – Dienst wieder gestartet."; }
  AKT_ALT="$AKTUELLER"
  if [ -e "$ALT" ]; then mv "$ALT" "$ALT-bis-$STEMPEL"; echo "Der frühere Rückweg-Stand wurde nach $ALT-bis-$STEMPEL verschoben (nichts gelöscht)."; fi
  PY_RUECK="$PY_NEU"
  mv "$APP" "$ALT" || { systemctl start "$DIENST"; abbruch "Umschalten (1) nicht möglich – Dienst wieder gestartet."; }
  mv "$NEU" "$APP" || { mv "$ALT" "$APP"; systemctl start "$DIENST"; abbruch "Umschalten (2) nicht möglich – alter Stand wiederhergestellt, Dienst gestartet."; }
  echo "$AKT_ALT" > "$MERKER"; echo "$COMMIT" > "$AKTUELL"
  PY_NEU="$APP/.venv/bin/python"
  systemctl start "$DIENST"
  echo "Warte auf den Dienst …"
  if ! warte_auf_dienst; then PY_RUECK="$PY_NEU"; schalten_zurueck "Der neue Stand antwortet nicht." ; exit 1; fi
  schritt "Funktionsprüfung des laufenden Dienstes"
  if ! als "$PY_NEU" "$APP/werkzeuge/update_helfer.py" --env "$ENVF" nachpruefung "$TMPD/zaehlen_final.json" "$PORT_DIENST"; then
    schalten_zurueck "Funktionsprüfung nach dem Einspielen nicht bestanden."; exit 1
  fi
  if journalctl -u "$DIENST" --since "$start" --no-pager 2>/dev/null | grep -q "Traceback"; then
    schalten_zurueck "Im Protokoll des Dienstes stehen Programmfehler (Traceback) seit dem Start."; exit 1
  fi
  [ -f "$DATEN/rueckroll_gesperrt.json" ] && als "$PY_NEU" "$APP/werkzeuge/rueckroll_schutz.py" freigeben --daten "$DATEN"
  local summe2
  summe2="$( { systemctl show -p FragmentPath -p DropInPaths --value "$DIENST" 2>/dev/null | tr ' ' '\n' | grep '^/' | sort | xargs -r sha256sum; } 2>/dev/null | sha256sum | cut -c1-16)"
  [ "$summe2" = "${UNITSUMME:-}" ] && ok_zeile "Die systemd-Einrichtung ist unverändert" || rot "Hinweis: Die Unit-Dateien haben sich während des Laufs geändert – bitte prüfen."
  local altmail_fehler=0
  if [ "$altmail_bereinigung" = ja ]; then
    schritt "Alte unzugeordnete Auftragsmails bereinigen"
    # Erst NACH dem regulären Start, allen Prüfungen und dem Zählvergleich.
    # Eine separate Online-Sicherung und eine kurze atomare Transaktion.
    if als "$PY_NEU" "$APP/werkzeuge/altmails_bereinigen.py" --datenbank "$DATEN/bestellsystem.db" --anwenden --sicherung "$SICHER/vor-update/altmails_$STEMPEL.db"; then
      ok_zeile "Altmail-Bereinigung abgeschlossen"
      echo "Altmail-Bereinigung abgeschlossen." >> "$BERICHT"
    else
      rot "HINWEIS: Der neue Stand läuft; die physische Altmail-Bereinigung ist fehlgeschlagen. Keine erneute Installation nötig. Bitte melden."
      echo "Altmail-Bereinigung: fehlgeschlagen (neuer Stand läuft)." >> "$BERICHT"
      altmail_fehler=1
    fi
  fi
  echo
  gruen "FERTIG. Neuer Stand läuft: ${COMMIT:0:12}   (Dauer: $(( ($(date +%s) - ${START_ZEIT:-$(date +%s)}) / 60 )) Minuten)"
  echo "Eigene Prüfung: Anmelden unter der Adresse des Systems, Bestellübersicht und Kundenaufträge öffnen, einen Standort-Tablet anmelden."
  echo "Zurücknehmen (nur das Programm, Daten bleiben):  opa-update zurueck"
  echo "Kopien: Datenpaket $(basename "$PAKET"), Schlüsselpaket $(basename "$SCHLUESSELPAKET"), Kopie bei stehendem Dienst $SICHER/vor-update"
  # Der Befehl opa-update erneuert sich selbst auf das Skript der eingespielten Version (nur wenn er schon installiert ist)
  local inst="${OP_INSTALLZIEL:-/usr/local/sbin/opa-update}"
  if [ -e "$inst" ] && ! cmp -s "$0" "$inst"; then
    install -m 750 -o root -g root "$0" "$inst" && echo "Der Befehl opa-update wurde auf die Version dieses Updates erneuert."
  fi
  return "$altmail_fehler"
}

# ------------------------------------------------------------------ zurueck
cmd_zurueck() {
  MODUS=zurueck
  [ -d "$ALT/.git" ] || abbruch "Es ist kein vorheriger Stand abgelegt ($ALT)."
  dienst_aktiv || echo "Hinweis: Der Dienst läuft zurzeit nicht."
  umgebung_ermitteln
  local ja="${OP_JA:-}"
  echo "Das PROGRAMM wird auf den vorherigen Stand zurückgeschaltet ($(git -C "$ALT" -c safe.directory='*' rev-parse --short HEAD))."
  echo "Alle Daten bleiben, wie sie sind – auch alles, was seit dem Einspielen neu eingegeben wurde."
  echo "Konten mit Standortzuordnung werden bis zum nächsten Einspielen gesperrt, damit der ältere Stand sie nicht uneingeschränkt arbeiten lässt."
  if [ -z "$ja" ]; then frage "Zum Fortfahren JA-ZURUECK eintippen: " ja; fi
  [ "$ja" = "JA-ZURUECK" ] || abbruch "Nicht bestätigt."
  PAKET="(keines – es werden keine Daten zurückgespielt)"
  PY_RUECK="$APP/.venv/bin/python"; [ -x "$PY_RUECK" ] || PY_RUECK=python3
  schalten_zurueck "auf Wunsch des Betreibers" || exit 1
  echo "Hinweis: Dieser Stand war vorher nicht als 'aktuell' vermerkt; $AKTUELL wird nicht verändert."
}

# ------------------------------------------------------------------ diagnose (nur lesen)
cmd_diagnose() {
  local d="$APP/werkzeuge/server_diagnose.sh"
  [ -f "$d" ] || abbruch "Das Diagnosewerkzeug fehlt in diesem Programmstand ($d)."
  bash "$d"
}

# ------------------------------------------------------------------ stabilitaet (nur nach ausdrücklicher Bestätigung)
# Ergänzt den Dienst um: Neustart nach Absturz mit Pause und Obergrenze (keine Endlosschleife), eine Speichergrenze, damit das Programm
# den Server (und den Fernzugang) nicht mit in den Speichermangel zieht, und einen Vorrang für den Fernzugang (sshd) beim Speichermangel.
# Ändert keine Daten und kein Programm. Rückgängig:  opa-update stabilitaet entfernen
cmd_stabilitaet() {
  local ziel="/etc/systemd/system/$DIENST.service.d" datei
  datei="$ziel/50-opa-stabilitaet.conf"
  if [ "${COMMIT:-}" = "entfernen" ]; then
    [ -f "$datei" ] || { echo "Es ist nichts eingerichtet."; return 0; }
    rm -f "$datei" "/etc/systemd/system/ssh.service.d/50-opa-vorrang.conf"
    systemctl daemon-reload; echo "Entfernt. Wirksam beim nächsten Neustart des Dienstes (nichts wurde neu gestartet)."; return 0
  fi
  local gesamt grenze hoch
  gesamt="$(awk '/^MemTotal:/{print int($2/1024)}' /proc/meminfo)"
  grenze=$(( gesamt * 60 / 100 )); hoch=$(( gesamt * 50 / 100 ))
  echo "Arbeitsspeicher des Servers: ${gesamt} MB"
  echo "Vorschlag für den Dienst '$DIENST':"
  echo "  - nach einem Absturz nach 10 Sekunden neu starten, höchstens 5 Mal in 10 Minuten (danach bleibt er aus und meldet sich im Status)"
  echo "  - ab ${hoch} MB wird das Programm gebremst, bei ${grenze} MB wird nur das Programm beendet und neu gestartet – nicht der Server"
  echo "  - beim Speichermangel wird zuerst das Programm beendet, der Fernzugang (SSH) bleibt möglichst erhalten"
  echo "Aktuell eingestellt: $(systemctl show -p Restart -p MemoryMax -p OOMScoreAdjust "$DIENST" 2>/dev/null | tr '\n' ' ')"
  local ja="${OP_JA:-}"
  if [ -z "$ja" ]; then frage "Zum Einrichten JA-STABIL eintippen (sonst wird nichts geändert): " ja; fi
  [ "$ja" = "JA-STABIL" ] || { echo "Nichts geändert."; return 0; }
  mkdir -p "$ziel"
  cat > "$datei" <<CONF
# eingerichtet von opa-update stabilitaet am $STEMPEL – entfernen mit: opa-update stabilitaet entfernen
[Unit]
StartLimitIntervalSec=600
StartLimitBurst=5
[Service]
Restart=on-failure
RestartSec=10
MemoryHigh=${hoch}M
MemoryMax=${grenze}M
OOMScoreAdjust=500
TasksMax=512
CONF
  if systemctl cat ssh >/dev/null 2>&1; then
    mkdir -p /etc/systemd/system/ssh.service.d
    printf '[Service]\nOOMScoreAdjust=-900\n' > /etc/systemd/system/ssh.service.d/50-opa-vorrang.conf
  fi
  systemctl daemon-reload
  gruen "Eingerichtet. Wirksam ab dem nächsten Neustart des Dienstes (z. B. beim nächsten opa-update). Es wurde nichts neu gestartet."
}

# ------------------------------------------------------------------ Start
CMD="${1:-aktualisieren}"; COMMIT="${2:-}"
case "$CMD" in
  status)       cmd_status ;;
  installieren) brauche_root "$@"; cmd_installieren ;;
  aktualisieren) brauche_root "$@"; sitzung_starten aktualisieren "$COMMIT"; selbst_aktualisieren; logstart; cmd_einspielen ;;
  pruefen)    brauche_root "$@"; logstart; cmd_pruefen ;;
  einspielen) brauche_root "$@"; logstart; cmd_einspielen ;;
  zurueck)    brauche_root "$@"; logstart; cmd_zurueck ;;
  abschluss)  abschluss ;;
  diagnose)   brauche_root "$@"; cmd_diagnose ;;
  stabilitaet) brauche_root "$@"; cmd_stabilitaet ;;
  *) sed -n '2,22p' "$0"; exit 2 ;;
esac

