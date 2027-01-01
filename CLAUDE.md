# CLAUDE.md – Verbindliche Entwicklungsregeln

**Maßgeblich ist `docs/MASTERAUFTRAG.md`** (Version 1.0 vom 08.12.2026). Diese
Datei fasst die Regeln kurz zusammen. Bei Abweichungen gilt immer der
Masterauftrag im Wortlaut.

**Zuerst lesen, bevor irgendetwas geändert wird:**

1. `CLAUDE.md` (diese Datei) – die Regeln in Kurzform
2. `docs/MASTERAUFTRAG.md` – **der verbindliche Auftrag im Wortlaut**
3. `docs/PFLICHTENHEFT.md` – alle Anforderungen mit Nummern
4. `docs/FAHRPLAN.md` – die 13 Arbeitspakete, Reihenfolge und Abnahme
5. `docs/FORTSCHRITT.md` – wo wir stehen, Blocker, nächster Schritt
6. `docs/ARCHITEKTUR.md` – Ist- und Zielarchitektur
7. `docs/AP01_BESTANDSAUFNAHME.md` – Ist/Soll-Matrix, Befunde, fehlende Zugänge

Für einen neuen Chat liegt der passende Einstiegstext im Masterauftrag unter
Abschnitt C3.

---

## 1. Worum es geht

**OPA PETERS Zentrale** – Weiterentwicklung des bestehenden Bestellsystems
„OP Bestellung" zu einer zentralen Unternehmenssoftware.

- Repository: `kim-ole-peters-source/opa-peters-bestellsystem`
- Produktivbetrieb: `https://bestellung.opapeters.de`
- Öffentliche Website: `https://www.opapeters.de` (WordPress)
- Hosting und E-Mail: STRATO
- Server: Code `/opt/opa-peters/app`, Daten `/var/lib/opa-peters`

Das System ist **im täglichen Einsatz**. Jeder Fehler kostet echte Arbeitszeit.

## 2. Nichts geht verloren

- Sämtliche vorhandenen Daten, Funktionen und Geschäftsprozesse bleiben
  erhalten, soweit Änderungen nicht ausdrücklich beauftragt sind.
- Kein zweites produktives System, keine parallele Software, kein Neubau ohne
  ausdrückliche Entscheidung.
- Vorhandene Module werden vor Änderungen analysiert, dann erweitert und
  vereinheitlicht. Keine doppelten Funktionen, keine parallele Datenpflege.
- Keine unbestellten Zusatzfunktionen.

## 3. Freigaben

Ohne ausdrückliche Freigabe des Betreibers nicht:

- produktiv veröffentlichen
- Daten oder Funktionen löschen
- nicht-additive Datenbankmigrationen ausführen
- kostenpflichtige Dienste oder zusätzliche laufende Kosten einführen
- ein weiteres Arbeitspaket beginnen

Die Freigabe eines Arbeitspakets ist **keine** Freigabe zur Veröffentlichung.

## 4. Datenbank

- Additive, versionierte Migrationen mit Integritätsprüfung. Nicht-additive
  Migrationen nur nach Begründung, Test, Sicherung und Freigabe.
- Doppelt ausführbar (idempotent), in Transaktionen, rückrollbar.
- Strukturänderungen richten sich beim Programmstart selbst ein.
- Keine stillen Datenverluste.
- Betriebliche Kalendertage in `Europe/Berlin`, inklusive Sommer-/Winterzeit.

## 5. Arbeitsweise

- Kleine, nachvollziehbare Änderungen in **Entwicklungsbranches**.
- Tests in einer geschützten Umgebung derselben Anwendung, mit synthetischen
  oder anonymisierten Daten – das ist keine zweite produktive Anwendung.
- Keine ungeprüften Änderungen auf dem Live-Server.
- Ein Arbeitspaket zur Zeit, in der Reihenfolge des Fahrplans.
- Beobachtungen außerhalb des Pakets nach `docs/FORTSCHRITT.md`, nicht
  nebenbei mitändern.

**Ausnahme Dokumentation:** Reine Dokumentationsänderungen gehen direkt auf
`main`, damit ein neuer Chat sie findet (Masterauftrag C3). Programmänderungen
gehen immer über einen Entwicklungsbranch.

## 6. Prüfung bei jedem Paket

