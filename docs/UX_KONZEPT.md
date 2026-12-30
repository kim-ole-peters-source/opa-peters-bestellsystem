# UX-Konzept und Abnahme – Bedienungsoptimierung (16.12.2026)

**Zweig:** `design-manufaktur-premium` · Basis: Commit `076b84b` · Keine Datenbankänderung, nichts auf dem Produktivserver eingespielt.
Maßgeblich bleibt `docs/MASTERAUFTRAG.md`; Designregeln stehen in `docs/DESIGNSYSTEM.md`, Suche in `docs/SUCHE.md`.

## 0. Aufbau „Heute zuerst“ (seit 29.12.2026, gilt vor den älteren Abschnitten)

* **Vier feste Knöpfe:** Heute, Aufträge, Produktion, Nachrichten; dazu *Mehr* mit allen übrigen Funktionen als direkte Zeilen. Fehlt einem Konto ein Bereich, rückt der nächste erlaubte nach. Neue Seiten weiterhin nur in `navigation.BEREICHE` eintragen.
* **Startseite** (`startseite.py`, seit 30.12.2026): Kalenderleiste mit zehn Tagen (`?tag=`), Abholungen des gewählten Tages, „Zu erledigen“ (nur Zeilen mit Anzahl über null), Herstellung des Tages; alles andere eingeklappt. Kritische Systemhinweise stehen offen.
* **Auftrag:** genau ein großer Knopf für den nächsten Schritt; Bearbeiten, Stornieren, Verlauf und Löschen eingeklappt; Dringendes (Änderungswunsch, Rechnung) nie eingeklappt.
* **Produktion:** Wochenplan (Tage als Spalten, am Handy untereinander), ein Knopf „Fertig“ je Karte; alles Seltene auf `/admin/produktion/mehr` (Liste `MEHR` in `verwaltung_produktion.py`). Unterseiten haben keine Reiter, nur „‹ Zum Wochenplan“.
* **Standortgeräte:** Aufbau unverändert, nur neue Farben.

| Bereich | Enthält |
|---|---|
| Heute · Aufträge · Produktion · Nachrichten | Startseite · Kundenaufträge · Herstellung/Dekoration · Nachrichten und Benachrichtigungen |
| Kalender | Kalender, Rückgaben |
| Standorte und Einkauf | Interne Bestellungen, Einkauf, Onlineshop, Tagesaufgaben |
| Artikel und Rezepte | Sortiment, Lieferantenpreise (offene Preisfragen zuerst), Rezepte (samt Kosten, Einkaufspreisen und Preisänderungen), Inventur |
| Personal · Einstellungen | wie in der Tabelle unten |

## 1. Die sieben Hauptbereiche (Stand bis 29.12.2026, durch Abschnitt 0 ersetzt)

Eine zentrale Liste (`BEREICHE`) bestimmt Seitenleiste, untere Leiste, „Mehr“-Liste, Bereichsübersichten und Reiterleiste. Neue Seiten werden nur dort eingetragen.

| Bereich | Hauptseite | Enthält |
|---|---|---|
| Übersicht | `/admin` | Übersicht, Tagesaufgaben |
| Bestellungen | `/admin/kundenbestellungen` | Kundenaufträge, offene Punkte, interne Bestellungen, Einkauf, Onlineshop |
| Produktion & Kalender | `/admin/produktion` | Produktion, Kalender, Rückgaben |
| Artikel & Rezepturen | `/admin/products` | Sortiment, Lieferanten, Lieferantenrechnungen, Kalkulation, Rezepte, Inventur |
| Personal | `/admin/personal` | Mitarbeiter, Zeiten und Freigaben, Urlaub, Arbeitszeitkonten, Lohnvorbereitung, Statistik |
| Kommunikation | `/admin/messages` | Nachrichten, Benachrichtigungen |
| Einstellungen | `/admin/locations` | Standorte, Einstellungen, Benutzer und Rechte, Sicherung, Geräte, Protokoll, System |

Alle bisherigen Adressen bleiben unverändert erreichbar (keine Umleitungen nötig); Rechteprüfung wie zuvor serverseitig, das Menü blendet nur ein, was das Konto öffnen darf (auch die Artikel-/Lieferantenseiten, siehe Befund B-1 unten).

