#!/usr/bin/env python3
"""AP09 – Seiten der Verwaltung: Lieferantenpreise und Preisänderungen in Rezepten.

* ``/admin/rechnungen`` (Recht ``buchhaltung.verwalten`` und ``einkaufspreise.sehen``): neue Preise bestätigen, Rechnung von Hand hochladen,
  Liste der beobachteten Lieferanten (Regeln in ``lieferantenpreise.py``). Die Einzelansicht ordnet Artikel zu oder legt neue an.
* ``/admin/kalkulation/auswirkungen`` (Recht ``kalkulation.verwalten`` und ``einkaufspreise.sehen``): welche Rezepte durch eine Preisänderung teurer
  oder billiger wurden, mit Vorschlag für den Verkaufspreis. Verkaufspreise ändern sich nie von selbst.

Alle Texte aus Rechnungen werden maskiert ausgegeben. Preise sehen nur Benutzer mit dem Recht ``einkaufspreise.sehen``.
"""
import suchhilfe as such
import html
import json
import os
from datetime import datetime, timedelta

import datenbank as dbk
import kalkulation as kalk
import lieferantenpreise as lp
import mailbasis as mab
import rechnungen as rg
import sammelbearbeitung as sb
import stammdaten as stam
import verwaltung_rezepte as vrez

H = {}
RECHNUNG_RECHTE = ("buchhaltung.verwalten", "einkaufspreise.sehen")
KALK_RECHTE = ("kalkulation.verwalten", "einkaufspreise.sehen")


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _w(form, name, standard=""):
    wert = form.get(name, standard)
    return str(wert if wert is not None and not hasattr(wert, "content") else standard).strip()


def _uid():
    return int(H["unternehmen"]())


def _geld(x):
    try:
        return f"{float(x):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "–"


def _zahl(x, stellen=2):
    try:
        return f"{float(x):.{stellen}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "–"


def _datum(iso):
    iso = (iso or "")[:10]
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if len(iso) == 10 else ""


def _darf(h, rechte):
    return all(h.darf(r) for r in rechte)


def _kein_zugriff():
    return "<div class='error box narrow'><p>Für diesen Bereich fehlt die Berechtigung.</p><p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>"


REITER = [("preise", "Neue Preise", "/admin/rechnungen"), ("rechnungen", "Rechnungen", "/admin/rechnungen?ansicht=alle"),
          ("lieferanten", "Lieferanten", "/admin/lieferanten")]


def _kopf(titel, unter, aktiv, aktionen=""):
    return H["admin_kopf"](titel, unter, aktionen, reiter=REITER, aktiv=aktiv)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _marke(text, art="grau"):
    farbe = {"gruen": "var(--st-ok-fg)", "rot": "var(--st-fehler-fg)", "honig": "var(--op-muted)", "grau": "#555"}.get(art, "#555")
    return f'<span class="vw-marke {esc(art)}" style="color:{farbe}">{esc(text)}</span>'


STATUS_TEXT = {"neu": ("gelesen", "grau"), "offen": ("gelesen", "grau"), "teilweise": ("teilweise erledigt", "honig"), "erledigt": ("erledigt", "gruen")}
POS_STATUS = {"offen": ("offen", "honig"), "bereit": ("bereit", "gruen"), "uebernommen": ("übernommen", "gruen"), "ignoriert": ("nicht übernommen", "grau")}
ZUVERLAESSIG = {"hoch": "sicher gelesen", "mittel": "gelesen – bitte prüfen", "niedrig": "unsicher – bitte genau prüfen"}


def _verbinden():
    return H["db"]()


def rechnungen_aus_mails(uid, wer="Automatischer Mailabruf"):
    """Für den automatischen Mailabruf: neu geholte Anhänge im Bereich Buchhaltung auf Rechnungen prüfen. -> Anzahl neuer Rechnungen"""
    con = _verbinden()
    try:
        passt = lp.absender_filter(con, int(uid))
        if passt is None:
            return 0                     # kein Lieferant auf der Liste
        # jede Datei einzeln und kurz (nie die ganze Datenbank minutenlang sperren); höchstens 25 je Lauf, der Rest im nächsten
        n, _, _, _ = rg.aus_mails(con, int(uid), wer, grenze=25, einzeln=True, absender_filter=passt)
        return n
    finally:
        con.close()


# ================================================================== Liste

def _form(aktion, felder, inhalt, klasse="vw-inline-form", zusatz=""):
    versteckt = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(w)}">' for k, w in {"aktion": aktion, **felder}.items())
    return f'<form method="post" action="/admin/rechnungen/aktion" class="{klasse}"{zusatz}>{versteckt}{inhalt}</form>'


def _frage_html(con, uid, f):
    """Eine Preisfrage: Artikel, alt, neu, Ja oder Nein. Mehr muss niemand wissen."""
    rezepte = lp.rezepte_zum_artikel(con, uid, f["product_id"])
    if not rezepte:
        dazu = "In keinem Rezept verwendet."
    elif lp.rechnet_mit(f, f["bezug_id"]):
        dazu = "Ändert die Kosten von: " + ", ".join(rezepte[:4]) + (f" und {len(rezepte) - 4} weiteren" if len(rezepte) > 4 else "")
    else:
        dazu = "Die Rezepte rechnen bei diesem Artikel mit einer anderen Bezugsquelle."
    prozent = ""
    if f["prozent"] is not None:
        teurer = f["prozent"] > 0
        prozent = f' <span class="vw-marke {"fehlt" if teurer else "da"}">{"+" if teurer else ""}{_zahl(f["prozent"], 1)} %</span>'
    hinweise = [w for w in json.loads(f["warnungen"] or "[]") if not w.startswith(("Bisher war kein Preis", "Der Preis ändert sich um", "Noch keine Bezugsquelle"))]
    if not f["rechnungsdatum"]:
        hinweise.append("Auf der Rechnung wurde kein Datum erkannt.")
    warnung = "".join(f'<p class="vw-klein vw-rot">Hinweis: {esc(w)}</p>' for w in hinweise)
    haken = ('<label class="vw-haken-zeile"><input type="checkbox" name="bestaetigt" value="1" required><span class="vw-haken-text">Der Preis stimmt, auch wenn er sich mehr als verdoppelt oder stark sinkt</span></label>'
             if f["sehr_auffaellig"] else "")
    gebinde = f["package_size"] or f'{_zahl(f["geb_menge"], 3).rstrip("0").rstrip(",")} {f["geb_einheit"] or ""}'
    nr = {"position": f["id"]}
    return f"""
    <article class="lp-frage" data-frage="{f['id']}">
      <div class="lp-artikel"><h3>{esc(f['artikel'])}</h3><p class="vw-klein">{esc(gebinde)} · {esc(f['lieferant_name'])} ·
        <a href="/admin/rechnungen/ansicht?id={f['rechnung_id']}">Rechnung {esc(f['rechnungsnummer'] or 'ohne Nummer')}{f" vom {_datum(f['rechnungsdatum'])}" if f['rechnungsdatum'] else ''}</a></p></div>
      <div class="lp-preis"><span>{_geld(f['heute']) if f['heute'] is not None else 'bisher kein Preis'}</span><i aria-label="neu">→</i><b>{_geld(f['neuer_preis'])}</b>{prozent}</div>
      <p class="vw-klein lp-dazu">{esc(dazu)}</p>{warnung}
      <div class="lp-antwort">
        {_form("preis_ja", {**nr, "preis": f"{f['neuer_preis']:.4f}"}, haken + '<button class="primary" type="submit">Ja, neuen Preis übernehmen</button>')}
        {_form("preis_nein", nr, '<button class="button" type="submit">Nein, alten Preis behalten</button>')}
      </div>
    </article>"""


