#!/usr/bin/env python3
"""AP09 – Seiten der Verwaltung: Lieferantenrechnungen und Preisauswirkungen auf Rezepte.

* ``/admin/rechnungen`` (Recht ``buchhaltung.verwalten`` und ``einkaufspreise.sehen``): hochladen, Postfach abrufen, prüfen, Preise bestätigen.
* ``/admin/kalkulation/auswirkungen`` (Recht ``kalkulation.verwalten`` und ``einkaufspreise.sehen``): welche Rezepte durch eine Preisänderung teurer
  oder billiger wurden, mit Vorschlag für den Verkaufspreis. Verkaufspreise ändern sich nie von selbst.

Alle Texte aus Rechnungen werden maskiert ausgegeben. Preise sehen nur Benutzer mit dem Recht ``einkaufspreise.sehen``.
"""
import suchhilfe as such
import html
import json
import os

import datenbank as dbk
import kalkulation as kalk
import mailbasis as mab
import rechnungen as rg
import sammelbearbeitung as sb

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


REITER = [("rechnungen", "Rechnungen", "/admin/rechnungen"), ("offen", "Zu prüfen", "/admin/rechnungen?ansicht=offen"),
          ("auswirkungen", "Preisauswirkungen", "/admin/kalkulation/auswirkungen")]


def _kopf(titel, unter, aktiv, aktionen=""):
    return H["admin_kopf"](titel, unter, aktionen, reiter=REITER, aktiv=aktiv)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _marke(text, art="grau"):
    farbe = {"gruen": "var(--st-ok-fg)", "rot": "var(--st-fehler-fg)", "honig": "var(--op-muted)", "grau": "#555"}.get(art, "#555")
    return f'<span class="vw-marke {esc(art)}" style="color:{farbe}">{esc(text)}</span>'


STATUS_TEXT = {"neu": ("neu", "honig"), "offen": ("zu prüfen", "honig"), "teilweise": ("teilweise erledigt", "honig"), "erledigt": ("erledigt", "gruen")}
POS_STATUS = {"offen": ("zu prüfen", "honig"), "bereit": ("bereit", "gruen"), "uebernommen": ("übernommen", "gruen"), "ignoriert": ("ignoriert", "grau")}
ZUVERLAESSIG = {"hoch": "sicher gelesen", "mittel": "gelesen – bitte prüfen", "niedrig": "unsicher – bitte genau prüfen"}


def _verbinden():
    return H["db"]()


def rechnungen_aus_mails(uid, wer="Automatischer Mailabruf"):
    """Für den automatischen Mailabruf: neu geholte Anhänge im Bereich Buchhaltung auf Rechnungen prüfen. -> Anzahl neuer Rechnungen"""
    con = _verbinden()
    try:
        # jede Datei einzeln und kurz (nie die ganze Datenbank minutenlang sperren); höchstens 25 je Lauf, der Rest im nächsten
        n, _, _, _ = rg.aus_mails(con, int(uid), wer, grenze=25, einzeln=True)
        return n
    finally:
        con.close()


# ================================================================== Liste

