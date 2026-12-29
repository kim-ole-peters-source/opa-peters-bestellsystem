# Rechteprüfung der älteren Verwaltungsseiten – verbindliche Übersicht

**Stand:** 12.12.2026 (Abnahme AP04). Verbindlich nachzuführen bei jedem Arbeitspaket.

**Ausgangslage:** Die älteren Verwaltungsseiten prüfen heute nur „angemeldeter Verwaltungsbenutzer“.
Ein Benutzer mit eingeschränkter Rolle (z. B. Service) erreicht sie, soweit sie nicht in AP04/AP05
ausdrücklich abgesichert wurden. Einkaufspreise sind bereits überall durch das Recht
`einkaufspreise.sehen` geschützt (Seiten, Formulare und Speichern).

**Grundsatz:** Jede Seite und jede Speicheraktion prüft serverseitig das passende Recht – nicht nur
das Ausblenden im Menü. Jedes Paket testet das mit einem Benutzer ohne Recht (Seitenaufruf und direkter POST).

| Nr. | Seiten (Adressen) | Soll-Recht | Zuständig | Status |
|---|---|---|---|---|
| R1 | Artikel und Preise, Lieferanten, Prüfliste, Preisseiten (`/admin/artikel*`, `/admin/lieferanten*`, `/admin/stammdaten*`, `/admin/preisliste*`, `/admin/kalkulation/preise*`) | `sortiment.verwalten`, Preise zusätzlich `einkaufspreise.sehen` | AP04 | **erledigt** (getestet) |
| R2 | Interne Bestellungen: `/admin/orders*`, `/admin/order-items*`, `/admin/einkauf*`, Bestelllisten | `bestellungen.verwalten`; Kosten zusätzlich `einkaufspreise.sehen` | AP05 | siehe Abschnitt „Fortschreibung AP05“ unten |
| R3 | Alte Sortimentsformulare: `/admin/products`, `add-product`, `edit-product`, `delete-product`, `bulk-products`, `categories`, `add-/delete-/rename-category`, `import*` | `sortiment.verwalten` | AP05 (gleiche Artikel wie die Bestellung) | siehe unten |
| R4 | Nachrichten an Standorte: `/admin/messages*` | `bestellungen.verwalten` | AP12 | offen |
| R5 | Kundenaufträge: `/admin/kundenbestellung*`, `/admin/kundenbestellungen*` | `kundenauftraege.verwalten` | AP07 | erledigt |
| R6 | Rezepte und Kalkulation: `/admin/kalkulation*` (außer Preise), `/admin/rezepte*` | `kalkulation.verwalten` | AP09 | offen |
| R7 | Inventur: `/admin/inventur*` | `inventur.verwalten` | AP09 | offen |
| R8 | *(entfernt am 29.12.2026)* Buchhaltung: `/admin/buchhaltung*` (Seiten, Aktionen, Downloads, Export) | `buchhaltung.verwalten` | AP10 | **erledigt** (getestet in `ap10test_web.py`: alle Rollen, Seiten, Downloads und direkte POSTs; Benutzer eines anderen Unternehmens gesperrt) |
| R9 | Personal, Zeiten, Aufgaben, Cockpit-Inhalte: `/admin/time*`, `/admin/employees`, `/admin/aufgaben*`, `/admin/cockpit-content` | `personal.verwalten`; Löhne zusätzlich `loehne.sehen` | AP11 | offen |
| R10 | Standorte, Einstellungen, Sicherung, Geräte: `/admin/location*`, `/admin/locations`, `/admin/settings*`, `/admin/backup`, `/admin/geraete*` | `einstellungen.verwalten`, `sicherung.verwalten`, `geraete.verwalten` | AP13 (Gesamtprüfung; Sicherung/Geräte teils bereits in AP02) | offen |
| R11 | Standortbereich (Bestellung, Cockpit, Bestellsuche) | Standortanmeldung; nie Verwaltungsdaten | AP03/AP05 | AP03 getestet, AP05 erweitert |

## Warengruppennamen sind systemweit eindeutig (verbindlich zu lösen)

`categories.name` ist heute **global eindeutig**. Zwei Unternehmen könnten daher nicht dieselbe
Warengruppe („Zutaten“, „Eis“) führen, und das Anlegen in Unternehmen B würde an Unternehmen A scheitern.

* **Muss gelöst sein, bevor ein weiteres Unternehmen freigeschaltet wird.** Die Sperre der
  Unternehmensanlage bleibt bis dahin bestehen.
