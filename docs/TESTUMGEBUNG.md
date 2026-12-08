# Testumgebung einrichten

**Für den Betreiber. Keine Fachkenntnisse nötig.**
Stand: 08.12.2026 · gehört zu AP02

Hier richten Sie eine zweite, geschützte Fassung des Bestellsystems auf
demselben STRATO-Server ein. Dort probieren wir Änderungen aus, bevor sie in
den Betrieb gehen.

**Das ist kein zweites Bestellsystem.** Es ist dieselbe Software, nur mit
eigenen, unkenntlich gemachten Daten und ohne Verbindung nach außen. Wenn die
Testfassung Unsinn macht, merkt davon niemand etwas.

---

## 1. Was Sie brauchen

* Zugang zu Ihrem STRATO-Server über SSH – dasselbe Fenster, in dem Sie
  sonst `./update.sh` aufrufen.
* Etwa 15 Minuten.
* Etwa 1 GB freien Speicherplatz.

Sie brauchen **nicht**: eine neue Domain, ein neues Zertifikat, ein zweites
Postfach, zusätzliche Kosten. Es entstehen keine laufenden Kosten.

---

## 2. Was die Einrichtung tut – und was sie nicht tut

| Sie tut | Sie tut **nicht** |
|---|---|
| legt eine **eigene Arbeitskopie** des Programms an, geklont direkt aus GitHub | sie fasst `/opt/opa-peters/app` nicht an |
| legt einen eigenen Datenordner an | sie schreibt nicht in `/var/lib/opa-peters` |
| richtet einen zweiten Dienst auf Port 8099 ein, nur lokal erreichbar | sie ändert den Produktivdienst nicht |
| kopiert Produktivdaten konsistent und macht sie unkenntlich | sie überträgt keine Dokumente, Belege, Bilder oder Schlüssel |

**Der Produktivbetrieb läuft während der ganzen Einrichtung weiter.** Kein
Neustart, kein `git pull`, kein Umschalten – der laufende Stand bleibt genau
wie er ist. Die Repository-Adresse wird aus den vorhandenen Einstellungen nur
**gelesen**.

---

## 3. Einmalige Einrichtung

Melden Sie sich per SSH am Server an und geben Sie ein:

```bash
cd /opt/opa-peters/app
sudo ./testumgebung.sh einrichten
```

Das Skript geht fünf Schritte durch und sagt bei jedem, was es tut:

1. Arbeitskopie aus GitHub holen → `/opt/opa-peters/test`
2. Python-Umgebung anlegen
3. Datenordner anlegen → `/var/lib/opa-peters-test`
4. Zweiten Dienst einrichten → `opa-peters-test`
5. Dienst starten

Am Ende steht, dass die Testfassung läuft, und unter welcher Adresse.

**Wenn etwas schiefgeht:** Das Skript bricht ab und sagt, bei welchem Schritt.
Der Produktivbetrieb ist davon nicht betroffen – es wurde ja nichts an ihm
geändert. Schicken Sie mir die letzten Zeilen der Ausgabe.

---

## 4. Testdaten

**Regelfall: vollständig künstliche Testdaten.** Es wird nichts aus dem Betrieb gelesen:

```bash
sudo ./testumgebung.sh kuenstlich
```

**Nur wenn es fachlich nötig ist:** Betriebsdaten anonymisiert übernehmen (siehe unten). Die Anonymisierung ersetzt jetzt **alles**, was nicht ausdrücklich als unbedenklich geführt ist, und prüft sich anschließend selbst, auch gegen Muster wie Mailadressen, IBAN und Telefonnummern.

### 4.1 Betriebsdaten anonymisiert übernehmen

```bash
sudo ./testumgebung.sh daten
```

Das holt die Produktivdaten herüber und macht sie unkenntlich. Dabei:

* **Mitkopiert und unkenntlich gemacht:** Namen, Mailadressen, Adressen,
  Telefonnummern, Notizen, Freitexte, Bemerkungen, Betreffzeilen und
  gespeicherte Mailinhalte in beiden Datenbanken.
* **Vollständig geleert:** Benutzerkonten, Sitzungen, Geräte, Protokolle,
  Fehlversuche, Push-Anmeldungen, Mailzugänge, Belege und Belegzuordnungen,
  Kundendokumente.
* **Auf 0 gesetzt:** alle Löhne und Stundenziele.
* **Geleert:** alle Standort-Passwörter, der PIN-Hash, alle Mailadressen in
  den Einstellungen und alle gespeicherten Geheimnisse.
