# Pflichtenheft – OPA PETERS Zentrale

**Stand:** 8. Dezember 2026 · **Status:** Grundgerüst angelegt, Hauptauftrag steht noch aus

Dieses Dokument sammelt **sämtliche Anforderungen** an die Weiterentwicklung des
bestehenden Bestellsystems „OP Bestellung" zur **OPA PETERS Zentrale**. Es ist
die verbindliche Grundlage für alle Arbeitspakete. Steht eine Anforderung nicht
hier, ist sie nicht beauftragt.

---

## 0. Was in diesem Dokument noch fehlt

> **Offen:** Der verbindliche Hauptauftrag und die 13 Arbeitspakete aus dem
> gemeinsam mit ChatGPT erstellten Konzept liegen noch nicht vor. Sobald sie
> übergeben sind, werden sie
>
> - im Wortlaut in Abschnitt 1 (Hauptauftrag) und
> - inhaltlich in Abschnitt 4 (Anforderungen je Arbeitspaket)
>
> eingetragen und der Fahrplan in `docs/FAHRPLAN.md` entsprechend gefüllt.
>
> Die Abschnitte 2 und 3 enthalten die Anforderungen, die bereits verbindlich
> feststehen – sie gelten unabhängig vom Hauptauftrag weiter.

---

## 1. Hauptauftrag

> **Noch zu übergeben.** Hier wird der Hauptauftrag im Wortlaut eingesetzt,
> damit er auch in einem neuen Chat unverändert nachlesbar ist.

**Bisher bekannte Zielsetzung** (aus dem Auftrag vom 8. Dezember 2026):

- Das bestehende OPA PETERS Bestellsystem wird **umfassend zur OPA PETERS
  Zentrale weiterentwickelt**.
- Grundlage ist ein Konzept mit **13 aufeinander aufbauenden Arbeitspaketen**.
- Gearbeitet wird **ausschließlich im bestehenden GitHub-Repository**
  `kim-ole-peters-source/opa-peters-bestellsystem`.
- **Alle bisherigen Funktionen und Daten müssen erhalten bleiben.**
- Es entsteht eine **dauerhafte Projektdokumentation im Repository**, damit
  sämtliche Anforderungen auch in einem neuen Chat erhalten bleiben.
- Die Dokumentation wird **bei jeder weiteren Entwicklung aktualisiert**.
- Bereits vorhandene Projektdokumentation wird **erhalten und sinnvoll
  integriert**.
- Begonnen wird **ausschließlich mit Arbeitspaket 01**.
- **Produktive Daten und Geschäftsabläufe werden zunächst nicht verändert.**

---

## 2. Rahmenanforderungen (verbindlich, gelten durchgehend)

### R1 – Bestandsschutz

| Nr. | Anforderung |
|---|---|
| R1.1 | Keine bestehende Funktion darf ersatzlos entfallen. |
| R1.2 | Keine bestehenden Daten dürfen verloren gehen oder unbrauchbar werden. |
| R1.3 | Datenbankänderungen erfolgen ausschließlich additiv (neue Tabellen, neue Spalten). |
| R1.4 | Strukturänderungen richten sich beim Programmstart selbst ein; kein Handarbeitsschritt auf dem Server. |
| R1.5 | Jeder Zwischenstand muss lauffähig und einsetzbar sein – das System ist im täglichen Betrieb. |

### R2 – Arbeitsweise

| Nr. | Anforderung |
|---|---|
| R2.1 | Es wird ausschließlich im bestehenden Repository entwickelt, kein Parallelprojekt. |
| R2.2 | Es wird genau ein freigegebenes Arbeitspaket bearbeitet, in der Reihenfolge des Fahrplans. |
| R2.3 | Vor jedem Commit laufen die Prüfungen aus `CLAUDE.md`, Abschnitt 8. |
| R2.4 | Jede Änderung wird in `docs/CHANGELOG.md`, `docs/FORTSCHRITT.md` und `docs/TESTPROTOKOLL.md` nachgeführt. |
| R2.5 | Das Einspielen auf den Server erfolgt durch den Betreiber über `./update.sh`. |

### R3 – Technischer Rahmen

| Nr. | Anforderung |
|---|---|
| R3.1 | Python 3 mit Standardbibliothek, Webserver über `http.server`. Kein Framework-Wechsel. |
| R3.2 | SQLite bleibt die Datenbank. |
| R3.3 | Kein Build-Schritt für die Oberfläche. |
| R3.4 | Neue Pakete nur nach Rückfrage und mit Begründung. |
| R3.5 | Zugangsdaten ausschließlich über Umgebungsvariablen, niemals im Repository. |

