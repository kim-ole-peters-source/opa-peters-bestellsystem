#!/usr/bin/env python3
"""Verwaltungsseiten zu ``shopregeln``: Tagesmengen und Bestellschluss, Mengenrabatte je Gruppe, Verkaufsaktionen, Abgleich mit WordPress.

Teil des Bereichs „Onlineshop“ (Recht ``sortiment.verwalten``, geprüft in ``verwaltung_onlineshop.aktion`` und in jeder Seite)."""

import json
from datetime import timedelta

import erinnerungen as eri
import onlineshop as op
import shopregeln as sr
import termine as term
import sammelbearbeitung as sb

H = {}
_kopf = _meldungen = _p = _skript = None
ART_MEHRZAHL = {term.ART_TORTE: "Eistorten", term.ART_PRALINE: "Eispralinen"}


def init(helfer, kopf, meldungen, p, skript):
    global H, _kopf, _meldungen, _p, _skript
    H, _kopf, _meldungen, _p, _skript = helfer, kopf, meldungen, p, skript


def esc(w):
    return H["esc"](w)


def _verboten(titel, reiter):
    return _kopf(titel, "", reiter) + '<div class="vw-meldung fehler">Berechtigung fehlt.</div>'


def _formular(aktion, inhalt, knopf, extra=""):
    return (f'<form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="{aktion}">{extra}{inhalt}'
            f'<button class="primary" type="submit">{esc(knopf)}</button></form>')


def _loeschknopf(aktion, nummer, frage, text="löschen"):
    return (f'<form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="{aktion}"><input type="hidden" name="nummer" value="{nummer}">'
            f'<button class="danger" type="submit" data-vw-confirm="{esc(frage)}">{esc(text)}</button></form>')


def _tabelle(kopf, zeilen, leer, attribute=()):
    """``attribute``: je Zeile das Auswahl-Attribut der Sammelbearbeitung (gleiche Reihenfolge wie ``zeilen``)."""
    return ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr>' + "".join(f"<th>{esc(k)}</th>" for k in kopf) + "</tr>"
            + ("".join(f"<tr{attribute[i] if attribute else ''}>" + "".join(f"<td>{z}</td>" for z in zeile) + "</tr>" for i, zeile in enumerate(zeilen)) or f'<tr><td colspan="{len(kopf)}">{esc(leer)}</td></tr>')
            + "</table></div>")


def datum(iso):
    """2026-12-24 -> 24.12.2026, mit Uhrzeit falls vorhanden."""
    if not iso:
        return ""
    t = iso[:10].split("-")
    return f"{t[2]}.{t[1]}.{t[0]}" + (f", {iso[11:16]} Uhr" if len(iso) > 10 else "")


def _wann(r):
    e = sr.ebene(r)
    return "Standard" if e == "standard" else datum(r["von"]) if e == "tag" else f"{datum(r['von'])} bis {datum(r['bis'])}"


# ------------------------------------------------------------ Zusätzliche Angaben am Produkt

def produktfelder_html(p):
    def boxen(feld):
        gewaehlt = json.loads(p[feld] or "[]")
        return "".join(f'<label class="vw-schalter"><input type="checkbox" name="{feld}" value="{c}"{" checked" if c in gewaehlt else ""}><span>{esc(n)}</span></label>' for c, n in sr.ALLERGENE)
    zahl = lambda w: "" if w is None else w      # noqa: E731
    stand = (f'Zuletzt bestätigt am {datum(p["allergene_geprueft"])}.' if p["allergene_geprueft"] else
             '<b>Noch nicht bestätigt.</b> Der Shop zeigt deshalb keine Angaben zu Zutaten und Allergenen, auch nicht „keine Allergene“.')
    return f"""<h3>Zutaten und Allergene</h3>
      <label>Zutaten<textarea name="zutaten" rows="3" maxlength="4000">{esc(p["zutaten"])}</textarea></label>
      <fieldset class="vw-gruppe"><legend>Enthält</legend><div class="vw-knopfreihe">{boxen("allergene")}</div></fieldset>
      <fieldset class="vw-gruppe"><legend>Kann Spuren enthalten von</legend><div class="vw-knopfreihe">{boxen("spuren")}</div></fieldset>
      <label class="vw-schalter"><input type="checkbox" name="allergene_geprueft" value="1"{" checked" if p["allergene_geprueft"] else ""}><span>Zutaten und Allergene sind vollständig und geprüft</span></label>
      <p class="vw-klein">{stand}</p>
      <h3>Größe, Bild und WordPress</h3>
      <div class="vw-raster shop-raster">
        <label>Personen von (ohne Größenauswahl)<input name="personen_von" inputmode="numeric" value="{zahl(p["personen_von"])}"></label>
        <label>Personen bis<input name="personen_bis" inputmode="numeric" value="{zahl(p["personen_bis"])}"></label>
        <label>Einzelstücke je Einheit (Box mit 24 = 24)<input name="stueck" inputmode="numeric" value="{p["stueck"]}"></label>
        <label>Bildbeschreibung (für Vorlesehilfen)<input name="bild_alt" maxlength="200" value="{esc(p["bild_alt"])}"></label>
        <label>Produktnummer in WordPress<input name="wp_id" inputmode="numeric" value="{zahl(p["wp_id"])}"></label>
        <label class="vw-schalter"><input type="checkbox" name="wp_abgleich" value="1"{" checked" if p["wp_abgleich"] else ""}><span>Änderungen an WordPress weitergeben</span></label>
      </div>"""


