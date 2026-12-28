# Bestellabgleich – keine Bestellung geht nach Ausfällen verloren

**Stand:** 28.12.2026 · Zweig `dev/phase1-bestelluebertragung-2026-12-28` · **nicht eingespielt, nicht freigegeben**

## 1. Warum Bestellungen gefehlt haben

| Ursache | Beleg | Wirkung |
|---|---|---|
| Die Webseite schickt eine Bestellung einmal (45 s nach dem Speichern) und fasst stündlich **nur die letzten 3 Stunden** nach. | Unterlagen zum Snippet „OPA PETERS Uebergabe Reservierungen und Eistonnen“ (`docs/altbestand/README_KUNDENBESTELLUNGEN.md`) | War die Zentrale länger als 3 Stunden nicht erreichbar, wurde die Bestellung **nie** mehr geschickt. |
| Die Sicherung hielt die gemeinsame Schreibsperre der Zentrale für die **gesamte** Kopie (über 1 GB, mehrere Minuten). | Code `sicherung.py` vor diesem Stand | Bestellungen, die in dieser Zeit kamen, warteten, bis die Webseite aufgab (Zeitgrenze). |
| Die Zentrale lehnte Sendungen über 512 KB dauerhaft ab (Fehler 400). | Code `app.py` vor diesem Stand | Bestellungen mit großer Bestellbestätigung (PDF) kamen nie an. |
| nginx lässt ohne Einstellung nur 1 MB je Anfrage durch. | nginx-Standard; **auf dem Server nicht geprüft** (`opa-update diagnose` zeigt den Wert) | Möglich: große Sendungen werden schon vor der Zentrale abgewiesen. Der neue Abgleich umgeht das (die Zentrale holt selbst ab). |

### Warum Vorgänge doppelt übertragen werden (am 28.12.2026 im Code der Webseite gelesen)

| Beobachtung | Ursache | Bewertung |
|---|---|---|
| Shop-Bestellung kommt zweimal | Snippet 144 sendet beim Bestellabschluss und noch einmal beim ersten Statuswechsel (z. B. auf „in Wartestellung“) | gewollt, gleiche Kennung, kein zweiter Auftrag |
| Vitrine/Eistonne kommt mehrfach | Snippet 152 sendet nach 45 Sekunden und fasst danach stündlich nach. Das Vorzeichen der Zeitverschiebung ist vertauscht: im Winter reicht das Fenster 5 statt 3 Stunden zurück, im Sommer 7 | überflüssig, aber harmlos; die Zentrale lässt gleiche Inhalte jetzt unberührt |
| Stornierte Vitrine bleibt offen | Das Reservierungsmodul ändert nur `_opr2_status` (`confirmed`/`cancelled`), ohne den Beitrag zu speichern; weder die 45-Sekunden-Übergabe noch das Nachfassen bemerken das. Zusätzlich übernahm die Zentrale den Status vorhandener Aufträge nie | **echter Fehler**, beide Seiten behoben |

Freiwillige Korrektur in Snippet 152 (nicht nötig, Webseite unverändert): `- get_option( 'gmt_offset' )` durch `+ get_option( 'gmt_offset' )` ersetzen.

## 2. Wie es jetzt funktioniert

**Zwei Seiten, beide halten fest, bis die andere bestätigt hat:**

1. **Webseite (neues Plugin „OPA PETERS – Bestellübertragung“, Ordner `wordpress/opa-peters-bestelluebertragung/`)**
   - schreibt jede Sendung an die Zentrale vor dem Senden in eine eigene Tabelle (`{prefix}opbu_ausgang`) – egal welches Snippet sie verschickt; das bestehende Snippet bleibt unverändert,
   - eine Sendung gilt erst als erledigt, wenn die Zentrale „ok“ antwortet,
   - wiederholt sonst nach 20 Minuten, 40 Minuten, danach **stündlich ohne Ende** (höchstens 10 je Durchgang, bei nicht erreichbarer Zentrale nur ein Versuch je Durchgang),
   - beantwortet unterschriebene Abgleichsanfragen der Zentrale (`/wp-json/opa-peters/v1/abgleich/…`),
   - ändert keine Bestellungen, verschickt keine Kundenmails, bucht keine Reservierungen.
2. **Zentrale (`bestellabgleich.py`)**
   - **automatisch:** 90 Sekunden nach jedem Programmstart und dann alle 15 Minuten: holt alle offenen Sendungen der Webseite und zusätzlich alle Vorgänge seit der letzten erfolgreichen Synchronisierung (minus 2 Tage Sicherheitsabstand); kleine Pakete (10 je Abfrage), Pause zwischen den Paketen; nach Fehlern wachsende Wartezeit (2, 4, 8 … höchstens 60 Minuten),
   - **von Hand:** *Kundenbestellungen → „Bestellungen abgleichen“*: Zeitraum (bis 400 Tage) und Bestellarten wählen (Eistorten, Eispralinen, Hochzeitseistorten, Eisvitrinen, Eistonnen, weitere; neue Arten meldet die Webseite selbst). Danach: neu übernommen · bereits vorhanden · fehlgeschlagen · gelöscht, Zeitpunkt der letzten erfolgreichen Synchronisierung, Liste der letzten Läufe,
   - **Eingangspuffer:** Ist die Datenbank beim Eintreffen einer Bestellung belegt oder gestört, wird die Sendung als Datei (nur für den Dienst lesbar) zwischengespeichert, die Webseite erhält „noch nicht bestätigt“ und wiederholt; die Zentrale übernimmt die Datei automatisch.

