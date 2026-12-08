# OPA PETERS Zentrale – verbindlicher Masterauftrag für Claude

**Version:** 1.0 · 08.12.2026  
**Projekt:** Weiterentwicklung des bestehenden OPA PETERS Bestellsystems  
**Repository:** `kim-ole-peters-source/opa-peters-bestellsystem`  
**Öffentliche Website:** https://www.opapeters.de (WordPress)  
**Hosting und E-Mail:** STRATO

## 0. Auftrag zur Übernahme dieses Dokuments

Dieses Dokument enthält den verbindlichen Hauptauftrag und die 13 Arbeitspakete. Übernimm es vollständig in die bestehende Projektdokumentation. Verwende die bereits angelegten Dateien `CLAUDE.md`, `docs/PFLICHTENHEFT.md`, `docs/FAHRPLAN.md`, `docs/FORTSCHRITT.md`, `docs/ARCHITEKTUR.md`, `docs/TESTPROTOKOLL.md` und `docs/CHANGELOG.md`. Lege keine zweite, konkurrierende Dokumentation an. Speichere dieses Dokument zusätzlich unverändert als `docs/MASTERAUFTRAG.md`, damit die Originalanforderungen jederzeit überprüfbar sind. Verlinke es aus CLAUDE.md. Erhalte bestehende Notizen und gültige technische Informationen; markiere Widersprüche, statt sie stillschweigend zu überschreiben.

Laut bisherigem Bericht wurde die Dokumentation mit Commit `1563d70` auf `main` angelegt. Prüfe den tatsächlichen aktuellen Repository-Stand. Die Angaben aus diesem Bericht sind keine unabhängige technische Abnahme. Prüfe insbesondere, ob die Verschiebung der README-Dateien bestehende Links oder Deployment-Skripte beeinträchtigt. Die dort berichteten Syntaxprüfungen sind kein Beleg für funktionierende Geschäftsprozesse.

Nach Übernahme der Anforderungen bearbeite **ausschließlich AP01 (Bestandsaufnahme)**. Beginne keine weiteren Arbeitspakete und verändere weder produktive Daten noch laufende Geschäftsabläufe. Melde anschließend die Ergebnisse und warte auf meine Freigabe. Die übrigen Arbeitspakete sind verbindliche Anforderungen für spätere Aufträge, keine sofortige Umsetzungsfreigabe.

---

# A. Hauptauftrag

Du übernimmst die Rolle eines erfahrenen Softwarearchitekten, Full-Stack-Entwicklers, UX-Designers und IT-Sicherheitsexperten. Entwickle mein bestehendes OPA PETERS Bestellsystem zu einer zentralen Unternehmenssoftware namens **OPA PETERS Zentrale** weiter.

## A1. Unverhandelbare Grundregeln

- Arbeite ausschließlich am bestehenden Repository und an der vorhandenen Anwendung. Keine neue unabhängige Software, kein zweites produktives Bestellsystem, kein vollständiger Neubau ohne ausdrückliche Entscheidung.
- Erhalte sämtliche vorhandenen Daten, Funktionen und Geschäftsprozesse, soweit Änderungen nicht ausdrücklich beauftragt sind. Analysiere vorhandene Module vor Änderungen. Erweitere und vereinheitliche sie; vermeide doppelte Funktionen und parallele Datenpflege.
- Zentrale Stammdaten innerhalb eines Unternehmens, strikte Datentrennung zwischen Unternehmen. Keine automatische unternehmensübergreifende Synchronisierung, auch nicht von Mitarbeitern, Lieferanten, Kunden oder Artikeln.
- Modular, sicher, wartbar, erweiterbar; bevorzuge geeignete vorhandene Technologien. Begründe neue Abhängigkeiten und Architekturänderungen. Vermeide zusätzliche laufende Kosten und kostenpflichtige KI-Dienste ohne Freigabe.
- Einheitliches OPA PETERS Firmendesign, optimiert für Computer, MacBook, iPhone, iPad und Standort-Tablets.
- Keine unbestellten Zusatzfunktionen. Keine Dienstplanung, keine vollständige Finanz- oder Lohnbuchhaltung, keine automatische Zuschlagsberechnung, keine allgemeine Produktionskapazitätsbegrenzung, keine automatische Rohstoffbedarfsermittlung.
- Keine produktiven Veröffentlichungen, irreversiblen Datenänderungen, kostenpflichtigen Integrationen oder Löschung vorhandener Daten/Funktionen ohne ausdrückliche Freigabe.

## A2. Entwicklung, Datensicherheit und Freigabe

Arbeite mit nachvollziehbaren kleinen Änderungen und Entwicklungsbranches im bestehenden Repository. Teste in einer geschützten Umgebung derselben Anwendung mit synthetischen oder anonymisierten Daten. Das ist keine zweite produktive Anwendung. Keine ungeprüften Änderungen direkt auf dem Live-Server. Falls ein Testsystem nicht verfügbar ist, benenne dies als Blocker und lege einen sicheren Vorschlag vor.

Ermittle, wie produktive Datenbank, Einstellungen, Uploads, Dokumente, E-Mail-Zugangsdaten und Deployment tatsächlich verwaltet werden. Dass eine Datei nicht in Git liegt, schützt sie nicht vor Migrationen, fehlerhaften Schreibvorgängen oder Deployment-Skripten. Vor produktiven Änderungen: konsistente Sicherung, gesicherte Schlüssel, dokumentierter Wiederherstellungsplan, überprüfte Wiederherstellung und Freigabe. Keine produktiven Datenbanken, Einstellungen mit Geheimnissen, Personal- oder Kundendaten in Git hochladen. Geheimnisse nicht in Berichten ausgeben. Falls unsichere Alt-Konfiguration oder bereits offengelegte Geheimnisse gefunden werden, dokumentiere den Befund ohne Geheimniswerte und plane kontrollierte Rotation/Behebung.