Auswirkungen prüfen auf: Bestand, Datenbank, Schnittstellen, Sicherheit,
Datenschutz, Berechtigungen, Performance, mobile Bedienung, Kosten und
Rückrollfähigkeit.

Alle neuen Module setzen Mandanten- und Standortberechtigungen **serverseitig**
durch. Keine vertraulichen Daten in Browserantworten, Protokollen,
Benachrichtigungen oder Exporten für unberechtigte Nutzer.

## 7. Geheimnisse und Datensicherheit

- Zugangsdaten, PINs, Schlüssel ausschließlich in Umgebungsvariablen oder
  geschützten Dateien auf dem Server. Niemals im Repository.
- Keine produktiven Datenbanken, Einstellungen mit Geheimnissen, Personal- oder
  Kundendaten in Git.
- Geheimnisse nicht in Berichten ausgeben.
- Dass eine Datei nicht in Git liegt, schützt sie **nicht** vor Migrationen,
  fehlerhaften Schreibvorgängen oder Deployment-Skripten.
- Vor produktiven Änderungen: konsistente Sicherung, gesicherte Schlüssel,
  dokumentierter Wiederherstellungsplan, überprüfte Wiederherstellung, Freigabe.

## 8. Technik

Bevorzugt werden geeignete vorhandene Technologien. Neue Abhängigkeiten und
Architekturänderungen werden begründet und freigegeben. Zusätzliche laufende
Kosten und kostenpflichtige KI-Dienste nur nach Freigabe.

Heute: Python 3 mit Standardbibliothek, Webserver `http.server`, SQLite, keine
Build-Schritte. Die endgültige Zielarchitektur und mögliche Hosting-Änderungen
werden nach AP01 entschieden (Masterauftrag Abschnitt D) – diese Datei legt
also **keinen** dauerhaften Technologie-Stack fest.

Einheitliches OPA PETERS Firmendesign, optimiert für Computer, MacBook, iPhone,
iPad und Standort-Tablets.

## 8a. Wo was liegt (Stand nach AP09)

