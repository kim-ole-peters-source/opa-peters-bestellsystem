# Einspielplan – das vorhandene System unter bestellung.opapeters.de aktualisieren

Stand: 16.12.2026 · Grundlage: Ihre Aufträge vom 14.12.2026 und 16.12.2026 (ein einziger Update-Befehl).
**Entscheidung:** kein zusätzlicher Testserver, keine dauerhafte Testinstanz, keine neue Subdomain, keine zusätzliche Software.
Es wird ausschließlich Ihr bestehendes System aktualisiert. **Eingespielt wird nur nach Ihrer Freigabe – und nur, wenn Sie sie am Ende selbst eintippen.**

## DER EINE BEFEHL – zwei Eingaben

```
ssh root@31.70.112.12
opa-update
```

Mehr ist nicht nötig. Es gibt keinen Commit zum Abtippen: Freigegeben ist, worauf die **Markierung `freigabe`** bei GitHub zeigt. Sie wird erst gesetzt, **nachdem Sie die Freigabe im Gespräch mit Claude ausdrücklich erteilt haben**. Ist keine Version freigegeben, sagt `opa-update` das und ändert nichts. Ist die freigegebene Version schon eingespielt, sagt es auch das.

Der Befehl macht der Reihe nach (Fortschritt „Schritt n/7“ steht auf dem Bildschirm, alles auf Deutsch):

0. Startet eine **geschützte Sitzung** (tmux): reißt Ihre Verbindung ab, geben Sie danach einfach wieder `opa-update` ein, dann sind Sie wieder mitten im laufenden Update. Das Umschalten wird von einem Verbindungsabbruch nie unterbrochen.
1. Holt die freigegebene Version von GitHub und **das Update-Skript dieser Version** (das Skript ist nie älter als der Stand, den es einspielt). Zeigt, was neu ist.
2. **Prüft die bestehende Einrichtung**, ohne sie zu ändern: Dienst läuft als Benutzer `opa-peters-app`, darf Daten und Sicherungen schreiben, Arbeitsverzeichnis und `DATA_DIR` stimmen, Fingerabdruck der systemd-Dateien wird festgehalten (und am Ende verglichen). **Es wird keine systemd-Datei verändert.**
3. Baut den neuen Stand **neben** dem laufenden auf (feste Paketversionen), mit **Eigentümer und Rechten des jetzigen Programmordners** (der Dienstbenutzer kann dort nichts ändern; `.git` bleibt so geschützt wie bisher).
4. **Datenbankprüfung** der laufenden Datenbanken. Bei einem Fehler wird nichts eingespielt.
5. **Verschlüsselte Sicherung** (zusätzlich zu Ihren eingerichteten Sicherungen; vorhandene Pakete werden nicht angetastet) und **Wiederherstellungsprobe**.
6. **Schlüsselpaket**: nur wenn sich die Schlüssel seit dem letzten Paket geändert haben (oder noch keines existiert), wird ein eigenes Kennwort (20+ Zeichen) abgefragt – dann in den Passwortmanager legen. Sonst keine Frage.
7. **Isolierte Startprobe** auf einer temporären Kopie der Daten, ohne Netzzugang, im Testbetrieb (keine Mails, kein Push); Strukturänderungen, Integrität, „nichts verloren“.
8. **Ihre einzige Bestätigung:** Sie tippen `JA-EINSPIELEN`. Ohne Ihre Eingabe geschieht nichts; versehentlich getippte Pfeiltasten werden ignoriert. Vorbelegte Umgebungsvariablen gelten im Echtbetrieb nicht.
9. Dienst anhalten (ca. 1–2 Minuten Ausfall), letzte Kopie bei stehendem Dienst, Programm umschalten (alter Stand bleibt als Rückweg), Dienst starten.
10. **Funktionsprüfung** des laufenden Dienstes. **Bei jedem Fehler automatischer Rückweg** auf den alten Stand; Daten werden dabei nie zurückgespielt.

Alles, was auf dem Bildschirm steht, wird in `/var/lib/opa-peters/update/lauf_<Zeitpunkt>.log` protokolliert (keine Kennwörter).
Nur prüfen, ohne umzuschalten: `opa-update pruefen`. Zurück (nur Programm, Daten bleiben): `opa-update zurueck`. Stand ansehen: `opa-update status`.
Eine bestimmte Version (nur für Sonderfälle): `opa-update aktualisieren <40-stelliger Commit>`.

