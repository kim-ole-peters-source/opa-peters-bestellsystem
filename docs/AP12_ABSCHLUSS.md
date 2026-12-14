# AP12 – Abschlussdokument: Suche, Benachrichtigungen, Push

Stand: 14.12.2026 · Zweig `ap12-suche-benachrichtigungen` (aufbauend auf `ap11-personalverwaltung`) · **nichts veröffentlicht, keine produktive Migration, keine echten Mails, keine echten Push-Sendungen**.

---

## 1. Was AP12 liefert

| Teil | Kurz erklärt | Dateien |
|---|---|---|
| Globale Suche | Suchfeld oben in der Verwaltung. Ergebnisse erscheinen beim Tippen, nach Bereichen gruppiert (Kunden, Kundenbestellungen, E-Mails, interne Bestellungen, Artikel, Lieferanten, Shop-Produkte, Rezepturen, Produktion, Kalender, Abwesenheiten, Mitarbeiter, Arbeitszeiten, Rechnungen, Belege). Jeder Treffer führt zum Datensatz. | `suche_global.py`, `static/globalsuche.js`, `verwaltung_ap12.py` |
| Meldungszentrale | Die Glocke zeigt die echte Zahl ungelesener Meldungen. Seite „Benachrichtigungen“ mit Filtern. **Gelesen ist nicht erledigt**: die Aufgabe bleibt in ihrem Bereich offen, bis sie dort wirklich erledigt wird. Es gibt keine zweite Aufgabenverwaltung – die Meldungen werden aus den vorhandenen Aufgaben und Zuständen abgeleitet. | `benachrichtigungen.py`, `verwaltung_ap12.py` |
| Einstellungen | Je Person und je Meldungsart: Push an/aus, tägliche Sammelmeldung. Offene Aufgaben und kritische Meldungen (Sicherung, Sicherheit) bleiben unabhängig davon sichtbar. | `verwaltung_ap12.py` |
| Push | Standard-Web-Push über die vorhandene App (Service Worker). Kein Fremddienst, keine Kosten. Inhalt immer neutral, z. B. „Eine neue Kundenbestellung ist eingegangen.“ – nie Namen, Beträge, Nummern. | `benachrichtigungen.py`, `static/push-geraete.js`, `static/service-worker.js` |
| Geräte | Eigene Geräte anmelden, Testnachricht, widerrufen, entfernen, ungültige entfernen, letzte erfolgreiche Zustellung. Nach Rechteentzug oder Kontosperre kommt nichts mehr an. | `verwaltung_ap12.py` |

### Wichtige Verhaltensänderung (bitte bewusst entscheiden)

Der **alte Rundruf** („jedes angemeldete Gerät bekommt Klartext“, z. B. Kundenname, Standortnachrichten, „Inventur fertig“, Buchhaltungserinnerung) ist **abgeschafft**. Er sendete vertrauliche Inhalte an alle Geräte ohne Rechteprüfung. Es gibt nur noch die 18 neutralen Meldungsarten. Die alte Tabelle `push_subscriptions` bleibt unverändert liegen (nicht gelöscht, nicht mehr verwendet); bestehende alte Anmeldungen müssen einmal neu aktiviert werden.

### Die 18 Meldungsarten und wer sie sieht

| Art | Recht |
|---|---|
| neue Kundenbestellung, Änderungswunsch, Rechnung anfordern, Bestellübernahme fehlgeschlagen, E-Mail-Versand-Problem, neue Bestell-Mail (Push standardmäßig aus), E-Mail ohne Zuordnung | Kundenaufträge verwalten |
| neue interne Bestellung | Bestellungen verwalten |
| Einkaufspreise warten auf Freigabe | Buchhaltung + Einkaufspreise sehen |
| Kalkulation unter Zielfaktor | Kalkulation + Einkaufspreise sehen |
| Produktionsaufgabe überfällig, Konflikt | Produktion verwalten |
| Arbeitszeiten bestätigen, Arbeitsende fehlt | Personal: Zeiten |
| Datensicherung fehlgeschlagen, externe Sicherung fehlgeschlagen, Wiederherstellungsschlüssel fehlt | Sicherung (kritisch) |
| sicherheitsrelevantes Ereignis (Notfallzugang benutzt) | Benutzerverwaltung (kritisch) |

