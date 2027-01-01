# Fortschritt – aktueller Entwicklungsstand

**Letzte Aktualisierung:** 1. Januar 2027 (neuer Aufbau „Heute zuerst“; Buchhaltung entfernt); davor 16. Dezember 2026 (Stand nachgeführt: AP13-Abschlussphase im Zweig `design-manufaktur-premium`)

Einstieg in einem neuen Chat: Hier steht, wo wir stehen, was blockiert und was
als Nächstes kommt.

---

## Auf einen Blick

| | |
|---|---|
| **Projekt** | OPA PETERS Zentrale – Weiterentwicklung des Bestellsystems „OP Bestellung" |
| **Auftrag** | `docs/MASTERAUFTRAG.md` Version 1.0 vom 08.12.2026 |
| **Repository** | `kim-ole-peters-source/opa-peters-bestellsystem`. **Aktueller Entwicklungsstand im Zweig `design-manufaktur-premium`** (Kette `ap02-fundament` → … → `ap13-abschluss` → `design-manufaktur-premium`). `main` enthält nur den Dokumentationsstand bis AP02. |
| **Produktivstand** | `https://bestellung.opapeters.de`. Seit 29.12.2026 abends läuft **`75a9ce8`** (Zweig `dev/heute-zuerst-2026-12-29`), belegt durch die Ausgabe von `opa-update`, die der Betreiber geschickt hat. Davor zuletzt belegt: `f356911` (21.12.2026). |
| **Freigegebener Stand** | `75a9ce8`, vom Betreiber am 29.12.2026 selbst eingespielt. Die Markierung `freigabe` zeigt weiter auf einen alten Stand (`4f27d79`); eingespielt wird mit `sudo opa-update aktualisieren <Commit>` |
| **Aktuelles Arbeitspaket** | AP13 – Gesamttests, Performance, Produktivbetrieb (Abschlussauftrag vom 14.12.2026 mit Zusatzaufträgen vom 16.12.2026) |
| **Status** | **in Arbeit / zur Abnahme.** AP01 abgenommen; AP02–AP10 bedingt abgenommen; AP11 und AP12 zur Abnahme |
| **Entscheidung des Betreibers (14.12.2026)** | kein Testserver, keine dauerhafte Testinstanz, keine weiteren Arbeitspakete. Aktualisiert wird das bestehende System, nur nach ausdrücklicher Freigabe, über `opa-update` |
| **Branch** | `design-manufaktur-premium` (aufbauend auf `ap13-abschluss`) |
| **Nächster Schritt** | Betreiber entscheidet über das Einspielen des Zweigs `dev/neue-auftraege-oben-2026-12-30` (neueste Gesamtfassung, enthält alles Folgende). Frühere Stufe: Zweig `dev/auftragsstatus-aus-produktion-2026-12-30`. Frühere Stufe: Zweig `dev/abholung-ab-12-uhr-2026-12-30`. Frühere Stufe: Betreiber entscheidet über das Einspielen des Zweigs `dev/produktion-ohne-konflikt-2026-12-30` (Gesamtfassung); er enthält alles Folgende. Frühere Stufe: Zweig `dev/heute-kalenderleiste-2026-12-30` (Gesamtfassung mit Kalenderleiste auf *Heute* und Korrektur der Abholzeit); er enthält alles Folgende. Frühere Stufe: Betreiber entscheidet über das Einspielen des Zweigs `fix/abholzeit-freigabe-2026-12-30` (Gesamtfassung plus Korrektur der Abholzeit); er enthält alles Folgende. Frühere Stufe: Betreiber entscheidet über das Einspielen des Zweigs `dev/produktion-wochenplan-2026-12-29` (Gesamtfassung: Wochenplan der Produktion, Rezepte, Lieferantenpreise, Standortgeräte, Sammelbearbeitung, neuer Onlineshop). Frühere Stufe: Betreiber entscheidet über das Einspielen des Zweigs `dev/rezepte-lieferanten-2026-12-29` (Rezepte, Lieferantenpreise und Standortgeräte zusammen); er enthält alles Folgende. Frühere Stufe: Betreiber entscheidet über das Einspielen des Zweigs `dev/sammelbearbeitung-2026-12-29` (Sammelbearbeitung). Er enthält `dev/heute-zuerst-mit-shop-2026-12-29`: laufender Stand + Shop-Zweig `dev/phase3-wunschtermin-2026-12-29` (`76545a1`) + Bereich „Pause“ am Standort entfernt. **Der Shop-Teil fehlt in `75a9ce8`**, obwohl die Shop-Plugins auf opapeters.de seine Schnittstelle `/api/shop/wordpress-abgleich` brauchen. Den Shop-Zweig nicht direkt einspielen: Er beruht auf `f356911`, damit kämen Buchhaltung und alter Aufbau zurück |
| **Produktivdaten verändert** | durch die Entwicklung nein; Einspielungen nimmt nur der Betreiber vor |
| **Geschäftsabläufe verändert** | in den Entwicklungszweigen ja (siehe Pakete), live nur soweit eingespielt |
| **Programmcode verändert** | ja, in den Entwicklungszweigen |
| **Veröffentlicht** | nur was der Betreiber selbst mit `opa-update` eingespielt hat (siehe Produktivstand) |

## Bereich „Neu eingegangen“ (01.01.2027, Auswahl des Betreibers)
Zweig `dev/neue-auftraege-oben-2026-12-30` (auf `dfa57c6`). Neueste Gesamtfassung, geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`.
Beobachtet, nicht geändert: (1) Auf dem Handy kann ein langer Produktname in der Tabelle im Auftrag über den rechten Rand laufen. (2) Konten, die auf einen Standort beschränkt sind, vergleichen mit der Kennung (`schwarzenbek`), neue Aufträge speichern aber den Namen („Schwarzenbek“); solche Konten sehen diese Aufträge deshalb vermutlich nicht. Im Test mit einem Auftrag in „Büchen“ so aufgetreten; an echten Konten prüfen.

## Stand am Auftrag aus Produktion und Abholung (30.12.2026, Vorgabe des Betreibers)
Zweig `dev/auftragsstatus-aus-produktion-2026-12-30` (auf `1c1aa7a`). Geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`.

## Abholung generell ab 12 Uhr (30.12.2026, Vorgabe des Betreibers)
Zweig `dev/abholung-ab-12-uhr-2026-12-30` (auf `271fe09`), geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. Es muss keine Uhrzeit nachgetragen werden; der frühere Hinweis dazu ist überholt. Regel an einer Stelle: `kundenbestellungen.ZEIT_GENERELL`, Anzeige immer über `zeit_anzeige()`.

**Abholort fest Schwarzenbek (gleicher Zweig, Vorgabe vom selben Tag):** gilt für jeden neuen Auftrag, änderbar nur in der Verwaltung (`kundenbestellungen.ABHOLORT`). Vorhandene Aufträge sind nicht umgeschrieben. Offen: Soll das Gerät in Büchen auch Schwarzenbeker Aufträge finden? **Offen:** Freigabe.

## Produktion ohne „Konflikt“ (30.12.2026, Entscheidung des Betreibers)
Zweig `dev/produktion-ohne-konflikt-2026-12-30` auf `f193756`. Neueste Gesamtfassung, geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. **Abweichung vom Masterauftrag:** Dort sollen Konflikte mit fertigen oder von Hand verschobenen Aufgaben „zur Prüfung“ markiert werden; der Betreiber will diese zweite Prüfung nicht (vermerkt im `PFLICHTENHEFT.md`, AP08-14). **Eigene Auslegung, nicht bestätigt:** kurzer Hinweistext bei Sorte, Menge, Wunsch; Umgang mit von Hand gewählten Tagen. **Offen:** Freigabe des Betreibers.

## Freigegebene Abholzeit im Auftrag (30.12.2026, Meldung des Betreibers)
Zweig `fix/abholzeit-freigabe-2026-12-30` (auf `64d51b5`), geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. **Offen:** Freigabe; im schon genehmigten Testauftrag die Abholzeit nachtragen, falls das Feld leer ist (bereits entschiedene Wünsche werden nicht nachträglich angewendet).

