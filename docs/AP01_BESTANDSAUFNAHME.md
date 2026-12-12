# AP01 – Bestandsaufnahme

**Stand:** 8. Dezember 2026 · **Grundlage:** Commit `e37cbbe` (07.12.2026)
**Anforderungen:** AP01-1 bis AP01-13 · **Status:** zur Abnahme

Diese Datei enthält die Ergebnisse der Bestandsaufnahme: Ist/Soll-Matrix,
doppelte Stammdaten, Bewertung von Datenbank und Serverarchitektur,
Sicherheitsbefunde, fehlende Zugänge, Widersprüche und Abhängigkeitsplan.

Die Zielarchitektur, die Migrationsreihenfolge und der Sicherungsplan stehen in
`docs/ARCHITEKTUR.md`, die Testergebnisse in `docs/TESTPROTOKOLL.md`.

**Geprüft wurde ausschließlich eine Arbeitskopie des Repositorys und eine
Testinstanz mit leerer Datenbank. Produktive Daten und Abläufe wurden nicht
berührt.**

---

## 1. Was tatsächlich geprüft wurde

| Prüfung | Umfang | Ergebnis |
|---|---|---|
| Code gelesen | `app.py` (12.721 Zeilen), `buchhaltung.py` (2.494), `kundenbestellungen.py` (1.211), `static/*` (5.400), `update.sh`, `api/index.py`, `vercel.json`, `pyproject.toml` | siehe unten |
| Syntaxprüfung | alle Python-, JavaScript- und Shell-Dateien | bestanden |
| Testinstanz | leere Datenbank, eigenes Datenverzeichnis, eigener Port | gestartet, 40 Tabellen selbst angelegt |
| Funktionsprüfungen | 26 Einzelprüfungen gegen die Testinstanz | 23 bestanden, 3 Befunde |
| Lastprobe | 40 gleichzeitige Anfragen | Befund, siehe Abschnitt 6 |
| Server, Mailkonten, WordPress | – | **nicht prüfbar**, kein Zugang (Abschnitt 8) |

**Bestätigung der Angaben aus dem bisherigen Bericht (AP01-2):**

| Angabe | Tatsächlich |
|---|---|
| Python, SQLite, `settings.json` | bestätigt |
| „etwa 40 Tabellen" | bestätigt: **40**, aber in **zwei** Datenbankdateien (21 + 19) – das war im bisherigen Bericht nicht erwähnt |
| „zahlreiche Routen" | bestätigt: **169** Adressen, davon 130 in der Verwaltung und 2 Schnittstellen |
| Verschiebung der README-Dateien | geprüft: **kein** Verweis darauf in Programm, Skripten, Konfiguration oder Service-Worker. Die Verschiebung hat nichts beeinträchtigt |

---

## 2. Ist/Soll-Matrix

**Lesehilfe:** ● vorhanden · ◐ teilweise vorhanden · ○ fehlt · ? nicht prüfbar

### Grundregeln und Entwicklung (G, E)

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| G1 | Nur bestehendes Repository | ● | wird eingehalten |
| G2 | Daten und Funktionen erhalten | ● | bisher nichts entfernt außer dem bewusst zurückgenommenen Tagesabschluss |
| G3 | Keine doppelte Datenpflege | ◐ | vier Stellen mit Doppelpflege gefunden, Abschnitt 5 |
| G4 | Mandantentrennung | ○ | keine Unternehmenskennung in irgendeiner Tabelle |
| G5 | Modular, wartbar | ◐ | drei Module, aber `app.py` mit 12.721 Zeilen ist der Flaschenhals |
| G6 | Einheitliches Firmendesign, alle Geräte | ◐ | eigenes Design vorhanden, Handy-Darstellung im November verbessert; CI nach AP03 noch nicht umgesetzt |
| E1 | Entwicklungsbranches | ○ | bisher ausschließlich auf `main` entwickelt |
| E2/E3 | Geschützte Testumgebung | ◐ | lässt sich mit eigenem Datenverzeichnis starten – nachgewiesen; es gibt aber keine eingerichtete Stufe auf dem Server |
| E8 | Additive Migrationen | ◐ | additiv ja, aber ohne Versionsnummer und ohne Transaktion, Abschnitt 6 |
| E9 | Idempotenz, Transaktionen, parallele Zugriffe | ◐ | idempotent ja; Transaktionen und parallele Zugriffe unzureichend |
| E10 | `Europe/Berlin` | ● | zentral umgesetzt |
| E12 | Serverseitige Rechteprüfung | ◐ | Anmeldung wird geprüft (nachgewiesen); feinere Rollen und Mandant fehlen |

### AP02 – Unternehmen, Rechte, Sicherheit, Sicherung

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP02-1 bis 5 | Mehrere Unternehmen, getrennte Stammdaten | ○ | vollständig neu zu bauen |
| AP02-6 | Persönliche Admin-Konten, sechs Rollen | ○ | es gibt **eine** Admin-PIN für alle |
| AP02-7 | Minimale Rechte, serverseitige Prüfung überall | ◐ | Anmeldeprüfung vorhanden, Rollenprüfung nur für Standortrollen |
| AP02-8 | Mitarbeiter-PIN für personenbezogene Aktionen | ◐ | in der Zeiterfassung und bei Aufgaben über Mitarbeiterauswahl, aber ohne PIN je Person |
| AP02-9 | Kein privates Mitarbeiterportal | ● | gibt es nicht |
| **behoben** (AP02) – PBKDF2, Umstellung beim Start | PINs sicher gehasht, Fehlversuche begrenzt | ○ | Standortpasswörter im Klartext, Admin-PIN schwach gehasht, keine Begrenzung – Abschnitt 7 |
| AP02-11 | Standortgeräte registrieren und sperren | ○ | fehlt |
| AP02-12 | Keine Einkaufs- oder Gehaltsdaten im Standort | ◐ | Preise sind im Standortbereich nicht sichtbar; durchgehend geprüft ist das nicht |
| AP02-13 | Zwei-Faktor-Anmeldung, Wiederherstellungscodes | ○ | fehlt vollständig |
| **behoben** (AP02) – Sitzung mit Ablauf und Widerruf | Vertrauenswürdige Geräte, Sitzungen widerrufen | ○ | Admin-Cookie ist ein fester Wert ohne Ablauf – nachgewiesen |
| AP02-15 | Sicherheitsbestätigung, Audit-Protokoll | ◐ | Protokoll nur in der Buchhaltung |
| **behoben** (AP02) | CSRF, XSS, Injection, Brute Force, Bot, Uploads | ◐ | XSS, Injection und Uploads gut; CSRF und Brute Force fehlen – Abschnitt 7 |
| AP02-17 | Täglich automatisch, extern, verschlüsselt, Wiederherstellung | ○ | Sicherung nur beim Einspielen, auf demselben Server, unverschlüsselt, nie wiederhergestellt |
| AP02-18 | Konsistent sichern | ○ | `cp` auf laufende Datenbank kann Zwischenstand erwischen |
| **behoben** (AP02) – nie im Paket, getrennte Schlüsselsicherung | Schlüssel separat | ○ | `zugang.key` liegt neben den verschlüsselten Daten |
| AP02-21 | Wiederherstellung regelmäßig testen | ○ | nie getestet |

