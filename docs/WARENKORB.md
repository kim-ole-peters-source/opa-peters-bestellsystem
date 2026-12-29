# Warenkorb mit Abholtermin (Phase 4)

WordPress-Plugin `wordpress/opa-peters-warenkorb`, Version 0.1.10. **Live seit 29. Dezember 2026, ab Werk ausgeschaltet.** Braucht „Shop-Abgleich“ ab 0.1.2 mit geholten Regeln und das vorhandene Reservierungssystem 2.0.0. Fehlt etwas davon, gilt unverändert die bisherige Kasse.

## Was es tut
- Seitlicher Warenkorb (am Telefon ganze Breite): Menge, Größe, Entfernen, Abholtag mit Monatskalender, Rabatt, Gesamtsumme. Ohne JavaScript bleibt die normale Warenkorbseite.
- Weitere Produkte übernehmen den im Warenkorb gewählten Abholtag. Trägt ihn keine Position mehr, verfällt er, damit nichts unbemerkt weiterwirkt.
- Jedes Kaufformular und jeder Kauflink der Webseite (Produktseite, „Unsere Sorten“, Größen auf den Kacheln) legt ohne Neuladen ein und öffnet den seitlichen Warenkorb statt der Meldung „wurde deinem Warenkorb hinzugefügt“. Prüfen und Hinzufügen macht weiter WooCommerce; geht etwas nicht, wird normal abgeschickt und die Seite zeigt den Grund.
- Einlegen belegt nichts. Beim Absenden prüft der Server Sperrtage, Vorlauf, Bestellschluss und Tagesmenge neu und merkt dann alles vor oder nichts. Erst danach entsteht die Bestellung.
- Fehlt beim Bestätigen eine Vormerkung, gibt es keine Zusage und keine Bestätigungsmail; der Auftrag bekommt eine Notiz.
- Doppelt abgeschickt ergibt eine Bestellung.
- Bricht die Datenbank bei gleichzeitigen Käufern eine Belegung ab, wird bis zu sechsmal neu versucht. Ein voller Tag wird nicht wiederholt.
- Aus einer Aktion eingelegte Produkte folgen deren Bestellende und Abholzeitraum. Ist die Aktion beim Absenden vorbei, wird die Position mit Grund abgelehnt.
- Stornieren gibt die Plätze über die vorhandene Kopplung frei.

## Schalter (WooCommerce › Warenkorb-Termine)
Aus, Vorschau nur für Verwalter, ein für alle. Zusätzlich „Verschiedene Abholtage in einer Bestellung“: vom Betreiber am 29.12.2026 gewünscht (gemeinsamer Tag oder verschiedene Tage je Artikel, der Kunde wählt). Beim Livegang einschalten, aber erst, wenn der Zentrale-Stand mit Abholtag je Artikel und die Bestellübertragung 1.1.3 eingespielt sind.

Solange eingeschaltet, ersetzt das Plugin im Kassenvorgang das Terminfeld des Reservierungssystems und dessen drei Prüfschritte. Zurücknehmen: Schalter auf „Aus“ oder Plugin abschalten. Belegungen bereits bestellter Ware bleiben dabei in der Tabelle stehen.

## Belegung
Keine zweite Bestandsführung: vorhandene Tabelle und Klasse `OPR2_Capacity`, eigene Bereiche `opw_produkt` und `opw_gruppe`, gezählt in Einzelstücken. Geräte (`device`) werden nicht angefasst.

## Vor dem Einschalten zu klären
1. Probe auf der Testkopie, vor allem mit den Snippets 168 und 169, dem Sperrkalender und dem Theme.
2. Snippet 66 (Pralinenrabatt) abschalten, sobald der Rabatt aus der Zentrale kommt. Läuft beides, zählt nur ein Rabatt: Das Plugin setzt aus, wenn es schon einen Abzug findet.
3. Gezählt werden nur Bestellungen ab dem Einschalten. Ältere Online-Bestellungen, telefonische Aufträge und Mengenänderungen in der Zentrale mindern die Tagesmenge auf der Webseite **nicht**.
4. Jedes Stück ist eine Zeile in der Tabelle. Sehr große Pralinenbestellungen brauchen beim Absenden länger; Dauer auf der Kopie messen.
5. Steuer auf den Abzug: mit echtem WooCommerce nachrechnen, hier nur nachgebaut.

## Nicht enthalten
Vitrinen und Eistonnen bleiben getrennt (Entscheidung des Betreibers vom 29.12.2026). Die vorhandene Reservierung wird nicht angeschlossen.

## Prüfen
`python3 werkzeuge/wordpress_warenkorb_test.py [--fotos ORDNER]` (braucht MariaDB, PHP mit mysqli, Playwright).
