# Suche – Architektur, Bestandsaufnahme und Standard für alle Module

**Stand:** 16. Dezember 2026 · Teil der Designüberarbeitung „Manufaktur Premium“ (Zweig `design-manufaktur-premium`). Keine Datenbankänderung, nichts eingespielt.

## 1. Der Standard (verbindlich für neue Module)

Es gibt **eine** Suche mit **einem** Regelwerk. Es steckt zweimal im Code, weil Browser und Server es brauchen – beide Fassungen müssen identisch bleiben:

| Wo | Datei | Zweck |
|---|---|---|
| Browser | `static/suche.js` (`window.opSuche`) | Listen filtern, Vorschlagsliste, **durchsuchbare Auswahl** (`opSuche.auswahl`), Relevanz (`bewerten`, `rangliste`), Hervorhebung |
| Server (Python) | `suchhilfe.py` | `falten`, `passt`, `filtern`, `rang`, `rangliste`; SQL-Funktion `op_passt(text, anfrage)` (in jeder Datenbankverbindung vorhanden) |
| Globale Suche | `suche_global.py` + `static/globalsuche.js` | Index (FTS5, Teilstückindex) über alle Bereiche, Rechte und Standort je Treffer |

`app.py` enthält keine eigenen Suchregeln mehr (`suche_falten`, `suche_passt`, `suche_filter` verweisen auf `suchhilfe.py`).
Der Gleichlauf Browser ↔ Server wird von `werkzeuge/suchtest_regeln.py` (84 Vergleichsfälle über Node) geprüft.

### Regeln
1. **Teilwort** an beliebiger Stelle (Mehl → Weizenmehl).
2. **Groß/Klein** egal. **Umlaute/ß**: ä=ae, ö=oe, ü=ue, ß=ss; Bindestriche, Leerzeichen und Zeichensetzung egal (`MH-101` = `mh 101` = `mh101`); `2,5` = `2.5`.
3. **Mehrere Begriffe**: alle müssen passen, Reihenfolge egal.
4. **Tippfehler** (nur ab 3 Buchstaben, keine Ziffern): ein Fehler, ab 9 Buchstaben zwei; zusammengeschriebene lange Begriffe ab 6 Zeichen mit einem Fehler. Kurze Begriffe bleiben streng („mehl“ findet nie „Karamellsoße“).
5. **Relevanz** (kleiner = besser): 0 Name exakt · 1 Artikelnummer exakt · 2 Wortanfang im Namen · 3 mitten im Namen · 4 nur in weiteren Feldern (Nummer, Lieferant …) · 5 ähnlich (Tippfehler/Initialen). Innerhalb einer Stufe alphabetisch. Ähnliche Treffer (5) erscheinen nur, wenn es weniger als 5 echte Treffer gibt – echte Treffer werden nie verdrängt.
   *Abweichung:* Bei Aufträgen/Bestellungen bleibt die Reihenfolge nach Datum (alphabetisch wäre dort sinnlos); Filter wirken weiter wie bisher.

### Durchsuchbare Auswahl (Standardbaustein für Stammdaten-Auswahlfelder)
Ein normales `<select>` mit **15 oder mehr** Einträgen wird beim Laden automatisch zu einem Suchfeld mit Trefferliste umgebaut (`opSuche.auswahlAutomatisch`; auch für später eingefügte Zeilen). Das `<select>` bleibt versteckt dahinter die **einzige Quelle des Wertes**: Es wird immer die echte interne ID übermittelt, Freitext wird nie als Auswahl gespeichert (Eingaben ohne Treffer werden beim Verlassen geleert, Pflichtfelder melden „Bitte einen Eintrag aus der Liste wählen“). Kleine, feste Menüs (Status, Art, Monat mit Auto-Absenden, reine Zahlenlisten) bleiben unverändert; ausnehmen: `data-fest`, erzwingen: `data-suchwahl`.

Je `<option>` auswertbar: `data-suche` (weitere durchsuchbare Wörter), `data-info` (Zusatzzeile, z. B. Art.-Nr., Verpackung, Lieferant, Einkaufspreis), `data-nummer` (Artikelnummern, `|`-getrennt). Bausteine dafür: `suchhilfe.artikel_option(...)`. Einkaufspreise nur mit `mit_preis=True` – der Aufrufer prüft das Recht; es wird nichts in die Seite geschrieben, was die Seite nicht ohnehin zeigt.

Bedienung: Lupe, sofortige Treffer beim Tippen, „n von m Treffern“, Hervorhebung, × zum Zurücksetzen, Pfeiltasten + **Enter** (wählt, sendet das Formular nie ab, solange die Liste offen ist), Esc, Tab; Liste lädt beim Scrollen in Portionen von 60 nach (nichts bleibt unerreichbar); Zeilen mindestens 44 px für Touch; Hinweis bei fehlenden Treffern.