Bevorzuge additive, versionierte Datenbankmigrationen mit Prüfungen der Datenintegrität. Notwendige nicht-additive Migrationen erst nach dokumentierter Begründung, Test, Sicherung und ausdrücklicher Freigabe. Keine stillen Datenverluste. Sorge für Idempotenz, Transaktionen, parallele Zugriffe und Rückrollmöglichkeiten. Beachte Europe/Berlin für betriebliche Kalendertage.

Prüfe bei jedem Paket Auswirkungen auf Bestand, Datenbank, Schnittstellen, Sicherheit, Datenschutz, Berechtigungen, Performance, mobile Bedienung, Kosten und Rückrollfähigkeit. Alle neuen Module müssen Mandanten- und Standortberechtigungen serverseitig durchsetzen. Keine vertraulichen Daten in Browserantworten, Logs, Benachrichtigungen oder Exporten für unberechtigte Nutzer.

## A3. Dokumentation und Abnahme

Pflege die bestehenden Dokumentationsdateien:

- `CLAUDE.md`: kurze verbindliche Entwicklungsregeln und Verweise auf den Masterauftrag.
- `docs/MASTERAUFTRAG.md`: dieses Dokument im Wortlaut als Referenz.
- `docs/PFLICHTENHEFT.md`: vollständige fachliche Anforderungen, eindeutige IDs/Zuordnung zu Arbeitspaketen.
- `docs/FAHRPLAN.md`: alle 13 Pakete, Abhängigkeiten, Umfang, Abnahmekriterien.
- `docs/FORTSCHRITT.md`: offen / in Arbeit / zur Abnahme / freigegeben, Blocker und nächster Schritt.
- `docs/ARCHITEKTUR.md`: Ist- und Zielarchitektur, Datenbankschema, Schnittstellen, Deployment, Sicherung und Wiederherstellung.
- `docs/TESTPROTOKOLL.md`: Testfälle, tatsächliche Ergebnisse, nicht ausgeführte Tests.
- `docs/CHANGELOG.md`: Änderungen, Entscheidungen, Migrationen und Rückrollhinweise.

Nach jedem Paket berichte verständlich auf Deutsch: Umsetzung und offene Punkte; Änderungen an Bestandsfunktionen und Dateien; Datenbankmigrationen; tatsächlich ausgeführte Tests und deren Ergebnisse; Risiken, technische Voraussetzungen und Kosten; konkrete Schritte für meinen eigenen Funktionstest; Rückrollmöglichkeit; Commit/Branch. Kennzeichne ungetestete Funktionen ausdrücklich. Beginne erst nach meiner Freigabe das nächste Paket. Eine Freigabe eines Arbeitspakets ist nicht automatisch eine Freigabe zur produktiven Veröffentlichung.

---

# B. Fahrplan und Arbeitspakete

## AP01 – Bestandsaufnahme und technische Architektur

Analysiere das vollständige bestehende Repository einschließlich app.py, buchhaltung.py, kundenbestellungen.py, static/, bestehender Dokumentation und Deployment-Konfiguration. Der bisherige Bericht nennt Python, SQLite, settings.json, etwa 40 Tabellen und zahlreiche Routen; bestätige die tatsächlichen Details anhand des Codes, ohne Geheimnisse auszugeben.

Untersuche Projektstruktur, Datenbanktabellen, vorhandene Geschäftslogik, Benutzer- und Standortverwaltung, interne und externe Bestellungen, Kundenverwaltung, Rezepturen, Kalkulation, Inventur, Buchhaltung, Zeiterfassung, Artikelverwaltung, Schnittstellen, E-Mail und Hosting. Erstelle eine Ist/Soll-Matrix für alle Anforderungen dieses Masterauftrags: vorhanden, teilweise vorhanden, fehlt, nicht prüfbar. Zeige doppelte Stammdaten und geeignete Zusammenführung ohne Verlust historischer Daten.

Prüfe SQLite und die bestehende Serverarchitektur auf Mehrbenutzerbetrieb, Transaktionen, parallele Zugriffe, Mandantenfähigkeit, Hintergrundprozesse, Migrationen und Sicherungen. Prüfe tatsächliche STRATO-Voraussetzungen, soweit Zugriff möglich: Tarif, Laufzeitumgebung, Speicher, HTTPS, Cron/Hintergrundprozesse, Mail, Dateizugriff, Staging, Backup und Deployment. Keine Annahme eines vorhandenen oder ausreichenden Zugangs. Prüfe WordPress-Anbindung. Dokumentiere Sicherheitsrisiken und bestehende Tests.

Erstelle eine Zielarchitektur, Migrationsreihenfolge, Sicherungs-/Wiederherstellungsplan und Abhängigkeitsplan. Berücksichtige, dass AP06 die Regeln aus AP08 benötigt und AP07/AP09/AP10 gemeinsame Dokument- und E-Mail-Grundlagen nutzen. Definiere vorgezogene Schnittstellen bei Bedarf, ohne unfreigegebene Pakete umzusetzen. Prüfe die bestehenden Geschäftsprozesse mit geeigneten nichtproduktiven Tests, sofern möglich.

**Abnahme:** Ist/Soll-Matrix, Architekturvorschlag mit begründeten Entscheidungen, Risiken und konkreten fehlenden Zugängen, Migrations- und Sicherungsplan, dokumentierte Testergebnisse. Keine Änderungen an produktiven Daten oder Programmabläufen. Nur Dokumentation und gegebenenfalls ausdrücklich als solche gekennzeichnete nichtproduktive Testhilfen; keine Veröffentlichung.

## AP02 – Unternehmen, Benutzerrechte, Sicherheit und Datensicherung

### Unternehmen

