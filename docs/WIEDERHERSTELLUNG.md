# Wiederherstellung – was tun, wenn Daten weg sind

**Für den Betreiber. Keine Fachkenntnisse nötig.**
Stand: 08.12.2026 · gehört zu AP02

Diese Anleitung beschreibt vier Fälle. Suchen Sie den, der auf Ihre Lage
passt, und arbeiten Sie nur diesen Abschnitt ab.

| Was ist passiert? | Abschnitt |
|---|---|
| Nach einer Aktualisierung geht etwas nicht mehr | 1 |
| Einzelne Daten sind versehentlich gelöscht worden | 2 |
| Die Datenbank ist beschädigt, das Programm startet nicht | 3 |
| Der Server ist komplett weg | 4 |

> **Die eine Regel, die immer gilt:** Bevor Sie etwas einspielen, legen Sie
> eine Sicherung des **heutigen** Stands an. Sonst ist der heutige Stand nach
> dem Einspielen unwiederbringlich weg. In der Verwaltung:
> *Sicherheit → Datensicherung → Sicherung jetzt anlegen*.

---

## 1. Nach einer Aktualisierung geht etwas nicht mehr

Das ist der harmloseste Fall. Die Daten sind unberührt, nur das Programm ist
neu. Sie machen nur das Programm wieder alt:

```bash
cd /opt/opa-peters/app
sudo ./update.sh zurueck
```

Das Skript tut drei Dinge:

1. legt vorher eine Sicherung an,
2. holt die Anmeldedaten in das alte Format zurück – ohne diesen Schritt
   käme nach dem Zurückrollen niemand mehr herein, weil der alte
   Programmstand die neu verschlüsselten Passwörter nicht lesen kann,
3. setzt das Programm auf den vorherigen Stand und startet es.

**Was bleibt:** alle Bestellungen und Arbeitszeiten, die seit der
Aktualisierung entstanden sind. Die Datenbank wird nicht angefasst.

**Worauf Sie achten müssen:** Am Ende kommt eine Meldung, welche
Standort-Passwörter zurückgeholt wurden. Standorte, die Sie **nach** der
Aktualisierung neu angelegt haben, stehen nicht in der alten Sicherung – für
die müssen Sie das Passwort im alten Stand einmal neu setzen. Das Skript sagt
Ihnen genau, welche das sind. Und: war vorher die alte Verwaltungs-PIN in
Kraft, gilt die danach wieder. Ändern Sie sie bald.

---

## 2. Einzelne Daten sind versehentlich gelöscht worden

Spielen Sie **nicht** die ganze Sicherung ein – damit würden Sie alles
Neuere mitlöschen. Gehen Sie stattdessen so vor:

1. Verwaltung → *Sicherheit → Datensicherung*.
2. Bei der passenden Sicherung auf **Prüfen** klicken. Das packt die Sicherung
   in einen Prüfordner aus, ohne den Betrieb anzufassen, und zeigt eine
   Tabelle mit 14 Kontrollen.
3. Melden Sie sich bei mir (Ihrem Entwickler) mit dem Datum der Sicherung und
   der Angabe, welche Daten fehlen. Einzelne Datensätze holt man gezielt
   zurück, nicht mit der Schaufel.

Wenn es pressiert und Sie selbst ran wollen: Abschnitt 3 beschreibt das
vollständige Einspielen – aber lesen Sie vorher den Kasten zur Verlustvorschau.

---

## 3. Die Datenbank ist beschädigt oder das Programm startet nicht

### 3.1 Erst nachsehen, was los ist

```bash
sudo systemctl status opa-peters
sudo journalctl -u opa-peters -n 50 --no-pager
```

Die letzten Zeilen sagen meist, woran es liegt. Notieren Sie sie – auch wenn
Sie sie nicht verstehen; für mich sind sie der entscheidende Hinweis.

### 3.2 Sicherung des heutigen Stands

Auch von einer beschädigten Datenbank. Lieber eine kaputte Kopie zu viel als
eine fehlende.

```bash
sudo cp -a /var/lib/opa-peters /var/lib/opa-peters.kaputt_$(date +%F)
```

### 3.3 Verlustvorschau: was kostet das Einspielen?

