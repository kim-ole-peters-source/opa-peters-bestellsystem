# Fahrplan – die 13 Arbeitspakete

**Stand:** 8. Dezember 2026 · **Grundlage:** `docs/MASTERAUFTRAG.md` Abschnitt B

Die Pakete bauen aufeinander auf und werden in dieser Reihenfolge abgearbeitet.
Es wird immer nur das freigegebene Paket bearbeitet. Die Freigabe eines Pakets
ist keine Freigabe zur produktiven Veröffentlichung.

**Aktuelle Freigabe: nur Dokumentationsübernahme und AP01.**

---

## Übersicht

| Paket | Titel | Status | Hängt ab von |
|---|---|---|---|
| AP01 | Bestandsaufnahme und technische Architektur | **zur Abnahme** (08.12.2026) | – |
| AP02 | Unternehmen, Benutzerrechte, Sicherheit und Datensicherung | offen | AP01 |
| AP03 | Firmendesign, Navigation und Dashboards | **bedingt abgenommen** (08.12.2026) | AP02 |
| AP04 | Artikel- und Lieferantenstammdaten | **umgesetzt, wartet auf Abnahme** (Branch `ap04-stammdaten`) | AP02 |
| AP05 | Interne Warenbestellungen | **bedingt abgenommen** (12.12.2026) | AP04 |
| AP06 | Öffentlicher Onlineshop / WordPress | **bedingt abgenommen** (Branch `ap06-onlineshop`) | AP04, **Regeln aus AP08** |
| AP07 | Kundenaufträge, Abholung, Änderungswünsche und E-Mail | offen | AP02, AP06; Dokument-/Mail-Grundlage mit AP09/AP10 |
| AP08 | Produktionsplanung und Unternehmenskalender | **umgesetzt, wartet auf Abnahme** (Branch `ap08-produktion`) | AP07 |
| AP09 | Rezepturen, Kalkulation, Einkaufspreise und Inventur | offen | AP04; Dokument-/Mail-Grundlage mit AP07/AP10 |
| AP10 | Buchhaltungsassistent und Steuerberaterexport | **aufgehoben** (Betreiber, 29.12.2026; Bereich entfernt) | AP09 (gemeinsame Dokumentenablage) |
| AP11 | Mitarbeiterverwaltung, Zeiterfassung, Urlaub und Lohnvorbereitung | zur Abnahme (12.12.2026, Branch `ap11-personalverwaltung`) | AP02 |
| AP12 | Globale Suche, Benachrichtigungszentrale und Push | zur Abnahme | AP04–AP11 (durchsucht und meldet deren Daten) |
| AP13 | Gesamttests, Performance und kontrollierter Produktivbetrieb | offen | alle |

**Status:** offen · in Arbeit · zur Abnahme · freigegeben · zurückgestellt

### Die Abhängigkeit, die aus der Reihenfolge fällt

Der Masterauftrag weist ausdrücklich darauf hin: **AP06 braucht die Regeln aus
AP08.** Der öffentliche Shop muss Abholtermine anbieten, und welche Termine
möglich sind, entscheidet die Produktionsplanung aus AP08 – die erst zwei
Pakete später gebaut wird.

Vorgeschlagene Lösung (umgesetzt in AP01, siehe `ARCHITEKTUR.md` Abschnitt 8):
In AP06 wird eine **vorgezogene Schnittstelle** definiert – eine einzelne
Funktion „welche Abholtermine sind für dieses Produkt möglich?", die zunächst
mit den festen Standardwerten aus AP08-3 und AP08-4 antwortet (Vorlauf 3 bzw.
7 Kalendertage, Produktion Mo/Di/Do/Fr). AP08 ersetzt dann nur die Innenseite
dieser Funktion durch die konfigurierbare Logik. Der Shop muss dafür nicht
angefasst werden. Die öffentliche Terminwahl wird erst produktiv freigegeben,
wenn sie vollständig getestet ist (AP06-15).

Zweite gemeinsame Grundlage: **AP07, AP09 und AP10 nutzen dieselbe Dokument-
und E-Mail-Basis.** Sie wird in AP07 erstmals gebaut und von AP09 und AP10
mitgenutzt – keine zweite Dokumentenablage (AP09-15, AP10-9).

---

## AP01 – Bestandsaufnahme und technische Architektur

**Ziel** Belastbar wissen, was das System heute kann, wo es hakt und wie der
Weg zur Zentrale aussieht – bevor eine Zeile Programm geändert wird.

