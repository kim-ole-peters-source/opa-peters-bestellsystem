# Testprotokoll

**Letzte Aktualisierung:** 1. Januar 2027 (Aufbau „Heute zuerst“; Buchhaltung entfernt)

Jeder Test wird hier festgehalten: was geprüft wurde, womit, was herauskam –
und was **nicht** geprüft wurde. Ein Arbeitspaket gilt erst als fertig, wenn
seine Tests hier stehen.

**Syntaxprüfungen sind kein Beleg für funktionierende Geschäftsprozesse.**
Darum gibt es vier Stufen.

## Bereich „Neu eingegangen“ (01.01.2027, Zweig `dev/neue-auftraege-oben-2026-12-30`)

Entwicklungsrechner, künstliche Daten, Chromium, Zeitzone Europe/Berlin. Neu: `neue_auftraege_web` (Ansehen, Drucken, Ablegen, Umstellung der Datenbank, Unternehmen, Standortkonto, Suche, Kalender, Computer und Handy).

| Test | Ergebnis |
|---|---|
| `neue_auftraege_web` | 35/35 |
| `auftragstest_web` / `auftragsstand_web` / `sammelbearbeitung_web` / `standortgeraet_web` | 112/112 · 24/24 · 91/91 · 48/48 |
| `produktionstest_web` / `uxtest_web` / `suchtest_web` / `oberflaechentest` | 140/140 · 69/69 · 82/82 · 15/15 |
| `ap13_ende_zu_ende` / `ap13_standortfilter_web` / `ap13_schreibrechte_web` | 62/62 · 20/20 · 7/7 |
| `kundenmail_aus_test` / `wordpress_bestelllink_test` | 15/15 · 29/29 |
| `auftragsansicht_test`, `auftragswarnung_mobil_test`, `abholtage_test` | bestanden |
| Mandantenbericht | 0 offene Abfragen |

**An das neue Verhalten angepasst:** `auftragstest_web` (neue Aufträge erst oben, nach dem Ablegen beim Abholtag; V1g0 neu), `auftragsstand_web` (legt den Auftrag zuerst ab), `kundenmail_aus_test` (Hinweis endet nicht mehr nach 7 Tagen).
**Nicht bestanden, im Vorstand `dfa57c6` auf demselben Rechner genauso:** `auftragstest` 68/70 (M1f, M1g); `produktionstest` 15 Prüfungen (am 30.12. noch 98/98; der Test arbeitet mit dem festen Tag 14.12.2026, vermutlich liegt es am Jahreswechsel, nicht untersucht); `ap12test_web` bricht nach N1 ab, der Rest dieses Tests lief deshalb nicht. `uxtest_web` lief erst einzeln durch, neben anderen Tests zweimal Zeitüberschreitung.
**Nicht ausgeführt:** Shop-, Rezepte-, Personal-, Sicherungs-, Update- und Rückrolltests, echter Drucker, echte Handys, echte Daten, nichts auf dem Server.

## Stand am Auftrag aus Produktion und Abholung (30.12.2026, Zweig `dev/auftragsstatus-aus-produktion-2026-12-30`)

Entwicklungsrechner, künstliche Daten, Chromium, Zeitzone Europe/Berlin. Neu: `auftragsstand_web` (Weg über die echten Seiten: Auftrag anlegen, Produktion melden, Abholung mit PIN, Rechnung erstellen; Liste, Auftragsakte und Auftragsliste müssen denselben Stand zeigen).

| Test | Ergebnis |
|---|---|
| `auftragsstand_web` | 24/24 |
| `auftragstest_web` / `standortgeraet_web` / `sammelbearbeitung_web` / `ap13_standortfilter_web` / `produktionstest` | 111/111 · 48/48 · 91/91 · 20/20 · 98/98 |
| `produktionstest_web` / `uxtest_web` / `suchtest_web` / `oberflaechentest` / `abholtage_test` | 172/172 · 69/69 · 82/82 · 15/15 · 20/20 |
| `ap13_ende_zu_ende` / `ap13_schreibrechte_web` / `wordpress_bestelllink_test` | 62/62 · 7/7 · 29/29 |
| Mandantenbericht | 0 offene Abfragen |

**Aus früheren Protokollen bekannt:** `auftragstest` 68/70 (M1f, M1g).
**Nicht ausgeführt:** Shop-, Rezepte-, Personal-, Sicherungs- und Updatetests (Bereiche unverändert), echte Daten, echte Geräte, nichts auf dem Server.

## Abholung ab 12 Uhr und fester Abholort (30.12.2026, Zweig `dev/abholung-ab-12-uhr-2026-12-30`)

Entwicklungsrechner, künstliche Daten, Chromium, Zeitzone Europe/Berlin. Neu: `auftragstest_web` V4s bis V4v (Uhrzeit) und V1a2 bis V1a6 (Abholort), `auftragstest` A1d2/A1d3, `uxtest_web` U5e, `erinnerungen_test` E4. Umgestellt: `shoptest` T3e, T12b, T12f bis T12h (nur noch Schwarzenbek). Tests mit Büchener Aufträgen verlegen sie jetzt über die Verwaltung.

| Test | Ergebnis |
|---|---|
| `auftragstest_web` / `standortgeraet_web` / `sammelbearbeitung_web` / `suchtest_web` / `uxtest_web` / `oberflaechentest` | 111/111 · 48/48 · 91/91 · 82/82 · 69/69 · 15/15 |
| `produktionstest` / `produktionstest_web` / `abholtage_test` | 98/98 · 172/172 · 20/20 |
| `shoptest` / `shoptest_web` / `bestellabgleich_test` / `wordpress_bestelllink_test` / `erinnerungen_test` | 122/122 · 71/71 · 44/44 · 29/29 · 21/21 |
| `ap13_standortfilter_web` / `ap13_schreibrechte_web` / `ap13_ende_zu_ende` | 20/20 · 7/7 · 62/62 |
| Mandantenbericht | 0 offene Abfragen |

**Schlägt fehl, am Ausgangsstand `271fe09` am selben Tag genauso:** `ap12test_web` P30 und M2 (Suchtempo bei sehr vielen Datensätzen), `ap13test_web` 56/58 (A10, A16), `mailkonten_web` 11/16 (W1, W5, W6, W12, W13), `update_skript_test` ab `75a9ce8` 42/43 (nur B2a).
**Aus früheren Protokollen bekannt:** `auftragstest` M1f, M1g; `nachbesserungstest` N6h; `ap13_rueckrollen` gegen `75a9ce8` R4b.
**Einmalig:** `auftragstest_web` V1g schlug in einem Lauf fehl und bestand danach in allen weiteren; Ursache nicht gefunden.

**Nicht ausgeführt:** Rezepte-, Personal- und Sicherungstests (Bereiche unverändert), echte Daten, echte Geräte, nichts auf dem Server.

## Produktion ohne „Konflikt“ (30.12.2026, Zweig `dev/produktion-ohne-konflikt-2026-12-30`)

Entwicklungsrechner, künstliche Daten, Chromium, Zeitzone Europe/Berlin. Prüfungen, die das alte Schild verlangten, sind auf das neue Verhalten umgestellt (P5d bis P5h, P6a, W2n, W6k, W6l, N1); neu P5e2 bis P5e5 (Wiederöffnen, Fertigmelden, alte Schilder beim Start auflösen, zweiter Start) und P5j (von Hand gewählter Tag nach der Abholung).

| Test | Ergebnis |
|---|---|
| `produktionstest` / `produktionstest_web` / `abholtage_test` | 98/98 · 172/172 · 20/20 |
| `auftragstest_web` / `uxtest_web` / `sammelbearbeitung_web` / `standortgeraet_web` / `suchtest_web` / `shoptest_web` / `oberflaechentest` | 102/102 · 69/69 · 91/91 · 48/48 · 82/82 · 71/71 · 15/15 |
| `ap13_standortfilter_web` / `ap13_schreibrechte_web` / `ap13_zugangspruefung` / `ap13_ende_zu_ende` | 20/20 · 7/7 · durchgelaufen · 62/62 |
| `ap13_rueckrollen` gegen `75a9ce8` | 28/29, nur R4b wie bisher |
| `update_skript_test` ab `75a9ce8` | 42/43, nur B2a wie bisher |
| `ap12test_web` | 104/106 (P30, M2 wie bisher) |

**Nicht ausgeführt:** Rezepte-, Personal- und WordPress-Tests (Bereiche unverändert), echte Daten, echte Geräte, nichts auf dem Server.

## „Heute“ mit Kalenderleiste (30.12.2026, Zweig `dev/heute-kalenderleiste-2026-12-30`)

Entwicklungsrechner, künstliche Daten, Chromium, Zeitzone Europe/Berlin. `uxtest_web` U5 bis U6 auf die Kalenderleiste umgestellt; neu U5d bis U5i und U8b (Tag antippen, Tag ohne Abholung, fehlende Uhrzeit, unsinnige Adressen, Produktion je Tag, Rolle Produktion ohne Kundennamen, Lage am Handy und iPad, Standortfilter bleibt).

| Test | Ergebnis |
|---|---|
| `uxtest_web` / `ap13_standortfilter_web` / `oberflaechentest` | 69/69 · 20/20 · 15/15 |
| Vor der letzten Anpassung der Leiste am Handy: `auftragstest_web` / `produktionstest_web` / `shoptest_web` | 102/102 · 140/140 · 71/71 |
| Sichtprüfung voller und ruhiger Tag (Computer, iPad, Handy) | gefunden und behoben: Leiste lag am Handy über den unteren Knöpfen |
| Mandantenbericht | 0 offene Abfragen |

**Schlägt fehl, aber ebenso ohne diese Änderung (`d522315` am selben Rechner):** `ap12test_web` 104/106 (P30 Wortlaut des Abbruchgrunds, M2 Suchtempo).

**Nicht ausgeführt:** übrige Prüfprogramme (Bereiche unverändert), echte Geräte, Safari, echte Daten, nichts auf dem Server.

## Freigegebene Abholzeit (30.12.2026, Zweig `fix/abholzeit-freigabe-2026-12-30`)

Entwicklungsrechner, künstliche Daten. Neu: V4h bis V4r in `auftragstest_web` (Meldung am Standort, Genehmigung, Startseite „Heute“). Der Fehler ließ sich mit denselben Prüfungen im Produktivstand `75a9ce8` und in der Gesamtfassung `64d51b5` nachstellen.

| Test | Ergebnis |
|---|---|
| `auftragstest_web` | 102/102 |
| `produktionstest_web` / `uxtest_web` / `standortgeraet_web` / `sammelbearbeitung_web` / `suchtest_web` / `oberflaechentest` | 169/169 · 61/61 · 48/48 · 91/91 · 82/82 · 15/15 |
| `ap13_standortfilter_web` / `ap13_schreibrechte_web` / `ap13_zugangspruefung` / `erinnerungen_test` | 20/20 · 7/7 · durchgelaufen · 21/21 |
| `ap13_rueckrollen` gegen `75a9ce8` | 28/29, nur R4b wie bisher |
| `ap13_ende_zu_ende` | 62/62. Bisher 56/62 (E1m, E3c–E3g): Der Test holte sein Formular über eine umgeleitete Adresse, nicht das Programm war falsch; Adresse im Test berichtigt |

**Schlägt fehl, am Ausgangsstand `64d51b5` genauso (nachgeprüft):** `auftragstest` 66/68 (M1f, M1g), `nachbesserungstest` 41/42 (N6h).

**Nicht ausgeführt:** Shop-, Sicherungs-, Update- und WordPress-Tests; keine echten Daten, keine echten Geräte, nichts auf dem Server.

## Wochenplan der Produktion, Gesamtfassung (29./30.12.2026, Zweig `dev/produktion-wochenplan-2026-12-29`)

Entwicklungsrechner, künstliche Daten, Chromium. Neu: Abschnitt W10 in `produktionstest_web`. Angepasst: Prüfungen der alten Aufgabenliste rufen sie jetzt mit `?ansicht=liste` auf.

| Test (nach der Zusammenführung mit `22e06f6`) | Ergebnis |
|---|---|
| `produktionstest_web`: Wochenplan, Überfälliges, Fertig/zurück, Wochenwechsel, Rechte, Unternehmen, Standort, PIN, Computer/Tablet/Handy | 169/169 |
| `sammelbearbeitung_web` / `uxtest_web` / `standortgeraet_web` / `oberflaechentest` / `suchtest_web` | 91/91 · 61/61 · 48/48 · 15/15 · 82/82 |
| `rezepte_lieferanten_test` / `ap09test_web` / `auftragstest_web` / `ap11test_web` / `push_haken_web` | 77/77 · 114/114 · 91/91 · 58/58 · 34/34 |
| `ap13_schreibrechte_web` / `ap13_standortfilter_web` / `ap13_zugangspruefung` | 7/7 · 20/20 (neu F2b, F2c; F2c schlägt ohne die Korrektur fehl) · 448 Aufrufe, 0 Befunde |
| `design_pruefung` (Produktionsseiten) | kein Überlauf, Kontrast in Ordnung, 1 kleine Bedienfläche gemeldet |
| `update_skript_test 75a9ce8` (Einspielen vom Produktivstand aus, Sicherung, Rückweg; nachgebauter Dienst) | 42/43, nur B2a wie bisher (die Markierung `freigabe` zeigt auf einen alten Stand) |
| `ap13_rueckrollen` gegen `75a9ce8` | 28/29; nur R4b wie bisher. R18b deckte einen echten Fehler auf (Auftragshinweise ungefiltert), behoben |

**Schlägt fehl, am Ausgangsstand `ea5a860` genauso (nachgeprüft):** `produktionstest` (feste Dezemberdaten liegen inzwischen in der Vergangenheit), `ap13test_web` 54/58 (A10, A16, B3, B4), `ap13_ende_zu_ende` 56/62 (E1m, E3c–E3g). `ap12test_web` bricht nach N1 ab, wie im Eintrag darunter.

**Hinweis:** `uxtest_web` nur mit gesetztem `LASTTEST_SERVERLOG` starten, sonst bleibt der Testserver bei vollem Ausgabepuffer stehen. Um Mitternacht `TZ=Europe/Berlin` setzen.

**Nicht ausgeführt:** Shop-, Sicherungs- und WordPress-Tests; keine echten Daten, keine echten Geräte, kein Safari, nichts auf dem Server.

## Rezepte, Lieferantenpreise und Zusammenführung mit den Standortgeräten (29.12.2026, Zweig `dev/rezepte-lieferanten-2026-12-29`)

Entwicklungsrechner, künstliche Daten und künstliche Rechnungen, Mailserver simuliert, Chromium. Neu: `werkzeuge/rezepte_lieferanten_test.py`. An die gewollten Änderungen angepasst: `ap09test_web`, `sammelbearbeitung_web`, `uxtest_web` (Kalkulation ist kein eigener Menüpunkt mehr), `ap12test_web` (Meldung nur bei echter Preisfrage), `oberflaechentest`, `push_haken_web`, `design_pruefung`, `buchhaltung_entfernt_test`, `stammdatentest` (kam seit der Sammelbearbeitung nicht mehr bis zum Ende).

| Test (gemeinsamer Stand) | Ergebnis |
|---|---|
| `rezepte_lieferanten_test`: Kosten beim Anlegen, Fehleingaben, Preisfrage Ja/Nein, Wirkung auf Rezepte, nur vorgegebene Lieferanten, neuer Händler, neuer Artikel, Umstellung vorhandener Daten, fremdes Unternehmen, Computer und Handy | 77/77 |
| `standortgeraet_web` / `uxtest_web` / `sammelbearbeitung_web` / `suchtest_web` / `oberflaechentest` | 48/48 · 61/61 · 91/91 · 82/82 · 15/15 |
| `ap09test` / `ap09test_web` / `ap09nachbesserungstest` / `stammdatentest` | 85/85 · 114/114 · 42/42 · 85/85 |
| `auftragstest_web` / `produktionstest_web` / `push_haken_web` | 91/91 · 112/112 · 34/34 |
| `ap13_schreibrechte_web` / `ap13_standortfilter_web` / `ap13_zugangspruefung` | 7/7 · 18/18 · 448 Aufrufe, 0 Befunde |
| `design_pruefung` | kein waagerechter Überlauf, Kontrast in Ordnung |
| vor der Zusammenführung: `rechnungslesen_sperre_test` / `mailabruf_schonend_test` | 9/9 · bestanden |

**Schlägt fehl, am Ausgangsstand `6c91614` genauso (nachgeprüft):** `mailabruf_test` 30/42, `mailkonten_web` 11/16 (beide seit der Abschaltung der Kundenmails), `ap13_rueckrollen` gegen `6c91614` 27/29 (R4b, R18b; alle übrigen Rückweg-Prüfungen bestanden). **Laut früherem Protokoll ebenso, hier nicht erneut am Ausgangsstand geprüft:** `ap13_ende_zu_ende` 56/62 (E1m, E3c–E3g; E4 Rechnung bis Rezept besteht), `ap12test_web` (N1 nur noch wegen `sicherung_fehler`, danach Abbruch).

**Nicht ausgeführt:** Shop-, Sicherungs-, WordPress- und Update-Tests, `buchhaltung_entfernt_test`, `ap11test*`; kein echtes Postfach, keine echten Rechnungen, keine echten Geräte, kein Safari, nichts auf dem Server.

## Standortgeräte und Kundenabholung (29.12.2026, Zweig `dev/standort-abholung-2026-12-29`)

Entwicklungsrechner, künstliche Daten, Chromium. Neu: `werkzeuge/standortgeraet_web.py`. Angepasst an die gewollten Änderungen: `oberflaechentest` (O4, O5b, O6; O5d entfällt), `uxtest_web` (U22, U31), `design_pruefung` und `stammdatentest` (Adressen).

| Test | Ergebnis |
|---|---|
| `standortgeraet_web`: Suche, roter Wunschtext, Nachrichten und Hinweisfenster, Abholung mit Vermerk, Tagesaufgaben, fremder Standort, fremdes Unternehmen, falsche PIN, doppeltes Senden, Handy/Tablet | 48/48 |
| `uxtest_web` / `auftragstest_web` / `auftragsansicht_test` / `oberflaechentest` / `bestelltest --ohne-volumen` | 61/61 · 91/91 · bestanden · 15/15 · 118/118 |
| `ap11test` / `ap11test_web` / `produktionstest_web` / `sammelbearbeitung_web` / `suchtest_web` / `abholtage_test` | 161/161 · 58/58 · 112/112 · 91/91 · 82/82 · 20/20 |
| `ap13_schreibrechte_web` / `ap13_standortfilter_web` / `ap13_zugangspruefung` | 7/7 · 18/18 · bestanden |
| `design_pruefung` (56 Seiten × 3 Breiten) | kein waagerechter Überlauf, Kontrast in Ordnung |
| Mandantenbericht | 0 offene Abfragen |

**Schlägt fehl, am Ausgangsstand `6c91614` auf demselben Rechner genauso:** `ap13test_web` 56/58 (A10, A16), `auftragstest` 66/68 (M1f, M1g), `ap13_ende_zu_ende` 56/62 (E1m, E3c–E3g).