### AP03 – Design, Navigation, Dashboards

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP03-1 | Oberflächen modernisieren ohne Funktionsverlust | ◐ | im November 2026 begonnen |
| AP03-2 | Calder, Ergänzungsschrift | ○ | heute Montserrat und Barlow Condensed; Calder-Dateien und Rechte liegen nicht vor (Z7) |
| AP03-3 | CI-Farben | ○ | heute Orange/Gelb/Rot/Blaugrau nach Logo, nicht die vier CI-Farben |
| AP03-7 | Seitliche Navigation, Unternehmensauswahl, Standortfilter | ○ | heute Navigation oben, keine Unternehmensauswahl |
| AP03-8 | Admin-Dashboard mit allen offenen Vorgängen | ◐ | Übersichtsseite mit Punkten an Menüpunkten; nicht alle sieben Vorgangsarten |
| AP03-9 | Standort-Dashboard | ◐ | Cockpit vorhanden; heutige Kundenabholungen und Bestellsuche fehlen |
| AP03-10 | Tagesaufgaben per PIN erledigen | ◐ | Erledigung mit Mitarbeiterauswahl, ohne PIN |
| AP03-11 | Monatliche Aufgabenstatistik je Mitarbeiter | ◐ | `/admin/task-report` vorhanden, Umfang zu prüfen |

### AP04 – Artikel- und Lieferantenstammdaten

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP04-1 | Zentrale Stammdaten je Unternehmen | ◐ | zentral ja, je Unternehmen nein |
| AP04-2 | Ein Artikel für Bestellung, Rezeptur, Inventur | ● | `rezept_zutaten.product_id` und Inventur greifen auf `products` zu |
| AP04-3 | Alle Felder einschließlich Preishistorie | ◐ | Artikelnummer, Einkaufspreis, Inhalt, Preisstand vorhanden; **Preishistorie fehlt** (nur der jeweils letzte Stand) |
| AP04-4 | Mehrere Lieferanten je Artikel | ● | `produkt_haendler` je Händler mit eigener Nummer, Preis und Gebinde |
| AP04-5 | Interne Produktionsstellen und sonstige Quellen | ◐ | Freitextfeld `source`, keine gepflegte Liste |
| AP04-6 | Lieferantenkontakte | ◐ | in der Buchhaltung vorhanden, im Sortiment nicht – Abschnitt 5 |
| AP04-7 | Einheiten umrechnen | ● | `EINHEITEN` mit kg, l und Stück als Basen |
| AP04-8 | kg und l nicht gleichsetzen | ● | getrennte Basen, kein Querweg – wie gefordert |
| AP04-8 | Umrechnung über Dichte | ○ | Dichtefeld fehlt; eine Zutat in Litern bei einem Artikel in kg ist nicht rechenbar |
| AP04-9 | Historische Bezüge erhalten | ◐ | Produkte mit `deleted_at` und Löschmarkierung; Preisbezüge historisch nicht nachvollziehbar |
| AP04-10 | Verwendete Artikel nicht löschen | ◐ | Löschmarkierung statt hartem Löschen bei Produkten und Kategorien |

### AP05 – Interne Warenbestellungen

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP05-1 | Standortshop | ● | vorhanden |
| AP05-1 | Absenden per persönlicher PIN | ○ | Name wird eingetragen, keine PIN |
| AP05-2 | Sofort im Admin sichtbar | ● | vorhanden |
| AP05-4 | Tagesmarkierung bereits bestellter Artikel | ○ | fehlt |
| AP05-5 | Doppelschutz | ◐ | Warenkorb-Zwischenspeicher vorhanden, keine ausdrückliche Doppelprüfung |
| AP05-8 | Aggregation nach mehreren Merkmalen | ◐ | nach Standort und Händler vorhanden; Einkäufer und Produktionsstelle fehlen |
| AP05-9 | Gleiche Artikel mit kompatiblen Einheiten addieren | ◐ | Einkaufsliste summiert; Einheitenprüfung beim Addieren zu prüfen |
| AP05-10 | A4-Druckliste je Standort mit Abhakfeldern | ◐ | Bestell- und Sammel-PDF vorhanden; Abhakfelder fehlen |
| AP05-11 | Lieferantenliste mit Preisen und Summen | ◐ | Einkaufsliste nach Händler vorhanden; voraussichtliche Gesamtpreise und Lieferantensummen zu prüfen |
| AP05-13 | Preise nur im Admin | ● | Bestellbereich ist ausdrücklich ohne Preise gebaut |

### AP06 – Öffentlicher Onlineshop

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP06-1 | Shop modernisieren und verbinden | ◐ | Verbindung besteht (Bestellungen laufen ein); Shop selbst nicht geprüft |
| AP06-2 | Keine doppelte Produktverwaltung | ○ | Produkte werden heute in WordPress gepflegt |
| AP06-3 | Produktmerkmale zentral | ○ | das System kennt nur die Posten einer eingegangenen Bestellung |
| AP06-4 | Einkaufserlebnis | ? | WordPress nicht prüfbar (Z3) |
| AP06-7 | Serverseitige Validierung | ◐ | Signatur und Datenprüfung beim Eingang; Preis- und Rabattvalidierung findet in WordPress statt |
| AP06-8 | Abholtermine nach AP08-Regeln | ○ | Abholdatum wird übernommen, nicht geprüft |
| AP06-10 | Mietgeräteverfügbarkeit, keine Doppelreservierung | ? | Reservierungslogik liegt in WordPress |
| AP06-12 | Idempotente Schnittstelle | ● | gleiche `fremd_id` aktualisiert statt doppelt anzulegen; Löschmerkzettel vorhanden |
| AP06-13 | Spam- und Bot-Schutz | ? | betrifft WordPress |

### AP07 – Kundenaufträge, Abholung, Änderungswünsche, E-Mail

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP07-1 | Auftragsverwaltung | ● | Liste, Kalender, Detailansicht, Unterlagen, Produktionsauftrag |
| AP07-2 | Alle Auftragsfelder | ◐ | Kunde, Posten, Summe, Abholtermin, Notiz, Unterlagen vorhanden; getrennte Status für Zahlung/Bearbeitung/Produktion, Änderungshistorie und Mailspur fehlen |
| AP07-2 | Kundenstamm | ○ | Kundendaten hängen an der Bestellung, es gibt keine Kundenverwaltung |
| AP07-3 | Standort sieht heutige Abholungen und kann suchen | ○ | Kundenbestellungen sind heute nur im Adminbereich |
| AP07-4 | Abholung per PIN markieren | ○ | nur die Stände offen und erledigt |
| AP07-5 | Rechnungsanforderung als offene Aufgabe | ○ | fehlt |
| AP07-7 bis 10 | Änderungswunsch-Verfahren | ○ | fehlt vollständig |
| AP07-12 | STRATO-Mailkonten per IMAP/SMTP | ◐ | SMTP für Versand und IMAP für Belegabholung vorhanden – aber **nicht** auftragsbezogen |
| AP07-13 bis 17 | Bestellbezogene Mailspur | ○ | fehlt |
| AP07-18 | Antwortvorlagen | ○ | fehlt |

