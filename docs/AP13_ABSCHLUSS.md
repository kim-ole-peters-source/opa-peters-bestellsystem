# AP13 – Abschlussbericht, Anforderungsmatrix und Go-Live-Plan

Stand: 14.12.2026 · Zweig `ap13-abschluss` · **Keine Veröffentlichung, keine produktive Migration, keine Änderung am laufenden System oder an WordPress.**
Alle Tests mit künstlichen Daten, Push nur simuliert.

## 0. Die kurze Antwort

| Frage | Antwort |
|---|---|
| Ist alles produktiv freigegeben? | **Nein.** Es gibt keine praktische Prüfung auf dem echten Server (kein Zugang). |
| Was ist technisch fertig? | AP01–AP12 im Programm, AP13-Nachbesserungen (Sicherheit, Standortrechte, Push, Messung). |
| Was blockiert die Veröffentlichung? | Abschnitt 9 (Blocker). Der wichtigste: **kein Serverzugang** → keine Testinstanz, keine praktische Wiederherstellung, kein echter Mail-/Push-Test. |
| Was brauche ich von Ihnen? | Abschnitt 10 (kurze, nach Wichtigkeit geordnete Liste). |

## 1. Entscheidung je Bereich

„Nachgewiesen“ = **im echten Betrieb** geprüft. Das ist bisher **nirgends** der Fall, weil es keinen Serverzugang gibt.

| Bereich | Entscheidung |
|---|---|
| Anmeldung, Rollen, Rechte, Zwei-Faktor, Geräte, Sitzungen (AP02) | Nur mit künstlichen Daten getestet (Zwei-Faktor mit Authenticator-App und Geräte im echten Browser fehlen) |
| Datensicherung und Wiederherstellung (AP02) | Nur mit künstlichen Daten getestet (Wiederherstellung inkl. Programmstart nur in der Testumgebung des Entwicklungsrechners; **nicht auf dem Server**, keine externe Kopie) |
| Design, Navigation, Dashboards (AP03) | Nur mit künstlichen Daten getestet (Bildschirm-Simulation, keine echten Geräte) |
| Artikel, Preise, Lieferanten (AP04) | Nur mit künstlichen Daten getestet (Altbestand-Übernahme gegen zwei alte Stände 85/85, echte Produktivdaten nie gesehen) |
| Interne Bestellungen, Einkaufslisten (AP05) | Nur mit künstlichen Daten getestet |
| Öffentlicher Shop (AP06) | **Noch nicht einsatzbereit** (bleibt ausgeschaltet; Reservierung/WordPress nicht umgestellt) |
| Kundenaufträge, Abholung, Änderungswünsche (AP07) | Nur mit künstlichen Daten getestet |
| E-Mail-Anbindung STRATO (AP07/AP10) | **Noch nicht einsatzbereit** (kein Mailzugang, nie mit echtem Postfach getestet) |
| Produktion, Kalender (AP08) | Nur mit künstlichen Daten getestet |
| Kalkulation, Rechnungslesen, Inventur (AP09) | Nur mit künstlichen Daten getestet (echte Lieferantenrechnungen fehlen) |
| Buchhaltungsassistent, Steuerberaterpaket (AP10) | Nur mit künstlichen Daten getestet; nur für **ein** Unternehmen; keine DATEV-/GoBD-Aussage |
| Personal, Zeiterfassung, Urlaub (AP11) | Nur mit künstlichen Daten getestet |
| Lohnvorbereitung (AP11) | **Noch nicht einsatzbereit** (fachliche Annahmen mit Steuerberater offen) |
| Globale Suche (AP12) | Nur mit künstlichen Daten getestet (40.000 Einträge: Mittel 0,33 s) |
| Meldungen in der Verwaltung (AP12) | Nur mit künstlichen Daten getestet |
| Echtes Push (AP12) | **Noch nicht einsatzbereit** (keine Schlüssel, kein Gerätetest) |
| Mehrere Unternehmen | **Noch nicht einsatzbereit – gesperrt** (Abschnitt 8) |

## 2. Anforderungsmatrix AP01–AP12

Spalten: Anforderung · Umsetzung · Module · Tests (zuletzt grün) · Grenzen / Maßnahmen · Reife (E = einsatzbereit nachgewiesen, K = nur künstliche Daten, N = noch nicht einsatzbereit).

