"""Navigation der Verwaltung nach dem Aufbau „Heute zuerst“ (Auswahl des Betreibers vom 29.12.2026).

Vier feste Knöpfe (Heute, Aufträge, Produktion, Nachrichten) und „Mehr“: am Computer links, am Handy und iPad unten.
„Mehr“ zeigt alle übrigen Bereiche mit ihren Funktionen auf einer Seite; innerhalb eines Bereichs führt die Reiterleiste weiter.

Dieses Modul legt nur fest, WELCHE Seite zu WELCHEM Bereich gehört und baut daraus
die Leisten, die Seite „Mehr“ und die Bereichsübersicht.
Es ändert keine Adresse, keine Weiterleitung und keine Rechteprüfung: Jeder Eintrag wird
mit der Rechteprüfung der aufrufenden Seite (`erlaubt`) gefiltert, genau wie bisher das alte Menü.
"""
from html import escape as esc

# (id, Titel, Untertitel, Symbol-Schlüssel (Adresse in app.ICONS), Hauptseite, [Unterpunkte], [weitere Adress-Anfänge])
# Unterpunkt: (Adresse, Name, Beschreibung)
BEREICHE = [
    ("uebersicht", "Heute", "Nächste Abholung und was zu erledigen ist", "/admin", "/admin",
     [("/admin", "Heute", "Nächste Abholung und was zu erledigen ist")],
     ["/admin/suche"]),
    ("bestellungen", "Aufträge", "Kundenaufträge, Reservierungen, Änderungswünsche", "/admin/shop", "/admin/kundenbestellungen",
     [("/admin/kundenbestellungen", "Kundenaufträge", "Aufträge mit Bearbeitung, Änderungswünschen und Rechnung")],
     ["/admin/kundenbestellung", "/admin/auftraege", "/admin/auftrag", "/admin/offene-punkte"]),
    ("produktion", "Produktion", "Herstellung und Dekoration", "/admin/produktion", "/admin/produktion",
     [("/admin/produktion", "Produktion", "Aufgaben der Herstellung und Dekoration")],
     ["/admin/produktion"]),
    ("kommunikation", "Nachrichten", "Mit den Standorten schreiben, Meldungen", "/admin/messages", "/admin/messages",
     [("/admin/messages", "Nachrichten", "Mit den Standorten schreiben"),
      ("/admin/benachrichtigungen", "Benachrichtigungen", "Meldungen und Geräte")],
     ["/admin/messages", "/admin/benachrichtigungen"]),
    ("kalender", "Kalender", "Abholungen, Herstellung, Rückgaben", "/admin/kalender", "/admin/kalender",
     [("/admin/kalender", "Kalender", "Tag, Woche, Monat"),
      ("/admin/produktion/rueckgaben", "Rückgaben", "Mietgeräte und Rückgaben")],
     ["/admin/kalender"]),
    ("einkauf", "Standorte und Einkauf", "Bestellungen der Standorte, Einkaufslisten, Onlineshop", "/admin/kundenbestellungen", "/admin/orders",
     [("/admin/orders", "Interne Bestellungen", "Bestellungen der Standorte"),
      ("/admin/einkauf", "Einkauf", "Einkaufslisten nach Händler"),
      ("/admin/shop", "Onlineshop", "Produkte, Preise, Mietgeräte"),
      ("/admin/aufgaben", "Tagesaufgaben", "Aufgaben und Aufträge der Standorte")],
     ["/admin/bestellungen", "/admin/cockpit-content"]),
    ("artikel", "Artikel und Rezepte", "Sortiment, Rezepte, Lieferantenpreise, Inventur", "/admin/products", "/admin/products",
     [("/admin/products", "Sortiment", "Produkte, Warengruppen, Import"),
      ("/admin/rezepte", "Rezepte", "Zutaten, Kosten, Verkaufspreise"),
      ("/admin/rechnungen", "Lieferantenpreise", "Neue Preise übernehmen, Rechnung hochladen"),
      ("/admin/lieferanten", "Lieferanten", "Kontakte und Artikelnummern"),
      ("/admin/inventur", "Inventur", "Zählen je Standort, Inventurdokument")],
     ["/admin/kalkulation", "/admin/edit-product", "/admin/categories", "/admin/import", "/admin/preisliste", "/admin/artikel", "/admin/stammdaten"]),
    ("personal", "Personal", "Mitarbeiter, Arbeitszeiten, Urlaub, Lohnvorbereitung", "/admin/personal", "/admin/personal",
     [("/admin/personal", "Mitarbeiter", "Stammdaten und Konten"),
      ("/admin/personal/freigaben", "Zeiten und Freigaben", "Arbeitszeiten bestätigen"),
      ("/admin/personal/urlaub", "Urlaub und Abwesenheiten", "Anträge und Kalender"),
      ("/admin/personal/konto", "Arbeitszeitkonten", "Stunden und Salden"),
      ("/admin/personal/lohn", "Lohnvorbereitung", "Monatsdaten (keine Lohnabrechnung)"),
      ("/admin/personal/statistik", "Aufgabenstatistik", "Erledigte Tagesaufgaben")],
     ["/admin/time", "/admin/employees", "/admin/task-report"]),
    ("einstellungen", "Einstellungen", "Standorte, Rechte, Sicherheit, Datensicherung", "/admin/settings", "/admin/settings",
     [("/admin/settings", "Einstellungen", "E-Mail, PIN, Push"),
      ("/admin/locations", "Standorte", "Zugänge, Sortiment, Mindestbestand"),
      ("/admin/mailkonten", "Mailkonten", "Welches Konto wofür"),
      ("/admin/benutzer", "Benutzer und Rechte", "Konten der Verwaltung"),
      ("/admin/sicherung", "Datensicherung", "Sicherungen, Schlüssel"),
      ("/admin/geraete", "Geräte", "Angemeldete Geräte"),
      ("/admin/protokoll", "Protokoll", "Änderungsprotokoll"),
      ("/admin/system", "System", "Version und Stand")],
     ["/admin/location", "/admin/visibility", "/admin/sitzungen", "/admin/unternehmen", "/admin/zwei-faktor"]),
]

