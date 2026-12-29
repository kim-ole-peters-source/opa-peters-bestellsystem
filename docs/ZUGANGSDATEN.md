# Zugangsdaten austauschen

**Für den Betreiber. Keine Fachkenntnisse nötig.**
Stand: 08.12.2026 · gehört zu AP02

In dieser Datei stehen **keine** Zugangsdaten und werden auch nie welche
stehen. Sie beschreibt nur, wo welches Geheimnis sitzt und wie Sie es
austauschen.

---

## 1. Warum überhaupt austauschen?

Bei der Bestandsaufnahme in AP01 sind diese Befunde aufgefallen:

| Befund | Was das heißt |
|---|---|
| Die Verwaltung war mit einer fest eingebauten PIN „1234" erreichbar | Jeder, der die Adresse kannte, hätte hereinkommen können |
| Standort-Passwörter lagen im Klartext in `settings.json` | Wer die Datei lesen konnte, kannte alle Passwörter |
| Es gab keine Begrenzung der Fehlversuche | Passwörter ließen sich durchprobieren |
| Es gab keinen Schutz gegen fremde Formulare | Ein untergeschobener Link hätte in Ihrem Namen handeln können |

Alles davon ist in AP02 behoben. Aber: **behoben heißt nicht ungeschehen.**
Ob in der Zeit davor jemand mitgelesen hat, lässt sich im Nachhinein nicht
feststellen – es gab keine Protokollierung, die es zeigen könnte. Deshalb der
Austausch.

### Wie groß ist das Risiko wirklich?

Ehrlich eingeschätzt, ohne Beschönigung und ohne Dramatik:

* Das System ist **nicht** öffentlich verlinkt und hat eine eigene Adresse.
* Es gab aber auch **keine** Begrenzung, keine Protokollierung und bis AP02
  keine Zwei-Faktor-Anmeldung.
* Ich habe **keinen Serverzugang** und kann deshalb nicht in die Protokolle
  des Webservers sehen. Ich kann Ihnen also nicht sagen, ob es Versuche gab.
  Wer Ihnen das ohne Protokolle verspricht, rät.

Mein Rat: Punkt 2 heute, Punkt 3 bis 5 in den nächsten Tagen.

---

## 2. Heute: Standort-Passwörter und Verwaltungs-PIN

**Aufwand: zehn Minuten. Das ist der Punkt mit dem größten Nutzen.**

### 2.1 Verwaltungs-PIN

Die eingebaute PIN „1234" gibt es nicht mehr. Stattdessen:

* Beim ersten Start nach der Aktualisierung schreibt das Programm einen
  **Einrichtungsschlüssel** in sein Protokoll. Den lesen Sie so:
  ```bash
  sudo journalctl -u opa-peters -n 40 | grep -i einrichtung
  ```
* Mit diesem Schlüssel legen Sie unter `/admin/einrichtung` **Ihr eigenes
  Konto** an: Name, Mailadresse, eigenes Passwort.
* Der Schlüssel gilt **einmal**. Danach ist er verbraucht.
* Danach melden Sie sich mit Mailadresse und Passwort an, nicht mehr mit einer
  PIN.

**Nehmen Sie ein Passwort, das Sie nirgendwo sonst benutzen.** Mindestens
zwölf Zeichen. Ein Satz mit Zahlen darin ist leichter zu merken und schwerer
zu erraten als ein kurzes kryptisches Wort.

Danach gleich die **Zwei-Faktor-Anmeldung** einschalten: *Sicherheit →
Zwei-Faktor*. Das ist der Sechs-Ziffern-Code aus einer App auf Ihrem Handy
(Google Authenticator, 1Password, iPhone-Passwörter). Damit ist das Konto
selbst dann geschützt, wenn das Passwort irgendwo durchsickert. Die zehn
Wiederherstellungscodes, die Sie dabei bekommen, drucken Sie aus und legen sie
weg – nicht in dieselbe App.

### 2.2 Standort-Passwörter

Setzen Sie für **jeden** Standort ein neues Passwort:

*Verwaltung → Einstellungen → Standorte → Passwort ändern*

* Für jeden Standort ein **eigenes** Passwort, nicht dasselbe überall.
* Die Standort-Passwörter werden jetzt verschlüsselt gespeichert. Sie können
  sie danach **nicht mehr nachlesen** – auch ich nicht. Das ist Absicht.
  Schreiben Sie sie also auf, bevor Sie sie weggeben.
* Geben Sie sie den Mitarbeitern persönlich oder über einen Kanal, in dem sie
  nicht dauerhaft stehenbleiben.

