# Bestelllink und erneut bestellen (Phase 5, Teil 1)

WordPress-Plugin `wordpress/opa-peters-bestelllink`, Version 0.1.0. **Nirgends installiert, ab Werk ausgeschaltet.** Den aktuellen Stand liefert die Zentrale über `POST /api/shop/wordpress-bestellstand` (`bestellstand.py`, nur lesend, signiert). Ohne diesen Zweig in der Zentrale zeigt die Seite den Stand vom Bestelleingang mit einem Hinweis.

- In vorhandenen Kundenmails steht ein Knopf „Meine Bestellung ansehen“. **Es wird keine zusätzliche Mail verschickt.**
- Die Seite zeigt Bestellnummer, Stand, Abholung, Artikel und Summe. Keine Angaben zur Person, keine internen Hinweise. Sie ändert nichts.
- Nach der Abholung lassen sich Eistorten und Eispralinen erneut in den Warenkorb legen: aktuelle Preise, neuer Abholtag, vorhandener Warenkorb bleibt. Vitrinen nicht.
- Der Schlüssel im Link wird berechnet und nirgends gespeichert. Beim Öffnen wandert er in ein Cookie; die Adresse danach ist neutral. **Im Zugriffsprotokoll des Webservers steht der erste Aufruf trotzdem mit Schlüssel.**
- Gültig bis 90 Tage nach dem Abholtag (Vorschlag, vom Betreiber zu bestätigen). Im Auftrag in WooCommerce lässt sich der Link erneuern oder sperren.
- Rückweg: Schalter aus, alle Links sind sofort ungültig.

## Offen
- **Erinnerungsmails** (Abholung, Rückgabe) sind nicht gebaut. Vorher muss der Betreiber entscheiden, ob die Zentrale oder WordPress Kundenmails verschickt. Terminänderungen stehen nur in der Zentrale; WordPress allein würde an den alten Tag erinnern.
- Das Cookie gehört in die Liste „Necessary“ des Cookiebanners, sobald das Plugin live geht. Der Banner erscheint dann bei allen einmal neu.
- Gestaltung ohne Logo, weil die Seite absichtlich ohne Theme läuft.

Prüfen: `python3 werkzeuge/wordpress_bestelllink_test.py [--fotos ORDNER]`
