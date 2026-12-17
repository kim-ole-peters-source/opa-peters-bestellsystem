"""Navigation der Verwaltung: die acht Hauptbereiche (UX-Auftrag vom 16.12.2026).

Dieses Modul legt nur fest, WELCHE Seite zu WELCHEM Bereich gehört und baut daraus
Seitenleiste, untere Leiste (iPhone/iPad hochkant), Bereichsleiste und die Bereichsübersicht.
Es ändert keine Adresse, keine Weiterleitung und keine Rechteprüfung: Jeder Eintrag wird
mit der Rechteprüfung der aufrufenden Seite (`erlaubt`) gefiltert, genau wie bisher das alte Menü.
"""
from html import escape as esc

# (id, Titel, Untertitel, Symbol-Schlüssel (Adresse in app.ICONS), Hauptseite, [Unterpunkte], [weitere Adress-Anfänge])
# Unterpunkt: (Adresse, Name, Beschreibung)
BEREICHE = [
    ("uebersicht", "Übersicht", "Tagesgeschäft, offene Aufgaben und Freigaben", "/admin", "/admin",
     [("/admin", "Übersicht", "Dringendes und Tagesgeschäft auf einen Blick"),
      ("/admin/aufgaben", "Tagesaufgaben", "Aufgaben und Aufträge der Standorte")],
     ["/admin/aufgaben", "/admin/cockpit-content", "/admin/suche"]),
    ("bestellungen", "Bestellungen", "Kundenaufträge, interne Bestellungen, Einkauf, Onlineshop", "/admin/shop", "/admin/kundenbestellungen",
     [("/admin/kundenbestellungen", "Kundenaufträge", "Aufträge mit Bearbeitung, Mailverlauf, Änderungswünschen und Rechnung"),
      ("/admin/orders", "Interne Bestellungen", "Bestellungen der Standorte"),
      ("/admin/einkauf", "Einkauf", "Einkaufslisten nach Händler"),
      ("/admin/shop", "Onlineshop", "Produkte, Preise, Mietgeräte")],
     ["/admin/kundenbestellung", "/admin/auftraege", "/admin/auftrag", "/admin/offene-punkte", "/admin/bestellungen", "/admin/shop"]),
    ("produktion", "Produktion & Kalender", "Herstellung, Abholungen, Rückgaben", "/admin/kalender", "/admin/produktion",
     [("/admin/produktion", "Produktion", "Aufgaben der Herstellung"),
      ("/admin/kalender", "Kalender", "Tag, Woche, Monat"),
      ("/admin/produktion/rueckgaben", "Rückgaben", "Mietgeräte und Rückgaben")],
     ["/admin/produktion", "/admin/kalender"]),
    ("artikel", "Artikel & Rezepturen", "Sortiment, Lieferanten, Kalkulation, Inventur", "/admin/products", "/admin/products",
     [("/admin/products", "Sortiment", "Produkte, Warengruppen, Import"),
      ("/admin/lieferanten", "Lieferanten", "Bezugsquellen und Artikelnummern"),
      ("/admin/kalkulation", "Kalkulation", "Einkaufspreise, Zielmarge, Mindestpreise"),
      ("/admin/rezepte", "Rezepte", "Zutaten, Chargen, Rezeptblatt"),
      ("/admin/inventur", "Inventur", "Zählen je Standort, Inventurdokument")],
     ["/admin/edit-product", "/admin/categories", "/admin/import", "/admin/preisliste", "/admin/artikel", "/admin/stammdaten", "/admin/kalkulation", "/admin/rezepte", "/admin/inventur"]),
    ("personal", "Personal", "Mitarbeiter, Arbeitszeiten, Urlaub, Lohnvorbereitung", "/admin/personal", "/admin/personal",
     [("/admin/personal", "Mitarbeiter", "Stammdaten und Konten"),
      ("/admin/personal/freigaben", "Zeiten und Freigaben", "Arbeitszeiten bestätigen"),
      ("/admin/personal/urlaub", "Urlaub und Abwesenheiten", "Anträge und Kalender"),
      ("/admin/personal/konto", "Arbeitszeitkonten", "Stunden und Salden"),
      ("/admin/personal/lohn", "Lohnvorbereitung", "Monatsdaten (keine Lohnabrechnung)"),
      ("/admin/personal/statistik", "Aufgabenstatistik", "Erledigte Tagesaufgaben")],
     ["/admin/personal", "/admin/time", "/admin/employees", "/admin/task-report"]),
    ("buchhaltung", "Buchhaltung", "Rechnungen, Kontoauszüge, Belege, Steuerberater", "/admin/kalkulation", "/admin/buchhaltung",
     [("/admin/buchhaltung", "Buchhaltung", "Kontoauszüge, Zuordnung, Monatsstand"),
      ("/admin/buchhaltung/fehlend", "Fehlende Belege", "Buchungen ohne Beleg"),
      ("/admin/rechnungen", "Lieferantenrechnungen", "Rechnungen lesen, Einkaufspreise prüfen"),
      ("/admin/buchhaltung/export", "Steuerberater-Export", "Unterlagen zusammenstellen")],
     ["/admin/buchhaltung", "/admin/rechnungen"]),
    ("kommunikation", "Kommunikation", "Nachrichten, Benachrichtigungen", "/admin/messages", "/admin/messages",
     [("/admin/messages", "Nachrichten", "Mit den Standorten schreiben"),
      ("/admin/benachrichtigungen", "Benachrichtigungen", "Meldungen und Geräte")],
     ["/admin/messages", "/admin/benachrichtigungen"]),
    ("einstellungen", "Einstellungen", "Standorte, Rechte, Sicherheit, Datensicherung", "/admin/settings", "/admin/settings",
     [("/admin/locations", "Standorte", "Zugänge, Sortiment, Mindestbestand"),
      ("/admin/settings", "Einstellungen", "E-Mail, PIN, Push"),
      ("/admin/mailkonten", "Mailkonten", "Welches Konto wofür"),
      ("/admin/benutzer", "Benutzer und Rechte", "Konten der Verwaltung"),
      ("/admin/sicherung", "Sicherheit und Datensicherung", "Sicherungen, Schlüssel"),
      ("/admin/geraete", "Geräte", "Angemeldete Geräte"),
      ("/admin/protokoll", "Protokoll", "Änderungsprotokoll"),
      ("/admin/system", "System", "Version und Stand")],
     ["/admin/locations", "/admin/location", "/admin/visibility", "/admin/settings", "/admin/benutzer", "/admin/geraete", "/admin/sitzungen",
      "/admin/unternehmen", "/admin/protokoll", "/admin/zwei-faktor", "/admin/sicherung", "/admin/system", "/admin/mailkonten", "/admin/mehr"]),
]