### R4 – Bedienbarkeit

| Nr. | Anforderung |
|---|---|
| R4.1 | Die Oberfläche muss **übersichtlicher** werden – Bestellseite, Verwaltungsbereich und Zeiterfassung sind über die Zeit unübersichtlich geworden. |
| R4.2 | Alles muss am Handy bedienbar sein; das Team arbeitet überwiegend mobil. |
| R4.3 | Deutsche Oberfläche, verständliche Begriffe, keine Fachsprache. |
| R4.4 | Wird an der Oberfläche etwas geändert, wird die Cache-Kennung im Service-Worker hochgezählt, damit Geräte den neuen Stand laden. |

---

## 3. Bekannte fachliche Anforderungen

Diese Anforderungen sind bereits festgelegt und bleiben gültig, unabhängig
davon, in welchem Arbeitspaket sie umgesetzt werden.

### F1 – Betriebsstruktur

| Nr. | Anforderung |
|---|---|
| F1.1 | Das System deckt die Standorte **Schwarzenbek**, **Büchen** und den Bereich **Produktion** ab. |
| F1.2 | Je Standort gibt es eigene Zugänge, eigenes Sortiment, eigenen Mindestbestand. |
| F1.3 | Rollen je Standort: Standort, B2B Kunde, Nur Bestellungen, Nur Zeiterfassung, Filialleitung. |

### F2 – Bestellwesen

| Nr. | Anforderung |
|---|---|
| F2.1 | Interne Standortbestellungen bleiben vollständig erhalten. |
| F2.2 | Bestell-Mails gehen **nicht pro Bestellung** heraus, sondern als **eine Zusammenfassung täglich um 6 Uhr** mit den Bestellungen des Vortags. |
| F2.3 | Einkaufsliste nach Händler bleibt erhalten. |
| F2.4 | Sammel-PDF über mehrere Bestellungen bleibt erhalten. |
| F2.5 | Mehrfachbearbeitung von Produkten bleibt erhalten; Produktname, Gebindegröße und Bilder bleiben ausdrücklich Einzelbearbeitung. |

### F3 – Inventur

| Nr. | Anforderung |
|---|---|
| F3.1 | Mitarbeiter zählen die Inventur **je Standort** am Handy. |
| F3.2 | Im Verwaltungsbereich entsteht daraus ein **zusammengefasstes Inventurdokument, nach Standorten gegliedert**. |
| F3.3 | Freie Meldungen des Teams bleiben möglich. |

### F4 – Zeiterfassung

| Nr. | Anforderung |
|---|---|
| F4.1 | Zeiterfassung läuft durchgehend in deutscher Zeit (`Europe/Berlin`). |
| F4.2 | Mitarbeitersummen dürfen nicht doppelt gezählt werden. |
| F4.3 | Monatsauswertung geht als Excel-Datei an die hinterlegte Adresse. |
| F4.4 | Rollen mit ausschließlich Zeiterfassung sehen keine Bestellfunktionen. |

### F5 – Buchhaltung

| Nr. | Anforderung |
|---|---|
| F5.1 | Bestellsystem und Buchhaltungsprogramm werden **zusammengeführt**. |
| F5.2 | Belege werden aus Mailkonten und Händlerportalen gesammelt und Kontoauszugszeilen zugeordnet. |
| F5.3 | Das System lernt aus bestätigten Zuordnungen. |
| F5.4 | Monatsabschluss und Export zur Weitergabe bleiben erhalten. |
| F5.5 | Buchhaltungssoftware im Einsatz: Lexware Office, Belege-Weitergabe an DATEV. |

### F6 – Kundenbestellungen aus dem Webshop

| Nr. | Anforderung |
|---|---|
| F6.1 | Webshop-Bestellungen, Vitrinen-Reservierungen und Eistonnen-Anfragen von `opapeters.de` laufen automatisch ein. |
| F6.2 | Die Schnittstelle bleibt signiert; ohne gültige Signatur wird nichts angenommen. |
| F6.3 | Wiederholte Übergabe derselben Bestellung aktualisiert sie, statt sie doppelt anzulegen. |
| F6.4 | Gelöschte Vorgänge werden beim automatischen Nachfassen nicht wieder eingeliefert. |
| F6.5 | Liste, Abholkalender, Detailansicht, Unterlagen und Produktionsauftrag bleiben erhalten. |

