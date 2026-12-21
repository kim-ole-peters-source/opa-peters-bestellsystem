# Serverstabilität – Analyse und Korrekturen (21.12.2026)

Zweig `fix/bestellabgleich-serverstabilitaet-2026-12-21` · **nicht eingespielt, nicht freigegeben**

## 1. Was nachgewiesen ist und was nicht

**Wichtig:** Aus der Entwicklungsumgebung gibt es **keinen Zugang zum Server** (keine Anmeldung per SSH). Die Serverprotokolle der Ausfälle wurden deshalb **noch nicht ausgewertet**. Die Ursache der Ausfälle ist damit **nicht abschließend nachgewiesen**. Nachgewiesen ist:

| | Status | Quelle |
|---|---|---|
| Linux hat am 18.12. Python-Prozesse des Dienstes wegen Speichermangels beendet | **nachgewiesen** (Serverbefund vom 18.12.) | `docs/SICHERUNG_SPEICHER_PRUEFBERICHT_2026-12-18.md` |
| Die Sicherung lud das Paket (1,2 GB) mehrfach komplett in den Speicher | **nachgewiesen im Code**, korrigiert am 18.12. (`0b644e9`) | ebenda |
| Diese Korrektur läuft auf dem Server | **nein** – laut Bericht nicht installiert; sie ist im neuesten Zweig enthalten und kommt mit diesem Update | Repository |
| Der Mailabruf lud beim ersten Lauf nach **jedem** Programmstart das **ganze Postfach mit allen Anhängen** gleichzeitig in den Speicher | **nachgewiesen im Code und gemessen** (Nachbau: 200 Mails à 3 MB → 619 MB Spitze; neu: 24 MB) | `mailbasis.py`, Abschnitt 3 |
| Daraus kann ein Kreislauf entstehen: Speichermangel → Neustart → wieder ganzes Postfach → Speichermangel | **möglich, nicht nachgewiesen** | Serverprotokolle nötig |
| Der ganze Server (auch SSH) war nicht erreichbar | **berichtet vom Betreiber**; typisch, wenn der Speicher vollständig erschöpft ist und kein Auslagerungsspeicher existiert – **nicht nachgewiesen** | Serverprotokolle nötig |
| 30 tägliche + 12 monatliche Sicherungen à 1,2 GB können bis etwa 50 GB belegen | **Rechnung, nicht gemessen** | `sicherung.py` |

**Nächster Schritt für den Nachweis:** einmal `opa-update diagnose` (nach dem Einspielen) bzw. vorher den Diagnosebefehl aus Abschnitt 5. Erst mit diesem Bericht lassen sich Absturz des Programms und Ausfall des ganzen Servers sicher unterscheiden.

## 2. Unterschied Programmabsturz – Serverausfall

| | Programmabsturz | Serverausfall |
|---|---|---|
| Woran erkennbar | Seite zeigt Fehler 502; SSH funktioniert | weder Seite noch SSH erreichbar |
| Im Bericht | `NRestarts` > 0, OOM-Meldungen ohne Neustart des Servers | „ABRUPT“ beendete Serverstarts, oft mit OOM-Meldungen kurz davor |
| Folge für Bestellungen | Webseite hält die Bestellungen fest, Abgleich holt sie nach | dasselbe – sobald der Server wieder läuft |

## 3. Korrekturen im Programm