Mehrere Unternehmen in einer gemeinsamen Verwaltungsoberfläche, z. B. OPA PETERS Eis, OPA PETERS Feine Kost, OLIVICIO. Je Unternehmen vollständig eigene Standorte, Mitarbeiter, Kunden, Artikel, Produkte, Rezepturen, Lieferanten, Einkaufspreise, Bestellungen, Inventuren, Buchhaltungsdaten, E-Mail-Konten, Kalender, Einstellungen und Firmendesign. Keine gemeinsamen Stammdaten oder automatische Synchronisierung über Unternehmensgrenzen. Berechtigte Geschäftsführung kann Unternehmen wechseln und erhält eine übergreifende Übersicht, ohne Daten zusammenzuführen. Bestehende Daten erst nach bestätigter Zuordnung dem richtigen Mandanten zuweisen. Keine automatischen Kopien in andere Unternehmen.

### Rollen und Zugänge

Persönliche Admin-Konten; Rollen Geschäftsführung, Verwaltung/Büro, Standortleitung, Standortmitarbeiter/Service, Produktion und Buchhaltung mit individuellen Berechtigungsabweichungen. Standardmäßig minimal notwendige Rechte. Serverseitige Prüfung bei jeder Abfrage, Datei, API, Suche und Export. Standortanmeldung gemeinsam auf freigegebenem Tablet/Computer; personenbezogene Aktionen mit persönlicher Mitarbeiter-PIN (Arbeitsbeginn/-ende, Pausen, Warenbestellungen, Aufgaben, Abholung, Änderungswünsche). Kein privates Mitarbeiterportal. PINs sicher gehasht, begrenzte Fehlversuche, kein Klartext. Standortgeräte zentral registrieren, verwalten und sperren können. Keine Einkaufs- oder Gehaltsdaten für Standortmitarbeiter.

### Admin-Sicherheit

Sichere Passwortspeicherung, Zwei-Faktor-Authentifizierung mittels Authenticator-App, Wiederherstellungscodes, vertrauenswürdige Geräte (Standard 30 Tage, konfigurierbar), Übersicht und Widerruf von Sitzungen/Geräten, erneute Sicherheitsbestätigung bei sensiblen Vorgängen, Audit-Protokoll. Sichere Sessions, HTTPS, Schutz vor CSRF, XSS, Injection, unberechtigten Zugriffen, Brute Force, Bot-Angriffen und unsicheren Uploads. Schnittstellen und Geheimnisse absichern.

### Backup

Eigener geschützter Admin-Bereich mit automatischen täglichen Backups, zusätzlicher externer Sicherung unabhängig vom STRATO-Server, manuellem vollständigem Backup per Knopfdruck, verschlüsseltem Download, Wiederherstellung mit erneuter Sicherheitsbestätigung, Sicherungshistorie und Warnung bei Fehlern. Datenbanken, Dokumente, Bilder und notwendige Einstellungen konsistent sichern. Vorgeschlagene konfigurierbare Aufbewahrung: 30 tägliche und zwölf monatliche Sicherungen; diese Backup-Fristen ersetzen keine gesetzlichen Belegaufbewahrungsfristen. Schlüssel separat sicher aufbewahren. Wiederherstellung regelmäßig in geschützter Umgebung testen. Vollständige Sicherungen aller Mandanten nur für ausdrücklich berechtigte Systemadministration. Externen Speicheranbieter und Kosten erst nach Freigabe.

**Abnahme:** Tests für Mandantentrennung einschließlich manipulierten IDs, Suchvorschlägen, Dateidownloads und Exporten; Rechte, PIN, 2FA, Gerätewiderruf; Backup und tatsächlich geprüfte Wiederherstellung.

## AP03 – Firmendesign, Navigation und Dashboards

Modernisiere alle bestehenden Oberflächen ohne Funktionsverlust. OPA PETERS CI: Calder für Überschriften (vorhandene Schriftdateien und Nutzungsrechte prüfen), gut lesbare Ergänzungsschrift für Formulare/Tabellen, Creme #F5EFED, Beige #D9D2C6, Anthrazit #1F1C1A, warmes Grau #645D54. Hochwertig, schlicht, modern, einheitliche Buttons, Tabellen, Eingabefelder, Icons, Statusanzeigen und gute Kontraste. Bedienkonzept ähnlich Shopify Admin, nicht dessen Gestaltung kopieren. Responsive, touchfreundlich, performant.

Admin-Dashboard: seitliche Navigation, Unternehmensauswahl, Standortfilter, globale Suche und Glocke (vollständige Funktion AP12), Profil, offene Kundenbestellungen, interne Bestellungen, Änderungswünsche, Rechnungsanforderungen, Arbeitszeitfreigaben, Produktionsaufgaben und Preisänderungen. Offene Vorgänge bleiben sichtbar, bis bearbeitet.

Standort-Dashboard nach Standortlogin: heutige Kundenabholungen und Bestelldetails, Bestellsuche, Tagesaufgaben, Zeiterfassung, interne Warenbestellungen und allgemeine betriebliche Informationen. Tagesaufgaben sind Teamaufgaben für einen Standort. Erledigung per PIN mit Mitarbeiter, Zeit, Standort; monatliche Aufgabenstatistik je Mitarbeiter im Admin. Keine vertraulichen Unternehmensinformationen in Standortansicht. Funktionen anderer Pakete erst nach deren Freigabe vollständig anschließen.

**Abnahme:** vorhandene Funktionen über neue Navigation erreichbar, getrennte Ansichten, ausreichende Kontraste und Touchflächen, mobile Tests, Aufgabenabschluss und Statistik.

## AP04 – Artikel- und Lieferantenstammdaten

Erweitere vorhandene Artikelverwaltung zur zentralen Stammdatenverwaltung je Unternehmen. Ein Artikel für interne Bestellungen, Rezepturen/Kalkulation und Inventuren. Unterstütze Artikelnummer, Name, Kategorie, Lieferant, Lieferantenartikelnummer, Gebindegröße, Mengen-/Bestell-/Kalkulationseinheit, aktuellen Netto-EK, Preishistorie, Standortzuordnung, aktiv/inaktiv und Verwendungsbereiche. Mehrere Lieferanten pro Artikel mit jeweils eindeutigem Gebinde und Preis. Interne Produktionsstellen und sonstige Einkaufsquellen (z. B. Amazon) als Bezugsquellen. Lieferantenkontakte und Bestellinformationen.