### AP08 – Produktionsplanung und Kalender

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP08-1 | Automatische Produktion aus Kundenaufträgen | ○ | Produktionsauftrag wird heute **auf Knopfdruck** erzeugt, nicht automatisch geplant |
| AP08-3/4 | Vorläufe und Produktionstage | ○ | fehlt |
| AP08-5 | Rückwärtsrechnung auf aktive Tage | ○ | fehlt |
| AP08-6 | Konfiguration von Vorläufen, Tagen, Feiertagen | ○ | fehlt |
| AP08-10 | Eistorte: Herstellung und Dekoration getrennt | ○ | fehlt |
| AP08-11 | Sorten und Mengen in den Aufgaben, Miete im Kalender | ◐ | Posten stehen am Vorgang; Mietabholung und Rückgabe nicht als Termine |
| AP08-12 | Aufgabenstände, Verknüpfung, keine Duplikate | ◐ | `cockpit_item_states` und Produktionsaufgaben je Standort vorhanden, aber nicht aus Aufträgen erzeugt |
| AP08-16 | Kalender Tag/Woche/Monat mit Filtern | ◐ | Monatsansicht nach Abholdatum, nach Quelle gefärbt; Tages- und Wochenansicht und Filter fehlen |
| AP08-17 | Urlaub und Abwesenheiten im Kalender | ○ | fehlt |
| AP08-19 | `Europe/Berlin` | ● | vorhanden |

### AP09 – Rezepturen, Kalkulation, Einkaufspreise, Inventur

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP09-1 | Bestehende Module erweitern | ● | Kalkulation, Rezepte und Inventur sind vorhanden |
| AP09-2 | Rezepturbestandteile am Artikelstamm | ● | über `rezept_zutaten.product_id` |
| AP09-3 | Vollständige Kostenrechnung je Bestandteil | ● | Kosten je Einheit, Gesamtkosten, Faktor, empfohlener Preis |
| AP09-4 | Netto und Brutto unterscheiden | ◐ | Mehrwertsteuersatz am Rezept vorhanden; durchgehende Trennung zu prüfen |
| AP09-5 | EK-Änderung aktualisiert Kalkulationen | ● | Kalkulation rechnet mit dem aktuellen Preis |
| AP09-6 | Warnung bei Faktor und fehlenden Preisen | ● | Sorten ohne Preis werden als „nicht rechenbar" ausgewiesen, nicht als null |
| AP09-7 | Verkaufspreisänderung nur mit Freigabe | ● | Verkaufspreis wird nicht automatisch geändert |
| AP09-8 | EK-Pflege mit Datum, Benutzer, Herkunft | ◐ | Preisstand (Datum) vorhanden; Benutzer und Herkunft fehlen, keine Historie |
| AP09-9 | PDF-Rechnungen hochladen oder aus Mail importieren | ◐ | in der Buchhaltung vorhanden; **nicht** mit der Preispflege verbunden |
| AP09-10 | Erkennung von Lieferant, Nummer, Positionen | ◐ | Lieferant, Rechnungsnummer, Datum und Betrag werden erkannt; Artikelpositionen über `positionen`, Qualität nicht prüfbar ohne echte Belege |
| AP09-12 | Freigabeverfahren mit Vorher/Nachher | ○ | fehlt |
| AP09-16 | Tablet-Inventur mit Suche, Fortschritt, Export | ● | vorhanden, CSV und Druck/PDF |
| AP09-16 | Filter „noch nicht gezählt" | ◐ | zu prüfen |
| AP09-17 | Preis-Snapshot beim Abschluss | ◐ | offene Inventur rechnet mit aktuellem EK, Einkaufspreis je Gebinde im Dokument eintragbar; dauerhafter Snapshot beim Abschluss zu prüfen |

### AP10 – Buchhaltung und Steuerberaterexport

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP10-1 | Assistent erweitern | ● | umfangreich vorhanden |
| AP10-2 | Kontoauszüge importieren | ● | CSV-Import mit Vorlage |
| AP10-3 | Doppelte Importe verhindern | ◐ | `importe` protokolliert Vorgänge; Wirksamkeit nicht ohne echte Dateien prüfbar |
| AP10-4 | Belege aus Mailkonten | ● | alle Ordner, ZIP-Anhänge, Abhol-Protokoll, Portalabholung |
| AP10-5 bis 7 | Zuordnung mit sicher/unsicher | ● | Erkennung über Nummer, Partner, Betrag, Zweck, Datum; Lernen aus Bestätigungen; Sammelbearbeitung |
| AP10-6 | Skonto, Gutschriften, Teilzahlungen | ? | nicht ohne echte Belege prüfbar |
| AP10-8 | Fehlende Belege, manuell zuordnen, Notizen | ● | vorhanden, inklusive Anforderung per Mail |
| AP10-9 | Gemeinsame Dokumentenablage mit AP09 | ○ | heute nur in der Buchhaltung |
| AP10-10 | Mandantenspezifische Postfächer | ○ | fehlt |
| AP10-11 | Monats-ZIP | ● | `/admin/buchhaltung/export.zip` mit Monatsabschluss |
| AP10-12 | Aufbewahrung und Schutz | ◐ | Dateien liegen unverschlüsselt im Datenverzeichnis |

### AP11 – Personal, Zeit, Urlaub, Lohnvorbereitung

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP11-1 | Erweitern | ● | Zeiterfassung und Mitarbeiterliste vorhanden |
| AP11-2 | Mitarbeiterstammdaten | ◐ | Name, Stundenlohn, Soll-Stunden, Status – **in `settings.json`, nicht in der Datenbank**; Beschäftigungsart, Eintritt, Urlaubsanspruch, Festgehalt fehlen |
| AP11-3 | Vergütungshistorie mit Gültigkeitsdatum | ○ | fehlt |
| AP11-5 | PIN je Mitarbeiter | ○ | Auswahl aus einer Liste, keine PIN |
| AP11-6 | Beginn, Ende, Pausen, Bemerkung | ◐ | Beginn, Ende und Bemerkung vorhanden; getrennte Pausenzeiten zu prüfen |
| AP11-7 | Unvollständige Buchungen markieren | ◐ | Endzeitfenster vorhanden; Markierung fehlenden Endes zu prüfen |
| AP11-9 bis 12 | Freigabeverfahren mit Einzel- und Sammelbestätigung | ○ | Admin kann Zeiten anlegen, ändern, löschen – es gibt kein Freigabeverfahren |
| AP11-13 | Änderungsprotokoll mit Originalwerten | ○ | fehlt |
| AP11-14 bis 18 | Arbeitszeitkonto | ○ | Überstunden werden berechnet, aber kein Konto mit Saldo und Übertrag |
| AP11-19 bis 21 | Urlaub, Krankheit, Abwesenheiten | ○ | fehlt vollständig |
| AP11-22 | Monatliche Lohnvorbereitung | ◐ | Monatsexport als Excel mit Stunden, Überstunden und Gehalt; nicht aus bestätigten Daten, ohne Abwesenheiten |
| AP11-24 | Gehälter nur für berechtigte Admins | ◐ | nur im Adminbereich – aber im Klartext in `settings.json` |

### AP12 – Suche, Benachrichtigungen, Push

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP12-1 bis 3 | Globale Suche im Header über alle Bereiche | ○ | es gibt eine gute Produktsuche und Suchfelder in einzelnen Listen, aber keine bereichsübergreifende Suche |
| AP12-4 | Mandant und Rechte bei Treffern | ○ | fehlt mit der Suche |
| AP12-5 bis 7 | Benachrichtigungszentrale mit Trennung gelesen/bearbeitet | ◐ | Punkte an Menüpunkten für offene Vorgänge; keine Zentrale, keine Trennung |
| AP12-8 | Push je Admin und Ereignistyp konfigurierbar | ◐ | Push vorhanden für vier Ereignisarten – aber für alle angemeldeten Geräte gleich, nicht je Person einstellbar |
| AP12-10 | Klick führt zum Vorgang | ● | vorhanden |
| AP12-11 | Keine sensiblen Details im Push-Text | ◐ | Texte enthalten Standort, Name und Vorgang – im Einzelnen zu bewerten |

