#!/bin/bash
# OPA PETERS Zentrale – geschützte ENTWICKLUNGSINSTANZ einrichten (AP13, überarbeitet nach unabhängiger Prüfung).
#
#   sudo bash testumgebung.sh einrichten      einmalig (kann gefahrlos wiederholt werden)
#   sudo bash testumgebung.sh pruefen         prüft die Absicherung noch einmal (liest nur)
#   sudo bash testumgebung.sh kuenstlich      vollständig künstliche Testdaten neu anlegen
#   sudo bash testumgebung.sh start|stop|status
#   sudo bash testumgebung.sh entfernen       Dienste und Skripte entfernen (Daten und Benutzer bleiben)
#
# Aktualisieren geschieht NICHT mehr über dieses Skript, sondern über das fest installierte Skript  opa-test-update
# (Verwaltungsseite „System“ oder:  sudo opa-test-update <Commit-Kennung> | zurueck).
#
# Sicherheitsgrundsätze (Befund der unabhängigen Prüfung):
#   * Die Anwendung läuft NICHT als root, sondern als eigener Systembenutzer „opatest“ ohne Anmeldung.
#   * Quellcode und Python-Pakete werden unter diesem Benutzer geholt und installiert – Root führt nichts aus GitHub aus.
#   * Pakete nur als fertige Pakete (--only-binary): es läuft kein Installationsskript fremden Codes.
#   * Alle Geheimnisse werden bei der Einrichtung zufällig erzeugt, nur für diese Testinstanz, Datei nur für root lesbar (0600).
#     Es steht kein Geheimnis in diesem Skript oder im Repository.
#   * Der Dienst sieht weder die Produktivdaten noch /etc/opa-peters (Mail-, Push-Schlüssel) noch /opt/opa-peters noch Home-Ordner.
#   * Ausgehende Netzverbindungen sind für den Dienst gesperrt (nur lokal). Kein Mail-, Push-, Buchungs- oder Shopanschluss.
#   * Kein sudo-Eintrag nötig. Das einzige root-Skript ist /usr/local/sbin/opa-test-update (nimmt nur eine 40-stellige Commit-Kennung an).
#   * Es werden KEINE Produktivdaten gelesen oder übernommen (der frühere Unterbefehl „daten“ ist entfernt).
#   * Das laufende Produktivsystem wird weder gelesen noch verändert.
set -u
umask 077

BENUTZER="opatest"
BASIS="/srv/opa-peters-test"
APP="$BASIS/app"
VENV="$BASIS/venv"
DATEN="$BASIS/daten"
HOME_T="$BASIS/home"
KONFIG="/etc/opa-peters-test"
ENVDATEI="$KONFIG/test.env"
DIENST="opa-peters-test"
PORT="8099"
REPO_SSH="git@github.com:kim-ole-peters-source/opa-peters-bestellsystem.git"
# Von GitHub veröffentlichter Fingerabdruck des ED25519-Hostschlüssels (https://docs.github.com/…/githubs-ssh-key-fingerprints)
GITHUB_FINGERABDRUCK="SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU"
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WRAPPER_QUELLE="$HIER/werkzeuge/test_update_wrapper.sh"
[ -f "$WRAPPER_QUELLE" ] || WRAPPER_QUELLE="$HIER/test_update_wrapper.sh"
WRAPPER_ZIEL="/usr/local/sbin/opa-test-update"
PRODUKTIV_PFADE="/var/lib/opa-peters /opt/opa-peters /etc/opa-peters"

rot()   { printf "\033[31m%s\033[0m\n" "$*"; }
gruen() { printf "\033[32m%s\033[0m\n" "$*"; }
info()  { printf "\033[1m%s\033[0m\n" "$*"; }
als()   { runuser -u "$BENUTZER" -- env HOME="$HOME_T" "$@"; }

[ "$(id -u)" = "0" ] || { rot "Bitte als root ausführen (einmalig, vom Betreiber selbst)."; exit 1; }