**Umfang** Vollständige Analyse von Code, Datenbanken, Schnittstellen,
Deployment und Dokumentation. Ist/Soll-Matrix über alle Anforderungen.
Zielarchitektur, Migrationsreihenfolge, Sicherungs- und
Wiederherstellungsplan, Abhängigkeitsplan. Nichtproduktive Tests der
bestehenden Abläufe. **Keine** Programmänderung.

**Anforderungen** AP01-1 bis AP01-13

**Ergebnisdateien** `docs/AP01_BESTANDSAUFNAHME.md`, `docs/ARCHITEKTUR.md`,
`docs/TESTPROTOKOLL.md`

**Abnahmekriterien**

1. Ist/Soll-Matrix über alle Anforderungen des Masterauftrags liegt vor
2. Architekturvorschlag mit begründeten Entscheidungen liegt vor
3. Risiken und konkret fehlende Zugänge sind benannt
4. Migrations- und Sicherungsplan liegt vor
5. Testergebnisse sind dokumentiert, nicht ausgeführte Tests benannt
6. Keine Änderung an produktiven Daten oder Programmabläufen
7. Keine Veröffentlichung

**Risiken** Ohne Zugang zu Server, Mailkonten und WordPress bleiben Teile der
Prüfung „nicht prüfbar" – diese Punkte sind als solche gekennzeichnet und
werden nachgeholt, sobald der Zugang geklärt ist.

---

## AP02 – Unternehmen, Benutzerrechte, Sicherheit und Datensicherung

**Ziel** Das Fundament: mehrere Unternehmen strikt getrennt, persönliche
Konten mit echten Rollen, abgesicherte Anmeldung, geprüfte Datensicherung.

**Umfang** Mandantenfähigkeit, Rollen- und Rechtesystem mit serverseitiger
Durchsetzung, Mitarbeiter-PIN auf gemeinsam genutzten Standortgeräten,
Geräteverwaltung, Zwei-Faktor-Anmeldung, Audit-Protokoll, Sicherungsbereich mit
externer Sicherung und getesteter Wiederherstellung.

**Nicht dazu** privates Mitarbeiterportal (N7), Einkaufs- und Gehaltsdaten für
Standortmitarbeiter (AP02-12)

**Anforderungen** AP02-1 bis AP02-23

**Abhängigkeiten** AP01 abgenommen. Dieses Paket ist die Voraussetzung für
praktisch alles Weitere, weil ab hier jeder Datensatz einem Unternehmen gehört.

**Datenbank** Neue Tabellen für Unternehmen, Benutzer, Rollen, Geräte,
Sitzungen, Audit; `unternehmen_id` als neue Spalte an allen Datentabellen.
Rein additiv. Die Zuordnung der heutigen Daten erfolgt erst nach Bestätigung
durch den Betreiber (AP02-5).

**Abnahmekriterien**

1. Mandantentrennung getestet, einschließlich manipulierter IDs,
   Suchvorschlägen, Dateidownloads und Exporten
2. Rollen, Mitarbeiter-PIN, Zwei-Faktor-Anmeldung und Gerätewiderruf getestet
3. Backup erzeugt **und Wiederherstellung tatsächlich geprüft**

**Risiken** Die nachträgliche Zuordnung bestehender Daten zu einem Unternehmen
ist der heikelste Schritt des gesamten Vorhabens. Er braucht Sicherung,
Stichproben und eine ausdrückliche Bestätigung.

---

## AP03 – Firmendesign, Navigation und Dashboards

**Ziel** Eine einheitliche, aufgeräumte Oberfläche im OPA PETERS Design –
ohne dass eine bestehende Funktion verschwindet.

**Umfang** Gestaltung nach CI (Calder, Creme/Beige/Anthrazit/warmes Grau),
seitliche Navigation, Unternehmensauswahl, Standortfilter, Admin-Dashboard mit
allen offenen Vorgängen, Standort-Dashboard, Tagesaufgaben mit PIN-Erledigung
und Monatsstatistik.

**Anforderungen** AP03-1 bis AP03-13

**Abhängigkeiten** AP02 (Unternehmensauswahl und Rollen müssen existieren)

**Offener Punkt vor Beginn** Nutzungsrechte und Dateien der Schrift Calder
müssen vorliegen (AP03-2). Siehe fehlende Zugänge Z7.

**Abnahmekriterien**

1. Alle vorhandenen Funktionen über die neue Navigation erreichbar
2. Admin- und Standortansicht getrennt, keine vertraulichen Daten im Standort
3. Ausreichende Kontraste und Touchflächen
4. Mobile Tests durchgeführt
5. Aufgabenabschluss per PIN und Monatsstatistik funktionieren

---