BEREICH_NACH_ID = {b[0]: b for b in BEREICHE}
BEREICHSSEITE = "/admin/bereich"
MEHR_SEITE = "/admin/mehr"
FEST_ANZAHL = 4          # vier feste Knöpfe + „Mehr“; fehlt einem Konto ein Bereich, rückt der nächste erlaubte nach
NUR_MEHR = ("einstellungen",)


def _anfaenge():
    paare = []
    for b in BEREICHE:
        for h in [p[0] for p in b[5]] + list(b[6]):
            paare.append((h, b[0]))
    return sorted(set(paare), key=lambda x: -len(x[0]))


_ANFAENGE = _anfaenge()


def bereich_fuer(pfad):
    """Kennung des Bereichs, zu dem eine Adresse gehört – oder leer."""
    pfad = (pfad or "").split("?")[0].rstrip("/") or "/"
    if pfad == "/admin":
        return "uebersicht"
    if pfad == BEREICHSSEITE:
        return ""
    for anfang, bid in _ANFAENGE:
        if anfang == "/admin":
            continue
        if pfad == anfang or pfad.startswith(anfang + "/"):
            return bid
    return ""


def _sichtbar(bereich, erlaubt):
    return [p for p in bereich[5] if erlaubt(p[0])]


def sichtbare_bereiche(erlaubt):
    """[(Bereich, [erlaubte Unterpunkte])] – ein Bereich ohne erlaubten Unterpunkt erscheint nicht."""
    ergebnis = []
    for b in BEREICHE:
        punkte = _sichtbar(b, erlaubt)
        if punkte:
            ergebnis.append((b, punkte))
    return ergebnis


def _zahl(punkte, zaehler):
    return sum(int(zaehler.get(p[0], 0) or 0) for p in punkte)


def _aktiv_unterpunkt(pfad, punkte):
    """Der Unterpunkt, der die aktuelle Adresse am genauesten trifft."""
    pfad = (pfad or "").split("?")[0].rstrip("/") or "/"
    if pfad == "/admin/kalkulation" or pfad.startswith("/admin/kalkulation/"):      # gehört seit 29.12.2026 zu „Rezepte“
        pfad = "/admin/rezepte"
    beste, laenge = "", -1
    for h, _n, _b in punkte:
        if pfad == h or (h != "/admin" and pfad.startswith(h + "/")):
            if len(h) > laenge:
                beste, laenge = h, len(h)
    return beste


MEHR_SYMBOL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h5v5H5zM14 5h5v5h-5zM5 14h5v5H5zM14 14h5v5h-5z"/></svg>'