def _hochladen_html():
    return ('<section class="vw-karte"><h3>Rechnung hochladen</h3>'
            '<form method="post" action="/admin/rechnungen/aktion" enctype="multipart/form-data" class="vw-formular">'
            '<input type="hidden" name="aktion" value="hochladen">'
            '<label>PDF- oder XML-Rechnung (mehrere möglich)<input type="file" name="datei" accept=".pdf,.xml,application/pdf,text/xml" multiple required></label>'
            '<div class="vw-knopfreihe"><button class="primary" type="submit">Hochladen und vergleichen</button></div>'
            '<p class="vw-klein">So kommt ein neuer Lieferant dazu: Laden Sie seine erste Rechnung hier hoch. Danach werden seine Rechnungen auch in den Mails gesucht. '
            'Kein Preis ändert sich, bevor Sie Ja sagen.</p></form></section>')


def _liste_html(con, uid):
    zeilen = []
    for l in lp.liste(con, uid):
        an = l["rechnung_abruf"] == 1
        adressen = l["rechnung_absender"] or ""
        zeilen.append(
            f'<li class="{"" if an else "vw-leise"}"><div class="lp-lieferant"><b>{esc(l["name"])}</b> {_marke("wird gesucht", "gruen") if an else _marke("aus", "grau")}'
            f'<small class="vw-klein-block">{"letzte Rechnung vom " + _datum(l["letzte_rechnung"]) if l["letzte_rechnung"] else "noch keine Rechnung mit Datum"}'
            f' · Mails von: {esc(adressen or l["email"] or "Absender mit diesem Firmennamen")}</small>'
            f'<details class="vw-aufklapp"><summary>Ändern</summary>'
            + _form("lieferant_absender", {"lieferant": l["id"]}, f'<label>Mailadresse oder Internetadresse des Absenders<input name="absender" maxlength="400" value="{esc(adressen)}" placeholder="z. B. rechnung@firma.de oder firma.de"></label>'
                    '<button class="button" type="submit">Speichern</button>', "vw-formular")
            + _form("lieferant_abruf", {"lieferant": l["id"], "an": "0" if an else "1"}, f'<button class="button" type="submit">{"Nicht mehr suchen" if an else "Wieder suchen"}</button>')
            + '</details></div></li>')
    if not zeilen:
        return '<section class="vw-karte"><h3>Diese Lieferanten werden gesucht</h3><p class="vw-leer">Noch keiner. Laden Sie die erste Rechnung eines Lieferanten hoch, dann steht er hier.</p></section>'
    return (f'<section class="vw-karte"><h3>Diese Lieferanten werden gesucht</h3><ul class="lp-liste">{"".join(zeilen)}</ul>'
            + _form("mail_abrufen", {}, '<button class="button" type="submit">Jetzt im Postfach nachsehen</button>')
            + f'<p class="vw-klein">Nur Mails dieser Lieferanten werden gelesen, alle anderen bleiben unberührt. {_postfach_text(uid)}</p></section>')


def _postfach_text(uid):
    try:
        automatisch = any(z == "rechnungen_abruf" and int(u) == int(uid) for u, z, _ in mab.abruf_auftraege())
    except Exception:
        automatisch = False
    return ("Das geschieht alle 15 Minuten von selbst." if automatisch else
            'Von selbst wird erst gesucht, wenn unter <a href="/admin/mailkonten">Mailkonten</a> ein Postfach für Lieferantenrechnungen gewählt ist.')


def seite_rechnungen(h, query):
    if not _darf(h, RECHNUNG_RECHTE):
        return _kein_zugriff()
    if _p(query, "ansicht") == "alle":
        return _seite_alle(h, query)
    uid = _uid()
    con = _verbinden()
    try:
        offen = lp.fragen(con, uid)
        karten = "".join(_frage_html(con, uid, f) for f in offen)
        liste = _liste_html(con, uid)
    finally:
        con.close()
    if offen:
        teil = (f'<section class="vw-karte"><h3>{"Ein neuer Preis" if len(offen) == 1 else f"{len(offen)} neue Preise"} gefunden</h3>'
                f'<p>Soll der neue Preis übernommen werden? Er gilt dann auch in den Rezepten.</p>{karten}</section>')
    else:
        teil = '<section class="vw-karte"><h3>Keine neuen Preise</h3><p class="vw-leer">Alle angelegten Artikel haben den Preis der letzten Rechnung. Hier steht erst wieder etwas, wenn sich ein Preis ändert.</p></section>'
    return (f'{_meld(query)}{_kopf("Lieferantenpreise", "Neue Preise von Ihren Rechnungen, für Rezepte, Sortiment und Inventur.", "preise")}'
            f'{teil}<div class="vw-raster-2">{_hochladen_html()}{liste}</div>')


