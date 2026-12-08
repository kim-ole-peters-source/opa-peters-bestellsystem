# Fortschritt – aktueller Entwicklungsstand

**Letzte Aktualisierung:** 8. Dezember 2026

Diese Datei ist der Einstieg in einem neuen Chat: Hier steht, wo wir stehen, was
gerade läuft und was als Nächstes kommt.

---

## Auf einen Blick

| | |
|---|---|
| **Projekt** | OPA PETERS Zentrale – Weiterentwicklung des Bestellsystems „OP Bestellung" |
| **Repository** | `kim-ole-peters-source/opa-peters-bestellsystem`, Zweig `main` |
| **Produktivstand** | `https://bestellung.opapeters.de`, Commit `e37cbbe` vom 07.12.2026 |
| **Aktuelle Phase** | Vorbereitung – Projektdokumentation angelegt |
| **Aktuelles Arbeitspaket** | keines in Arbeit |
| **Nächster Schritt** | Hauptauftrag und die 13 Arbeitspakete übergeben, dann AP01 beginnen |
| **Produktivdaten verändert** | nein |
| **Geschäftsabläufe verändert** | nein |

---

## Erledigt

### 08.12.2026 – Dauerhafte Projektdokumentation angelegt

- Zugriff auf das bestehende Repository geprüft: Lesen und Schreiben möglich,
  Arbeitsstand `main`, letzter Commit `e37cbbe` vom 07.12.2026
- Bestehendes System vollständig erfasst: Dateien, 40 Datenbanktabellen,
  rund 180 Adressen, Rollen, Schnittstellen, Umgebungsvariablen, Einspielweg
- Diese Dateien neu angelegt:
  - `CLAUDE.md` – verbindliche Entwicklungsregeln
  - `docs/PFLICHTENHEFT.md` – sämtliche Anforderungen
  - `docs/FAHRPLAN.md` – Gerüst für die 13 Arbeitspakete
  - `docs/FORTSCHRITT.md` – diese Datei
  - `docs/ARCHITEKTUR.md` – technische Systemarchitektur, aus dem Code erhoben
  - `docs/TESTPROTOKOLL.md` – Testprotokoll
  - `docs/CHANGELOG.md` – Änderungsverzeichnis
- Die vier vorhandenen README-Dateien wurden nach `docs/altbestand/`
  übernommen, nichts davon gelöscht; ihre fachlichen Festlegungen sind im
  Pflichtenheft aufgenommen (Abschnitt 6)
- **Kein Programmcode verändert.** Keine Änderung an `app.py`,
  `buchhaltung.py`, `kundenbestellungen.py` oder den Dateien unter `static/`

---

## In Arbeit

Nichts. Es wartet auf die Übergabe des Hauptauftrags und der Arbeitspakete.

---

## Als Nächstes

1. **Hauptauftrag übergeben** → wird im Wortlaut in `docs/PFLICHTENHEFT.md`,
   Abschnitt 1 eingetragen
2. **Die 13 Arbeitspakete übergeben** → werden in `docs/FAHRPLAN.md`
   ausgearbeitet und in `docs/PFLICHTENHEFT.md`, Abschnitt 4 nummeriert
3. **AP01 freigeben und umsetzen**

---

## Offene Beobachtungen

Auffälligkeiten, die bei der Arbeit aufgefallen sind, aber nicht zum aktuellen
Paket gehören. Werden nicht nebenbei geändert, sondern einem Arbeitspaket
zugeordnet.

| Nr. | Beobachtung | Bewertung | zugeordnet |
|---|---|---|---|
| B1 | `app.py` hat über 12.700 Zeilen und enthält Seitenaufbau, Datenbankzugriff, Mailversand und PDF-Erzeugung zusammen | erschwert jede Änderung, erhöht das Fehlerrisiko | offen |
| B2 | HTML wird mitten im Python-Code erzeugt, es gibt keine getrennten Vorlagen | Änderungen am Aussehen sind Änderungen am Programm | offen |
| B3 | Es gibt keine automatischen Tests, nur die Startprüfung und Tests von Hand | Fehler fallen erst im Betrieb auf | offen |
| B4 | `README_SCHRITT_FUER_SCHRITT.md` enthält überholte Anweisungen, unter anderem Datenbank und Einstellungen ins Repository hochzuladen | wäre heute ein Sicherheitsproblem; Datei nur als Historie aufbewahrt, im Pflichtenheft als ungültig gekennzeichnet | erledigt (gekennzeichnet) |
| B5 | Die Vorgabe-PIN im Code ist `1234`, falls `ADMIN_PIN` auf dem Server nicht gesetzt ist | sollte beim nächsten Anlass geprüft werden – wenn die Umgebungsvariable gesetzt ist, ist es unkritisch | offen |
| B6 | Tagesabschluss und Kassenabschluss sind seit November 2026 entfernt | Neuaufbau gewünscht, noch nicht beauftragt | offen |

---

## Protokoll der Arbeitsschritte

| Datum | Paket | Was gemacht wurde | Commit |
|---|---|---|---|
| 08.12.2026 | Vorbereitung | Repository geprüft, System erfasst, Projektdokumentation angelegt, alte READMEs nach `docs/altbestand/` übernommen | folgt |

---

*Wird bei jedem Arbeitsschritt nachgeführt.*