def _aufteilen(erlaubt):
    """(feste Knöpfe, übrige Bereiche hinter „Mehr“) – jeweils [(Bereich, erlaubte Unterpunkte)]."""
    sichtbar = sichtbare_bereiche(erlaubt)
    fest = [(b, p) for b, p in sichtbar if b[0] not in NUR_MEHR][:FEST_ANZAHL]
    ids = {b[0] for b, _ in fest}
    return fest, [(b, p) for b, p in sichtbar if b[0] not in ids]


def _knoepfe_html(pfad, erlaubt, zaehler, symbol):
    """Die festen Knöpfe – am Computer und am Handy dieselben, in derselben Reihenfolge."""
    aktuell = bereich_fuer(pfad)
    fest, rest = _aufteilen(erlaubt)

    def knopf(ziel, name, bild, aktiv, zahl):
        punkt = f'<span class="nav-dot" aria-label="{zahl} neu"></span>' if zahl else ""
        a = ' aria-current="page"' if aktiv else ""
        return f'<a href="{esc(ziel)}"{a}>{bild}<span>{esc(name)}</span>{punkt}</a>'
    teile = []
    for b, punkte in fest:
        ziel = b[4] if any(p[0] == b[4] for p in punkte) else punkte[0][0]
        teile.append(knopf(ziel, b[1], symbol(b[3]), b[0] == aktuell, _zahl(punkte, zaehler)))
    nur_pfad = (pfad or "").split("?")[0]
    mehr_aktiv = aktuell in {b[0] for b, _ in rest} or nur_pfad in (MEHR_SEITE, BEREICHSSEITE)
    teile.append(knopf(MEHR_SEITE, "Mehr", MEHR_SYMBOL, mehr_aktiv, sum(_zahl(p, zaehler) for _, p in rest)))
    return "".join(teile)


def seitenleiste_html(pfad, erlaubt, zaehler, symbol):
    """Computer: die festen Knöpfe untereinander am linken Rand."""
    return _knoepfe_html(pfad, erlaubt, zaehler, symbol)


def untere_leiste_html(pfad, erlaubt, zaehler, symbol):
    """iPhone und iPad hochkant: dieselben Knöpfe am unteren Rand."""
    return '<nav class="untere-leiste" aria-label="Hauptbereiche">' + _knoepfe_html(pfad, erlaubt, zaehler, symbol) + "</nav>"


def bereichsleiste_html(pfad, erlaubt, zaehler):
    """Reiterleiste mit den Unterpunkten des aktuellen Bereichs (alle Geräte)."""
    aktuell = bereich_fuer(pfad)
    if not aktuell:
        return ""
    b = BEREICH_NACH_ID[aktuell]
    punkte = _sichtbar(b, erlaubt)
    if len(punkte) < 2:
        return ""
    akt = _aktiv_unterpunkt(pfad, punkte)
    links = []
    for h, name, _beschr in punkte:
        z = int(zaehler.get(h, 0) or 0)
        zahl = f"<b>{z if z < 100 else '99+'}</b>" if z else ""
        a = ' aria-current="page"' if h == akt else ""
        links.append(f'<a href="{esc(h)}"{a}>{esc(name)}{zahl}</a>')
    return f'<div class="bereichsleiste" role="navigation" aria-label="{esc(b[1])}">' + "".join(links) + "</div>"


def mehr_html(erlaubt, zaehler, symbol):
    """„Mehr“: alle übrigen Bereiche, jede Funktion ist direkt anwählbar (ein Klick)."""
    karten = []
    for b, punkte in _aufteilen(erlaubt)[1]:
        zeilen = []
        for h, name, beschr in punkte:
            z = int(zaehler.get(h, 0) or 0)
            zahl = f'<i class="vw-punkt">{z}</i>' if z else ""
            zeilen.append(f'<a class="mehr-zeile" href="{esc(h)}" title="{esc(beschr)}"><span>{esc(name)}</span>{zahl}<span class="vw-pfeil" aria-hidden="true">›</span></a>')
        karten.append(
            f'<section class="mehr-karte mehr-{b[0]}"><h3><a href="{BEREICHSSEITE}?b={b[0]}"><span class="bereich-symbol">{symbol(b[3])}</span>{esc(b[1])}</a></h3>'
            + "".join(zeilen) + "</section>")
    return '<div class="mehr-raster">' + "".join(karten) + "</div>"


