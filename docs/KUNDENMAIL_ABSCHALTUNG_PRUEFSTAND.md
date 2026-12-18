# Kundenaufträge ohne Kundenmail-Abgleich – Prüfstand 18.12.2026

**Nur Entwicklungszweig, kein Produktivserverupdate.** Der direkte, signierte
WordPress-Webhook und der Shop-Eingang bleiben unverändert. Eine gültige
Onlinebestellung wird sofort im internen System gespeichert; eine erneute
Übertragung erzeugt keinen zweiten Auftrag.

## Änderungen

- Keine Zuordnung oder Bestätigung neuer Aufträge. Der bisherige
  Übernahme-Knopf ist entfernt, die alte POST-Aktion ist deaktiviert.
  Der Hinweis auf einen neuen Kundenauftrag bleibt in der Meldungszentrale
  als reine Information für sieben Tage; er erfordert kein Abhaken.
- Kein Kundenmail-Chat, kein Mailverlauf, kein Antwortformular, keine
  Antwortvorlagen, keine unzugeordneten Mails und keine alten Mailwarnungen.
  Alte Links zeigen nur einen Hinweis; alte Mailaktionen und Anhänge sind
  serverseitig gesperrt. Die Kundschaft bleibt über E-Mail und Telefon
  im Kopf der Bestellakte erreichbar (mailto/tel).
- Kundenpostfach-Abruf (INBOX und Sent), Versandnacharbeit und alte
  automatische Standard-Zuordnung für Kundenmails sind deaktiviert.
  Explizit eingerichtete Rechnungs-Postfächer und der Rechnungs-Nachlauf
  werden weiterhin abgerufen. Bestehende Kontozuordnungen werden nicht
  gelöscht; das alte Kundenpostfach wird nicht ersatzweise als
  Rechnungs-Postfach verwendet. Systemmails bleiben unverändert.
- Globale Suche und Benachrichtigungszentrale zeigen Kundenmails nicht mehr;
  alte Benachrichtigungen laufen im normalen Abgleich aus. Keine Löschung
  von Bestellungen, Kontaktdaten, Originalmails, Anhängen oder Mailvorlagen.
- Bestellungsbearbeitung, Änderungswünsche von Standorten, Preise,
  Zahlungs-/Abholstatus, interne Notizen, Druck, Produktionsabgleich und
  echte Übertragungs-/Nacharbeitsfehler bleiben bestehen.
- Keine neue Datenbankmigration, keine geänderten Vorlaufzeiten, keine
  Änderung an WordPress oder der automatischen Bestellbestätigung dort.

## Prüfung (isolierte Testinstanzen, synthetische Daten)

| Prüfung | Ergebnis |
| --- | --- |
| Auftrags-HTTP-Test einschließlich signierter WP-Übertragung, Duplikate, Standorte, Rechte, Bearbeitung, Altmail-Routen, Kontaktbuttons | 91/91 |
| Shop-HTTP-Test | 71/71 |
| Neue Kundenmail-Abschaltungsproben einschließlich echter Abrufplanung mit simuliertem Postfach und Rechnungs-Nachlauf | 15/15 |
| Auftragsansicht, Kalender, Warnungen und Altmail-Stichtag | bestanden |
| Suche, Benachrichtigungen, Push, Rechte, Sicherung und Volumen (AP12) | 105/106; nur das Such-Latenzziel M2 bei sehr großem Testbestand nicht erreicht (max. 2,224 s statt <1 s); keine funktionalen Fehler in diesem Lauf |
| Vergleichslauf unveränderter Ausgangsstand | Such-Latenzziel M2 bereits verfehlt (max. 2,122 s); eigenständiges bestehendes Performance-Thema, nicht durch diese Abschaltung verursacht |

Die alten Tests für absichtlich entfernte Kundenmail-Funktionen prüfen
nun deren Abschaltung. Die alte Service-Worker-Prüfung akzeptiert zusätzlich
den bereits auf dem Prüfzweig existierenden Cache-Namenszusatz „mailkonten“;
am Service Worker wurde nichts verändert.

Der Betrieb muss Antworten und Änderungswünsche per Kundenmail im
normalen Mailprogramm bearbeiten und entsprechende Änderungen in der
Bestellung manuell speichern. Per E-Mail statt im Webshop bestellte
Aufträge müssen manuell erfasst werden. Vor Produktivfreigabe sind
erneut WordPress-Übergabe, Bestellbestätigung und jeweils vorhandene
Rechnungs-Postfächer live zu prüfen. Rückrollweg bleibt der bestehende
Update-/Sicherungsprozess; keine produktive Installation vorgenommen.
