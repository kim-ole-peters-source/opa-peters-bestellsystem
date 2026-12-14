# AP11 – Berechnungsannahmen und offene fachliche Fragen

**Stand:** 12. Dezember 2026 · gilt für Zweig `ap11-personalverwaltung`

Dieses Dokument nennt jede fachliche Annahme, die in der Personalverwaltung steckt. Es ist **keine
Rechts- oder Steuerberatung**. Alles, was hier als „Annahme" oder „offen" steht, ist **nicht verbindlich**
und muss vor dem Einsatz mit dem Steuerberater (und bei Urlaub/Arbeitszeit ggf. rechtlich) geklärt werden.
Die Lohnvorbereitung ist eine **Vorbereitung für den Steuerberater, keine Lohnabrechnung**.

## 1. Was das System ausdrücklich NICHT tut

- Keine Berechnung von Lohnsteuer, Sozialversicherungsbeiträgen, Nettolohn, Sonn-/Feiertags- oder Nachtzuschlägen.
- Keine Lohnbuchhaltung, keine Dienstplanung, keine zweite Kalenderverwaltung.
- Keine automatische Kürzung tatsächlicher Arbeitszeiten, **keine pauschalen Pausenabzüge**, keine erfundenen Arbeitsenden oder Pausen.
- Keine automatische Berechnung rechtlich unklarer Urlaubsansprüche (nur ein Vorschlag, der nie gebucht wird).
- Keine automatische Löschung oder Verfallbuchung von Resturlaub.
- Keine medizinischen Angaben (Krankheit wird nur als „krank" erfasst; Texte mit „Diagnose/Befund" werden abgewiesen).
- Keine automatische Übermittlung an den Steuerberater, keine automatischen Mails mit Personaldaten (die alte automatische Monats-Mail mit Löhnen ist **abgeschaltet**).
- Keine Mitarbeiterrankings, Leistungs- oder Produktivitätsbewertungen. Die Aufgabenstatistik zählt nur tatsächlich gespeicherte Erledigungen, alphabetisch sortiert.

## 2. Zeiterfassung