Einheiten korrekt umrechnen: Stück, Gebinde, g, kg, ml, l. kg und l niemals pauschal gleichsetzen; nur mit hinterlegtem geeigneten Faktor/Dichte. Historische Artikel- und Preisbezüge erhalten. Verwendete Artikel nicht versehentlich löschen; deaktivieren statt historische Referenzen zu zerstören. Keine unternehmensübergreifende Synchronisierung.

**Abnahme:** Ein Artikel kann in allen drei Modulen verwendet werden; Preise, Einheiten, Lieferanten und Historie bleiben konsistent.

## AP05 – Interne Warenbestellungen

Einfacher Standortshop: Artikel und Mengen auswählen, Absenden per persönlicher PIN. Bestellung erscheint sofort im Admin unter interne Bestellungen. Keine zusätzliche Freigabe, kein Bestellschluss, keine Bestellerinnerung. Bereits am selben lokalen Kalendertag für denselben Standort bestellte Artikel markieren (z. B. grün) mit Datum/Zeit, Menge und Mitarbeiter. Zusätzliche Bestellung bewusst bestätigen; Schutz gegen doppelte Übermittlung. Tagesmarkierung am nächsten Tag neu, Historie erhalten. Kein automatischer Übertrag fehlender Artikel in den nächsten Tag, keine verpflichtende Wareneingangsbestätigung.

Admin: aggregiere Bestellungen nach Datum/Zeitraum, Standort, Kategorie, Lieferant, Einkäufer oder interner Produktionsstelle. Identische Artikel mit kompatiblen Einheiten addieren, Standortanteile jederzeit sichtbar. A4-Druckliste pro Standort nach Kategorie mit Menge, Einheit und manuellen Abhakfeldern. Lieferantenliste über alle ausgewählten Standorte desselben Unternehmens: Artikel, Gesamtmenge, Standortteilmengen, aktueller Netto-EK, voraussichtlicher Gesamtpreis je Artikel, Lieferantensumme, Gesamtkostenübersicht. PDF und direkter Druck. Preise nur im berechtigten Admin-Bereich. Ein optionaler Druckstatus wurde vorgeschlagen, ist nicht zwingend; keine zusätzliche Wareneingangslogik. Interne Warenbestellungen lösen keine automatische Produktionsplanung aus.

**Abnahme:** Test mit Schwarzenbek und Büchen, gleichen Artikeln, verschiedenen Mengen/Einheiten und zwei Lieferanten; korrekte Summen, Tagesmarkierung und Druck; keine Preisoffenlegung im Standortbereich.

## AP06 – Öffentlicher Onlineshop / WordPress

Modernisiere bestehenden Shop auf opapeters.de und verbinde ihn mit der Zentrale. WordPress bleibt öffentliches Frontend. Keine doppelte Produktverwaltung in WordPress. Produkte zentral verwalten: Eistorten, Eispralinen, mobile Eisvitrinen, Eistonnen und spätere Produkte; Bilder, Beschreibungen, Preise, Größen, Varianten, Sorten, Zusatzoptionen, Sichtbarkeit, saisonale Angebote, Mengenrabatte, Abholstandorte, Zeiten, Vorlauf und Verfügbarkeit.

Modernes, flüssiges Einkaufserlebnis ähnlich dem eigenen Shopify-Shop olivicio.de: Produktübersicht, Detailseite, seitlich rechts öffnender Warenkorb, übersichtliche Auswahl, einfacher Bestellabschluss, mobil optimiert. Konfigurierbare Mengenrabatte und Upsell-Hinweise (z. B. Preisvorteil bei zwei Eistorten, wenn Rabatt aktiv). Bestehende Bestell- und Zahlungswege beibehalten, soweit nicht ausdrücklich geändert.

Server validiert Preis, Rabatt, Varianten, Termine, Verfügbarkeit und Bestellung. Abholtermine nach AP08. Keine allgemeinen Tageslimits für Bestellungen/Produktion. Reale begrenzte Mietgerätebestände und bestehende Reservierungslogik erhalten; Doppelreservierung verhindern. Bestätigte Bestellungen unmittelbar in Zentrale. Sichere, idempotente WordPress-Schnittstelle; keine mehrfach erzeugten Aufträge bei Wiederholungen. Schutz vor Spam/Fake-Bestellungen auch bei Kontaktformularen (serverseitige Validierung, Rate-Limits, Honeypot, ggf. geeigneter Bot-Schutz); Kosten und externe Dienste vorher abklären. Bildgrößen und Ladezeiten optimieren. AP08-Regeln bei Integration früh berücksichtigen; öffentliche Terminlogik erst produktiv freigeben, wenn vollständig getestet.

**Abnahme:** mobile Testbestellung mit Varianten, Mengenrabatt, korrektem Preis und Termin; Wiederholungsversuch erzeugt keinen Doppelauftrag; begrenzte Geräte bleiben verfügbarkeitsgeprüft.

## AP07 – Kundenaufträge, Abholung, Änderungswünsche und E-Mail

Bestehende Auftragsverwaltung erweitern. Auftragsdetails: Bestellnummer, Kunde, Produkte/Varianten, Mengen/Preise, Sonderwünsche, Abholort/-datum/-uhrzeit, Zahlungs-/Bearbeitungs-/Produktionsstatus, interne Notizen, Änderungshistorie, chronologische bestellbezogene E-Mail-Kommunikation. Standort sieht heutige Abholungen und kann standortberechtigt über andere Tage hinweg nach Name, Nummer und Datum suchen und erforderliche Details öffnen.