| Datei | Zuständig für |
|---|---|
| `app.py` | Verteiler der Adressen, Seiten der Altbereiche |
| `datenbank.py` | Verbindungen, WAL, Transaktionen, Migrationen, Zählstände |
| `sicherheit.py` | Sitzungen, Passwörter, CSRF, Fehlversuche, Zwei-Faktor, Geräte, Rollen, Änderungsprotokoll |
| `mandanten.py` | Unternehmen und Zuordnung |
| `stammdaten.py` | Einheiten, Einkaufspreise und Preisverlauf, Lieferanten, Übernahme des Altbestands |
| `verwaltung_stammdaten.py` | Seiten Artikel und Preise, Lieferanten, Prüfliste |
| `sicherung.py` | Datensicherung (immer verschlüsselt) und Wiederherstellung |
| `geheimnisse.py` | Stärkeprüfung für Notfallzugang und Sicherungskennwörter |
| `verwaltung_sicherheit.py` | die Verwaltungsseiten aus AP02 |
| `suchhilfe.py`, `static/suche.js` | **Suche**: ein Regelwerk (Teilwort, Umlaute, Tippfehler, Relevanz), SQL-Funktion `op_passt`, durchsuchbare Auswahl – kein `LIKE '%…%'` in neuem Code, Standard in `docs/SUCHE.md` |
| `navigation.py` | vier feste Knöpfe und „Mehr“ (Aufbau „Heute zuerst“): linke und untere Leiste, Reiterleiste, Mehr, Bereichsseiten, Standort-Kacheln und -Leiste – neue Seiten nur hier eintragen (`docs/UX_KONZEPT.md`) |
| `sammelbearbeitung.py`, `static/sammel.js` | **Sammelbearbeitung** aller Verwaltungslisten: ruft je Eintrag die vorhandene Einzelaktion auf. Neue Liste: Eintrag in `BEREICHE`, Zeilen mit `sb.zeile(...)`, einmal `sb.leiste(h, ...)`; keine eigenen Sammel-Schreibwege bauen |
| `static/bedienung.js` | Formularschutz (Doppelklick, ungespeicherte Änderungen, Entwurf), Zifferntastatur, Tabellen als Karten |
| `startseite.py` | Startseite „Heute“: Kalenderleiste, Abholungen und Herstellung des Tages, „Zu erledigen“ (nur lesend) |
| `static/design.css` | das gesamte Firmendesign (nach `style.css` geladen) |
| `mitarbeiter.py` | dauerhafte Personenkennung je Unternehmen – Grundlage für alle personenbezogenen Funktionen |
| `bestellwesen.py` | AP05: PIN, Tagesmarkierung, Doppelschutz, Quellen, Einkaufslisten |
| `verwaltung_bestellungen.py` | AP05: Übersicht & Quellen, Einkaufslisten, Standortlisten, PIN-Seite |
| `termine.py` | AP06: gemeinsame Terminberechnung (Vorlauf, Produktionstage, Miettage) – auch für AP08 |
| `onlineshop.py` | AP06: Shop-Produkte, Preise, Rabatte, Mietgeräte, Bestellannahme, Bot-Schutz |
| `verwaltung_onlineshop.py` | AP06: Verwaltungsseiten `/admin/shop*` |
| `shop_oeffentlich.py` | AP06: öffentlicher Shop `/shop*` und `/api/shop/*` |
| `shopregeln.py`, `verwaltung_shopregeln.py` | Tagesmengen, Bestellschluss, Aktionen und WordPress-Abgleich samt Seiten |
| `erinnerungen.py` | Abholerinnerung per Mail (ab Werk aus) |
| `bestellstand.py` | Bestellstand für die Webseite |
| `auftraege.py` | AP07: Auftragsübersicht, Abholung/Zahlung/Rechnung mit PIN, Änderungswünsche, Aufgaben |
| *(Regel)* Neue Aufträge | neu, bis gedruckt oder abgelegt: `auftraege.neue_auftraege()`, Anzeige `kundenbestellungen._neu_bereich()` – keine zweite Kennzeichnung bauen |
| `mailbasis.py` | AP07: gemeinsame Mailgrundlage (auch AP09/AP10) |
| `verwaltung_auftraege.py` | AP07: Seiten `/admin/auftraege*`, `/standort/auftraege`; die Auftragsakte (Bearbeiten, Mailverlauf, Druck) unter `/admin/kundenbestellung` |
| `produktion.py` | AP08: Produktionsaufgaben (automatisch aus Aufträgen und manuell), Abgleich, Übernahme der Aufträge und des alten Plans, Rückgaben, Kalenderereignisse, Kennzahlen |
| `verwaltung_produktion.py` | AP08: Wochenplan `/admin/produktion` (Liste mit `?ansicht=liste`, Seltenes in `MEHR`), Seiten `/admin/produktion*` (auch Neu, Auftrag, Rückgaben), `/admin/kalender`, `/standort/produktion` |
| `kalkulation.py` | AP09: Warenkosten, Faktor, empfohlener Preis, Neuberechnung bei Preisänderung, Preisauswirkungen, bewusste Preisübernahme |
| `rechnungen.py` | AP09: Lieferantenrechnungen lesen, zuordnen, Doppelschutz, Übernahme über die zentrale Preisfunktion |
| `verwaltung_rezepte.py`, `static/rezepte.js` | **Rezepte** (Rezepte und Kalkulation in einem Bereich): Liste, Neuanlage mit sofortigen Kosten, Kostenübersicht; gerechnet wird nur in `kalkulation.py` |
| `lieferantenpreise.py` | vorgegebene Lieferanten (`rechnung_abruf`, `rechnung_absender`), Mailfilter, offene Preisfragen und Antwort Ja/Nein |
| `inventur.py` | AP09: Festschreiben, Abschlussprüfung, Gebinde + lose Menge |
| `verwaltung_ap09.py` | AP09: Seiten `/admin/rechnungen*`, `/admin/kalkulation/auswirkungen`, Rechtetabelle der neuen Adressen |
| `kundenbestellungen.py` | Kundenbestellungen, mandantengetrennt; `stand()` = angezeigter Stand (Produktion, Abholung, Zahlung, Rechnung), nie gespeichert |
| *(entfernt)* Buchhaltung | Am 29.12.2026 auf Auftrag des Betreibers entfernt (AP10). Der Datenbestand (`buchhaltung/` im Datenordner, Ablagebereich `buchhaltung`) bleibt unangetastet und in jeder Sicherung – **nie löschen**. Rolle und Recht heißen intern weiter `buchhaltung`/`buchhaltung.verwalten`, angezeigt als „Rechnungsprüfung“ (Lieferantenrechnungen, AP09) |
| `standort_nachrichten.py` | Nachrichten am Standortgerät: Öffnen nur mit persönlicher PIN (jede Person sieht nur ihre), Antwort, Hinweisfenster nach dem Einstempeln |
| `personal.py` | AP11: Stammdaten, verschlüsselter Vergütungsverlauf (`personal.key`), Übernahme, Urlaub, Abwesenheiten, Kalenderquelle, Personalprotokoll |
| `zeiterfassung.py` | AP11: Standortgerät-Buchungen, Pausen, Rohbuchungen, Auffälligkeiten (nur Hinweise), Freigabe, Änderungsverlauf |
| `lohnvorbereitung.py` | AP11: Arbeitszeitkonto, monatliche Lohnvorbereitung (keine Lohnabrechnung), Personalexport, Aufgabenstatistik, Kennzahlen |
| `verwaltung_ap11.py` | AP11: Seiten `/admin/personal*`, Standortgerät `/standort/zeit`, Aktionen, Rechtetabelle |
| `suche_global.py` | AP12: Suchindex (FTS5) und globale Suche, Rechte und Unternehmen bei jeder Anfrage |
| `benachrichtigungen.py` | AP12: Meldungen aus vorhandenen Aufgaben, Lesestand je Person, Einstellungen, Geräte, Sendewarteschlange, Web-Push |
| `verwaltung_ap12.py` | AP12: Seiten `/admin/benachrichtigungen*`, `/admin/suche`, Schnittstellen, Kopfleiste (Suche, Glocke) |
| `zugriffsstandorte.py` | AP13: Standortzuordnung je Konto (Datensatzrechte), Rechtetabelle für ältere Verwaltungsseiten (`ALTSEITEN_RECHTE`), **Standortfilter für alle Leseabfragen eingeschränkter Konten** (`_bedingungen()`, wirkt über `datenbank.FilterVerbindung`) |
| `werkzeuge/update_helfer.py`, `update.sh`, `requirements.lock` | Abschluss: Einspielen eines freigegebenen Commits (Sicherung, Wiederherstellungsprobe, Schlüsselpaket, Migrationsprobe, Funktionsprüfung, Rückweg); feste Paketversionen |
| `werkzeuge/rueckroll_schutz.py` | Abschluss: sperrt beim Rückschritt Konten mit Standortzuordnung (ältere Stände kennen sie nicht), gibt sie beim Einspielen wieder frei |
| `datenbank.py` (`SCHREIB_FILTER`, `SCHREIB_PRUEFUNG`), `zugriffsstandorte.py` | Abschluss: UPDATE/DELETE eingeschränkter Konten wirken nur auf erlaubte Standorte, INSERT für fremde Standorte wird abgewiesen (403) |
| `static/design.css` (Designsystem, Farben seit 29.12.2026 wie opapeters.de), `docs/DESIGNSYSTEM.md` | Tokens, Schriften, Bausteine, Rahmen – neue Farben nur über Tokens, nie als Hex-Wert |
| `push_schluessel.py`, `werkzeuge/vapid_pruefen.py` | prüft nur lesend, ob öffentlicher und privater Push-Schlüssel zusammengehören |
| `verwaltung_mailkonten.py`, `mailbasis.py` (`ZWECKE`, `mail_zuordnung`, `postfach_fuer`, `automatik_*`) | Seite `/admin/mailkonten`: jede verschickte Mail mit Von (Konto oder Server-Versand) und An, Abholpostfächer (je Unternehmen, keine Zugangsdaten); automatischer Abruf alle 15 Minuten. Neue Mails im Programm immer über `app.mail_verschicken(art, msg)` und als Eintrag in `mailbasis.AUSGANG` |
| `bestellabgleich.py`, `verwaltung_bestellabgleich.py`, `wordpress/opa-peters-bestelluebertragung/` | Bestellabgleich mit der Webseite: automatisch und per Knopf, Eingangspuffer; Plugin hält Sendungen bis zur Bestätigung (`docs/BESTELLABGLEICH.md`) |
| `ressourcen.py`, `werkzeuge/server_diagnose.sh` | nur eine schwere Arbeit zugleich (Sicherung, Probe, Mailabruf, Suchindex), Serverwächter, `/gesundheit`; Diagnose `opa-update diagnose` (`docs/SERVERSTABILITAET_2026-12-21.md`) |
| `systemstand.py`, `verwaltung_system.py` | AP13: Versionsanzeige, Seite `/admin/system`, Aktualisierungswunsch (nur Testinstanz, führt nichts selbst aus) |

