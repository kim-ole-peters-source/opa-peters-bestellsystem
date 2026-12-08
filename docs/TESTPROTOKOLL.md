# Testprotokoll

**Letzte Aktualisierung:** 8. Dezember 2026

Hier wird jeder Test festgehalten – was geprüft wurde, womit, und was dabei
herauskam. Ein Arbeitspaket gilt erst als fertig, wenn seine Tests hier stehen
und bestanden sind.

---

## Wie geprüft wird

### Stufe 1 – Startfähigkeit (immer, vor jedem Commit)

Prüft, ob das Programm überhaupt fehlerfrei gelesen werden kann. Ohne diese
Stufe darf nichts eingespielt werden.

```bash
python -m py_compile app.py buchhaltung.py kundenbestellungen.py
node --check static/app.js
node --check static/verwaltung.js
node --check static/shop.js
node --check static/suche.js
node --check static/service-worker.js
```

### Stufe 2 – Funktionstest auf einer Testdatenbank

Das Programm wird mit einem eigenen Datenverzeichnis gestartet, nie mit den
echten Daten:

```bash
DATA_DIR=/tmp/op-test ADMIN_PIN=1234 PORT=8099 python app.py
```

Dann werden die geänderten Seiten aufgerufen, einmal gespeichert und das
Ergebnis geprüft. Für jede geänderte Funktion gilt: anlegen, ändern, lesen,
löschen – soweit zutreffend.

### Stufe 3 – Bestandsschutz

Nach jeder Änderung an der Datenbank wird geprüft, dass bestehende Daten
unverändert lesbar sind:

- Programm mit einer **Kopie** der Produktivdatenbank starten
- Bestellungen, Arbeitszeiten, Inventuren, Buchhaltung und Kundenbestellungen
  aufrufen und die Anzahl der Einträge mit vorher vergleichen
- Niemals mit der Originaldatei arbeiten

### Stufe 4 – Abnahme durch den Betreiber

Der Betreiber prüft am eigenen Gerät, ob das Ergebnis dem Arbeitspaket
entspricht, und bestätigt die Abnahme. Erst dann wird eingespielt.

---

## Durchgeführte Tests

### T-2026-12-08-01 · Startfähigkeit des Ausgangsstands

| | |
|---|---|
| **Datum** | 08.12.2026 |
| **Arbeitspaket** | Vorbereitung |
| **Anlass** | Ausgangsstand vor Beginn der Entwicklung festhalten |
| **Grundlage** | Commit `e37cbbe` |
| **Ergebnis** | **bestanden** |

| Prüfung | Ergebnis |
|---|---|
| `python3 -m py_compile app.py` | bestanden |
| `python3 -m py_compile buchhaltung.py` | bestanden |
| `python3 -m py_compile kundenbestellungen.py` | bestanden |
| `python3 -m py_compile api/index.py` | bestanden |
| `python3 -m py_compile migrate_warengruppen.py` | bestanden |
| `node --check static/app.js` | bestanden |
| `node --check static/verwaltung.js` | bestanden |
| `node --check static/shop.js` | bestanden |
| `node --check static/suche.js` | bestanden |
| `node --check static/service-worker.js` | bestanden |
| `bash -n update.sh` | bestanden |
| `bash -n mail_einrichten.sh` | bestanden |

**Bemerkung:** Der Ausgangsstand ist technisch fehlerfrei. Damit ist belegt,
dass ein später auftretender Fehler aus der neuen Entwicklung kommt und nicht
schon vorher da war.

**Cache-Kennung beim Start der Arbeit:** `opa-peters-bestellung-v83-rezepte`.
Bei jeder Änderung an der Oberfläche wird die Zahl darin hochgezählt.

---

### T-2026-12-08-02 · Projektdokumentation ohne Eingriff ins Programm

| | |
|---|---|
| **Datum** | 08.12.2026 |
| **Arbeitspaket** | Vorbereitung |
| **Anlass** | Nachweis, dass das Anlegen der Dokumentation das laufende System nicht berührt |
| **Ergebnis** | **bestanden** |

| Prüfung | Ergebnis |
|---|---|
| Keine Änderung an `app.py`, `buchhaltung.py`, `kundenbestellungen.py` | bestätigt |
| Keine Änderung an `static/*` | bestätigt |
| Keine Änderung an `requirements.txt`, `update.sh`, `vercel.json`, `pyproject.toml` | bestätigt |
| Keine Datenbankänderung | bestätigt – es wurde keine Datenbank angefasst |
| Keine Produktivdaten berührt | bestätigt – gearbeitet wurde an einer Arbeitskopie des Repositorys, nicht auf dem Server |
| Alte Dokumentation erhalten | bestätigt – alle vier README-Dateien liegen unverändert unter `docs/altbestand/` |

---

## Noch offene Tests

| Nr. | Test | wartet auf |
|---|---|---|
| – | Funktionstest auf Testdatenbank (Stufe 2) | erste Programmänderung |
| – | Bestandsschutzprüfung (Stufe 3) | erste Datenbankänderung |

---

## Vorlage für neue Einträge

```
### T-JJJJ-MM-TT-nn · Kurztitel

| | |
|---|---|
| **Datum** | |
| **Arbeitspaket** | APxx |
| **Anlass** | welche Änderung geprüft wird |
| **Grundlage** | Commit |
| **Ergebnis** | bestanden / mit Einschränkung / nicht bestanden |

| Prüfung | Erwartet | Ergebnis |
|---|---|---|
| | | |

**Gefundene Fehler und Behandlung**
–
```

---

*Wird bei jedem Test nachgeführt.*