**Nicht ausgeführt:** `stammdatentest` (braucht einen Altbestand), `ap12test_web`, Shop-, Mail-, Sicherungs-, WordPress- und Update-Tests; keine echten Geräte, kein Safari, keine echten Daten, nichts auf dem Server.

## Sammelbearbeitung in allen Bereichen (29.12.2026, Zweig `dev/sammelbearbeitung-2026-12-29`)

Entwicklungsrechner, künstliche Daten, Chromium. Neu: `werkzeuge/sammelbearbeitung_web.py`.

| Test | Ergebnis |
|---|---|
| `sammelbearbeitung_web`: jede Aktion jeder Liste, Rechte, fremdes Unternehmen, fremder Standort, falsche Eingaben, Löschregeln, 200 Aufträge auf einmal, Bedienung Computer und Handy | 91/91 |
| `uxtest_web` / `auftragstest_web` / `auftragsansicht_test` / `auftragswarnung_mobil_test` / `bestelltest --ohne-volumen` | 61/61 · 91/91 · bestanden · bestanden · 118/118 |
| `produktionstest_web` / `shoptest_web` / `shopregeln_web` / `ap09test_web` / `ap11test_web` | 112/112 · 71/71 · 17/17 · 119/119 · 58/58 |
| `ap13_schreibrechte_web` / `ap13_standortfilter_web` / `ap13_zugangspruefung` / `oberflaechentest` / `suchtest_web` | 7/7 · 18/18 · bestanden · 16/16 · 82/82 |
| `design_pruefung` | gleiches Ergebnis wie `64888ed` |

**Schlägt fehl, am Ausgangsstand `64888ed` auf demselben Rechner genauso:** `ap13test_web` 54/58 (A10, A16, B3, B4: Push-Bibliothek fehlt hier), `ap13_ende_zu_ende` 56/62 (E1m, E3c–E3g), `ap12test_web` (bricht nach N1 ab), `auftragsansicht_browser_test` (braucht einen laufenden Browser).

**Nicht ausgeführt:** Tests ohne Bezug (Sicherung, Mailabruf, WordPress, Update-Skripte), `stammdatentest`; keine echten Geräte, kein Safari, keine echten Daten, nichts auf dem Server.

## Zusammenführung „Heute zuerst“ + Onlineshop, „Pause“ am Standort entfernt (29.12.2026, Zweig `dev/heute-zuerst-mit-shop-2026-12-29`)

Entwicklungsrechner, künstliche Daten, Chromium, Zeitzone Europe/Berlin. Angepasst: `uxtest_web` U20 und `ap11test_web` W11/W17 (keine Pause mehr am Gerät, alte laufende Pause beendbar); neu U5b/U5c (mehrere Abholtage auf der Startseite).

| Test | Ergebnis |
|---|---|
| Nach allen Änderungen: `uxtest_web` / `ap11test` / `ap11test_web` / `bestellabgleich_test` | 61/61 · 161/161 · 58/58 · 44/44 |
| Vor der Pausen-Änderung: `auftragstest_web` / `auftragsansicht_test` / `bestelltest --ohne-volumen` / `shoptest_web` | 91/91 · bestanden · 118/118 · 71/71 |
| ebenso: `shopregeln_test` / `shopregeln_web` / `regelvergleich_test` / `abholtage_test` / `erinnerungen_test` | 73/73 · 17/17 · 5/5 · 20/20 · 21/21 |
| ebenso: `produktionstest` / `produktionstest_web` / `ap09test_web` / `rechnungslesen_sperre_test` / `oberflaechentest` | 93/93 · 112/112 · 119/119 · 9/9 · 16/16 |
| ebenso: `buchhaltung_entfernt_test` / `ap13_zugangspruefung` / `ap13_standortfilter_web` / `ap13_schreibrechte_web` / `sicherheitstest` | 15/15 · bestanden · 18/18 · 7/7 · 31/31 |
| Sichtprüfung Standort-Cockpit, Zeiterfassung, neue Shop-Seiten (Handy, Tablet, Computer) | kein Überlauf, keine Skriptfehler |
| Mandantenbericht | 0 offene Abfragen |

**Schlägt fehl (schon vorher bekannt):** `ap12test_web` 105/106 (Suchtempo), `ap13test_web` 56/58 (A10, A16), `mailkonten_web` 11/16, `auftragstest` 66/68 (M1f, M1g).

**Nicht ausgeführt:** `ap13_ende_zu_ende`, `mailabruf_test`, `sicherungstest`, `stammdatentest`, `update_test`, `design_pruefung`; keine Verbindung zur echten Webseite, keine echten Geräte, kein Safari, keine echten Daten, nichts auf dem Server.

## Neuer Aufbau „Heute zuerst“ (29.12.2026, Zweig `dev/heute-zuerst-2026-12-29`)

Entwicklungsrechner, nur künstliche Daten, Chromium. Erwartungen an Menü, Startseite und Auftrag in `uxtest_web`, `oberflaechentest` (O3e), `auftragstest_web` (V1f, V9a), `ap12test_web` (P40) und `buchhaltung_entfernt_test` (B6) wurden an den neuen Aufbau angepasst.

| Test | Ergebnis |
|---|---|
| `uxtest_web` (feste Knöpfe, alle 31 früheren Menüziele erreichbar, 5 Rollen ohne tote Menüpunkte, Startseite, Standortfilter, Auftrag speichern/Löschnachfrage, Handy/iPad/Computer, Standortgerät) | **59/59** (vorher U5/U6/U8 und Abbruch) |
| `auftragstest_web` / `auftragsansicht_test` / `bestelltest --ohne-volumen` / `shoptest_web` | 91/91 · bestanden · 118/118 · 71/71 |
| `oberflaechentest` / `ap09test_web` / `ap11test_web` / `buchhaltung_entfernt_test` | 16/16 · 119/119 · 58/58 · 15/15 |
| `ap13_zugangspruefung` / `ap13_standortfilter_web` / `ap13_schreibrechte_web` / `sicherheitstest` | bestanden · 18/18 · 7/7 · 31/31 |
| `design_pruefung` (57 Seiten × 3 Breiten) | kein waagerechter Überlauf; Kontrast von Verweisen in Tabellen an der Grenze (4,5) gefunden und behoben, betroffene Seiten erneut gemessen |

**Schlägt fehl, aber ebenso ohne diese Änderung:** `ap12test_web` 104/106 (M2 Suchtempo, M5 Startseite bei 20.000 Datensätzen 2,1 s; alter Stand am selben Rechner ebenfalls 104/106, M5 2,5 s), `ap13test_web` 56/58, `mailkonten_web` 11/16, `produktionstest_web` bricht bei W2 ab.

**Nicht ausgeführt:** `mailabruf_test`, `auftragstest`, `ap13_ende_zu_ende`, `sicherungstest`, `stammdatentest`, `update_test`; keine echten Geräte, kein Safari, nichts mit echten Daten, nichts auf dem Server.

## Bereich Buchhaltung entfernt (29.12.2026, Zweig `dev/buchhaltung-entfernen-2026-12-29`)

Entwicklungsrechner, nur künstliche Daten. „Vorher“ = Produktivstand `f356911`, gleiche Programme, gleiche Umgebung.

| Test | Ergebnis |
|---|---|
| `buchhaltung_entfernt_test.py` (17 alte Adressen weg, alte Aktionen abgewiesen, Buchhaltungsdatenbank und Dateien unverändert, Sicherung und Wiederherstellung enthalten sie, Rückweg zeigt alle Belege wieder, Neuinstallation) | **15/15** |
| `ap09test` / `ap09test_web` / `ap09nachbesserungstest` (Lieferantenrechnungen, Kalkulation, Inventur) | 85/85 · 119/119 · 42/42, wie vorher |
| `ap11test` / `ap11test_web` (Zeiten, Lohnvorbereitung) | 161/161 · 58/58, wie vorher |
| `auftragstest_web` / `shoptest_web` | 91/91 · 71/71, wie vorher |
| `ap13_zugangspruefung`, `ap13_standortfilter_web`, `ap13_system_web`, `ressourcen_test`, `sicherung_web_test` | bestanden, wie vorher |
| `ap13_schreibrechte_web`, `mailversand_test`, `kundenmail_aus_test` | 7/7 · 7/7 (ein Buchhaltungsfall entfallen) · 15/15 |
| `sicherheitstest` | 31/31 (P20/P21 schlugen zunächst fehl, weil eine Sperre für ein zweites Unternehmen weggefallen wäre; behoben) |
| `update_test.py /tmp/ap12code` / `bestellabgleich_test` / `bestelltest --ohne-volumen` | 16/16 · 35/35 · 118/118 |
| Bildschirmprüfung, 8 Seiten (Computer, Handy, Standort) | keine Skriptfehler, kein Verweis auf Buchhaltung |

**Schlägt fehl, aber genauso im Produktivstand (nicht durch diese Änderung):** `ap12test_web` 105/106 (Suchtempo; vorher 104/106), `ap13test_web` 56/58, `mailkonten_web` 11/16, `mailabruf_test` 30/42, `auftragstest` 66/68, `ap13_ende_zu_ende` bricht bei E1d ab (mit übersprungenem Abbruch dieselben 8 Fehlschläge wie vorher), `produktionstest_web` bricht ab, `uxtest_web` U5/U6/U8 und Zeitüberschreitung (ab U9 nicht gelaufen). Diese Testprogramme sind seit den Änderungen vom Dezember nicht nachgeführt oder zeigen echte Mängel – **noch nicht untersucht**.

**Nicht ausgeführt:** `sicherungstest` (bricht schon im Produktivstand ab), `stammdatentest`, `update_skript_test`, `oberflaechentest`, `design_pruefung`; nichts mit echten Daten, nichts auf dem Server, keine echten Geräte. `ap10test*` sind mit dem Bereich entfallen.

## 29. Dezember 2026: Größenknöpfe auf den Kacheln (Warenkorb 0.1.9)

Bei der Prüfung als Kunde gefunden: Die Größenknöpfe (`op-kachelwahl-knopf`) sind Links, ein vorhandener Baustein leitet danach zur vorigen Seite zurück, dort stand weiter die Meldung. Kauflinks legen jetzt ebenfalls ohne Neuladen ein; steht nach einer Weiterleitung doch eine Erfolgsmeldung da, öffnet sich stattdessen der Warenkorb.
`wordpress_warenkorb_test.py --teil browser` **79/79** (F8, F9 neu, F5 jetzt mit Weiterleitung, je bei 1280 und 390 Pixeln).

## 29. Dezember 2026: seitlicher Warenkorb nach jedem Einlegen (Warenkorb 0.1.8)

`wordpress_warenkorb_test.py --teil browser` **75/75** (14 neu, F1–F7 bei 1280 und 390 Pixeln: ohne Neuladen, genau einmal eingelegt, Fehlergrund bleibt sichtbar, Verbindungsabbruch sendet nicht doppelt).

## 29. Dezember 2026: Personenfilter entfernt (Produktübersicht 0.4.8)

Auf Wunsch des Betreibers fehlt auf der Shopseite das Feld „Für wie viele Personen?“. Die Personenzahlen je Größe bleiben. `wordpress_katalog_test.py` **42/42** (vier Filterprüfungen durch eine ersetzt), `wordpress_warenkorb_test.py --teil browser` **61/61**.

## Vorschau im Live-Shop: zwei Funde (29.12.2026)

Produktübersicht 0.4.4, Warenkorb 0.1.6. `wordpress_katalog_test.py` **45/45**, `wordpress_warenkorb_test.py --teil browser` **63/63**.
Die Webseite hat einen älteren seitlichen Warenkorb (`#opk-wurzel`, Klassen `opk…`), der auf der Testkopie fehlte. Folgen: Die Shopseite war wegen gleicher Klassennamen unbrauchbar, und es wären zwei Warenkörbe aufgegangen. Behoben: eigene Klassen `opkat…`; der ältere Warenkorb wird entfernt, solange der neue für den Besucher eingeschaltet ist.
Dritter Fund: Die zentrale Buchungsverwaltung (Snippet 165) setzt an der Kasse ein eigenes Terminfeld samt Prüfung ein; beides entfällt jetzt bei eingeschaltetem Warenkorb (im Prüfstand nachgestellt, `--teil kern` 63/63). Einmal scheiterte G6 (160 gleichzeitige Bestellungen, rund 300 Verklemmungen): eine Bestellung wurde sicher abgelehnt statt angenommen, nicht wiederholbar.

## Produktübersicht 0.4.0: Shopseite, Startseite, Produktseiten (29.12.2026)

`wordpress_katalog_test.py` **45/45** (11 neu, N1–N11: ab Werk unverändert, Vorschau nur für Verwalter, Kauf von der Bestellübersicht, Kacheln, Produktangaben, 320 und 390 Pixel). 

Auf `testkopie3` (0.4.2, Vorschau für Verwalter, künstliche Texte): `/shop/` mit Kopf und Fuß der Webseite, unveränderter Adresse und Canonical, 14 Torten und 2 Pralinenprodukte, Hochzeitstorte ausgenommen; Suche unverändert; Angaben auf Torten- und Pralinenseiten, nicht bei der Hochzeitstorte; Kacheln auf der Testseite `tkp-start`, alle Ziele erreichbar; Telefonleiste bei 390 Pixel ohne Querscrollen, kein weiteres festes Element an der Stelle. Bestellübertragung 1.1.3: künstliche Bestellung 2050, Artikelpreis 35,00 gleich Summe 35,00 (brutto). Befund: Einstellungsseite hatte dieselbe Adresse wie eine Seite des Testkopie-Schutzes, behoben in 0.4.1.
**Nicht getestet:** Leiste an der Kasse mit gefülltem Warenkorb im echten WordPress, Produktbilder (fehlen auf der Kopie), Seiten-Cache für Gäste, echte Telefone.

## Probe der fünf Plugins auf der Testkopie (29.12.2026, Zweig `dev/phase3-wunschtermin-2026-12-29`)

Echtes WordPress 7.2, WooCommerce 11.4.1, Astra und Elementor auf `testkopie3`; Zentrale nachgestellt, Mails und Zahlungen gesperrt, künstliche Werte und Bestellungen (2033, 2034, 2035, 2044).

| Bereich | Ergebnis |
|---|---|
| Übersicht, Schnellauswahl, Aktion, Wunschtermin, Warenkorb, Kalender | bestanden, 375 Pixel und Breitbild angesehen |
| Kasse | Rabatt und Steuer richtig; zwei gleichzeitige Absendungen ergeben eine Bestellung; Tag zwischen Auswahl und Absenden ausgebucht: abgelehnt mit nächstem freien Tag; Storno gibt Plätze frei |
| Übertragung | Produktnummern und Abholtag je Artikel kommen an; Zentrale aus: Bestellung geht durch, Nachsendung bestätigt. Der Inhalt einer Sendung, von Hand in eine echte lokale Zentrale gegeben, wird aufgenommen und nicht verdoppelt |
| Bestelllink | ansehen, erneut bestellen, erneuern (alter Link 404), sperren (404), Block in der Bestellmail (nur gerendert) |
| Shop-Abgleich | nur Vergleich ändert nichts; Anwenden ändert Name und Preis, blendet aus; Rückweg stellt beides wieder her |
| Warenkorb aus | altes Terminfeld der Kasse ist wieder da |

**Gefunden und behoben:** Wunschtermin aus der Übersicht kam nicht im Warenkorb an; Abholtag stand doppelt in der Größe; „Baklava“ wurde in der Zentrale nicht als Torte erkannt; ausgeblendetes Produkt bot über alten Link Größen an; Kalender öffnete im falschen Monat; Theme verdeckte Auswahlpfeil.

**Nicht geprüft:** echte Gäste, echte Zahlungsarten, echter Mailversand, Safari und echtes Handy, Bilder (fehlen auf der Kopie), Käufe verschiedener Kunden gleichzeitig (nur lokal mit MariaDB), Übertragung an die echte Zentrale.

Danach lokal: Warenkorb 63/63 und 63/63, Katalog 34/34, Shop-Abgleich 19/19, Übertragung 66/66, `shopregeln_test` 71/71, `abholtage_test` 19/19, `produktionstest` 90/90, `bestelltest` 128/128, `bestellabgleich_test` 44/44, `auftragstest` 66/68 (bekannte Altfehler M1f, M1g).

## Wunschtermin und frühester Abholtag (29.12.2026, Zweig `dev/phase3-wunschtermin-2026-12-29`)

`wordpress_warenkorb_test.py` in zwei gleichzeitigen Teilen: `--teil kern` **62/62** (14 neu, U1–U14), `--teil browser` **63/63** (38 neu, auch Angaben auf der Produktseite; echte Produktübersicht und echter Warenkorb zusammen, 1280 und 390 Pixel, Ansichten angesehen). `wordpress_katalog_test.py` **34/34**. Deckt T07 und T08 ab, soweit ohne echtes WooCommerce möglich. **Nicht getestet:** echtes WordPress, Seiten-Cache, Safari und echte Telefone.

## Abholtag je Artikel (29.12.2026, Zweig `dev/phase4-abholtage-2026-12-29`)

Neu: `abholtage_test.py` **19/19** (alte Datenbank, Produktion, Kalender, Listen, Tagesmengen, Bestelllink, Bearbeiten; deckt T20 ohne Vitrinen und Mails ab). `wordpress_bestelluebertragung_test.php` **65/65**, `wordpress_bestelluebertragung_gegentest.py` **7/7**, `wordpress_bestelllink_test.py` **29/29**.

Erneut gelaufen: `produktionstest.py` 90/90, `produktionstest_web.py` 112/112, `auftragstest_web.py` 91/91, `shoptest.py` 122/122, `shoptest_web.py` 71/71, `shopregeln_test.py` 70/70, `shopregeln_web.py` 14/14, `bestellabgleich_test.py` 44/44, `ap13_standortfilter_web.py` 18/18, `suchtest_web.py` 82/82, `auftragsansicht_test.py`, `sperrkalender_test.py`, `wordpress_shopabgleich_test.py` 18/18. **Ältere Fehler, unverändert:** `auftragstest.py` 66/68 (M1f, M1g), `ap13_ende_zu_ende.py` 64/70 (E1m, E3c bis E3g; dieselben sechs ohne diese Änderung). Ansichten bei 1280 und 390 Pixeln angesehen.

## Verkaufsaktionen und gleichzeitige Käufer (29.12.2026, Zweig `dev/phase3-aktionen-2026-12-29`)

`wordpress_katalog_test.py` **34/34** (9 neu; 1280 und 360 Pixel, Ansichten angesehen). `wordpress_warenkorb_test.py` **72/72** (4 neu), viermal in Folge. In einem früheren Lauf 68/71: Verklemmung in der Datenbank bei gleichzeitigen Käufern. Neue Prüfung G6 mit 160 gemischten Bestellungen in acht Wellen: mit Wiederholung 160 von 160 angenommen, Gegenprobe ohne Wiederholung nur 100. Der Prüfstand verhält sich bei Datenbankfehlern jetzt wie WordPress (leeres Ergebnis statt Abbruch). **Nicht getestet:** Aktionsseite mit echtem WordPress, Theme und Seiten-Cache.

## Bestelllink und erneut bestellen (29.12.2026, Zweig `dev/phase5-bestelllink-2026-12-29`)