# ------------------------------------------------------------ Mengen & Bestellschluss

def _wahl(produkte):
    """Auswahl „Gruppe oder Produkt“ in einem Feld: g:torte oder p:12."""
    return "".join(f'<optgroup label="{ART_MEHRZAHL[a]}"><option value="g:{a}">Alle {ART_MEHRZAHL[a]} zusammen</option>'
                   + "".join(f'<option value="p:{p["id"]}">{esc(p["name"])}</option>' for p in produkte if p["art"] == a) + "</optgroup>" for a in sr.ARTEN)


def seite_mengen(h, query):
    if not h.darf("sortiment.verwalten"):
        return _verboten("Mengen & Bestellschluss", "mengen")
    con = H["db"]()
    try:
        uid = H["unternehmen"]()
        cfg = op.einstellungen(con, uid)
        produkte = [p for p in op.produkte_liste(con, uid) if p["art"] in sr.ARTEN]
        regeln = sr.regeln_laden(con, uid)
        rabatte = [r for r in op.rabatte_laden(con, uid) if r["zaehlweise"] == "gruppe"]
    finally:
        con.close()
    namen = {p["id"]: p["name"] for p in produkte}
    fuer = lambda r: esc(namen.get(r["produkt_id"], "entferntes Produkt")) if r["produkt_id"] else f"Alle {ART_MEHRZAHL[r['art']]} zusammen"      # noqa: E731
    rang = {"standard": 0, "zeitraum": 1, "tag": 2}
    geordnet = sorted(regeln, key=lambda r: (r["art"], r["produkt_id"] or 0, rang[sr.ebene(r)], r["von"]))

    def schlusstext(r):
        teile = []
        if r["vorlauf_tage"] is not None:
            teile.append(f"{r['vorlauf_tage']} Tag{'' if r['vorlauf_tage'] == 1 else 'e'} vorher")
        if r["uhrzeit"] is not None:
            teile.append(f"bis {r['uhrzeit']} Uhr" if r["uhrzeit"] else "ohne Uhrzeit")
        return esc(", ".join(teile))
    loesch = lambda r: _loeschknopf("tagesregel_loeschen", r["id"], "Diese Regel löschen? Bestehende Bestellungen bleiben unverändert.")      # noqa: E731
    mengen = [[fuer(r), _wann(r), "unbegrenzt" if r["menge"] is None else f"{r['menge']} Stück", esc(r["grund"]), loesch(r)] for r in geordnet if r["typ"] == "menge"]
    schluesse = [[fuer(r), _wann(r), schlusstext(r), esc(r["grund"]), loesch(r)] for r in geordnet if r["typ"] == "schluss"]
    wahl = _wahl(produkte)
    zeitraum = ('<label>Abholtag oder Beginn (leer = Standard)<input type="date" name="von"></label><label>Ende (leer = nur dieser Tag)<input type="date" name="bis"></label>'
                '<label>Grund (nur intern)<input name="grund" maxlength="120" placeholder="zum Beispiel Weihnachten"></label>')
    vorlauf = op.vorlauf_je_art(cfg)
    rabattzeilen = [[f"Alle {ART_MEHRZAHL[r['produktart']]}" if not sr._jsonliste(r["produkte"]) else esc(", ".join(namen.get(i, "entferntes Produkt") for i in sr._jsonliste(r["produkte"]))),
                     f"ab {r['ab_menge']} {'Einzelstück' if r['einheit'] == 'stueck' else 'Artikel'}{'en' if r['einheit'] == 'stueck' and r['ab_menge'] > 1 else ''}",
                     f"{r['prozent']:g} %".replace(".", ","), esc(" ".join(x for x in (("ab " + datum(r["von"])) if r["von"] else "", ("bis " + datum(r["bis"])) if r["bis"] else "") if x) or "unbegrenzt"),
                     esc(r["bezeichnung"] or "–"), _loeschknopf("rabattgruppe_loeschen", r["id"], "Diese Rabattstufe löschen?")] for r in rabatte]
    produktboxen = "".join(f'<label class="vw-schalter"><input type="checkbox" name="produkte" value="{p["id"]}"><span>{esc(p["name"])}</span></label>' for p in produkte)
    return (_meldungen(query) + _kopf("Mengen & Bestellschluss", "Für Onlinebestellungen von Eistorten und Eispralinen. Vitrinen und Eistonnen behalten ihre eigenen Regeln.", "mengen")
            + "<h3>Tagesmengen</h3><p>Die Grenze eines Produkts und die Grenze der ganzen Gruppe gelten gleichzeitig. Es zählen nur Onlinebestellungen; Bestellungen am Telefon oder im Laden "
              "verbrauchen nichts. Pralinen zählen einzeln, eine 24er-Box also als 24. Ein einzelner Tag geht vor einem Zeitraum, ein Zeitraum vor dem Standard. Ohne Eintrag ist die Menge unbegrenzt. „Unbegrenzt“ bei einem Produkt hebt die Grenze der Gruppe nicht auf.</p>"
            + _tabelle(["Gilt für", "Abholtag", "Höchstens", "Grund", ""], mengen, "Keine Tagesmengen: Es gibt online keine Grenze.", [sb.zeile("shop_tagesregeln", r["id"]) for r in geordnet if r["typ"] == "menge"])
            + _formular("tagesmenge_neu", f'<div class="vw-raster shop-raster"><label>Gilt für<select name="fuer">{wahl}</select></label><label>Höchstens je Tag (Stück)<input name="menge" inputmode="numeric"></label>'
                        f'<label class="vw-schalter"><input type="checkbox" name="unbegrenzt" value="1"><span>unbegrenzt</span></label>{zeitraum}</div>', "Tagesmenge speichern")
            + f"<h3>Bestellschluss</h3><p>Ohne Eintrag gilt nur der Vorlauf: Eistorten {vorlauf['torte']} Tage, Eispralinen {vorlauf['praline']} Tage "
              '(<a href="/admin/produktion/regeln">Produktion › Regeln</a>), am Produkt abweichend möglich. Mit einer Uhrzeit endet die Annahme am letzten möglichen Bestelltag zu dieser Zeit. '
              "Beispiel: 2 Tage Vorlauf und 12:00 Uhr bedeutet, eine Abholung am Sonntag kann bis Freitag vor 12:00 Uhr bestellt werden. Ohne Uhrzeit oder mit 0 Uhr zählt der letzte Bestelltag bis Mitternacht. Eine Regel am Produkt geht vor einer Regel der Gruppe.</p>"
            + _tabelle(["Gilt für", "Abholtag", "Bestellschluss", "Grund", ""], schluesse, "Kein Bestellschluss mit Uhrzeit eingetragen.", [sb.zeile("shop_tagesregeln", r["id"]) for r in geordnet if r["typ"] == "schluss"])
            + _formular("schluss_neu", f'<div class="vw-raster shop-raster"><label>Gilt für<select name="fuer">{wahl}</select></label><label>Uhrzeit<input type="time" name="uhrzeit"></label>'
                        '<label class="vw-schalter"><input type="checkbox" name="ohne_uhrzeit" value="1"><span>ausdrücklich ohne Uhrzeit</span></label>'
                        f'<label>Vorlauf in Tagen (nur für Tag oder Zeitraum)<input name="vorlauf_tage" inputmode="numeric"></label>{zeitraum}</div>', "Bestellschluss speichern")
            + "<h3>Mengenrabatte über alle Sorten</h3><p>Alle Sorten und Größen einer Gruppe zählen zusammen. Es gilt nur die höchste erreichte Stufe; Rabatte werden nie addiert.</p>"
            + _tabelle(["Gilt für", "Menge", "Rabatt", "Zeitraum", "Bezeichnung", ""], rabattzeilen, "Noch keine Rabattstufe.", [sb.zeile("shop_rabattstufen", r["id"]) for r in rabatte])
            + _formular("rabattgruppe_neu", '<div class="vw-raster shop-raster"><label>Gruppe<select name="produktart">' + "".join(f'<option value="{a}">{n}</option>' for a, n in ART_MEHRZAHL.items())
                        + '</select></label><label>ab Menge<input name="ab_menge" inputmode="numeric" required></label><label>Gezählt werden<select name="einheit"><option value="stueck">Einzelstücke (Boxinhalt)</option>'
                        '<option value="menge">Artikel im Warenkorb</option></select></label><label>Rabatt in Prozent<input name="prozent" inputmode="decimal" required></label>'
                        '<label>gültig ab<input type="date" name="von"></label><label>gültig bis<input type="date" name="bis"></label><label>Bezeichnung für Kundschaft<input name="bezeichnung" maxlength="80" placeholder="Mengenrabatt"></label></div>'
                        f'<details><summary>Nur für einzelne Produkte dieser Gruppe</summary><div class="vw-knopfreihe">{produktboxen}</div></details>', "Rabattstufe speichern")
            + sb.leiste(h, "shop_tagesregeln") + sb.leiste(h, "shop_rabattstufen") + _skript())