* Lösung: Eindeutigkeit je Unternehmen (`unternehmen_id` + Name). Das ist eine **nicht-additive**
  Datenbankänderung (Tabelle muss neu aufgebaut werden) und braucht nach CLAUDE.md §4 Begründung,
  Test, Sicherung und **ausdrückliche Freigabe** des Betreibers.
* Zuständig: eigener Schritt „Mandantenfreigabe“, spätestens AP13; zusammen mit der leeren
  Mandantenliste (`docs/MANDANTEN_ABFRAGEN.md`) und den Zugriffstests als Bedingung.
* Status: **offen, verbindlich**.


## Fortschreibung AP05 (12.12.2026)

- **R2 erfüllt:** `/admin/orders*`, `/admin/order-items*`, `/admin/einkauf*`, `/admin/bestellungen*` verlangen `bestellungen.verwalten` – Seitenaufruf (403) und POST. Kosten, Preise und Kostenschätzung nur mit `einkaufspreise.sehen`; ohne dieses Recht wird der Preis nicht einmal aus der Datenbank gelesen. Test: bestelltest B10f/g, B13a–f.
- **R3 erfüllt:** Alte Sortimentsformulare verlangen `sortiment.verwalten` (GET und POST). Test: B13a/b.
- **R11 erweitert:** Standorte öffnen nur PDFs der eigenen Bestellungen (B12) und keine Verwaltungsseiten (B13f).
- Neu: PIN-Verwaltung verlangt `personal.verwalten` (B13c/d).

## AP06 – Onlineshop
- `/admin/shop*` (Produkte, Regeln, Geräte): Recht `sortiment.verwalten`; `/admin/shop/bestellungen` und „Erneut übergeben": `kundenauftraege.verwalten` (die Aktion braucht auf der Seite zusätzlich Zugang zur Verwaltung; ein Benutzer nur mit diesem Recht sieht die Liste, der Knopf wirkt nur, wenn er auch `sortiment.verwalten` hat – bewusst streng, ggf. in AP07 verfeinern). Test: shoptest_web W8a–e.
- Öffentlich ohne Anmeldung: nur `/shop*`, `/shop-bild/*`, `/api/shop/*` (Lesen des Katalogs, Preis, Termine, Bestellen). Keine Einkaufspreise, Artikelnummern, Personal- oder Buchhaltungsdaten in Seiten und Antworten (W3c, W3j, W8f).
- Schreibende öffentliche Aufrufe verlangen die Herkunftsprüfung (W5a/b) und die Formularmarke.


## AP11 – Personalverwaltung (12.12.2026)

- Alle Adressen `/admin/personal*` (Seiten, Aktionen, Download) verlangen ihr eigenes Recht; die Prüfung steht zentral vor der Seitenlogik und noch einmal in der Aktion bzw. im Download. Die alten Adressen `/admin/time*`, `/admin/employees`, `/admin/task-report` verlangen dasselbe Recht und leiten um.
- Sätze, Beträge, Lohnvorbereitung und Export mit Beträgen: nur `loehne.sehen`; ohne das Recht werden Vergütungsdaten nicht einmal entschlüsselt (Test L8). Die bloße Berechtigung zur Arbeitszeitfreigabe berechtigt **nicht** zur Einsicht in Vergütungsdaten (Test W26, W44).
- Krankheit: Erfassen und Ansehen nur mit `personal.abwesenheit_details`; im Kalender ohne dieses Recht nur „Nicht verfügbar“.
- Standortgerät: nur mit Standort-Anmeldung und `location_can_time`; zeigt vor der PIN keine Namen. Standortmitarbeiter sehen nie Daten anderer Mitarbeiter.
- Getestet über echte Anfragen für alle Rollen (`ap11test_web.py`, W23–W26, W44–W46). **Ausstehend (B-6):** vollständige Mandantentrennung der übrigen Bereiche; weitere Unternehmen bleiben gesperrt.

## AP12 – Rechte der neuen Adressen

| Adresse | Recht |
|---|---|
| `/admin/benachrichtigungen`, `/einstellungen`, `/oeffnen`, `/aktion/*` | angemeldet mit Benutzerkonto (nicht Notfallzugang); Sichtbarkeit je Meldungsart nach deren Recht |
| `/api/benachrichtigungen/*`, `/api/suche`, `/admin/suche` | angemeldet; Treffer nur aus Bereichen, für die **alle** nötigen Rechte vorliegen |
| Geräteaktionen | nur eigene Geräte |