### AP13 – Gesamttests, Performance, Produktivbetrieb

| Nr. | Anforderung | Stand | Anmerkung |
|---|---|:--:|---|
| AP13-2 | End-to-End- und Regressionstests | ○ | es gibt keinen einzigen automatischen Test im Repository |
| AP13-5 | Performancemessungen | ○ | erstmals in AP01 gemessen, siehe Testprotokoll |
| AP13-7/8 | Migrationsabgleich, Rückrollplan | ◐ | `update.sh` kann den Programmstand zurücknehmen; für Daten gibt es keinen Plan – jetzt in `ARCHITEKTUR.md` Abschnitt 18 entworfen |
| AP13-10 | Bedienungsanleitungen | ○ | fehlen |

### Zusammenfassung der Matrix

| Stand | Anzahl bewerteter Zeilen |
|---|---|
| ● vorhanden | 29 |
| ◐ teilweise vorhanden | 50 |
| ○ fehlt | 47 |
| ? nicht prüfbar | 4 |
| **Summe** | **130** |

> **Korrektur vom 08.12.2026, nachmittags:** Hier standen zuvor 29 / 48 / 55 / 6,
> zusammen 138. Die Zahlen waren von Hand geschätzt und falsch. Nachgezählt sind
> es 130 bewertete Zeilen in der Verteilung oben.

### Warum 257 Anforderungen, aber nur 130 bewertete Zeilen

Die beiden Zahlen messen Verschiedenes, und das ist kein Widerspruch:

| | Anzahl | Was gezählt wird |
|---|---:|---|
| Anforderungen im Pflichtenheft | 257 | jede einzeln nummerierte Anforderung: G 7, E 12, B 4, AP01–AP13 206, N 14, A 14 |
| Bewertete Zeilen in dieser Matrix | 130 | jede Zeile, die einen Stand (●◐○?) vergibt |

Die Differenz von 127 entsteht aus vier Gründen:

1. **Zusammengefasste Zeilen.** Wo mehrere Anforderungen denselben Stand haben,
   steht eine Zeile für mehrere Nummern – etwa „AP02-1 bis 5" für fünf
   Anforderungen oder „AP07-7 bis 10" für vier. Das betrifft den größten Teil
   der Differenz.
2. **AP01 selbst wird nicht bewertet.** Die 13 Anforderungen AP01-1 bis AP01-13
   beschreiben diese Bestandsaufnahme. Ihr Erfüllungsstand steht in den
   Abnahmekriterien des Fahrplans, nicht als Stand in der Matrix.
3. **N1 bis N14 haben keinen Stand.** Sie sagen, was *nicht* gebaut wird. Dort
   wäre „vorhanden" oder „fehlt" sinnlos.
4. **A1 bis A14 sind Bestandsschutz, nicht Soll.** Sie halten fest, was erhalten
   bleiben muss. Ihr Stand ist überall „vorhanden", sonst wären sie nicht
   aufgeführt; sie stehen deshalb in der Matrix nicht noch einmal einzeln.

Wer prüfen will, ob eine bestimmte Anforderung bewertet ist, sucht ihre Nummer
in Abschnitt 2 – entweder einzeln oder in einer Sammelzeile.

Das System deckt die **Mitte** des Masterauftrags schon gut ab: Bestellwesen,
Kalkulation, Inventur und Buchhaltung sind weit. Es fehlt vor allem das
**Fundament** (Unternehmen, persönliche Konten, Rechte, Sicherung) und die
**Verbindung nach vorn** (Shop, Aufträge, Produktionsplanung, Personal).

---

## 3. Vorhandene Geschäftslogik im Überblick

| Bereich | Reifegrad | Kernpunkte |
|---|---|---|
| Interne Bestellungen | hoch | Warenkorb, PDF, Tagesmail um 6 Uhr, Einkaufsliste nach Händler, Sammel-PDF |
| Sortiment | hoch | Produkte, Kategorien mit Löschmarkierung, Mehrfachbearbeitung, CSV-Import, Preislisten-Import, Sichtbarkeit und Vollsortiment je Standort |
| Inventur | hoch | Zählen am Handy je Standort, Inventurdokument mit Warenwert, Abschluss, CSV und Druck |
| Kalkulation und Rezepte | mittel-hoch | Zutaten am Artikel, Kosten je Einheit, Zielmarge, Rezeptblatt, Warnung bei fehlenden Preisen |
| Buchhaltung | hoch | Kontoauszüge, Belegabholung aus Mail und Portal, lernende Zuordnung, Sammelbearbeitung, Monatsabschluss, ZIP-Export |
| Kundenbestellungen | mittel | Webshop, Reservierungen, Eistonnen; Liste, Abholkalender, Detailansicht, Produktionsauftrag auf Knopfdruck |
| Cockpit und Aufgaben | mittel | Tagesaufgaben, Musteraufgaben, Produktionsaufgaben, Nachrichten an die Zentrale |
| Zeiterfassung | mittel | Erfassung in deutscher Zeit, Monatsexport als Excel, keine Doppelzählung |
| Benutzer und Rechte | niedrig | eine Admin-PIN, Standortpasswörter im Klartext, fünf Standortrollen |
| Mandantenfähigkeit | fehlt | – |

---

## 4. Benutzer- und Standortverwaltung (AP01-3)

Standorte liegen in `settings.json`, nicht in der Datenbank. Je Standort:
Kennung, Name, Passwort **im Klartext**, Rolle, Zeiterfassung ein/aus,
Mindestbestand, Cockpit-Aufgaben, Cockpit-Bestellungen, Infos,
Produktionsaufgaben, Vollsortiment.

Daraus folgen drei Dinge für AP02:

1. Standorte müssen in die Datenbank, damit sie einem Unternehmen gehören können
2. Passwörter müssen gehasht werden
3. Die Cockpit-Inhalte hängen heute am Standort statt an Aufgaben-Tabellen –
   beim Umbau auf Teamaufgaben mit PIN-Erledigung ist das mitzunehmen, ohne
   bestehende Aufgaben zu verlieren

**Mitarbeiter** liegen ebenfalls in `settings.json`, mit Stundenlohn und
Soll-Stunden. Das ist für AP11 der erste Umbauschritt.

---

## 5. Doppelte Stammdaten (AP01-5)

Vier Stellen mit Doppelpflege. Alle lassen sich **ohne Verlust historischer
Daten** zusammenführen, weil in jedem Fall ein Bestand der führende ist und der
andere nur ergänzt.

