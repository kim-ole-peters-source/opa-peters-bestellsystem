# Sperrkalender – Prüfstand 18.12.2026

**Prüfzweig, noch nicht live freigegeben oder installiert.** Python-, PHP- und
JavaScript-Prüfungen sind bestanden. Die aktiven WordPress-Snippets sowie
die native Verwaltungsseite wurden nach Anmeldung lesend geprüft. Die
separate Test-Website war nicht erreichbar; ein echter Ende-zu-Ende-Test
in einer WordPress-Staginginstanz steht noch aus.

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

## Schnittstellenvertrag für den WordPress-Adapter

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
  Der Adapter prüft vor der Bestellannahme frisch und stoppt neue
  Terminbestätigungen bei Verbindungsfehlern oder ungültigen Antworten.
  Diese Entscheidung schützt vor Bestellung auf unerkannt gesperrte Tage,
  kann aber bei Ausfall der Zentrale neue Bestellungen vorübergehend verhindern.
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

## WordPress-Adapter: Umsetzung und geprüfte reale Anschlussstellen

Installierbares Plugin-Verzeichnis: `wordpress/opa-peters-sperrkalender/`.
Es verändert weder die aktive Plugin-Quelle noch die aktiven Code Snippets.
Verwendet ausschließlich die native Option `opbm_central_options` über
`OPBM_Central_Booking::settings()`. Die beiden nativen Listen heißen
`product_blocked` und `device_blocked` (am 18.12. beide leer).
Die native Produktliste entspricht allen Nicht-Vitrinen-Produktarten,
die Geräteliste nur Vitrinen. WordPress-Produktarten werden über die
beobachteten Kategorien `eistorten` und `eispralinen` eingeordnet;
unbekannte abholbare Woo-Produkte sind Sonstiges. Eistonnen-Anfragen
sind bisher unverbindliche separate Anfragen und nicht Teil des
Woo-Checkouts. Deren bestehendes Formular wird bewusst nicht geändert.
Vorlaufwerte (beide 5 Tage) und native Saisonwerte bleiben unangetastet.

- Übertragung des nativen Abbilds bei Änderung der Option und alle fünf
  Minuten via WordPress-Cron. Der vorhandene Schlüssel wird ausschließlich
  serverseitig über `op_uebergabe_geheimnis()` genutzt.
- Zusätzliche Checkout-Prüfung mit Priorität 19 vor den nativen
  Kapazitätsreservierungen (20), zusätzliche Vitrinen-Abfrage am
  unveränderten Reservierungs-POST (Priorität 5), ergänzender REST-Filter
  für die vorhandene Vitrinen-Verfügbarkeit. Kein Überschreiben des
  nativen Bestellimports oder der Gerätebelegung.
- Abholung und explizit gesperrte Rückgabetage werden bei Vitrinen
  gemeinsam geprüft; die native Rückgabe am Folgetag bleibt erhalten.
- Vorhandener Monatskalender bleibt erhalten: Ergänzung markiert Tage
  beider Quellen, verhindert die Auswahl während ungeklärter Abfrage und
  bei Sperre. Kein Aufheben bestehender nativer disabled-Zustände.
  30 Sekunden Anzeige-Cache; vor finalem Bestellen frische Anfrage.
- Plugin-Aktivierung verweigert sich bei fehlender/inkompatibler zentraler
  Schnittstelle oder fehlgeschlagener signierter Übernahme. Daher zuerst
  die Zentrale aktualisieren; erst nach Prüfung das WordPress-Plugin
  installieren und aktivieren. Vor Freigabe Live-Konfiguration,
  Wiederherstellung und beidseitige Sperr-/Freigabeprobe auf geeigneter
  Testinstanz verifizieren. Bei Abschalten bleibt das zuletzt bestätigte
  WordPress-Abbild in der Zentrale bestehen (kein stiller Datenverlust).
- Kein Live-Checkout, kein Live-Abgleich und keine reale visuelle
  Mobilprüfung des neuen Kalenders durchgeführt.

### Zusätzliche Prüfergebnisse

GitHub Actions `50271970006`, Commit
`677a8e503e054b5b7e3a230e9459ccabb6b130ad`:
beide PHP-Dateien syntaxgeprüft, 40/40 isolierte PHP-Tests (WordPress-,
WooCommerce- und HTTP-Testdoubles), 11/11 JavaScript-Tests
(DOM-Testdouble). Zuzüglich unverändertem Python-Prüfstand 220/220.
Insgesamt 271 erfolgreiche Einzelprüfungen, keine Live-Freigabe.
