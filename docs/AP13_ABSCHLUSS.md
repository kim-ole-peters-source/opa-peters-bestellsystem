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
- **Nicht lösbar:** Auf **Verwaltungs-Listenseiten** (z. B. „Alle Kundenbestellungen“) werden Standortleitungen **nicht** nach Standort gefiltert; nur Suche, Detailseiten und Meldungen. Offener Befund **F-1**: Standortleitungen sollten vorerst das Standortgerät statt der Verwaltung nutzen, oder Sie entscheiden, die Listen ebenfalls zu filtern (eigenes Paket).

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
| Offene Sicherheitsbefunde | **F-1** (Listen ohne Standortfilter). Sonst keine bekannten |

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
7. **Entscheidung F-1** (Standortleitung nur am Gerät oder Listen filtern).
8. **Calder-Schrift:** Datei mit Lizenz liefern, sonst bleibt die Ersatzschrift. Im Projekt und auf der Website **nicht** gefunden (Website nennt keine Schrift; Elementor mit Google-Schriften).

## 11. STRATO-Zugang und geschützte Entwicklungsinstanz (höchste organisatorische Priorität)

**Was Sie von Hand tun müssen (einmalig, ca. 20 Minuten, ohne Programmierkenntnisse):**

1. Prüfen Sie im STRATO-Kundenservicebereich, welches Produkt Sie haben. Für Root-Zugang und Dienste braucht es einen **Server** (VPS/Root-Server oder Managed Server mit SSH). Reines Webhosting reicht nicht für `bestellung.opapeters.de` – Sie haben es bereits laufen, also existiert es. Notieren Sie nur den **Produktnamen**.
2. Legen Sie auf dem Server einen **neuen Benutzer „entwicklung“** an (STRATO-Oberfläche oder per SSH) und hinterlegen Sie meinen **öffentlichen SSH-Schlüssel** (ich liefere ihn auf Anfrage, er ist harmlos). Kein Passwort wird im Chat geteilt.
3. Dieser Benutzer darf **nur** (`sudo`-Regel auf genau diese Befehle): `/opt/opa-peters/app/testumgebung.sh` (alle Unterbefehle). **Kein** Zugriff auf `/var/lib/opa-peters` und `/etc/opa-peters`.
4. Falls kein Root möglich ist: genügt ein **zweiter Ordner und ein zweiter Port**; sonst Alternative: kleine zweite STRATO-Instanz (kostet dann extra, nur mit Ihrer Zustimmung).

**Was ich danach einrichte:** `sudo ./testumgebung.sh einrichten` (eigener Ordner `/opt/opa-peters/test`, eigene Daten `/var/lib/opa-peters-test`, eigener Port 8099, nur von innen erreichbar, `TEST_MODUS=1`: kein Mail, kein Push). Dann `kuenstlich` (künstliche Daten). Für **Ihren Browser** brauche ich eine **geschützte HTTPS-Adresse**, z. B. `test.opapeters.de` hinter dem vorhandenen Webserver mit Zugangsschutz (Passwort) und Ihrer festen IP erlaubt. Dazu müssen Sie bei STRATO **einen DNS-Eintrag** für die Unterdomäne anlegen (Z6). Kosten: Unterdomäne und Zertifikat sind bei STRATO üblicherweise ohne Aufpreis, **ich führe keine Kosten ein ohne Ihre Zustimmung**.

Warum auf demselben Server? Das ist laut `CLAUDE.md` erlaubt (Testumgebung derselben Anwendung). **Bedingung:** Die Produktivdaten dürfen von der Testinstanz nicht lesbar sein (Dateirechte) und die Last darf den Betrieb nicht stören. Ist das auf dem Tarif nicht sicher machbar, ist die Alternative eine zweite kleine Instanz. Das entscheiden wir mit den realen Zahlen.

**Dev-Updates (Abschnitt 11 der Aufgabe):** `testumgebung.sh stand <zweig>` setzt die Testinstanz auf einen freigegebenen Zweig aus GitHub; vorher wird automatisch gesichert, danach läuft eine Prüfung; zurück per `update.sh zurueck`-Prinzip. Es gibt **keinen** beliebigen Befehl aus der Verwaltung und keinen Root-Zugriff des Webservers. **Noch nicht umgesetzt:** Anzeige von Stand/Commit/Arbeitspaket/Datum in der Oberfläche – das braucht die Testinstanz zur Abnahme und wird mit ihr gebaut (kein zusätzlicher Funktionsumfang vor dem Test).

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

