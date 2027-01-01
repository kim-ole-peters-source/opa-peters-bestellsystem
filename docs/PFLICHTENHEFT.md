# Pflichtenheft – OPA PETERS Zentrale

**Stand:** 8. Dezember 2026 · **Grundlage:** `docs/MASTERAUFTRAG.md` Version 1.0 vom 08.12.2026

Sämtliche Anforderungen mit eindeutigen Nummern. Jede Nummer ist einem
Arbeitspaket zugeordnet, damit im Testprotokoll und im Änderungsverzeichnis
darauf verwiesen werden kann.

**Maßgeblich ist der Masterauftrag im Wortlaut.** Dieses Pflichtenheft
erschließt ihn, ersetzt ihn aber nicht. Wo eine Formulierung hier knapper ist,
gilt der Masterauftrag.

**Nummernkreise**

| Kreis | Inhalt |
|---|---|
| `G1`–`G7` | Unverhandelbare Grundregeln (Masterauftrag A1) |
| `E1`–`E12` | Entwicklung, Datensicherheit, Freigabe (A2) |
| `B1`–`B4` | Dokumentation und Abnahme (A3) |
| `AP01-x` … `AP13-x` | Fachliche Anforderungen je Arbeitspaket (B) |
| `N1`–`N14` | Ausdrücklich **nicht** beauftragt |
| `A1`–`A14` | Bestandsfunktionen, die erhalten bleiben müssen |

---

## 1. Unverhandelbare Grundregeln

| Nr. | Anforderung |
|---|---|
| G1 | Ausschließlich am bestehenden Repository und an der vorhandenen Anwendung arbeiten. Keine neue unabhängige Software, kein zweites produktives Bestellsystem, kein vollständiger Neubau ohne ausdrückliche Entscheidung. |
| G2 | Sämtliche vorhandenen Daten, Funktionen und Geschäftsprozesse erhalten, soweit Änderungen nicht ausdrücklich beauftragt sind. |
| G3 | Vorhandene Module vor Änderungen analysieren, dann erweitern und vereinheitlichen. Keine doppelten Funktionen, keine parallele Datenpflege. |
| G4 | Zentrale Stammdaten innerhalb eines Unternehmens, strikte Datentrennung zwischen Unternehmen. Keine automatische unternehmensübergreifende Synchronisierung – auch nicht von Mitarbeitern, Lieferanten, Kunden oder Artikeln. |
| G5 | Modular, sicher, wartbar, erweiterbar. Geeignete vorhandene Technologien bevorzugen. Neue Abhängigkeiten und Architekturänderungen begründen. Zusätzliche laufende Kosten und kostenpflichtige KI-Dienste nur nach Freigabe. |
| G6 | Einheitliches OPA PETERS Firmendesign, optimiert für Computer, MacBook, iPhone, iPad und Standort-Tablets. |
| G7 | Keine unbestellten Zusatzfunktionen. |

## 2. Entwicklung, Datensicherheit und Freigabe

| Nr. | Anforderung |
|---|---|
| E1 | Kleine, nachvollziehbare Änderungen in Entwicklungsbranches im bestehenden Repository. |
| E2 | Tests in einer geschützten Umgebung derselben Anwendung mit synthetischen oder anonymisierten Daten. Keine zweite produktive Anwendung. |
| E3 | Keine ungeprüften Änderungen direkt auf dem Live-Server. Fehlt ein Testsystem, ist das als Blocker zu benennen und ein sicherer Vorschlag vorzulegen. |
| E4 | Ermitteln, wie produktive Datenbank, Einstellungen, Uploads, Dokumente, E-Mail-Zugangsdaten und Deployment tatsächlich verwaltet werden. |
| E5 | Vor produktiven Änderungen: konsistente Sicherung, gesicherte Schlüssel, dokumentierter Wiederherstellungsplan, überprüfte Wiederherstellung, Freigabe. |
| E6 | Keine produktiven Datenbanken, Einstellungen mit Geheimnissen, Personal- oder Kundendaten in Git. Geheimnisse nicht in Berichten ausgeben. |
| E7 | Unsichere Alt-Konfiguration oder offengelegte Geheimnisse ohne Geheimniswerte dokumentieren und kontrollierte Rotation einplanen. |
| E8 | Additive, versionierte Datenbankmigrationen mit Integritätsprüfung. Nicht-additive Migrationen nur nach Begründung, Test, Sicherung und Freigabe. |
| E9 | Keine stillen Datenverluste. Idempotenz, Transaktionen, parallele Zugriffe und Rückrollmöglichkeiten sicherstellen. |
| E10 | Betriebliche Kalendertage in `Europe/Berlin`. |
| E11 | Bei jedem Paket Auswirkungen prüfen auf Bestand, Datenbank, Schnittstellen, Sicherheit, Datenschutz, Berechtigungen, Performance, mobile Bedienung, Kosten und Rückrollfähigkeit. |
| E12 | Alle neuen Module setzen Mandanten- und Standortberechtigungen serverseitig durch. Keine vertraulichen Daten in Browserantworten, Logs, Benachrichtigungen oder Exporten für Unberechtigte. |

## 3. Dokumentation und Abnahme

| Nr. | Anforderung |
|---|---|
| B1 | Die acht Dokumentationsdateien pflegen (siehe `CLAUDE.md`, Abschnitt 12). Keine zweite, konkurrierende Dokumentation. |
| B2 | Nach jedem Paket auf Deutsch berichten: Umsetzung, offene Punkte, Änderungen an Bestandsfunktionen und Dateien, Migrationen, tatsächlich ausgeführte Tests mit Ergebnissen, Risiken, Voraussetzungen, Kosten, Schritte für den eigenen Funktionstest, Rückrollmöglichkeit, Commit/Branch. |
| B3 | Ungetestete Funktionen ausdrücklich kennzeichnen. |
| B4 | Das nächste Paket erst nach Freigabe beginnen. Die Freigabe eines Pakets ist keine Freigabe zur produktiven Veröffentlichung. |

---

## 4. Anforderungen je Arbeitspaket

### AP01 – Bestandsaufnahme und technische Architektur

| Nr. | Anforderung |
|---|---|
| AP01-1 | Vollständiges Repository analysieren: `app.py`, `buchhaltung.py`, `kundenbestellungen.py`, `static/`, bestehende Dokumentation, Deployment-Konfiguration. |
| AP01-2 | Die Angaben des bisherigen Berichts (Python, SQLite, `settings.json`, ca. 40 Tabellen, zahlreiche Routen) anhand des Codes bestätigen, ohne Geheimnisse auszugeben. |
| AP01-3 | Projektstruktur, Datenbanktabellen, Geschäftslogik, Benutzer- und Standortverwaltung, interne und externe Bestellungen, Kundenverwaltung, Rezepturen, Kalkulation, Inventur, Buchhaltung, Zeiterfassung, Artikelverwaltung, Schnittstellen, E-Mail und Hosting untersuchen. |
| AP01-4 | Ist/Soll-Matrix für alle Anforderungen des Masterauftrags: vorhanden, teilweise vorhanden, fehlt, nicht prüfbar. |
| AP01-5 | Doppelte Stammdaten zeigen und geeignete Zusammenführung ohne Verlust historischer Daten vorschlagen. |
| AP01-6 | SQLite und Serverarchitektur prüfen auf Mehrbenutzerbetrieb, Transaktionen, parallele Zugriffe, Mandantenfähigkeit, Hintergrundprozesse, Migrationen und Sicherungen. |
| AP01-7 | Tatsächliche STRATO-Voraussetzungen prüfen, soweit Zugriff möglich: Tarif, Laufzeitumgebung, Speicher, HTTPS, Cron/Hintergrundprozesse, Mail, Dateizugriff, Staging, Backup, Deployment. Keinen vorhandenen oder ausreichenden Zugang annehmen. |
| AP01-8 | WordPress-Anbindung prüfen. |
| AP01-9 | Sicherheitsrisiken und bestehende Tests dokumentieren. |
| AP01-10 | Zielarchitektur, Migrationsreihenfolge, Sicherungs-/Wiederherstellungsplan und Abhängigkeitsplan erstellen. Berücksichtigen: AP06 benötigt die Regeln aus AP08; AP07/AP09/AP10 nutzen gemeinsame Dokument- und E-Mail-Grundlagen. |
| AP01-11 | Vorgezogene Schnittstellen bei Bedarf definieren, ohne unfreigegebene Pakete umzusetzen. |
| AP01-12 | Bestehende Geschäftsprozesse mit geeigneten nichtproduktiven Tests prüfen, sofern möglich. |
| AP01-13 | Keine Änderungen an produktiven Daten oder Programmabläufen. Nur Dokumentation und ausdrücklich gekennzeichnete nichtproduktive Testhilfen. Keine Veröffentlichung. |

