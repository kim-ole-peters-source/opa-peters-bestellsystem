#!/usr/bin/env python3
"""Gemeinsame Terminberechnung (AP06, später auch AP08).

Reine Rechenfunktionen ohne Datenbank und ohne Webserver. Alle Tage sind
Kalendertage in Europe/Berlin; ``heute`` wird immer von außen übergeben, damit
sich alles mit festen Tagen testen lässt.

Regeln (Masterauftrag AP06):
* Vorlauf in Kalendertagen: Torte 3, Eispraline 3, Vitrine 3, Eistonne 7.
* Regelmäßige Produktionstage: Montag, Dienstag, Donnerstag, Freitag.
* Abholtag minus Vorlauf = rechnerischer Produktionstag. Ist das kein
  Produktionstag, wird auf den vorherigen aktiven Produktionstag zurückgerechnet.
* Ein Abholtag ist erlaubt, wenn dieser Produktionstag nicht vor ``heute`` liegt.
* Keine allgemeinen Tageslimits. Gesperrte Tage sind einzelne, ausdrückliche Ausnahmen.

Vermietung einer Eisvitrine:
* Abholung am Veranstaltungstag um 12:00 (Schwarzenbek), Rückgabe am Tag nach dem
  letzten Miettag um 11:00. Zwischen Rückgabe und nächster Abholung liegt
  mindestens eine Stunde (Kontrolle/Reinigung).
"""

from datetime import date, datetime, timedelta

ART_TORTE = "torte"
ART_PRALINE = "praline"
ART_VITRINE = "vitrine"
ART_TONNE = "tonne"
ART_SONSTIGES = "sonstiges"
ARTEN = [
    (ART_TORTE, "Eistorte"),
    (ART_PRALINE, "Eispraline"),
    (ART_VITRINE, "Mobile Eisvitrine (Miete)"),
    (ART_TONNE, "Eistonne"),
    (ART_SONSTIGES, "Sonstiges"),
]
ART_NAMEN = dict(ARTEN)

STANDARD_VORLAUF = {ART_TORTE: 3, ART_PRALINE: 3, ART_VITRINE: 3, ART_TONNE: 7, ART_SONSTIGES: 3}
STANDARD_PRODUKTIONSTAGE = (0, 1, 3, 4)       # Montag, Dienstag, Donnerstag, Freitag
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

# Vermietung
ABHOL_STUNDE = 12            # Abholung 12:00
RUECK_STUNDE = 11            # Rückgabe 11:00
PUFFER_MINUTEN = 60          # Kontrolle und Reinigung zwischen Rückgabe und Neuabholung
MIETTAGE_ERLAUBT = (1, 2, 3)
ZUSATZTAG_CENT = 15000       # jeder weitere Tag, in Cent


def als_tag(wert):
    """'2026-12-24' oder ein date/datetime -> date. Sonst None."""
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    try:
        return date.fromisoformat(str(wert).strip()[:10])
    except (ValueError, TypeError):
        return None


def vorlauf_tage(art, abweichung=None, einstellungen=None):
    """Vorlauf in Tagen: Wert am Produkt, sonst Einstellung der Art, sonst Standard."""
    if abweichung not in (None, ""):
        try:
            return max(0, int(abweichung))
        except (TypeError, ValueError):
            pass
    if einstellungen and art in einstellungen:
        try:
            return max(0, int(einstellungen[art]))
        except (TypeError, ValueError):
            pass
    return STANDARD_VORLAUF.get(art, STANDARD_VORLAUF[ART_SONSTIGES])


def ist_produktionstag(tag, produktionstage=STANDARD_PRODUKTIONSTAGE, frei=(), zusatz=()):
    """Regel für einen einzelnen Tag: ausdrücklich frei (Feiertag, Betriebsruhe) schlägt alles; ein Zusatztag zählt immer; sonst der Wochentag."""
    tag = als_tag(tag)
    if tag in set(frei or ()):
        return False
    return tag in set(zusatz or ()) or tag.weekday() in set(produktionstage or ())


def feiertage(jahr):
    """{Tag: Name} der gesetzlichen Feiertage in Schleswig-Holstein, die nicht immer auf einen Sonntag fallen."""
    a, b, c = jahr % 19, jahr // 100, jahr % 100                       # Ostersonntag (gregorianisch)
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    ostern = date(jahr, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)
    return {date(jahr, 1, 1): "Neujahr", ostern - timedelta(days=2): "Karfreitag", ostern + timedelta(days=1): "Ostermontag", date(jahr, 5, 1): "Tag der Arbeit",
            ostern + timedelta(days=39): "Christi Himmelfahrt", ostern + timedelta(days=50): "Pfingstmontag", date(jahr, 10, 3): "Tag der Deutschen Einheit",
            date(jahr, 10, 31): "Reformationstag", date(jahr, 12, 25): "1. Weihnachtstag", date(jahr, 12, 26): "2. Weihnachtstag"}