| Regel | Umsetzung |
|---|---|
| Zeitbasis | Gespeichert in UTC (Minutengenauigkeit), angezeigt in Europa/Berlin. |
| Zuordnung der Schicht zum Tag | Eine Schicht gehört zum **Tag ihres Beginns** (auch über Mitternacht). |
| Nettozeit | Ende − Beginn − tatsächlich gebuchte Pausen. Reale Dauer, also an Umstellungstagen 7 bzw. 9 Stunden statt 8. |
| Zeitumstellung Frühling | Eine nicht existierende Uhrzeit (z. B. 28.03.2027 02:30) wird abgewiesen. |
| Zeitumstellung Herbst | Eine doppelt vorkommende Uhrzeit wird als **erstes Auftreten** gebucht und mit Hinweis „bitte prüfen" gekennzeichnet. |
| Ende nicht nach Beginn | Am Gerät abgewiesen (Minutenauflösung: „bitte kurz warten"). |
| Doppelte Buchung | Pro Formular einmalige Marke (Token): gleiches Antippen wird nicht zweimal gespeichert. Gleichzeitiges Einstempeln zweier Standorte: genau eine Schicht. |
| Auffälligkeiten (nur Hinweise, **nie Korrektur**) | Ende fehlt · Pause offen · Überschneidung mit anderer Schicht · über 10 Std. · Pause unter 30 Min. bei über 6 Std. bzw. unter 45 Min. bei über 9 Std. · doppelte Uhrzeit bei Umstellung. Die Pausen-Schwellen orientieren sich an § 4 ArbZG und sind ein **Hinweis**, kein Abzug. |
| Rohbuchungen | `zeit_ereignisse` ist per Datenbank-Auslöser unveränderbar und unlöschbar. Korrekturen entstehen als **Änderungsverlauf** (`zeit_aenderungen`, ebenfalls unveränderbar) mit vorher/nachher, Nettozeiten, Benutzer, Zeit und Grund. |
| Freigabe | Eine geänderte, bereits bestätigte Zeit wird wieder **offen** und muss neu bestätigt werden. Bestätigen/Ändern prüfen die Version (gleichzeitige Bearbeitung: nur eine gewinnt). Sammelbestätigung bestätigt nur vollständige, unauffällige Zeilen. |
| Altbestand | Frühere Zeiteinträge gelten als „bestätigt (Übernahme Altbestand)" – sie wurden bisher ohne Freigabe geführt. Nichts wurde geändert oder gelöscht. |

**Offen für die fachliche Prüfung:** Ob Pausen- und Höchstarbeitszeit-Hinweise für Aushilfen/Minijobber anders gesetzt werden sollen; ob nächtliche Schichten über Mitternacht für die Lohnvorbereitung dem Beginn-Tag zugerechnet werden sollen (so umgesetzt).

## 3. Arbeitszeitkonto (überarbeitet 14.12.2026)

Das Konto unterscheidet jetzt **acht getrennte Größen** und führt nie eine bloße Rechendifferenz als „Minusstunden":

| Größe | Bedeutung |
|---|---|
| Vertragliche Sollstunden des Monats | Wochenstunden ÷ vereinbarte Arbeitstage × Zahl dieser Wochentage im ganzen Monat (ohne unbezahlte Abwesenheit, nach Eintritt/Austritt). |
| Bis gestern angefallene Sollstunden | Dasselbe, aber nur bis einschließlich **gestern** (der heutige Tag läuft noch). Zukünftige Arbeitstage zählen nie. |
| Tatsächlich geleistet – bestätigt | Freigegebene Arbeitszeit mit Ende. |
| Tatsächlich geleistet – noch nicht bestätigt | Eigene Zeile. Zählt für die **vorläufige** Abweichung, nie für den bestätigten Saldo. |
| Angerechnete Abwesenheit | Urlaub/Krankheit (genehmigt) **nur bis gestern**. |
| Geplante zukünftige Abwesenheit | Wird getrennt ausgewiesen, **nicht** angerechnet, **nicht** in Beträgen. |
| Vorläufige Abweichung | Rechnerisch: (bestätigt + unbestätigt + angerechnet + Gutschriften − Abzüge) − Soll bis gestern. Immer als „vorläufig" gekennzeichnet. |
| Bestätigter Saldo | Gibt es **erst**, wenn der Monat zu Ende ist, alle Zeiten freigegeben sind, keine Zeit ohne Ende offen ist, keine Abwesenheit unentschieden ist und keine Berechnung ungeklärt ist. |

- **Pro Person** ein- und ausschaltbar; bei Aushilfen standardmäßig **aus**. Ein Wechsel ändert festgeschriebene Salden nicht und wird protokolliert.
- **Konto aus:** nur tatsächliche, bestätigte Zeit je Monat. Keine Sollstunden, keine Minusstunden.
- Ohne Wochenstunden oder ohne Arbeitstage ist das Soll **„nicht berechenbar"**.
- Gesetzliche Feiertage werden **nicht** automatisch vom Soll abgezogen (siehe § 5). Ein Abzug ist nur über eine begründete Kontobuchung „Sollminderung" möglich.
- Kontobuchungen (`soll_minderung`, `gutschrift`, `abzug`) brauchen immer einen Grund, sind unveränderbar und gehen nicht in festgeschriebene Monate.
- **Negative Abweichung:** Sie wird nie allein wegen der Rechendifferenz verbindlich. Das System zeigt, an wie vielen Soll-Arbeitstagen weder eine Zeit noch eine Abwesenheit steht (fehlende Einteilung? Betriebsausfall? vergessene Buchung?). Festschreiben eines negativen Monats verlangt ein **ausdrückliches Häkchen „Minusstunden geprüft" und eine Begründung**; beides steht im Personalprotokoll.
- **Festschreiben** ist erst **nach Monatsende** möglich und nur bei vollständiger Freigabe und geklärten Sachverhalten; die Reihenfolge der Monate ist zwingend (Vormonat zuerst).
- **Übertrag:** Sicher nur aus festgeschriebenen Monaten. Ist ein Vormonat nicht festgeschrieben, steht der Übertrag als „vorläufig" da und die Herkunft (Monat für Monat, fest/nicht fest) wird mit angezeigt.
- Urlaub und Krankheit werden mit der Tagesstundenzahl angerechnet; **Überstundenabbau wird nicht angerechnet** (er mindert den Saldo); **unbezahlte Abwesenheit** nimmt die Sollstunden dieser Tage heraus.
- Spätere Änderungen verändern einen festgeschriebenen Stand **nicht**; die Abweichung wird angezeigt.

## 4. Urlaub und Abwesenheiten

- Anspruch je Jahr wird **von Hand festgelegt und bestätigt** (Jahresanspruch + Übertrag, mit Notiz). Urlaub kann erst genehmigt werden, wenn der Anspruch des Jahres bestätigt ist.
- Urlaubstage = vereinbarte Arbeitstage im Zeitraum (nie pauschal eine Fünf-Tage-Woche). Sind keine Arbeitstage hinterlegt, ist eine Genehmigung nur mit **von Hand bestätigten Tagen und Begründung** möglich.
- Gesetzliche Feiertage werden **nicht** automatisch abgezogen (siehe § 5).
- Urlaub über den Jahreswechsel: in zwei Abschnitten eintragen.
- Mehr Urlaub als Resttage wird abgewiesen. Individuelle Anpassungen nur mit Begründung, unveränderbar.
- **Anteiliger Anspruch** bei Ein-/Austritt im Jahr: nur ein **Vorschlag** (volle Monate × Jahresanspruch ÷ 12, abgerundet auf halbe Tage). Er wird nie gebucht. Die rechtliche Berechnung (§ 5 BUrlG) ist offen.
- **Krankheit** mindert den Urlaub nicht, wird als „krank" ohne Diagnose erfasst und nur mit dem Recht „Vertrauliche Abwesenheitsinformationen" angezeigt.
- **Überstundenabbau** nur mit aktivem Arbeitszeitkonto.
- **Kein automatischer Verfall** von Resturlaub.

## 5. Bewusst offen gelassene Fragen (nicht verbindlich)

1. **Feiertage:** Bezahlte Feiertage und ihr Einfluss auf Soll, Urlaubstage und Entgeltfortzahlung werden nicht automatisch berücksichtigt. Der Steuerberater entscheidet, ob und wie sie in der Lohnvorbereitung auftauchen.
2. **Urlaubs-/Krankheitsentgelt:** Die Lohnvorbereitung setzt für Urlaubs- und Krankheitstage die Tagesstunden der vereinbarten Arbeitstage mit dem am jeweiligen Tag gültigen Stundensatz an. Das ist eine **Vereinfachung** – rechtlich maßgeblich kann ein Durchschnitt der letzten Monate sein (§ 11 BUrlG, § 4 EFZG). Der ausgewiesene Betrag ist ein **Vorschlag**.
3. **Monatsgehalt:** Wird als Festgehalt ausgewiesen, **nicht** nach Tagen gekürzt. Eintritt/Austritt im Monat oder Gehaltsänderung im Monat werden **gekennzeichnet**, nicht anteilig berechnet.
4. **Minijob-Grenze, Mindestlohn, Höchstarbeitszeit:** werden nicht geprüft.
5. **Schichten über Mitternacht und Monatswechsel:** Die gesamte Schicht zählt zum Monat ihres Beginns.
6. **Abwesenheiten mit von Hand bestätigten Tagen** zählen in der Lohnvorbereitung nur, wenn sie vollständig in einem Monat liegen.
7. **Unbezahlte Abwesenheit** nimmt die Sollstunden heraus (Annahme: Arbeitsvertrag ruht an diesen Tagen).
8. **Aufbewahrung/Löschfristen** für Personaldaten (Datenschutz): nicht automatisiert; nichts wird automatisch gelöscht.

## 6. Vergütungsdaten (vertraulich)

- Stundenlohn und Monatsgehalt stehen **nicht mehr** in `settings.json`, sondern **verschlüsselt** (Fernet, Schlüsseldatei `personal.key`) in `pers_verguetung` mit Gültig-ab-Datum. Der Verlauf ist unveränderbar (Auslöser); Sätze werden nie überschrieben.
- Das Recht „Löhne sehen" (`loehne.sehen`) ist zusätzlich zu den Personalrechten nötig, um Sätze zu sehen, zu ändern oder Beträge zu exportieren. Wer nur Arbeitszeiten freigeben darf, sieht **keine** Vergütung; ohne das Recht werden die Werte nicht einmal entschlüsselt.
- Das Personalprotokoll (`pers_log`) enthält **nie Beträge**.
- **`personal.key` ist nicht in der Datensicherung** (wie `zugang.key`). Er muss getrennt gesichert werden; ohne ihn sind die Sätze unlesbar. Fehlt er, wird **kein neuer erzeugt** (sonst würden die Sätze stillschweigend unlesbar).
- **Alte Kopien:** `update.sh` legt bei jedem Einspielen `settings_<Datum>.json` an. Kopien **vor** der Übernahme enthalten noch Klartextlöhne. Sie werden **nicht automatisch gelöscht**. `werkzeuge/personaldaten_pruefen.py` zeigt, wo noch welche liegen.
- Vor der Übernahme galten die Löhne als **seit unbekannt** gültig (Datum 1970-01-01 = „seit unbekannt"); echte Gültig-ab-Daten müssen nachgetragen werden, wenn Löhne rückwirkend geändert wurden.

## 7. Export für den Steuerberater (ergänzt 14.12.2026)

- **Ein laufender Monat ist immer vorläufig** – auch wenn alle bisherigen Zeiten bestätigt sind. Das gilt für Dateiname (`…_VORLAEUFIG.zip`), PDF-Titel, CSV-Spalte „Status“ und `LIES_MICH.txt`.
- Beträge sind getrennt: **bestätigte Arbeitsvergütung**, **angefallene Abwesenheit (bis gestern)** und **geplante zukünftige Abwesenheit (nicht in der Summe)**.
- Kontosalden erscheinen als „bestätigter Saldo“ (nur nach Monatsende/Freigabe/Klärung, sonst „nicht bestätigt“) und „vorläufige Abweichung“.


- Monatspaket je Unternehmen: `01_Lohnvorbereitung` (CSV und PDF), `02_Arbeitszeiten.csv`, `03_Abwesenheiten.csv`, `LIES_MICH.txt`, `PRUEFSUMMEN.sha256`.
- Ist der Monat nicht vollständig (offene Freigaben, Zeiten ohne Ende, unentschiedene Abwesenheiten), heißt die Datei **VORLAEUFIG** und trägt den Hinweis im Inhalt. Ein vorläufiger Export wird nie als vollständig dargestellt.
- Jeder Export ist ein eigener, unveränderbarer **Stand** (Stand1, Stand2 …). Spätere Korrekturen erzeugen einen neuen Stand; der alte bleibt erhalten und wird beim Herunterladen gegen seine Prüfsumme geprüft.
- Ohne das Recht „Löhne sehen" enthält das Paket **keine Sätze und keine Beträge**.
- Abwesenheitsliste: Krankheit nur als „Krankheit", ohne Notiz.
- Nur berechtigte Verwaltungsbenutzer (`personal.export`); **keine automatische Übermittlung**.
- Ob das Format vom Steuerberater/DATEV-Lohn so übernommen werden kann, ist **nicht geprüft**; es wird **keine DATEV-Konformität behauptet**.

## 8. Rechte

| Recht | Zweck | Geschäftsführung | Verwaltung | Standortleitung |
|---|---|:-:|:-:|:-:|
| `personal.stammdaten` | Mitarbeiterstammdaten, Übernahme | ja | ja | – |
| `personal.zeiten` | Arbeitszeiten ansehen, bestätigen, ändern | ja | ja | ja |
| `personal.urlaub` | Urlaub und Abwesenheiten | ja | ja | – |
| `personal.abwesenheit_details` | Art der Abwesenheit (v. a. Krankheit) sehen | ja | ja | – |
| `personal.konten` | Arbeitszeitkonto | ja | ja | – |
| `loehne.sehen` | Sätze, Beträge | ja | – | – |
| `personal.lohnvorbereitung` | Monatliche Lohnvorbereitung | ja | – | – |
| `personal.export` | Personalexport | ja | – | – |

Das frühere Recht `personal.verwalten` bleibt als „alt" erhalten; seine Inhaber bekommen **nicht automatisch** neue Rechte.
Die **Standortleitung** hatte bisher breitere Rechte an den alten Zeitseiten; sie bekommt jetzt nur noch `personal.zeiten` (Zeiten ansehen/bestätigen), keine Vergütung, keine Stammdaten.
Weitere Unternehmen bleiben gesperrt (Freigabeblocker B-6 bleibt bestehen).