Rechte werden bei **jeder** Anzeige, **jeder** Suche und unmittelbar vor **jedem** Senden neu geprüft – nie aus einer Zwischenablage.

---

## 2. So aktivieren Sie Push je Gerät (ehrlich, mit Grenzen)

Voraussetzung überall: Die Verwaltung läuft über **https**. Auf dem Gerät in der Verwaltung anmelden → *Benachrichtigungen → Einstellungen und Geräte → „Push auf diesem Gerät aktivieren“* → die Frage des Geräts mit „Erlauben“ beantworten → „Testnachricht“ tippen.

| Gerät | Vorgehen | Grenzen |
|---|---|---|
| **iPhone / iPad** (iOS/iPadOS 16.4 oder neuer) | Seite in **Safari** öffnen → Teilen-Symbol → **„Zum Home-Bildschirm“** → die App **vom Home-Bildschirm** öffnen, anmelden, dann aktivieren. | Im normalen Safari-Tab ist Push auf iOS **nicht möglich**. Bei Energiesparmodus oder ausgeschaltetem Gerät kommt die Nachricht später oder gar nicht. Apple garantiert keine Zustellung. |
| **MacBook** | Chrome, Edge oder Firefox: aktivieren, Browser-Frage mit „Erlauben“. Safari (macOS 13+) geht ebenfalls, am besten über „Zum Dock hinzufügen“. | Mitteilungen müssen in den Mac-Systemeinstellungen für den Browser erlaubt sein; „Nicht stören“ blockiert die Anzeige. |
| **Windows / Linux Desktop** | Chrome, Edge, Firefox: aktivieren. | Browser muss laufen (kann im Hintergrund sein) – ein komplett beendeter Browser empfängt nichts. |
| **Android** | Chrome: aktivieren, optional „App installieren“. | Hersteller-Energiesparfunktionen können verzögern. |

**Gilt für alle:** „Gesendet“ in der Oberfläche heißt nur, dass der Push-Dienst die Nachricht angenommen hat – **kein Nachweis, dass jemand sie gelesen hat**. Wichtige Dinge stehen immer zusätzlich in der Meldungszentrale. Auf dem Sperrbildschirm steht nur ein neutraler Satz. Ein Tipp auf die Nachricht führt zur Anmeldung (falls nötig) und danach – nach erneuter Rechteprüfung – zur Meldung.

**Noch zu tun vom Betreiber (nicht von mir machbar):** Auf dem Server müssen Schlüssel für Web-Push (VAPID) liegen (`PUSH_VAPID_PUBLIC_KEY_FILE` / `PUSH_VAPID_PRIVATE_KEY_FILE`, Standardpfade `/etc/opa-peters/push_*.pem`; siehe `ZUGANGSDATEN.md`). Ohne sie zeigt die Seite „Push ist auf dem Server noch nicht eingerichtet“ und alles andere funktioniert weiter.

---

## 3. Mandantentrennung – Stand und Voraussetzungen für weitere Unternehmen

Neue AP12-Module sind mandantenfest: alle Abfragen filtern nach `unternehmen_id` (`docs/MANDANTEN_ABFRAGEN.md`: 0 offene Abfragen in den Datenbankmodulen; 177 Buchhaltungs-Abfragen sind **nur zentral gesperrt, nicht zeilenweise getrennt**). Getestet: Fremdfirma-Daten werden weder gefunden noch gemeldet, auch nicht mit manipulierten Parametern.

**Weitere Unternehmen bleiben gesperrt.** Die Sperre ist keine vollständige Mandantentrennung (Blocker B-6). Bevor ein zweites Unternehmen freigegeben werden darf, fehlt noch:

1. **Buchhaltung:** getrennte Ablage je Unternehmen (eigene Datenbank oder Zeilenfilter in allen 177 Abfragen) statt nur zentraler Sperre – Entscheidung des Betreibers nötig.
2. **Rechtemodell je Unternehmen:** Rollen und Zusätze sind heute je Unternehmen gespeichert, aber Benutzer mit Zugriff auf mehrere Unternehmen (Wechsel, Anzeige) sind nicht praktisch getestet.
3. **Standorte** gehören je einem Unternehmen; Standortgeräte und Standort-Passwörter müssen je Unternehmen getrennt eingerichtet werden.
4. **Schlüssel:** `personal.key` und Sicherungskennwort je Unternehmen bzw. gemeinsame Regelung festlegen.
5. **Gemeinsame Hintergrundläufe** (Mailabholung, Suchindex, Meldungsabgleich) laufen je Unternehmen – praktisch nur mit einem Unternehmen geprüft.
6. **Test mit echten Daten eines zweiten Unternehmens** in der geschützten Testumgebung auf dem Server (B-1).
7. **Öffentlicher Shop:** Zuordnung WordPress-Seite ↔ Unternehmen.