| Nr. | Doppelung | Heute | Vorschlag |
|---|---|---|---|
| **D1** | **Lieferanten** | `produkt_haendler.haendler` als Freitext im Sortiment **und** Tabelle `lieferanten` in der Buchhaltungsdatenbank mit Kontaktdaten | In AP04 eine Lieferantentabelle je Unternehmen als führenden Bestand. Die Buchhaltungslieferanten werden übernommen (sie haben die Kontaktdaten), die Freitexte aus `produkt_haendler` darüber abgeglichen und per Zuordnungsliste verknüpft. Der Freitext bleibt als Spalte stehen, damit alte Zeilen lesbar bleiben. |
| **D2** | **Einkaufspreis am Artikel** | `products.einkaufspreis` **und** `produkt_haendler.einkaufspreis` | `produkt_haendler` ist der führende Bestand, weil es mehrere Lieferanten je Artikel abbilden kann. `products.einkaufspreis` wird in AP04 zum abgeleiteten Wert (bester oder Standardlieferant) und bleibt als Spalte erhalten. |
| **D3** | **Gebindeangaben** | `products.package_size` als Text („EI 13 KG"), zusätzlich `inhalt_menge`/`inhalt_einheit`, zusätzlich `produkt_haendler.inhalt_menge`/`inhalt_einheit` | Die geparsten Felder sind führend, der Text bleibt als Anzeige. Wichtig: `gebinde_aus_text()` **rät** heute aus dem Text – alle so entstandenen Werte sind in AP04 einmal zu prüfen und zu bestätigen. |
| **D4** | **Mitarbeiter und Standorte** | `settings.json` **und** Verweise über Namen in `time_entries`, `inventur_posten`, `orders` | In AP02/AP11 in Tabellen überführen, mit Kennung statt Name. Die Namensspalten bleiben als historischer Wert erhalten, damit alte Einträge weiter stimmen, auch wenn jemand umbenannt wird. |

Zwei weitere Punkte sind keine Doppelpflege, aber verwandt:

- **Zwei Datenbankdateien.** Ob sie zusammengeführt werden, wird erst in AP10
  entschieden (Migrationsschritt M8). Vorteil der Zusammenführung: eine
  konsistente Sicherung, Fremdschlüssel über alle Bereiche. Nachteil: ein
  nicht-additiver Schritt auf Buchhaltungsdaten.
- **Kategorien** gibt es als Tabelle `categories` und als Textfeld
  `products.category`. Das ist bewusst so gelöst und funktioniert; in AP04 zu
  bewerten, nicht vorher anzufassen.

---

## 6. Datenbank und Serverarchitektur (AP01-6)

| Frage | Befund | Bewertung |
|---|---|---|
| **Mehrbenutzerbetrieb** | `HTTPServer`, nicht `ThreadingHTTPServer` – Anfragen werden nacheinander abgearbeitet | **hoch.** Aus dem Code ablesbar und dokumentiertes Verhalten. Betrifft nicht die schnellen Seiten, sondern lange Vorgänge: Belegabholung (bis 40 Sekunden je Postfachverbindung), Monatsexporte, große PDFs. Solange so einer läuft, wartet jeder andere Nutzer. Die zuerst genannten Messwerte waren falsch – siehe Korrektur unten. |
| **Parallele Zugriffe auf die Datenbank** | Beide Datenbanken im Modus `delete`, kein WAL, kein `busy_timeout`, nur Verbindungs-`timeout` von 15 bzw. 30 Sekunden | **hoch.** Ein Schreibvorgang sperrt die ganze Datei. |
| **Transaktionen** | 104 `commit()`-Aufrufe, aber **kein einziger** `with`-Block und kein `rollback` | **mittel-hoch.** Bricht ein mehrstufiger Vorgang in der Mitte ab, bleibt die Hälfte stehen. Betrifft besonders Bestellung-mit-Positionen, Import und Monatsabschluss. |
| **Mandantenfähigkeit** | keine Unternehmenskennung | wird in AP02 gebaut |
| **Hintergrundprozesse** | Tagesmail-Uhr als Dauerschleife im Programm, Buchhaltungsabgleich beim Start, Push als kurze Nebenläufe; kein Cron, keine Warteschlange | **mittel.** Nach einem Neustart beginnt die Uhr von vorn. Ob eine versäumte Tagesmail nachgeholt wird, ist in AP07 zu prüfen. Beim Start der Testinstanz wurde die Tagesmail sofort versucht – das ist beobachtet, nicht nur gelesen. |
| **Migrationen** | additiv und idempotent gelöst (`add_column_if_missing` mit `PRAGMA table_info`, `CREATE TABLE IF NOT EXISTS`), richten sich beim Start selbst ein | **gut** – mit zwei Lücken: keine Versionsnummer des Datenbankstands, keine gemeinsame Transaktion |
| **Sicherungen** | nur beim Einspielen, 20 Stände, auf demselben Server, mit `cp` auf die laufende Datei, unverschlüsselt, Wiederherstellung nie geprüft | **kritisch.** Siehe `ARCHITEKTUR.md` Abschnitt 12 und 18. |


> **Korrektur vom 08.12.2026, abends (AP02).** Die hier zuerst genannten
> Messwerte – 1 ms ohne Last, 106 ms im Mittel und 1.031 ms im schlechtesten
> Fall unter 40 gleichzeitigen Anfragen – sind **nicht belastbar**. Der
> Messaufbau war falsch: die 40 Last-Anfragen und die Messung liefen in
> **einem** Python-Prozess. Python lässt in einem Prozess immer nur einen
> Faden rechnen, also hat sich der messende Faden selbst ausgebremst, nicht
> der Server.
>
> Mit getrennten Prozessen gemessen (12 parallele Lastprozesse) hält der alte
> Stand schnelle Anfragen gut aus: 1,7 ms ohne Last, 3,7 ms unter Last. Der
> neue Stand liegt bei 1,7 ms und 6,3 ms – also **kein messbarer Vorteil bei
> schnellen Anfragen**.
>
> Der Befund selbst bleibt richtig, aber mit anderer Begründung: dass
> `HTTPServer` Anfragen nacheinander abarbeitet, steht im Code und ist
> dokumentiertes Verhalten. Es trifft nicht die schnellen Seiten, sondern die
> **langen** Vorgänge: die Belegabholung wartet je Postfachverbindung bis zu 40
> Sekunden, ein Monatsexport baut ZIP-Dateien. Solange so ein Vorgang läuft,
> wartet jeder andere Nutzer – im alten Stand bis zum Ende. Nachweisen ließ
> sich das auf einer leeren Testinstanz nicht, weil dort nichts lange genug
> läuft. Die Umstellung bleibt richtig und ist umgesetzt; der gemessene
> Nutzen ist aber vorerst **nicht belegt**.

**Empfehlung:** SQLite behalten, aber in drei Schritten tragfähig machen
(`ThreadingHTTPServer`, WAL, lange Arbeiten in eine Warteschlange). Ein Wechsel
der Datenbank wird erst erwogen, wenn Messungen unter AP13 zeigen, dass es
nicht reicht. Begründung in `ARCHITEKTUR.md` Abschnitt 16.2.

---

### Die noch nicht behobenen Befunde – verbindliche Zuordnung

Nach der Nachbesserung zu AP02 sind von den zwölf Befunden **elf behoben**
(S1 bis S8, S10, S11, S12). Offen ist genau einer, dazu ein Punkt, den nur der
Betreiber auf dem Server prüfen kann. Beide ausdrücklich zugeordnet:

| Nr. | Befund | Warum nicht in AP02 | Verbindlich zuständig | Was dann geschieht |
|---|---|---|---|---|
| **S9** | Stundenlöhne liegen im Klartext in `settings.json` und damit in jeder Sicherung | Die Mitarbeiterdaten liegen heute in einer Einstellungsdatei, nicht in der Datenbank. Sie dort zu verschlüsseln wäre Flickwerk und würde die Lohnvorbereitung in AP11 zweimal umbauen | **AP11** (Personal, Zeit, Urlaub, Lohnvorbereitung), Anforderung AP11-3 | Mitarbeiterdaten wandern in die Datenbank, Löhne werden verschlüsselt gespeichert und sind nur mit dem Recht `lohn.sehen` lesbar. Danach gilt S9 als geschlossen |
| **S11-Rest** | Der **Standard-PIN** selbst ist mit dieser Nachbesserung aus dem Code entfallen. Offen bleibt die Frage, ob auf dem Server noch ein schwaches `ADMIN_PIN` gesetzt **ist** – dann wirkt es als Notfallzugang | Ich habe keinen Serverzugang und kann die gesetzten Umgebungsvariablen nicht lesen | **Betreiber**, Blocker B-9, Anleitung `docs/ZUGANGSDATEN.md` Abschnitt 2 | Der Betreiber legt über den Einrichtungsschlüssel ein eigenes Konto an und setzt, falls gewünscht, einen langen Notfallzugang. Danach ist der Punkt geschlossen |

**Keine weiteren Befunde bleiben offen.** Beobachtungen, die kein
Sicherheitsbefund sind, stehen in `docs/FORTSCHRITT.md` (B1 bis B16).


## 7. Sicherheitsbefunde (AP01-9)

Bewertung: **hoch** = sollte vor der Veröffentlichung weiterer Funktionen
behoben werden · **mittel** = im zuständigen Paket beheben · **niedrig** =
beobachten.

> **Stand nach AP02 (08.12.2026):** 10 der 12 Befunde sind im Branch
> `ap02-fundament` behoben und geprüft. Die Spalte „Stand" sagt, wie es jetzt
> ist. Nachweise in `docs/TESTPROTOKOLL.md`, T-2026-12-08-06 bis -08.

| Nr. | Befund | Bewertung | Nachweis | Stand |
|---|---|---|---|---|
| **S1** | **Standortpasswörter liegen im Klartext** in `settings.json`, werden mit `==` verglichen (nicht zeitkonstant) und im Adminformular im Feld angezeigt | hoch | Code gelesen | **behoben** (AP02) – PBKDF2, Umstellung beim Start |
| **S2** | **Ein Standort ohne gesetztes Passwort ist für jeden betretbar** – leere Eingabe genügt. Das Formular bietet das ausdrücklich an („leer = ohne PIN") | hoch | **nachgewiesen** an der Testinstanz: leere Eingabe führte zu gültiger Anmeldung | **behoben** (AP02) – Standort ohne Passwort ist gesperrt |
| **S3** | **Das Admin-Cookie ist ein fester Wert** (HMAC über das Wort `admin`), ändert sich nie, läuft nicht ab. Nach dem Abmelden bleibt es gültig; einzelne Sitzungen lassen sich nicht widerrufen. Wer den Wert einmal hat, hat ihn bis `APP_SECRET` gewechselt wird | hoch | **nachgewiesen**, Prüfung A6: Zugriff mit dem Cookie nach dem Abmelden erfolgreich | **behoben** (AP02) – Sitzung mit Ablauf und Widerruf |
| **S4** | **Admin-PIN schwach gehasht**: einfaches SHA-256 mit festem Zusatz, kein Salz je Benutzer, keine Rechenverzögerung. Eine vierstellige PIN ist aus dem Hash in Sekunden zu ermitteln | hoch | Code gelesen | **behoben** (AP02) – PBKDF2, Umstellung beim Anmelden |
| **S5** | **Keine Begrenzung der Fehlversuche** bei Admin- und Standortanmeldung | hoch | Code gelesen, keine Begrenzung gefunden | **behoben** (AP02) – zunehmende Wartezeit ab acht Versuchen |
| **S6** | **Kein CSRF-Schutz.** Es gibt kein Formular-Token; Schutz besteht nur durch `SameSite=Lax` | mittel | Code gelesen | **behoben** (AP02) |
| **S7** | **`Secure`-Kennzeichen am Cookie fehlt.** Bei einem versehentlichen HTTP-Aufruf würde das Cookie unverschlüsselt übertragen | mittel | **nachgewiesen**, Prüfung A4 | **behoben** (AP02) |
| **S8** | **Verschlüsselungsschlüssel neben den verschlüsselten Daten**: `buchhaltung/zugang.key` liegt im selben Ordner wie die Portal-Zugangsdaten. Eine Sicherung des Datenverzeichnisses enthält beides – die Verschlüsselung schützt dann nicht mehr | hoch | Code gelesen, Datei in der Testinstanz vorhanden | **behoben** (AP02) – nie im Paket, getrennte Schlüsselsicherung |
| **S9** | **Gehaltsdaten im Klartext** in `settings.json` (Stundenlohn je Mitarbeiter). Die Datei liegt unverschlüsselt im Datenverzeichnis und in jeder Sicherung | hoch | Code gelesen | **offen** – kommt mit AP11, wenn die Mitarbeiterdaten in die Datenbank wandern |
| **S10** | **`Access-Control-Allow-Origin: *`** auf allen JSON-Antworten. Ohne `Allow-Credentials` kann eine fremde Seite damit keine angemeldeten Daten lesen; die Freigabe ist aber weiter als nötig | niedrig | Code gelesen | **behoben** (AP02-Korrektur vom 08.12.2026). **Berichtigung:** In der ersten Nachbesserung wurde S10 als behoben gemeldet, obwohl `send_json` die weite Freigabe noch auf allen JSON-Antworten setzte. Erst jetzt gilt sie nur noch für `/api/production-job`. Geprüft: Anmeldeseite und übrige Antworten tragen keinen `Access-Control-Allow-Origin`-Kopf. |
| **S11** | **Vorgabe-PIN `1234`** im Code, falls `ADMIN_PIN` auf dem Server nicht gesetzt ist. Ob sie dort gesetzt ist, war nicht prüfbar | mittel | Code gelesen | **behoben** (AP02 Nachbesserung) – die eingebaute Vorgabe ist entfernt. Ohne gesetzte Variable ist der Notfallzugang gesperrt, nicht offen. Siehe unten |
| **S12** | **Kein Audit-Protokoll** außerhalb der Buchhaltung. Wer eine Arbeitszeit geändert oder eine Bestellung gelöscht hat, ist nicht nachvollziehbar | mittel | Code gelesen | **behoben** (AP02) – Tabelle `sich_protokoll` und eigene Seite |

**Gut gelöst** und ausdrücklich erwähnt, damit es beim Umbau nicht verloren
geht: Platzhalter in Datenbankabfragen, `html.escape` bei der Ausgabe,
Pfadprüfung mit `realpath`/`commonpath`, Größenbegrenzungen für Uploads,
signierte und tokengeschützte Schnittstellen, verschlüsselte Portal-Zugangsdaten,
Löschmarkierungen statt hartem Löschen.

**Keine Geheimnisse** wurden in diesem Bericht ausgegeben; keine
Produktivwerte wurden gelesen.

---

## 8. Fehlende Zugänge und offene Voraussetzungen (AP01-7, AP01-8)

Der Masterauftrag verlangt ausdrücklich, keinen Zugang anzunehmen. Folgendes
war **nicht prüfbar**:

| Nr. | Was fehlt | Blockiert | Benötigt wird |
|---|---|---|---|
| **Z1** | Zugang zum Server (`/opt/opa-peters`, `/var/lib/opa-peters`, systemd-Unit) | Prüfung der gesetzten Umgebungsvariablen (einschließlich S11), des tatsächlichen Dateibestands, der Datenbankgröße, der vorhandenen Sicherungen | SSH-Zugang oder: der Betreiber führt drei Befehle aus und schickt die Ausgabe (siehe unten) |
| **Z2** | STRATO-Tarif und Leistungsumfang | Aussage zu Speicher, Rechenleistung, Cron-Diensten, Staging-Umgebung, Backup-Leistungen des Anbieters | Angabe des Tarifs, oder ein Blick in die STRATO-Verwaltung |
| **Z3** | Zugang zu WordPress und WooCommerce auf `opapeters.de` | AP06 vollständig: Produktpflege, Varianten, Rabatte, Zahlungswege, Reservierungslogik, bestehende Plugins, Ladezeiten | Administrator-Zugang oder eine Liste der aktiven Plugins und Produkttypen |
| **Z4** | Zugang zu den STRATO-Mailkonten | AP07 (Auftragsmails), AP09/AP10 (Belegabholung) im Echtbetrieb | Zugangsdaten gehören **nicht** in den Chat. Besser: der Betreiber richtet sie auf dem Server als Umgebungsvariablen ein |
| **Z5** | Eine Kopie der Produktivdatenbank, anonymisiert | Bestandsschutzprüfungen mit echten Datenmengen, Zählvergleiche, Performancemessung an echten Tabellengrößen | anonymisierte Kopie oder Zählwerte je Tabelle |
| **Z6** | Eine Testumgebung auf dem Server | Masterauftrag E3 verlangt ausdrücklich: fehlt ein Testsystem, ist es als **Blocker** zu benennen. **Das ist hiermit getan.** | zweiter Dienst mit eigenem Datenverzeichnis auf demselben Server, oder ein Testbereich bei STRATO |
| **Z7** | Schriftdateien und Nutzungsrechte für Calder | AP03-2 | Lizenznachweis und Dateien |
| **Z8** | Entscheidung über Bot-Schutz samt Kosten | AP06-13 | Freigabe |
| **Z9** | Entscheidung über KI-Entwürfe für Mailantworten samt Kosten und Hosting | AP07-18/19 | Freigabe |
| **Z10** | Entscheidung über den externen Sicherungsort samt Kosten | AP02-17/23 | Freigabe |

**Was ohne Zugang trotzdem geht:** AP02 bis AP05 lassen sich vollständig in der
geschützten Umgebung entwickeln und testen. Blockiert sind nur AP06 (braucht
Z3) und der Echtbetrieb der Mailfunktionen in AP07/AP09/AP10 (braucht Z4).

### Drei Befehle für Z1

Diese drei Zeilen auf dem Server ausführen und die Ausgabe schicken – sie
enthalten **keine** Passwörter oder Schlüssel, nur Namen und Zahlen:

```bash
systemctl cat opa-peters | grep -oE '^Environment=[A-Z_]+' | sort
ls -la /var/lib/opa-peters/ /var/lib/opa-peters/sicherungen/ | head -40
du -sh /var/lib/opa-peters/* && python3 -c "import sys;print(sys.version)"
```

Die erste Zeile zeigt nur, **welche** Umgebungsvariablen gesetzt sind, nicht
deren Werte.

---

## 9. Widersprüche (Masterauftrag Abschnitt 0)

Markiert, nicht stillschweigend überschrieben.

| Nr. | Widerspruch | Auflösung |
|---|---|---|
| **W1** | Die erste Fassung von `CLAUDE.md` legte „SQLite bleibt" und „kein Framework-Wechsel" als Dauerregel fest. Der Masterauftrag sagt in Abschnitt D, die endgültige Zielarchitektur und mögliche Hosting-Änderungen würden **erst nach AP01** entschieden | Masterauftrag gilt. `CLAUDE.md` Abschnitt 8 ist entsprechend geändert: keine dauerhafte Festlegung, nur eine Beschreibung des heutigen Stands samt Empfehlung |
| **W2** | Die erste Fassung von `docs/PFLICHTENHEFT.md` führte „Wechsel der technischen Grundlage" als nicht beauftragt | gestrichen, siehe W1 |
| **W3** | Die erste Fassung von `CLAUDE.md` sah Commits direkt auf `main` vor; der Masterauftrag A2 verlangt **Entwicklungsbranches** | Masterauftrag gilt: Programmänderungen ab jetzt über Entwicklungsbranches. **Ausnahme Dokumentation:** reine Dokumentationsänderungen gehen weiter auf `main`, weil C3 ausdrücklich vorsieht, dass ein neuer Chat `CLAUDE.md` und `docs/` findet – auf einem Nebenzweig wäre sie dort nicht. Diese Ausnahme ist in `CLAUDE.md` Abschnitt 5 festgehalten und steht unter Vorbehalt des Betreibers |
| **W4** | Die erste Fassung von `docs/PFLICHTENHEFT.md` führte den Neuaufbau von Tagesabschluss und Kassenabschluss als „gewünscht". Er kommt in **keinem** der 13 Arbeitspakete vor; G7 verbietet unbestellte Zusatzfunktionen | Nicht beauftragt. Als N14 in die Liste der Nicht-Anforderungen verschoben. Soll er gebaut werden, braucht es eine Erweiterung des Masterauftrags |
| **W5** | `docs/ARCHITEKTUR.md` in der ersten Fassung: alle ~40 Tabellen in einer Datenbank | falsch. Zwei Datenbanken (21 + 19). Korrigiert und im Dokument ausdrücklich als Korrektur vermerkt |
| **W6** | Hosting: bisherige Notizen sprechen von einem eigenen Server mit SSH, `/opt/opa-peters`; der Masterauftrag nennt „Hosting und E-Mail: STRATO" | Kein echter Widerspruch – beides passt zu einem Server bei STRATO. Welches Produkt und welcher Tarif, ist offen (Z2) |
| **W7** | Betriebsstruktur: bisherige Notizen nennen die Standorte Schwarzenbek, Büchen und Produktion; AP02 nennt die Unternehmen OPA PETERS Eis, OPA PETERS Feine Kost und OLIVICIO | Kein Widerspruch, zwei Ebenen. Offen bleibt, **welcher heutige Standort zu welchem Unternehmen gehört** – das entscheidet der Betreiber in AP02 (AP02-5), es wird nicht geraten |
| **W8** | `pyproject.toml` nennt zwei Pakete, `requirements.txt` sieben | Für Vercel unvollständig. Betrifft nur den Testbetrieb, nicht den Produktivbetrieb. Als Beobachtung notiert, nicht jetzt geändert |
| **W9** (AP06) | Das WordPress-Plugin „Bestell- & Reservierungssystem" kennt **Tageskapazitäten** für Produkte; AP06-9 verbietet allgemeine Tageslimits | Im neuen Shop gibt es keine Tageslimits. Das Plugin bleibt unverändert; die Kapazitäten dort gelten weiter, bis die Bestellung umgeschaltet ist |
| **W10** (AP06) | Die bestehende Saisonregel in WordPress („Abholkalender Saisonkorrektur", Vitrinen-Saison, Dez/Jan-Sperre) widerspricht den neuen Produktionsregeln (Vorlauf 3/7 Tage, Mo/Di/Do/Fr) | Der neue Shop folgt allein den neuen Regeln (zentral einstellbar). Welche der alten Saisonsperren fachlich weiter gelten sollen, entscheidet der Betreiber (als Sperrtage eintragbar) |
| **W11** (AP06) | Der Gerätebestand der Vitrinen liegt im WordPress-Plugin (`opr2_device`), AP06-10 verlangt „keine Doppelreservierung" | Mit nur lesendem Zugriff nicht abgleichbar. Die Zentrale führt eigene Geräte + Handsperren. Echte Überbuchungsfreiheit gilt nur, solange ein einziger Weg offen ist |

---

## 10. Abhängigkeitsplan (AP01-10)

```
AP01 Bestandsaufnahme
  └── AP02 Unternehmen, Rechte, Sicherheit, Sicherung   ← Fundament
        ├── AP03 Design, Navigation, Dashboards
        ├── AP04 Artikel- und Lieferantenstammdaten
        │     ├── AP05 Interne Warenbestellungen
        │     ├── AP06 Onlineshop  ◄┄┄ braucht Regeln aus AP08
        │     │     └── AP07 Kundenaufträge, Abholung, E-Mail
        │     │           └── AP08 Produktionsplanung, Kalender ┄┘
        │     └── AP09 Rezepturen, Kalkulation, Inventur
        │           └── AP10 Buchhaltung, Steuerberaterexport
        └── AP11 Personal, Zeit, Urlaub, Lohnvorbereitung
              └── AP12 Suche, Benachrichtigungen, Push
                    └── AP13 Gesamttests, Performance, Veröffentlichung
```

**Die eine Abhängigkeit, die aus der Reihe fällt**: AP06 braucht die
Terminregeln aus AP08. Gelöst über eine vorgezogene Schnittstelle – eine
Funktion „welche Abholtermine sind möglich?", die in AP06 mit den festen
Standardwerten aus AP08-3/AP08-4 antwortet und in AP08 durch die
konfigurierbare Logik ersetzt wird. Der Shop wird dafür nicht erneut angefasst.
Beschreibung in `FAHRPLAN.md` und `ARCHITEKTUR.md` Abschnitt 16.5.

**Gemeinsame Grundlagen** (damit nicht dreimal dasselbe entsteht, G3):

| Grundlage | entsteht in | genutzt von |
|---|---|---|
| Dokumentenablage | AP07 | AP09, AP10 |
| Mailanbindung je Mandant | AP07 | AP09, AP10, AP12 |
| Einheiten und Umrechnung | AP04 | AP05, AP09 |
| Änderungsprotokoll | AP02 | AP07, AP09, AP11 |

**Vorschlag zur Reihenfolge innerhalb von AP02** – damit nicht alles
gleichzeitig offen ist:

1. Sicherung und **geprüfte** Wiederherstellung (beseitigt das größte Risiko,
   bevor überhaupt etwas umgebaut wird)
2. Datenbank-Versionsnummer, WAL, `ThreadingHTTPServer` (Migrationsschritte
   M0 und M1)
3. Persönliche Konten, Rollen, PIN, Zwei-Faktor-Anmeldung, Audit
4. Mandantenschicht, zunächst mit einem Unternehmen
5. Zuordnung der Bestandsdaten – nur nach Bestätigung (M6)

---

## 11. Risiken

| Nr. | Risiko | Auswirkung | Vorsorge |
|---|---|---|---|
| **R1** | **Es gibt keine geprüfte Wiederherstellung.** Ein Datenverlust wäre heute nicht sicher reparabel | Verlust von Bestellungen, Arbeitszeiten, Inventuren, Belegen | Erster Schritt in AP02. Bis dahin: vor jeder produktiven Änderung von Hand sichern und die Sicherung herunterladen |
| **R2** | **Zuordnung der Bestandsdaten zu Unternehmen** (M6) ist der einzige nicht-additive Datenschritt | falsch zugeordnete Daten, im schlimmsten Fall über Unternehmensgrenzen sichtbar | eigene Freigabe, eigene Sicherung, Zählvergleich vorher/nachher, Stichproben, Rückweg aus der Sicherung |
| **R3** | **Sequentielle Abarbeitung** bremst mit jedem neuen Modul stärker | Standort wartet, Kasse steht | früh beheben (AP02, Schritt 2), danach messen |
| **R4** | **Kein automatischer Test** im gesamten Projekt | Regressionen fallen erst im Betrieb auf | ab AP02 für jede neue Funktion Prüfungen mitschreiben, so wie in AP01 begonnen |
| **R5** | **`app.py` mit 12.721 Zeilen** | jede Änderung kann an unerwarteter Stelle wirken | nur entflechten, was ein Paket ohnehin anfasst; nie „beim Vorbeigehen" |
| **R6** | **Fehlende Zugänge** (Z1 bis Z6) | AP06 und der Echtbetrieb der Mailfunktionen sind blockiert | Reihenfolge so legen, dass AP02 bis AP05 ohne diese Zugänge laufen |
| **R7** | **Kein Testsystem auf dem Server** | Änderungen würden ungeprüft live gehen | als Blocker benannt (Z6). Bis dahin wird ausschließlich in der geschützten Umgebung getestet |
| **R8** | **Sicherheitsbefunde S1 bis S5** betreffen den laufenden Betrieb, nicht erst die Zukunft | unberechtigter Zugang | S2 und S11 sollte der Betreiber sofort prüfen: ist für jeden Standort ein Passwort gesetzt, und ist `ADMIN_PIN` auf dem Server gesetzt |

---

## 12. Empfehlung für den nächsten Schritt

Nach Freigabe von AP01 wäre AP02 das nächste Paket. Zwei Dinge sollten aber
**vor** dem Start von AP02 geklärt werden, weil sie die Reihenfolge innerhalb
von AP02 bestimmen:

1. **Z6 – eine Testumgebung.** Ohne sie lässt sich nach Masterauftrag E3 keine
   produktive Änderung verantworten. Vorschlag: ein zweiter Dienst auf demselben
   Server mit eigenem Datenverzeichnis und eigenem Port, nicht von außen
   erreichbar. Kosten: keine.
2. **W7 – welcher Standort gehört zu welchem Unternehmen.** Das entscheidet der
   Betreiber; geraten wird nicht.

Sofort und unabhängig davon empfehlenswert, weil es nichts am Programm ändert:
die beiden Punkte aus R8 prüfen (Standortpasswörter gesetzt, `ADMIN_PIN`
gesetzt) und einmal von Hand eine Sicherung über `/admin/backup` herunterladen
und an einem anderen Ort ablegen.

---

*Wird nachgeführt, sobald fehlende Zugänge geklärt oder Befunde behoben sind.
Zuletzt: 8. Dezember 2026.*

---

## 10. Nachträge zur bedingten Abnahme AP02 (08.12.2026)

| Nr. | Befund | Einordnung | Zuständig |
|---|---|---|---|
| **S13** | Das Buchhaltungsmodul legt vor dem Leeren einer Auswertung eine **unverschlüsselte** Sicherheitskopie `buchhaltung_vor_leeren_*.zip` im Sicherungsordner ab (`buchhaltung.py`, ca. Zeile 2406). Sie ist durch Dateirechte (nur Dienstbenutzer) geschützt, aber nicht verschlüsselt. | mittel; Altmodul, laut Auftrag unverändert | AP10 (Buchhaltung) – bis dahin nur durch Rechte geschützt |
| **S14** | `update.sh` legt vor jedem Einspielen Kopien der Datenbanken ab. Sie sind durch Rechte (0700/0600) geschützt, aber **nicht verschlüsselt**. | mittel | vor der ersten produktiven Veröffentlichung entscheiden: Kopien verschlüsseln oder kurz aufbewahren |
| **S15** | Der zweite Sicherungsort hat **keine Aufbewahrungsgrenze**: er wächst, bis jemand aufräumt. | niedrig | vor Einrichtung des zweiten Ortes (Betreiber) festlegen |
| **S16** | Der Webserver nahm bei vielen gleichzeitigen Verbindungen nicht alle an (Warteschlange auf fünf begrenzt; im Lasttest als zurückgesetzte Verbindungen beobachtet). | niedrig, beim Lasttest gefunden | **behoben** (Warteschlange 128) |

