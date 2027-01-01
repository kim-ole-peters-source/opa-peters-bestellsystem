# Architektur – Ist und Ziel

**Stand:** 8. Dezember 2026, nachgeführt nach AP02 · Ausgangserhebung am Commit `e37cbbe` (07.12.2026)

> **Was AP02 geändert hat** – die folgenden Abschnitte beschreiben den
> Ausgangszustand. Was im Branch `ap02-fundament` inzwischen anders ist, steht
> jeweils als eingerückter Hinweis darunter und zusammengefasst in
> Abschnitt 19.
**Grundlage:** eigene Code- und Datenbankanalyse im Rahmen von AP01

Diese Datei beschreibt zuerst das System, **wie es heute tatsächlich ist**, dann
die vorgeschlagene Zielarchitektur, die Migrationsreihenfolge und den
Sicherungs- und Wiederherstellungsplan.

> **Korrektur gegenüber der ersten Fassung dieser Datei (08.12.2026 vormittags):**
> Dort stand, alle rund 40 Tabellen lägen in einer Datenbank. Das ist falsch.
> Es sind **zwei getrennte Datenbankdateien** – siehe Abschnitt 3. Die erste
> Fassung war aus dem Code gelesen, aber nicht durch einen Programmstart
> überprüft.

---

# TEIL 1 – IST-ZUSTAND

## 1. Überblick in einfachen Worten

Das System ist ein Python-Programm, das seinen Webserver selbst mitbringt. Es
erzeugt alle Seiten direkt als HTML und speichert alles in zwei
Datenbankdateien. Es gibt kein Framework und keinen Übersetzungsschritt – die
Dateien im Repository sind genau die, die auf dem Server laufen.

Vorteil: überschaubar, wenig Verstecktes. Nachteil: die Hauptdatei ist sehr
groß geworden, und der Server arbeitet Anfragen **nacheinander** ab (Abschnitt 9).

```
Browser (Handy, iPad, Standort-Tablet, PC)
        │  HTTPS
        ▼
   vorgeschalteter Webserver  →  Python-Programm (app.py, HTTPServer)
                                        │
          ┌─────────────────────────────┼──────────────────────────┐
          ▼                             ▼                          ▼
   bestellsystem.db            buchhaltung/buchhaltung.db     Dateien
   21 Tabellen                 19 Tabellen                    PDF, Bilder,
   Bestellen, Zeit,            Belege, Kontoauszüge,          Exporte,
   Inventur, Rezepte,          Lieferanten, Regeln            settings.json,
   Cockpit, Kundenbest.                                       zugang.key
                                  alles unter /var/lib/opa-peters
```

Außerdem angebunden:

- **WordPress auf `opapeters.de`** schickt Bestellungen, Reservierungen und
  Eistonnen-Anfragen an eine signierte Schnittstelle
- **STRATO-Mailkonten** für Versand (SMTP) und Belegabholung (IMAP)
- **Web-Push** auf die Handys

## 1a. Suche (seit 16.12.2026)
Ein Regelwerk, zwei Fassungen: `suchhilfe.py` (Server, SQL-Funktion `op_passt`) und `static/suche.js` (Browser, `opSuche.auswahl`); Globale Suche über `suche_global.py`. Standard für neue Module: `docs/SUCHE.md`.

## 1b. Navigation und Bedienung (seit 16.12.2026)
Alle Menüs der Verwaltung stammen aus `navigation.py` (seit 29.12.2026 vier feste Knöpfe und „Mehr“, je Bereich mit Unterpunkten); `app.py` ruft sie über `nav8` und prüft je Menüpunkt weiterhin Rechte (`nav_erlaubt`). Die Startseite baut `startseite.py` (nur lesend; Standort- und Unternehmensfilter über `kundenbestellungen._db()`). Standortgeräte nutzen `standort_kacheln_html` und `standort_untenleiste_html`. Clientseitiger Formularschutz in `static/bedienung.js`. Keine Datenbankänderung. Einzelheiten: `docs/UX_KONZEPT.md`.

## 2. Dateien im Repository

| Datei / Ordner | Zeilen | Aufgabe |
|---|---:|---|
| `app.py` | 12.721 | Hauptprogramm: Webserver, alle Seiten, Bestellwesen, Standorte, Zeiterfassung, Inventur, Kalkulation, Rezepte, Cockpit, Einkauf, Preisliste, Mailversand, Push |
| `buchhaltung.py` | 2.494 | Buchhaltung: Kontoauszüge, Belege, Zuordnung, Lieferanten, Mailabholung, Portalabholung, Export |
| `kundenbestellungen.py` | 1.211 | Webshop-Vorgänge, Reservierungen, Eistonnen-Anfragen, Abholkalender |
| `static/style.css` | 3.421 | Gesamtes Aussehen |
| `static/app.js` | 1.190 | Oberfläche Bestellbereich und Admin |
| `static/verwaltung.js` | 359 | Verwaltungsbereich |
| `static/suche.js` | 302 | Produktsuche |
| `static/shop.js` | 128 | Bestellansicht |
| `static/service-worker.js` | 82 | App-Verhalten am Handy, Cache-Kennung (aktuell `v83-rezepte`) |
| `static/fonts/`, `static/icons/` | – | Montserrat, Barlow Condensed, Logos |
| `api/index.py` | 15 | Einstiegspunkt nur für Vercel-Testbetrieb |
| `update.sh` | – | Einspielen mit Sicherung, Prüfung und automatischem Zurücksetzen |
| `migrate_warengruppen.py` | – | einmalige Umstellung der Warengruppen |
| `mail_einrichten.sh` | – | Einrichtungshilfe für den Mailversand |
| `requirements.txt` | – | reportlab, openpyxl, pywebpush, pypdf, cryptography, xlrd, pypdfium2 |
| `datenbank.py` | 285 | **AP02**: Verbindungen, WAL, Transaktionen, Versionsnummer, konsistentes Kopieren |
| `sicherheit.py` | 886 | **AP02**: Sitzungen, PBKDF2, CSRF, Fehlversuche, Zwei-Faktor, Geräte, Rollen, Protokoll |
| `sicherung.py` | 615 | **AP02**: Datensicherung, Wiederherstellung, Historie |
| `mandanten.py` | 376 | **AP02**: Unternehmen und Zuordnung |
| `verwaltung_sicherheit.py` | 532 | **AP02**: die neuen Verwaltungsseiten |
| `testumgebung.sh` | 221 | **AP02**: geschützte Testinstanz auf dem Server |
| `vercel.json`, `pyproject.toml` | – | nur Vercel-Testbetrieb |

**Gesamtumfang:** 21.908 Zeilen Programm und Gestaltung, 169 Adressen
(130 in der Verwaltung, 2 Schnittstellen, 37 übrige), 40 Datenbanktabellen.
Damit ist die Angabe „etwa 40 Tabellen" aus dem Masterauftrag (AP01-2)
bestätigt – mit der Ergänzung, dass sie auf zwei Datenbanken verteilt sind.

## 3. Datenhaltung

Alles Veränderliche liegt unter `DATA_DIR`, auf dem Server
`/var/lib/opa-peters`:

| Pfad | Inhalt |
|---|---|
| `bestellsystem.db` | Hauptdatenbank, 21 Tabellen |
| `buchhaltung/buchhaltung.db` | Buchhaltungsdatenbank, 19 Tabellen |
| `buchhaltung/zugang.key` | Schlüssel für die verschlüsselten Portal-Zugangsdaten |
| `buchhaltung/archiv/`, `buchhaltung/export/`, `buchhaltung/uebersprungen/` | Belege, Monatsexporte, zurückgestellte Dokumente |
| `settings.json` | Standorte samt Zugangspasswörtern, Mailadressen, Mitarbeiter samt Stundenlohn, Admin-PIN als Hash |
| `uploads/`, `order_images/`, `orders/` | hochgeladene Dateien, Bestellbilder, Bestell-PDFs |
| `time_exports/`, `importe/` | Monatsauswertungen, Importvorgänge |
| `sicherungen/` | automatische Sicherungen aus `update.sh`, 20 Stände |

Weder Datenbanken noch `settings.json` liegen im Repository (`.gitignore`).
**Das schützt sie aber nicht** vor Migrationen, fehlerhaften Schreibvorgängen
oder `update.sh` – siehe Masterauftrag A2 und Abschnitt 12 unten.

### Tabellen in `bestellsystem.db` (21)

**Sortiment und Bestellwesen**

| Tabelle | Inhalt |
|---|---|
| `products` | Produkte: Name, Gebinde, Kategorie, Bezugsquelle, Sichtbarkeit je Standort; nachgerüstet: Artikelnummer, Einkaufspreis, Inhaltsmenge, Inhaltseinheit, Preisstand |
| `categories` | Kategorien mit Löschmarkierung statt hartem Löschen |
| `stamm_lieferanten`, `einkaufspreis_historie`, `stamm_vorschlaege`, `stamm_migration` (AP04) | Lieferanten und Produktionsstellen je Unternehmen; unveränderlicher Preisverlauf; Prüf-/Zuordnungsvorschläge; Übernahmeprotokoll |
| `produkt_haendler` | je Händler Artikelnummer, Einkaufspreis, Gebinde-Inhalt, Preisstand |
| `orders` | Bestellköpfe: Nummer, Standort, Besteller, Notiz, Status |
| `order_items` | Bestellpositionen mit Einzelstatus |
| `cart_drafts` | noch nicht abgeschickte Warenkörbe |
| `pdf_files` | erzeugte PDF-Dateien |

**Zeiterfassung**: `time_entries`, `time_export_logs`
**Inventur**: `inventuren`, `inventur_posten`, `inventur_meldungen`
**Cockpit**: `cockpit_item_states`, `cockpit_messages`, `push_subscriptions`
**Kalkulation**: `rezepte`, `rezept_zutaten` (mit `product_id` bereits am Artikel verknüpft)
**Kundenbestellungen**: `kb_bestellungen`, `kb_posten`, `kb_dokumente`, `kb_geloescht`