### Wann Server-Suche, wann Browser-Suche?
* Bis einige tausend Einträge, die die Seite ohnehin zeigt: **Browser** (kein Netzverkehr pro Tastendruck; Zielwörter werden einmal vorberechnet).
* Daten, die nicht komplett in den Browser dürfen oder sehr groß sind: **Server** (`op_passt` in SQL, bzw. Globale Suche mit Eingabeverzögerung und Abbruch veralteter Anfragen in `globalsuche.js`).
* Rechte gelten immer serverseitig: Kontaktdaten sind in Aufträgen nur durchsuchbar, wenn das Konto sie sehen darf; Standort-/Unternehmensfilter wirken vor dem Treffer.

### Checkliste für neue Module
Suchfeld über `opSuche.verbinden` (Listen) oder `<select>` + ggf. `data-*` (Auswahl); serverseitig nur `op_passt`/`suchhilfe` – **kein** `LIKE '%…%'`; Zusatzinformationen nur aus dem Datenumfang des Kontos; neuer Bereich in die Globale Suche mit Rechte- und Standortprüfung; Test an der echten Oberfläche.

## 2. Bestandsaufnahme (alle Suchbereiche)

| Bereich | bisher | Probleme | neu |
|---|---|---|---|
| Globale Suche | FTS-Teilstückindex, Unschärfe | keine Relevanzreihenfolge, Obergrenze nach Alter statt Relevanz, Artikel ohne Lieferant/Lieferantennummer | Kandidaten nach Wortanfang vorsortiert, Endsortierung `rang()`, Artikel inkl. Lieferant/Nummern (ohne Preise); Rechte unverändert |
| Kundenbestellungen (Verwaltung) | SQL `LIKE` auf Name/Nr./E-Mail | Umlaute, Reihenfolge, mehrere Begriffe, Telefon, Produkte, Datum nicht durchsuchbar | `op_passt` über Name, Nr., E-Mail, Telefon, Standort, Abholdatum (auch `24.12.`), bestellte Produkte |
| Aufträge / Standort-Aufträge | `LIKE` | wie oben; Kontaktdaten | wie oben, Kontaktdaten nur mit Kontaktrecht |
| Interne Bestellungen | `LIKE` auf Nr./Person/Notiz/Standort/Artikel | wie oben | `op_passt` über alle Felder inkl. Tag, Artikel, Quelle |
| Artikelstamm (Verwaltung) | Browser-Suche | Lieferant/Lieferantennummer nicht durchsuchbar | zusätzlich Lieferanten + Nummern in `data-suche` |
| Rezept / Kalkulator – Zutat | gewöhnliches `<select>`, nur Anfangsbuchstaben | Hauptfehler: „Mehl“ fand Weizenmehl nicht, gleichnamige Artikel nicht unterscheidbar | durchsuchbare Auswahl; Art.-Nr., Verpackung, Lieferant, Einkaufspreis je Treffer |
| Unterrezepte, Shop-Verknüpfung, Lieferanten-, Mitarbeiter-, Kunden-Auswahl | `<select>` | je nach Datenmenge unhandlich | automatisch durchsuchbar ab 15 Einträgen |
| Mindestbestand je Standort | `<select>` mit allen Produkten | wie oben | durchsuchbare Auswahl (ohne Preise); auch für nachträglich eingefügte Zeilen |
| Rechnungsimport – Artikelzuordnung | `<select>` mit Gruppen | gleicher Artikel in zwei Gruppen verwechselbar | durchsuchbar, Gruppenname in der Zusatzzeile, Nummern durchsuchbar |
| Buchhaltung/Beleg, Inventur, Produktion, Kalender, Personal, Zeiten, Urlaub, Benutzer, Standort-Cockpit, Online-Shop-Verwaltung | Browser-Filter über `opSuche.verbinden` (gleiche Regeln) bzw. kleine feste Menüs | – (Regelwerk war bereits gemeinsam) | unverändert; profitieren von Relevanz/Hervorhebung nur, wo sie die Vorschlagsliste nutzen |
| Öffentlicher Shop | keine eigene Produktsuche | – | nicht Teil dieses Auftrags, unverändert |

## 3. Tests und Ergebnisse
Siehe `docs/TESTPROTOKOLL.md` („Suche“). Kurz: Regeltest 16/16 (inkl. Gleichlauf Browser/Server), Oberflächentest `suchtest_web.py` an Rezept/Kalkulator, Mindestbestand, Globaler Suche und Kundenbestellungen auf Computer-, iPhone- und iPad-Größe: 80/80 (Chromium).

## 4. Offen
* Safari/WebKit, echte iPhones/iPads und Standort-Tablets: nicht prüfbar (nur Chromium); vom Betreiber auf Geräten zu prüfen (Auswahl antippen, Bildschirmtastatur, Liste unter dem Feld sichtbar).
* Bei sehr großen Datenmengen (>10 000 Artikel in einem Auswahlfeld) sollte die Auswahl auf serverseitiges Nachladen umgestellt werden; bei den heutigen Mengen (einige hundert bis tausend Artikel) nicht nötig.
* Lieferanten-/Kunden-/Mitarbeiterauswahlen werden erst ab 15 Einträgen zum Suchfeld; kleinere bleiben normale Menüs (bewusst).
* Browser-Listen (z. B. `/admin/orders`) filtern weiterhin sofort ohne Relevanz-Sortierung (Anzeigereihenfolge bleibt wie gewohnt).