## Standortgeräte und Kundenabholung (29.12.2026, Auftrag des Betreibers)
Zweig `dev/standort-abholung-2026-12-29` (auf `6c91614`), fertig geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. **Offen:** Zusammenführen mit dem parallelen Zweig Rezepte/Lieferantenrechnungen zu einer Fassung, dann Freigabe des Betreibers. **Voraussetzung im Betrieb:** Jede Person braucht eine PIN, sonst kann sie Nachrichten, Tagesaufgaben und Abholungen nicht bedienen.
Beobachtungen, nicht geändert:
- Nachrichten sind über den Namen zugeordnet: Nach einer Umbenennung findet die Person ältere Nachrichten am Standort nicht mehr (in der Verwaltung bleiben sie).
- Kundenaufträge ohne Standort oder eines anderen Standorts erscheinen weder in der Standortsuche noch in der Tagesübersicht.
- Eistorten und Eisvitrinen aus dem alten Produktionsplan standen bisher zusätzlich in der Tagesübersicht Schwarzenbek. Sie stehen jetzt nur noch unter Produktion.

## Sammelbearbeitung in allen Bereichen (29.12.2026)
Zweig `dev/sammelbearbeitung-2026-12-29` (auf `64888ed`), fertig geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. Enthält auch den noch nicht eingespielten Stand `64888ed` (Onlineshop, ohne „Pause“). **Offen:** Freigabe des Betreibers.
Beobachtungen, nicht geändert: Warengruppen gelten für alle Unternehmen gemeinsam; `/admin/sitzungen/widerrufen` prüft kein eigenes Recht.

## „Heute“ mit Kalenderleiste (30.12.2026, Auswahl des Betreibers)
Zweig `dev/heute-kalenderleiste-2026-12-30` auf `fix/abholzeit-freigabe-2026-12-30` (`d522315`). Neueste Gesamtfassung, geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. **Offen:** Freigabe des Betreibers, Rückmeldung von echten Geräten.

## Zusammengeführt: „Heute zuerst“ + Onlineshop, ohne „Pause“ am Standort (29.12.2026)
Zweig `dev/heute-zuerst-mit-shop-2026-12-29`, fertig geprüft, **nicht eingespielt**. Umfang im `CHANGELOG.md`, Tests im `TESTPROTOKOLL.md`. **Offen:** Freigabe des Betreibers; danach Verbindung mit der echten Webseite unter *Mehr → WordPress-Abgleich* prüfen; wer Pausen künftig nachträgt.

## Neuer Aufbau „Heute zuerst“ (29.12.2026, Auswahl des Betreibers)
Zweig `dev/heute-zuerst-2026-12-29`, auf dem Zweig `dev/buchhaltung-entfernen-2026-12-29` (`e6573bf`): Beides wird zusammen eingespielt. **Live seit 29.12.2026 (`75a9ce8`).** Umfang im `CHANGELOG.md`, Regeln in `UX_KONZEPT.md` Abschnitt 0, Tests im `TESTPROTOKOLL.md`. Keine Datenbankänderung. Offen: Rückmeldung des Betreibers von seinen echten Geräten.

## Bereich Buchhaltung entfernt (29.12.2026, Auftrag des Betreibers)
Zweig `dev/buchhaltung-entfernen-2026-12-29`, direkt auf dem Produktivstand `f356911` (am 28.12.2026 mit `opa-update status` abgelesen). **Live seit 29.12.2026 (`75a9ce8`).** Entfernt: alle Seiten, Menüpunkte, Aktionen, Downloads, „Beleg fotografieren“ am Standort, Monatserinnerung, nächtlicher Abruf von Belegpostfächern und Lieferantenportal. Erhalten: sämtliche gespeicherten Belege, Kontoauszüge und Exportpakete (Ordner `buchhaltung/`, Ablage), Sicherung, Lieferantenrechnungen, Lohnvorbereitung. **Vor dem Einspielen:** noch benötigte Monatspakete für den Steuerberater herunterladen. **Widerspruch:** Masterauftrag AP10 sieht die Buchhaltung weiter vor; die Entscheidung vom 29.12.2026 geht vor, der Wortlaut des Masterauftrags blieb unverändert. **Offen:** Der Zweig `dev/phase3-wunschtermin-2026-12-29` (Shop) enthält die Buchhaltung noch und muss diese Änderung übernehmen, bevor er eingespielt wird (kleine Konflikte in `app.py` und `mailbasis.py`), sonst kommt sie zurück.

## Shop-Weiterentwicklung, Probe auf der Testkopie (29.12.2026, Freigabe des Betreibers)

Shop-Abgleich 0.1.3, Produktübersicht 0.3.2, Warenkorb 0.1.4, Bestelllink 0.1.1 und Bestellübertragung 1.1.2 laufen auf `testkopie3` mit nachgestellter Zentrale. Live und echte Zentrale unverändert. Einzelheiten im `TESTPROTOKOLL.md`. **Offen:** Werte des Betreibers, Freigabe für Live, echte Gäste (die Kopie ist nur für Verwalter erreichbar), echte Zahlungsarten.

## Shop-Weiterentwicklung, Phase 3: Wunschtermin (29.12.2026)

Zweig `dev/phase3-wunschtermin-2026-12-29`, enthält alles davor. T07 und T08 mit nachgebautem WooCommerce geprüft. Offen: Werte des Betreibers.

## Shop-Weiterentwicklung, Phase 4: Abholtag je Artikel (29.12.2026)
Zweig `dev/phase4-abholtage-2026-12-29` (enthält alles davor), nicht eingespielt. Entschieden am 29.12.2026: Kunden wählen einen gemeinsamen Tag oder verschiedene Tage je Artikel. **Offen:** Probe auf der Testkopie; Teilabholung wird nicht einzeln abgehakt.

## Shop-Weiterentwicklung, Phase 3: Aktionen (29.12.2026)
Zweig `dev/phase3-aktionen-2026-12-29` (enthält alles davor), nicht installiert. Seit 0.4.0 gibt es Schalter für Shopseite, Direktkacheln, Produktseiten und Telefonleiste (docs/KATALOG.md). **Offen:** Probe auf der Testkopie; Kurzbefehle auf Startseite und Shopseite setzen; Texte und Bilder der ersten Aktion.

## Shop-Weiterentwicklung, Phase 5: Bestelllink (29.12.2026)
Zweig `dev/phase5-bestelllink-2026-12-29` (enthält alles davor), nicht installiert. **Offen:** Rückgabeerinnerung für Mietgeräte. Abholerinnerung in der Zentrale fertig, ausgeschaltet. Vitrinen bleiben getrennt. Siehe `docs/BESTELLLINK.md`.

## Shop-Weiterentwicklung, Phase 4: Produktnummern in der Übertragung (29.12.2026)
Zweig `dev/phase4-produktnummern-2026-12-29` (enthält alles davor). Plugin „Bestellübertragung“ 1.1.0, nicht installiert. Die Zentrale nimmt die Nummern seit Phase 2 entgegen. **Offen:** Probe auf der Testkopie; ein Abholtag je Position wird in der Zentrale noch nicht gespeichert, deshalb bleibt „Verschiedene Abholtage“ im Warenkorb aus.

## Shop-Weiterentwicklung, Phase 4: Warenkorb mit Abholtermin (29.12.2026)
Zweig `dev/phase4-warenkorb-2026-12-29` (aufbauend auf der Vorarbeit). Plugin fertig und mit nachgebautem WooCommerce geprüft, nicht installiert. **Offen:** Probe auf der Testkopie (Freigabe), Werte des Betreibers, Abholtag je Position in der Übertragung, Vitrinen im gemeinsamen Warenkorb (Entscheidung des Betreibers). Siehe `docs/WARENKORB.md`.

## Shop-Weiterentwicklung, Phase 4: nur Vorarbeit (29.12.2026)
Zweig `dev/phase4-regelpruefung-2026-12-29` (aufbauend auf Phase 3). Rechenregeln in PHP fertig und gegen die Zentrale verglichen. **Offen:** Warenkorb mit Termin je Position, feste Belegung ohne Überbuchung über `OPR2_Capacity`, Vitrinen-Anbindung, Übergabe der Produktnummern. Das braucht die Testkopie und die Werte des Betreibers. Sperrtage, die nur in WordPress stehen, sind in den Regeldaten nicht enthalten und müssen dort zusätzlich geprüft werden. Einzelrabatte je Produkt (nicht je Gruppe) werden nicht übertragen.

