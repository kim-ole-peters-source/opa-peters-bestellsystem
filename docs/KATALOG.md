# Produktübersicht mit Schnellauswahl (Phase 3)

**Stand:** 29. Dezember 2026, Version 0.2.0, Zweig `dev/phase3-aktionen-2026-12-29`. Nicht freigegeben, nirgends installiert.

Das Plugin `wordpress/opa-peters-katalog` stellt den Kurzbefehl `[opa_katalog kategorie="eistorten" titel="Unsere Eistorten" ausser="NUMMER"]` bereit. Dazu kommen die Verkaufsaktionen (unten). Ohne Kurzbefehl und ohne freigegebene Aktion ändert sich nichts.

- Zeigt alle sichtbaren, kaufbaren Produkte der Kategorie (keine Grenze bei 12). Hochzeitstorte über `ausser` herausnehmen.
- Größe und Menge im Fenster über der Seite, Preis und Prüfungen aus WooCommerce. Pralinen mit `schnell="0"`: Knopf führt zur Produktseite mit der vorhandenen Sortenwahl.
- Personenzahlen und Filter nur mit Angaben aus der Zentrale (Plugin „Shop-Abgleich“).
- Nach dem Hinzufügen kommt das WooCommerce-Ereignis `added_to_cart`, an das sich der seitliche Warenkorb hängen kann.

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

**Noch offen in Phase 3:** Menü und Startseite (T01), Weiterleitungen und Suchmaschinen (T31, braucht Search-Console-Daten), Wunschtermin und frühester Abholtag (brauchen Werte des Betreibers), Produktseite.

**Rückweg:** Kurzbefehl entfernen, Plugin abschalten. Es speichert keine Daten.
