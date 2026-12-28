# Produktübersicht mit Schnellauswahl (Phase 3)

**Stand:** 29. Dezember 2026, Zweig `dev/phase3-katalog-2026-12-29`. Nicht freigegeben, nirgends installiert.

Das Plugin `wordpress/opa-peters-katalog` stellt nur den Kurzbefehl `[opa_katalog kategorie="eistorten" titel="Unsere Eistorten" ausser="NUMMER"]` bereit. Solange er auf keiner Seite steht, ändert sich nichts.

- Zeigt alle sichtbaren, kaufbaren Produkte der Kategorie (keine Grenze bei 12). Hochzeitstorte über `ausser` herausnehmen.
- Größe und Menge im Fenster über der Seite, Preis und Prüfungen aus WooCommerce. Pralinen mit `schnell="0"`: Knopf führt zur Produktseite mit der vorhandenen Sortenwahl.
- Personenzahlen und Filter nur mit Angaben aus der Zentrale (Plugin „Shop-Abgleich“).
- Nach dem Hinzufügen kommt das WooCommerce-Ereignis `added_to_cart`, an das sich der seitliche Warenkorb hängen kann.

**Vor dem Einsatz zu klären:** Kurznamen der echten Kategorien; ob die Snippets für Termin und Menge `woocommerce_add_to_cart_validation` nutzen; Zusammenspiel mit Astra, Elementor und dem Seiten-Cache (Saisonwechsel erfordert Leeren des Caches; der Kauf ist unabhängig davon gesperrt).

**Noch offen in Phase 3:** Menü und Startseite (T01), Weiterleitungen und Suchmaschinen (T31, braucht Search-Console-Daten), Wunschtermin und frühester Abholtag (brauchen Werte des Betreibers), Produktseite.

**Rückweg:** Kurzbefehl entfernen, Plugin abschalten. Es speichert keine Daten.