**Neue Leseabfragen auf Tabellen mit Standortbezug** (Kundenbestellungen, interne Bestellungen, Aufgaben, Zeiten, Personal …) müssen in `zugriffsstandorte._bedingungen()` eingetragen werden, sonst sind sie für Standortleitungen ungefiltert.

Neues wächst in eigenen Dateien, nicht in `app.py`. Eine Datenbankverbindung
immer über `datenbank.verbinden`, ein mehrstufiger Schreibvorgang immer in
`datenbank.transaktion`.

## 8b. Testbetrieb (Stand 14.12.2026: entfällt als Dauereinrichtung)

Der Betreiber hat entschieden: **kein zusätzlicher Testserver, keine dauerhaft laufende Testinstanz, keine neue Subdomain, keine zusätzliche Software, keine
weiteren Arbeitspakete.** `testumgebung.sh`, `werkzeuge/test_update_wrapper.sh`, `docs/TESTUMGEBUNG.md` und die Wunschfunktion der Seite *System* werden **nicht
eingerichtet**, aber nicht gelöscht. Entwicklungstests laufen weiterhin **nur auf dem Entwicklungsrechner** mit vollständig künstlichen Daten. Vor dem Einspielen
prüft `update.sh pruefen` (Sicherung, Wiederherstellungsprobe, Migrationsprobe an einer temporären Kopie). Maßgeblich: `docs/EINSPIELPLAN.md`.

