# Produktübersicht mit Schnellauswahl (Phase 3)

**Stand:** 29. Dezember 2026, Version 0.4.2, Zweig `dev/phase3-wunschtermin-2026-12-29`. Nicht freigegeben, nirgends installiert.

Das Plugin `wordpress/opa-peters-katalog` stellt den Kurzbefehl `[opa_katalog kategorie="eistorten" titel="Unsere Eistorten" ausser="NUMMER"]` bereit. Dazu kommen die Verkaufsaktionen (unten). Ohne Kurzbefehl und ohne freigegebene Aktion ändert sich nichts.

- Zeigt alle sichtbaren, kaufbaren Produkte der Kategorie (keine Grenze bei 12). Hochzeitstorte über `ausser` herausnehmen.
- Größe und Menge im Fenster über der Seite, Preis und Prüfungen aus WooCommerce. Pralinen mit `schnell="0"`: Knopf führt zur Produktseite mit der vorhandenen Sortenwahl.
- Personenzahlen und Filter nur mit Angaben aus der Zentrale (Plugin „Shop-Abgleich“).
- Nach dem Hinzufügen kommt das WooCommerce-Ereignis `added_to_cart`, an das sich der seitliche Warenkorb hängen kann.

## Wunschtermin und frühester Abholtag
Erscheint nur, wenn der Warenkorb mit Abholtermin (ab 0.1.2) eingeschaltet ist. Sonst bleibt die Übersicht wie bisher.

- Ohne Termin zeigt jede Kachel ihren eigenen frühesten Abholtag. Gerechnet wird mit Vorlauf, Bestellschluss, Sperrtagen, Tagesmenge und vorhandener Belegung, jeweils für die kleinste Bestellmenge. Größere Mengen prüft weiterhin der Warenkorb.
- Mit Termin sind Produkte ausgeblendet, die an dem Tag nicht gehen. Der Hinweis darüber sagt das, „Termin löschen“ zeigt wieder alles.
- Es ist derselbe Tag wie im Warenkorb: Neue Artikel übernehmen ihn, und eine Änderung gilt auch für den Warenkorb, was angezeigt wird. Geht der Warenkorb an dem Tag nicht, ändert sich nichts und der Grund steht da. Eigene Tage einzelner Artikel bleiben immer erhalten.
- Die Angaben werden je Besucher einzeln geholt, der Seiten-Cache stört also nicht. Reines Ansehen setzt kein Cookie; erst ein gewählter Termin legt die normale WooCommerce-Sitzung an.

## Angaben auf der Produktseite
Kurzbefehl `[opa_produktinfo transport="…" aufbewahrung="…"]` in die Produktseite setzen (sonst mit `produkt="NUMMER"`). Ohne ihn ändert sich dort nichts.

- Frühester Abholtag oder Lage am Wunschtermin (nur mit eingeschaltetem Warenkorb), Personenzahl je Größe, Zutaten und Allergene, Transport, Aufbewahrung, Abholung und Bezahlung zum Aufklappen.
- Zutaten und Allergene kommen aus der Zentrale und erscheinen erst, wenn sie dort als geprüft bestätigt sind. Vorher steht nur, dass man vor der Bestellung fragen soll.
- Transport und Aufbewahrung fehlen, solange kein Text angegeben ist. Es wird nichts erfunden.

## Shopseite, Direktkacheln, Produktseiten, Telefonleiste (0.4.0)
Schalter unter WooCommerce > Produktübersicht: Aus, Vorschau nur für Verwalter, Ein. Ab Werk ist alles aus.

| Schalter | Wirkung |
|---|---|
| Shopseite | `/shop/` zeigt Eistorten, Eispralinen und die Wege zu Vitrinen, Tonnen, Hochzeiten. Adresse und Canonical bleiben, Suche und Filter auch. |
| Direktkacheln | `[opa_direktwahl bild_eistorten="NUMMER" bild_eispralinen="NUMMER" bild_eisvitrinen="NUMMER" bild_eistonnen="NUMMER" ki="eistorten"]` auf der Startseite nach dem Kopfbild |
| Produktseiten | Block unter dem Kaufknopf bei Eistorten und Eispralinen. Texte zu Transport und Aufbewahrung stehen in den Einstellungen, leere erscheinen nicht. |
| Telefonleiste | Start, Shop, Standorte, Warenkorb; nicht an der Kasse |

Von Hand beim Livegang: Knopf „Jetzt bestellen“ im Kopf (Elementor-Vorlage 1105) und auf der Startseite auf `/shop/` stellen, Kurzbefehl für die Direktkacheln einsetzen. Die übrigen Menüpunkte entsprechen schon dem Pflichtenheft. Keine Weiterleitungen, `/reservieren/` bleibt bestehen.

## Verkaufsaktionen
Angelegt, freigegeben und befristet wird nur in der Zentrale. Jeder Platz erscheint nur, wenn er dort angehakt ist und die Aktion läuft.

| Platz | Auf der Webseite |
|---|---|
| Startseite | `[opa_aktionen platz="start"]` auf die Startseite setzen |
| Shopkategorie | `[opa_aktionen platz="kategorie"]` auf die Shopseite setzen |
| Eigene Seite | `/aktion/NAME/` entsteht von selbst; eine echte Seite mit dieser Adresse hat Vorrang |

- Nach dem Ende zeigt die eigene Seite „Diese Aktion ist beendet“ mit Links ins Sortiment, ohne Eintrag in Suchmaschinen. Künftige Aktionen sind nicht abrufbar.
- Ohne kaufbares Produkt wird nicht geworben. Bestellende und Abholzeitraum prüft der Warenkorb.
- Seiten-Cache: Das Ende wirkt sofort (Ausblenden im Browser, Kauf gesperrt). Der **Beginn** auf Start- und Shopseite kann sich um die Lebensdauer des Caches verzögern; bei Bedarf Cache leeren. Die eigene Seite wird nicht zwischengespeichert.
- Neue Aktionen kommen mit dem nächsten Abgleich der Regeln an.

**Vor dem Einsatz zu klären:** Kurznamen der echten Kategorien; ob die Snippets für Termin und Menge `woocommerce_add_to_cart_validation` nutzen; Zusammenspiel mit Astra, Elementor und dem Seiten-Cache (Saisonwechsel erfordert Leeren des Caches; der Kauf ist unabhängig davon gesperrt).

**Noch offen in Phase 3:** Probe von 0.4.0 auf der Testkopie, Weiterleitungen und Suchmaschinen (T31, braucht Search-Console-Daten).

**Rückweg:** Schalter auf Aus, Kurzbefehle entfernen, Plugin abschalten. Es speichert nur seine Einstellungen (`opk_einstellungen`).