### F7 – Kalkulation

| Nr. | Anforderung |
|---|---|
| F7.1 | Aus einem Rezept werden Portionskosten und ein realistischer Verkaufspreis berechnet. |
| F7.2 | Die Zielmarge wird als Aufschlagsfaktor hinterlegt. |
| F7.3 | Einkaufspreise und Gebindeangaben sind pflegbar, auch über Import. |
| F7.4 | Sorten, bei denen Angaben fehlen, werden als „noch nicht rechenbar" ausgewiesen. |

### F8 – Cockpit, Aufgaben, Nachrichten

| Nr. | Anforderung |
|---|---|
| F8.1 | Tagesaufgaben und Aufträge je Standort bleiben erhalten. |
| F8.2 | Musteraufgaben lassen sich mit einem Klick aktivieren. |
| F8.3 | Nachrichten zwischen Standort und Zentrale bleiben erhalten. |
| F8.4 | Push-Nachrichten bei neuen Bestellungen, Zeiteinträgen und Kundenbestellungen bleiben erhalten; ein Antippen führt direkt zum Vorgang. |

### F9 – Zurückgestellt

| Nr. | Anforderung |
|---|---|
| F9.1 | Tagesabschluss und Kassenabschluss wurden im November 2026 entfernt, weil sie nicht zuverlässig liefen. Ein Neuaufbau ist gewünscht, aber **noch nicht beauftragt**; die Anbindung an das Lightspeed-Kassensystem ist dabei zu klären. |

---

## 4. Anforderungen je Arbeitspaket

> **Noch zu übergeben.** Je Arbeitspaket werden hier die Anforderungen im
> Wortlaut festgehalten und mit Nummern (`AP01-1`, `AP01-2`, …) versehen, damit
> im Testprotokoll und im Änderungsverzeichnis darauf verwiesen werden kann.

| Paket | Anforderungen |
|---|---|
| AP01 | noch zu übergeben |
| AP02 | noch zu übergeben |
| AP03 | noch zu übergeben |
| AP04 | noch zu übergeben |
| AP05 | noch zu übergeben |
| AP06 | noch zu übergeben |
| AP07 | noch zu übergeben |
| AP08 | noch zu übergeben |
| AP09 | noch zu übergeben |
| AP10 | noch zu übergeben |
| AP11 | noch zu übergeben |
| AP12 | noch zu übergeben |
| AP13 | noch zu übergeben |

---

## 5. Abgrenzung – was nicht Teil des Auftrags ist

| Nr. | Nicht beauftragt |
|---|---|
| N1 | Wechsel der technischen Grundlage (anderes Framework, andere Datenbank) |
| N2 | Neubau des Systems von Null |
| N3 | Produktivbetrieb bei einem anderen Anbieter; Vercel bleibt reiner Testbetrieb |
| N4 | Änderungen an der WordPress-Seite `opapeters.de` selbst – nur die Schnittstelle dorthin ist Thema |
| N5 | Neuaufbau von Tagesabschluss und Kassenabschluss, solange nicht ausdrücklich beauftragt (siehe F9.1) |

---

## 6. Alte Projektdokumentation

Die vorhandene Dokumentation bleibt erhalten und liegt unter
`docs/altbestand/`. Sie ist weiterhin Teil des Pflichtenhefts, soweit sie
fachliche Festlegungen enthält:

| Datei | weiterhin gültig |
|---|---|
| `README_KUNDENBESTELLUNGEN.md` | **ja** – maßgebliche Beschreibung der Webshop-Schnittstelle, Quellen, Nummernkreise und Löschlogik |
| `README_AENDERUNGEN_MEHRFACHBEARBEITUNG.md` | **ja** – Festlegungen zur Mehrfachbearbeitung von Produkten (siehe F2.5) |
| `README_AENDERUNGEN.md` | teilweise – beschreibt eine frühere Änderungsrunde; die Hinweise zu Vercel sind überholt |
| `README_SCHRITT_FUER_SCHRITT.md` | **nein** – überholte Einrichtungsanleitung für Vercel; enthält Schritte, die heute falsch wären (Datenbank ins Repository hochladen). Nur als Historie aufbewahrt |

---

*Wird fortgeschrieben, sobald Anforderungen dazukommen oder sich ändern.
Zuletzt: 8. Dezember 2026.*