### 2.3 Notfallzugang

Für den Fall, dass Sie sich selbst aussperren, kann ein Notfallzugang als
Umgebungsvariable `NOTZUGANG_PIN` gesetzt werden. Dazu drei Dinge:

* Er ist **nicht** voreingestellt. Ohne gesetzte Variable gibt es ihn nicht.
* Er muss mindestens 14 Zeichen haben, Groß- und Kleinbuchstaben, Ziffern oder Sonderzeichen mischen und darf keine Wörter wie „Notfall“, „Admin“, „Passwort“ oder Zahlenfolgen enthalten. Schwache Werte werden **nicht angenommen** (der Notfallzugang bleibt dann aus, die Verwaltung weist darauf hin).
* Er darf **nur** drei Dinge: Konten verwalten, Sicherungen verwalten, Geräte
  sperren. Bestellungen, Buchhaltung und Einstellungen sind für ihn
  gesperrt, und jede Nutzung steht im Änderungsprotokoll.

Mein Rat: setzen Sie ihn, aber mit einem langen Wert, und legen Sie den in den
Passwortspeicher. Er ist Ihre Rückversicherung, nicht Ihr Alltagszugang.

---

## 3. Diese Woche: das App-Geheimnis

`APP_SECRET` ist der Schlüssel, mit dem Anmeldungen und Formulare unterschrieben
werden. Wird er ausgetauscht, werden alle Anmeldungen ungültig – alle müssen
sich einmal neu anmelden. Daten gehen nicht verloren.

Austauschen lohnt sich, wenn der Wert bisher in einer Datei stand, die auch
andere lesen konnten.

```bash
# neuen Wert erzeugen
openssl rand -hex 32
```

Den Wert in die Dienstdatei eintragen (`Environment=APP_SECRET=...` in
`/etc/systemd/system/opa-peters.service` oder in die dort eingebundene
Umgebungsdatei), dann:

```bash
sudo systemctl daemon-reload
sudo systemctl restart opa-peters
```

**Wichtig:** Den alten Wert vorher in den Passwortspeicher, nicht löschen.
Falls etwas schiefgeht, kommen Sie damit zurück.

---

## 4. Diese Woche: Mailzugang

> **Seit 29.12.2026:** Die Seite *Buchhaltung → Mailzugänge* gibt es nicht mehr, Schritt 2 entfällt. Mailkonten werden auf dem Server mit `mailkonten_einrichten.sh` gepflegt.

Betrifft das STRATO-Postfach, aus dem die Buchhaltung Belege abholt, und das
Postfach, über das die Tagesmail verschickt wird.

1. Bei STRATO im Kundenbereich das Passwort des betroffenen Postfachs ändern.
2. Den neuen Wert in der Verwaltung unter *Buchhaltung → Mailzugänge*
   eintragen – dort wird er verschlüsselt gespeichert, nicht im Klartext.
3. Den Wert für den Versand (`SMTP_PASSWORT`) in der Dienstdatei ändern, dann
   `daemon-reload` und `restart` wie oben.
4. Nachsehen, ob die Tagesmail am nächsten Tag ankommt, und ob die Buchhaltung
   neue Belege abholt.

**Bitte in dieser Reihenfolge.** Ändern Sie es erst bei STRATO und dann
nirgends nach, holt das System nichts mehr ab und meldet Anmeldefehler.

---

## 5. Diese Woche: Webshop-Schnittstelle und Cockpit-Zugang

Zwei Geheimnisse, mit denen andere Programme beim Bestellsystem anklopfen:

| Variable | Wofür |
|---|---|
| `WEBSHOP_SECRET` | Unterschrift der Meldungen von der WordPress-Seite |
| `COCKPIT_API_TOKEN` | Zugang für die Cockpit-Abfragen |

Beide austauschen heißt: **beide Seiten gleichzeitig** umstellen. Sonst
nimmt die eine Seite die Meldungen der anderen nicht mehr an.

```bash
openssl rand -hex 32
```

1. Neuen Wert erzeugen.
2. Im Bestellsystem in die Dienstdatei eintragen, `daemon-reload`, `restart`.
3. **Sofort danach** denselben Wert auf der WordPress-Seite beim OP-Connector
   eintragen (beziehungsweise im Cockpit).
4. Eine Testbestellung über den Webshop durchschicken und nachsehen, ob sie
   ankommt.

Planen Sie das für eine ruhige Stunde ein, nicht mittags.

---

## 6. Diese Woche: Kennwort der Sicherungen