## 17. Durchgängige Abläufe (Ende-zu-Ende)

Es gibt **keine** einzelne Testdatei, die alle 15 Abläufe am Stück ausführt. Jeder Ablauf ist durch bestehende Fachtests abgedeckt, die Abschnitte der Kette prüfen:

| Ablauf | Abgedeckt durch | Lücke |
|---|---|---|
| Eistorte von Bestellung bis Abholung | auftragstest(_web), produktionstest | Mail/Zahlung real |
| Vitrine von Reservierung bis Rückgabe | shoptest, produktionstest (Rückgaben) | Reservierung in WordPress ungeklärt |
| Mehrtagesreservierung, erneute Verfügbarkeit | shoptest T2h, termine | wie oben |
| Änderungswunsch → Produktionsaufgabe | auftragstest, produktionstest | – |
| Interne Bestellung → Lieferantenliste | bestelltest | – |
| Lieferantenrechnung → Preisänderung | ap09test | echte Rechnungen |
| Preisänderung → Kalkulation | ap09test, ap09nachbesserungstest | – |
| Inventur → eingefrorene Bewertung | ap09test | – |
| Kontoauszug → Steuerberaterpaket | ap10test | echtes CAMT |
| Zeiterfassung → Freigabe → Lohnvorbereitung | ap11test, ap11test_web | fachliche Regeln offen |
| Urlaub → Firmenkalender | ap11test_web | – |
| Auftragsmail → Auftrag | auftragstest, nachbesserungstest | echtes Postfach |
| Globale Suche, Meldungen | ap12test_web, ap13test_web | Push real |
| Sicherung und Wiederherstellung | sicherungstest, lasttest | Server |

**Alle Tests dieses Laufs (14.12.2026, künstliche Daten):** ap13test_web 58/58 · ap12test_web 101/101 (ohne Datenmenge; mit 40.000 Zeilen zuvor 106/106) · ap11test 161/161 · ap11test_web 58/58 · ap10test 114/114 · ap10test_web 90/90 · ap09test 85/85 · ap09nachbesserungstest 42/42 · ap09test_web 119/119 · produktionstest 90/90 · produktionstest_web 111/111 · auftragstest 68/68 · auftragstest_web 70/70 · shoptest 122/122 · shoptest_web 71/71 · bestelltest (ohne Datenmenge) 108/108 · nachbesserungstest 42/42 · sicherheitstest 31/31 · sicherungstest 58/58 · lasttest 11/11 · oberflaechentest 16/16 · stammdatentest 85/85 gegen beide alten Stände · Zugangsprüfung 0 Befunde. **Fehlgeschlagene Prüfungen im Verlauf (alle auf Ursache geprüft, keine Erwartung nur zur Grünfärbung geändert):** vier Rechte-Befunde der Zugangsprüfung und drei Eingabeprüfungen → **echte Fehler behoben** (F-2, F-3, F-4, Navigationslinks); zwei Testannahmen (Suchecho, unscharfe Treffer) waren falsch und wurden begründet korrigiert; drei Altest-Setups (ap11/ap12 Standortleitung) um die jetzt vorgeschriebene Standortzuordnung ergänzt. **Nicht ausgeführt:** `bestelltest` mit voller Datenmenge, Bildschirmfototests der AP12-Handyseite nach der Einklapp-Änderung, alle Tests auf dem Server.

## 18. Personal (Prüfung)

Die offene Checkliste für Steuerberater/Arbeitsrecht (`PRUEFLISTE_STEUERBERATER_AP11.md`, `AP11_BERECHNUNGSANNAHMEN.md`) bleibt verbindlich: Feiertage, Urlaubsentgelt, Krankheit, unregelmäßige Arbeitszeiten, Arbeitszeitkonten, Minusstunden, Vergütungsänderungen, Aufbewahrung. **Keine ungeprüfte Regel ist als endgültig aktiviert.** Die Lohnvorbereitung bleibt eine organisatorische Vorbereitung für den Steuerberater, keine Lohnabrechnung.
