#!/usr/bin/env python3
"""AP08 – Seiten der Produktionsplanung und des Unternehmenskalenders.

Verwaltung (Recht ``produktion.verwalten``): Übersicht, Aufgabe, Regeln, Übernahme, Kalender.
Standort (angemeldeter Standort, nur eigene Aufgaben): Tagesliste, Abschluss mit persönlicher PIN.
Keine Preise, keine Kontaktdaten, alle Texte maskiert.
"""
import html
from datetime import timedelta

import datenbank as dbk
import onlineshop as op
import produktion as pr
import termine as term
import sammelbearbeitung as sb

H = {}
RECHT = "produktion.verwalten"

# Alles, was nicht täglich gebraucht wird: eine Seite hinter dem Knopf unter dem Wochenplan
MEHR = [("/admin/produktion/neu", "Neue Aufgabe", "Etwas von Hand eintragen, das nicht aus einem Kundenauftrag kommt"),
        ("/admin/produktion?ansicht=liste", "Alle Aufgaben", "Liste zum Filtern und um mehrere Aufgaben gemeinsam zu bearbeiten"),
        ("/admin/produktion?ansicht=liste&status=fertig", "Erledigte Aufgaben", "Nachsehen, was wann und von wem gemacht wurde"),
        ("/admin/kalender", "Kalender", "Alle Termine als Tag, Woche oder Monat"),
        ("/admin/produktion/rueckgaben", "Rückgaben", "Welche Eisvitrinen und Eistonnen zurückkommen"),
        ("/admin/produktion/regeln", "Regeln", "Produktionstage, Vorlauf, Feiertage und Ausnahmen"),
        ("/admin/produktion/uebernahme", "Übernahme und Zuordnung", "Ältere Aufträge übernehmen, Produkte einer Produktart zuordnen")]
VOLL_RECHT = "kundenauftraege.verwalten"        # ganze Kundenaufträge, Kundennamen und Kontaktdaten


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _w(form, name, standard=""):
    wert = form.get(name, standard)
    if isinstance(wert, list):
        wert = wert[0] if wert else standard
    return str(wert if wert is not None and not hasattr(wert, "content") else standard).strip()


def _liste(daten, name):
    wert = daten.get(name)
    if wert is None:
        return []
    return [str(x) for x in (wert if isinstance(wert, list) else [wert])]


def _kopf(titel, unter, aktiv, aktionen=""):
    """Seitenkopf. Jede Unterseite führt oben links zum Wochenplan zurück; ``aktiv`` = "woche" ist der Wochenplan selbst."""
    zurueck = "" if aktiv == "woche" else '<p class="pw-zurueck"><a href="/admin/produktion">‹ Zum Wochenplan</a></p>'
    return zurueck + H["admin_kopf"](titel, unter, aktionen)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _keine_rechte(titel, aktiv):
    return _kopf(titel, "", aktiv) + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung „Produktionsaufgaben und Kalender“.</div>'


def _datum(iso):
    iso = (iso or "")[:10]
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if len(iso) == 10 else ""


def _kurz(iso):
    t = term.als_tag(iso)
    return f"{term.WOCHENTAGE[t.weekday()][:2]} {t.day:02d}.{t.month:02d}." if t else ""


def _optionen(paare, aktuell, leer="Alle"):
    teile = [f'<option value="">{esc(leer)}</option>'] if leer is not None else []
    for k, n in paare:
        teile.append(f'<option value="{esc(k)}"{" selected" if k == aktuell else ""}>{esc(n)}</option>')
    return "".join(teile)


def _standorte():
    return [(l["name"], l["name"]) for l in H["get_locations"]() if l.get("name")]


ART_FARBE = {"backen": "var(--op-muted)", "torte": "var(--op-primary)", "praline": "var(--op-primary)", "vitrine": "var(--st-best-fg)", "tonne": "var(--st-warn-fg)", "gemischt": "var(--op-muted)", "sonstiges": "var(--op-muted)",
             "urlaub": "var(--st-ok-fg)", "krank": "var(--st-fehler-fg)", "ueberstunden": "var(--st-warn-fg)", "unbezahlt": "#777"}
TYP_NAME = {"herstellung": "Herstellung", "dekoration": "Dekoration", "abholung": "Kundenabholung", "rueckgabe": "Mietgeräterückgabe", "abwesenheit": "Abwesenheit"}
TYP_KLASSE = {"herstellung": "ty-h", "dekoration": "ty-d", "abholung": "ty-a", "rueckgabe": "ty-r", "abwesenheit": "ty-w"}
ART_NAMEN = {"backen": "Backen", "torte": "Torte", "praline": "Praline", "vitrine": "Vitrine", "tonne": "Tonne", "gemischt": "gemischt", "sonstiges": "Sonstiges"}


ART_FILTER = [(a, term.ART_NAMEN[a]) for a in pr.PLAN_ARTEN] + [("backen", "Backen (manuell)")]


def _voll(h):
    return h.darf(VOLL_RECHT)


def _status_marke(t):
    farbe = {"offen": "var(--op-muted)", "in_arbeit": "var(--st-best-fg)", "fertig": "var(--st-ok-fg)", "storniert": "var(--st-fehler-fg)"}.get(t["status"], "#555")
    text = t["status_name"] + (" · ÜBERFÄLLIG" if t["ueberfaellig"] else "")
    return f'<span class="vw-marke" style="color:{"var(--st-fehler-fg)" if t["ueberfaellig"] else farbe};font-weight:700">{esc(text)}</span>'


def _hinweise(t):
    teile = []
    if t["manuell_verschoben"]:
        teile.append('<span class="pr-tag">manuell verschoben</span>')
    if t["konflikt"]:
        teile.append('<span class="pr-tag pr-warn">Konflikt</span>')
    return " ".join(teile)


def _zusammenfassung(d):
    if d.get("quelle") in ("manuell", "alt"):
        return " – ".join(x for x in (esc(d.get("kunde")), esc(d.get("produkt")), esc(d.get("notiz"))) if x) or "(ohne Beschreibung)"
    teile = []
    if d.get("menge"):
        m = d["menge"]
        teile.append(f'{int(m) if float(m) == int(m) else m}×')
    teile.append(esc(d.get("produkt", "")))
    gr = "; ".join((f"{esc(g)}: {esc(w)}" if g else esc(w)) for g, w in d.get("gruppen", []))
    return " ".join(teile) + (f" – {gr}" if gr else "")


# ================================================================== Übersicht

ZEITRAEUME = [("", "Alle offenen"), ("heute", "Heute"), ("morgen", "Morgen"), ("woche", "Diese Woche"), ("naechste_woche", "Nächste Woche"), ("individuell", "Zeitraum wählen")]
STATUS_FILTER = [("aktiv", "Offen und in Bearbeitung"), ("offen", "Offen"), ("in_arbeit", "In Bearbeitung"), ("fertig", "Fertig"), ("storniert", "Storniert"),
                 ("ueberfaellig", "Überfällig"), ("konflikt", "Mit Konflikt")]


LISTE_ANGABEN = ("ansicht", "zeitraum", "art", "typ", "standort", "status", "von", "bis")


def seite_uebersicht(h, query):
    """Startseite der Produktion: der Wochenplan. Mit einer Filterangabe (Verweise, Lesezeichen) erscheint die Liste aller Aufgaben."""
    if not h.darf(RECHT):
        return _keine_rechte("Produktion", "woche")
    if _p(query, "fehler"):
        return _fehlerseite(query, h)
    if any(_p(query, x) for x in LISTE_ANGABEN):
        return seite_liste(h, query)
    return seite_woche(h, query)


def _achtung(k):
    """Meldungen, die jemand ansehen muss – auf dem Wochenplan und in der Liste."""
    m = []
    if k["unklar"]:
        m.append(f'{k["unklar"]} Auftragsposten sind keiner Produktart zugeordnet. <a href="/admin/produktion/uebernahme#zuordnen">Jetzt zuordnen</a>')
    if k["fehler"]:
        m.append(f'{k["fehler"]} Aktualisierung(en) sind fehlgeschlagen. <a href="/admin/produktion?fehler=1">Ansehen und wiederholen</a>')
    if k["konflikte"]:
        m.append(f'{k["konflikte"]} {"Aufgabe passt" if k["konflikte"] == 1 else "Aufgaben passen"} nicht mehr zum geänderten Auftrag. <a href="/admin/produktion?status=konflikt">Ansehen</a>')
    return "".join(f'<div class="vw-meldung fehler">{x}</div>' for x in m)


# ------------------------------------------------------------------ Wochenplan (Auswahl des Betreibers vom 29.12.2026)

MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
GROESSE = ("größe", "groesse", "packung", "stück", "stueck", "personen", "plätze", "durchmesser")
HAKEN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>'


def _woche_von(query):
    tag = term.als_tag(_p(query, "tag")) or pr.heute()
    return tag - timedelta(days=tag.weekday())


def _wochentext(mo):
    so = mo + timedelta(days=6)
    jahr = f" {so.year}" if abs((so - pr.heute()).days) > 180 else ""
    return f'{mo.day}.{"" if mo.month == so.month else " " + MONATE[mo.month - 1]} bis {so.day}. {MONATE[so.month - 1]}{jahr}'


def _wochenwahl(mo, adresse):
    def a(tag, zeichen, name):
        return f'<a class="pw-pfeil" href="{adresse}?tag={tag.isoformat()}" aria-label="{name}">{zeichen}</a>'
    jetzt = mo <= pr.heute() <= mo + timedelta(days=6)
    return (f'<div class="pw-wahl"><span>{a(mo - timedelta(days=7), "‹", "Vorige Woche")}<b>{esc(_wochentext(mo))}</b>{a(mo + timedelta(days=7), "›", "Nächste Woche")}</span>'
            + ("" if jetzt else f'<a class="button" href="{adresse}">Diese Woche</a>') + "</div>")