Bei Abholung per PIN markieren: abgeholt, bezahlt/bereits bezahlt oder Rechnung erforderlich (Zahlung und Abholung als getrennte Zustände führen, wenn nötig). Rechnungsanforderung sofort als offene Admin-Aufgabe; bleibt bis bearbeitet. Keine nachträgliche Benachrichtigung an den Standort. Kein automatischer Rechnungsversand als Zusatzfunktion.

Standort darf bestehende Kundenbestellung nicht selbst verändern. Änderungswunsch/Notiz mit Mitarbeiter, Standort, Zeit, betroffenen Daten und Beschreibung (z. B. Dekoration grün statt blau). Admin sieht sofort Auftrag, bisherigen und gewünschten Stand; genehmigen, bearbeiten und genehmigen, ablehnen, optional interner Kommentar. Genehmigung aktualisiert Auftrag und zugehörige Produktionsaufgaben nachvollziehbar. Historie der ursprünglichen Werte erhalten. Keine automatische Kunden-E-Mail nach Genehmigung; manuelle Kommunikation.

STRATO-Mailkonten sicher per IMAP/SMTP anbinden. Für Aufträge ausschließlich bestellbezogene Nachrichten zuordnen, keine allgemeine Kundenanfragenverwaltung. Zuordnung über Bestellnummer, Nachrichtenreferenzen, Kunden-E-Mail und eindeutige Kontextmerkmale; unsichere Zuordnungen bestätigen lassen. Antworten aus Auftrag mit echtem STRATO-Absender, gesendete Nachrichten auch im normalen Gesendet-Ordner (IMAP APPEND nur falls nötig; Duplikate verhindern), Antworten aus Apple Mail/iPhone importieren. Chronologie, interne Notizen getrennt von Kundennachrichten, Deduplizierung. Wiederverwendbare Antwortvorlagen, optionale KI-Entwürfe nur mit manueller Prüfung vor Versand; bevorzugt ohne zusätzliche laufende Kosten. Lokale Modelle (z. B. Ollama) nur bei geeigneter tatsächlicher Infrastruktur. Keine Behauptung, ein ChatGPT-/Claude-Abo enthalte kostenlose API-Nutzung. Zugangsdaten nicht in Git.

**Abnahme:** Abholung mit Rechnungsanforderung; standortseitiger Änderungswunsch ohne Direktänderung, Admin-Freigabe aktualisiert Auftrag und Produktion; Mailantwort und externe Antwort erscheinen einmalig im korrekten Auftrag.

## AP08 – Produktionsplanung und Unternehmenskalender

Automatische Produktion ausschließlich aus Kundenaufträgen für Eistorten, Eispralinen, Eisvitrinen und Eistonnen. Keine gewöhnlichen Eisschalen, sonstigen Waren oder internen Bestellungen. Standardvorlauf in Kalendertagen: Eistorten 3, Eispralinen 3, Eisvitrinen 3, Eistonnen 7. Standardproduktion Montag, Dienstag, Donnerstag, Freitag; Mittwoch, Samstag, Sonntag frei.

Algorithmus: Abholdatum minus N Kalendertage; wenn kein aktiver Produktionstag, rückwärts zum letzten aktiven Tag. Beispiel Samstag Abholung, minus 3 = Mittwoch, daher Herstellung Dienstag; bei aktivem Mittwoch Herstellung Mittwoch. Admin konfiguriert Vorläufe, aktive Wochentage, Feiertage, Ausnahmen und Sonderproduktionstage. Keine Endlosschleife bei fehlenden Produktionstagen: Konfigurationsfehler sichtbar machen. Öffentliche Abholterminwahl respektiert Regeln. Admin kann kurzfristige Bestellungen/Planung bewusst überschreiben.

Eistorten: getrennte Herstellung und abschließende Dekoration am Abholtag. Eisvitrinen/Eistonnen: bestellte Sorten und Produktmengen in Aufgaben anzeigen; Mietabholung und Rückgabe im Kalender. Aufgaben offen/in Bearbeitung/fertig, manuell verschoben erkennbar, mit Auftrag verknüpft, keine Duplikate. Bei geänderten Regeln offene automatisch geplante Aufgaben neu berechnen; manuell bearbeitete/abgeschlossene Aufgaben nicht still überschreiben. Genehmigte Auftragsänderungen und Stornos mit Planung abgleichen; Konflikte mit fertigen/manuellen Aufgaben zur Prüfung markieren. Keine Tageskapazitätslimits.

Unternehmenskalender ähnlich Apple Kalender: Tages-, Wochen- (Standard) und Monatsansicht; farblich unterscheidbare Kategorien; Filter nach Standort, Produkt, Status; direkt zu Auftragsdetails. Herstellung, Dekoration, Abholung, Mietrückgabe, Urlaub und weitere Abwesenheiten berechtigungsabhängig sichtbar. Krankheit/Personaldaten geschützt. Keine Dienstplanung. Europe/Berlin einschließlich Sommer-/Winterzeit.

**Abnahme:** Termine für alle vier Produktarten inklusive produktionsfreier Tage, Ausnahmen und Regeländerung; Eistorte mit zwei Aufgaben; Auftragsänderung ohne Duplikate und ohne Überschreibung fertiger Aufgaben; Kalenderfilter und manuelle Ausnahme.

## AP09 – Rezepturen, Kalkulation, Einkaufspreise und Inventur

Erweitere bestehende Module, keine parallele Kalkulations- oder Inventursoftware. Rezepturbestandteile mit Artikelstamm des Unternehmens verknüpfen. Einkaufspreis, Gebinde, Einheit, Rezepturmenge, Kosten je Einheit, Gesamtkosten, bestehender Kalkulationsfaktor, aktueller und empfohlener Verkaufspreis, tatsächlicher Verkaufsfaktor. Vorhandene Kalkulationsmethodik erhalten, Netto/Brutto eindeutig unterscheiden. Bei EK-Änderung alle betroffenen Kalkulationen aktualisieren; Warnung bei unterschrittenem Faktor oder fehlenden Preisen (fehlende Preise nicht als null behandeln). Verkaufspreisänderung nur ausdrücklich freigeben. Keine automatische Rohstoffbedarfsermittlung und keine zusätzliche Produktionsmengenplanung.