# ------------------------------------------------------------ Verkaufsaktionen

FARBE = {"entwurf": "grau", "geplant": "gelb", "aktiv": "gruen", "abgelaufen": "grau", "beendet": "grau"}
PLAETZE = (("kategorie", "Kategorie im Shop"), ("start", "Banner auf der Startseite"), ("seite", "eigene Aktionsseite"))


def seite_aktionen(h, query):
    if not h.darf("sortiment.verwalten"):
        return _verboten("Aktionen", "aktionen")
    con = H["db"]()
    try:
        liste = sr.aktionen_liste(con, H["unternehmen"]())
    finally:
        con.close()
    zeit = op.jetzt()
    zeilen = []
    for a in liste:
        stand = sr.aktion_stand(a, zeit)
        zeilen.append([f'<a href="/admin/shop/verkaufsaktion?id={a["id"]}"><b>{esc(a["name"])}</b></a>', f'<span class="vw-marke {FARBE[stand]}">{sr.AKTION_TEXTE[stand]}</span>',
                       esc(f"{datum(a['von'])} bis {datum(a['bis'])}" if a["von"] and a["bis"] else "noch offen"), str(len(a["produkte"])),
                       esc(", ".join(n for k, n in PLAETZE if a["platz_" + k]) or "–")])
    return (_meldungen(query) + _kopf("Aktionen", "Zeitlich begrenzte Angebote mit vorhandenen Produkten. Beginn und Ende laufen von selbst.", "aktionen",
                                      '<a class="button primary" href="/admin/shop/verkaufsaktion">Neue Aktion</a>')
            + _tabelle(["Aktion", "Stand", "Zeitraum", "Produkte", "Erscheint als"], zeilen, "Noch keine Aktion.", [sb.zeile("shop_aktionen", a["id"]) for a in liste]) + sb.leiste(h, "shop_aktionen")
            + '<p class="vw-klein">Eine Aktion ändert keine Preise und gibt nichts frei, was sonst nicht bestellbar ist: Saison, Vorlauf, Sperrtage und Tagesmengen gelten weiter.</p>' + _skript())