### AP02 – Unternehmen, Benutzerrechte, Sicherheit und Datensicherung

| Nr. | Anforderung |
|---|---|
| AP02-1 | Mehrere Unternehmen in einer gemeinsamen Verwaltungsoberfläche, z. B. OPA PETERS Eis, OPA PETERS Feine Kost, OLIVICIO. |
| AP02-2 | Je Unternehmen vollständig eigene Standorte, Mitarbeiter, Kunden, Artikel, Produkte, Rezepturen, Lieferanten, Einkaufspreise, Bestellungen, Inventuren, Buchhaltungsdaten, E-Mail-Konten, Kalender, Einstellungen und Firmendesign. |
| AP02-3 | Keine gemeinsamen Stammdaten und keine automatische Synchronisierung über Unternehmensgrenzen. |
| AP02-4 | Berechtigte Geschäftsführung kann Unternehmen wechseln und erhält eine übergreifende Übersicht, ohne Daten zusammenzuführen. |
| AP02-5 | Bestehende Daten erst nach bestätigter Zuordnung dem richtigen Mandanten zuweisen. Keine automatischen Kopien in andere Unternehmen. |
| AP02-6 | Persönliche Admin-Konten mit den Rollen Geschäftsführung, Verwaltung/Büro, Standortleitung, Standortmitarbeiter/Service, Produktion und Buchhaltung, jeweils mit individuellen Berechtigungsabweichungen. |
| AP02-7 | Standardmäßig minimal notwendige Rechte. Serverseitige Prüfung bei jeder Abfrage, Datei, API, Suche und jedem Export. |
| AP02-8 | Standortanmeldung gemeinsam auf freigegebenem Tablet/Computer; personenbezogene Aktionen mit persönlicher Mitarbeiter-PIN (Arbeitsbeginn/-ende, Pausen, Warenbestellungen, Aufgaben, Abholung, Änderungswünsche). Pausen seit 29.12.2026 nicht mehr am Gerät, siehe AP11-6. |
| AP02-9 | Kein privates Mitarbeiterportal. |
| AP02-10 | PINs als Prüfwert gespeichert, begrenzte Fehlversuche; seit 16.12.2026 auf Wunsch des Betreibers zusätzlich verschlüsselt einsehbar (protokolliert), nie im Klartext abgelegt. |
| AP02-11 | Standortgeräte zentral registrieren, verwalten und sperren können. |
| AP02-12 | Keine Einkaufs- oder Gehaltsdaten für Standortmitarbeiter. |
| AP02-13 | Sichere Passwortspeicherung, Zwei-Faktor-Authentifizierung per Authenticator-App, Wiederherstellungscodes. |
| AP02-14 | Vertrauenswürdige Geräte (Standard 30 Tage, konfigurierbar), Übersicht und Widerruf von Sitzungen und Geräten. |
| AP02-15 | Erneute Sicherheitsbestätigung bei sensiblen Vorgängen, Audit-Protokoll. |
| AP02-16 | Sichere Sessions, HTTPS, Schutz vor CSRF, XSS, Injection, unberechtigten Zugriffen, Brute Force, Bot-Angriffen und unsicheren Uploads. Schnittstellen und Geheimnisse absichern. |
| AP02-17 | Eigener geschützter Admin-Bereich für Datensicherung: automatische tägliche Backups, zusätzliche externe Sicherung unabhängig vom STRATO-Server, manuelles vollständiges Backup per Knopfdruck, verschlüsselter Download, Wiederherstellung mit erneuter Sicherheitsbestätigung, Sicherungshistorie, Warnung bei Fehlern. |
| AP02-18 | Datenbanken, Dokumente, Bilder und notwendige Einstellungen konsistent sichern. |
| AP02-19 | Konfigurierbare Aufbewahrung, Vorschlag 30 tägliche und 12 monatliche Sicherungen. Diese Fristen ersetzen keine gesetzlichen Belegaufbewahrungsfristen. |
| AP02-20 | Schlüssel separat sicher aufbewahren. |
| AP02-21 | Wiederherstellung regelmäßig in geschützter Umgebung testen. |
| AP02-22 | Vollständige Sicherungen aller Mandanten nur für ausdrücklich berechtigte Systemadministration. |
| AP02-23 | Externer Speicheranbieter und Kosten erst nach Freigabe. |

### AP03 – Firmendesign, Navigation und Dashboards

| Nr. | Anforderung |
|---|---|
| AP03-1 | Alle bestehenden Oberflächen modernisieren – ohne Funktionsverlust. |
| AP03-2 | OPA PETERS CI: Calder für Überschriften (Schriftdateien und Nutzungsrechte prüfen), gut lesbare Ergänzungsschrift für Formulare und Tabellen. |
| AP03-3 | Farben: Creme `#F5EFED`, Beige `#D9D2C6`, Anthrazit `#1F1C1A`, warmes Grau `#645D54`. |
| AP03-4 | Hochwertig, schlicht, modern; einheitliche Buttons, Tabellen, Eingabefelder, Icons, Statusanzeigen, gute Kontraste. |
| AP03-5 | Bedienkonzept ähnlich Shopify Admin, dessen Gestaltung aber nicht kopieren. |
| AP03-6 | Responsive, touchfreundlich, performant. |
| AP03-7 | Admin-Dashboard: seitliche Navigation, Unternehmensauswahl, Standortfilter, globale Suche und Glocke (vollständig in AP12), Profil. |
| AP03-8 | Admin-Dashboard zeigt offene Kundenbestellungen, interne Bestellungen, Änderungswünsche, Rechnungsanforderungen, Arbeitszeitfreigaben, Produktionsaufgaben und Preisänderungen. Offene Vorgänge bleiben sichtbar, bis sie bearbeitet sind. |
| AP03-9 | Standort-Dashboard nach Standortlogin: heutige Kundenabholungen und Bestelldetails, Bestellsuche, Tagesaufgaben, Zeiterfassung, interne Warenbestellungen, allgemeine betriebliche Informationen. |
| AP03-10 | Tagesaufgaben sind Teamaufgaben für einen Standort. Erledigung per PIN mit Mitarbeiter, Zeit und Standort. |
| AP03-11 | Monatliche Aufgabenstatistik je Mitarbeiter im Admin. |
| AP03-12 | Keine vertraulichen Unternehmensinformationen in der Standortansicht. |
| AP03-13 | Funktionen anderer Pakete erst nach deren Freigabe vollständig anschließen. |

### AP04 – Artikel- und Lieferantenstammdaten

| Nr. | Anforderung |
|---|---|
| AP04-1 | Vorhandene Artikelverwaltung zur zentralen Stammdatenverwaltung je Unternehmen erweitern. |
| AP04-2 | Ein Artikel für interne Bestellungen, Rezepturen/Kalkulation und Inventuren. |
| AP04-3 | Felder: Artikelnummer, Name, Kategorie, Lieferant, Lieferantenartikelnummer, Gebindegröße, Mengen-/Bestell-/Kalkulationseinheit, aktueller Netto-EK, Preishistorie, Standortzuordnung, aktiv/inaktiv, Verwendungsbereiche. |
| AP04-4 | Mehrere Lieferanten pro Artikel, je mit eindeutigem Gebinde und Preis. |
| AP04-5 | Interne Produktionsstellen und sonstige Einkaufsquellen (z. B. Amazon) als Bezugsquellen. |
| AP04-6 | Lieferantenkontakte und Bestellinformationen. |
| AP04-7 | Einheiten korrekt umrechnen: Stück, Gebinde, g, kg, ml, l. |
| AP04-8 | kg und l niemals pauschal gleichsetzen; Umrechnung nur mit hinterlegtem geeignetem Faktor oder Dichte. |
| AP04-9 | Historische Artikel- und Preisbezüge erhalten. |
| AP04-10 | Verwendete Artikel nicht versehentlich löschen; deaktivieren statt historische Referenzen zu zerstören. |
| AP04-11 | Keine unternehmensübergreifende Synchronisierung. |
| AP04-12 | Bevorzugte Bezugsquelle je Artikel; Kalkulationsmethoden bevorzugt (Standard), günstigster vergleichbarer, manuell; Anzeige, welcher Preis warum gilt; günstigere Alternativen nur als Hinweis; Altbestand nicht ungeprüft überschreiben. |
| AP04-13 | Lieferantenartikelnummern nie unbemerkt einem anderen Artikel zuordnen; beim Zusammenführen unterschiedliche Gebinde und Nummern erhalten. |
| AP04-14 | Ohne gültige aktive Bezugsquelle kein weiterverwendeter alter Preis; Warnung, Kennzeichnung der Kalkulationen, Verlauf bleibt. |
| AP04-15 | Warengruppennamen je Unternehmen eindeutig machen (nicht-additiv, Freigabe nötig) – vor Freischaltung weiterer Unternehmen. |