## 2. Drei Geräteformen

| Gerät | Navigation |
|---|---|
| Computer / MacBook (ab 1100 px) | einklappbare Bordeaux-Seitenleiste mit den sieben Bereichen; der aktive Bereich klappt seine Unterpunkte auf |
| iPad (bis 960 px) | untere Leiste mit vier Bereichen + „Mehr“, Reiterleiste mit den Unterpunkten des Bereichs, Menüknopf öffnet die Seitenleiste von links; Berührungsflächen mindestens 44 px |
| iPhone | wie iPad; Tabellen werden zu Karten (nur wo es die Seite zulässt, siehe 5) |
| Standortgerät Handy/iPad | große Aktionsflächen (Einstempeln, Ausstempeln, Bestellung aufgeben, Kundenauftrag suchen, Nachrichten), untere Leiste Heute · Bestellen · Aufträge · Zeiten · Mehr |

## 3. Wichtige Neuerungen im Ablauf

- **Übersicht der Verwaltung:** oben „Jetzt zu erledigen“ (neue Kundenaufträge, offene Änderungswünsche, Rechnungsanforderungen, zu bestätigende Arbeitszeiten, offene interne Bestellungen, überfällige Produktionsaufträge), jede Kachel führt direkt zur Bearbeitung. Danach „Heute und demnächst“. Aufgabenlisten und Kennzahlen aus Produktion/Kalkulation/Personal stehen eingeklappt darunter (Hinweise auf Fehler und Konflikte bleiben sichtbar). Doppelte Karten entfernt. Mit gewähltem Standort wird ehrlich gekennzeichnet, welche Zahlen **alle Standorte** betreffen.
- **Standort-Startseite:** Aktionsflächen, Fortschrittsbalken der Tagesaufgaben, „Kundenbestellungen heute“ mit Uhrzeit, Kunde und Produkten; Antippen öffnet die Abholung mit Pflichtangabe (bezahlt / schon vorher bezahlt / Rechnung / beides) und PIN (seit 29.12.2026). Einstempeln/Ausstempeln führen mit der Absicht („Wunsch“) zur PIN-Seite und danach zur passenden Schaltfläche (Arbeitsende steht zuerst usw.). PIN, Standortanmeldung und Protokollierung unverändert; keine neuen Konten.
- **Kundenaufträge:** Filter Heute · Kommende (7 Tage) · Offen · Erledigt · Archiv; aus dem Auftrag zurück bleiben Filter und Suche erhalten.
- **Formulare (`static/bedienung.js`):** Doppelklick-Schutz (ein Absenden pro Eingabe), Warnung bei ungespeicherten Änderungen, Wiederherstellung der Eingaben nach Fehlermeldung (nie Passwörter/PINs), passende Tastatur (Ziffern/Dezimal) für Mengen, Preise, Stunden, PIN; Tabellen als Karten am Handy mit Beschriftung je Zelle.

## 4. Klickzahlen (Berührungen, vorher → nachher)

Abgeleitet aus dem Seitenaufbau und im Test nachgespielt (`uxtest_web.py`); **keine Stoppuhr-Messungen mit echten Mitarbeitern**.

| Ablauf | vorher | nachher |
|---|---|---|
| Einstempeln (Start → gebucht) | Reiter „Zeiten“, PIN, Weiter, Arbeitsbeginn = 4 | Fläche, PIN + Weiter, Arbeitsbeginn = 3 (Schaltfläche steht schon passend bereit) |
| Ausstempeln | Reiter, PIN, Weiter, Arbeitsende suchen/tippen = 4 | 3, „Arbeitsende“ steht an erster Stelle |
| Kundenauftrag finden | Reiter „Aufträge“, Suchfeld, Suchen, Treffer = 4 | Fläche, Suchen, Treffer = 3 |
| Heutige Abholungen ansehen | Reiter + Filter = 2 | 0 (auf der Startseite) |
| Arbeitszeiten zur Freigabe (Verwaltung) | Menü → Personal → Freigaben = 3 | Kachel „zu bestätigende Arbeitszeiten“ = 1 |
| Rückweg aus einem Auftrag mit Suche | Suche neu eingeben | 1 |