def _seite_alle(h, query):
    uid = _uid()
    con = _verbinden()
    try:
        zeilen = []
        for r in rg.rechnungen(con, uid):
            ohne = con.execute("SELECT COUNT(*) FROM rg_positionen WHERE rechnung_id=? AND unternehmen_id=? AND art='artikel' AND product_id IS NULL AND status IN ('offen','bereit')",
                               (r["id"], uid)).fetchone()[0]
            text, art = STATUS_TEXT.get(r["status"], (r["status"], "grau"))
            zeilen.append(f'<tr><td><a href="/admin/rechnungen/ansicht?id={r["id"]}"><b>{esc(r["rechnungsnummer"] or "ohne Nummer")}</b></a></td>'
                          f'<td>{esc(r["lieferant_name"] or "Lieferant unbekannt")}</td><td>{_datum(r["rechnungsdatum"])}</td>'
                          f'<td>{"per Mail" if r["quelle"] == "mail" else "von Hand"}</td><td class="zahl">{ohne or "–"}</td><td>{_marke(text, art)}</td></tr>')
    finally:
        con.close()
    tabelle = ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Rechnung</th><th>Lieferant</th><th>Datum</th><th>Eingang</th>'
               '<th class="zahl">Artikel nicht angelegt</th><th>Stand</th></tr>' + "".join(zeilen) + '</table></div>') if zeilen else '<p class="vw-leer">Noch keine Rechnung.</p>'
    return (f'{_meld(query)}{_kopf("Rechnungen", "Alle gelesenen Rechnungen. Öffnen Sie eine, um einen neuen Artikel daraus anzulegen.", "rechnungen")}'
            f'<section class="vw-karte">{tabelle}</section>')


# ================================================================== Detail

def _preis_zelle(p):
    if p["neuer_preis"] is None:
        return "–"
    alt = _geld(p["alter_preis"]) if p["alter_preis"] is not None else "neu"
    abw = ""
    if p["alter_preis"] is not None:
        diff = p["neuer_preis"] - p["alter_preis"]
        pro = f" ({'+' if p['abweichung_prozent'] and p['abweichung_prozent'] > 0 else ''}{_zahl(p['abweichung_prozent'])} %)" if p["abweichung_prozent"] is not None else ""
        abw = f'<br><small>{"+" if diff > 0 else ""}{_zahl(diff)} €{pro}</small>'
    return f'{alt} → <b>{_geld(p["neuer_preis"])}</b>{abw}'


def _je_basis(p):
    if p["je_basis"] in (None, "") or not p["basis"]:
        return "–"
    return f'{_zahl(p["je_basis"], 4)} € je {esc({"kg": "kg", "l": "l", "st": "Stück"}.get(p["basis"], p["basis"]))}'


def _optionen_zuordnung(con, uid, r):
    teile = ['<option value="">Artikel wählen …</option>']
    if r["lieferant_id"]:
        quellen = con.execute("SELECT ph.id, ph.artikelnummer, p.name, p.package_size FROM produkt_haendler ph JOIN products p ON p.id=ph.product_id AND p.unternehmen_id=ph.unternehmen_id "
                              "WHERE ph.unternehmen_id=? AND ph.lieferant_id=? AND p.deleted_at IS NULL ORDER BY p.name COLLATE NOCASE", (uid, r["lieferant_id"])).fetchall()
        if quellen:
            teile.append('<optgroup label="Vorhandene Bezugszeilen dieses Lieferanten">')
            teile += [f'<option value="bezug:{q["id"]}" data-suche="{esc(q["artikelnummer"] or "")}" data-nummer="{esc(q["artikelnummer"] or "")}" data-info="Art.-Nr. {esc(q["artikelnummer"] or "ohne Nr.")}">{esc(q["name"])} · {esc(q["package_size"] or "")}</option>' for q in quellen]
            teile.append("</optgroup>")
    produkte = con.execute("SELECT id, name, package_size, artikelnummer, category, source FROM products WHERE unternehmen_id=? AND deleted_at IS NULL ORDER BY name COLLATE NOCASE", (uid,)).fetchall()
    bezug = such.bezugsinfo(con, uid)
    teile.append('<optgroup label="Neue Bezugsquelle bei vorhandenem Artikel">')
    teile += [such.artikel_option(x, bezug, wert=f"neu:{x['id']}") for x in produkte]
    teile.append("</optgroup>")
    return "".join(teile)


def _position_html(con, uid, r, p, zuordnung_optionen):
    warn = json.loads(p["warnungen"] or "[]")
    vorschlaege = json.loads(p["vorschlaege"] or "[]")
    status, art = POS_STATUS.get(p["status"], (p["status"], "grau"))
    produkt = ""
    if p["product_id"]:
        z = con.execute("SELECT name, package_size FROM products WHERE id=? AND unternehmen_id=?", (p["product_id"], uid)).fetchone()
        if z:
            produkt = f'<b>{esc(z["name"])}</b><br><small>{esc(z["package_size"] or "")}</small>'
    if not produkt:
        produkt = '<span class="vw-klein">nicht zugeordnet</span>'
        if vorschlaege:
            produkt += '<br><small>Vorschlag: ' + ", ".join(esc(v.get("name", "")) for v in vorschlaege[:2]) + "</small>"
    packung = f'{esc(p["packung_menge"] or "?")} {esc(p["packung_einheit"] or "")}'.strip()
    sicher = int(p["konfidenz"] or 0)
    konf = "" if not sicher else _marke(f"{sicher} %", "gruen" if sicher >= 90 else ("honig" if sicher >= 60 else "rot")) + (f'<br><small>{esc(p["match_grund"])}</small>' if p["match_grund"] else "")
    warn_html = "".join(f'<div class="vw-klein" style="color:var(--st-fehler-fg)">⚠ {esc(w)}</div>' for w in warn)
    nr = p["id"]
    felder = {"rechnung": r["id"], "position": nr}
    if p["art"] != "artikel":
        aktionen = '<span class="vw-klein">kein Artikelpreis</span>'
    elif p["status"] == "uebernommen":
        aktionen = f'<span class="vw-klein">am {_datum(p["entschieden_am"])} von {esc(p["entschieden_von"])}</span>'
    elif p["status"] == "ignoriert":
        aktionen = _form("wieder_oeffnen", felder, '<button class="button" type="submit">Wieder öffnen</button>')
    else:
        aktionen = _aktionen_offen(r, p, felder, zuordnung_optionen)
    haken = (f'<input type="checkbox" form="sammel" name="pos" value="{nr}" aria-label="Position {p["nr"]} auswählen">' if p["status"] == "bereit" and p["art"] == "artikel" else "")
    rabatt = f' · −{_zahl(p["rabatt_prozent"])} %' if p["rabatt_prozent"] not in (None, "", "0") else ""
    return (f'<tr><td>{haken}</td><td><b>{esc(p["beschreibung"])}</b><small class="vw-klein-block">Art.-Nr. {esc(p["artikelnr"] or "–")} · Packung {packung} · {esc(p["menge"] or "")} {esc(p["einheit"])}</small>{warn_html}</td>'
            f'<td class="zahl">{_geld(p["einzel_netto"])}{rabatt}<small class="vw-klein-block">gesamt {_geld(p["gesamt_netto"])}</small></td>'
            f'<td>{produkt}<br>{konf}</td><td class="zahl">{_preis_zelle(p)}<br><small>{_je_basis(p)}</small></td><td>{_marke(status, art)}</td><td class="lp-aktionen">{aktionen}</td></tr>')