voraussetzungen() {
  local fehlt=0
  for b in systemctl python3 git openssl runuser flock ssh-keygen ssh-keyscan useradd; do
    command -v "$b" >/dev/null 2>&1 || { rot "Fehlt auf dem Server: $b"; fehlt=1; }
  done
  python3 -c 'import sys,venv; sys.exit(0 if sys.version_info>=(3,10) else 1)' 2>/dev/null || { rot "Python 3.10 oder neuer mit „venv“ wird gebraucht."; fehlt=1; }
  [ -f "$WRAPPER_QUELLE" ] || { rot "test_update_wrapper.sh liegt nicht neben diesem Skript."; fehlt=1; }
  [ "$fehlt" = 0 ] || exit 1
  if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | awk '{print $4}' | grep -q ":$PORT\$"; then
    if ! systemctl is-active --quiet "$DIENST"; then rot "Port $PORT ist schon belegt – abgebrochen, damit nichts durcheinander kommt."; exit 1; fi
  fi
}

einrichten() {
  voraussetzungen
  info "1/7  Eigener Benutzer „$BENUTZER“ (keine Anmeldung, keine Rechte)"
  if ! id "$BENUTZER" >/dev/null 2>&1; then
    useradd --system --user-group --home-dir "$HOME_T" --no-create-home --shell /usr/sbin/nologin "$BENUTZER" || { rot "Benutzer konnte nicht angelegt werden."; exit 1; }
  fi
  [ ! -L "$BASIS" ] || { rot "$BASIS ist ein Verweis – abgebrochen."; exit 1; }
  mkdir -p "$BASIS" "$APP" "$VENV" "$HOME_T/.ssh" "$DATEN/update" "$KONFIG"
  chown root:root "$BASIS"; chmod 755 "$BASIS"
  chown -R "$BENUTZER:$BENUTZER" "$HOME_T" "$DATEN" "$APP" "$VENV"; chmod 700 "$HOME_T" "$HOME_T/.ssh" "$DATEN"
  chown root:root "$KONFIG"; chmod 700 "$KONFIG"
  gruen "Benutzer und Ordner bereit (nur $BENUTZER und root können sie lesen)."

  info "2/7  Nur-Lese-Zugang zu GitHub (Deploy-Schlüssel)"
  if [ ! -f "$HOME_T/.ssh/id_ed25519" ]; then
    als ssh-keygen -q -t ed25519 -N "" -C "opa-peters-test (nur lesen)" -f "$HOME_T/.ssh/id_ed25519" || { rot "Schlüssel konnte nicht erzeugt werden."; exit 1; }
  fi
  if [ ! -s "$HOME_T/.ssh/known_hosts" ]; then
    gefunden="$(ssh-keyscan -t ed25519 github.com 2>/dev/null | tee "$HOME_T/.ssh/gh_hostkey.tmp" | ssh-keygen -lf - 2>/dev/null | awk '{print $2}')"
    if [ "$gefunden" != "$GITHUB_FINGERABDRUCK" ]; then
      rm -f "$HOME_T/.ssh/gh_hostkey.tmp"; rot "Der Fingerabdruck von github.com stimmt nicht überein ($gefunden). Abgebrochen – möglicher Angriff im Netz."; exit 1
    fi
    mv "$HOME_T/.ssh/gh_hostkey.tmp" "$HOME_T/.ssh/known_hosts"; chown "$BENUTZER:$BENUTZER" "$HOME_T/.ssh/known_hosts"
  fi
  gruen "GitHub-Hostschlüssel gegen den veröffentlichten Fingerabdruck geprüft."

  info "3/7  Programmcode klonen (als $BENUTZER)"
  if [ ! -d "$APP/.git" ]; then
    if ! als git clone -q "$REPO_SSH" "$APP" 2>/tmp/opa-test-clone.err; then
      rot "Der Code konnte noch nicht geholt werden. Bitte diesen Nur-Lese-Schlüssel bei GitHub eintragen"
      rot "(Repository → Settings → Deploy keys → Add deploy key, Haken bei „Allow write access“ NICHT setzen):"
      echo; cat "$HOME_T/.ssh/id_ed25519.pub"; echo
      rot "Danach dieses Skript einfach noch einmal starten."
      exit 2
    fi
  fi
  als git -C "$APP" config advice.detachedHead false
  gruen "Code vorhanden."

  info "4/7  Python-Umgebung und Pakete (ohne root, nur fertige Pakete)"
  [ -d "$VENV" ] || als python3 -m venv "$VENV" || { rot "venv fehlgeschlagen."; exit 1; }
  als "$VENV/bin/pip" install -q --only-binary=:all: -r "$APP/requirements.txt" || { rot "Pakete konnten nicht installiert werden."; exit 1; }
  chmod -R go-w "$APP" "$VENV" 2>/dev/null
  gruen "Pakete installiert."

  info "5/7  Zufällige Geheimnisse nur für diese Testinstanz"
  if [ ! -f "$ENVDATEI" ]; then
    zufall() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-"$1"; }
    {
      echo "DATA_DIR=$DATEN"
      echo "HOST=127.0.0.1"
      echo "PORT=$PORT"
      echo "TEST_MODUS=1"
      echo "APP_SECRET=$(zufall 48)"
      echo "SICHERUNG_KENNWORT=$(zufall 40)"
      echo "PYTHONDONTWRITEBYTECODE=1"
      echo "PUSH_VAPID_PRIVATE_KEY_FILE=/nonexistent"
      echo "PUSH_VAPID_PUBLIC_KEY_FILE=/nonexistent"
      echo "OP_MAIL_KONTEN_DATEI="
    } > "$ENVDATEI"
    chown root:root "$ENVDATEI"; chmod 600 "$ENVDATEI"
    gruen "Geheimnisse erzeugt: $ENVDATEI (nur root lesbar, nicht im Repository)."
  else
    gruen "Geheimnisse sind schon vorhanden und bleiben unverändert (nichts wird überschrieben)."
  fi

  info "6/7  Dienst mit Einschränkungen anlegen"
  cat > "/etc/systemd/system/$DIENST.service" <<UNIT