## Shop-Weiterentwicklung, Phase 3: Katalog, erster Teil (29.12.2026)
Zweig `dev/phase3-katalog-2026-12-29` (aufbauend auf Phase 2). Produktübersicht mit Schnellauswahl und Personenfilter als eigenes Plugin 0.1.0, nur mit nachgebautem WooCommerce geprüft. **Nicht freigegeben, nirgends installiert.** Offene Punkte: `docs/KATALOG.md`.

## Shop-Weiterentwicklung, Phase 2: Zentrale und Abgleich (28.12.2026)
Zweig `dev/phase2-zentrale-2026-12-28` (aufbauend auf dem Zweig der Phase 1). Shopregeln, Verwaltungsseiten, Abgleich und Plugin 0.1.0 fertig und auf dem Entwicklungsrechner geprüft (`docs/SHOPREGELN.md`, `docs/TESTPROTOKOLL.md`). **Nicht freigegeben, nicht eingespielt, Plugin nirgends installiert.** **Offen:** 1. Probe des Plugins in echtem WordPress auf der Testkopie (braucht Freigabe). 2. Werte des Betreibers: Vorlauf, Bestellschluss, Tagesmengen, Personenzahlen, Zutaten und Allergene. 3. Bestellungen der Webseite tragen noch keine Produktnummer und zählen deshalb als „unklar“. **Beobachtung (nicht geändert):** Derselbe Fehler unsichtbarer Kontrollkästchen steckt in `verwaltung_bestellungen.py`, `verwaltung_produktion.py` und `verwaltung_stammdaten.py`.

## Shop-Weiterentwicklung, Phase 1: sichere Bestellübertragung (28.12.2026, Freigabe des Betreibers für den Entwicklungszweig)
Zweig `dev/phase1-bestelluebertragung-2026-12-28` (aufbauend auf `fix/bestellabgleich-serverstabilitaet-2026-12-21`, `f356911`). Vier Schwachstellen im Bestellabgleich behoben (`docs/CHANGELOG.md`). Mailflut-Korrektur geprüft und bewusst nicht übernommen. **Nicht freigegeben, nicht eingespielt, Plugin nicht installiert.** **Offen:** 1. Erledigt: Produktivstand ist `f356911`, also genau die Grundlage dieses Zweigs. 2. Erledigt: Feldnamen und Status im Code der Webseite gelesen, Stornierungen und Nachbauen angepasst, doppelte Übertragung geklärt (`docs/BESTELLABGLEICH.md`). 3. Erledigt: Snippets, Reservierungsmodul und Plugin 1.0.3 in echtem WordPress auf der Testkopie geprüft (`docs/TESTPROTOKOLL.md`). 4. Wiederherstellung und Rückweg vor dem Einspielen proben.

## Bestellabgleich und Serverstabilität (21.12.2026, Auftrag des Betreibers)
Zweig `fix/bestellabgleich-serverstabilitaet-2026-12-21` (aufbauend auf `test/sperrkalender-2026-12-18`, enthält die Speicherkorrektur der Sicherung `0b644e9`). Fehlende Bestellungen: Ursache 3-Stunden-Fenster der Webseite, Sperre während der Sicherung, 512-KB-Grenze – behoben durch Abgleich, Plugin, Puffer (`docs/BESTELLABGLEICH.md`). Serverausfälle: Speicherfresser im Code behoben und gemessen, Wächter und Diagnose ergänzt; **die tatsächliche Ursache ist ohne Serverprotokolle nicht nachgewiesen** (`docs/SERVERSTABILITAET_2026-12-21.md`). **Offen:** 1. Betreiber führt den Diagnosebefehl aus. 2. Mailflut-Korrektur `97c35cc` ist in diesem Zweig nicht enthalten (Konflikte beim Zusammenführen). 3. Plugin nur im Prüfstand getestet. 4. Vorbestehende Testfehler (siehe Testprotokoll) sind nicht Teil dieses Auftrags. **Nicht freigegeben, nicht eingespielt.**

## Automatischer Mailabruf (17.12.2026, Wunsch des Betreibers)
Zweig `mail-automatik` (aufbauend auf `design-manufaktur-premium`): Kundenpostfach wird alle 15 Minuten automatisch abgerufen, Anzeige auf *Kundenaufträge → E-Mails*. Getestet mit simulierten Postfächern (`docs/TESTPROTOKOLL.md`), **nicht freigegeben, nicht eingespielt**. Auf Wunsch des Betreibers ergänzt: Seite *Einstellungen → Mailkonten* (welches Konto für Kundenmails, Antworten, Lieferantenrechnungen), der automatische Abruf holt alle zugeordneten Postfächer. Ohne gespeicherte Auswahl bleibt alles wie bisher. Danach auf Wunsch umgebaut: jede verschickte Mail mit Von und An (Kundenkommunikation, Tagesmail, Zeiten-Export, Monatserinnerung, Beleg anfordern). Offene Beobachtung: `ap13test_web.py` A16 (Direktlink `/admin/auftrag` leitet um statt 404/403 zu unterscheiden) schlägt schon auf `901dfe4` fehl.

## UX- und Bedienungsoptimierung (16.12.2026, Zusatzauftrag, aktuell)
Teilweise umgesetzt (Navigation, Übersicht, Standort, Kundenauftrags-Filter, Formularschutz); offen: §9 Rezept-Assistent, §10 Inventur-Schnellerfassung, §12 Kalender-Agenda, §13 Buchhaltungs-Ablauf, Prüfung auf echten Apple-Geräten. Siehe `docs/UX_KONZEPT.md`.

## Suchoptimierung (16.12.2026, Zusatzauftrag)
Umgesetzt und getestet (siehe `docs/SUCHE.md`, `docs/TESTPROTOKOLL.md`). Offen: Prüfung auf echten iPhones/iPads/Safari durch den Betreiber; keine Einspielung ohne Freigabe.

## Designüberarbeitung „Manufaktur Premium“ (16.12.2026, aktuell)

Zweig `design-manufaktur-premium` (aufbauend auf `ap13-abschluss` mit der Fehlerkorrektur `30af2f5`). **Nichts eingespielt, keine Datenbankänderung.** Beschreibung: `docs/DESIGNSYSTEM.md`, Änderungen: `docs/CHANGELOG.md`, Tests: `docs/TESTPROTOKOLL.md`. Einspielen erst nach unabhängiger Prüfung und gesonderter Freigabe, Rückweg `update.sh zurueck`.

**Bestandsaufnahme (Phase A):** CSS bestand aus drei übereinanderliegenden Farbschichten in `style.css` (über 440 feste Farbwerte) und einer zweiten Gestaltung in `design.css` (anthrazit/beige); die Schriften Montserrat/Barlow wurden nur im öffentlichen Shop geladen, die Verwaltung nutzte Systemschrift; Menüpunkte Produktion/Personal/Aufgaben hatten keine Symbole; Kontrollkästchen waren nur durch einen Einzelfall-Fix sichtbar. Alle sind im Designsystem vereinheitlicht. Offene Beobachtung: Calder-Schrift liegt nicht vor (Ersatzschrift dokumentiert); das Original-Logo hat dunkle Schrift und liegt deshalb unverändert auf einer weißen Tafel in der Bordeaux-Leiste.

**Offen für den Betreiber:** Prüfung auf echten Geräten (Safari, iPhone, iPad, echter Push); `werkzeuge/vapid_pruefen.py` auf dem Server ausführen; Entscheidung über das Einspielen.

## Abschlussauftrag vom 14.12.2026 – direktes Produktivupdate (aktuell)

**Fehlerkorrektur 14.12.2026 (Kontrollkästchen, Push `VapidPkHashMismatch`):** erledigt im Zweig `ap13-abschluss`, nichts eingespielt, Details im CHANGELOG/TESTPROTOKOLL. Offen/Beobachtung: Geräteliste auf dem iPhone schneidet Knöpfe ab (Layout, nicht beauftragt). Echte Geräteprüfung (Safari, iPhone, iPad, echter Push) steht aus.

Entscheidung des Betreibers: **kein Testserver, keine dauerhafte Testinstanz, keine Subdomain, keine zusätzliche Software, keine weiteren Arbeitspakete.** Aktualisiert wird
das bestehende System unter `bestellung.opapeters.de`, **erst nach gesonderter Freigabe** und erfolgreicher Sicherungs-, Wiederherstellungs- und Migrationsprüfung.