## 5. Umfang – was umgesetzt ist und was nicht

**Umgesetzt:** §4 Navigation, §5 Geräte (Navigation, Berührungsflächen), §6 Verwaltungs-Übersicht, §7 Standort-Startseite, §8 Filter und Rückweg der Kundenaufträge, §11 (Personal-Bereich, Freigaben sofort sichtbar; Vergütung erscheint in keiner Übersicht), §14 Formularschutz, §15 Tabellen als Karten (automatisch), Mess- und Testwerkzeuge.

**Noch nicht umgesetzt (ehrlich benannt):**
- §9 Rezept-Assistent in Schritten mit laufender Berechnung (Rezeptseite unverändert, nur durchsuchbare Auswahl aus der Suchoptimierung).
- §10 Inventur-Schnellerfassung (große Mengenfelder, automatisch zum nächsten Feld, nur Ungezähltes) – Inventurseite unverändert.
- §12 Kalender: Tages-/Agendaansicht als Handy-Standard; Wochenplanung unverändert.
- §13 Buchhaltung: Arbeitsablauf-Führung und eingeklappte Buchungsdetails am Handy. *(entfallen seit 29.12.2026)*
- §16 Seitenweise Audit: für die Hauptseiten unten, nicht für jede Unterseite einzeln.
- Echte Prüfung auf iPhone/iPad/Safari: **nicht möglich in dieser Umgebung** (kein WebKit). Chromium-Geräteabbildung ist kein Ersatz.

## 6. Abnahmetests

`werkzeuge/uxtest_web.py` (eigene Instanz, künstliche Daten): Seitenleiste, aktueller Bereich, Rollen (Buchhaltung, Verwaltung, Standortleitung, Service, Produktion: kein Menüziel führt zu „Kein Zugriff“), Übersicht, Standort-Abläufe (Einstempeln mit PIN bis Buchung, Ausstempeln, Auftragssuche, Zahlungsstatus), untere Leisten bei 375/390/430/820/1180 px, Tabellen als Karten, Doppelklick, Warnung beim Verlassen, Zifferntastatur. Ergebnis siehe `docs/TESTPROTOKOLL.md`.
`werkzeuge/design_pruefung.py`: 55 Seiten × 9 Breiten (375, 390, 430, 768, 820, 1024, 1180, 1440, 1920).

## 7. Befunde während der Arbeit (alle behoben)

- **B-1** Menü bot Lieferanten/Artikel auch Konten ohne Recht „Sortiment verwalten“ an (führte zu „Kein Zugriff“). Menü prüft jetzt dieses Recht.
- **B-2** Alte Handy-Regel machte die Beschriftung der Reiter unsichtbar und klebte die Reiterleiste an den Bildschirmrand (iPad/Handy). Behoben.
- **B-3** Alte Emoji-Symbole erschienen in der neuen unteren Leiste. Behoben.
- **B-4** Das Messwerkzeug prüfte Standortseiten mit falschem Cookie. Behoben.

## 8. Seitenaudit (Hauptseiten)

| Seite | Hauptzweck / häufigste Handlung | Vorher | Problem | Neu |
|---|---|---|---|---|
| Übersicht | Dringendes erkennen | 14 gleichrangige Karten | Wichtiges nicht oben, Dopplungen | sechs Dringlich-Kacheln, danach Heute, Rest eingeklappt |
| Standort-Start | einstempeln, Abholung sehen | Reiter + kleine Kacheln | viele Berührungen | Flächen + Abholungsliste + untere Leiste |
| Zeitbuchung | PIN, Buchung | PIN, dann alle Knöpfe gleich | falsche Wahl möglich | passende Aktion hervorgehoben, Hinweis bei Unstimmigkeit |
| Kundenaufträge | Auftrag finden | Filter ohne Rückweg | Suche ging verloren | Filter Heute/Kommende/Offen/Erledigt/Archiv, Rückweg behält Suche |
| Mehr | Bereich wählen | lange Liste | unübersichtlich | acht Bereiche mit Beschreibung |
| alle Formulare | speichern | Doppelklick möglich, Eingaben weg bei Fehler | Datenverlust, Doppelbuchung | Schutz in `bedienung.js` |
| Login, Sicherheit, Einstellungen, Fehlerseiten | – | – | gemessen (Überlauf, Berührungsflächen, Kontrast), inhaltlich nicht umgebaut | unverändert |