### AP05 – Interne Warenbestellungen

| Nr. | Anforderung |
|---|---|
| AP05-1 | Einfacher Standortshop: Artikel und Mengen auswählen, Absenden per persönlicher PIN. |
| AP05-2 | Bestellung erscheint sofort im Admin unter internen Bestellungen. |
| AP05-3 | Keine zusätzliche Freigabe, kein Bestellschluss, keine Bestellerinnerung. |
| AP05-4 | Am selben lokalen Kalendertag für denselben Standort bereits bestellte Artikel markieren (z. B. grün), mit Datum/Zeit, Menge und Mitarbeiter. |
| AP05-5 | Zusätzliche Bestellung bewusst bestätigen; Schutz gegen doppelte Übermittlung. |
| AP05-6 | Tagesmarkierung am nächsten Tag neu, Historie erhalten. |
| AP05-7 | Kein automatischer Übertrag fehlender Artikel in den nächsten Tag, keine verpflichtende Wareneingangsbestätigung. |
| AP05-8 | Admin: Bestellungen aggregieren nach Datum/Zeitraum, Standort, Kategorie, Lieferant, Einkäufer oder interner Produktionsstelle. |
| AP05-9 | Identische Artikel mit kompatiblen Einheiten addieren, Standortanteile jederzeit sichtbar. |
| AP05-10 | A4-Druckliste pro Standort nach Kategorie mit Menge, Einheit und manuellen Abhakfeldern. |
| AP05-11 | Lieferantenliste über alle ausgewählten Standorte desselben Unternehmens: Artikel, Gesamtmenge, Standortteilmengen, aktueller Netto-EK, voraussichtlicher Gesamtpreis je Artikel, Lieferantensumme, Gesamtkostenübersicht. |
| AP05-12 | PDF und direkter Druck. |
| AP05-13 | Preise nur im berechtigten Admin-Bereich. |
| AP05-14 | Optionaler Druckstatus möglich, aber nicht zwingend. Keine zusätzliche Wareneingangslogik. |
| AP05-15 | Interne Warenbestellungen lösen keine automatische Produktionsplanung aus. |

### AP06 – Öffentlicher Onlineshop / WordPress

| Nr. | Anforderung |
|---|---|
| AP06-1 | Bestehenden Shop auf `opapeters.de` modernisieren und mit der Zentrale verbinden. WordPress bleibt öffentliches Frontend. |
| AP06-2 | Keine doppelte Produktverwaltung in WordPress. Produkte zentral verwalten. |
| AP06-3 | Produkte: Eistorten, Eispralinen, mobile Eisvitrinen, Eistonnen und spätere Produkte – mit Bildern, Beschreibungen, Preisen, Größen, Varianten, Sorten, Zusatzoptionen, Sichtbarkeit, saisonalen Angeboten, Mengenrabatten, Abholstandorten, Zeiten, Vorlauf und Verfügbarkeit. |
| AP06-4 | Modernes, flüssiges Einkaufserlebnis ähnlich `olivicio.de`: Produktübersicht, Detailseite, seitlich rechts öffnender Warenkorb, übersichtliche Auswahl, einfacher Bestellabschluss, mobil optimiert. |
| AP06-5 | Konfigurierbare Mengenrabatte und Upsell-Hinweise. |
| AP06-6 | Bestehende Bestell- und Zahlungswege beibehalten, soweit nicht ausdrücklich geändert. |
| AP06-7 | Server validiert Preis, Rabatt, Varianten, Termine, Verfügbarkeit und Bestellung. |
| AP06-8 | Abholtermine nach den Regeln aus AP08. |
| AP06-9 | Keine allgemeinen Tageslimits für Bestellungen oder Produktion. |
| AP06-10 | Reale begrenzte Mietgerätebestände und bestehende Reservierungslogik erhalten; Doppelreservierung verhindern. |
| AP06-11 | Bestätigte Bestellungen unmittelbar in die Zentrale. |
| AP06-12 | Sichere, idempotente WordPress-Schnittstelle; keine mehrfach erzeugten Aufträge bei Wiederholungen. |
| AP06-13 | Schutz vor Spam- und Fake-Bestellungen, auch bei Kontaktformularen: serverseitige Validierung, Rate-Limits, Honeypot, ggf. geeigneter Bot-Schutz. Kosten und externe Dienste vorher abklären. |
| AP06-14 | Bildgrößen und Ladezeiten optimieren. |
| AP06-15 | Öffentliche Terminlogik erst produktiv freigeben, wenn vollständig getestet. |

### AP07 – Kundenaufträge, Abholung, Änderungswünsche und E-Mail

| Nr. | Anforderung |
|---|---|
| AP07-1 | Bestehende Auftragsverwaltung erweitern. |
| AP07-2 | Auftragsdetails: Bestellnummer, Kunde, Produkte/Varianten, Mengen/Preise, Sonderwünsche, Abholort/-datum/-uhrzeit, Zahlungs-/Bearbeitungs-/Produktionsstatus, interne Notizen, Änderungshistorie, chronologische bestellbezogene E-Mail-Kommunikation. **Ergänzt durch den Betreiber am 30.12.2026:** Stand am Auftrag: „Produktion abgeschlossen“ (gelb), „Abgeholt & Bezahlt“ (grün), „Abgeholt + Rechnungsstellung“ (rot). |
| AP07-3 | Standort sieht heutige Abholungen und kann standortberechtigt über andere Tage hinweg nach Name, Nummer und Datum suchen und erforderliche Details öffnen. |
| AP07-4 | Bei Abholung per PIN markieren: abgeholt, bezahlt/bereits bezahlt oder Rechnung erforderlich. Zahlung und Abholung als getrennte Zustände führen, wenn nötig. |
| AP07-5 | Rechnungsanforderung sofort als offene Admin-Aufgabe; bleibt bis zur Bearbeitung. Keine nachträgliche Benachrichtigung an den Standort. |
| AP07-6 | Kein automatischer Rechnungsversand als Zusatzfunktion. |
| AP07-7 | Standort darf eine bestehende Kundenbestellung nicht selbst verändern. |
| AP07-8 | Änderungswunsch/Notiz mit Mitarbeiter, Standort, Zeit, betroffenen Daten und Beschreibung. |
| AP07-9 | Admin sieht sofort Auftrag, bisherigen und gewünschten Stand; genehmigen, bearbeiten und genehmigen, ablehnen, optional interner Kommentar. |
| AP07-10 | Genehmigung aktualisiert Auftrag und zugehörige Produktionsaufgaben nachvollziehbar. Historie der ursprünglichen Werte erhalten. |
| AP07-11 | Keine automatische Kunden-E-Mail nach Genehmigung; manuelle Kommunikation. |
| AP07-12 | STRATO-Mailkonten sicher per IMAP/SMTP anbinden. |
| AP07-13 | Für Aufträge ausschließlich bestellbezogene Nachrichten zuordnen, keine allgemeine Kundenanfragenverwaltung. |
| AP07-14 | Zuordnung über Bestellnummer, Nachrichtenreferenzen, Kunden-E-Mail und eindeutige Kontextmerkmale; unsichere Zuordnungen bestätigen lassen. |
| AP07-15 | Antworten aus dem Auftrag mit echtem STRATO-Absender; gesendete Nachrichten auch im normalen Gesendet-Ordner (IMAP APPEND nur falls nötig, Duplikate verhindern). |
| AP07-16 | Antworten aus Apple Mail/iPhone importieren. |
| AP07-17 | Chronologie, interne Notizen getrennt von Kundennachrichten, Deduplizierung. |
| AP07-18 | Wiederverwendbare Antwortvorlagen; optionale KI-Entwürfe nur mit manueller Prüfung vor Versand, bevorzugt ohne zusätzliche laufende Kosten. |
| AP07-19 | Lokale Modelle (z. B. Ollama) nur bei geeigneter tatsächlicher Infrastruktur. Keine Behauptung, ein ChatGPT-/Claude-Abo enthalte kostenlose API-Nutzung. |
| AP07-20 | Zugangsdaten nicht in Git. |