def seite_verkaufsaktion(h, query):
    if not h.darf("sortiment.verwalten"):
        return _verboten("Aktion", "aktionen")
    nummer = _p(query, "id")
    con = H["db"]()
    try:
        uid = H["unternehmen"]()
        a = sr.aktion_laden(con, uid, int(nummer)) if nummer.isdigit() else None
        produkte = [p for p in op.produkte_liste(con, uid) if p["art"] in sr.ARTEN]
        rabatte = [r for r in op.rabatte_laden(con, uid) if r["zaehlweise"] == "gruppe"]
    finally:
        con.close()
    if nummer and not a:
        return _kopf("Aktion", "", "aktionen") + '<div class="vw-meldung fehler">Diese Aktion gibt es nicht.</div>'
    neu = a is None
    a = a or {"id": "", "slug": "", "name": "", "beschreibung": "", "bild_url": "", "bild_alt": "", "status": "entwurf", "von": "", "bis": "", "abhol_von": "", "abhol_bis": "",
              "vorlauf_tage": None, "uhrzeit": "", "platz_kategorie": 0, "platz_start": 0, "platz_seite": 0, "produkte": [], "rabatte": []}
    zeit = op.jetzt()
    stand = sr.aktion_stand(a, zeit)
    haken = lambda name, wert, text, an: f'<label class="vw-schalter"><input type="checkbox" name="{name}" value="{wert}"{" checked" if an else ""}><span>{text}</span></label>'      # noqa: E731
    pboxen = "".join(haken("produkte", p["id"], esc(p["name"]) + ("" if op.ist_sichtbar(p, zeit.date()) else ' <span class="vw-marke gelb">derzeit nicht im Angebot</span>'), p["id"] in a["produkte"]) for p in produkte)
    rboxen = "".join(haken("rabatte", r["id"], esc(f"{ART_MEHRZAHL[r['produktart']]}: ab {r['ab_menge']} {r['prozent']:g} %".replace(".", ",")), r["id"] in a["rabatte"]) for r in rabatte)
    knoepfe = ""
    if not neu:
        def knopf(status, text, klasse="primary", frage=""):
            return (f'<form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="verkaufsaktion_status"><input type="hidden" name="nummer" value="{a["id"]}">'
                    f'<input type="hidden" name="status" value="{status}"><button class="{klasse}" type="submit"{f" data-vw-confirm={chr(34)}{esc(frage)}{chr(34)}" if frage else ""}>{text}</button></form>')
        knoepfe = f'<p>Stand: <span class="vw-marke {FARBE[stand]}">{sr.AKTION_TEXTE[stand]}</span></p><div class="vw-knopfreihe">'
        if a["status"] == "freigegeben":
            knoepfe += knopf("entwurf", "Zurück zum Entwurf", "") + knopf("beendet", "Jetzt beenden", "danger", "Diese Aktion sofort beenden?")
        else:
            knoepfe += knopf("freigegeben", "Freigeben")
        knoepfe += "</div>"
    ausgewaehlt = [p for p in produkte if p["id"] in a["produkte"]]
    vorschau = "" if neu else (
        f'<h3>Vorschau</h3><section class="vw-schaetzung">{f"<img src={chr(34)}{esc(a["bild_url"])}{chr(34)} alt={chr(34)}{esc(a["bild_alt"])}{chr(34)} style={chr(34)}max-width:320px;height:auto;display:block{chr(34)}>" if a["bild_url"] else ""}'
        f'<h4>{esc(a["name"])}</h4><p>{esc(a["beschreibung"])}</p><ul>' + "".join(f'<li>{esc(p["name"])}, ab {op.euro(p["preis_cent"])}{"" if op.ist_sichtbar(p, zeit.date()) else " (derzeit nicht im Angebot, wird ausgeblendet)"}</li>' for p in ausgewaehlt)
        + "</ul></section>")
    inhalt = f"""<div class="vw-raster shop-raster"><label>Name<input name="name" required maxlength="120" value="{esc(a["name"])}"></label>
        <label>Beginn<input type="datetime-local" name="von" value="{esc(a["von"])}"></label><label>Ende<input type="datetime-local" name="bis" value="{esc(a["bis"])}"></label></div>
      <label>Text<textarea name="beschreibung" rows="3" maxlength="2000">{esc(a["beschreibung"])}</textarea></label>
      <div class="vw-raster shop-raster"><label>Bildadresse aus der Mediathek<input name="bild_url" maxlength="300" value="{esc(a["bild_url"])}" placeholder="https://www.opapeters.de/wp-content/uploads/…"></label>
        <label>Bildbeschreibung (für Vorlesehilfen)<input name="bild_alt" maxlength="200" value="{esc(a["bild_alt"])}"></label></div>
      <fieldset class="vw-gruppe"><legend>Erscheint als</legend><div class="vw-knopfreihe">{"".join(haken("platz_" + k, "1", n, a["platz_" + k]) for k, n in PLAETZE)}</div></fieldset>
      <fieldset class="vw-gruppe"><legend>Produkte</legend><div class="vw-knopfreihe">{pboxen or "Es gibt noch keine Eistorten oder Eispralinen."}</div></fieldset>
      {f'<fieldset class="vw-gruppe"><legend>Mengenrabatte, auf die der Aktionstext hinweist</legend><div class="vw-knopfreihe">{rboxen}</div></fieldset>' if rboxen else ""}
      <details{" open" if a["abhol_von"] or a["abhol_bis"] or a["uhrzeit"] or a["vorlauf_tage"] is not None else ""}><summary>Strengere Termine nur für diese Aktion</summary><div class="vw-raster shop-raster">
        <label>Abholung frühestens<input type="date" name="abhol_von" value="{esc(a["abhol_von"])}"></label><label>Abholung spätestens<input type="date" name="abhol_bis" value="{esc(a["abhol_bis"])}"></label>
        <label>Vorlauf in Tagen<input name="vorlauf_tage" inputmode="numeric" value="{"" if a["vorlauf_tage"] is None else a["vorlauf_tage"]}"></label><label>Bestellschluss Uhrzeit<input type="time" name="uhrzeit" value="{esc(a["uhrzeit"])}"></label></div>
        <p class="vw-klein">Die normalen Regeln gelten immer zusätzlich.</p></details>"""
    return (_meldungen(query) + _kopf("Neue Aktion" if neu else "Aktion bearbeiten", "" if neu else f"Adresse der Aktionsseite: …/aktion/{esc(a['slug'])}/", "aktionen") + knoepfe
            + _formular("verkaufsaktion_speichern", inhalt, "Als Entwurf speichern" if a["status"] != "freigegeben" else "Speichern (bleibt freigegeben)", f'<input type="hidden" name="nummer" value="{a["id"]}">')
            + vorschau + _skript())