Das Kennwort, mit dem die heruntergeladenen Sicherungen verschlüsselt werden,
und das Kennwort des Schlüsselpakets (siehe `docs/WIEDERHERSTELLUNG.md`,
Abschnitt 4.2).

* Das Kennwort für die Sicherungen (`SICHERUNG_KENNWORT`) ist **Pflicht**: ohne ein gültiges Kennwort (mindestens 14 Zeichen, nicht schwach) wird gar nicht gesichert, damit nie etwas unverschlüsselt auf der Platte oder am zweiten Ort landet. Das Kennwort für heruntergeladene Pakete und das Schlüsselpaket muss mindestens 12 Zeichen haben.
* Beide gehören in den Passwortspeicher – **nicht** in dieselbe Ablage wie
  die Sicherungen selbst. Ein Paket und sein Kennwort im gleichen Ordner sind
  zusammen so sicher wie ein unverschlüsseltes Paket.
* Nach dem Ändern: eine neue Sicherung anlegen und einmal mit dem neuen
  Kennwort öffnen. Ein Kennwort, das nie geprüft wurde, ist kein Kennwort.

---

## 7. Checkliste

```
[ ] eigenes Verwaltungskonto über den Einrichtungsschlüssel angelegt
[ ] Zwei-Faktor-Anmeldung eingeschaltet, Wiederherstellungscodes ausgedruckt
[ ] Standort-Passwörter neu gesetzt, je Standort ein eigenes
[ ] Notfallzugang gesetzt und im Passwortspeicher abgelegt
[ ] APP_SECRET ausgetauscht
[ ] Mailpasswort bei STRATO geändert und im System nachgetragen
[ ] WEBSHOP_SECRET auf beiden Seiten getauscht, Testbestellung geprüft
[ ] COCKPIT_API_TOKEN getauscht
[ ] Kennwörter für Sicherung und Schlüsselpaket gesetzt und einmal geprüft
[ ] Schlüsselpaket heruntergeladen und an zwei Orten außerhalb des Servers
```

---

## 8. Was nicht in Git gehört

Zur Sicherheit noch einmal ausdrücklich: Keiner der oben genannten Werte darf
jemals in das Repository, in eine Nachricht an mich oder in einen Chat. Die
Dateien `settings.json`, `app_secret`, `zugang.key` und die Datenbanken sind
durch `.gitignore` ausgeschlossen – aber das schützt sie nur vor Git, nicht
vor einem versehentlichen Kopieren.

Wenn Sie mir etwas zeigen müssen, schwärzen Sie den Wert und schreiben nur,
**wo** er steht.

---

## 9. Neu: öffentliche Serveradresse und Dateirechte

* **`PUBLIC_BASE_URL`** – die öffentliche Adresse, zum Beispiel `https://bestellung.opapeters.de`, als Umgebungsvariable des Dienstes. Sie ist kein Geheimnis. Mit ihr vergleicht die Anwendung die Herkunft von Formularen (Schutz vor fremden Seiten). Ohne sie gilt allein das Sicherheitsmerkmal im Formular; die Verwaltung weist dann darauf hin. Regulär anmelden kann man in beiden Fällen.
* **Dateirechte:** `settings.json`, beide Datenbanken, der Sicherungsordner und alle Pakete sind nur für den Dienstbenutzer lesbar (0600/0700). Das schützt vor anderen Benutzern des Servers, **nicht** vor einem Zugriff über den Dienst selbst und ersetzt keine Verschlüsselung. Pakete sind deshalb zusätzlich verschlüsselt.
* Heute noch **nicht** verschlüsselt, nur durch Rechte geschützt: die Kopien von `update.sh` (S14) und die Sicherheitskopie des Buchhaltungsmoduls beim Leeren (S13) – siehe `AP01_BESTANDSAUFNAHME.md` Abschnitt 10.


## Bestellabgleich (21.12.2026)
Kein neues Geheimnis: Der Abgleich benutzt den vorhandenen Webshop-Schlüssel (`WEBSHOP_SECRET` in der Zentrale, `op_uebergabe_geheimnis()` auf der Webseite). Wird er ausgetauscht, auf **beiden** Seiten gleichzeitig. Neue, nicht geheime Einstellungen: `WORDPRESS_ABGLEICH_URL`, `OP_ABGLEICH_MINUTEN`, `OP_MAIL_MAX_MB`, `OP_WARN_*`, `OP_SCHWER_RAM_FREI_MB`, `OP_UPDATE_RAM_MIN_MB`.