### AP08 – Produktionsplanung und Unternehmenskalender

| Nr. | Anforderung |
|---|---|
| AP08-1 | Automatische Produktion ausschließlich aus Kundenaufträgen für Eistorten, Eispralinen, Eisvitrinen und Eistonnen. |
| AP08-2 | Keine gewöhnlichen Eisschalen, keine sonstigen Waren, keine internen Bestellungen. |
| AP08-3 | Standardvorlauf in Kalendertagen: Eistorten 3, Eispralinen 3, Eisvitrinen 3, Eistonnen 7. |
| AP08-4 | Standardproduktion Montag, Dienstag, Donnerstag, Freitag; Mittwoch, Samstag, Sonntag frei. |
| AP08-5 | Algorithmus: Abholdatum minus N Kalendertage; ist das kein aktiver Produktionstag, rückwärts zum letzten aktiven Tag. |
| AP08-6 | Admin konfiguriert Vorläufe, aktive Wochentage, Feiertage, Ausnahmen und Sonderproduktionstage. |
| AP08-7 | Keine Endlosschleife bei fehlenden Produktionstagen; Konfigurationsfehler sichtbar machen. |
| AP08-8 | Öffentliche Abholterminwahl respektiert die Regeln. |
| AP08-9 | Admin kann kurzfristige Bestellungen und Planung bewusst überschreiben. |
| AP08-10 | Eistorten: getrennte Herstellung und abschließende Dekoration am Abholtag. |
| AP08-11 | Eisvitrinen/Eistonnen: bestellte Sorten und Produktmengen in den Aufgaben anzeigen; Mietabholung und Rückgabe im Kalender. |
| AP08-12 | Aufgaben mit Stand offen/in Bearbeitung/fertig, manuell verschoben erkennbar, mit Auftrag verknüpft, keine Duplikate. |
| AP08-13 | Bei geänderten Regeln offene automatisch geplante Aufgaben neu berechnen; manuell bearbeitete oder abgeschlossene Aufgaben nicht still überschreiben. |
| AP08-14 | Genehmigte Auftragsänderungen und Stornos mit der Planung abgleichen; Konflikte mit fertigen oder manuellen Aufgaben zur Prüfung markieren. **Geändert durch den Betreiber am 30.12.2026:** Änderungen werden übernommen und in der Produktion nicht noch einmal bestätigt; an fertigen Aufgaben steht nur ein kurzer Hinweistext. |
| AP08-15 | Keine Tageskapazitätslimits. |
| AP08-16 | Unternehmenskalender ähnlich Apple Kalender: Tages-, Wochen- (Standard) und Monatsansicht, farblich unterscheidbare Kategorien, Filter nach Standort, Produkt und Status, direkter Sprung zu den Auftragsdetails. |
| AP08-17 | Im Kalender berechtigungsabhängig sichtbar: Herstellung, Dekoration, Abholung, Mietrückgabe, Urlaub und weitere Abwesenheiten. |
| AP08-18 | Krankheit und Personaldaten geschützt. |
| AP08-19 | `Europe/Berlin` einschließlich Sommer-/Winterzeit. |
| AP08-20 | (Nachbesserung 12.12.2026) Keine zwei dauerhaft getrennten Produktionsverwaltungen: der alte Produktionsplan wird kontrolliert (Vorschau, ohne Doppelungen, ohne Verlust) in die neue Übersicht übernommen; manuelle Aufgaben bleiben möglich und werden von der Automatik nie angefasst. Alter Bestand wird nicht gelöscht. |
| AP08-21 | Die Produktionsrolle sieht alles zum Herstellen, aber keine Preise, Zahlung, Kontaktdaten und keine Kundennamen; keine Links, die in einer Fehlermeldung enden. |
| AP08-22 | Gemischte Aufträge sind im Kalender über jede ihrer Produktarten auffindbar. |
| AP08-23 | Tatsächliche Rückgaben von Mietgeräten sind erfassbar, nachvollziehbar und zurücknehmbar, ohne die Buchung zu verändern. |
| AP08-25 | (29.12.2026) Startseite der Produktion ist ein Wochenplan: Aufgaben je Tag als Karten, direkt fertig zu melden, Überfälliges bei „heute“. Seltene Funktionen liegen hinter einem Knopf, keine entfällt. Am Standort gilt dieselbe Ansicht mit PIN-Pflicht. |
| AP08-24 | Datensicherungen haben dauerhaft eindeutige Kennungen; ein Paket in Benutzung wird nicht gelöscht; alle Datenordner (inklusive Dokumentenablage) sind gesichert. |

### AP09 – Rezepturen, Kalkulation, Einkaufspreise und Inventur

*Stand 12.12.2026: AP09-1 bis AP09-18 umgesetzt (zur Abnahme). Neu präzisiert: Preise aus Rechnungen werden nie automatisch übernommen; ältere Rechnungen überschreiben keinen neueren Preis; abgeschlossene Inventuren sind in der Datenbank schreibgeschützt.*

| Nr. | Anforderung |
|---|---|
| AP09-1 | Bestehende Module erweitern, keine parallele Kalkulations- oder Inventursoftware. |
| AP09-2 | Rezepturbestandteile mit dem Artikelstamm des Unternehmens verknüpfen. |
| AP09-3 | Je Bestandteil: Einkaufspreis, Gebinde, Einheit, Rezepturmenge, Kosten je Einheit, Gesamtkosten, bestehender Kalkulationsfaktor, aktueller und empfohlener Verkaufspreis, tatsächlicher Verkaufsfaktor. |
| AP09-4 | Vorhandene Kalkulationsmethodik erhalten, Netto und Brutto eindeutig unterscheiden. |
| AP09-5 | Bei EK-Änderung alle betroffenen Kalkulationen aktualisieren. |
| AP09-6 | Warnung bei unterschrittenem Faktor oder fehlenden Preisen; fehlende Preise nicht als null behandeln. |
| AP09-7 | Verkaufspreisänderung nur ausdrücklich freigeben. |
| AP09-8 | Manuelle EK-Pflege und Preisentwicklung mit Datum, Benutzer und Herkunft. |
| AP09-9 | PDF-Einkaufsrechnungen hochladen oder aus STRATO-Mailkonten importieren. |
| AP09-10 | Erkennung von Lieferant, Rechnungsnummer, Datum, Artikelnummer, Bezeichnung, Gebinde, Menge, Netto-EK und relevanten Rabatten. |
| AP09-11 | Bestehende Artikel möglichst eindeutig zuordnen; bei unbekannten Artikeln Zuordnungsvorschlag oder bewusste Neuanlage. |
| AP09-12 | Vor Freigabe alter und neuer EK, prozentuale Veränderung, betroffene Rezepturen und Kalkulationseffekt zeigen. Einzel- oder Sammelfreigabe. |
| AP09-13 | Keine unkontrollierten Preisüberschreibungen. |
| AP09-14 | PDF-Textextraktion und regelbasierte Verarbeitung bevorzugen, bei Bedarf lokale OCR/KI; Zuverlässigkeit und Hosting prüfen. |
| AP09-15 | Gleiche Originalrechnung für AP10 nutzen, keine doppelte Dokumentenablage. |
| AP09-16 | Inventur für Tablet verbessern: standortbezogene Inventuren, Kategorie, Suche, große Eingabefelder, Filter „noch nicht gezählt", Fortschritt, Inventurwert, PDF- und Tabellenexport. |
| AP09-17 | Offene Inventuren mit aktuellen EK; bei Abschluss verwendete Preise dauerhaft als Snapshot speichern. |
| AP09-18 | Spätere Preisänderungen ändern abgeschlossene Inventuren nicht. Alle historischen Bewertungen erhalten. |

### AP10 – Buchhaltungsassistent und Steuerberaterexport

