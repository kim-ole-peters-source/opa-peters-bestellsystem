# AP06 – Integrations- und Umstellungsplan: Ein einziges Buchungssystem

Stand 12.12.2026 · Status: **Plan zur Prüfung – nichts davon ist umgesetzt oder live.**
Der Online-Shop bleibt deaktiviert, bis Sie ausdrücklich freigeben.

## 1. Ausgangslage (ehrlich)

| | Bisheriges System (WordPress-Plugin „OPA PETERS Bestell- & Reservierungssystem 2.0.0") | Neu in der Zentrale (AP06) |
|---|---|---|
| Geräte | zwei Vitrinen (Kennung 92 „für 4 Schalen", 93 „für 2 Schalen") | Geräteliste mit Größen, beliebig viele |
| Zeiten | Abholung ab 12:00, Rückgabe Folgetag bis 11:00 | gleiche Regel (12:00 / 11:00, je Zusatztag) |
| Saisonsperren | Plugin „Abholkalender Saisonkorrektur" – **Regeln für mich nicht lesbar** | Sperrtage in der Verwaltung |
| Bestehende Reservierungen | im Plugin / in der WordPress-Datenbank – **nicht lesbar** | – |

Ich konnte den Programmcode des Plugins und seine Regeln über keinen vorhandenen Zugang einsehen
(geprüft: alle WordPress-Schnittstellen; nur Produkte und Preise sind lesbar, siehe `docs/ZUGANGSDATEN.md`, Z3).
Deshalb ist die Umstellung **nur geplant**, nicht gebaut.

## 2. Grundsatz

Es gibt am Ende **genau eine** verbindliche Verwaltung der Geräte und Termine: die Zentrale
(`shop_geraete`, `shop_reservierungen`, Sperrzeiten). Das alte System wird nicht parallel weiterbetrieben.
Während der Umstellung darf nie ein Gerät in beiden Systemen frei erscheinen.

## 3. Schritte

1. **Bestandsaufnahme (Sie liefern, siehe `docs/ANLEITUNG_WORDPRESS_EXPORT.md`):** Plugin-Ordner bzw. Regeln, Liste aller künftigen Reservierungen, Saisonsperren.
2. **Regeln prüfen:** Ich dokumentiere die Saisonsperren und die Abhol-/Rückgaberegeln und lege sie Ihnen zur Prüfung vor (`docs/AP06_SAISONSPERREN.md`). Erst nach Ihrer Bestätigung werden sie eingetragen.
3. **Import (Testlauf mit Kopie):** Alle bestehenden, noch offenen Reservierungen werden als Belegung in `shop_reservierungen` übernommen (Status „reserviert", mit Hinweis „aus altem System"). Jede Reservierung wird gegengeprüft: Anzahl, Gerät, Zeitraum, Kunde. Abweichungen werden gelistet, nichts wird stillschweigend verworfen.
4. **Probebetrieb intern:** Der Shop bleibt aus. Sie prüfen den Kalender gegen das alte System (Stichproben je Gerät).
5. **Umschaltung an einem festen Tag:** (a) altes Plugin: keine neuen Buchungen mehr (Formular auf Hinweis oder Link zum Shop), (b) letzter Abgleich/Import, (c) Shop freigeben. Bis zu Schritt (c) wird nur im alten System gebucht, danach nur noch in der Zentrale – nie beides.
6. **Rückfall:** Wird nach der Umschaltung ein Fehler bemerkt, wird der Shop wieder deaktiviert; das alte Plugin ist unverändert und kann sofort wieder buchen. Bis dahin neu entstandene Buchungen werden händisch ins alte System übertragen (Liste aus der Verwaltung).
7. **Abschalten des alten Plugins** erst nach einer Beobachtungsphase und Ihrer Freigabe.

## 4. Schutz vor Doppelbuchungen

- Bis zur Umschaltung: Shop deaktiviert, also keine Buchung in der Zentrale.
- Zum Umschaltzeitpunkt: Einmalimport + Sperrzeit „Umstellung" über Geräte, die im alten System noch belegt sind.
- Danach: Geräteprüfung erfolgt in einem Schritt mit dem Speichern der Reservierung (kein gleichzeitiges Doppelbuchen, getestet).

## 5. Was dafür offen ist

Zugriff auf Plugin-Daten (Schritt 1). Ohne ihn kann ich Import und Saisonregeln nicht bauen. Sie müssen dafür nichts an der Live-Seite ändern.

## 6. Bereits gebaut (AP06-Nachbesserung)

Gerätedauer je Gerät, Freigabe bei Stornierung/Löschung, Umbuchung mit Neuprüfung der Verfügbarkeit,
Abholzeiten je Standort/Produkt/Wochentag, zuverlässige Übergabe mit automatischer Wiederholung.