`wordpress_bestelllink_test.py` **28/28** im echten Browser gegen eine echte Wegwerf-Zentrale (1100 und 360 Pixel, Ansichten angesehen), WooCommerce nachgebaut. Wegen der geänderten Schnittstellendatei erneut: `wordpress_shopabgleich_test.py` **18/18**, `shopregeln_web.py` **14/14**, `shoptest_web.py` **71/71**. Deckt T38 ab, soweit ohne echtes WooCommerce möglich. **Nicht getestet:** echte Mails und Mailprogramme, echtes WordPress, Zwischenspeicher der Webseite.

## Produktnummern in der Bestellübertragung (29.12.2026, Zweig `dev/phase4-produktnummern-2026-12-29`)

`wordpress_bestelluebertragung_test.php` **65/65** (12 neu), `wordpress_bestelluebertragung_gegentest.py` **7/7** gegen die echte Zentrale. Dass die Zentrale mitgegebene Produktnummern zählt, prüft `shopregeln_test.py` (T39, aus Phase 2, nicht erneut gelaufen). **Nicht getestet:** echte Sendung aus Snippet 144 mit den neuen Feldern.

## Warenkorb mit Abholtermin (29.12.2026, Zweig `dev/phase4-warenkorb-2026-12-29`)

`wordpress_warenkorb_test.py` **68/68** mit echter MariaDB und echtem Browser (1280 und 390 Pixel, Ansichten angesehen); WooCommerce und `OPR2_Capacity` nachgebaut. Darunter 12 gleichzeitige Käufer für 5 Plätze (genau 5 Zusagen), gemischte Körbe, vierfach abgeschickte Bestellung. Im ersten Lauf gefunden und behoben: Eine überschrittene Tagesmenge wurde auch an unbeteiligten Positionen angezeigt; Sonderzeichen in Namen wären als Code erschienen. `regelvergleich_test.py` **5/5**, `wordpress_shopabgleich_test.py` **18/18** mit Plugin 0.1.2. **Nicht getestet:** echtes WordPress und WooCommerce, echte Belegungsklasse, Steuer auf den Abzug, Snippets 66/168/169, Theme, Safari, echte Telefone.

## Vergleich der Rechenregeln Zentrale und WordPress (29.12.2026, Zweig `dev/phase4-regelpruefung-2026-12-29`)

`regelvergleich_test.py`: 3000 Zufallsfälle mit je 17 Tagen ohne Abweichung (Abholtag, Begründung, Tagesmenge, nächster freier Tag, Rabatt). Danach **5/5** mit 300 Fällen und echten Regeldaten einer Wegwerf-Datenbank. `wordpress_shopabgleich_test.py` mit Plugin 0.1.1 erneut **18/18**. **Nicht getestet:** gleichzeitige Käufer, Kasse, echtes WordPress.

## Produktübersicht mit Schnellauswahl (29.12.2026, Zweig `dev/phase3-katalog-2026-12-29`)

`wordpress_katalog_test.py` **25/25** im echten Browser (Chromium; Breiten 320, 390, 768, 1280), WooCommerce nachgebaut, Ansichten angesehen. Deckt Teile von T02, T03, T04, T13, T28 und T35 ab. **Nicht getestet:** echtes WordPress, Astra/Elementor, seitlicher Warenkorb, Safari und echte Telefone, Vorleseprogramme.

## Shopregeln und Abgleich (28.12.2026, Zweig `dev/phase2-zentrale-2026-12-28`)

Entwicklungsrechner, nur künstliche Daten, tatsächlich ausgeführt:

| Test | Ergebnis |
|---|---|
| `shopregeln_test.py` (neu) | **70/70** |
| `shopregeln_web.py` (neu, Browser, Ansichten an Rechner und Telefon angesehen) | **22/22** |
| `wordpress_shopabgleich_test.py` (neu, Plugin gegen laufende Zentrale über HTTP) | **18/18** |
| `shoptest.py` 122/122, `shoptest_web.py` 71/71, `auftragstest_web.py` 91/91, `bestellabgleich_test.py` 44/44, `ap09test.py` 85/85, `sperrkalender_test.py` 27/27 | bestanden |
| `produktionstest.py` 90/90, `produktionstest_web.py` 112/112 | bestanden mit `TZ=Europe/Berlin` und Uhr auf dem 14.12.2026 (Webtest) |
| `auftragstest.py` | 66/68; M1f und M1g wie bisher |

**Nicht getestet:** echtes WordPress und WooCommerce (nachgebaut), Verwaltungsseite des Plugins, Produktlisten und Zwischenspeicher der Webseite, Datenbank mit echten Daten.

## Probe in echtem WordPress auf der Testkopie (28.12.2026 abends, Freigabe des Betreibers für die Testkopie)

`opapeters.de/testkopie3`, WordPress 7.2, WooCommerce 11.4.1, echtes Reservierungsmodul 2.0.0, Plugin 1.0.2 und dann 1.0.3, unveränderter Code der Snippets 144 und 152 (nur Ziel und Schlüssel ausgetauscht), nur künstliche Daten. Die Zentrale war in der Kopie nachgestellt; die echte Zentrale war doppelt gesperrt und wurde nicht angesprochen.

| Geprüft | Ergebnis |
|---|---|
| Reservierung über das echte Formular, Übergabe, stündliche Wiederholung | bestanden |
| „Stornieren“ und „Wieder aktivieren“ über die echte Verwaltungsseite | mit 1.0.2 fehlte in einem von sechs Wechseln die Vormerkung (**Fehler, in 1.0.3 behoben**) |
| Vormerkung absichtlich entfernt, Zentrale aus | 1.0.3 hält den Wechsel sofort fest und schickt ihn nach |
| Shop-Bestellung: Eingang, Wartestellung, Stornierung, Reaktivierung bei Ausfall | bestanden |
| Unterschriebener Abgleich über echtes HTTP, falsche Fassung wird nicht abgehakt | bestanden |
| Nachbauen von Reservierung und Bestellung, frische Vorgänge erst nach der Wartezeit | bestanden, Daten gleich der normalen Übergabe |
| Die aufgezeichneten Nutzdaten in die echte Programmlogik der Zentrale (Entwicklungsrechner) | Stornierung und Rücknahme richtig, Produktionsaufgabe entfällt und kommt wieder |

`php wordpress_bestelluebertragung_test.php` danach **53/53**, `wordpress_bestelluebertragung_gegentest.py` **7/7**.

**Nicht getestet:** echte Kasse mit Zahlungsart (auf der Kopie gesperrt), Eistonnen-Formular, selbstständig laufender WP-Cron, Verbindung zwischen echter Webseite und echter Zentrale.

**Beobachtung (nicht geändert):** Snippet 144 überträgt Positionspreise netto (32,71 €), die Bestellsumme brutto (35,00 €).

## Stornierungen und doppelte Übertragung (28.12.2026, Zweig `dev/phase1-bestelluebertragung-2026-12-28`)

Entwicklungsrechner, nur künstliche Daten, tatsächlich ausgeführt:

| Test | Ergebnis |
|---|---|
| `bestellabgleich_test.py --menge 200` (neu: B1c bis B1i) | **44/44**. Gegenprobe mit dem Stand davor (`1a9cde6`, `--menge 5`): 40/44, es scheitern B1c, B1d, B1f, B1i |
| `php wordpress_bestelluebertragung_test.php` (neu: 43 bis 49) | **49/49**. Im Stand davor bricht der Test bei den neuen Prüfungen ab |
| `wordpress_bestelluebertragung_gegentest.py` 7/7, `auftragstest_web.py` 91/91, `shoptest.py` 122/122, `shoptest_web.py` 71/71 | bestanden |
| `produktionstest.py` 90/90, `produktionstest_web.py` 112/112 | bestanden mit `TZ=Europe/Berlin`; der Webtest zusätzlich mit auf den 14.12.2026 gestellter Uhr (feste Testdaten im Dezember). Ohne das scheitern beide auch im Stand davor |
| `auftragstest.py` | 66/68; M1f und M1g wie bisher (Kundenmail abgeschaltet) |

**Nicht getestet:** echtes WordPress (die Snippets 144/152 und das Reservierungsmodul wurden nur gelesen und verkürzt nachgebildet), echter Server.

## Bestellabgleich, geänderte Fassungen (28.12.2026, Zweig `dev/phase1-bestelluebertragung-2026-12-28`)

Entwicklungsrechner, nur künstliche Daten, tatsächlich ausgeführt:

| Test | Ergebnis |
|---|---|
| `bestellabgleich_test.py --menge 200` (neu: B3d2 geänderte Bestellung nach Ausfall, B6d ältere Pufferfassung) | **37/37**. Gegenprobe mit dem Ausgangsstand `f356911` (`--menge 20`): 35/37, genau die beiden neuen Prüfungen scheitern |
| `php wordpress_bestelluebertragung_test.php` (neu: Fassungen, Wartezeit beim Nachbauen) | **42/42**. Im Ausgangsstand bricht der Test bei der ersten neuen Prüfung ab |
| `wordpress_bestelluebertragung_gegentest.py` | **7/7** |
| `ressourcen_test.py` 17/17, `shoptest.py` 122/122, `sperrkalender_test.py` 27/27, `auftragstest_web.py` 91/91, `mailabruf_schonend_test.py` | bestanden |
| `auftragstest.py` | 66/68; M1f und M1g prüfen die seit 18.12. abgeschaltete Kundenmail-Aufgabe und scheitern im Ausgangsstand genauso |

**Nicht getestet:** echtes WordPress/WooCommerce, das vorhandene Übertragungs-Snippet zusammen mit dem Plugin, Feldnamen echter Reservierungen beim Nachbauen, stornierte Reservierungen beim Nachbauen, Lauf mit 2.000 Bestellungen (zuletzt 21.12.), echter Server.

## Bestellabgleich und Serverstabilität (21.12.2026, Zweig `fix/bestellabgleich-serverstabilitaet-2026-12-21`)

Entwicklungsrechner, nur künstliche Daten. Alle Ergebnisse tatsächlich ausgeführt:

| Test | Ergebnis |
|---|---|
| `bestellabgleich_test.py --menge 2000` (Normalbetrieb, 6 Stunden Ausfall mit hartem Absturz, Neustart, Knopf, Schutz, Puffer, 2.000 Bestellungen, Webseite aus) | **35/35**; 2.000 Bestellungen in 140 s nachgeladen, Speicherspitze des Dienstes 97 MiB, keine Dublette, keine Kundenmail |
| `php wordpress_bestelluebertragung_test.php` (Plugin: Mitschreiben, Wiederholen ohne Ende, Abstände, kein Dauerfeuer, Unterschrift, Wiederholungsschutz, Bestätigen, Zeitraum, Aufräumen) | **37/37** (zwei Fehler im Plugin gefunden und behoben) |
| `wordpress_bestelluebertragung_gegentest.py` (echtes Plugin-PHP im Webserver gegen echte Zentrale) | **7/7** |
| `ressourcen_test.py` (eine schwere Arbeit zugleich, auch prozessübergreifend; Speicherprüfung; Warnungen; Gesundheit) | **17/17** |
| `sicherung_stream_test.py --mib 944` | bestanden, 1.258,7 MiB verschlüsselt, wiederhergestellt, SHA256 identisch, Spitze 95,7 MiB |
| `sicherung_web_test.py` | bestanden (Sicherung, Wiederherstellungsprobe, Migrationskopie, keine Zeile verloren) |
| Mailabruf-Speicher (Nachbau 200 Mails à 3 MB) | alt 619 MB, neu 24 MB |
| `update_test.py /tmp/ap12code` | **16/16** |
| `update_skript_test.py` (Prüfen, Einspielen, automatischer Rückweg bei kaputtem Stand, Zurück, Speicherprüfung) | **42/43**; einziger Fehler B2a (Hinweistext ohne Freigabe-Markierung) **schon im Ausgangsstand** (Vergleichslauf 42/43). Ein früher Lauf scheiterte an S8 nur wegen verkürzter Versionsgeschichte der Entwicklungsumgebung; mit vollständiger Geschichte bestanden |
| `auftragstest_web.py` 91/91, `mailversand_test.py` 8/8, `mailkonten_skript_test.py` 7/7 | bestanden |
| `mailabruf_test.py` 30/42, `mailkonten_web.py` 11/16, `nachbesserungstest.py` 41/42, `sicherungstest.py` (bricht ab: `download_bytes` fehlt) | **gleiche Fehler schon im Ausgangsstand** `21b3a8a` (Vergleichslauf), nicht durch diese Änderung; offen |
| Nachtrag nachmittags: `mailabruf_schonend_test.py` (bekannte Mails übersprungen, Grenze) bestanden; `ap09test.py` 85/85 und `ap09test_web.py` 119/119 (wie Ausgangsstand); `bestellabgleich_test.py --menge 200` 35/35; `auftragstest_web.py` 91/91; Mail-Speicher weiter 24 MB | bestanden |
| Syntax: alle `.py`, `bash -n`, `node --check`, `php -l` | ohne Fehler |

**Nicht getestet:** echtes WordPress/WooCommerce der Webseite; echter STRATO-Server, echte Postfächer, echte nginx-Einstellung; `opa-update stabilitaet` auf einem echten systemd; Diagnosebefehl nur auf dem Entwicklungsrechner probeweise ausgeführt (ohne Fehler).

## Mailkonten übersichtlicher, Einrichtungsskript (17.12.2026, Zweig `mail-automatik`)

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/mailkonten_skript_test.py` (neu): Anmeldeprüfung und Schreiben der Kontendatei mit nachgebautem STRATO – falsches Passwort abgelehnt, vorhandenes Konto behält Namen und Unternehmen, Gesendet-Ordner erkannt, neues Konto angehängt | 7/7 |
| Ganzes Skript `mailkonten_einrichten.sh` einmal mit nachgebautem `systemctl`/`su` und nachgebautem STRATO in einem Ordner statt `/etc` (Eingaben: richtig, leer, falsch→richtig, 3× falsch) | Datei 600, gehört dem Dienstbenutzer, zwei Konten, Ergänzungsdatei mit `OP_MAIL_KONTEN_DATEI`, Neustart und Prüfung aufgerufen |
| Bildschirmfotos der Seite bei 1280 und 390 Pixel Breite (Chrome ohne Fenster, künstliche Konten) | alle Zeilen sichtbar, Handy untereinander |
| `mailabruf_test.py` 42/42, `mailversand_test.py` 8/8, `mailkonten_web.py` 16/16, `auftragstest_web.py` 83/83, `ap10test_web.py` 90/90 | bestanden |

**Nicht geprüft:** das Skript auf dem echten Server mit echtem STRATO und echtem systemd.

## Mailkonten nach Mailarten, Von und An (17.12.2026, Zweig `mail-automatik`)

Entwicklungsrechner, künstliche Daten, nachgebaute Mailverbindung (kein echter Mailserver).

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/mailabruf_test.py` (erweitert um M6: Absender der Server-Mails, Rückfall auf Server-Versand) | 42/42 |
| `werkzeuge/mailversand_test.py` (neu): Tagesmail, Zeiten-Export, Beleg anfordern, Monatserinnerung über gewähltes Konto bzw. Server-Versand; ohne Server-Versand; Empfänger an den alten Stellen | 8/8 |
| `werkzeuge/mailkonten_web.py` (erweitert): alle Mailarten mit Von/An, keine Passwörter/Serveradressen, ungültige Adresse abgelehnt, Empfänger gespeichert, Einstellungen-Seite löscht sie nicht, Rechte | 16/16 |
| Regression: `auftragstest.py` 68/68, `nachbesserungstest.py` 42/42, `ap09test.py` 85/85, `auftragstest_web.py` 83/83, `ap09test_web.py` 119/119, `ap10test_web.py` 90/90, `ap11test_web.py` 58/58, `ap13_system_web.py` 18/18, `ap13_zugangspruefung.py` 512 Aufrufe 0 Befunde | bestanden |
| `ap13test_web.py` | 55/58 – die drei Fehler (A16 Direktlink `/admin/auftrag`, B3/B4 Push-Bibliothek fehlt auf diesem Rechner) treten **genauso auf dem unveränderten Stand `901dfe4`** auf, stammen also nicht von dieser Änderung |

**Nicht ausgeführt:** `uxtest_web.py` (Playwright fehlt). **Nicht geprüft:** echter Versand über STRATO.

## Einstellungsseite „Mailkonten“ (17.12.2026, Zweig `mail-automatik`)

Entwicklungsrechner, künstliche Daten, Testbetrieb bzw. simulierte Postfächer (keine echte Verbindung).

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/mailabruf_test.py` (erweitert): zusätzlich Zuordnung je Zweck, bisheriges Verhalten ohne Zuordnung, gleiches Postfach für Kunden und Rechnungen abgelehnt, unbekanntes Konto abgelehnt, Protokoll, fremdes Unternehmen kann Postfach nicht übernehmen, Abruf aller zugeordneten Postfächer mit richtigem Unternehmen und Bereich, Rechnungserkennung, keine Passwörter in der Übersicht | 37/37 |
| `werkzeuge/mailkonten_web.py` (neu): Seite im laufenden Programm, keine Passwörter/Serveradressen, Speichern, Ablehnung, Protokoll, ohne Recht weder sehen noch ändern, ohne Anmeldung gesperrt, Menüeintrag, Seite E-Mails und Abrufknopf | 13/13 |
| Regression: `auftragstest.py` 68/68, `nachbesserungstest.py` 42/42, `ap09test.py` 85/85, `auftragstest_web.py` 83/83, `ap09test_web.py` 119/119, `ap13_system_web.py` 18/18, `ap13_zugangspruefung.py` 512 Aufrufe, 0 Befunde | alle bestanden |

**Nicht ausgeführt:** `uxtest_web.py` (Browser-Werkzeug Playwright fehlt auf diesem Rechner) – Darstellung auf Handy/iPad nicht im Browser geprüft. **Nicht geprüft:** echte STRATO-Postfächer.

## Automatischer Abruf des Kundenpostfachs (17.12.2026, Zweig `mail-automatik`)

Entwicklungsrechner, künstliche Daten, simuliertes Postfach bzw. nachgebaute IMAP-Verbindung (keine echte Verbindung).

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/mailabruf_test.py` (neu): Lauf übernimmt neue Mails, nichts doppelt, Unternehmen aus der Kontendatei, sendet nie; Sperre gegen Doppellauf, Fehler wird angezeigt, Sperre danach frei; Abstand 15/30/5/0/ungültig; aus im Testbetrieb; IMAP-Suche „SINCE“, Zeitgrenze, Gesendet-Ordner mit Leerzeichen, fehlender Ordner | 21/21 |
| Regression: `auftragstest.py` 68/68, `nachbesserungstest.py` 42/42, `auftragstest_web.py` 83/83 (inkl. Seite E-Mails und Knopf „Postfach jetzt abrufen“) | alle bestanden |

**Nicht geprüft:** Abruf beim echten STRATO-Postfach (Anmeldung, Ordnername, Laufzeit bei großem Postfach) – das geht nur auf dem Server. Nach dem Einspielen auf der Seite *Kundenaufträge → E-Mails* die Zeile „Zuletzt: …“ ansehen.

## Update-Skript, ein Befehl (16.12.2026)

