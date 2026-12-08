# CLAUDE.md – Verbindliche Entwicklungsregeln

Diese Datei gilt für jede weitere Entwicklung an diesem Projekt – in jedem neuen
Chat, mit jedem Werkzeug und von jeder Person. Sie hat Vorrang vor einzelnen
Zurufen im Gespräch. Wer hier etwas ändern will, ändert es zuerst in dieser
Datei und arbeitet dann danach.

**Zuerst lesen, bevor irgendetwas geändert wird:**

1. `CLAUDE.md` (diese Datei) – die Regeln
2. `docs/PFLICHTENHEFT.md` – was gebaut werden soll
3. `docs/FAHRPLAN.md` – in welcher Reihenfolge
4. `docs/FORTSCHRITT.md` – wo wir gerade stehen
5. `docs/ARCHITEKTUR.md` – wie das System aufgebaut ist

---

## 1. Worum es geht

**OPA PETERS Zentrale** ist die Weiterentwicklung des bestehenden internen
Bestellsystems „OP Bestellung" zu einer zentralen Betriebssoftware für
Opa Peters (Standorte Schwarzenbek, Büchen und Produktion).

- Repository: `kim-ole-peters-source/opa-peters-bestellsystem`
- Produktivbetrieb: `https://bestellung.opapeters.de`
- Server: eigener Server, Code unter `/opt/opa-peters/app`, Daten unter `/var/lib/opa-peters`

Das System ist **im täglichen Einsatz**. Mitarbeiter an zwei Standorten und in
der Produktion arbeiten damit. Jeder Fehler kostet echte Arbeitszeit.

---

## 2. Die oberste Regel: nichts geht verloren

Alle bisherigen Funktionen und alle bisherigen Daten müssen erhalten bleiben.
Daraus folgt:

- **Entwickelt wird additiv.** Neues kommt hinzu, Bestehendes wird umgebaut –
  aber nicht ersatzlos entfernt.
- **Kein Neubau auf der grünen Wiese.** Es wird im bestehenden Repository und im
  bestehenden Code weitergearbeitet, nicht parallel etwas Neues gebaut.
- **Funktionen werden nur entfernt, wenn es ausdrücklich im Pflichtenheft
  steht** oder der Betreiber es im Gespräch ausdrücklich verlangt. Dann wird die
  Entfernung in `docs/CHANGELOG.md` festgehalten.
- Wenn eine Änderung eine bestehende Funktion gefährden könnte, wird vorher
  gefragt – nicht hinterher erklärt.

## 3. Datenbank: nur additive Änderungen

Die Datenbank (`bestellsystem.db`) enthält echte Betriebsdaten: Bestellungen,
Arbeitszeiten, Inventuren, Buchhaltung, Kundenbestellungen. Sie ist das
Wertvollste am ganzen System.

**Erlaubt:**

- `CREATE TABLE IF NOT EXISTS …` für neue Tabellen
- `ALTER TABLE … ADD COLUMN …` für neue Spalten, immer mit vorheriger Prüfung,
  ob die Spalte schon existiert (`PRAGMA table_info`)
- Neue Indizes
- Daten ergänzen oder nachtragen

**Verboten ohne ausdrückliche Freigabe:**

- `DROP TABLE`, `DROP COLUMN`, `DELETE FROM` über ganze Tabellen
- Spalten oder Tabellen umbenennen
- Datentypen bestehender Spalten ändern
- Migrationen, die bei einem Fehler auf halbem Weg stehen bleiben

**Jede Strukturänderung muss sich selbst anlegen.** Beim Start richtet das
Programm fehlende Tabellen und Spalten selbst ein. Es darf keinen
Handarbeitsschritt auf dem Server geben, den der Betreiber vergessen kann.

**Jede Migration muss doppelt ausführbar sein.** Zweimal gestartet darf sie
nichts kaputt machen und nichts doppelt anlegen.

## 4. Produktivdaten und Geschäftsabläufe

- Es wird **nie** direkt auf der Produktivdatenbank entwickelt oder getestet.
  Tests laufen auf einer Kopie oder einer leeren Testdatenbank.
- Laufende Geschäftsabläufe (Bestellversand, Tagesmail, Zeiterfassung,
  Webshop-Schnittstelle, Push-Nachrichten) werden nicht verändert, solange das
  nicht ausdrücklich Teil des aktuellen Arbeitspakets ist.
- Automatische Versandfunktionen werden in der Entwicklung nicht ausgelöst.
  Es gibt dafür Testfunktionen im Adminbereich.
- Keine Testbestellungen, Testzeiten oder Testbelege in den Produktivdaten.

## 5. Ein Arbeitspaket zur Zeit

- Es wird genau das Arbeitspaket bearbeitet, das gerade freigegeben ist –
  nicht das nächste „schon mal mit".
- Die Reihenfolge aus `docs/FAHRPLAN.md` wird eingehalten. Die Pakete bauen
  aufeinander auf.
- Ein Paket gilt als fertig, wenn: Code geändert, geprüft, getestet,
  `docs/FORTSCHRITT.md`, `docs/TESTPROTOKOLL.md` und `docs/CHANGELOG.md`
  nachgeführt und der Betreiber es abgenommen hat.
