# Geschützte Entwicklungsinstanz – Anleitung für den Betreiber

> **ENTFÄLLT – Entscheidung des Betreibers vom 14.12.2026 (Abschlussauftrag):** Es gibt **keinen zusätzlichen Testserver, keine dauerhaft laufende Testinstanz,
> keine neue Subdomain und keine zusätzliche Software.** Diese Anleitung wird **nicht ausgeführt** und ist nur noch als Archiv und Referenz vorhanden
> (`testumgebung.sh`, `werkzeuge/test_update_wrapper.sh` und die Update-Wunschfunktion der Seite *System* bleiben unverändert im Repository, werden aber nicht eingerichtet; nichts wird gelöscht).
> Geprüft wird stattdessen **vor dem Einspielen** durch `update.sh pruefen` (verschlüsselte Sicherung, Wiederherstellungsprobe, Strukturänderung an einer temporären Kopie, ohne Netzzugang).
> Maßgeblich ist jetzt **`docs/EINSPIELPLAN.md`**.

Stand: 14.12.2026 · Gilt für `testumgebung.sh` ab Arbeitspaket 13 (Nachbesserung). **Auf einem echten Server bisher nicht ausgeführt** – die
Abläufe wurden nur auf dem Entwicklungsrechner mit Platzhaltern für `systemctl` und `pip` geprobt (siehe Abschnitt 8).

## 1. Kurz: was Sie tun müssen (einmalig, ca. 15 Minuten, Terminal auf dem MacBook)

Sie brauchen den Zugang `root` (oder einen Benutzer mit `sudo`) auf dem Server von `bestellung.opapeters.de` und Ihre Zugangsdaten bei GitHub.

1. **Zwei Dateien auf den Server kopieren** (im Ordner des Projekts auf Ihrem Mac):
   ```bash
   scp testumgebung.sh werkzeuge/test_update_wrapper.sh root@<server>:/root/
   ```
2. **Einrichten** (läuft nur, wenn es darf; ändert nichts am Produktivsystem):
   ```bash
   ssh root@<server> 'bash /root/testumgebung.sh einrichten'
   ```
   Beim ersten Mal bricht das Skript am Ende mit **Code 2** ab und zeigt einen **öffentlichen Schlüssel** („Deploy-Schlüssel“, beginnt mit `ssh-ed25519`).
3. **Schlüssel bei GitHub eintragen:** Repository → *Settings* → *Deploy keys* → *Add deploy key* → Schlüssel einfügen → **„Allow write access“ NICHT anhaken** → speichern.
4. **Nochmal einrichten** (jetzt läuft es durch):
   ```bash
   ssh root@<server> 'bash /root/testumgebung.sh einrichten && bash /root/testumgebung.sh kuenstlich && bash /root/testumgebung.sh pruefen'
   ```
   `pruefen` muss mit „alles in Ordnung“ enden. Wenn nicht: den Text an mich schicken (enthält keine Geheimnisse).
5. **Im Browser öffnen** (der Tunnel bleibt offen, solange das Terminalfenster läuft):
   ```bash
   ssh -L 8099:127.0.0.1:8099 root@<server>
   ```
   dann im Browser: **http://localhost:8099** – oben steht das Band „TESTBETRIEB – nicht die echten Daten“. Die Zugangsdaten des Test-Chefkontos stehen nach `kuenstlich` im Terminal.

Warum so? Die Instanz hört bewusst **nur auf dem Server selbst** (127.0.0.1). Der Tunnel macht sie nur für Sie sichtbar: keine DNS-Änderung, keine
öffentliche Adresse, keine Zertifikate, nichts, was jemand anderes erreichen könnte.

**Eigene Adresse (später, optional):** Für `https://zentrale-test.opapeters.de` (laut Prüfung vom 14.12.2026 **frei**: kein Eintrag außer dem üblichen
Mail-Platzhalter; `bestellung.opapeters.de` zeigt auf 31.70.112.12, die Internetseite auf einen anderen Server) bräuchte es einen A-Eintrag auf 31.70.112.12,
einen Webserver als Vorschaltung mit HTTPS und **Passwortschutz davor**. Ob auf dem Server ein Webserver läuft, ist mir unbekannt. Das mache ich erst nach Ihrer Freigabe.

## 2. Was `einrichten` tut (und was nicht)

| Es tut | Es tut **nicht** |
|---|---|
| legt den Systembenutzer `opatest` an (kein Login, keine Rechte sonst) | ändert den Produktivdienst, `/opt/opa-peters`, `/var/lib/opa-peters`, `/etc/opa-peters` |
| legt `/srv/opa-peters-test/{app,venv,daten,home}` an, alles gehört `opatest` | liest Produktivdaten oder -schlüssel (der Dienst darf sie technisch nicht einmal sehen) |
| erzeugt **zufällige** Geheimnisse nur für die Testinstanz (`/etc/opa-peters-test/test.env`, nur root lesbar) | verwendet Produktivgeheimnisse, Mail- oder Push-Zugänge |
| holt den Programmcode aus GitHub über den **schreibgeschützten** Deploy-Schlüssel, geprüft gegen den bekannten Fingerabdruck von github.com | führt GitHub-Code als root aus (Installation und Start laufen als `opatest`) |
| installiert Python-Pakete **ohne root**, nur fertige Pakete (`--only-binary`) | lässt Pakete beim Installieren Programmcode ausführen |
| richtet einen **stark eingeschränkten** Dienst ein: kein Netz außer dem eigenen Rechner, nur der eigene Datenordner beschreibbar, kein Zugriff auf `/var/lib/opa-peters`, `/opt/opa-peters`, `/etc/opa-peters`, `/root`, `/home` | gibt Rechte für alle Unterbefehle per `sudo` aus der Hand |
| startet mit `TEST_MODUS=1`: Hinweisband, **keine Mails, kein Push, keine Schnittstellen** | |