**Woher die Version kommt:** aus dem GitHub-Repository (Adresse wird beim ersten Lauf aus den vorhandenen Einstellungen übernommen, nie der Programmordner selbst; sie liegt geschützt in `/var/lib/opa-update-skripte/quelle.txt` und wird nie ausgegeben, falls sie Zugangsdaten enthält).

## Einmalige Einrichtung des Befehls (nur beim ersten Mal nach dieser Umstellung)

Der Befehl `opa-update` ist eine Kopie des Update-Skripts in `/usr/local/sbin`. Die Kopie ersetzt sich bei jedem Lauf durch das Skript der freigegebenen Version. Das **erste Mal** muss das neue Skript von Hand dorthin (Claude nennt Ihnen dann den Block mit der richtigen Kennung):

```bash
U=$(git -C /opt/opa-peters/app.alt -c safe.directory='*' config --get remote.origin.url)
git -C /opt/opa-peters/app -c safe.directory='*' fetch "$U" '+refs/heads/*:refs/remotes/origin/*' '+refs/tags/*:refs/tags/*'
git -C /opt/opa-peters/app -c safe.directory='*' show <COMMIT>:update.sh > /usr/local/sbin/opa-update && chmod 750 /usr/local/sbin/opa-update
```

**Wichtig:** Ich führe nichts auf Ihrem Server aus. Ich nenne Ihnen den Befehl; Sie geben ihn auf dem Server ein. Die Markierung `freigabe` setze ich erst nach Ihrer ausdrücklichen Freigabe (`git tag -f freigabe <Commit>`, `git push -f origin freigabe`).

## Wenn etwas nicht stimmt

* Abbruch **vor** dem Umschalten: nichts wurde verändert. Der Text nennt den Grund; schicken Sie ihn mir.
* Fehler **nach** dem Umschalten: automatischer Rückweg, Meldung „RÜCKWEG: …“. Der fehlgeschlagene Stand bleibt in `app.fehlgeschlagen-<Zeit>` zur Untersuchung.
* Von Hand zurück: `sudo opa-update zurueck` (Konten mit Standortzuordnung sind danach gesperrt, bis wieder eingespielt wird).
* Daten aus der Sicherung zurückspielen (nur im Notfall): `docs/WIEDERHERSTELLUNG.md`.

## Ausführliche Fassung der einzelnen Schritte (bisheriger Plan)

## Die vier Schritte in einem Blick

| # | Schritt | Wer | Ändert das laufende System? | Dauer |
|---|---|---|---|---|
| 1 | Server nur **ansehen** (Bestandsaufnahme) | Sie führen einen Befehl aus, ich werte den Bericht aus | **nein** (rein lesend) | 2 Min. |
| 2 | **Prüfen**: Sicherung, Wiederherstellungsprobe, Schlüsselpaket, Strukturänderung an einer Kopie | Sie führen einen Befehl aus | **nein** | 10–20 Min. |
| 3 | **Ihre Freigabe** (schriftlich im Chat) | Sie | – | – |
| 4 | **Einspielen** + automatische Funktionsprüfung (bei Fehler automatisch zurück) | Sie führen einen Befehl aus | ja, Ausfall ca. 1–2 Min. | 10 Min. |

Alle Befehle lassen sich auf dem Server in **einer** Anmeldung eintippen oder vom MacBook aus mit `ssh` anstoßen. Nirgends müssen Sie Dateien von Hand ändern.

## Schritt 1 – Server ansehen (rein lesend)

Auf dem MacBook, im Terminal (Servername und Benutzer wie bei Ihrer normalen Anmeldung; die Datei `server_pruefung.sh` habe ich Ihnen im Chat geschickt):

```bash
ssh root@IHR-SERVER 'bash -s' < ~/Downloads/server_pruefung.sh > ~/Desktop/server-bericht.txt
```