* **Erledigt (Entwicklungszweig `ap13-abschluss`, nichts eingespielt):** (1) `update.sh` neu geschrieben (freigegebener 40-stelliger Commit statt `git pull`, feste
  Paketversionen `requirements.lock`, nicht als root, verschlüsselte Datensicherung + Wiederherstellungsprobe, getrenntes Schlüsselpaket, Migrationsprobe an temporärer
  Kopie ohne Netz, automatische Funktionsprüfung, automatischer Rückweg); (2) **Lücke gefunden und geschlossen:** schreibende Zugriffe eingeschränkter Konten auf fremde
  Standorte (vorher nur Lesezugriffe gefiltert); (3) Rückroll-Schutz: ältere Stände ignorieren die Standortzuordnung – beim Rückschritt werden betroffene Konten gesperrt;
  (4) rein lesende Server-Bestandsaufnahme `werkzeuge/server_pruefung.sh`; (5) `docs/EINSPIELPLAN.md`.
* **Offen / nächster Schritt:** Betreiber führt die Bestandsaufnahme aus (Schritt 1 des Einspielplans) und schickt den Bericht; danach `pruefen`; danach seine Freigabe.
* **Nicht möglich von hier:** SSH auf den Server (Port 22 gesperrt) – alle Serverbefehle führt der Betreiber aus.

## Status der Arbeitspakete

| Paket | Status | Bemerkung |
|---|---|---|
| AP01 Bestandsaufnahme und technische Architektur | **abgenommen** 08.12.2026 | Ergebnisse in `AP01_BESTANDSAUFNAHME.md`, `ARCHITEKTUR.md`, `TESTPROTOKOLL.md` |
| AP02 Unternehmen, Rechte, Sicherheit, Sicherung | **bedingt abgenommen** 08.12.2026 | Korrekturen erledigt (T-15). Die praktischen Serverprüfungen bleiben verbindlich offen und sind vor jeder produktiven Veröffentlichung zu erledigen |
| AP03 Design, Navigation, Dashboards | **bedingt abgenommen** 09.12.2026 | Calder-Schrift fehlt weiterhin (Z7), Ersatzschrift aktiv; Geräteprüfung später in der Testumgebung |
| AP04 Artikel- und Lieferantenstammdaten | **bedingt abgenommen** | Offen: praktische Prüfung mit echten Daten in der Testumgebung, Bestätigung der geratenen Gebindegrößen |
| AP05 Interne Warenbestellungen | **bedingt abgenommen** | Tests siehe TESTPROTOKOLL |
| AP06 Öffentlicher Onlineshop | **bedingt abgenommen** (Branch `ap06-onlineshop`) | Shop bleibt ausgeschaltet. Offen: WordPress-Reservierungsplugin (Z3), praktische Prüfung auf dem Server |
| AP07 Kundenaufträge, Abholung, E-Mail | **bedingt abgenommen** (Branch `ap07-kundenverwaltung`); Nachbesserungen erledigt | Offen: echte STRATO-IMAP/SMTP-Anbindung (Z4), Verhalten des STRATO-Gesendet-Ordners |
| AP08 Produktionsplanung und Kalender | **bedingt abgenommen nach Nachbesserung** (Branch `ap08-nachbesserung`: Datensicherung, Zusammenführung der Produktionssysteme, Produktionsrolle, Rückgaben) | Tests siehe TESTPROTOKOLL T-2026-12-12-AP08; Übernahme vorhandener Aufträge nur nach Vorschau und Freigabe; nichts veröffentlicht |
| AP09 Rezepturen, Kalkulation, Inventur | **bedingt abgenommen**, Nachbesserungen erledigt 12.12.2026 (Branch `ap09-kalkulation-inventur`) | Tests siehe TESTPROTOKOLL T-2026-12-12-AP09. Offen: echte STRATO-Anbindung für den Rechnungsimport (Z4), Texterkennung für Scans nur mit lokal installiertem `tesseract`, praktische Prüfung mit echten Rechnungen und Tablets |
| AP10 Buchhaltung und Steuerberaterexport | **am 29.12.2026 auf Auftrag des Betreibers entfernt**; zuvor bedingt abgenommen (Nachbesserungen erledigt) (Branch `ap10-buchhaltungsassistent`) | Tests siehe TESTPROTOKOLL T-2026-12-12-AP10. Offen: echte STRATO-Anbindung und Lieferantenportal (Z4), praktische Prüfung mit echten Kontoauszügen, Mandantenbindung ist zentral (eine Buchhaltung = ein Unternehmen) |
| AP11 Personal, Zeit, Urlaub, Lohnvorbereitung | **zur Abnahme** (Branch `ap11-personalverwaltung`) | Tests siehe TESTPROTOKOLL T-2026-12-12-AP11. Fachliche Annahmen in `AP11_BERECHNUNGSANNAHMEN.md` – **nicht verbindlich, mit dem Steuerberater zu klären** (Feiertage, Urlaubs-/Krankheitsentgelt, anteiliger Urlaub). Offen: praktische Prüfung mit echten Mitarbeitern und Geräten in der Testumgebung |
| AP12 Suche, Benachrichtigungen, Push | **zur Abnahme** (Branch `ap12-suche-benachrichtigungen`) | Tests T-2026-12-14-AP12. Offen: echtes Push auf Geräten und VAPID-Schlüssel, Serverprüfung. Siehe `AP12_ABSCHLUSS.md` |
| AP13 Gesamttests, Performance, Produktivbetrieb | **in Arbeit / zur Abnahme** (Branch `ap13-abschluss`, Fortsetzung in `design-manufaktur-premium`) | Abschlussbericht, Anforderungsmatrix, Go-Live-Plan (`AP13_ABSCHLUSS.md`), Einspielplan und `opa-update` (`EINSPIELPLAN.md`). Zusatzaufträge 16.12.2026: Design „Manufaktur Premium“, Suche, Bedienung, PIN-Anzeige, Auftragsakte. Offen: Geräteprüfung, Wiederherstellung auf dem Server, externe Sicherung, Mail- und Push-Zugänge, WordPress, Steuerberater-Prüfliste – siehe `AP13_ABSCHLUSS.md` Abschnitte 9 und 10 |

---

## Verbindlich offen bis zur produktiven Veröffentlichung (bedingte Abnahme AP02)

Diese Punkte sind **nicht erledigt**, auch wenn Programmteile dafür vorbereitet
sind. Sie müssen tatsächlich ausgeführt werden, bevor irgendetwas veröffentlicht wird.

| Nr. | Aufgabe | Zuständig |
|---|---|---|
| O-1 | geschützte Testumgebung auf dem STRATO-Server einrichten (B-1) | Betreiber, mit Anleitung |
| O-2 | Zwei-Faktor-Anmeldung praktisch mit einer Authenticator-App testen | Betreiber |
| O-3 | vertrauenswürdige Geräte praktisch im Browser testen | Betreiber |
| O-4 | externe Datensicherung einrichten und eine Sicherung dorthin prüfen | Betreiber |
| O-5 | vollständige Wiederherstellung einschließlich Programmstart und Funktionstests | Betreiber/Entwicklung |
| O-6 | alte Zugangsdaten sicher austauschen (`ZUGANGSDATEN.md`) | Betreiber |
| O-7 | vollständige Mandantentrennung (213 Abfragen, B-5); Anlage weiterer Unternehmen **bleibt gesperrt**, verwaltet wird nur OPA PETERS Eis mit Schwarzenbek und Büchen | AP03 bis AP11 |
| O-8 | Schutz vor versehentlich doppelt abgesendeten Bestellungen | **erledigt in AP05** (Test L7, B6a–g) |
| O-9 | geschützte Mitarbeiterdaten: Löhne sind ab AP11 verschlüsselt (`personal.key`, nicht in der Sicherung – **getrennt sichern!**); die Übernahme muss auf dem Server noch ausgeführt und kontrolliert werden; alte `settings_*.json`-Kopien von `update.sh` enthalten noch Klartextlöhne (`werkzeuge/personaldaten_pruefen.py`) | AP11 (Code erledigt, Betrieb offen) |

**Herkunft der Testdaten (Klarstellung).** Im Abschlussbericht zu AP02 war von
einer „echten Produktivdatenkopie“ die Rede. Das war falsch. Es gab nie eine
Kopie von Produktivdaten in der Entwicklungsumgebung: alle Tests liefen gegen
künstliche Daten, die `werkzeuge/lasttest.py` bzw. `werkzeuge/testdaten.py`
erzeugt. Sie lagen nur im Verzeichnis `/tmp` der Entwicklungsumgebung, nie im
Repository, und werden mit der Umgebung verworfen. Für weitere Entwicklung
gelten künstliche Testdaten als Regelfall (`testumgebung.sh kuenstlich`); die
anonymisierte Produktivkopie (`testumgebung.sh daten`) nur, wenn es fachlich
nötig ist und nur auf dem Server.