def _karte_text(t, mit_kunde):
    """-> (Marke, Klasse der Marke, Titel, Unterzeile) einer Aufgabenkarte."""
    d = t["details"]
    if t["manuell"]:
        titel = d.get("produkt") or d.get("kunde") or t["art_name"]
        unter = d.get("kunde") if d.get("produkt") else ""
    else:
        m = float(d.get("menge") or 1)
        gruppen = d.get("gruppen") or []
        groesse = (next((w for g, w in gruppen if any(x in str(g).lower() for x in GROESSE)), "") or next((w for g, w in gruppen if not g and "miet" not in str(w).lower()), ""))
        titel = (f"{m:g}× " if m != 1 else "") + (d.get("produkt") or t["art_name"]) + (f" {groesse}" if groesse and str(groesse).lower() not in str(d.get("produkt") or "").lower() else "")
        unter = (d.get("kunde") if mit_kunde else "") or f'Auftrag {d.get("bestellnummer") or ""}'
        if t["typ"] == "dekoration" and d.get("abholzeit"):
            unter += f' · Abholung {d["abholzeit"]}\u00a0Uhr'
    marke = "Backen" if t["art"] == "backen" else "Dekorieren" if t["typ"] == "dekoration" else "Herstellen"
    return marke, "pw-deko" if t["typ"] == "dekoration" else "", titel, unter or ""


def _karte_kopf(t, mit_kunde, heute):
    marke, klasse, titel, unter = _karte_text(t, mit_kunde)
    zusatz = ""
    if t["ueberfaellig"]:
        f = term.als_tag(t["faellig"])
        zusatz += f'<span class="pw-warn">Seit {"gestern" if (heute - f).days == 1 else esc(_kurz(t["faellig"]))} offen</span>'
    if t["konflikt"]:
        zusatz += '<span class="pw-warn">Auftrag wurde geändert</span>'
    arbeit = '<i class="pw-marke pw-arbeit">In Arbeit</i>' if t["status"] == "in_arbeit" else ""
    return f'<span class="pw-marken"><i class="pw-marke {klasse}">{marke}</i>{arbeit}</span><b class="pw-titel">{esc(titel)}</b><span class="pw-unter">{esc(unter)}</span>{zusatz}'


def _karte_zentrale(t, mo, heute, mit_kunde):
    fertig = t["status"] == "fertig"
    text = "Doch nicht fertig" if fertig else "Fertig"
    return (f'<article class="pw-karte{" pw-fertig" if fertig else ""}{" pw-spaet" if t["ueberfaellig"] else ""}" id="aufgabe-{t["id"]}"><a class="pw-text" href="/admin/produktion/aufgabe?id={t["id"]}">{_karte_kopf(t, mit_kunde, heute)}</a>'
            f'<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="aktion" value="status"><input type="hidden" name="id" value="{t["id"]}"><input type="hidden" name="woche" value="{mo.isoformat()}">'
            f'<button class="pw-knopf" name="status" value="{"offen" if fertig else "fertig"}">{HAKEN}<span>{text}</span></button></form></article>')


def _wochenplan(mo, karte, standort=None):
    """Die sieben Tage als Spalten (am Handy untereinander). ``karte(t)`` baut die Karte einer Aufgabe.
    In der laufenden Woche stehen offene Aufgaben vergangener Tage bei „heute“, damit nichts liegen bleibt."""
    heute, so = pr.heute(), mo + timedelta(days=6)
    laufend = mo <= heute <= so
    liste = [t for t in pr.aufgaben({"von": mo.isoformat(), "bis": so.isoformat(), "mit_ueberfaelligen": laufend}, standort) if t["status"] != "storniert"]
    if laufend:             # heute nachgeholte Aufgaben bleiben heute sichtbar, damit sich ein Versehen zurücknehmen lässt
        da = {t["id"] for t in liste}
        liste += [t for t in pr.aufgaben({"status": "fertig", "von": (heute - timedelta(days=30)).isoformat(), "bis": (mo - timedelta(days=1)).isoformat()}, standort)
                  if t["id"] not in da and str(t["erledigt_am"] or "")[:10] == heute.isoformat()]
    je_tag = {mo + timedelta(days=i): [] for i in range(7)}
    for t in liste:
        tag = term.als_tag(t["faellig"])
        if laufend and tag < heute and (t["status"] != "fertig" or str(t["erledigt_am"] or "")[:10] == heute.isoformat()):
            tag = heute
        je_tag[tag].append(t)
    arbeit = pr.arbeitstage(mo, so)
    spalten = ""
    for tag, auf in je_tag.items():
        kurz, datum = term.WOCHENTAGE[tag.weekday()][:2], f"{tag.day:02d}.{tag.month:02d}."
        if laufend and tag < heute or not auf and tag != heute and (tag < heute or not arbeit[tag]):
            grund = "vorbei" if tag < heute else "Feier&shy;tag" if tag in term.feiertage(tag.year) else "frei"
            if auf and standort is None:
                grund = f'<a href="/admin/produktion?ansicht=liste&amp;status=fertig&amp;von={tag.isoformat()}&amp;bis={tag.isoformat()}">{len(auf)} fertig</a>'
            spalten += f'<section class="pw-schmal{" pw-vorbei" if laufend and tag < heute else ""}"><h3>{kurz}</h3><span>{datum}</span><span>{grund}</span></section>'
            continue
        auf.sort(key=lambda t: (t["status"] == "fertig", t["typ"] != "dekoration", t["faellig"], t["art"], t["id"]))
        inhalt = "".join(karte(t) for t in auf) or f'<p class="pw-leer">{"Heute ist nichts zu tun." if tag == heute else "Noch nichts geplant."}</p>'
        spalten += f'<section class="pw-tag{" pw-heute" if tag == heute else ""}"><h3>{kurz} <small>{"heute, " if tag == heute else ""}{datum}</small></h3>{inhalt}</section>'
    return f'<div class="pw-woche">{spalten}</div>'


def seite_woche(h, query):
    mo, heute, voll = _woche_von(query), pr.heute(), _voll(h)
    return (_kopf("Produktion", "", "woche", _wochenwahl(mo, "/admin/produktion")) + _meld(query) + _achtung(pr.kennzahlen())
            + _wochenplan(mo, lambda t: _karte_zentrale(t, mo, heute, voll))
            + '<p class="pw-mehr"><a class="button" href="/admin/produktion/mehr">Neue Aufgabe, Rückgaben, Regeln</a></p>')


