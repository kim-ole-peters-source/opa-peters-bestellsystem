# Fortschritt – aktueller Entwicklungsstand

**Letzte Aktualisierung:** 8. Dezember 2026

Einstieg in einem neuen Chat: Hier steht, wo wir stehen, was blockiert und was
als Nächstes kommt.

---

## Auf einen Blick

| | |
|---|---|
| **Projekt** | OPA PETERS Zentrale – Weiterentwicklung des Bestellsystems „OP Bestellung" |
| **Auftrag** | `docs/MASTERAUFTRAG.md` Version 1.0 vom 08.12.2026 |
| **Repository** | `kim-ole-peters-source/opa-peters-bestellsystem`, Zweig `main` |
| **Produktivstand** | `https://bestellung.opapeters.de`, Commit `e37cbbe` vom 07.12.2026 – **unverändert** |
| **Aktuelles Arbeitspaket** | AP01 – Bestandsaufnahme und technische Architektur |
| **Status** | **zur Abnahme** |
| **Nächster Schritt** | Abnahme AP01 durch den Betreiber, dann Freigabe von AP02 |
| **Produktivdaten verändert** | nein |
| **Geschäftsabläufe verändert** | nein |
| **Programmcode verändert** | nein |
| **Veröffentlicht** | nein |

## Status der Arbeitspakete

| Paket | Status | Bemerkung |
|---|---|---|
| AP01 Bestandsaufnahme und technische Architektur | **zur Abnahme** | Ergebnisse in `AP01_BESTANDSAUFNAHME.md`, `ARCHITEKTUR.md`, `TESTPROTOKOLL.md` |
| AP02 Unternehmen, Rechte, Sicherheit, Sicherung | offen | wartet auf Freigabe; zwei Punkte vorher klären (siehe Blocker) |
| AP03 Design, Navigation, Dashboards | offen | braucht zusätzlich die Calder-Schrift (Z7) |
| AP04 Artikel- und Lieferantenstammdaten | offen | |
| AP05 Interne Warenbestellungen | offen | |
| AP06 Öffentlicher Onlineshop | offen | **blockiert** ohne WordPress-Zugang (Z3) |
| AP07 Kundenaufträge, Abholung, E-Mail | offen | Echtbetrieb blockiert ohne Mailzugänge (Z4) |
| AP08 Produktionsplanung und Kalender | offen | |
| AP09 Rezepturen, Kalkulation, Inventur | offen | Belegimport blockiert ohne Mailzugänge (Z4) |
| AP10 Buchhaltung und Steuerberaterexport | offen | |
| AP11 Personal, Zeit, Urlaub, Lohnvorbereitung | offen | Berechnungsregeln fachlich zu klären |
| AP12 Suche, Benachrichtigungen, Push | offen | |
| AP13 Gesamttests, Performance, Produktivbetrieb | offen | |

---

## Blocker

| Nr. | Blocker | Blockiert | Was gebraucht wird |
|---|---|---|---|
| **B-1** | **Keine Testumgebung auf dem Server.** Der Masterauftrag E3 verlangt, das ausdrücklich als Blocker zu benennen – hiermit getan. | jede produktive Änderung ab AP02 | ein zweiter Dienst auf demselben Server mit eigenem Datenverzeichnis und eigenem Port, nicht von außen erreichbar. Kosten: keine. Vorschlag liegt vor. |
| **B-2** | **Zuordnung Standort ↔ Unternehmen ungeklärt.** Welcher heutige Standort gehört zu OPA PETERS Eis, Feine Kost oder OLIVICIO? | AP02, Migrationsschritt M6 | Entscheidung des Betreibers. Wird nicht geraten (AP02-5). |
| **B-3** | **Kein Zugang zu WordPress/WooCommerce** | AP06 vollständig | Administrator-Zugang oder eine Liste der aktiven Plugins und Produkttypen (Z3) |
| **B-4** | **Keine Mailzugänge** | Echtbetrieb von AP07, AP09, AP10 | Einrichtung auf dem Server als Umgebungsvariablen – nicht im Chat (Z4) |

Vollständige Liste der fehlenden Zugänge: `AP01_BESTANDSAUFNAHME.md` Abschnitt 8.

---

## Erledigt

### 08.12.2026 – AP01: Bestandsaufnahme und technische Architektur

**Masterauftrag übernommen**

- `docs/MASTERAUFTRAG.md` angelegt, Datei **byteweise identisch** mit der
  übergebenen Vorlage
- Vollständigkeit geprüft: 13 Arbeitspakete mit 13 Abnahme-Abschnitten,
  Hauptauftrag A1–A3, Arbeitsanweisungen C1–C3, Abschnitt D
- Anforderungen in `docs/PFLICHTENHEFT.md` übernommen und nummeriert:
  G1–G7, E1–E12, B1–B4, AP01-1 bis AP13-11, N1–N14, A1–A14
- `docs/FAHRPLAN.md` mit allen 13 Paketen, Abhängigkeiten und Abnahmekriterien
- `CLAUDE.md` auf den Masterauftrag umgestellt und verlinkt
- Bestehende Dokumentation erhalten und eingeordnet (`docs/altbestand/`)
- Acht Widersprüche markiert statt stillschweigend überschrieben

**Bestandsaufnahme**

- 21.908 Zeilen Code gelesen, 40 Tabellen in **zwei** Datenbanken erfasst,
  169 Adressen gezählt, 5 Hintergrundprozesse und 2 Schnittstellen beschrieben
- Ist/Soll-Matrix über alle Anforderungen: 29 vorhanden, 48 teilweise,
  55 fehlen, 6 nicht prüfbar