## Bestell-PINs und APP_SECRET (AP05)
Die Bestell-PINs der Mitarbeiter werden mit einem aus `APP_SECRET` abgeleiteten Schlüssel geprüft. **Wird `APP_SECRET` ausgetauscht, gelten alle Bestell-PINs nicht mehr.** Danach: Verwaltung › Bestellungen › Bestell-PINs › „Alte PINs verwerfen“, dann jeder Person eine neue PIN geben. Bis dahin kann an den Standorten nicht bestellt werden (kein Ausweg über den Namen). Vor dem Austausch also einen ruhigen Zeitpunkt wählen.


## Onlineshop (AP06)
Der öffentliche Shop braucht **keine neuen Geheimnisse**: Formularmarken werden mit `APP_SECRET` signiert (Wechsel macht offene Marken ungültig, Kundinnen laden die Seite dann neu). Die bestehende WordPress-Schnittstelle nutzt weiter `WEBSHOP_SECRET`.

### Offener Zugang Z3 – WordPress (nicht vorhanden)
Gelesen werden konnte nur über den WordPress.com-Lesezugang: Website, Plugin-Liste, Beitragsarten, Produkt- und Gerätetitel. **Nicht lesbar und deshalb nicht übernommen:** Preise und WooCommerce-Einstellungen, Plugin-Code des Reservierungssystems (Regeln, Bestände, Kapazitäten), Gerätebelegung, Zahlungseinstellungen. Benötigt vom Betreiber: (a) Export der Produkte mit Preisen (CSV), (b) Plugin-Ordner „OPA PETERS Bestell- & Reservierungssystem" oder dessen Regeln, (c) Entscheidung über Einbettung (Link/Rahmen) und Zeitpunkt der Umschaltung. Es wurde nichts an der Live-Seite geändert.

## Z4 – Postfach für Kundenaufträge (AP07)
**Einfachster Weg (ab Zweig `mail-automatik`):** auf dem Server `sudo bash /opt/opa-peters/app/mailkonten_einrichten.sh` – fragt die Passwörter für bestellung@, info@ und b2b@opapeters.de ab, prüft sie bei STRATO und schreibt alles Folgende selbst. Die vorherige Datei bleibt als `mail_konten.json.vorher-<Zeit>` daneben (enthält Passwörter, Rechte 600; nach erfolgreichem Test löschen).

Pfad in der Umgebungsvariable `OP_MAIL_KONTEN_DATEI`; Datei im JSON-Format mit `imap_host`, `imap_port`, `smtp_host`, `smtp_port`, `benutzer`, `passwort`, `absender`, optional `gesendet_ordner`, `smtp_legt_ab`. Dateirechte **600** (sonst verweigert das Programm das Lesen). Niemals im Repository, im Chat oder in Berichten. Ohne Datei bleibt der Mailabruf aus; unter `TEST_MODUS=1` gibt es nie eine echte Verbindung.

**Richtigstellung 17.12.2026 (Abgleich mit `mailbasis.konten_laden`):** Die Felder stehen nicht direkt oben in der Datei, sondern unter einem Kontonamen; das Programm nimmt das erste Konto. Beispiel (Platzhalter, keine echten Werte):

```json
{"kunden": {"imap_host": "imap.strato.de", "imap_port": 993, "smtp_host": "smtp.strato.de", "smtp_port": 465,
            "benutzer": "<Postfachadresse>", "passwort": "<Passwort>", "absender": "<Postfachadresse>"}}
```

Optional je Konto: `"gesendet_ordner"` (Name des Gesendet-Ordners im Postfach, Standard `Sent`; bei STRATO heißt er meist `Gesendete Objekte` – im Webmail nachsehen) und `"unternehmen_id"` (nur solange in *Einstellungen → Mailkonten* noch nichts gespeichert ist: zu welchem Unternehmen die Mails des ersten Kontos gehören, Standard: Stammunternehmen). **Mehrere Konten** stehen nebeneinander unter eigenen Namen in derselben Datei (z. B. `"kunden": {…}, "rechnungen": {…}`); welches wofür benutzt wird, wählt man danach in der Verwaltung unter *Einstellungen → Mailkonten* – für jede Mailart (Kundenkommunikation, Tagesmail, Zeiten-Export, Monatserinnerung, Beleg anfordern) und jedes Abholpostfach. Ein Konto, das auch senden soll, braucht `smtp_host`, `smtp_port`, `benutzer`, `passwort` (optional `absender`, z. B. `"Opa Peters <info@opapeters.de>"`). Der Server-Versand aus `mail.env` bleibt die Voreinstellung. **Automatischer Abruf (ab Zweig `mail-automatik`):** alle 15 Minuten; anderer Abstand mit `Environment=OP_MAIL_ABRUF_MINUTEN=<Minuten>` (mindestens 5, `0` = aus).