> **Dieser Schritt ist der wichtigste der ganzen Anleitung.**
> Eine alte Sicherung einzuspielen heißt: der heutige Datenbestand wird
> ersetzt. Alles, was seit dem Zeitpunkt der Sicherung entstanden ist, ist
> danach weg – lautlos, ohne Rückfrage. Rechnen Sie es vorher aus:

```bash
cd /opt/opa-peters/app
sudo .venv/bin/python werkzeuge/verlustvorschau.py \
  /var/lib/opa-peters \
  /var/lib/opa-peters/sicherungen/pakete/<dateiname der sicherung>
```

Sie bekommen eine Tabelle: wie viele Bestellungen, Arbeitszeiten und Buchungen
heute da sind, wie viele in der Sicherung, und wie viele verloren gehen. Dazu
das Datum des jeweils letzten Eintrags. Ist das Paket verschlüsselt, hängen Sie
das Kennwort als weiteres Wort an.

Entscheiden Sie erst danach.

### 3.4 Einspielen

```bash
sudo systemctl stop opa-peters
cd /opt/opa-peters/app
sudo .venv/bin/python - <<'ENDE'
import sicherung as sic, tarfile, shutil, os
# Pfad der Sicherung hier eintragen:
paket = "/var/lib/opa-peters/sicherungen/pakete/DATEINAME"
ziel = "/tmp/einspielen"
shutil.rmtree(ziel, ignore_errors=True)
os.makedirs(ziel)
with tarfile.open(paket, "r:gz") as a:
    sic._sicher_auspacken(a, ziel)
print("Ausgepackt nach", ziel, "- Inhalt:", os.listdir(ziel))
ENDE
```

Danach die Dateien aus `/tmp/einspielen` nach `/var/lib/opa-peters`
zurückkopieren und starten:

```bash
# 1. Dateien (Einstellungen, Dokumente, Bilder, Archive)
sudo rsync -a /tmp/einspielen/daten/ /var/lib/opa-peters/
# 2. Die DATENBANKEN liegen im Paket in einem eigenen Ordner "datenbanken" – sie gehören NICHT in "daten" und werden vom Schritt 1 nicht erfasst!
sudo cp /tmp/einspielen/datenbanken/bestellsystem.db /var/lib/opa-peters/bestellsystem.db
sudo cp /tmp/einspielen/datenbanken/buchhaltung.db /var/lib/opa-peters/buchhaltung/buchhaltung.db
sudo rm -f /var/lib/opa-peters/bestellsystem.db-wal /var/lib/opa-peters/bestellsystem.db-shm /var/lib/opa-peters/buchhaltung/buchhaltung.db-wal /var/lib/opa-peters/buchhaltung/buchhaltung.db-shm
sudo chown -R opa-peters:opa-peters /var/lib/opa-peters
sudo systemctl start opa-peters
sudo systemctl status opa-peters
```

Dann in der Verwaltung nachsehen: sind die letzten Bestellungen da, stimmen
die Arbeitszeiten, geht die Buchhaltung auf?

---

## 4. Der Server ist komplett weg

Das ist der Fall, für den die Sicherungen eigentlich da sind. Er hat eine
Reihenfolge, und die ist wichtig.

### 4.1 Was Sie dafür brauchen

| Was | Wo es liegt | Ohne das … |
|---|---|---|
| Ein Sicherungspaket | Ihr Rechner oder externer Speicher, **nicht** der Server | … gibt es keine Daten |
| Das Kennwort des Pakets | Ihr Passwortspeicher | … lässt sich das Paket nicht öffnen |
| Das Schlüsselpaket | separat abgelegt, siehe 4.2 | … bleibt die Buchhaltung verschlüsselt |
| Zugang zum STRATO-Server | Ihre STRATO-Zugangsdaten | … gibt es keinen neuen Server |
| Die Zugangsdaten der Dienste | Ihr Passwortspeicher, siehe `docs/ZUGANGSDATEN.md` | … laufen Mail, Push und Webshop nicht |

