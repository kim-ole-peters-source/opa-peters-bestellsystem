# Änderungsverzeichnis

**Letzte Aktualisierung:** 1. Januar 2027

Alle Änderungen am System, neueste zuerst. Ab dem 8. Dezember 2026 wird jede
Änderung beim Entstehen eingetragen; der Teil davor ist aus dem
Versionsverlauf des Repositorys zusammengestellt.

**Lesehilfe:** `Neu` = kam hinzu · `Geändert` = funktioniert jetzt anders ·
`Behoben` = Fehler beseitigt · `Entfernt` = ist weggefallen ·
`Sicherheit` = betrifft Zugang oder Daten

---

## Unveröffentlicht

### 01.01.2027 – Bereich „Neu eingegangen“ bei Aufträge (Zweig `dev/neue-auftraege-oben-2026-12-30`, enthält `dev/auftragsstatus-aus-produktion-2026-12-30`)

**Datenbank:** additive Änderung beim Programmstart, mehrfach ausführbar: zwei neue Spalten in `auf_aufgaben` (`angesehen_von`, `angesehen_am`). Dabei werden einmalig Neu-Hinweise geschlossen, die älter als 7 Tage sind und nach der alten Regel schon nicht mehr angezeigt wurden (Vermerk „Umstellung“). Aufträge selbst werden nicht verändert. **Rückrollen:** nur Programm (`opa-update zurueck`); die alten Stände beachten die Spalten nicht. **Kosten:** keine. **Nicht eingespielt.** Auswahl des Betreibers vom 30.12.2026 („Eigener Bereich ganz oben“).

- **Neu:** Neue Aufträge stehen in der Auftragsliste oben im Bereich „Neu eingegangen“, der neueste zuerst, und nicht zusätzlich beim Abholtag. Sie bleiben dort, bis sie angesehen und danach gedruckt oder abgelegt sind. Ansehen allein genügt nicht (Auslegung, auf der Karte gezeigt).
- **Neu:** Knöpfe „Drucken“ und „Ablegen“ im Bereich und im Auftrag. Als gedruckt gilt ein Auftrag, sobald sich das Druckfenster öffnet; ob danach wirklich Papier herauskommt, kann das Programm nicht wissen. Beides steht mit Name und Zeit im Verlauf.
- **Neu:** Schild „Neu“ auch im Kalender und in Suchergebnissen.
- **Geändert:** Der Hinweis auf neue Aufträge bei „Heute“ und in der Glocke endet nicht mehr nach 7 Tagen von selbst, sondern mit Drucken oder Ablegen. Erledigte, stornierte und abgeholte Aufträge gelten nicht mehr als neu.
- **Folge:** Aufträge im Bereich „Neu eingegangen“ sind in der Sammelbearbeitung erst wählbar, wenn sie gedruckt oder abgelegt sind. Auch selbst erfasste Aufträge erscheinen zuerst als neu.
- **Ort im Programm:** `auftraege.neue_auftraege()`, `neu_angesehen()`, `neue_bestellung_erledigen()`; Anzeige in `kundenbestellungen._neu_bereich()`. Keine neue Tabelle.

### 30.12.2026 – Stand am Auftrag aus Produktion und Abholung (Zweig `dev/auftragsstatus-aus-produktion-2026-12-30`, enthält `dev/abholung-ab-12-uhr-2026-12-30`)

**Datenbank:** keine Migration; der Stand wird bei jeder Anzeige abgeleitet und nicht gespeichert. Dadurch stimmt er auch für bereits fertig gemeldete und abgeholte Aufträge. **Rückrollen:** nur Programm (`opa-update zurueck`). **Kosten:** keine. **Nicht eingespielt.** Vorgabe des Betreibers vom 30.12.2026.

- **Behoben:** Aufträge blieben „Offen“, obwohl ihre Produktion fertig gemeldet war. Der Bereich *Aufträge* las den Produktionsstand bisher gar nicht.
- **Neu:** „Produktion abgeschlossen“ (gelb), sobald alle Produktionsaufgaben des Auftrags fertig sind (Torte: Herstellung und Dekoration). Wird eine Aufgabe wieder geöffnet oder kommt ein Artikel dazu, steht wieder „Offen“. Artikel ohne erkennbare Produktart verhindern den Vermerk, bis sie zugeordnet sind.
- **Neu:** „Abgeholt & Bezahlt“ (grün) nach der Bestätigung am Standort, auch bei „War schon vorher bezahlt“.
- **Neu:** „Abgeholt + Rechnungsstellung“ (rot), wenn eine Rechnung gewünscht ist, auch bei „Hat bezahlt und möchte eine Rechnung“. Nach „Rechnung ist erstellt“: „Abgeholt & Bezahlt“ oder, ohne Zahlung, „Abgeholt, Rechnung erstellt“ (grün).
- **Unverändert:** Filter „Offen“/„Erledigt“, Abhaken von Hand („Erledigt“), Seiten der Standortgeräte und der Bestellstand für die Webseite.
- **Ort im Programm:** `kundenbestellungen.stand()`, `STAND_NAMEN`, `stand_marke()`; Produktionsstand aus `produktion.produziert()`.

### 30.12.2026 – Abholort fest Schwarzenbek (Zweig `dev/abholung-ab-12-uhr-2026-12-30`)

**Datenbank:** keine Migration; gespeicherte Aufträge und Produkteinstellungen bleiben unverändert, auch solche mit anderem Abholort. **Rückrollen:** nur Programm (`opa-update zurueck`). **Kosten:** keine. **Nicht eingespielt.** Vorgabe des Betreibers vom 30.12.2026: Der Abholort ist immer Schwarzenbek und nur im internen System änderbar.

- **Geändert:** Jeder neue Kundenauftrag (Webseite, Reservierung, neuer Shop, Mail) bekommt den Abholort Schwarzenbek, auch wenn ein anderer oder keiner mitgeschickt wird. Regel an einer Stelle: `kundenbestellungen.ABHOLORT`, `auftraege.abholort_fest()`.
- **Geändert:** Ändern kann ihn nur die Verwaltung: in der Auftragsakte, in der Sammelbearbeitung und beim Erfassen von Hand (Schwarzenbek vorgewählt). Eine erneute Übergabe durch die Webseite ändert den Abholort eines vorhandenen Auftrags nicht mehr.
- **Geändert:** Der neue Shop bietet nur noch Schwarzenbek an; ein anderer Ort wird abgewiesen. In den Shop-Einstellungen steht der Ort fest da, die bisher gespeicherten Angaben bleiben erhalten.
- **Folge:** Das Standortgerät in Büchen und auf Büchen beschränkte Konten sehen nur Aufträge ihres Standorts, neue Aufträge also erst, wenn die Verwaltung sie dorthin verlegt.
- **Webseite:** nicht geändert. Vitrinen, Eistonne, Shop und Büchen nennen bereits nur Schwarzenbek und haben keine Ortsauswahl.

### 30.12.2026 – Abholung generell ab 12 Uhr (Zweig `dev/abholung-ab-12-uhr-2026-12-30`, enthält `dev/produktion-ohne-konflikt-2026-12-30`)

**Datenbank:** keine Migration; gespeichert wird weiterhin nur eine ausdrücklich vereinbarte Uhrzeit. **Rückrollen:** nur Programm (`opa-update zurueck`). **Kosten:** keine. **Nicht eingespielt.** Vorgabe des Betreibers vom 30.12.2026: „die generelle Abholzeit ist am jeweiligen Abholtag ab 12 Uhr“.

- **Geändert:** Aufträge ohne vereinbarte Uhrzeit zeigen überall „ab 12 Uhr“ (Heute, Aufträge, Auftragsakte, Druck, Push-Meldung, Kalender, Produktion, Suche, Standortgeräte) und sind innerhalb des Tages bei 12 Uhr einsortiert. Vereinbarte Zeiten bleiben unverändert sichtbar.
- **Entfernt:** Markierung „Uhrzeit fehlt“ und der Punkt „Uhrzeit nachtragen“ unter „Zu erledigen“.
- **Geändert:** „ab 12 Uhr“ gilt als Beginn: Ein solcher Auftrag wird am Abholtag nicht als verspätet gezählt.
- **Geändert:** Die Uhrzeit beim Änderungswunsch am Standort war und bleibt freiwillig; der Hinweistext sagt das jetzt. Wird die Uhrzeit in der Verwaltung geleert, gilt wieder „ab 12 Uhr“ (bisher ließ sie sich nicht entfernen).
- **Geändert, für Kundschaft sichtbar:** Abholerinnerung (ab Werk aus), Bestellseite über den Bestelllink und Bestellbestätigung im neuen Shop nennen ohne vereinbarte Uhrzeit „ab 12 Uhr“ (Erinnerung bisher „während unserer Öffnungszeiten“).

### 30.12.2026 – Produktion ohne „Konflikt“ (Zweig `dev/produktion-ohne-konflikt-2026-12-30`, enthält `dev/heute-kalenderleiste-2026-12-30`)

**Datenbank:** keine neuen Tabellen oder Spalten. Beim ersten Start werden vorhandene „Konflikt“-Einträge einmalig aufgelöst: neue Auftragsdaten übernommen, der alte Text bleibt im Verlauf der Aufgabe. **Rückrollen:** nur Programm (`opa-update zurueck`); der alte Stand zeigt einen Hinweistext dann wieder als „Konflikt“. **Kosten:** keine. **Nicht eingespielt.**

- **Entfernt (Entscheidung des Betreibers):** Schild „Konflikt“, „Als geprüft vermerken“, Filter „Mit Konflikt“, Zähler und Meldung dazu. Wer eine Änderung am Auftrag freigibt, muss sie in der Produktion nicht noch einmal prüfen.
- **Geändert:** Änderungen am Auftrag werden auch bei fertigen Aufgaben übernommen; die Aufgabe bleibt fertig. Ändern sich Produkt, Sorte, Größe, Menge, Sonderwunsch, Notiz oder Mietgerät, steht das als kurzer Text daran („Nach Fertigstellung geändert: Menge 1 → 2“). Uhrzeit, Abholtag und Abholort lösen keinen Text aus. Beim erneuten Fertigmelden verschwindet er.
- **Geändert:** Ein von Hand gewählter Tag bleibt bei geänderter Abholung bestehen (mit Hinweis auf den berechneten Tag), außer er läge nach der Abholung. Dann gilt der berechnete Tag.
- **Behoben:** Wieder geöffnete Aufgaben zeigten nach einer Auftragsänderung noch die alten Angaben und den alten Termin.
- **Behoben:** In der Liste aller Aufgaben war am Handy die Beschreibung (Menge, Sorte) rechts abgeschnitten.

### 30.12.2026 – „Heute“ mit Kalenderleiste (Zweig `dev/heute-kalenderleiste-2026-12-30`, enthält `fix/abholzeit-freigabe-2026-12-30`)

**Datenbank:** keine Migration. **Rückrollen:** nur Programm (`opa-update zurueck`). **Kosten:** keine. **Nicht eingespielt.** Vom Betreiber am 30.12.2026 aus vier Entwürfen gewählt.

- **Geändert:** Statt der großen Karte für eine einzelne Abholung zeigt *Heute* oben zehn Tage mit der Zahl der Abholungen. Antippen zeigt Abholungen und Produktion dieses Tages. Steht nichts an, steht das da, und der nächste Tag mit Abholungen folgt darunter.
- **Neu:** Eine fehlende Uhrzeit ist als „Uhrzeit fehlt“ markiert und steht unter „Zu erledigen“ mit Verweis auf den nächsten betroffenen Auftrag.
- **Neu:** Abschnitt „Heute herstellen“ mit den offenen Produktionsaufgaben des gewählten Tages (nur mit Recht auf die Produktion; Kundennamen nur mit Auftragsrecht). „Zu erledigen“ nennt bei einem einzelnen Punkt den Auftrag.
- **Unverändert:** Tagesstand, Kennzahlen und Systemhinweise stehen weiter eingeklappt darunter.

### 30.12.2026 – Freigegebene Abholzeit kommt im Auftrag an (Zweig `fix/abholzeit-freigabe-2026-12-30`, enthält `dev/produktion-wochenplan-2026-12-29`)

**Datenbank:** keine Migration. **Rückrollen:** nur Programm (`opa-update zurueck`). **Kosten:** keine. **Nicht eingespielt.**

- **Behoben:** Schrieb ein Standort die neue Uhrzeit nur in das Textfeld, änderte „Genehmigen“ nichts am Auftrag, meldete aber trotzdem Erfolg. Steht im Text genau eine Uhrzeit, ist sie jetzt im Feld „Abholzeit“ eingetragen und als „aus dem Text übernommen, bitte prüfen“ gekennzeichnet.
- **Geändert:** Würde eine Genehmigung nichts ändern, bleibt der Wunsch offen und die Seite sagt warum. Bewusst abschließen geht mit dem Haken „Ohne Änderung der Felder abschließen“.
- **Behoben:** Zeiten wie „9 Uhr“ oder „15“ wurden gespeichert, aber auf *Heute* als „Ohne Uhrzeit“ und im Kalender ohne Zeit gezeigt. Neue Eingaben werden einheitlich gespeichert (`09:00`), vorhandene richtig gelesen. Angaben ohne Uhrzeit („nachmittags“) werden abgelehnt; Zeitspannen bleiben erlaubt.
- **Geändert:** Am Standort gibt es für Datum und Uhrzeit eine Auswahl, mit dem bisherigen Wert daneben.
- **Neu:** Die Meldung nach dem Genehmigen und der erledigte Wunsch in der Akte nennen, was geändert wurde.

### 29.12.2026 – Produktion als Wochenplan (Zweig `dev/produktion-wochenplan-2026-12-29`, enthält `dev/rezepte-lieferanten-2026-12-29`)

**Datenbank:** durch den Wochenplan keine Migration (die zwei Spalten aus dem Eintrag darunter gelten weiter). **Rückrollen:** nur Programm (`opa-update zurueck`); Aufgaben bleiben unverändert. **Kosten:** keine. **Nicht eingespielt.**

- **Geändert:** *Produktion* öffnet den Wochenplan (Auswahl des Betreibers, Vorschlag 3): sieben Tage nebeneinander, am Handy untereinander, freie Tage schmal. Offene Aufgaben vergangener Tage stehen bei „heute“ mit dem Hinweis, seit wann.
- **Neu:** „Fertig“ und „Doch nicht fertig“ direkt auf der Karte; Woche vor und zurück; in der Aufgabe „Auf den nächsten Produktionstag schieben“ (nie nach der Abholung).
- **Geändert:** Neue Aufgabe, alle Aufgaben (Filter, Kennzahlen, Sammelbearbeitung), erledigte Aufgaben, Kalender, Rückgaben, Regeln und Übernahme liegen hinter einem Knopf unter dem Plan. Alte Verweise mit Filterangaben führen weiter in die Liste.
- **Geändert:** Standortgeräte zeigen denselben Wochenplan mit ihren eigenen Aufgaben. Aufgabe antippen, dann mit persönlicher PIN fertig melden.
- **Sicherheit:** Die Liste zeigte Konten ohne Auftragsrecht (Rolle Produktion) Kundennamen, entgegen AP08-21. Sie sehen jetzt in Plan und Liste nur die Auftragsnummer.
- **Sicherheit, behoben:** Die Hinweise auf *Aufträge* und *Heute* („Rechnung erstellen“, Änderungswünsche, Störungen) nannten auf Standorte beschränkten Konten auch Aufträge und Kundennamen anderer Standorte. Sie sehen jetzt nur ihre eigenen.

### 29.12.2026 – „Rezepte“ mit Kosten in einem Bereich, Lieferantenpreise nur von vorgegebenen Lieferanten (Zweig `dev/rezepte-lieferanten-2026-12-29`, enthält `dev/standort-abholung-2026-12-29`)

**Datenbank:** zwei zusätzliche Spalten an `stamm_lieferanten` (`rechnung_abruf`, `rechnung_absender`), beim Programmstart von selbst angelegt; kein Datensatz gelöscht. **Rückrollen:** nur Programm (`opa-update zurueck`), die Spalten stören den alten Stand nicht; übernommene Preise bleiben. **Kosten:** keine. **Nicht eingespielt.**

- **Geändert:** *Kalkulation* und *Rezepte* sind ein Bereich mit dem Namen *Rezepte*. Die alte Adresse `/admin/kalkulation` führt dorthin; Einkaufspreise und Preisänderungen sind Reiter.
- **Neu:** Beim Anlegen eines Rezepts werden alle Zutaten auf einer Seite eingetragen. Darunter stehen sofort die Kosten je Zutat, gesamt, je Liter und je Portion sowie der empfohlene Preis. Im gespeicherten Rezept steht dieselbe Übersicht unter den Zutaten.
- **Geändert:** *Lieferantenrechnungen* heißt *Lieferantenpreise* und dient nur noch Rezepten, neuen Artikeln und Inventur. Hat ein angelegter Artikel auf einer Rechnung einen neuen Preis, fragt die Seite „übernehmen? Ja / Nein“. Nach Ja gilt er auch in den Rezepten. Ein Verkaufspreis ändert sich dadurch nie von selbst.
- **Geändert:** Mails werden nur noch von vorgegebenen Lieferanten gelesen (Absenderadresse oder Firmenname, letzte 90 Tage). Bei allen anderen wird nur die Absenderzeile angesehen, der Inhalt bleibt ungelesen auf dem Server.
- **Neu:** Ein Lieferant kommt durch die erste von Hand hochgeladene Rechnung auf die Liste und lässt sich dort jederzeit abschalten. Beim ersten Start stehen alle Lieferanten darauf, von denen schon eine Rechnung hochgeladen oder ein Preis übernommen wurde.
- **Neu:** Aus einer Rechnungszeile entsteht in einem Schritt ein Artikel mit Preis, Warengruppe und auf Wunsch bestellbar für die Standorte.
- **Geändert:** Meldungen gibt es nur noch bei echten Preisfragen, nicht mehr bei jeder gelesenen Rechnung.
- **Behoben:** In den Handykarten liefen Zusatzangaben in den Wert hinein; „unter Ziel“ hatte keine Farbe.
- **Erhalten:** alle gespeicherten Rechnungen, Preise, Preisverläufe und Rezepte.

### 29.12.2026 – Standortgeräte: Kundenabholung, Nachrichten und Tagesaufgaben mit PIN, einfachere Suche (Zweig `dev/standort-abholung-2026-12-29`, baut auf `6c91614` auf)

**Datenbank:** keine Migration. **Rückrollen:** nur Programm (`opa-update zurueck`); gespeicherte Vermerke, Nachrichten und Aufgaben bleiben lesbar. **Kosten:** keine. **Nicht eingespielt.**

- **Entfernt:** „Bestellsuche“ und „Eigene Bestellungen“ am Standort. Es gibt nur noch „Kundenauftrag suchen“; die alte Adresse leitet dorthin. Interne Bestellungen bleiben gespeichert und in der Verwaltung sichtbar.
- **Geändert:** „Kundenauftrag suchen“ findet mit Vorname, Teil des Namens oder Datum (z. B. `24.12.`, `24. Dezember`, `heute`), auch kombiniert, dazu weiter Bestellnummer und Telefon. Gesucht wird am eigenen Standort. Treffer sind antippbare Zeilen, am Handy lesbar.
- **Geändert:** Der Text eines Änderungswunsches vom Standort steht in der Verwaltung fett und rot.
- **Geändert:** Nachrichten öffnen am Standort erst nach der persönlichen PIN, jede Person sieht nur ihre eigenen. **Neu:** Hinweisfenster nach dem Einstempeln bei ungelesenen Nachrichten.
- **Geändert:** Die Tagesübersicht hat statt „Heutige Abholung(en)“ einen Bereich „Kundenbestellungen heute“ ohne interne Bestellungen. Abholung nur mit PIN und Angabe: bezahlt, schon vorher bezahlt, Rechnung, bezahlt und Rechnung. Der Vermerk mit Zeit, Standort und Name steht im Auftrag der Verwaltung.
- **Geändert:** Tagesaufgaben lassen sich nur mit PIN abhaken und zurücknehmen; die Namensauswahl entfällt.
- **Sicherheit:** PIN, Angabe zur Zahlung, Standort und Unternehmen prüft der Server. Ohne PIN zeigt das Gerät nur, dass Nachrichten vorliegen, weder Inhalt noch Empfänger.