> **Aufgehoben durch Entscheidung des Betreibers vom 29.12.2026** („entferne den Bereich Buchhaltung aus dem System“). Die Anforderungen AP10-1 bis AP10-15 gelten nicht mehr; sie bleiben hier nur zur Nachvollziehbarkeit stehen. **Widerspruch zum Masterauftrag:** Dort ist AP10 weiter beschrieben; sein Wortlaut wurde nicht geändert. Erhalten bleiben alle gespeicherten Daten, die Lieferantenrechnungen (AP09) und die Lohnvorbereitung (AP11).

| Nr. | Anforderung |
|---|---|
| AP10-1 | Vorhandenen Buchhaltungsassistenten erweitern, keine vollständige Finanzbuchhaltung. |
| AP10-2 | Kontoauszüge und bereits unterstützte Bankdatenformate importieren: Buchungsdatum, Betrag, Zahlungspartner, Verwendungszweck, Rechnungsnummer sofern vorhanden. |
| AP10-3 | Doppelte Importe verhindern. |
| AP10-4 | Relevante Rechnungen und Belege aus STRATO-Mailkonten, insbesondere PDF-Anhänge, suchen und Bankbewegungen zuordnen. |
| AP10-5 | Übereinstimmung anhand Rechnungsnummer, Zahlungspartner, Rechnungs-/Zahlungsbetrag, Verwendungszweck und Datum. |
| AP10-6 | Skonto, Gutschriften, Teil- und Sammelzahlungen berücksichtigen, soweit zuverlässig. |
| AP10-7 | Eindeutige Übereinstimmung automatisch zuordnen, unsichere als Vorschlag zur Bestätigung oder Ablehnung. Keine falsche Zuordnung durch bloße Betragsgleichheit. |
| AP10-8 | Liste fehlender Belege, manuelles Hochladen und Zuordnen, Korrektur, Suche in vorhandenen Dokumenten, interne Notizen. |
| AP10-9 | Zentrale Dokumentenablage gemeinsam mit AP09, Originaldokument unverändert, nachvollziehbare Zuordnungshistorie, Deduplizierung. |
| AP10-10 | Mandantenspezifische Postfächer und Dokumente. |
| AP10-11 | Monatliches Exportpaket je Unternehmen als ZIP: Kontoauszüge/importierte Bankbewegungen, zugeordnete Originalrechnungen und Belege, Zuordnungsübersicht, fehlende Belege, verständliche Ordnerstruktur, geeignete PDF-/CSV-Übersicht. |
| AP10-12 | Schutz und Aufbewahrung geschäftlicher Dokumente prüfen; keine unbestätigte Behauptung steuerrechtlicher oder GoBD-Konformität. |
| AP10-13 | Umsetzungsstand: AP10-1 bis AP10-9, AP10-11, AP10-12 umgesetzt. AP10-10 (mandantenspezifisch) **teilweise**: die Buchhaltung ist an genau ein Unternehmen gebunden und für alle anderen zentral gesperrt; getrennte Buchhaltungen mehrerer Unternehmen sind nicht Teil von AP10 und bleiben ein **verbindlicher Freigabeblocker (B-6)** vor jedem weiteren Unternehmen – keine erledigte Mandantentrennung. |
| AP10-14 | Monatsstatus (In Bearbeitung / Belege fehlen / Vollständig vorbereitet / An Steuerberater übergeben) ist rein organisatorisch; Export-Versionen sind an der Erstellungszeit erkennbar. |
| AP10-15 | Nicht beauftragt und nicht gebaut: Finanzbuchhaltung, automatische Kontierung, Umsatzsteuer-Voranmeldung, GuV, Auswertungen, Liquiditätsplanung, automatische Überweisungen, direkte Bankanbindung, automatische Lieferanten-E-Mails. |

### AP11 – Mitarbeiterverwaltung, Zeiterfassung, Urlaub und Lohnvorbereitung

| Nr. | Anforderung |
|---|---|
| AP11-1 | Bestehende Mitarbeiterverwaltung und Zeiterfassung erweitern. |
| AP11-2 | Mitarbeiterstammdaten je Unternehmen separat: persönliche Daten, PIN, Beschäftigungsart, Standort, Eintritt, aktiv/inaktiv, individueller Stundenlohn oder monatliches Festgehalt, vertragliche Arbeitszeit, jährlicher Urlaubsanspruch und Resturlaub, optionales Arbeitszeitkonto. |
| AP11-3 | Vergütungsänderungen mit Gültigkeitsdatum und Historie. |
| AP11-4 | Kein gemeinsamer Mitarbeiterstamm über Unternehmen hinweg. |
| AP11-5 | Gemeinsam genutztes Standortgerät, Identifizierung per PIN. |
| AP11-6 | Arbeitsbeginn/-ende, Pausenbeginn/-ende und Bemerkung erfassen. **Geändert durch den Betreiber am 29.12.2026** („entferne den bereich pausen im cockpit der standorte“): Pausen werden am Standortgerät nicht mehr gebucht, nur noch von der Verwaltung nachgetragen. Widerspruch zum Masterauftrag (Wortlaut dort unverändert). |
| AP11-7 | Unvollständige Buchungen und fehlendes Arbeitsende markieren. |
| AP11-8 | Keine privaten Mitarbeiterportale. |
| AP11-9 | Admin-Dashboard: offene Arbeitszeitfreigaben gruppiert nach Datum und Standort. |
| AP11-10 | Je Mitarbeiter Name, Beginn, Ende, Pausen, tatsächliche Nettoarbeitszeit, Bemerkung und Status. |
| AP11-11 | Einzeln bestätigen oder bearbeiten, Standort-Gesamtzeit, unten Sammelbestätigung vollständiger plausibler Zeiten. |
| AP11-12 | Offene vergangene Tage bleiben sichtbar. |
| AP11-13 | Änderungen mit Originalwerten, neuen Werten, Benutzer und Zeit protokollieren. Keine stillen Korrekturen. |
| AP11-14 | Individuelles Arbeitszeitkonto pro Mitarbeiter aktivierbar und deaktivierbar. |
| AP11-15 | Aushilfen standardmäßig nur tatsächliche Arbeitszeit, keine automatischen Minusstunden bei deaktiviertem Konto. |
| AP11-16 | Bei aktiviertem Konto Soll-/Iststunden, Plus-/Minusstunden, Monatssaldo und Übertrag, unter Berücksichtigung der Arbeitszeitvereinbarung und Abwesenheiten. |
| AP11-17 | Vertragliche Regeln und rechtliche/fachliche Voraussetzungen prüfen; keine pauschalen Minusstunden bei nicht vom Mitarbeiter verursachtem Arbeitsausfall. |
| AP11-18 | Fachlich unklare Fälle markieren, nicht automatisch buchen. |
| AP11-19 | Abwesenheiten: Urlaub, Krankheit, Überstundenabbau, unbezahlte Abwesenheit. |
| AP11-20 | Urlaub nach hinterlegten Regeln abziehen; Krankheit separat und ohne Urlaubsabzug. |
| AP11-21 | Kalenderdarstellung nach Berechtigung und Standortfilter, sensible Informationen schützen. |
| AP11-22 | Monatliche Lohnvorbereitung je Unternehmen für Verwaltung und Steuerberater: bestätigte Zeiten, gültige Vergütung, Urlaub, Abwesenheiten, optionale Arbeitszeitkonten; PDF-/Tabellenexport; fehlende Freigaben und unvollständige Zeiten markieren. |
| AP11-23 | Berechnungsmethodik bei verschiedenen Beschäftigungsverhältnissen und Abwesenheiten fachlich prüfen, offene Fragen dokumentieren. |
| AP11-24 | Gehälter nur für berechtigte Admins. |

### AP12 – Globale Suche, Benachrichtigungszentrale und Push