## AP04 – Artikel- und Lieferantenstammdaten

**Ziel** Ein Artikel, überall derselbe – in Bestellung, Rezeptur und Inventur.

**Umfang** Artikelstamm je Unternehmen mit Artikelnummer, Einheiten,
Preishistorie, mehreren Lieferanten je Artikel, internen Produktionsstellen und
sonstigen Bezugsquellen, Lieferantenkontakten. Saubere Einheitenumrechnung.

**Anforderungen** AP04-1 bis AP04-11

**Abhängigkeiten** AP02

**Datenbank** Neue Tabellen für Lieferanten (je Unternehmen) und Preishistorie;
Erweiterung von `products` und `produkt_haendler`. Dabei sind die heute
getrennten Lieferantenbestände zusammenzuführen – siehe `AP01_BESTANDSAUFNAHME.md`
Abschnitt 5.

**Abnahmekriterien**

1. Ein Artikel kann in internen Bestellungen, Rezepturen und Inventur verwendet
   werden
2. Preise, Einheiten, Lieferanten und Historie bleiben konsistent
3. Ein verwendeter Artikel kann nicht so gelöscht werden, dass historische
   Bezüge verloren gehen

---

## AP05 – Interne Warenbestellungen

**Ziel** Bestellen am Standort in wenigen Griffen, in der Verwaltung sauber
zusammengefasste Händler- und Standortlisten.

**Umfang** Standortshop mit PIN-Absendung, Tagesmarkierung bereits bestellter
Artikel, Doppelschutz, Aggregation nach Datum/Standort/Kategorie/Lieferant,
A4-Druckliste je Standort, Lieferantenliste mit Preisen und Summen, PDF und
Druck.

**Anforderungen** AP05-1 bis AP05-15

**Abhängigkeiten** AP04 (Einheiten und Preise müssen stimmen, bevor summiert
wird)

**Abnahmekriterien**

1. Test mit Schwarzenbek und Büchen, gleichen Artikeln, verschiedenen Mengen
   und Einheiten und zwei Lieferanten
2. Summen, Tagesmarkierung und Druck korrekt
3. Keine Preisoffenlegung im Standortbereich

---

## AP06 – Öffentlicher Onlineshop / WordPress

**Ziel** Ein moderner Shop auf `opapeters.de`, der alle Produkte aus der
Zentrale bezieht und Termine nach den echten Produktionsregeln anbietet.

**Umfang** Zentrale Produktverwaltung, moderne Produktübersicht und
Detailseite, seitlich öffnender Warenkorb, Mengenrabatte und Upsell,
serverseitige Validierung, Terminwahl nach AP08-Regeln, Mietgeräteverfügbarkeit,
idempotente Schnittstelle, Spam- und Bot-Schutz, Bild- und Ladezeitoptimierung.

**Anforderungen** AP06-1 bis AP06-15

**Abhängigkeiten** AP04 (Produkte) und die **Regeln aus AP08** – über die
vorgezogene Terminschnittstelle, siehe oben

**Offene Punkte vor Beginn** Zugang zu WordPress und WooCommerce, Klärung der
bestehenden Zahlungswege, Entscheidung über einen Bot-Schutz samt Kosten
(Z3, Z8)

**Abnahmekriterien**

1. Mobile Testbestellung mit Varianten, Mengenrabatt, korrektem Preis und Termin
2. Wiederholungsversuch erzeugt keinen Doppelauftrag
3. Begrenzte Mietgeräte bleiben verfügbarkeitsgeprüft

---

## AP07 – Kundenaufträge, Abholung, Änderungswünsche und E-Mail

**Ziel** Jeder Kundenauftrag an einem Platz – mit Abholung, Änderungswünschen
und der zugehörigen E-Mail-Spur.

**Umfang** Erweiterte Auftragsverwaltung, Abholung per PIN mit getrennten
Zuständen für Zahlung und Abholung, Rechnungsanforderung als offene
Admin-Aufgabe, Änderungswunsch-Verfahren vom Standort mit Admin-Freigabe und
Historie, IMAP/SMTP-Anbindung der STRATO-Konten, bestellbezogene Zuordnung,
Antwortvorlagen.

**Anforderungen** AP07-1 bis AP07-20

**Abhängigkeiten** AP02, AP06. Baut die Dokument- und E-Mail-Grundlage, die
AP09 und AP10 mitnutzen.

**Offene Punkte vor Beginn** Zugang zu den STRATO-Mailkonten, Entscheidung über
KI-Entwürfe und deren Kosten (Z4, Z9)

**Abnahmekriterien**