- 4 Stellen mit doppelter Stammdatenpflege gefunden, Zusammenführung ohne
  Verlust historischer Daten vorgeschlagen
- 12 Sicherheitsbefunde, davon 6 mit Bewertung „hoch"
- 10 fehlende Zugänge und Entscheidungen benannt
- Zielarchitektur, Migrationsreihenfolge M0–M8, Sicherungs- und
  Wiederherstellungsplan, Abhängigkeitsplan
- Lösung für die vorgezogene Abhängigkeit AP06 ↔ AP08 vorgeschlagen

**Tatsächlich ausgeführte Tests**

- 5 Testläufe, 46 Einzelprüfungen, dokumentiert in `docs/TESTPROTOKOLL.md`
- Testinstanz mit leerer Datenbank gestartet; 23 von 26 Funktionsprüfungen
  bestanden, 3 bestehende Sicherheitsbefunde nachgewiesen
- Lastprobe: die sequentielle Abarbeitung ist belegt (1 ms → 106 ms im Mittel,
  bis 1.031 ms unter 40 gleichzeitigen Anfragen)
- 11 nicht ausgeführte Tests ausdrücklich benannt

**Nicht geändert:** `app.py`, `buchhaltung.py`, `kundenbestellungen.py`,
`static/*`, `requirements.txt`, `update.sh`, `vercel.json`, `pyproject.toml`,
`.gitignore`. Keine Datenbankänderung, keine Produktivdaten, keine
Veröffentlichung.

### 08.12.2026 (vormittags) – Projektdokumentation angelegt

- Zugriff auf das Repository geprüft (Lesen und Schreiben)
- Sieben Dokumentationsdateien als Grundgerüst angelegt
- Vier vorhandene README-Dateien unverändert nach `docs/altbestand/` übernommen
- Nachgewiesen, dass die Verschiebung keine Verweise bricht

---

## Offene Beobachtungen

Auffälligkeiten außerhalb des aktuellen Pakets. Werden nicht nebenbei geändert,
sondern einem Paket zugeordnet.

| Nr. | Beobachtung | Bewertung | zugeordnet |
|---|---|---|---|
| B1 | `app.py` mit 12.721 Zeilen enthält Seitenaufbau, Datenbankzugriff, Mailversand und PDF-Erzeugung zusammen | erschwert jede Änderung | schrittweise, in jedem Paket, siehe `ARCHITEKTUR.md` 16.3 |
| B2 | HTML wird mitten im Python-Code erzeugt, keine getrennten Vorlagen | Änderungen am Aussehen sind Änderungen am Programm | AP03 |
| B3 | Kein einziger automatischer Test im Repository | Fehler fallen erst im Betrieb auf | ab AP02 mitschreiben |
| B4 | `README_SCHRITT_FUER_SCHRITT.md` enthält überholte Anweisungen (Datenbank ins Repository hochladen) | wäre heute ein Sicherheitsproblem | erledigt – als überholt gekennzeichnet |
| B5 | Vorgabe-PIN `1234` im Code, falls `ADMIN_PIN` nicht gesetzt ist | kritisch, falls auf dem Server nicht gesetzt | **sofort prüfen**, siehe Befund S11 |
| B6 | Tagesabschluss und Kassenabschluss seit November 2026 entfernt | in keinem Arbeitspaket enthalten, daher nicht beauftragt | als N14 geführt |
| B7 | `pyproject.toml` nennt 2 von 7 Paketen aus `requirements.txt` | betrifft nur den Vercel-Testbetrieb | bei Gelegenheit, nicht dringend |
| B8 | Keine Transaktionen: 104 `commit()`-Aufrufe, kein `rollback`, kein `with`-Block | ein abgebrochener Vorgang kann halb gespeichert bleiben | AP02, Schritt 2 |
| B9 | `gebinde_aus_text()` rät Inhalt und Einheit aus dem Gebindetext | daraus abgeleitete Mengen können falsch sein | AP04 – einmal prüfen und bestätigen lassen |
| B10 | Keine Umrechnung zwischen kg und l möglich (kein Dichtefeld) | eine Zutat in Litern bei einem Artikel in kg ist nicht rechenbar | AP04-8 |

---

## Zwei Dinge, die sofort und ohne Programmänderung helfen

1. **Prüfen, ob für jeden Standort ein Passwort gesetzt ist.** Ein Standort
   ohne Passwort lässt sich von jedem betreten – nachgewiesen (Befund S2).
   Nachzusehen in der Verwaltung unter Standorte.
2. **Prüfen, ob `ADMIN_PIN` auf dem Server gesetzt ist.** Sonst gilt die
   Vorgabe `1234` (Befund S11). Dazu passen die drei Befehle in
   `AP01_BESTANDSAUFNAHME.md` Abschnitt 8.

Dazu empfehlenswert: einmal von Hand über `/admin/backup` eine Sicherung
herunterladen und an einem anderen Ort ablegen, solange es noch kein
automatisches Verfahren gibt (Risiko R1).

---

## Protokoll der Arbeitsschritte

| Datum | Paket | Was gemacht wurde | Commit |
|---|---|---|---|
| 08.12.2026 | Vorbereitung | Repository geprüft, System erfasst, Dokumentationsgerüst angelegt, alte READMEs übernommen | `1563d70` |
| 08.12.2026 | AP01 | Masterauftrag übernommen, Bestandsaufnahme, Ist/Soll-Matrix, Zielarchitektur, Migrations- und Sicherungsplan, 5 Testläufe mit 46 Prüfungen | folgt |

---

*Wird bei jedem Arbeitsschritt nachgeführt.*