| Nr. | Anforderung |
|---|---|
| AP12-1 | Zentrales Suchfeld im Admin-Header. |
| AP12-2 | Durchsucht Kunden, Kunden- und interne Bestellungen, Artikel, Produkte, Rezepturen, Lieferanten, Mitarbeiter, Arbeitszeiten, Rechnungen, Belege, bestellbezogene E-Mails, Produktionsaufgaben und Kalendertermine. |
| AP12-3 | Ergebnisse während der Eingabe nach Bereichen gruppiert; Teilbegriffe, Nummern und kleine Tippfehler berücksichtigen; direkt zum Datensatz. |
| AP12-4 | Mandant und Berechtigungen bei Treffern, Vorschlägen und Detailabruf serverseitig durchsetzen. Keine vertraulichen Suchausschnitte für Unberechtigte. |
| AP12-5 | Glocke im Admin für: neue Kunden- und interne Bestellungen, Änderungswünsche, bestellbezogene E-Mails, Rechnungsanforderungen, offene Zeitfreigaben, überfällige Produktionsaufgaben, Preisfreigaben, Backup-Fehler, Sicherheitsereignisse. |
| AP12-6 | Ungelesene Benachrichtigung und offene Aufgabe unterscheiden; Lesen schließt die Aufgabe nicht. |
| AP12-7 | Aufgaben bleiben bis zur tatsächlichen Bearbeitung sichtbar. Keine doppelten Benachrichtigungen. |
| AP12-8 | Je berechtigtem Admin und Ereignistyp individuell konfigurierbare Push-Nachrichten auf iPhone, iPad, MacBook und Desktop-Browser, auch bei geschlossenem System, soweit die Plattform das unterstützt. |
| AP12-9 | PWA/Web Push prüfen, tatsächliche Voraussetzungen und Einrichtung pro Browser und Gerät dokumentieren. Kein Versprechen universeller Unterstützung. |
| AP12-10 | Klick führt nach Authentifizierung zum Vorgang. |
| AP12-11 | Keine sensiblen Details auf Sperrbildschirm oder im Push-Text. |
| AP12-12 | Möglichst ohne laufende Kosten; externe kostenpflichtige Dienste nur nach Freigabe. |

### AP13 – Gesamttests, Performance und kontrollierter Produktivbetrieb

| Nr. | Anforderung |
|---|---|
| AP13-1 | Keine zusätzlichen Funktionen. Fokus auf Stabilität, Sicherheit, Datenintegrität, Bedienung und Performance. |
| AP13-2 | Vollständige End-to-End- und Regressionstests mit den 13 im Masterauftrag aufgeführten Szenarien (Eistorte bestellen bis E-Mail-Zuordnung). |
| AP13-3 | Sicherheitstests: Mandanten- und Standorttrennung, Rollen, Login/2FA, PIN, vertrauenswürdige Geräte und Widerruf, API, Datei-Uploads, Bot-Schutz, Eingabemanipulation, vertrauliche Dokumente, Backup-Verschlüsselung, Geheimnisse, Sessions. |
| AP13-4 | Keine realen persönlichen Daten für Tests ohne entsprechende Schutzmaßnahmen. |
| AP13-5 | Performance: Ladezeiten messen, Datenbankabfragen und Indizes, Bilder, Suche, große Tabellen, Mail- und Dokumentenverarbeitung und WordPress-Schnittstelle optimieren. Messungen vorher/nachher dokumentieren. |
| AP13-6 | Auf MacBook, iPhone, iPad und Standort-Tablets tatsächlich testen, soweit verfügbar; nicht ausgeführte Tests offen nennen. |
| AP13-7 | Migration: relevante Datensatzanzahlen und Stichproben vor und nach der Migration vergleichen; keine Bestellungen, Inventuren, Rezepturen, Arbeitszeiten, Mitarbeiter oder Dokumente verlieren. |
| AP13-8 | Rückrollplan einschließlich Datenbankstand und seit dem Deployment neu entstandener Daten; kein blindes Zurückspielen eines alten Backups über neue Bestellungen. |
| AP13-9 | Veröffentlichung nur mit: vollständiger konsistenter Sicherung, Wiederherstellungstest, dokumentiertem Einspielplan, ausdrücklicher Freigabe, anschließenden Smoke-Tests und Überwachung. Fehlen Voraussetzungen, wird nicht veröffentlicht. |
| AP13-10 | Bedienungsanleitung für die Verwaltung, kurze Standortanleitung, Dokumentation von Server-/Zugangskonfiguration, Updates, Sicherung und Wiederherstellung. |
| AP13-11 | Abschließender Prüfbericht mit bestandenen, fehlgeschlagenen und nicht durchgeführten Tests sowie bekannten Einschränkungen. Keine Behauptung vollständiger Betriebsfähigkeit ohne Nachweis. |
| AP13-12 | Abschlussauftrag 14.12.2026: Produktivupdate **ohne** Testserver; `update.sh` installiert nur einen freigegebenen Commit mit festen Paketen, sichert verschlüsselt, prüft Wiederherstellung und Migration an einer Kopie, prüft nach dem Einspielen automatisch und kann ohne Datenverlust zurück. |
| AP13-13 | Schreibende Zugriffe eingeschränkter Konten wirken nur auf erlaubte Standorte (Ändern, Löschen, Anlegen); Rückschritt auf ältere Stände darf keinem Konto zusätzliche Standorte öffnen. |

---

## 5. Ausdrücklich nicht beauftragt

| Nr. | Nicht beauftragt | Quelle |
|---|---|---|
| N1 | Dienstplanung (es gibt ein separates bestehendes System) | A1, AP11 |
| N2 | Vollständige Finanz- oder Lohnbuchhaltung | A1, AP10, AP11 |
| N3 | Automatische Zuschlagsberechnung (Sonntag, Feiertag, Nacht) | A1, AP11 |
| N4 | Allgemeine Produktionskapazitätsbegrenzung, Tageskapazitätslimits | A1, AP06, AP08 |
| N5 | Automatische Rohstoffbedarfsermittlung | A1, AP09 |
| N6 | Zusätzliche Produktionsmengenplanung | AP09 |
| N7 | Privates Mitarbeiterportal | AP02, AP11 |
| N8 | Allgemeine Kundenanfragenverwaltung (nur bestellbezogene Nachrichten) | AP07 |
| N9 | Automatischer Rechnungsversand | AP07 |
| N10 | Automatische Kunden-E-Mail nach genehmigter Änderung | AP07 |
| N11 | Umsatzanalyse, Personalkostenanalyse, automatische Steuerberechnung | AP10 |
| N12 | Verpflichtende Wareneingangsbestätigung, zusätzliche Wareneingangslogik | AP05 |
| N13 | Automatischer Übertrag fehlender Artikel in den nächsten Tag | AP05 |
| N14 | Neuaufbau von Tagesabschluss und Kassenabschluss – im November 2026 entfernt, in **keinem** Arbeitspaket enthalten, daher nach G7 nicht beauftragt | Befund, siehe `AP01_BESTANDSAUFNAHME.md` W4 |

## 6. Bestandsfunktionen, die erhalten bleiben müssen

Diese Funktionen laufen heute produktiv. Sie sind durch G2 geschützt und dürfen
bei keinem Arbeitspaket verloren gehen.

| Nr. | Bestandsfunktion |
|---|---|
| A1 | Interne Standortbestellungen mit Warenkorb, Bestell-PDF und Bestellnummern |
| A2 | Tageszusammenfassung der Bestellungen per E-Mail um 6 Uhr (nicht eine Mail pro Bestellung) |
| A3 | Einkaufsliste nach Händler, Sammel-PDF über mehrere Bestellungen |
| A4 | Mehrfachbearbeitung von Produkten; Produktname, Gebindegröße und Bilder bleiben Einzelbearbeitung |
| A5 | Produktimport über CSV mit Vorschau und Bestätigung |
| A6 | Preislisten der Händler einlesen, prüfen, übernehmen |
| A7 | Standortverwaltung mit Zugang, Sortiment, Vollsortiment, Mindestbestand, Rollen |
| A8 | Zeiterfassung in deutscher Zeit, Monatsauswertung als Excel-Datei, keine Doppelzählung |
| A9 | Inventur: Zählen am Handy je Standort, Inventurdokument je Standort, Warenwert, Abschluss, Druck/PDF und CSV |
| A10 | Kalkulation mit Einkaufspreisen, Rezepten, Zielmarge und Warnung bei Unterschreitung |
| A11 | Rezepte und Rezeptblätter |
| A12 | Cockpit mit Tagesaufgaben, Musteraufgaben, Produktionsaufgaben, Nachrichten an die Zentrale |
| A13 | Kundenbestellungen aus Webshop, Vitrinen-Reservierungen und Eistonnen-Anfragen mit Liste, Abholkalender, Detailansicht, Unterlagen, Produktionsauftrag, Löschmerkzettel |
| A14 | Buchhaltungsassistent: Kontoauszüge, Belege aus Mailkonten und Händlerportalen, Zuordnung mit Lernen, Monatsabschluss, Export |

## 7. Altdokumentation