### 29.12.2026 – Sammelbearbeitung in allen Bereichen (Zweig `dev/sammelbearbeitung-2026-12-29`, baut auf `64888ed` auf)

**Datenbank:** keine Migration. **Rückrollen:** nur Programm (`opa-update zurueck`); was gesammelt bearbeitet oder gelöscht wurde, bleibt so. **Kosten:** keine. **Nicht eingespielt.**

- **Neu:** In 34 Listen der Verwaltung lassen sich mehrere oder alle Einträge ankreuzen und gemeinsam bearbeiten (Leiste am unteren Rand): Kundenaufträge (auch Kalender), Produktion, Rückgaben, Einkaufsliste, Artikel, Warengruppen, Lieferanten, Prüfliste, Rezepte, Preisauswirkungen, Inventuren, Onlineshop (Produkte, Sperrtage, Abholzeiten, Rabatte, Mietgeräte, Mengen, Aktionen), Tagesaufgaben, Infos, Nachrichten, Meldungen, Arbeitszeiten, Abwesenheiten, Mitarbeiter, Geräte, Sitzungen. Liste der Aktionen: `docs/UX_KONZEPT.md`.
- **Neu:** Interne Bestellungen: „Alle auf dieser Seite auswählen“ für die vorhandene Sammelleiste.
- **Neu (Einzelaktionen, die es für die Sammelbearbeitung brauchte):** Tagesaufgabe/Info ein- und ausschalten, Lieferant ein- und ausschalten, Shop-Produkt zeigen/verstecken, Nachrichten als gelesen markieren.
- **Sicherheit:** Für jeden Eintrag läuft die vorhandene Einzelaktion. Rechte, Unternehmenstrennung, Standortgrenzen und Löschregeln gelten unverändert (z. B. bestellte Artikel werden nur deaktiviert, Rezepte in Benutzung und Warengruppen mit Artikeln bleiben). Höchstens 500 Einträge auf einmal, jede Sammelbearbeitung steht im Änderungsprotokoll.
- **Behoben:** Am Handy blendete die Suche in Tabellen, die als Karten erscheinen (z. B. Rezepte), nicht passende Einträge nicht aus.
- **Bleibt einzeln:** Standorte löschen, Benutzerkonten, Datensicherungen, Geräte endgültig entfernen, Lieferantenrechnungen verwerfen.

### 29.12.2026 – „Heute zuerst“ und neuer Onlineshop zusammengeführt, Bereich „Pause“ am Standort entfernt (Zweig `dev/heute-zuerst-mit-shop-2026-12-29`)

**Datenbank:** nur neue Tabellen und Spalten aus dem Shop-Zweig, kein Datensatz gelöscht. **Rückrollen:** `opa-update zurueck`. **Kosten:** keine. **Nicht eingespielt.** Vereint den Livestand `75a9ce8` (samt entfernter Buchhaltung) mit `dev/phase3-wunschtermin-2026-12-29` (`76545a1`).

- **Entfernt:** Kachel „Pause“ und Knopf „Pause beginnen“ auf den Standortgeräten (Auftrag des Betreibers). Gespeicherte Pausen bleiben; die Verwaltung kann Pausen weiter unter *Personal* ansehen und nachtragen. Eine beim Einspielen laufende Pause lässt sich noch beenden.
- **Folge:** Pausen werden wie bisher nie pauschal abgezogen. Ohne nachgetragene Pause zählt die ganze Zeit zwischen Arbeitsbeginn und Arbeitsende als Nettozeit, auch in der Lohnvorbereitung. Bei Schichten über 6 bzw. 9 Stunden erscheint der Hinweis „Pause unter 30/45 Min.“ dann regelmäßig in den Freigaben.
- **Geändert:** Startseite „Heute“ zeigt einen Auftrag mit mehreren Abholtagen an jedem Tag mit den Artikeln dieses Tages; zum Abhaken zählt der letzte Tag.
- **Sicherheit:** Die Datei `app_secret` war im Shop-Zweig versehentlich eingecheckt. Sie ist aus dem Stand entfernt und wird künftig ignoriert; im Verlauf des alten Zweigs steht sie weiter.

### 29.12.2026 – Neuer Aufbau „Heute zuerst“ (Zweig `dev/heute-zuerst-2026-12-29`, baut auf „Buchhaltung entfernt“ auf)

**Datenbank:** keine Migration, kein Datensatz geändert. **Rückrollen:** nur Programm (`opa-update zurueck`). **Kosten:** keine. **Live seit 29.12.2026 (`75a9ce8`).** Aufbau vom Betreiber am 29.12.2026 aus vier Vorschlägen ausgewählt.

- **Geändert:** Statt der Seitenleiste mit sieben Hauptbereichen gibt es vier feste Knöpfe (*Heute, Aufträge, Produktion, Nachrichten*) und *Mehr*; am Computer links, am Handy und iPad hochkant unten. *Mehr* zeigt alle übrigen Funktionen direkt. Alle bisherigen Adressen und Menüziele bleiben (`uxtest_web` U6a/U6b).
- **Geändert:** Startseite „Heute“ (`startseite.py`): nächste Abholung groß, „Zu erledigen“, die weiteren Abholungen; Tagesstand, Kennzahlen und Systemhinweise eingeklappt, kritische Hinweise offen. Neu ist die Zeile „Abholungen von heute abhaken“ (Uhrzeit seit über 60 Minuten vorbei).
- **Geändert:** Auftrag: ein großer nächster Schritt, *Anrufen* und *Drucken*, Seltenes eingeklappt. Offene Änderungswünsche und offene Rechnung stehen immer sichtbar oben.
- **Geändert:** Farben wie auf opapeters.de (Dunkelblau, Eisblau, Honig, Beere) statt Bordeaux; auch auf den Standortgeräten, dort Aufbau unverändert.
- **Sicherheit:** Kundennamen und Aufträge auf der Startseite sehen nur noch Konten mit dem Recht „Kundenaufträge bearbeiten“. Vorher zeigte die Karte sie auch anderen Konten.
- **Behoben:** Nach dem Speichern im Auftrag erschien keine Erfolgs- oder Fehlermeldung (sie hing in der Adresse hinter dem Sprungziel). Die Auswahl „Abholort“ stand auf „wählen“, wenn der Standort als Kennung gespeichert war.
- **Entfernt:** Einklappen der Seitenleiste und Schiebemenü (nicht mehr nötig).

### 29.12.2026 – Bereich Buchhaltung entfernt (Zweig `dev/buchhaltung-entfernen-2026-12-29`)

**Datenbank:** keine Migration, kein Datensatz geändert oder gelöscht; nur der Suchindex verliert die Belegeinträge (er wird jederzeit neu aufgebaut). **Rückrollen:** nur Programm (`opa-update zurueck`), danach ist die Buchhaltung mit allen Daten wieder da. **Kosten:** keine. **Live seit 29.12.2026 (`75a9ce8`).**

- **Entfernt:** Hauptbereich *Buchhaltung* mit allen Seiten (Belegabgleich, Kontoauszüge, fehlende Belege, Lieferantenzuordnung, Postfächer und Belegquellen, Steuerberater-Export), „Beleg fotografieren“ am Standort, Belege in der Suche, Monatserinnerung, nächtlicher Abruf der Belegpostfächer und des Lieferantenportals. Dateien `buchhaltung.py`, `belegabgleich.py`, `verwaltung_ap10.py`, `werkzeuge/ap10test*.py`.
- **Folge:** Rechnungen, die nur über die Belegpostfächer oder das Lieferantenportal (z. B. Backring Nord) kamen, werden nicht mehr automatisch geholt. Der Abruf für *Lieferantenrechnungen* unter *Einstellungen → Mailkonten* läuft weiter.
- **Geändert:** *Lieferantenrechnungen* stehen jetzt unter *Artikel & Rezepturen*. Die Rolle „Buchhaltung“ heißt „Rechnungsprüfung“; bestehende Konten und Rechte bleiben gültig. Im Profilmenü stehen Rollen jetzt mit ihrem richtigen Namen (z. B. „Geschäftsführung“ statt „Geschaeftsfuehrung“).
- **Erhalten:** Ordner `buchhaltung/` samt Datenbank, Belegen und Exportpaketen; er bleibt in jeder Datensicherung.
- **Sicherheit:** Die Sperre für ein zweites Unternehmen hing auch an den ungefilterten Buchhaltungsabfragen. Sie bleibt über eine ausdrückliche Liste bekannter Lücken (`mandanten.OFFENE_LUECKEN`) bestehen.

- **Neu:** Produktübersicht 0.4.2: Bestellübersicht auf `/shop/`, vier Direktkacheln für die Startseite, Angaben automatisch auf den Produktseiten, Leiste auf Telefonen. Einzeln schaltbar unter WooCommerce > Produktübersicht, ab Werk aus. Nicht freigegeben, live nicht installiert.

### 29.12.2026 – Abholerinnerung (Zweig `dev/phase3-wunschtermin-2026-12-29`)

**Datenbank:** zwei neue Tabellen (`shop_erinnerung`, `shop_erinnerung_versand`), vorhandene bleiben unverändert. Nicht eingespielt. **Rückrollen:** Schalter aus oder vorigen Stand einspielen, die Tabellen stören nicht.

- **Neu:** *Onlineshop → Abholerinnerung*: eine Mail am Tag vor der Abholung mit Schalter, Uhrzeit, Betreff, Text und Vorschau. **Ab Werk ausgeschaltet.**
- **Neu:** Je Auftrag und Abholtag höchstens eine Mail; bei verschiedenen Abholtagen je Tag eine mit den passenden Artikeln. Verschobene, stornierte und abgeholte Bestellungen werden beachtet. Eine Terminänderung löst selbst keine Mail aus.
- **Neu:** Der Absender ist unter *Mailkonten* wählbar. Die Erinnerung an die Rückgabe von Mietgeräten ist nicht enthalten.

### 29.12.2026 – Artikelpreise brutto (Zweig `dev/phase3-wunschtermin-2026-12-29`)

**Datenbank:** keine Änderung. Nicht live. **Rückrollen:** Bestellübertragung 1.1.2.

- **Geändert:** Bestellübertragung 1.1.3 schickt die Artikelpreise mit Mehrwertsteuer an die Zentrale, passend zur Bestellsumme. Bereits übertragene Bestellungen ändern sich dadurch nicht von selbst.

### 29.12.2026 – Wunschtermin und frühester Abholtag (Zweig `dev/phase3-wunschtermin-2026-12-29`)

Nirgends installiert, keine Änderung an Zentrale oder Datenbank. **Rückrollen:** vorige Fassung der beiden Plugins.

- **Neu:** Produktübersicht 0.3.0 zeigt je Produkt den frühesten Abholtag und bietet einen freiwilligen Wunschtermin, der die Liste filtert.
- **Neu:** Warenkorb 0.1.2 liefert diese Angaben und hält Übersicht und Warenkorb auf demselben Tag.
- **Neu:** Kurzbefehl `[opa_produktinfo]` für die Produktseite: Abholtag, Personenzahlen, geprüfte Zutaten und Allergene, Transport, Aufbewahrung, Abholung.
- **Behoben:** Produktnamen mit „&“ konnten in der Schnellauswahl als „&amp;“ erscheinen.

### 29.12.2026 – Probe auf der Testkopie, Korrekturen (Zweig `dev/phase3-wunschtermin-2026-12-29`)

**Datenbank:** keine Änderung. **Nur auf der Testkopie installiert, nicht im Live-Shop.**

- **Behoben:** Bestellübertragung 1.1.2 nennt den Abholtag nicht mehr zusätzlich in der Größe des Artikels.
- **Geändert:** Zentrale: Bestellschluss 0 Uhr gilt als Tageswechsel, der letzte Bestelltag zählt bis Mitternacht.
- **Geändert:** Zentrale: Tagesmengen lassen sich ausdrücklich auf „unbegrenzt“ stellen (bisher „ohne Grenze“). Zahl und „unbegrenzt“ zugleich wird abgelehnt.
- **Behoben:** Zentrale: Die Produktionsplanung findet den eigenen Vorlauf eines Produkts über die Produktnummer. Vorher galt er nur bei genau gleichem Namen.
- **Behoben:** Zentrale: Webshop-Bestellungen übernehmen die Produktart vom verknüpften Produkt. Vorher landeten Torten ohne „Torte“ im Namen (z. B. Baklava) unter „Sonstiges“. Betrifft nur neu übertragene Bestellungen.
- **Behoben:** Shop-Abgleich 0.1.3: Ein ausgeblendetes Produkt bietet auch über einen alten Link keine Größen mehr an.
- **Geändert:** Produktübersicht 0.3.2 zeigt den Personenfilter bei Aktionen erst ab vier Produkten.
- **Behoben:** Warenkorb 0.1.4: Ein in der Übersicht geänderter Wunschtermin kam trotz Meldung nicht im Warenkorb an. Der Nachbau von WooCommerce hatte das verdeckt und verhält sich jetzt wie das Original.
- **Behoben:** Warenkorb 0.1.4 öffnet den Kalender beim gewählten oder nächsten freien Tag. Auswahlfeld und Knöpfe bleiben im Theme erkennbar, ebenso in der Produktübersicht.

### 29.12.2026 – Abholtag je Artikel (Zweig `dev/phase4-abholtage-2026-12-29`)

**Datenbank:** neue Spalte `kb_posten.abholdatum` und ein Index, additiv und wiederholbar; bestehende Aufträge bleiben unverändert. **Rückrollen:** alter Programmstand läuft mit der zusätzlichen Spalte weiter und zeigt dann nur den Abholtag des Auftrags.

- **Neu:** Ein Artikel kann an einem anderen Tag abgeholt werden als der Rest des Auftrags. Produktion, Kalender, Auftragslisten, Tagesmengen, Druck, Standortansicht und Bestelllink verwenden den Tag des Artikels.
- **Neu:** Abweichender Abholtag im Auftrag änderbar (Posten bearbeiten).
- **Neu:** Bestellübertragung 1.1.1 schickt den Abholtag je Artikel mit, Bestelllink 0.1.1 zeigt ihn.
- **Geändert:** Ein Auftrag gilt erst nach dem letzten Abholtag als überfällig.
- **Grenze:** „Abgeholt“ gilt weiter für den ganzen Auftrag. Standorte sehen deshalb den Hinweis, erst nach der letzten Abholung zu bestätigen.

### 29.12.2026 – Verkaufsaktionen auf der Webseite (Zweig `dev/phase3-aktionen-2026-12-29`)

**Datenbank:** keine Änderung. **Nirgends installiert.** Einzelheiten: `docs/KATALOG.md`, `docs/WARENKORB.md`.

- **Neu:** Produktübersicht 0.2.0 zeigt freigegebene Aktionen der Zentrale als Startseitenbanner, im Shop und auf einer eigenen Seite `/aktion/NAME/`, jeweils nur im eingestellten Zeitraum.
- **Neu:** Warenkorb 0.1.1 beachtet Bestellende und Abholzeitraum der Aktion.
- **Behoben:** Bei vielen gleichzeitigen Käufern konnte die Datenbank eine Belegung abbrechen; der Kunde las dann zu Unrecht, der letzte Platz sei vergeben. Jetzt wird bis zu sechsmal neu versucht. Zu viel verkauft wurde dabei nie.

### 29.12.2026 – Bestelllink und erneut bestellen (Zweig `dev/phase5-bestelllink-2026-12-29`)

**Datenbank:** keine Änderung. **Rückrollen:** Schalter aus. **Nirgends installiert.** Einzelheiten: `docs/BESTELLLINK.md`.

- **Neu:** WordPress-Plugin mit geschütztem Bestelllink ohne Kundenkonto und erneutem Bestellen von Torten und Pralinen.
- **Neu:** Die Zentrale nennt der Webseite auf signierte Anfrage den Stand einer Bestellung, ohne Angaben zur Person.

### 29.12.2026 – Produktnummern in der Bestellübertragung (Zweig `dev/phase4-produktnummern-2026-12-29`)

**Datenbank:** keine Änderung. **Nirgends installiert.** Version 1.0.3 bleibt die geprobte Fassung zum Einspielen; 1.1.0 braucht eine eigene Probe.

- **Neu:** Plugin „Bestellübertragung“ 1.1.0 gibt je Position Produktnummer, Variante und Stückzahl mit. Damit kann die Zentrale Tagesmengen für Bestellungen der Webseite zählen. Snippet 144 bleibt unverändert. Ist die Zuordnung nicht eindeutig, geht die Sendung unverändert raus.

### 29.12.2026 – Warenkorb mit Abholtermin (Zweig `dev/phase4-warenkorb-2026-12-29`)

**Datenbank:** keine neue Tabelle. **Rückrollen:** Schalter auf „Aus“. **Nirgends installiert.** Einzelheiten: `docs/WARENKORB.md`.

- **Neu:** WordPress-Plugin mit seitlichem Warenkorb, Abholtag, Tagesmengen, Mengenrabatt und fester Belegung beim Absenden.
- **Geändert:** Shop-Abgleich 0.1.2 nennt die nächste Rabattstufe und bemängelt bei überschrittener Tagesmenge nur die betroffenen Positionen.

### 29.12.2026 – Verkaufsregeln in WordPress rechnen (Zweig `dev/phase4-regelpruefung-2026-12-29`)

**Datenbank:** keine Änderung. **Nirgends installiert.**

- **Neu:** `regeln.php` im Plugin „Shop-Abgleich“ (0.1.1) berechnet Abholtag, Bestellschluss, Tagesmenge, nächsten freien Tag und Mengenrabatt wie die Zentrale. Noch nicht an Warenkorb oder Kasse angeschlossen.

### 29.12.2026 – Produktübersicht mit Schnellauswahl (Zweig `dev/phase3-katalog-2026-12-29`)

**Datenbank:** keine Änderung. **Rückrollen:** Plugin abschalten. **Nirgends installiert.** Einzelheiten: `docs/KATALOG.md`.

- **Neu:** WordPress-Plugin mit Kurzbefehl für alle Produkte einer Kategorie, Größen- und Mengenwahl ohne Seitenwechsel und freiwilligem Personenfilter.

### 28.12.2026 – Shopregeln in der Zentrale und Abgleich mit WordPress (Zweig `dev/phase2-zentrale-2026-12-28`)

**Datenbank:** neue Tabellen `shop_tagesregeln`, `shop_aktionen`, `shop_aktion_produkte`, `shop_regelstand`, `shop_wp_abgleich`, `shop_wp_katalog`; neue Spalten in `shop_produkte`, `shop_optionen`, `shop_rabatte`, `kb_posten` (nur ergänzend). **Rückrollen:** nur Programm. **Nichts eingespielt, Plugin nicht installiert.** Einzelheiten: `docs/SHOPREGELN.md`.

- **Neu:** Tagesmengen, Bestellschluss, Mengenrabatt über mehrere Sorten und zeitlich begrenzte Verkaufsaktionen für Eistorten und Eispralinen.
- **Neu:** Zutaten, Allergene mit Prüfdatum, Bildbeschreibung, Personenzahl und Stückzahl je Größe, Zuordnung zum Produkt der Webseite.
- **Neu:** Unterschriebener Abgleich mit WordPress, Vergleichsseite in der Verwaltung und das passende Plugin 0.1.0 (vergleicht zunächst nur).
- **Behoben:** Kontrollkästchen auf den Verwaltungsseiten des Shops waren unsichtbar.

### 28.12.2026 – Doppelte Übertragung geklärt, Stornierungen der Webseite kommen an (Zweig `dev/phase1-bestelluebertragung-2026-12-28`)

**Datenbank:** keine Änderung. **Rückrollen:** nur Programm. **Nichts eingespielt, Plugin nicht installiert, auf der Webseite nur gelesen.**