## 8c. Werkzeuge

| Werkzeug | Wofür |
|---|---|
| `werkzeuge/mandanten_bericht.py` | erzeugt `docs/MANDANTEN_ABFRAGEN.md` – **nach jedem Arbeitspaket neu laufen lassen** |
| `werkzeuge/anonymisieren.py` | ersetzt alles außer ausdrücklich Unbedenklichem, prüft sich selbst |
| `werkzeuge/testdaten.py`, `werkzeuge/anonymisierung_pruefen.py` | künstliche Testdaten mit Marken und unabhängige Restsuche |
| `werkzeuge/stammdatentest.py` | AP04: Übernahme auf Altdatenbank, Einheiten, Preise, Rechte, Mandanten, Gleichzeitigkeit (`--alt <Ordner mit Vorstand> [--gross] [--fotos <Ordner>]`) |
| `werkzeuge/bestelltest.py` | AP05: Bestellweg, Doppelschutz, Rechte, Mandanten, Datenmenge (`--fotos <Ordner>`, `--ohne-volumen`) |
| `werkzeuge/bestellmessung.py` | AP05: Ladezeiten der Bestellseiten bei 2.000 Bestellungen (`--code <Ordner>`) |
| `werkzeuge/produktionstest.py`, `werkzeuge/produktionstest_web.py` | AP08: Logik und Web (Rechte, Standort, Mandanten, Kalender, Handy; `--fotos <Ordner>`) |
| `werkzeuge/nachbesserungstest.py` | AP07-Nachbesserungen: Gleichzeitigkeit, Warteschlange, Mailversand |
| `werkzeuge/mailabruf_test.py`, `werkzeuge/mailkonten_web.py`, `werkzeuge/mailversand_test.py`, `werkzeuge/mailkonten_skript_test.py` | Mailkonten je Zweck und automatischer Abruf (simuliert); Seite Mailkonten im laufenden Programm; Versand der Server-Mails über das gewählte Konto |
| `werkzeuge/ap09test.py`, `werkzeuge/ap09test_web.py`, `werkzeuge/rechnungsdateien.py` | AP09: Kalkulation, Rechnungslesen, Inventur, Rechte, Mandanten (`--fotos <Ordner>`); künstliche Testrechnungen |
| `werkzeuge/buchhaltung_entfernt_test.py <alter Stand>` | prüft: Buchhaltung weg, Datenbestand unverändert, Sicherung enthält ihn, Rückweg zeigt alles wieder |
| `werkzeuge/ap11test.py`, `werkzeuge/ap11test_web.py` | AP11: Übernahme, Zeiterfassung, Freigaben, Konto, Urlaub, Lohnvorbereitung, Export, Rechte, Standortgerät (`--fotos <Ordner> --beispiel <Ordner>`) |
| `werkzeuge/ap12test_web.py`, `werkzeuge/ap12_bildschirmfotos.py` | AP12: Suche, Meldungen, Push (simuliert), Geräte, Rechte, Mandanten, Datenmenge, Neustart, Sicherung; Bildschirmfotos (`<Zielordner>`) |
| `werkzeuge/ap13test_web.py`, `werkzeuge/ap13_zugangspruefung.py`, `werkzeuge/ap13_messung.py`, `werkzeuge/vapid_schluessel_erzeugen.py` | AP13: Standortrechte, Push, Eingabeprüfung; alle Adressen ohne/mit unzureichendem Konto; Vorher/Nachher-Messung (`--code <Ordner>`); Push-Schlüssel auf dem Server erzeugen |
| `werkzeuge/ap13_standortfilter_web.py`, `werkzeuge/ap13_system_web.py` | AP13: Standortfilter in allen Listen (F-1); Seite System, Versionsanzeige, Wunschdatei |
| `werkzeuge/ap13_schreibrechte_web.py` | Abschluss: schreibende Zugriffe eingeschränkter Konten auf fremde Standorte (20 Befehle, Anlegen, Positivkontrolle) |
| `werkzeuge/update_test.py`, `werkzeuge/update_skript_test.py` | Abschluss: Update-Hilfsprogramm; `update.sh` mit nachgebautem Dienst (Prüfen, Einspielen, Zurück, automatischer Rückweg) |
| `werkzeuge/server_pruefung.sh` | Abschluss: rein lesende Bestandsaufnahme des Servers, ohne Geheimnisse |
| `werkzeuge/ap13_ende_zu_ende.py` | AP13: sieben zusammenhängende Ketten (Eistorte, Vitrine, Änderungswunsch, Rechnung→Kalkulation, Kontoauszug→Steuerberater, Zeit→Lohn, Sicherung→Wiederherstellung) |
| `werkzeuge/ap13_rueckrollen.py <alter Stand>` | AP13: Programm zurück bei bleibender Datenbank (alter Stand z. B. per `git worktree add /tmp/ap12code c40bd1c`) |
| `werkzeuge/anforderungsmatrix.py` | erzeugt `docs/ANFORDERUNGSMATRIX.md` (alle nummerierten Anforderungen) – **nach jedem Paket neu laufen lassen** |
| `werkzeuge/extern_sicherung.sh`, `werkzeuge/extern/` | AP13: tägliche Kopie der verschlüsselten Sicherungspakete an einen Fernort (Timer vorbereitet, nicht eingerichtet) |
| `werkzeuge/test_update_wrapper.sh`, `werkzeuge/update_wrapper_probelauf.sh` | AP13: root-eigenes Update-Hilfsskript der Testinstanz; Probelauf (**nur auf dem Entwicklungsrechner, nie auf dem Server**) |
| `werkzeuge/personaldaten_pruefen.py`, `werkzeuge/verguetung_zurueck.py` | AP11: sucht Klartextlöhne in Datenordnern; schreibt beim Rückrollen die Stundenlöhne zurück |
| `werkzeuge/suchtest_regeln.py`, `werkzeuge/suchtest_web.py`, `werkzeuge/suche_inventur.py` | Suche: Regeln (Browser = Server), Oberflächentest (`<Ordner>` für Bildschirmfotos), Bestandsaufnahme der Suchfelder |
| `werkzeuge/bestellabgleich_test.py`, `werkzeuge/wordpress_bestelluebertragung_test.php`, `werkzeuge/wordpress_bestelluebertragung_gegentest.py`, `werkzeuge/ressourcen_test.py` | Bestellabgleich (Ausfall, Neustart, 2.000 Bestellungen; `--menge`), Plugin-Prüfstand (PHP), Plugin gegen Zentrale, Ressourcenkoordination |
| `werkzeuge/sicherungstest.py`, `werkzeuge/sicherheitstest.py` | gezielte Tests von Sicherung und Zugang |
| `werkzeuge/sammelbearbeitung_web.py` | Sammelbearbeitung: alle Listen und Aktionen, Rechte, Unternehmen, Standorte, Löschregeln, Bedienung (`--fotos <Ordner>`) |
| `werkzeuge/rezepte_lieferanten_test.py` | Rezepte mit Kosten, Preisfragen, vorgegebene Lieferanten, neuer Händler und Artikel, Umstellung (`--fotos <Ordner>`) |
| `werkzeuge/standortgeraet_web.py` | Standortgerät: Kundenauftrag suchen (Name, Teil des Namens, Datum), Nachrichten mit PIN, Kundenbestellungen heute mit Vermerk, Tagesaufgaben mit PIN (`--fotos <Ordner>`) |
| `werkzeuge/neue_auftraege_web.py` | Bereich „Neu eingegangen“: Ansehen, Drucken, Ablegen, Umstellung, Rechte (`--fotos <Ordner>`) |
| `werkzeuge/auftragsstand_web.py` | Stand am Auftrag aus Produktion, Abholung und Rechnung (`--fotos <Ordner>`) |
| `werkzeuge/uxtest_web.py` | UX: sieben Bereiche, Rollen, Übersicht, Standort-Abläufe, Leisten, Formularschutz (`<Fotoordner>`) |
| `werkzeuge/oberflaechentest.py` | Browsertest der Oberfläche mit Bildschirmfotos (`--fotos <Ordner>`) |
| `werkzeuge/lasttest.py` | Mehrbenutzertests mit realistischen Datenmengen, eigene Instanz, eigener Port |
| `werkzeuge/zugaenge_zurueck.py` | holt beim Rückrollen die Anmeldedaten in das alte Format zurück |
| `werkzeuge/verlustvorschau.py` | zeigt vor dem Einspielen einer Sicherung den Verlust |
| `werkzeuge/schnellsicherung.py` | konsistente Datenbankkopien für `update.sh` |

