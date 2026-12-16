# Designsystem „Manufaktur Premium“ – OPA PETERS Zentrale

**Stand:** 16. Dezember 2026 · gilt für alle **internen** Oberflächen (Verwaltung, Standortgeräte, Anmeldung).
Nicht Teil dieses Systems: die öffentliche WordPress-Website und der öffentliche Shop (`static/onlineshop.css`).

Alles liegt an **einer** Stelle: `static/design.css` (wird nach `static/style.css` geladen). Die alte `style.css` enthält nur noch
Aufbau-Regeln; ihre festen Farbwerte wurden durch die Design-Tokens ersetzt (`werkzeuge/farben_umstellen.py`). Neue Farben werden
**nicht** als Hex-Wert in Seiten geschrieben, sondern über die Tokens.

## 1. Farben (verbindlich, vom Betreiber vorgegeben)

| Token | Wert | Verwendung |
|---|---|---|
| `--op-brand` | #702E35 | Hauptnavigation, Standortkopf, Markenfarbe |
| `--op-primary` | #913D46 | primäre Aktionen, Links, Fokus, aktive Kontrollkästchen |
| `--op-primary-hover` | #702E35 | Hover von Primäraktionen |
| `--op-background` | #F8F5F0 | Seitenhintergrund, Tabellenkopf |
| `--op-surface` | #FFFFFF | Karten, Tabellen, Formulare |
| `--op-text` | #382629 | Haupttext, Überschriften |
| `--op-muted` | #78666A | Sekundärtext, Feldrand |
| `--op-border` | #E4DAD0 | Trennlinien, Kartenrahmen |
| `--op-selected` | #F0E2E3 | Auswahlzustände, Hover von Listen |