| AP | Anforderung (kurz) | Umsetzung / Module | Tests | Grenzen und nötige Maßnahmen | Reife |
|---|---|---|---|---|---|
| 01 | Bestandsaufnahme, Architektur | `docs/AP01_BESTANDSAUFNAHME.md`, `ARCHITEKTUR.md` | Dokumentenprüfung | Echter Serverstand nie gesehen (B-1) | K |
| 02 | Unternehmen, Rechte, Sicherheit, Sicherung | `sicherheit.py`, `mandanten.py`, `sicherung.py`, `geheimnisse.py`, `verwaltung_sicherheit.py`, `zugriffsstandorte.py` | sicherheitstest 31/31, sicherungstest 58/58, ap13test_web 58/58, Zugangsprüfung 496 Aufrufe/0 Befunde | Zwei-Faktor im echten Browser, externe Sicherung, Wiederherstellung auf dem Server fehlen | K |
| 03 | Design, Navigation | `static/design.css`, Navigation in `app.py` | oberflaechentest 16/16 | Calder-Schrift fehlt (Ersatz bleibt); echte Geräte fehlen | K |
| 04 | Artikel, Preise, Lieferanten | `stammdaten.py`, `verwaltung_stammdaten.py` | stammdatentest 85/85 gegen beide alten Stände | Echte Produktivdaten nie übernommen | K |
| 05 | Interne Bestellungen | `bestellwesen.py`, `verwaltung_bestellungen.py` | bestelltest 108/108 | Echte Daten, Mengen | K |
| 06 | Öffentlicher Shop | `onlineshop.py`, `shop_oeffentlich.py`, `termine.py` | shoptest 122/122, shoptest_web 71/71 | Shop aus; WordPress-Reservierung nicht umgestellt; Preise weichen ab (Abschnitt 6) | N |
| 07 | Kundenaufträge, Mail | `auftraege.py`, `mailbasis.py`, `kundenbestellungen.py` | auftragstest 68/68, auftragstest_web 70/70, nachbesserungstest 42/42 | Mail nie mit echtem Postfach | K / Mail N |
| 08 | Produktion, Kalender | `produktion.py`, `verwaltung_produktion.py` | produktionstest 90/90, produktionstest_web 111/111 | Übernahme alter Pläne ungeprüft | K |
| 09 | Kalkulation, Rechnungen, Inventur | `kalkulation.py`, `rechnungen.py`, `inventur.py` | ap09test 85/85, ap09test_web 119/119, ap09nachbesserungstest 42/42 | Echte Rechnungen fehlen | K |
| 10 | Buchhaltung, Steuerberaterpaket | `belegabgleich.py`, `buchhaltung.py` | ap10test 114/114, ap10test_web 90/90 | Ein Unternehmen; DATEV/GoBD nicht geprüft | K |
| 11 | Personal, Zeit, Lohnvorbereitung | `personal.py`, `zeiterfassung.py`, `lohnvorbereitung.py` | ap11test 161/161, ap11test_web 58/58 | Fachliche Annahmen offen; keine Lohnabrechnung | K / Lohn N |
| 12 | Suche, Meldungen, Push | `suche_global.py`, `benachrichtigungen.py` | ap12test_web 106/106 (101 ohne Datenmenge), ap13test_web | Push nur simuliert | K / Push N |

## 3. Was AP13 an AP12 korrigiert hat

- **Suche und Standorte (Datensatzrechte):** Neues Modul `zugriffsstandorte.py`. Konten bekommen auf der Seite *Benutzer* eine Standortzuordnung. Eine **Standortleitung ohne Zuordnung sieht nichts Standortbezogenes** (sicherer Ausgangswert). Gefiltert wird in der Suche *vor* dem Zählen (keine Zahlen, Vorschläge oder Treffer anderer Standorte), bei den sechs Detailseiten (Antwort „nicht vorhanden“, wie bei einem nicht existierenden Eintrag) und bei den Meldungen (eingeschränkte Konten erhalten keine). Entzogene Rechte und abgeschaltete Konten wirken **sofort**. Gelöschte Datensätze verschwinden sofort aus der Anzeige, auch wenn der Suchindex noch nachzieht.
- **Neu gefunden und behoben:** Eine Sitzung eines **abgeschalteten** Kontos galt weiter und fiel auf Notfall-Rechte zurück. Jetzt gilt sie sofort nicht mehr.
- **Push-Sicherheit:** Nur Adressen der Dienste Google, Mozilla, Apple (und Microsoft) werden angenommen; keine IP-Adressen, internen Namen, Ports, Zugangsdaten, andere Protokolle. Vor jedem Senden wird der Name aufgelöst und interne Ziele werden verweigert; keine Weiterleitungen; Zeitlimit 10 s. Wechselt ein Gerät das Konto, werden **alle wartenden Meldungen des alten Kontos verworfen**. Push-Texte bleiben neutral.
- **Handy-Einstellungsseite:** Bereiche sind einklappbar (auf dem Handy zunächst zu, Geräte offen). Kein neues Design.
- **Nicht lösbar:** Auf **Verwaltungs-Listenseiten** (z. B. „Alle Kundenbestellungen“) werden Standortleitungen **nicht** nach Standort gefiltert; nur Suche, Detailseiten und Meldungen. ~~Offener Befund F-1~~ **(behoben am 14.12.2026, Abschnitt 19)**: Standortleitungen sollten vorerst das Standortgerät statt der Verwaltung nutzen, oder Sie entscheiden, die Listen ebenfalls zu filtern (eigenes Paket).

## 4. Echte Altdatenmigration

- **Ursache der roten Prüfung gegen ältere Stände:** nicht die Daten, sondern der Test verglich auch Spalten, die erst spätere Pakete ergänzen (z. B. `unternehmen_id`). Jetzt werden genau die vor der Übernahme vorhandenen Spalten Wert für Wert verglichen: **85/85 gegen beide alten Stände**, inkl. zweitem Start (wiederholbar, keine Dopplung) und gleichzeitiger Änderung. Der Test wurde nicht abgeschwächt: er prüft weiterhin jeden alten Wert und meldet, wenn eine alte Spalte entfällt.
- **Tatsächlicher Produktivstand:** unbekannt (kein Serverzugang). Vorgehen sobald Zugang besteht: Abschnitt 11.
- Alle Migrationen sind additiv (neue Tabellen/Spalten, keine Löschung). Neu in AP13: Tabelle `sich_benutzer_standorte`.
- **Wirkung auf ältere Programmstände (Rückrollen):** Ein älterer Stand ignoriert neue Spalten/Tabellen; er liest die alten unverändert. Neue Daten in neuen Tabellen (Personal, Zeiterfassung, Meldungen, Standortzuordnung) sind dort **unsichtbar, aber nicht verloren**. Anmeldedaten werden beim Zurückrollen durch `zugaenge_zurueck.py` in das alte Format gebracht (siehe `WIEDERHERSTELLUNG.md`).

## 5. Konsolidierung (nichts gelöscht)