`werkzeuge/update_skript_test.py c40bd1c` (nachgebauter Dienst statt systemd, künstliche Daten, **echter Systembenutzer `opa-peters-app`**, root-eigener Programmordner): **34/34** – Prüfen ändert nichts, Einspielen, Zurück, im Betrieb scheiternder Stand → automatischer Rückweg (S0–S8); Ein-Befehl-Aufruf mit Selbstaktualisierung des Skripts, falscher Dienstbenutzer → Abbruch, fehlende Eingabe der Freigabe → kein Einspielen auch mit gesetzten Umgebungsvariablen, geschützter Programmordner, Dienst bleibt `opa-peters-app`, systemd-Prüfsumme unverändert, Sicherungsbestand wächst, keine Kennwörter im Protokoll, Rückweg, beschädigte Datenbank wird erkannt (B1–B6b). `update_test.py` 16/16 (braucht `git worktree add /tmp/ap12code c40bd1c`).
**Nicht geprüft:** echtes `systemd`/`journalctl` (nachgebaut), abgeschottetes Netz der Startprobe (`ip` fehlt hier – Ersatz: Testbetrieb ohne Mail/Push), GitHub-Zugang und Python-Version Ihres Servers, die Unit-Datei Ihres Servers (z. B. `ProtectSystem`). Der erste Lauf auf dem Server ist deshalb `opa-update pruefen` (ändert nichts).

## UX- und Bedienungsoptimierung (16.12.2026, Zweig `design-manufaktur-premium`)