- Fällt bei der Arbeit etwas auf, das nicht zum Paket gehört, wird es in
  `docs/FORTSCHRITT.md` unter „Offene Beobachtungen" notiert – nicht nebenbei
  mitgeändert.

## 6. Technische Leitlinien

Das System ist absichtlich einfach gebaut. Diese Einfachheit wird beibehalten.

- **Python 3 mit der Standardbibliothek**, Webserver über `http.server`.
  Kein Wechsel auf Django, Flask, FastAPI oder ein JavaScript-Framework.
- **SQLite** als Datenbank. Kein Wechsel auf PostgreSQL oder MySQL.
- **Kein Build-Schritt.** Die Oberfläche ist HTML, das direkt in Python erzeugt
  wird, dazu `static/*.css` und `static/*.js` ohne Compiler.
- **Neue Pakete nur nach Rückfrage.** Jede zusätzliche Zeile in
  `requirements.txt` muss begründet sein; je weniger, desto besser.
- Bestehende Namens- und Schreibweisen im Code werden übernommen, auch wenn man
  es heute anders machen würde. Einheitlichkeit ist wichtiger als Schönheit.
- Deutschsprachige Oberfläche, deutsche Begriffe, auch im Code dort, wo das
  bisher so ist.

### Große Dateien

`app.py` ist über 12.000 Zeilen lang. Das ist bekannt und darf im Rahmen des
Fahrplans entflochten werden – aber nur dort, wo ein Arbeitspaket das vorsieht,
und nur so, dass jeder Zwischenstand lauffähig bleibt. Keine spontanen
Umbauten „beim Vorbeigehen".

## 7. Sicherheit

- Zugangsdaten, PINs, Schlüssel und Passwörter stehen **ausschließlich** in
  Umgebungsvariablen auf dem Server. Niemals im Code, niemals in einem Commit,
  niemals in der Dokumentation.
- `settings.json` und `bestellsystem.db` gehören nicht ins Repository. Sie
  stehen in `.gitignore` und bleiben dort.
- Neue Schnittstellen nach außen werden signiert oder mit Token geschützt,
  so wie die bestehende Webshop-Schnittstelle.
- Dateiuploads werden in Typ und Größe begrenzt.

## 8. Prüfen vor dem Abgeben

Vor jedem Commit:

```bash
python -m py_compile app.py buchhaltung.py kundenbestellungen.py
node --check static/app.js
node --check static/verwaltung.js
node --check static/shop.js
node --check static/suche.js
node --check static/service-worker.js
```

Dazu ein Funktionstest gegen eine Testdatenbank: die geänderten Seiten
aufrufen, einmal speichern, Ergebnis prüfen. Das Ergebnis wird in
`docs/TESTPROTOKOLL.md` eingetragen.

Wird an der Oberfläche etwas geändert, muss die Cache-Kennung in
`static/service-worker.js` hochgezählt werden – sonst sehen Handy und iPad
weiter die alte Version.

## 9. Einspielen auf den Server

Das macht der Betreiber selbst, und immer über das vorhandene Skript:

```bash
ssh root@<server>
cd /opt/opa-peters/app
./update.sh
```

Das Skript legt vorher eine Sicherung an, prüft nach dem Einspielen, ob das
Programm startet, und setzt bei einem Fehler selbst zurück. Zurücksetzen von
Hand:

```bash
./update.sh zurueck
```

**Nie** Dateien von Hand auf den Server kopieren und **nie** die Datenbank auf
dem Server direkt bearbeiten.

## 10. Commits

- Eine Änderung, ein Commit. Keine Sammelcommits über mehrere Arbeitspakete.
- Betreff auf Deutsch, in einem Satz, was sich fachlich ändert.
  Beispiel: `AP01: Projektdokumentation angelegt`
- Arbeitspakete werden im Betreff mit `AP01:` bis `AP13:` gekennzeichnet.
- Kein Commit, der das Programm in einem nicht startfähigen Zustand hinterlässt.

## 11. Dokumentationspflicht

Jede Entwicklungsrunde führt diese Dateien nach:

| Datei | wird nachgeführt |
|---|---|
| `docs/PFLICHTENHEFT.md` | wenn sich eine Anforderung ändert oder dazukommt |
| `docs/FAHRPLAN.md` | wenn sich Umfang oder Reihenfolge der Pakete ändert |
| `docs/FORTSCHRITT.md` | bei jedem Arbeitsschritt |
| `docs/ARCHITEKTUR.md` | bei jeder technischen Änderung am Aufbau |
| `docs/TESTPROTOKOLL.md` | bei jedem Test |
| `docs/CHANGELOG.md` | bei jeder Änderung am Programm |

Eine Änderung ohne nachgeführte Dokumentation gilt als nicht fertig.

## 12. Verständlich bleiben

Der Betreiber ist kein Entwickler. Erklärungen – im Gespräch und in der
Dokumentation – kommen ohne Fachbegriffe aus. Wo ein technischer Begriff
unvermeidlich ist, steht in einem Halbsatz dabei, was er bedeutet.

Bei Unklarheit wird gefragt, statt geraten. Eine Rückfrage kostet Minuten, eine
falsche Annahme kostet einen Arbeitstag.