Gefunden, **nicht** entfernt (jede Entfernung braucht Ihre Freigabe):
- Alte Seiten ohne Rechteprüfung (**behoben**, Abschnitt 7).
- Alte Handeingabe ohne PIN (`/time`) leitet auf das Standortgerät um (bereits AP11).
- Alter Push-Rundruf ist abgeschafft (AP12, von Ihnen bestätigt); Altdaten der alten Push-Tabelle bleiben liegen, werden nicht mehr benutzt.
- Alte Tabellen (z. B. aus AP01–AP03) bleiben; „Old DB tables are not dropped“.
- Mehrere Dokumente (`AP06_UMSTELLUNGSPLAN_BUCHUNG.md`, `AP06_SAISONSPERREN.md`) beschreiben WordPress-Umstellung; sie bleiben, bis die Reservierungsfrage geklärt ist.
- Parallele Datenhaltung: keine neue gefunden. Die Reservierungen existieren **außerhalb** (WordPress-Plugin), siehe Abschnitt 6.

## 6. WordPress (nur lesend geprüft, nichts verändert, 14.12.2026)

Über die Jetpack-Verbindung (nur Leseaufrufe):
- **Amelia (Buchung):** genau **ein** Dienst „Eisvitrine 4 Schalen“, Preis **280 €**, Dauer 24 h, Kapazität 1 – und **0 Termine** in den nächsten 90 Tagen. Der Dienst ist sichtbar.
- **Unser System rechnet die Vitrine 4 Schalen mit 120 € (1 Tag), 270 € (2), 420 € (3).** WordPress zeigt 280 €. **Das ist ein Widerspruch und eine offene Geschäftsentscheidung** (welcher Preis gilt?).
- **WooCommerce:** 15 Produkte (13 veröffentlicht, 2 Entwurf: „Eispralinenbox“, „Eistorte Muster“), alle „variabel“, Preise ab 2 € bis 60 € je Variante. Keine Bestandsführung (kein Lagerbestand hinterlegt).
- **Eigenes Plugin „OPA PETERS Bestell- & Reservierungssystem 2.0.0“ und „Abholkalender Saisonkorrektur 1.0.0“:** veröffentlichen **keine** lesbaren Schnittstellen. Dort liegen vermutlich die tatsächlichen Reservierungen, Gerätebestände, Kalenderregeln und Saisonsperren. **Ohne Plugin-Code/Export ist nicht feststellbar, welches System die Vitrinenreservierung verbindlich führt.** Erforderlich: Export laut `docs/ANLEITUNG_WORDPRESS_EXPORT.md` oder Dateizugang.
- Folge: **Keine Umstellung, kein paralleles Buchungssystem.** Der neue Shop bleibt ausgeschaltet.

## 7. Sicherheitsprüfung (gesamt)

Geprüft mit künstlichen Daten (Werkzeuge `ap13_zugangspruefung.py`, `ap13test_web.py`, `sicherheitstest.py`):

| Bereich | Ergebnis |
|---|---|
| Alle 248 Adressen ohne Anmeldung und mit Konto ohne Rechte | **0 Befunde** nach Korrektur |
| **Befund F-2 (behoben):** Datensicherungs-Download, Einstellungen (Mailadressen), Änderungsprotokoll, Unternehmen, Standorte, Tagesaufgaben, Nachrichten standen **jedem angemeldeten Konto ohne Rechte** offen | Jetzt zentrale Rechtetabelle für Aufruf **und** Aktion; Navigation blendet nicht erlaubte Punkte aus. Folge: Standortleitungen sehen diese Verwaltungsseiten nicht mehr (Rolle hatte die Rechte nie) |
| **Befund F-3 (behoben):** Sitzung eines abgeschalteten Kontos galt weiter | behoben |
| **Befund F-4 (behoben):** manipulierte Kennung bei Arbeitszeit-Seite → Serverfehler 500 | behoben |
| Skripteinschleusung (XSS) in Namen, Suche, Kalender | maskiert (Test E1/E2); Suchskript maskiert zusätzlich Anführungszeichen |
| SQL-Einschleusung in Suche und Adressen | keine Wirkung, kein Fehler (E3–E7) |
| Formular-Fälschung (CSRF) | abgewiesen (E8) |
| Pfadsprung auf die Datenbank | abgewiesen (E9) |
| Push-Adressen (SSRF) | siehe Abschnitt 3; 13 Angriffsformen abgelehnt |
| Standort-/Datensatzrechte | siehe Abschnitt 3 |
| Zwei-Faktor, Wiederherstellungscodes, vertrauenswürdige Geräte, Sitzungen, PIN je Mitarbeiter | sicherheitstest 31/31; **Authenticator-App und Browsergeräte nicht praktisch geprüft** |
| Dateiuploads, Dokumenten-Downloads, Personal-/Lohn-/Buchhaltungsdaten, Einkaufspreise | Rechte in den Fachtests (ap09–ap11) grün |
| Geheimnisse in Repository/Berichten | nicht gefunden (Suche nach Schlüsseln/Passwörtern; Tests schreiben keine in Berichte) |
| Gleichzeitigkeit, Doppelbuchung | in den Fachtests und `lasttest.py` 11/11 |
| Bot-Schutz (öffentlicher Shop) | **offen** (Z8, Kosten-Entscheidung); Shop bleibt aus |
| Offene Sicherheitsbefunde | F-1 behoben (Abschnitt 19). Sonst keine bekannten |

**Nicht geprüft (braucht Server):** Betriebssystem-Rechte der Dateien, Firewall, HTTPS-Einstellungen, Dienstbenutzer ohne Root-Rechte.

## 8. Mehrere Unternehmen – verbindlich gesperrt

Die zentrale Buchhaltungssperre ist **keine** vollständige Mandantentrennung. Das Programm hat 0 offene Abfragen in allen anderen Datenbankmodulen (`MANDANTEN_ABFRAGEN.md`), aber 177 Abfragen der Buchhaltung sind nur zentral gesperrt. Vor Freigabe **jedes** weiteren Unternehmens ist nachzuweisen:

1. Buchhaltung je Unternehmen getrennt (eigene Datenbank **oder** Unternehmensfilter in allen 177 Abfragen) – Entscheidung nötig.
2. Rollen/Rechte je Unternehmen und Benutzer mit Zugriff auf mehrere Unternehmen praktisch getestet.
3. Standortgeräte und -Passwörter je Unternehmen; `zugriffsstandorte.py` je Unternehmen (vorhanden).
4. Schlüsselregelung (`personal.key`, Sicherungskennwort) je Unternehmen.
5. Hintergrundläufe (Mail, Suchindex, Meldungen) mit zwei Unternehmen getestet.
6. Test mit Daten eines zweiten Unternehmens auf der Testinstanz (B-1).
7. WordPress-Seite ↔ Unternehmen.

Die Freigabe eines weiteren Unternehmens ist **nicht** Teil dieses Go-Live.

## 9. Verbindliche Freigabeblocker

| Nr. | Blocker | Aufhebung |
|---|---|---|
| B-1 | Kein Serverzugang, keine Testinstanz | Abschnitt 11 + 10 |
| B-2 | Wiederherstellung nie auf dem Server geprüft, keine externe Sicherung | Abschnitt 12 |
| B-3 | Kein WordPress-Datei-/Administratorzugang; Reservierungsführung unklar; Preisabweichung Vitrine | Abschnitt 6, 10 |
| B-4 | Kein Mailzugang | Abschnitt 13 |
| B-5/B-6 | Mandantentrennung unvollständig | Abschnitt 8 |
| B-7 | Keine praktische Geräteprüfung (iPhone, iPad, MacBook, Tablets) | Abschnitt 14 |
| B-8 | Lohnvorbereitung: Annahmen nicht mit Steuerberater geklärt | `PRUEFLISTE_STEUERBERATER_AP11.md` |
| B-9 | Push-Schlüssel und Gerätetest fehlen | Abschnitt 13 |
| B-10 | Alle Messungen nur auf einem Entwicklungsrechner mit 2 Kernen, nicht auf dem Zielserver | Messung auf der Testinstanz wiederholen |

## 10. Ihre Beiträge – nach Wichtigkeit

1. **STRATO-Zugang** (Abschnitt 11) – ohne ihn bleibt alles Weitere ungeprüft.
2. **Entscheidung Vitrinenpreis** (120 € vs. 280 €) und **Export des WordPress-Plugins** bzw. Dateizugang (Abschnitt 6).
3. **Mailzugangsdaten lokal eintragen** (Abschnitt 13; nie im Chat).
4. **Ort der externen Sicherung** wählen (Abschnitt 12).
5. **Steuerberater/Arbeitsrecht** die Prüfliste (`PRUEFLISTE_STEUERBERATER_AP11.md`) beantworten lassen.
6. **Gerätetests** (Abschnitt 14, ca. 30 Minuten).
7. ~~Entscheidung F-1~~ – von Ihnen entschieden (Standortleitungen behalten persönliche Konten), umgesetzt: Abschnitt 19.
8. **Calder-Schrift:** Datei mit Lizenz liefern, sonst bleibt die Ersatzschrift. Im Projekt und auf der Website **nicht** gefunden (Website nennt keine Schrift; Elementor mit Google-Schriften).

## 11. STRATO-Zugang und geschützte Entwicklungsinstanz (aktualisiert 14.12.2026)

**Geprüft, nicht angenommen:**
- **Direkte SSH-Verbindung von meiner Umgebung aus: nicht möglich.** Probe: Port 22 zu drei verschiedenen Zielen (u. a. github.com) wird abgelehnt; ausgehend ist nur HTTPS über einen Vermittler erlaubt. Meine Umgebung ist zudem kurzlebig. Ein öffentlicher Schlüssel von mir würde also **nicht** dauerhaft nutzbar sein. Es gibt deshalb **kein** automatisches Einrichten durch mich.
- **Vorgesehen:** Sie führen einmal vier kurze Terminal-Befehle auf Ihrem MacBook aus (genaue Schritte: `docs/TESTUMGEBUNG.md`, Abschnitt 1). Das Skript `testumgebung.sh` richtet alles Weitere selbst ein und prüft sich danach selbst (`pruefen`).
- **Browser:** Zugriff über einen SSH-Tunnel auf `http://localhost:8099` – keine DNS-Änderung, keine öffentliche Adresse. Die Instanz hört nur auf dem Server selbst.
- **Eigene Adresse (optional, später):** Geprüft: `zentrale-test.opapeters.de` ist **frei** (kein Eintrag außer dem üblichen Mail-Platzhalter). `bestellung.opapeters.de` zeigt auf 31.70.112.12; die Internetseite liegt auf einem anderen STRATO-Server (81.169.145.143, Name-Server bei STRATO). Es gibt in Ihrem WordPress-Konto **keine** Test-/Staging-Seiten (nur die eine Seite). Dafür bräuchte es einen A-Eintrag, einen Webserver mit HTTPS und Passwortschutz – erst nach Ihrer Freigabe; ob der Server einen Webserver hat, weiß ich nicht.

**Schutz der Instanz (umgesetzt in `testumgebung.sh`, nur auf dem Entwicklungsrechner geprobt):** eigener Benutzer ohne Login und ohne root, kein Zugriff auf Produktivdaten, -konfiguration und -schlüssel, zufällige Geheimnisse nur für den Test, geschützte Konfigurationsdatei (nur root), kein pauschales `sudo`, kein GitHub-Code als root, Python-Pakete ohne root und ohne Bauskripte, ausgehendes Netz gesperrt, keine Mail-/Push-/Buchungsschnittstellen, nachvollziehbares Einrichten und Aktualisieren (Protokolle, Statusdatei).

