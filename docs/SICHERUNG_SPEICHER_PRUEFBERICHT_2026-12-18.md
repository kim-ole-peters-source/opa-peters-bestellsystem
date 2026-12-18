# Speicherkorrektur Datensicherung – Prüfstand 18.12.2026

Basis: `d8eeaf02881e884a01e83dd34715aff827015a46` (Abholtage/Kalender). Nicht am Produktivserver installiert.

## Befund
Linux beendete Python-Prozesse des laufenden Dienstes wegen globalen Speichermangels. Eine zuvor erzeugte Sicherungsdatei maß 1.257.440 KB. Die bisherigen Wege zur Sicherung, Wiederherstellungsprobe, Migrationsprobe und zum Download lasen das komplette Archiv in Python-Bytes ein. Fernet-Bytes-Verarbeitung benötigt zusätzliche vollständige Kopien. Die neue Implementierung verarbeitet Dateiblöcke von 1 MiB und behält OPSIC1 (Fernet, AES-128-CBC/PKCS7, HMAC-SHA256, unveränderte Scrypt-Ableitung) bei. Entschlüsselter Inhalt ist erst nach HMAC-Prüfung lesbar; private, namenlose Temporärdateien liegen auf dem Dateisystem der Paketdatei. Bisherige Kennwörter, entschlüsselbare Sicherungen, Sicherheitschecks und Datenbankzählungen bleiben erhalten. Keine Änderung der Aufbewahrungsregeln oder der Auftragslogik.

## Lokaler synthetischer Prüfstand
- 30 Tests der bidirektionalen Kompatibilität mit der bisherigen Fernet-Bytes-API, auch an Blockgrenzen: bestanden.
- 8 Manipulations-/Authentifizierungstests (abgeschnittenes/verändertes Token, falsches Kennwort): bestanden; kein Klartext freigegeben.
- 944 MiB Klartext in 1.258,7 MiB verschlüsselten Daten, Entschlüsselung und Neuverschlüsselung mit anderem Kennwort, SHA256 identisch: bestanden. Prozessadressraum auf 512 MiB begrenzt, gemessener Spitzen-RSS 89,4 MiB. Das ist der isolierte Datei-Test, nicht der gesamte Produktionsdienst.
- Vollständige lokale Webinstanz: verschlüsselte Sicherung, Wiederherstellungsprobe einschließlich beider Datenbanken, Einstellungen und Dateien, HTTP-Download mit Pflicht zur erneuten Passwortbestätigung: bestanden.
- Tatsächlicher `update_helfer.py`: Sicherung, 14 Wiederherstellungsprüfungen, Start der Migrationskopie, HTTP 200 für `/admin/login`, `/login` und `/shop`, beide SQLite-Integritätschecks OK, keine Tabelle/Zeile verloren: bestanden (116 Tabellen, 45 synthetische Zeilen). Keine echte Kundendatei verwendet.

Reproduzierbar mit `python werkzeuge/sicherung_stream_test.py --mib 944` und `LASTTEST_PORT=8788 LASTTEST_SERVERLOG=/tmp/opa-stream-web-server.log python werkzeuge/sicherung_web_test.py`. Linux-Testumgebung, Python 3.12, cryptography 50.0.0. Echte Produktionsdaten, Speicherdruck anderer produktiver Prozesse, der vollständige Shell-Updateablauf auf Strato und iPhone-Safari sind nicht geprüft. Weitere globale OOM-Ursachen sind nicht ausgeschlossen. Vor einem Update Erreichbarkeit, verfügbaren RAM/Swap und freien Plattenplatz kontrollieren. Kein Zwangsupdate oder Überspringen von Backups/Proben. Für den gewachsenen Betrieb RAM-Erweiterung empfohlen.