Erhalten unter `docs/altbestand/`, Einordnung in `docs/altbestand/README.md`.
Weiterhin fachlich maßgeblich: `README_KUNDENBESTELLUNGEN.md` (Webshop-Schnittstelle,
Quellen, Nummernkreise, Löschlogik) und `README_AENDERUNGEN_MEHRFACHBEARBEITUNG.md`
(siehe A4). `README_SCHRITT_FUER_SCHRITT.md` ist überholt und nicht zu befolgen.

## 8. Festlegungen des Betreibers

Verbindliche Ergänzungen aus der Freigabe von AP01 und dem Arbeitsauftrag für
AP02 vom 08.12.2026. Sie gelten wie der Masterauftrag.

| Nr. | Festlegung |
|---|---|
| FB1 | **Sämtliche vorhandenen Daten gehören ausschließlich zu OPA PETERS Eis.** Zugehörige Standorte: Schwarzenbek und Büchen. Die fachliche Zuordnung ist damit bestätigt; bestehende Standortzuordnungen bleiben erhalten. |
| FB2 | Zunächst wird **nur OPA PETERS Eis** als Unternehmen angelegt. Das System muss dennoch vollständig mandantenfähig sein. |
| FB3 | Weitere Unternehmen müssen später **selbstständig im Adminbereich** angelegt werden können, ohne erneute Programmierung. |
| FB4 | Die **produktive Datenbankmigration** braucht weiterhin eine gesonderte Freigabe. Keine irreversible Migration ohne nachweislich funktionierende Wiederherstellung. |
| FB5 | Einer separaten, geschützten **Testinstanz auf dem bestehenden Server** ist grundsätzlich zugestimmt: eigenes Datenverzeichnis, separate Testdatenbanken, eigener Port, kein öffentlicher Zugriff, keine echten E-Mails, keine produktiven Bestellungen, keine Zugriffe auf produktive Schnittstellen, keine Beeinträchtigung des laufenden Betriebs. Es darf **keine zweite unabhängige Software** entstehen. Die notwendigen Schritte auf dem Server sind vorab mitzuteilen. |
| FB6 | **Datensicherung mit höchster Priorität.** Beide Datenbanken, sämtliche Einstellungen, Dokumente, Bilder und notwendige Zugangskonfigurationen. Ein einfacher Kopiervorgang laufender SQLite-Datenbanken ist nicht ausreichend. Die vollständige Wiederherstellung ist in einer sicheren Testumgebung zu testen. |
| FB7 | **Sämtliche in AP01 festgestellten Sicherheitslücken beheben**, priorisiert: Standortzugänge ohne Passwort, dauerhaft gültige Admin-Cookies, sichere Sitzungsverwaltung, CSRF-Schutz, Schutz vertraulicher Zugangsdaten, Begrenzung von Anmeldeversuchen, sichere Passwort- und PIN-Speicherung, Zwei-Faktor-Authentifizierung, vertrauenswürdige Geräte, Geräteverwaltung, Rollen und individuelle Benutzerrechte, vollständige Mandantentrennung. |
| FB8 | Prüfen, ob bisherige Zugangsdaten oder Schlüssel durch die bestehende Umsetzung gefährdet gewesen sein könnten, und gegebenenfalls einen sicheren Austausch vorschlagen. |
| FB9 | **Mehrbenutzerbetrieb verbessern**, mit Prüfung von gleichzeitigen Datenbankzugriffen, Transaktionen, SQLite-Sperren, konkurrierenden Änderungen, doppelten Bestellungen und lang laufenden Hintergrundprozessen. Eine einfache Umstellung auf parallele Anfragen ohne Prüfung der Datenbankzugriffe ist nicht ausreichend. |
| FB10 | **Zentrale Terminberechnung für AP06 und AP08 ist freigegeben.** Ebenso werden Dokumentenablage, E-Mail-Anbindung, Einheitenumrechnung und Änderungsprotokollierung zentral entwickelt und wiederverwendet, jeweils im vorgesehenen Arbeitspaket. |
| FB11 | **Reine Dokumentationsänderungen** dürfen direkt auf `main`. **Programmänderungen** erfolgen grundsätzlich in Entwicklungsbranches. |
| FB12 | **Ressourcenschonend arbeiten**: vorhandene Bestandsaufnahme nutzen, keine wiederholten vollständigen Repository-Analysen, gezielt lesen, keine unnötigen Neuentwicklungen, keine unnötig ausführlichen Zwischenberichte. Die Einsparung darf nicht zulasten von Sicherheit oder Qualität gehen. |
| FB13 | Sind Teilaufgaben wegen fehlender Serverzugänge blockiert, werden **zuerst alle unabhängigen Aufgaben** bearbeitet und die verbleibenden Blocker dokumentiert. |
| FB14 | Keine kostenpflichtigen Dienste, keine produktive Veröffentlichung, keine irreversible Datenänderung und keine produktive Migration ohne ausdrückliche Freigabe. AP03 beginnt erst nach Freigabe. |
| FB15 | **Sammelbearbeitung in allen Bereichen** (Betreiber, 29.12.2026): In den Verwaltungslisten lassen sich mehrere Einträge gemeinsam bearbeiten, als erledigt markieren oder löschen. Es gelten dieselben Rechte und Löschregeln wie beim einzelnen Eintrag. |

## 9. Offene Punkte

Gesammelt in `docs/AP01_BESTANDSAUFNAHME.md`:
Abschnitt 8 (fehlende Zugänge und Voraussetzungen) und Abschnitt 9 (Widersprüche).

Mit FB1, FB2 und FB5 sind die Blocker B-1 und B-2 aus `docs/FORTSCHRITT.md`
fachlich geklärt. Offen bleiben B-3 (WordPress-Zugang) und B-4 (Mailzugänge)
sowie die Einrichtung der Testinstanz auf dem Server.

---

*Wird fortgeschrieben, sobald Anforderungen dazukommen oder sich ändern.
Zuletzt: 8. Dezember 2026.*

---

## 9. Nachbesserung AP02 (Betreiber, 08.12.2026)

Verbindliche Ergänzungen aus dem Auftrag „AP02 – Nachbesserung und
Qualitätssicherung". Die Abnahme von AP02 hängt an diesen Punkten.

| Nr | Anforderung | Umgesetzt in |
|---|---|---|
| NB1 | Verbindliche Liste aller nicht mandantengeprüften Abfragen mit Datei, Funktion, Abfrage, Arbeitspaket und Bearbeitungsstand; nach jedem Paket neu zu erzeugen | `docs/MANDANTEN_ABFRAGEN.md`, `werkzeuge/mandanten_bericht.py` |
| NB2 | Sperre für ein zweites Unternehmen serverseitig, nicht über Formulare oder Schnittstellen umgehbar; Zähler allein ist kein Sicherheitsnachweis; Freischaltung erst nach bestandenen unternehmensübergreifenden Zugriffstests **und** Freigabe des Betreibers | `mandanten.bereit_fuer_zweites`, Umgebungsvariable `ZWEITES_UNTERNEHMEN_FREIGEGEBEN` |
| NB3 | Standard-PIN vollständig entfernt; gesperrter Zugang oder sichere Ersteinrichtung; alte Anmeldewege dürfen Zwei-Faktor und Berechtigungen nicht umgehen; Notfallzugang besonders geschützt, protokolliert und ausdrücklich konfiguriert | `app.py` (`NOTZUGANG_*`, `EINRICHTUNG_PFAD`, `NOTZUGANG_ERLAUBT`) |
| NB4 | Die beiden noch nicht behobenen Sicherheitsbefunde ausdrücklich benennen und verbindlich zuordnen | `docs/AP01_BESTANDSAUFNAHME.md` Abschnitt 6, Spalte „Stand" |
| NB5 | Sicherungsprüfung weit über Zeilenzahlen hinaus: beide Datenbanken, Einstellungen, Dokumente, Bilder, Belegarchiv, Konten, Berechtigungen, Standortzuordnungen, Schlüssel und Zugangskonfiguration; dokumentierte Schlüsselwiederherstellung nach Totalverlust; Stimmigkeit während laufender Änderungen; Schutz auch der automatischen Pakete; geprüfte Aufbewahrung 30/12; externe Sicherung bleibt offen; verständlicher Wiederherstellungsplan | `sicherung.pruefwiederherstellung` (14 Prüfungen), `docs/WIEDERHERSTELLUNG.md` |
| NB6 | Testumgebung ohne Änderung des produktiven Programmstands, mit eigener Arbeitskopie, sieben zugesicherten Eigenschaften, nachgewiesen vollständiger Anonymisierung einschließlich Freitexten, Notizen und Mailinhalten, dazu eine Schritt-für-Schritt-Anleitung für Nicht-Entwickler | `testumgebung.sh`, `werkzeuge/anonymisieren.py`, `docs/TESTUMGEBUNG.md` |
| NB7 | Automatisierte Tests mit realistischen künstlichen Datenmengen für sieben Mehrbenutzerlagen, einschließlich Nachweis, dass während eines längeren Vorgangs weitergearbeitet werden kann | `werkzeuge/lasttest.py`, `docs/TESTPROTOKOLL.md` T-11 |
| NB8 | Rückrollverfahren abgesichert: niemand wird ausgesperrt, neu entstandene Bestellungen und Arbeitszeiten gehen nicht unbemerkt verloren | `update.sh zurueck`, `werkzeuge/zugaenge_zurueck.py`, `werkzeuge/verlustvorschau.py` |
| NB9 | Verständliche Anleitung zum Austausch von Standortpasswörtern, App-Geheimnis, Verwaltungszugang, Mailzugang und Verschlüsselungsschlüssel, mit sofort sinnvollen Maßnahmen; keine Zugangsdaten in Chat oder Git | `docs/ZUGANGSDATEN.md` |
| NB10 | Abschlussbericht unterscheidet: implementiert / automatisiert getestet / praktisch getestet / noch offen / durch fehlenden Serverzugang blockiert | Bericht zu AP02 |