def _aktionen_offen(r, p, felder, zuordnung_optionen):
    """Was mit einer offenen Zeile geht: Preis übernehmen, einem Artikel zuordnen oder daraus einen neuen Artikel anlegen. Jeder Weg ist ein Schritt."""
    if not r["lieferant_id"]:
        return '<span class="vw-klein">Bitte zuerst oben den Lieferanten festlegen.</span>'
    gebinde = (f'<div class="vw-zwei"><label>Gebindegröße<input name="packung_menge" inputmode="decimal" value="{esc(p["packung_menge"] or "")}"></label>'
               f'<label>Einheit<input name="packung_einheit" value="{esc(p["packung_einheit"] or "")}" placeholder="kg, l, Stück"></label></div>')
    zugeordnet = bool(p["product_id"])
    uebernehmen = ""
    if zugeordnet and not p["blockiert"] and (p["neuer_preis"] is not None or not p["bezug_id"]):
        uebernehmen = _form("uebernehmen", felder, '<button class="primary" type="submit">Preis übernehmen</button>'
                            '<label class="vw-klein"><input type="checkbox" name="trotzdem" value="1"> auch wenn die Rechnung älter ist oder der Preis stark abweicht</label>')
    zuordnen = _form("zuordnen", felder, f'<label>Artikel aus dem Sortiment<select name="ziel" data-suchwahl required>{zuordnung_optionen}</select></label>{gebinde}'
                     '<button class="primary" type="submit">Zuordnen und Preis übernehmen</button>', "vw-formular")
    gruppen = "".join(f'<option value="{esc(g)}">' for g in H["warengruppen"]())
    neu = _form("neuer_artikel", felder, f'<label>Name<input name="name" maxlength="120" value="{esc(p["beschreibung"])}" required></label>{gebinde}'
                f'<label>Warengruppe<input name="kategorie" maxlength="60" list="lp-gruppen-{p["id"]}" placeholder="Neu aus Rechnung"></label><datalist id="lp-gruppen-{p["id"]}">{gruppen}</datalist>'
                '<label class="vw-haken-zeile"><input type="checkbox" name="bestellbar" value="1"><span class="vw-haken-text">Standorte dürfen diesen Artikel bestellen</span></label>'
                '<button class="primary" type="submit">Artikel anlegen und Preis übernehmen</button>', "vw-formular")
    werte = _form("korrigieren", felder, f'{gebinde}<div class="vw-zwei"><label>Menge<input name="menge" inputmode="decimal" value="{esc(p["menge"] or "")}"></label>'
                  f'<label>Netto gesamt<input name="gesamt" inputmode="decimal" value="{esc(p["gesamt_netto"] or "")}"></label></div><button class="button" type="submit">Werte korrigieren</button>', "vw-formular")
    return (uebernehmen + f'<details class="vw-aufklapp"{"" if zugeordnet else " data-neu"}><summary>{"Anderem Artikel zuordnen" if zugeordnet else "Vorhandenem Artikel zuordnen"}</summary>{zuordnen}</details>'
            + ("" if zugeordnet else f'<details class="vw-aufklapp"><summary>Als neuen Artikel anlegen</summary>{neu}</details>')
            + f'<details class="vw-aufklapp"><summary>Falsch gelesen?</summary>{werte}</details>'
            + _form("ignorieren", felder, '<button class="button" type="submit">Nicht übernehmen</button>'))