BEREICH_NACH_ID = {b[0]: b for b in BEREICHE}
BEREICHSSEITE = "/admin/bereich"
MEHR_SEITE = "/admin/mehr"
UNTEN_ANZAHL = 4        # untere Leiste: vier Bereiche + „Mehr“ = fünf Einträge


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
    beste, laenge = "", -1
    for h, _n, _b in punkte:
        if pfad == h or (h != "/admin" and pfad.startswith(h + "/")):
            if len(h) > laenge:
                beste, laenge = h, len(h)
    return beste


def seitenleiste_html(pfad, erlaubt, zaehler, symbol):
    """Seitenleiste: die acht Bereiche, der aktuelle Bereich klappt seine Unterpunkte auf."""
    aktuell = bereich_fuer(pfad)
    teile = []
    for b, punkte in sichtbare_bereiche(erlaubt):
        bid = b[0]
        ziel = punkte[0][0]
        for p in punkte:
            if p[0] == b[4]:
                ziel = p[0]
        zahl = _zahl(punkte, zaehler)
        punkt = f'<span class="nav-dot" aria-label="{zahl} neu"></span>' if zahl else ""
        ist = bid == aktuell
        attr = ' aria-current="page"' if ist else ""
        teile.append(
            f'<div class="nav-bereich{" aktiv" if ist else ""}">'
            f'<a href="{esc(ziel)}" class="nav-bereich-link" title="{esc(b[1])}" data-bereich="{bid}"{attr}>{symbol(b[3])}<span>{esc(b[1])}</span>{punkt}</a>'
        )
        if ist and len(punkte) > 1:
            akt = _aktiv_unterpunkt(pfad, punkte)
            teile.append('<div class="nav-unter" role="group" aria-label="' + esc(b[1]) + '">')
            for h, name, _beschr in punkte:
                z = int(zaehler.get(h, 0) or 0)
                d = f'<span class="nav-dot" aria-label="{z} neu"></span>' if z else ""
                a = ' aria-current="page"' if h == akt else ""
                teile.append(f'<a href="{esc(h)}"{a}><span>{esc(name)}</span>{d}</a>')
            teile.append("</div>")
        teile.append("</div>")
    return "".join(teile)