**Versionsanzeige und sicheres Update (nur Testinstanz):** Seite *Verwaltung → System*: Programmversion, GitHub-Stand, Arbeitspaket, Betriebsart, letztes erfolgreiches Update. Update nur auf eine **genannte Prüfnummer eines Repository-Zweigs**, mit Sicherung vorher, Funktionsprobe danach, automatischer Rückkehr bei Fehlern; die Webseite führt keine Befehle aus (siehe `TESTUMGEBUNG.md`, Abschnitt 3).

**Prüfung der Produktiv-Skripte (nicht geändert):** Befunde in `TESTUMGEBUNG.md`, Abschnitt 6 (u. a. `update.sh` installiert Pakete als root ohne feste Versionen und zieht den ausgecheckten Zweig statt einer freigegebenen Prüfnummer).

## 12. Sicherung und vollständige Wiederherstellung

- **Vollständigkeit geprüft (Quelltext):** Gesichert werden beide Datenbanken, hochgeladene Dateien einschließlich Shop-Bilder (`uploads/shop`), `orders`, `order_images`, `time_exports`, `importe`, Dokumentenablage `ablage`, Buchhaltungsarchiv/-übersprungene/-export, `personal_export`, `settings.json`, verschlüsselt mit Sicherungskennwort. **Bewusst nicht** mitgesichert (getrennt aufzubewahren): `personal.key` (Vergütungsdaten), `buchhaltung/zugang.key` (Mailzugänge), `app_secret`. Das Programm führt diese Schlüssel in der **Schlüsselsicherung** (Verwaltung → Datensicherung) einzeln auf. **Außerhalb jeder Sicherung:** Konfiguration unter `/etc/opa-peters` (z. B. Push-Schlüssel, Notfallzugang) – bitte getrennt sichern.
- **Wiederherstellung getestet (Entwicklungsrechner):** sicherungstest 58/58 inkl. Prüfwiederherstellung in eigener Umgebung (Programm startet, Zählstände stimmen, Vergütungsdaten ohne Schlüssel als „nicht lesbar“ erkannt, es entsteht **kein** neuer Schlüssel). **Auf dem Server nicht ausgeführt.**
- **Externe Sicherung (nach Ihrer Freigabe):** kostenlose/vorhandene Wege: (a) Sicherungsdatei auf einen anderen STRATO-Speicher (HiDrive/Webspace-Anteil im Tarif, wenn enthalten), (b) wöchentlich per Hand auf Ihren Mac laden, (c) verschlüsselte Kopie an einen Cloud-Speicher, den Sie bereits besitzen. Das Archiv ist verschlüsselt; das Sicherungskennwort liegt getrennt (Passwortmanager/Papier).
- **Probe-Wiederherstellung auf dem Server** vor jedem Go-Live: Abschnitt 15.

## 13. E-Mail, Push

- **STRATO-Mail:** vorbereitet für Kundenverkehr, Lieferantenrechnungen, Belege, Gesendet-Ordner, Nachrichtenkennungen, Doppelimport-Schutz, gemeinsame Ablage, Rechte. Zugangsdaten werden **nur** in der geschützten Datei `buchhaltung/zugang.key`-verschlüsselt auf dem Server abgelegt (Eingabe in der Verwaltung, nie im Chat oder Repository). **Es wurden keine echten Mails abgerufen oder gesendet.**
- **Push:** Das Werkzeug `werkzeuge/vapid_schluessel_erzeugen.py` erzeugt die Schlüssel auf dem Server (kein Fremddienst, keine Kosten). Es überschreibt **nie** vorhandene Schlüssel. Befehl: `sudo python3 werkzeuge/vapid_schluessel_erzeugen.py`, danach Dienst neu starten und Schlüssel in die Schlüsselsicherung. Echte Zustellung nur nach Ihrer Freigabe an benannten Testgeräten.

## 14. Gerätetests – was ich NICHT prüfen konnte

Bisher nur **Browser-Simulation** (Chrome mit Handy-/Tablet-Bildschirmgröße), **keine echten Geräte**. Bitte nach Einrichtung der Testinstanz (je 5 Minuten):

1. **iPhone (Safari):** anmelden, Menü „Mehr“, Suche tippen, Einstellungen → Meldungen: Bereiche auf/zu. „Zum Home-Bildschirm“ hinzufügen.
2. **iPad:** Produktionsseite und Kalender; Standortgerät `/standort/zeit` mit Mitarbeiter-PIN ein-/ausstempeln.
3. **MacBook (Safari + Chrome):** Verwaltung, Suche, Download Steuerberaterpaket.
4. **Gemeinsames Standort-Tablet:** Abmelden nach Gebrauch; zweiter Mitarbeiter stempelt – prüft, dass keine fremden Daten sichtbar bleiben.
5. Rückmeldung je Gerät: lädt zügig? Knöpfe erreichbar? Schrift lesbar? Etwas abgeschnitten (bekannt: Geräteknöpfe am rechten Rand auf kleinen Handys minimal)?

## 15. Kontrollierter Go-Live-Plan (Vorschlag)

**Voraussetzung:** Blocker B-1 bis B-4 und B-7 aufgehoben; Ihre schriftliche Freigabe der Veröffentlichung.