def bereichsseite_html(bid, erlaubt, zaehler, symbol):
    """Übersicht eines Bereichs: alle Unterfunktionen als große Flächen mit Kurzbeschreibung. -> (Titel, HTML) oder None."""
    b = BEREICH_NACH_ID.get(bid)
    if not b:
        return None
    punkte = _sichtbar(b, erlaubt)
    if not punkte:
        return None
    karten = []
    for h, name, beschr in punkte:
        z = int(zaehler.get(h, 0) or 0)
        zahl = f'<i class="vw-punkt">{z}</i>' if z else ""
        karten.append(
            f'<a class="bereich-karte" href="{esc(h)}"><span class="bereich-symbol">{symbol(h if h in ("/admin", ) else b[3])}</span>'
            f'<span class="bereich-text"><b>{esc(name)}</b><small>{esc(beschr)}</small></span>{zahl}<span class="vw-pfeil" aria-hidden="true">›</span></a>'
        )
    return b[1], '<div class="bereich-raster">' + "".join(karten) + "</div>"


# ---------------------------------------------------------------- Standortgeräte (Mitarbeiter ohne Verwaltungskenntnisse)

def standort_kacheln_html(kann_zeit, kann_bestellen, ungelesen, inventur_offen, symbol):
    """Große Aktionsflächen der Tagesübersicht am Standort. Die Zeitbuchung bleibt bei PIN und Standortgerät (nur der Einstieg ist direkt)."""
    k = []
    if kann_zeit:
        k.append(("/standort/zeit?wunsch=beginn", "Einstempeln", "/time", "primaer", 0))
        k.append(("/standort/zeit?wunsch=ende", "Ausstempeln", "/time", "", 0))
    if kann_bestellen:
        k.append(("/", "Bestellung aufgeben", "/", "", 0))
    k.append(("/standort/auftraege", "Kundenauftrag suchen", "/meine-bestellungen", "", 0))
    k.append(("/messages/select", "Nachrichten", "/messages/select", "", ungelesen))
    if inventur_offen:
        k.append(("/inventur", "Inventur", "/inventur", "", 0))
    teile = []
    for href, text, icon, klasse, zahl in k:
        punkt = f'<i class="aktion-zahl">{zahl}</i>' if zahl else ""
        teile.append(f'<a class="aktion-flaeche {klasse}" href="{esc(href)}">{symbol(icon)}<span>{esc(text)}</span>{punkt}</a>')
    return '<div class="aktionsflaechen" role="navigation" aria-label="Häufige Aufgaben">' + "".join(teile) + "</div>"


def standort_untenleiste_html(pfad, kann_zeit, kann_bestellen, ungelesen, inventur_offen, symbol):
    """Untere Leiste am Handy: Heute, Bestellen, Aufträge, Zeiten, Mehr (Rest klappt als Blatt nach oben auf)."""
    pfad = (pfad or "").split("?")[0]

    def a(href, text, icon, aktiv):
        return f'<a href="{esc(href)}"{" aria-current=page" if aktiv else ""}>{symbol(icon)}<span>{esc(text)}</span></a>'
    e = [a("/cockpit", "Heute", "/cockpit", pfad == "/cockpit")]
    if kann_bestellen:
        e.append(a("/", "Bestellen", "/", pfad == "/"))
    e.append(a("/standort/auftraege", "Aufträge", "/meine-bestellungen", pfad.startswith("/standort/auftrag")))
    if kann_zeit:
        e.append(a("/standort/zeit", "Zeiten", "/time", pfad.startswith("/standort/zeit")))
    rest = [("/meine-bestellungen", "Eigene Bestellungen"), ("/messages/select", "Nachrichten" + (f" ({ungelesen})" if ungelesen else ""))]
    if inventur_offen:
        rest.append(("/inventur", "Inventur"))
    rest += [("/standort/produktion", "Produktion"), ("/logout", "Abmelden")]
    mehr_aktiv = pfad in ("/meine-bestellungen", "/inventur") or pfad.startswith(("/messages", "/standort/produktion"))
    blatt = "".join(f'<a href="{esc(h)}">{esc(t)}</a>' for h, t in rest)
    punkt = '<span class="nav-dot" aria-label="neue Nachrichten"></span>' if ungelesen else ""
    e.append(f'<details class="standort-mehr"><summary{" aria-current=page" if mehr_aktiv else ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span>Mehr</span>{punkt}</summary>'
             f'<div class="standort-mehr-blatt">{blatt}</div></details>')
    return '<nav class="standort-unten" aria-label="Standortbereiche">' + "".join(e) + "</nav>"