Manuelle EK-Pflege und Preisentwicklung mit Datum, Benutzer und Herkunft. PDF-Einkaufsrechnungen hochladen oder aus STRATO-Mailkonten importieren. Erkennung von Lieferant, Rechnungsnummer, Datum, Artikelnummer, Bezeichnung, Gebinde, Menge, Netto-EK und relevanten Rabatten. Bestehende Artikel möglichst eindeutig zuordnen; bei unbekannten Artikeln Zuordnungsvorschlag oder bewusste Neuanlage. Vor Freigabe alter/neuer EK, prozentuale Veränderung, betroffene Rezepturen und Kalkulationseffekt. Einzel- oder Sammelfreigabe. Keine unkontrollierten Preisüberschreibungen. Bevorzuge PDF-Textextraktion und regelbasierte Verarbeitung, bei Bedarf lokale OCR/KI; Zuverlässigkeit und Hosting prüfen. Gleiche Originalrechnung für AP10 nutzen, keine doppelte Dokumentenablage.

Inventur für Tablet verbessern: standortbezogene Inventuren, Kategorie, Suche, große Eingabefelder, Filter noch nicht gezählt, Fortschritt, Inventurwert, PDF und Tabellenexport. Offene Inventuren mit aktuellen EK; bei Abschluss verwendete Preise dauerhaft als Snapshot speichern. Spätere Preisänderungen ändern abgeschlossene Inventuren nicht. Alle historischen Bewertungen erhalten.

**Abnahme:** Preisänderung mit Freigabe aktualisiert Rezepturkosten, nicht automatisch Verkaufspreis; Rechnung nur einmal gespeichert; korrekte Einheiten und Warnungen; offene Inventur aktualisiert, abgeschlossene bleibt unverändert.

## AP10 – Buchhaltungsassistent und Steuerberaterexport

Erweitere vorhandenen Buchhaltungsassistenten, keine vollständige Finanzbuchhaltung. Kontoauszüge und bereits unterstützte Bankdatenformate importieren: Buchungsdatum, Betrag, Zahlungspartner, Verwendungszweck, Rechnungsnummer sofern vorhanden. Doppelte Importe verhindern. Relevante Rechnungen/Belege aus STRATO-Mailkonten, insbesondere PDF-Anhänge, suchen und Bankbewegungen zuordnen. Übereinstimmung anhand Rechnungsnummer, Zahlungspartner, Rechnungs-/Zahlungsbetrag, Verwendungszweck, Datum. Skonto, Gutschriften, Teil-/Sammelzahlungen berücksichtigen, soweit zuverlässig. Eindeutige Übereinstimmung automatisch zuordnen, unsichere als Vorschlag zur Bestätigung/Ablehnung. Keine falsche Zuordnung durch bloße Betragsgleichheit.

Liste fehlender Belege, manuelles Hochladen und Zuordnen, Korrektur, Suche in vorhandenen Dokumenten, interne Notizen. Zentrale Dokumentenablage mit AP09, Originaldokument unverändert, nachvollziehbare Zuordnungshistorie und Deduplizierung. Mandantenspezifische Postfächer und Dokumente.

Monatliches Exportpaket je Unternehmen als ZIP: Kontoauszüge/importierte Bankbewegungen, zugeordnete Originalrechnungen und Belege, Zuordnungsübersicht, fehlende Belege, verständliche Ordnerstruktur, geeignete PDF-/CSV-Übersicht. Keine umfassende Umsatzanalyse, Personalkostenanalyse, automatische Steuerberechnung oder vollständige Buchhaltungssoftware. Schutz und Aufbewahrung geschäftlicher Dokumente prüfen; keine unbestätigte Behauptung steuerrechtlicher/GoBD-Konformität.

**Abnahme:** wiederholter Import erzeugt keine Duplikate; sichere, unsichere und fehlende Zuordnungen korrekt unterscheidbar; korrigierbar; Monats-ZIP vollständig und mandantensicher.

## AP11 – Mitarbeiterverwaltung, Zeiterfassung, Urlaub und Lohnvorbereitung

Bestehende Mitarbeiterverwaltung und Zeiterfassung erweitern. Mitarbeiterstammdaten je Unternehmen separat: persönliche Daten, PIN, Beschäftigungsart, Standort, Eintritt, aktiv/inaktiv, individueller Stundenlohn oder monatliches Festgehalt, vertragliche Arbeitszeit, jährlicher Urlaubsanspruch und Resturlaub, optionales Arbeitszeitkonto. Vergütungsänderungen mit Gültigkeitsdatum und Historie. Kein gemeinsamer Mitarbeiterstamm über Unternehmen hinweg.

Gemeinsam genutztes Standortgerät, Identifizierung per PIN. Arbeitsbeginn/-ende, Pausenbeginn/-ende und Bemerkung (z. B. warum länger gearbeitet). Unvollständige Buchungen und fehlendes Arbeitsende markieren. Keine privaten Mitarbeiterportale.

Admin-Dashboard: offene Arbeitszeitfreigaben gruppiert nach Datum und Standort. Je Mitarbeiter Name, Beginn, Ende, Pausen, tatsächliche Nettoarbeitszeit, Bemerkung, Status. Einzeln bestätigen oder bearbeiten, Standort-Gesamtzeit, unten Sammelbestätigung vollständiger plausibler Zeiten. Offene vergangene Tage bleiben sichtbar. Änderungen mit Originalwerten, neuen Werten, Benutzer und Zeit protokollieren. Keine stillen Korrekturen.