def seite_rechnungen(h, query):
    if not _darf(h, RECHNUNG_RECHTE):
        return _kein_zugriff()
    uid = _uid()
    con = _verbinden()
    try:
        kz = rg.kennzahlen(con, uid)
        ansicht = _p(query, "ansicht")
        liste = rg.rechnungen(con, uid, None if ansicht != "offen" else None)
        if ansicht == "offen":
            liste = [r for r in liste if r["status"] in ("neu", "offen", "teilweise")]
        zeilen = []
        for r in liste:
            offen = con.execute("SELECT COUNT(*) FROM rg_positionen WHERE rechnung_id=? AND unternehmen_id=? AND art='artikel' AND status IN ('offen','bereit')",
                                (r["id"], uid)).fetchone()[0]
            text, art = STATUS_TEXT.get(r["status"], (r["status"], "grau"))
            zeilen.append(f'<tr><td><a href="/admin/rechnungen/ansicht?id={r["id"]}"><b>{esc(r["rechnungsnummer"] or "ohne Nummer")}</b></a></td>'
                          f'<td>{esc(r["lieferant_name"] or "Lieferant unbekannt")}</td><td>{_datum(r["rechnungsdatum"])}</td>'
                          f'<td>{"E-Rechnung" if r["verfahren"] == "xml" else ("Scan" if r["verfahren"] == "ocr" else "PDF")} · {esc(ZUVERLAESSIG.get(r["zuverlaessigkeit"], ""))}</td>'
                          f'<td>{"Postfach" if r["quelle"] == "mail" else "Upload"}</td>'
                          f'<td class="zahl">{offen}</td><td>{_marke(text, art)}</td></tr>')
        tabelle = ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Rechnung</th><th>Lieferant</th><th>Datum</th><th>Erkennung</th><th>Eingang</th>'
                   '<th class="zahl">Zu prüfen</th><th>Stand</th></tr>' + "".join(zeilen) + '</table></div>') if zeilen else '<p class="vw-leer">Noch keine Rechnung. Lade oben eine PDF- oder XML-Rechnung hoch.</p>'
    finally:
        con.close()
    upload = ('<section class="vw-karte"><h3>Rechnung hochladen</h3>'
              '<form method="post" action="/admin/rechnungen/aktion" enctype="multipart/form-data" class="vw-formular">'
              '<input type="hidden" name="aktion" value="hochladen">'
              '<label>PDF- oder XML-Rechnung (mehrere möglich)<input type="file" name="datei" accept=".pdf,.xml,application/pdf,text/xml" multiple required></label>'
              '<div class="vw-knopfreihe"><button class="primary" type="submit">Hochladen und lesen</button></div>'
              '<p class="vw-klein">Die Rechnung wird nur gelesen. Kein Preis ändert sich, bevor Sie ihn unten ausdrücklich übernehmen. '
              'Dieselbe Datei wird nie doppelt gespeichert.</p></form></section>')
    postfach = ('<section class="vw-karte"><h3>Postfach</h3><form method="post" action="/admin/rechnungen/aktion">'
                '<input type="hidden" name="aktion" value="mail_abrufen"><button class="button" type="submit">Rechnungen aus dem Postfach holen</button></form>'
                '<p class="vw-klein">Holt neue Mails ins gemeinsame Dokumentarchiv und liest PDF- und XML-Anhänge. Es wird nichts gesendet oder beantwortet.</p></section>')
    kennzahlen = (f'<p class="vw-klein"><b>{kz["offene_positionen"]}</b> Positionen aus <b>{kz["rechnungen_offen"]}</b> Rechnungen warten auf Ihre Prüfung.</p>')
    body = (f'{_meld(query)}{_kopf("Lieferantenrechnungen", "Einkaufspreise aus Rechnungen prüfen und bewusst übernehmen.", "offen" if _p(query, "ansicht") == "offen" else "rechnungen")}'
            f'<div class="vw-raster-3">{upload}{postfach}</div>{kennzahlen}{tabelle}')
    return body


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
    konf = _marke(f"{sicher} %", "gruen" if sicher >= 90 else ("honig" if sicher >= 60 else "rot")) + (f'<br><small>{esc(p["match_grund"])}</small>' if p["match_grund"] else "")
    warn_html = "".join(f'<div class="vw-klein" style="color:var(--st-fehler-fg)">⚠ {esc(w)}</div>' for w in warn)
    nr = p["id"]
    aktionen = ""
    if p["art"] != "artikel":
        aktionen = '<span class="vw-klein">kein Artikelpreis</span>'
    elif p["status"] == "uebernommen":
        aktionen = f'<span class="vw-klein">am {_datum(p["entschieden_am"])} von {esc(p["entschieden_von"])}</span>'
    elif p["status"] == "ignoriert":
        aktionen = (f'<form method="post" action="/admin/rechnungen/aktion" class="vw-inline-form"><input type="hidden" name="aktion" value="wieder_oeffnen">'
                    f'<input type="hidden" name="rechnung" value="{r["id"]}"><input type="hidden" name="position" value="{nr}"><button class="button" type="submit">Wieder öffnen</button></form>')
    else:
        uebernehmen = ""
        if p["status"] == "bereit":
            uebernehmen = (f'<form method="post" action="/admin/rechnungen/aktion" class="vw-inline-form"><input type="hidden" name="aktion" value="uebernehmen">'
                           f'<input type="hidden" name="rechnung" value="{r["id"]}"><input type="hidden" name="position" value="{nr}">'
                           f'<button class="primary" type="submit">Preis übernehmen</button>'
                           f'<label class="vw-klein"><input type="checkbox" name="trotzdem" value="1"> auch wenn die Rechnung älter ist oder der Preis stark abweicht</label></form>')
        aktionen = (uebernehmen +
                    f'<details class="vw-aufklapp"><summary>Zuordnen / ändern</summary>'
                    f'<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="zuordnen">'
                    f'<input type="hidden" name="rechnung" value="{r["id"]}"><input type="hidden" name="position" value="{nr}">'
                    f'<label>Artikel<select name="ziel">{zuordnung_optionen}</select></label><button class="button" type="submit">Zuordnen</button></form>'
                    f'<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="neuer_artikel">'
                    f'<input type="hidden" name="rechnung" value="{r["id"]}"><input type="hidden" name="position" value="{nr}">'
                    f'<label>Neuer Artikel<input name="name" maxlength="120" value="{esc(p["beschreibung"])}"></label><button class="button" type="submit">Neu anlegen</button></form>'
                    f'<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="korrigieren">'
                    f'<input type="hidden" name="rechnung" value="{r["id"]}"><input type="hidden" name="position" value="{nr}">'
                    f'<div class="vw-zwei"><label>Gebindegröße<input name="packung_menge" inputmode="decimal" value="{esc(p["packung_menge"] or "")}"></label>'
                    f'<label>Einheit<input name="packung_einheit" value="{esc(p["packung_einheit"] or "")}" placeholder="kg, l, Stück"></label></div>'
                    f'<div class="vw-zwei"><label>Menge<input name="menge" inputmode="decimal" value="{esc(p["menge"] or "")}"></label>'
                    f'<label>Netto gesamt<input name="gesamt" inputmode="decimal" value="{esc(p["gesamt_netto"] or "")}"></label></div>'
                    f'<button class="button" type="submit">Werte korrigieren</button></form>'
                    f'<form method="post" action="/admin/rechnungen/aktion" class="vw-inline-form"><input type="hidden" name="aktion" value="ignorieren">'
                    f'<input type="hidden" name="rechnung" value="{r["id"]}"><input type="hidden" name="position" value="{nr}"><button class="danger" type="submit">Position ignorieren</button></form>'
                    f'</details>')
    haken = (f'<input type="checkbox" form="sammel" name="pos" value="{nr}" aria-label="Position {nr} auswählen">' if p["status"] == "bereit" and p["art"] == "artikel" else "")
    rabatt = f' · −{_zahl(p["rabatt_prozent"])} %' if p["rabatt_prozent"] not in (None, "", "0") else ""
    return (f'<tr><td>{haken}</td><td>{p["nr"]}</td><td>{esc(p["artikelnr"] or "–")}</td><td>{esc(p["beschreibung"])}{warn_html}</td>'
            f'<td>{packung}</td><td class="zahl">{esc(p["menge"] or "")} {esc(p["einheit"])}</td>'
            f'<td class="zahl">{_geld(p["einzel_netto"])}{rabatt}<br><small>netto gesamt {_geld(p["gesamt_netto"])}</small></td>'
            f'<td>{produkt}</td><td class="zahl">{_preis_zelle(p)}<br><small>{_je_basis(p)}</small></td><td>{konf}</td><td>{_marke(status, art)}</td><td>{aktionen}</td></tr>')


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
        zeilen = "".join(_position_html(con, uid, r, p, optionen) for p in pos)
        lieferanten = con.execute("SELECT id, name FROM stamm_lieferanten WHERE unternehmen_id=? ORDER BY name COLLATE NOCASE", (uid,)).fetchall()
        lief_form = ""
        if not r["lieferant_id"]:
            lief_form = ('<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="lieferant">'
                         f'<input type="hidden" name="rechnung" value="{r["id"]}"><p class="vw-klein" style="color:var(--st-fehler-fg)">⚠ Der Lieferant wurde nicht eindeutig erkannt'
                         f'{" (gelesen: " + esc(r["lieferant_name"]) + ")" if r["lieferant_name"] else ""}. Bitte wählen:</p>'
                         '<label>Lieferant<select name="lieferant" required><option value="">wählen …</option>'
                         + "".join(f'<option value="{l["id"]}">{esc(l["name"])}</option>' for l in lieferanten) + '</select></label><button class="primary" type="submit">Festlegen</button></form>')
        text, art = STATUS_TEXT.get(r["status"], (r["status"], "grau"))
        hinweis = f'<p class="vw-klein" style="color:var(--op-muted)">{esc(r["hinweis"])}</p>' if r["hinweis"] else ""
        kopf_form = ('<details class="vw-aufklapp"><summary>Rechnungsnummer oder Datum korrigieren</summary>'
                     '<form method="post" action="/admin/rechnungen/aktion" class="vw-formular"><input type="hidden" name="aktion" value="kopf">'
                     f'<input type="hidden" name="rechnung" value="{r["id"]}">'
                     f'<div class="vw-zwei"><label>Rechnungsnummer<input name="nummer" maxlength="60" value="{esc(r["rechnungsnummer"])}"></label>'
                     f'<label>Datum (TT.MM.JJJJ)<input name="datum" value="{esc(_datum(r["rechnungsdatum"]))}"></label></div>'
                     '<button class="button" type="submit">Speichern</button></form></details>')
        sammel = ('<form id="sammel" method="post" action="/admin/rechnungen/aktion"><input type="hidden" name="aktion" value="sammel">'
                  f'<input type="hidden" name="rechnung" value="{r["id"]}">'
                  '<button class="primary" type="submit" data-vw-confirm="Alle angehakten Preise jetzt als neuen Einkaufspreis übernehmen?">Angehakte Preise übernehmen</button> '
                  '<span class="vw-klein">Nur eindeutige Positionen („bereit“) können angehakt werden. Jede wird einzeln streng geprüft.</span></form>')
        tabelle = (f'<div class="vw-tabelle-wrap"><table class="vw-tabelle inv-tabelle"><tr><th></th><th>Pos.</th><th>Art.-Nr.</th><th>Bezeichnung</th><th>Packung</th><th class="zahl">Menge</th>'
                   f'<th class="zahl">Einzelpreis netto</th><th>Artikel</th><th class="zahl">Preis je Gebinde: alt → neu</th><th>Sicherheit</th><th>Stand</th><th>Aktion</th></tr>'
                   f'{zeilen}</table></div>') if pos else '<p class="vw-leer">In dieser Rechnung wurden keine Positionen erkannt. Bitte die Originaldatei prüfen.</p>'
        aktionen = (f'<a class="button" href="/admin/rechnungen">‹ Alle Rechnungen</a>'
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
    return (f'{_meld(query)}{_kopf("Preisauswirkungen", "Welche Rezepte durch geänderte Einkaufspreise teurer oder billiger geworden sind – Verkaufspreise ändern sich nie von selbst.", "auswirkungen")}'
            f'{leer}<div class="vw-raster-2">{"".join(karten)}</div>{sb.leiste(h, "auswirkungen")}{letzte}{hist}')


SEITEN = {"/admin/rechnungen": seite_rechnungen, "/admin/rechnungen/ansicht": seite_rechnung, "/admin/kalkulation/auswirkungen": seite_auswirkungen}
TITEL = {"/admin/rechnungen": "Rechnungen", "/admin/rechnungen/ansicht": "Rechnung", "/admin/kalkulation/auswirkungen": "Preisauswirkungen"}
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
                    with dbk.transaktion(con):
                        nr, neu, text = rg.erfassen(con, uid, d.content, os.path.basename(d.filename or "rechnung"), wer)
                    letzte = nr
                    meldungen.append(text)
                except rg.RgFehler as fehler:
                    meldungen.append(f"{os.path.basename(d.filename or 'Datei')}: {fehler}")
            return (_ziel_rechnung(letzte) if len(dateien) == 1 and letzte else "/admin/rechnungen", " ".join(meldungen)[:600], "")
        if art == "mail_abrufen":
            try:
                postfach, konto, _ = H["postfach"]("rechnungen_abruf")
            except mab.Fehler as fehler:
                return ("/admin/rechnungen", "", str(fehler))
            neu, doppelt = mab.abrufen(postfach, konto, "buchhaltung")
            n, schon, keine, fehler = rg.aus_mails(con, uid, wer, einzeln=True)   # jede Datei kurz für sich, Datenbank bleibt frei
            return ("/admin/rechnungen", f"{neu} neue Mails abgerufen. {n} neue Rechnung(en) erkannt, {schon} schon bekannt, {keine} Anhang/Anhänge ohne Rechnung.", "")
        with dbk.transaktion(con):
            if art == "lieferant":
                rg.lieferant_festlegen(con, uid, rid, int(_w(form, "lieferant") or 0), wer)
                return (ziel, "Lieferant festgelegt, die Positionen wurden neu bewertet.", "")
            if art == "kopf":
                rg.kopf_korrigieren(con, uid, rid, _w(form, "nummer"), _w(form, "datum"), wer)
                return (ziel, "Gespeichert.", "")
            if art == "zuordnen":
                wahl = _w(form, "ziel")
                sorte, _, nummer = wahl.partition(":")
                if not nummer.isdigit():
                    return (ziel, "", "Bitte einen Artikel wählen.")
                if sorte == "bezug":
                    q = con.execute("SELECT product_id FROM produkt_haendler WHERE id=? AND unternehmen_id=?", (int(nummer), uid)).fetchone()
                    if not q:
                        return (ziel, "", "Diese Bezugszeile gibt es nicht.")
                    rg.zuordnen(con, uid, pid, q["product_id"], int(nummer), wer)
                else:
                    rg.neue_bezugsquelle(con, uid, pid, int(nummer), wer)
                return (ziel, "Zugeordnet. Bitte den neuen Preis unten prüfen.", "")
            if art == "neuer_artikel":
                rg.neuer_artikel(con, uid, pid, _w(form, "name"), "", wer)
                return (ziel, "Neuer Artikel angelegt. Der Preis wird erst beim Übernehmen eingetragen.", "")
            if art == "korrigieren":
                felder = {k: _w(form, k) for k in ("packung_menge", "packung_einheit", "menge", "gesamt") if k in form}
                rg.korrigieren(con, uid, pid, felder, wer)
                return (ziel, "Werte korrigiert und neu bewertet.", "")
            if art == "ignorieren":
                rg.ignorieren(con, uid, pid, wer)
                return (ziel, "Position wird ignoriert.", "")
            if art == "wieder_oeffnen":
                rg.wieder_oeffnen(con, uid, pid, wer)
                return (ziel, "Position wieder geöffnet.", "")
            if art == "uebernehmen":
                text = rg.uebernehmen(con, uid, pid, wer, trotzdem=_w(form, "trotzdem") == "1")
                return (ziel, text if isinstance(text, str) and text else "Preis übernommen. Betroffene Rezepte wurden neu berechnet.", "")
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
                teile.append(("Offene Preisänderungen", k["offene_auswirkungen"], "/admin/kalkulation/auswirkungen", False))
                teile.append(("Unvollständige Kalkulationen", k["unvollstaendig"], "/admin/kalkulation", False))
            if _darf(h, RECHNUNG_RECHTE):
                r = rg.kennzahlen(con, uid)
                teile.append(("Rechnungspositionen zu prüfen", r["offene_positionen"], "/admin/rechnungen?ansicht=offen", False))
        finally:
            con.close()
    if not teile:
        return ""
    li = "".join(f'<li><a href="{z}"><b class="{"pr-rotzahl" if rot and n else ""}">{n}</b> {esc(t)}</a></li>' for t, n, z, rot in teile)
    return (f'<section class="vw-karte"><h3>Kalkulation und Rechnungen</h3><ul class="pr-karte">{li}</ul>'
            '<a class="button primary" href="/admin/rechnungen">Rechnungen</a> <a class="button" href="/admin/kalkulation">Kalkulation</a></section>')