Das Skript **liest nur**. Es steht keine einzige Zeile darin, die etwas verändert, anlegt, startet oder stoppt. Der Bericht enthält **keine** Kennwörter, Schlüssel, Kundendaten oder Mailinhalte (von Datenbanken nur Tabellennamen und Zeilenzahlen). Bitte kurz überfliegen und mir den Text in den Chat kopieren (oder die Datei hochladen).
Daraus sehe ich: jetziger Programmstand, Python- und Paketversionen, wie der Dienst eingerichtet ist (Benutzer, Startbefehl), Datenbankstruktur, vorhandene Sicherungen, Speicherplatz, Webserver und ob der Server GitHub erreichen kann – also, ob etwas vor dem Einspielen angepasst werden muss. **Erst danach nenne ich Ihnen den freizugebenden Commit.**

## Schritt 2 – Prüfen (ändert nichts)

Den Prüfstand holt sich der Server selbst aus GitHub (die exakt freigegebene Version von `update.sh`; `<COMMIT>` nenne ich Ihnen, 40 Zeichen):

```bash
ssh root@IHR-SERVER
# (Befehl einmalig eingerichtet, siehe oben)
sudo opa-update pruefen <COMMIT>
```

Das Skript fragt einmal nach einem **eigenen Kennwort für das Schlüsselpaket** (20+ Zeichen; in Ihren Passwortmanager legen). Dann läuft vollautomatisch:

1. Voraussetzungen (Dienst läuft, Platz, keine von Hand geänderten Dateien, Commit vollständig und bei GitHub vorhanden).
2. Neuer Stand wird **neben** dem laufenden aufgebaut, mit fest vorgegebenen Paketversionen (`requirements.lock`, nur fertige Pakete, nicht als root, wenn der Dienst einen eigenen Benutzer hat).
3. **Verschlüsselte Datensicherung** und **Wiederherstellungsprobe** (Paket wird entschlüsselt, ausgepackt, beide Datenbanken gelesen, Zählstände verglichen).
4. **Schlüsselpaket** (Lohnschlüssel, Portal-Schlüssel, Push-Schlüssel, Mailzugang) – getrennt verschlüsselt und gegengeprüft.
5. **Strukturänderung an einer temporären Kopie** der gesicherten Daten, ohne Netzzugang (keine Mails, kein Push): Start, Integritätsprüfung, nichts verloren. Die Kopie wird danach gelöscht.

Am Ende steht **„ALLE PRÜFUNGEN BESTANDEN – am laufenden System wurde nichts verändert“** – oder ein klarer Abbruchgrund. Bei einem Abbruch ist nichts passiert; Sie schicken mir den Text.
**Bitte jetzt das Schlüsselpaket auf Ihren Mac kopieren** (Pfad steht in der letzten Zeile):

```bash
scp root@IHR-SERVER:/var/lib/opa-peters/update/schluessel/<Datei> ~/Desktop/
```

## Schritt 3 – Ihre Freigabe

Sie schreiben mir im Chat sinngemäß: *„Einspielen freigegeben, Commit <die ersten 8 Zeichen>.“* Ich nenne vorher die Liste dessen, was sich für Sie ändert (siehe unten). Ohne diese Freigabe wird **nicht** eingespielt – und das Skript verlangt zusätzlich, dass Sie die ersten 8 Zeichen des Commits und das Wort `JA-EINSPIELEN` selbst eintippen.

## Schritt 4 – Einspielen (ca. 10 Minuten, Ausfall 1–2 Minuten)

Am besten außerhalb der Geschäftszeiten (nicht während Standorte bestellen):

```bash
sudo opa-update aktualisieren <COMMIT>
```

Es wiederholt die Prüfungen mit frischer Sicherung, hält den Dienst an, legt eine letzte Kopie bei stehendem Dienst an, schaltet das **Programm** um (die alte Fassung bleibt ganz erhalten), startet, und prüft dann **automatisch**: Seiten antworten, Datenbank in Ordnung, **keine Tabelle hat Zeilen verloren**, keine Programmfehler im Protokoll. **Schlägt etwas fehl, geht das Skript von selbst auf den alten Stand zurück** und sagt es deutlich.

## Danach: Ihre 5-Minuten-Prüfung

