#!/bin/bash
# Aktualisiert das Bestellsystem auf dem Server.
#   ./update.sh            neuen Stand einspielen
#   ./update.sh zurueck    letzten Schritt rückgängig machen
#
# Macht vorher immer eine Sicherung und prüft hinterher, ob der Dienst läuft.

set -u
# Alles, was dieses Skript anlegt (Sicherungskopien!), ist nur für den Eigentümer lesbar.
umask 077
APP="/opt/opa-peters/app"
DATEN="/var/lib/opa-peters"
SICHER="$DATEN/sicherungen"
DIENST="opa-peters"
BEHALTEN=20
MERKER="$DATEN/.letzter_stand"

rot()  { printf "\033[31m%s\033[0m\n" "$*"; }
gruen(){ printf "\033[32m%s\033[0m\n" "$*"; }
info() { printf "\033[1m%s\033[0m\n" "$*"; }

if [ "$(id -u)" != "0" ]; then rot "Bitte als root ausführen."; exit 1; fi
cd "$APP" || { rot "Ordner $APP nicht gefunden."; exit 1; }

sichern() {
  mkdir -p "$SICHER"
  chmod 700 "$SICHER"
  local stempel; stempel="$(date +%Y-%m-%d_%H-%M-%S)"
  # Konsistente Kopien statt cp: eine laufende Datenbank darf nicht
  # mittendrin kopiert werden.
  local py=".venv/bin/python"
  [ -x "$py" ] || py="python3"
  "$py" werkzeuge/schnellsicherung.py "$DATEN" "$SICHER" "$stempel" \
    || rot "Sicherung der Datenbanken unvollständig."
  cp "$DATEN/settings.json" "$SICHER/settings_$stempel.json" 2>/dev/null
  chmod 600 "$SICHER"/*_"$stempel".* 2>/dev/null
  gruen "Sicherung angelegt in $SICHER (Stempel $stempel, nur für den Eigentümer lesbar)"
  for muster in bestellsystem buchhaltung; do
    ls -1t "$SICHER"/${muster}_*.db 2>/dev/null | tail -n +$((BEHALTEN+1)) | xargs -r rm -f
  done
  ls -1t "$SICHER"/settings_*.json 2>/dev/null | tail -n +$((BEHALTEN+1)) | xargs -r rm -f
}

starten() {
  systemctl restart "$DIENST"
  sleep 2
  if systemctl is-active --quiet "$DIENST"; then
    gruen "Dienst läuft."
    return 0
  fi
  rot "Dienst läuft NICHT. Die letzten Zeilen aus dem Protokoll:"
  journalctl -u "$DIENST" -n 25 --no-pager
  return 1
}

# ---------- zurück ----------
if [ "${1:-}" = "zurueck" ]; then
  if [ ! -f "$MERKER" ]; then rot "Kein vorheriger Stand gemerkt."; exit 1; fi
  ALT="$(cat "$MERKER")"
  info "Setze zurück auf $ALT"
  sichern
  # Die Anmeldedaten VOR dem Umschalten zurückholen: danach läuft wieder der
  # alte Programmstand, der mit den verschlüsselten Passwörtern des neuen
  # Stands nichts anfangen könnte. Geschäftsdaten werden dabei nicht berührt.
  info "Anmeldedaten für den alten Stand zurückholen"
  PY=".venv/bin/python"; [ -x "$PY" ] || PY="python3"
  "$PY" werkzeuge/zugaenge_zurueck.py "$DATEN" "$SICHER" || \
    rot "Die Anmeldedaten konnten nicht automatisch zurückgeholt werden – bitte die Hinweise oben lesen."
  git reset --hard "$ALT" || { rot "Zurücksetzen fehlgeschlagen."; exit 1; }
  source .venv/bin/activate && pip install -q -r requirements.txt
  if starten; then
    gruen "Zurückgesetzt. Alles wieder wie vorher."
    echo
    echo "Wichtig: Bestellungen und Arbeitszeiten, die seit der Aktualisierung"
    echo "entstanden sind, bleiben erhalten – die Datenbank wurde nicht ersetzt."
    echo "Nur wenn Sie zusätzlich eine alte Datenbank einspielen, gehen diese"
    echo "Daten verloren. Dazu vorher docs/WIEDERHERSTELLUNG.md lesen."
    exit 0
  fi
  exit 1
fi

# ---------- aktualisieren ----------
info "1/5  Lokale Änderungen prüfen"
if [ -n "$(git status --porcelain)" ]; then
  rot "Auf dem Server liegen ungesicherte Änderungen:"
  git status --short
  rot "Bitte erst klären, sonst gehen sie verloren. Abbruch."
  exit 1
fi
gruen "Keine offenen Änderungen."

info "2/5  Sicherung"
sichern
git rev-parse HEAD > "$MERKER"

info "3/5  Neuen Stand holen"
if ! git pull --ff-only; then
  rot "Konnte den neuen Stand nicht holen. Nichts verändert."
  exit 1
fi

info "4/5  Pakete und Programmprüfung"
source .venv/bin/activate || { rot "Python-Umgebung nicht gefunden."; exit 1; }
pip install -q -r requirements.txt
if ! python -m py_compile app.py; then
  rot "Das Programm hat einen Fehler und würde nicht starten."
  rot "Ich setze zurück auf den alten Stand."
  git reset --hard "$(cat "$MERKER")"
  starten
  exit 1
fi
gruen "Programm ist in Ordnung."

info "5/5  Neustart"
if starten; then
  echo
  gruen "Fertig. Der neue Stand ist live."
  echo "Eingespielt: $(git log -1 --pretty='%s')"
  echo
  echo "Falls doch etwas nicht stimmt:  $APP/update.sh zurueck"
else
  echo
  rot "Der Dienst startet nicht. Ich setze auf den alten Stand zurück."
  git reset --hard "$(cat "$MERKER")"
  starten && gruen "Alter Stand läuft wieder." || rot "Bitte melden – der Dienst läuft auch mit dem alten Stand nicht."
  exit 1
fi