1. **Zeitpunkt:** ruhiger Tag außerhalb der Eisssaison-Spitzen, nicht an Abholtagen/Monatsende; Fenster ca. 3 Stunden; alle Standorte vorab informiert.
2. **T-7 Tage:** Testinstanz mit anonymisierter Produktivkopie (`testumgebung.sh daten`) – vollständiger Funktionstest durch Sie; Zählstände vorher/nachher je Tabelle protokolliert.
3. **T-1:** Probe-Wiederherstellung einer echten Sicherung in der Testumgebung, Programm startet, Kerngeschäft läuft; Schlüssel getrennt gesichert und gegengeprüft.
4. **T-0 Start:** letzte Sicherung (verschlüsselt, extern kopiert); Zählstände festhalten (Aufträge, Bestellungen, Zeiten, Artikel, Rezepte, Inventuren).
5. **Update:** `./update.sh` (Sicherung, neuer Stand, Prüfung, Neustart). Migrationen laufen automatisch und additiv.
6. **Prüfung sofort:** Zählstände gleich; Anmeldung aller Rollen; je Standort eine Testbestellung (danach als Test markieren/löschen nach Ihrer Freigabe); Zeiterfassung; Suche; Sicherung läuft.
7. **Beobachtung:** 48 Stunden engmaschig (Fehlerprotokoll, Rückmeldungen der Standorte).
8. **Rückrollentscheidung:** bis 2 Stunden nach dem Update **kein** Datenverlust, wenn zurückgerollt wird; danach nur nach Abwägung.
9. **Rückrollen ohne Datenverlust:** `./update.sh zurueck` setzt **nur das Programm** zurück; die Datenbank bleibt, alle in der Zwischenzeit entstandenen Aufträge und Arbeitszeiten **bleiben erhalten**. **Niemals** eine alte Datenbank blind über neue Geschäftsdaten spielen: vorher `verlustvorschau.py` ausführen, es zeigt, was verloren ginge.
10. **Danach:** Alte Push-Geräte müssen Push neu einrichten (Ihre bestätigte Abschaffung des Rundrufs).

## 16. Messungen (Entwicklungsrechner, 2 Kerne, künstliche Daten)

Je 1.500 Kundenbestellungen, Produktionsaufgaben, E-Mails, 3.000 Zeitbuchungen, 60 Mitarbeiter, Suchindex vollständig. Mittelwerte in Millisekunden aus je 3 Aufrufen (erster Aufruf nicht gezählt). **Vorher** = Stand am Ende von AP12, **nachher** = AP13 (Rechte je Anfrage nur einmal berechnet).

| Seite | AP12-Stand (ms) | AP13-Stand (ms) |
|---|---:|---:|
| Verwaltung: Übersicht | 370 | 284 |
| Standort-Liste | 53 | 39 |
| Interne Bestellungen | 56 | 31 |
| Kundenbestellungen | 164 | 54 |
| Kundenbestellungen: Kalender | 91 | 54 |
| Aufträge | 77 | 142 |
| Produktion | 132 | 114 |
| Firmenkalender | 77 | 63 |
| Artikelverwaltung | 57 | 35 |
| Lieferanten | 59 | 32 |
| Rezepte | 48 | 34 |
| Inventur | 68 | 28 |
| Rechnungen | 105 | 34 |
| Buchhaltungsassistent | 52 | 31 |
| Personal | 203 | 188 |
| Zeitfreigaben | 408 | 345 |
| Globale Suche | 85 | 100 |
| Meldungen | 62 | 52 |
| Öffentlicher Shop | 4 | 6 |

| Gleichzeitige Benutzer | AP12: Mittel / 95 % (ms) | AP13: Mittel / 95 % (ms) | Fehler |
|---|---|---|---|
| 5 | 573 / 2768 | 385 / 2181 | 0 / 0 |
| 15 | 1869 / 9813 | 1235 / 7315 | 0 / 0 |

Grenzen: 15 gleichzeitige Benutzer, die alle zwölf Seiten nacheinander laden, sind auf 2 Kernen deutlich langsamer (95 %-Wert 7,3 s); für den realen Betrieb (wenige gleichzeitige Verwaltungsnutzer) unkritisch, **auf dem Zielserver neu zu messen** (B-10). Fehler: 0. Länger laufende Aufgaben (Mailabruf, Rechnungslesen, Sicherung, Export, Indexpflege, Meldungsverarbeitung) laufen im Hintergrund mit Wartezeit zwischen den Läufen (Indexpflege passt sich ihrer Dauer an) und blockierten in den Tests keine Bedienung. **Nicht gemessen:** öffentlicher Shop unter Last mit echten Bestellungen (Shop aus).

## 17. Durchgängige Abläufe (Ende-zu-Ende) – jetzt als zusammenhängende Ketten getestet

`werkzeuge/ap13_ende_zu_ende.py` führt sieben echte Ketten in **einer** Instanz aus (echte Anfragen an die Oberfläche und die signierte Schnittstelle; Daten gehen von Schritt zu Schritt weiter):

| Kette | Verlauf (Übergaben zwischen den Bereichen) |
|---|---|
| E1 Eistorte | Webseite übergibt Bestellung → Auftrag mit Posten → Produktionsaufgaben (Herstellung, Dekoration) mit Fälligkeit → Meldung → Suche → nur der richtige Standort sieht sie → falsche PIN wirkungslos → Abholung mit PIN (abgeholt, bezahlt, Rechnung nötig, Mitarbeiter im Verlauf) → Rechnungswunsch erledigt → erneute Übergabe erzeugt nichts doppelt |
| E2 Vitrine | Bestellung mit Rückgabetermin → eine Herstellungsaufgabe → Rückgabenseite und Kalender → Rückgabe erfassen → zweite Erfassung abgelehnt |
| E3 Änderungswunsch | Wunsch am Standort (PIN) → Auftrag unverändert → Meldung → Genehmigung mit Bearbeitung → Auftrag **und Produktionsaufgaben** wandern auf den neuen Termin → Verlauf bewahrt den alten → erneute Webseiten-Übergabe überschreibt nichts → keine Kundenmail |
| E4 Rechnung → Kalkulation | PDF hochladen → keine Preisänderung durch Upload → Sammelübernahme lässt die auffällige Position (+50 %) aus → Einzelbestätigung → neue Einkaufspreise mit Verlauf und Beleg → Rezeptkalkulation rechnet neu → Auswirkung offen, Verkaufspreis unverändert → bewusste Übernahme mit Prüfkennung → Preisverlauf |
| E5 Kontoauszug → Steuerberater | CSV importieren, Doppelimport ohne Doppelbuchungen → Belege → Abgleich → Rest „kein Beleg“ → Monat vollständig/übergeben → Paket (ZIP, fünf Ordner, beide Beleg-PDFs, Bankbewegungen) |
| E6 Zeit → Lohnvorbereitung | Übernahme (Löhne verschlüsselt, nicht mehr im Klartext) → PIN am Standortgerät → Beginn, Pause, Ende → Rohbuchungen → Freigabe → Lohnvorbereitung zeigt Stunden und Lohn (nur Geschäftsführung; Verwaltung und Standort sehen ihn nicht) |
| E7 Wiederherstellung | Datensicherung + getrenntes Schlüsselpaket (inkl. Push-Schlüssel) → neue leere Instanz aus Paket und Schlüsseln → Aufträge, Aufgaben, Rechnungen, Arbeitszeiten, Buchhaltung vollständig → Lohn **wieder entschlüsselbar** → Freigabe bleibt bestätigt |