Die Datei muss dem Dienstbenutzer (`opa-peters-app`) gehören, Rechte 600, und der Dienst braucht `Environment=OP_MAIL_KONTEN_DATEI=<Pfad>` (z. B. als systemd-Ergänzungsdatei). `/etc/opa-peters/mail.env` (aus `mail_einrichten.sh`) ist davon getrennt und gilt nur für die älteren Benachrichtigungsmails.


## Personalschlüssel `personal.key` (AP11)

Verschlüsselt die Vergütungsbeträge (Stundenlohn, Monatsgehalt). Liegt im Datenordner (oder unter `PERSONAL_SCHLUESSEL_DATEI`), Dateirechte 600, **nicht in Git, nicht in der Sicherung, nicht in Berichten oder Exporten**. Bitte getrennt sichern (siehe `WIEDERHERSTELLUNG.md`, Abschnitt 8). Ein Austausch des Schlüssels ist nicht vorgesehen (die vorhandenen Beträge müssten neu verschlüsselt werden); bei Verdacht auf Verlust bitte melden.

## Push-Schlüssel (VAPID, AP12)

Für echtes Web-Push braucht der Server ein Schlüsselpaar: `PUSH_VAPID_PUBLIC_KEY_FILE` und `PUSH_VAPID_PRIVATE_KEY_FILE` (Standard `/etc/opa-peters/push_public.pem` / `push_private.pem`, Dateirechte nur für den Dienst) und `PUSH_CONTACT_EMAIL`. Der private Schlüssel gehört **nicht** ins Repository und nicht in Berichte; getrennt sichern. Geht er verloren, müssen alle Geräte Push einmal neu aktivieren. Ohne Schlüssel bleibt Push aus, alles andere funktioniert.

## AP13 – Ergänzung (14.12.2026)

| Geheimnis | Ort | Hinweis |
|---|---|---|
| Testinstanz: `APP_SECRET`, `SICHERUNG_KENNWORT` | `/etc/opa-peters-test/test.env` (root, 600) | zufällig bei der Einrichtung erzeugt, **nur** für die Testinstanz; nie Produktivwerte verwenden |
| Deploy-Schlüssel für GitHub (nur lesend) | `/srv/opa-peters-test/home/.ssh/` (Benutzer `opatest`) | der **öffentliche** Teil wird bei GitHub als „Deploy key“ ohne Schreibrecht eingetragen |
| Ziel der externen Sicherung | `/etc/opa-peters/extern.env` (600) und optional `/etc/opa-peters/extern_ed25519` | Zugangsdaten nie ins Repository; Schlüssel nur für diesen Zweck |
| Push-Schlüssel, Mailzugang | `/etc/opa-peters/push_*.pem`, `mail.env` | seit AP13 im **getrennten Schlüsselpaket** (nicht in den Datensicherungen) |


## Abschluss (14.12.2026) – Einspielwerkzeuge

* `update.sh` liest die **Umgebung des laufenden Dienstes** (`/proc/<PID>/environ`) in eine Datei mit Rechten 600 in einem frischen, nur für den Dienstbenutzer lesbaren Temp-Ordner und löscht sie am Ende. Werte werden nie ausgegeben oder gespeichert.
* **Neues Geheimnis:** das Kennwort des Schlüsselpakets – wird beim Prüfen/Einspielen eingegeben (nicht gespeichert, nicht in Protokollen), bitte im Passwortmanager ablegen. Ohne dieses Kennwort ist das Schlüsselpaket nicht lesbar.
* `werkzeuge/server_pruefung.sh` gibt nur Variablennamen (Werte nur für PORT, HOST, DATA_DIR, PUBLIC_BASE_URL, TEST_MODUS), Dateinamen, Rechte und Größen aus; Git-Adressen werden von Zugangsdaten bereinigt.
* Die Migrationsprobe kopiert **nur** `personal.key` und `app_secret` in die temporäre Kopie (nicht `zugang.key`, nicht Push-/Mailschlüssel), startet ohne Netzzugang bzw. im Testbetrieb und löscht alles danach.

## PIN-Anzeige (AP13)
Die Bestell-/Zeit-PINs sind für die Verwaltung einsehbar (verschlüsselt, Schlüssel aus `APP_SECRET`). Geht `APP_SECRET` verloren oder wird es getauscht, sind sie – wie die Prüfwerte – unbrauchbar und müssen neu vergeben werden.