1. Im Browser unter der gewohnten Adresse anmelden (Geschäftsführung).
2. **Interne Bestellungen** und **Kundenaufträge** öffnen – die bisherigen Einträge sind da.
3. Ein Standort-Tablet/Handy wie gewohnt anmelden, eine Probebestellung zum Ablegen (oder bestehende ansehen).
4. **Personal**: Arbeitszeiten und – nur mit Berechtigung – Löhne sind wie vorher sichtbar (nichts davon neu berechnet).
5. Wenn Sie eine Standortleitung mit eigenem Konto haben: dort anmelden – sie sieht **nur** ihre Standorte.

## Zurück, falls nötig (nur das Programm, Ihre Daten bleiben)

```bash
sudo opa-update zurueck
```

Das schaltet das **Programm** auf den vorigen Stand. **Alles, was Sie seit dem Einspielen eingegeben haben, bleibt erhalten** (es wird nichts zurückgespielt). Aus Sicherheitsgründen werden dabei Konten mit Standortzuordnung gesperrt, solange der ältere Stand läuft – er würde sie sonst nicht auf ihre Standorte beschränken. Nach dem nächsten Einspielen werden sie automatisch wieder freigegeben. Ein Zurückspielen **der Daten** aus einer Sicherung ist nur im Notfall nötig und steht in `docs/WIEDERHERSTELLUNG.md`.

## Was nach dem Einspielen bewusst noch aus ist

Wie von Ihnen erlaubt, bleibt Folgendes ausgeschaltet, bis die Voraussetzungen erfüllt sind – das Einspielen wartet darauf nicht:

* **Öffentlicher Shop** (`/shop`) – gesperrt; die bisherigen Schnittstellen (Webshop-Bestellannahme mit Signatur) laufen unverändert weiter.
* **Neue Mailfunktionen** (Aufträge per Mail beantworten, Versand) – ohne eingerichtetes Postfach passiert nichts.
* **Push-Benachrichtigungen** – ohne Push-Schlüssel keine; In-App-Meldungen funktionieren.
* **Weitere Unternehmen** – gesperrt (eine Firma); das ist **keine** vollständige Mandantentrennung (Blocker B-6, bleibt offen und wird nicht anders dargestellt).
* **Endgültige Lohnvorbereitung** – nur Vorschau; es wird **nie** Lohn, Steuer oder Sozialversicherung berechnet.
* WordPress und die Mailanbindung der Internetseite werden **nicht angefasst**.

## Ehrlich: was ich nicht prüfen konnte

Auf Ihrem echten Server war ich nie. Das Einspielskript und der Rückweg wurden mit einem **nachgebauten Dienst** (Ersatz für `systemctl`) und künstlichen Daten durchgespielt (`werkzeuge/update_skript_test.py`, 20 Prüfungen: Prüfen ändert nichts, Einspielen, Zurück, ein im Betrieb scheiternder Stand → automatischer Rückweg). Nicht nachgeprüft: echtes `systemd`, der abgeschottete Netzbereich der Migrationsprobe (`unshare`/`ip` fehlten auf dem Entwicklungsrechner – dort greift ersatzweise der Testbetrieb ohne Mail/Push), GitHub-Zugang des Servers, die tatsächliche Python-Version des Servers. Genau dafür ist Schritt 1 da; **Prüfen (Schritt 2) kann nichts beschädigen**.

## Zugriff vom MacBook – was geht und was nicht

* Meine Arbeitsumgebung hat **keinen SSH-Zugang** (Port 22 ist gesperrt, bestätigt gegen mehrere Ziele). Direkt auf den Server komme ich nicht.
* **Möglichkeit A (einfachste, empfohlen):** Sie führen die oben genannten **drei Befehle** selbst aus (ein Lesebefehl, ein Prüfbefehl, nach Freigabe ein Einspielbefehl). Ich werte jeweils die Ausgabe aus.
* **Möglichkeit B:** Eine **lokal auf dem MacBook installierte Claude-Code-Anwendung** kann die `ssh`-Befehle in Ihrem Namen ausführen. Das kann ich von hier aus weder installieren noch prüfen; sie müsste mit Ihrem SSH-Schlüssel arbeiten und jeden Befehl von Ihnen bestätigen lassen. Wenn Sie das möchten, sage ich Ihnen die genauen Schritte – nötig ist es nicht.
* Mindestzugang, den ich sonst bräuchte: **keiner** – alles läuft über Ihre Befehle und die Berichte.