Dazu `ap13_rueckrollen.py` (Rückrollen mit neuen Daten, 23 Prüfungen) und die Mengentests (`bestelltest` mit 2.000 Bestellungen 118/118, `ap12test_web` mit 40.000 Suchzeilen 106/106).
**Weiterhin nicht abgedeckt:** echtes Postfach (Auftragsmail → Auftrag), echte Rechnungen/CAMT, echtes Push, echter Server, echte Geräte, WordPress-Reservierung (Mehrtagesreservierung nur im neuen, abgeschalteten Shop: shoptest).
Der nach der Reihenfolge des Masterauftrags „E-Mail-Zuordnung“ eines Szenarios bleibt durch auftragstest/nachbesserungstest abgedeckt.

Ergebnisse aller Testprogramme: `docs/TESTPROTOKOLL.md`.

## 18. Personal (Prüfung)

Die offene Checkliste für Steuerberater/Arbeitsrecht (`PRUEFLISTE_STEUERBERATER_AP11.md`, `AP11_BERECHNUNGSANNAHMEN.md`) bleibt verbindlich: Feiertage, Urlaubsentgelt, Krankheit, unregelmäßige Arbeitszeiten, Arbeitszeitkonten, Minusstunden, Vergütungsänderungen, Aufbewahrung. **Keine ungeprüfte Regel ist als endgültig aktiviert.** Die Lohnvorbereitung bleibt eine organisatorische Vorbereitung für den Steuerberater, keine Lohnabrechnung.

## 19. Letzte Nachbesserungen vom 14.12.2026 (nach Ihrer bedingten Abnahme)

### 19.1 F-1 Standortrechte – behoben
Standortleitungen arbeiten weiter mit persönlichen Verwaltungskonten. Die Standortbeschränkung wird jetzt **zentral an der Datenbankverbindung** erzwungen (nicht pro Seite): Jede Leseabfrage eines eingeschränkten Kontos auf Verwaltungs-, Standort- und Schnittstellenadressen wird serverseitig auf die zugeordneten Standorte begrenzt.
Abgedeckt: Kundenbestellungen (samt Posten, Verlauf, Änderungswünschen, Mails, Dokumenten), interne Bestellungen, Produktionsaufgaben, Kalenderereignisse, Arbeitszeiten, Mitarbeiterzuordnungen (Stammdaten, Vergütung, Abwesenheiten, Urlaub, Konten), Reservierungen, Suche, Meldungen (auch die Anzeige-Zähler und das Push-Ziel), Exporte, Schnittstellen und Kennzahlen des Dashboards.
Regeln: Standortleitung ohne Zuordnung sieht nichts; mit Zuordnung nur diese Standorte; Datensätze ohne Standort sind für eingeschränkte Konten unsichtbar; andere Rollen ohne Zuordnung bleiben uneingeschränkt; Hintergrundabgleiche (Suchindex, Meldungen) laufen bewusst ohne Filter und prüfen danach je Konto. Schreibende Abfragen werden nicht verändert (dort gelten die bisherigen Rechteprüfungen).
Nachweis: `werkzeuge/ap13_standortfilter_web.py` 18/18 plus alle bisherigen Tests. **Grenze:** Wer neue Lese-Abfragen auf Tabellen mit Standortbezug einführt, muss sie in `zugriffsstandorte._bedingungen()` eintragen – sonst sind sie ungefiltert (Hinweis in `CLAUDE.md`).

### 19.2 Entwicklungsinstanz, Versionsanzeige, sicheres Update
Siehe Abschnitt 11 und `docs/TESTUMGEBUNG.md`. Neu: Seite *System*, Modul `systemstand.py`, `verwaltung_system.py`, Hilfsskript `werkzeuge/test_update_wrapper.sh`, neu gefasstes `testumgebung.sh`. Nachweis: `ap13_system_web.py` 18/18; Probelauf des Update-Skripts mit Platzhaltern (gültiges Update, Rückkehr bei kaputtem Programm und bei fehlgeschlagener Funktionsprobe, Einschleusversuche, unbekannte Stände, verlinkte Wunschdatei).

### 19.3 Ende-zu-Ende und Rückrollen
Abschnitt 17 und `docs/WIEDERHERSTELLUNG.md` Abschnitt 10. **Gefunden und in der Anleitung korrigiert:** In `WIEDERHERSTELLUNG.md` 3.4 fehlte der Schritt, die **Datenbanken** (liegen im Paket im Ordner `datenbanken`) einzuspielen – nur der Ordner `daten` wäre zurückgekommen. Behoben und im Test E7 praktisch durchgespielt.
**Gefunden (Sicherheit beim Zurückrollen):** Ein älterer Programmstand kennt die Standortzuordnung nicht; dort sehen Standortleitungen wieder alle Standorte. Siehe Abschnitt 10 der Wiederherstellungsanleitung.