### Nachbesserungen zur bedingten Abnahme AP02 (08.12.2026)

| Nr | Anforderung | Umgesetzt in |
|---|---|---|
| NB11 | Automatische und externe Datensicherungen sind vor produktiver Nutzung verbindlich verschlüsselt; ohne gültiges Kennwort wird nicht gesichert | `sicherung.py`, `geheimnisse.py` |
| NB12 | Gescheiterte externe Sicherung wird ausdrücklich als solche angezeigt, auch bei erfolgreicher lokaler Sicherung | `sicherung.erzeugen/status`, `verwaltung_sicherheit.py` |
| NB13 | Herkunftsprüfung und CSRF-Schutz hinter einem Reverse Proxy mit ausdrücklich konfigurierter öffentlicher Adresse, ohne unsichere Ausnahme; reguläre Anmeldungen funktionieren weiter | `sicherheit.csrf_pruefen`, `PUBLIC_BASE_URL` |
| NB14 | Schwache Notfallpasswörter werden verhindert | `geheimnisse.py`, `app.py` |
| NB15 | Weitere Entwicklungstests bevorzugt mit vollständig künstlichen Testdaten | `werkzeuge/testdaten.py`, `lasttest.py --nur-daten`, `testumgebung.sh kuenstlich` |
| NB16 | Herkunft und Aufbewahrung von Testdaten dokumentiert; keine Produktivdaten in der Entwicklungsumgebung | `docs/FORTSCHRITT.md` |
| NB17 | `settings.json` und alle Sicherungen sind vor unberechtigtem Zugriff geschützt (Dateirechte); vollständige Umstellung der Mitarbeiterdaten in AP11 | `datenbank.datei_sicher_schreiben`, `app.dateirechte_schuetzen`, `update.sh` |

## AP03 – Umsetzungsstand Oberfläche

Seitenmenü, Unternehmens- und Standortanzeige, Glocke, Profil, einheitliche Tabellen/Knöpfe/Formulare, Standortbereich (Tagesübersicht, Abholungen, Tagesaufgaben, Zeiten, interne Bestellungen, Bestellsuche): umgesetzt. Globale Suche und Benachrichtigungslogik: AP12. Calder-Schrift: offen (Z7).

## AP03 – Ergänzungen der bedingten Abnahme

AP03-12: Calder bleibt Wunschschrift, Barlow Condensed nur Ersatz. · AP03-13: Aufgabenerledigung per persönlicher PIN, Speicherung von Mitarbeiter, Standort und Zeitpunkt, monatliche Aufgabenstatistik je Mitarbeiter → **AP11**. · AP03-14: Standort-Bestellsuche mit allen relevanten Kundenbestellungen (auch andere Tage) → **spätestens AP07**. · AP03-15: Standortpersonal sieht nie Einkaufspreise, Gehälter oder Verwaltungsdaten (in jedem Paket getestet).

## Umsetzungsstand AP11 (12.12.2026)

Umgesetzt auf Zweig `ap11-personalverwaltung`, zur Abnahme (Tests: TESTPROTOKOLL T-2026-12-12-AP11). Fachliche Annahmen und offene Rechts-/Steuerfragen: `docs/AP11_BERECHNUNGSANNAHMEN.md`.
Stammdaten, Übernahme mit Vorschau, Vergütungsverlauf (verschlüsselt), Zeiterfassung am Standortgerät mit PIN, Auffälligkeiten ohne Korrektur, Freigaben (einzeln und gesammelt) mit unveränderbarem Verlauf, Arbeitszeitkonto, Urlaub nach vereinbarten Arbeitstagen, vier Abwesenheitsarten, Kalenderintegration, monatliche Lohnvorbereitung, Personalexport, Aufgabenstatistik ohne Rangliste, Dashboard-Kennzahlen, getrennte Rechte.
**Bewusst nicht umgesetzt** (laut Auftrag): Lohn- und Sozialversicherungsrechnung, Zuschläge, Lohnbuchhaltung, Dienstplanung, zweiter Kalender, Mitarbeiterportal auf privaten Geräten, Leistungsbewertung, automatische Übermittlung. Push und Benachrichtigungen sind AP12.

### AP12 – Umsetzungsstand (14.12.2026)
AP12-1 bis AP12-12 umgesetzt und mit künstlichen Daten getestet (`werkzeuge/ap12test_web.py`). Offen bleibt der praktische Push-Test auf echten Geräten und die VAPID-Einrichtung auf dem Server. Siehe `docs/AP12_ABSCHLUSS.md`.

### Standortgeräte – Entscheidungen des Betreibers (29.12.2026)
- Zu AP03-9/AP03-14: Am Standort gibt es nur noch „Kundenauftrag suchen“; „Bestellsuche“ entfällt. Ein Name, ein Teil des Namens (z. B. nur der Vorname) oder das Datum genügt.
- Zu AP03-10/AP03-13: Tagesaufgaben nur per persönlicher PIN, keine Namensauswahl.
- Zu AP07-4: Die Tagesübersicht zeigt die Kundenbestellungen des Tages (keine internen). Bei der Abholung ist die Angabe bezahlt oder Rechnung Pflicht; der Vermerk steht im Auftrag der Verwaltung.
- Neu: Der Text eines Änderungswunsches vom Standort erscheint in der Verwaltung fett und rot.
- Neu: Nachrichten am Standort öffnen erst nach PIN; beim Einstempeln weist ein Fenster auf ungelesene Nachrichten der Verwaltung hin.

### Rezepte und Lieferantenpreise – Entscheidungen des Betreibers (29.12.2026)
- Zu AP09 (Bezeichnung): „Rezepturen“ und „Kalkulation“ sind ein Bereich und heißen nur noch „Rezepte“. Beim Anlegen stehen die Kosten automatisch darunter.
- **Ändert AP09-9** (Widerspruch zum Wortlaut des Masterauftrags, der unverändert bleibt): Aus den Mailkonten werden nur noch Rechnungen vorgegebener Lieferanten gelesen, nicht mehr von jedem Händler. Ein neuer Händler kommt erst durch eine von Hand hochgeladene Rechnung dazu.
- **Vereinfacht AP09-12:** Bei einem neuen Preis fragt das System nur, ob er übernommen werden soll. Alter und neuer Preis, Veränderung und betroffene Rezepte stehen dabei. AP09-7 und AP09-13 gelten weiter.
- Lieferantenrechnungen dienen nur noch Rezepten, neuen Artikeln und Inventur, nicht der Buchhaltung.

### Neue Aufträge – Entscheidung des Betreibers (30.12.2026)
- Zu AP07: Neu eingegangene Aufträge stehen bei Aufträge ganz oben in einem eigenen Bereich, bis sie angesehen und gedruckt oder abgelegt sind. Keine zeitliche Grenze.