# ------------------------------------------------------------ Abgleich mit WordPress

LAGE = {
    "nie": ("gelb", "Die Webseite hat sich noch nie gemeldet. Das Gegenstück in WordPress ist noch nicht eingerichtet."),
    "alt": ("rot", "Die Webseite hat sich seit mehr als zwei Stunden nicht gemeldet. Dort gilt der zuletzt übernommene Stand weiter."),
    "fehler": ("rot", "Die Webseite konnte nicht alles übernehmen. Sie versucht es weiter."),
    "ausstehend": ("gelb", "Die Webseite hat die neuesten Änderungen noch nicht übernommen."),
    "aktuell": ("gruen", "Die Webseite ist auf dem neuesten Stand."),
}


def seite_abgleich(h, query):
    if not h.darf("sortiment.verwalten"):
        return _verboten("WordPress-Abgleich", "abgleich")
    con = H["db"]()
    try:
        uid = H["unternehmen"]()
        s = sr.abgleich_stand(con, uid)
        katalog = sr.wp_katalog(con, uid)
        produkte = {p["wp_id"]: p for p in op.produkte_liste(con, uid) if p["wp_id"]}
    finally:
        con.close()
    farbe, text = LAGE[s["lage"]]
    namen = {p["wp_id"]: p["name"] for p in katalog}
    fehler = "".join(f"<li>{esc(namen.get(f['wp_id'], 'Allgemein') if f['wp_id'] else 'Allgemein')}: {esc(f['text'])}</li>" for f in s["fehler"])
    zeilen = []
    for w in katalog:
        p = produkte.get(w["wp_id"])
        if p:
            unt = sr.unterschiede(p, w)
            stand = "<div>" + ("<br>".join(f"{esc(f)}: hier <b>{esc(hier)}</b>, Webseite {esc(dort)}" for f, hier, dort in unt) or "gleich") + "</div>"
            zeilen.append([esc(w["name"]), f'<a href="/admin/shop/produkt?id={p["id"]}">{esc(p["name"])}</a>', stand,
                           '<span class="vw-marke gruen">wird weitergegeben</span>' if p["wp_abgleich"] else '<span class="vw-marke grau">nur Vergleich</span>'])
        else:
            raten = term.ART_PRALINE if any("praline" in (k or "").lower() for k in w["kategorien"] + [w["name"]]) else term.ART_TORTE
            zeilen.append([esc(w["name"]), '<span class="vw-marke gelb">nicht verknüpft</span>', f'{len(w["varianten"])} Größen' if w["varianten"] else op.euro(w["preis_cent"] or 0),
                           '<form method="post" action="/admin/shop/aktion" class="vw-inline-form"><input type="hidden" name="aktion" value="wp_uebernehmen">'
                           f'<input type="hidden" name="nummer" value="{w["wp_id"]}"><select name="art" aria-label="Gruppe">'
                           + "".join(f'<option value="{a}"{" selected" if a == raten else ""}>{term.ART_NAMEN[a]}</option>' for a in sr.ARTEN) + '</select><button type="submit">Hier übernehmen</button></form>'])
    fehlend = [p for i, p in produkte.items() if katalog and i not in namen]
    return (_meldungen(query) + _kopf("WordPress-Abgleich", "Hier steht, was die Webseite aus der Zentrale übernommen hat.", "abgleich")
            + f'<div class="vw-schaetzung{" ok" if farbe == "gruen" else ""}"><span class="vw-marke {farbe}">Stand {s["revision"]} von {s["revision_hier"]}</span> {text}</div>'
            + (f'<div class="vw-meldung fehler"><b>Meldungen der Webseite</b><ul>{fehler}</ul></div>' if fehler else "")
            + "<p>" + "<br>".join(f"{name}: <b>{datum(s[feld].replace(' ', 'T')) or 'noch nie'}</b>" for name, feld in (
                ("Letzte Änderung hier", "geaendert_am"), ("Letzte Meldung der Webseite", "gemeldet_am"), ("Zuletzt übernommen", "angewendet_am"), ("Produktliste empfangen", "katalog_am"))) + "</p>"
            + "<h3>Produkte der Webseite</h3>" + _tabelle(["Auf der Webseite", "In der Zentrale", "Vergleich", ""], zeilen, "Noch keine Produktliste empfangen.")
            + (f'<div class="vw-meldung fehler">Diese Produkte sind verknüpft, fehlen aber auf der Webseite: {esc(", ".join(p["name"] for p in fehlend))}</div>' if fehlend else "")
            + '<p class="vw-klein">„Hier übernehmen“ kopiert ein Produkt einmalig in die Zentrale. Weitergegeben wird erst, wenn am Produkt „Änderungen an WordPress weitergeben“ angekreuzt ist. '
              'Die Webseite legt dabei nie neue Produkte an und löscht keine.</p>' + _skript())


