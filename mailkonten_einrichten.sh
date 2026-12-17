#!/bin/bash
# Mailkonten für die Seite „Mailkonten“ einrichten (STRATO).
# Aufruf auf dem Server:  sudo bash /opt/opa-peters/app/mailkonten_einrichten.sh [adresse ...]
# Ohne Angabe: bestellung@opapeters.de, info@opapeters.de, b2b@opapeters.de.
# Je Adresse wird das Passwort abgefragt (man sieht beim Tippen nichts) und die Anmeldung bei STRATO geprüft.
# Gespeichert wird nur auf dem Server in /etc/opa-peters/mail_konten.json (nur für das Programm lesbar).
# Leere Eingabe beim Passwort = diese Adresse unverändert lassen.

set -u
if [ "$(id -u)" != "0" ]; then
  echo "Bitte mit sudo ausführen."
  exit 1
fi

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${OP_PYTHON:-$APP_DIR/.venv/bin/python}"
[ -x "$PY" ] || PY="python3"
DIENST="${OP_DIENST:-opa-peters}"
BENUTZER="${OP_DIENSTBENUTZER:-opa-peters-app}"
ZIEL_DIR="${OP_KONFIG_DIR:-/etc/opa-peters}"
ZIEL="$ZIEL_DIR/mail_konten.json"
DROPIN_DIR="${OP_SYSTEMD_DIR:-/etc/systemd/system}/$DIENST.service.d"
DROPIN="$DROPIN_DIR/mailkonten.conf"
ADRESSEN=("$@")
[ ${#ADRESSEN[@]} -gt 0 ] || ADRESSEN=(bestellung@opapeters.de info@opapeters.de b2b@opapeters.de)

mkdir -p "$ZIEL_DIR"
SICHERUNG=""
if [ -f "$ZIEL" ]; then
  SICHERUNG="$ZIEL.vorher-$(date +%Y%m%d-%H%M%S)"
  cp -p "$ZIEL" "$SICHERUNG"
fi
NEU="$(mktemp "$ZIEL_DIR/.mail_konten.XXXXXX")"
chmod 600 "$NEU"
[ -f "$ZIEL" ] && cat "$ZIEL" > "$NEU" || echo "{}" > "$NEU"

echo ""
echo "=== Mailkonten einrichten ==="
geaendert=0
for ADRESSE in "${ADRESSEN[@]}"; do
  ADRESSE="$(echo "$ADRESSE" | tr -d '[:space:]')"
  if [[ "$ADRESSE" != *@*.* ]]; then
    echo "„$ADRESSE“ ist keine E-Mail-Adresse – übersprungen."
    continue
  fi
  for versuch in 1 2 3; do
    echo ""
    read -r -s -p "Passwort für $ADRESSE (leer = unverändert lassen): " PASSWORT
    echo ""
    if [ -z "$PASSWORT" ]; then
      echo "  -> $ADRESSE bleibt unverändert."
      break
    fi
    echo "  Prüfe die Anmeldung bei STRATO ..."
    # Prüft Abholen (IMAP) und Senden (SMTP), sucht den Gesendet-Ordner und trägt das Konto ein. Passwort nur über die Umgebung.
    if MK_ADRESSE="$ADRESSE" MK_PASSWORT="$PASSWORT" MK_DATEI="$NEU" "$PY" - <<'PYEND'
import imaplib, json, os, re, smtplib, sys
adresse, passwort, datei = os.environ["MK_ADRESSE"], os.environ["MK_PASSWORT"], os.environ["MK_DATEI"]
try:
    m = imaplib.IMAP4_SSL("imap.strato.de", 993, timeout=30)
    m.login(adresse, passwort)
    gesendet = ""
    _, ordner = m.list()
    namen = []
    for z in ordner or []:
        z = z.decode("utf-8", "replace") if isinstance(z, bytes) else str(z)
        treffer = re.match(r'\((?P<flags>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<name>.+)$', z)
        if not treffer:
            continue
        name = treffer.group("name").strip().strip('"')
        namen.append(name)
        if "\\Sent" in treffer.group("flags"):
            gesendet = name
    if not gesendet:
        gesendet = next((n for n in ("Gesendete Objekte", "Gesendet", "Sent", "INBOX.Sent") if n in namen), "Sent")
    m.logout()
except imaplib.IMAP4.error:
    print("  -> STRATO lehnt Adresse oder Passwort ab (Abholen)."); sys.exit(1)
except Exception as e:
    print(f"  -> Keine Verbindung zu STRATO (Abholen): {e}"); sys.exit(1)
try:
    with smtplib.SMTP_SSL("smtp.strato.de", 465, timeout=30) as s:
        s.login(adresse, passwort)
except smtplib.SMTPAuthenticationError:
    print("  -> STRATO lehnt Adresse oder Passwort ab (Senden)."); sys.exit(1)
except Exception as e:
    print(f"  -> Keine Verbindung zu STRATO (Senden): {e}"); sys.exit(1)
with open(datei, encoding="utf-8") as f:
    konten = json.load(f) or {}
# Ein schon vorhandenes Konto mit derselben Adresse behält seinen Namen (sonst würden bereits geholte Mails doppelt eingelesen)
name = next((n for n, c in konten.items() if str((c or {}).get("benutzer", "")).lower() == adresse.lower()), adresse)
alt = konten.get(name) or {}
konten[name] = {"imap_host": "imap.strato.de", "imap_port": 993, "smtp_host": "smtp.strato.de", "smtp_port": 465,
                "benutzer": adresse, "passwort": passwort, "absender": alt.get("absender") or adresse, "gesendet_ordner": gesendet}
for schluessel in ("unternehmen_id", "smtp_legt_ab"):
    if schluessel in alt:
        konten[name][schluessel] = alt[schluessel]
with open(datei, "w", encoding="utf-8") as f:
    json.dump(konten, f, ensure_ascii=False, indent=2)
print(f"  -> Anmeldung klappt. Gesendet-Ordner: {gesendet}")
PYEND
    then
      geaendert=1
      break
    fi
    [ "$versuch" -lt 3 ] && echo "  Bitte noch einmal versuchen."
  done
done

if [ "$geaendert" = "0" ]; then
  rm -f "$NEU"
  echo ""
  echo "Nichts geändert."
  exit 0
fi

chown "$BENUTZER" "$NEU" 2>/dev/null || { echo "Dienstbenutzer $BENUTZER fehlt – abgebrochen, nichts geändert."; rm -f "$NEU"; exit 1; }
chmod 600 "$NEU"
mv -f "$NEU" "$ZIEL"
# Das Programm (Benutzer $BENUTZER) muss die Datei im Ordner erreichen können; Ordnerinhalt bleibt für andere unsichtbar
if ! su -s /bin/sh "$BENUTZER" -c "test -r '$ZIEL'" 2>/dev/null; then
  chmod o+x,g+x "$ZIEL_DIR"
fi

DROPIN_NEU=0
if ! systemctl show "$DIENST" -p Environment 2>/dev/null | grep -q "OP_MAIL_KONTEN_DATEI=$ZIEL"; then
  mkdir -p "$DROPIN_DIR"
  printf '[Service]\nEnvironment=OP_MAIL_KONTEN_DATEI=%s\n' "$ZIEL" > "$DROPIN"
  DROPIN_NEU=1
  systemctl daemon-reload
fi
systemctl restart "$DIENST"
sleep 3

if systemctl is-active --quiet "$DIENST"; then
  echo ""
  echo "Fertig. Die Konten stehen jetzt in der Verwaltung unter Einstellungen → Mailkonten zur Auswahl."
  [ -n "$SICHERUNG" ] && echo "(Die vorherige Datei liegt als $SICHERUNG daneben.)"
else
  echo ""
  echo "Achtung: Das Programm startet nicht. Ich stelle den alten Zustand wieder her ..."
  if [ -n "$SICHERUNG" ]; then cp -p "$SICHERUNG" "$ZIEL"; else rm -f "$ZIEL"; fi
  [ "$DROPIN_NEU" = "1" ] && rm -f "$DROPIN" && systemctl daemon-reload
  systemctl restart "$DIENST"
  echo "Alter Zustand wiederhergestellt. Bitte die Ausgabe an Claude schicken."
  exit 1
fi