Individuelles Arbeitszeitkonto pro Mitarbeiter aktivierbar/deaktivierbar. Aushilfen standardmäßig nur tatsächliche Arbeitszeit, keine automatischen Minusstunden bei deaktiviertem Konto. Bei aktiviertem Konto Soll-/Iststunden, Plus-/Minusstunden, Monatssaldo und Übertrag, unter Berücksichtigung der konkreten Arbeitszeitvereinbarung und Abwesenheiten. Vertragliche Regeln und rechtliche/fachliche Voraussetzungen prüfen; keine pauschalen Minusstunden bei nicht vom Mitarbeiter verursachtem Arbeitsausfall. Fachlich unklare Fälle markieren, nicht automatisch buchen.

Urlaub/Abwesenheiten: Urlaub, Krankheit, Überstundenabbau, unbezahlte Abwesenheit. Urlaub nach hinterlegten Regeln abziehen; Krankheit separat und ohne Urlaubsabzug. Kalenderdarstellung nach Berechtigung und Standortfilter, sensible Informationen schützen. Keine Dienstplanung – separates bestehendes System.

Monatliche Lohnvorbereitung je Unternehmen für Verwaltung und Steuerberater: bestätigte Zeiten, gültige Vergütung, Urlaub, Abwesenheiten und optionale Arbeitszeitkonten; PDF/Tabellenexport; fehlende Freigaben und unvollständige Zeiten markieren. Keine vollständige Lohnabrechnung, keine automatische Sonntags-, Feiertags- oder Nachtzuschlagsberechnung. Berechnungsmethodik bei verschiedenen Beschäftigungsverhältnissen und Abwesenheiten fachlich prüfen und offene Fragen dokumentieren. Gehälter nur für berechtigte Admins.

**Abnahme:** PIN-Zeiterfassung inklusive Pausen, Anmerkung, fehlendem Ende und Korrekturhistorie; Einzel-/Sammelfreigabe; Aushilfe ohne Zeitkonto und Festangestellter mit Zeitkonto; Urlaub/Krankheit getrennt; Monatsübersicht nur aus bestätigten Daten, Rechte geprüft.

## AP12 – Globale Suche, Benachrichtigungszentrale und Push

Zentrales Suchfeld im Admin-Header. Durchsuche Kunden, Kunden-/interne Bestellungen, Artikel, Produkte, Rezepturen, Lieferanten, Mitarbeiter, Arbeitszeiten, Rechnungen, Belege, bestellbezogene E-Mails, Produktionsaufgaben und Kalendertermine. Ergebnisse während Eingabe nach Bereichen gruppiert; Teilbegriffe, Nummern, kleine Tippfehler berücksichtigen; direkt zum Datensatz. Mandant und Berechtigungen bei Treffern, Vorschlägen und Detailabruf serverseitig durchsetzen. Keine vertraulichen Suchausschnitte für Unberechtigte.

Glocke im Admin: neue Kunden-/interne Bestellungen, Änderungswünsche, bestellbezogene E-Mails, Rechnungsanforderungen, offene Zeitfreigaben, überfällige Produktionsaufgaben, Preisfreigaben, Backup-Fehler, Sicherheitsereignisse. Ungelesene Benachrichtigung und offene Aufgabe unterscheiden; Lesen schließt Aufgabe nicht. Aufgaben bleiben bis zur tatsächlichen Bearbeitung sichtbar. Keine doppelten Benachrichtigungen.

Je berechtigtem Admin und Ereignistyp individuell konfigurierbare Push-Nachrichten auf iPhone, iPad, MacBook, Desktop-Browser auch bei geschlossenem System, soweit Plattform unterstützt. PWA/Web Push prüfen, tatsächliche Voraussetzungen und Einrichtung pro Browser/Gerät dokumentieren. Kein Versprechen universeller Unterstützung. Klick führt zum Vorgang nach Authentifizierung. Keine sensiblen Details auf Sperrbildschirm/Push-Text. Möglichst ohne laufende Kosten; externe kostenpflichtige Dienste nur nach Freigabe.

**Abnahme:** Suche findet richtige Datensätze, keine unberechtigten Ergebnisse; Ereignis erzeugt einmalige Nachricht, offene Aufgabe bleibt beim Lesen; individuelle Push-Einstellungen und tatsächliche Zustellung auf unterstützten Testgeräten nachgewiesen oder als ungetestet markiert.

## AP13 – Gesamttests, Performance und kontrollierter Produktivbetrieb

Keine zusätzlichen Funktionen, Fokus auf Stabilität, Sicherheit, Datenintegrität, Bedienung und Performance. Führe vollständige End-to-End- und Regressionstests aus:

1. Eistorte auf opapeters.de bestellen, Auftrag erscheint, Herstellung/Dekoration automatisch geplant, Standort sieht Abholung.
2. Änderungswunsch am Standort, Admin-Freigabe, korrekter Auftrag und Produktionsplan, Historie erhalten.
3. Warenbestellungen Schwarzenbek/Büchen, zusammengefasste Lieferanten- und Standortlisten, richtige Preise und Mengen, keine Preisoffenlegung.
4. Einkaufsrechnung aus E-Mail importieren, Artikelzuordnung, Preisvorschlag, Freigabe, Rezepturkosten korrekt aktualisiert.
5. Mitarbeiter erfasst Zeiten/Pausen, Admin korrigiert/bestätigt, Monatsübersicht korrekt.
6. Abholung mit Rechnungsanforderung, offene Admin-Aufgabe bis bearbeitet.
7. Kontoauszug, Belegzuordnung, fehlende Belege und Monats-ZIP.
8. Abgeschlossene Inventur bleibt trotz EK-Änderung unverändert.
9. Zweites Unternehmen vollständig getrennt, einschließlich manipulierten IDs, Export, Suche und Dokumentzugriff.
10. Vollständiges verschlüsseltes Backup in geschützter Testumgebung wiederherstellen und Daten abgleichen.
11. Parallele Bearbeitung von Aufträgen/Zeiten; keine verlorenen Änderungen oder Doppelbestellungen.
12. Reale Geräteverfügbarkeit bei gleichzeitigen Reservierungen und Rückgaben; keine allgemeinen täglichen Kapazitätsgrenzen.
13. E-Mail von Zentrale und Apple Mail, korrekte Zuordnung und Gesendet-Ordner ohne Duplikate.