* **Gar nicht übernommen:** Dokumente, Belegarchiv, Bilder, Exporte,
  Sicherungen, der Buchhaltungsschlüssel und das App-Geheimnis.
* **Erhalten bleiben:** Artikelnamen, Packungsgrößen, Kategorien, Händler,
  Rezeptnamen und Einheiten. Ohne die wäre nichts zu testen, und sie enthalten
  keine Personendaten.

Danach prüft das Skript sich selbst: es geht alle Textspalten beider
Datenbanken noch einmal durch und sucht nach Resten. Findet es welche, **bricht
es ab und lässt die Testfassung gestoppt** – lieber keine Testumgebung als eine
mit echten Kundendaten darin.

Am Ende sehen Sie eine Liste, was ersetzt wurde, und den Satz
„keine personenbezogenen Reste gefunden".

Wiederholen können Sie diesen Schritt jederzeit, so oft Sie wollen.

---

## 5. Hineinschauen

Die Testfassung ist absichtlich **nicht** aus dem Internet erreichbar. Sie
hören nur auf `127.0.0.1:8099`, also auf dem Server selbst. Das ist der
einfachste wirksame Schutz: was nicht erreichbar ist, kann niemand aufrufen.

Um trotzdem vom eigenen Rechner hineinzusehen, bauen Sie eine Weiterleitung
durch Ihre SSH-Verbindung. Auf **Ihrem** Mac im Terminal:

```bash
ssh -L 8099:127.0.0.1:8099 <benutzer>@<serveradresse>
```

Dieses Fenster offen lassen. Dann im Browser:

```
http://localhost:8099
```

Oben sehen Sie ein deutliches Hinweisband: **TESTBETRIEB**. Daran erkennen Sie
jederzeit, dass Sie nicht im echten System sind.

Beim ersten Aufruf fragt die Testfassung nach einem Einrichtungsschlüssel. Den
zeigt:

```bash
sudo journalctl -u opa-peters-test -n 40 | grep -i einrichtung
```

Damit legen Sie ein Testkonto an. Die Standort-Passwörter setzen Sie in der
Testverwaltung neu – die echten sind ja absichtlich nicht mitgekommen.

---

## 6. Was die Testfassung garantiert nicht kann

Diese sieben Punkte sind die Zusage, auf die Sie sich verlassen können:

| Nr | Zusage | Wie das sichergestellt ist |
|---|---|---|
| 1 | Sie verschickt keine Mail | kein SMTP-Zugang gesetzt, zusätzlich `TEST_MODUS=1` |
| 2 | Sie verschickt keine Push-Nachricht | keine Push-Schlüssel gesetzt |
| 3 | Sie spricht nicht mit der WordPress-Seite | `WEBSHOP_SECRET` nicht gesetzt |
| 4 | Sie spricht nicht mit dem Cockpit | `COCKPIT_API_TOKEN` nicht gesetzt |
| 5 | Sie kommt an die Produktivdaten nicht heran | eigener Datenordner, eigener Dienstbenutzer |
| 6 | Sie ist nicht aus dem Internet erreichbar | hört nur auf 127.0.0.1 |
| 7 | Sie ist in der Oberfläche eindeutig erkennbar | Hinweisband auf jeder Seite |

Die Hintergrundprozesse – Tagesmail-Uhr, Buchhaltungsabgleich, nächtliche
Sicherung – laufen in der Testfassung mit, aber ausschließlich auf den
Testdaten, und ohne Mailzugang und ohne Schnittstellen-Geheimnisse können sie
nichts nach außen auslösen.

---

## 7. Im Alltag

```bash
# einen Entwicklungsstand einspielen, den ich Ihnen genannt habe
sudo ./testumgebung.sh stand ap02-fundament

# Testdaten neu holen
sudo ./testumgebung.sh daten

# anhalten / starten / nachsehen
sudo ./testumgebung.sh stop
sudo ./testumgebung.sh start
sudo ./testumgebung.sh status
```

`stand` holt den genannten Zweig aus GitHub. Auch hier wird der
Produktivordner nicht angefasst.

---

## 8. Wieder loswerden

Falls Sie die Testfassung nicht mehr wollen:

```bash
sudo systemctl disable --now opa-peters-test
sudo rm /etc/systemd/system/opa-peters-test.service
sudo systemctl daemon-reload
sudo rm -rf /opt/opa-peters/test /var/lib/opa-peters-test
```

Am Produktivbetrieb ändert das nichts.