def seite_rechnung(h, query):
    if not _darf(h, RECHNUNG_RECHTE):
        return _kein_zugriff()
    uid = _uid()
    rid = _p(query, "id")
    con = _verbinden()
    try:
        r = rg.rechnung(con, uid, int(rid)) if rid.isdigit() else None
        if not r:
            return f'{_meld(query)}{_kopf("Rechnung", "", "rechnungen")}<p class="vw-leer">Diese Rechnung gibt es nicht.</p>'
        pos = rg.positionen(con, uid, r["id"])
        optionen = _optionen_zuordnung(con, uid, r)
        lieferanten = con.execute("SELECT id, name FROM stamm_lieferanten WHERE unternehmen_id=? ORDER BY name COLLATE NOCASE", (uid,)).fetchall()
        lief_form = ""
        gruppiert = sorted(pos, key=lambda p: 0 if p["art"] == "artikel" else 1)
        if not r["lieferant_id"]:
            lief_form = ('<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="lieferant">'
                         f'<input type="hidden" name="rechnung" value="{r["id"]}"><p class="vw-klein" style="color:var(--st-fehler-fg)">⚠ Der Lieferant wurde nicht eindeutig erkannt'
                         f'{" (gelesen: " + esc(r["lieferant_name"]) + ")" if r["lieferant_name"] else ""}. Bitte wählen:</p>'
                         '<label>Schon angelegter Lieferant<select name="lieferant"><option value="">wählen …</option>'
                         + "".join(f'<option value="{l["id"]}">{esc(l["name"])}</option>' for l in lieferanten) + '</select></label>'
                         f'<label>oder neuer Lieferant<input name="lieferant_neu" maxlength="120" value="{esc(r["lieferant_name"] or "")}" placeholder="Firmenname"></label>'
                         '<button class="primary" type="submit">Festlegen</button></form>')
        zeilen = "".join(_position_html(con, uid, r, p, optionen) for p in gruppiert)
        text, art = STATUS_TEXT.get(r["status"], (r["status"], "grau"))
        # Der Lesehinweis „Lieferant nicht erkannt“ ist erledigt, sobald der Lieferant feststeht (gespeichert bleibt er)
        hinweis_text = (r["hinweis"] or "").replace(rg.HINWEIS_LIEFERANT, "").strip() if r["lieferant_id"] else (r["hinweis"] or "")
        hinweis = f'<p class="vw-klein" style="color:var(--op-muted)">{esc(hinweis_text)}</p>' if hinweis_text else ""
        kopf_form = ('<details class="vw-aufklapp"><summary>Rechnungsnummer oder Datum korrigieren</summary>'
                     '<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="kopf">'
                     f'<input type="hidden" name="rechnung" value="{r["id"]}">'
                     f'<div class="vw-zwei"><label>Rechnungsnummer<input name="nummer" maxlength="60" value="{esc(r["rechnungsnummer"])}"></label>'
                     f'<label>Datum (TT.MM.JJJJ)<input name="datum" value="{esc(_datum(r["rechnungsdatum"]))}"></label></div>'
                     '<button class="button" type="submit">Speichern</button></form></details>')
        sammel = ('<form id="sammel" method="post" action="/admin/rechnungen/aktion"><input type="hidden" name="aktion" value="sammel">'
                  f'<input type="hidden" name="rechnung" value="{r["id"]}">'
                  '<button class="primary" type="submit" data-vw-confirm="Alle angehakten Preise jetzt als neuen Einkaufspreis übernehmen?">Angehakte Preise übernehmen</button></form>'
                  if any(p["status"] == "bereit" and p["art"] == "artikel" for p in pos) else "")
        tabelle = (f'<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th></th><th>Auf der Rechnung</th><th class="zahl">Einzelpreis netto</th>'
                   f'<th>Unser Artikel</th><th class="zahl">Preis je Gebinde: alt → neu</th><th>Stand</th><th></th></tr>'
                   f'{zeilen}</table></div>') if pos else '<p class="vw-leer">In dieser Rechnung wurden keine Artikel erkannt. Bitte die Originalrechnung ansehen.</p>'
        aktionen = (f'<a class="button" href="/admin/rechnungen">‹ Lieferantenpreise</a>'
                    f'<a class="button" href="/admin/rechnungen/dokument?id={r["id"]}">Originalrechnung ansehen</a>')
        netto = f' · Summe netto {_geld(r["summe_netto"])}' if r["summe_netto"] is not None else ""
        body = (f'{_meld(query)}{_kopf("Rechnung " + (r["rechnungsnummer"] or "ohne Nummer"), esc(r["lieferant_name"] or "Lieferant unbekannt") + " · " + _datum(r["rechnungsdatum"]) + netto, "rechnungen", aktionen)}'
                f'<section class="vw-karte"><p>{_marke(text, art)} · {"E-Rechnung (XML)" if r["verfahren"] == "xml" else ("Scan mit Texterkennung" if r["verfahren"] == "ocr" else "PDF mit Text")} · '
                f'<b>{esc(ZUVERLAESSIG.get(r["zuverlaessigkeit"], ""))}</b></p>{hinweis}{lief_form}{kopf_form}'
                f'<p class="vw-klein">Alle Preise sind <b>netto</b> (ohne Mehrwertsteuer). Ein Rabatt ist im Einzelpreis nur einmal abgezogen. Pfand, Fracht und Gutschriften sind nie ein Artikelpreis.</p></section>'
                f'{sammel}{tabelle}')
        return body
    finally:
        con.close()


def dokument_antwort(h, query):
    """-> (Bytes, Name) – die unveränderte Originalrechnung, nur mit Recht und nur des eigenen Unternehmens."""
    if not _darf(h, RECHNUNG_RECHTE):
        raise rg.RgFehler("Kein Zugriff.")
    con = _verbinden()
    try:
        rid = _p(query, "id")
        if not rid.isdigit():
            raise rg.RgFehler("Rechnung nicht gefunden.")
        return rg.dokument(con, _uid(), int(rid))
    finally:
        con.close()


# ================================================================== Preisauswirkungen