**Ein Sicherungspaket allein genügt nicht.** Es enthält absichtlich **keine**
Schlüssel – sonst wäre jede heruntergeladene Sicherung ein Generalschlüssel.
Die Prüfung der Sicherung weist das ausdrücklich nach ("Schlüssel NICHT im
Paket").

### 4.2 Wie Sie an die Schlüssel kommen

Die Schlüssel liegen in einem **eigenen, eigens verschlüsselten Paket**, das
Sie in der Verwaltung unter *Sicherheit → Datensicherung → Schlüssel sichern*
mit einem eigenen Kennwort herunterladen. Darin:

* `buchhaltung/zugang.key` – ohne diese Datei bleiben die abgeholten Belege
  und Mailzugänge der Buchhaltung unlesbar,
* `app_secret` – ohne diese Datei werden alle Anmeldungen und Formulare
  ungültig; alle müssen sich neu anmelden. Das ist unschön, aber kein
  Datenverlust.

**Das müssen Sie heute erledigen, nicht im Notfall:**

1. Schlüsselpaket herunterladen, Kennwort frei wählen.
2. Paket an **zwei** Orten ablegen, die nicht der Server sind: zum Beispiel
   Ihr Rechner und ein USB-Stick im Betrieb, oder Ihr Passwortspeicher.
3. Das Kennwort **nicht** daneben, sondern in den Passwortspeicher.
4. Einmal im Quartal nachsehen, ob Sie das Paket noch öffnen können.

Solange das nicht erledigt ist, bleibt dieser Punkt in
`docs/FORTSCHRITT.md` als offen geführt. Niemand außer Ihnen kann ihn
abschließen – ich habe keinen Serverzugang.

### 4.3 Reihenfolge der Wiederherstellung

1. **Neuen Server bei STRATO aufsetzen.** Debian/Ubuntu, Python 3 vorhanden.
2. **Programm holen:** `git clone <Repository-Adresse> /opt/opa-peters/app`
3. **Umgebung herstellen:**
   ```bash
   cd /opt/opa-peters/app
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
4. **Datenordner anlegen:** `sudo mkdir -p /var/lib/opa-peters`
5. **Sicherungspaket einspielen** – wie in 3.4, nur dass der Ordner leer ist
   und es nichts zu verlieren gibt. Die Verlustvorschau können Sie hier
   überspringen.
6. **Schlüsselpaket einspielen:** die beiden Dateien aus 4.2 an ihren Platz
   legen (`/var/lib/opa-peters/buchhaltung/zugang.key` und
   `/var/lib/opa-peters/app_secret`), Rechte setzen:
   ```bash
   sudo chmod 600 /var/lib/opa-peters/app_secret
   sudo chmod 600 /var/lib/opa-peters/buchhaltung/zugang.key
   sudo chown -R opa-peters:opa-peters /var/lib/opa-peters
   ```
7. **Zugangsdaten der Dienste eintragen:** siehe `docs/ZUGANGSDATEN.md`.
   Mail, Push und Webshop-Schnittstelle brauchen ihre Geheimnisse als
   Umgebungsvariablen – die stehen bewusst nirgends im Programm.
8. **Dienst einrichten und starten** (die Datei `opa-peters.service` liegt im
   Repository), dann:
   ```bash
   sudo systemctl enable --now opa-peters
   sudo systemctl status opa-peters
   ```
9. **Nachsehen:** Anmeldung an beiden Standorten, letzte Bestellungen da,
   Arbeitszeiten da, Buchhaltung öffnet Belege, Tagesmail kommt an.

### 4.4 Wenn Sie den Schlüssel nicht mehr haben

Dann ist Folgendes verloren: die verschlüsselt gespeicherten Mailzugänge der
Buchhaltung und die damit abgeholten Belegdaten. **Nicht** verloren:
Bestellungen, Arbeitszeiten, Artikel, Rezepte, Inventuren, Kundenbestellungen
und Buchungen – die liegen unverschlüsselt in der Datenbank.

Die Mailzugänge tragen Sie dann einmal neu ein. Unangenehm, aber kein
Betriebsstillstand. Genau deshalb steht 4.2 oben in dieser Anleitung.

---

## 5. Was wann automatisch passiert

| Wann | Was |
|---|---|
| jede Nacht | Sicherungspaket mit beiden Datenbanken, Einstellungen, Dokumenten, Bildern und Belegarchiv |
| bei jedem `./update.sh` | Kopie beider Datenbanken und der Einstellungen nach `/var/lib/opa-peters/sicherungen` |
| laufend | 30 Tagessicherungen und 12 Monatssicherungen werden behalten, der Rest wird aufgeräumt |
| nie automatisch | Ablage **außerhalb** des Servers. Das müssen Sie einrichten – ein Server, der abbrennt, nimmt seine eigenen Sicherungen mit. |

Die Aufbewahrung ist mit 402 künstlichen Paketen durchgespielt: 40 blieben
übrig, 12 Monate waren abgedeckt.

---

Ergänzung 12.12.2026: Jede Sicherung hat eine dauerhaft eindeutige Kennung; Aufräumen löscht nie ein Paket, das gerade gelesen wird. Entfernte Pakete stehen in der Historie als „entfernt“. Neu in der Sicherung: der Ordner `ablage` (Dokumentenablage). **Ältere Pakete (vor dem 12.12.2026) enthalten `ablage` nicht** – solange auf dem Server nur diese existieren, vor einem Update zusätzlich eine neue Sicherung erzeugen.

---

## 6. Ergänzung nach der bedingten Abnahme (08.12.2026)

* **Alle Pakete sind verschlüsselt**, auf dem Server wie am zweiten Ort (Endung `.verschluesselt`). Zum Zurückspielen wird das Kennwort `SICHERUNG_KENNWORT` gebraucht. **Ohne dieses Kennwort ist eine Sicherung wertlos** – es gehört in den Passwortspeicher, getrennt von den Paketen, und muss bei der Wiederherstellung nach Totalverlust vorliegen.
* Ist das Kennwort nicht gesetzt oder zu schwach, wird nicht gesichert. Die Verwaltung zeigt das deutlich an.
* **Externe Sicherung:** scheitert sie, zeigt die Verwaltung „externe Sicherung fehlgeschlagen“ mit Fehlertext, auch wenn die lokale Sicherung gelang. Der zweite Ort hat keine Aufbewahrungsgrenze (S15) und muss vom Betreiber aufgeräumt werden.
* Die Wiederherstellungsprüfung entschlüsselt in einen Prüfstand und **löscht ihn danach**.
* Noch nicht praktisch geprüft: die vollständige Wiederherstellung auf dem Server mit Programmstart und Funktionstests (O-5 in `FORTSCHRITT.md`).


## AP09 – Was zusätzlich gesichert und zurückgespielt wird

Die neuen Tabellen (`kalk_*`, `rg_*`) und Spalten liegen in `bestellsystem.db` und sind damit in jeder Sicherung. Die Originalrechnungen liegen in `ablage/buchhaltung` (gehört zum gesicherten Ordner `ablage`). Die Datenbank-Auslöser, die festgeschriebene Inventuren schützen, sind Teil der Datenbank und werden mit zurückgespielt (geprüft in `sicherungstest.py`, S13d2). Beim Einspielen einer älteren Sicherung gehen neuere Rechnungen, Preisfreigaben und Inventurabschlüsse verloren – vorher `werkzeuge/verlustvorschau.py` ansehen.


## 7. Ergänzung AP10 – Buchhaltungsdaten (12.12.2026)

> **Seit 29.12.2026:** Der Bereich Buchhaltung ist entfernt, seine Daten bleiben auf dem Server und in jeder Sicherung. Ansehen lassen sie sich im Programm nur, wenn mit `opa-update zurueck` der vorherige Programmstand läuft. „Buchhaltung öffnet Belege“ entfällt als Prüfpunkt nach einer Wiederherstellung. `zugang.key` trotzdem weiter aufbewahren. Den Ordner `buchhaltung/` nicht löschen (Aufbewahrungsfristen mit dem Steuerberater klären).

* Die verschlüsselte Sicherung enthält die Buchhaltungsdatenbank (mit den neuen Tabellen für Bankdateien, Zuordnungsprotokoll, verworfene Paare und Exportstände), die Dokumentenablage (Belege, Kontoauszüge im Original) und den Ordner `buchhaltung/export` (alle erzeugten Steuerberaterpakete). Die Verknüpfung Beleg ↔ Dokument (`belege.doc_id`) steckt in der Datenbank und kommt mit zurück (`sicherungstest.py`, S14).
* Die Schlüsseldatei `zugang.key` ist **nicht** in der Sicherung; sie muss wie bisher getrennt aufbewahrt werden (siehe `ZUGANGSDATEN.md`).
* **Aufbewahrung:** Die Software löscht Belege und Kontoauszüge nie selbst, auch nicht beim Lösen einer Zuordnung. Wie lange welche Unterlagen aufbewahrt werden müssen und ob die Ablage steuerrechtlich ausreicht (GoBD), ist **nicht geprüft** – bitte mit dem Steuerberater klären. Exportpakete sind Arbeitskopien für den Steuerberater, keine Archivierungslösung.

## 8. Ergänzung AP11 – Personaldaten und der Schlüssel `personal.key` (12.12.2026)

* Die verschlüsselte Sicherung enthält die Personaltabellen (Stammdaten, Zeiten, Urlaub, Konten, Exportstände) und den Ordner `personal_export`.
* Die **Vergütungsbeträge liegen verschlüsselt in der Datenbank**; der Schlüssel `personal.key` liegt im Datenordner, ist aber **bewusst nicht in der Sicherung** (wie `zugang.key`). **Ohne diese Datei sind alle Löhne unlesbar.** Bitte `personal.key` einmal getrennt sichern (z. B. Passwortmanager/Tresor) und **nicht** zusammen mit der Datensicherung ablegen.
* Beim Wiederherstellen: zuerst Datenbank zurückspielen, dann `personal.key` an dieselbe Stelle legen (Rechte 600). Fehlt die Datei, zeigt das Programm eine klare Meldung und erzeugt **keinen neuen Schlüssel** (sonst würden die Löhne unlesbar).
* **Rückrollen auf den Stand vor AP11:** vorher `python3 werkzeuge/verguetung_zurueck.py <Datenordner> --ausfuehren` (schreibt die gültigen Stundenlöhne zurück in `settings.json`; dort stehen sie dann wieder im Klartext). Ohne diesen Schritt hätte der alte Stand keine Stundenlöhne.
* **Alte Kopien:** Sicherungskopien von `update.sh` (`settings_<Datum>.json`) aus der Zeit vor der Übernahme enthalten noch die Löhne im Klartext. Sie werden nie automatisch gelöscht; `werkzeuge/personaldaten_pruefen.py <Datenordner>` zeigt, wo sie liegen.

## 9. Ergänzung AP12 – Suche und Meldungen (14.12.2026)

Die Tabellen `bn_*` (Meldungen, Lesestand, Einstellungen, Geräte, Sendewarteschlange) liegen in der Hauptdatenbank und sind in jeder Sicherung enthalten (im Test geprüft). Der Suchindex (`such_*`) ist abgeleitet: Fehlt er nach einer Wiederherstellung oder ist er leer, baut er sich nach dem Start selbst neu auf (kurz nach dem Start, im Hintergrund). Nach einer Wiederherstellung müssen Push-Geräte nicht neu angemeldet werden, sofern der Push-Schlüssel (VAPID) derselbe bleibt; **die Push-Schlüssel selbst gehören in die getrennte Schlüsselsicherung** (liegen unter `/etc/opa-peters/`, nicht in der Datensicherung).


## 10. Ergänzung AP13 – Rückrollen mit neuen Daten: Was bleibt, was ist zu tun (14.12.2026)

**Grundsatz:** Beim normalen Zurückrollen (`./update.sh zurueck`) wechselt nur das **Programm**; die Datenbank bleibt, wie sie ist. Dadurch geht nichts verloren,
was seit dem Update entstanden ist. Ein altes Backup über die laufende Datenbank zu spielen würde genau diese neuen Daten vernichten – das geschieht **nie** ohne vorherige
Verlustvorschau (`werkzeuge/verlustvorschau.py`).

**Praktisch nachgewiesen** (`werkzeuge/ap13_rueckrollen.py`, künstliche Daten, Stand AP12 ↔ AP13, 23 Prüfungen): Nach dem Update entstanden neue Aufträge mit
Produktionsaufgaben, Arbeitszeiten, geänderte Mitarbeiterdaten, ein neuer verschlüsselter Lohn, ein neues Konto und ein geändertes Kennwort. Mit dem **alten** Programm auf derselben
Datenbank: Anmeldung (neues Kennwort gilt, altes nicht mehr), neues Konto, Standortanmeldung, neue Aufträge und ihre Aufgaben, Lohn und Personaldaten lesbar, Arbeitszeit am Gerät und
Abholung funktionieren; Weiterarbeiten im alten Stand und erneutes Vorwärts auf AP13 verliert nichts; Integritätsprüfung der Datenbank „ok“.

**Wichtig für den Alltag (Grenzen):**
- Das Ergebnis gilt für AP12 ↔ AP13, deren Änderungen an der Datenbank nur **ergänzend** sind. Für ältere Sprünge (z. B. vor AP11) gilt zusätzlich Abschnitt 8 (`werkzeuge/verguetung_zurueck.py`) und `werkzeuge/zugaenge_zurueck.py` (Anmeldedaten im alten Format).
- **Sicherheitsrückschritt beim Zurückrollen:** Der alte Stand kennt die **Standortzuordnung** (AP13) nicht. Konten mit eingeschränkten Standorten sähen dort **wieder alle Standorte**. Während ein alter Stand läuft, bitte Standortleitungs-Konten **nicht** nutzen oder sperren.
- Neue Tabellen des neuen Stands (z. B. Standortzuordnung, Meldungen) bleiben unverwendet liegen, nichts wird gelöscht.
- **Garantie:** Ein verlustfreies Zurückrollen ist **nur** für die oben getesteten Schritte nachgewiesen – nicht für Ihre echten Daten und nicht auf dem Server.

**Wenn doch ein Backup eingespielt werden muss (Neustart- und Abgleichsplan):**
1. Dienst anhalten. 2. **Sicherung des heutigen Stands** (3.2). 3. **Verlustvorschau** laufen lassen (3.3): sie nennt Aufträge, Arbeitszeiten, Rechnungen, die nach dem Backup entstanden sind.
4. Backup einspielen (3.4, **mit den Datenbanken**) und die Schlüssel aus dem Schlüsselpaket zurücklegen. 5. Dienst starten, nachsehen (Anmeldung, letzte Aufträge, Lohnvorbereitung öffnet).
6. **Abgleich:** die in Schritt 3 genannten neuen Datensätze aus der „Sicherung des heutigen Stands“ ansehen und fehlende Aufträge/Arbeitszeiten nachtragen (Arbeitszeiten über *Personal → Zeit manuell*, Aufträge erneut aus der Internetseite übergeben – die Übergabe ist doppelt-sicher). 7. Standorte informieren, dass in diesem Zeitraum Bestelltes ggf. neu zu erfassen ist.

## 11. Ergänzung AP13 – Schlüsselpaket mit Push-Schlüsseln und Mailzugang; Externe Tagessicherung (14.12.2026)

**Schlüsselpaket (getrennt von den Datensicherungen, Seite *Sicherheit → Sicherung*, eigenes Kennwort):** enthält jetzt außer `personal.key`, `zugang.key`, `app_secret` auch die
Dateien **außerhalb** des Datenordners, die in keiner Datensicherung stehen: `push_private.pem`, `push_public.pem` (Pfade laut `PUSH_VAPID_*_KEY_FILE`, sonst `/etc/opa-peters/`) und
`/etc/opa-peters/mail.env`. Sie werden aufgenommen, **sobald es sie gibt**. Zurücklegen: `sic.schluessel_zurueckspielen` (überschreibt nie eine abweichende vorhandene Datei, Rechte 600).
Getestet (künstliche Dateien): `werkzeuge/ap13_ende_zu_ende.py` E7 – Paket enthält die Push-Schlüssel, nach dem Zurücklegen identisch, danach startet die neue Instanz und der Lohn ist lesbar.
**Nicht getestet:** mit den echten Dateien, die es noch nicht gibt (Push-Schlüssel sind noch nicht erzeugt).

**Weiterhin nötig:** Umgebungswerte (z. B. Webshop-Geheimnis, Kennwort der Sicherung) stehen nur in der Dienstkonfiguration; die Liste der Namen steht in `WIEDERHERSTELLUNG.txt` im Schlüsselpaket, die Werte
bewahren Sie getrennt auf (Passwortmanager). Ohne `SICHERUNG_KENNWORT` sind die Pakete nicht lesbar.

**Externe Tagessicherung (vorbereitet, noch nicht eingerichtet, ohne Kosten):** `werkzeuge/extern_sicherung.sh` kopiert täglich die **bereits verschlüsselten** Pakete an einen unabhängigen Ort.
Es kopiert nur `*.verschluesselt` (jedes Paket wird vorher auf die Verschlüsselungskennung geprüft; Klartext bricht ab), prüft die Prüfsumme am Ziel und schreibt den Zeitpunkt in `sicherungen/extern_zuletzt`. **Hinweis:** Die Warnung des Programms bei veralteter externer Sicherung (36 Stunden) gilt nur, wenn der Zielort als Ordner eingebunden und in `SICHERUNG_EXTERN` eingetragen ist – dann übernimmt das Programm das Kopieren selbst und dieses Skript wird nicht gebraucht. Für Ziele über SSH/rclone gibt es diese Warnung noch **nicht**; bis dahin prüfen Sie wöchentlich, ob am Ziel ein Paket von heute liegt.
Zugangsdaten stehen nicht im Skript, sondern in `/etc/opa-peters/extern.env` (Rechte 600, nicht im Repository): `EXTERN_ZIEL`, optional `EXTERN_SSH_SCHLUESSEL`, `EXTERN_BEHALTEN`.
Einrichtung: `werkzeuge/extern/opa-peters-extern.{service,timer}` nach `/etc/systemd/system/` kopieren, `systemctl enable --now opa-peters-extern.timer` (täglich 4:30, nach der Nachtsicherung um 3:00).
Mögliche **kostenlose** Ziele (Sie entscheiden, nichts wird ohne Ihre Zustimmung gebucht): (a) Ihr Mac holt die Pakete per `rsync` über SSH selbst ab; (b) ein vorhandener STRATO-Speicher (HiDrive/FTP-Anteil im Tarif, falls enthalten);
(c) ein Cloud-Speicher, den Sie schon besitzen (über `rclone`; die Pakete sind verschlüsselt, der Anbieter kann sie nicht lesen).
Getestet: Probelauf und Kopie auf ein lokales Ziel, Klartext wird verweigert, Aufräumen nach `EXTERN_BEHALTEN`. **Nicht getestet:** `rsync` über SSH und `rclone` gegen ein echtes Ziel (kein Zugang).


## 12. Ergänzung Abschluss (14.12.2026) – Einspielen und Zurück

* `update.sh einspielen` erzeugt **vor** dem Umschalten ein verschlüsseltes Datenpaket (Kennung `…_update_…`), **prüft dessen Wiederherstellung**, legt ein getrenntes **Schlüsselpaket** an (`/var/lib/opa-peters/update/schluessel/`, eigenes Kennwort – nicht das der Datensicherung) und – bei stehendem Dienst – eine letzte Kopie in `sicherungen/vor-update/`.
* **Zurück** (`update.sh zurueck`) tauscht nur das Programm. Die Datenbank wird **nicht** ersetzt: alles seit dem Einspielen Eingegebene bleibt. Konten mit Standortzuordnung sind danach gesperrt (`rueckroll_gesperrt.json`), bis wieder eingespielt wird – oder von Hand: `python3 werkzeuge/rueckroll_schutz.py freigeben --daten /var/lib/opa-peters`, **nur** wenn wieder ein Stand ab AP13 läuft.
* Ein **Zurückspielen der Daten** aus einem Paket bleibt ein Notfall (Abschnitte 3 und 10) und gehört nie zum normalen Zurück.

## 13. Ergänzung 21.12.2026 – Bestellabgleich und Serverausfall

- **Nach einem Ausfall muss nichts von Hand nachgetragen werden:** Die Webseite hält Bestellungen fest, die Zentrale holt sie nach dem Start selbst. Zur Kontrolle: *Kundenbestellungen → Bestellungen abgleichen*, Zeitraum des Ausfalls wählen.
- **Eingangspuffer:** `/var/lib/opa-peters/eingang/` – Dateien dort sind noch nicht übernommene Bestellungen. Nicht löschen; sie werden automatisch übernommen. Sie gehören zu den Daten (Sicherung enthält den Datenordner).
- **Ursache suchen:** `opa-update diagnose` (nur lesen).
- **Sicherung bricht mit „zu wenig Platz“ ab:** bewusst, damit die Platte nicht vollläuft. Platz schaffen (alte Programmstände, Protokolle) oder weniger Sicherungen aufbewahren – nur nach Entscheidung.
- **Nach dem Zurückspielen einer älteren Sicherung:** Bestellungen, die seit dieser Sicherung kamen, fehlen zunächst in der Zentrale, auf der Webseite sind sie aber noch vorhanden (90 Tage vollständig). Der automatische Abgleich holt sie über den Zeitraum ab der letzten erfolgreichen Synchronisierung der Sicherung (minus 2 Tage) wieder; zur Sicherheit von Hand *Bestellungen abgleichen* für den Zeitraum seit der Sicherung starten.
