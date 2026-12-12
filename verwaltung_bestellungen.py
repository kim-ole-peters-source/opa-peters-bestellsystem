#!/usr/bin/env python3
"""Verwaltungsseiten aus AP05: Übersicht und Quellen, Einkaufslisten, Standortlisten, PINs.

Die Rechenlogik steht in ``bestellwesen.py``; hier stehen Seiten, PDF und Formularannahme.

Rechte (serverseitig, in app.py vor dem Aufruf geprüft und hier teils zusätzlich)
* ``bestellungen.verwalten`` – alle Seiten dieses Moduls
* ``einkaufspreise.sehen``   – Preise und Kosten. Ohne dieses Recht stehen Preise nicht
  im Text der Seite (nicht nur ausgeblendet): ``bw.einkaufslisten`` liest sie dann gar nicht erst.
* ``personal.verwalten``     – Mitarbeiter-PINs
Standortlisten enthalten nie Preise.
"""

import io
import os
import re
from datetime import datetime

import bestellwesen as bw
import stammdaten as stam
import datenbank as dbk

H = {}
MAX_POSITIONEN = 20000
GRUPPEN_PRO_SEITE = 60
LOGO_FARBEN = ["#C44D49", "#D8A69F", "#F0C072", "#AABDCE", "#5A7290"]


class Fehler(Exception):
    """Eine Anfrage kann nicht erfüllt werden. Der Text ist für Menschen gedacht."""


def init(helfer):
    H.update(helfer)


def esc(wert):
    return H["esc"](wert)


def _uid():
    return H["unternehmen"]()


def _db():
    return H["db"]()


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _tag(query, name, standard):
    wert = _p(query, name, standard)
    return wert if re.fullmatch(r"\d{4}-\d{2}-\d{2}", wert) else standard


def _kopf(titel, unter, aktiv):
    return H["admin_kopf"](titel, unter, "", reiter=H["BESTELL_REITER"], aktiv=aktiv)