---

## 4. Server- und Zugangsbericht (Ist-Stand, keine Eingriffe)

| Punkt | Stand | Quelle / Nachweis |
|---|---|---|
| STRATO-Serverzugang | **fehlt** (Z1). Ich habe weder SSH noch Verwaltungszugang; die drei Prüfbefehle stehen in `AP01_BESTANDSAUFNAHME.md` Abschn. 8 | nicht prüfbar |
| Geschützte Testinstanz auf dem Server | **nicht eingerichtet** (B-1). `testumgebung.sh` liegt vor und ist geprüft, wurde nie auf dem Server ausgeführt | Skript + `TESTUMGEBUNG.md` |
| Erreichbare Test-Adresse | **keine**. Die Testinstanz läuft nur lokal (127.0.0.1) in der Entwicklungsumgebung | Test-Konfiguration |
| Sichere Test-Updates | `update.sh` (Sicherung, Prüfung, Neustart, `zurueck`) ist geprüft, aber **nie auf dem Server** gelaufen | Skript |
| WordPress-Zugang | **Lesezugriff vorhanden** über die Jetpack-Verbindung (Seite `opapeters.de`, aktiv, 22 aktive Plugins) – heute von mir erneut geprüft. Es wurde **nichts verändert** (keine Änderungen an WordPress). Kein Administrator-Zugang zum Server/Datei-Ebene | Abfrage 14.12.2026 |
| Buchungs-Plugin und Gerätebestand | Plugins **vorhanden**: „OPA PETERS Bestell- & Reservierungssystem 2.0.0“, „Abholkalender Saisonkorrektur 1.0.0“, außerdem Amelia (Buchung), WooCommerce 11.3.2, Elementor Pro. **Offen:** welches System die Vitrinen-Reservierung tatsächlich führt (eigenes Plugin oder Amelia) und der reale Gerätebestand – braucht eine Aussage des Betreibers oder Zugriff auf die Plugin-Einstellungen | Plugin-Liste |
| WooCommerce-Produktexport | **nicht erfolgt.** Anleitung liegt vor (`ANLEITUNG_WORDPRESS_EXPORT.md`); der Betreiber exportiert in WooCommerce → Produkte → Exportieren und legt die Datei ab | Dokument |
| STRATO-Mailzugang | **fehlt** (Z4). Mail-Funktionen sind nur mit Test-Postfächern getestet; Zugangsdaten gehören als Umgebungsvariablen auf den Server, nicht in den Chat | `ZUGANGSDATEN.md` §4 |
| Externer Sicherungsspeicher | **nicht eingerichtet**, Ort und Kosten nicht entschieden (Z10). Die Oberfläche meldet das ehrlich als kritisch („Externe Sicherung noch offen“) | Sicherungsstatus |
| Calder-Schrift und Lizenz | **fehlt** (Z7); Barlow Condensed als Ersatz aktiv, Umstellung betrifft nur `design.css` | AP03 |
| VAPID-Schlüssel für Push | **fehlen auf dem Server** (neu in AP12), Erzeugung durch den Betreiber | §2 |

Nur der Betreiber kann: Serverzugang bereitstellen, `testumgebung.sh einrichten` ausführen, Mail- und Push-Schlüssel hinterlegen, Ablageort der externen Sicherung entscheiden, Calder-Lizenz liefern, WooCommerce-Export erzeugen.

---

## 5. Zentrale Freigabe-Checkliste für AP13

