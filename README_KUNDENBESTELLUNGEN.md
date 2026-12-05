# Kundenbestellungen aus dem Webshop

Bestellungen, die auf opapeters.de aufgegeben werden, landen automatisch in der
Verwaltung unter **Kundenbestellungen** – mit Liste, Abholkalender, Detailansicht
und hinterlegten Unterlagen.

Die internen Standortbestellungen bleiben davon unberührt. Der Bereich nutzt
eigene Tabellen (`kb_bestellungen`, `kb_posten`, `kb_dokumente`), die beim Start
angelegt werden.

## Was dazugekommen ist

| Datei | Änderung |
|---|---|
| `kundenbestellungen.py` | neu: Datenhaltung und Ansichten |
| `app.py` | Modul eingebunden, Menüpunkt, fünf Adressen, Handler, PDF für den Produktionsauftrag |

## Einrichtung auf dem Server

Es wird ein gemeinsamer Schlüssel gebraucht, mit dem die Webseite ihre Sendungen
unterschreibt. Ohne ihn nimmt das System nichts an.

Schlüssel erzeugen:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Den Wert als Umgebungsvariable setzen, dort wo auch die anderen Variablen des
Dienstes stehen (z. B. in der systemd-Unit unter `Environment=`):

```
WEBSHOP_SECRET=<der erzeugte Wert>
```

Danach den Dienst neu starten. Beim ersten Start legt das System die Tabellen
selbst an, es ist kein Migrationsschritt nötig.

## Die Schnittstelle

```
POST /api/webshop-bestellung
Content-Type: application/json
X-OP-Signatur: <HMAC-SHA256 des Rumpfes mit WEBSHOP_SECRET, hexadezimal>
```

Rumpf:

```json
{
  "fremd_id": "1864",
  "bestellnummer": "OPV-001864",
  "kunde_name": "Martina Lorenzen",
  "kunde_email": "m.lorenzen@example.de",
  "kunde_telefon": "04151 123456",
  "kunde_adresse": "Lauenburger Straße 29\n21493 Schwarzenbek",
  "abholdatum": "2026-12-19",
  "abholzeit": "14:00",
  "summe": 134.0,
  "zahlart": "Zahlung bei Abholung",
  "zahlstatus": "offen",
  "kundennotiz": "Bitte ohne Nüsse.",
  "posten": [
    { "produkt": "Baklava", "variante": "20 cm", "menge": 1, "einzelpreis": 45.0, "gesamtpreis": 45.0 }
  ],
  "dokumente": [
    { "art": "bestaetigung", "titel": "Bestellbestätigung",
      "dateiname": "bestaetigung-OPV-001864.pdf", "inhalt_base64": "..." }
  ]
}
```

`dokumente` ist freiwillig und nimmt PDFs bis 4 MB an.

Wird dieselbe `fremd_id` erneut geschickt, wird die vorhandene Bestellung
aktualisiert statt doppelt angelegt. Die Webseite darf also gefahrlos
wiederholen.

Antworten: `200` mit `{"ok": true, …}`, `400` bei unbrauchbaren Daten,
`401` wenn die Signatur nicht stimmt.

## Bedienung

- **Kundenbestellungen** – alle Bestellungen, filterbar nach Stand, mit Suche
  nach Name, Bestellnummer oder E-Mail.
- **Kalender** – Monatsansicht nach Abholdatum. Bestellungen ohne Datum stehen
  darunter gesondert, damit sie nicht untergehen.
- **Detailansicht** – Kundschaft, Abholung, Positionen, Summe, Nachricht der
  Kundschaft, Unterlagen, Stand und eine interne Notiz.

Stände: Neu → Gesehen → In Produktion → Abholbereit → Abgeholt, dazu Storniert.
Neue Bestellungen setzen einen Punkt an den Menüpunkt.

Der Produktionsauftrag wird auf Knopfdruck erzeugt und liegt danach dauerhaft
an der Bestellung.

## Rückbau

Den Menüpunkt und die fünf Adressen aus `app.py` entfernen und
`kundenbestellungen.py` löschen. Die Tabellen können bleiben, sie stören nichts.
