# Technische Dokumentation (kurz)

Stand: 14.12.2026 · AP13. Ergänzt `ARCHITEKTUR.md`, `WIEDERHERSTELLUNG.md`, `ZUGANGSDATEN.md`, `TESTUMGEBUNG.md`.

## Installation (Ist-Stand)
Python 3 (Standardbibliothek; für Push zusätzlich `pywebpush`, `cryptography`, für Bilder `Pillow`), SQLite, kein Build. Code `/opt/opa-peters/app`, Daten `/var/lib/opa-peters`, Konfiguration `/etc/opa-peters`. Dienst `opa-peters`. **Auf dem Server nicht verifiziert (kein Zugang).**

## Updates
`cd /opt/opa-peters/app && ./update.sh` (Sicherung → neuer Stand → Prüfung → Neustart); `./update.sh zurueck` setzt nur das Programm zurück, Daten bleiben. Nie Dateien von Hand kopieren. Entwicklungsstand: `sudo ./testumgebung.sh stand <zweig>`.

## Rechte
Rollen in `sicherheit.ROLLEN_RECHTE`; je Person Zusatz-/Entzugsrechte. Seitenrechte: Fachmodule (`rechte_fuer`), ältere Seiten zentral in `zugriffsstandorte.ALTSEITEN_RECHTE` (Aufruf und Aktion, ab AP13). **Standortzuordnung** je Konto in `sich_benutzer_standorte`; Markierungen `standort:beschraenkt`/`standort:<id>`; Standortleitung ohne Zuordnung = nichts Standortbezogenes. Rechte werden je Anfrage einmal berechnet. Sitzungen abgeschalteter Konten sind sofort ungültig.

## Sicherung / Wiederherstellung
Verschlüsselt (Sicherungskennwort). Nicht im Archiv: `personal.key`, `buchhaltung/zugang.key`, `app_secret` (Schlüsselsicherung getrennt). Konfiguration unter `/etc/opa-peters` getrennt sichern. Ablauf und Fälle: `WIEDERHERSTELLUNG.md`. Vor jedem Einspielen: `werkzeuge/verlustvorschau.py`.

## Serverkonfiguration (Umgebungsvariablen)
`DATA_DIR`, `APP_SECRET`/Datei, `PUSH_VAPID_PUBLIC_KEY_FILE`, `PUSH_VAPID_PRIVATE_KEY_FILE`, `PUSH_CONTACT_EMAIL`, `PERSONAL_SCHLUESSEL_DATEI`, `TEST_MODUS=1` (nur Testinstanz: kein Mail, kein Push). Details: `ZUGANGSDATEN.md`.

## WordPress-Anbindung
Nur Lesen bisher. Der neue Shop (`/shop`, `/api/shop/*`) ist ausgeschaltet. Reservierung liegt (vermutlich) im WordPress-Plugin „OPA PETERS Bestell- & Reservierungssystem“; Umstellungsplan `AP06_UMSTELLUNGSPLAN_BUCHUNG.md`, Export `ANLEITUNG_WORDPRESS_EXPORT.md`. Keine Änderung am Live-System ohne gesonderte Freigabe.

## E-Mail-Anbindung
STRATO-Postfächer (IMAP/SMTP). Zugangsdaten verschlüsselt in der Buchhaltungs-/Mailkonfiguration (`zugang.key`), Eingabe in der Verwaltung. Duplikatschutz über Nachrichtenkennung; Anhänge in `ablage`. Ohne Zugangsdaten läuft nichts ab.

## Push
Web-Push mit VAPID. Schlüssel erzeugen: `sudo python3 werkzeuge/vapid_schluessel_erzeugen.py` (überschreibt nie). Nur Adressen von Google/Mozilla/Apple/Microsoft; Prüfung vor jedem Senden (kein Weiterleiten, Zeitlimit). Texte neutral. Details und Gerätegrenzen: `AP12_ABSCHLUSS.md` §2.

## Werkzeuge AP13
`werkzeuge/ap13test_web.py` (Standortrechte, Push, Eingabeprüfung, Altseiten), `ap13_zugangspruefung.py` (alle Adressen ohne/mit unzureichendem Konto), `ap13_messung.py --code <Ordner>` (Vorher/Nachher), `vapid_schluessel_erzeugen.py`.