- **Behoben (Zentrale):** Eine Stornierung auf der Webseite änderte einen schon vorhandenen Auftrag nicht, er blieb „offen“. Jetzt wird er als storniert geführt (Verlauf: „Webseite“), offene Produktionsaufgaben entfallen. „Wieder aktivieren“ nimmt das zurück. Gilt auch für in der Verwaltung bearbeitete Aufträge, deren Inhalt bleibt. Abgeholte und erledigte Aufträge bleiben unverändert; Entscheidungen der Verwaltung (storniert, wiederhergestellt) haben Vorrang.
- **Behoben (Plugin):** „Stornieren“ und „Wieder aktivieren“ einer Vitrinenreservierung ändern nur das Feld `_opr2_status`; die vorhandene Übergabe bemerkte das nie. Das Plugin merkt jetzt eine normale Übergabe vor.
- **Behoben (Zentrale):** Schickt die Webseite denselben Inhalt noch einmal (stündliches Nachfassen), schreibt die Zentrale die Positionen nicht mehr neu und stößt keine Folgearbeiten an.
- **Behoben (Plugin):** Eine unveränderte Wiederholung setzt eine bereits bestätigte Sendung nicht mehr auf „offen“.
- **Behoben (Plugin):** Nachgebaute Vorgänge verwenden dieselben Funktionen wie die normale Übergabe (`op_res_daten`, `op_uebergabe_daten`) statt geratener Feldnamen. Nie gesendete, schon stornierte Reservierungen werden nicht nachgebaut.
- **Behoben (Plugin, bei der Probe auf der Testkopie gefunden):** Die normale Übergabe einer Reservierung hängt an einem WP-Cron-Eintrag. Der ging in der Probe einmal verloren (Ursache nicht sicher geklärt, vermutlich gleichzeitiges Schreiben der Zeitplanliste); der Statuswechsel wäre nie angekommen. Neue Reservierungen, Eistonnen-Anfragen und Statuswechsel stehen jetzt sofort als offene Sendung in der Ausgangstabelle und werden nach 3 Minuten vom Plugin selbst geschickt, falls die normale Übergabe ausbleibt.
- **Neu:** Prüfstand für echtes WordPress auf der Testkopie (`werkzeuge/testkopie/`).
- Plugin „Bestellübertragung“ Version 1.0.3, Paket neu gepackt.

### 28.12.2026 – Bestellabgleich: geänderte Bestellungen gehen nicht mehr verloren (Zweig `dev/phase1-bestelluebertragung-2026-12-28`)

**Datenbank:** keine Änderung. **Rückrollen:** nur Programm; das Plugin ist mit älteren Ständen der Zentrale verträglich und umgekehrt. **Kosten:** keine. **Nichts eingespielt, Plugin nicht installiert.**

- **Behoben:** Änderte sich eine schon vorhandene Bestellung auf der Webseite, während die Zentrale aus war (z. B. neuer Abholtag), hakte der Abgleich sie als „vorhanden“ ab, ohne die Änderung zu übernehmen. Jetzt wird die noch unbestätigte Änderung übernommen. In der Verwaltung bearbeitete Aufträge bleiben weiter unverändert, gelöschte bleiben gelöscht.
- **Behoben:** Kam eine neuere Fassung, während die Zentrale die ältere gerade verarbeitete, konnte die neuere fälschlich als bestätigt gelten. Jede Fassung trägt jetzt eine Prüfsumme (`stand`), abgehakt wird nur die wirklich angekommene.
- **Behoben:** Eine zwischengespeicherte ältere Sendung (Eingangspuffer) konnte eine inzwischen direkt eingegangene neuere überschreiben.
- **Behoben:** Der Abgleich konnte eine Bestellung schon in den ersten Sekunden aus WordPress nachbauen, bevor die normale Übergabe (45 Sekunden) die vollständigen Daten schickte. Nachgebaut wird jetzt erst nach 15 Minuten.
- Plugin „Bestellübertragung“ Version 1.0.1, Paket neu gepackt.
- **Bewusst nicht übernommen:** die Mailflut-Korrektur `97c35cc` (Zweig `mail-automatik`). Sie betrifft den Abruf und die Aufgabenliste für Kundenmails. Beides ist seit `21b3a8a` (18.12.2026) auf Wunsch des Betreibers abgeschaltet; ein Zusammenführen hätte abgeschaltete Seiten zurückgebracht.

### 21.12.2026 (nachmittags) – Zentrale nach dem Update blockiert: Rechnungserkennung und Mailabruf entschärft

**Datenbank:** keine Änderung. **Rückrollen:** nur Programm. **Nichts eingespielt** (wartet auf Freigabe).

- **Behoben:** Die Rechnungserkennung nach dem automatischen Mailabruf las alle neuen PDF-Anhänge in **einer** Datenbanktransaktion. Nach dem Update (erster Lauf über 30 Tage) war die Datenbank dadurch minutenlang für alle anderen gesperrt („database is locked“, 91 % Prozessorlast, Zentrale nicht erreichbar). Jetzt jede Datei in einer eigenen kurzen Transaktion, Pause dazwischen, höchstens 25 je Lauf (Rest im nächsten Lauf); der Knopf „Postfach abrufen“ ebenso einzeln.
- **Behoben:** Mailabruf lädt bereits eingelesene Mails nicht erneut herunter (Prüfung der Kennung vorab), neueste zuerst, höchstens 300 je Ordner und Lauf (`OP_MAIL_MAX_JE_LAUF`), kurze Pause je Nachricht (`OP_MAIL_PAUSE`).
- **Behoben:** Fehler im Mailabruf vom Vormittag (Grenze nicht als Angabe vorgesehen) hätte den echten Abruf abbrechen lassen.
- **Behoben:** Seite *Bestellungen abgleichen* scheitert nicht mehr an einer belegten Datenbank (nur lesen; verständliche Meldung beim Starten).

### 21.12.2026 – Bestellabgleich und Serverstabilität (Zweig `fix/bestellabgleich-serverstabilitaet-2026-12-21`)

**Datenbank:** additiv, neue Tabellen `kb_abgleich_laeufe`, `kb_abgleich_zustand` (legen sich beim Start selbst an); neuer Ordner `eingang/` im Datenordner (0700). **Rückrollen:** nur Programm (`opa-update zurueck`); ältere Stände ignorieren die Tabellen; ein nicht abgearbeiteter Eingangspuffer bleibt als Datei liegen und wird beim erneuten Einspielen übernommen. **Kosten:** keine. **Nichts eingespielt.** Details: `docs/BESTELLABGLEICH.md`, `docs/SERVERSTABILITAET_2026-12-21.md`.

- **Neu:** automatischer Bestellabgleich (nach jedem Start und alle 15 Minuten) und Knopf *Kundenbestellungen → Bestellungen abgleichen* mit Zeitraum und Bestellarten; Ergebnis neu/vorhanden/fehlgeschlagen/gelöscht und letzte erfolgreiche Synchronisierung.
- **Neu:** WordPress-Plugin `wordpress/opa-peters-bestelluebertragung` (hält jede Sendung fest, bis die Zentrale bestätigt; wiederholt ohne Zeitgrenze; unterschriebene Abgleichsschnittstelle). Muss nach Freigabe auf der Webseite installiert werden.
- **Neu:** Eingangspuffer der Bestellschnittstelle (bei belegter oder gestörter Datenbank), Grenze 8 MB statt 512 KB.
- **Behoben:** Mailabruf lud das ganze Postfach mit Anhängen in den Speicher (gemessen 619 MB → 24 MB); Gesendet-Prüfung lud den ganzen Gesendet-Ordner.
- **Behoben:** Sicherung hielt die Schreibsperre minutenlang und blockierte eingehende Bestellungen; jetzt nur für die Datenbankkopie. Platzprüfung vor jeder Sicherung.
- **Neu:** `ressourcen.py` – nur eine schwere Arbeit zugleich (auch zusammen mit `opa-update`), Serverwächter mit Warnungen, Anzeige auf *System*, `/gesundheit`.
- **Neu:** `opa-update diagnose` (nur lesen), `opa-update stabilitaet` (nur nach `JA-STABIL`), Speicherprüfung vor dem Einspielen.
- **Nicht enthalten:** die Mailflut-Korrektur `97c35cc` (Zweig `mail-automatik`) – Zusammenführen ergab Konflikte, offen.

### 17.12.2026 – Mailkonten übersichtlicher, drei Konten per Server-Befehl (Zweig `mail-automatik`)

**Datenbank:** keine Änderung. **Rückrollen:** nur Programm; die Kontendatei bleibt, ältere Stände nutzen ihr erstes Konto. **Kosten:** keine. Nichts eingespielt.

- **Neu:** `mailkonten_einrichten.sh` (auf dem Server: `sudo bash /opt/opa-peters/app/mailkonten_einrichten.sh`) richtet `bestellung@`, `info@` und `b2b@opapeters.de` (oder angegebene Adressen) ein: Passwort abfragen (nur im Terminal), Anmeldung bei STRATO für Abholen und Senden prüfen, Gesendet-Ordner automatisch erkennen, Kontendatei mit Rechten 600 für den Dienstbenutzer schreiben, `OP_MAIL_KONTEN_DATEI` für den Dienst setzen, neu starten; startet das Programm nicht, wird der alte Zustand wiederhergestellt. Ein vorhandenes Konto mit gleicher Adresse behält seinen Namen (sonst würden geholte Mails doppelt eingelesen).
- **Geändert:** Seite *Mailkonten* als knappe Liste: oben die eingerichteten Konten, darunter „Verschicken“ (Mail · Von · An) und „Abholen“ (Mails · Abholen aus); auf dem Handy untereinander. In „Von“ stehen nur die Adressen; der bisherige Server-Versand erscheint nur, solange seine Adresse kein eigenes Konto ist. Lieferantenrechnungen stehen anfangs auf „nicht abholen“.
- **Behoben:** In der Tabellenansicht verdeckte die Kopfzeile die erste Zeile (Kundenkommunikation, Kundenmails).

### 17.12.2026 – Mailkonten nach Mailarten: Von und An für jede Mail (Zweig `mail-automatik`)

**Datenbank:** keine neue Tabelle (weitere Zwecke in `mail_zuordnung`). **Rückrollen:** nur Programm; ältere Stände senden wieder alles über den Server-Versand (`mail.env`), die Empfänger stehen unverändert an ihren alten Stellen. **Kosten:** keine. Nichts eingespielt.

- **Geändert:** Die Seite *Einstellungen → Mailkonten* listet jede Mail, die das Programm verschickt, mit **Von** (Server-Versand oder ein Konto der Kontendatei) und **An**: Kundenkommunikation (an die Kundschaft des Auftrags), Tageszusammenfassung der Bestellungen, Zeiterfassung – Monats-Export, Buchhaltung – Monatserinnerung, Buchhaltung – Beleg anfordern (an die beim Anfordern eingetragene Adresse). Darunter die Postfächer, aus denen abgeholt wird (Kundenmails, Lieferantenrechnungen).
- **Geändert:** Tagesmail, Test-Mail, Zeiten-Export, Monatserinnerung und Beleg-Anforderung gehen über das gewählte Konto (`app.mail_verschicken`); ohne Auswahl wie bisher über den Server-Versand. Ist ein gewähltes Konto nicht mehr in der Datei, fällt der Versand auf den Server-Versand zurück.
- **Geändert:** Die Empfänger „Bestellungen gehen an“ und „Zeiten-Export geht an“ (*Einstellungen*) sowie „Monatserinnerung an“ (*Buchhaltung → Einstellungen*) werden jetzt auf der Seite Mailkonten bearbeitet; an den alten Stellen stehen sie nur noch zur Ansicht mit Verweis. Gespeichert wird weiter am selben Ort (keine zweite Datenhaltung); alte Formulare ohne diese Felder löschen nichts mehr.
- **Nicht vorhanden (zur Info):** Das Programm verschickt keine Bestellbestätigung an Kunden und keine Mail zu Produktionsaufträgen; die interne Funktion „Bestell-PDF per Mail“ wird nirgends aufgerufen.

### 17.12.2026 – Einstellungsseite „Mailkonten“: welches Konto wofür (Zweig `mail-automatik`)

**Datenbank:** additiv, neue Tabelle `mail_zuordnung` (Unternehmen, Zweck, Kontoname – keine Zugangsdaten), legt sich beim Start selbst an. **Rückrollen:** nur Programm (`opa-update zurueck`); ältere Stände kennen die Tabelle nicht und benutzen wie früher das erste Konto. **Kosten:** keine. Nichts eingespielt.

- **Neu:** *Einstellungen → Mailkonten* (`/admin/mailkonten`, Recht „Einstellungen des Unternehmens“). Je Unternehmen wird gewählt, welches Konto aus der Kontendatei benutzt wird für: **Kundenmails abholen**, **Antworten an Kunden senden** (Absender = Adresse dieses Kontos), **Lieferantenrechnungen abholen** – oder „nicht benutzen“. Passwörter und Serveradressen werden weder angezeigt noch gespeichert; Konten kommen weiterhin nur über die Datei auf dem Server dazu. Jede Änderung steht im Änderungsprotokoll.
- **Prüfungen:** Kundenmails und Rechnungen nicht aus demselben Postfach (jede Mail landet nur an einer Stelle); ein Postfach wird nicht von zwei Unternehmen abgerufen; nur Konten aus der Datei.
- **Geändert:** Abruf, Antworten, Versandprüfung (*Kundenaufträge*) und Rechnungsabruf (*Lieferantenrechnungen*) nutzen das gewählte Konto. **Ohne gespeicherte Auswahl bleibt alles wie bisher** (erstes Konto für alles).
- **Neu:** Der automatische Abruf holt alle zugeordneten Postfächer, also auch das Rechnungspostfach; neue Rechnungsanhänge werden dabei gleich erkannt (wie der Knopf auf der Rechnungsseite).
- Die Seite zeigt außerdem den automatischen Abruf und verweist für Benachrichtigungen/Tagesmail auf *Einstellungen* und für Belegpostfächer auf *Buchhaltung → Postfächer und Belegquellen*.

### 17.12.2026 – Kundenpostfach wird alle 15 Minuten automatisch abgerufen (Zweig `mail-automatik`)

**Datenbank:** keine Änderung, keine Migration. **Rückrollen:** nur Programm (`opa-update zurueck`); die Daten bleiben unverändert. **Kosten:** keine. Nichts eingespielt.

- **Neu:** Das Kundenpostfach (erstes Konto in der Datei aus `OP_MAIL_KONTEN_DATEI`) wird im Hintergrund alle 15 Minuten abgerufen – dasselbe wie der Knopf „Postfach jetzt abrufen“ (neue Mails übernehmen, Gesendet-Ordner einlesen, Versand-Nacharbeit). Es wird dabei **nie etwas gesendet**. Der erste Lauf eine Minute nach dem Start sieht das ganze Postfach an, danach nur die Mails der letzten drei Tage. Abstand über `OP_MAIL_ABRUF_MINUTEN` (Standard 15, mindestens 5, `0` = aus). Im Testbetrieb und ohne Zugangsdatei passiert nichts. Der Knopf bleibt.
- **Neu:** Die Seite *Kundenaufträge → E-Mails* zeigt, wann zuletzt automatisch abgerufen wurde und mit welchem Ergebnis (auch Fehler).
- **Neu:** Optional `unternehmen_id` je Konto in der Kontendatei: Mails dieses Postfachs gehören zu diesem Unternehmen (Standard: Stammunternehmen).
- **Behoben:** Der Abruf las den Gesendet-Ordner immer unter dem Namen „Sent“, obwohl `gesendet_ordner` eingestellt war; Ordnernamen mit Leerzeichen (z. B. „Gesendete Objekte“) werden jetzt richtig übergeben, ein fehlender Ordner gibt eine verständliche Meldung. IMAP-Verbindungen haben eine Zeitgrenze von 60 Sekunden.

### 17.12.2026 – Freigabe: Auftragsakte und Bestell-PIN in der Personalakte

Nur Dokumentation. Der Betreiber hat am 17.12.2026 beide Änderungen ausdrücklich freigegeben; freigegeben ist Commit `3d7ed67fe275a1f637802c8a16e1c883dd431ab2`. Die Markierung `freigabe` ließ sich von der Entwicklungsumgebung aus nicht umsetzen und zeigt weiter auf `4f27d79`; eingespielt wird deshalb mit `sudo opa-update aktualisieren 3d7ed67fe275a1f637802c8a16e1c883dd431ab2`. Eingespielt ist damit noch nichts.

### 16.12.2026 – Dokumentation: Fortschrittsseite nachgeführt (Zweig `design-manufaktur-premium`)

Nur Dokumentation, kein Programmcode, keine Datenbank. In `docs/FORTSCHRITT.md`: Kopf „Auf einen Blick“ auf AP13 und diesen Zweig gestellt, freigegebener Stand (`freigabe` → `4f27d79`) und nicht freigegebene Änderungen benannt, Hinweis, dass der Live-Stand mit `opa-update status` zu prüfen ist; AP09 als bedingt abgenommen und AP13 als in Arbeit eingetragen; Blocker B-1 durch die Entscheidung vom 14.12.2026 (kein Testserver) ersetzt; Protokoll der Arbeitsschritte um AP03 bis AP13 ergänzt.

### 16.12.2026 – Auftragsakte: Kundenaufträge, Änderungswünsche, Rechnungen und Mails in einem (Zweig `design-manufaktur-premium`)

**Datenbank:** keine Änderung, keine Migration (nur vorhandene Tabellen `kb_bestellungen`, `kb_posten`, `kb_verlauf`, `auf_aktualisierung`). **Rückrollen:** nur Programm (`opa-update zurueck`); die Daten bleiben unverändert und mit älterem Stand lesbar. Nichts eingespielt.

- **Geändert:** Es gibt eine einzige Auftragsakte unter *Kundenaufträge* (`/admin/kundenbestellung?id=…`). Sie enthält Bestellung, Produktionsauftrag, **Auftrag bearbeiten**, **E-Mail-Verlauf mit der Kundschaft** (eingegangene und gesendete Mails zeitlich als Gespräch, Antwortformular mit Vorlagen, „Postfach jetzt abrufen“), Änderungswünsche der Standorte, Rechnungsstand und Verlauf.
- **Neu:** Direkt im Auftrag ändern: Termin, Kontakt, Sonderwunsch (gleiche geprüfte Ausführung wie eine genehmigte Änderung, inkl. Umbuchung von Mietgeräten), Größe/Variante, Menge, Dekowunsch (Hinweis) der Posten, Posten hinzufügen/entfernen (mindestens einer bleibt). **Preise ändern sich nie von allein**, nur die Summe lässt sich ausdrücklich eintragen. Jede Änderung steht mit vorher/nachher im Verlauf, die Produktionsaufgaben werden über die Warteschlange abgeglichen, der Auftrag ist vor Neuimport geschützt.
- **Neu:** „Bestellung drucken“ (`/admin/kundenbestellung/druck?id=…`): komplette Bestellung mit Angaben, Posten, Dekowünschen, Summe als Druckseite (Papier oder PDF über den Druckdialog). Der Produktionsauftrag bleibt wie bisher.
- **Entfernt (Oberfläche):** Menüpunkt „Änderungswünsche und Rechnungen“. `/admin/offene-punkte` leitet auf die Kundenaufträge um; die offenen Vorgänge stehen oben in der Kundenauftragsliste. `/admin/auftrag?id=…` leitet in die Akte um, alte Links bleiben gültig. Es wurde keine Funktion und kein Datensatz gelöscht.
- **Sicherheit:** Recht „Kundenaufträge bearbeiten“, serverseitig; Standortkonten und fremde Unternehmen können weder ändern noch drucken (Datensatzrecht für die Druckseite ergänzt).
- Dateien: `auftraege.py` (`direkt_aendern`, `posten_aendern`), `verwaltung_auftraege.py` (`akte_zusatz`, `druck_html`, `offene_vorgaenge_box`, Aktionen `direkt`, `posten`, `mail_abrufen_akte`), `app.py`, `navigation.py`, `zugriffsstandorte.py`, `werkzeuge/auftragstest_web.py` (V9a–V9q).

### 16.12.2026 – Bestell-PIN in der Personalakte (Zweig `design-manufaktur-premium`)

**Datenbank:** keine Änderung, keine Migration. **Rückrollen:** nur Programm (`opa-update zurueck`); die PINs selbst bleiben unverändert in `settings.json`. Nichts eingespielt, die Markierung `freigabe` zeigt weiter auf den bisherigen Stand.