| Bereich | vorher | jetzt |
|---|---|---|
| Mailabruf | ganzes Postfach (erster Lauf nach jedem Start) gleichzeitig im Speicher | eine Nachricht nach der anderen; Mails über 40 MB werden übersprungen und gemeldet (`OP_MAIL_MAX_MB`); erster Lauf nur 30 Tage |
| Prüfung „schon gesendet?“ | ganzer Gesendet-Ordner wurde geladen | gezielte Suche nach der Kennung der Mail beim Mailanbieter |
| Sicherung | Schreibsperre für die gesamte Kopie (> 1 GB, Minuten) | Sperre nur für die Datenbankkopie; Dateien danach ohne Sperre; vor jeder Sicherung Platzprüfung (3 × letzte Paketgröße + 1 GB), sonst sichtbarer Abbruch statt voller Platte |
| Gleichzeitigkeit | Sicherung, Wiederherstellungsprobe, Mailabruf, Suchindex konnten gleichzeitig laufen – auch neben dem Update | immer nur **eine** schwere Arbeit, auch über Programmgrenzen (Dienst und `opa-update`); regelmäßige Arbeiten werden bei zu wenig freiem Speicher (< 300 MB) ausgelassen und später nachgeholt |
| Bestellschnittstelle | wartete beliebig lange auf die Schreibsperre | höchstens 5 Sekunden, dann Eingangspuffer (nichts geht verloren) |
| Überwachung | keine | Serverwächter misst jede Minute Speicher, Auslagerung, Platte, Programmspeicher, Last; Warnung als Meldung (höchstens alle 6 Stunden je Art); Messprotokoll `systemzustand.log` (2 MB, rotierend); Anzeige auf *System*; Adresse `/gesundheit` (nur ok/nicht ok) |
| Update | prüfte Platz, nicht Speicher | bricht bei weniger als 350 MB freiem Arbeitsspeicher ab, ohne etwas zu ändern |

## 4. Kontrollierte Neustarts (Vorschlag, wird nicht automatisch eingerichtet)

`opa-update stabilitaet` zeigt den Vorschlag und richtet erst nach Eingabe von `JA-STABIL` ein:
- nach einem Absturz Neustart nach 10 Sekunden, **höchstens 5 Mal in 10 Minuten** (keine Endlosschleife),
- Speichergrenze für das Programm (50 % bremsen, 60 % beenden) – dann wird nur das Programm neu gestartet, **nicht** der ganze Server blockiert,
- beim Speichermangel wird zuerst das Programm beendet, der Fernzugang (SSH) bleibt möglichst erhalten.
Rückgängig: `opa-update stabilitaet entfernen`. Wirksam erst beim nächsten Neustart des Dienstes.

## 5. Diagnose (nur lesen)

Vor dem Einspielen, nach der Anmeldung auf dem Server:
```
curl -fsSL https://raw.githubusercontent.com/kim-ole-peters-source/opa-peters-bestellsystem/<Commit>/werkzeuge/server_diagnose.sh | bash
```
Nach dem Einspielen: `opa-update diagnose`. Der Bericht liegt unter `/var/lib/opa-peters/diagnose/` (nur für root lesbar) und enthält keine Kennwörter, Kundendaten, Mailinhalte oder Befehlszeilen.

## 6. Reicht der Server?

**Noch nicht beurteilbar** – dafür fehlen die Messwerte (Arbeitsspeicher, Auslagerung, Platte). Gemessen ist nur das Programm selbst: mit diesen Korrekturen höchstens etwa 100 MB beim Nachladen von 2.000 Bestellungen und bei der Sicherung von 1,2 GB. Faustregel nach dem Diagnosebericht:
- **unter 2 GB Arbeitsspeicher oder kein Auslagerungsspeicher:** Erweiterung bzw. Auslagerungsdatei (2 GB) empfehlenswert,
- **Platte über 80 % belegt:** größere Platte oder weniger aufbewahrte Sicherungen (`SICHERUNG_TAEGLICH`, `SICHERUNG_MONATLICH`) – nur nach Entscheidung,
- **Last dauerhaft über der Zahl der Prozessorkerne:** mehr Kerne.
Eine konkrete Empfehlung folgt mit dem Diagnosebericht.

## 7. Nachweis vom Server (21.12.2026, nachmittags)

- **Nachgewiesen:** `opa-peters.service` wurde am 21.12. um 11:13 UTC wegen Speichermangels beendet (`oom-kill`) und um 11:35 UTC erneut (`KILL`); 98 Sekunden nach einem Neustart belegte das Programm 707 MB (Server: 1,8 GB Arbeitsspeicher, 4 GB Auslagerung). Ursache: Der Mailabruf des Live-Stands `21b3a8a` las eine Minute nach jedem Start alle Postfächer komplett in den Speicher.
- Nach dem Update `caa9a8d`: 139 MB fünf Minuten nach dem Start.
- Danach neues Problem: 91 % Prozessorlast und „database is locked“ – die Rechnungserkennung prüfte alle Anhänge der letzten 30 Tage in **einer** Transaktion. Korrigiert (siehe CHANGELOG), Notbremse `OP_MAIL_ABRUF_MINUTEN=0` bis zum Einspielen.