---

## AP03 – Ergänzungen der bedingten Abnahme (verbindlich)

Abnahme AP03: bedingt, Designprüfung auf den Geräten des Betreibers später in der Testumgebung. Alle früheren Sicherheitsanforderungen bleiben bestehen.

| Nr | Vorgabe | Stand im Programm (geprüft am 08.12.2026) | Zuordnung |
|---|---|---|---|
| E-1 | **Calder** bleibt die gewünschte Schrift; Barlow Condensed ist nur vorläufiger Ersatz | Ersatzschrift aktiv, Calder-Datei fehlt (Z7) | offen bis Schriftdatei und Lizenz vorliegen; dann nur `design.css` ändern |
| E-2 | Tagesaufgabe abschließen nur mit **persönlicher PIN** | **fehlt.** Heute wählt man einen Namen aus einer Liste (`handle_cockpit_task_state`); persönliche PINs gibt es noch nicht, nur die Standort-PIN | **AP11** (Mitarbeiter mit PIN, gehasht) – die Aufgabenerledigung wird dort umgestellt |
| E-3 | Mitarbeiter, Standort, Zeitpunkt der Erledigung speichern | **teilweise:** Name, Standort und Zeit stehen in `cockpit_item_states` (`completed_by`, `location_id`, `updated_at`); die Zeit ist Text in Anzeigeform, der Name nicht an eine Person gebunden | **AP11** (feste Personen-Kennung, Zeitpunkt maschinenlesbar in `Europe/Berlin`) |
| E-4 | Monatliche Aufgabenstatistik je Mitarbeiter | **fehlt** | **AP11** (nach E-2/E-3), Anzeige im Admin |
| E-5 | Standort-Bestellsuche berücksichtigt **spätestens mit AP07** alle relevanten Kundenbestellungen auch außerhalb des aktuellen Tages | heute nur eigene interne Bestellungen und Tagesabholungen | **AP07** (verbindlich) |
| E-6 | Standortpersonal sieht keine Einkaufspreise, Gehälter, Verwaltungsdaten | in AP03 geprüft: kein Zugriff auf Verwaltungsseiten, Bestellsuche ohne Händler und Preise. In AP04 zusätzlich: Einkaufspreise nur für berechtigte Verwaltungsbenutzer | dauerhaft; Test in jedem Paket |

## Blocker

| Nr. | Blocker | Blockiert | Was gebraucht wird |
|---|---|---|---|
| ~~B-1~~ | **Ersetzt durch Entscheidung des Betreibers vom 14.12.2026: kein Testserver.** Stattdessen prüft `opa-update` vor dem Umschalten (Sicherung, Wiederherstellungsprobe, Migrationsprobe, automatischer Rückweg). Ursprünglich: Testinstanz auf dem Server noch nicht eingerichtet. Grundsätzlich zugestimmt (FB5); das Skript `testumgebung.sh` liegt vor und ist geprüft. | das Einspielen von AP02 in den Produktivbetrieb | der Betreiber führt `sudo ./testumgebung.sh einrichten` aus. Kosten: keine. Schritte im Bericht. |
| ~~B-2~~ | ~~Zuordnung Standort ↔ Unternehmen ungeklärt~~ | – | **erledigt** durch FB1: alle Bestandsdaten gehören zu OPA PETERS Eis, Standorte Schwarzenbek und Büchen |
| **B-5** | **213 Abfragen in den Altmodulen filtern noch nicht nach Unternehmen.** Solange nur ein Unternehmen besteht, kann daraus nichts austreten; das Anlegen eines zweiten Unternehmens ist deshalb im Programm gesperrt. | ein zweites Unternehmen (FB3) | wird in AP03 bis AP11 abgebaut, wenn die Module ohnehin angefasst werden. Die Zahl steht in der Verwaltung unter Unternehmen. |
| **B-6** | *(Stand 29.12.2026: Der Bereich Buchhaltung ist im Zweig `dev/buchhaltung-entfernen-2026-12-29` entfernt, der Blocker entfällt mit dessen Einspielen. Ein zweites Unternehmen bleibt trotzdem gesperrt: Der von Hand gestartete Bestellabgleich ist noch nicht an OPA PETERS Eis gebunden, siehe `mandanten.OFFENE_LUECKEN`, und die ausdrückliche Freigabe fehlt.)* Ursprünglich: **VERBINDLICHER FREIGABEBLOCKER – Mandantentrennung der Buchhaltung ist NICHT umgesetzt.** Die Buchhaltung gehört genau einem Unternehmen und ist für alle anderen nur zentral gesperrt (Sperre vor jeder Seite, jedem Download, Export und Hintergrundlauf). Es gibt keine getrennte Buchhaltung je Unternehmen und keinen Filter in den Abfragen. Das ist **keine erledigte Mandantentrennung**. | die Freischaltung jedes weiteren Unternehmens (Entscheidung des Betreibers vom 12.12.2026) | vollständige Umsetzung vor der Freischaltung: entweder je Unternehmen eine eigene Buchhaltungsdatei oder `unternehmen_id` in allen Abfragen, jeweils mit Tests der Trennung (Seiten, Downloads, Exporte, Sicherung). Zuständig: Mandantenfreigabe, spätestens AP13. |
| **B-3** | **Kein Zugang zu WordPress/WooCommerce** | AP06 vollständig | Administrator-Zugang oder eine Liste der aktiven Plugins und Produkttypen (Z3) |
| **B-4** | **Keine Mailzugänge** | Echtbetrieb von AP07, AP09, AP10 | Einrichtung auf dem Server als Umgebungsvariablen – nicht im Chat (Z4) |

Vollständige Liste der fehlenden Zugänge: `AP01_BESTANDSAUFNAHME.md` Abschnitt 8.

---

## Erledigt

### 08.12.2026 – AP03: Firmendesign und Benutzeroberfläche

Umgesetzt auf `ap03-design`: neues Design, Seitenmenü, Standortfilter, Glocke, Profil, Standortbereich mit Tagesübersicht und Bestellsuche, Kennzahlen offener Vorgänge, Mandantenfilter für `cockpit_item_states` und `cockpit_messages`. Tests siehe `TESTPROTOKOLL.md` T-2026-12-08-16 (16/16, dazu alle früheren Tests grün). Nicht umgesetzt, weil anderen Paketen zugeordnet: Suche und Benachrichtigungen mit Inhalt (AP12). Suchfeld und Unternehmenswahl sind sichtbar, aber gesperrt und beschriftet. Beobachtung: Bestellseite braucht bei 2000 gleichzeitig offenen Bestellungen ≈ 3 s (schon vorher so) → AP05.

### 08.12.2026 – AP02: Unternehmen, Rechte, Sicherheit, Datensicherung

**Branch `ap02-fundament`, nicht eingespielt.**

**Datensicherung** (höchste Priorität nach FB6)
- Beide Datenbanken werden konsistent über `VACUUM INTO` gesichert, nicht
  kopiert; dazu Einstellungen, Dokumente, Bilder und die Namen der nötigen
  Umgebungsvariablen
- Täglich automatisch, dazu manuell per Knopfdruck, Historie mit Fehlermeldung
- Verschlüsselter Download mit einem Kennwort, das der Betreiber vergibt und
  das nirgends gespeichert wird
- **Wiederherstellung geprüft**: Rückspielen in ein Prüfverzeichnis mit
  Vergleich der Zeilenzahlen je Tabelle – getestet und bestanden
- Zweiter Ort außerhalb des Servers vorbereitet, über `SICHERUNG_EXTERN`;
  kein kostenpflichtiger Anbieter
- Der Schlüssel der Portal-Zugangsdaten liegt **nie** im Sicherungspaket und
  wird getrennt gesichert

**Sicherheit** – 10 der 12 Befunde aus AP01 behoben (S1 bis S8, S12, dazu die
Sitzungsverwaltung). Offen: S9 (Löhne, kommt mit AP11), S11 (auf dem Server zu prüfen). S10 ist erst mit den Korrekturen vom 08.12.2026 tatsächlich behoben

