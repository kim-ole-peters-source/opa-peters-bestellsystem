# Shopregeln und Abgleich mit WordPress

**Stand:** 28. Dezember 2026, Zweig `dev/phase2-zentrale-2026-12-28`. Nicht freigegeben, nicht eingespielt.

## Wer bestimmt was

| Angabe | Führend |
|---|---|
| Name, Beschreibung, Preise, Saison, Tagesmengen, Bestellschluss, Rabatte, Aktionen für Eistorten und Eispralinen | Zentrale |
| Produktbilder, Kategorien, Zahlung, Bestellungen | WordPress |
| Vitrinen und Eistonnen | unverändert die bestehende Reservierung auf der Webseite |

## Rechenregeln (`shopregeln.py`)

- **Tagesmenge:** je Produkt oder Produktgruppe. Reihenfolge: einzelner Tag vor Zeitraum vor Standard. Sich überschneidende Regeln derselben Ebene werden abgelehnt. Gezählt werden nur Bestellungen der Webseite, die nicht storniert sind. Positionen ohne Produktnummer erscheinen als „unklar“ und werden nicht geraten.
- **Bestellschluss:** Vorlauf in Tagen und Uhrzeit. Der eigene Vorlauf eines Produkts geht dem Vorlauf der Gruppe vor, auch deren Ausnahmetagen. Ausnahmen verschieben nicht die Produktionsplanung.
- **Rabatt über mehrere Sorten:** höchste erreichte Stufe, keine Addition. Boxen zählen nach Inhalt.
- **Verkaufsaktionen:** gelten nur im Zeitraum und nach Freigabe; auf der Startseite höchstens eine gleichzeitig.
- Es sind **keine** Werte vorbelegt. Die heutige Pralinenregel der Webseite (5 % ab 251 Stück, Snippet 66) muss bewusst eingetragen werden.

## Abgleich

WordPress fragt, die Zentrale antwortet: `POST /api/shop/wordpress-abgleich`. Die Zentrale greift nie von sich aus zu.

| Teil | Inhalt |
|---|---|
| Anfrage | JSON: `typ` = `shopregeln-v1`, `zeit` (Millisekunden), `nonce` (32 Hexzeichen), `stand` {`revision`, `fehler`}, `katalog` oder `null` |
| `X-OP-Regeln-Signatur` | HMAC-SHA256 über `op-shopregeln-v1\n` + Rumpf |
| Antwort | JSON: `ok`, `version`, `revision`, `fingerabdruck`, `regeln` |
| `X-OP-Regeln-Antwort` | HMAC-SHA256 über `op-shopregeln-antwort-v1\n` + `nonce` + `\n` + Rumpf |

Schlüssel ist der vorhandene (`WEBSHOP_SECRET`). Die Revision steigt nur, wenn sich der Inhalt ändert. Übertragen werden nur Katalogangaben, keine Kundendaten.

## Plugin „Shop-Abgleich mit der Zentrale“ (`wordpress/opa-peters-shopabgleich`)

- Startet im Modus **Nur Vergleich**. Produkte ändern sich erst nach „Änderungen anwenden“, und nur, wenn sie zugeordnet und in der Zentrale zur Weitergabe freigegeben sind.
- Legt keine Produkte an und löscht keine. Bei Ausfall gilt der letzte Stand weiter, Fehler erscheinen in der Zentrale.
- Ein auf der Webseite gesetzter Angebotspreis bleibt stehen und wird gemeldet.
- Saison: außerhalb des Zeitraums ausgeblendet und nicht kaufbar.
- Tagesmengen, Bestellschluss, Rabatte und Aktionen werden geholt, wirken auf der Webseite aber **noch nicht**. Das gehört zu Kasse und Warenkorb (Phasen 3 und 4).

## Rückweg

WordPress: „Vorherige Werte zurückholen“ stellt die Werte von vor dem Plugin wieder her; danach abschalten. Handänderungen an diesen Feldern seit dem Einschalten gehen dabei verloren. Zentrale: nur Programm zurücksetzen; neue Tabellen und Spalten stören ältere Stände nicht.

Gesetzliche Feiertage in Schleswig-Holstein gelten ohne Eintrag als produktionsfrei und gehen mit den Regeln an den Shop. Ausnahme: den Tag als Zusatztag eintragen (Produktion > Regeln).