Entwicklungsrechner, eigene Instanz je Test, künstliche Daten, Testmodus, Chromium (Geräte nachgebildet). Nacheinander ausgeführt.

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/uxtest_web.py` (neu): acht Bereiche, aktiver Bereich, Rollen (Buchhaltung, Verwaltung, Standortleitung, Service, Produktion: alle Menüziele erreichbar), Übersicht, Standort-Abläufe bis zur Buchung, Leisten bei 375/390/430/820/1180, Tabellen als Karten, Doppelklick, Verlassen-Warnung, Zifferntastatur, Kundenauftrags-Filter und Rückweg | 51/51 |
| `design_pruefung.py` 55 Seiten × 9 Breiten (375–1920), nach Korrektur gezielt nachgemessen | Überlauf 0; Konsolenfehler nur erwartete 404-Seite; Kontrast 0 (Zwischenstand 250 → 0); kleine Bedienflächen: Rest nur Textlinks am Computer (≥ 1180 px) |
| Regression: suchtest_regeln 16/16, suchtest_web 82/82, oberflaechentest 16/16, ap12test_web 101/101, ap13test_web 58/58, ap13_standortfilter_web 18/18, ap13_schreibrechte_web 7/7, ap13_system_web 18/18, ap11test_web 58/58, ap10test_web 90/90, ap09test_web 119/119, produktionstest_web 111/111, push_haken_web 34/34, sicherheitstest 31/31, ap13_ende_zu_ende 70/70, auftragstest_web 70/70, shoptest_web 71/71, bestelltest 108/108 | alle bestanden (nach Anpassung: Menü prüft Recht „Sortiment verwalten“; Aufgabenliste und Produktionskarte bleiben auf der Übersicht, eingeklappt) |
| Syntax: `py_compile` aller `*.py`, `bash -n`, `node --check static/*.js` | ok |

**Nicht ausgeführt / nicht möglich:** Safari/WebKit und echte iPhones/iPads (WebKit hier nicht installierbar); `stammdatentest.py` (braucht den Altstand `--alt`); Stoppuhr-Messung mit echten Mitarbeitern; Last-/Volumentests (`--ohne-volumen`); Tests der nicht umgesetzten Teile (Rezept-Assistent, Inventur-Schnellerfassung, Kalender-Agenda, Buchhaltungs-Ablauf).

## Designüberarbeitung „Manufaktur Premium“ (16.12.2026, Zweig `design-manufaktur-premium`)

Alles auf dem Entwicklungsrechner, eigene Instanz, vollständig künstliche Daten, Testmodus (keine echten Mails, kein echter Push), Chromium. Reihen nacheinander ausgeführt.

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/design_pruefung.py` (36 Verwaltungsseiten, 5 Standortseiten, 2 Anmeldeseiten × 6 Breiten 375/430/768/1024/1440/1920, 258 Ansichten) | waagerechter Überlauf **0**; Konsolenfehler nur die erwartete 404-Testseite; Kontrast: 0 Stellen unter 4,5:1 nach Nachbesserung (Zwischenstand 24 → 3 → 0; gezielte Nachmessung der betroffenen Seiten); kleine Bedienflächen von 183 auf unter 60 (Rest: Textlinks im Fließtext am Computer, Kalender-Tageslinks, „App installieren“ – nachgebessert, nur teilweise neu gemessen) |
| `push_haken_web.py` | 34/34 (Prüfung der Kontrollkästchen an die neue Darstellung angepasst: eigene Darstellung mit sichtbarem Rand statt „native“) |
| `push_schluessel_test.py` (neu) | 7/7 |
| `ap12test_web.py --ohne-volumen` | 101/101 (Erwartung an die Cache-Kennung an `v100-design` angepasst) |
| `ap13test_web.py` | 58/58 |
| `oberflaechentest.py` | 16/16 |
| `ap13_standortfilter_web.py` / `ap13_schreibrechte_web.py` | 18/18 / 7/7 |
| `ap09test_web.py` / `ap10test_web.py` / `ap11test_web.py` | 119/119 / 90/90 / 58/58 |
| `produktionstest_web.py` / `auftragstest_web.py` / `shoptest_web.py` | 111/111 / 70/70 / 71/71 |
| `bestelltest.py --ohne-volumen` | 108/108 |
| `ap13_system_web.py` / `ap13_ende_zu_ende.py` | 18/18 / 70/70 |
| `sicherheitstest.py` / `sicherungstest.py` | 31/31 / 58/58 |

**Gefunden und behoben durch diese Läufe:** (1) Beim automatischen Farbumstellen waren auch Farben der **PDF-Erzeugung** ersetzt worden (Packlisten, Lieferanten-PDF, Lohn-Export brachen ab); zurückgesetzt, Tests wieder grün. (2) Kalender-Kopf „heute“ war Bordeaux auf Bordeaux; behoben.

**Nicht geprüft / offen:**
- **Safari/WebKit, iPhone, iPad** und die **echte Push-Zustellung** auf Apple-Geräten: In dieser Umgebung ist nur Chromium vorhanden (Gerätegrößen werden nachgebildet). Eine erfolgreiche Simulation ist **kein** Nachweis der Zustellung. Vom Betreiber auf echten Geräten zu prüfen: Safari (Mac), iPhone und iPad (Menü, Kontrollkästchen, Standortgerät, Kalender), Push-Anmeldung und eine Test-Benachrichtigung.
- **Produktive Push-Schlüssel:** nicht geprüft (kein Serverzugriff). Auf dem Server einmal `werkzeuge/vapid_pruefen.py` ausführen (nur lesend; Ausgabe: Status + Kennung).
- Lasttest mit großen Datenmengen (`--ohne-volumen` bzw. nicht gesondert wiederholt), Ladezeitmessung `bestellmessung.py`: nicht neu ausgeführt; Änderung betrifft nur Stilregeln und eine Übersichtsseite.
- Vollständige 6-Breiten-Messung nach der letzten Nachbesserung: nur für die geänderten Seiten wiederholt.
- Barrierefreiheit mit Screenreader: nicht geprüft; Kontrast und Tastaturfokus nur rechnerisch/automatisch.


---

## Suche (16.12.2026, Zweig `design-manufaktur-premium`)

Ausgeführt (Chromium, künstliche Daten, nacheinander): `suchtest_regeln.py` 16/16 (inkl. Gleichlauf Browser/Server, 84 Fälle); `suchtest_web.py` 82/82 auf Computer (1280), iPhone (390, Emulation), iPad (820, Touch-Emulation): Rezept/Kalkulator mit Mehlsorten, Reihenfolge, Umlaute, Tippfehler, Artikelnummer, Lieferant, gleichnamige Artikel, 300 Treffer (Nachladen), Enter ohne Absenden, Freitext gesperrt, richtige ID gespeichert, neue/umbenannte Artikel, Mindestbestand ohne Preise, Globale Suche (Relevanz, Unternehmensgrenze), Kundenbestellungen, Standortgerät sieht nur eigene Aufträge. Gesamtregression danach: ap09 119, ap10 90, ap11 58, ap12 101, ap13 58, Oberfläche 16, Produktion 111, Aufträge 70, Shop 71, Bestellung 108, Ende-zu-Ende 70, Sicherheit 31, Standortfilter 18, Push 34; Schreibrechte 7/7.
**Nicht ausgeführt:** Safari/WebKit und echte Geräte (hier nicht verfügbar); `stammdatentest.py` (benötigt Altdatenbank-Ordner, lieferte ohne Argumente keine Ausgabe).

## Wie geprüft wird

### Stufe 1 – Startfähigkeit (vor jedem Commit)

```bash
python -m py_compile app.py buchhaltung.py kundenbestellungen.py
node --check static/app.js static/verwaltung.js static/shop.js static/suche.js static/service-worker.js
bash -n update.sh mail_einrichten.sh
```

### Stufe 2 – Funktionstest in der geschützten Umgebung

Eigenes Datenverzeichnis, eigener Port, eigene PIN – **nie** die echten Daten:

```bash
DATA_DIR=/tmp/op-test ADMIN_PIN=<Testwert> APP_SECRET=<Testwert> \
  HOST=127.0.0.1 PORT=8099 python3 app.py
```

Dann die geänderten Seiten aufrufen, anlegen, ändern, lesen, löschen.

### Stufe 3 – Bestandsschutz

Mit einer **Kopie** der Produktivdatenbank starten, nie mit dem Original.
Anschließend Zählvergleich: Bestellungen, Bestellpositionen, Arbeitszeiten,
Inventurposten, Rezepte, Belege, Buchungen, Kundenbestellungen – vorher und
nachher gleich viele. Dazu Stichproben in jedem Bereich.

### Stufe 4 – Abnahme durch den Betreiber

Prüfung am eigenen Gerät gegen die Abnahmekriterien des Pakets. Erst danach
wird eingespielt, und auch das nur mit gesonderter Freigabe.

---

## T-2026-12-08-01 · Startfähigkeit des Ausgangsstands

| | |
|---|---|
| **Stufe** | 1 |
| **Arbeitspaket** | AP01 |
| **Anlass** | Ausgangsstand festhalten, bevor etwas geändert wird |
| **Grundlage** | Commit `e37cbbe` |
| **Ergebnis** | **bestanden**, 12 von 12 |

| Prüfung | Ergebnis |
|---|---|
| `py_compile app.py` | bestanden |
| `py_compile buchhaltung.py` | bestanden |
| `py_compile kundenbestellungen.py` | bestanden |
| `py_compile api/index.py` | bestanden |
| `py_compile migrate_warengruppen.py` | bestanden |
| `node --check static/app.js` | bestanden |
| `node --check static/verwaltung.js` | bestanden |
| `node --check static/shop.js` | bestanden |
| `node --check static/suche.js` | bestanden |
| `node --check static/service-worker.js` | bestanden |
| `bash -n update.sh` | bestanden |
| `bash -n mail_einrichten.sh` | bestanden |

Cache-Kennung zu Beginn der Arbeit: `opa-peters-bestellung-v83-rezepte`.

---

## T-2026-12-08-02 · Dokumentation ohne Eingriff ins Programm

| | |
|---|---|
| **Stufe** | 1 |
| **Arbeitspaket** | AP01 |
| **Ergebnis** | **bestanden** |

| Prüfung | Ergebnis |
|---|---|
| Keine Änderung an `app.py`, `buchhaltung.py`, `kundenbestellungen.py` | bestätigt über Vergleich mit dem Ausgangsstand |
| Keine Änderung an `static/*` | bestätigt |
| Keine Änderung an `requirements.txt`, `update.sh`, `vercel.json`, `pyproject.toml`, `.gitignore` | bestätigt |
| Keine Datenbankänderung | bestätigt – produktive Datenbanken wurden nicht angefasst |
| Keine Produktivdaten berührt | bestätigt – gearbeitet wurde an einer Arbeitskopie, nicht auf dem Server |
| Alte Dokumentation vollständig erhalten | bestätigt – alle vier README-Dateien unverändert unter `docs/altbestand/` |
| Verschiebung der README-Dateien bricht keine Verweise | **bestätigt** – Suche nach `README` in Programm, Skripten, Konfiguration und Service-Worker: kein Treffer |

---

## T-2026-12-08-03 · Funktionsprüfung der Testinstanz

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP01 (AP01-12) |
| **Umgebung** | leere Datenbank unter `/tmp/op-test`, Port 8099, Testwerte für PIN und Schlüssel |
| **Ergebnis** | **23 von 26 bestanden**, 3 Sicherheitsbefunde |

Beim Start legte das Programm **beide** Datenbanken und alle 40 Tabellen selbst
an – damit ist belegt, dass Strukturänderungen keinen Handarbeitsschritt
brauchen.

### Erreichbarkeit

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| P1 | Startseite | Umleitung zur Anmeldung | HTTP 303 – **richtig** (die Erwartung „200" im ersten Durchlauf war falsch gesetzt) |
| P2 | Standort-Anmeldeseite | 200 | bestanden |
| P3 | Admin-Anmeldeseite | 200 | bestanden |
| P4 | App-Manifest | 200 | bestanden |
| P5 | Gestaltungsdatei | 200 | bestanden |

### Zugangsschutz

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| S1 | `/admin` ohne Anmeldung | gesperrt | bestanden (HTTP 303 zur Anmeldung) |
| S2 | `/admin/products` ohne Anmeldung | gesperrt | bestanden |
| S3 | `/admin/time` ohne Anmeldung | gesperrt | bestanden |
| S4 | falsche Admin-PIN | abgelehnt | bestanden |

### Anmeldung und Sitzung

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| A1 | Anmeldung mit richtiger PIN | Cookie wird gesetzt | bestanden |
| A2 | Cookie mit `HttpOnly` | vorhanden | bestanden |
| A3 | Cookie mit `SameSite` | vorhanden | bestanden |
| A4 | Cookie mit `Secure` | vorhanden | **BEFUND** – fehlt (Befund S7) |
| A5 | Abmelden löscht das Cookie | ja | bestanden |
| A6 | Cookie nach dem Abmelden ungültig | ja | **BEFUND** – das Cookie gilt weiter, Zugriff auf `/admin` war danach erfolgreich (Befund S3) |

### Verwaltungsseiten

| Nr. | Prüfung | Ergebnis |
|---|---|---|
| V1 | 18 Verwaltungsseiten laden (Übersicht, Produkte, Kategorien, Bestellungen, Standorte, Mitarbeiter, Arbeitszeiten, Inventur, Kalkulation, Rezepte, Kundenbestellungen, Buchhaltung, Einkaufsliste, Preisliste, Aufgaben, Einstellungen, Nachrichten, Mehr) | bestanden – **alle** HTTP 200 |

### Daten anlegen und wiederfinden

| Nr. | Prüfung | Ergebnis |
|---|---|---|
| D1 | Produkt anlegen | bestanden |
| D2 | Produkt erscheint in der Liste | bestanden |
| D3 | Kategorie anlegen und wiederfinden | bestanden |

### Schnittstellen und Pfadsicherheit

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| X1 | Webshop-Schnittstelle ohne Signatur | abgewiesen | bestanden (HTTP 401) |
| X2 | Webshop-Schnittstelle mit falscher Signatur | abgewiesen | bestanden (HTTP 401) |
| X3 | Produktionsauftrags-Schnittstelle ohne Token | abgewiesen | bestanden (HTTP 403) |
| X4a | `/static/../app.py` | kein Zugriff | bestanden (HTTP 404) |
| X4b | `/static/%2e%2e/app.py` | kein Zugriff | bestanden (HTTP 404) |
| X4c | `/orders/../../app.py` | kein Zugriff | bestanden |

### Standortanmeldung ohne gesetztes Passwort

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|
| S2b | Standort ohne gesetztes Passwort, leere Eingabe | abgelehnt | **BEFUND** – Anmeldung erfolgreich, Cookie wurde gesetzt (Befund S2) |
| S2c | Standort ohne gesetztes Passwort, falsche Eingabe | abgelehnt | bestanden |

**Bewertung:** Alle drei Befunde sind in `AP01_BESTANDSAUFNAHME.md` Abschnitt 7
als S2, S3 und S7 aufgenommen und AP02 zugeordnet. Es handelt sich nicht um
Fehler, die durch diese Arbeit entstanden sind, sondern um bestehende
Eigenschaften des Systems.

---

## T-2026-12-08-04 · Lastprobe Mehrbenutzerbetrieb – **verworfen**

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP01 |
| **Ergebnis** | **verworfen, Messaufbau falsch** |

Gemessen wurde: 1,0 ms ohne Last, 105,9 ms unter 40 gleichzeitigen Anfragen,
1.031 ms im schlechtesten Fall. Daraus wurde geschlossen, die sequentielle
Abarbeitung bremse den Alltag erheblich.

**Der Schluss war falsch.** Die 40 Last-Anfragen und die Messung liefen in
einem einzigen Python-Prozess. Python lässt dort immer nur einen Faden
rechnen – der messende Faden wurde von den Lastfäden ausgebremst, nicht vom
Server. Der Test hat den Testclient gemessen, nicht die Anwendung.

Ersetzt durch T-2026-12-08-09.

---

## T-2026-12-08-05 · Struktur der Datenhaltung

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP01 (AP01-2) |
| **Ergebnis** | **bestanden**, mit einer Korrektur |

| Prüfung | Ergebnis |
|---|---|
| Anzahl Tabellen | 40 – damit ist „etwa 40" aus dem Masterauftrag bestätigt |
| Verteilung | **zwei** Datenbanken: `bestellsystem.db` (21) und `buchhaltung/buchhaltung.db` (19). Der bisherige Bericht nannte nur eine |
| Anzahl Adressen | 169, davon 130 in der Verwaltung und 2 Schnittstellen |
| Codeumfang | 21.908 Zeilen |
| Strukturen richten sich beim Start selbst ein | bestätigt – beide Datenbanken und alle Tabellen entstanden beim ersten Start |
| Mehrfacher Start schadet nicht | bestätigt – Migrationen prüfen mit `PRAGMA table_info` vor dem Ergänzen |
| Datenbankmodus | `delete` in beiden Datenbanken |

---

## T-2026-12-08-06 · AP02: Grundlagen, Sicherung, Sicherheit (Modulprüfung)

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP02 |
| **Grundlage** | Branch `ap02-fundament` |
| **Ergebnis** | **bestanden**, 54 von 54 |

**Datenbankgrundlagen** (`datenbank.py`)

| Prüfung | Ergebnis |
|---|---|
| WAL wird auf beiden Datenbanken gesetzt | bestanden – `journal_mode` ist `wal` |
| Transaktion wird bei einem Fehler vollständig zurückgenommen | bestanden – Zeilenzahl vor und nach dem Abbruch gleich |
| Strukturschritt läuft genau einmal | bestanden – zweiter Aufruf tut nichts |
| Gescheiterter Strukturschritt lässt den Stand unverändert | bestanden – Version bleibt auf 2 |
| Konsistentes Kopieren und Prüfen einer Datenbank | bestanden |

**Datensicherung** (`sicherung.py`)

| Prüfung | Ergebnis |
|---|---|
| Sicherung erzeugt, beide Datenbanken enthalten | bestanden |
| Zählstand je Tabelle wird mitgeschrieben | bestanden |
| Prüfwiederherstellung: Datenbanken lesbar, Zählstände gleich | **bestanden** |
| Schlüssel `zugang.key` liegt **nicht** im Paket | bestanden – Befund S8 behoben |
| Download ist verschlüsselt | bestanden |
| Falsches Kennwort wird abgelehnt | bestanden |
| Kennwort unter 10 Zeichen wird abgelehnt | bestanden |
| Schlüsselsicherung getrennt und verschlüsselt | bestanden |

**Zugang und Sicherheit** (`sicherheit.py`)

| Prüfung | Ergebnis |
|---|---|
| PBKDF2-Speicherung, richtiges und falsches Passwort | bestanden |
| Alter SHA-256-Hash wird erkannt und als veraltet gemeldet | bestanden |
| Klartextpasswort aus dem Bestand wird erkannt und als veraltet gemeldet | bestanden |
| Leerer gespeicherter Wert gilt nie | bestanden |
| Rollenrechte: Geschäftsführung 15, Service 0, Buchhaltung 2 | bestanden |
| Rechte in einem fremden Unternehmen sind leer | bestanden |
| Abweichung je Person (Zusatz und Entzug) wirkt | bestanden |
| Fehlversuche werden nach acht Versuchen gebremst | bestanden |
| Sitzung nach Widerruf ungültig | bestanden |
| Abgelaufene Sitzung ungültig | bestanden |
| Sammelwiderruf lässt die eigene Sitzung stehen | bestanden |
| Erfundenes Cookie gilt nicht | bestanden |
| CSRF: richtiges Merkmal, fremdes Merkmal, ohne alles, gleiche und fremde Herkunft | bestanden (5 Fälle) |
| Merkmal einer anderen Sitzung gilt nicht | bestanden |
| POST-Formulare werden gestempelt, GET-Formulare nicht | bestanden |
| Zwei-Faktor: Code erkannt, mit Leerzeichen, falscher Code, alter Code | bestanden (4 Fälle) |
| Wiederherstellungscodes: einlösen, nur einmal, erfundener Code | bestanden |
| Vertrauenswürdiges Gerät nur für den eigenen Benutzer | bestanden |
| Gerätesperre beendet die laufende Sitzung sofort | bestanden |
| Änderungsprotokoll mit Vorher und Nachher | bestanden |

---

## T-2026-12-08-07 · AP02: Anwendung im Zusammenspiel

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP02 |
| **Umgebung** | leeres Datenverzeichnis, eigener Port |
| **Ergebnis** | **bestanden**, 26 von 26 |

| Nr. | Prüfung | Ergebnis |
|---|---|---|
| C1 | Jedes Formular trägt das Sicherheitsmerkmal | bestanden |
| C3 | POST ohne Merkmal und ohne Herkunft abgewiesen | bestanden (HTTP 403) |
| C4 | POST von fremder Seite abgewiesen | bestanden (HTTP 403) |
| C5 | POST mit gleicher Herkunft angenommen | bestanden |
| A1 | Anmeldung mit PIN erzeugt eine Sitzung | bestanden |
| A2 | Sitzungskennung ist lang und zufällig (43 Zeichen) | bestanden |
| S3 | **Cookie nach dem Abmelden ungültig** | bestanden – Befund S3 behoben |
| S4 | Erfundenes Sitzungs-Cookie gilt nicht | bestanden |
| S2 | **Standort ohne Passwort lässt niemanden herein** | bestanden – Befund S2 behoben |
| S5 | Standort-Anmeldung mit gesetztem Passwort | bestanden |
| S6 | Falsches Standort-Passwort abgewiesen | bestanden |
| S1 | **Passwort nicht mehr im Klartext in den Einstellungen** | bestanden – Befund S1 behoben |
| S7 | Fehlversuche werden gebremst | bestanden – Befund S5 behoben |
| V1 | 19 Verwaltungsseiten laden | bestanden |
| X1 | Webshop-Schnittstelle weist fehlende Signatur ab, ohne CSRF-Fehler | bestanden |
| X2 | Produktionsauftrag ohne Token gesperrt | bestanden |
| B1–B6 | Sicherung erzeugen, im Verlauf sichtbar, Wiederherstellung geprüft, Prüfbericht, verschlüsselter Download, kurzes Kennwort abgewiesen | bestanden |
| U1–U5 | Konto anlegen, in der Liste, Anmeldeseite zeigt Konto und Notzugang, Anmeldung mit E-Mail, falsches Passwort abgewiesen | bestanden |
| R1–R3 | Service-Rolle kommt nicht an Sicherung und Benutzer; eigene Sitzungen darf jeder sehen | bestanden |
| M1–M3 | Unternehmen sichtbar, zweites begründet gesperrt, Anlegen abgewiesen und nicht angelegt | bestanden |
| P1–P2 | Protokoll zeigt Vorgänge und Anmeldungen | bestanden |

---

## T-2026-12-08-08 · AP02: Bestandsschutz bei der Umstellung

| | |
|---|---|
| **Stufe** | 3 |
| **Arbeitspaket** | AP02 |
| **Verfahren** | Mit dem **alten** Programmstand ein Datenverzeichnis angelegt und gefüllt (15 Produkte, Warengruppen, Standortpasswort im Klartext). Dann denselben Ordner mit dem **neuen** Stand gestartet und verglichen. |
| **Ergebnis** | **bestanden** |

| Prüfung | Erwartet | Ergebnis |
|---|---|---|
| Keine Zeile verloren, in beiden Datenbanken | kein Rückgang | **bestanden** – alle 40 Tabellen unverändert oder gewachsen |
| Neue Tabellen kommen hinzu | 9 | bestanden (7 × `sich_`, `unternehmen`, `unternehmen_standorte`) |
| `unternehmen_id` an den Datentabellen | vorhanden | bestanden |
| Bestandsdaten gehören Unternehmen 1 | alle | bestanden – 15 von 15 Produkten |
| Standorte dem Stammunternehmen zugeordnet | alle | bestanden |
| WAL ist aktiv | ja | bestanden |
| Klartextpasswort ist aus der Datei verschwunden | ja | bestanden |
| **Standort kann sich mit dem bisherigen Passwort anmelden** | ja | **bestanden** |
| **Admin kann sich mit der bisherigen PIN anmelden** | ja | **bestanden** |
| Admin-PIN wird beim Anmelden auf PBKDF2 umgestellt | ja | bestanden |
| Altprodukte, Warengruppen, Bestellungen, Buchhaltung, Inventur, Kalkulation erreichbar | ja | bestanden |

**Bewertung:** Niemand muss ein neues Passwort bekommen. Die Umstellung
passiert beim Start (Standorte) und beim ersten Anmelden (Admin-PIN), ohne
Zutun und ohne Unterbrechung.

---

## T-2026-12-08-09 · Mehrbenutzerbetrieb, saubere Messung beider Stände

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP02 |
| **Verfahren** | **12 getrennte Lastprozesse** (nicht Fäden in einem Prozess), dazwischen 15 Seitenaufrufe aus einem eigenen Prozess. Beide Programmstände nacheinander, identisches Verfahren. |
| **Ergebnis** | **durchgeführt – kein messbarer Vorteil bei schnellen Anfragen** |

| Messung | Alter Stand (`HTTPServer`, kein WAL) | Neuer Stand (`ThreadingHTTPServer`, WAL) |
|---|---|---|
| Seitenladung ohne Last, Mittel | 1,7 ms | 1,7 ms |
| Seitenladung unter Last, Mittel | 3,7 ms | 6,3 ms |
| Median unter Last | 2,1–2,6 ms | 4,9–5,1 ms |
| langsamste Einzelabfrage | 25,2 ms | 23,6 ms |

**Bewertung, ehrlich:** Für schnelle Seiten bringt die Umstellung **keinen**
messbaren Vorteil; unter Last ist der neue Stand im Mittel sogar etwas langsamer,
weil je Anfrage ein Faden angelegt wird. Der Grund für die Umstellung ist ein
anderer: ein **einzelner langer Vorgang** blockiert im alten Stand alle übrigen
Nutzer für seine gesamte Dauer. Belegabholung aus einem Postfach wartet je
Verbindung bis zu 40 Sekunden, ein Monatsexport baut ZIP-Dateien.

**Nachweis dafür steht aus.** Auf einer leeren Testinstanz läuft keine Anfrage
lang genug: der Versuch mit `/admin/backup` brauchte 15 ms und blockierte
erwartungsgemäß nichts. Ein belastbarer Nachweis braucht echte Datenmengen
(Z5) oder ein eingerichtetes Postfach (Z4) und wird dort nachgeholt.

**Was gesichert ist:** `HTTPServer` arbeitet Anfragen nacheinander ab – das
steht im Code und ist dokumentiertes Verhalten von Python. Die Umstellung
beseitigt diese Eigenschaft. Dass sie im Alltag hilft, ist plausibel, aber bis
zur Messung mit echten Daten **nicht belegt**.

---

## T-2026-12-08-10 · AP02: Testbetrieb

| | |
|---|---|
| **Stufe** | 2 |
| **Arbeitspaket** | AP02 |
| **Ergebnis** | **bestanden** |

| Prüfung | Ergebnis |
|---|---|
| Hinweisband „TESTBETRIEB" auf Anmeldeseite und in der Verwaltung | bestanden |
| `mail_senden` verschickt nichts, **auch mit gesetzten SMTP-Daten** | bestanden – Meldung „Testbetrieb: es werden keine echten E-Mails verschickt." |
| SMTP-Verbindung wird verweigert | bestanden |
| Push-Nachrichten werden nicht verschickt | bestanden |
| Testmail im Adminbereich geht nicht hinaus | bestanden |
| `testumgebung.sh` ist syntaktisch fehlerfrei | bestanden |

**Nicht geprüft:** die Einrichtung auf dem echten Server. Dafür fehlt der
Serverzugang (Z1). Das Skript ist vorbereitet, die Schritte stehen im Bericht.

---

## Nicht ausgeführte Tests

Ausdrücklich benannt, wie der Masterauftrag es verlangt (B3):

| Test | Warum nicht | Nachzuholen, sobald |
|---|---|---|
| Stufe 3 – Bestandsschutz mit echten Datenmengen | keine Kopie der Produktivdatenbank vorhanden (Z5) | eine anonymisierte Kopie vorliegt |
| Mailversand und Belegabholung im Echtbetrieb | keine Mailzugänge (Z4); in der Testinstanz wurde der Versand erwartungsgemäß mit „nicht eingerichtet" abgelehnt | die Zugänge auf dem Server eingerichtet sind |
| Webshop-Schnittstelle mit echter Signatur und echten Daten | kein `WEBSHOP_SECRET`, kein WordPress-Zugang (Z3) | der Zugang geklärt ist |
| Bestellvorgang über die Standortanmeldung von Anfang bis Ende | die Testinstanz hatte keine eingerichteten Standorte mit Sortiment; der Zugangsschutz wurde geprüft, der vollständige Bestellweg nicht | in AP05, mit eingerichteten Teststandorten |
| Zeiterfassung, Inventur, Kalkulation, Buchhaltung im Durchlauf | braucht Testdaten (Mitarbeiter, Sortiment, Belege) | in den jeweiligen Paketen AP09 und AP11 |
| PDF-Erzeugung und Excel-Export | braucht Bestell- und Zeitdaten | in AP05 und AP11 |
| Push-Nachrichten | keine VAPID-Schlüssel, keine Testgeräte | in AP12 |
| Performance an echten Tabellengrößen | Testdatenbank war leer, also unrealistisch schnell | sobald Z5 vorliegt |
| Tests auf iPhone, iPad und Standort-Tablet | keine Geräte in dieser Umgebung | durch den Betreiber, in AP03 |
| ~~Wiederherstellung einer Sicherung~~ | **in AP02 erledigt**, siehe T-2026-12-08-06 und -07 | – |
| Einrichtung der Testinstanz auf dem Server | kein Serverzugang (Z1); Skript und Anleitung liegen vor | der Betreiber das Skript ausführt |
| Wiederherstellung mit echten Datenmengen | keine Kopie der Produktivdatenbank (Z5) | eine anonymisierte Kopie vorliegt |
| Zwei-Faktor-Anmeldung auf einem echten Handy | keine Authenticator-App in dieser Umgebung; die Code-Berechnung ist geprüft | der Betreiber es einmal einrichtet |

---

## Vorlage für neue Einträge

```
## T-JJJJ-MM-TT-nn · Kurztitel

| | |
|---|---|
| **Stufe** | 1 / 2 / 3 / 4 |
| **Arbeitspaket** | APxx |
| **Anlass** | welche Änderung geprüft wird |
| **Grundlage** | Commit, Branch |
| **Ergebnis** | bestanden / mit Einschränkung / nicht bestanden |

| Nr. | Prüfung | Erwartet | Ergebnis |
|---|---|---|---|

**Gefundene Fehler und Behandlung**
–

**Nicht ausgeführt**
–
```

---

*Wird bei jedem Test nachgeführt.*

---

## T-2026-12-08-11 – Mehrbenutzerbetrieb mit realistischen Datenmengen

**Art:** automatisiert · **Werkzeug:** `werkzeuge/lasttest.py` · **Stand:** `ap02-fundament`
**Ausgeführt:** ja, am 08.12.2026 · **Wiederholbar:** ja, `python3 werkzeuge/lasttest.py`

**Datenbestand:** 300 Artikel, 2.000 Bestellungen, 6.000 Bestellpositionen,
5.000 Arbeitszeiten, 40 MB Belege – zusammen 41,6 MB. Alles künstlich
erzeugt, keine Produktivdaten.

| Nr | Lage | Ergebnis |
|---|---|---|
| L1 | 24 gleichzeitige Bestellungen beider Standorte | **bestanden** – 24 von 24 angenommen in 1,8 s, keine Fehler |
| L2 | 40 gleichzeitige Zeiterfassungen | **bestanden** – alle angenommen |
| L3 | 30 gleichzeitige Statusänderungen an 6 Bestellungen | **bestanden** – keine verlorene Änderung, kein Fehler |
| L4a | Langer Vorgang braucht messbar Zeit | **bestanden** – Sicherungsdownload 1,8 s, 40,0 MB |
| L4b | Standort arbeitet während des langen Vorgangs weiter | **bestanden** – Bestellseite ohne Last 20 ms, während des Vorgangs 23 ms, langsamste Antwort 26 ms |
| L5a | Sicherung während laufender Schreibvorgänge | **bestanden** – Paket erzeugt, 11 Schreibvorgänge parallel, 0 Fehler |
| L5b | Diese Sicherung ist in sich stimmig | **bestanden** – alle 14 Prüfungen der Wiederherstellung bestanden |
| L5c | Keine Schreibfehler während der Sicherung | **bestanden** – 0 Fehler |
| L6 | 400 Schreibvorgänge aus 10 Fäden auf derselben Datenbank | **bestanden** – 400 geschrieben in 0,2 s, kein Sperrfehler |
| L7 | Doppelte Bestellung aus zwei gleichzeitigen Absenden | **Verhalten festgehalten** – es entstehen **zwei** Bestellungen. Ein Schutz dagegen ist nicht gebaut und gehört nach AP05-5. Kein Datenverlust, aber eine Doppelbestellung muss heute von Hand erkannt werden. |

**Bewertung von L4b:** Das ist der von Ihnen geforderte Nachweis. Während ein
Vorgang 1,8 Sekunden lang 40 MB zusammenpackt, antwortet die Bestellseite
weiter in 23 Millisekunden statt 20. Vor der Umstellung auf parallele
Bearbeitung hätte der Standort 1,8 Sekunden lang gewartet.

**Offen geblieben:** L7 ist keine bestandene Prüfung, sondern eine
Feststellung. Die Doppelbestellung bleibt bis AP05 möglich.

---

## T-2026-12-08-12 – Anonymisierung der Testdaten

**Art:** automatisiert und praktisch · **Werkzeug:** `werkzeuge/anonymisieren.py`
**Ausgeführt:** ja, gegen **selbst erzeugte künstliche Daten** (siehe T-15). **Berichtigung:** Im Abschlussbericht zu AP02 stand hier „Kopie des echten Produktivdatenbestands“. Das war falsch: Ich hatte nie Zugriff auf Produktivdaten, die Testdaten stammten aus meinem eigenen Testgenerator. Außerdem war die damalige Prüfung zu schwach, weil Testtabellen teils leer waren – T-15 ersetzt sie.

| Prüfung | Ergebnis |
|---|---|
| Alle Textspalten mit Personenbezug in beiden Datenbanken ersetzt | **bestanden** |
| Konten, Sitzungen, Geräte, Protokolle, Fehlversuche geleert | **bestanden** – 7 Tabellen |
| Mailzugänge, Belege, Belegzuordnungen, Kundendokumente geleert | **bestanden** – 13 Tabellen |
| Gespeicherte Geheimnisse (`einstellungen.wert`) geleert | **bestanden** – 7 Zeilen |
| Standort-Passwörter, PIN-Hash, Mailadressen in den Einstellungen geleert | **bestanden** |
| Löhne und Stundenziele auf 0 | **bestanden** |
| Dokumente, Belegarchiv, Bilder, Exporte, Schlüssel nicht übernommen | **bestanden** |
| Selbstprüfung findet keine Reste | **bestanden** – „keine personenbezogenen Reste gefunden" |
| System bleibt bedienbar | **bestanden** – 15 Artikel mit Namen und Einheit erhalten, Unternehmen erhalten |

**Wichtig:** Findet die Selbstprüfung Reste, bricht die Einrichtung ab und
lässt die Testfassung gestoppt. Lieber keine Testumgebung als eine mit echten
Kundendaten.

**Nicht geprüft:** der Ablauf auf dem echten STRATO-Server. Dafür fehlt mir
der Serverzugang. Geprüft ist das Werkzeug ausschließlich gegen künstliche Daten (T-15); gegen echte Betriebsdaten wurde es nie ausgeführt.

---

## T-2026-12-08-13 – Rückrollen ohne Aussperren und ohne Datenverlust

**Art:** automatisiert · **Werkzeuge:** `werkzeuge/zugaenge_zurueck.py`, `werkzeuge/verlustvorschau.py`
**Ausgeführt:** ja

| Prüfung | Ergebnis |
|---|---|
| Standort mit Klartext-Passwort vor der Umstellung | **zurückgeholt** – alter Stand kommt wieder herein |
| Standort mit `sha256:`-Passwort vor der Umstellung | **zurückgeholt** |
| Standort, der schon vorher existierte | **zurückgeholt** |
| Standort, der erst **nach** der Umstellung angelegt wurde | **ausdrücklich gemeldet** – „Für diese Standorte war in der Sicherung kein Passwort", mit Namen; muss von Hand neu gesetzt werden |
| Zugang zur Verwaltung | **zurückgeholt**, mit Warnung, dass damit die alte PIN wieder gilt |
| 17 Bestellungen, die nach der Umstellung entstanden sind | **alle 17 erhalten** – die Datenbank wird beim Rückrollen nicht angefasst |
| Sicherheitskopie der aktuellen Einstellungen angelegt | **ja** – `settings.json.vor_zugaengen_zurueck` |
| Verlustvorschau vor dem Einspielen einer alten Sicherung | **bestanden** – meldete 13.825 Einträge Verlust (2.049 Bestellungen, 6.076 Positionen, 5.400 Arbeitszeiten, 300 Artikel) samt Datum des letzten Eintrags und verweigerte nicht, sondern warnte deutlich |

**Was damit widerlegt ist:** die Sorge, ein Rückrollen könnte alle
Standortmitarbeiter aussperren, und die Sorge, ein Einspielen könnte
unbemerkt neue Geschäftsdaten löschen. Unbemerkt geht es nicht mehr.

**Nicht geprüft:** `./update.sh zurueck` auf dem echten Server. Geprüft sind
die beiden Werkzeuge, die es aufruft.

---

## T-2026-12-08-14 – Sicherheitszusagen aus AP02

**Art:** automatisiert · **Werkzeug:** `werkzeuge/sicherheitstest.py`
**Ausgeführt:** ja, am 08.12.2026 · **Wiederholbar:** ja
**Vorgehen:** eigene Instanzen mit eigenem Datenverzeichnis, drei Durchgänge
mit unterschiedlich gesetzten Umgebungsvariablen. Geprüft wird jeweils der
Umgehungsversuch, nicht der gutwillige Normalfall.

### Durchgang 1 – ohne gesetzte PIN und ohne Freigabe

| Nr | Prüfung | Ergebnis |
|---|---|---|
| P1 | Die alte Vorgabe-PIN `1234` kommt nicht mehr herein | **bestanden** |
| P2 | Ersteinrichtung mit falschem Schlüssel abgewiesen | **bestanden** |
| P3 | Der Einrichtungsschlüssel erscheint nicht in der Webseite | **bestanden** – nur in Datei und Protokoll auf dem Server |
| P4 | Ersteinrichtung mit richtigem Schlüssel legt genau ein Konto an | **bestanden** – 1 Konto in der Datenbank |
| P5 | Der Schlüssel gilt nur einmal | **bestanden** – zweiter Versuch abgewiesen, weiterhin 1 Konto |
| P5b | Die Schlüsseldatei ist danach weg | **bestanden** |
| P6 | Formular ohne Sicherheitsmerkmal abgewiesen | **bestanden** – HTTP 403 |
| P7 | Fremde Herkunft abgewiesen, **auch mit gültigem Merkmal** | **bestanden** – HTTP 403 |
| P7b | Hinter einem Webserver, der den Namen nicht weitergibt, bleibt die Anmeldung möglich | **bestanden** – sonst käme niemand mehr herein |
| P7c | Dort ohne Merkmal trotzdem dicht | **bestanden** – HTTP 403 |
| P8 | Sieben Verwaltungsseiten ohne Anmeldung nicht erreichbar | **bestanden** |
| P9 | Die Standortanmeldung öffnet keine Verwaltungsseite | **bestanden** – vier Seiten geprüft |
| P10 | Standort ohne gesetztes Passwort ist gesperrt | **bestanden** – leere Eingabe genügt nicht |
| P11 | Nach mehreren Fehlversuchen wird gesperrt | **bestanden** – ab dem 9. Fehlversuch |
| P12 | Während der Sperre kommt auch das richtige Passwort nicht herein | **bestanden** – die Sperre gilt für die Kennung, sonst ließe sie sich aussitzen |

### Durchgang 2 – Notfallzugang gesetzt

| Nr | Prüfung | Ergebnis |
|---|---|---|
| P13 | Notfallzugang mit langem Wert kommt herein | **bestanden** |
| P14 | Er darf Konten, Sicherung und Geräte | **bestanden** – drei Seiten offen |
| P15 | Er kommt **nicht** an Bestellungen, Buchhaltung, Einstellungen, Artikel, Unternehmen, Zeiten | **bestanden** – sechs Seiten gesperrt |
| P16 | Seine Nutzung steht im Änderungsprotokoll | **bestanden** |
| P17 | Ein zu kurzer Notfallzugang wird nicht angenommen | **bestanden** – „1234" wird abgewiesen |

### Durchgang 3 – Sperre für ein zweites Unternehmen

| Nr | Prüfung | Ergebnis |
|---|---|---|
| P18 | Ohne Freigabe meldet die Sperre „nicht bereit" | **bestanden** – 213 offene Abfragen, keine Freigabe |
| P19 | Anlegen eines zweiten Unternehmens wird verweigert | **bestanden** – mit Begründung |
| P20 | Die Freigabe allein genügt **nicht** | **bestanden** – Freigabe gesetzt, trotzdem nicht bereit, weil 213 Abfragen offen sind |
| P21 | Auch mit Freigabe bleibt es verweigert | **bestanden** |

**Ergebnis: 24 von 24 Prüfungen bestanden.**

**Dabei gefunden und behoben:** Ein Formular von einer fremden Seite wurde
angenommen, wenn es ein gültiges Sicherheitsmerkmal mitbrachte. Das ist
übliche Praxis und war kein akuter Fehler – eine fremde Seite kann das
Merkmal nicht lesen. Sie hatten aber ausdrücklich verlangt, dass fremde
Herkunft abgewiesen wird, also wird sie es jetzt. **Überholt:** Die damalige Ausnahme für Webserver, die den Namen nicht weitergeben, wurde durch die ausdrücklich konfigurierte Serveradresse ersetzt (siehe T-15).

**Nicht geprüft:** Zwei-Faktor-Anmeldung und vertrauenswürdige Geräte im
Zusammenspiel mit echten Authentifizierungs-Apps. Die Rechenkerne dafür sind
in T-08 einzeln geprüft, der Ablauf im Browser nicht.

---

## T-2026-12-08-15 – Korrekturen zur bedingten Abnahme AP02

**Art:** automatisiert · **Ausgeführt:** ja, alles gegen **künstliche Daten** in `/tmp` der Entwicklungsumgebung · **nicht** praktisch auf dem STRATO-Server

| Werkzeug | Ergebnis |
|---|---|
| `werkzeuge/sicherheitstest.py` | **31 von 31** bestanden |
| `werkzeuge/sicherungstest.py` (neu) | **24 von 24** bestanden |
| `werkzeuge/lasttest.py` | **11 von 11**, fünfmal hintereinander ohne abgebrochene Aufrufe |
| `werkzeuge/testdaten.py` + `anonymisieren.py` + `anonymisierung_pruefen.py` (neu) | **bestanden**: nach dem Anonymisieren steht keine Marke mehr im Verzeichnis, auch nicht in den Rohbytes der Datenbanken |

| Korrektur | Prüfungen |
|---|---|
| 1 Verschlüsselung Pflicht | S1 ohne Kennwort keine Sicherung und keine Datei; S2 drei schwache Kennwörter abgelehnt; S3 starkes Kennwort: nur eine verschlüsselte Datei, Inhalt nicht im Klartext lesbar |
| 2 Externe Sicherung | S4 Kopie am zweiten Ort nur verschlüsselt, gleiche Prüfsumme, keine `.teil`-Datei; S5 Ort nicht erreichbar → lokal erfolgreich, aber ausdrücklich „fehlgeschlagen“ samt Warnung im Zustand; S5c unbrauchbarer Ort ebenso; S6 ohne Ort „nicht eingerichtet“ |
| 3 Herkunft und Merkmal hinter Reverse Proxy | P7 fremde Herkunft abgewiesen (auch mit gültigem Merkmal und abweichendem internem Host-Kopf); P7b Herkunft = konfigurierte Adresse → Anmeldung möglich; P7d Unterdomäne, anderes Schema, anderer Anschluss abgewiesen; P13 ohne konfigurierte Adresse geht die Anmeldung über das Merkmal |
| 4 Schwache Notfallpasswörter | P17–P17e: `1234`, ein Wert mit „Notfall“, ein Passwort-Muster, ein wiederholtes Zeichen, nur Ziffern werden abgelehnt; P13 ein starker Wert wird angenommen |
| 5 künstliche Testdaten | `lasttest.py --nur-daten` ausgeführt; `testumgebung.sh kuenstlich` nur auf Syntax geprüft |
| 7 Dateischutz | `settings.json`, Datenbanken, Sicherungsordner und -pakete mit 0600/0700 an frischer Instanz gemessen |
| Wiederherstellung | S7 Prüfwiederherstellung entschlüsselt und prüft; S7b danach nichts Entschlüsseltes im Prüfstand; S8 falsches Kennwort scheitert; S9 Download nur mit starkem Kennwort, verschlüsselt |
| S10 | Anmeldeseite und übrige Antworten ohne `Access-Control-Allow-Origin` |

**Schwächen der Prüfwerkzeuge selbst, gefunden und behoben**
- Die Anonymisierung ersetzte, was nach Personendaten *aussah*. Spalten mit harmlosem Namen (Rohdaten von Webshop-Bestellungen, Chat-Nachrichten, Verwendungszweck, PDF-Inhalte) blieben unbemerkt stehen. Jetzt wird alles ersetzt, was nicht ausdrücklich als unbedenklich geführt ist; verdächtige Werte in behaltenen Spalten werden ebenfalls ersetzt; die Datenbank wird nach dem Überschreiben neu geschrieben (sonst bleiben alte Inhalte in freien Seiten); die Prüfung liest unabhängig die Rohbytes.
- Der Lasttest ließ Ausnahmen in Prüffäden verschwinden. Dabei trat auf, dass der Webserver Verbindungen zurücksetzte (S16, behoben). Jetzt zählt jeder Abbruch.
- Die Prüfung S7 hatte zunächst eine immer wahre Bedingung; sie prüft jetzt wirklich.

**Bekannte Einschränkung:** In S7 meldet die Anwendungsprüfung „Erfolg gesamt: nein“, weil die künstlichen Datenbanken dort nur eine Tabelle haben. Die vollständige Prüfung gegen die echte Struktur ist L5b im Lasttest (bestanden).

**Nicht geprüft:** alles auf dem STRATO-Server, der echte zweite Sicherungsort, die Kette mit dem echten Webserver, Zwei-Faktor mit echter App, vertrauenswürdige Geräte im Browser, vollständige Wiederherstellung samt Programmstart und Funktionstests – verbindlich offen, siehe `docs/FORTSCHRITT.md`.

---

## T-2026-12-08-16 – AP03: Oberfläche, Standortbereich, Mandantenabfragen

**Umgebung:** eigene Instanz, eigener Port, vollständig künstliche Testdaten (2000 offene Bestellungen, 303 Artikel, zwei Standorte), echter Chrome-Browser (Playwright). Keine Produktivdaten.

| Werkzeug | Ergebnis |
|---|---|
| `werkzeuge/oberflaechentest.py --fotos` | **16 von 16** bestanden |
| `werkzeuge/sicherheitstest.py` | 31 von 31 |
| `werkzeuge/sicherungstest.py` | 24 von 24 |
| `werkzeuge/lasttest.py` | 11 von 11 |
| `py_compile`, `node --check`, `bash -n` (Liste aus CLAUDE.md §9) | ohne Fehler |

**Was der Oberflächentest prüft:** Anmeldung beider Standorte; 24 Verwaltungsseiten laden im neuen Rahmen; keine Verwaltungsseite über 2 Sekunden (außer Bestellseite, Grenze 5 Sekunden, mit 2000 offenen Bestellungen 2,5–3,1 s; vor AP03 ≈ 2,9 s, also nicht schlechter, Verbesserung ist AP05); Seitenmenü, Unternehmen, Glocke, Profil; Suche gesperrt und als „folgt mit AP12“ gekennzeichnet; Standortfilter nur dort, wo er wirkt; Standortseiten ohne Verwaltungsmenü; Standort kommt in keine Verwaltungsseite (9 Seiten); Bestellsuche zeigt keine Händler und keine Preise; Schwarzenbek findet seine Bestellung, Büchen nicht; ohne Anmeldung keine Bestellsuche.

**Bildschirmfotos (künstliche Daten):** Verwaltung Computer/iPad/iPhone, Menü iPhone, Sortiment, Bestellungen, Glocke, Standort-Tagesübersicht iPad/iPhone, Bestellsuche iPad, Anmeldung iPhone. Durchgesehen: Computer-Verwaltung, iPad-Tagesübersicht, iPhone-Übersicht.

**Nicht ausgeführt:** echtes iPhone/iPad/MacBook (nur nachgebildete Bildschirmgrößen); Test mit den echten Standorttablets; Bedienung durch Mitarbeiter; Calder-Schrift (nicht vorhanden, Ersatzschrift Barlow Condensed); jede einzelne Altseite im Detail auf Feinheiten des Aussehens; Barrierefreiheit mit Vorlesehilfe; Test auf dem STRATO-Server.


## T-2026-12-08-17 – AP04: Artikel- und Lieferantenstammdaten

Alles mit vollständig künstlichen Daten, eigener Instanz; Altbestand mit dem Stand AP03 erzeugt.

| Prüfung | Ergebnis |
|---|---|
| `werkzeuge/stammdatentest.py --alt <AP03-Stand> --gross` | **73 von 73** (ohne `--gross` 72 von 72) |
| `werkzeuge/sicherheitstest.py` | 31 von 31 |
| `werkzeuge/sicherungstest.py` | 24 von 24 |
| `werkzeuge/lasttest.py` | 11 von 11 |
| `py_compile`, `node --check`, `bash -n` | ohne Fehler |

**Abgedeckt:** Übernahme (Zählstände, Bestellungen/Inventuren/Rezepte bit-genau unverändert, Schreibvarianten eines Lieferanten vereint, Ähnliches nur Vorschlag, geratene Gebinde und Dubletten auf der Prüfliste, zweiter Start ohne Doppelungen); Einheiten und Dezimalrechnung; Artikel anlegen/ändern; mehrere Lieferanten mit unterschiedlichen Gebinden und Preiswechsel; Preisverlauf; fehlende und widersprüchliche Daten; Gebinde bestätigen; Zusammenführen nur bei Identität; verwendete Artikel nur deaktiviert; Rechte (Service, Produktion, Standort, Preise in der Seite); Standortzuordnung; Mandantentrennung (Lesen und Schreiben über fremde Zeilen); Gleichzeitigkeit (parallele Preispflege, 8 Schreiber auf eine Zeile – genau einer gewinnt, 6 gleichzeitige Neuanlagen – genau ein Artikel); 5000 zusätzliche Artikel laden unter 3 s.

**Nicht ausgeführt:** Test mit echten Produktivdaten (nur in der geschützten Testumgebung nach Freigabe); Einspielen auf dem STRATO-Server; Bedienung durch Mitarbeiter; echte Geräte; Wirkung auf die Kalkulation in allen Rezeptvarianten (nur Stichprobe); Preislisten-Import mit echten Händlerdateien; Oberflächentest AP03 nach der Filteränderung ist nachzuholen (siehe unten, falls ausgeführt).


## T-2026-12-12-01 – AP04: Nachbesserungen

`werkzeuge/stammdatentest.py --alt <AP03-Stand>`: **85 von 85** bestanden (neu: K1–K6d). Geprüft: Standard bevorzugte Quelle (günstigere Quelle ändert die Kalkulation nicht), Methodenwechsel, manueller Preis, Ablehnung ungültiger Wahl, Altbestand 9,99 € unverändert mit Prüflisteneintrag, fremde Lieferantennummer wird nicht umgehängt, Zusammenführen erhält B-100 und B-ALT, fehlende Preise (Preis geleert, Warnung, Rezept gekennzeichnet, Verlauf erhalten, Wiederherstellung bei Reaktivierung).
**Nicht ausgeführt:** Wirkung auf alle Kalkulationsansichten mit echten Rezepten.


---

## T-2026-12-12-AP05 – Internes Warenbestellsystem (Branch `ap05-bestellungen`)

Alle Tests mit vollständig künstlichen Daten, eigene Instanz und eigener Port.

| Test | Ergebnis |
|---|---|
| `werkzeuge/bestelltest.py` (PIN und Übergang, beide Standorte, Sortimente, Tagesmarkierung, bewusste Wiederholung, Doppelschutz nacheinander/gleichzeitig/zwei Geräte/Neuladen/ohne Vorgangsnummer/fremde Vorgangsnummer, Tageswechsel inkl. Sommer-/Winterzeit, Gebinde, Quellen, Einkaufsliste mit Kosten, fehlende Preise, Preisrecht, historische Daten, Standortliste und PDF, PDF-Zugriff je Standort, Rechte, Mandantentrennung, keine Produktionsaufgaben, wiederholbarer Start, 2.000 Bestellungen, 16 gleichzeitige Bestellungen) | **88 von 88** |
| `lasttest.py` | 11 von 11 – L7 ist jetzt eine harte Prüfung: 2 gleichzeitige Absendungen → genau 1 Bestellung (vorher 2) |
| `stammdatentest.py --alt` | 85 von 85 (Prüfsummen nehmen die von AP05 ergänzten Spalten aus) |
| `sicherheitstest.py` | 31 von 31 |
| `sicherungstest.py` | 24 von 24 |
| `oberflaechentest.py` | 16 von 16 |
| `py_compile` aller Module und Werkzeuge, `bash -n`, `node --check` aller Skripte | bestanden |

**Messung** (`werkzeuge/bestellmessung.py`, 300 Artikel, 2.000 offene Bestellungen mit je 3 Positionen, Median aus 3 Läufen):

| Seite | vorher | nachher |
|---|---|---|
| Offene Bestellungen | 2,07 s · 6.418 KB | 0,04 s · 137 KB |
| Einkaufsliste | 0,14 s · 405 KB | 0,09 s · 507 KB (mehr Angaben je Artikel) |
| Übersicht (`/admin`) | 0,08 s | 0,11 s |
| Shop Schwarzenbek | 0,02 s | 0,02 s |

**Nicht ausgeführt / Grenzen:** kein Test auf dem echten STRATO-Server und mit echten Daten; Test mit echten Handys/iPads nur über die Browser-Engine (Bildschirmfotos), nicht auf Geräten; die PDF-Prüfung liest Text (pdftotext), nicht das Druckbild; PIN-Eingabe wurde nur über HTTP geprüft, nicht mit Bildschirmtastatur.


## T-2026-12-12-AP05b – Nachbesserungen AP05

`bestelltest.py` jetzt **118 von 118** (neu: N1 Personenkennung und Umbenennung, N2 Lieferanten-PDF und Rechte, N3 mehrseitige Packliste, N4 Warenkorb-Trennung und gleichzeitige Geräte, N5 Austausch von APP_SECRET, B1f0–B1h Übergang und PIN-Pflicht). Regression: lasttest 11/11, stammdatentest 85/85, sicherheitstest 31/31, sicherungstest 24/24, oberflächentest 16/16.
**Nicht ausgeführt:** echte Mehr-Geräte-Prüfung mit zwei Tablets (nur gleichzeitige Anfragen mit demselben Anmeldecookie); die Anzeige „Seite n von N“ wurde im Text der PDF, nicht im Druck geprüft.


---

## T-2026-12-12-AP06b – Nachbesserungen

Ausgeführt: `shoptest.py` 122/122 (neu T10 Gerätedauer, T11 Stornierung/Umbuchung, T12 Abholzeiten, T13 Übergabe/Wiederholung), `shoptest_web.py` 71/71, `bestelltest.py --ohne-volumen` 108/108, `sicherheitstest.py` 31/31, `sicherungstest.py` 24/24, Syntaxprüfungen aller Module und JS-Dateien.
**Nicht ausgeführt / nicht praktisch geprüft:** Auswahl der Abholzeit im Browser (Skript syntaxgeprüft, noch kein Browserlauf), Verknüpfung mit dem echten WordPress-Plugin, Umstellung/Import bestehender Reservierungen (nur Plan).

## T-2026-12-12-AP06 – Onlineshop

Alle Tests mit vollständig künstlichen Daten, eigene Instanz, eigener Port, kein Zugriff auf die Live-Seite.

| Werkzeug | Ergebnis | Inhalt |
|---|---|---|
| `werkzeuge/shoptest.py` | **85/85** | Terminlogik (Vorlauf, Produktionstage, Sperrtage), Produkte, Varianten, Preise, Rabatte, manipulierte Angaben, Kalender, Bestellung, Doppelsendung, Vitrinen (11:00/12:00, 1–3 Tage, 390 € bei 3 Tagen, Handsperre), 8 gleichzeitige Bestellungen → genau 1 Reservierung, fehlgeschlagene Weitergabe und Wiederholung, Bot-Schutz, Bilder (3:1 bleibt 3:1) |
| `werkzeuge/shoptest_web.py` | **91/91** | echte Web-Anfragen: Verwaltung (Produkte mit Bildupload, Geräte, Rabatt, Regeln, Sperrtag), öffentlicher Shop, Rechte (403 ohne Recht, ohne Anmeldung Umleitung, Standort ohne Zugang), keine internen Felder in Seiten/Schnittstellen, Bildpfade (Pfadflucht), Herkunftsprüfung, 6 gleichzeitige Vitrinenbestellungen bei 2 Geräten → 2 angenommen, 6 gleichzeitige gleiche Vorgangsnummern → 1 Bestellung, Weitergabe/Wiederholung, bestehende WordPress-Schnittstelle (Signatur, Doppelsendung), Ladezeiten (Übersicht 63 Produkte, Preis, Kalender), Browser (Chrome, Handy 390 px und Computer): Warenkorb von rechts ohne Neuladen, Kasse mit Kalender, echte Bestellung bis zur Bestätigung, keine Skriptfehler |
| `werkzeuge/bestelltest.py` | 118/118 | Regression AP05 (eine veraltete Erwartung „2,00 kg" → „2 kg" angepasst, Programm unverändert) |
| `werkzeuge/stammdatentest.py` | 85/85 | Regression AP04 |
| `werkzeuge/sicherheitstest.py` | 31/31 | Regression AP02 |
| `werkzeuge/sicherungstest.py` | 24/24 | Regression AP02 |
| `werkzeuge/oberflaechentest.py` | 16/16 | Regression AP03 |
| `werkzeuge/lasttest.py` | 11/11 | Regression Mehrbenutzer |
| `py_compile`, `bash -n`, `node --check` | bestanden | alle Dateien inkl. neuer |

**Nicht geprüft (ausdrücklich):**
- Einbettung in die **echte** WordPress-Seite (Rahmen/Link) – kein Zugriff auf Plugin-Code, Seiteneditor und Einstellungen.
- Übernahme der echten Produkte und Preise aus WordPress (Preise sind über den Lesezugang nicht sichtbar).
- Abgleich der Mietgeräte-Bestände mit dem WordPress-Reservierungs-Plugin (Bestand dort nicht lesbar).
- Kontaktformulare auf WordPress (WPForms) – nicht angefasst, Schutz dort unverändert.
- Ladezeiten auf dem echten Server hinter STRATO/Proxy, echte Handys (nur Chrome mit Handy-Maßen).
- Bild-Upload ohne Pillow (Programmzweig nur auf Meldung geprüft).
- Online-Zahlung (nicht gebaut; Zahlungs-Plugins in WordPress sind deaktiviert).

## T-2026-12-12-AP07 – Kunden- und Auftragsverwaltung

Alle Tests mit künstlichen Daten und simuliertem Postfach (`TEST_MODUS`, keine echte Verbindung).

| Test | Ergebnis |
|---|---|
| `werkzeuge/auftragstest.py` (Logik: Übersicht, Filter, PIN, Änderungswünsche, Stornierung, Mails, Mandanten) | 68 von 68 bestanden |
| `werkzeuge/auftragstest_web.py` (Seiten, Rechte R5, Standortbereich ohne Preise/E-Mail, Tagesaufgabe mit PIN, fremdes Unternehmen) | 76 von 76 bestanden (inkl. Browser-Bildschirmfotos) |
| Regression: `shoptest.py` | 122 von 122 |
| Regression: `shoptest_web.py` | 71 von 71 |
| Regression: `bestelltest.py --ohne-volumen` | 108 von 108 |
| Regression: `sicherheitstest.py` / `sicherungstest.py` | 31 von 31 / 24 von 24 |
| Syntax: py_compile, node --check, bash -n | bestanden |

**Nicht ausgeführt:** echte IMAP/SMTP-Verbindung zu STRATO (Ablage in „Gesendet“ unbekannt, Schalter `smtp_legt_ab` in der Konfiguration); WordPress-Plugin; `lasttest`, `oberflaechentest`, `stammdatentest` (Altstand-Vergleich) in diesem Durchlauf nicht wiederholt.



## T-2026-12-12-AP08 – Produktionsplanung und Kalender (inkl. Nachbesserungen AP07)

| Test | Ergebnis |
|---|---|
| `werkzeuge/produktionstest.py` (Logik: vier Produktarten, gemischte Aufträge, Vorlauf 3/7, Produktionstage, Feiertage, Ausnahmen, Wiederholbarkeit und Gleichzeitigkeit, Änderungen, Storno/Wiederherstellung, abgeschlossene und manuell verschobene Aufgaben, Konflikte, Regelvorschau, fehlgeschlagene Aktualisierung, Übernahme, Kalenderereignisse, Standort-/Mandantentrennung) | 64 von 64 bestanden |
| `werkzeuge/produktionstest_web.py` (echte Anfragen: Seiten, Filter, Kalenderansichten, Regeln mit Vorschau, Übernahme, Standort mit PIN, Rechte, Mandanten, Fehlerliste, Browser/Handy) | 106 von 106 bestanden (mit Bildschirmfotos) |
| `werkzeuge/nachbesserungstest.py` (AP07-Nachbesserungen) | 42 von 42 |
| Regression: `auftragstest.py` / `auftragstest_web.py` | 68 von 68 / 69 von 69 |
| Regression: `shoptest.py` / `shoptest_web.py` | 122 von 122 / 71 von 71 |
| Regression: `bestelltest.py --ohne-volumen` | 108 von 108 |
| Regression: `sicherheitstest.py` | 31 von 31 |
| `lasttest.py` | 11 von 11 Proben bestanden |
| `oberflaechentest.py` (mit Bildschirmfotos) | 16 von 16 bestanden |
| Syntax: py_compile, node --check, bash -n | bestanden |

**Auffällig:** `sicherungstest.py` bricht in der Prüfwiederherstellung teilweise ab („Paketdatei nicht mehr vorhanden“): ein Lauf 24 von 24, andere Läufe Abbruch – auch auf dem unveränderten Stand von AP07. `sicherung.py` wurde nicht geändert; Ursache nicht geklärt, vor Veröffentlichung zu untersuchen.

**Nicht ausgeführt:** echte IMAP/SMTP-Verbindung zu STRATO; Gesendet-Ordner-Verhalten; WordPress-Reservierungsplugin; `stammdatentest.py` (Altstand-Vergleich); praktische Prüfung auf dem Server; Prüfung auf echten Geräten.

---

## T-2026-12-12-02 · AP08-Nachbesserung 1: Datensicherung

| Test | Ergebnis |
|---|---|
| `werkzeuge/sicherungstest.py` (jetzt 41 Prüfungen, neu u. a.: sechs Sicherungen direkt hintereinander und sechs gleichzeitig mit eigenen Kennungen/Dateien, Historie ohne doppelte Kennung, Aufräumen nach Frist, Paket in Benutzung wird nicht gelöscht, Aufräumen parallel zur Prüfwiederherstellung, Reste abgebrochener Läufe, Nachholen der externen Kopie, Vollständigkeit der Tabellen und Ordner aus AP03–AP08 im Paket, Dateizahlvergleich) | **10 Läufe nacheinander, jeweils 41 von 41** |
| Vorher (alter Stand) | Zufallsfehler „Paketdatei nicht mehr vorhanden“ – nachgestellt, Ursache belegt (gleiche Kennung in einer Sekunde) |

Nicht geprüft: Wiederherstellung auf dem echten Server (O-5), Sicherung auf ein reales Außenlaufwerk.

---

## T-2026-12-12-03 · AP08-Nachbesserung 2–4 und Regression

| Test | Ergebnis |
|---|---|
| `produktionstest.py` (neu P11/P12: Vorschau, Übernahme des alten Plans, keine Doppelungen auch bei gleichzeitigem Aufruf, Zustände/Bereiche/Standorte, manuelle Aufgaben, Automatik, gemischte Aufträge, Rückgaben mit PIN, Produktionsansicht ohne Namen/Kontakt/Preise) | 90 von 90 |
| `produktionstest_web.py` (neu: Links der Produktionsrolle, Produktionsansicht, manuelle Aufgabe über die Seiten, Übernahme über die bisherige Schnittstelle, Automatik, Rückgaben) | 110 von 110 |
| `stammdatentest.py --alt` (Altstand `1425b3d` aus GitHub, `ap03-design`) – zuvor nicht ausgeführt | 85 von 85 (Lastprobe mit 5000 Artikeln nur mit `--gross`, nicht ausgeführt) |
| `auftragstest.py` / `auftragstest_web.py` | 68 von 68 / 69 von 69 |
| `shoptest.py` / `shoptest_web.py` | 122 von 122 / 71 von 71 |
| `bestelltest.py --ohne-volumen` | 108 von 108 |
| `sicherheitstest.py` | 31 von 31 |
| `nachbesserungstest.py` | 42 von 42 |
| `lasttest.py` | 11 von 11 |
| `oberflaechentest.py` | 16 von 16 |
| `sicherungstest.py` | 41 von 41, 10 Läufe nacheinander |
| Syntax: py_compile, node --check, bash -n | bestanden |

Nicht ausgeführt: echte IMAP/SMTP-Verbindung zu STRATO; Gesendet-Ordner-Verhalten; WordPress-Reservierungsplugin; praktische Prüfung auf dem Server; Prüfung auf echten Geräten; Ausblenden übernommener Aufträge im alten Cockpit nur im Code geprüft (Cockpit lädt in `produktionstest_web.py`), nicht mit Bildschirmfoto; Lastprobe `stammdatentest.py --gross`.


## T-2026-12-12-AP09 – Rezepturen, Kalkulation, Rechnungserkennung, Inventur

Alle Tests mit künstlichen Daten und künstlichen Rechnungen, Testmodus (kein Mailversand), eigene Instanz und Ports.

| Test | Ergebnis |
|---|---|
| `ap09test.py` (Kalkulation, Neuberechnung auch über Unterrezepte, fehlende Preise, Faktor, Preisübernahme, Shop-Verknüpfung, Zyklus, Mandanten; Rechnungen: Text-PDF, Rabatte, Pfand/Fracht, ältere Rechnung, doppelter Upload, Zuordnung, XML/ZUGFeRD, Scan ohne Texterkennung, Mailimport simuliert, gemeinsame Ablage) | 85 von 85 |
| `ap09test_web.py` (Rechte aller Rollen je Seite und Direktaufruf, Upload, Einzel- und Sammelübernahme, Preisauswirkungen, Rezeptseite, Inventur: Zählen mit Gebinde + lose Menge, Unterbrechung, gleichzeitige Eingaben, Prüfung, Abschluss, Festschreiben, Schreibschutz in der Datenbank, Export, alte Inventur unverändert, fremdes Unternehmen) | 116 von 116 |
| `sicherungstest.py` (erweitert um AP09-Tabellen, Ordner `ablage/buchhaltung` und den Inventur-Auslöser) | 42 von 42 |
| `stammdatentest.py --alt` (Hash-Vergleich berücksichtigt jetzt die rein additiven AP09-Spalten) | 85 von 85 |
| `auftragstest.py` / `auftragstest_web.py` | 68 von 68 / 69 von 69 |
| `shoptest.py` / `shoptest_web.py` | 122 von 122 / 71 von 71 |
| `bestelltest.py --ohne-volumen` | 108 von 108 |
| `sicherheitstest.py` | 31 von 31 |
| `nachbesserungstest.py` | 42 von 42 |
| `produktionstest.py` / `produktionstest_web.py` | 90 von 90 / 110 von 110 |
| `lasttest.py` | 11 von 11 |
| `oberflaechentest.py` | 16 von 16 |
| Syntax: py_compile, node --check, bash -n | bestanden |

Beim Webtest gefunden und behoben: Abstürze der Seite „Preisauswirkungen“ (falscher Spaltenname).

**Nicht ausgeführt:** echte IMAP/SMTP-Verbindung zu STRATO; Gesendet-Ordner; Texterkennung für echte Scans (Scan-Pfad nur ohne Texterkennung geprüft); WordPress-Plugin; praktische Prüfung mit echten Rechnungen, Preisen und Inventurdaten auf dem Server; Prüfung auf echten Geräten (Tablet nur als Bildschirmfoto im Browser); Lastprobe `stammdatentest.py --gross`; Rechtebindung der alten Seiten `/admin/buchhaltung*` (AP10).

## T-2026-12-12-AP09-NB – AP09-Nachbesserungen (bedingte Abnahme AP09)

Künstliche Daten, Testmodus, eigene Instanz und Ports.

| Test | Ergebnis |
|---|---|
| `ap09nachbesserungstest.py` (Inventurbewertung: gültiger Preis, deaktivierte Quelle, fehlender Preis, geänderte Gebindegröße und Einheit, manueller Preis, Kalkulationspreis je Einheit, Prüfkennung; Schutz festgeschriebener Inventuren inkl. Umhängen und Kopf; historische Inventur unverändert; gleichzeitiges Zählen beim Abschluss mit 3 Schreibern; Inventur mit 5000 Artikeln (Prüfung und Abschluss je 0,1 s); veraltete Preisvorschläge nach Änderung von Einkaufspreis, Rezeptur, Faktor, Verkaufspreis; falsches Rezept; Rechnungen: neue Quelle mit tatsächlicher ID, gleiche Rechnungsnummer bei zwei Lieferanten, wiederholter Import, 4 gleichzeitige Freigaben, ältere Rechnung, abweichendes Gebinde, technischer Fehler in Sammelfreigabe, Original unverändert) | 42 von 42 |
| `ap09test_web.py` (angepasst: Prüfkennung bei Preisvorschlag und Inventurabschluss) | 119 von 119 |
| `stammdatentest.py --alt … --gross` (**Lastprobe mit 5000 zusätzlichen Artikeln / 10000 Bezugszeilen**, Liste, Suche, Filter, Detail je unter 0,2 s) | 86 von 86 |
| Regression: `ap09test` 85, `stammdatentest --alt` 85, `bestelltest` 108, `auftragstest` 68, `auftragstest_web` 69, `shoptest` 122, `shoptest_web` 71, `sicherheitstest` 31, `nachbesserungstest` 42, `produktionstest` 90, `produktionstest_web` 110, `sicherungstest` 42, `lasttest` 11, `oberflaechentest` 16 | alle bestanden |
| Syntax: py_compile, node --check, bash -n | bestanden |

Gefunden und behoben: (1) Das Testhilfsmittel `sql_schreiben` ließ nach einem Auslöser-Abbruch eine Schreibsperre offen – das war die Ursache von „database is locked“ (siehe CHANGELOG), nicht das Programm; (2) in `stammdatentest` mussten die zwei neuen additiven Spalten vom Hash-Vergleich ausgenommen werden.

**Nicht ausgeführt:** wie bei AP09 (echte STRATO-Verbindung, Texterkennung echter Scans, WordPress-Plugin, echte Geräte, praktische Prüfung mit echten Daten auf dem Server).


## T-2026-12-12-AP10 – Buchhaltungsassistent und Steuerberaterexport

Ausschließlich künstliche Daten und simulierte Postfächer, Testmodus, eigene Instanz und Ports. Kein Abruf echter Postfächer, keine echten E-Mails.

| Test | Ergebnis |
|---|---|
| `ap10test.py` (CSV- und CAMT-Import, doppelte und überlappende Importe, mehrere Konten, gleiche Zahlungen verschiedenen Inhalts, PDF-Hinweis, unsicheres XML/ZIP, eindeutig/wahrscheinlich/mehrere/keiner/ohne Beleg, gleiche Beträge verschiedener Rechnungen, Teil-, Sammel-, Skonto-, Gutschrift-Fälle, Überzuordnung, Lösen/Verwerfen/Rücknahme ohne erneute Automatik, Lernen nur aus Bestätigtem, gemeinsame Ablage mit AP09 ohne zweite Datei, Originale unverändert, Monatsstatus, ZIP-Aufbau, unvollständiger Monat, Export-Versionen, gleichzeitige Importe) | 102 von 102 |
| `ap10test_web.py` (Rechte aller Rollen auf allen Seiten, Downloads und direkten POSTs; Benutzer eines anderen Unternehmens gesperrt; Import über die Oberfläche; Zuordnen, Bestätigen, Lösen, ohne Beleg; Export und Download; „alles leeren“ abgeschaltet; gleichzeitige Nutzung; 7 Bildschirmfotos und Beispielpaket) | 90 von 90 |
| `sicherungstest.py` (neu: Buchhaltungstabellen, Dokumentverknüpfung und Exportstände im verschlüsselten Paket, `zugang.key` nicht im Paket) | 46 von 46 |
| Regression: `ap09test` 85, `ap09nachbesserungstest` 42, `ap09test_web` 119, `stammdatentest --alt` 85, `bestelltest` 118, `auftragstest` 68, `auftragstest_web` 69, `shoptest` 122, `shoptest_web` 71, `sicherheitstest` 31, `nachbesserungstest` 42, `produktionstest` 90, `produktionstest_web` 110, `lasttest` 11, `oberflaechentest` 16 | alle bestanden |
| Syntax: py_compile (alle Module und Werkzeuge), `bash -n update.sh testumgebung.sh`, `node --check` aller Skripte | bestanden |

Beim Testen gefunden und behoben: Überzuordnung eines bereits ausgeglichenen Belegs; ungewollte Wiederzuordnung nach manuellem Lösen (jetzt gesperrt); parallele Importe derselben Datei; nicht aufgeräumte Darstellung der Übersicht; nach dem Zuordnen werden andere offene Zahlungen mit dem neuen Restbetrag neu bewertet.

**Nicht ausgeführt:** echte IMAP/SMTP-Verbindung zu STRATO und Gesendet-Ordner; Lieferantenportal (Backring) mit echten Zugängen; Abruf echter Postfächer; PDF-Kontoauszüge (bewusst nicht unterstützt); echte Kontoauszüge verschiedener Banken (nur künstliche CSV/CAMT); WordPress-Plugin; Prüfung auf echten Geräten; praktische Prüfung mit Echtdaten auf dem Server; Lastprobe `stammdatentest --gross` (unverändert seit AP09).

**Bekannte Grenze:** Mandantentrennung der Buchhaltung ist eine zentrale Sperre (eine Buchhaltung = ein Unternehmen), kein Zeilenfilter je Abfrage.


## T-2026-12-12-AP10-NB – AP10-Nachbesserungen

Künstliche Daten. `ap10test.py`: **114 von 114** (neu: Gruppe N – Übersicht der Vorgänge ohne Beleg mit Benutzer und Zeitpunkt, Regel-Entscheidung protokolliert, Gutschrift/Skonto-Verrechnung in CSV und PDF, Teilzahlung über zwei Monate, PDFs lesbar, jeder Beleg im Paket byte-gleich mit dem gespeicherten Original und seiner Prüfsumme, alle Belege gültige TESTDOKUMENT-PDFs, alle Prüfsummen der Paketdatei stimmen). `ap10test_web.py`: **90 von 90** (mit echten Test-PDFs). Stichprobe Regression: `ap09test_web` 119, `sicherungstest` 46. Gefunden und behoben: erneutes Zuordnen einer bereits zugeordneten Zahlung zu denselben Belegen rechnete mit falschem Rest. Die vollständige Regression folgt am Ende von AP11 (siehe T-2026-12-12-AP11).

## T-2026-12-14-AP12 – Globale Suche, Meldungen, Push

Alle Tests mit künstlichen Daten; Push nur simuliert (`push_simuliert.jsonl`), keine echten Mails.

| Werkzeug | Ergebnis |
|---|---|
| `werkzeuge/ap12test_web.py` | **106 von 106** (inkl. 40.033 Indexeinträge) |
| Regression: ap11test 161/161 · ap11test_web 58/58 · ap10test 114/114 · ap10test_web 90/90 · ap09test 85/85 · ap09nachbesserungstest 42/42 · ap09test_web 119/119 · produktionstest 90/90 · produktionstest_web 111/111 · auftragstest 68/68 · auftragstest_web 70/70 · shoptest 122/122 · shoptest_web 71/71 · sicherheitstest 31/31 · sicherungstest 58/58 · nachbesserungstest 42/42 · bestelltest 108/108 · stammdatentest `--alt <AP03-Stand>` 85/85 · lasttest 11/11 · oberflaechentest 16/16 | alle bestanden |

**Abgedeckt:** Suche in allen 15 Bereichen; Teilbegriffe, Umlautvarianten, Nummern, Tippfehler; Telefon/E-Mail nur mit Recht; Rechtematrix je Rolle; keine vertraulichen Angaben in Treffern; Mandanten (inkl. manipulierter Parameter), SQL-/Sonderzeichen, Länge, ohne Anmeldung; Löschen/Deaktivieren/Umbenennen; Meldungen aus allen Quellen, keine Doppelten, Lesestand je Person, Lesen erledigt nichts, Erledigung in der Quelle, Wiederauftauchen; Einstellungen je Person; Geräte (Anmelden, fremde Geräte, Testnachricht, Widerruf, ungültig); Push nur neutral, nur mit Recht, Sammelmeldung; Wiederholungen begrenzt (5), 410 → ungültig, Absturz blockiert nichts; Rechteentzug und Kontosperre; Klick → Anmeldung → Rechteprüfung; manipuliertes Weiterleitungsziel; Neustart; Datensicherung enthält die neuen Tabellen und die Prüfwiederherstellung besteht; Index baut sich nach fehlendem Index selbst neu auf; Datenmenge.

**Gefunden und behoben während der Tests:** Absturz der Urlaubs-Treffer (unbekannte Abwesenheitsart); Suchabfragen bei 20.000 Datensätzen bis 10 s → über Teilwortindex < 1 s; Handyansicht der Tabellen; Namenskollision der Klasse `vw-haken`.

**Nicht ausgeführt:** echter Push an iPhone, iPad, MacBook; echte VAPID-Schlüssel; echter Server; echte STRATO-Mail; echte WordPress-Änderungen; Suche mit Produktivdatenmenge; Geräte-/Tablet-Prüfung.

## T-2026-12-14-AP13
Alle Ergebnisse mit künstlichen Daten, Push simuliert, Entwicklungsrechner. Vollständige Liste, fehlgeschlagene und nicht ausgeführte Prüfungen: `docs/AP13_ABSCHLUSS.md` §17. Neu: ap13test_web 58/58, Zugangsprüfung 0 Befunde, Messung vorher/nachher (§16). Alle früheren Suiten erneut grün (siehe §17).

## AP13 – letzte Nachbesserungen, vollständiger Lauf vom 14.12.2026 (Entwicklungsrechner, 2 Kerne, nur künstliche Daten, Push simuliert)

Jedes Programm einzeln und nacheinander gestartet; Ergebnis aus dem Ausgabeprotokoll.

| Programm | Ergebnis |
|---|---|
| ap13test_web | 58/58 |
| ap13_standortfilter_web (F-1) | 18/18 |
| ap13_system_web (Seite System, Wunschdatei) | 18/18 |
| ap13_ende_zu_ende (Ketten E1–E7) | 70/70 |
| ap13_rueckrollen (AP12 ↔ AP13, Datenbank bleibt) | 23/23 |
| ap13_zugangspruefung (alle Adressen) | 502 Aufrufe, 0 Befunde (ohne Anmeldung erreichbar: nur `/shop`, `/api/shop/katalog`, `/api/shop/marke` – der öffentliche Shop, bleibt abgeschaltet) |
| ap12test_web ohne Datenmenge / mit 40.000 Zeilen | 101/101 / 106/106 |
| ap11test / ap11test_web | 161/161 / 58/58 |
| ap10test / ap10test_web | 114/114 / 90/90 |
| ap09test / ap09nachbesserungstest / ap09test_web | 85/85 / 42/42 / 119/119 |
| produktionstest / produktionstest_web | 90/90 / 111/111 |
| auftragstest / auftragstest_web / nachbesserungstest | 68/68 / 70/70 / 42/42 |
| shoptest / shoptest_web | 122/122 / 71/71 |
| bestelltest ohne Datenmenge / mit 2.000 Bestellungen | 108/108 / 118/118 |
| sicherheitstest / sicherungstest / lasttest / oberflaechentest | 31/31 / 58/58 / 11/11 / 16/16 |
| stammdatentest (gegen alten Stand) | 85/85 |
| py_compile aller Module, `bash -n` (update.sh, testumgebung.sh, Update-Hilfsskript, extern_sicherung.sh), `node --check` aller Skripte | in Ordnung |

Hinweis zum Lauf: Die Kette E2E schlug im ersten Gesamtlauf fehl, weil durch einen Bedienfehler kurz zwei Testläufe gleichzeitig dieselben Ports nutzten; einzeln wiederholt 70/70.
Außerdem geprüft: Probelauf des Update-Hilfsskripts mit Platzhaltern (siehe `TESTUMGEBUNG.md` Abschnitt 8); Probe von `extern_sicherung.sh` mit lokalem Ziel.

**Nicht ausgeführt:** alles auf einem echten Server (Einrichtung der Testinstanz, echtes systemd, GitHub-Deploy-Schlüssel, `testumgebung.sh pruefen`, Wiederherstellung dort), `rsync` über SSH und `rclone`, echte Mails, echtes Push, echte Geräte (iPhone, iPad, MacBook, Tablets), echte Rechnungen/CAMT/Produktivdaten, Messung auf dem Zielserver, Bildschirmfotos der Handy-Ansicht nach der Einklapp-Änderung, WordPress-Reservierung.


## Abschlussauftrag 14.12.2026 – Einspielwerkzeuge und Schreibschutz (Entwicklungsrechner, künstliche Daten)

| Test | Ergebnis | Inhalt |
|---|---|---|
| `ap13_schreibrechte_web.py` | 7/7 | 20 schreibende Befehle gegen fremden Standort (Status, Notiz, Löschen, Stornieren, Verschieben, Zeiten, Personen …) ändern nichts; Anlegen für fremden Standort wird abgewiesen; Positivkontrolle eigener Standort; Konto ohne Zuordnung; Geschäftsführung unbeschränkt. **Gegenprobe:** ohne den Schutz fielen S1, S1b, S3 durch (Lücke war real). |
| `ap13_rueckrollen.py` | 29/29 | zusätzlich: ohne Schutz sieht eine Standortleitung im alten Stand fremde Aufträge (R4b); mit Schutz kommt sie nicht hinein (R5b); nach Freigabe wieder nur eigener Standort (R18b) |
| `update_test.py` | 16/16 | Zählstand, verschlüsselte Sicherung + Wiederherstellungsprobe, Schlüsselpaket (schwaches Kennwort abgelehnt, Gegenprüfung), Migrationsprobe (AP12-Daten, neuer Stand), temporäre Kopie gelöscht, Funktionsprüfung schlägt bei Datenverlust/Ausfall an, beschädigtes Paket bricht ab |
| `update_skript_test.py c40bd1c` | 20/20 | `update.sh` mit nachgebautem Dienst: ungültige Commits, Prüfen ändert nichts, falsche Bestätigung, Einspielen, Zurück (Daten bleiben), erneutes Einspielen, Stand der im Betrieb scheitert → automatischer Rückweg, nichts gelöscht |
| Regression (alle bisherigen Web-Suiten, E2E, lasttest) | grün | ap13test_web 58, standortfilter 18, ap12test_web 101, ap11test_web 58, ap10test_web 90, ap09test_web 119, produktionstest_web 111, auftragstest_web 70, shoptest_web 71, E2E 70, lasttest 11 |

**Nicht ausgeführt:** alles auf dem echten Server; echtes `systemd`/`runuser`; die Netzabschottung der Migrationsprobe (`unshare -n` + `ip`; auf dem Entwicklungsrechner fehlt `ip`, dort lief die Ersatzvariante mit TEST_MODUS); GitHub-Zugang des Servers; Python-Version und Paketinstallation auf dem Server.


## 14.12.2026 – Fehlerkorrektur Kontrollkästchen und Push-Registrierung

| Prüfung | Ergebnis | Inhalt |
|---|---|---|
| `push_haken_web.py` | 34/34 | Schlüsselvergleich am Server (passend/alt/ohne Angabe), veraltete Geräte gekennzeichnet, Neuanmeldung ersetzt, Fehlercodes ohne Zugangsdaten, Kästchen sichtbar (Desktop, iPhone-13- und iPad-Nachbildung in Chromium), Speichern und Neuladen der Einstellungen, 64 Kästchen auf 17 Verwaltungsseiten, Push-Knopf mit nachgebautem Browser-Push (altem Schlüssel → abmelden + neu anmelden; Fehlermeldungen) |
| Gegenprobe ohne CSS-Korrektur | 29/34 | der Test erkennt den Fehler (appearance none) |
| `ap12test_web --ohne-volumen` / `ap13test_web` / `oberflaechentest` | 101/101 · 58/58 · 16/16 | Regression |
| `py_compile`, `bash -n`, `node --check` | OK | |

**Nicht ausgeführt:** echtes Safari/WebKit (in der Entwicklungsumgebung nicht vorhanden; iPhone/iPad nur als Chromium-Nachbildung), echte Geräte, echter Push-Dienst (alles simuliert), Server. Beobachtung außerhalb des Auftrags: auf dem iPhone werden die Knöpfe der Geräteliste (Testnachricht, Push widerrufen) am Rand abgeschnitten – nicht geändert.

## 16.12.2026 – Update-Skript mit geschütztem `.git`

- `werkzeuge/update_skript_test.py c40bd1c`: 35/35 (neu B4d2: `.git` 710 bleibt erhalten; Testordner bildet den Server nach).
- Nicht geprüft: Lauf auf dem echten Server (der Betreiber führt `pruefen` selbst aus).

## 16.12.2026 – PIN-Anzeige

- `werkzeuge/bestelltest.py --ohne-volumen`: 112/112 (neu B1i–B1l: Anzeige, Protokoll ohne PIN, verschlüsselte Ablage, alte PIN ohne Anzeige).
- `werkzeuge/ap11test_web.py` 58/58, `werkzeuge/sicherungstest.py` 58/58 (Gegenprobe: Sicherung und Personal nicht beeinflusst).
- Nicht ausgeführt: Prüfung auf dem echten Server, Oberfläche auf iPhone/iPad.

## 16.12.2026 – Auftragsakte (Kundenaufträge zusammengeführt)

- `werkzeuge/auftragstest_web.py`: **83/83** (neu V9a–V9q: Akte, Umleitungen, Direktänderung, Größe/Menge/Dekowunsch, Preise bleiben, Posten hinzufügen/entfernen, Ablehnung ungültiger Eingaben, Druckseite, Rechte, Standortkonto, fremdes Unternehmen, Mailverlauf). Bestehende Prüfungen auf die neue Stelle der offenen Vorgänge umgestellt.
- `werkzeuge/auftragstest.py` 68/68; `werkzeuge/ap13_zugangspruefung.py` 508 Aufrufe, 0 Befunde; `werkzeuge/ap13_standortfilter_web.py` 18/18; `py_compile` aller Dateien in Ordnung; `werkzeuge/mandanten_bericht.py` neu erzeugt.
- `werkzeuge/uxtest_web.py`: U1–U15 in Ordnung (U6 nach Umstellen der Übersichtskarten auf die Kundenaufträge); danach bricht der Browsertest **auch ohne diese Änderungen** mit einer Zeitüberschreitung beim Laden (Testrechner, nicht geprüft warum) ab. Daher Rest des Browsertests (iPhone-Leisten) nicht ausgeführt.
- **Nicht ausgeführt:** Echter Mailabruf und -versand (Testmodus, simuliertes Postfach), Ausdruck auf echtem Drucker, Ansicht auf iPhone/iPad, echter Server.

## 16.12.2026 – Bestell-PIN in der Personalakte

- `werkzeuge/bestelltest.py --ohne-volumen`: **118/118** (neu B1m–B1r: Bereich in der Akte, Anzeige mit Protokoll ohne PIN, alte PIN, Setzen mit Doppelschutz, Standortkonto ohne Zugriff, Löschen).
- `werkzeuge/ap11test_web.py` 58/58; `werkzeuge/ap13_zugangspruefung.py` 506 Aufrufe, 0 Befunde; `py_compile` aller Dateien und Werkzeuge in Ordnung.
- Nicht ausgeführt: Prüfung auf dem echten Server, Oberfläche auf iPhone/iPad, Rechte mit eigens angelegtem Konto ohne „Mitarbeiter und Arbeitszeiten“ (nur Standortkonto geprüft).

## 16.12.2026 – opa-update ohne Angaben

- `werkzeuge/update_skript_test.py c40bd1c`: **42/42** (Phase B mit echtem Systembenutzer `opa-peters-app`, root-eigenem Programmordner, `.git` 710, `origin` auf sich selbst wie auf dem echten Server; neu: Aufruf ohne Angaben, fehlende Freigabe, Freigabe-Markierung, nur eine Bestätigung, Quelle statt Programmordner als `origin`, zweites Update ohne Kennwortabfrage, „bereits aktuell“, tmux-Sitzung (Attrappe), Pfeiltasten-Bereinigung, Rückweg).
- `werkzeuge/update_test.py` 16/16.
- Nicht geprüft: echtes systemd/journalctl, echtes tmux mit Terminal (nur Attrappe), GitHub-Zugang des Servers, Python-Version des Servers, echte Netzabschottung (`ip` fehlt hier).

## 29.12.2026 – Artikelpreise brutto

- `php werkzeuge/wordpress_bestelluebertragung_test.php`: 71/71 (neu 67–71: brutto, Summe passt zur Bestellsumme, Unterschrift, kein doppelter Aufschlag, ohne Mehrwertsteuer unverändert).
- Nicht geprüft: Bestellübertragung 1.1.3 auf der Testkopie (dort läuft 1.1.2).

## 29.12.2026 – Abholerinnerung und Probelauf für den Livegang der Bestellübertragung

- `werkzeuge/erinnerungen_test.py` (neu): 21/21. `shopregeln_web.py` 17/17, `shopregeln_test.py` 73/73, `abholtage_test.py` 20/20, `shoptest.py` 122/122, `mailversand_test.py` 8/8.
- Nicht geprüft: echter Mailversand, Ansicht in echten Mailprogrammen, echter Server.
- `werkzeuge/update_skript_test.py f356911` im Stand `4871dd7`: alle Prüfungen bestanden bis auf B2a. Diese setzt voraus, dass es keine Markierung `freigabe` gibt; das Repository hat eine (`4f27d79` vom 16.12., älter als der Produktivstand). **Vor dem Livegang die Markierung versetzen, vorher kein `opa-update` ohne Angaben.**

## Rechnungserkennung sperrt die Datenbank nicht mehr (29.12.2026)
Beim Wiedereinschalten des Mailabrufs scheiterte ein Bestellabgleich an einer Datenbanksperre, der Abruf wurde wieder ausgeschaltet.
Ursache: Jede Datei wurde zwar einzeln, aber innerhalb der Schreibsperre gelesen. Eine PDF, die länger als 15 Sekunden brauchte, hielt alle anderen auf.
Jetzt wird zuerst gelesen, in einem eigenen Prozess mit niedrigem Vorrang und höchstens 240 Sekunden je Datei, und danach kurz gespeichert.
`werkzeuge/rechnungslesen_sperre_test.py`: 7/7; mit dem alten Stand scheitern S2 und S3 („database is locked“). `ap09test` 85/85, `ap09nachbesserungstest` 42/42. `mailabruf_test` 30/42 vorher wie nachher (Kundenmail-Abruf seit 21b3a8a abgeschaltet).

## Feiertage, Uhrzeit, Rechnungsrückstand (29.12.2026)
- Gesetzliche Feiertage in Schleswig-Holstein sind ohne Eintrag produktionsfrei (`termine.feiertage`), für Shop und Produktionsplanung. Ein eingetragener Zusatztag hebt das auf.
- Der Server läuft in Weltzeit; `app.py` stellt den Prozess beim Start auf Europe/Berlin. Vorher gespeicherte Eingangszeiten bleiben eine bzw. zwei Stunden zu früh.
- Rechnungserkennung: neueste Anhänge zuerst, Rückstand auch ohne neue Mail (höchstens 25 je Abruf), eine immer scheiternde Datei wird nach drei Versuchen bis zum nächsten Start übersprungen.
- `produktionstest` 93/93, `produktionstest_web` 112/112, `shopregeln_test` 73/73, `shopregeln_web` 17/17, `regelvergleich_test` 5/5, `abholtage_test` 20/20, `rechnungslesen_sperre_test` 9/9, `ap09test` 85/85, `bestellabgleich_test` 44/44, `shoptest_web` 71/71, `sicherheitstest` 31/31, `kundenmail_aus_test` 15/15, `mailversand_test` 8/8. Unverändert offen wie vorher: `auftragstest` M1f/M1g, `mailabruf_test` 30/42, `sicherungstest` (veralteter Aufruf `download_bytes`).