**Mehrbenutzerbetrieb** – umgestellt, Nutzen aber noch nicht belegt. Die
blockierende Eigenschaft ist beseitigt (`ThreadingHTTPServer`, WAL, eine
Verbindung je Anfrage). Bei schnellen Seiten bringt das keinen messbaren
Vorteil; der Schaden lag bei langen Vorgängen, und so einer ließ sich auf
einer leeren Testinstanz nicht erzeugen. **Die Messwerte aus AP01 waren
falsch** – der Messaufbau hat sich selbst ausgebremst. Richtigstellung in
`TESTPROTOKOLL.md`, T-2026-12-08-04 und -09.

**Unternehmen** – Tabelle angelegt, OPA PETERS Eis als Unternehmen 1, alle
Bestandsdaten und Standorte zugeordnet, `unternehmen_id` additiv an 39
Tabellen, Anlegen weiterer Unternehmen im Adminbereich vorbereitet und bis
zum Abschluss der Umstellung gesperrt

**Benutzer und Rollen** – persönliche Konten mit sechs Rollen und 15 Rechten,
Abweichungen je Person, Zwei-Faktor-Anmeldung, Wiederherstellungscodes,
vertrauenswürdige Geräte, Geräteverwaltung für die Standort-Tablets,
Sitzungsübersicht mit Widerruf, Änderungsprotokoll

**Testbetrieb** – `testumgebung.sh` für die geschützte Instanz auf dem Server;
im Testbetrieb kein Mailversand, kein Push, Hinweisband in der Oberfläche

**Bestandsschutz** – mit dem alten Stand Daten angelegt, dann mit dem neuen
Stand gestartet: keine Zeile verloren, bisherige Passwörter und die Admin-PIN
funktionieren weiter und werden still auf das sichere Verfahren umgestellt

**Tests** – 5 Testläufe, 98 Einzelprüfungen bestanden (T-2026-12-08-06 bis
-10), dazu eine verworfene Messung aus AP01 richtiggestellt. Nicht geprüft:
Einrichtung auf dem echten Server, Wiederherstellung mit echten Datenmengen,
Zwei-Faktor auf einem echten Handy, Nutzen des parallelen Betriebs

**Neuer Code**: 2.915 Zeilen in sechs neuen Dateien, 830 Zeilen Änderung in
`app.py`. Keine neue Abhängigkeit – `cryptography` war schon vorhanden.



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
- Ist/Soll-Matrix über alle Anforderungen: 130 bewertete Zeilen – 29 vorhanden,
  50 teilweise, 47 fehlen, 4 nicht prüfbar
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
- Lastprobe: Messung verworfen, der Aufbau war falsch. Richtigstellung in
  `TESTPROTOKOLL.md`, T-2026-12-08-04. Dass `HTTPServer` Anfragen nacheinander
  abarbeitet, bleibt als Codebefund richtig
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

## AP04 – Stand (Stammdaten)

Umgesetzt: zentrale Artikelseite je Unternehmen (`/admin/artikel`), Lieferantenseite, Prüfliste; mehrere Bezugsquellen je Artikel mit eigener Nummer, Gebinde, Bestelleinheit und Preis; zentrale Einheitenumrechnung mit Dezimalrechnung (kg und l nie ohne Dichte); lückenloser Preisverlauf (alt, neu, Zeit, Benutzer, Lieferant, Gebinde, Herkunft); Übernahme des Altbestands ohne Verlust und wiederholbar; verwendete Artikel werden nur deaktiviert; Doppelschutz; Einkaufspreise nur mit Recht `einkaufspreise.sehen`; alle AP04-Abfragen mit `unternehmen_id` (Mandantenliste: AP04 = 0 offen).

Nicht gebaut (bewusst): automatische Rechnungserkennung (AP09, nur die Grundlage: Feld `herkunft`, `beleg_bezug` im Preisverlauf); automatische Änderung von Verkaufspreisen (gibt es nicht).

Neue Beobachtungen (nicht nebenbei geändert):
- `categories.name` ist global eindeutig – vor einem zweiten Unternehmen ist eine nicht-additive Änderung nötig (Freigabe erforderlich).
- Ältere Verwaltungsseiten außerhalb der Preisseiten prüfen noch kein Einzelrecht (AP02/AP13).
- Kein eingebauter Rollentyp hat `sortiment.verwalten` ohne `einkaufspreise.sehen`; die Preisverbergung in der Seite ist per Einzeltest belegt.
- Die Buchhaltungstabelle `lieferanten` ist nur eine Zuordnung und noch nicht mit den Stammlieferanten verbunden (AP10).
- Doppelabsenden von Bestellungen weiter ungeschützt (AP05-5).

## AP04 – Nachbesserungen zur bedingten Abnahme (12.12.2026)

| Nr. | Punkt | Stand |
|---|---|---|
| N-1 | Bevorzugte Bezugsquelle je Artikel; Methoden bevorzugt (Standard) / günstigster vergleichbarer / manuell; Anzeige „was und warum“; Alternativen nur als Hinweis; Altbestand wird nicht überschrieben (Methode „übernommen“ mit Prüflisteneintrag) | erledigt, getestet (K1–K3c) |
| N-2 | Eindeutige Artikelzuordnung: Lieferantennummer eines anderen Artikels wird nicht mehr umgehängt (Fehler mit Hinweis); Zusammenführen behält unterschiedliche Gebinde/Nummern desselben Lieferanten | erledigt, getestet (K4, K5) |
| N-3 | Fehlende Preise: ohne gültige aktive Quelle wird der Kalkulationspreis geleert und begründet, Rezepte werden gekennzeichnet, Verlauf bleibt | erledigt, getestet (K6–K6d) |
| N-4 | Warengruppen systemweit eindeutig und ältere Seiten ohne Einzelrecht: verbindliche Übersicht mit Zuständigkeiten | `docs/RECHTEPRUEFUNG.md` |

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
| B11 | Löhne stehen weiter im Klartext in `settings.json` | Befund S9, noch offen | AP11, wenn die Mitarbeiterdaten in die Datenbank wandern |
| B13 | Nutzen des parallelen Betriebs ist nicht belegt | braucht echte Datenmengen oder ein eingerichtetes Postfach | in AP13, oder früher sobald Z4/Z5 vorliegen |
| B12 | `app.py` ist trotz AP02 weiter gewachsen (neue Adressen und Handler) | die neuen Bereiche liegen in eigenen Dateien, der Verteiler bleibt in `app.py` | wird in den folgenden Paketen weiter entflochten |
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
| 08.12.2026 | AP01 | Masterauftrag übernommen, Bestandsaufnahme, Ist/Soll-Matrix, Zielarchitektur, Migrations- und Sicherungsplan, 5 Testläufe mit 46 Prüfungen | `5a96ff3` |
| 08.12.2026 | AP02 | Datensicherung mit geprüfter Wiederherstellung, 10 Sicherheitsbefunde behoben, paralleler Betrieb, Mandantenschicht, Benutzer und Rollen, Testbetrieb; 5 Testläufe mit 98 Prüfungen; eine Messung aus AP01 richtiggestellt | Branch `ap02-fundament` |
| 08.12.2026 | AP03 | Firmendesign, Seitenmenü, Standortbereich, Mandantenfilter für Cockpit-Abfragen | Branch `ap03-design` |
| 12.12.2026 | AP04 | Artikel- und Lieferantenstammdaten mit Nachbesserungen | Branch `ap04-stammdaten` |
| 12.12.2026 | AP05 | Interne Warenbestellungen mit PIN, Doppelschutz, Einkaufslisten | Branch `ap05-bestellungen` |
| 12.12.2026 | AP06 | Öffentlicher Onlineshop (ausgeschaltet), Abholzeiten, Umstellungsplan | Branch `ap06-onlineshop` |
| 12.12.2026 | AP07 | Kunden- und Auftragsverwaltung, PIN-Abholung, Änderungswünsche, Mailbasis | Branch `ap07-kundenverwaltung` |
| 12.12.2026 | AP08 | Produktionsplanung und Kalender, Zusammenführung der Produktionssysteme | Branch `ap08-nachbesserung` |
| 12.12.2026 | AP09 | Rezepturen, Kalkulation, Rechnungserkennung, Inventur | Branch `ap09-kalkulation-inventur` |
| 12.12.2026 | AP10 | Buchhaltungsassistent und Steuerberaterexport | Branch `ap10-buchhaltungsassistent` |
| 14.12.2026 | AP11 | Personal, Zeiterfassung, Urlaub, Lohnvorbereitung, Nachbesserungen | Branch `ap11-personalverwaltung` |
| 14.12.2026 | AP12 | Globale Suche, Benachrichtigungen, Web-Push | Branch `ap12-suche-benachrichtigungen` |
| 14.12.2026 | AP13 | Gesamtprüfung, Standortrechte, neues `update.sh`, Einspielplan, Fehlerkorrektur Push | Branch `ap13-abschluss` |
| 16.12.2026 | AP13 | Design „Manufaktur Premium“, Suche, Bedienung, `opa-update`, PIN-Anzeige, Bestell-PIN in der Personalakte, Auftragsakte | Branch `design-manufaktur-premium` |
| 16.12.2026 | Doku | Fortschrittsseite auf den aktuellen Stand gebracht (nur Dokumentation) | Branch `design-manufaktur-premium` |

