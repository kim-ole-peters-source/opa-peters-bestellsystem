# Technische Systemarchitektur

**Stand:** 8. Dezember 2026 · erhoben am Commit `e37cbbe` („Vorgaenge loeschen koennen", 7. Dezember 2026)

Diese Datei beschreibt das System, **wie es heute tatsächlich ist** – nicht, wie
es werden soll. Sie wird bei jeder technischen Änderung nachgeführt.

---

## 1. Überblick in einfachen Worten

Das System ist ein einziges Python-Programm, das selbst einen kleinen Webserver
mitbringt. Es erzeugt alle Seiten direkt als HTML und speichert alles in einer
einzelnen Datenbankdatei. Es gibt keinen Baukasten, kein Framework und keinen
Übersetzungsschritt – die Dateien, die im Repository liegen, sind genau die, die
auf dem Server laufen.

Das hat einen großen Vorteil: Es ist überschaubar und kaputt geht selten etwas
an Stellen, die man nicht sieht. Und einen Nachteil: Die Hauptdatei ist sehr
groß geworden.

```
Browser (Handy, iPad, PC)
        │  HTTPS
        ▼
   Webserver des Servers  →  Python-Programm (app.py)
                                   │
                  ┌────────────────┼────────────────┐
                  ▼                ▼                ▼
          bestellsystem.db   settings.json    Dateien (PDF, Bilder)
             (SQLite)          (Einstellungen)  /var/lib/opa-peters
```

## 2. Dateien im Repository

| Datei / Ordner | Zeilen | Aufgabe |
|---|---:|---|
| `app.py` | ~12.700 | Hauptprogramm: Webserver, alle Seiten, Bestellwesen, Standorte, Zeiterfassung, Inventur, Kalkulation, Rezepte, Cockpit, Einkauf, Preisliste, Mailversand, Push |
| `buchhaltung.py` | ~2.500 | Buchhaltungsmodul: Kontoauszüge, Belege, Zuordnung, Lieferanten, Export |
| `kundenbestellungen.py` | ~1.200 | Kundenbestellungen aus dem Webshop, Reservierungen, Eistonnen-Anfragen |
| `static/style.css` | ~3.400 | Gesamtes Aussehen |
| `static/app.js` | ~1.200 | Oberfläche Bestellbereich und Admin |
| `static/verwaltung.js` | ~360 | Verwaltungsbereich |
| `static/suche.js` | ~300 | Produktsuche |
| `static/shop.js` | ~130 | Bestellansicht |
| `static/service-worker.js` | ~80 | Offline-Fähigkeit und Cache-Kennung (App-Verhalten am Handy) |
| `static/fonts/`, `static/icons/` | – | Schriften (Montserrat, Barlow Condensed) und Logos |
| `api/index.py` | 15 | Einstiegspunkt für Vercel-Testbetrieb |
| `update.sh` | – | Einspielen auf den Server, mit Sicherung und automatischem Zurücksetzen |
| `migrate_warengruppen.py` | – | Einmalige Umstellung der Warengruppen |
| `mail_einrichten.sh` | – | Hilfe beim Einrichten des Mailversands |
| `requirements.txt` | – | Zusätzliche Python-Pakete |
| `vercel.json`, `pyproject.toml` | – | Nur für den Vercel-Testbetrieb |

## 3. Datenhaltung

### Wo die Daten liegen

Gesteuert über die Umgebungsvariable `DATA_DIR`, auf dem Server
`/var/lib/opa-peters`:

| Pfad | Inhalt |
|---|---|
| `bestellsystem.db` | die gesamte Datenbank |
| `settings.json` | Einstellungen: Standorte, Mailadressen, Mitarbeiter, PIN-Hash |
| `uploads/` | hochgeladene Dateien |
| `orders/` | erzeugte Bestell-PDFs |
| `order_images/` | Bilder zu Bestellungen |
| `time_exports/` | Monatsauswertungen der Arbeitszeit |
| `importe/` | Dateien aus Importvorgängen |
| `sicherungen/` | automatische Sicherungen aus `update.sh` (20 Stände) |

Weder Datenbank noch `settings.json` liegen im Repository – beide stehen in
`.gitignore`. Entwicklungsarbeit kann die echten Daten also nicht überschreiben.

### Tabellen

**Bestellwesen und Sortiment** (`app.py`)

| Tabelle | Inhalt |
|---|---|
| `products` | Produkte mit Gebinde, Kategorie, Bezugsquelle, Sichtbarkeit |
| `categories` | Kategorien, mit Löschmarkierung statt hartem Löschen |
| `produkt_haendler` | Zuordnung Produkt zu Händler |
| `orders` | Bestellköpfe: Nummer, Standort, Besteller, Notiz, Status |
| `order_items` | Bestellpositionen mit Einzelstatus |
| `cart_drafts` | noch nicht abgeschickte Warenkörbe |
| `pdf_files` | erzeugte PDF-Dateien |

**Zeiterfassung**

| Tabelle | Inhalt |
|---|---|
| `time_entries` | Arbeitszeiteinträge |
| `time_export_logs` | Protokoll der Monatsauswertungen |

**Inventur**

| Tabelle | Inhalt |
|---|---|
| `inventuren` | Inventurvorgänge mit Stichtag und Abschluss |
| `inventur_posten` | gezählte Mengen je Produkt und Standort |
| `inventur_meldungen` | freie Meldungen des Teams |

**Cockpit und Aufgaben**

| Tabelle | Inhalt |
|---|---|
| `cockpit_item_states` | Stand der Aufgaben und Aufträge |
| `cockpit_messages` | Nachrichten zwischen Standorten und Zentrale |
| `push_subscriptions` | angemeldete Geräte für Push-Nachrichten |

**Kalkulation und Rezepte**

| Tabelle | Inhalt |
|---|---|
| `rezepte` | Rezepte |
| `rezept_zutaten` | Zutaten je Rezept mit Mengen |

**Buchhaltung** (`buchhaltung.py`)

| Tabelle | Inhalt |
|---|---|
| `buchungen` | Zeilen aus den Kontoauszügen |
| `belege` | Belege und Rechnungen |
| `zuordnung` | Verbindung Buchung ↔ Beleg |
| `positionen`, `positionen_gelesen` | einzelne Rechnungspositionen |
| `konten` | Bankkonten |
| `lieferanten` | Lieferanten |
| `quellen`, `quellen_gesehen`, `quellen_versuche` | Mailkonten und Portale, aus denen Belege geholt werden |
| `regeln`, `gelernt` | automatische Erkennung, inklusive gelernter Zuordnungen |
| `importe` | Importvorgänge |
| `monate` | Monatsabschlüsse |
| `anforderungen` | angeforderte, fehlende Belege |
| `uebersprungen` | bewusst übersprungene Vorgänge |
| `abhol_protokoll`, `protokoll` | Protokolle |
| `einstellungen` | Einstellungen des Buchhaltungsmoduls |

**Kundenbestellungen** (`kundenbestellungen.py`)

| Tabelle | Inhalt |
|---|---|
| `kb_bestellungen` | Vorgänge aus Webshop, Reservierungen, Eistonnen |
| `kb_posten` | Positionen |
| `kb_dokumente` | zugehörige PDFs |
| `kb_geloescht` | Merkzettel gelöschter Vorgänge, damit sie nicht wieder eingeliefert werden |

## 4. Bereiche und Adressen

### Für Mitarbeiter

| Adresse | Bereich |
|---|---|
| `/`, `/login`, `/choose`, `/logout` | Anmeldung und Auswahl |
| `/order`, `/orders/…`, `/cart-draft` | Bestellen, Warenkorb, eigene Bestellungen |
| `/time` | Zeiterfassung |
| `/inventur`, `/inventur/menge`, `/inventur/frei`, `/inventur/fertig` | Zählen am Handy |
| `/cockpit`, `/cockpit/task`, `/cockpit/order-state`, `/cockpit/production-job` | Tagesaufgaben und Aufträge |
| `/messages`, `/messages/send`, `/messages/select` | Nachrichten an die Zentrale |
| `/manifest.json`, `/push/…` | App-Verhalten am Handy, Push-Nachrichten |

### Verwaltung

| Adressbereich | Bereich |
|---|---|
| `/admin`, `/admin/login`, `/admin/logout`, `/admin/mehr` | Einstieg |
| `/admin/products`, `/admin/edit-product`, `/admin/bulk-products`, `/admin/visibility` | Produkte, auch Mehrfachbearbeitung |
| `/admin/categories`, `/admin/add-category`, `/admin/rename-category`, `/admin/delete-category` | Kategorien |
| `/admin/import…`, `/admin/import-template.csv` | Produktimport |
| `/admin/preisliste…` | Preislisten der Händler einlesen und übernehmen |
| `/admin/orders…`, `/admin/order-items…` | Bestellungen, Status, Sammel-PDF |
| `/admin/einkauf…` | Einkaufsliste nach Händler |
| `/admin/locations`, `/admin/location…` | Standorte: Zugang, Sortiment, Mindestbestand |
| `/admin/employees`, `/admin/time…` | Mitarbeiter und Arbeitszeiten, Monatsexport |
| `/admin/inventur…` | Inventuren anlegen, auswerten, als Dokument und CSV |
| `/admin/kalkulation…` | Kalkulation, Einkaufspreise, Zielmarge |
| `/admin/rezepte`, `/admin/rezepte/blatt` | Rezepte und Rezeptblätter |
| `/admin/aufgaben…`, `/admin/cockpit-content`, `/admin/task-report` | Aufgaben, Aufträge, Auswertung |
| `/admin/kundenbestellungen…`, `/admin/kundenbestellung…` | Webshop-Vorgänge, Kalender, Produktionsauftrag |
| `/admin/buchhaltung…` | Buchhaltung (über 40 Adressen, siehe Abschnitt 6) |
| `/admin/messages…` | Nachrichten beantworten |
| `/admin/settings…`, `/admin/backup`, `/admin/push/test` | Einstellungen, Sicherung, Push-Test |

### Schnittstellen

| Adresse | Zweck |
|---|---|
| `POST /api/webshop-bestellung` | Übergabe aus WordPress/WooCommerce, signiert mit `WEBSHOP_SECRET` |
| `POST /api/production-job` | Produktionsauftrag, geschützt mit `COCKPIT_API_TOKEN` |

## 5. Zugänge und Rollen

Zwei getrennte Wege hinein:

1. **Standort-Anmeldung** – je Standort ein Passwort, hinterlegt in `settings.json`
2. **Admin-Anmeldung** – PIN, gespeichert als Hash (`admin_pin_hash`), Vorgabe über `ADMIN_PIN`

Je Standort wird eine Rolle gesetzt, die bestimmt, was sichtbar ist:

| Rolle | Beschriftung | darf |
|---|---|---|
| `standard` | Standort | bestellen, Cockpit, Inventur, Zeiterfassung |
| `b2b` | B2B Kunde | eingeschränkter Bestellzugang |
| `order_only` | Nur Bestellungen | nur bestellen |
| `time_only` | Nur Zeiterfassung | nur Arbeitszeiten |
| `manager` | Filialleitung | erweiterter Zugang zum Standort |

Zusätzlich gibt es Einkaufs-PINs für verschiedene Einkäufergruppen
(`BUYER_PIN_BOSS`, `BUYER_PIN_FILIALISTEN_EIS`,
`BUYER_PIN_FILIALISTEN_FEINE_KOST`, `BUYER_PIN_PRODUZENTEN`).

Sitzungen laufen über ein signiertes Cookie, unterschrieben mit `APP_SECRET`.

## 6. Buchhaltungsmodul

Eigenes Modul, eng angebunden an den Adminbereich. Grober Ablauf:

1. Kontoauszug als CSV einlesen (`/admin/buchhaltung/konto/upload`)
2. Belege kommen aus Mailkonten und Händlerportalen („Quellen") oder per Upload
3. Das System schlägt Zuordnungen vor, lernt aus Bestätigungen (`gelernt`, `regeln`)
4. Offene Fälle: Beleg anfordern, als „kein Beleg" markieren oder überspringen
5. Monat abschließen, Export als ZIP für die Weitergabe

## 7. Kundenbestellungen aus dem Webshop

Die Webseite `opapeters.de` schickt Vorgänge an `POST /api/webshop-bestellung`.
Der Rumpf wird mit HMAC-SHA256 und `WEBSHOP_SECRET` unterschrieben
(Kopfzeile `X-OP-Signatur`); ohne gültige Signatur nimmt das System nichts an.

Drei Quellen werden unterschieden:

| Quelle | Beschriftung | Nummernkreis | kommt von |
|---|---|---|---|
| `webshop` | Shop / Bestellung | – | WooCommerce |
| `reservierung` | Vitrine / Reservierung | `OPV-xxxxxx` | Beitragstyp `opr2_reservation` |
| `eistonne` | Eistonne / Anfrage | `OPE-xxxxxx` | Beitragstyp `opkw_eistonne` |

Dieselbe `fremd_id` wird aktualisiert statt doppelt angelegt, die Webseite darf
also gefahrlos wiederholen. Gelöschte Vorgänge stehen in `kb_geloescht` und
werden beim stündlichen Nachfassen nicht wieder eingeliefert.

Ausführliche Beschreibung: `docs/altbestand/README_KUNDENBESTELLUNGEN.md`

## 8. Mail und Push

**Mail** über SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM`), eingerichtet mit `mail_einrichten.sh`:

- Tagesmail: eine Zusammenfassung täglich um 6 Uhr mit den Bestellungen des
  Vortags – ausdrücklich **nicht** eine Mail pro Bestellung
- Monatsauswertung der Arbeitszeit an `time_export_email`
- Bestell-PDF, wenn eingerichtet
- Testmail im Adminbereich

**Push-Nachrichten** auf das Handy über Web-Push (`PUSH_VAPID_PUBLIC_KEY`,
`PUSH_VAPID_PRIVATE_KEY`, `PUSH_CONTACT_EMAIL`) bei neuen Bestellungen, neuen
Zeiteinträgen und neuen Kundenbestellungen. Ein Antippen führt direkt zum
Vorgang.

## 9. Umgebungsvariablen

| Variable | Zweck |
|---|---|
| `DATA_DIR` | Datenverzeichnis, auf dem Server `/var/lib/opa-peters` |
| `HOST`, `PORT` | Adresse des Dienstes |
| `ADMIN_PIN` | Vorgabe-PIN für die Verwaltung |
| `APP_SECRET` | Schlüssel für die Sitzungs-Cookies |
| `BUYER_PIN_*` | PINs der Einkäufergruppen |
| `CENTRAL_EMAIL` | Adresse der Zentrale |
| `PUBLIC_BASE_URL` | öffentliche Adresse, für Links in Mails und Push |
| `SMTP_*` | Mailversand |
| `PUSH_VAPID_*`, `PUSH_CONTACT_EMAIL` | Push-Nachrichten |
| `WEBSHOP_SECRET` | Signatur der Webshop-Schnittstelle |
| `COCKPIT_API_TOKEN` | Schutz der Produktionsauftrags-Schnittstelle |
| `VERCEL`, `VERCEL_ENV` | werden von Vercel selbst gesetzt, nur Testbetrieb |

Alle Werte stehen auf dem Server in der systemd-Unit, nicht im Repository.

## 10. Zusätzliche Pakete

`reportlab` (PDF), `openpyxl` (Excel), `pywebpush` (Push), `pypdf` und
`pypdfium2` (PDF lesen und darstellen), `cryptography` (Signaturen),
`xlrd` (alte Excel-Dateien).

## 11. Betrieb und Einspielen

- Dienst: `opa-peters` (systemd), Code `/opt/opa-peters/app`, Daten `/var/lib/opa-peters`
- Einspielen: `./update.sh` – legt eine Sicherung an, holt den neuen Stand,
  installiert Pakete, prüft mit `py_compile`, startet neu und **setzt bei einem
  Fehler selbst auf den alten Stand zurück**
- Zurücksetzen von Hand: `./update.sh zurueck`
- Das Skript bricht ab, wenn auf dem Server ungesicherte Änderungen liegen

## 12. Vercel

Die Dateien `vercel.json`, `pyproject.toml` und `api/index.py` sind nur für
einen Testbetrieb gedacht. Dort liegen Datenbank und Dateien in `/tmp` und sind
**nicht dauerhaft**. Der Produktivbetrieb läuft ausschließlich auf dem eigenen
Server.

## 13. Bekannte Schwachstellen

Festgehalten, damit sie bei der Weiterentwicklung berücksichtigt werden:

1. **`app.py` ist mit über 12.000 Zeilen zu groß.** Alles in einer Datei:
   Seitenaufbau, Datenbankzugriff, Mailversand, PDF-Erzeugung.
2. **HTML steht mitten im Python-Code.** Änderungen am Aussehen bedeuten
   Änderungen am Programm; es gibt keine getrennten Vorlagen.
3. **Kein automatischer Test.** Geprüft wird bisher, ob das Programm startet,
   und von Hand im Browser.
4. **Die Oberfläche ist unübersichtlich geworden** – Bestellseite,
   Verwaltungsbereich und Zeiterfassung sind über die Zeit gewachsen.
5. **Keine durchgehende Protokollierung**, wer was wann geändert hat.
6. **Entfernte Funktion:** Tagesabschluss und Kassenabschluss wurden im
   November 2026 entfernt, weil sie nicht zuverlässig liefen. Ein Neuaufbau ist
   vorgesehen, die Anbindung an das Lightspeed-Kassensystem ist dabei zu klären.

---

*Wird bei jeder technischen Änderung nachgeführt. Zuletzt: 8. Dezember 2026.*
