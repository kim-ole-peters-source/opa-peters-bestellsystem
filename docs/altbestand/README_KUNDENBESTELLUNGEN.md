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

## Quellen

Jeder Vorgang tragt mit, woher er kommt. Das Feld `quelle` entscheidet uber
Beschriftung und Farbe:

| `quelle`        | Marke    | Wortwahl      | kommt von                       |
|-----------------|----------|---------------|---------------------------------|
| `webshop`       | Shop     | Bestellung    | WooCommerce auf opapeters.de    |
| `reservierung`  | Vitrine  | Reservierung  | Beitragstyp `opr2_reservation`  |
| `eistonne`      | Eistonne | Anfrage       | Beitragstyp `opkw_eistonne`     |

Die beiden Beitragstypen werden von dem Snippet *OPA PETERS Uebergabe
Reservierungen und Eistonnen* uebergeben. Es haengt sich an `save_post` und
schickt den Vorgang 45 Sekunden spaeter, damit die Zusatzfelder geschrieben
sind. Stuendlich geht es ausserdem alles durch, was sich in den letzten drei
Stunden geandert hat. Mit `/?opresalle=1` als Admin lassen sich alle
vorhandenen Vorgange auf einmal nachtragen.

`fremd_id` ist dort die Beitrags-ID. Nummern: `OPV-xxxxxx` fuer Reservierungen,
`OPE-xxxxxx` fuer Eistonnen-Anfragen.

## Bedienung

- **Bestellungen und Reservierungen** – alles zusammen, zuerst nach
  Dringlichkeit. Filter nach Stand und nach Quelle, Suche nach Name, Nummer
  oder E-Mail.
- **Kalender** – Monatsansicht nach Termin, nach Quelle gefarbt. Vorgange ohne
  Datum stehen darunter gesondert, damit sie nicht untergehen.
- **Detailansicht** – Kundschaft, Termin, Positionen, Summe, Nachricht der
  Kundschaft, Unterlagen, Stand und eine interne Notiz.

Stande: Offen und Erledigt. Offene Vorgange setzen einen Punkt an den
Menupunkt.

Bei einem neuen Vorgang geht eine Push-Nachricht aufs Handy. Ein Antippen
fuhrt direkt zu diesem Vorgang.

## Loeschen

In der Detailansicht steht unten "Diesen Vorgang loeschen". Es braucht einen
Haken und eine Bestaetigung; danach sind Kopf, Positionen und die Verweise auf
die Unterlagen weg. Die PDFs selbst bleiben im Ordner liegen.

Geloeschtes wird in `kb_geloescht` vermerkt. `aufnehmen()` prueft diesen
Merkzettel zuerst und antwortet der Webseite mit `ok`, ohne den Vorgang neu
anzulegen - sonst wuerde ihn das stuendliche Nachfassen wieder einliefern.
Soll ein geloeschter Vorgang doch zurueck, muss seine Zeile aus `kb_geloescht`
entfernt werden.

Der Produktionsauftrag wird auf Knopfdruck erzeugt und liegt danach dauerhaft
an der Bestellung.

## Rückbau

Den Menüpunkt und die fünf Adressen aus `app.py` entfernen und
`kundenbestellungen.py` löschen. Die Tabellen können bleiben, sie stören nichts.