---

*Wird bei jedem Arbeitsschritt nachgeführt.*

---

## Nachbesserung AP02 – Stand 08.12.2026

| Punkt des Betreibers | Stand |
|---|---|
| 1 Liste der nicht mandantengeprüften Abfragen | erledigt – `docs/MANDANTEN_ABFRAGEN.md`, 213 Abfragen mit Datei, Funktion, Abfrage, Arbeitspaket und Bearbeitungsstand |
| 2 Sperre für ein zweites Unternehmen | erledigt – serverseitig, nur über eine Umgebungsvariable auf dem Server freischaltbar; Zähler **und** Freigabe müssen stimmen |
| 3 Standard-PIN, Notfallzugang, Ersteinrichtung | erledigt – keine eingebaute PIN mehr, Ersteinrichtung über Einmalschlüssel, Notfallzugang auf drei Rechte begrenzt und protokolliert |
| 4 Sicherungsprüfung und Wiederherstellungsplan | erledigt – 14 Kontrollen, `docs/WIEDERHERSTELLUNG.md` |
| 5 Testumgebung | erledigt im Zweig; die Einrichtung auf dem Server steht noch aus (nur der Betreiber kann sie ausführen) |
| 6 Mehrbenutzertests | erledigt – `werkzeuge/lasttest.py`, 10 Proben, Protokoll T-11 |
| 7 Rückrollen abgesichert | erledigt – T-13 |
| 8 Anleitung Zugangsdaten | erledigt – `docs/ZUGANGSDATEN.md` |

### Was nur der Betreiber tun kann

| Nr | Was | Warum ich es nicht kann |
|---|---|---|
| B-6 | Testumgebung auf dem STRATO-Server einrichten | kein Serverzugang |
| B-7 | Schlüsselpaket herunterladen und außerhalb des Servers ablegen | kein Zugang zur laufenden Verwaltung |
| B-8 | Externe Datensicherung einrichten | kein Serverzugang, keine Entscheidung über den Ablageort |
| B-9 | Zugangsdaten austauschen nach `docs/ZUGANGSDATEN.md` | die Geheimnisse liegen beim Betreiber, und das ist richtig so |
| B-10 | Wiederherstellung einmal praktisch durchspielen | kein Serverzugang |

### Beobachtungen für später

| Nr | Beobachtung | Zuständig |
|---|---|---|
| B14 | Doppelte Bestellung aus zwei gleichzeitigen Absenden wird nicht verhindert (T-11, L7) | AP05 |
| B15 | Löhne stehen weiterhin im Klartext in `settings.json` (Befund S9) | AP11 |
| B16 | 213 Abfragen ohne Mandantenbezug, verteilt auf AP03 bis AP12; davon 122 in der Buchhaltung | je Arbeitspaket |


---

## AP05 – Stand 12.12.2026 (zur Abnahme)

Umgesetzt auf `ap05-bestellungen`: PIN-Bestellung, Tagesmarkierung, bewusste Wiederholung, serverseitiger Doppelschutz, Übersicht & Quellen, Einkaufslisten mit Kostenschätzung, Standortlisten (PDF), PIN-Verwaltung, schnellere Bestellliste.

**Entscheidungen, die der Betreiber kennen muss**
- **Übergangsmodus:** Solange noch keine einzige PIN vergeben ist, tragen die Standorte wie bisher ihren Namen ein. Sobald die erste PIN existiert, braucht jede Bestellung eine PIN – erst allen Bestellenden eine PIN geben.
- PINs sind 4–6 Ziffern, ohne Zahlenreihen und gleiche Ziffern, nie doppelt vergeben. Wird eine Person im Team umbenannt, geht ihre PIN verloren und muss neu vergeben werden.
- Der Warenkorb-Zwischenspeicher (`cart_drafts`) hat als Schlüssel nur den Standort. Vor einem zweiten Unternehmen muss er um die Unternehmensnummer erweitert werden (Mandantenfähigkeit, AP02-Restpunkt).
- Der PDF-Download je Lieferant enthält keine Kosten (die Kosten stehen nur in der Verwaltungsansicht mit Preisrecht).

**Beobachtungen außerhalb des Pakets (nicht geändert):** Die Einkaufsliste lädt etwas mehr Daten (507 statt 405 KB), weil mehr Angaben je Artikel dazukamen. Alle offenen AP02-Punkte (STRATO-Testumgebung, praktischer 2FA-Test, externe Sicherung, vollständige Wiederherstellung, Tausch alter Zugangsdaten, vollständige Mandantentrennung, geschützte Personaldaten) bleiben bestehen.


## AP05-Nachbesserungen – 12.12.2026
Umgesetzt (siehe CHANGELOG und TESTPROTOKOLL T-2026-12-12-AP05b): Personenkennung, PIN-Pflicht, APP_SECRET-Erkennung, Lieferanten-PDF mit Kosten, Packliste, Warenkorb nach Unternehmen/Standort. **Wichtig für den Betrieb:** Ein Wechsel von APP_SECRET macht alle Bestell-PINs ungültig (die PIN-Seite zeigt das an, Neuvergabe nötig). Dasselbe gilt für Sicherungskennwörter nicht – diese sind unabhängig.


---

## AP06 – Nachbesserung 12.12.2026

Bedingt abgenommen; Korrekturen umgesetzt (siehe CHANGELOG). Offen: Plugin-Dateien/Reservierungen von WordPress (`docs/ANLEITUNG_WORDPRESS_EXPORT.md`), Umstellung nach `docs/AP06_UMSTELLUNGSPLAN_BUCHUNG.md`. Shop bleibt deaktiviert.

## AP06 – Stand 12.12.2026 (zur Abnahme)

Umgesetzt auf `ap06-onlineshop`: zentrale Produktverwaltung, öffentlicher Shop (`/shop`), serverseitige Preise/Rabatte/Termine, Mietgeräte-Reservierung ohne Überbuchung, Weitergabe in die Kundenbestellungen, Bot-Schutz. Details: CHANGELOG, TESTPROTOKOLL (T-2026-12-12-AP06), ARCHITEKTUR (AP06).

**Entscheidungen, die der Betreiber treffen oder kennen muss**
1. **Bilder:** Der Upload braucht das Paket Pillow (kostenlos, aber eine neue Abhängigkeit → Freigabe nötig). Ohne Pillow lassen sich Bilder über die Adresse einer Datei von `opapeters.de` (WordPress-Mediathek) eintragen.
2. **Zahlung:** nur „bei Abholung". Online-Zahlung ist nicht Teil von AP06 (Zahlungs-Plugins in WordPress sind deaktiviert).
3. **Rechtstexte:** Datenschutz-Kästchen und Link sind leer, bis der Betreiber den bestätigten Text einträgt (Regeln & Termine). Es wurde nichts erfunden.
4. **Mietgeräte:** Die Zentrale führt eigene Geräte. Der Bestand im WordPress-Reservierungs-Plugin ist nicht lesbar und wird nicht abgeglichen. **Solange beide Wege gleichzeitig offen sind, kann ein Gerät doppelt vergeben werden.** Lösung: Umschalten auf einen Weg oder gleichzeitige Handsperren.
5. **Ein Abholtag und -ort je Bestellung;** gemischter Warenkorb folgt dem längsten Vorlauf.
6. **Einbettung in WordPress:** nur als Link oder Rahmen vorbereitet; nichts an der Live-Seite geändert.

