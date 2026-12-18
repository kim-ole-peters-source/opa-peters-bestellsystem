# Sperrkalender – Prüfstand 18.12.2026

**Nicht für den Produktivbetrieb freigegeben.** Der Python-Teil ist geprüft.
Der WordPress-Adapter ist noch nicht angeschlossen. Die existierenden
WordPress-Snippets und Sperrregeln werden bis zur vollständigen Prüfung
nicht verändert. Das WordPress-Lesezugangslimit und die ausstehende
Admin-Anmeldung verhinderten die Einsicht in sämtliche aktiven Snippets.

## Verwendung in der Zentrale

Verwaltung > Onlineshop > Regeln & Termine > Sperrkalender.
Monatsweise beliebige Tage auswählen oder einen inklusiven Von-bis-Zeitraum
(bis 730 Tage) anlegen; Einzeltag weiterhin vorhanden.
Geltungsbereich: alle Produkte oder eine Produktart (Torte, Praline,
Vitrine, Tonne, Sonstiges). Interne Begründung bleibt intern.
Die Legende zeigt die Sperrquelle I (intern), W (WordPress), I+W.
Keine Sperre bedeutet nicht automatisch buchbar: alle bestehenden
Vorlauf-, Produktions-, Abholzeit- und Gerätebelegungsregeln bleiben gültig.
Interne Sperren sind separat löschbar, WordPress-Abbild nur lesbar.
Die bestehende Tabelle bleibt; zwei neue Tabellen werden additiv angelegt.
Bestehende Bestellungen werden nicht gelöscht, storniert oder geändert.

## Schnittstellenvertrag für den noch ausstehenden WordPress-Adapter

- GET /api/shop/sperrtage?von=YYYY-MM-DD&bis=YYYY-MM-DD
  liefert `{"ok":true,"version":1,"von":"...","bis":"...","sperren":[{"datum":"...","art":""}]}`.
  Maximal 730 Tage inklusiv; bei längeren Fenstern mehrere gezielte
  Abfragen. Kein Grund, keine Kunden- oder Mandantendaten. Nur Quelle Zentrale
  und nur OPA PETERS Eis (Mandant 1). Ohne Cookie verfügbar, auch wenn der
  interne Shop deaktiviert ist. Kein Cache durch HTTP (no-store).
- POST /api/shop/wordpress-sperrtage: vollständiges **ausschließlich
  natives WordPress-Abbild** der expliziten Sperrtage, nicht inklusive
  der von der Zentrale gelesenen Sperren und nicht inklusive Reservierungen,
  Vorlaufzeit oder anderen abgeleiteten Verfügbarkeiten.
  Body UTF-8-JSON `{"typ":"wordpress-sperrtage-v1","revision":<Unix-Millisekunden>,"sperren":[{"datum":"...","art":"torte"}]}`.
  Gültige Arten: leer=alle, torte, praline, vitrine, tonne, sonstiges.
  Header X-OP-Sperrtage-Signatur = hex-klein HMAC-SHA256 mit bestehendem
  WEBSHOP_SECRET über die Bytes "op-sperrtage-v1\n" + den exakten Body.
  Schlüssel ausschließlich serverseitig, niemals JavaScript oder öffentlich.
  Revision max. 5 Minuten Zeitabweichung; neuere Revision ersetzt nur
  WordPress-Abbild, alte Revision 409, identischer Retry idempotent.
  5000 Zeilen, 256 KiB Limit. Niemals leeres Abbild bei Leseproblemen senden.
- Kalender und Checkout in WordPress müssen zusätzlich zu bestehenden
  nativen Regelsätzen die interne Schnittstelle berücksichtigen. Finale
  serverseitige Prüfung vor Annahme der Bestellung; bestehende Bestellungen
  nicht bei nachträglicher Sperre verwerfen. Separate Hooks für Vitrinen
  (Abholung/Rückgabe und vorhandene Gerätebuchungslogik erhalten).
  Vorlaufzeiten, saisonale Kalenderkorrekturen und die WordPress-eigenen
  Entsperrungen nicht überschreiben.
- Bei Ausfall warnen und letzte bestätigte Sperren beibehalten, niemals
  einen leeren Kalender als erfolgreich synchronisiert anzeigen.
  Die Behandlung noch unbekannter Daten und Timeout im finalen Checkout
  muss vor Aktivierung mit der Website-Implementierung getestet werden.
  Die Zentrale zeigt nach 15 Minuten eine Warnung zum Abbild; aktuelle
  Sperren sind dann nicht vollständig garantierbar.
- Keine erneute Ablehnung bereits angenommener WooCommerce-Aufträge am
  Bestellimport. Keine Änderung an der vorhandenen Bestellübergabe.
- Vor Aktivierung: native WordPress-Sperrquelle vollständig lesen,
  Adapter auf Testumgebung prüfen, gegenseitige Sperr- und Freigabeprobe
  mit synthetischen Daten, Checkout-Validierung und Kalender gemeinsam
  testen, Störung testen und separat produktive Freigabe einholen.

## Tests

- `python werkzeuge/sperrkalender_test.py`: 27/27 bestanden (isolierte echte HTTP-Anfragen, signierte Abbildübernahme, Auswahltage, Zeiträume, beide Sperrquellen, Produktarten, Vitrinenrückgabe, Rechte, Mandantengrenze, unveränderte vorhandene Testbestellung).
- `python werkzeuge/shoptest.py`: 122/122 bestanden.
- `python werkzeuge/shoptest_web.py`: 71/71 bestanden (bestehende
  WordPress-**Bestellübergabe** im simulierten Prüfstand, einschließlich Wiederholung und Signatur).
- Kein Live-Checkout, kein Live-WordPress-Kalender-Abgleich und keine
  visuelle Mobilprüfung des neuen Kalenders durchgeführt.
- Basierend auf 0b644e9a23605ae21c6d52fa955b3b60e0e436b5. Server unverändert.