[Unit]
Description=OPA PETERS Zentrale – Entwicklungsinstanz (nicht produktiv, nur künstliche Daten)
After=network.target

[Service]
Type=simple
User=$BENUTZER
Group=$BENUTZER
WorkingDirectory=$APP
EnvironmentFile=$ENVDATEI
ExecStart=$VENV/bin/python $APP/app.py
Restart=on-failure
RestartSec=3
UMask=0077

# --- Einschränkungen ---
NoNewPrivileges=true
CapabilityBoundingSet=
AmbientCapabilities=
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectProc=invisible
ProcSubset=pid
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectKernelLogs=true
ProtectControlGroups=true
ProtectClock=true
ProtectHostname=true
LockPersonality=true
RestrictRealtime=true
RestrictSUIDSGID=true
RestrictNamespaces=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallFilter=~@privileged @resources
# Nur diese Ordner dürfen beschrieben werden; der Programmcode ist für den laufenden Dienst nur lesbar
ReadWritePaths=$DATEN
ReadOnlyPaths=$APP $VENV
# Produktivdaten, Produktivkonfiguration (Mail-/Push-Schlüssel), Produktivcode und fremde Home-Ordner sind unsichtbar
InaccessiblePaths=/var/lib/opa-peters /opt/opa-peters /etc/opa-peters /root /home /etc/opa-peters-test
# Netz: nur der eigene Rechner (Zugriff über den vorgeschalteten Webserver). Keine ausgehenden Verbindungen ins Internet.
IPAddressDeny=any
IPAddressAllow=localhost
MemoryMax=1G
TasksMax=200
LimitNOFILE=4096

[Install]
WantedBy=multi-user.target
UNIT
  # Aktualisierung: fest installiertes Root-Skript (Kopie des geprüften Skripts neben diesem Skript, NICHT aus dem GitHub-Ordner)
  install -m 0755 -o root -g root "$WRAPPER_QUELLE" "$WRAPPER_ZIEL"
  cat > "/etc/systemd/system/$DIENST-update.service" <<UNIT
[Unit]
Description=Entwicklungsinstanz aktualisieren (geprüfte Commit-Kennung)