- **Neu:** Auf der Personalakte (`/admin/personal/person`) gibt es den Bereich „Bestell-PIN“: Stand, „PIN anzeigen“, „PIN setzen/ändern“, „PIN löschen“. Es ist **dieselbe PIN** wie unter Bestellungen › PIN (gleiche Funktionen in `bestellwesen.py`, keine zweite Datenhaltung); die Seite unter Bestellungen bleibt als Gesamtübersicht.
- **Sicherheit:** Bereich und Aktionen nur mit den Rechten „Personal-Stammdaten“ **und** „Mitarbeiter und Arbeitszeiten“ (wie bisher für PINs), serverseitig geprüft; Person muss zum aktuellen Unternehmen gehören. Jede Ansicht, Vergabe und Löschung steht im Änderungsprotokoll („… (Personalakte)“), nie mit der PIN selbst.
- Dateien: `verwaltung_ap11.py` (`_pin_bereich`, Aktionen `pin-setzen`, `pin-loeschen`, Rechtetabelle), `app.py` (Übergabe von `bw`, `sich`, Unternehmen), `werkzeuge/bestelltest.py` (B1m–B1r).

### 16.12.2026 – Update-Skript: ein Befehl für künftige Aktualisierungen (Zweig `design-manufaktur-premium`)

**Datenbank:** keine Änderung. **Rückrollen:** `sudo opa-update zurueck` bzw. `update.sh zurueck`. Nichts auf dem Produktivserver ausgeführt. Beschreibung: `docs/EINSPIELPLAN.md`.

- **Neu:** `sudo opa-update aktualisieren <Commit>` – holt das `update.sh` des freigegebenen Commits, prüft, sichert, probt, fragt die Freigabe ab, schaltet um, prüft und geht bei Fehlern selbst zurück. Einmalige Einrichtung: `update.sh installieren`.
- **Neu:** Prüfung der bestehenden systemd-Einrichtung (Dienstbenutzer `opa-peters-app`, Schreibrechte auf Daten/Sicherungen, Arbeitsverzeichnis, `DATA_DIR`), Fingerabdruck der Unit-Dateien vorher/nachher – das Skript ändert nie eine Unit-Datei.
- **Neu:** Datenbankprüfung der laufenden Datenbanken vor der Sicherung (`update_helfer.py dbpruefen`); Bestand an Sicherungspaketen wird vorher/nachher gemeldet, bestehende Sicherungen bleiben unangetastet.
- **Geändert:** neuer Programmordner übernimmt Eigentümer und Rechte des jetzigen (geschützt vor dem Dienstbenutzer); Proben laufen unter genau diesen Rechten. **Behoben:** Klon aus einem root-eigenen Programmordner scheiterte („dubious ownership“).
- **Sicherheit:** vorbelegte Bestätigungen (`OP_JA`, `OP_BESTAETIGT`) gelten nur mit `OP_TESTLAUF` (Testläufe); im Echtbetrieb muss der Betreiber die Freigabe selbst eintippen. Protokolldatei je Lauf unter `update/`.

### 16.12.2026 – Systemweite UX- und Bedienungsoptimierung (Zweig `design-manufaktur-premium`)

**Datenbank:** keine Änderung, keine Migration. **Rückrollen:** nur Programm-/Stildateien (`sudo bash update.sh zurueck`). Nichts eingespielt. Beschreibung und Klickzahlen: `docs/UX_KONZEPT.md`.

- **Neu – `navigation.py`:** die acht Hauptbereiche (Übersicht, Bestellungen, Produktion & Kalender, Artikel & Rezepturen, Personal, Buchhaltung, Kommunikation, Einstellungen) als einzige Quelle für Seitenleiste, untere Leiste (iPhone/iPad), Reiterleiste, „Mehr“-Liste (`/admin/mehr`) und Bereichsübersichten (`/admin/bereich?b=…`). Alle bisherigen Adressen und Rechte unverändert.
- **Geändert – Übersicht der Verwaltung:** „Jetzt zu erledigen“ (sechs Dringlich-Kacheln) zuerst, dann „Heute und demnächst“; Aufgabenlisten/Kennzahlen eingeklappt; doppelte Karten entfernt; bei gewähltem Standort ehrliche Kennzeichnung „alle Standorte“.
- **Geändert – Standort-Startseite:** große Aktionsflächen, Fortschrittsbalken der Tagesaufgaben, „Heutige Abholungen“ mit Zahlungsstatus, untere Leiste. Zeitbuchung: die gewählte Aktion (Einstempeln/Ausstempeln/Pause) steht nach der PIN bereit. PIN, Anmeldung, Protokoll unverändert.
- **Geändert – Kundenaufträge:** Filter Heute · Kommende · Offen · Erledigt · Archiv; Rückweg aus dem Auftrag behält Filter und Suche.
- **Neu – `static/bedienung.js`:** Doppelklick-Schutz, Warnung bei ungespeicherten Änderungen, Eingaben nach Fehlermeldung wiederherstellen, Zifferntastatur für Mengen/Preise/PIN, Tabellen als Karten am Handy.
- **Behoben:** Menü bot Artikel-/Lieferantenseiten auch Konten ohne Recht „Sortiment verwalten“ an; alte Handy-Regel versteckte Reiterbeschriftungen; Kontrast der unteren Leiste; Berührungsflächen ≥ 44 px auf Handy/iPad.
- Cache-Kennung `v106-ux`, `ASSET_VERSION` `2026-12-27-ux7`. Neues Werkzeug: `werkzeuge/uxtest_web.py`. **Nicht umgesetzt:** Rezept-Assistent (§9), Inventur-Schnellerfassung (§10), Kalender-Agenda am Handy (§12), Buchhaltungs-Ablaufführung (§13) – siehe `docs/UX_KONZEPT.md` Abschnitt 5.

### 16.12.2026 – Systemweite Suchoptimierung (Zweig `design-manufaktur-premium`)

**Datenbank:** keine Änderung, keine Migration. **Rückrollen:** nur Programm-/Stildateien (`sudo bash update.sh zurueck`). Nichts eingespielt.

- **Behoben:** Rezept-Zutaten und Kalkulator fanden „Mehl“ nur am Wortanfang (gewöhnliches Auswahlmenü). Jetzt Suchfeld mit Trefferliste: findet Weizenmehl, Dinkelmehl, Mandelmehl, Roggenvollkornmehl, Mehl glutenfrei …
- **Neu – `suchhilfe.py`:** eine zentrale Fassung der Suchregeln für den Server (Teilwort, Umlaute, mehrere Begriffe, Tippfehler, Relevanz); SQL-Funktion `op_passt` in jeder Datenbankverbindung (`datenbank.py`).
- **Neu – `static/suche.js`:** `opSuche.auswahl` (durchsuchbare Auswahl, automatisch ab 15 Einträgen), Relevanz (`bewerten`, `rangliste`), Hervorhebung. Stil in `static/design.css`.
- **Geändert:** Kundenbestellungen, Aufträge, interne Bestellungen suchen mit denselben Regeln (vorher einfaches `LIKE`); Globale Suche sortiert nach Relevanz und findet Artikel auch über Lieferant/Lieferantennummer; Artikelliste durchsucht Lieferanten; Rechnungszuordnung und Mindestbestand mit durchsuchbarer Auswahl. Rechte, Standort- und Unternehmensgrenzen unverändert; keine zusätzlichen vertraulichen Daten im Browser (Einkaufspreise nur auf der Kalkulationsseite).
- Cache-Kennung `v101-suche`, `ASSET_VERSION` `2026-12-26-suche`. Neue Werkzeuge: `werkzeuge/suchtest_regeln.py`, `werkzeuge/suchtest_web.py`, `werkzeuge/suche_inventur.py`. Maßgebliche Beschreibung: `docs/SUCHE.md`.

### 16.12.2026 – Designüberarbeitung „Manufaktur Premium“ (Zweig `design-manufaktur-premium`)

**Datenbank:** keine Änderung, keine Migration. **Rückrollen:** nur Programmdateien: `sudo bash update.sh zurueck` (Daten, Konten, Schlüssel bleiben unberührt). Nichts eingespielt; Einspielen nur nach gesonderter Freigabe (`docs/EINSPIELPLAN.md`).

- **Neu – Designsystem:** `static/design.css` ist jetzt das zentrale Designsystem mit den verbindlichen Farb-Tokens, Statusfarben, Schriften (Barlow Condensed als dokumentierter Ersatz für Calder, Montserrat) und allen Bausteinen (Schaltflächen, Karten, Formulare, Kontrollkästchen, Tabellen, Status, Dialoge, Reiter). Beschreibung: `docs/DESIGNSYSTEM.md`.
- **Geändert – Farben:** Alle festen Farbwerte in `static/style.css` und in den Seitenvorlagen der Verwaltung wurden durch die Tokens ersetzt (`werkzeuge/farben_umstellen.py`). PDF-Farben, Logo-Farben, öffentlicher Shop und WordPress sind unverändert.
- **Geändert – Navigation und Rahmen:** Bordeaux-Seitenleiste mit den Gruppen Tagesgeschäft / Unternehmen / Verwaltung, einheitliche Linien-Symbole (neu für Produktion, Kalender, Aufgaben, Personal, Benachrichtigungen), am Computer einklappbar; heller Kopfbereich; Standortgeräte mit großen Reitern und Kacheln; Anmeldeseiten im selben Stil. Alle Adressen, Rechte und Menüpunkte bleiben erhalten („Kalender“ und „Benachrichtigungen“ haben jetzt einen eigenen Menüpunkt).
- **Geändert – Übersicht der Geschäftsführung:** Prioritätskarten (neue Kundenaufträge, offene interne Bestellungen, Abholungen heute, Änderungswünsche, Rechnungsanfragen, offene Aufgaben, zu bestätigende Arbeitszeiten, Produktionsaufträge) – nur mit dem jeweiligen Recht sichtbar, ohne neue Auswertungen.
- **Geändert – Kontrollkästchen/Schalter:** eigene Darstellung (aktiv: Bordeaux mit weißem Häkchen, inaktiv: sichtbarer Rahmen); echte Eingabeelemente, Beschriftung klickbar, Tastatur/Touch unverändert.
- **Geändert – Kalender:** Farbzuordnung der Terminarten, heutiger Tag deutlich markiert. Vorlaufzeiten, Produktionstage und Planungsregeln unverändert.
- **Neu – Schlüsselpaar-Prüfung Push (`push_schluessel.py`, `werkzeuge/vapid_pruefen.py`):** prüft nur lesend, ob der veröffentlichte öffentliche Schlüssel zum signierenden privaten gehört; gibt nur Status und eine zwölfstellige Kennung aus; ersetzt oder erzeugt nie Schlüssel. Passt das Paar nicht, meldet die Push-Konfiguration „nicht eingerichtet“ und die Seite zeigt einen Hinweis.
- **Behoben (Prüfung):** Die Messung deckte ein beim Farbumstellen entstandenes Problem in den PDF-Farben auf (Packlisten/Lohnexport); behoben, PDF-Farben wieder wie vorher.
- Cache-Kennung `v100-design`, `ASSET_VERSION` `2026-12-25-design`. Neue Werkzeuge: `werkzeuge/design_pruefung.py`, `werkzeuge/push_schluessel_test.py`.

### 14.12.2026 – Fehlerkorrektur: Kontrollkästchen und Push-Registrierung (VapidPkHashMismatch)

**Datenbank:** eine *additive* Spalte `bn_geraete.vapid_kennung` (richtet sich beim Start selbst ein, mehrfach ausführbar, ohne Datenverlust). **Rückrollen:** Programm zurück per `update.sh zurueck`; die zusätzliche Spalte stört ältere Stände nicht.

- **Behoben – Häkchen unsichtbar:** `style.css` setzt für alle Eingabefelder `appearance: none`; Kontrollkästchen und Auswahlkreise ohne eigene Ausnahme blieben leer (u. a. Benachrichtigungen → Einstellungen). `static/design.css` stellt die normale Darstellung für alle Kästchen/Kreise wieder her (20 px, Firmenfarbe, Fokusrahmen, ausgegraut wenn gesperrt). Bestehende Sonderregeln (`.check`, `.bh-haken`, Klappschalter …) bleiben unverändert wirksam.
- **Behoben – `VapidPkHashMismatch`:** Der Browser behielt eine alte Push-Anmeldung, die mit einem früheren Server-Schlüssel erstellt wurde, und der Push-Dienst lehnte sie ab. Jetzt: Seite vergleicht den Schlüssel der vorhandenen Anmeldung mit dem aktuellen (Hinweis + Knopf „erneuern“); bei jeder Neuanmeldung wird die alte Anmeldung abgemeldet und frisch angelegt; der Server weist Anmeldungen mit fremdem Schlüssel ab und speichert je Gerät eine Kennung des Schlüssels. Geräte mit veraltetem Schlüssel werden als ungültig gekennzeichnet (nicht gelöscht, wartende Zustellungen verworfen); eine Neuanmeldung ersetzt denselben Eintrag.
- **Neu – Fehlercodes:** Push-Dienst-Antworten werden zu Status + Code (z. B. `VapidPkHashMismatch`, `BadJwtToken`) mit deutschem Hinweis ausgewertet; Browserfehler (`AbortError`, `InvalidStateError`, `NotAllowedError` …) werden mit Code angezeigt. Niemals Schlüssel, Kopfzeilen, Adressen oder Rohtexte.
- Cache-Kennung `v99-ap13`, `ASSET_VERSION` `2026-12-24-ap13`. Neues Prüfwerkzeug `werkzeuge/push_haken_web.py`.

### 14.12.2026 – AP13 Abschluss: sicheres Einspielen, Schreibschutz nach Standort, Rückroll-Schutz

**Datenbank:** keine Änderung. **Rückrollen:** Programm: `update.sh zurueck` (Daten bleiben; Konten mit Standortzuordnung bleiben bis zum nächsten Einspielen gesperrt).

- **Sicherheit (Lücke geschlossen):** Bisher filterte der Standortschutz nur *Lesen*. Eine Standortleitung konnte per Formularbefehl Aufträge, interne Bestellungen u. a. **fremder** Standorte ändern/löschen und Aufträge für fremde Standorte anlegen (nachgestellt: ohne den Schutz fielen 3 von 3 Prüfungen durch). Jetzt: `UPDATE`/`DELETE` werden um die Standortbedingung ergänzt (`datenbank.SCHREIB_FILTER`, `zugriffsstandorte.schreibend_umschreiben`), `INSERT` für einen fremden Standort wird zurückgerollt und mit „403 Kein Zugriff“ beantwortet (`do_POST` fängt `PermissionError` ab). Test `ap13_schreibrechte_web.py` (7 Prüfungen, mit Positivkontrolle und Gegenprobe ohne Schutz).
- **Rückroll-Schutz:** `werkzeuge/rueckroll_schutz.py` sperrt beim Zurückschalten Konten mit Standortzuordnung (ältere Stände kennen sie nicht und hätten ihnen alle Standorte gezeigt – im Test nachgestellt) und gibt sie beim Einspielen frei. `ap13_rueckrollen.py` jetzt 29 Prüfungen.
- **`update.sh` neu:** nur ein vollständiger, bei GitHub vorhandener, mit den ersten 8 Zeichen bestätigter Commit; Aufbau **neben** dem laufenden Stand (Umschalten durch Umbenennen, alter Stand bleibt vollständig); feste Paketversionen (`requirements.lock`, nur fertige Pakete, `pip check`) ohne root, wenn der Dienst einen eigenen Benutzer hat; verschlüsselte Datensicherung **und Wiederherstellungsprobe**; getrenntes Schlüsselpaket (eigenes Kennwort, gegengeprüft); Migrationsprobe an temporärer Kopie ohne Netz; Funktionsprüfung mit Zählstandvergleich; automatischer Rückweg. Hilfsprogramm `werkzeuge/update_helfer.py`; `app.py`: Sicherungseinrichtung als eigene Funktion `sicherung_einrichten()` (ohne Verhaltensänderung).
- **Neu:** `werkzeuge/server_pruefung.sh` (rein lesend), `docs/EINSPIELPLAN.md`, `requirements.lock`.
- **Geändert:** `docs/TESTUMGEBUNG.md`, CLAUDE.md §8b/§10 – Testserver/Subdomain entfallen (Betreiberentscheidung); nichts gelöscht.
- **Tests:** `update_test.py` 16/16, `update_skript_test.py` 20/20, `ap13_rueckrollen.py` 29/29, `ap13_schreibrechte_web.py` 7/7, alle früheren Suiten unverändert grün (siehe TESTPROTOKOLL).

### 14.12.2026 – AP11-Nachbesserungen (Arbeitszeitkonto, vorläufige Monate, Schlüsselsicherung, Klartextlöhne)

**Datenbank:** keine Änderung. **Rückrollen:** `./update.sh zurueck` (wie bei AP11).

- **Arbeitszeitkonto neu aufgeteilt** (`lohnvorbereitung._konto_live`, `konto`, `konto_festschreiben`): Soll des Monats · Soll bis gestern · bestätigt · unbestätigt · angerechnete Abwesenheit · geplante Abwesenheit · vorläufige Abweichung · bestätigter Saldo. Zukünftige Arbeitstage und unbestätigte Zeiten erzeugen keine Minusstunden mehr. Festschreiben erst nach Monatsende, bei vollständiger Freigabe und geklärten Sachverhalten; ein negativer Monat verlangt ausdrückliche Prüfung mit Begründung. Übertrag mit Herkunftsliste, bei nicht festgeschriebenem Vormonat als „vorläufig“ gekennzeichnet.
- **Lohnvorbereitung/Export:** Ein laufender Monat ist immer vorläufig (Zeile, PDF, CSV, LIES_MICH, Dateiname). Beträge getrennt: bestätigte Arbeitsvergütung · angefallene Abwesenheit · geplante Abwesenheit (nicht in der Summe). Neue Spalten für Konto-Soll, bestätigten Saldo, vorläufige Abweichung, unbestätigte Stunden.
- **Schlüsselsicherung:** `personal.key`, `zugang.key` und `app_secret` zusammen in **einem** getrennt verschlüsselten Paket (mit Wiederherstellungsliste: Namen, Fingerabdrücke, Namen der nötigen Umgebungsvariablen – keine Werte), mit erneuter Anmeldung (Passwort) im Verwaltungsbereich. Fehlender, aber nötiger Schlüssel = kritischer Wiederherstellungsfehler (Sicherungsseite, Übersicht). Prüfwiederherstellung prüft, ob Vergütungsdaten mit dem vorhandenen Schlüssel lesbar sind. `sicherung.schluessel_zurueckspielen` überschreibt nie eine abweichende vorhandene Datei. Es wird nie automatisch ein neuer Schlüssel angelegt, wenn Daten davon abhängen.
- **Klartextlöhne in alten Kopien:** neues Werkzeug `werkzeuge/klartextloehne_bereinigen.py` – Vorschau (Standard), dann Archivierung des Originals verschlüsselt, Gegenprobe, Bereinigung; nie Löschen; neueste Rückrollkopie geschützt; Wiederherstellung möglich. `verguetung_zurueck.py` legt die Datei jetzt von Anfang an mit Rechten 600 an und prüft, ob keine weitere Klartextdatei entsteht.
- **Neu:** `docs/PRUEFLISTE_STEUERBERATER_AP11.md`; `docs/AP11_BERECHNUNGSANNAHMEN.md` überarbeitet (§ 3, § 7).
- **Tests:** `ap11test.py` 161, `ap11test_web.py` 58, `sicherungstest.py` 58.

### 12.12.2026 – AP11: Mitarbeiterverwaltung, Zeiterfassung, Urlaub, Arbeitszeitkonto, Lohnvorbereitung

**Datenbank (nur additiv, beim Start, mehrfach ausführbar):** neue Tabellen `pers_stamm`, `pers_standorte`, `pers_verguetung` (verschlüsselt, nur anhängen), `pers_log` (nur anhängen, nie Beträge), `pers_abwesenheit`, `pers_urlaub_jahr`, `pers_urlaub_anpassung`, `pers_konto_buchung` (nur anhängen), `pers_konto_monat`, `pers_export_staende`, `pers_meta`, `zeit_pausen`, `zeit_ereignisse` (nur anhängen), `zeit_aenderungen` (nur anhängen); neue Spalten an `time_entries` (u. a. `unternehmen_id`, `beginn_utc`, `ende_utc`, `freigabe`, `version`) und `time_export_logs.unternehmen_id`. Bestehende Zeiten behalten Datum, Dauer, Person und gelten als „bestätigt (Übernahme Altbestand)". **Nicht-additiv ist nichts.**