Vor jeder Änderung an Anmeldung oder Passwortspeicherung: prüfen, ob das
Rückrollen noch funktioniert. Ein Rückrollen darf niemanden aussperren.

## 9. Prüfen vor dem Abgeben

```bash
python -m py_compile app.py kundenbestellungen.py \
  datenbank.py sicherheit.py sicherung.py mandanten.py verwaltung_sicherheit.py geheimnisse.py \
  stammdaten.py verwaltung_stammdaten.py bestellwesen.py verwaltung_bestellungen.py mitarbeiter.py \
  termine.py onlineshop.py verwaltung_onlineshop.py shop_oeffentlich.py \
  shopregeln.py verwaltung_shopregeln.py erinnerungen.py bestellstand.py \
  auftraege.py mailbasis.py verwaltung_auftraege.py produktion.py verwaltung_produktion.py \
  kalkulation.py rechnungen.py inventur.py verwaltung_ap09.py \
  personal.py zeiterfassung.py lohnvorbereitung.py verwaltung_ap11.py \
  benachrichtigungen.py suche_global.py verwaltung_ap12.py zugriffsstandorte.py \
  sammelbearbeitung.py navigation.py startseite.py systemstand.py verwaltung_system.py verwaltung_mailkonten.py \
  bestellabgleich.py verwaltung_bestellabgleich.py ressourcen.py standort_nachrichten.py verwaltung_rezepte.py lieferantenpreise.py werkzeuge/update_helfer.py werkzeuge/rueckroll_schutz.py \
  werkzeuge/*.py
bash -n update.sh
bash -n testumgebung.sh
bash -n werkzeuge/test_update_wrapper.sh
bash -n werkzeuge/extern_sicherung.sh
bash -n werkzeuge/server_pruefung.sh
bash -n werkzeuge/server_diagnose.sh
php -l wordpress/opa-peters-bestelluebertragung/opa-peters-bestelluebertragung.php
node --check static/app.js
node --check static/verwaltung.js
node --check static/shop.js
node --check static/suche.js
node --check static/bedienung.js
node --check static/sammel.js
node --check static/rezepte.js
node --check static/onlineshop.js
node --check static/service-worker.js
node --check static/globalsuche.js
node --check static/push-geraete.js
```