# ------------------------------------------------------------ Abholerinnerung

ERINNERUNG_STAND = {"gesendet": ("gruen", "verschickt"), "fehler": ("rot", "nicht verschickt"), "laeuft": ("gelb", "unklar, wird nicht wiederholt")}


def seite_erinnerung(h, query):
    if not h.darf("sortiment.verwalten"):
        return _verboten("Abholerinnerung", "erinnerung")
    con = H["db"]()
    try:
        uid = H["unternehmen"]()
        cfg = eri.einstellungen(con, uid)
        verlauf = eri.protokoll(con, uid)
    finally:
        con.close()
    betreff, text, _ = eri.mail(cfg, *eri.BEISPIEL, op.jetzt().date() + timedelta(days=1))
    zeilen = [[esc(v["bestellnummer"] or "gelöschter Auftrag"), datum(v["abholtag"]), datum(v["zeit"].replace(" ", "T")),
               '<span class="vw-marke {}">{}</span>'.format(*ERINNERUNG_STAND[v["status"]])] for v in verlauf]
    inhalt = f"""<label class="vw-schalter"><input type="checkbox" name="an" value="1"{" checked" if cfg["an"] else ""}><span>Erinnerungen an Kundinnen und Kunden verschicken</span></label>
      <div class="vw-raster shop-raster"><label>Uhrzeit am Tag vor der Abholung<input type="time" name="uhrzeit" required min="06:00" max="20:59" value="{esc(cfg["uhrzeit"])}"></label></div>
      <label>Betreff<input name="betreff" required maxlength="{eri.BETREFF_MAX}" value="{esc(cfg["betreff"])}"></label>
      <label>Text<textarea name="text" rows="16" required maxlength="{eri.TEXT_MAX}">{esc(cfg["text"])}</textarea></label>
      <p class="vw-klein">Platzhalter: {esc(", ".join("{" + p + "}" for p in eri.PLATZHALTER))}. Abholtag und Artikel müssen im Text vorkommen.</p>"""
    return (_meldungen(query) + _kopf("Abholerinnerung", "Eine Mail am Tag vor der Abholung, nur für Bestellungen aus dem Onlineshop.", "erinnerung")
            + f'<p>Stand: <span class="vw-marke {"gruen" if cfg["an"] else "grau"}">{"eingeschaltet" if cfg["an"] else "ausgeschaltet"}</span></p>'
            + _formular("erinnerung_speichern", inhalt, "Speichern")
            + f'<h3>Vorschau mit Beispieldaten</h3><section class="vw-schaetzung"><p><b>{esc(betreff)}</b></p><p style="white-space:pre-line">{esc(text)}</p></section>'
            + '<p class="vw-klein">Je Auftrag und Abholtag geht höchstens eine Mail hinaus. Es zählt der Termin, der hier in der Zentrale steht. Stornierte und abgeholte Bestellungen, Vitrinen und '
              'Eistonnen bekommen keine. Wer erst am Vortag bestellt, auch nicht. Den Absender wählen Sie unter <a href="/admin/mailkonten">Mailkonten</a>.</p>'
            + "<h3>Zuletzt</h3>" + _tabelle(["Bestellung", "Abholtag", "Zeitpunkt", "Ergebnis"], zeilen, "Noch keine Erinnerung verschickt.") + _skript())