def untere_leiste_html(pfad, erlaubt, zaehler, symbol):
    """Untere Leiste für iPhone und iPad hochkant: höchstens fünf Einträge, der Rest über „Mehr“."""
    aktuell = bereich_fuer(pfad)
    sichtbar = sichtbare_bereiche(erlaubt)
    # Einstellungen gehören immer hinter „Mehr“
    haupt = [(b, p) for b, p in sichtbar if b[0] != "einstellungen"][:UNTEN_ANZAHL]
    ids = {b[0] for b, _ in haupt}
    eintraege = []
    for b, punkte in haupt:
        ziel = b[4] if any(p[0] == b[4] for p in punkte) else punkte[0][0]
        zahl = _zahl(punkte, zaehler)
        punkt = f'<span class="nav-dot" aria-label="{zahl} neu"></span>' if zahl else ""
        a = ' aria-current="page"' if b[0] == aktuell else ""
        kurz = {"bestellungen": "Aufträge", "produktion": "Produktion", "artikel": "Artikel"}.get(b[0], b[1])
        eintraege.append(f'<a href="{esc(ziel)}"{a}>{symbol(b[3])}<span>{esc(kurz)}</span>{punkt}</a>')
    mehr_aktiv = (aktuell and aktuell not in ids) or pfad.split("?")[0].startswith((MEHR_SEITE, BEREICHSSEITE))
    a = ' aria-current="page"' if mehr_aktiv else ""
    eintraege.append(f'<a href="{MEHR_SEITE}"{a}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span>Mehr</span></a>')
    return '<nav class="untere-leiste" aria-label="Hauptbereiche">' + "".join(eintraege) + "</nav>"


def bereichsleiste_html(pfad, erlaubt, zaehler):
    """Kleine Reiterleiste mit den Unterpunkten des aktuellen Bereichs (Tablet/Handy; am PC zeigt das die Seitenleiste)."""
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
    """„Mehr“: alle Bereiche als große Liste (Handy/iPad), jeder führt zur Bereichsübersicht."""
    zeilen = []
    for b, punkte in sichtbare_bereiche(erlaubt):
        ziel = "/admin" if b[0] == "uebersicht" else f"{BEREICHSSEITE}?b={b[0]}"
        zahl = _zahl(punkte, zaehler)
        punkt = f'<i class="vw-punkt">{zahl}</i>' if zahl else ""
        zeilen.append(
            f'<a class="bereich-zeile" href="{ziel}"><span class="bereich-symbol">{symbol(b[3])}</span>'
            f'<span class="bereich-text"><b>{esc(b[1])}</b><small>{esc(b[2])}</small></span>{punkt}<span class="vw-pfeil" aria-hidden="true">›</span></a>'
        )
    return '<div class="bereich-liste">' + "".join(zeilen) + "</div>"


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
        k.append(("/standort/zeit?wunsch=pause", "Pause", "/time", "", 0))
    if kann_bestellen:
        k.append(("/", "Bestellung aufgeben", "/", "", 0))
    k.append(("/standort/auftraege", "Kundenauftrag suchen", "/meine-bestellungen", "", 0))
    k.append(("/messages/select", "Nachrichten", "/messages/select", "", ungelesen))
    if inventur_offen:
        k.append(("/inventur", "Inventur", "/inventur", "", 0))
    k.append(("/beleg", "Beleg fotografieren", "/inventur", "", 0))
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
    rest += [("/beleg", "Beleg fotografieren"), ("/standort/produktion", "Produktion"), ("/logout", "Abmelden")]
    mehr_aktiv = pfad in ("/meine-bestellungen", "/inventur", "/beleg") or pfad.startswith(("/messages", "/standort/produktion"))
    blatt = "".join(f'<a href="{esc(h)}">{esc(t)}</a>' for h, t in rest)
    punkt = '<span class="nav-dot" aria-label="neue Nachrichten"></span>' if ungelesen else ""
    e.append(f'<details class="standort-mehr"><summary{" aria-current=page" if mehr_aktiv else ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span>Mehr</span>{punkt}</summary>'
             f'<div class="standort-mehr-blatt">{blatt}</div></details>')
    return '<nav class="standort-unten" aria-label="Standortbereiche">' + "".join(e) + "</nav>"