Dazu Funktionstests gegen eine Testdatenbank. Syntaxprüfungen sind **kein**
Beleg für funktionierende Geschäftsprozesse. Ergebnisse nach
`docs/TESTPROTOKOLL.md`, nicht ausgeführte Tests ausdrücklich nennen.

Bei Oberflächenänderungen die Cache-Kennung in `static/service-worker.js`
hochzählen, sonst sehen Handy und iPad den alten Stand.

## 10. Einspielen

Macht der Betreiber selbst, **nur nach seiner gesonderten Freigabe** und nur mit einem **vollständigen, freigegebenen Commit** (`docs/EINSPIELPLAN.md`):

```bash
opa-update                                # DER eine Befehl (zwei Eingaben: ssh, opa-update; Version = Markierung freigabe bei GitHub) (alle Prüfungen, Freigabe tippt der Betreiber, Rückweg bei Fehler); einmalig: update.sh installieren
sudo bash update.sh pruefen   <Commit>   # ändert nichts: Sicherung, Wiederherstellungsprobe, Schlüsselpaket, Migrationsprobe
sudo bash update.sh einspielen <Commit>  # Prüfungen + Umschalten + Funktionsprüfung, bei Fehler automatisch zurück
sudo bash update.sh zurueck              # nur das Programm zurück; Daten bleiben; Konten mit Standortzuordnung bis zum nächsten Einspielen gesperrt
```