### Tabellen in `buchhaltung/buchhaltung.db` (19)

`buchungen` (Kontoauszugszeilen), `belege`, `zuordnung`, `positionen`,
`positionen_gelesen`, `konten`, `lieferanten`, `quellen`, `quellen_gesehen`,
`quellen_versuche`, `regeln`, `gelernt`, `importe`, `monate`, `anforderungen`,
`uebersprungen`, `abhol_protokoll`, `protokoll`, `einstellungen`

## 4. Bereiche und Adressen

**Für Mitarbeiter:** Anmeldung und Standortauswahl (`/login`, `/choose`),
Bestellen (`/order`, `/orders/…`, `/cart-draft`), Zeiterfassung (`/time`),
Inventur (`/inventur…`), Cockpit (`/cockpit…`), Nachrichten (`/messages…`),
App-Verhalten und Push (`/manifest.json`, `/push/…`)

**Verwaltung (130 Adressen):** Produkte und Kategorien, Produktimport,
Preislisten, Bestellungen, Einkaufsliste, Standorte, Mitarbeiter und
Arbeitszeiten, Inventuren, Kalkulation, Rezepte, Aufgaben und Aufträge,
Kundenbestellungen, Buchhaltung (über 40 Adressen), Nachrichten, Einstellungen,
Sicherung

**Schnittstellen:** `POST /api/webshop-bestellung` (HMAC-SHA256 mit
`WEBSHOP_SECRET`, Kopfzeile `X-OP-Signatur`), `POST /api/production-job`
(`COCKPIT_API_TOKEN`)

## 5. Zugänge und Rollen heute

Zwei Wege hinein:

1. **Standort-Anmeldung** – je Standort ein Passwort, **im Klartext** in
   `settings.json`, verglichen mit `==`
2. **Admin-Anmeldung** – eine einzige PIN für alle, gespeichert als
   SHA-256-Hash mit festem Zusatz, ohne Salz je Benutzer und ohne
   Rechenverzögerung

Rollen je Standort: `standard` (Standort), `b2b` (B2B Kunde), `order_only`
(Nur Bestellungen), `time_only` (Nur Zeiterfassung), `manager`
(Filialleitung). Dazu Einkaufs-PINs für vier Einkäufergruppen.

Sitzung über ein Cookie, unterschrieben mit `APP_SECRET`. Das Admin-Cookie ist
ein **fester Wert**: HMAC über das Wort `admin`. Es ändert sich nie, läuft nicht
ab und lässt sich einzeln nicht widerrufen (nachgewiesen, Prüfung A6 im
Testprotokoll).

Es gibt **keine** persönlichen Admin-Konten, keine Zwei-Faktor-Anmeldung, keine
Geräteverwaltung und kein Audit-Protokoll außerhalb der Buchhaltung.

## 6. Mandantenfähigkeit heute

**Nicht vorhanden.** Keine Tabelle führt eine Unternehmenskennung. Standorte
sind die einzige Trennachse, und sie liegen in `settings.json`, nicht in der
Datenbank. Für AP02 heißt das: Mandantenfähigkeit wird vollständig neu gebaut,
und die heutigen Daten müssen nachträglich einem Unternehmen zugeordnet werden.

## 7. Mail, Push und Hintergrundprozesse

**Mail** über SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM`): Tageszusammenfassung der Bestellungen um 6 Uhr, Monatsauswertung
der Arbeitszeit, Bestell-PDF, Monatserinnerung der Buchhaltung, Testmail.

**Belegabholung** über IMAP aus den Mailkonten und über HTTP aus
Händlerportalen; Portal-Zugangsdaten mit Fernet verschlüsselt, Schlüssel in
`buchhaltung/zugang.key`.

**Push** über Web-Push (`PUSH_VAPID_*`, `PUSH_CONTACT_EMAIL`) bei neuen
Bestellungen, Zeiteinträgen, Kundenbestellungen und fertig gemeldeten Inventuren.

**Hintergrundprozesse** laufen als Nebenläufe im Programm selbst, nicht als
eigene Dienste:

| Prozess | Art |
|---|---|
| Tagesmail-Uhr | Dauerschleife, prüft alle 5 Minuten (`app.py:3193`) |
| Buchhaltungsabgleich | einmalig beim Programmstart (`app.py:12707`) |
| Push-Versand | je Ereignis ein kurzer Nebenlauf |

Es gibt **keinen** Cron-Dienst und keine Warteschlange. Wird das Programm neu
gestartet, beginnt die Tagesmail-Uhr von vorn.

## 8. WordPress-Anbindung

Die Webseite schickt Vorgänge an `POST /api/webshop-bestellung`. Der Rumpf wird
mit HMAC-SHA256 und `WEBSHOP_SECRET` unterschrieben; ohne gültige Signatur
nimmt das System nichts an (nachgewiesen, Prüfungen X1 und X2).

| Quelle | Beschriftung | Nummernkreis | kommt von |
|---|---|---|---|
| `webshop` | Shop / Bestellung | – | WooCommerce |
| `reservierung` | Vitrine / Reservierung | `OPV-xxxxxx` | Beitragstyp `opr2_reservation` |
| `eistonne` | Eistonne / Anfrage | `OPE-xxxxxx` | Beitragstyp `opkw_eistonne` |

Dieselbe `fremd_id` aktualisiert den Vorgang statt ihn doppelt anzulegen; die
Webseite darf gefahrlos wiederholen. Gelöschtes steht in `kb_geloescht` und
wird beim stündlichen Nachfassen nicht wieder eingeliefert. PDFs bis 4 MB
werden mitgenommen.

Die WordPress-Seite selbst war **nicht prüfbar** – kein Zugang (siehe
`AP01_BESTANDSAUFNAHME.md`, Z3).

## 9. Mehrbenutzerbetrieb – der wichtigste technische Befund

Das Programm startet mit `HTTPServer` (`app.py:12717`), nicht mit
`ThreadingHTTPServer`. **Anfragen werden nacheinander abgearbeitet.** Solange
eine Anfrage läuft, warten alle anderen Nutzer.

Das ist aus dem Code ablesbar und dokumentiertes Verhalten von Python.

**Was es bedeutet und was nicht.** Schnelle Seiten leiden kaum: mit 12
getrennten Lastprozessen gemessen, steigt eine Seitenladung im alten Stand nur
von 1,7 ms auf 3,7 ms (T-2026-12-08-09). Der Schaden entsteht bei **langen**
Vorgängen: die Belegabholung wartet je Postfachverbindung bis zu 40 Sekunden,
ein Monatsexport baut ZIP-Dateien, ein Sammel-PDF rechnet. Solange so ein
Vorgang läuft, kommt kein anderer Nutzer dran – die Kasse am Standort bleibt
stehen.

> **Korrektur.** Hier standen zuerst 106 ms im Mittel und 1.031 ms im
> schlechtesten Fall. Diese Werte sind verworfen: der Messaufbau lief mit 40
> Fäden in einem Python-Prozess und hat sich selbst ausgebremst. Siehe
> `TESTPROTOKOLL.md`, T-2026-12-08-04 und -09.

Dazu passend: Beide Datenbanken laufen im Modus `delete`, nicht `WAL`. In
diesem Modus sperrt ein Schreibvorgang die ganze Datei; Lesen und Schreiben
gleichzeitig ist nicht möglich. Es gibt keine `busy_timeout`-Einstellung, nur
`timeout=15` bzw. `timeout=30` beim Verbindungsaufbau.

> **Mit AP02 umgestellt.** `ThreadingHTTPServer` statt `HTTPServer`, WAL und
> `busy_timeout` auf beiden Datenbanken, eine Verbindung je Anfrage.
> Schreibvorgänge laufen weiterhin nacheinander, weil viele davon die
> Einstellungsdatei lesen, ändern und zurückschreiben.
>
> Der Nutzen ist **noch nicht gemessen**: bei schnellen Seiten bringt die
> Umstellung keinen Vorteil (T-2026-12-08-09), und ein langer Vorgang ließ
> sich auf einer leeren Testinstanz nicht erzeugen. Belegt ist nur, dass die
> blockierende Eigenschaft beseitigt ist. Die Messung mit echten Datenmengen
> steht aus (Z5).

## 10. Migrationen heute

Vorbildlich gelöst: `add_column_if_missing()` prüft mit `PRAGMA table_info`,
ob eine Spalte existiert, und ergänzt sie nur dann. Tabellen entstehen mit
`CREATE TABLE IF NOT EXISTS`. Alles richtet sich beim Programmstart selbst ein,
mehrfaches Starten schadet nicht.

Was fehlt: eine **Versionsnummer** des Datenbankstands. Es ist nicht ablesbar,
welcher Migrationsschritt schon gelaufen ist, und es gibt keinen Weg zurück.
Außerdem laufen die Migrationen nicht in einer gemeinsamen Transaktion – bricht
der Start in der Mitte ab, ist die Hälfte angelegt.

> **Mit AP02 behoben.** `datenbank.version()` liest `PRAGMA user_version`,
> `datenbank.schritt()` führt einen Strukturschritt genau einmal und in einer
> Transaktion aus. Bricht er ab, bleibt der alte Stand – geprüft in
> T-2026-12-08-06.

## 11. Sicherheit – Ist-Stand

**Gut gelöst**

- Datenbankabfragen fast durchgehend mit Platzhaltern; die wenigen
  Stellen mit zusammengesetztem SQL setzen nur intern erzeugte Spaltennamen
  und Platzhalterlisten ein, Werte bleiben gebunden (stichprobenartig geprüft)
- HTML wird mit `html.escape` ausgegeben
- Dateiausgabe mit `basename`, `realpath` und `commonpath` – Pfad-Ausbruch
  abgewehrt (nachgewiesen, Prüfung X4)
- Größenbegrenzungen für Formulare, Bilder, Importe und Push-Anmeldungen
- Beide Schnittstellen nach außen sind signiert bzw. mit Token geschützt
  (nachgewiesen, X1–X3)
- Verwaltungsseiten sind ohne Anmeldung gesperrt (nachgewiesen, S1–S3)
- Portal-Zugangsdaten verschlüsselt

**Befunde** – ausführlich in `AP01_BESTANDSAUFNAHME.md`, Abschnitt 7:
Standortpasswörter im Klartext, schwaches PIN-Hashverfahren, festes
Admin-Cookie ohne Ablauf und Widerruf, fehlendes `Secure`-Kennzeichen, kein
CSRF-Schutz, keine Begrenzung der Fehlversuche, Verschlüsselungsschlüssel neben
den verschlüsselten Daten, Gehaltsdaten im Klartext in `settings.json`.

## 12. Betrieb, Sicherung und Einspielen – Ist-Stand

- Dienst `opa-peters` (systemd), Code `/opt/opa-peters/app`, Daten
  `/var/lib/opa-peters`
- `./update.sh` legt eine Sicherung an, bricht bei ungesicherten Änderungen auf
  dem Server ab, holt den neuen Stand, installiert Pakete, prüft mit
  `py_compile`, startet neu und **setzt bei einem Fehler selbst zurück**
- `./update.sh zurueck` nimmt den letzten Schritt zurück
- Sicherung im Adminbereich: `/admin/backup` lädt die kompletten Daten als ZIP

**Lücken**

1. Die Sicherung wird nur beim Einspielen angelegt – **nicht täglich**. Zwischen
   zwei Einspielungen können Wochen liegen.
2. Die Sicherungen liegen auf demselben Server. Bei Serververlust sind Daten
   und Sicherung gleichzeitig weg.
3. `cp` auf eine laufende SQLite-Datei kann einen Zwischenstand erwischen.
   Konsistent wäre `VACUUM INTO` oder die Sicherungs-Schnittstelle von SQLite.
4. Keine Verschlüsselung der Sicherungen.
5. Die Wiederherstellung ist nie geprüft worden.
6. `pyproject.toml` nennt nur zwei der sieben Pakete aus `requirements.txt` –
   für den Vercel-Testbetrieb unvollständig.

## 13. Vercel

`vercel.json`, `pyproject.toml` und `api/index.py` sind nur für Testbetrieb.
Dort liegen Datenbank und Dateien in `/tmp` und sind **nicht dauerhaft**. Der
Produktivbetrieb läuft ausschließlich auf dem eigenen Server.

---

# TEIL 2 – ZIELARCHITEKTUR

## 14. Leitgedanke

**Umbau statt Neubau.** Die Zentrale entsteht aus dem heutigen System, indem
drei Dinge eingezogen werden, die heute fehlen: eine Mandantenschicht, eine
echte Rechteprüfung an jeder Abfrage und ein tragfähiger Mehrbenutzerbetrieb.
Alles andere wächst an den vorhandenen Modulen weiter.

Die Entscheidung über Datenbank und Hosting fällt laut Masterauftrag
(Abschnitt D) erst nach AP01. Die folgenden Vorschläge sind begründete
Empfehlungen, keine beschlossenen Festlegungen.

## 15. Vorgeschlagene Zielstruktur

```
                        ┌──────────────────────────────┐
   WordPress            │  Zugang und Sitzung          │
   opapeters.de  ─────► │  persönliche Konten, 2FA,    │
   (signiert)           │  Rollen, Geräte, Audit       │
                        └──────────────┬───────────────┘
                                       │ jede Abfrage
                        ┌──────────────▼───────────────┐
   STRATO-Mail  ◄─────► │  Mandantenschicht            │
   IMAP/SMTP            │  unternehmen_id an ALLEM     │
                        └──────────────┬───────────────┘
                                       │
   ┌────────┬────────┬────────┬────────┼────────┬────────┬────────┐
   ▼        ▼        ▼        ▼        ▼        ▼        ▼        ▼
