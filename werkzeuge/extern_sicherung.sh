#!/usr/bin/env bash
# Spiegelt die bereits VERSCHLÜSSELTEN Sicherungspakete täglich an einen unabhängigen Ort.
# Es werden nur Dateien "*.verschluesselt" kopiert – nie die Datenbank selbst, nie Schlüssel, nie Klartext.
# Zugangsdaten stehen NICHT hier, sondern in /etc/opa-peters/extern.env (Rechte 600, nicht im Repository):
#   EXTERN_ZIEL=benutzer@host:/pfad/opa-peters      (rsync über SSH)   oder   /mnt/laufwerk/opa-peters   oder   rclone:meinremote:opa-peters
#   EXTERN_SSH_SCHLUESSEL=/etc/opa-peters/extern_ed25519   (nur bei rsync über SSH; Schlüssel nur für diesen Zweck)
#   EXTERN_BEHALTEN=30                                (so viele Pakete am Ziel behalten)
# Aufruf: extern_sicherung.sh [--probe]    (--probe: nichts kopieren, nur prüfen)
set -euo pipefail
KONF="${EXTERN_KONFIG:-/etc/opa-peters/extern.env}"
QUELLE="${SICHERUNG_PAKETE:-/var/lib/opa-peters/sicherungen/pakete}"
[ -f "$KONF" ] && . "$KONF"
: "${EXTERN_ZIEL:?EXTERN_ZIEL fehlt (siehe docs/WIEDERHERSTELLUNG.md, Abschnitt Externe Tagessicherung)}"
BEHALTEN="${EXTERN_BEHALTEN:-30}"
PROBE=0; [ "${1:-}" = "--probe" ] && PROBE=1
fehler() { echo "FEHLER: $*" >&2; exit 1; }
[ -d "$QUELLE" ] || fehler "Paketordner fehlt: $QUELLE"
NEUESTE="$(ls -1t "$QUELLE"/*.verschluesselt 2>/dev/null | head -1 || true)"
[ -n "$NEUESTE" ] || fehler "Noch kein verschlüsseltes Paket vorhanden (SICHERUNG_KENNWORT gesetzt?)."
# Sicherheitsnetz: ein Paket muss mit der Kennung der Verschlüsselung beginnen, sonst wird es NICHT hinausgegeben
for f in "$QUELLE"/*.verschluesselt; do
  [ "$(head -c 6 "$f")" = "OPSIC1" ] || fehler "$f ist nicht verschlüsselt – Abbruch, nichts wird kopiert."
done
if [ "$PROBE" = 1 ]; then echo "Probe in Ordnung: $(ls -1 "$QUELLE"/*.verschluesselt | wc -l) verschlüsselte Pakete, neuestes $(basename "$NEUESTE")."; exit 0; fi
case "$EXTERN_ZIEL" in
  rclone:*)
    command -v rclone >/dev/null || fehler "rclone ist nicht installiert."
    rclone copy "$QUELLE" "${EXTERN_ZIEL#rclone:}" --include "*.verschluesselt" --checksum
    ZAHL="$(rclone lsf "${EXTERN_ZIEL#rclone:}" --include '*.verschluesselt' | wc -l)"
    ;;
  *:*)
    SSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -i ${EXTERN_SSH_SCHLUESSEL:?EXTERN_SSH_SCHLUESSEL fehlt}"
    rsync -a --checksum --include='*.verschluesselt' --exclude='*' -e "$SSH" "$QUELLE"/ "$EXTERN_ZIEL"/
    ZAHL="$(rsync -a --list-only --include='*.verschluesselt' --exclude='*' -e "$SSH" "$EXTERN_ZIEL"/ | wc -l)"
    ;;
  *)
    mkdir -p "$EXTERN_ZIEL"
    for f in "$QUELLE"/*.verschluesselt; do
      z="$EXTERN_ZIEL/$(basename "$f")"
      if [ ! -f "$z" ] || [ "$(sha256sum "$f" | cut -d' ' -f1)" != "$(sha256sum "$z" | cut -d' ' -f1)" ]; then cp -p -- "$f" "$z.teil" && mv -- "$z.teil" "$z"; fi
    done
    # Aufräumen: nur am lokalen/gemounteten Ziel; Fernziele räumt der Anbieter oder Sie selbst auf
    ls -1t "$EXTERN_ZIEL"/*.verschluesselt 2>/dev/null | tail -n +"$((BEHALTEN+1))" | xargs -r rm -f --
    ZAHL="$(ls -1 "$EXTERN_ZIEL"/*.verschluesselt | wc -l)"
    ;;
esac
# Kontrolle: das neueste Paket muss am Ziel mit gleicher Prüfsumme liegen (nur für lokale/gemountete Ziele prüfbar)
if [ -d "$EXTERN_ZIEL" ]; then
  A="$(sha256sum "$NEUESTE" | cut -d' ' -f1)"; B="$(sha256sum "$EXTERN_ZIEL/$(basename "$NEUESTE")" | cut -d' ' -f1)"
  [ "$A" = "$B" ] || fehler "Prüfsumme des neuesten Pakets am Ziel weicht ab."
fi
date +%s > "${EXTERN_MARKE:-/var/lib/opa-peters/sicherungen/extern_zuletzt}" 2>/dev/null || true
echo "Externe Sicherung fertig: $ZAHL Pakete am Ziel, neuestes $(basename "$NEUESTE")."