Sicherheit: Mandanten-/Standorttrennung, Rollen, Login/2FA, PIN, vertrauenswürdige Geräte und Widerruf, API, Datei-Uploads, Bot-Schutz, Eingabemanipulation, vertrauliche Dokumente, Backup-Verschlüsselung, Geheimnisse, Sessions. Keine realen persönlichen Daten für Tests ohne entsprechende Schutzmaßnahmen.

Performance: Ladezeiten messen, Datenbankabfragen/Indizes, Bilder, Suchfunktion, große Tabellen, Mail-/Dokumentenverarbeitung und WordPress-Schnittstelle optimieren. Messungen vorher/nachher dokumentieren. MacBook, iPhone, iPad, Standort-Tablets soweit verfügbar tatsächlich testen; nicht ausgeführte Tests offen nennen.

Migration: relevante Datensatzanzahlen und Stichproben/Integritätsprüfungen vor/nach Migration vergleichen; keine Bestellungen, Inventuren, Rezepturen, Arbeitszeiten, Mitarbeiter oder Dokumente verlieren. Rückrollplan einschließlich Datenbankstand und seit Deployment neu entstandener Daten; nicht blind altes Backup über neue Bestellungen spielen.

Veröffentlichung: vorher vollständige konsistente Sicherung und Wiederherstellungstest, dokumentierter Einspielplan, meine ausdrückliche Freigabe, anschließende Smoke-Tests und Überwachung. Falls Voraussetzungen fehlen, nicht veröffentlichen. Erstelle Bedienungsanleitung für Verwaltung und kurze Standortanleitung, Server-/Zugangskonfiguration, Updates, Sicherung und Wiederherstellung. Abschließender Prüfbericht mit bestandenen, fehlgeschlagenen und nicht durchgeführten Tests sowie bekannten Einschränkungen. Keine Behauptung vollständiger Betriebsfähigkeit ohne Nachweis.

**Abnahme:** alle kritischen End-to-End-, Sicherheits-, Migrations- und Wiederherstellungstests bestanden; verbleibende Einschränkungen dokumentiert und ausdrücklich akzeptiert; produktiver Betrieb nur nach gesonderter Freigabe.

---

# C. Wiederverwendbare Arbeitsanweisungen

## C1. Kontrollprompt nach jedem Arbeitspaket

> Vergleiche die tatsächliche Implementierung des zuletzt bearbeiteten Arbeitspakets mit dem Masterauftrag und den Abnahmekriterien. Prüfe Vollständigkeit, Bestandsschutz, Datenintegrität, doppelte Funktionen/Datenstrukturen, Schnittstellen, Rechte und Mandantentrennung, mobile Bedienung, Sicherheit, Performance und Rückrollbarkeit. Führe die relevanten Tests tatsächlich aus und dokumentiere Ergebnisse. Behebe nachgewiesene Fehler innerhalb des freigegebenen Umfangs. Aktualisiere Projektdokumentation, Fortschritt, Testprotokoll und Changelog. Berichte auf Deutsch mit Commit, offenen Punkten und konkreter Testanleitung. Beginne nicht das nächste Arbeitspaket und veröffentliche nicht produktiv ohne meine Freigabe.

## C2. Fortsetzung nach Freigabe

> Lies die aktuelle Projektdokumentation und den Masterauftrag. Prüfe den tatsächlichen Repository-Stand und die Freigabe des vorherigen Pakets. Beginne ausschließlich mit dem von mir freigegebenen Arbeitspaket AP[Nummer]. Erhalte alle bestehenden Funktionen und Daten. Arbeite im bestehenden Repository, teste nichtproduktiv, aktualisiere die Dokumentation und berichte abschließend. Keine produktive Veröffentlichung ohne gesonderte Freigabe.

## C3. Neuer Claude-Chat

> Wir entwickeln das bestehende Repository kim-ole-peters-source/opa-peters-bestellsystem zur OPA PETERS Zentrale weiter. Lies CLAUDE.md, docs/MASTERAUFTRAG.md und die vollständige aktuelle Projektdokumentation. Analysiere den aktuellen Quellcode, vergleiche dokumentierten und tatsächlichen Stand, nenne Widersprüche oder fehlende Informationen. Keine unabhängige Neuentwicklung. Setze ausschließlich das ausdrücklich freigegebene nächste Paket fort. Keine produktiven Datenänderungen oder Veröffentlichung ohne Freigabe.

---

# D. Offene technische Voraussetzungen und bewusst gesetzte Grenzen

Die tatsächliche Live-Konfiguration bei STRATO, produktive Datenbankstruktur und Datenintegrität, verfügbare Ressourcen für Hintergrundjobs, externe Backups, OCR/lokale KI, Push und WordPress-Schnittstelle sind noch zu überprüfen. Der Masterauftrag basiert auf den fachlichen Vereinbarungen und dem bisherigen Entwicklungsbericht, nicht auf einer unabhängigen Live-Abnahme. Es werden keine Zugangsdaten vorausgesetzt oder mitgeliefert. Konkrete Anbieter, Kosten, Bibliotheken, endgültige Zielarchitektur und gegebenenfalls notwendige Hosting-Änderungen werden erst nach AP01 entschieden. Die vorgeschlagenen 30 Tage für vertrauenswürdige Geräte und Backup-Aufbewahrung 30 Tage/12 Monate sind konfigurierbare Standards. Zusätzliche Sicherheitsmaßnahmen, explizite Abnahmekriterien, Entwicklungsbranches, Testumgebung und dokumentierte Freigabepunkte dienen dem Schutz des bestehenden Systems und ändern nicht den fachlichen Auftragsumfang.

**Aktuelle Freigabe: Nur Dokumentationsübernahme und AP01.**