Kein `git pull`, keine Branchnamen, nie Dateien von Hand auf den Server kopieren, nie die Datenbank auf dem Server direkt bearbeiten.

## 11. Commits

- Eine Änderung, ein Commit, Betreff auf Deutsch.
- Arbeitspakete im Betreff mit `AP01:` bis `AP13:` kennzeichnen.
- Kein Commit, der das Programm nicht startfähig hinterlässt.

## 12. Dokumentationspflicht

| Datei | wird nachgeführt |
|---|---|
| `docs/MASTERAUFTRAG.md` | nur bei einer neuen Version des Auftrags |
| `docs/PFLICHTENHEFT.md` | wenn eine Anforderung sich ändert oder dazukommt |
| `docs/FAHRPLAN.md` | bei Änderung von Umfang, Reihenfolge, Abhängigkeiten |
| `docs/FORTSCHRITT.md` | bei jedem Arbeitsschritt |
| `docs/ARCHITEKTUR.md` | bei jeder technischen Änderung |
| `docs/TESTPROTOKOLL.md` | bei jedem Test, auch bei nicht ausgeführten |
| `docs/CHANGELOG.md` | bei jeder Änderung, mit Migrations- und Rückrollhinweis |
| `docs/MANDANTEN_ABFRAGEN.md` | nach jedem Arbeitspaket neu erzeugen |
| `docs/WIEDERHERSTELLUNG.md` | wenn sich Sicherung, Schlüssel oder Einspielweg ändern |
| `docs/ZUGANGSDATEN.md` | wenn ein Geheimnis dazukommt oder wegfällt |
| `docs/TESTUMGEBUNG.md` | wenn sich der Testbetrieb ändert |

Eine Änderung ohne nachgeführte Dokumentation gilt als nicht fertig.

## 13. Berichten

Nach jedem Paket auf Deutsch berichten: Umsetzung und offene Punkte, Änderungen
an Bestandsfunktionen und Dateien, Datenbankmigrationen, **tatsächlich
ausgeführte** Tests und Ergebnisse, Risiken, Voraussetzungen und Kosten,
Schritte für den eigenen Funktionstest des Betreibers, Rückrollmöglichkeit,
Commit und Branch. Ungetestete Funktionen ausdrücklich kennzeichnen.

## 14. Verständlich bleiben

Der Betreiber ist kein Entwickler. Erklärungen kommen ohne Fachbegriffe aus. Wo
ein technischer Begriff unvermeidlich ist, steht in einem Halbsatz dabei, was
er bedeutet. Bei Unklarheit wird gefragt, statt geraten.

## 15. Widersprüche

Widersprüche zwischen Masterauftrag, bestehender Dokumentation und tatsächlichem
Code werden **markiert, nicht stillschweigend überschrieben**. Sie stehen in
`docs/AP01_BESTANDSAUFNAHME.md`, Abschnitt 9.

---

*Stand: 14.12.2026 (Abschlussauftrag: direktes Produktivupdate vorbereitet, siehe `docs/EINSPIELPLAN.md`; frühere Stände: letzte Nachbesserungen, `docs/AP13_ABSCHLUSS.md` Abschnitt 19) · AP01 abgenommen, AP02–AP12 bedingt abgenommen, AP13 (Zweig `ap13-abschluss`) zur Abnahme. Keine Veröffentlichung ohne gesonderte Freigabe. Bericht: `docs/AP13_ABSCHLUSS.md`.*
