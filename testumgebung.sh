#!/bin/bash
# Richtet die geschützte Testinstanz auf demselben Server ein (AP02, FB5).
#
#   sudo ./testumgebung.sh einrichten    einmalig anlegen
#   sudo ./testumgebung.sh daten         Produktivdaten anonymisiert übernehmen
#   sudo ./testumgebung.sh start|stop|status
#   sudo ./testumgebung.sh stand <branch>  Testinstanz auf einen Zweig setzen
#
# Grundsätze:
#   * Dieselbe Software, nur ein zweiter Stand des gleichen Repositorys.
#     Es entsteht KEINE zweite unabhängige Anwendung.
#   * Eigenes Datenverzeichnis, eigene Datenbanken, eigener Port.
#   * Nur von diesem Server aus erreichbar, nicht aus dem Netz.
#   * Kein Mailversand, kein Push, keine produktiven Schnittstellen:
#     TEST_MODUS=1 und die Geheimnisse der Schnittstellen werden nicht gesetzt.
#   * Der laufende Betrieb wird nicht angefasst.

set -u
PROD_APP="/opt/opa-peters/app"
TEST_APP="/opt/opa-peters/test"
TEST_DATEN="/var/lib/opa-peters-test"
PROD_DATEN="/var/lib/opa-peters"
DIENST="opa-peters-test"
PORT="8099"

rot()  { printf "\033[31m%s\033[0m\n" "$*"; }
gruen(){ printf "\033[32m%s\033[0m\n" "$*"; }
info() { printf "\033[1m%s\033[0m\n" "$*"; }

if [ "$(id -u)" != "0" ]; then rot "Bitte als root ausführen."; exit 1; fi

einrichten() {
  info "1/5  Zweiten Stand des Repositorys anlegen"
  if [ -d "$TEST_APP/.git" ]; then
    gruen "$TEST_APP ist schon da."
  else
    git clone "$PROD_APP" "$TEST_APP" || { rot "Klonen fehlgeschlagen."; exit 1; }
    gruen "Angelegt: $TEST_APP"
  fi

  info "2/5  Datenverzeichnis"
  mkdir -p "$TEST_DATEN"
  chmod 700 "$TEST_DATEN"
  gruen "Angelegt: $TEST_DATEN"

  info "3/5  Python-Umgebung"
  if [ ! -d "$TEST_APP/.venv" ]; then
    python3 -m venv "$TEST_APP/.venv"
  fi
  "$TEST_APP/.venv/bin/pip" install -q -r "$TEST_APP/requirements.txt"
  gruen "Pakete installiert."

  info "4/5  Dienst anlegen"
  cat > "/etc/systemd/system/$DIENST.service" <<UNIT
[Unit]
Description=OPA PETERS Zentrale – Testinstanz (nicht produktiv)
After=network.target

[Service]
Type=simple
WorkingDirectory=$TEST_APP
ExecStart=$TEST_APP/.venv/bin/python $TEST_APP/app.py
Restart=on-failure

# Eigene Daten, eigener Port, nur von diesem Server erreichbar
Environment=DATA_DIR=$TEST_DATEN
Environment=HOST=127.0.0.1
Environment=PORT=$PORT

# Testbetrieb: kein Mailversand, kein Push, Hinweisband in der Oberfläche
Environment=TEST_MODUS=1

# Eigene Geheimnisse. NICHT die produktiven übernehmen.
Environment=ADMIN_PIN=testpin-bitte-aendern
Environment=APP_SECRET=test-geheimnis-bitte-aendern

# Absichtlich NICHT gesetzt, damit nichts nach außen geht:
#   SMTP_HOST, SMTP_USER, SMTP_PASSWORD, SMTP_FROM
#   PUSH_VAPID_PRIVATE_KEY, PUSH_VAPID_PUBLIC_KEY
#   WEBSHOP_SECRET, COCKPIT_API_TOKEN
#   SICHERUNG_EXTERN

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  gruen "Dienst $DIENST angelegt."

  info "5/5  Starten"
  systemctl enable --now "$DIENST" >/dev/null 2>&1
  sleep 2
  if systemctl is-active --quiet "$DIENST"; then
    gruen "Testinstanz läuft auf http://127.0.0.1:$PORT (nur von diesem Server)."
    echo
    echo "Vom eigenen Rechner erreichbar über einen SSH-Tunnel:"
    echo "  ssh -L $PORT:127.0.0.1:$PORT root@<server>"
    echo "  dann im Browser: http://127.0.0.1:$PORT"
  else
    rot "Der Dienst startet nicht. Die letzten Zeilen:"
    journalctl -u "$DIENST" -n 20 --no-pager
    exit 1
  fi
}

