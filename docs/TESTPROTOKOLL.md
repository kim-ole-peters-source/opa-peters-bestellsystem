# Testprotokoll

**Letzte Aktualisierung:** 8. Dezember 2026

Jeder Test wird hier festgehalten: was geprüft wurde, womit, was herauskam –
und was **nicht** geprüft wurde. Ein Arbeitspaket gilt erst als fertig, wenn
seine Tests hier stehen.

**Syntaxprüfungen sind kein Beleg für funktionierende Geschäftsprozesse.**
Darum gibt es vier Stufen.

---

## Wie geprüft wird

### Stufe 1 – Startfähigkeit (vor jedem Commit)

```bash
python -m py_compile app.py buchhaltung.py kundenbestellungen.py
node --check static/app.js static/verwaltung.js static/shop.js static/suche.js static/service-worker.js
bash -n update.sh mail_einrichten.sh
```

### Stufe 2 – Funktionstest in der geschützten Umgebung

Eigenes Datenverzeichnis, eigener Port, eigene PIN – **nie** die echten Daten:

```bash
DATA_DIR=/tmp/op-test ADMIN_PIN=<Testwert> APP_SECRET=<Testwert> \
  HOST=127.0.0.1 PORT=8099 python3 app.py
```

Dann die geänderten Seiten aufrufen, anlegen, ändern, lesen, löschen.

### Stufe 3 – Bestandsschutz

Mit einer **Kopie** der Produktivdatenbank starten, nie mit dem Original.
Anschließend Zählvergleich: Bestellungen, Bestellpositionen, Arbeitszeiten,
Inventurposten, Rezepte, Belege, Buchungen, Kundenbestellungen – vorher und
nachher gleich viele. Dazu Stichproben in jedem Bereich.

### Stufe 4 – Abnahme durch den Betreiber

Prüfung am eigenen Gerät gegen die Abnahmekriterien des Pakets. Erst danach
wird eingespielt, und auch das nur mit gesonderter Freigabe.

---

## T-2026-12-08-01 · Startfähigkeit des Ausgangsstands

| | |
|---|---|
| **Stufe** | 1 |
| **Arbeitspaket** | AP01 |
| **Anlass** | Ausgangsstand festhalten, bevor etwas geändert wird |
| **Grundlage** | Commit `e37cbbe` |
| **Ergebnis** | **bestanden**, 12 von 12 |

| Prüfung | Ergebnis |
|---|---|
| `py_compile app.py` | bestanden |
| `py_compile buchhaltung.py` | bestanden |
| `py_compile kundenbestellungen.py` | bestanden |
| `py_compile api/index.py` | bestanden |
| `py_compile migrate_warengruppen.py` | bestanden |
| `node --check static/app.js` | bestanden |
| `node --check static/verwaltung.js` | bestanden |
| `node --check static/shop.js` | bestanden |
| `node --check static/suche.js` | bestanden |
| `node --check static/service-worker.js` | bestanden |
| `bash -n update.sh` | bestanden |
| `bash -n mail_einrichten.sh` | bestanden |

Cache-Kennung zu Beginn der Arbeit: `opa-peters-bestellung-v83-rezepte`.

---

## T-2026-12-08-02 · Dokumentation ohne Eingriff ins Programm

| | |
|---|---|
| **Stufe** | 1 |
| **Arbeitspaket** | AP01 |
| **Ergebnis** | **bestanden** |

| Prüfung | Ergebnis |
|---|---|
| Keine Änderung an `app.py`, `buchhaltung.py`, `kundenbestellungen.py` | bestätigt über Vergleich mit dem Ausgangsstand |
| Keine Änderung an `static/*` | bestätigt |
| Keine Änderung an `requirements.txt`, `update.sh`, `vercel.json`, `pyproject.toml`, `.gitignore` | bestätigt |
| Keine Datenbankänderung | bestätigt – produktive Datenbanken wurden nicht angefasst |
| Keine Produktivdaten berührt | bestätigt – gearbeitet wurde an einer Arbeitskopie, nicht auf dem Server |
| Alte Dokumentation vollständig erhalten | bestätigt – alle vier README-Dateien unverändert unter `docs/altbestand/` |
| Verschiebung der README-Dateien bricht keine Verweise | **bestätigt** – Suche nach `README` in Programm, Skripten, Konfiguration und Service-Worker: kein Treffer |

---