## Sammelbearbeitung (29.12.2026)

Überall gleich: Kästchen je Eintrag, darüber „Alle auswählen (Anzahl)“, unten eine Leiste mit den häufigsten Aktionen, der Rest unter „Weitere Aktionen …“. Löschen und Stornieren fragen nach. Nach der Aktion bleibt man auf derselben Liste mit denselben Filtern; die Meldung nennt, wie viele Einträge geändert wurden und welche warum nicht. Was eine Suche ausblendet, wird abgewählt. Konten ohne das nötige Recht sehen keine Kästchen.

| Liste | Aktionen |
|---|---|
| Aufträge (`auftraege`) | Als erledigt abhaken, Wieder als offen führen, Abholort ändern, Produktionsauftrag (PDF) erstellen, Rechnung als erstellt vermerken, Stornieren, Stornierung zurücknehmen, Endgültig löschen |
| Aufgaben (`produktion`) | Fertig, In Arbeit, Wieder öffnen, Auf einen anderen Tag verschieben, Verschiebung zurücknehmen (berechneter Tag), Stornieren |
| Rückgaben (`rueckgaben`) | Ist zurück, Erfassung zurücknehmen |
| Tage (`ausnahmen`) | Löschen |
| Aufträge (`uebernahme`) | Übernehmen |
| Einträge (`altplan`) | Übernehmen |
| Posten (`produktarten`) | Produktart zuordnen |
| Artikel (`einkauf`) | Als bestellt abhaken |
| Artikel (`artikel`) | Warengruppe setzen, Aktivieren, Deaktivieren, Löschen |
| Warengruppen (`warengruppen`) | Löschen |
| Lieferanten (`lieferanten`) | Aktivieren, Deaktivieren |
| Gebindegrößen (`gebinde`) | Vorgeschlagene Größe bestätigen |
| Hinweise (`hinweise`) | Ignorieren |
| Sorten (`rezepte`) | Löschen |
| Preisänderungen (`auswirkungen`) | Zur Kenntnis genommen, Empfohlene Preise übernehmen |
| Inventuren (`inventuren`) | Löschen |
| Produkte (`shop_produkte`) | Im Shop zeigen, Verstecken, Löschen |
| Sperrtage (`shop_sperrtage`) | Löschen |
| Rabatte (`shop_rabatte`) | Löschen |
| Abholzeiten (`shop_abholzeiten`) | Löschen |
| Geräte (`shop_geraete`) | Aktivieren, Stilllegen |
| Sperren (`shop_blockaden`) | Aufheben |
| Regeln (`shop_tagesregeln`) | Löschen |
| Rabattstufen (`shop_rabattstufen`) | Löschen |
| Aktionen (`shop_aktionen`) | Freigeben, Zurück zum Entwurf, Beenden |
| Aufgaben (`tagesaufgaben`) | Überall aktivieren, Überall pausieren, Löschen |
| Einträge (`cockpit`) | Anzeigen, Ausblenden, Löschen |
| Gespräche (`nachrichten`) | Als gelesen markieren |
| Meldungen (`meldungen`) | Als gelesen markieren, Als ungelesen markieren |
| Arbeitszeiten (`arbeitszeiten`) | Bestätigen, Stornieren |
| Abwesenheiten (`abwesenheiten`) | Genehmigen, Ablehnen, Genehmigung zurücknehmen |
| Personen (`mitarbeiter`) | Deaktivieren (Verlauf bleibt erhalten), Aktivieren |
| Geräte (`geraete`) | Sperren, Freigeben |
| Sitzungen (`sitzungen`) | Beenden |

Schon vorher vorhanden und geblieben: Sortiment, interne Bestellungen, Rechnungspositionen, „alle vollständigen“ Arbeitszeiten, „alle gelesen“.