### 19.4 Anforderungsmatrix für alle nummerierten Anforderungen
`docs/ANFORDERUNGSMATRIX.md` (erzeugt von `werkzeuge/anforderungsmatrix.py`): **alle 300** einzeln nummerierten Anforderungen des Pflichtenhefts (G, E, B, AP01-1 … AP13-11, N, A, FB, NB) mit Stand und Nachweis. **Ehrlich:** Der Nachweis ist der Prüfumfang des Arbeitspakets, **nicht** je Anforderung ein einzelner Testfall; Gerätetests, Druck, Server und echte Daten sind als offen markiert.

### 19.5 WordPress und Vitrinenpreise
Die künstlichen Preise des neuen Shops (120/270/420 €) sind **nicht verbindlich** (Ihre Festlegung). Nur lesend geprüft, nichts verändert:
- Die Internetseite läuft als selbst gehostete WordPress-Seite (Jetpack-Anbindung) bei STRATO; Domain und Mail bei STRATO.
- **Amelia** führt **einen** Dienst „Eisvitrine 4 Schalen“: 280 €, 24 Stunden, Kapazität 1, 0 Termine in den nächsten 90 Tagen. Varianten (groß/klein), Gerätebestand (geplant 3 große + 2 kleine), Reservierungsregeln, Mietdauer-Zuschläge und bestehende Reservierungen stehen dort **nicht** erkennbar.
- Das eigene Plugin „OPA PETERS Bestell- & Reservierungssystem 2.0.0“ und „Abholkalender Saisonkorrektur“ geben **keine** lesbaren Schnittstellen frei. Welches System die Reservierung tatsächlich führt, ist **ohne Plugin-Export nicht feststellbar**.
- **Deshalb nichts übernommen.** Weder Preise noch Bestand noch Regeln noch Reservierungen wurden in unser System übernommen (kein zweites produktives Reservierungssystem, Shop bleibt aus, Seite unverändert).
- **Was ich von Ihnen brauche:** den Export laut `docs/ANLEITUNG_WORDPRESS_EXPORT.md` (oder Dateizugang), plus Ihre Entscheidung, welche Preise gelten. Danach prüfe ich und übernehme – geprüft, nicht blind.

### 19.6 Sicherung
Schlüsselpaket enthält jetzt auch Push-Schlüssel und Mailzugang (außerhalb des Datenordners). Tägliche verschlüsselte **externe** Sicherung ist vorbereitet (`werkzeuge/extern_sicherung.sh`, systemd-Timer), kostenlos, **noch nicht eingerichtet** (Ziel nach Ihrer Wahl; `WIEDERHERSTELLUNG.md` Abschnitt 11).

### 19.7 Freigabe-Checkliste (aktualisiert)
Bevor veröffentlicht wird, braucht es **alle** folgenden Punkte (jeder ist heute offen, außer wo anders vermerkt):
1. Entwicklungsinstanz auf dem Server läuft, `pruefen` ist grün, Sie haben sie im Browser ausprobiert.
2. Ein Probe-Update und ein Probe-Rückrollen auf der Testinstanz.
3. Vollständige Wiederherstellung auf dem Server geprobt (Datenbanken **und** Schlüssel).
4. Tägliche externe Sicherung läuft und ein Paket liegt dort.
5. Vitrinenpreise/-bestand/-regeln entschieden und aus dem echten System übernommen.
6. Mailzugang eingetragen und mit echtem Postfach getestet; Push-Schlüssel erzeugt und auf echten Geräten geprüft.
7. Gerätetests (Abschnitt 14).
8. Steuerberater-Prüfliste (Lohnvorbereitung, Buchhaltung).
9. Messungen auf dem Zielserver wiederholt.
10. Ihre ausdrückliche, **gesonderte** Freigabe der Veröffentlichung (die Abnahme eines Arbeitspakets ist keine Freigabe).


## 20. Abschlussauftrag vom 14.12.2026 11:19 – direktes Produktivupdate

**Entscheidung:** kein Testserver, keine dauerhafte Testinstanz, keine neue Subdomain, keine zusätzliche Software, keine weiteren Arbeitspakete (Abschnitte 11/17/19 zur Testinstanz sind damit gegenstandslos; nichts wurde gelöscht).

1. **Einspielweg:** `update.sh` neu (siehe `docs/EINSPIELPLAN.md`, CHANGELOG). Unterschied zum alten Skript: bestimmter freigegebener Commit statt `git pull`; feste Pakete statt unfixierter Installation als root; verschlüsselte Sicherung mit Wiederherstellungsprobe; Schlüsselpaket; Migrationsprobe an Kopie; umfassende Funktionsprüfung; Rückweg ohne Datenverlust.
2. **Befund und Korrektur (Schreibzugriffe nach Standort):** vorher nur Lesefilter. Jetzt Schreibfilter (UPDATE/DELETE) und Anlege-Prüfung (INSERT). Test mit Gegenprobe.
3. **Befund und Korrektur (Rückschritt):** ältere Stände ignorieren die Standortzuordnung → Rückroll-Schutz sperrt betroffene Konten; im Test nachgestellt.
4. **Server:** von hier nicht erreichbar (kein SSH). Rein lesende Bestandsaufnahme `werkzeuge/server_pruefung.sh`; Befehle für das MacBook im Einspielplan.
5. **Bewusst aus:** öffentlicher Shop, neue Mailfunktionen, Push, weitere Unternehmen, endgültige Lohnvorbereitung. Bestehende Schnittstellen unverändert. WordPress/Mail der Internetseite blockieren das Einspielen nicht.
6. **Freigabecheckliste (alle müssen erfüllt sein):** ① Bestandsaufnahme ausgewertet ② `update.sh pruefen` bestanden ③ Schlüsselpaket auf dem Mac, Kennwort im Passwortmanager ④ ausdrückliche Freigabe des Betreibers im Chat mit Commit ⑤ ruhige Zeit ohne Bestellbetrieb.