# ------------------------------------------------------------ Aktionen (POST)

AKTIONEN = {"tagesmenge_neu", "schluss_neu", "tagesregel_loeschen", "rabattgruppe_neu", "rabattgruppe_loeschen", "verkaufsaktion_speichern", "verkaufsaktion_status", "wp_uebernehmen", "erinnerung_speichern"}


def aktion(h, art, w, mehrfach, wer):
    """-> (Ziel, Meldung, Fehler). Wird aus ``verwaltung_onlineshop.aktion`` aufgerufen."""
    ziel = "/admin/shop/mengen" if art.startswith(("tages", "schluss", "rabatt")) else "/admin/shop/abgleich" if art == "wp_uebernehmen" else "/admin/shop/erinnerung" if art == "erinnerung_speichern" else "/admin/shop/aktionen"
    if not h.darf("sortiment.verwalten"):
        return ("/admin/shop", "", "Dafür fehlt die Berechtigung.")
    uid = H["unternehmen"]()
    nummer = int(w("nummer")) if w("nummer").isdigit() else None
    con = H["db"]()

    def notiere(gegenstand, text):
        H["sich"].protokollieren(wer, "Onlineshop", gegenstand, text, unternehmen_id=uid, quelle="Shop")
    try:
        if art in ("tagesmenge_neu", "schluss_neu"):
            typ, _, wert = w("fuer").partition(":")
            felder = {k: w(k) for k in ("menge", "unbegrenzt", "von", "bis", "grund", "vorlauf_tage", "uhrzeit", "ohne_uhrzeit")}
            felder.update({"typ": "menge" if art == "tagesmenge_neu" else "schluss", "art": wert if typ == "g" else "", "produkt_id": wert if typ == "p" else ""})
            rid = sr.regel_speichern(con, uid, felder)
            notiere(f"Tagesregel {rid}", "Tagesmenge gespeichert" if art == "tagesmenge_neu" else "Bestellschluss gespeichert")
            return (ziel, "Gespeichert.", "")
        if art == "erinnerung_speichern":
            eri.speichern(con, uid, {k: w(k) for k in ("an", "uhrzeit", "betreff", "text")}, wer)
            notiere("Abholerinnerung", "Einstellungen gespeichert, " + ("eingeschaltet" if w("an") == "1" else "ausgeschaltet"))
            return (ziel, "Gespeichert.", "")
        if art == "tagesregel_loeschen":
            sr.regel_loeschen(con, uid, nummer or 0)
            notiere(f"Tagesregel {nummer}", "Regel gelöscht")
            return (ziel, "Regel gelöscht.", "")
        if art == "rabattgruppe_neu":
            rid = sr.rabattgruppe_speichern(con, uid, {**{k: w(k) for k in ("produktart", "ab_menge", "einheit", "prozent", "von", "bis", "bezeichnung")}, "produkte": mehrfach("produkte")})
            notiere(f"Rabatt {rid}", "Rabattstufe gespeichert")
            return (ziel, "Rabattstufe gespeichert.", "")
        if art == "rabattgruppe_loeschen":
            op.rabatt_loeschen(con, uid, nummer or 0)
            notiere(f"Rabatt {nummer}", "Rabattstufe gelöscht")
            return (ziel, "Rabattstufe gelöscht.", "")
        if art == "verkaufsaktion_speichern":
            ziel = "/admin/shop/verkaufsaktion" + (f"?id={nummer}" if nummer else "")
            felder = {k: w(k) for k in ("name", "beschreibung", "bild_url", "bild_alt", "von", "bis", "abhol_von", "abhol_bis", "vorlauf_tage", "uhrzeit", "platz_kategorie", "platz_start", "platz_seite")}
            nummer = sr.aktion_speichern(con, uid, {**felder, "produkte": mehrfach("produkte"), "rabatte": mehrfach("rabatte")}, nummer)
            notiere(f"Aktion {nummer}", f"Aktion „{felder['name']}“ gespeichert")
            return (f"/admin/shop/verkaufsaktion?id={nummer}", "Gespeichert.", "")
        if art == "verkaufsaktion_status":
            ziel = f"/admin/shop/verkaufsaktion?id={nummer}"
            sr.aktion_status_setzen(con, uid, nummer or 0, w("status"))
            notiere(f"Aktion {nummer}", f"Stand: {w('status')}")
            return (ziel, {"freigegeben": "Freigegeben. Beginn und Ende laufen von selbst.", "entwurf": "Wieder ein Entwurf.", "beendet": "Aktion beendet."}[w("status")], "")
        if art == "wp_uebernehmen":
            pid = sr.aus_wordpress_anlegen(con, uid, nummer or 0, w("art"))
            notiere(f"Produkt {pid}", "Produkt aus WordPress übernommen")
            return (f"/admin/shop/produkt?id={pid}", "Übernommen. Bitte Personenzahlen, Boxinhalt und Allergene ergänzen.", "")
    except op.Fehler as f:
        return (ziel, "", str(f))
    finally:
        con.close()
    return ("/admin/shop", "", "Unbekannte Aktion.")


SEITEN = {"/admin/shop/mengen": seite_mengen, "/admin/shop/aktionen": seite_aktionen, "/admin/shop/verkaufsaktion": seite_verkaufsaktion, "/admin/shop/abgleich": seite_abgleich, "/admin/shop/erinnerung": seite_erinnerung}
TITEL = {"/admin/shop/mengen": "Mengen & Bestellschluss", "/admin/shop/aktionen": "Aktionen", "/admin/shop/verkaufsaktion": "Aktion", "/admin/shop/abgleich": "WordPress-Abgleich", "/admin/shop/erinnerung": "Abholerinnerung"}