def seite_auswirkungen(h, query):
    if not _darf(h, KALK_RECHTE):
        return _kein_zugriff()
    uid = _uid()
    con = _verbinden()
    try:
        offen = kalk.auswirkungen(con, uid, "offen")
        erledigt = con.execute("SELECT * FROM kalk_auswirkungen WHERE unternehmen_id=? AND status IN ('uebernommen','gesehen') ORDER BY id DESC LIMIT 20", (uid,)).fetchall()
        namen = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM rezepte WHERE unternehmen_id=?", (uid,))}
        karten = []
        for a in offen:
            name = namen.get(a["rezept_id"], "Rezept")
            direkt = a["ausgeloest_artikel"] or "Unterrezept"
            warn = (f'<p style="color:var(--st-fehler-fg)"><b>⚠ Unter dem gewünschten Faktor {_zahl(a["ziel_faktor"], 2) if a["ziel_faktor"] else ""}</b></p>'
                    if a["unter_ziel"] else "")
            vk = con.execute("SELECT verkaufspreis FROM rezepte WHERE id=? AND unternehmen_id=?", (a["rezept_id"], uid)).fetchone()
            # Gezeigt wird immer der heutige Stand (nicht der des Auslösezeitpunkts); die Kennung hält fest, worauf der Vorschlag beruht
            heute = kalk.rechnen(con, uid, a["rezept_id"], kalk._EINSTELLUNGEN["holen"]())
            if heute is not None:
                a = dict(a)
                a.update(neu_wareneinsatz=heute["wareneinsatz"], neu_faktor=heute["ist_faktor"], neu_empfohlen=heute["empfohlen_brutto"])
            kennung = kalk.vorschlag_kennung(con, uid, a["rezept_id"], heute)
            karten.append(f"""
            <section class="vw-karte"{sb.zeile("auswirkungen", a["id"], kennung)}>
              <div class="vw-karte-kopf"><h3><a href="/admin/kalkulation/rezept?id={a['rezept_id']}">{esc(name)}</a></h3><span class="vw-klein">ausgelöst durch {esc(direkt)} · {_datum(a['erzeugt'])}</span></div>
              {warn}
              <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th></th><th class="zahl">Warenkosten (netto)</th><th class="zahl">Faktor</th><th class="zahl">Empfohlener Verkaufspreis (brutto)</th></tr>
                <tr><td>vorher</td><td class="zahl">{_geld(a['alt_wareneinsatz'])}</td><td class="zahl">{_zahl(a['alt_faktor'])}</td><td class="zahl">{_geld(a['alt_empfohlen'])}</td></tr>
                <tr><td><b>jetzt</b></td><td class="zahl"><b>{_geld(a['neu_wareneinsatz'])}</b></td><td class="zahl"><b>{_zahl(a['neu_faktor'])}</b></td><td class="zahl"><b>{_geld(a['neu_empfohlen'])}</b></td></tr></table></div>
              <p class="vw-klein">Aktueller Verkaufspreis: <b>{_geld(vk['verkaufspreis']) if vk else '–'}</b> (bleibt unverändert, bis Sie ihn übernehmen).</p>
              <div class="vw-knopfreihe">
                <form method="post" action="/admin/kalkulation/auswirkungen/aktion" class="vw-inline-form" data-vw-confirm="Verkaufspreis von „{esc(name)}“ auf {_geld(a['neu_empfohlen'])} ändern?">
                  <input type="hidden" name="aktion" value="uebernehmen"><input type="hidden" name="id" value="{a['id']}"><input type="hidden" name="kennung" value="{kennung}">
                  <label class="vw-klein"><input type="checkbox" name="shop_mit" value="1"> auch im verknüpften Shop-Produkt (nur dort, nicht auf der Website)</label>
                  <button class="primary" type="submit">Empfohlenen Preis übernehmen</button></form>
                <form method="post" action="/admin/kalkulation/auswirkungen/aktion" class="vw-inline-form"><input type="hidden" name="aktion" value="gesehen"><input type="hidden" name="id" value="{a['id']}">
                  <button class="button" type="submit">Zur Kenntnis genommen</button></form>
              </div>
            </section>""")
        verlauf = "".join(f'<tr><td>{_datum(e["entschieden_am"])}</td><td>{esc(namen.get(e["rezept_id"], ""))}</td><td>{esc("Preis übernommen" if e["status"] == "uebernommen" else "zur Kenntnis genommen")}</td><td>{esc(e["entschieden_von"])}</td></tr>' for e in erledigt)
        letzte = ""
        if verlauf:
            letzte = f'<details class="vw-aufklapp"><summary>Zuletzt erledigt</summary><div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Datum</th><th>Rezept</th><th>Entscheidung</th><th>Von</th></tr>{verlauf}</table></div></details>'
        historie = kalk.vk_historie(con, uid, None, 15)
        hist_zeilen = "".join(f'<tr><td>{_datum(x["zeit"])}</td><td>{esc(namen.get(x["rezept_id"], ""))}</td><td class="zahl">{_geld(x["alt_brutto"])} → <b>{_geld(x["neu_brutto"])}</b></td>'
                              f'<td>{esc(x["benutzer"])}</td><td>{esc(x["grund"] or "")}{" · Shop: " + _geld(x["shop_neu_cent"] / 100) if x["shop_neu_cent"] is not None else ""}</td></tr>' for x in historie)
        hist = (f'<section class="vw-karte"><h3>Änderungen der Verkaufspreise</h3><div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Datum</th><th>Rezept</th><th class="zahl">Preis</th><th>Von</th><th>Grund</th></tr>{hist_zeilen}</table></div></section>'
                if hist_zeilen else "")
    finally:
        con.close()
    leer = '<p class="vw-leer">Keine offenen Preisänderungen. Sobald sich ein Einkaufspreis ändert, erscheint hier, welche Rezepte betroffen sind.</p>' if not karten else ""
    return (f'{_meld(query)}{vrez.kopf("Preisänderungen", "Welche Rezepte durch geänderte Einkaufspreise teurer oder billiger geworden sind – Verkaufspreise ändern sich nie von selbst.", aktiv="auswirkungen")}'
            f'{leer}<div class="vw-raster-2">{"".join(karten)}</div>{sb.leiste(h, "auswirkungen")}{letzte}{hist}')


SEITEN = {"/admin/rechnungen": seite_rechnungen, "/admin/rechnungen/ansicht": seite_rechnung, "/admin/kalkulation/auswirkungen": seite_auswirkungen}
TITEL = {"/admin/rechnungen": "Lieferantenpreise", "/admin/rechnungen/ansicht": "Rechnung", "/admin/kalkulation/auswirkungen": "Preisänderungen"}
DOKUMENTE = {"/admin/rechnungen/dokument"}
AKTIONEN = {"/admin/rechnungen/aktion", "/admin/kalkulation/auswirkungen/aktion"}


def rechte_fuer(path):
    """Alle Rechte, die für diese Adresse gleichzeitig nötig sind (leer = nicht von AP09)."""
    if path.startswith("/admin/rechnungen"):
        return list(RECHNUNG_RECHTE)
    if path.startswith("/admin/kalkulation/auswirkungen"):
        return list(KALK_RECHTE)
    if path.startswith("/admin/kalkulation") or path.startswith("/admin/rezepte"):
        return list(KALK_RECHTE)
    if path.startswith("/admin/inventur"):
        return ["inventur.verwalten"]
    return []


# ================================================================== Aktionen

def _lesetext(vorab):
    """Der gelesene Text einer Rechnung (bei E-Rechnungen das XML) – nur um Adressen des Lieferanten darin zu finden."""
    gelesen, _kopf_, _pos, text = vorab
    return text or (gelesen["xml"].decode("utf-8", "replace") if gelesen.get("xml") else "")


def _originaltext(con, uid, rid):
    try:
        return _lesetext(rg.vorlesen(*rg.dokument(con, uid, rid)))
    except (rg.RgFehler, OSError):
        return ""


def _gebinde_uebernehmen(con, uid, pid, form, wer):
    """Gebindegröße aus demselben Formular, falls sie geändert oder ergänzt wurde."""
    p = rg.position(con, uid, pid)
    neu = {k: _w(form, k) for k in ("packung_menge", "packung_einheit") if _w(form, k)}
    if p and any(neu[k] != str(p[k] or "") for k in neu):
        rg.korrigieren(con, uid, pid, neu, wer)