Unterbefehle: `einrichten`, `pruefen`, `kuenstlich` (vollständig künstliche Testdaten, Regelfall), `start`, `stop`, `status`, `entfernen`.
Echte Daten in die Testinstanz zu übernehmen gibt es **nicht mehr** (früher `daten`/`stand`): das war ein Risiko und wird nicht gebraucht.

`pruefen` kontrolliert selbst: Benutzer ohne Login, Dienst läuft nicht als root, Netz gesperrt, Produktivordner unlesbar, Geheimdatei nur für root,
keine Produktivgeheimnisse in der Testumgebung, Hinweisband sichtbar, kein Mailversand.

## 3. Aktualisieren der Testinstanz (ohne beliebige Befehle)

Auf der Seite **Verwaltung → System** (nur in der Testinstanz) sehen Sie: Programmversion, GitHub-Stand (Prüfnummer), Arbeitspaket, Betriebsart
(Test/Produktiv) und das letzte erfolgreiche Update. Dort können Sie einen **bestimmten Stand** (volle Prüfnummer von 40 Zeichen) anfordern oder
„zurück“ wählen. Die Webseite führt **nichts** aus: sie schreibt nur einen Wunsch in eine Datei. Ein getrennter Hilfsdienst (root-eigenes Skript
`/usr/local/sbin/opa-test-update`) prüft den Wunsch streng und tut dann, als Benutzer `opatest`:
Sicherung → Stand aus GitHub holen (nur wenn er auf einem Zweig des Repositories liegt) → Pakete → Syntaxprüfung → Neustart → Funktionsprobe
(Anmeldeseite muss „TEST“ zeigen) → bei **jedem** Fehler automatisch zurück auf den vorherigen Stand.
Auf der Produktivinstanz zeigt die Seite nur Informationen, kein Formular.

## 4. Was die Testinstanz garantiert nicht kann
Echte Mails, echtes Push, WordPress-Schnittstelle, echte Kundendaten, Zahlungen. Alles Weitere steht in `docs/AP13_ABSCHLUSS.md`.

## 5. Wieder loswerden
`bash /root/testumgebung.sh entfernen` entfernt Dienst, Benutzer, Ordner und Konfiguration der Testinstanz. Das Produktivsystem bleibt unberührt.

## 6. Prüfung der vorhandenen Produktiv-Skripte (nicht geändert)
Befunde (nur dokumentiert; Änderungen am laufenden System nur mit Ihrer Freigabe):
- `update.sh` läuft als root und führt `git pull` und `pip install -r requirements.txt` als root aus (ungepinnte, nicht hash-geprüfte Pakete: ein manipuliertes Paket könnte beim Installieren als root Code ausführen). Empfehlung: Abhängigkeiten als eigener Benutzer installieren, Versionen festschreiben.
- `update.sh` zieht den Zweig, der gerade ausgecheckt ist; es gibt keine Liste freigegebener Stände. Empfehlung: nur auf eine freigegebene Prüfnummer wechseln.
- `update.sh zurueck` ersetzt die Datenbank nicht (bewusst: nichts Neues geht verloren). Gut. Die Folgen sind in `docs/WIEDERHERSTELLUNG.md` Abschnitt 10 beschrieben und mit `werkzeuge/ap13_rueckrollen.py` getestet.
- Datensicherungen enthalten `settings.json` (Rechte 600 – in Ordnung), aber **keine** Schlüssel (richtig, getrennt über das Schlüsselpaket).
- `mail_einrichten.sh` legt das Mailkennwort nur für root lesbar ab (in Ordnung).
- `/etc/opa-peters` (Mailzugang, Push-Schlüssel) ist in **keiner** Datensicherung – deshalb jetzt Teil des getrennten Schlüsselpakets (siehe `WIEDERHERSTELLUNG.md`).

## 7. Versionsanzeige
Die Seite *System* zeigt dieselben Angaben auch auf dem Produktivsystem (nur lesend), sobald dieser Stand dort eingespielt ist.

## 8. Was geprobt wurde und was nicht
Geprobt (Entwicklungsrechner, Platzhalter für `systemctl`/`pip`, echte Programme `runuser`, `git`, `flock`): gültiges Update; kaputtes Programm → automatisch zurück;
fehlgeschlagene Funktionsprobe → zurück; Einschleusversuche (Shell-Zeichen, Nicht-Hex) abgewiesen; unbekannter oder auf keinem Zweig liegender Stand abgewiesen;
verlinkte Wunschdatei ignoriert; Rechte der Statusdateien 600. Von `systemd-analyze verify` wurden alle Schutzoptionen erkannt.
**Nicht geprobt:** echtes `systemd`, echtes STRATO, echter GitHub-Zugriff mit Deploy-Schlüssel, `pruefen` auf einem echten Server.