Artikel  Interne  Kunden-  Produk-  Rezeptur Buchhal- Personal  Suche &
Stamm    Bestell. aufträge tion &   Kalkul.  tung     Zeit      Meldungen
(AP04)   (AP05)   (AP07)   Kalender (AP09)   (AP10)   (AP11)    (AP12)
                           (AP08)
   └────────┴────────┴────────┴────────┬───────┴────────┴────────┘
                                       ▼
                  gemeinsame Grundlagen (einmal, nicht dreimal)
          Dokumentenablage · Mailanbindung · Einheiten · Protokoll
```

## 16. Empfehlungen im Einzelnen

### 16.1 Mandantenschicht (AP02)

Eine Spalte `unternehmen_id` an jeder Datentabelle, gesetzt an **einer**
zentralen Stelle beim Datenbankzugriff – nicht in 169 Seitenfunktionen
einzeln. Jede Abfrage bekommt die Einschränkung automatisch; eine Abfrage ohne
Mandantenbezug muss ausdrücklich als solche gekennzeichnet werden. Das ist der
einzige Weg, bei dem ein vergessener Filter auffällt, statt Daten zu zeigen.

Standorte und Mitarbeiter wandern aus `settings.json` in die Datenbank, damit
sie einem Unternehmen gehören können und nicht mehr als Klartext in einer Datei
liegen.

### 16.2 Mehrbenutzerbetrieb

Drei Schritte, in dieser Reihenfolge, jeder einzeln messbar:

1. **`ThreadingHTTPServer` statt `HTTPServer`.** Eine Zeile. Ab dann blockiert
   eine langsame Anfrage die anderen nicht mehr. Voraussetzung: die
   Datenbankverbindungen müssen pro Anfrage angelegt werden – das ist durch
   `db()` heute schon der Fall.
2. **`PRAGMA journal_mode=WAL` und `busy_timeout`** auf beiden Datenbanken.
   Lesen und Schreiben gleichzeitig wird möglich. WAL ist eine
   Einstellung der Datei, bleibt gesetzt und ist umkehrbar.
3. **Lange Arbeiten aus der Anfrage heraus**, in eine Warteschlange mit
   Fortschrittsanzeige: Belegabholung, Monatsexport, große PDFs. Der Nutzer
   bekommt sofort eine Antwort.

Erst wenn das nicht reicht, ist ein Wechsel der Datenbank das Thema. Für die zu
erwartende Last – zwei bis drei Unternehmen, eine Handvoll Standorte,
Standort-Tablets, ein öffentlicher Shop – ist SQLite mit WAL nach heutiger
Einschätzung ausreichend und spart Betrieb, Kosten und Umbau. Diese Einschätzung
ist zu überprüfen, sobald die Last unter AP13 gemessen wird.

### 16.3 Die große Datei entflechten

`app.py` mit 12.721 Zeilen wird **nicht** in einem Zug zerlegt. Stattdessen
wächst bei jedem Paket das Neue von Anfang an in eigenen Dateien, und nur die
Teile, die das Paket ohnehin anfasst, ziehen mit um. Nach AP02 bis AP12 bleibt
von `app.py` die Verteilung der Adressen und der Rest, den niemand angefasst
hat. Reihenfolge und Umfang stehen in jedem Paket, nicht hier.

### 16.4 Gemeinsame Grundlagen

Vier Dinge werden einmal gebaut und von mehreren Paketen genutzt – sonst
entsteht genau die Doppelpflege, die G3 verbietet:

| Grundlage | gebaut in | genutzt von |
|---|---|---|
| Dokumentenablage (Original unverändert, Zuordnungshistorie, Deduplizierung) | AP07 | AP09, AP10 |
| Mailanbindung IMAP/SMTP je Mandant | AP07 | AP09, AP10, AP12 |
| Einheiten und Umrechnung, inklusive Dichte | AP04 | AP05, AP09 |
| Protokoll „wer, was, wann, vorher/nachher" | AP02 | AP07, AP09, AP11 |

### 16.5 Terminschnittstelle für AP06

Wie im Fahrplan beschrieben: eine Funktion „welche Abholtermine sind möglich?",
in AP06 mit den festen Standardwerten, in AP08 durch die konfigurierbare Logik
ersetzt. Der Shop bleibt unberührt.

## 17. Migrationsreihenfolge

Jeder Schritt ist für sich einsetzbar, rückrollbar und hinterlässt ein
lauffähiges System.

| Schritt | Inhalt | Art | Rückweg |
|---|---|---|---|
| M0 | Datenbank-Versionsnummer einführen (`PRAGMA user_version`), Migrationen in Transaktionen, Protokoll welcher Schritt lief | additiv | Spalte bleibt, schadet nicht |
| M1 | WAL und `busy_timeout` setzen | Einstellung | auf `delete` zurückstellen |
| M2 | Tabellen für Unternehmen, Benutzer, Rollen, Geräte, Sitzungen, Audit anlegen – zunächst **leer und ungenutzt** | additiv | Tabellen bleiben leer |
| M3 | `unternehmen_id` an allen Datentabellen ergänzen, Vorgabewert = Unternehmen 1 | additiv | Spalte ignorieren |
| M4 | Standorte und Mitarbeiter aus `settings.json` in die Datenbank übernehmen, `settings.json` bleibt zunächst als Kopie liegen | additiv | `settings.json` weiter nutzen |
| M5 | Mandantenprüfung aktivieren | Programm | abschalten |
| M6 | Zuordnung der Bestandsdaten zu den richtigen Unternehmen – **nur nach Bestätigung**, mit Stichproben und Zählvergleich | Daten | aus Sicherung, Stand M5 |
| M7 | Artikelstamm, Lieferanten und Preishistorie zusammenführen (AP04) | additiv, alte Spalten bleiben | alte Spalten weiterlesen |
| M8 | Die beiden Datenbanken zusammenführen oder dauerhaft getrennt lassen – Entscheidung erst in AP10, mit Begründung | zu entscheiden | – |

M6 ist der einzige Schritt, der Daten verändert statt ergänzt. Er bekommt eine
eigene Freigabe, eine eigene Sicherung und einen eigenen Zählvergleich vorher
und nachher.

## 18. Sicherungs- und Wiederherstellungsplan

**Was gesichert werden muss**

| Was | Wo | Besonderheit |
|---|---|---|
| `bestellsystem.db` | `/var/lib/opa-peters` | konsistent kopieren, nicht mit `cp` |
| `buchhaltung/buchhaltung.db` | ebenda | ebenso |
| `settings.json` | ebenda | enthält Klartextpasswörter und Löhne |
| `buchhaltung/zugang.key` | ebenda | **getrennt** aufbewahren, nicht im gleichen Paket |
| `uploads/`, `orders/`, `order_images/`, `buchhaltung/archiv/` | ebenda | Belege unterliegen gesetzlichen Aufbewahrungsfristen |
| Umgebungsvariablen des Dienstes | systemd-Unit | enthalten alle Geheimnisse |

**Vorgeschlagenes Verfahren (AP02)**

1. Täglich automatisch, nachts: beide Datenbanken mit `VACUUM INTO` konsistent
   herausschreiben, Dateien dazupacken, verschlüsseltes Paket erzeugen
2. Aufbewahrung 30 tägliche und 12 monatliche Stände, konfigurierbar. Diese
   Fristen ersetzen **keine** gesetzlichen Belegaufbewahrungsfristen.
3. Zusätzlich an einen zweiten Ort außerhalb des Servers. Anbieter und Kosten
   erst nach Freigabe.
4. Der Schlüssel des Sicherungspakets liegt nicht beim Paket, sondern beim
   Betreiber
5. Manuelles Vollbackup per Knopfdruck, verschlüsselter Download
6. Sicherungshistorie mit Warnung, wenn eine Sicherung fehlschlägt

**Wiederherstellung**

1. Nur in eine geschützte Umgebung, nie direkt über den Produktivstand
2. Nach dem Einlesen Zählvergleich: Bestellungen, Bestellpositionen,
   Arbeitszeiten, Inventurposten, Rezepte, Belege, Buchungen, Kundenbestellungen
3. Stichproben in jedem Bereich
4. Erst dann Übernahme, mit erneuter Sicherheitsbestätigung
5. **Nie** eine alte Sicherung blind über neuere Daten spielen. Was seit der
   Sicherung entstanden ist, wird getrennt gesichert und nachgetragen
   (AP13-8).
6. Vierteljährlicher Probedurchlauf, Ergebnis ins Testprotokoll

**Heute gilt:** Es gibt noch keine getestete Wiederherstellung. Solange das so
ist, ist jede produktive Änderung mit erhöhtem Risiko verbunden – das ist der
erste Punkt, den AP02 beseitigt.

---

---

# TEIL 3 – WAS AP02 GEÄNDERT HAT

## 19. Stand nach AP02 (Branch `ap02-fundament`)

### Neue Aufteilung

`app.py` bleibt der Verteiler der Adressen. Alles Neue liegt daneben:

```
app.py  (Verteiler, Seiten der Altbereiche)
  ├── datenbank.py             Verbindungen, WAL, Transaktionen, Migrationen
  ├── sicherheit.py            Zugang: Sitzungen, PINs, CSRF, 2FA, Geräte, Rollen, Protokoll
  ├── mandanten.py             Unternehmen und Zuordnung
  ├── sicherung.py             Datensicherung und Wiederherstellung
  ├── verwaltung_sicherheit.py die neuen Verwaltungsseiten
  ├── buchhaltung.py           unverändert
  └── kundenbestellungen.py    unverändert