def _ziel_rechnung(rid):
    return f"/admin/rechnungen/ansicht?id={rid}" if rid else "/admin/rechnungen"


def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    if path == "/admin/kalkulation/auswirkungen/aktion":
        return _aktion_auswirkung(h, form, wer)
    if not _darf(h, RECHNUNG_RECHTE):
        return ("/admin", "", "Dafür fehlt die Berechtigung.")
    art = _w(form, "aktion")
    rid = _w(form, "rechnung")
    rid = int(rid) if rid.isdigit() else 0
    pid = _w(form, "position")
    pid = int(pid) if pid.isdigit() else 0
    uid = _uid()
    con = _verbinden()
    ziel = _ziel_rechnung(rid)
    try:
        if art == "hochladen":
            dateien = list((getattr(form, "alle", None) or {}).get("datei") or [form.get("datei")])
            dateien = [d for d in dateien if d is not None and hasattr(d, "content") and d.content]
            if not dateien:
                return ("/admin/rechnungen", "", "Bitte eine Datei auswählen.")
            meldungen, letzte = [], 0
            for d in dateien[:20]:
                if len(d.content) > 15 * 1024 * 1024:
                    meldungen.append(f"{d.filename}: Datei ist zu groß (mehr als 15 MB).")
                    continue
                try:
                    name = os.path.basename(d.filename or "rechnung")
                    vorab = rg.vorlesen(d.content, name)              # vor der Transaktion: Lesen kann dauern
                    with dbk.transaktion(con):
                        nr, neu, text = rg.erfassen(con, uid, d.content, name, wer, vorab=vorab)
                        text += " " + lp.nach_upload(con, uid, nr, _lesetext(vorab))
                    letzte = nr
                    meldungen.append(text.strip())
                except rg.RgFehler as fehler:
                    meldungen.append(f"{os.path.basename(d.filename or 'Datei')}: {fehler}")
            if not letzte:
                return ("/admin/rechnungen", "", " ".join(meldungen)[:600])
            return (_ziel_rechnung(letzte) if len(dateien) == 1 else "/admin/rechnungen", " ".join(meldungen)[:600], "")
        if art == "mail_abrufen":
            passt = lp.absender_filter(con, uid)
            if passt is None:
                return ("/admin/rechnungen", "", "Es steht noch kein Lieferant auf der Liste. Bitte zuerst eine Rechnung von Hand hochladen.")
            try:
                postfach, konto, _ = H["postfach"]("rechnungen_abruf")
            except mab.Fehler as fehler:
                return ("/admin/rechnungen", "", str(fehler))
            seit = (datetime.now() - timedelta(days=lp.RUECKBLICK_TAGE)).date()
            neu, doppelt = mab.abrufen(postfach, konto, "buchhaltung", seit, nur_absender=passt)
            n, schon, keine, fehler = rg.aus_mails(con, uid, wer, einzeln=True, absender_filter=passt)   # jede Datei kurz für sich, Datenbank bleibt frei
            gefragt = len(lp.fragen(con, uid))
            return ("/admin/rechnungen", f"{neu} neue Mails Ihrer Lieferanten geholt, {n} neue Rechnung(en) gelesen. "
                    + (f"{gefragt} Preis(e) warten auf Ihre Antwort." if gefragt else "Keine Preisänderung gefunden."), "")
        with dbk.transaktion(con):
            if art in ("preis_ja", "preis_nein"):
                return ("/admin/rechnungen", lp.beantworten(con, uid, pid, art == "preis_ja", wer, preis=_w(form, "preis"), bestaetigt=_w(form, "bestaetigt") == "1"), "")
            if art in ("lieferant_abruf", "lieferant_absender"):
                lid = _w(form, "lieferant")
                an, absender = (_w(form, "an") == "1", None) if art == "lieferant_abruf" else (None, _w(form, "absender"))
                name = lp.einstellen(con, uid, int(lid) if lid.isdigit() else 0, an=an, absender=absender)
                return ("/admin/rechnungen", f"{name}: " + ("Absender gespeichert." if an is None else ("Rechnungen werden wieder gesucht." if an else "Es wird nicht mehr nach Rechnungen gesucht.")), "")
            if art == "lieferant":
                wahl, neuer = _w(form, "lieferant"), _w(form, "lieferant_neu")
                if wahl.isdigit():
                    lid = int(wahl)
                elif stam.schluessel(neuer):
                    lid = stam.lieferant_holen(con, uid, neuer[:120])["id"]
                else:
                    return (ziel, "", "Bitte einen Lieferanten wählen oder den Firmennamen eintragen.")
                rg.lieferant_festlegen(con, uid, rid, lid, wer)
                r = rg.rechnung(con, uid, rid)
                dazu = lp.nach_upload(con, uid, rid, _originaltext(con, uid, rid)) if r["quelle"] == "upload" else ""
                return (ziel, ("Lieferant festgelegt, die Artikel wurden verglichen. " + dazu).strip(), "")
            if art == "kopf":
                rg.kopf_korrigieren(con, uid, rid, _w(form, "nummer"), _w(form, "datum"), wer)
                return (ziel, "Gespeichert.", "")
            if art == "zuordnen":
                wahl = _w(form, "ziel")
                sorte, _, nummer = wahl.partition(":")
                if not nummer.isdigit():
                    return (ziel, "", "Bitte einen Artikel wählen.")
                _gebinde_uebernehmen(con, uid, pid, form, wer)
                if sorte == "bezug":
                    q = con.execute("SELECT product_id FROM produkt_haendler WHERE id=? AND unternehmen_id=?", (int(nummer), uid)).fetchone()
                    if not q:
                        return (ziel, "", "Diese Bezugszeile gibt es nicht.")
                    rg.zuordnen(con, uid, pid, q["product_id"], int(nummer), wer)
                    try:
                        with rg._Savepoint(con):          # die Zuordnung bleibt, auch wenn der Preis erst bestätigt werden muss
                            rg.uebernehmen(con, uid, pid, wer)
                    except rg.RgFehler as fehler:
                        return (ziel, f"Zugeordnet. Der Preis ist noch nicht übernommen: {fehler}", "")
                else:
                    rg.neue_bezugsquelle(con, uid, pid, int(nummer), wer)
                    rg.uebernehmen(con, uid, pid, wer)
                p = rg.position(con, uid, pid)
                return (ziel, "Zugeordnet und Preis übernommen." + lp.rezept_meldung(con, uid, p["product_id"], p["bezug_id"]), "")
            if art == "neuer_artikel":
                _gebinde_uebernehmen(con, uid, pid, form, wer)
                p = rg.neuer_artikel(con, uid, pid, _w(form, "name"), _w(form, "kategorie"), wer)
                if _w(form, "bestellbar") == "1":
                    con.execute("UPDATE products SET visible_to=? WHERE id=? AND unternehmen_id=?", (H["fuer_alle"], p["product_id"], uid))
                rg.uebernehmen(con, uid, pid, wer)
                return (ziel, f"Artikel „{_w(form, 'name')}“ angelegt und Preis übernommen. Er steht jetzt für Rezepte und Inventur bereit"
                        + (" und kann von den Standorten bestellt werden." if _w(form, "bestellbar") == "1" else "."), "")
            if art == "korrigieren":
                felder = {k: _w(form, k) for k in ("packung_menge", "packung_einheit", "menge", "gesamt") if k in form}
                rg.korrigieren(con, uid, pid, felder, wer)
                return (ziel, "Werte korrigiert und neu bewertet.", "")
            if art == "ignorieren":
                rg.ignorieren(con, uid, pid, wer)
                return (ziel, "Der Preis wird nicht übernommen.", "")
            if art == "wieder_oeffnen":
                rg.wieder_oeffnen(con, uid, pid, wer)
                return (ziel, "Position wieder geöffnet.", "")
            if art == "uebernehmen":
                text = rg.uebernehmen(con, uid, pid, wer, trotzdem=_w(form, "trotzdem") == "1")
                p = rg.position(con, uid, pid)
                return (ziel, text + lp.rezept_meldung(con, uid, p["product_id"], p["bezug_id"]), "")
            if art == "sammel":
                ids = list((getattr(form, "alle", None) or {}).get("pos") or [])
                ids = [int(i) for i in ids if str(i).isdigit()]
                if not ids:
                    return (ziel, "", "Bitte Positionen anhaken.")
                ok, nein = rg.sammel_uebernehmen(con, uid, ids, wer)
                text = f"{ok} Preis(e) übernommen."
                if nein:
                    text += f" {len(nein)} nicht übernommen: " + "; ".join(str(g) for _, g in nein[:3])
                return (ziel, text, "")
    except rg.RgFehler as fehler:
        return (ziel, "", str(fehler))
    except kalk.KalkFehler as fehler:
        return (ziel, "", str(fehler))
    finally:
        con.close()
    return (ziel, "", "Unbekannte Aktion.")