[Service]
Type=oneshot
ExecStart=$WRAPPER_ZIEL
UNIT
  cat > "/etc/systemd/system/$DIENST-update.path" <<UNIT
[Unit]
Description=Wartet auf einen Aktualisierungswunsch der Verwaltungsseite „System“

[Path]
PathExists=$DATEN/update/anforderung
Unit=$DIENST-update.service

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  gruen "Dienst und Aktualisierungsüberwachung angelegt."

  info "7/7  Starten und Prüfen"
  systemctl enable --now "$DIENST" "$DIENST-update.path" >/dev/null 2>&1
  sleep 3
  if systemctl is-active --quiet "$DIENST"; then
    gruen "Die Entwicklungsinstanz läuft auf 127.0.0.1:$PORT (nur dieser Server)."
  else
    rot "Der Dienst startet nicht. Letzte Zeilen:"; journalctl -u "$DIENST" -n 25 --no-pager; exit 1
  fi
  pruefen
  echo
  info "Nächste Schritte"
  echo "  1. Webserver/Subdomain vorschalten (siehe docs/TESTUMGEBUNG.md, Abschnitt „Zugang über den Browser“)."
  echo "  2. Beim ersten Aufruf fragt die Instanz nach dem Einrichtungsschlüssel:  cat $DATEN/ersteinrichtung.txt"
  echo "  3. Künstliche Testdaten anlegen (optional):  sudo bash $0 kuenstlich"
}

pruefen() {
  info "Absicherung prüfen"
  local fehler=0
  ok()  { gruen "  OK      $*"; }
  bad() { rot   "  FEHLER  $*"; fehler=1; }
  [ "$(systemctl show -p User --value "$DIENST")" = "$BENUTZER" ] && ok "Dienst läuft als $BENUTZER (nicht root)" || bad "Dienst läuft nicht als $BENUTZER"
  pid="$(systemctl show -p MainPID --value "$DIENST")"
  if [ -n "$pid" ] && [ "$pid" != 0 ]; then [ "$(ps -o user= -p "$pid" | tr -d ' ')" = "$BENUTZER" ] && ok "Prozess gehört $BENUTZER" || bad "Prozess läuft mit anderem Benutzer"; fi
  [ "$(stat -c %a "$ENVDATEI" 2>/dev/null)" = "600" ] && [ "$(stat -c %U "$ENVDATEI")" = "root" ] && ok "Geheimnisdatei nur für root lesbar (0600)" || bad "Geheimnisdatei hat falsche Rechte"
  grep -q -E 'testpi[n]|test-geheimni[s]|bitte-aender[n]' "$ENVDATEI" "$0" "$WRAPPER_ZIEL" 2>/dev/null && bad "Ein festes Test-Geheimnis ist noch vorhanden" || ok "Keine festen Test-Geheimnisse"
  grep -q "TEST_MODUS=1" "$ENVDATEI" && ok "TEST_MODUS=1 (kein Mail-, Push-, Schnittstellenbetrieb)" || bad "TEST_MODUS fehlt"
  grep -q -E '^(SMTP_|WEBSHOP_SECRET|COCKPIT_API_TOKEN|PUSH_VAPID_(PRIVATE|PUBLIC)_KEY=)' "$ENVDATEI" && bad "Produktive Zugangsdaten in der Testkonfiguration" || ok "Keine Mail-/Push-/Schnittstellen-Zugangsdaten"
  s="$(systemctl cat "$DIENST" 2>/dev/null)"
  for muster in "IPAddressDeny=any" "NoNewPrivileges=true" "ProtectSystem=strict" "InaccessiblePaths=" "User=$BENUTZER"; do
    grep -q -F "$muster" <<<"$s" && ok "Dienstdatei enthält $muster" || bad "Dienstdatei ohne $muster"
  done
  for p in $PRODUKTIV_PFADE; do
    if [ -e "$p" ]; then
      runuser -u "$BENUTZER" -- test -r "$p" 2>/dev/null && bad "$BENUTZER kann $p lesen" || ok "$BENUTZER kann $p nicht lesen"
    fi
  done
  if command -v ss >/dev/null 2>&1; then
    ss -ltn 2>/dev/null | awk '{print $4}' | grep -E ":$PORT\$" | grep -v -E '^(127\.0\.0\.1|\[::1\]):' && bad "Port $PORT ist nicht nur lokal erreichbar" || ok "Port $PORT nur lokal (127.0.0.1)"
  fi
  if command -v systemd-run >/dev/null 2>&1; then
    if systemd-run --quiet --wait --pipe -p User="$BENUTZER" -p IPAddressDeny=any -p IPAddressAllow=localhost python3 -I -c \
        'import socket,sys
s=socket.socket(); s.settimeout(4)
try:
    s.connect(("1.1.1.1",53)); sys.exit(1)
except Exception:
    sys.exit(0)' >/dev/null 2>&1; then ok "Ausgehende Verbindung ins Internet wird unter diesen Einschränkungen blockiert"; else bad "Ausgehende Verbindung war möglich"; fi
  fi
  [ -x "$WRAPPER_ZIEL" ] && [ "$(stat -c %U "$WRAPPER_ZIEL")" = "root" ] && ok "Update-Skript gehört root und ist fest installiert" || bad "Update-Skript fehlt oder falscher Besitzer"
  if [ -f /etc/sudoers.d/opa-peters-test ] || grep -rqs "opa-peters-test\|testumgebung" /etc/sudoers /etc/sudoers.d 2>/dev/null; then bad "Es gibt einen sudo-Eintrag für die Testumgebung"; else ok "Kein sudo-Eintrag nötig/vorhanden"; fi
  [ "$fehler" = 0 ] && gruen "Alle Prüfungen bestanden." || { rot "Es gibt Beanstandungen – bitte nicht benutzen, bis sie behoben sind."; return 1; }
}