def produktionstag_fuer(abholtag, vorlauf, produktionstage=STANDARD_PRODUKTIONSTAGE, frei=(), zusatz=()):
    """Der Tag, an dem produziert werden muss (Rückrechnung auf aktive Produktionstage).

    ``frei``: ausdrücklich produktionsfreie Tage (Feiertage ...), ``zusatz``: zusätzliche Produktionstage.
    Gibt es gar keinen Produktionstag (leere Liste, keine Zusatztage), wird der rechnerische Tag ohne Rückrechnung zurückgegeben.
    """
    tag = als_tag(abholtag) - timedelta(days=int(vorlauf))
    tage, zus = set(produktionstage or ()), set(zusatz or ())
    if not tage and not zus:
        return tag
    start = tag
    for _ in range(120):
        if ist_produktionstag(tag, tage, frei, zus):
            return tag
        tag -= timedelta(days=1)
    return start


def abholtag_erlaubt(abholtag, heute, vorlauf, produktionstage=STANDARD_PRODUKTIONSTAGE, gesperrt=(), frei=(), zusatz=()):
    """(erlaubt, Grund). Der Grund ist ein kurzer Text für Menschen, wenn nicht erlaubt."""
    tag, heute = als_tag(abholtag), als_tag(heute)
    if tag is None:
        return False, "Ungültiges Datum."
    if tag in set(gesperrt):
        return False, "An diesem Tag ist keine Abholung möglich."
    if tag <= heute:
        return False, "Dieser Tag liegt nicht in der Zukunft."
    if produktionstag_fuer(tag, vorlauf, produktionstage, frei, zusatz) < heute:
        return False, "Für diesen Tag ist die Vorlaufzeit schon verstrichen."
    return True, ""


def erlaubte_abholtage(von, bis, heute, vorlauf, produktionstage=STANDARD_PRODUKTIONSTAGE, gesperrt=(), frei=(), zusatz=()):
    """Alle erlaubten Abholtage zwischen ``von`` und ``bis`` (einschließlich)."""
    tag, ende = als_tag(von), als_tag(bis)
    sperr = set(gesperrt)
    ergebnis = []
    while tag <= ende:
        if abholtag_erlaubt(tag, heute, vorlauf, produktionstage, sperr, frei, zusatz)[0]:
            ergebnis.append(tag)
        tag += timedelta(days=1)
    return ergebnis


def fruehester_abholtag(heute, vorlauf, produktionstage=STANDARD_PRODUKTIONSTAGE, gesperrt=(), suche_tage=60, frei=(), zusatz=()):
    heute = als_tag(heute)
    erlaubt = erlaubte_abholtage(heute + timedelta(days=1), heute + timedelta(days=suche_tage), heute,
                                 vorlauf, produktionstage, gesperrt, frei, zusatz)
    return erlaubt[0] if erlaubt else None


# ---------------------------------------------------------------------------
# Vermietung
# ---------------------------------------------------------------------------

def mietzeitraum(abholtag, miettage):
    """-> (Beginn, Ende) als datetime. Beginn: Abholtag 12:00, Ende: Abholtag + Miettage um 11:00."""
    tag = als_tag(abholtag)
    n = int(miettage)
    beginn = datetime(tag.year, tag.month, tag.day, ABHOL_STUNDE, 0)
    ende_tag = tag + timedelta(days=n)
    ende = datetime(ende_tag.year, ende_tag.month, ende_tag.day, RUECK_STUNDE, 0)
    return beginn, ende


def rueckgabetag(abholtag, miettage):
    return als_tag(abholtag) + timedelta(days=int(miettage))


def mietpreis_cent(grundpreis_cent, miettage, zusatztag_cent=ZUSATZTAG_CENT):
    """Grundpreis gilt für den ersten Tag, jeder weitere Tag kostet ``zusatztag_cent`` extra."""
    return int(grundpreis_cent) + max(0, int(miettage) - 1) * int(zusatztag_cent)


def zeiten_ueberschneiden(beginn_a, ende_a, beginn_b, ende_b, puffer_minuten=PUFFER_MINUTEN):
    """True, wenn zwei Mietzeiträume zusammen nicht passen (inklusive Pufferzeit zwischen ihnen).

    Rückgabe Samstag 11:00 und Neuabholung Samstag 12:00 passen (genau eine Stunde Abstand).
    """
    puffer = timedelta(minutes=puffer_minuten)
    return beginn_a < ende_b + puffer and beginn_b < ende_a + puffer