def _aktion_auswirkung(h, form, wer):
    if not _darf(h, KALK_RECHTE):
        return ("/admin", "", "Dafür fehlt die Berechtigung.")
    aid = _w(form, "id")
    ziel = "/admin/kalkulation/auswirkungen"
    if not aid.isdigit():
        return (ziel, "", "Meldung nicht gefunden.")
    uid = _uid()
    con = _verbinden()
    try:
        with dbk.transaktion(con):
            a = con.execute("SELECT * FROM kalk_auswirkungen WHERE id=? AND unternehmen_id=? AND status='offen'", (int(aid), uid)).fetchone()
            if not a:
                return (ziel, "", "Diese Meldung ist schon erledigt.")
            if _w(form, "aktion") == "uebernehmen":
                heute = kalk.rechnen(con, uid, a["rezept_id"], kalk._EINSTELLUNGEN["holen"]())
                if heute is None or heute["empfohlen_brutto"] is None:
                    return (ziel, "", "Es gibt keinen empfohlenen Preis, weil die Kalkulation unvollständig ist.")
                kalk.preis_uebernehmen(con, uid, a["rezept_id"], heute["empfohlen_brutto"], wer, auswirkung_id=a["id"], grund="Empfehlung nach Preisänderung",
                                       shop_mit=_w(form, "shop_mit") == "1", kennung=_w(form, "kennung"))
                return (ziel, "Verkaufspreis übernommen und in der Änderungshistorie festgehalten.", "")
            kalk.auswirkung_erledigen(con, uid, a["id"], wer, "gesehen")
            return (ziel, "Zur Kenntnis genommen. Der Verkaufspreis bleibt unverändert.", "")
    except kalk.KalkFehler as fehler:        # auch KalkVeraltet: nichts wurde übernommen, die Seite zeigt die neuen Werte
        return (ziel, "", str(fehler))
    finally:
        con.close()


def karte_dashboard(h):
    """Startseite: offene Prüfungen und Produkte unter dem Wunschfaktor."""
    teile = []
    if _darf(h, KALK_RECHTE) or _darf(h, RECHNUNG_RECHTE):
        con = _verbinden()
        try:
            uid = _uid()
            if _darf(h, KALK_RECHTE):
                k = kalk.kennzahlen(con, uid)
                teile.append(("Rezepte unter dem Wunschfaktor", k["unter_ziel"], "/admin/kalkulation/auswirkungen", k["unter_ziel"] > 0))
                teile.append(("Rezepte mit neuen Kosten", k["offene_auswirkungen"], "/admin/kalkulation/auswirkungen", False))
                teile.append(("Rezepte mit fehlenden Preisen", k["unvollstaendig"], "/admin/rezepte", False))
            if _darf(h, RECHNUNG_RECHTE):
                teile.append(("Neue Lieferantenpreise", len(lp.fragen(con, uid)), "/admin/rechnungen", False))
        finally:
            con.close()
    if not teile:
        return ""
    li = "".join(f'<li><a href="{z}"><b class="{"pr-rotzahl" if rot and n else ""}">{n}</b> {esc(t)}</a></li>' for t, n, z, rot in teile)
    return (f'<section class="vw-karte"><h3>Rezepte und Lieferantenpreise</h3><ul class="pr-karte">{li}</ul>'
            '<a class="button primary" href="/admin/rechnungen">Lieferantenpreise</a> <a class="button" href="/admin/rezepte">Rezepte</a></section>')