**Statusfarben** (funktional, nie als Markenfarbe): `--st-neu-*` (#702E35 auf #F0E2E3), `--st-best-*` Bestätigt (#31577A auf #E6EDF5),
`--st-warn-*` Offen/Warnung (#80580F auf #F8EDDA), `--st-ok-*` Erledigt (#24603C auf #E5F0E8), `--st-fehler-*` Fehler/Kritisch (#A12828 auf #FBE5E4),
`--st-inaktiv-*` (#665C5E auf #EEEAE7). Je Status gibt es `-fg` (Text), `-bg` (Fläche) und `-rand`. Statusanzeigen tragen **immer zusätzlich Text
und ein Symbol** (★ neu, ◆ bestätigt, ! offen, ✓ erledigt, ✕ Fehler, – inaktiv); Farbe allein genügt nie.

Alte Variablennamen (`--bg`, `--text`, `--primary`, `--op-creme`, `--op-braun` …) bleiben als Verweise auf die neuen Tokens erhalten, damit
keine Seite bricht; neue Regeln verwenden nur die Tokens der Tabelle.

Regeln: Arbeitsfläche überwiegend hell; Bordeaux gezielt für Navigation, Marke, Auswahl und wichtige Aktionen; keine Farbverläufe, keine
großflächigen Schatten, Eckenradius 8–12 px.

## 2. Schrift und Logo

* Überschriften (h1–h3): **Calder**, sobald Schriftdateien und Nutzungsrechte vorliegen – sie liegen **nicht** vor. Dokumentierte Ersatzschrift:
  **Barlow Condensed** 600/700 (frei lizenziert, Dateien in `static/fonts/`, Lizenztext dabei).
* Fließtext, Tabellen, Formulare: **Montserrat** 400–700 (frei lizenziert, Dateien in `static/fonts/`). Die Schriftdateien werden jetzt auch in der
  Verwaltung geladen (`@font-face` in `design.css`; vorher nur im Shop, in der Verwaltung galt die Systemschrift).
* Calder wird mit einer Zeile in `--kopfschrift` und einem `@font-face` aktiviert – ohne weitere Änderung.
* Logo: ausschließlich das vorhandene Original `static/icons/opa-peters-logo.png` (640 × 415, Seitenverhältnis fest über `aspect-ratio`).
  Auf der dunklen Bordeaux-Leiste liegt es **unverändert auf einer weißen Tafel**, weil die Schrift des Originals dunkel ist. Kein neues oder
  umgefärbtes Logo.

## 3. Bausteine

* **Buttons:** primär (Bordeaux, weiße Schrift), sekundär (Standard: weiß, Bordeaux-Rand), tertiär (`.tertiaer`, Textbutton), gefährlich (`.danger`:
  weiß mit roter Warnfarbe, beim Überfahren gefüllt). Zustände: Hover, Fokus (3-px-Ring), `:disabled`, Laden (`aria-busy="true"` zeigt einen Kreisel).
  Mindesthöhe 40 px, am Standortgerät 48 px.
* **Karten:** weiß, Rahmen `--op-border`, Radius 10 px, nur ein feiner Schatten.
* **Formulare:** weiße Felder, Rand in `--op-muted` (Kontrast ≥ 3:1), Fokus Bordeaux mit Ring, Pflichtfelder mit Bordeaux-Balken links,
  `aria-invalid`/`:user-invalid` mit roter Umrandung, `.feld-meldung` für Meldungen direkt am Feld.
* **Kontrollkästchen / Auswahlkreise:** echte `input`-Elemente (Wert, Tastatur, Beschriftung unverändert); aktiv = Bordeaux mit weißem Häkchen,
  inaktiv = sichtbarer Rahmen, „teilweise“ = Strich. Schalter-Chips (`.vw-schalter`) zeigen aktiv Bordeaux mit ✓. Am Standortgerät 28 px.
* **Tabellen:** weiße Fläche, Kopf in `--op-background`, feine Zeilentrennung, Zahlen rechtsbündig (`td.zahl` u. a.), Kopfzeile bleibt bei langen
  Tabellen stehen (wo kein eigener Scrollbereich dazwischenliegt), Auswahlzeile in `--op-selected`.
* **Dialoge:** Hinweisfenster der Oberfläche in Kartenform; Rückfragen laufen weiter über die Browser-Rückfrage (Verhalten unverändert).

## 4. Rahmen

* **Seitenleiste** (Computer): `#702E35`, Logo oben, Gruppen *Tagesgeschäft / Unternehmen / Verwaltung*, Linien-Symbole, aktiver Punkt mit hellem
  Balken; am Computer einklappbar (Zustand wird im Browser gemerkt). Auf Tablet/Handy ein Schiebemenü, keine waagerechte Seitennavigation.
* **Kopfbereich:** hell, 56 px: Unternehmen, Standort (wo er wirkt), globale Suche, Glocke, Profil (Einstellungen, Zwei-Faktor, Sitzungen, Abmelden).
* **Standortgerät:** Bordeaux-Kopf, große Reiter (≥ 56 px), große Kacheln; Rechte und PINs unverändert.
* **Kalender:** Woche als Standardansicht, aktueller Tag als Bordeaux-Markierung; Terminarten farblich getrennt (Herstellung blau, Dekoration
  Bordeaux, Abholung grün, Rückgabe bernstein, Abwesenheit grau) – zusätzlich mit Text.

## 5. Barrierefreiheit

Fokus immer sichtbar; Kontrast Text ≥ 4,5:1 (große Schrift ≥ 3:1), Bedienelement-Ränder ≥ 3:1; Berührflächen möglichst ≥ 44 px; Statusinformation
nicht nur über Farbe; `prefers-reduced-motion` wird beachtet. Messwerte siehe `docs/TESTPROTOKOLL.md` (Designprüfung).

## 6. Einspielen und Rückweg

Es ändern sich nur Stil- und Seitendateien (`static/*`, Seitenvorlagen in Python-Dateien, Menüaufbau in `app.py`) sowie die lesende Schlüsselprüfung. **Keine** Datenbankänderung, **keine** Änderung an Konten, Schlüsseln, Sicherungen, Server-Einstellungen oder WordPress.
Einspielen ausschließlich wie in `docs/EINSPIELPLAN.md` (`update.sh pruefen`, dann `einspielen`) und nur nach gesonderter Freigabe. Rückweg: `sudo bash update.sh zurueck`. Nach dem Einspielen einmal die Seite im Browser/auf dem iPad neu laden (Cache-Kennung `v100-design` erneuert sich selbst).

## 7. Bestandsaufnahme (Abschnitt A des Auftrags) – Zusammenfassung

* Drei Farbschichten in `style.css` und eine zweite Gestaltung in `design.css` → eine Quelle.
* Schriften nur im Shop geladen → jetzt auch in der Verwaltung.
* Uneinheitliche Statusdarstellung (nur Farbe) → Text + Symbol.
* Kontrollkästchen: Einzelfall-Fix → durchgehende Darstellung.
* Fehlende Menüsymbole (Produktion, Personal, Aufgaben) → ergänzt; Kalender und Benachrichtigungen mit eigenem Menüpunkt.
* Widerspruch zum Auftrag: Calder nicht vorhanden → dokumentierte Ersatzschrift.

## UX-Bausteine (16.12.2026)
Navigation: `.nav-bereich` (Seitenleiste), `.untere-leiste` (≤ 960 px, höchstens fünf Einträge), `.bereichsleiste` (Reiter des Bereichs, als `div` – nicht als `nav`, sonst greifen alte Handy-Regeln), `.bereich-zeile`/`.bereich-karte` (Mehr, Bereichsseite). Standort: `.aktion-flaeche`, `.aufgaben-balken`, `.abholung-zeile`, `.status-marke`, `.standort-unten`. Tabellen am Handy: `table.op-karten`. Berührungsflächen mindestens 44 px (Standortgeräte 88 px). Beschreibung: `docs/UX_KONZEPT.md`.