1. Abholung mit Rechnungsanforderung erzeugt eine offene Admin-Aufgabe
2. Änderungswunsch am Standort ändert den Auftrag nicht direkt; die
   Admin-Freigabe aktualisiert Auftrag und Produktion
3. Antwort aus dem Auftrag und Antwort aus Apple Mail erscheinen **einmalig**
   im korrekten Auftrag

---

## AP08 – Produktionsplanung und Unternehmenskalender

**Ziel** Die Produktion plant sich aus den Kundenaufträgen selbst, und alles
Betriebliche steht in einem Kalender.

**Umfang** Automatische Aufgaben für Eistorten, Eispralinen, Eisvitrinen und
Eistonnen mit konfigurierbaren Vorläufen und Produktionstagen, Feiertagen und
Ausnahmen; getrennte Herstellung und Dekoration bei Eistorten; Mietabholung und
Rückgabe; Neuberechnung bei Regeländerungen ohne Überschreiben manueller
Aufgaben; Kalender mit Tages-, Wochen- und Monatsansicht und Filtern.

**Anforderungen** AP08-1 bis AP08-19

**Abhängigkeiten** AP07 (Aufträge und Änderungsfreigaben). Ersetzt die Innenseite
der in AP06 vorgezogenen Terminschnittstelle.

**Abnahmekriterien**

1. Termine für alle vier Produktarten, auch über produktionsfreie Tage,
   Ausnahmen und nach einer Regeländerung
2. Eine Eistorte erzeugt zwei Aufgaben (Herstellung und Dekoration)
3. Eine Auftragsänderung erzeugt keine Duplikate und überschreibt keine
   fertigen Aufgaben
4. Kalenderfilter und manuelle Ausnahme funktionieren

---

## AP09 – Rezepturen, Kalkulation, Einkaufspreise und Inventur

**Ziel** Preise, die stimmen: vom Einkaufsbeleg über die Rezeptur bis zum
Inventurwert.

**Umfang** Rezepturen am Artikelstamm, vollständige Kostenrechnung, Warnungen,
manuelle EK-Pflege mit Historie, Import von PDF-Einkaufsrechnungen mit
Erkennung und Freigabeverfahren, verbesserte Tablet-Inventur mit Preis-Snapshot
beim Abschluss.

**Anforderungen** AP09-1 bis AP09-18

**Abhängigkeiten** AP04. Nutzt die Dokumenten- und Mailgrundlage aus AP07
mit – dieselbe Originalrechnung wird später in AP10 verwendet.

**Abnahmekriterien**

1. Eine freigegebene Preisänderung aktualisiert die Rezepturkosten, **nicht**
   automatisch den Verkaufspreis
2. Eine Rechnung wird nur einmal gespeichert
3. Einheiten und Warnungen sind korrekt
4. Eine offene Inventur rechnet mit neuen Preisen, eine abgeschlossene bleibt
   unverändert

---

## AP10 – Buchhaltungsassistent und Steuerberaterexport

> **Aufgehoben am 29.12.2026 durch den Betreiber.** War umgesetzt, wurde wieder entfernt; der Datenbestand bleibt erhalten.

**Ziel** Der Monatsordner für den Steuerberater entsteht praktisch von selbst.

**Umfang** Import von Kontoauszügen ohne Duplikate, Belegsuche in den
Mailkonten, Zuordnung mit sicheren und unsicheren Treffern, Liste fehlender
Belege, gemeinsame Dokumentenablage mit AP09, monatliches ZIP je Unternehmen.

**Anforderungen** AP10-1 bis AP10-12

**Abhängigkeiten** AP09 (gemeinsame Dokumentenablage)

**Abnahmekriterien**

1. Wiederholter Import erzeugt keine Duplikate
2. Sichere, unsichere und fehlende Zuordnungen sind unterscheidbar und
   korrigierbar
3. Monats-ZIP ist vollständig und mandantensicher

---

## AP11 – Mitarbeiterverwaltung, Zeiterfassung, Urlaub und Lohnvorbereitung

**Ziel** Arbeitszeiten, Abwesenheiten und Vergütung so erfasst und freigegeben,
dass die Monatsübersicht für den Steuerberater stimmt.

**Umfang** Mitarbeiterstammdaten je Unternehmen mit Vergütungshistorie,
PIN-Zeiterfassung mit Pausen und Bemerkungen, Markierung unvollständiger
Buchungen, Freigabeverfahren mit Einzel- und Sammelbestätigung und
Änderungsprotokoll, optionales Arbeitszeitkonto, Urlaub und Abwesenheiten,
monatliche Lohnvorbereitung.