def _meldungen(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _standort_namen():
    return [l["name"] for l in H["get_locations"]() if l.get("name")]


def _menge(zahl):
    return f"{int(zahl):,}".replace(",", ".")


# ----------------------------------------------------------------- Übersicht

def seite_uebersicht(h, query):
    """Alle Bestellungen eines Zeitraums, gefiltert und gruppiert, mit Teilmengen je Standort."""
    heute = bw.heute()
    von = _tag(query, "von", heute)
    bis = _tag(query, "bis", heute)
    standort = _p(query, "standort")
    kategorie = _p(query, "kategorie")
    artikel = _p(query, "artikel")
    quelle = _p(query, "quelle")
    gruppierung = _p(query, "gruppe", "artikel")
    if gruppierung not in ("artikel", "standort", "quelle", "tag"):
        gruppierung = "artikel"
    nur_offene = _p(query, "offen") == "1"
    try:
        seite = max(1, int(_p(query, "seite", "1")))
    except ValueError:
        seite = 1
    con = _db()
    try:
        zeilen = bw.positionen_laden(con, _uid(), von=von, bis=bis, standort=standort, kategorie=kategorie,
                                     artikel=artikel, quelle=quelle, nur_offene=nur_offene, limit=MAX_POSITIONEN + 1)
        quellen_im_zeitraum = [r[0] for r in con.execute(
            "SELECT DISTINCT oi.source FROM order_items oi JOIN orders o ON o.id=oi.order_id "
            "WHERE o.unternehmen_id=? AND o.tag>=? AND o.tag<=? AND oi.deleted_at IS NULL ORDER BY LOWER(oi.source)",
            (_uid(), von, bis)).fetchall()]
        auswahl = bw.quellen_auswahl(con, _uid())
    finally:
        con.close()
    zu_viel = len(zeilen) > MAX_POSITIONEN
    zeilen = zeilen[:MAX_POSITIONEN]
    optionen_quelle = "".join(
        f'<option value="{l["id"]}">{esc(l["name"])}{" (intern)" if l["art"] == stam.ART_PRODUKTION else ""}</option>' for l in auswahl)

    def tabelle(gruppen):
        zeilen_html = []
        for g in gruppen:
            je_standort = "".join(f'<span class="vw-standort-menge">{esc(o)} <b>{_menge(m)}</b></span>'
                                  for o, m in sorted(g["je_standort"].items()))
            warn = f'<div class="vw-ampel-warn">⚠ {esc(g["warnung"])}</div>' if g["warnung"] else ""
            inhalt = f'<small class="vw-klein-block">≙ {esc(g["inhalt_gesamt"])}</small>' if g["inhalt_gesamt"] else ""
            ids = ",".join(str(i) for i in g["ids"])
            form = (
                '<form method="post" action="/admin/bestellungen/quelle" class="vw-knopfreihe vw-klein-knopfe" '
                'data-vw-confirm="Quelle für diese Bestellpositionen ändern? Die bevorzugte Quelle des Artikels bleibt unverändert.">'
                f'<input type="hidden" name="ids" value="{ids}"><input type="hidden" name="zurueck" value="{esc(getattr(h, "path", "") or "")}">'
                f'<select name="lieferant_id" aria-label="Neue Quelle"><option value="">Quelle wählen …</option>{optionen_quelle}</select>'
                '<button class="button" type="submit">ändern</button></form>'
            )
            zeilen_html.append(
                f'<tr><td><b>{esc(g["name"])}</b><small class="vw-klein-block">{esc(g["kategorie"])}</small>{warn}</td>'
                f'<td>{esc(g["einheit"])}</td><td class="zahl vw-gross">{_menge(g["summe"])}{inhalt}</td>'
                f'<td>{je_standort}</td><td>{esc(", ".join(g["quellen"]))}</td><td>{form}</td></tr>')
        return ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Artikel</th><th>Bestelleinheit</th>'
                '<th class="zahl">Menge</th><th>Je Standort</th><th>Quelle</th><th>Quelle ändern</th></tr>'
                + ("".join(zeilen_html) or '<tr><td colspan="6">Keine Bestellungen für diese Auswahl.</td></tr>') + '</table></div>')

    bloecke = []
    seiten_gesamt = 1
    if gruppierung == "artikel":
        gruppen = bw.zusammenfassen(zeilen)
        seiten_gesamt = max(1, -(-len(gruppen) // GRUPPEN_PRO_SEITE))
        seite = min(seite, seiten_gesamt)
        sicht = gruppen[(seite - 1) * GRUPPEN_PRO_SEITE: seite * GRUPPEN_PRO_SEITE]
        bloecke.append(tabelle(sicht))
        zahl_gruppen = len(gruppen)
    else:
        schluessel = {"standort": lambda z: z["location"], "quelle": lambda z: z["source"] or "Ohne Bezugsquelle",
                      "tag": lambda z: bw.tag_text(z["tag"])}[gruppierung]
        teile = {}
        for z in zeilen:
            teile.setdefault(schluessel(z), []).append(z)
        namen = sorted(teile, key=(lambda t: t.lower()) if gruppierung != "tag" else (lambda t: t[6:] + t[3:5] + t[:2]), reverse=gruppierung == "tag")
        zahl_gruppen = len(namen)
        seiten_gesamt = max(1, -(-len(namen) // 8))
        seite = min(seite, seiten_gesamt)
        for name in namen[(seite - 1) * 8: seite * 8]:
            teil = bw.zusammenfassen(teile[name])
            bloecke.append(f'<h3 class="vw-tag">{esc(name)} <small>{len(teil)} Artikel</small></h3>' + tabelle(teil))

    standort_optionen = '<option value="">Alle Standorte</option>' + "".join(
        f'<option value="{esc(n)}" {"selected" if n == standort else ""}>{esc(n)}</option>' for n in _standort_namen())
    quelle_optionen = '<option value="">Alle Quellen</option>' + "".join(
        f'<option value="{esc(q)}" {"selected" if q == quelle else ""}>{esc(q)}</option>' for q in quellen_im_zeitraum)
    gruppen_optionen = "".join(
        f'<option value="{k}" {"selected" if k == gruppierung else ""}>{t}</option>'
        for k, t in (("artikel", "nach Artikel"), ("standort", "nach Standort"), ("quelle", "nach Quelle"), ("tag", "nach Tag")))
    filter_form = f"""
    <form method="get" action="/admin/bestellungen" class="stamm-filter">
        <div class="vw-raster">
            <label>Von<input type="date" name="von" value="{esc(von)}"></label>
            <label>Bis<input type="date" name="bis" value="{esc(bis)}"></label>
            <label>Standort<select name="standort">{standort_optionen}</select></label>
            <label>Warengruppe<input name="kategorie" value="{esc(kategorie)}" placeholder="z. B. Becher"></label>
            <label>Artikel<input name="artikel" value="{esc(artikel)}" placeholder="Name enthält …"></label>
            <label>Quelle<select name="quelle">{quelle_optionen}</select></label>
            <label>Gruppieren<select name="gruppe">{gruppen_optionen}</select></label>
            <label class="vw-schalter"><input type="checkbox" name="offen" value="1" {"checked" if nur_offene else ""}> nur offene Positionen</label>
        </div>
        <button class="button primary" type="submit">Anzeigen</button>
        <a class="button" href="/admin/bestellungen">Heute</a>
    </form>"""
    basis = (f"/admin/bestellungen?von={von}&bis={bis}&standort={_q(standort)}&kategorie={_q(kategorie)}"
             f"&artikel={_q(artikel)}&quelle={_q(quelle)}&gruppe={gruppierung}&offen={'1' if nur_offene else '0'}")
    pager = ""
    if seiten_gesamt > 1:
        zurueck = f'<a class="button" href="{esc(basis)}&seite={seite - 1}">← Vorherige</a>' if seite > 1 else ""
        weiter = f'<a class="button" href="{esc(basis)}&seite={seite + 1}">Nächste →</a>' if seite < seiten_gesamt else ""
        pager = f'<nav class="vw-knopfreihe">{zurueck}<span class="vw-klein">Seite {seite} von {seiten_gesamt}</span>{weiter}</nav>'
    warnung = ('<div class="vw-meldung fehler">Zeitraum zu groß: Es werden nur die ersten '
               f'{_menge(MAX_POSITIONEN)} Positionen ausgewertet. Bitte den Zeitraum oder die Auswahl einschränken.</div>') if zu_viel else ""
    unter = (f"{bw.tag_text(von)} bis {bw.tag_text(bis)} · {_menge(len(zeilen))} Positionen · {_menge(zahl_gruppen)} "
             f"{'Artikel' if gruppierung == 'artikel' else 'Gruppen'}")
    return (_meldungen(query) + _kopf("Bestellungen", unter, "uebersicht") + filter_form + warnung
            + '<p class="vw-klein">Gleiche Artikel werden zusammengezählt, aber nie mit verschiedenen Gebindegrößen vermischt. '
              'Eine geänderte Quelle gilt nur für die gewählten Bestellungen – die bevorzugte Quelle des Artikels bleibt, wie sie ist.</p>'
            + "".join(bloecke) + pager
            + f'<script src="/static/verwaltung.js?v={H["ASSET_VERSION"]}" defer></script>')


def _q(text):
    from urllib.parse import quote_plus
    return quote_plus(text or "")


# --------------------------------------------------------------- Einkaufslisten

def seite_einkauf(h, query):
    """Einkaufslisten je Bezugsquelle. Kosten nur mit dem Recht „Einkaufspreise sehen“."""
    mit_preisen = h.darf("einkaufspreise.sehen")
    von = _p(query, "von")
    bis = _p(query, "bis")
    von = von if re.fullmatch(r"\d{4}-\d{2}-\d{2}", von) else ""
    bis = bis if re.fullmatch(r"\d{4}-\d{2}-\d{2}", bis) else ""
    quelle_filter = _p(query, "quelle")
    mit_erledigten = _p(query, "alle") == "1"
    con = _db()
    try:
        zeilen = bw.positionen_laden(con, _uid(), von=von or None, bis=bis or None, quelle=quelle_filter,
                                     nur_offene=not mit_erledigten, limit=MAX_POSITIONEN + 1)
        zeilen = zeilen[:MAX_POSITIONEN]
        daten = bw.einkaufslisten(con, _uid(), zeilen, mit_preisen=mit_preisen)
        offene_n, _ = bw.bestell_zahlen(con, _uid())
    finally:
        con.close()
    kopf = H["admin_kopf"]("Bestellungen", "Alles, was bestellt werden muss – zusammengezählt und nach Quelle sortiert.", "",
                           reiter=[(k, (f"{l} ({offene_n})" if k == "offen" else l), hr) for k, l, hr in H["BESTELL_REITER"]],
                           aktiv="einkauf")
    hinweis = ""
    if mit_preisen:
        hinweis = ('<div class="vw-schaetzung"><b>Aktuelle Kostenschätzung.</b> Berechnet mit den heutigen Nettopreisen der Quellen. '
                   'Gespeicherte Bestellungen ändern sich dadurch nie; später geänderte Preise ändern nur diese Schätzung. '
                   'Artikel ohne Preis sind markiert und stehen <b>nicht</b> als 0 € in der Summe.</div>')
    filter_form = f"""
    <form method="get" action="/admin/einkauf" class="stamm-filter">
        <div class="vw-raster">
            <label>Bestellt von<input type="date" name="von" value="{esc(von)}"></label>
            <label>Bis<input type="date" name="bis" value="{esc(bis)}"></label>
            <label class="vw-schalter"><input type="checkbox" name="alle" value="1" {"checked" if mit_erledigten else ""}> auch bereits abgehakte</label>
        </div>
        <button class="button primary" type="submit">Anzeigen</button>
        <button class="button" type="button" data-drucken>Drucken</button>
    </form>"""
    bloecke = []
    for q in daten["quellen"]:
        zeilen_html = []
        for e in q["eintraege"]:
            standorte = "".join(f'<span class="vw-standort-menge">{esc(o)} <b>{_menge(m)}</b></span>' for o, m in sorted(e["je_standort"].items()))
            hinw = "".join(f'<div class="vw-ampel-warn">⚠ {esc(t)}</div>' for t in e["hinweise"])
            kauf = "" if e["einkauf_menge"] is None else f'{_menge(e["einkauf_menge"])} × {esc(e["einkauf_einheit"])}'
            extra = ""
            if e.get("ueberschuss"):
                extra = (f'<small class="vw-klein-block">benötigt {esc(e.get("benoetigt", ""))} · Überschuss {esc(e["ueberschuss"])}</small>')
            if mit_preisen:
                if e.get("kosten") is not None:
                    preis = f'<td class="zahl">{stam.als_kommazahl(e["preis"], 2)} €</td><td class="zahl"><b>{stam.als_kommazahl(e["kosten"], 2)} €</b></td>'
                elif q["art"] == stam.ART_PRODUKTION:
                    preis = '<td class="zahl">–</td><td class="zahl">intern</td>'
                else:
                    preis = '<td class="zahl vw-preis-fehlt">fehlt</td><td class="zahl vw-preis-fehlt">–</td>'
            else:
                preis = ""
            haken = "".join(f'<input type="hidden" name="item_{i}" value="1">' for i in e["ids"])
            zeilen_html.append(
                f'<tr><td>{esc(e["artikelnummer"])}</td><td><b>{esc(e["name"])}</b><small class="vw-klein-block">{esc(e["kategorie"])}</small>{hinw}</td>'
                f'<td>{esc(e["einheit"])}</td><td class="zahl vw-gross">{_menge(e["summe"])}</td><td>{standorte}</td>'
                f'<td>{kauf}{extra}</td>{preis}'
                f'<td class="no-print"><form method="post" action="/admin/einkauf/erledigt">{haken}'
                f'<button class="button vw-haken" type="submit" title="Abhaken" aria-label="{esc(e["name"])} abhaken">✓</button></form></td></tr>')
        spalten_preis = '<th class="zahl">Preis (netto)</th><th class="zahl">Kosten</th>' if mit_preisen else ""
        summe = ""
        if mit_preisen and q["art"] != stam.ART_PRODUKTION:
            unvoll = (f' <span class="vw-preis-fehlt">· unvollständig: {q["fehlt"]} Artikel ohne Preis</span>' if q["fehlt"] else "")
            if q["fehlt"] and len(q["eintraege"]) == q["fehlt"]:
                betrag = "<b>– (kein Preis hinterlegt)</b>"
            else:
                betrag = f'<b>{stam.als_kommazahl(q["summe"], 2)} €</b> netto'
            summe = f'<p class="vw-gross">Summe {esc(q["quelle"])}: {betrag}{unvoll}</p>'
        art = " · interne Produktionsstelle" if q["art"] == stam.ART_PRODUKTION else ""
        bloecke.append(f"""
        <details class="vw-haendler" open>
            <summary><span><b>{esc(q["quelle"])}</b><small>{len(q["eintraege"])} Artikel{art}</small></span></summary>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Art.-Nr.</th><th>Artikel</th><th>Bestelleinheit</th>
            <th class="zahl">Gesamt</th><th>Je Standort</th><th>Einkaufsmenge</th>{spalten_preis}<th class="no-print"></th></tr>{"".join(zeilen_html)}</table></div>
            {summe}
            <div class="vw-knopfreihe no-print">
                <form method="post" action="/admin/einkauf/pdf"><input type="hidden" name="source" value="{esc(q["quelle"])}"><button class="button" type="submit">PDF für {esc(q["quelle"])}</button></form>
                <form method="post" action="/admin/einkauf/erledigt" data-vw-confirm="Alle offenen Positionen von {esc(q["quelle"])} als bestellt abhaken?"><input type="hidden" name="source" value="{esc(q["quelle"])}"><button class="primary" type="submit">✓ Alles von {esc(q["quelle"])} abhaken</button></form>
            </div>
        </details>""")
    gesamt = ""
    if mit_preisen and daten["quellen"]:
        zeilen_g = "".join(
            f'<tr><td>{esc(q["quelle"])}</td><td class="zahl">{"intern" if q["art"] == stam.ART_PRODUKTION else ("–" if q["fehlt"] and len(q["eintraege"]) == q["fehlt"] else stam.als_kommazahl(q["summe"], 2) + " €")}</td>'
            f'<td>{("<span class=vw-preis-fehlt>" + str(q["fehlt"]) + " ohne Preis</span>") if q["fehlt"] else ""}</td></tr>' for q in daten["quellen"])
        unvoll = (f' <span class="vw-preis-fehlt">(unvollständig, {daten["gesamt_fehlt"]} Artikel ohne Preis)</span>' if daten["gesamt_fehlt"] else "")
        gesamt = (f'<section class="box"><h3>Erwartete Einkaufskosten insgesamt</h3><div class="vw-tabelle-wrap"><table class="vw-tabelle">'
                  f'<tr><th>Quelle</th><th class="zahl">Kosten netto</th><th></th></tr>{zeilen_g}'
                  f'<tr class="summe"><td><b>Gesamt</b></td><td class="zahl"><b>{stam.als_kommazahl(daten["gesamt"], 2)} €</b></td><td>{unvoll}</td></tr></table></div></section>')
    return (H["admin_meldungen"](_p(query, "msg"), _p(query, "error")) + kopf + hinweis + filter_form
            + ("".join(bloecke) or '<p class="vw-leer">Nichts offen – alles bestellt. 👍</p>') + gesamt
            + f'<script src="/static/verwaltung.js?v={H["ASSET_VERSION"]}" defer></script>')


# -------------------------------------------------------------- Standortlisten

def _standortdaten(query):
    standort = _p(query, "standort")
    tag = _tag(query, "tag", bw.heute())
    if standort not in _standort_namen():
        return standort, tag, None, 0
    con = _db()
    try:
        zeilen = bw.positionen_laden(con, _uid(), standort=standort, tag=tag, limit=MAX_POSITIONEN)
        anzahl = con.execute("SELECT COUNT(*) FROM orders WHERE unternehmen_id=? AND location=? AND tag=?",
                             (_uid(), standort, tag)).fetchone()[0]
    finally:
        con.close()
    return standort, tag, bw.zusammenfassen(zeilen), anzahl


def seite_standortliste(h, query):
    standort, tag, gruppen, anzahl = _standortdaten(query)
    kopf = _kopf("Standortlisten", "Packliste je Standort zum Ausdrucken – ohne Preise.", "standortlisten")
    auswahl = "".join(f'<option value="{esc(n)}" {"selected" if n == standort else ""}>{esc(n)}</option>' for n in _standort_namen())
    form = f"""
    <form method="get" action="/admin/bestellungen/standortliste" class="stamm-filter">
        <div class="vw-raster">
            <label>Standort<select name="standort"><option value="">– wählen –</option>{auswahl}</select></label>
            <label>Tag<input type="date" name="tag" value="{esc(tag)}"></label>
        </div>
        <button class="button primary" type="submit">Anzeigen</button>
    </form>"""
    if gruppen is None:
        return _meldungen(query) + kopf + form + '<p class="vw-leer">Bitte einen Standort wählen.</p>'
    knoepfe = (f'<div class="vw-knopfreihe no-print"><a class="button primary" href="/admin/bestellungen/standortliste.pdf?standort={_q(standort)}&tag={tag}" target="_blank" rel="noopener">PDF öffnen / herunterladen</a>'
               '<button class="button" type="button" data-drucken>Seite drucken</button></div>')
    je_kat = {}
    for g in gruppen:
        je_kat.setdefault(g["kategorie"] or "Ohne Warengruppe", []).append(g)
    teile = []
    for kat in sorted(je_kat, key=str.lower):
        reihen = "".join(
            f'<tr><td class="haken">☐</td><td><b>{esc(g["name"])}</b>'
            f'{"<div class=vw-ampel-warn>⚠ " + esc(g["warnung"]) + "</div>" if g["warnung"] else ""}</td>'
            f'<td class="zahl vw-gross">{_menge(g["summe"])}</td><td>{esc(g["einheit"])}</td></tr>' for g in je_kat[kat])
        teile.append(f'<h3 class="vw-tag">{esc(kat)}</h3><div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th></th><th>Artikel</th><th class="zahl">Menge</th><th>Bestelleinheit</th></tr>{reihen}</table></div>')
    leer = '<p class="vw-leer">An diesem Tag gibt es für diesen Standort keine Bestellungen.</p>' if not gruppen else ""
    return (_meldungen(query) + kopf + form + knoepfe
            + f'<h2>{esc(standort)} · {bw.tag_text(tag)}</h2><p class="vw-klein">{anzahl} Bestellung(en) · {len(gruppen)} Artikel</p>'
            + leer + "".join(teile) + f'<script src="/static/verwaltung.js?v={H["ASSET_VERSION"]}" defer></script>')


def pdf_standortliste(h, query):
    """Packliste als A4-PDF im OPA-PETERS-Design. Enthält nie Preise."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    standort, tag, gruppen, anzahl = _standortdaten(query)
    if gruppen is None:
        raise Fehler("Bitte zuerst einen Standort wählen.")
    anthrazit, grau, linie = colors.HexColor("#1F1C1A"), colors.HexColor("#645D54"), colors.HexColor("#E4DDD3")
    stile = getSampleStyleSheet()
    normal = ParagraphStyle("t", parent=stile["BodyText"], fontName="Helvetica", fontSize=10, leading=12.5, textColor=anthrazit)
    fett = ParagraphStyle("tb", parent=normal, fontName="Helvetica-Bold")
    kopf_stil = ParagraphStyle("k", parent=normal, fontName="Helvetica-Bold", fontSize=9, textColor=grau)
    kat_stil = ParagraphStyle("kat", parent=normal, fontName="Helvetica-Bold", fontSize=12, leading=15, spaceBefore=10, spaceAfter=4)
    warn_stil = ParagraphStyle("w", parent=normal, fontSize=8, textColor=colors.HexColor("#9a3b00"))

    class Kaestchen(Flowable):
        """Ein leeres Kästchen zum Abhaken von Hand."""
        def __init__(self, seite=5 * mm):
            super().__init__()
            self.seite = seite
            self.width = self.height = seite

        def draw(self):
            self.canv.setStrokeColor(anthrazit)
            self.canv.setLineWidth(0.9)
            self.canv.rect(0, 0, self.seite, self.seite, stroke=1, fill=0)

    logo = os.path.join(H["STATIC_DIR"], "icons", "opa-peters-logo.png")
    datum = bw.tag_text(tag)

    def rahmen(canvas, doc):
        canvas.saveState()
        breite, hoehe = A4
        for i, farbe in enumerate(LOGO_FARBEN):
            canvas.setFillColor(colors.HexColor(farbe))
            canvas.rect(i * breite / 5, hoehe - 5 * mm, breite / 5, 5 * mm, stroke=0, fill=1)
        if os.path.exists(logo):
            try:
                canvas.drawImage(logo, 14 * mm, hoehe - 28 * mm, width=30 * mm, height=19.5 * mm, mask="auto", preserveAspectRatio=True)
            except Exception:
                pass
        canvas.setFillColor(anthrazit)
        canvas.setFont("Helvetica-Bold", 20)
        canvas.drawRightString(breite - 14 * mm, hoehe - 17 * mm, "Packliste")
        canvas.setFont("Helvetica", 10)
        canvas.setFillColor(grau)
        canvas.drawRightString(breite - 14 * mm, hoehe - 23 * mm, f"{standort} · {datum}")
        canvas.setStrokeColor(linie)
        canvas.line(14 * mm, 12 * mm, breite - 14 * mm, 12 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(14 * mm, 8 * mm, "OPA PETERS · interne Bestellung · ohne Preise")
        canvas.drawRightString(breite - 14 * mm, 8 * mm, f"Seite {doc.page}")
        canvas.restoreState()

    puffer = io.BytesIO()
    doc = SimpleDocTemplate(puffer, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=34 * mm, bottomMargin=18 * mm,
                            title=f"Packliste {standort} {datum}", author="OPA PETERS")
    story = [Paragraph(f"{anzahl} Bestellung(en) · {len(gruppen)} Artikel · erstellt {datetime.now().strftime('%d.%m.%Y %H:%M')}", kopf_stil), Spacer(1, 3 * mm)]
    if not gruppen:
        story.append(Paragraph("An diesem Tag gibt es für diesen Standort keine Bestellungen.", normal))
    je_kat = {}
    for g in gruppen:
        je_kat.setdefault(g["kategorie"] or "Ohne Warengruppe", []).append(g)
    for kat in sorted(je_kat, key=str.lower):
        story.append(Paragraph(kat, kat_stil))
        daten = [[Paragraph("", normal), Paragraph("Artikel", kopf_stil), Paragraph("Menge", kopf_stil), Paragraph("Bestelleinheit", kopf_stil), Paragraph("Gepackt", kopf_stil)]]
        for g in je_kat[kat]:
            name = [Paragraph(esc(g["name"]), fett)]
            if g["warnung"]:
                name.append(Paragraph("Achtung: verschiedene Gebindegrößen – nicht zusammengezählt", warn_stil))
            daten.append([Kaestchen(), name, Paragraph(f"<b>{g['summe']}</b>", normal), Paragraph(esc(g["einheit"]), normal), Kaestchen()])
        tabelle = Table(daten, colWidths=[9 * mm, 90 * mm, 18 * mm, 49 * mm, 16 * mm], repeatRows=1)
        tabelle.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, linie), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, anthrazit), ("ALIGN", (2, 0), (2, -1), "RIGHT")]))
        story.append(tabelle)
    story += [Spacer(1, 10 * mm), Table([[Paragraph("Gepackt von:", kopf_stil), "", Paragraph("Kontrolliert von:", kopf_stil), ""]],
                                         colWidths=[28 * mm, 60 * mm, 32 * mm, 60 * mm],
                                         style=TableStyle([("LINEBELOW", (1, 0), (1, 0), 0.6, anthrazit), ("LINEBELOW", (3, 0), (3, 0), 0.6, anthrazit)]))]
    doc.build(story, onFirstPage=rahmen, onLaterPages=rahmen)
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", f"Packliste-{standort}-{tag}").strip("-")
    return puffer.getvalue(), name + ".pdf"


# ------------------------------------------------------------------------ PINs

def seite_pins(h, query):
    kopf = _kopf("Bestell-PINs", "Jede Person bestellt mit ihrer eigenen PIN. So steht in jeder Bestellung, wer sie aufgegeben hat.", "pins")
    if not h.darf("personal.verwalten"):
        return kopf + '<div class="vw-meldung fehler">PINs vergeben darf nur, wer Mitarbeiter verwalten darf.</div>'
    personen = H["get_time_employees"](active_only=True)
    status = bw.pin_status()
    mit = sum(1 for p in personen if H["normalize_text_key"](p["name"]) in status)
    zeilen = []
    for p in personen:
        gesetzt = status.get(H["normalize_text_key"](p["name"]))
        text = f'<span class="vw-marke gruen">PIN seit {esc(bw.tag_text(gesetzt))}</span>' if gesetzt else '<span class="vw-marke grau">keine PIN</span>'
        loeschen = (f'<button class="danger" type="submit" name="aktion" value="loeschen" data-vw-confirm="PIN von {esc(p["name"])} löschen? Die Person kann dann nicht mehr bestellen.">löschen</button>' if gesetzt else "")
        zeilen.append(
            f'<tr><td><b>{esc(p["name"])}</b></td><td>{text}</td><td><form method="post" action="/admin/bestellungen/pin" class="vw-knopfreihe vw-klein-knopfe">'
            f'<input type="hidden" name="name" value="{esc(p["name"])}">'
            f'<input name="pin" type="password" inputmode="numeric" pattern="[0-9]*" minlength="{bw.PIN_MIN}" maxlength="{bw.PIN_MAX}" autocomplete="new-password" placeholder="neue PIN" aria-label="Neue PIN für {esc(p["name"])}">'
            f'<button class="primary" type="submit" name="aktion" value="setzen">{"ändern" if gesetzt else "setzen"}</button>{loeschen}</form></td></tr>')
    uebergang = ""
    if not status:
        uebergang = ('<div class="vw-schaetzung"><b>Übergangsphase:</b> Solange noch niemand eine PIN hat, tragen die Standorte wie bisher ihren Namen ein. '
                     'Sobald die erste PIN vergeben ist, braucht <b>jede</b> Bestellung eine PIN – bitte erst allen Personen eine PIN geben, die bestellen.</div>')
    else:
        uebergang = f'<div class="vw-schaetzung">{mit} von {len(personen)} aktiven Personen haben eine PIN. Wer keine hat, kann nicht bestellen.</div>'
    return (_meldungen(query) + kopf + uebergang
            + '<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Person</th><th>Stand</th><th>PIN vergeben</th></tr>'
            + ("".join(zeilen) or '<tr><td colspan="3">Es gibt noch keine Personen. Unter Team › Personen anlegen.</td></tr>') + '</table></div>'
            + f'<p class="vw-klein">Die PIN hat {bw.PIN_MIN} bis {bw.PIN_MAX} Ziffern, darf nicht zu einfach sein und nicht doppelt vergeben werden. '
              'Gespeichert wird nur ein Prüfwert, nicht die PIN selbst – sie lässt sich also nicht nachlesen, nur neu vergeben. '
              'Wird eine Person unter „Personen“ umbenannt, muss ihre PIN neu vergeben werden.</p>'
            + f'<script src="/static/verwaltung.js?v={H["ASSET_VERSION"]}" defer></script>')


# -------------------------------------------------------------------- Aktionen

def _sicheres_ziel(text):
    """Rücksprung nur zu den eigenen Bestellseiten; alte Meldungen werden entfernt."""
    from urllib.parse import parse_qsl, urlencode, urlsplit
    if not re.fullmatch(r"/admin/(bestellungen|einkauf)(/[a-z]+)?(\?[A-Za-z0-9%&=_.+:,\-]*)?", text or ""):
        return "/admin/bestellungen"
    teile = urlsplit(text)
    rest = [(k, v) for k, v in parse_qsl(teile.query) if k not in ("msg", "error")]
    return teile.path + ("?" + urlencode(rest) if rest else "")


AKTIONEN = {"/admin/bestellungen/quelle", "/admin/bestellungen/pin"}


def aktion(h, path, form, wer):
    """Nimmt ein Formular an. -> (Zieladresse, Meldung, Fehler)."""
    def wert(name, standard=""):
        return str(form.get(name, standard) or "").strip()

    if path == "/admin/bestellungen/quelle":
        ziel = _sicheres_ziel(wert("zurueck"))
        try:
            ids = [int(i) for i in wert("ids").split(",") if i.strip().isdigit()]
            lieferant_id = int(wert("lieferant_id") or 0)
        except ValueError:
            return (ziel, "", "Ungültige Auswahl.")
        if not lieferant_id:
            return (ziel, "", "Bitte eine Quelle wählen.")
        con = _db()
        try:
            geaendert, fehler = bw.quelle_aendern(con, _uid(), ids, lieferant_id, wer)
            name = ""
            if geaendert:
                z = con.execute("SELECT name FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?", (lieferant_id, _uid())).fetchone()
                name = z["name"] if z else ""
        finally:
            con.close()
        if fehler:
            return (ziel, "", fehler)
        H["sich"].protokollieren(wer, "Bestellungen", "Quelle", f"{geaendert} Bestellposition(en) einer anderen Quelle zugeordnet",
                                 nachher=name, unternehmen_id=_uid(), quelle="AP05")
        return (ziel, f"{geaendert} Position(en) der Quelle „{name}“ zugeordnet. Die bevorzugte Quelle der Artikel wurde nicht verändert.", "")

    if path == "/admin/bestellungen/pin":
        ziel = "/admin/bestellungen/pins"
        if not h.darf("personal.verwalten"):
            return (ziel, "", "Für PINs fehlt die Berechtigung „Mitarbeiter und Arbeitszeiten“.")
        name = wert("name")
        if wert("aktion") == "loeschen":
            if bw.pin_loeschen(name):
                H["sich"].protokollieren(wer, "Bestellungen", name, "Bestell-PIN gelöscht", unternehmen_id=_uid(), quelle="AP05")
                return (ziel, f"Die PIN von {name} wurde gelöscht.", "")
            return (ziel, "", "Für diese Person gibt es keine PIN.")
        fehler = bw.pin_setzen(name, wert("pin"))
        if fehler:
            return (ziel, "", fehler)
        H["sich"].protokollieren(wer, "Bestellungen", name, "Bestell-PIN gesetzt", unternehmen_id=_uid(), quelle="AP05")
        return (ziel, f"Die PIN von {name} wurde gespeichert.", "")
    return ("/admin/bestellungen", "", "Unbekannte Aktion.")


SEITEN = {
    "/admin/bestellungen": seite_uebersicht,
    "/admin/einkauf": seite_einkauf,
    "/admin/bestellungen/standortliste": seite_standortliste,
    "/admin/bestellungen/pins": seite_pins,
}
PDF_SEITEN = {"/admin/bestellungen/standortliste.pdf": pdf_standortliste}
TITEL = {
    "/admin/bestellungen": "Bestellungen – Übersicht",
    "/admin/einkauf": "Einkaufslisten",
    "/admin/bestellungen/standortliste": "Standortlisten",
    "/admin/bestellungen/pins": "Bestell-PINs",
}