def seite_mehr(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Mehr zur Produktion", "mehr")
    return (_kopf("Mehr zur Produktion", "", "mehr") + _meld(query) + '<div class="pw-liste">'
            + "".join(f'<a href="{esc(a)}"><span><b>{esc(n)}</b><small>{esc(b)}</small></span><span class="vw-pfeil" aria-hidden="true">›</span></a>' for a, n, b in MEHR) + "</div>")


# ------------------------------------------------------------------ Liste aller Aufgaben mit Filter und Sammelbearbeitung

def seite_liste(h, query):
    zr = _p(query, "zeitraum")
    f = {"zeitraum": "" if zr == "individuell" else zr, "art": _p(query, "art"), "standort": _p(query, "standort"), "typ": _p(query, "typ"),
         "status": _p(query, "status", "aktiv"), "von": _p(query, "von"), "bis": _p(query, "bis")}
    if zr:
        f["mit_ueberfaelligen"] = f["status"] in ("aktiv", "offen", "in_arbeit")
    liste = pr.aufgaben(f)
    k = pr.kennzahlen()
    kacheln = "".join(f'<div class="pr-kachel{" pr-rot" if rot and zahl else ""}"><b>{zahl}</b><span>{esc(text)}</span></div>' for text, zahl, rot in (
        ("Produktion heute", k["heute"], False), ("Offene Aufgaben", k["offen"], False), ("Überfällig", k["ueberfaellig"], True),
        ("Dekorationen heute", k["dekoration_heute"], False), ("Konflikte", k["konflikte"], True), ("Fehlgeschlagene Aktualisierungen", k["fehler"], True)))
    filt = (f'<form method="get" action="/admin/produktion" class="vw-filter"><input type="hidden" name="ansicht" value="liste"><label>Zeitraum<select name="zeitraum">{_optionen(ZEITRAEUME, zr, None)}</select></label>'
            f'<label>von<input type="date" name="von" value="{esc(f["von"])}"></label><label>bis<input type="date" name="bis" value="{esc(f["bis"])}"></label>'
            f'<label>Produktart<select name="art">{_optionen(ART_FILTER, f["art"])}</select></label>'
            f'<label>Aufgabe<select name="typ">{_optionen(pr.TYPEN, f["typ"])}</select></label>'
            f'<label>Standort<select name="standort">{_optionen(_standorte(), f["standort"])}</select></label>'
            f'<label>Status<select name="status">{_optionen(STATUS_FILTER, f["status"], None)}</select></label>'
            '<button class="button primary">Anzeigen</button></form>')
    zeilen = "".join(_zeile(t, _voll(h)) for t in liste)
    tabelle = (f'<div class="vw-tabelle-hülle"><table class="vw-tabelle pr-tabelle"><thead><tr><th>Fällig</th><th>Aufgabe</th><th>Auftrag</th><th>Standort</th><th>Abholung</th><th>Status</th><th></th></tr></thead><tbody>{zeilen}</tbody></table></div>'
               if zeilen else '<p class="muted">Für diese Auswahl gibt es keine Aufgaben.</p>')
    return (_kopf("Alle Aufgaben", "Automatisch aus den Kundenaufträgen geplant: Eistorten, Eispralinen, Mobile Eisvitrinen und Eistonnen", "uebersicht",
                     '<a class="button primary" href="/admin/produktion/neu">Neue manuelle Aufgabe</a>')
            + _meld(query) + _achtung(k) + f'<div class="pr-kacheln">{kacheln}</div>' + filt + tabelle + sb.leiste(h, "produktion"))


def _zeile(t, mit_kunde=True):
    d = t["details"]
    ort = esc(t["standort"] or "–")
    if t["manuell"]:
        herkunft = "aus dem alten Plan" if d.get("quelle") == "alt" else "manuell"
        return (f'<tr class="{"pr-ueberfaellig" if t["ueberfaellig"] else ""}"{sb.zeile("produktion", t["id"])}><td><b>{esc(_kurz(t["faellig"]))}</b></td>'
                f'<td><span class="pr-art" style="border-color:{ART_FARBE.get(t["art"], "#666")}">{esc(t["art_name"])}</span><br><span class="vw-klein">{_zusammenfassung(d)}</span> {_hinweise(t)}</td>'
                f'<td><span class="pr-tag">{herkunft}</span></td><td>{ort}</td><td>–</td><td>{_status_marke(t)}</td>'
                f'<td><a class="button" href="/admin/produktion/aufgabe?id={t["id"]}">Öffnen</a></td></tr>')
    return (f'<tr class="{"pr-ueberfaellig" if t["ueberfaellig"] else ""}"{sb.zeile("produktion", t["id"])}><td><b>{esc(_kurz(t["faellig"]))}</b></td>'
            f'<td><span class="pr-art" style="border-color:{ART_FARBE.get(t["art"], "#666")}">{esc(t["art_name"])}</span> <b>{esc(t["typ_name"])}</b><br><span class="vw-klein">{_zusammenfassung(d)}</span> {_hinweise(t)}</td>'
            f'<td>{esc(d.get("bestellnummer"))}<br><span class="vw-klein">{esc(d.get("kunde")) if mit_kunde else ""}</span></td><td>{ort}</td>'
            f'<td>{esc(_kurz(d.get("abholdatum")))} {esc(d.get("abholzeit"))}</td><td>{_status_marke(t)}</td>'
            f'<td><a class="button" href="/admin/produktion/aufgabe?id={t["id"]}">Öffnen</a></td></tr>')


def _fehlerseite(query, h=None):
    import auftraege as au
    fehler = au.aktualisierung_fehler()
    zeilen = "".join(f'<tr><td>{esc(x.get("bestellnummer") or x["bestell_id"])}</td><td>{esc(x["grund"])}</td><td>{esc(x["versuche"])}</td><td>{esc(x["letzter_fehler"])}</td>'
                     f'<td>{esc(str(x.get("angefordert_am") or "")[:16])}</td><td><a class="button" href="{"/admin/auftrag" if h is not None and _voll(h) else "/admin/produktion/auftrag"}?id={x["bestell_id"]}">Auftrag</a></td></tr>' for x in fehler)
    knopf = ('<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="aktion" value="fehler_wiederholen"><button class="button primary">Alle jetzt erneut versuchen</button></form>'
             if fehler else "")
    return (_kopf("Fehlgeschlagene Produktionsaktualisierungen", "Bleiben sichtbar, bis die Aufgaben stimmen. Sie werden automatisch wiederholt.", "uebersicht", knopf)
            + _meld(query) + ('<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Auftrag</th><th>Anlass</th><th>Versuche</th><th>Fehler</th><th>Seit</th><th></th></tr></thead>'
                              f'<tbody>{zeilen}</tbody></table></div>' if fehler else '<p class="muted">Keine fehlgeschlagenen Aktualisierungen.</p>'))


# ================================================================== Aufgabe

def seite_aufgabe(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Produktionsaufgabe", "uebersicht")
    try:
        tid = int(_p(query, "id") or 0)
    except ValueError:
        tid = 0
    t = pr.aufgabe(tid)
    if not t:
        return _kopf("Produktionsaufgabe", "", "uebersicht") + '<div class="vw-meldung fehler">Diese Aufgabe gibt es nicht.</div>'
    d = t["details"]
    if t["manuell"]:
        zeilen = [("Herkunft", "aus dem alten Produktionsplan übernommen" if d.get("quelle") == "alt" else "manuell angelegt"), ("Name / Kunde", esc(d.get("kunde"))),
                  ("Bestellter Inhalt", esc(d.get("produkt"))), ("Notiz", esc(d.get("notiz"))), ("Bereich", esc(t["art_name"])), ("Standort", esc(t["standort"] or "–"))]
        if d.get("quelle") == "alt":
            zeilen.append(("Alter Plan", f'Eintrag {esc(d.get("alt_id"))} · Bereich „{esc(d.get("alt_bereich"))}“ · Standort {esc(d.get("alt_standort"))}' + (" · mit Foto" if d.get("bild") else "")))
    else:
        link = (f'<a href="/admin/auftrag?id={t["bestellung_id"]}">{esc(d.get("bestellnummer"))}</a>' if _voll(h)
                else f'<a href="/admin/produktion/auftrag?id={t["bestellung_id"]}">{esc(d.get("bestellnummer"))} – Produktionsansicht</a>')
        zeilen = [("Auftrag", link)] + ([("Kunde", esc(d.get("kunde")))] if _voll(h) else []) + [
                  ("Produkt", esc(d.get("produkt"))), ("Menge", esc(f'{float(d.get("menge") or 1):g}'))] + [(esc(g or "Angabe"), esc(w)) for g, w in d.get("gruppen", [])] + [("Abholung", f'{esc(_kurz(d.get("abholdatum")))} {esc(d.get("abholzeit"))} Uhr'),
                  ("Abholort", esc(d.get("standort")))]
    if d.get("sonderwunsch"):
        zeilen.append(("Sonderwunsch", esc(d["sonderwunsch"])))
    if d.get("auftragsnotiz"):
        zeilen.append(("Notiz im Auftrag", esc(d["auftragsnotiz"])))
    if d.get("rueckgabe"):
        zeilen.append(("Rückgabe", esc(d["rueckgabe"])))
    if d.get("mietdauer"):
        zeilen.append(("Mietdauer", esc(d["mietdauer"])))
    for g in d.get("geraete", []):
        zeilen.append((f'Gerät {esc(g["geraet"])}', f'{esc(g["groesse"])} Plätze: Abholung {esc(g["abholung"])}, Rückgabe {esc(g["rueckgabe"])}'))
    if d.get("erkannt_aus"):
        zeilen.append(("Produktart erkannt aus", esc(d["erkannt_aus"])))
    tab = '<dl class="pw-daten">' + "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in zeilen if v) + "</dl>"
    konflikt = ""
    if t["konflikt"]:
        konflikt = (f'<div class="vw-meldung fehler"><b>Konflikt:</b> {esc(t["konflikt"])}'
                    + (f'<br><span class="vw-klein">Neue Auftragsdaten: {_zusammenfassung(t["details_neu"])} (Abholung {esc(_kurz(t["details_neu"].get("abholdatum")))})</span>' if t.get("details_neu") else "")
                    + f'<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="id" value="{t["id"]}"><input type="hidden" name="aktion" value="quittieren">'
                      '<label>Bemerkung<input name="bemerkung" maxlength="200"></label><button class="button">Als geprüft vermerken</button></form></div>')
    aktiv = t["status"] in ("offen", "in_arbeit")
    def knopf(status, name, klasse=""):
        return (f'<form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="id" value="{t["id"]}"><input type="hidden" name="aktion" value="status">'
                f'<input type="hidden" name="status" value="{status}"><button class="button{klasse}">{esc(name)}</button></form>')
    haupt = knopf("fertig", "Fertig", " primary") if aktiv else knopf("offen", "Doch nicht fertig" if t["status"] == "fertig" else "Wieder öffnen", " primary")
    naechster = pr.naechster_arbeitstag(t) if aktiv else None
    if naechster:
        haupt += (f'<form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="id" value="{t["id"]}"><input type="hidden" name="aktion" value="verschieben">'
                  f'<input type="hidden" name="datum" value="{naechster.isoformat()}"><button class="button">Auf {esc(term.WOCHENTAGE[naechster.weekday()])}, {naechster.day:02d}.{naechster.month:02d}. schieben</button></form>')
    uebrige = "".join(knopf(s, {"in_arbeit": "In Bearbeitung", "offen": "Wieder auf offen", "fertig": "Fertig", "storniert": "Stornieren"}[s])
                      for s, _n in pr.STATUS if s != t["status"] and s != ("fertig" if aktiv else "offen"))
    bearbeiten = (f'<p><a class="button" href="/admin/produktion/neu?id={t["id"]}">Bearbeiten</a></p>' if t["manuell"] and aktiv else "")
    verschieben = ""
    if aktiv:
        verschieben = (f'<form method="post" action="/admin/produktion/aktion" class="vw-box"><input type="hidden" name="id" value="{t["id"]}"><input type="hidden" name="aktion" value="verschieben">'
                       f'<h3>Termin verschieben</h3><p class="vw-klein">{("Berechneter Termin: " + esc(_kurz(t["auto_faellig"])) + ". Manuell verschobene Aufgaben bleiben bei Regeländerungen stehen.") if not t["manuell"] else "Manuell angelegte Aufgaben werden von der automatischen Planung nie verändert."}</p>'
                       f'<label>Neuer Tag<input type="date" name="datum" value="{esc(t["faellig"])}" required></label><label>Grund<input name="grund" maxlength="200"></label>'
                       '<button class="button primary">Verschieben</button></form>')
        if t["manuell_verschoben"] and not t["manuell"]:
            verschieben += (f'<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="id" value="{t["id"]}"><input type="hidden" name="aktion" value="automatisch">'
                            '<button class="button">Wieder den berechneten Termin nehmen</button></form>')
    weiteres = f'<div class="pr-knoepfe">{uebrige}</div>{bearbeiten}{verschieben}'
    verlauf = "".join(f'<tr><td>{esc(v["zeit"][:16])}</td><td>{esc(_ART_LOG.get(v["art"], v["art"]))}</td><td>{esc(v["wer"] or "")}{" (ID " + esc(v["wer_id"]) + ")" if v["wer_id"] else ""}'
                      f'{" · " + esc(v["standort"]) if v["standort"] else ""}</td><td>{esc(_log_text(v))}</td></tr>' for v in pr.verlauf(tid))
    erledigt = (f'<p>Erledigt von {esc(t["erledigt_von"])} (ID {esc(t["erledigt_von_id"])}) am {esc((t["erledigt_am"] or "")[:16])} · {esc(t["erledigt_standort"])}</p>'
                if t["erledigt_am"] and t["erledigt_von"] else "")
    return (_kopf(_karte_text(t, _voll(h))[2], f'{esc(t["typ_name"] if not t["manuell"] else t["art_name"])} · fällig {esc(_kurz(t["faellig"]))} · {_status_marke(t)} {_hinweise(t)}', "uebersicht")
            + _meld(query) + konflikt + erledigt + tab + f'<div class="pr-knoepfe pw-haupt">{haupt}</div>'
            + f'<details class="akte-klapp"><summary>Anderer Tag, in Bearbeitung, stornieren</summary><div>{weiteres}</div></details>'
            + (f'<details class="akte-klapp"><summary>Verlauf</summary><div><div class="vw-tabelle-hülle"><table class="vw-tabelle"><tbody>{verlauf}</tbody></table></div></div></details>' if verlauf else ""))


_ART_LOG = {"angelegt": "Angelegt", "status": "Status", "verschoben": "Verschoben", "termin_automatisch": "Termin neu berechnet", "auftrag_geaendert": "Auftrag geändert",
            "konflikt": "Konflikt", "konflikt_geprueft": "Konflikt geprüft", "storniert_automatisch": "Automatisch storniert", "wieder_offen": "Wieder geöffnet",
            "automatisch_zurueck": "Berechneter Termin", "bearbeitet": "Bearbeitet", "uebernommen": "Aus altem Plan übernommen"}


def _log_text(v):
    return " ".join(x for x in (v.get("vorher") or "", "→" if v.get("vorher") and v.get("nachher") else "", v.get("nachher") or "", f'({v["bemerkung"]})' if v.get("bemerkung") else "") if x)[:300]



# ================================================================== Manuelle Aufgabe

def seite_neu(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Manuelle Aufgabe", "uebersicht")
    t = None
    if _p(query, "id").isdigit():
        t = pr.aufgabe(int(_p(query, "id")))
        if not t or not t["manuell"]:
            return _kopf("Manuelle Aufgabe", "", "uebersicht") + '<div class="vw-meldung fehler">Diese manuelle Aufgabe gibt es nicht.</div>'
    d = t["details"] if t else {}
    art = t["art"] if t else _p(query, "art", "torte")
    standorte = _standorte()
    aktuell = (t["standort"] if t else "") or next((n for n, _ in standorte if n.lower() == "produktion"), "")
    bereiche = [("torte", "Eistorten"), ("vitrine", "Eisvitrinen"), ("backen", "Backen")]
    return (_kopf("Manuelle Produktionsaufgabe" if not t else "Aufgabe bearbeiten", "Für Dinge, die nicht aus einem Kundenauftrag kommen. Die automatische Planung fasst sie nie an.", "uebersicht")
            + _meld(query)
            + f'<form method="post" action="/admin/produktion/aktion" class="vw-formular"><input type="hidden" name="aktion" value="{"manuell_aendern" if t else "manuell_anlegen"}">'
              + (f'<input type="hidden" name="id" value="{t["id"]}">' if t else "")
              + f'<div class="vw-raster"><label>Bereich<select name="art">{_optionen(bereiche, art, None)}</select></label>'
                f'<label>Fällig am<input type="date" name="datum" value="{esc(t["faellig"] if t else _p(query, "datum"))}" required></label>'
                f'<label>Name / Kunde<input name="kunde" maxlength="180" value="{esc(d.get("kunde"))}"></label>'
                f'<label>Bestellter Inhalt<input name="was" maxlength="500" value="{esc(d.get("produkt"))}"></label>'
                f'<label>Standort<select name="standort">{_optionen(standorte, aktuell)}</select></label></div>'
                f'<label>Notiz<textarea name="notiz" maxlength="500" rows="3">{esc(d.get("notiz"))}</textarea></label>'
              '<button class="button primary">Speichern</button></form>')


# ================================================================== Produktionsansicht eines Auftrags (ohne Preise und Kontaktdaten)

def seite_auftrag(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Produktionsansicht", "uebersicht")
    a = pr.produktionsansicht(int(_p(query, "id")) if _p(query, "id").isdigit() else 0)
    if not a:
        return _kopf("Produktionsansicht", "", "uebersicht") + '<div class="vw-meldung fehler">Diesen Auftrag gibt es nicht.</div>'
    pz = ""
    for p in a["posten"]:
        gr = "; ".join((f"{esc(g)}: {esc(w)}" if g else esc(w)) for g, w in p["gruppen"])
        pz += (f'<tr><td>{esc(int(p["menge"]) if float(p["menge"]) == int(p["menge"]) else p["menge"])}×</td><td><b>{esc(p["produkt"])}</b>'
               f'{"<br>" + gr if gr else ""}{"<br><b>Wunsch:</b> " + esc(p["sonderwunsch"]) if p["sonderwunsch"] else ""}{"<br><b>Abholung " + esc(_kurz(p["abholdatum"])) + "</b>" if p["abholdatum"] else ""}</td><td>{esc(p["art_name"] or "keine Produktionsware")}</td></tr>')
    af = "".join(f'<tr><td>{esc(_kurz(t["faellig"]))}</td><td>{esc(t["typ_name"])} {esc(t["art_name"])}</td><td>{_status_marke(t)}</td>'
                 f'<td><a class="button" href="/admin/produktion/aufgabe?id={t["id"]}">Öffnen</a></td></tr>' for t in a["aufgaben"])
    ge = "".join(f'<li>{esc(g["geraet"])} ({esc(g["groesse"])} Plätze): Abholung {esc(g["abholung"])}, Rückgabe {esc(g["rueckgabe"])}</li>' for g in a["geraete"])
    rg = a["rueckgabe_erfasst"]
    voll = f'<p><a class="button" href="/admin/auftrag?id={a["id"]}">Vollständiger Auftrag</a></p>' if _voll(h) else '<p class="vw-klein">Preise, Zahlung und Kontaktdaten werden hier bewusst nicht gezeigt.</p>'
    return (_kopf(f'Auftrag {a["bestellnummer"]}', f'Abholung {esc(_kurz(a["abholdatum"]))} {esc(a["abholzeit"])} Uhr · {esc(a["standort"])}', "uebersicht")
            + ('<div class="vw-meldung fehler">Dieser Auftrag ist storniert.</div>' if a["storniert"] else "")
            + (f'<p><b>Notiz im Auftrag:</b> {esc(a["notiz"])}</p>' if a["notiz"] else "")
            + f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Menge</th><th>Produkt und Angaben</th><th>Produktart</th></tr></thead><tbody>{pz}</tbody></table></div>'
            + (f'<h3>Mietgeräte</h3><ul>{ge}</ul>' if ge else "")
            + (f'<p><b>Rückgabe vorgesehen:</b> {esc(a["rueckgabe"])}</p>' if a["rueckgabe"] else "")
            + (f'<p>Rückgabe erfasst am {esc(rg["zurueck_am"][:16])} von {esc(rg["wer"])}</p>' if rg else "")
            + (f'<h3>Produktionsaufgaben</h3><div class="vw-tabelle-hülle"><table class="vw-tabelle"><tbody>{af}</tbody></table></div>' if af else "")
            + voll)


# ================================================================== Rückgaben Mietgeräte

def seite_rueckgaben(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Rückgaben", "rueckgaben")
    heute = pr.heute()
    ev = pr.ereignisse(heute - timedelta(days=30), heute + timedelta(days=30), {"typ": "rueckgabe"})
    zeilen = ""
    for e in ev:
        link = e["link"] if _voll(h) else f'/admin/produktion/auftrag?id={e.get("auftrag_id", 0)}'
        if e["status"] == "zurueck":
            knopf = (f'<form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="aktion" value="rueckgabe_zurueck"><input type="hidden" name="bestellnummer" value="{esc(e["bestellnummer"])}">'
                     f'<input type="hidden" name="geraet" value="{esc(e["geraet"])}"><button class="button">Erfassung zurücknehmen</button></form>')
        else:
            knopf = (f'<form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="aktion" value="rueckgabe"><input type="hidden" name="bestellnummer" value="{esc(e["bestellnummer"])}">'
                     f'<input type="hidden" name="geraet" value="{esc(e["geraet"])}"><input type="hidden" name="soll" value="{esc(e["soll"])}"><input name="notiz" maxlength="200" placeholder="Notiz (z. B. Zustand)"> <button class="button primary">Ist zurück</button></form>')
        zeilen += (f'<tr class="{"pr-ueberfaellig" if e.get("ueberfaellig") else ""}"{sb.zeile("rueckgaben", e["bestellnummer"], e["geraet"], e["soll"])}><td><b>{esc(_kurz(e["datum"]))}</b> {esc(e["zeit"])}</td><td>{esc(e["titel"])}<br><span class="vw-klein">{esc(e["untertitel"])}</span></td>'
                   f'<td>{esc(e["standort"])}</td><td>{esc(e["status_name"])}{" · ÜBERFÄLLIG" if e.get("ueberfaellig") else ""}</td><td>{knopf}</td><td><a class="button" href="{esc(link)}">Auftrag</a></td></tr>')
    verlauf = "".join(f'<tr><td>{esc(v["zurueck_am"][:16])}</td><td>{esc(v["bestellnummer"])} {esc(v["geraet"])}</td><td>{esc(v["wer"])}{" (ID " + esc(v["wer_id"]) + ")" if v["wer_id"] else ""}{" · " + esc(v["standort"]) if v["standort"] else ""}</td>'
                      f'<td>{esc(v["notiz"])}</td><td>{("zurückgenommen " + esc(v["storniert_am"][:16]) + " von " + esc(v["storniert_von"])) if v["storniert_am"] else "gültig"}</td></tr>' for v in pr.rueckgaben_verlauf())
    return (_kopf("Rückgaben von Mietgeräten", "Hier wird festgehalten, ob ein Gerät tatsächlich zurück ist. Die Buchung (Reservierung) bleibt dabei unverändert.", "rueckgaben")
            + _meld(query)
            + (f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Rückgabe</th><th>Gerät und Auftrag</th><th>Standort</th><th>Stand</th><th></th><th></th></tr></thead><tbody>{zeilen}</tbody></table></div>'
               if zeilen else '<p class="muted">In den nächsten und letzten 30 Tagen gibt es keine Rückgaben.</p>')
            + sb.leiste(h, "rueckgaben") + '<h3>Zuletzt erfasst</h3>'
            + (f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Erfasst</th><th>Gerät</th><th>Von</th><th>Notiz</th><th>Stand</th></tr></thead><tbody>{verlauf}</tbody></table></div>' if verlauf else '<p class="muted">Noch nichts erfasst.</p>'))


# ================================================================== Regeln

def _regeln_aus(daten):
    roh = [t for x in _liste(daten, "pt") for t in x.split(",")]
    tage = sorted({int(x) for x in roh if x.strip().isdigit() and 0 <= int(x) <= 6})
    vl = {}
    for a, _ in term.ARTEN:
        w = _w(daten, "vl_" + a)
        if w != "":
            if not w.isdigit() or not (0 <= int(w) <= 60):
                raise pr.Fehler(f"Der Vorlauf für {term.ART_NAMEN[a]} muss eine Zahl zwischen 0 und 60 sein.")
            vl[a] = int(w)
    if not tage:
        raise pr.Fehler("Bitte mindestens einen Produktionstag ankreuzen.")
    return tage, vl


def seite_regeln(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Regeln", "regeln")
    u = pr.uid()
    con = dbk.verbinden(pr.DB_PFAD)
    try:
        cfg = op.einstellungen(con, u)
        tage_alt, vl_alt = op.produktionstage(cfg), op.vorlauf_je_art(cfg)
        ausn = con.execute("SELECT * FROM shop_produktionsausnahmen WHERE unternehmen_id=? ORDER BY datum, typ", (u,)).fetchall()
    finally:
        con.close()
    vorschau, fehler = "", ""
    tage, vl = list(tage_alt), dict(vl_alt)
    if _p(query, "vorschau"):
        try:
            tage, vl = _regeln_aus(query)
            ab = pr.abweichungen({"tage": tage, "vorlauf": vl})
            gruppe = f'<input type="hidden" name="aktion" value="regeln_speichern">' + f'<input type="hidden" name="pt" value="{",".join(str(t) for t in tage)}">' + "".join(
                f'<input type="hidden" name="vl_{a}" value="{v}">' for a, v in vl.items())
            zeilen = "".join(f'<tr><td>{esc(x["bestellnummer"])}<br><span class="vw-klein">{esc(x["kunde"])}</span></td><td>{esc(term.ART_NAMEN.get(x["art"], x["art"]))} {esc(pr.TYP_NAMEN.get(x["typ"], x["typ"]))}</td>'
                             f'<td>{esc(_kurz(x["alt"]))}</td><td><b>{esc(_kurz(x["neu"]))}</b>{" – liegt in der Vergangenheit!" if x["vergangenheit"] else ""}</td>'
                             f'<td>{"manuell verschoben – bleibt unverändert, Konflikt wird gemeldet" if x["manuell"] else "wird angepasst"}</td></tr>' for x in ab)
            vorschau = (f'<div class="vw-box"><h3>Vorschau der Änderung</h3>'
                        + (f'<p>{len(ab)} offene Aufgabe(n) würden einen anderen berechneten Termin bekommen. Abgeschlossene Aufgaben ändern sich nie.</p><div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Auftrag</th><th>Aufgabe</th><th>Bisher</th><th>Neu</th><th>Folge</th></tr></thead><tbody>{zeilen}</tbody></table></div>'
                           if ab else '<p>Keine offene Aufgabe ändert sich durch diese Regeln.</p>')
                        + f'<form method="post" action="/admin/produktion/aktion" class="pr-inline">{gruppe}<input type="hidden" name="anpassen" value="1"><button class="button primary">Speichern und Aufgaben anpassen</button></form> '
                        + f'<form method="post" action="/admin/produktion/aktion" class="pr-inline">{gruppe}<button class="button">Nur speichern (bestehende Aufgaben bleiben)</button></form></div>')
        except pr.Fehler as e:
            fehler = f'<div class="vw-meldung fehler">{esc(str(e))}</div>'
    boxen = "".join(f'<label class="vw-schalter"><input type="checkbox" name="pt" value="{i}"{" checked" if i in tage else ""}> {esc(n)}</label>' for i, n in enumerate(term.WOCHENTAGE))
    vlf = "".join(f'<label>{esc(n)} (Kalendertage)<input name="vl_{a}" inputmode="numeric" value="{vl.get(a, vl_alt[a])}"></label>' for a, n in term.ARTEN if a != term.ART_SONSTIGES)
    art_opt = _optionen([(a, n) for a, n in term.ARTEN if a != term.ART_SONSTIGES], "", "für alle Produktarten")
    zl = "".join(f'<tr{sb.zeile("ausnahmen", z["id"])}><td>{esc(_kurz(z["datum"]))} {esc(_datum(z["datum"]))}</td><td>{"produktionsfrei" if z["typ"] == "frei" else "zusätzlicher Produktionstag"}</td>'
                 f'<td>{esc(term.ART_NAMEN.get(z["art"], "alle") if z["art"] else "alle")}</td><td>{esc(z["grund"])}</td>'
                 f'<td><form method="post" action="/admin/produktion/aktion"><input type="hidden" name="aktion" value="ausnahme_loeschen"><input type="hidden" name="ausnahme_id" value="{z["id"]}"><button class="button">Entfernen</button></form></td></tr>' for z in ausn)
    return (_kopf("Regeln der Produktion", "Gelten gemeinsam für den Onlineshop (Abholtage) und die Produktionsplanung – es gibt nur diese eine Stelle", "regeln")
            + _meld(query) + fehler + vorschau
            + f'<form method="get" action="/admin/produktion/regeln" class="vw-formular"><input type="hidden" name="vorschau" value="1"><h3>Produktionstage und Vorlauf</h3>'
              f'<p class="vw-klein">Standard: Montag, Dienstag, Donnerstag, Freitag. Fällt der berechnete Tag auf einen produktionsfreien Tag, wird der vorherige Produktionstag genommen.</p>'
              f'<div class="vw-knopfreihe">{boxen}</div><div class="vw-raster">{vlf}</div><button class="button primary">Änderung prüfen (Vorschau)</button></form>'
            + '<h3>Feiertage, produktionsfreie und zusätzliche Tage</h3>'
            + '<p class="vw-klein">Gesetzliche Feiertage in Schleswig-Holstein sind automatisch produktionsfrei. Soll an einem Feiertag doch hergestellt werden, den Tag als zusätzlichen Produktionstag eintragen. Nächste Feiertage: '
            + esc(_naechste_feiertage()) + '</p>'
            + f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Tag</th><th>Art</th><th>gilt für</th><th>Grund</th><th></th></tr></thead><tbody>{zl or "<tr><td colspan=5>Keine Ausnahmen eingetragen.</td></tr>"}</tbody></table></div>' + sb.leiste(h, "ausnahmen")
            + f'<form method="post" action="/admin/produktion/aktion" class="vw-formular"><input type="hidden" name="aktion" value="ausnahme_neu"><div class="vw-raster">'
              f'<label>Tag<input type="date" name="datum" required></label><label>Art<select name="typ"><option value="frei">produktionsfrei (Feiertag, Betriebsruhe)</option><option value="zusatz">zusätzlicher Produktionstag</option></select></label>'
              f'<label>gilt für<select name="art">{art_opt}</select></label><label>Grund<input name="grund" maxlength="120"></label></div>'
              '<button class="button primary">Eintragen und Aufgaben prüfen</button></form>'
            + '<p class="vw-klein">Einzelne Vorlaufzeiten je Produkt (Ausnahmen) stellen Sie beim Produkt im Onlineshop ein. Es gibt keine Tageskapazitäten.</p>')


# ================================================================== Übernahme

def seite_uebernahme(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Übernahme", "uebernahme")
    v = pr.uebernahme_vorschau()
    unklar = pr.unklare_posten()
    zeilen = ""
    for e in v["auftraege"]:
        auf = "".join(f'<li>{esc(pr.TYP_NAMEN[a["typ"]])} {esc(term.ART_NAMEN[a["art"]])}: {esc(_kurz(a["faellig"]))}{" <b>(schon überfällig)</b>" if a["ueberfaellig"] else ""}'
                      f'{" · " + esc(a["erkannt_aus"]) if a["erkannt_aus"] else ""}</li>' for a in e["aufgaben"])
        pb = "".join(f'<li class="pr-warn">{esc(p)}</li>' for p in e["probleme"])
        knopf = (f'<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="aktion" value="uebernehmen"><input type="hidden" name="auftrag" value="{e["id"]}"><button class="button">Übernehmen</button></form>'
                 if e["aufgaben"] else "")
        zeilen += (f'<tr{sb.zeile("uebernahme", e["id"]) if e["aufgaben"] else ""}><td>{knopf}</td>'
                   f'<td><a href="/admin/auftrag?id={e["id"]}">{esc(e["bestellnummer"])}</a><br><span class="vw-klein">{esc(e["kunde"])}</span></td>'
                   f'<td>{esc(_kurz(e["abholdatum"]))} {esc(e["abholzeit"])}<br><span class="vw-klein">{esc(e["standort"])}</span></td><td><ul>{auf}{pb}</ul></td></tr>')
    form = ('<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="aktion" value="uebernehmen_alle"><button class="button primary">Alle erkannten Aufträge übernehmen</button></form>'
            f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th></th><th>Auftrag</th><th>Abholung</th><th>Vorgeschlagene Aufgaben</th></tr></thead><tbody>{zeilen}</tbody></table></div>'
            if zeilen else '<p class="muted">Keine vorhandenen offenen Aufträge zu übernehmen.</p>')
    zuordnung = ""
    if unklar:
        zl = "".join(f'<tr{sb.zeile("produktarten", x["posten_id"])}><td>{esc(x["bestellnummer"])}<br><span class="vw-klein">{esc(x["kunde"])}</span></td><td>{esc(_kurz(x["abholdatum"]))}</td><td>{esc(x["produkt"])}</td>'
                     f'<td><form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="aktion" value="produktart"><input type="hidden" name="posten_id" value="{x["posten_id"]}">'
                     f'<select name="art">{_optionen([(a, term.ART_NAMEN[a]) for a in pr.PLAN_ARTEN] + [("sonstiges", "keine Produktionsware (z. B. Eisschale)")], "", None)}</select> <button class="button">Zuordnen</button></form></td></tr>' for x in unklar)
        zuordnung = (f'<h3 id="zuordnen">Posten ohne erkennbare Produktart ({len(unklar)})</h3><p class="vw-klein">Nur Posten, die sich nicht eindeutig zuordnen lassen. Die Zuordnung gilt für diesen Auftrag und schützt ihn vor Überschreiben durch einen erneuten Import.</p>'
                     f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Auftrag</th><th>Abholung</th><th>Posten</th><th>Zuordnung</th></tr></thead><tbody>{zl}</tbody></table></div>')
    alt = pr.alt_vorschau()
    azl = ""
    for x in alt["offen"]:
        azl += (f'<tr{sb.zeile("altplan", x["alt_id"])}><td><form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="aktion" value="alt_uebernehmen"><input type="hidden" name="alt_id" value="{esc(x["alt_id"])}">'
                f'<button class="button">Übernehmen</button></form></td><td>{esc(_kurz(x["faellig"]))}<br><span class="vw-klein">{esc(x["standort"])}</span></td>'
                f'<td>{esc(ART_NAMEN.get(x["art"], x["bereich"]))}</td><td>{esc(x["kunde"])}<br><span class="vw-klein">{esc(x["was"])} {esc(x["notiz"])}</span></td>'
                f'<td>{esc(pr.STATUS_NAMEN.get(x["status"], x["status"]))}{" · von " + esc(x["erledigt_von"]) if x["erledigt_von"] and x["status"] == "fertig" else ""}'
                f'{"<br><span class=pr-warn>" + esc("; ".join(x["hinweise"])) + "</span>" if x["hinweise"] else ""}</td></tr>')
    alt_form = (f'<h3 id="alt">Alter Produktionsplan ({len(alt["offen"])} noch nicht übernommen, {len(alt["uebernommen"])} übernommen)</h3>'
                '<p class="vw-klein">Die Einträge des bisherigen Wochenplans (Standort „Produktion“) werden mit Datum, Bereich, Standort, Notiz, Status und Erledigt-von in die neue Übersicht übernommen. '
                'Der alte Bestand wird <b>nicht verändert oder gelöscht</b>; übernommene Einträge werden im alten Cockpit ausgeblendet, damit nichts doppelt erscheint. Erneutes Übernehmen erzeugt keine Doppelungen.</p>'
                + (f'<form method="post" action="/admin/produktion/aktion"><input type="hidden" name="aktion" value="alt_alle"><button class="button primary">Alle {len(alt["offen"])} übernehmen</button></form>' if alt["offen"] else '')
                + (f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th></th><th>Fällig</th><th>Bereich</th><th>Auftrag</th><th>Stand im alten Plan</th></tr></thead><tbody>{azl}</tbody></table></div>' if azl else '<p class="muted">Im alten Plan gibt es nichts mehr zu übernehmen.</p>')
                + f'<form method="post" action="/admin/produktion/aktion" class="pr-inline"><input type="hidden" name="aktion" value="alt_laufend"><input type="hidden" name="an" value="{0 if alt["laufend"] else 1}">'
                  f'<p>Neue Einträge, die künftig noch im alten Plan ankommen (z. B. über die Schnittstelle), {"werden <b>automatisch übernommen</b>" if alt["laufend"] else "werden <b>nicht</b> automatisch übernommen"}. '
                  f'<button class="button">{"Automatik ausschalten" if alt["laufend"] else "Automatik einschalten"}</button></p></form>')
    return (_kopf("Übernahme vorhandener Aufträge", "Kontrolliert: Erst die Vorschau prüfen, dann übernehmen. Erledigte, stornierte und vergangene Aufträge werden nie übernommen.", "uebernahme")
            + _meld(query)
            + f'<div class="pr-kacheln"><div class="pr-kachel"><b>{len(v["auftraege"])}</b><span>Aufträge erkannt</span></div><div class="pr-kachel"><b>{v["aufgaben_gesamt"]}</b><span>Aufgaben würden entstehen</span></div>'
              f'<div class="pr-kachel{" pr-rot" if v["ueberfaellig"] else ""}"><b>{v["ueberfaellig"]}</b><span>schon überfällig</span></div><div class="pr-kachel{" pr-rot" if v["mit_problemen"] else ""}"><b>{v["mit_problemen"]}</b><span>mit fehlenden Produktdaten</span></div>'
              f'<div class="pr-kachel"><b>{v["historisch"]}</b><span>erledigt/vergangen – bleiben unberührt</span></div></div>'
            + form + zuordnung + alt_form + sb.leiste(h, "uebernahme") + sb.leiste(h, "produktarten") + sb.leiste(h, "altplan"))


# ================================================================== Kalender

ANSICHTEN = [("woche", "Woche"), ("tag", "Tag"), ("monat", "Monat")]


def _bezug(query):
    t = term.als_tag(_p(query, "datum"))
    return t or pr.heute()


def _zeitraum_kalender(ansicht, tag):
    if ansicht == "tag":
        return tag, tag
    if ansicht == "monat":
        erster = tag.replace(day=1)
        start = erster - timedelta(days=erster.weekday())
        nxt = (erster.replace(day=28) + timedelta(days=4)).replace(day=1)
        ende = nxt - timedelta(days=1)
        return start, ende + timedelta(days=6 - ende.weekday())
    start = tag - timedelta(days=tag.weekday())
    return start, start + timedelta(days=6)


def _ereignis(e, kurz=False):
    farbe = ART_FARBE.get(e["art"], "#666")
    if e["typ"] == "abwesenheit":
        # Mitarbeiterabwesenheit: Art und Name (bzw. „Nicht verfügbar“) statt Produktart
        return (f'<a class="pr-ev {TYP_KLASSE.get(e["typ"], "")}" style="border-left-color:{farbe}" href="{esc(e["link"])}" title="{esc(e["titel"])}">'
                f'{esc(e["titel"])}</a>')
    kennz_liste = list(e["kennzeichen"]) + ([" + ".join(ART_NAMEN.get(a, a) for a in e["arten"])] if len(e.get("arten") or []) > 1 else [])
    kennz = (" · " + ", ".join(kennz_liste)) if kennz_liste else ""
    ueb = " pr-ev-ueber" if e.get("ueberfaellig") else ""
    zeit = f'{esc(e["zeit"])} ' if e["zeit"] else ""
    if kurz:
        return (f'<a class="pr-ev {TYP_KLASSE.get(e["typ"], "")}{ueb}" style="border-left-color:{farbe}" href="{esc(e["link"])}" title="{esc(e["titel"])} {esc(e["untertitel"])}">'
                f'{zeit}<b>{esc(TYP_NAME.get(e["typ"], e["typ"])[:4])}.</b> {esc(ART_NAMEN.get(e["art"], e["art"]))}</a>')
    return (f'<a class="pr-ev {TYP_KLASSE.get(e["typ"], "")}{ueb}" style="border-left-color:{farbe}" href="{esc(e["link"])}"><span class="pr-ev-typ">{esc(TYP_NAME.get(e["typ"], e["typ"]))}</span> '
            f'{zeit}<b>{esc(ART_NAMEN.get(e["art"], e["art"]))}</b> – {esc(e["untertitel"])}'
            f'{" · " + esc(e["standort"]) if e["standort"] else ""}{" · " + esc(e["status_name"]) if e["status_name"] and e["typ"] in ("herstellung", "dekoration") else ""}{esc(kennz)}</a>')


def legende():
    arten = "".join(f'<span class="pr-leg"><i style="background:{ART_FARBE[a]}"></i>{n}</span>' for a, n in (("torte", "Torten"), ("praline", "Pralinen"), ("vitrine", "Vitrinen"), ("tonne", "Tonnen")))
    typen = "".join(f'<span class="pr-leg"><i class="{TYP_KLASSE[t]}"></i>{TYP_NAME[t]}</span>' for t in ("herstellung", "dekoration", "abholung", "rueckgabe"))
    return f'<div class="pr-legende"><b>Farbstreifen = Produkt:</b> {arten}<br><b>Hintergrund = Terminart:</b> {typen}</div>'


def seite_kalender(h, query):
    if not h.darf(RECHT):
        return _keine_rechte("Kalender", "kalender")
    ansicht = _p(query, "ansicht", "woche")
    if ansicht not in dict(ANSICHTEN):
        ansicht = "woche"
    tag = _bezug(query)
    f = {"standort": _p(query, "standort"), "art": _p(query, "art"), "typ": _p(query, "typ"), "status": _p(query, "status")}
    von, bis = _zeitraum_kalender(ansicht, tag)
    ev = pr.ereignisse(von, bis, dict(f, abwesenheit_details=h.darf("personal.abwesenheit_details")))     # AP11: Details zu Abwesenheiten nur mit dem Recht
    if not _voll(h):                    # kein Recht auf ganze Aufträge: Link zur Produktionsansicht statt zu einer gesperrten Seite
        for e in ev:
            if e.get("auftrag_id"):
                e["link"] = f'/admin/produktion/auftrag?id={e["auftrag_id"]}'
    je_tag = {}
    for e in ev:
        je_tag.setdefault(e["datum"], []).append(e)
    schritt = {"tag": 1, "woche": 7, "monat": 0}[ansicht]
    if ansicht == "monat":
        zurueck = (tag.replace(day=1) - timedelta(days=1)).replace(day=1)
        vor = (tag.replace(day=28) + timedelta(days=4)).replace(day=1)
        titel = f'{["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"][tag.month - 1]} {tag.year}'
    else:
        zurueck, vor = tag - timedelta(days=schritt), tag + timedelta(days=schritt)
        titel = _datum(tag.isoformat()) if ansicht == "tag" else f"{_datum(von.isoformat())} – {_datum(bis.isoformat())}"
    basis = "".join(f"&{k}={esc(v)}" for k, v in f.items() if v)

    def link(d, a=None):
        return f'/admin/kalender?ansicht={a or ansicht}&datum={d.isoformat()}{basis}'
    nav = (f'<div class="pr-nav"><a class="button" href="{link(zurueck)}" aria-label="zurück">‹</a><a class="button" href="{link(pr.heute())}">Heute</a>'
           f'<a class="button" href="{link(vor)}" aria-label="vor">›</a><b class="pr-titel">{esc(titel)}</b>'
           + "".join(f'<a class="button{" primary" if k == ansicht else ""}" href="{link(tag, k)}">{n}</a>' for k, n in ANSICHTEN) + '</div>')
    filt = (f'<form method="get" action="/admin/kalender" class="vw-filter"><input type="hidden" name="ansicht" value="{esc(ansicht)}"><input type="hidden" name="datum" value="{tag.isoformat()}">'
            f'<label>Standort<select name="standort">{_optionen(_standorte(), f["standort"])}</select></label>'
            f'<label>Produkt<select name="art">{_optionen(ART_FILTER, f["art"])}</select></label>'
            f'<label>Terminart<select name="typ">{_optionen([("herstellung", "Herstellung"), ("dekoration", "Dekoration"), ("abholung", "Kundenabholung"), ("rueckgabe", "Mietgeräterückgabe"), ("abwesenheit", "Mitarbeiterabwesenheit")], f["typ"])}</select></label>'
            f'<label>Status<select name="status">{_optionen([("offen", "Offen"), ("in_arbeit", "In Bearbeitung"), ("fertig", "Fertig"), ("zurueck", "Zurückgegeben"), ("ueberfaellig", "Überfällig")], f["status"])}</select></label>'
            '<button class="button primary">Filtern</button></form>')
    h_iso = pr.heute().isoformat()
    if ansicht == "monat":
        kopf = "".join(f'<div class="pr-wt">{n[:2]}</div>' for n in term.WOCHENTAGE)
        zellen, d = "", von
        while d <= bis:
            i = d.isoformat()
            inhalt = "".join(_ereignis(e, True) for e in je_tag.get(i, [])[:4])
            mehr = f'<a class="pr-mehr" href="{link(d, "tag")}">+{len(je_tag[i]) - 4} weitere</a>' if len(je_tag.get(i, [])) > 4 else ""
            zellen += (f'<div class="pr-zelle{" pr-heute" if i == h_iso else ""}{" pr-fremd" if d.month != tag.month else ""}"><a class="pr-tagnr" href="{link(d, "tag")}">{d.day}</a>{inhalt}{mehr}</div>')
            d += timedelta(days=1)
        koerper = f'<div class="pr-monat">{kopf}{zellen}</div>'
    elif ansicht == "woche":
        spalten, d = "", von
        while d <= bis:
            i = d.isoformat()
            inhalt = "".join(_ereignis(e) for e in je_tag.get(i, [])) or '<span class="vw-klein">–</span>'
            spalten += f'<section class="pr-spalte{" pr-heute" if i == h_iso else ""}"><h4><a href="{link(d, "tag")}">{esc(term.WOCHENTAGE[d.weekday()][:2])} {d.day:02d}.{d.month:02d}.</a></h4>{inhalt}</section>'
            d += timedelta(days=1)
        koerper = f'<div class="pr-woche">{spalten}</div>'
    else:
        i = tag.isoformat()
        zl = je_tag.get(i, [])
        koerper = (f'<div class="pr-tagesliste"><h3>{esc(term.WOCHENTAGE[tag.weekday()])}, {esc(_datum(i))}</h3>' + ("".join(_ereignis(e) for e in zl) or '<p class="muted">An diesem Tag steht nichts an.</p>') + '</div>')
    return (_kopf("Unternehmenskalender", "Alle Termine aus Produktion, Aufträgen und Mietgeräten an einem Ort", "kalender") + _meld(query) + nav + filt + legende() + koerper)


# ================================================================== Aktionen

AKTIONEN = {"/admin/produktion/aktion"}


def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    if not h.darf(RECHT):
        return ("/admin", "", "Dafür fehlt die Berechtigung.")
    art = _w(form, "aktion")
    try:
        tid = int(_w(form, "id") or 0)
    except ValueError:
        tid = 0
    ziel = f"/admin/produktion/aufgabe?id={tid}" if tid else "/admin/produktion"
    uid = pr.uid()
    woche = term.als_tag(_w(form, "woche")) if art == "status" else None      # abgehakt auf dem Wochenplan: dorthin zurück
    if woche:
        ziel = f"/admin/produktion?tag={woche.isoformat()}"
    try:
        if art == "status":
            return (ziel + (f"#aufgabe-{tid}" if woche else ""), pr.status_setzen(tid, _w(form, "status"), wer), "")
        if art == "verschieben":
            return (ziel, pr.verschieben(tid, _w(form, "datum"), wer, _w(form, "grund")), "")
        if art == "automatisch":
            return (ziel, pr.automatisch_zuruecksetzen(tid, wer), "")
        if art == "quittieren":
            return (ziel, pr.konflikt_quittieren(tid, wer, _w(form, "bemerkung")), "")
        if art == "produktart":
            return ("/admin/produktion/uebernahme", pr.posten_art_setzen(int(_w(form, "posten_id") or 0), _w(form, "art"), wer), "")
        if art in ("manuell_anlegen", "manuell_aendern"):
            args = (_w(form, "art"), _w(form, "datum"), _w(form, "kunde"), _w(form, "was"), _w(form, "notiz"), _w(form, "standort"))
            if art == "manuell_anlegen":
                neu_id = pr.manuell_anlegen(*args, wer)
                H["sich"].protokollieren(wer, "Produktion", "Manuelle Aufgabe", f"Aufgabe {neu_id} angelegt", unternehmen_id=uid, quelle="AP08")
                return (f"/admin/produktion/aufgabe?id={neu_id}", "Aufgabe angelegt.", "")
            return (ziel, pr.manuell_aendern(tid, *args, wer), "")
        if art in ("alt_uebernehmen", "alt_alle"):
            ids = [_w(form, "alt_id")] if art == "alt_uebernehmen" else [x["alt_id"] for x in pr.alt_liste() if not x["aufgabe_id"]]
            neu, schon = pr.alt_uebernehmen([i for i in ids if i], wer)
            H["sich"].protokollieren(wer, "Produktion", "Übernahme alter Plan", f"{neu} übernommen, {schon} schon vorhanden", unternehmen_id=uid, quelle="AP08")
            return ("/admin/produktion/uebernahme#alt", f"{neu} Einträge aus dem alten Plan übernommen" + (f", {schon} waren schon übernommen." if schon else "."), "")
        if art == "alt_laufend":
            pr.alt_laufend_setzen(_w(form, "an") == "1")
            H["sich"].protokollieren(wer, "Produktion", "Übernahme alter Plan", "Automatik " + ("ein" if _w(form, "an") == "1" else "aus"), unternehmen_id=uid, quelle="AP08")
            return ("/admin/produktion/uebernahme#alt", "Gespeichert.", "")
        if art == "rueckgabe":
            m = pr.rueckgabe_erfassen(_w(form, "bestellnummer"), _w(form, "geraet"), _w(form, "soll"), wer, notiz=_w(form, "notiz"))
            H["sich"].protokollieren(wer, "Produktion", "Rückgabe", f"{_w(form, 'bestellnummer')} {_w(form, 'geraet')}", unternehmen_id=uid, quelle="AP08")
            return ("/admin/produktion/rueckgaben", m, "")
        if art == "rueckgabe_zurueck":
            m = pr.rueckgabe_zuruecknehmen(_w(form, "bestellnummer"), _w(form, "geraet"), wer)
            H["sich"].protokollieren(wer, "Produktion", "Rückgabe zurückgenommen", f"{_w(form, 'bestellnummer')} {_w(form, 'geraet')}", unternehmen_id=uid, quelle="AP08")
            return ("/admin/produktion/rueckgaben", m, "")
        if art in ("uebernehmen", "uebernehmen_alle"):
            if art == "uebernehmen_alle":
                ids = [e["id"] for e in pr.uebernahme_vorschau()["auftraege"] if e["aufgaben"]]
            else:
                ids = [int(x) for x in _liste(form, "auftrag") if x.isdigit()]
            if not ids:
                return ("/admin/produktion/uebernahme", "", "Bitte mindestens einen Auftrag auswählen.")
            n = pr.uebernehmen(ids, wer)
            H["sich"].protokollieren(wer, "Produktion", "Übernahme", f"{len(ids)} Aufträge, {n} Aufgaben", unternehmen_id=uid, quelle="AP08")
            return ("/admin/produktion", f"{n} Produktionsaufgaben aus {len(ids)} vorhandenen Aufträgen angelegt.", "")
        if art == "fehler_wiederholen":
            import auftraege as au
            ok, fehl = au.aktualisierung_verarbeiten(alle=True)
            return ("/admin/produktion?fehler=1", f"{ok} Aktualisierung(en) erfolgreich, {fehl} weiter fehlerhaft.", "")
        if art in ("regeln_speichern", "ausnahme_neu", "ausnahme_loeschen"):
            return _regel_aktion(art, form, wer, uid)
    except pr.Fehler as f:
        if art in ("manuell_anlegen",):
            return ("/admin/produktion/neu", "", str(f))
        if art in ("alt_uebernehmen", "alt_alle", "alt_laufend"):
            return ("/admin/produktion/uebernahme#alt", "", str(f))
        if art in ("rueckgabe", "rueckgabe_zurueck"):
            return ("/admin/produktion/rueckgaben", "", str(f))
        return (ziel if art not in ("regeln_speichern", "produktart", "uebernehmen", "ausnahme_neu", "ausnahme_loeschen") else "/admin/produktion/regeln", "", str(f))
    except op.Fehler as f:
        return ("/admin/produktion/regeln", "", str(f))
    except ValueError:
        return (ziel, "", "Ungültige Eingabe.")
    return ("/admin/produktion", "", "Unbekannte Aktion.")


def _naechste_feiertage(anzahl=4):
    heute = op.jetzt().date()
    alle = sorted({**term.feiertage(heute.year), **term.feiertage(heute.year + 1)}.items())
    return ", ".join([f"{t:%d.%m.%Y} {n}" for t, n in alle if t >= heute][:anzahl]) + "."


def _regel_aktion(art, form, wer, uid):
    con = dbk.verbinden(pr.DB_PFAD)
    try:
        if art == "regeln_speichern":
            tage, vl = _regeln_aus(form)
            op.einstellung_setzen(con, uid, "produktionstage", ",".join(str(t) for t in tage))
            for a, v in vl.items():
                op.einstellung_setzen(con, uid, "vorlauf_" + a, str(v))
            H["sich"].protokollieren(wer, "Produktion", "Regeln", f"Produktionstage {tage}, Vorlauf {vl}", unternehmen_id=uid, quelle="AP08")
            n = pr.regeln_anwenden(wer) if _w(form, "anpassen") else 0
            return ("/admin/produktion/regeln", "Regeln gespeichert." + (f" {n} Aufträge werden angepasst." if n else " Bestehende Aufgaben blieben unverändert."), "")
        if art == "ausnahme_neu":
            op.ausnahme_setzen(con, uid, _w(form, "datum"), _w(form, "typ"), _w(form, "art"), _w(form, "grund"))
            H["sich"].protokollieren(wer, "Produktion", "Regeln", f"Ausnahme {_w(form, 'datum')} {_w(form, 'typ')}", unternehmen_id=uid, quelle="AP08")
            n = pr.regeln_anwenden(wer)
            return ("/admin/produktion/regeln", f"Eingetragen. {n} offene Aufträge werden geprüft.", "")
        op.ausnahme_loeschen(con, uid, int(_w(form, "ausnahme_id") or 0))
        n = pr.regeln_anwenden(wer)
        return ("/admin/produktion/regeln", f"Entfernt. {n} offene Aufträge werden geprüft.", "")
    finally:
        con.close()


# ================================================================== Dashboard

def karte_dashboard(h):
    if not h.darf(RECHT):
        return ""
    k = pr.kennzahlen()
    zeilen = [("Produktion heute", k["heute"], "/admin/produktion?zeitraum=heute&typ=herstellung"), ("Offene Produktionsaufgaben", k["offen"], "/admin/produktion?ansicht=liste"),
              ("Überfällige Aufgaben", k["ueberfaellig"], "/admin/produktion?status=ueberfaellig"), ("Dekorationen heute", k["dekoration_heute"], "/admin/produktion?zeitraum=heute&typ=dekoration"),
              ("Kundenabholungen heute", k["abholungen_heute"], "/admin/kalender?ansicht=tag&typ=abholung"), ("Mietgeräterückgaben heute", k["rueckgaben_heute"], "/admin/kalender?ansicht=tag&typ=rueckgabe"),
              ("Konflikte durch geänderte Aufträge", k["konflikte"], "/admin/produktion?status=konflikt"), ("Fehlgeschlagene Aktualisierungen", k["fehler"], "/admin/produktion?fehler=1")]
    li = "".join(f'<li><a href="{z}"><b class="{"pr-rotzahl" if n and t in ("Überfällige Aufgaben", "Konflikte durch geänderte Aufträge", "Fehlgeschlagene Aktualisierungen") else ""}">{n}</b> {esc(t)}</a></li>' for t, n, z in zeilen)
    return ('<section class="vw-karte"><h3>Produktion</h3><ul class="pr-karte">' + li + '</ul><a class="button primary" href="/admin/produktion">Produktion</a> <a class="button" href="/admin/kalender">Kalender</a></section>')


# ================================================================== Standort

def _pin_formular(t, rueck):
    return (f'<form method="post" action="/standort/produktion/aktion" class="pr-pin"><input type="hidden" name="id" value="{t["id"]}">{rueck}'
            '<label>Persönliche PIN<input class="pin-eingabe" name="pin" type="password" inputmode="numeric" autocomplete="off" required></label>'
            '<button class="button primary" name="status" value="fertig">Fertig</button> <button class="button" name="status" value="in_arbeit">In Bearbeitung</button></form>')


def _standort_angaben(t):
    """Alles zum Herstellen, ohne Kontaktdaten und Preise."""
    d = t["details"]
    if t["manuell"]:
        text = f'<p>{_zusammenfassung(d)}</p><p class="vw-klein">{"Aus dem alten Plan" if d.get("quelle") == "alt" else "Manuell angelegt"}</p>'
    else:
        text = (f'<p>{_zusammenfassung(d)}</p><p class="vw-klein">Auftrag {esc(d.get("bestellnummer"))} · Abholung {esc(_kurz(d.get("abholdatum")))} {esc(d.get("abholzeit"))}'
                f'{" · Rückgabe " + esc(d["rueckgabe"]) if d.get("rueckgabe") else ""}</p>')
    return (text + (f'<p>Wunsch: {esc(d["sonderwunsch"])}</p>' if d.get("sonderwunsch") else "") + (f'<p>Notiz: {esc(d["auftragsnotiz"])}</p>' if d.get("auftragsnotiz") else "")
            + (f'<p class="pr-warn">Achtung: {esc(t["konflikt"])}</p>' if t["konflikt"] else ""))


def _karte_standort(t, mo, heute, offen):
    kopf = _karte_kopf(t, False, heute)
    if t["status"] == "fertig":
        inhalt = _standort_angaben(t) + (f'<p>Fertig gemeldet von {esc(t["erledigt_von"])}.</p>' if t["erledigt_von"] else "")
    else:
        inhalt = _standort_angaben(t) + _pin_formular(t, f'<input type="hidden" name="woche" value="{mo.isoformat()}">')
    return (f'<details class="pw-karte{" pw-fertig" if t["status"] == "fertig" else ""}{" pw-spaet" if t["ueberfaellig"] else ""}" id="aufgabe-{t["id"]}"{" open" if str(t["id"]) == offen else ""}>'
            f'<summary class="pw-text">{kopf}</summary><div class="pw-inhalt">{inhalt}</div></details>')


def _standort_liste(standort, zr):
    """Offene Aufgaben als einfache Liste (alle, auch weiter in der Zukunft)."""
    karten = ""
    for t in pr.aufgaben({"zeitraum": "" if zr == "alle" else zr, "mit_ueberfaelligen": True, "status": "aktiv"}, standort):
        titel = esc(t["art_name"]) if t["manuell"] else f'{esc(t["typ_name"])} {esc(t["art_name"])}'
        karten += (f'<article class="pr-aufgabe{" pr-ueberfaellig" if t["ueberfaellig"] else ""}"><h3>{titel} <span class="vw-klein">fällig {esc(_kurz(t["faellig"]))}</span></h3>'
                   f'{_standort_angaben(t)}<p>{_status_marke(t)} {_hinweise(t)}</p>' + _pin_formular(t, f'<input type="hidden" name="zeitraum" value="{esc(zr)}">') + "</article>")
    return '<p class="pw-zurueck"><a href="/standort/produktion">‹ Zum Wochenplan</a></p>' + (karten or '<p class="muted">Keine offenen Produktionsaufgaben.</p>')


def standort_seite(standort, query):
    """Wochenplan des angemeldeten Standorts; Aufgabe antippen, dann mit PIN fertig melden. ``standort`` = (id, name). Keine Kontaktdaten, keine Preise."""
    zr = _p(query, "zeitraum")
    if zr in ("heute", "morgen", "woche", "alle"):
        karten, wahl = _standort_liste(standort, zr), ""
    else:
        zr, mo, offen = "", _woche_von(query), _p(query, "offen")
        wahl = _wochenwahl(mo, "/standort/produktion")
        karten = (_wochenplan(mo, lambda t: _karte_standort(t, mo, pr.heute(), offen), standort)
                  + '<p class="pw-mehr"><a class="button" href="/standort/produktion?zeitraum=alle">Alle offenen Aufgaben</a></p>')
    msg = f'<p class="success">{esc(_p(query, "msg"))}</p>' if _p(query, "msg") else ""
    err = f'<p class="error">{esc(_p(query, "error"))}</p>' if _p(query, "error") else ""
    heute = pr.heute()
    rueck = ""
    for e in pr.ereignisse(heute - timedelta(days=14), heute + timedelta(days=7), {"typ": "rueckgabe"}, standort):
        if e["status"] == "zurueck":
            rueck += f'<article class="pr-aufgabe"><h3>{esc(e["titel"])} <span class="vw-klein">{esc(_kurz(e["datum"]))}</span></h3><p>{esc(e["untertitel"])}</p><p><b>Zurückgegeben</b></p></article>'
        else:
            rueck += (f'<article class="pr-aufgabe{" pr-ueberfaellig" if e.get("ueberfaellig") else ""}"><h3>{esc(e["titel"])} <span class="vw-klein">fällig {esc(_kurz(e["datum"]))} {esc(e["zeit"])}</span></h3><p>{esc(e["untertitel"])}</p>'
                      f'<form method="post" action="/standort/produktion/aktion" class="pr-pin"><input type="hidden" name="aktion" value="rueckgabe"><input type="hidden" name="bestellnummer" value="{esc(e["bestellnummer"])}">'
                      f'<input type="hidden" name="geraet" value="{esc(e["geraet"])}"><input type="hidden" name="soll" value="{esc(e["soll"])}"><input type="hidden" name="zeitraum" value="{esc(zr)}">'
                      '<label>Persönliche PIN<input class="pin-eingabe" name="pin" type="password" inputmode="numeric" autocomplete="off" required></label>'
                      '<button class="button primary">Gerät ist zurück</button></form></article>')
    return (f'<section class="box"><h2>Produktion – {esc(standort[1])}</h2>{wahl}{msg}{err}'
            + karten + ('<h3>Mietgeräte-Rückgaben</h3>' + rueck if rueck else '') + '</section>')


def standort_aktion(standort, form):
    """-> (Ziel, Meldung, Fehler)"""
    woche, zr = term.als_tag(_w(form, "woche")), _w(form, "zeitraum")
    ziel = "/standort/produktion" + (f"?zeitraum={zr}" if zr in ("heute", "morgen", "woche", "alle") else f"?tag={woche.isoformat()}" if woche else "")
    try:
        if _w(form, "aktion") == "rueckgabe":
            return ziel, pr.rueckgabe_erfassen(_w(form, "bestellnummer"), _w(form, "geraet"), _w(form, "soll"), "", pin=_w(form, "pin"), standort=standort), ""
        tid = int(_w(form, "id") or 0)
        m = pr.status_setzen(tid, _w(form, "status"), "", pin=_w(form, "pin"), standort=standort)
        return ziel + (f"#aufgabe-{tid}" if woche else ""), m, ""
    except pr.Fehler as f:
        return ziel + (f"&offen={tid}" if woche and _w(form, "aktion") != "rueckgabe" else ""), "", str(f)
    except ValueError:
        return ziel, "", "Ungültige Eingabe."


SEITEN = {"/admin/produktion": seite_uebersicht, "/admin/produktion/mehr": seite_mehr, "/admin/produktion/aufgabe": seite_aufgabe, "/admin/produktion/neu": seite_neu, "/admin/produktion/auftrag": seite_auftrag,
          "/admin/produktion/rueckgaben": seite_rueckgaben, "/admin/produktion/regeln": seite_regeln,
          "/admin/produktion/uebernahme": seite_uebernahme, "/admin/kalender": seite_kalender}
TITEL = {"/admin/produktion": "Produktion", "/admin/produktion/mehr": "Mehr zur Produktion", "/admin/produktion/neu": "Manuelle Aufgabe", "/admin/produktion/auftrag": "Produktionsansicht", "/admin/produktion/rueckgaben": "Rückgaben", "/admin/produktion/aufgabe": "Produktionsaufgabe", "/admin/produktion/regeln": "Regeln der Produktion",
         "/admin/produktion/uebernahme": "Übernahme", "/admin/kalender": "Kalender"}