### A. Technisch umgesetzt und getestet (mit künstlichen Daten)
AP01–AP12 im Programm umgesetzt; Testläufe zuletzt 14.12.2026 (siehe `TESTPROTOKOLL.md`, Abschnitt AP12): u. a. ap11test 161/161, ap11test_web 58/58, ap10test 114/114, ap10test_web 90/90, ap09test 85/85, ap09test_web 119/119, produktionstest 90/90, produktionstest_web 111/111, auftragstest 68/68, auftragstest_web 70/70, shoptest 122/122, shoptest_web 71/71, sicherheitstest 31/31, sicherungstest 58/58, nachbesserungstest 42/42, bestelltest 108/108, stammdatentest 85/85 (gegen AP03-Stand), lasttest 11/11, oberflaechentest 16/16, **ap12test_web 106/106**.

### B. Nur mit künstlichen Daten getestet (Verhalten mit echten Daten unbekannt)
Übernahme Altbestand (Bestellungen, Rezepte, Inventuren) · Rechnungserkennung (echte Lieferantenrechnungen) · Kontoauszugsimport (echte CAMT/CSV) · Personalübernahme und Lohnvorbereitung · Produktionsübernahme alter Pläne · Suche und Meldungen bei echter Datenmenge · Push (nur simuliert).

### C. Praktische Prüfung auf dem Server steht aus
Testinstanz einrichten (B-1) · Zwei-Faktor mit Authenticator-App · vertrauenswürdige Geräte im Browser · Sicherung, externe Kopie, vollständige Wiederherstellung inkl. Programmstart (O-4/O-5) · Austausch alter Zugangsdaten · Übernahme der Löhne und `personal.key` getrennt sichern · alte `settings_*.json` mit Klartextlöhnen bereinigen (O-9) · echtes Web-Push auf iPhone, iPad, MacBook · Geräte- und Tabletprüfung der Oberfläche · Ladezeiten auf dem echten Server.

### D. Fehlende Zugänge
Z1 Serverzugang · Z2 STRATO-Tarif · Z4 Mailkonten · Z5 anonymisierte Produktivkopie · Z6 Testumgebung · Z7 Calder · Z10 externer Sicherungsort · VAPID-Schlüssel · Administrator-/Dateizugang zu WordPress (Lesezugriff vorhanden).

### E. Entscheidungen des Betreibers
Z8 Bot-Schutz im Shop (Kosten) · Z9 KI-Entwürfe für Mailantworten (Kosten) · Z10 Ort der externen Sicherung · Buchhaltung bei mehreren Unternehmen · fachliche Annahmen in `AP11_BERECHNUNGSANNAHMEN.md` mit dem Steuerberater klären (Feiertage, Urlaubs-/Krankheitsentgelt, anteiliger Urlaub – **nicht verbindlich**) · GoBD/DATEV-Eignung (nicht geprüft, nicht behauptet) · Verhalten des alten Push-Rundrufs (jetzt abgeschafft) · Zeitpunkt der Veröffentlichung · Umstellungsplan Reservierung (`AP06_UMSTELLUNGSPLAN_BUCHUNG.md`).

### F. Verbindliche Sicherheits- und Freigabeblocker
- B-1 keine Testinstanz auf dem Server · B-3 kein WordPress-Admin-/Server-Zugang · B-4 keine Mailzugänge · B-5/B-6 Mandantentrennung nicht vollständig, **weitere Unternehmen bleiben gesperrt**.
- Keine Veröffentlichung ohne ausdrückliche Freigabe; Freigabe eines Pakets ist keine Veröffentlichungsfreigabe.
- Öffentlicher Shop bleibt ausgeschaltet.

### Noch NICHT produktiv freigebbar
- **Öffentlicher Onlineshop** (kein Server-/WordPress-Test, Reservierung nicht umgestellt)
- **Mailfunktionen** (Auftragsmails, Belegabholung, Versand) – kein echter Mailzugang getestet
- **Lohnvorbereitung/Personaldaten** (Schlüsselhandhabung, Klartextbereinigung, fachliche Annahmen offen)
- **Buchhaltung bei mehr als einem Unternehmen**; Steuerberaterexport nicht auf DATEV/GoBD geprüft
- **Echtes Push** (VAPID-Schlüssel, Gerätetest fehlen)
- **Jede Veröffentlichung** vor Einrichtung der Testinstanz, der externen Sicherung und einer praktisch geprüften Wiederherstellung
- **Zweites Unternehmen**

AP13 wird **nicht** begonnen ohne ausdrückliche Freigabe.