kuenstlich() {
  info "Vollständig künstliche Testdaten anlegen (es wird nichts aus dem Betrieb gelesen)"
  read -r -p "Vorhandene Testdaten ersetzen? (ja/nein) " antwort
  [ "$antwort" = "ja" ] || { echo "Abgebrochen."; exit 0; }
  systemctl stop "$DIENST" 2>/dev/null
  find "$DATEN" -mindepth 1 -maxdepth 1 ! -name update ! -name sicherungen -exec rm -rf {} +
  als "$VENV/bin/python" "$APP/werkzeuge/lasttest.py" --nur-daten "$DATEN" || { rot "Die künstlichen Testdaten konnten nicht angelegt werden."; exit 1; }
  chown -R "$BENUTZER:$BENUTZER" "$DATEN"; chmod 700 "$DATEN"
  systemctl start "$DIENST"
  gruen "Fertig: Testinstanz läuft mit künstlichen Daten."
}

entfernen() {
  info "Dienste und Skripte entfernen (Benutzer, Daten und Geheimnisse bleiben erhalten)"
  systemctl disable --now "$DIENST-update.path" "$DIENST" 2>/dev/null
  rm -f "/etc/systemd/system/$DIENST.service" "/etc/systemd/system/$DIENST-update.service" "/etc/systemd/system/$DIENST-update.path" "$WRAPPER_ZIEL"
  systemctl daemon-reload
  gruen "Entfernt. Daten unter $BASIS und $KONFIG wurden bewusst nicht gelöscht."
}

case "${1:-}" in
  einrichten) einrichten ;;
  pruefen)    pruefen ;;
  kuenstlich) kuenstlich ;;
  entfernen)  entfernen ;;
  start)      systemctl start "$DIENST" && gruen "Gestartet." ;;
  stop)       systemctl stop "$DIENST" && gruen "Gestoppt." ;;
  status)     systemctl status "$DIENST" --no-pager ;;
  *)
    echo "Verwendung:  sudo bash $0 einrichten | pruefen | kuenstlich | start | stop | status | entfernen"
    echo "Aktualisieren:  Verwaltungsseite „System“ oder  sudo opa-test-update <40-stellige Commit-Kennung> | zurueck"
    ;;
esac