**Nicht dazu** Dienstplanung (N1), vollständige Lohnabrechnung (N2),
automatische Zuschläge (N3)

**Anforderungen** AP11-1 bis AP11-24

**Abhängigkeiten** AP02

**Offener Punkt vor Beginn** Die Berechnungsregeln für Arbeitszeitkonten und
Abwesenheiten sind fachlich und rechtlich zu klären (AP11-17, AP11-23). Unklare
Fälle werden markiert, nicht automatisch gebucht.

**Abnahmekriterien**

1. PIN-Zeiterfassung mit Pausen, Bemerkung, fehlendem Ende und
   Korrekturhistorie
2. Einzel- und Sammelfreigabe
3. Eine Aushilfe ohne Zeitkonto und eine Festangestellte mit Zeitkonto rechnen
   jeweils richtig
4. Urlaub und Krankheit werden getrennt behandelt
5. Monatsübersicht entsteht nur aus bestätigten Daten, Rechte geprüft

---

## AP12 – Globale Suche, Benachrichtigungszentrale und Push

**Ziel** Alles in einem Suchfeld finden und nichts Offenes übersehen.

**Umfang** Suche über alle Bereiche mit Gruppierung, Teilbegriffen und
Tippfehlertoleranz, serverseitig auf Mandant und Rechte beschränkt;
Benachrichtigungszentrale mit Trennung von „gelesen" und „bearbeitet";
konfigurierbare Push-Nachrichten je Admin und Ereignistyp.

**Anforderungen** AP12-1 bis AP12-12

**Abhängigkeiten** AP04 bis AP11 – die Suche kann nur finden, was es gibt

**Abnahmekriterien**

1. Suche findet die richtigen Datensätze und **keine** unberechtigten Treffer
2. Ein Ereignis erzeugt genau eine Nachricht; die offene Aufgabe bleibt beim
   Lesen bestehen
3. Individuelle Push-Einstellungen und tatsächliche Zustellung auf
   unterstützten Testgeräten nachgewiesen – oder ausdrücklich als ungetestet
   gekennzeichnet

---

## AP13 – Gesamttests, Performance und kontrollierter Produktivbetrieb

**Ziel** Nachweisen, dass das Ganze trägt – und erst dann live gehen.

**Umfang** Keine neuen Funktionen. Die 13 End-to-End-Szenarien aus dem
Masterauftrag, Sicherheitstests, Performancemessungen vorher/nachher,
Migrationsabgleich mit Datensatzzahlen und Stichproben, Rückrollplan,
Bedienungsanleitungen, Abschlussbericht.

**Anforderungen** AP13-1 bis AP13-11

**Abhängigkeiten** alle vorherigen Pakete

**Abnahmekriterien**

1. Alle kritischen End-to-End-, Sicherheits-, Migrations- und
   Wiederherstellungstests bestanden
2. Verbleibende Einschränkungen dokumentiert und ausdrücklich akzeptiert
3. Produktiver Betrieb erst nach gesonderter Freigabe

---

## Regeln für den Fahrplan

1. Reihenfolge einhalten; die einzige vorgezogene Abhängigkeit (AP06 ↔ AP08)
   wird über die oben beschriebene Terminschnittstelle gelöst.
2. Nur ein Paket gleichzeitig. Erst Abnahme, dann das nächste.
3. Jeder Zwischenstand bleibt einsetzbar – das System läuft im Betrieb weiter.
4. Beobachtungen außerhalb des Pakets nach `docs/FORTSCHRITT.md`.
5. Änderungen am Fahrplan unten eintragen.

## Änderungen am Fahrplan

| Datum | Änderung | Grund |
|---|---|---|
| 08.12.2026 | Fahrplan als Gerüst mit 13 Paketen angelegt | Vorbereitung der Projektdokumentation |
| 08.12.2026 | Alle 13 Pakete aus dem Masterauftrag ausgearbeitet, Abhängigkeiten und Abnahmekriterien ergänzt; Lösung für AP06 ↔ AP08 vorgeschlagen | Übernahme des Masterauftrags Version 1.0 |

---

*Zuletzt: 8. Dezember 2026.*

## Verbindliche Zuordnungen aus der Abnahme AP03

- **AP07:** Standort-Bestellsuche mit allen relevanten Kundenbestellungen, auch außerhalb des aktuellen Tages.
- **AP11:** persönliche Mitarbeiter-PIN; Tagesaufgaben per PIN abschließen; Mitarbeiter, Standort, Zeitpunkt speichern; monatliche Aufgabenstatistik je Mitarbeiter.
- **Offen:** Calder-Schrift (Z7).