**Schutz der Daten (gilt für alle Wege):**
- keine Dubletten (eindeutig je Quelle und Kennung; nachgebaute Einträge zusätzlich über Mail, Abholtag und Summe),
- in der Verwaltung bearbeitete Bestellungen werden nicht überschrieben,
- ändert sich eine unbearbeitete Bestellung auf der Webseite während eines Ausfalls, wird die Änderung nachgeholt; abgehakt wird immer nur die Fassung, die wirklich angekommen ist (Prüfsumme `stand`),
- nie gesendete Vorgänge baut die Webseite erst nach 15 Minuten nach, damit die normale Übergabe Vorrang hat,
- bewusst gelöschte Bestellungen werden nicht neu angelegt (Merkzettel),
- nachgeladene Bestellungen lösen **keine** Kundenmail und keine neue Reservierung aus; im Auftragsverlauf steht „nachgeladen“; eine Sammelmeldung statt einer Meldung je Bestellung,
- Sperrtage und Kalender werden nicht verändert (der Abgleich liest nur),
- jede Anfrage und jede Antwort ist mit dem gemeinsamen Schlüssel unterschrieben (Zeitstempel ±5 Minuten, Einmal-Kennung); ohne gültige Unterschrift gibt es keine Daten,
- keine Kundendaten in Protokollen (nur Nummern und Zählungen).

## 3. Einrichten (erst nach Freigabe)

1. **Zentrale:** Einspielen wie immer mit `opa-update`. Es ist keine neue Einstellung nötig: Adresse und Schlüssel sind die bisherigen (`WEBSHOP_SECRET`). Optional in der Dienst-Umgebung: `OP_ABGLEICH_MINUTEN` (Standard 15), `WORDPRESS_ABGLEICH_URL` (Standard `https://www.opapeters.de/wp-json/opa-peters/v1/abgleich`).
2. **Webseite:** Den Ordner `wordpress/opa-peters-bestelluebertragung` als ZIP packen und unter *Plugins → Installieren → Plugin hochladen* installieren und aktivieren. Unter *Werkzeuge → Bestellübertragung* muss „Bestätigt von der Zentrale“ erscheinen und **keine** rote Meldung „Schlüssel fehlt“. Das Plugin liest den Schlüssel über die vorhandene Funktion `op_uebergabe_geheimnis()`.
3. **Prüfen:** In der Zentrale *Kundenbestellungen → Bestellungen abgleichen* öffnen; nach spätestens 15 Minuten steht dort „letzte erfolgreiche Synchronisierung“. Einen Zeitraum der letzten Tage abgleichen: erwartet „0 neu“, alle „bereits vorhanden“ – oder die tatsächlich fehlenden Bestellungen werden übernommen.
4. **Ohne Plugin** läuft die Zentrale wie bisher; der Abgleich meldet dann „Webseite nicht erreichbar“ und versucht es mit wachsenden Abständen wieder. Nichts geht kaputt.

## 4. Grenzen (ehrlich)

- Das Plugin ist mit einem Prüfstand (nachgebautes WordPress, echte Zentrale) getestet, **nicht** mit dem echten WordPress der Webseite. Insbesondere das Nachbauen von Bestellungen, die die Webseite **nie** gesendet hat (aus WooCommerce bzw. den Beiträgen „Reservierung“ und „Eistonne“), muss nach der Installation an einem echten Zeitraum geprüft werden. Es nutzt die Funktionen der vorhandenen Snippets; nur wenn diese fehlen, werden Felder über Namensmuster gesucht. Solche Einträge sind gekennzeichnet („nachgebaut“) und vollständig mit allen Feldern der Webseite in der Bestellung abgelegt.
- Aufträge, die **vor** dem Einspielen auf der Webseite storniert wurden, stellt der Abgleich nicht von selbst um; sie müssen einmal von Hand geprüft werden.
- „Abgeschlossen“ in WooCommerce ändert einen vorhandenen Auftrag bewusst nicht: Ob abgeholt wurde, entscheidet die Zentrale.
- Bestellungen aus der Zeit **vor** der Installation des Plugins findet der Abgleich nur über diesen Nachbau.
- Jetpack Boost (Seiten-Zwischenspeicher) darf die Adresse `/wp-json/opa-peters/…` nicht zwischenspeichern; jede Abfrage trägt deshalb eine einmalige Kennung und „no-store“.

## 5. Tests

`werkzeuge/bestellabgleich_test.py --menge 2000`, `php werkzeuge/wordpress_bestelluebertragung_test.php`, `werkzeuge/wordpress_bestelluebertragung_gegentest.py` – Ergebnisse in `docs/TESTPROTOKOLL.md`.