**Beobachtungen außerhalb des Pakets (nicht geändert):** `kb_bestellungen` hat keine Unternehmensspalte (Mandantentrennung, vor einem zweiten Unternehmen nötig). Kontaktformulare in WordPress haben eigenen Schutz, nicht geprüft. Offene AP02-Punkte bleiben.

**Nächster Schritt:** Abnahme AP06. AP07 erst nach ausdrücklicher Freigabe.

## AP07 – Kunden- und Auftragsverwaltung (12.12.2026)

Umgesetzt auf Zweig `ap07-kundenverwaltung`, zur Abnahme. Tests siehe TESTPROTOKOLL (T-2026-12-12-AP07). Offen: echte STRATO-Anbindung (Zugangsdatei nach `docs/ZUGANGSDATEN.md` Z4 einrichten, dann Test), Mail-Konten, Beobachtung außerhalb des Pakets: `lasttest`/`oberflaechentest` wiederholen. AP08 nicht begonnen – wartet auf Freigabe.



## AP09 – Rezepturen, Kalkulation, Rechnungserkennung, Inventur (12.12.2026)

Umgesetzt auf Zweig `ap09-kalkulation-inventur`, zur Abnahme. Tests siehe TESTPROTOKOLL (T-2026-12-12-AP09). Nichts veröffentlicht, keine produktive Migration, keine echten E-Mails, keine WordPress-Änderung, keine kostenpflichtigen Dienste. AP10 nicht begonnen.

Beobachtungen außerhalb des Pakets: Die alten Seiten `/admin/buchhaltung*` sind noch nicht rechtegebunden (AP10). Rechnungen als reine Bilder brauchen lokal `tesseract`/`pdftoppm`; ohne sie werden sie klar zur Handbearbeitung markiert, nie geraten.


## AP10 – Buchhaltungsassistent und Steuerberaterexport (12.12.2026)

Umgesetzt auf Zweig `ap10-buchhaltungsassistent`, zur Abnahme. Tests siehe TESTPROTOKOLL (T-2026-12-12-AP10). Nichts veröffentlicht, keine produktive Migration, keine echten E-Mails, kein Abruf echter Postfächer, keine WordPress-Änderung, keine kostenpflichtigen Dienste. AP11 nicht begonnen.

Offene Punkte / Beobachtungen außerhalb des Pakets:
- Die Buchhaltung gehört genau einem Unternehmen. Ein zweites Unternehmen bleibt gesperrt (zentrale Sperre, kein Zeilenfilter). Für mehrere Unternehmen braucht es eine Entscheidung (eigene Buchhaltungsdatei je Unternehmen oder Umbau auf `unternehmen_id` in allen Abfragen) – vor Freigabe weiterer Unternehmen.
- PDF-Kontoauszüge werden bewusst nicht gelesen (unzuverlässig); CAMT oder CSV der Bank verwenden.
- Aufbewahrung: Die Software löscht keine Belege und keine Bankdaten selbst. Gesetzliche Aufbewahrungsfristen und die steuerrechtliche Eignung (GoBD/DATEV) sind **nicht** geprüft und werden nicht behauptet; die Beurteilung liegt beim Steuerberater.

## AP12 – Globale Suche, Benachrichtigungszentrale, Push (14.12.2026)

Umgesetzt auf Zweig `ap12-suche-benachrichtigungen`, **zur Abnahme**. Details, Push-Anleitung, Serverbericht und die zentrale AP13-Freigabecheckliste: `docs/AP12_ABSCHLUSS.md`. Tests: `docs/TESTPROTOKOLL.md` (T-2026-12-14-AP12), `werkzeuge/ap12test_web.py` **106/106**, vollständige Regression grün.

Beobachtungen außerhalb des Pakets / Entscheidungen:
- Der alte Push-Rundruf mit Klartext ist abgeschafft (vertrauliche Inhalte, keine Rechteprüfung). Bitte bewusst bestätigen.
- VAPID-Schlüssel für echtes Push fehlen auf dem Server (Betreiber).
- Suche bei sehr großen Datenmengen (40.000 Indexeinträge): im Mittel 0,33 s, schlechteste 0,84 s im Test.
- Weitere Unternehmen bleiben gesperrt (B-6), Voraussetzungen in `AP12_ABSCHLUSS.md` §3.

## AP13 – Gesamtprüfung, Sicherheit, Go-Live-Vorbereitung (14.12.2026)

Zweig `ap13-abschluss`, **zur Abnahme**. Bericht, Anforderungsmatrix, Blocker, Go-Live-Plan, Messungen: `docs/AP13_ABSCHLUSS.md`; Anleitungen `docs/HANDBUECHER.md`, `docs/TECHNIK.md`.
- Behoben: Standort-Datensatzrechte (neu `zugriffsstandorte.py`), Push-Adressschutz und Kontenwechsel, einklappbare Handy-Einstellungen, **Sicherheitsbefunde F-2 (alte Seiten ohne Rechte, u. a. Datensicherungs-Download), F-3 (Sitzung abgeschalteter Konten), F-4 (Serverfehler bei manipulierter Kennung)**, Altdaten-Vergleich im Test.
- Offen: F-1 (Verwaltungslisten nicht nach Standort gefiltert), kein Serverzugang, WordPress-Reservierung und Vitrinenpreis (120 € vs. 280 €) ungeklärt, Mailzugang, Push-Schlüssel, Geräte-, Wiederherstellungstest auf dem Server, Mandantentrennung (weitere Unternehmen gesperrt).

## AP13 – letzte Nachbesserungen (14.12.2026)

- **Erledigt:** F-1 Standortfilter zentral (18/18); abgesicherte Entwicklungsinstanz und Update-Hilfsskript (nur auf dem Entwicklungsrechner geprobt); Seite *System* (Version, GitHub-Stand, Arbeitspaket, Betriebsart, letztes Update); sieben Ende-zu-Ende-Ketten (70/70); Rückroll-Nachweis (23/23); Mengentests wiederholt (Bestelltest 118/118, AP12 106/106); Anforderungsmatrix für alle 300 nummerierten Anforderungen; Schlüsselpaket um Push-Schlüssel und Mailzugang erweitert; externes Tagesbackup vorbereitet; Wiederherstellungsanleitung korrigiert (Datenbanken fehlten in 3.4).
- **Blockiert nur durch fehlenden Zugang/Entscheidung:** Einrichtung der Entwicklungsinstanz auf dem Server (Betreiber führt 4 Terminal-Befehle aus); externes Backup-Ziel; echte Mail-/Push-Tests; WordPress-Reservierung/Vitrinenpreise (Plugin-Export + Entscheidung); Gerätetests; Steuerberater-Prüfliste.
- **Verifiziert:** Direkte SSH-Verbindung von der Entwicklungsumgebung ist nicht möglich (Port 22 gesperrt, nur HTTPS) – deshalb Betreiber-Installation.
- **Beobachtungen außerhalb des Pakets (nicht geändert):** `update.sh` installiert Pakete als root ohne feste Versionen und zieht den ausgecheckten Zweig (siehe `TESTUMGEBUNG.md` Abschnitt 6); externe Sicherung über SSH/rclone hat keine Altersüberwachung.
- **Nächster Schritt:** Ihre Abnahme der Nachbesserungen; dann Einrichtung der Entwicklungsinstanz (Betreiber) und Browser-Test. Kein weiteres Arbeitspaket ohne Zustimmung.

- **16.12.2026:** Auftragsakte: Kundenaufträge, Änderungswünsche, Rechnungen und Mailverlauf in einem; Bearbeiten (Größen, Dekowünsche, Posten), Bestellung drucken. Auf Entwicklungszweig, noch nicht eingespielt. Offen: Zugang zum Kundenpostfach auf dem Server prüfen (Betreiber, siehe `docs/ZUGANGSDATEN.md` Z4).
- **16.12.2026:** Bestell-PIN zusätzlich in der Personalakte (anzeigen, setzen, löschen; dieselbe PIN, protokolliert). Auf Entwicklungszweig, noch nicht eingespielt.
- **16.12.2026:** PIN-Anzeige für die Verwaltung (verschlüsselt abgelegt, protokolliert). Einspielen erst nach Freigabe des Betreibers.

- **16.12.2026:** Update-Befehl `opa-update` (zwei Eingaben) mit Freigabe-Markierung; `origin`-Fehler nach dem ersten Update behoben. Die Markierung `freigabe` wird erst nach ausdrücklicher Freigabe gesetzt; das Einspielen macht der Betreiber selbst.