```

### Neue Tabellen in `bestellsystem.db`

| Tabelle | Inhalt |
|---|---|
| `unternehmen` | Unternehmen mit Name, Kurzname, Design, Einstellungen |
| `unternehmen_standorte` | welcher Standort zu welchem Unternehmen gehört |
| `sich_benutzer` | persönliche Konten: E-Mail, Name, Passwort (PBKDF2), Zwei-Faktor |
| `sich_benutzer_rollen` | Rolle je Benutzer und Unternehmen, mit Abweichungen |
| `sich_sitzungen` | jede Anmeldung, mit Ablauf, Widerruf und Gerät |
| `sich_geraete` | Standort-Tablets und vertrauenswürdige Geräte |
| `sich_versuche` | Fehlversuche, Grundlage der Bremse |
| `sich_codes` | Wiederherstellungscodes, gehasht |
| `sich_protokoll` | wer hat was wann geändert, mit Vorher und Nachher |

Dazu die Spalte `unternehmen_id` an 21 Tabellen in `bestellsystem.db` und 18 in
`buchhaltung.db`, jeweils mit Index. Alles additiv.

### Zugang jetzt

| | vorher | nach AP02 |
|---|---|---|
| Admin | eine PIN für alle, SHA-256 ohne Salz | persönliche Konten mit PBKDF2, Rollen; die PIN bleibt als Notzugang und wird protokolliert |
| Standort | Passwort im Klartext in `settings.json`, Vergleich mit `==` | PBKDF2, Umstellung beim Start; ohne Passwort ist der Standort gesperrt |
| Sitzung | festes Cookie, kein Ablauf, kein Widerruf | Eintrag in der Datenbank, 12 Stunden, einzeln widerrufbar |
| Zweiter Schritt | – | Authenticator-App, Wiederherstellungscodes, vertrauenswürdige Geräte (30 Tage) |
| Fehlversuche | unbegrenzt | ab acht Versuchen zunehmende Wartezeit |
| CSRF | – | Merkmal in jedem POST-Formular, dazu Herkunftsprüfung |

### Datensicherung jetzt

| | vorher | nach AP02 |
|---|---|---|
| Wann | nur beim Einspielen | täglich automatisch, dazu manuell |
| Wie | `cp` auf die laufende Datei | `VACUUM INTO`, danach Integritätsprüfung |
| Umfang | zwei Dateien | beide Datenbanken, Einstellungen, Dokumente, Bilder, Namen der Umgebungsvariablen |
| Wo | derselbe Server | dazu ein zweiter Ort, über `SICHERUNG_EXTERN` |
| Verschlüsselung | keine | **Pflicht** für jedes Paket (scrypt + Fernet, `SICHERUNG_KENNWORT`), auch am zweiten Ort; ohne gültiges Kennwort keine Sicherung |
| Download | unverschlüsselt | verschlüsselt mit einem Kennwort des Betreibers |
| Wiederherstellung | nie geprüft | Rückspielen in ein Prüfverzeichnis mit Zählvergleich, im Adminbereich auf Knopfdruck |
| Schlüssel | lag neben den Daten | nie im Paket, getrennte Schlüsselsicherung |

### Mandantentrennung: Stand und Rest

Jede Datentabelle trägt ihr Unternehmen, jeder Schreibvorgang setzt es, und
das geltende Unternehmen kommt **allein aus der Sitzung** – nie aus einer
Adresse oder einem Formular. Die neuen Bereiche prüfen durchgehend.

Offen sind **213 Abfragen** in den Altmodulen, die noch nicht nach Unternehmen
filtern (`mandanten.offene_abfragen()`, sichtbar in der Verwaltung unter
Unternehmen). Solange nur ein Unternehmen besteht, kann daraus nichts
austreten. Das Anlegen eines zweiten Unternehmens ist deshalb im Programm
gesperrt, mit genau dieser Begründung auf der Seite. Die Zahl wird in AP03 bis
AP11 abgebaut, wenn die Module ohnehin angefasst werden.

### Testbetrieb

`TEST_MODUS=1` schaltet: Hinweisband in der Oberfläche, kein Mailversand (auch
nicht mit gesetzten SMTP-Daten), kein Push. `testumgebung.sh` richtet auf dem
Server einen zweiten Dienst mit eigenem Datenverzeichnis und eigenem Port ein,
nur über die Loopback-Adresse erreichbar, auf Basis desselben Repositorys –
keine zweite unabhängige Software.

### Migrationsschritte M0 bis M5 erledigt

| Schritt | Stand |
|---|---|
| M0 Versionsnummer, Transaktionen | **erledigt** |
| M1 WAL und Wartezeit | **erledigt** |
| M2 Tabellen für Benutzer, Rollen, Geräte, Sitzungen, Audit | **erledigt** |
| M3 `unternehmen_id` an allen Datentabellen | **erledigt** |
| M4 Standorte und Mitarbeiter aus `settings.json` in die Datenbank | **teilweise** – Standorte sind einem Unternehmen zugeordnet, liegen aber weiter in der Datei. Vollständig mit AP11, wenn die Mitarbeiterdaten folgen |
| M5 Mandantenprüfung aktiv | **teilweise** – in den neuen Bereichen aktiv, in den Altmodulen offen (213 Abfragen) |
| M6 Zuordnung der Bestandsdaten | **erledigt und bestätigt** – alles gehört OPA PETERS Eis (FB1) |
| M7 Artikelstamm zusammenführen | AP04 |
| M8 Datenbanken zusammenführen oder getrennt lassen | AP10 |

---

*Wird bei jeder technischen Änderung nachgeführt. Zuletzt: 8. Dezember 2026, nach AP02.*

---

## Teil 4 – Was die Nachbesserung zu AP02 geändert hat

### Sicherung

| Vorher | Nachher |
|---|---|
| Datenbanken und Dateien wurden nacheinander kopiert | Beides läuft unter derselben Schreibsperre, die auch die Formulare serialisiert – die Kopie ist in sich stimmig |
| Prüfung verglich Tabellenzeilen | 14 Kontrollen: beide Datenbanken, Zeilenzahlen, Einstellungen lesbar, Standorte mit verschlüsselten Passwörtern, kein Klartext, Dokumente/Bilder/Belegarchiv vollständig, Konten, Rollen, Unternehmen, Standortzuordnungen, Wiederherstellungscodes, alle Konten mit Passwort, Schlüssel **nicht** im Paket, Namensliste der Zugangskonfiguration |
| `update.sh` sicherte eine Datenbank mit `cp` | Beide Datenbanken mit `VACUUM INTO` |

### Testumgebung

| Vorher | Nachher |
|---|---|
| Arbeitskopie wurde aus `/opt/opa-peters/app` geklont, die Anleitung begann mit `git pull` im Produktivordner | Arbeitskopie wird direkt aus GitHub geklont; die Adresse wird aus den Einstellungen nur gelesen. Am Produktivstand wird nichts geändert |
| Anonymisierung war im Skript verstreut und deckte nur Passwörter und Löhne ab | Eigenes Werkzeug `anonymisieren.py`: Mustererkennung über alle Textspalten beider Datenbanken, Liste zu leerender Tabellen, Liste geheimer Spalten, Liste bewusst erhaltener Geschäftsspalten, anschließende Selbstprüfung mit Abbruch bei Resten |

### Rückrollen

Das Rückrollen setzt nur den Programmstand zurück, nie die Datenbank. Daraus
folgte ein Problem: der alte Programmstand kann die mit PBKDF2 verschlüsselten
Standort-Passwörter und die Verwaltungs-PIN nicht prüfen. Gelöst durch
`werkzeuge/zugaenge_zurueck.py`, das aus der Sicherung, die `update.sh`
unmittelbar vorher anlegt, **ausschließlich die Anmeldefelder**
zurückschreibt. Standorte, für die in der Sicherung kein Wert liegt, werden
namentlich gemeldet statt stillschweigend übergangen.

Für den zweiten Fall – das Einspielen einer alten Datenbank – gibt es
`werkzeuge/verlustvorschau.py`. Es vergleicht die Zeilenzahlen der
Geschäftstabellen zwischen Paket und laufendem Stand und nennt das Datum des
jeweils letzten Eintrags. Der Verlust ist damit vor der Entscheidung bekannt.

---

## Ergänzung: Herkunftsprüfung, Geheimnisse, Dateirechte (08.12.2026)

* **Herkunftsprüfung:** Vergleich der Herkunft (Origin/Referer) ausschließlich mit der konfigurierten `PUBLIC_BASE_URL`. Der Host-Kopf der Anfrage wird nicht ausgewertet. Andere Herkunft: immer abgewiesen. Eigene Herkunft: genügt. Keine Angabe: das sitzungsgebundene Formularmerkmal entscheidet. Ohne konfigurierte Adresse entscheidet nur das Merkmal.
* **`geheimnisse.py`:** gemeinsame Stärkeprüfung für Notfallzugang, Sicherungskennwort und Downloadkennwort.
* **Dateirechte:** `umask 077` beim Start, Dateien 0600, Ordner 0700.
* **CORS:** `Access-Control-Allow-Origin` nur für `/api/production-job`.

## AP03: Oberfläche

- `page()` in `app.py` baut den Rahmen: Verwaltung mit Seitenmenü (`admin_nav_html`), Kopfzeile (`admin_leiste`), Standortbereich mit eigener Kopfzeile (`standort_nav_html`). Menü auf dem Handy per reinem CSS (kein Skript).
- `static/design.css` überlagert `style.css` und lenkt die alten Farbvariablen auf die neuen um; Altseiten behalten damit ihr Verhalten.
- Das Unternehmen der laufenden Anfrage wird je Anfrage gesetzt (`unternehmen_jetzt()`), damit Abfragen darauf filtern können.


## AP04 – Stammdaten (Zielbild umgesetzt)

- **Eine Stelle für Preise:** `stammdaten.bezugszeile_speichern` ist der einzige Weg, einen Einkaufspreis zu ändern (auch für Kalkulationsseite, Preislisten-Import und das alte Produktformular). Sie prüft, schreibt den Verlauf und berechnet den wirksamen Preis in `products` neu (günstigster Preis je Kalkulationseinheit unter den vergleichbaren, aktiven Zeilen).
- **Einheiten:** Masse (g, kg), Volumen (ml, l), Stück, Gebinde (Karton u. a. mit Inhalt). Masse↔Volumen nur mit Dichte; Stück↔Gewicht ist ein Fehler. Dezimalrechnung, Rundung erst bei der Anzeige.
- **Übernahme:** `stammdaten.init` beim Start; Lieferanten nur bei gleichem normalisiertem Namen vereint, Ähnliches nur als Vorschlag; Verlauf beginnt mit dem letzten bekannten Stand (Herkunft `migration`).
- **Gleichzeitigkeit:** Bezugszeilen tragen einen Änderungszähler (`revision`); veraltete Formulare werden abgewiesen. Schreibvorgänge laufen serialisiert.
- **Mandanten:** alle neuen Tabellen mit `unternehmen_id`; Lieferantennamen eindeutig je Unternehmen.


## AP05 – Bestellwesen (12.12.2026)

- `bestellwesen.py`: Fachlogik (Berliner Kalendertag, PIN, Tagesmarkierung, Vorgangsnummer und Doppelschutz, Anlegen der Bestellung in EINER Transaktion, Quellen mit Schnappschuss je Position, Zusammenfassen mit Gebindeumrechnung über `stammdaten.umrechnen`, Einkaufslisten mit Kostenschätzung).
- `verwaltung_bestellungen.py`: Seiten und Aktionen (`/admin/bestellungen`, `/admin/einkauf`, Standortlisten und PDF, PIN-Verwaltung, Quelle ändern).
- Ablauf einer Bestellung: Vorgangsnummer bekannt? → Originalbestätigung. PIN → Person. Heute schon bestellt? → Nachfrage. Inhaltsvergleich (120 s). Transaktion mit eindeutigem Index `(unternehmen_id, vorgang_id)`.
- Bestellpositionen speichern Quelle, Bezugszeile und Gebindeinhalt zum Bestellzeitpunkt; spätere Preisänderungen verändern sie nicht, Kosten werden bei Anzeige mit aktuellen Preisen geschätzt.
- Keine automatischen Produktionsaufgaben und keine Rohstoffbedarfsrechnung (Test B15).


### AP05-Nachbesserung – Personenkennung
`mitarbeiter.py` ist die einzige Grundlage für Personenbezüge: `time_employees` (Einstellungen) trägt `id` und `unternehmen_id`; PINs, Bestellungen (`orders.mitarbeiter_id`) und Arbeitszeiten (`time_entries.mitarbeiter_id`) verweisen darauf. Neue personenbezogene Funktionen (AP07, AP11) müssen die Kennung speichern, nicht den Namen. Der Warenkorb-Zwischenspeicher liegt in `cart_drafts_v2 (unternehmen_id, location_id)`.


## AP06 – Onlineshop (12.12.2026)

- **Wo:** `termine.py` (reine Datumsfunktionen, auch für AP08), `onlineshop.py` (Daten, Preise, Reservierung, Bestellung, Schutz), `verwaltung_onlineshop.py` (Verwaltung), `shop_oeffentlich.py` (öffentliche Seiten und Schnittstellen `/api/shop/*`), `static/onlineshop.css|js`.
- **Daten:** Tabellen `shop_*` in der Hauptdatenbank, alle mit `unternehmen_id` (Produkte, Rabatte, Sperrtage, Einstellungen, Geräte, Bestellungen, Reservierungen). Geld in ganzen Cent.
- **Fluss einer Bestellung:** Browser → `/api/shop/marke` (Formularmarke) → `/api/shop/bestellen` (Prüfung der Marke, Grenzen, Preis, Termin, Geräte; ein Schreibvorgang in einer Transaktion `BEGIN IMMEDIATE` legt Bestellung und Reservierung an) → nach dem Speichern Weitergabe an `kundenbestellungen.aufnehmen` (idempotent über Quelle und Bestellnummer `OPS-…`). Schlägt die Weitergabe fehl, bleibt die Bestellung als „offen/fehler" erhalten, die Kundin sieht die Bestätigung erst nach dem Speichern, die Verwaltung wiederholt per Knopf oder Neustart-Wiederholung.
- **Vitrinen:** Gerät frei, wenn keine Reservierung (Status reserviert/blockiert) das Intervall ± 60 Minuten schneidet. Kein zweiter Buchungskalender: dieselbe Tabelle hält Kundenreservierungen und Handsperren.
- **Preise/Termine** werden bei jedem Aufruf neu berechnet; das Warenkorb-Gedächtnis des Browsers enthält nur Auswahl, keine Preise.
- **Öffentlicher Katalog:** zwischengespeichert, wird bei jeder Verwaltungsänderung geleert; ohne interne Felder.
- **Offen:** Mandantentrennung von `kb_*` (keine Unternehmensspalte); Abgleich mit dem WordPress-Reservierungs-Plugin.

## AP07 – Kunden- und Auftragsverwaltung

- `auftraege.py` erweitert die bestehenden `kb_*`-Tabellen (kein zweites System). `kundenbestellungen.py` filtert alle Abfragen nach `unternehmen_id` (Hook `UNTERNEHMEN`).
- `mailbasis.py` ist die gemeinsame Mailgrundlage (Bereiche `auftrag`/`buchhaltung` getrennt; AP09/AP10 nutzen sie). Anschlüsse: `SimuliertesPostfach` (Tests), `ImapSmtpPostfach` (nicht in der Praxis getestet). Seit 17.12.2026 (Zweig `mail-automatik`): Hintergrundfaden `mailbasis.automatik_starten` ruft das Kundenpostfach alle `OP_MAIL_ABRUF_MINUTEN` (Standard 15) ab, gesperrt gegen Doppelläufe, sendet nie. Welches Konto wofür (Zwecke `kunden_abruf`, `kunden_senden`, `rechnungen_abruf`) steht je Unternehmen in `mail_zuordnung` (nur Kontennamen); `mailbasis.postfach_fuer(zweck)` liefert das Postfach, ohne Eintrag wie früher das erste Konto. Seite: `verwaltung_mailkonten.py` (`/admin/mailkonten`). Mailarten: `mailbasis.AUSGANG` (Von/An) und `EINGANG` (Abholen); Server-Mails laufen über `app.mail_verschicken(art, msg)` / `versand_zugang(art)` (gewähltes Konto, sonst `mail.env`). Empfänger bleiben in `settings.json` (`order_email_to`, `time_export_email`) und in der Buchhaltung (`erinnerung_an`).
- Schnittstelle für AP08: `auftraege.AENDERUNGS_HAKEN` (Liste von Funktionen, nach jeder genehmigten Änderung aufgerufen).
- AP11-Vorbereitung: `cockpit_item_states.mitarbeiter_id`, `erledigt_iso`.
- `verwaltung_auftraege.py`: Verwaltungs- und Standortseiten; Standort sieht nur eigene Aufträge, ohne Preise und E-Mail.



## AP08 – Produktionsplanung und Unternehmenskalender

- `produktion.py` plant ausschließlich aus `kb_bestellungen`/`kb_posten`; Termine rechnet `termine.py` (eine Terminberechnung), Regeln liegen in `shop_einstellungen` und `shop_produktionsausnahmen` (eine Regelverwaltung für Shop und Planung).
- Aufgaben haben den stabilen Schlüssel `art:typ:laufnummer` (Posten-IDs sind nicht stabil, weil `kb.aufnehmen` Posten neu schreibt) und sind je Unternehmen eindeutig.
- Der Abgleich läuft über die dauerhafte Warteschlange `auf_aktualisierung` (AP07-Nachbesserung); Fehler bleiben sichtbar und werden wiederholt.
- Der Kalender ist eine reine Darstellung (keine eigene Datenhaltung): Produktionsaufgaben, Kundenabholungen, Rückgaben aus `shop_reservierungen` bzw. Auftrag. Anschluss für Abwesenheiten: `ABWESENHEITS_QUELLEN`.
- **Widerspruch gelöst (Zusammenführung vom Betreiber freigegeben, 12.12.2026):** Der alte Produktionsplan lebt nicht in einer Tabelle `production_jobs`, sondern als Liste `production_jobs` je Standort in `settings.json` (Bereiche `backen`, `eisvitrinen`, `eistorten`; Zustand in `cockpit_item_states`, Typ `production_job`: offen/angefangen/fertig, mit Namen als Text). Die neue Übersicht ist jetzt die einzige Verwaltung:
  - **Automatisch aus Aufträgen:** `prod_aufgaben` mit `bestellung_id > 0` (nur Eistorten, Pralinen, Vitrinen, Tonnen).
  - **Manuell / aus dem alten Plan:** `prod_aufgaben` mit `bestellung_id = 0` und Schlüssel `alt:<alter Eintrag>` (übernommen) oder `neu:<Zufall>` (neu angelegt). Die automatische Planung berührt sie nie (alle Abgleiche arbeiten je Auftrag).
  - **Übernahme:** Vorschau (schreibt nichts) → `alt_uebernehmen` je Eintrag oder alle, wiederholbar, über Schlüssel und `prod_alt_verknuepfung` doppelungsfrei, mit Verlaufseintrag „Aus altem Plan übernommen“. Bereich→Art: eistorten→torte, eisvitrinen→vitrine, backen→backen. Zustände: offen/angefangen→offen/in Arbeit, fertig→fertig (mit Name und Zeit), abgeschaltet→storniert.
  - Der alte Bestand in `settings.json` und `cockpit_item_states` wird **nicht verändert oder gelöscht**; übernommene Einträge blendet das alte Cockpit aus (`ohne_uebernommene_jobs`). Neue Einträge über `/api/production-job` landen im alten Plan und werden – nur bei eingeschalteter Automatik (`prod_meta.alt_laufend`) – sofort übernommen.
  - Sichtbarkeit am Standort wie im alten Plan: „Produktion“ alle Bereiche, Schwarzenbek Torten und Vitrinen, sonst nichts (`produktion_manuelle_arten`).
- **Rückgaben:** `prod_rueckgaben` hält fest, ob ein Mietgerät tatsächlich zurück ist (Person, Zeit, Standort, Notiz; Zurücknahme bleibt sichtbar). Die Buchung `shop_reservierungen` wird nicht angefasst.
- **Wochenplan (29.12.2026):** `/admin/produktion` zeigt `seite_woche` (`?tag=` wählt die Woche); jede Filterangabe oder `?ansicht=liste` öffnet `seite_liste`. `_wochenplan` baut die Tage für Verwaltung und Standort, `produktion.arbeitstage` und `naechster_arbeitstag` lesen die vorhandenen Regeln. Fertigmelden nutzt unverändert `status_setzen`. Keine eigene Datenhaltung.
- **Produktionsansicht:** `/admin/produktion/auftrag` zeigt Posten, Wünsche, Notiz, Abholung, Geräte – ohne Preise, Zahlung, Kontaktdaten und Kundennamen. Menüpunkte und Glocke der Verwaltung zeigen nur noch Seiten, deren Recht die Person hat.


## AP09 – Rezepturen, Kalkulation, Rechnungserkennung, Inventur

- **Kalkulation (`kalkulation.py`):** keine zweite Preisquelle. Die Warenkosten kommen aus `products` (wirksamer Netto-Einkaufspreis aus AP04, Einheitenumrechnung aus AP04). Fehlt Preis, Inhalt oder Umrechnung, ist die Kalkulation „unvollständig“ – nie 0 €. Die Neuberechnung hängt über Haken (`stam.VOR_PREISAENDERUNG`/`NACH_PREISAENDERUNG`) an der einen zentralen Preisfunktion; sie erfasst auch Rezepte, die ein Unterrezept verwenden. Ergebnis: `kalk_auswirkungen` (alt/neu, Warnung unter Wunschfaktor). `kalk_staende` ist die Vergleichsbasis je Rezept. Verkaufspreise ändern sich nur über `preis_uebernehmen` (Verlauf `kalk_vk_historie`); Shop-Produkte nur im Shop, nicht auf WordPress.
- **Rechnungen (`rechnungen.py`):** Eingang manuell (Upload) oder aus dem Bereich `buchhaltung` der gemeinsamen Mailgrundlage (`mailbasis.py`). Das Original liegt genau einmal in `doc_ablage` (eindeutig je Bereich und SHA-256) und ist für AP10 nutzbar. Lesen ohne neue Abhängigkeit: `pdftotext`/`tesseract` optional, sonst reiner Python-Leser; Scans ohne Texterkennung werden zur Handarbeit markiert. Zuordnung über Lieferanten-Artikelnummer, sonst Ähnlichkeit (nur Vorschlag). Übernahme ausschließlich über `stam.bezugszeile_speichern` (Preisverlauf mit Herkunft „Rechnung“ und Beleg). Doppelschutz über Datei-Hash, Rechnungsnummer und `rg_gesehen`.
- **Inventur (`inventur.py`):** bestehende Tabellen erweitert, kein Parallelsystem. Offene Inventuren rechnen mit den aktuellen Preisen; beim Abschluss friert `einfrieren` Menge, Inhalt, Preis, Preisquelle und Wert je Posten ein und setzt `eingefroren_am`. Datenbank-Auslöser verweigern danach jede Änderung (auch von anderer Stelle). Alte abgeschlossene Inventuren behalten ihre Preise und lassen sich weiter wie bisher öffnen.
- **Rechte:** `verwaltung_ap09.rechte_fuer(pfad)` listet die Rechte, die alle vorhanden sein müssen; geprüft früh in `do_GET`/`_post_verteilen` und nochmals in jeder Seite und Aktion.

## AP09-Nachbesserungen – Festlegungen (12.12.2026)

- **Inventurbewertung** (`inventur.py`): `bewerten()` ist die einzige Stelle, die einem Posten einen Preis gibt: manueller Preis, sonst aktueller Sortimentspreis, sonst *kein* Preis mit Hinweis (`kein_preis`, `quelle_inaktiv`, `preis_je_einheit`, `gebinde_geaendert`, `einheit_geaendert`). Kein Rückgriff auf eine beim Zählen kopierte Preiszahl.
- **Abschluss** prüft unter der Schreibsperre erneut; die Prüfseite übergibt eine Prüfkennung (`befund_kennung`).
- **Festschreibung** zusätzlich durch Auslöser gegen Umhängen von Zeilen und gegen jede Änderung am Kopf.
- **Preisvorschläge** (`kalkulation.vorschlag_kennung`) tragen eine Kennung ihrer Grundlage; `preis_uebernehmen` verweigert bei Abweichung (`KalkVeraltet`).
- **Rechnungsübernahme** schreibt die echte Bezugszeilen-ID in Position und gelernte Zuordnung; bedingter UPDATE sichert die Einmaligkeit bei Gleichzeitigkeit.
- **Sitzungen**: Zeitstempel höchstens einmal je Minute, Sperre wird übersprungen statt zum Fehler.


---

## Buchhaltung entfernt (29.12.2026)

`buchhaltung.py`, `belegabgleich.py` und `verwaltung_ap10.py` gibt es nicht mehr; keine Adresse, kein Hintergrundlauf. Alle früheren Beschreibungen der Buchhaltung in diesem Dokument sind Vergangenheit. Es bleiben: `buchhaltung/` im Datenordner (nur Sicherung liest ihn), der Ablagebereich `buchhaltung` in `doc_ablage`/Mails für Lieferantenrechnungen (`rechnungen.py`), Rolle `buchhaltung` und Recht `buchhaltung.verwalten` als interne Schlüssel (Anzeige „Rechnungsprüfung“). Die PDF-Liste der Lohnvorbereitung liegt jetzt in `lohnvorbereitung._pdf_liste`. `mandanten.OFFENE_LUECKEN` nennt bekannte Lücken, die ein zweites Unternehmen sperren.

## Ergänzung AP10 – Buchhaltung und Belegabgleich (12.12.2026) – entfernt am 29.12.2026

**Aufbau.** `buchhaltung.py` bleibt die Buchhaltungsdatenbank (eigene Datei `buchhaltung/buchhaltung.db`, in der verschlüsselten Sicherung). Neu: `belegabgleich.py` (Fachlogik) und `verwaltung_ap10.py` (Seiten, Aktionen, Downloads, Rechte). Die alten Funktionen in `buchhaltung.py` rufen die neue Logik auf; die alten Rümpfe bleiben als `_…_alt` erhalten.

**Dokumente.** Belege liegen in `doc_ablage` (gemeinsam mit AP09/AP07, Eindeutigkeit über Bereich und Prüfsumme). `belege.doc_id` verweist darauf; ein Dokument kann mehrfach verwendet werden. Das alte Archiv wird nur nach Vorschau und Bestätigung übernommen, nichts wird gelöscht.

**Zuordnungsmodell.** `zuordnung.betrag` ist der angerechnete Zahlbetrag, `erlass` ein akzeptierter Abzug (Skonto/Differenz, mit Begründung). Offen am Beleg = Betrag − Σ(angerechnet + erlassen); Rest der Zahlung = Betrag − Σ(angerechnet). Überzuordnung wird abgewiesen. Klassen in `buchungen.klasse`: eindeutig, bestaetigt, wahrscheinlich, mehrere, keiner, ohne_beleg. Automatisch nur bei Punktzahl ≥ 80, Identitätsmerkmal (Nummer oder Partner), exaktem Betrag, ohne Konkurrenten im Abstand von 20 Punkten.

**Import.** Ein Import zur Zeit (`IMPORT_SPERRE`). Die Originaldatei geht unverändert in die Ablage (`bank_dateien`), je Bewegung ein stabiler Schlüssel gegen Doppelbuchungen auch bei überlappenden Zeiträumen. XML ohne DOCTYPE/ENTITY, ZIP mit Obergrenzen (60 Einträge/60 MB, keine `..`-Pfade). PDF wird nicht ausgewertet.

**Rechte und Mandant.** Alle Adressen `/admin/buchhaltung*` verlangen `buchhaltung.verwalten`; die Prüfung steht vor der Seitenlogik in `app.py` (`ap09_rechte_fehlen`, `ap05_recht_fuer`). **Grenze:** Die Buchhaltungsdatenbank gehört genau einem Unternehmen (Einstellung `mandant_id`); alle anderen Unternehmen werden zentral gesperrt. Es gibt **keinen** Zeilenfilter je Abfrage – **Verbindlicher Freigabeblocker B-6:** Die Mandantentrennung der Buchhaltung ist damit NICHT erledigt. Vor der Freischaltung weiterer Unternehmen muss sie vollständig umgesetzt und getestet sein (eine Datei je Unternehmen oder `unternehmen_id` in jeder Abfrage).

**Export.** `steuerberater_paket` baut das ZIP (fünf Ordner, `LIES_MICH.txt`, `Pruefsummen.txt`), `export_festhalten` legt jede Version unter `buchhaltung/export/` ab und trägt sie in `export_staende` ein; beim Herunterladen wird die Prüfsumme verglichen. Unvollständige Monate tragen `_UNVOLLSTAENDIG` im Dateinamen. Keine DATEV-/GoBD-Aussage.

**Nicht gebaut (bewusst).** Kontierung, Voranmeldung, GuV, Auswertungen, Liquiditätsplanung, Überweisungen, Bankanbindung, automatische Mails an Lieferanten. Postfächer: nur die gemeinsame Grundlage (`mailbasis`, `rechnungen`) mit simulierten Postfächern getestet.

## Ergänzung AP11 – Personalverwaltung, Zeiterfassung, Lohnvorbereitung (12.12.2026)

**Module.** `personal.py` (Stammdaten, Vergütungsverlauf, Übernahme, Urlaub, Abwesenheiten, Kalenderquelle, Protokoll), `zeiterfassung.py` (Standortgerät, Pausen, Rohbuchungen, Auffälligkeiten, Freigabe, Änderungsverlauf), `lohnvorbereitung.py` (Arbeitszeitkonto, monatliche Vorbereitung, Export, Aufgabenstatistik, Kennzahlen), `verwaltung_ap11.py` (Seiten, Aktionen, Rechtetabelle, Standortgerät). Die Personenliste bleibt `time_employees` in den Einstellungen (Kennung, Name, aktiv, Unternehmen) – **eine** Personenliste, kein zweites Mitarbeitersystem; `pers_stamm` ergänzt sie je Kennung um Vertrags- und Personaldaten.

**Zeit.** Rohbuchungen (`zeit_ereignisse`) sind per Datenbank-Auslöser unveränderbar. `time_entries` ist die abgeleitete Schicht (UTC, Netto, Freigabe, Version). Änderungen gehen als Zeilen in `zeit_aenderungen` (unveränderbar). Bestätigen und Ändern prüfen die Version in einer Transaktion (`BEGIN IMMEDIATE`), gleichzeitige Bearbeitung: eine gewinnt.

**Vergütung.** `pers_verguetung`: nur anhängen (Auslöser), Betrag mit Fernet verschlüsselt (`personal.key`, Rechte 600, nicht in der Sicherung, nie automatisch neu erzeugt, wenn Daten vorhanden sind). Entschlüsselt wird nur für Aufrufer mit `loehne.sehen`.

**Kalender.** `produktion.ABWESENHEITS_QUELLEN` hängt Abwesenheiten als Ereignistyp „abwesenheit“ in den AP08-Kalender (kein zweiter Kalender); Details nur mit `personal.abwesenheit_details`.

**Standortgerät.** `/standort/zeit` (PIN, kurze signierte Sitzung von 120 Sekunden, an den Standort gebunden, Marke je Formular gegen Doppelbuchung). Antworten werden direkt ausgegeben, die PIN steht nie in einer Adresse.

**Rechte.** Siehe `verwaltung_ap11.SEITEN_RECHTE`, `AKTIONEN_RECHTE`, `ALT_RECHTE`; zentral vor der Seitenlogik in `app.py` geprüft, in Aktionen und Downloads noch einmal.

**Mandanten.** Alle neuen Tabellen tragen `unternehmen_id`; die fünf alten Zeitabfragen sind mandantenbezogen. Weitere Unternehmen bleiben gesperrt (B-6).

**Export.** `Personalexport_<Monat>_Stand<n>_<VOLLSTAENDIG|VORLAEUFIG>.zip` unter `DATEN/personal_export/u<id>/` (Ordner 700, Dateien 600, nicht über das Web erreichbar), mit Prüfsummen; Download prüft die Prüfsumme erneut.

## Ergänzung AP12 – Suche, Meldungen, Push (14.12.2026)

- **Suche:** `such_dokumente` (je Unternehmen, Bereich, Objekt, Hash) und `such_fts` (FTS5 mit Trigramm-Zerlegung) bilden einen **abgeleiteten** Index; die Quelltabellen bleiben die einzige Datenhaltung. Text wird gefaltet (Umlaute, Groß-/Kleinschreibung, Trennzeichen). Ein Hintergrundlauf (Abstand ≥ 20 s, bei großen Beständen länger) führt neu/geändert/entfernt nach. Bei jeder Suche werden Rechte und Unternehmen **neu** geprüft und jeder Treffer **live aus der Quelle** gelesen (Titel, Untertitel, Link – nie Telefon, E-Mail, Beträge, Mailtext). Tippfehler: Kandidaten über unversehrte Wortteile, dann Levenshtein-Vergleich.
- **Meldungen:** `bn_ereignisse` entstehen durch Abgleich aus vorhandenen Quellen (`auf_aufgaben`, Mails, Produktion, Zeiten, Rechnungen, Kalkulation, Sicherung, Sicherheitsprotokoll). Eindeutig je Unternehmen/Art/Schlüssel; Wiederauftauchen erhöht `version`. Lesestand `bn_gelesen` je Person und Version. Erledigt wird nur in der Quelle.
- **Neue Aufträge:** Grundlage ist allein `auf_aufgaben` (Art `neue_bestellung`): offen = neu, `angesehen_am/_von` = geöffnet, `erledigt_am/_von` = gedruckt oder abgelegt. Bereich „Neu eingegangen“, „Heute“ und Glocke lesen dieselbe Quelle.
- **Push:** `bn_geraete` → `bn_zustellung` (Warteschlange, Wiederholungen 1/5/15/60/240 min, höchstens 5 Versuche, Eindeutigkeit je Meldung/Gerät/Version). Rechte, Konto, Einstellung und Lesestand werden unmittelbar vor dem Senden geprüft. Technischer Sendestand ≠ gelesen. In `TEST_MODUS` wird nur in `push_simuliert.jsonl` geschrieben. Seit 14.12.2026: Spalte `vapid_kennung` je Gerät (Kennung des Server-Schlüssels bei der Anmeldung); abweichende Geräte werden als ungültig gekennzeichnet, Neuanmeldung ersetzt den Eintrag.
- **Service Worker:** zwischengespeichert werden nur statische Dateien, `/login` und das Manifest; vertrauliche Seiten nie.

## AP13 – Ergänzung (14.12.2026)

- **Standortfilter:** `datenbank.verbinden()` liefert eine `FilterVerbindung` (Unterklasse von `sqlite3.Connection`). Jede `SELECT`/`WITH`-Abfrage läuft vorher durch `LESE_FILTER`. `zugriffsstandorte` setzt je Anfrage (Pfade `/admin`, `/standort`, `/api`) einen Thread-Kontext mit den Rechten des Kontos und schreibt `FROM/JOIN <Tabelle>` in `(SELECT * FROM <Tabelle> WHERE <Standortbedingung>) AS …` um. Ohne Kontext oder für nicht eingeschränkte Konten bleibt die Abfrage unverändert. Hintergrundabgleiche nutzen `ohne_filter()`. Fehlerfall: strengster Filter (kein Standort).
- **System-Seite und Update:** Seite schreibt nur eine Wunschdatei (`<Daten>/update/anforderung`, Modus 0600, nur im `TEST_MODUS`); ein root-eigenes Hilfsskript (per systemd-Pfadeinheit ausgelöst) prüft streng und führt alles Weitere als Benutzer `opatest` aus. Siehe `docs/TESTUMGEBUNG.md`.
- **Schlüsselquellen:** `sicherung.SCHLUESSEL_QUELLEN` enthält zusätzlich Push-Schlüssel und `mail.env` (nicht „benötigt“, daher nie kritisch, aber im Schlüsselpaket).


## Abschluss (14.12.2026) – Schreibschutz nach Standort und Einspielweg

* **Schreibschutz:** `datenbank.FilterVerbindung` ruft zusätzlich zum Lesefilter `SCHREIB_FILTER` auf (`zugriffsstandorte.schreibend_umschreiben`): jedes `UPDATE`/`DELETE` auf eine Tabelle mit Standortbezug erhält `AND rowid IN (SELECT rowid FROM t WHERE <Standortbedingung>)`. Nach einem `INSERT` prüft `SCHREIB_PRUEFUNG`, ob die neue Zeile zu einem erlaubten Standort gehört; sonst `rollback` + `PermissionError`, den `do_POST` als „403 Kein Zugriff“ beantwortet. Wirkt nur bei eingeschränkten Konten (Kontext aus der Anfrage); Hintergrundabgleiche laufen wie bisher unter `ohne_filter()`. Tabellen: dieselbe Liste wie beim Lesen (`_bedingungen()`).
* **Einspielweg (`update.sh`):** neuer Stand in `app.neu` (lokaler Klon, `checkout --detach <Commit>`, eigene `.venv` aus `requirements.lock`), Prüfungen über `werkzeuge/update_helfer.py` (nutzt `app.sicherung_einrichten()`, startet keinen Server), Umschalten durch Umbenennen (`app` → `app.alt`, `app.neu` → `app`), Rückweg = erneutes Umbenennen. Daten werden nie zurückgespielt oder ersetzt. Abhängigkeiten: nur Python-Standardbibliothek + `requirements.lock`.
* **Rückroll-Schutz:** `werkzeuge/rueckroll_schutz.py` (sperren/freigeben/status) schaltet Konten mit Zeilen in `sich_benutzer_standorte` ab (`sich_benutzer.aktiv=0`, Sitzungen gelöscht) und merkt sie in `rueckroll_gesperrt.json` im Datenordner; keine Datenbankänderung.


## Gestaltung (Stand 16.12.2026)

Die Gestaltung der internen Oberflächen liegt zentral in `static/design.css` (Tokens, Schriften, Bausteine, Rahmen), geladen nach `static/style.css`. Neue Seiten verwenden die Tokens (`--op-*`, `--st-*`) statt fester Farbwerte. Die Menüführung wird in `app.py` aus `ADMIN_NAV`/`NAV_GRUPPEN` erzeugt (`admin_nav_html()`); Rechte filtern wie zuvor. Die Push-Schlüssel werden mit `push_schluessel.py` nur geprüft, nie verändert. Siehe `docs/DESIGNSYSTEM.md`.

**PIN-Anzeige (AP13).** `bestellwesen.pin_setzen` legt neben dem HMAC-Prüfwert die PIN mit Fernet (Schlüssel aus SHA-256 von `APP_SECRET`) im Feld `lesbar` ab; `pin_lesen` entschlüsselt und gleicht gegen den Prüfwert ab. Anzeige: `/admin/bestellungen/pins?anzeigen=<Kennung>`, Antwort mit `Cache-Control: no-store`, Eintrag „Bestell-PIN eingesehen“ im Änderungsprotokoll.

**PIN in der Personalakte (AP13).** `verwaltung_ap11._pin_bereich` zeigt auf `/admin/personal/person` Stand, Anzeige (`?pin=anzeigen`), Vergabe und Löschung; die Aktionen `pin-setzen`/`pin-loeschen` rufen dieselben Funktionen `bestellwesen.pin_setzen/pin_loeschen/pin_lesen` wie die Seite unter Bestellungen (keine zweite Ablage). Rechte: `personal.stammdaten` + `personal.verwalten`; Protokolleinträge „… (Personalakte)“.

**Auftragsakte (AP13).** Die Akte unter `/admin/kundenbestellung` (`kundenbestellungen.seite_detail`) wird in `app.show_kundenbestellung` um `verwaltung_auftraege.akte_teile` ergänzt (Bearbeiten, Mailverlauf, Änderungswünsche, Rechnungsstand, Verlauf). Schreibwege: `auftraege.direkt_aendern` (nutzt `_entscheiden_ausfuehren` mit Wunsch-Nr. 0, daher dieselbe Terminumbuchung, Sperre und Vormerkung) und `auftraege.posten_aendern` (ein Vorgang in einer Transaktion, Vormerkung `auf_aktualisierung`, Verlauf `posten_geaendert`). Druck: `druck_html`. `/admin/auftrag` und `/admin/offene-punkte` leiten um; Navigation ohne den Menüpunkt „Änderungswünsche und Rechnungen“.

## Bestellabgleich und Serverstabilität (21.12.2026)

- `bestellabgleich.py` (Logik, Hintergrundfaden „bestellabgleich“), `verwaltung_bestellabgleich.py` (Seite `/admin/kundenbestellungen/abgleich`, Recht `kundenauftraege.verwalten`). Übernahme immer über den vorhandenen Weg der Webshop-Schnittstelle (`kundenbestellungen.aufnehmen` mit Schutz, Merkzettel, Verlauf) – keine zweite Datenhaltung. Abgleich-Tabellen haben keinen Standortbezug und enthalten keine Kundendaten (nur Zählungen); Eintrag in `zugriffsstandorte._bedingungen()` deshalb nicht nötig.
- Protokoll Webseite ↔ Zentrale: HMAC-SHA256 über `op-abgleich-v1\n Zeit\n Nonce\n METHODE\n Route\n Parameter\n sha256(Rumpf)`, Antwort `op-abgleich-antwort-v1\n Nonce\n Rumpf`; die Zentrale holt ab (ausgehend), dadurch keine Größengrenze von nginx.
- `ressourcen.py`: Sperre für schwere Arbeiten (Faden-Sperre + Dateisperre `DATA_DIR/.sperre_schwer`, wirkt auch für `update_helfer.py`), Messung über `/proc`, Serverwächter (Faden „systemwaechter“), `/gesundheit`.
- `mailbasis.ImapSmtpPostfach.abrufen` ist ein Generator (eine Nachricht im Speicher).
- WordPress: eigenes Plugin statt Änderung des bestehenden Snippets; es hängt sich über `pre_http_request`/`http_api_debug` an jede Sendung an `/api/webshop-bestellung`.

## Sammelbearbeitung (29.12.2026)

`sammelbearbeitung.py` beschreibt je Liste die erlaubten Aktionen (`BEREICHE`). `POST /admin/sammel` ruft für jeden ausgewählten Eintrag die vorhandene Einzelaktion über `_post_verteilen` auf und wertet deren Weiterleitung (`msg`/`error`) aus. Es gibt keinen zweiten Schreibweg; ein Fehler bei einem Eintrag hält die übrigen nicht auf (keine gemeinsame Transaktion). Vorab geprüft werden Recht, Anzahl (500), Auswahlwerte und, wo eine Tabelle angegeben ist, die Zugehörigkeit zum Unternehmen. Neue Liste: Eintrag in `BEREICHE`, Zeile mit `sb.zeile(...)`, einmal `sb.leiste(h, ...)`.

## Standortgeräte (29.12.2026)

- `standort_nachrichten.py`: `/messages*` führt zur PIN-Seite. Nach gültiger PIN (`bestellwesen.pin_zuordnen`) gilt ein signiertes, zehn Minuten gültiges Kennzeichen für Person und Standort (dasselbe Verfahren wie in `verwaltung_ap11`). Gelesen wird aus der vorhandenen Tabelle `cockpit_messages`, gefiltert auf Unternehmen und Empfänger. `hinweisfenster` liefert das Fenster nach dem Einstempeln.
- `auftraege.abholung_bestaetigen` lehnt eine Abholung ohne Angabe zu Zahlung oder Rechnung ab. `VERMERKE` übersetzt die vier Auswahlmöglichkeiten in die vorhandenen Felder für Zahlung und Rechnung, keine neuen Spalten.
- `auftraege.suche_zerlegen` trennt Datum und Namen, `suche_standort` sucht mit `op_passt` nur im eigenen Standort.
- `verwaltung_auftraege.abholungen_heute` ist die einzige Quelle für „Kundenbestellungen heute“.
- `/cockpit/task` verlangt immer die PIN; ein mitgeschickter Name wird nicht mehr ausgewertet.

## Rezepte und Lieferantenpreise (29.12.2026)

- `verwaltung_rezepte.py`: Liste, Kopf mit Reitern und die Seite „Neues Rezept“. Die Kosten rechnet immer `kalkulation.rechnen_aus` auf dem Server; `static/rezepte.js` schickt nur die Eingaben an `/admin/kalkulation/rezept/kosten` (liest nur). Rezept und Zutaten werden in einer Transaktion angelegt.
- `lieferantenpreise.py`: `stamm_lieferanten.rechnung_abruf` (leer = nie gewählt, 1 = wird gesucht, 0 = bewusst aus) und `rechnung_absender` (Adressen oder Domänen). `fragen` leitet offene Preisfragen aus den vorhandenen Rechnungspositionen ab, je Bezugsquelle nur aus der neuesten Rechnung; keine eigene Tabelle. `beantworten` übernimmt über die zentrale Preisfunktion aus `rechnungen.py`.
- `mailbasis.ImapSmtpPostfach.abrufen(nur_absender=…)` prüft zuerst nur die Kopfzeile und lädt den Inhalt nur bei passendem Absender. Der automatische Abruf nutzt denselben Filter (`rechnungs_filter_anschluss`). Ohne vorgegebenen Lieferanten wird nichts gelesen.
