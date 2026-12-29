# Mandantenbezug der Abfragen – verbindliche Liste

**Stand:** 29.12.2026 17:00 · **Offene Abfragen:** 0

Automatisch erzeugt mit `python3 werkzeuge/mandanten_bericht.py`.
Nach jedem Arbeitspaket neu erzeugen, dann stimmt der Stand.

**Was hier steht:** jede Datenbankabfrage auf eine Tabelle, die einem
Unternehmen gehört, in deren Umgebung `unternehmen_id` nicht vorkommt.

**Was das bedeutet:** heute kann daraus nichts austreten, weil es nur
ein Unternehmen gibt. Vor dem zweiten Unternehmen muss diese Liste leer
sein – und zusätzlich müssen die unternehmensübergreifenden
Zugriffstests bestanden sein. Die Liste allein ist **kein**
Sicherheitsnachweis: dass eine Abfrage hier fehlt, heißt nur, dass sie
`unternehmen_id` erwähnt.

**Bearbeitungsstand:** `offen` = noch nicht abgesichert · `erledigt` = abgesichert und getestet.
Eine abgesicherte Abfrage verschwindet beim nächsten Erzeugen von
selbst aus der Liste.

## Überblick je Arbeitspaket

| Arbeitspaket | Offene Abfragen | Betroffene Tabellen |
|---|---:|---|

| **Summe** | **0** | |

---

*Erzeugt von `werkzeuge/mandanten_bericht.py`. Nicht von Hand ändern –
die Datei wird beim nächsten Lauf überschrieben.*