daten() {
  info "Produktivdaten anonymisiert in die Testinstanz übernehmen"
  echo "Die Produktivdaten werden dabei NICHT verändert – es wird nur gelesen."
  read -r -p "Fortfahren? (ja/nein) " antwort
  [ "$antwort" = "ja" ] || { echo "Abgebrochen."; exit 0; }

  systemctl stop "$DIENST" 2>/dev/null
  mkdir -p "$TEST_DATEN/buchhaltung"

  # Konsistente Kopien, kein einfaches cp auf laufende Datenbanken
  "$PROD_APP/.venv/bin/python" - <<PY
import sqlite3, os
for quelle, ziel in (
    ("$PROD_DATEN/bestellsystem.db", "$TEST_DATEN/bestellsystem.db"),
    ("$PROD_DATEN/buchhaltung/buchhaltung.db", "$TEST_DATEN/buchhaltung/buchhaltung.db"),
):
    if not os.path.exists(quelle):
        continue
    if os.path.exists(ziel):
        os.remove(ziel)
    con = sqlite3.connect(quelle)
    con.execute("VACUUM INTO ?", (ziel,))
    con.close()
    print("kopiert:", ziel)
PY

  # Personenbezogenes unkenntlich machen
  "$TEST_APP/.venv/bin/python" - <<PY
import sqlite3, os
pfad = "$TEST_DATEN/bestellsystem.db"
if os.path.exists(pfad):
    con = sqlite3.connect(pfad)
    spalten = {
        "kb_bestellungen": ["kunde_name", "kunde_email", "kunde_telefon",
                            "kunde_adresse", "kundennotiz"],
        "orders": ["ordered_by"],
        "time_entries": ["employee_name"],
        "cockpit_messages": ["text"],
    }
    vorhanden = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    for tabelle, felder in spalten.items():
        if tabelle not in vorhanden:
            continue
        da = {r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")}
        for feld in felder:
            if feld in da:
                con.execute(
                    f"UPDATE {tabelle} SET {feld} = 'Test ' || id "
                    f"WHERE {feld} IS NOT NULL AND {feld} <> ''")
                print("unkenntlich gemacht:", tabelle, feld)
    # Zugangsdaten der Testinstanz zurücksetzen
    for tabelle in ("sich_benutzer", "sich_sitzungen", "sich_geraete", "sich_codes"):
        if tabelle in vorhanden:
            con.execute(f"DELETE FROM {tabelle}")
    con.commit()
    con.close()
PY

  # Einstellungen ohne Passwörter und ohne Löhne
  "$TEST_APP/.venv/bin/python" - <<PY
import json, os
quelle, ziel = "$PROD_DATEN/settings.json", "$TEST_DATEN/settings.json"
if os.path.exists(quelle):
    daten = json.load(open(quelle, encoding="utf-8"))
    for standort in daten.get("locations", []):
        if isinstance(standort, dict):
            standort["password"] = ""
    for person in daten.get("time_employees", []):
        if isinstance(person, dict):
            person["hourly_wage"] = 0
    daten["admin_pin_hash"] = ""
    daten["order_email_to"] = ""
    daten["time_export_email"] = ""
    json.dump(daten, open(ziel, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print("Einstellungen ohne Passwörter und Löhne übernommen")
PY

  # Dokumente und Bilder bleiben draußen: sie enthalten echte Kundendaten
  chmod -R 700 "$TEST_DATEN"
  systemctl start "$DIENST"
  gruen "Fertig. Standort-Passwörter und Löhne sind in der Testinstanz leer."
  echo "Hinweis: Dokumente und Belege wurden absichtlich nicht übernommen."
}

stand() {
  local zweig="${1:-}"
  [ -n "$zweig" ] || { rot "Bitte einen Zweig angeben, z. B. ap02-fundament"; exit 1; }
  info "Testinstanz auf den Zweig $zweig setzen"
  cd "$TEST_APP" || exit 1
  git fetch origin "$zweig" || git fetch "$PROD_APP" "$zweig" || { rot "Zweig nicht gefunden."; exit 1; }
  git checkout -q FETCH_HEAD || { rot "Umschalten fehlgeschlagen."; exit 1; }
  "$TEST_APP/.venv/bin/pip" install -q -r requirements.txt
  if ! "$TEST_APP/.venv/bin/python" -m py_compile app.py; then
    rot "Das Programm hat einen Fehler. Nicht gestartet."; exit 1
  fi
  systemctl restart "$DIENST"
  sleep 2
  systemctl is-active --quiet "$DIENST" && gruen "Testinstanz läuft mit $zweig." \
    || { rot "Startet nicht:"; journalctl -u "$DIENST" -n 20 --no-pager; exit 1; }
}

case "${1:-}" in
  einrichten) einrichten ;;
  daten)      daten ;;
  stand)      stand "${2:-}" ;;
  start)      systemctl start "$DIENST" && gruen "Gestartet." ;;
  stop)       systemctl stop "$DIENST" && gruen "Gestoppt." ;;
  status)     systemctl status "$DIENST" --no-pager ;;
  *)
    echo "Verwendung:"
    echo "  $0 einrichten        Testinstanz einmalig anlegen"
    echo "  $0 daten             Produktivdaten anonymisiert übernehmen"
    echo "  $0 stand <zweig>     Testinstanz auf einen Entwicklungszweig setzen"
    echo "  $0 start|stop|status"
    ;;
esac