## T-2026-12-08-03 · Funktionsprüfung der Testinstanz

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP01 (AP01-12) |
| **Umgebung** | leere Datenbank unter `/tmp/op-test`, Port 8099, Testwerte für PIN und Schlüssel |
| **Ergebnis** | **23 von 26 bestanden**, 3 Sicherheitsbefunde |

Beim Start legte das Programm **beide** Datenbanken und alle 40 Tabellen selbst
an – damit ist belegt, dass Strukturänderungen keinen Handarbeitsschritt
brauchen.

### Erreichbarkeit

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| P1 | Startseite | Umleitung zur Anmeldung | HTTP 303 – **richtig** (die Erwartung „200" im ersten Durchlauf war falsch gesetzt) |
| P2 | Standort-Anmeldeseite | 200 | bestanden |
| P3 | Admin-Anmeldeseite | 200 | bestanden |
| P4 | App-Manifest | 200 | bestanden |
| P5 | Gestaltungsdatei | 200 | bestanden |

### Zugangsschutz

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| S1 | `/admin` ohne Anmeldung | gesperrt | bestanden (HTTP 303 zur Anmeldung) |
| S2 | `/admin/products` ohne Anmeldung | gesperrt | bestanden |
| S3 | `/admin/time` ohne Anmeldung | gesperrt | bestanden |
| S4 | falsche Admin-PIN | abgelehnt | bestanden |

### Anmeldung und Sitzung

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| A1 | Anmeldung mit richtiger PIN | Cookie wird gesetzt | bestanden |
| A2 | Cookie mit `HttpOnly` | vorhanden | bestanden |
| A3 | Cookie mit `SameSite` | vorhanden | bestanden |
| A4 | Cookie mit `Secure` | vorhanden | **BEFUND** – fehlt (Befund S7) |
| A5 | Abmelden löscht das Cookie | ja | bestanden |
| A6 | Cookie nach dem Abmelden ungültig | ja | **BEFUND** – das Cookie gilt weiter, Zugriff auf `/admin` war danach erfolgreich (Befund S3) |

### Verwaltungsseiten

| Nr. | Prüfung | Ergebnis |
|---|---|---|
| V1 | 18 Verwaltungsseiten laden (Übersicht, Produkte, Kategorien, Bestellungen, Standorte, Mitarbeiter, Arbeitszeiten, Inventur, Kalkulation, Rezepte, Kundenbestellungen, Buchhaltung, Einkaufsliste, Preisliste, Aufgaben, Einstellungen, Nachrichten, Mehr) | bestanden – **alle** HTTP 200 |

### Daten anlegen und wiederfinden

| Nr. | Prüfung | Ergebnis |
|---|---|---|
| D1 | Produkt anlegen | bestanden |
| D2 | Produkt erscheint in der Liste | bestanden |
| D3 | Kategorie anlegen und wiederfinden | bestanden |

### Schnittstellen und Pfadsicherheit

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| X1 | Webshop-Schnittstelle ohne Signatur | abgewiesen | bestanden (HTTP 401) |
| X2 | Webshop-Schnittstelle mit falscher Signatur | abgewiesen | bestanden (HTTP 401) |
| X3 | Produktionsauftrags-Schnittstelle ohne Token | abgewiesen | bestanden (HTTP 403) |
| X4a | `/static/../app.py` | kein Zugriff | bestanden (HTTP 404) |
| X4b | `/static/%2e%2e/app.py` | kein Zugriff | bestanden (HTTP 404) |
| X4c | `/orders/../../app.py` | kein Zugriff | bestanden |

### Standortanmeldung ohne gesetztes Passwort

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| S2b | Standort ohne gesetztes Passwort, leere Eingabe | abgelehnt | **BEFUND** – Anmeldung erfolgreich, Cookie wurde gesetzt (Befund S2) |
| S2c | Standort ohne gesetztes Passwort, falsche Eingabe | abgelehnt | bestanden |

**Bewertung:** Alle drei Befunde sind in `AP01_BESTANDSAUFNAHME.md` Abschnitt 7
als S2, S3 und S7 aufgenommen und AP02 zugeordnet. Es handelt sich nicht um
Fehler, die durch diese Arbeit entstanden sind, sondern um bestehende
Eigenschaften des Systems.

---

## T-2026-12-08-04 · Lastprobe Mehrbenutzerbetrieb

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP01 (AP01-6) |
| **Frage** | Blockiert eine laufende Abfrage die anderen Nutzer? |
| **Ergebnis** | **Ja** – nachgewiesen |

| Messung | Wert |
|---|---|
| Anmeldeseite ohne Last, Mittel aus 10 Aufrufen | 1,0 ms |
| Anmeldeseite unter 40 gleichzeitigen Anfragen, Mittel aus 10 | 105,9 ms |
| Faktor | 108 |
| langsamster Einzelaufruf unter Last | 1.031 ms |

Ergänzend: sechs gleichzeitige Abfragen brauchten etwa das Fünffache einer
einzelnen – passend zur Abarbeitung nacheinander.

Zusätzlich gelesen: beide Datenbanken laufen im Modus `delete`, nicht `WAL`.

**Bewertung:** bestätigt den Befund in `AP01_BESTANDSAUFNAHME.md` Abschnitt 6.
Dies ist die Ausgangsmessung; nach der Umstellung in AP02 wird mit demselben
Verfahren erneut gemessen.

---

## T-2026-12-08-05 · Struktur der Datenhaltung

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP01 (AP01-2) |
| **Ergebnis** | **bestanden**, mit einer Korrektur |

| Prüfung | Ergebnis |
|---|---|
| Anzahl Tabellen | 40 – damit ist „etwa 40" aus dem Masterauftrag bestätigt |
| Verteilung | **zwei** Datenbanken: `bestellsystem.db` (21) und `buchhaltung/buchhaltung.db` (19). Der bisherige Bericht nannte nur eine |
| Anzahl Adressen | 169, davon 130 in der Verwaltung und 2 Schnittstellen |
| Codeumfang | 21.908 Zeilen |
| Strukturen richten sich beim Start selbst ein | bestätigt – beide Datenbanken und alle Tabellen entstanden beim ersten Start |
| Mehrfacher Start schadet nicht | bestätigt – Migrationen prüfen mit `PRAGMA table_info` vor dem Ergänzen |
| Datenbankmodus | `delete` in beiden Datenbanken |

---

## Nicht ausgeführte Tests

Ausdrücklich benannt, wie der Masterauftrag es verlangt (B3):

| Test | Warum nicht | Nachzuholen, sobald |
|---|---|---|
| Stufe 3 – Bestandsschutz mit echten Datenmengen | keine Kopie der Produktivdatenbank vorhanden (Z5) | eine anonymisierte Kopie vorliegt |
| Mailversand und Belegabholung im Echtbetrieb | keine Mailzugänge (Z4); in der Testinstanz wurde der Versand erwartungsgemäß mit „nicht eingerichtet" abgelehnt | die Zugänge auf dem Server eingerichtet sind |
| Webshop-Schnittstelle mit echter Signatur und echten Daten | kein `WEBSHOP_SECRET`, kein WordPress-Zugang (Z3) | der Zugang geklärt ist |
| Bestellvorgang über die Standortanmeldung von Anfang bis Ende | die Testinstanz hatte keine eingerichteten Standorte mit Sortiment; der Zugangsschutz wurde geprüft, der vollständige Bestellweg nicht | in AP05, mit eingerichteten Teststandorten |
| Zeiterfassung, Inventur, Kalkulation, Buchhaltung im Durchlauf | braucht Testdaten (Mitarbeiter, Sortiment, Belege) | in den jeweiligen Paketen AP09 und AP11 |
| PDF-Erzeugung und Excel-Export | braucht Bestell- und Zeitdaten | in AP05 und AP11 |
| Push-Nachrichten | keine VAPID-Schlüssel, keine Testgeräte | in AP12 |
| Performance an echten Tabellengrößen | Testdatenbank war leer, also unrealistisch schnell | sobald Z5 vorliegt |
| Tests auf iPhone, iPad und Standort-Tablet | keine Geräte in dieser Umgebung | durch den Betreiber, in AP03 |
| Wiederherstellung einer Sicherung | es gibt noch kein Sicherungsverfahren, das sich prüfen ließe | in AP02, erster Schritt |

---

## Vorlage für neue Einträge

```
## T-JJJJ-MM-TT-nn · Kurztitel

| | |
|---|---|
| **Stufe** | 1 / 2 / 3 / 4 |
| **Arbeitspaket** | APxx |
| **Anlass** | welche Änderung geprüft wird |
| **Grundlage** | Commit, Branch |
| **Ergebnis** | bestanden / mit Einschränkung / nicht bestanden |

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|

**Gefundene Fehler und Behandlung**
–

**Nicht ausgeführt**
–
```

---

*Wird bei jedem Test nachgeführt.*