**Einmalige, kontrollierte Übernahme (mit Vorschau, wiederholbar):** Stundenlöhne wandern aus `settings.json` in den verschlüsselten Vergütungsverlauf (`personal.key`) und werden **erst nach erfolgreichem Zurücklesen** aus den Einstellungen entfernt. Kennungen, PINs, Zeiten, Bestellungen und Aufgaben bleiben unverändert.

**Rückrollen:** `./update.sh zurueck` stellt den Programmstand und die Datenbank wieder her. Weil der alte Stand die Stundenlöhne aus `settings.json` liest, vorher `python3 werkzeuge/verguetung_zurueck.py <Datenordner> --ausfuehren` (schreibt die gültigen Stundenlöhne zurück; `personal.key` muss vorhanden sein). Der Vergütungsverlauf in der Datenbank bleibt dabei erhalten.

- **Neu:** Personalverwaltung `/admin/personal*` (Übersicht, Stammdaten, Übernahme, Arbeitszeitfreigaben, Zeiten, Urlaub und Abwesenheiten, Arbeitszeitkonto, Lohnvorbereitung, Personalexport, Aufgabenstatistik) in `personal.py`, `zeiterfassung.py`, `lohnvorbereitung.py`, `verwaltung_ap11.py`.
- **Neu:** Zeiterfassung am Standortgerät `/standort/zeit`: PIN, Arbeitsbeginn/-ende, mehrere Pausen, Bemerkung; Schutz vor Doppelbuchung (Marke je Formular), vor gleichzeitiger Arbeit an zwei Standorten und vor Buchungen ohne laufende Arbeit; Mitternacht und Zeitumstellung (Europa/Berlin).
- **Neu:** Auffälligkeiten (fehlendes Ende, offene Pause, Überschneidung, auffällig lang, zu kurze Pause) werden **nur gekennzeichnet, nie korrigiert**. Änderungen entstehen als unveränderbarer Verlauf (vorher/nachher, Netto alt/neu, Benutzer, Zeit, Grund); eine geänderte bestätigte Zeit wird wieder offen.
- **Neu:** Arbeitszeitkonto je Person (bei Aushilfen standardmäßig aus), Kontobuchungen mit Grund, Festschreiben von Monaten.
- **Neu:** Urlaub nach vereinbarten Arbeitstagen, Abwesenheiten (Urlaub, Krankheit ohne Diagnose, Überstundenabbau, unbezahlt), Anteilsvorschlag ohne Buchung, Anpassungen mit Begründung; Abwesenheiten im Unternehmenskalender (Details nur mit Recht, sonst „Nicht verfügbar").
- **Neu:** Monatliche Lohnvorbereitung (mehrere Sätze im Monat getrennt, Urlaub/Krankheit/Überstundenabbau/unbezahlt getrennt) und Personalexport (CSV, PDF, Prüfsummen, Stände, VORLÄUFIG-Kennzeichnung). **Keine Lohnabrechnung, keine Steuer, keine Zuschläge.**
- **Neu:** Neue Rechte `personal.stammdaten`, `personal.zeiten`, `personal.urlaub`, `personal.abwesenheit_details`, `personal.konten`, `personal.lohnvorbereitung`, `personal.export`; Sätze und Beträge nur mit `loehne.sehen`.
- **Neu:** Werkzeuge `personaldaten_pruefen.py` (sucht Klartextlöhne), `verguetung_zurueck.py` (Rollback), Tests `ap11test.py`, `ap11test_web.py`.
- **Sicherheit:** Stundenlöhne nicht mehr im Klartext in `settings.json`; Schlüssel `personal.key` (Dateirechte 600) liegt **nicht** in der Datensicherung; fehlt er, wird kein neuer erzeugt. Personalprotokoll enthält nie Beträge; Verwaltung sieht Vergütungsereignisse dort nicht.
- **Geändert:** Die alten Seiten `/admin/time`, `/admin/employees`, `/admin/task-report` und `/time` leiten auf die neuen Seiten um; ihre alten Schreibwege (Löhne im Klartext, Zeiten überschreiben/löschen) sind abgeschaltet. Die **automatische Monats-Mail** mit Zeiten und Löhnen (`_auto_time_export_lauf`) ist abgeschaltet.
- **Geändert:** Die Standortleitung hat für Zeiten nur noch `personal.zeiten`; sie sieht keine Vergütung und keine Stammdaten.
- **Geändert:** Die fünf Zeit-Abfragen der alten Zeiterfassung sind mandantenbezogen (aus der Liste der offenen Abfragen entfernt).
- **Geändert:** Menü „Personal" (eigene Gruppe), Cache-Kennung `v95-ap11`, Seitenstil für Standortgerät.
- **Behoben (im Test gefunden):** Eine alte Arbeitszeit ohne UTC-Zeit, die erst nach dem Programmstart entsteht, ließ die Personalseite abstürzen; sie wird jetzt übernommen. Kaputte Personalseiten zeigen eine Fehlermeldung statt einer leeren Antwort.
- **Behoben (im Test gefunden):** Die Übernahme prüfte auch Löhne anderer Unternehmen und brach dann ab.
- **Tests angepasst:** `bestelltest` (Umbenennung jetzt über die Personalverwaltung), `auftragstest_web`, `produktionstest_web`, `produktionstest` (neue Signatur der Abwesenheitsquellen), `oberflaechentest`, `lasttest` (Zeiterfassung am Standortgerät).

### 12.12.2026 – AP10-Nachbesserungen (bedingte Abnahme AP10)

**Datenbank:** keine neuen Strukturen. **Rückrollen:** `./update.sh zurueck`.

- **Neu:** Steuerberaterpaket mit Ordner `06_Vorgaenge_ohne_Beleg` (CSV und PDF: Datum, Partner, Betrag, Zweck, Begründung, entscheidender Benutzer, Zeitpunkt; Regel-Entscheidungen werden jetzt mit Zeit protokolliert und als „automatisch (Regel)“ ausgewiesen, nie einem Benutzer zugeschrieben). `LIES_MICH` trennt „organisatorisch vollständig vorbereitet“ ausdrücklich von steuerrechtlicher Vollständigkeit.
- **Neu:** `Verrechnung_*.csv/.pdf` (Zahlung = Rechnungen − Gutschriften + Rest; Skonto/Differenz getrennt, mit Gegenprobe gegen die Programmrechnung) und `Belegverlauf_Teilzahlungen_*.csv/.pdf` (alle Zahlungen eines Belegs über mehrere Monate).
- **Behoben:** Wurde eine bereits zugeordnete Zahlung erneut denselben Belegen zugeordnet (ohne Beträge), rechnete das Programm mit dem falschen Rest und setzte zu kleine Beträge. Jetzt zählen nur Zuordnungen zu anderen Belegen.
- **Test:** Beispielbelege sind jetzt gültige, lesbare, als TESTDOKUMENT gekennzeichnete PDFs; Test, dass jede Datei im Paket byte-gleich mit dem gespeicherten Original ist.
- **Dokumentiert:** Mandantentrennung der Buchhaltung = verbindlicher Freigabeblocker B-6, keine erledigte Trennung.

### 12.12.2026 – AP10: Buchhaltungsassistent und Steuerberaterexport

**Branch:** `ap10-buchhaltungsassistent` (aufbauend auf `ap09-kalkulation-inventur`) · **Datenbank:** nur additiv und mehrfach ausführbar, in der Buchhaltungsdatenbank (`buchhaltung/buchhaltung.db`): neue Tabellen `bank_dateien`, `abgleich_log`, `abgleich_abgelehnt`, `export_staende`; neue Spalten u. a. `zuordnung.betrag/erlass`, `buchungen.klasse/auto_gesperrt`, `belege.doc_id`, `monate.markiert/geaendert_seit`, `unternehmen_id` an den Alt-Tabellen; Einstellung `mandant_id`. Bestehende Zuordnungen werden einmalig mit Betrag nachgetragen (Einstellung `ap10_betrag_v1`). Keine Tabelle und keine Zeile wird gelöscht. **Rückrollen:** `./update.sh zurueck` – das alte Programm ignoriert die neuen Spalten und Tabellen; Belege liegen weiter in der Dokumentenablage.

#### Neu

- **Belegabgleich** (`belegabgleich.py`): fünf Klassen (eindeutig, wahrscheinlich, mehrere, keiner, bewusst ohne Beleg) mit Begründung je Vorschlag; Teil-, Sammel-, Skonto-, Gutschrift- und Vorauszahlungsfälle; Restbeträge sichtbar; keine stille Doppelzuordnung; Lernen nur aus bestätigten Zuordnungen; nach manuellem Lösen oder Verwerfen wird eine Zahlung nie wieder automatisch zugeordnet.
- **Kontoauszugsimport:** CSV und CAMT (mit Valuta, Währung, Referenz); PDF wird nicht geraten, sondern mit Hinweis auf CAMT/CSV abgewiesen; mehrere Konten je Unternehmen; doppelte Dateien und überlappende Zeiträume ohne Doppelbuchungen, gleiche Zahlungen mit verschiedenem Inhalt bleiben getrennt; Original unverändert in der gemeinsamen Dokumentenablage; XML ohne DOCTYPE/Entities, ZIP mit Grenzen; gleichzeitige Importe werden nacheinander abgearbeitet.
- **Gemeinsame Dokumentenablage:** Belege der Buchhaltung liegen in `doc_ablage` (wie AP09); eine Datei hat eine Kennung und kann mehrfach verwendet werden; kontrollierte Übernahme des alten Archivs mit Vorschau; AP09-Rechnungen werden als Belege sichtbar, ohne zweite Datei.
- **Seiten:** Übersicht, Kontoauszüge, Bankbewegungen, Zuordnungsvorschläge, Fehlende Belege, Belegdetails, Belegablage, Steuerberaterexport; Schnellsuche, Filter, Monatsfortschritt.
- **Steuerberaterpaket** (ZIP je Monat): `01_Kontoauszuege`, `02_Bankbewegungen`, `03_Zugeordnete_Belege`, `04_Zuordnungsuebersicht`, `05_Fehlende_Belege`, `LIES_MICH.txt`, `Pruefsummen.txt`; mehrfach genutzte Belege nur einmal; unvollständige Monate werden gekennzeichnet; jede Version bleibt erhalten (Erstellungszeit im Namen, Prüfsumme beim Herunterladen verglichen). Monatsstatus (In Bearbeitung / Belege fehlen / Vollständig vorbereitet / An Steuerberater übergeben) ist rein organisatorisch.
- **Änderungsprotokoll** der Buchhaltung (`abgleich_log`) für jede Zuordnung, Lösung, Markierung und Notiz.

#### Geändert

- **Rechte:** Alle Seiten, Aktionen und Downloads unter `/admin/buchhaltung*` verlangen das Recht `buchhaltung.verwalten` (Rolle Buchhaltung). Rolle Verwaltung ohne dieses Recht und Standortbenutzer erhalten keinen Zugriff. Behebt den offenen Befund R8.
- **Mandantenbindung:** Die Buchhaltungsdatenbank gehört genau einem Unternehmen; jedes andere aktive Unternehmen wird zentral gesperrt (kein Zeilenfilter je Abfrage). Siehe `docs/MANDANTEN_ABFRAGEN.md`.
- **Sicherheit:** Die alte Funktion „alles leeren“ ist abgeschaltet (Seite verweigert, Programmfunktion wirft Fehler); der einmalige Bereinigungsschritt beim Start läuft nur noch bei völlig leerer Buchhaltung.
- Datensicherung: `buchhaltung/export` kommt in die verschlüsselte Sicherung; `zugang.key` bleibt wie bisher draußen.
- Cache-Kennung `opa-peters-bestellung-v94-ap10`.

### 12.12.2026 – AP09-Nachbesserungen (bedingte Abnahme AP09)

**Branch:** `ap09-kalkulation-inventur` · **Datenbank:** nur additiv und mehrfach ausführbar. Neue Spalten `inventur_posten.bewertung_hinweis`, `inventuren.wert_luecken`; neue Datenbank-Auslöser `trg_inv_posten_umhaengen`, `trg_inv_meld_umhaengen`, `trg_inventuren_upd_alles` (festgeschriebene Inventuren lassen sich auch nicht mehr durch Umhängen von Zeilen oder Ändern des Kopfs verändern). **Rückrollen:** `./update.sh zurueck` – die neuen Spalten bleiben ungenutzt, die Auslöser stören das alte Programm nicht (sie wirken nur auf festgeschriebene Inventuren, die das alte Programm nicht kennt).

#### Behoben / Geändert

- **Inventurbewertung:** Gibt es keinen aktuell gültigen Einkaufspreis (Quelle deaktiviert, Preis fehlt, Gebindegröße oder Einheit seit dem Zählen geändert, Kalkulationspreis je Einheit statt je Gebinde), wird nie mehr stillschweigend ein alter Preis aus der Zählung verwendet. Der Artikel zählt dann nicht zum Warenwert, die Grundlage heißt „nicht bewertet“ mit Begründung, die Inventur ist als „Bewertung unvollständig“ gekennzeichnet (Ansicht und CSV). Von Hand festgelegte Preise gelten weiter und bleiben beim Nachzählen erhalten. Beim Zählen werden Inhaltsmenge und Einheit des Gebindes festgehalten.
- **Abschluss unter Sperre:** Die Prüfung läuft beim Abschließen nochmals; hat sich seit der Prüfseite etwas geändert, wird der Abschluss abgewiesen („Seit der Prüfung hat sich etwas geändert“). Die Prüfseite trägt dazu eine Prüfkennung.
- **Verkaufspreisfreigabe:** Jeder Vorschlag trägt eine Kennung seiner Grundlage (Warenkosten, Empfehlung, Faktor, Verkaufspreis, Shop-Verknüpfung). Hat sich etwas geändert, wird nichts übernommen und der aktuelle Vorschlag gezeigt; die Seite „Preisänderungen“ zeigt jetzt den Stand von heute. Ein Vorschlag eines anderen Rezepts oder ein schon erledigter wird abgewiesen. Von Hand eingegebene Preise bleiben möglich.
- **Rechnungsübernahme:** Bei einer neu angelegten Bezugsquelle wird deren tatsächliche Nummer dauerhaft in der Rechnungsposition und in der gelernten Zuordnung gespeichert. Gleichzeitige Freigabe derselben Position: genau eine gelingt. Technischer Fehler bei einer Position der Sammelfreigabe: nur diese bleibt unverändert offen.
- **„database is locked“:** Ursache war ein Fehler im Testhilfsmittel (`sql_schreiben` schloss seine Verbindung nicht, wenn ein Datenbank-Auslöser abbrach; die offene Verbindung hielt die Schreibsperre, der Sitzungs-Zeitstempel des Servers lief in die Wartezeit). Behoben im Test. Zusätzlich gehärtet: `sicherheit.sitzung` schreibt den Zeitstempel höchstens einmal pro Minute und überspringt den Schreibvorgang bei Sperre.
- Neu: `werkzeuge/ap09nachbesserungstest.py` (42 Prüfungen); `werkzeuge/ap09test_web.py` angepasst (119 Prüfungen).

### 12.12.2026 – AP09: Rezepturen, Kalkulation, Rechnungserkennung und Inventur

**Branch:** `ap09-kalkulation-inventur` (aufbauend auf `ap08-nachbesserung`) · **Datenbank:** nur additive Änderungen, beim Programmstart selbst eingerichtet, mehrfach ausführbar. Neue Tabellen `kalk_staende`, `kalk_auswirkungen`, `kalk_vk_historie`, `rg_rechnungen`, `rg_positionen`, `rg_zuordnungen`, `rg_gesehen`; neue Spalten an `inventuren` (`eingefroren_am`, `eingefroren_von`, `summe_wert`) und `inventur_posten` (`preis_quelle`, `preis_stand`, `inhalt_menge`, `inhalt_einheit`, `gebinde_ganz`, `lose_menge`, `wert`); Datenbank-Auslöser, die festgeschriebene Inventuren schützen. Keine alte Tabelle wird gelöscht oder umgebaut. **Rückrollen:** `./update.sh zurueck` – die neuen Tabellen und Spalten bleiben ungenutzt liegen und stören das alte Programm nicht; alte Inventuren sind unverändert.

#### Neu

| Datei | Inhalt |
|---|---|
| `kalkulation.py` | Rechenkern: Warenkosten je Rezept aus den wirksamen Netto-Einkaufspreisen (Einheitenumrechnung aus AP04), Unterrezepte, Faktor, empfohlener Preis, Neuberechnung bei jeder Preisänderung (auch über Unterrezepte), Preisauswirkungen, bewusste Preisübernahme mit Änderungsverlauf |
| `rechnungen.py` | Lieferantenrechnungen lesen (PDF mit Text, E-Rechnung XML/ZUGFeRD, Scan nur mit lokaler Texterkennung), Rabatte ohne Doppelabzug, Pfand/Fracht nie als Artikelpreis, Zuordnung, Doppelschutz, Schutz vor älteren Rechnungen |
| `inventur.py` | Festschreiben, Prüfung vor dem Abschluss, Umrechnung ganze Gebinde + lose Menge, Schreibschutz in der Datenbank |
| `verwaltung_ap09.py` | Seiten `/admin/rechnungen*`, `/admin/kalkulation/auswirkungen`, Dashboard-Karte |
| `werkzeuge/ap09test.py`, `werkzeuge/ap09test_web.py`, `werkzeuge/rechnungsdateien.py` | Tests und künstliche Testrechnungen |

#### Geändert

| Datei | Änderung |
|---|---|
| `stammdaten.py` | Haken vor und nach einer Preisänderung; `beleg_bezug` im Preisverlauf (nur über `bezugszeile_speichern`) |
| `onlineshop.py` | `preis_setzen` für die bewusste Übernahme in das Shop-Produkt (keine Veröffentlichung auf WordPress) |
| `mailbasis.py` | `.xml`-Anhänge im Bereich Buchhaltung erlaubt |
| `app.py` | Rezeptseiten (Mandantenprüfung, Empfehlung, Unterrezepte), Inventur (Mandantenprüfung, Festschreiben, Prüfseite, Gebinde + lose Menge, Fortschritt, Filter, Export), Rechtsprüfung der neuen Adressen, `read_form` mit mehreren Werten je Feld |
| `static/style.css`, `static/service-worker.js` | neue Regeln; Cache-Kennung `v93-ap09` |

#### Sicherheit

Rechnungen, Rezepte, Preisauswirkungen und Inventurwerte sind serverseitig an Rechte gebunden (`buchhaltung.verwalten`/`kalkulation.verwalten` jeweils zusammen mit `einkaufspreise.sehen`, `inventur.verwalten`) und nach Unternehmen getrennt. Standorte erreichen die Verwaltungsseiten nicht. Ohne Recht `einkaufspreise.sehen` enthalten Inventurseite, Export und Quelltext keine Preise oder Werte. **Offen:** die alten Seiten `/admin/buchhaltung*` sind noch nicht rechtegebunden (gehört zu AP10).

### 12.12.2026 – AP08-Nachbesserung 1: Datensicherung (Ursache der Zufallsfehler behoben)

**Branch:** `ap08-nachbesserung` · **Datenbank:** keine Änderung. Rückrollen: `./update.sh zurueck` (alte Pakete und Historie bleiben lesbar; neue Historieneinträge haben zusätzliche Felder `nr`, `entfernt`).

**Ursache (belegt, nicht vermutet):** Die Kennung einer Sicherung bestand nur aus Sekundenstempel und Art. Zwei Sicherungen derselben Art in derselben Sekunde bekamen dieselbe Kennung und dieselbe Datei – die zweite überschrieb die erste, die Historie führte zwei Einträge für eine Datei. Das Aufräumen löschte außerdem alles im Paketordner, was nicht „behalten“ war, ohne Sperre gegenüber einer laufenden Prüfwiederherstellung oder einem Download. Folge im Test: „Paketdatei nicht mehr vorhanden“. Nachgestellt: fünf Sicherungen hintereinander ergaben mit dem alten Stand meist nur 1–2 Dateien.

**Korrigiert**
- Kennung = Zeitstempel + Art + 8 Zeichen Zufall; wird nie vergeben, wenn Historie oder Datei sie schon kennen. Zeit der Historie auf Mikrosekunden, laufende Nummer je Eintrag.
- Dateisperren (halten auch zwischen Programmen): eine Sicherung zur Zeit, Historie wird atomar geändert, Pakete in Benutzung (Download, Prüfwiederherstellung) werden nicht gelöscht – Aufräumen wartet dann bis zum nächsten Mal.
- Aufräumen löscht nur nach Frist, nie frische unbekannte Dateien, markiert entfernte Pakete in der Historie (`entfernt`) und räumt Reste abgebrochener Läufe (`.arbeit_*`, `.teil`) nach 2 Stunden auf.
- Fehlgeschlagene Kopie an den zweiten Ort wird bei der nächsten Sicherung nachgeholt (`extern_nachholen`).
- **Zweiter Fund:** Die Dateizahlen je Ordner wurden nach dem Verschlüsseln nie ins Protokoll geschrieben (leer) – die Prüfung „Dokumente vollständig“ verglich daher nichts. Jetzt vor dem Verschlüsseln gezählt.
- **Dritter Fund:** Der Ordner `ablage` (gemeinsame Dokumentenablage aus AP07: Mail-Anhänge, Rechnungen) war **nicht** in der Sicherung. Jetzt enthalten.

### 12.12.2026 – AP08-Nachbesserung 2–4: Zusammenführung der Produktionssysteme, Produktionsrolle, Rückgaben

**Branch:** `ap08-nachbesserung` · **Datenbank:** nur additiv, idempotent (neue Tabellen `prod_alt_verknuepfung`, `prod_rueckgaben`; `prod_aufgaben` unverändert, manuelle Aufgaben haben `bestellung_id = 0`). Rückrollen: `./update.sh zurueck`; die neuen Tabellen bleiben ungenutzt liegen. Der alte Plan in `settings.json` wird nie verändert.

**Neu / geändert**
- Alter Produktionsplan (Liste je Standort in den Einstellungen) lässt sich mit Vorschau, ohne Doppelungen und mit Verlauf in die neue Übersicht übernehmen; Automatik für neue Einträge über die bisherige Schnittstelle ist ausdrücklich einschaltbar. Manuelle Aufgaben anlegen, ändern, verschieben, erledigen. Filter „Backen“.
- Produktionsrolle: neue Produktionsansicht `/admin/produktion/auftrag` (ohne Preise, Zahlung, Kontaktdaten, Kundennamen); Aufgaben, Kalender, Rückgaben und Fehlerliste verlinken dorthin statt auf die gesperrte Auftragsseite. Menü und Glocke der Verwaltung blenden Seiten aus, für die das Recht fehlt. Standortseite zeigt keinen Kundennamen mehr.
- Kalender: gemischte Aufträge erscheinen unter jeder ihrer Produktarten (Filter), mit Kennzeichnung „Torte + Praline“.
- Mietgeräte-Rückgaben: tatsächliche Rückgabe erfassen (Verwaltung und Standort mit persönlicher PIN), zurücknehmen, Verlauf; überfällige offene Rückgaben im Kalender markiert; Buchung unverändert.
- Standort Produktion/Schwarzenbek sehen manuelle Aufgaben wie bisher im alten Plan.

### 12.12.2026 – AP08: Automatische Produktionsplanung und Unternehmenskalender (zur Abnahme)

**Branch:** `ap08-produktion` (aus `ap07-kundenverwaltung`) · **Datenbank:** nur additiv, idempotent (neue Tabellen `prod_aufgaben`, `prod_verlauf`, `prod_meta`, `prod_uebernommen`, `shop_produktionsausnahmen`). Rückrollen: `./update.sh zurueck`; die neuen Tabellen bleiben ungenutzt liegen.

**Neu**
- `produktion.py`: wiederholbarer Abgleich je Auftrag (`abgleichen`), an die dauerhafte Warteschlange der Aufträge angehängt. Eistorte = Herstellung (Vorlauf) + Dekoration am Abholtag, Praline/Vitrine/Tonne = je eine Herstellung; Eisschalen und sonstige Waren nie. Produktart über Kennung, dann Quelle, dann Name (als „bitte prüfen“ gekennzeichnet), sonst manuelle Zuordnung. Abgeschlossene oder manuell verschobene Aufgaben werden nie überschrieben, sondern als Konflikt gemeldet. Termin in der Vergangenheit = dringender Konflikt. Übernahme vorhandener Aufträge mit Vorschau, wiederholbar. Ereignisse für den Kalender und Kennzahlen für das Dashboard aus vorhandenen Modulen.
- `verwaltung_produktion.py`: `/admin/produktion` (Übersicht, Filter, Fehlerliste), `/admin/produktion/aufgabe`, `/admin/produktion/regeln` (Vorschau vor dem Speichern), `/admin/produktion/uebernahme`, `/admin/kalender` (Woche/Tag/Monat, Filter, Legende mit Text), Standortseite `/standort/produktion` (Abschluss mit persönlicher PIN, nur eigener Standort), Dashboard-Karte Produktion.
- Gemeinsame Regeln für Shop und Planung: `termine.py` kennt produktionsfreie und zusätzliche Tage; Pflege nur unter „Produktion › Regeln“, die Shop-Regelseite verweist dorthin.
- Abwesenheiten (AP11) können über `produktion.ABWESENHEITS_QUELLEN` eingehängt werden. Keine Dienstplanung.

**Nachbesserungen AP07** (Commit `25c9bdc`): Sperre und atomare Entscheidung bei Änderungswünschen/Storno/Wiederherstellung, dauerhafte Warteschlange `auf_aktualisierung` und `auf_nacharbeit` mit Wiederholung, sichtbare Fehler, Versandzustände und Doppelversandschutz in `mailbasis.antworten` (`mail_versand`).

**Geändert:** `app.py` (Anbindung, Navigation, Rechte `produktion.verwalten`, Dashboard), `onlineshop.py`/`verwaltung_onlineshop.py` (Regeln zentral; nebenbei ein anzeigefehler im Feld „Preis je Miettag“ behoben), `kundenbestellungen.py` (Hooks nach dem Speichern), Cache-Kennung `v91-ap08`.

### 12.12.2026 – AP07: Kunden- und Auftragsverwaltung (zur Abnahme)

**Branch:** `ap07-kundenverwaltung` (aus `ap06-onlineshop`) · **Datenbank:** nur additiv, idempotent.

**Neu** (aufbauend auf der vorhandenen Kundenbestellungs-Verwaltung `kundenbestellungen.py`, kein paralleles System)
- `auftraege.py`: zentrale Übersicht aller Kundenaufträge (Herkunft, Standort, Produktart, Abholung, Zahlung, Rechnung), Suche und Filter, Detailseite mit Verlauf, manuelles Anlegen, Stornieren/Wiederherstellen (gibt Mietgeräte frei bzw. reserviert neu), Abholung/Zahlung/Rechnungswunsch getrennt mit persönlicher PIN (dauerhafte Personenkennung aus AP05), Änderungswünsche (Standort erfasst, Verwaltung genehmigt/ändert/lehnt ab; Original bleibt im Verlauf; Mietänderungen prüfen Verfügbarkeit neu; keine automatische Kunden-E-Mail), Schnittstelle `AENDERUNGS_HAKEN` für AP08, offene Aufgaben.
- `mailbasis.py`: gemeinsame Mailgrundlage für AP07/AP09/AP10 (getrennte Bereiche, keine Doppelspeicherung, Prüfsummen-Ablage, Zuordnung nach Auftragsnummer/Verweisen mit Vorschlag statt unkontrollierter Zuordnung, keine Doppelimporte, Antwort aus dem Auftrag, Vorlagen). Zugangsdaten nur aus geschützter Datei (`OP_MAIL_KONTEN_DATEI`, Rechte 600). KI-Entwurf: aus (keine Kosten).
- `verwaltung_auftraege.py`: Seiten `/admin/auftraege`, `/admin/auftrag`, `/admin/offene-punkte`, `/admin/auftraege/mails`, `/admin/auftraege/vorlagen`; Standortbereich `/standort/auftraege` (heutige Abholungen nach Uhrzeit, nur eigener Standort, keine Einkaufspreise, keine E-Mail-Adresse).
- Tagesaufgaben der Standorte werden mit PIN abgeschlossen; gespeichert werden Person (dauerhafte Kennung), Standort und Zeit (`cockpit_item_states.mitarbeiter_id`, `erledigt_iso`) – Vorbereitung der Monatsauswertung (AP11).
- Dashboard-Karte „Offene Aufgaben“: neue Aufträge, Änderungswünsche, Rechnungswünsche, nicht zugeordnete Mails, fehlgeschlagene Übergaben.

**Geändert**
- `kundenbestellungen.py`: alle Abfragen nach Unternehmen getrennt (19 Abfragen, siehe `docs/MANDANTEN_ABFRAGEN.md` – AP07 jetzt 0 offen); Löschen schließt zugehörige offene Aufgaben; Hooks `SCHUTZ_PRUEFEN`/`NACH_SPEICHERN`; ein in der Verwaltung geänderter Auftrag wird von der WordPress-Schnittstelle nicht mehr überschrieben.
- `app.py`: Anbindung, Rechteprüfung (R5): alle Altseiten `/admin/kundenbestellung*` verlangen jetzt „Kundenaufträge bearbeiten“; Löschen eines Mietauftrags gibt die Geräte frei.
- Neue Spalten in `kb_bestellungen`, `kb_posten`, `kb_geloescht`, `cockpit_item_states`; neue Tabellen `kb_verlauf`, `kb_aenderungswuensche`, `auf_aufgaben`, `mail_nachrichten`, `mail_anhaenge`, `mail_vorlagen`, `doc_ablage`.
- Cache-Kennung `v90-ap07`.

**Rückrollen:** `./update.sh zurueck`; neue Spalten/Tabellen bleiben unbenutzt stehen. **Nicht erfolgt:** produktive Veröffentlichung, Migration, echte Mails, Änderungen an der Live-Seite.

### 12.12.2026 – AP06-Nachbesserung (bedingte Abnahme)

- **Neu:** Abholzeiten je Standort/Produktart/Produkt/Wochentag (Tabelle `shop_abholzeiten`, additiv); Auswahl im Warenkorb; die gewählte Uhrzeit geht verbindlich in den Kundenauftrag. Vitrinen: feste Abholung 12:00.
- **Geändert:** Mehrere Vitrinen gleicher Größe mit unterschiedlicher Mietdauer: jedes Gerät wird nur so lange reserviert wie nötig (`geraete_zuteilen`).
- **Neu:** Übergabe an die Kundenbestellungen: Originalbestellung wird vollständig gespeichert (`shop_bestellungen.original`), automatische Wiederholung mit Wartezeiten (1,2,5,10,30,60,120, dann 180 Min.), Statusanzeige, Offenliste für das Dashboard, manuelles Nachübertragen; eine bereits übernommene (ggf. geänderte) Kundenbestellung wird nie überschrieben. Kundin sieht nach gespeicherter Bestellung nie einen internen Fehler.
- **Neu:** Stornierung/Löschung eines Auftrags gibt Vitrinen frei; Umbuchung prüft die Verfügbarkeit neu (`reservierung_umbuchen`, `geraete_wieder_reservieren`).
- **Neu:** `docs/AP06_UMSTELLUNGSPLAN_BUCHUNG.md`, `docs/ANLEITUNG_WORDPRESS_EXPORT.md`, `docs/AP06_SAISONSPERREN.md`. `Pillow` in `requirements.txt` (kostenfrei).
- Migration: nur additive Spalten/Tabelle, idempotent. Rückrollen: `./update.sh zurueck` (neue Spalten bleiben unbenutzt stehen).

### 12.12.2026 – AP06: Öffentlicher Onlineshop (zur Abnahme)

**Branch:** `ap06-onlineshop` (aus `ap05-bestellungen`) · **Datenbank:** nur additiv. Zehn neue Tabellen mit Vorsilbe `shop_` (Produkte, Optionsgruppen, Optionen, Rabatte, Sperrtage, Einstellungen, Mietgeräte, Bestellungen, Reservierungen, Ereignisse für Missbrauchsgrenzen). Sie werden beim Start angelegt; bestehende Tabellen bleiben unberührt. **Rückrollen:** alter Stand ignoriert die Tabellen; der Shop ist dann nicht mehr erreichbar, schon eingegangene Bestellungen stehen in den Kundenbestellungen. Neue Umgebungsvariable: keine (nutzt `APP_SECRET` und `PUBLIC_BASE_URL`).

**Neu**
- `termine.py`: gemeinsame Terminberechnung (für AP06 und später AP08): Vorlauf je Produktart (Torte 3, Praline 3, Vitrine 3, Tonne 7 Kalendertage), Produktionstage Mo/Di/Do/Fr, Rückrechnen auf den vorherigen Produktionstag, gesperrte Tage, Miettage 1–3 mit 150 € je weiterem Tag, Abholung 12:00, Rückgabe 11:00, eine Stunde Puffer.
- `onlineshop.py`: zentrale Produktverwaltung (Größen/Sorten/Extras, Mengenrabatte, Saisonangebote, Sichtbarkeit, Sperrtage), serverseitige Preis- und Rabattberechnung in Cent, Mietgeräte mit echter Bestandsführung, Bestellannahme mit Weitergabe an `kundenbestellungen.py`, Bot-Schutz.
- `verwaltung_onlineshop.py`: Verwaltungsseiten Onlineshop (Produkte, Regeln & Termine, Mietgeräte, Shop-Bestellungen).
- `shop_oeffentlich.py`, `static/onlineshop.css`, `static/onlineshop.js`: öffentlicher Shop unter `/shop` (Übersicht, Produktseite, von rechts öffnender Warenkorb ohne Neuladen, Kalender, Kasse). Einbettung in WordPress per Link oder Rahmen (`frame-ancestors` nur `opapeters.de`).
- Vitrinen-Reservierung ohne Überbuchung (auch bei gleichzeitigen Bestellungen), Ausweichangebot bei ausgebuchter Größe, handgesperrte Geräte.
- Bild-Upload (nur wenn Pillow vorhanden; sonst Bild-Adresse von `opapeters.de`), WebP in 480/960 px, Seitenverhältnis bleibt.

**Sicherheit:** Honigtopf-Feld, signierte Einmal-Formularmarke (Mindestzeit 5 s), kleine Rechenaufgabe im Browser (keine Fremddienste, keine Kosten), Grenzen je Adresse/E-Mail/gesamt, Preise und Termine werden bei der Bestellung erneut serverseitig geprüft, Vorgangsnummer gegen Doppelsendung. Öffentliche Seiten und Schnittstellen enthalten keine Einkaufspreise, Personal- oder Buchhaltungsdaten. Weitere Unternehmen bleiben gesperrt.

**Nicht geändert:** `/api/webshop-bestellung` (WordPress-Schnittstelle), WordPress selbst, Zahlungswege. Zahlung im neuen Shop ausschließlich „bei Abholung".

### 12.12.2026 – AP05: Nachbesserungen zur bedingten Abnahme

**Branch:** `ap05-bestellungen` · **Datenbank:** nur additiv. Neue Spalte `mitarbeiter_id` an `orders` und `time_entries` (wird beim Start aus den Namen nachgetragen), neue Tabellen `cart_drafts_v2` (Schlüssel: Unternehmen + Standort, mit Versionszähler) und `ap05_marken`. Die alte Tabelle `cart_drafts` bleibt unverändert bestehen. Einstellungen: Personen bekommen `id` und `unternehmen_id`; PINs liegen unter der Personenkennung. **Rückrollen:** alter Stand ignoriert die neuen Felder; der alte Stand liest dann wieder `cart_drafts` und die PINs müssten (nach Namen) neu vergeben werden.

**Neu**
- `mitarbeiter.py`: dauerhafte Personenkennung je Unternehmen (eine gemeinsame Grundlage für AP07, AP11 und spätere personenbezogene Aktionen, keine zweite Mitarbeiterverwaltung). Umbenennung ändert weder PIN noch Verlauf; Arbeitszeiten und Aufgabenstatistik ziehen den neuen Namen nach.
- PIN-Pflicht: Der Namens-Übergangsmodus gilt nur bis zur ausdrücklichen Aktivierung der PIN-Pflicht (Seite Bestell-PINs). Danach ist der Weg über den Namen geschlossen.
- Wechsel von APP_SECRET wird erkannt: PINs gelten dann nicht mehr, die Seite weist darauf hin, „Alte PINs verwerfen“ erlaubt die Neuvergabe.
- Lieferanten-PDF mit Netto-Preisen, Kosten je Artikel, Teilmengen je Standort, Lieferantensumme und Hinweisen bei fehlenden Preisen – nur mit Recht `einkaufspreise.sehen`, wird nicht abgelegt.
- Packliste: ein Abhakfeld je Artikel, Spaltenkopf „Gepackt“ ohne Umbruch, „Inhalt je Einheit“, „Seite n von N“, Logo auf jeder Seite.
- Warenkorb-Zwischenspeicher getrennt nach Unternehmen und Standort; Geräte senden nur ihre Änderungen (Artikel → Menge), die in einer Transaktion zusammengeführt werden.

**Geändert:** Altes Formular `/admin/einkauf/pdf` leitet auf das neue Lieferanten-PDF um (kein ungeschütztes PDF mehr ohne Preisrecht).

### 12.12.2026 – AP05: Internes Warenbestellsystem

**Branch:** `ap05-bestellungen` (aus `ap04-stammdaten`) · **Datenbank:** nur additiv, beim Start wiederholbar. `orders`: `vorgang_id`, `tag`, `bestellt_am`, `inhalt_pruefsumme`, `bewusst_wiederholt`. `order_items`: `lieferant_id`, `bezug_id`, `inhalt_menge`, `inhalt_einheit`, `quelle_urspruenglich`, `quelle_geaendert_am`, `quelle_geaendert_von`. Neue Indizes (u. a. eindeutig je Unternehmen und Vorgangsnummer). Bestehende Bestellungen bekommen ihren Berliner Kalendertag aus dem alten Zeitstempel nachgetragen. **Rückrollen:** alten Stand einspielen (`./update.sh zurueck`); die zusätzlichen Spalten stören den alten Stand nicht. Persönliche PINs liegen als Prüfwerte (nicht im Klartext) in den Einstellungen unter `mitarbeiter_pins`; der alte Stand ignoriert sie.

**Neu**
- Bestellung am Standort mit persönlicher PIN; Markierung „Heute schon bestellt" (grün) mit Menge, Einheit, Uhrzeit und Person; bewusste Wiederholung nur nach Bestätigung.
- Schutz vor Doppelbestellung auf dem Server (Vorgangsnummer, Datenbanktransaktion, eindeutiger Index, Inhaltsvergleich als Rückfall). Behebt Befund L7.
- Verwaltung: Übersicht & Quellen (Filter, Gruppierung, Teilmengen je Standort), Quelle je Bestellposition bewusst änderbar (bevorzugte Quelle des Artikels bleibt), Einkaufslisten mit Kostenschätzung (volle Gebinde, Überschuss, fehlende Preise nicht als 0 €), Standortlisten als A4-PDF und Druckansicht, PIN-Verwaltung.
- Neue Dateien: `bestellwesen.py`, `verwaltung_bestellungen.py`, `werkzeuge/bestelltest.py`, `werkzeuge/bestellmessung.py`.

**Geändert**
- „Offene Bestellungen": Seitenwahl, Suche und Filter im Server, keine PDF-Daten mehr in der Liste (2.000 Bestellungen: 2,07 s → 0,04 s).
- Warenkorb im Browser wird erst nach erfolgreicher Bestellung geleert (nicht bei falscher PIN oder Verbindungsabbruch).
- Alle 15 AP05-Mandantenabfragen mit `unternehmen_id` (jetzt 0 offen).

**Sicherheit**
- Bestell- und alte Sortimentsseiten verlangen serverseitig `bestellungen.verwalten` bzw. `sortiment.verwalten` (Seitenaufruf und POST). Standorte öffnen nur PDFs der eigenen Bestellungen.
- PIN-Raten wird gebremst (8 Fehlversuche in 15 Minuten je Standort).

### 12.12.2026 – AP04: Nachbesserungen zur bedingten Abnahme

**Branch:** `ap04-stammdaten` · **Datenbank:** nur additiv – neue Spalten an `products`: `kalk_methode`, `bevorzugt_bezug_id`, `kalk_preis_manuell`, `kalk_status`, `kalk_grund`. Die Übernahme setzt sie beim Start einmalig (wiederholbar) **ohne einen vorhandenen Kalkulationspreis zu ändern**. **Rückrollen:** wie AP04.

**Geändert**
- Kalkulationspreis folgt der bevorzugten Bezugsquelle (Standard); „günstigster vergleichbarer Preis“ und „manuell“ sind bewusst wählbar. Die Artikelseite zeigt, was gilt und warum, und weist auf günstigere Quellen hin.
- Eine Lieferantennummer, die schon zu einem anderen Artikel gehört, wird nicht mehr stillschweigend umgehängt.
- Beim Zusammenführen bleiben unterschiedliche Gebinde und Nummern desselben Lieferanten aktiv.
- Ohne gültige Bezugsquelle wird der Kalkulationspreis geleert und begründet; Rezepte zeigen „Einkaufspreis fehlt“.

### 08.12.2026 – AP04: Artikel- und Lieferantenstammdaten

**Branch:** `ap04-stammdaten` (baut auf `ap03-design`) · **nicht eingespielt, nicht veröffentlicht**
**Datenbank:** nur additiv – neue Tabellen `stamm_lieferanten`, `einkaufspreis_historie`, `stamm_vorschlaege`, `stamm_migration`; neue Spalten an `produkt_haendler` (lieferant_id, bestelleinheit, gebinde_geprueft, aktiv, geaendert, revision) und `products` (kalk_einheit, bestelleinheit, dichte, zusammengefuehrt_in; unternehmen_id nachgezogen). Die Übernahme läuft beim Start, ist wiederholbar und prüft die Zählstände. Es wird nichts gelöscht oder überschrieben.
**Rückrollen:** `./update.sh zurueck` bzw. Branch verwerfen; die neuen Tabellen und Spalten werden vom alten Stand ignoriert. Cache-Kennung `v87-ap04-stammdaten`.

**Neu**
- `stammdaten.py` (Einheiten, Preise, Lieferanten, Übernahme), `verwaltung_stammdaten.py` (Seiten Artikel und Preise, Lieferanten, Prüfliste), `werkzeuge/stammdatentest.py`.
- Preisverlauf mit Benutzer, Herkunft und Gebindebezug; Prüfliste für geratene Gebindegrößen, Dubletten, ähnliche Lieferanten.

**Geändert**
- Einkaufspreise laufen nur noch über eine zentrale Funktion; Rechnung mit Dezimalzahlen statt Gleitkomma.
- Löschen eines verwendeten Artikels deaktiviert ihn nur. Doppelte Artikel werden abgewiesen.
- Preisseiten (`/admin/preisliste`, `/admin/kalkulation/preise`) und Preisfelder nur mit Recht „Einkaufspreise sehen“.
- 27 weitere Abfragen auf Artikel, Kategorien und Bezugszeilen mit Unternehmensfilter.

**Sicherheit**
- Preise und Preisverlauf stehen für Unberechtigte weder in Seiten noch in Formularen; Änderungen werden serverseitig abgewiesen.

### 08.12.2026 – AP03: Firmendesign und Benutzeroberfläche

**Branch:** `ap03-design` (enthält `ap02-fundament`) · **nicht eingespielt, nicht veröffentlicht**
**Datenbank:** keine Migration. **Rückrollen:** Branch verwerfen bzw. `./update.sh zurueck`; Cache-Kennung `v86-ap03-design` sorgt dafür, dass Geräte den alten Stand wieder laden.

**Neu**
- `static/design.css`: einheitliches Design (Creme, Beige, Anthrazit, Warmes Grau), Schriftersatz Barlow Condensed, bis die Calder-Schrift vorliegt.
- Verwaltung: Seitenmenü, Unternehmensanzeige, Standortfilter (nur wo wirksam), Glocke, Profil, Suchfeld (gesperrt, „folgt mit AP12“); auf dem Handy ausklappbares Menü.
- Übersicht mit Kennzahlen offener Vorgänge (echte Zählungen, keine erfundenen Werte).
- Standortbereich eigenständig und touchfreundlich: Tagesübersicht (Tagesaufgaben, Kundenabholungen heute, betriebliche Infos), Bestellsuche `/meine-bestellungen` (ohne Händler und Preise).
- `werkzeuge/oberflaechentest.py` samt Bildschirmfotos.

**Geändert**
- Alle Module liegen im neuen Rahmen; keine Funktion entfernt. Einige Menünamen vereinheitlicht.

**Sicherheit**
- Die acht Abfragen auf `cockpit_item_states` und `cockpit_messages` filtern jetzt nach Unternehmen (Zuordnung je Anfrage).
- Standortmitarbeiter sehen keine Verwaltungsseiten und keine vertraulichen Unternehmensinformationen (getestet).

### 08.12.2026 – AP02: Korrekturen zur bedingten Abnahme

**Branch:** `ap02-fundament` · **nicht eingespielt, nicht veröffentlicht**
**Datenbank:** keine Migration. **Rückrollen:** Branch verwerfen bzw. `./update.sh zurueck`; neue Umgebungsvariablen werden von älteren Ständen ignoriert.

**Sicherheit**
- Sicherungen werden **immer** verschlüsselt (`SICHERUNG_KENNWORT`, mindestens 14 Zeichen, nicht schwach). Ohne gültiges Kennwort wird nicht gesichert und nichts unverschlüsselt abgelegt; das Zwischenpaket wird in jedem Fall gelöscht. Der zweite Ort erhält nur Verschlüsseltes, mit Prüfsummenvergleich und unteilbarem Umbenennen.
- Eine fehlgeschlagene externe Sicherung wird getrennt von der lokalen angezeigt (`nicht eingerichtet` / `ok` / `fehlgeschlagen`), auch bei erfolgreicher lokaler Sicherung.
- Herkunftsprüfung und CSRF-Schutz vergleichen nur mit der ausdrücklich konfigurierten öffentlichen Adresse (`PUBLIC_BASE_URL`); nichts wird aus dem Host-Kopf abgeleitet, es gibt keine Ausnahme. Ohne konfigurierte Adresse zählt das an die Sitzung gebundene Merkmal.
- Notfallzugang: schwache Werte werden abgelehnt (`geheimnisse.py`, mindestens 14 Zeichen, keine Wörter wie „Notfall“, keine Muster).
- `settings.json`, Datenbanken, Sicherungsordner, -pakete und Schlüssel: Rechte nur für den Dienstbenutzer (0600/0700, `umask 077`, auch in `update.sh` und `testumgebung.sh`).
- Der entschlüsselte Prüfstand wird nach der Wiederherstellungsprüfung gelöscht.
- S10 tatsächlich behoben: `Access-Control-Allow-Origin` nur noch für `/api/production-job`.

**Geändert**
- Webserver: Warteschlange für neue Verbindungen auf 128 (S16).
- `werkzeuge/anonymisieren.py` neu aufgebaut (alles ersetzen, außer ausdrücklich unbedenklich; Mustersuche; Neuschreiben der Datenbank).

**Neu**
- `geheimnisse.py`, `werkzeuge/testdaten.py`, `werkzeuge/anonymisierung_pruefen.py`, `werkzeuge/sicherungstest.py`, `lasttest.py --nur-daten`, `testumgebung.sh kuenstlich`.

**Berichtigungen früherer Angaben**
- Die im Abschlussbericht erwähnte „echte Produktivdatenkopie“ gab es nicht; die Testdaten waren künstlich und liegen nur im Arbeitsspeicher-Verzeichnis `/tmp` der Entwicklungsumgebung, nie im Repository.
- S10 war zu früh als behoben gemeldet.

### 08.12.2026 – AP02: Unternehmen, Rechte, Sicherheit, Datensicherung

**Branch:** `ap02-fundament` · **nicht eingespielt, nicht veröffentlicht**

**Neu**
- `datenbank.py` – zentrale Datenbankgrundlagen: WAL, Wartezeit bei Sperren,
  Transaktionen, Versionsnummer je Datenbank, konsistentes Kopieren
  (`VACUUM INTO`), Zählstände, unteilbares Schreiben von Dateien
- `sicherung.py` – Datensicherung: tägliche automatische Sicherung, manuelle
  Sicherung, verschlüsselter Download, geprüfte Wiederherstellung mit
  Zählvergleich, Historie, Fehlermeldungen, zweiter Ort außerhalb des Servers,
  getrennte Schlüsselsicherung
- `sicherheit.py` – Zugang: PBKDF2 für Passwörter und PINs, Sitzungen mit
  Ablauf und Widerruf, CSRF-Schutz, Begrenzung der Fehlversuche,
  Zwei-Faktor-Anmeldung über Authenticator-App, Wiederherstellungscodes,
  vertrauenswürdige Geräte, Geräteverwaltung, sechs Rollen mit Rechten,
  Änderungsprotokoll
- `mandanten.py` – Unternehmen: Tabelle, Standortzuordnung, `unternehmen_id`
  an allen Datentabellen, Prüfung der Zugehörigkeit, Messung der noch offenen
  Abfragen
- `verwaltung_sicherheit.py` – die neuen Verwaltungsseiten: Datensicherung,
  Benutzer, Zweiter Schritt, Geräte, Sitzungen, Unternehmen, Protokoll
- `testumgebung.sh` – richtet die geschützte Testinstanz auf dem Server ein,
  übernimmt Produktivdaten anonymisiert, setzt sie auf einen Entwicklungszweig
- Testbetrieb (`TEST_MODUS=1`): Hinweisband, kein Mailversand, kein Push

**Geändert**
- `app.py`: Verbindungen über das zentrale Modul, Einstellungen werden
  unteilbar geschrieben, Sitzungen statt fester Cookie-Werte, Formulare werden
  beim Ausliefern mit dem Sicherheitsmerkmal gestempelt, Anmeldeseite mit
  persönlichem Konto und PIN als Notzugang, Navigationseintrag „Sicherheit",
  Warnungen auf der Übersicht
- **Paralleler Betrieb**: `ThreadingHTTPServer` statt `HTTPServer`. Lesen läuft
  parallel, Schreiben nacheinander. Damit blockiert ein langer Vorgang
  (Belegabholung, Monatsexport) die übrigen Nutzer nicht mehr. **Der Nutzen ist
  noch nicht gemessen** – bei schnellen Seiten bringt die Umstellung keinen
  Vorteil, und ein langer Vorgang ließ sich auf einer leeren Testinstanz nicht
  erzeugen. Die Messwerte aus AP01, die hier eine Verbesserung von 106 ms auf
  7 ms behaupteten, sind verworfen: der Messaufbau war falsch (siehe
  `TESTPROTOKOLL.md`, T-2026-12-08-04)
- Standort-Passwortfeld zeigt den gespeicherten Wert nicht mehr an; leer
  gelassen heißt „unverändert"

**Sicherheit** – diese Befunde aus AP01 sind behoben
- S1 Standortpasswörter lagen im Klartext → PBKDF2, Umstellung beim Start
- S2 Standort ohne Passwort war für jeden betretbar → gesperrt
- S3 Admin-Cookie war ein fester Wert ohne Ablauf → Sitzung mit Ablauf und Widerruf
- S4 Admin-PIN schwach gehasht → PBKDF2, Umstellung beim ersten Anmelden
- S5 keine Begrenzung der Fehlversuche → zunehmende Wartezeit ab acht Versuchen
- S6 kein CSRF-Schutz → Merkmal in jedem Formular, dazu Herkunftsprüfung
- S7 `Secure` am Cookie fehlte → wird gesetzt, sobald die Anfrage über HTTPS kommt
- S8 Schlüssel lag neben den verschlüsselten Daten → nie im Sicherungspaket,
  getrennte Schlüsselsicherung
- S12 kein Änderungsprotokoll → `sich_protokoll`, Seite unter Verwaltung

**Offen geblieben**
- S9 Löhne stehen weiter im Klartext in `settings.json`. Wird mit AP11
  behoben, wenn die Mitarbeiterdaten in die Datenbank wandern. Die Datei liegt
  mit Rechten nur für den Dienstbenutzer und nicht im Repository.
- (S10 stand hier als offen; inzwischen behoben, siehe Eintrag „Korrekturen zur bedingten Abnahme“)
- S11 Vorgabe-PIN `1234`, falls `ADMIN_PIN` nicht gesetzt ist – auf dem Server
  zu prüfen (Z1)

**Datenbank**
- Neue Tabellen in `bestellsystem.db`: `unternehmen`, `unternehmen_standorte`,
  `sich_benutzer`, `sich_benutzer_rollen`, `sich_sitzungen`, `sich_geraete`,
  `sich_versuche`, `sich_codes`, `sich_protokoll`
- Neue Spalte `unternehmen_id` mit Vorgabewert 1 an 21 Tabellen in
  `bestellsystem.db` und 18 in `buchhaltung.db`, dazu je ein Index
- Beide Datenbanken auf WAL umgestellt
- **Alles additiv.** Keine Spalte und keine Tabelle wurde entfernt, umbenannt
  oder im Typ geändert. Nachgewiesen in T-2026-12-08-08: keine Zeile verloren.

**Rückrollhinweis**
- Der Programmstand lässt sich mit `./update.sh zurueck` zurücknehmen.
- Die neuen Tabellen und Spalten bleiben dabei stehen. Das ist unkritisch: der
  alte Programmstand liest sie nicht und wird davon nicht gestört – geprüft,
  indem derselbe Datenordner mit beiden Ständen gestartet wurde.
- **Eine Einschränkung:** Standortpasswörter und die Admin-PIN sind nach dem
  Start des neuen Stands gehasht gespeichert. Der alte Stand kann einen Hash
  nicht prüfen. Vor dem Zurückrollen also entweder die Sicherung aus dem
  Zeitpunkt davor einspielen oder die Passwörter im alten Stand neu setzen.
  Darum wird vor dem Einspielen eine Sicherung heruntergeladen – siehe Bericht.
- WAL lässt sich mit `PRAGMA journal_mode=delete` zurückstellen, ist aber nicht
  nötig: der alte Stand liest WAL-Datenbanken ohne Weiteres.

**Test:** T-2026-12-08-06 bis T-2026-12-08-10

### 08.12.2026 – AP01: Masterauftrag übernommen und Bestandsaufnahme

**Neu**
- `docs/MASTERAUFTRAG.md` – der verbindliche Auftrag im Wortlaut, Version 1.0.
  Byteweise identisch mit der übergebenen Vorlage, 13 Arbeitspakete vollständig
- `docs/AP01_BESTANDSAUFNAHME.md` – Ist/Soll-Matrix über alle Anforderungen,
  doppelte Stammdaten, Bewertung von Datenbank und Serverarchitektur,
  12 Sicherheitsbefunde, 10 fehlende Zugänge, 8 markierte Widersprüche,
  Abhängigkeitsplan, 8 Risiken

**Geändert**
- `CLAUDE.md` auf den Masterauftrag umgestellt und verlinkt. Zurückgenommen:
  die Festlegung „SQLite bleibt, kein Framework-Wechsel" – der Masterauftrag
  entscheidet die Zielarchitektur erst nach AP01. Ergänzt: Entwicklungsbranches,
  Freigabepflichten, Berichtspflicht
- `docs/PFLICHTENHEFT.md` vollständig ausgearbeitet: G1–G7, E1–E12, B1–B4,
  AP01-1 bis AP13-11, N1–N14, A1–A14
- `docs/FAHRPLAN.md`: alle 13 Pakete mit Ziel, Umfang, Abhängigkeiten,
  Datenbankfolgen, Abnahmekriterien und Risiken; Lösung für die vorgezogene
  Abhängigkeit AP06 ↔ AP08
- `docs/ARCHITEKTUR.md`: Ist-Zustand aus dem Code und aus einem Programmstart
  erhoben, dazu Zielarchitektur, Migrationsreihenfolge M0–M8 und
  Sicherungs-/Wiederherstellungsplan
- `docs/TESTPROTOKOLL.md`: 5 Testläufe mit 46 Einzelprüfungen, dazu 11
  ausdrücklich nicht ausgeführte Tests
- `docs/FORTSCHRITT.md`: Status aller 13 Pakete, 4 Blocker, 10 Beobachtungen

**Berichtigt**
- Die erste Fassung von `docs/ARCHITEKTUR.md` behauptete, alle rund 40 Tabellen
  lägen in einer Datenbank. Tatsächlich sind es **zwei** Datenbankdateien:
  `bestellsystem.db` mit 21 und `buchhaltung/buchhaltung.db` mit 19 Tabellen.
  Die erste Fassung war aus dem Code gelesen, aber nicht durch einen
  Programmstart überprüft
- Der Neuaufbau von Tagesabschluss und Kassenabschluss war im Pflichtenheft als
  „gewünscht" geführt. Er kommt in keinem Arbeitspaket vor und ist damit nicht
  beauftragt – jetzt als N14 in der Liste der Nicht-Anforderungen

**Datenbank**
- keine Änderung

**Programm**
- keine Änderung. `app.py`, `buchhaltung.py`, `kundenbestellungen.py`,
  `static/*`, `requirements.txt`, `update.sh`, `vercel.json`, `pyproject.toml`
  und `.gitignore` sind unverändert

**Rückrollhinweis**
- Reine Dokumentationsänderung. Ein Zurücknehmen ist ohne Auswirkung auf den
  Betrieb möglich: `git revert <Commit>`. Auf dem Server ist nichts
  einzuspielen

**Test:** T-2026-12-08-01 bis T-2026-12-08-05

### 08.12.2026 – Projektdokumentation angelegt

**Neu**
- `CLAUDE.md` – verbindliche Entwicklungsregeln für jede weitere Entwicklung
- `docs/PFLICHTENHEFT.md` – sämtliche Anforderungen an die OPA PETERS Zentrale
- `docs/FAHRPLAN.md` – Gerüst für die 13 aufeinander aufbauenden Arbeitspakete
- `docs/FORTSCHRITT.md` – aktueller Entwicklungsstand
- `docs/ARCHITEKTUR.md` – technische Systemarchitektur, aus dem Code erhoben
- `docs/TESTPROTOKOLL.md` – Testverfahren und durchgeführte Tests
- `docs/CHANGELOG.md` – diese Datei

**Geändert**
- Die vier vorhandenen README-Dateien liegen jetzt unter `docs/altbestand/`.
  Inhaltlich unverändert; ihre fachlichen Festlegungen sind ins Pflichtenheft
  aufgenommen.

**Kein Eingriff ins Programm.** `app.py`, `buchhaltung.py`,
`kundenbestellungen.py`, die Dateien unter `static/`, `requirements.txt` und
`update.sh` sind unverändert. Keine Datenbankänderung, keine Änderung an
Produktivdaten oder Geschäftsabläufen.

---

## 07.12.2026

**Neu**
- Vorgänge aus dem Webshop können gelöscht werden; Gelöschtes wird vermerkt und
  beim automatischen Nachfassen nicht wieder eingeliefert

## 06.12.2026

**Neu**
- Reservierungen aus der Vitrine und Eistonnen-Anfragen laufen im System ein und
  sind dort sichtbar
- Push-Nachrichten aufs Handy bei neuen Vorgängen, Antippen führt direkt hin

**Geändert**
- Überarbeitete Ansicht der Kundenbestellungen
- Anleitung um die Beschreibung der Quellen ergänzt

## 05.12.2026

**Neu**
- Kundenbestellungen aus dem Webshop erscheinen in der Verwaltung

**Geändert**
- Nur noch zwei Stände je Vorgang: offen und erledigt
- Tabellen werden bereits beim Programmstart angelegt

## 26.11.2026

**Neu**
- Kalkulation: Menge aus den Zutaten, Preis je Einheit, Rezeptdatenbank
- Vorschlagsliste beim Tippen in der Suche
- Einkaufspreis je Gebinde direkt im Inventurdokument eintragbar
- Inventuren können gelöscht werden

**Behoben**
- Suche lieferte Fehltreffer (bei „kirsche" erschien „Dänische", bei „frische"
  erschien „Flasche")
- Ausfall der Suche
- Einheitliches, fehlertolerantes Suchverfahren für alle Listen

## 25.11.2026

**Neu**
- Inventur: Standorte zählen ihr Sortiment am Handy – sofort gespeichert, freie
  Artikel möglich, „fertig" melden. Die Verwaltung bekommt daraus ein
  Inventurdokument je Standort mit Warenwert aus der Kalkulation, Korrektur,
  Abschließen, Druck/PDF und CSV
- Kalkulation mit Einkaufspreisen, Rezepten und Warnung bei Unterschreitung der
  Zielmarge
- Händler, Hausnummern und Import von Preislisten
- Vollsortiment je Standort, Einkaufspreise am Produkt, Musterdateien
- Kalkulation auch am Rechner in der Navigationsleiste

**Geändert**
- Inventur rechnet mit dem aktuellen Einkaufspreis, solange sie läuft
- Darstellung auf Handy und PC: Tabellen werden am Handy nicht mehr
  abgeschnitten, sondern seitlich wischbar; Kästen nicht breiter als der
  Bildschirm; lange Knöpfe brechen um; Inventur-Symbol im Mitarbeitermenü;
  Bank-Kärtchen einheitlich

## 23.11.2026

**Entfernt**
- Tagesabschluss und Kassenabschluss – liefen nicht zuverlässig. Ein Neuaufbau
  ist gewünscht, aber noch nicht beauftragt (siehe Pflichtenheft F9.1)

## 21.–22.11.2026 – Buchhaltung

**Neu**
- Neuer Bereich Buchhaltung: Belege sammeln, Kontoauszug abgleichen,
  Monatsexport
- Aufbau Übersicht / Bank / Belege / Lieferanten / Export, Einstellungen hinter
  dem Zahnrad
- Belege werden aus allen Postfachordnern geholt (ohne Papierkorb, Spam,
  Entwürfe), auch aus ZIP-Anhängen; Abhol-Protokoll je Mail
- Warteschlange: mehrere Postfächer nacheinander durchsuchen
- Rechnungen werden automatisch aus dem Kundenportal Backring Nord geholt
  (Zugangsdaten verschlüsselt hinterlegt)
- Sammelbearbeitung: mehrere Zahlungen auf einmal als „kein Beleg nötig" oder
  „wieder fehlend" setzen; mehrere „Rechnung?"-Fälle auf einmal entscheiden
- Vorschaubild des Dokuments in jeder Kachel
- Original-Dokument als Popup bei vorgeschlagenen Belegen
- Übersichtliche Filter nach Art und Zahlung
- Monatserinnerung und „Rechnung anfordern"
- Einmalige Neuprüfung mit verbesserter Erkennung

**Geändert**
- Bestellungen: statt einer Mail pro Bestellung eine Tageszusammenfassung
  um 6 Uhr mit den Bestellungen des Vortags
- Zuordnung verbessert: Rechnungsnummer unabhängig von Leerzeichen, fremde
  Nummern im gleichen Format schließen aus, Empfänger und IBAN werden gelernt,
  Betrag aus der Zahlung übernehmbar
- Nach Zuordnen oder Speichern bleibt man an derselben Stelle, im selben Filter
  und in derselben Suche
- Lange Verwendungszwecke sprengen die Tabelle nicht mehr; Handy-Ansicht als
  Kärtchen
- Lightspeed-Business-Reports werden als Umsatzbericht erkannt und nicht mehr
  als Rechnung behandelt

**Behoben**
- Rechnungserkennung warf echte Rechnungen weg; Sperrwörter gelten jetzt nur
  als Überschrift, im Zweifel landet der Fall im Stapel „Rechnung?"
- Zweiter PDF-Leser für schwer lesbare Dateien
- Belege abholen: kein Zeitfenster-Verlust mehr, Wiederverbindung bei Abbruch,
  erneuter Versuch bei Fehler-Mails, PDFs ohne Dateiendung werden erkannt,
  übersprungene Dokumente bleiben und können doch übernommen werden
- Umlaute in Dateinamen
- Keine Vorschläge mehr bei völlig anderem Empfänger
- Anmeldung am Backring-Portal läuft über AJAX; Erfolg wird am Rechnungsarchiv
  geprüft, Fehlermeldungen des Portals werden angezeigt

**Entfernt**
- „Einkauf prüfen" vorerst herausgenommen

## 21.11.2026

**Neu**
- Tagesabschluss aufs Handy: Kassenabschluss für Standorte, Lightspeed-Berichte
  einlesen, Push am Abend *(am 23.11. wieder entfernt)*

## 20.11.2026

**Neu**
- Neuer Markenauftritt und neue Bestellseite
- Verwaltung neu aufgebaut: Übersicht, Einkaufsliste nach Händler, klarere
  Bereiche
- Team-Bereich übersichtlicher
- Update-Skript für den Server (`update.sh`) mit Sicherung und automatischem
  Zurücksetzen
- Sicherung: Download der kompletten Daten als ZIP im Adminbereich
- E-Mail-Versand über Strato (Port 465/SSL) und Einrichtungsprogramm
  (`mail_einrichten.sh`)

**Geändert**
- Produkte in feinere Warengruppen umsortiert; Tiefgekühltes nach Warenart statt
  pauschal unter TK
- Warengruppe „Milch, Sahne & Eier" umbenannt, leere Altgruppen ausgeblendet
- Nur noch eine Gruppe „Kaffee & Co"
- Zwischenspeicher im Handy auf die neue Version gehoben

**Sicherheit**
- Lücke beim Ausliefern von Dateien geschlossen
- Einstellungen und Datenbank liegen nicht mehr im Repository
- Übersetzte Python-Dateien werden nicht mehr mitversioniert

**Behoben**
- Datenbank wird auch ohne gesetzte Umgebungsvariable gefunden

## Juli bis September 2026 – Entwicklung über ZIP-Dateien

In dieser Zeit wurde das System mit ChatGPT entwickelt und der jeweils neue
Stand als ZIP-Datei hochgeladen (im Verlauf als „Add files via upload"
sichtbar). Einzelne Änderungen lassen sich daraus nicht mehr sauber trennen.
Aus dieser Zeit stammen unter anderem:

- Bestellsystem mit Standorten, Produkten, Kategorien, Warenkorb und Bestell-PDF
- Zeiterfassung mit Monatsauswertung als Excel-Datei, durchgehend deutsche Zeit
- Admin-Seite „Aufträge & Aufgaben" mit Tagesaufgaben, Cockpit-Bestellungen,
  Produktionsaufgaben und Musteraufgaben je Standort
- Standorte und Mindestbestandsangaben als auf- und zuklappbare Reiter
- Mehrfachbearbeitung von Produkten
- Kategorien mit Löschmarkierung statt hartem Löschen
- Produktsuche mit Kategorieauswahl
- Umstellung von Vercel-Testbetrieb auf den eigenen Server

Beschreibungen einzelner Runden aus dieser Zeit liegen unter
`docs/altbestand/`.

---

## Vorlage für neue Einträge

```
## TT.MM.JJJJ – Kurztitel (APxx)

**Neu**
- …

**Geändert**
- …

**Behoben**
- …

**Entfernt**
- …

**Sicherheit**
- …

**Datenbank**
- welche Tabellen oder Spalten dazugekommen sind

**Test:** T-JJJJ-MM-TT-nn
```

---

*Wird bei jeder Änderung am Programm nachgeführt.*

## 08.12.2026 – AP02 Nachbesserung (Zweig `ap02-fundament`)

**Migrationen:** keine neuen. Die Migrationen aus AP02 sind unverändert.
**Rückrollbar:** ja, siehe unten.

### Neu

| Datei | Zweck |
|---|---|
| `werkzeuge/anonymisieren.py` | Macht eine Datenkopie für die Testumgebung unkenntlich und prüft sich selbst |
| `werkzeuge/lasttest.py` | Automatisierte Mehrbenutzertests mit realistischen Datenmengen |
| `werkzeuge/zugaenge_zurueck.py` | Holt beim Rückrollen die Anmeldedaten in das alte Format zurück |
| `werkzeuge/verlustvorschau.py` | Zeigt vor dem Einspielen einer Sicherung, was dabei verloren gehen würde |
| `werkzeuge/schnellsicherung.py` | Konsistente Datenbankkopien für `update.sh` |
| `docs/WIEDERHERSTELLUNG.md` | Wiederherstellungsplan, vier Fälle bis zum Totalverlust des Servers |
| `docs/ZUGANGSDATEN.md` | Anleitung zum Austausch der fünf Geheimnisse |
| `docs/TESTUMGEBUNG.md` | Schritt-für-Schritt-Anleitung zur Testumgebung |
| `docs/MANDANTEN_ABFRAGEN.md` | Verbindliche Liste der 213 offenen Abfragen |

### Geändert

| Datei | Änderung |
|---|---|
| `sicherung.py` | Sicherung läuft unter der Schreibsperre, damit Datenbanken und Dateien zueinander passen; `inhalt.json` mit Dateizahlen je Ordner; Prüfung der Wiederherstellung umfasst jetzt 14 Kontrollen statt eines Zeilenvergleichs |
| `verwaltung_sicherheit.py` | Prüfbericht zeigt die 14 Kontrollen als Tabelle und verweist auf `docs/WIEDERHERSTELLUNG.md` |
| `app.py` | `sic.init` erhält die Schreibsperre |
| `testumgebung.sh` | Arbeitskopie wird aus GitHub geklont statt aus dem Produktivordner – die Einrichtung ändert am laufenden Stand nichts mehr; Anonymisierung über das neue Werkzeug mit Abbruch bei Resten; Hinweis zu den Hintergrundprozessen in der Dienstdatei |
| `update.sh` | Sichert jetzt **beide** Datenbanken und mit `VACUUM INTO` statt `cp`; `zurueck` holt vorher die Anmeldedaten zurück und weist auf die Folgen eines zusätzlichen Datenbank-Einspielens hin |

### Rückrollen dieser Änderung

```bash
cd /opt/opa-peters/app && sudo ./update.sh zurueck
```

Betrifft nur Programmdateien und Werkzeuge. Keine Datenbankänderung, also
kein Datenverlust. Die Anmeldedaten werden dabei automatisch
zurückgeholt – Einzelheiten in `docs/WIEDERHERSTELLUNG.md`, Abschnitt 1.

### Nachtrag am selben Tag – gefunden durch den neuen Sicherheitstest

| Datei | Änderung | Grund |
|---|---|---|
| `sicherheit.py` | `csrf_pruefen` weist eine nachweislich fremde Herkunft jetzt ab, auch wenn ein gültiges Formular-Merkmal mitkommt. Neue Hilfsfunktion `gastgeber_belastbar` entscheidet, ob der Vergleich überhaupt aussagekräftig ist | Ausdrückliche Forderung des Betreibers. Die Einschränkung verhindert, dass hinter einem Webserver, der den ursprünglichen Namen nicht weitergibt, niemand mehr hereinkommt |
| `mandanten.py` | `freigabe_erteilt` nimmt außer `1` auch `ja`, `yes`, `true` und `freigegeben` an | Ein Schreibfehler in der Umgebungsvariablen hätte sonst wie eine fehlende Freigabe gewirkt – unbemerkt |
| `static/service-worker.js` | Cache-Kennung auf `v85-ap02-nachbesserung` | Handy und iPad sehen sonst den alten Stand |
| `werkzeuge/sicherheitstest.py` | neu – 24 Prüfungen in drei Durchgängen | Nachweis statt Zusicherung |

## AP12 – Globale Suche, Benachrichtigungszentrale, Push (14.12.2026)

Zweig `ap12-suche-benachrichtigungen`. Nichts veröffentlicht.

### Neu
| Datei | Inhalt |
|---|---|
| `suche_global.py` | Suchindex (SQLite FTS5, Trigramm) und Suche über 15 Bereiche; Rechte und Unternehmen bei jeder Anfrage, Anzeige live aus der Quelle |
| `benachrichtigungen.py` | 18 Meldungsarten aus vorhandenen Aufgaben/Zuständen, Lesestand je Person, Einstellungen, Geräte, dauerhafte Sendewarteschlange mit begrenzten Wiederholungen, Sammelmeldung |
| `verwaltung_ap12.py` | Seiten `/admin/benachrichtigungen`, `/admin/benachrichtigungen/einstellungen`, `/admin/suche`, Schnittstellen `/api/suche`, `/api/benachrichtigungen/*` |
| `static/globalsuche.js`, `static/push-geraete.js` | Suchfeld (250 ms Verzögerung, Tastatur) und Geräteanmeldung |
| `werkzeuge/ap12test_web.py`, `werkzeuge/ap12_bildschirmfotos.py` | 106 Prüfungen; Bildschirmfotos |
| `docs/AP12_ABSCHLUSS.md` | Abschluss, Push-Anleitung, Mandanten-Voraussetzungen, Serverbericht, AP13-Checkliste |

### Geändert
| Datei | Änderung |
|---|---|
| `app.py` | Suchfeld und Glocke aktiv; Weiterleitung nach Anmeldung (`op_weiter`, nur Meldungsadressen); **alter Push-Rundruf mit Klartext entfernt** (`send_push_notification` stößt nur noch den neuen Dienst an); Einstellungsseite verweist auf neue Geräteseite |
| `static/service-worker.js` | Cache `v96-ap12`; zwischengespeichert werden nur `/static/*`, `/login`, `/manifest.json` (keine Verwaltungsseiten, keine Schnittstellen); Klickziel wird als Pfad derselben Herkunft geprüft |
| `static/design.css` | Suche, Meldungen, Geräte, Handyansicht |
| `werkzeuge/oberflaechentest.py` | Prüfung O3b angepasst (Suche jetzt aktiv) |

### Datenbank (nur hinzufügend)
Neue Tabellen `bn_ereignisse`, `bn_gelesen`, `bn_einstellungen`, `bn_geraete`, `bn_zustellung`, `bn_meta`, `such_dokumente`, `such_fts`, `such_meta`. Legen sich beim Start selbst an, doppelt ausführbar. Die alte Tabelle `push_subscriptions` bleibt unverändert, ungenutzt.

### Rückrollen
`./update.sh zurueck`. Die neuen Tabellen stören den alten Stand nicht (werden ignoriert). Der Suchindex ist rein abgeleitet und baut sich selbst neu auf. Alte Push-Anmeldungen müssten nach dem Rückrollen nicht neu erfolgen.

## AP13 (14.12.2026)
- Neu: `zugriffsstandorte.py`, Tabelle `sich_benutzer_standorte` (additiv; Rückrollen: Tabelle wird von älteren Ständen ignoriert, Standortleitungen sehen dort wieder alle Standorte).
- Rechte: zentrale Rechtetabelle für ältere Seiten (Datensicherungs-Download, Einstellungen, Protokoll, Unternehmen, Standorte, Aufgaben, Nachrichten); Navigation/„Mehr“ blenden nicht erlaubte Punkte aus; Sitzungen abgeschalteter Konten ungültig; Rechte je Anfrage einmal berechnet.
- Push: Adress-Allowlist, DNS-Prüfung, keine Weiterleitungen, Zeitlimit; Kontenwechsel verwirft wartende Zustellungen.
- Suche: Datensatz-/Standortrechte, Anführungszeichen im Suchskript maskiert; Einstellungsseite einklappbar; Cache-Kennung `v97-ap13`.
- Behoben: Serverfehler bei manipulierter Arbeitszeit-Kennung.
- Werkzeuge: `ap13test_web.py`, `ap13_zugangspruefung.py`, `ap13_messung.py`, `vapid_schluessel_erzeugen.py`; `stammdatentest.py` vergleicht die vorhandenen Altspalten.

## AP13 – letzte Nachbesserungen (14.12.2026)

- Standortfilter für alle Leseabfragen eingeschränkter Konten (`datenbank.FilterVerbindung`, `zugriffsstandorte.umschreiben/_bedingungen`); Meldungen, Zähler, Push-Ziele und Suche entsprechend. **Migration:** keine. **Rückrollen:** älteres Programm ignoriert die Standortzuordnung (Konten sehen dort wieder alles – siehe `WIEDERHERSTELLUNG.md` Abschnitt 10).
- Neu: `systemstand.py`, `verwaltung_system.py` (Seite `/admin/system`), `werkzeuge/test_update_wrapper.sh`, neu gefasstes `testumgebung.sh` (Unterbefehle `daten`/`stand` entfallen). **Migration:** keine.
- Neu: Schlüsselquellen `push_private.pem`, `push_public.pem`, `mail.env` im Schlüsselpaket. **Migration:** keine.
- Neu: `werkzeuge/ap13_ende_zu_ende.py`, `ap13_rueckrollen.py`, `ap13_standortfilter_web.py`, `ap13_system_web.py`, `anforderungsmatrix.py`, `extern_sicherung.sh` mit Timer-Dateien.
- Korrigiert (Dokumentation): `WIEDERHERSTELLUNG.md` 3.4 – Datenbanken liegen im Paket im Ordner `datenbanken`.
- Keine Änderung am Produktivsystem, an WordPress oder an Datenbeständen.

## 16.12.2026 – Update-Skript: geschütztes `.git` (AP13)

- Beim ersten echten Prüflauf auf dem Server brach der Aufbau ab: `.git` ist dort nur für root lesbar (710), der Dienstbenutzer konnte nicht klonen. Jetzt klont root, danach übernimmt der Baubenutzer; die Rechte von `.git` bleiben wie bisher.
- Keine Migration, nur `update.sh` und `werkzeuge/update_skript_test.py`. Rückroll: früheren Commit nehmen.

## 16.12.2026 – PINs der Mitarbeiter einsehbar (AP13, Wunsch des Betreibers)

- **Neu:** Verwaltung › Bestellungen › Bestell-PINs: Knopf „PIN anzeigen“ je Person. Die PIN wird beim Vergeben zusätzlich **verschlüsselt** abgelegt (Schlüssel aus `APP_SECRET`, im Eintrag `lesbar` unter `mitarbeiter_pins`); der Prüfwert zum Bestellen bleibt unverändert. Anzeige nur mit dem Recht „Mitarbeiter und Arbeitszeiten“, nicht in Listen oder Adressen, jede Ansicht steht im Änderungsprotokoll (ohne die PIN).
- **Bewusste Änderung der Regel „PINs nur als Prüfwert“ (PFLICHTENHEFT AP02-10):** auf Entscheidung des Betreibers. Auswirkung: Wer diese Seite sehen darf, kann sich mit der PIN einer Person ausgeben (Bestellung, Zeiterfassung am Standortgerät). Deshalb Protokoll und Beschränkung auf das Personalrecht.
- **Bestehende PINs** haben nur den Prüfwert und bleiben gültig; sie werden erst einsehbar, wenn die PIN einmal neu vergeben wird (Hinweis auf der Seite).
- **Migration:** keine (zusätzliches Feld in den Einstellungen). **Rückrollen:** alter Stand ignoriert das Feld `lesbar`; PINs gelten weiter. Wird `APP_SECRET` getauscht, werden wie bisher alle PINs ungültig.

## 16.12.2026 – Update-Befehl `opa-update` ohne Angaben (AP13, Auftrag des Betreibers)

- **Neu:** `ssh root@…` und `opa-update` genügen. Die Version kommt aus der Markierung `freigabe` bei GitHub (gesetzt erst nach Ihrer ausdrücklichen Freigabe); ohne Markierung oder bei bereits eingespielter Version wird nichts verändert. Nur noch **eine** Bestätigung (`JA-EINSPIELEN`); Schlüsselpaket-Kennwort nur, wenn sich die Schlüssel geändert haben (Kennwort mit bis zu 3 Versuchen und Zeichenanzahl-Anzeige); Pfeiltasten und versehentlich getippte Zeichen werden vor jeder Frage verworfen; geschützte Sitzung (tmux, wieder einhängbar nach Verbindungsabbruch); `trap '' HUP`; Fortschrittstexte auf Deutsch, Dauer am Ende.
- **Behoben:** Nach einem Update zeigte `origin` im Programmordner auf den Ordner selbst (`git set-url` scheiterte an der Eigentümerprüfung, ohne Abbruch); spätere Abholungen fanden deshalb nichts. Jetzt wird die GitHub-Adresse aus Quelle ermittelt (nie der Programmordner), geprüft und im neuen Stand gesetzt; abgeholt wird direkt von der Quelle.
- **Migration:** keine. **Rückrollen:** früheren Commit nehmen oder `opa-update zurueck`. Die Programm-Daten sind nicht betroffen.

- **Nachtrag 16.12.2026 (Update-Befehl):** Die geschützte Sitzung schließt erst nach bewusster Eingabe (versehentlich getippte Tasten werden verworfen), damit „FERTIG“ oder eine Fehlermeldung lesbar bleibt. Nach erfolgreichem Update erneuert sich `/usr/local/sbin/opa-update` selbst auf das Skript der eingespielten Version (kein zweites Einrichten nötig). Test: `update_skript_test.py` 43/43.
