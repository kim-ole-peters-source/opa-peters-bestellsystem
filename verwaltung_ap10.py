#!/usr/bin/env python3
"""AP10 – Seiten der Buchhaltung: Kontoauszüge, Bankbewegungen, Zuordnungsvorschläge, Fehlende Belege, Belegablage, Steuerberaterexport.

Alle Adressen unter ``/admin/buchhaltung`` verlangen das Recht ``buchhaltung.verwalten`` (kein anderes Recht ersetzt es) und das Unternehmen,
dem die Buchhaltung gehört. Das prüft ``gesperrt``/``rechte_fuer`` zentral vor jeder Seite, jedem Download und jeder Aktion.
Das ist Belegvorbereitung, keine Buchführung und keine Auswertung des Geschäfts.
"""
import html
import os
import re
from datetime import datetime

import belegabgleich as bga
import buchhaltung as bh

H = {}
RECHT = "buchhaltung.verwalten"
PRAEFIX = "/admin/buchhaltung"


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _w(form, name, standard=""):
    wert = form.get(name, standard)
    return str(wert if wert is not None and not hasattr(wert, "content") else standard).strip()


def euro(c):
    return bga.euro(c)


def _datum(iso):
    return bga.datum_de(iso)


def _marke(text, art="grau"):
    farbe = {"gruen": "var(--st-ok-fg)", "rot": "var(--st-fehler-fg)", "honig": "var(--op-muted)", "grau": "#555"}.get(art, "#555")
    return f'<span class="vw-marke {esc(art)}" style="color:{farbe};font-weight:600">{esc(text)}</span>'


# ---------------------------------------------------------------- Rechte und Mandant

def rechte_fuer(path):
    """Jede Adresse der Buchhaltung braucht genau dieses Recht (leer = nicht Buchhaltung)."""
    if path == PRAEFIX or path.startswith(PRAEFIX + "/"):
        return [RECHT]
    return []


def gesperrt(path, unternehmen_id):
    """Die Buchhaltung gehört genau einem Unternehmen; für jedes andere sind Seiten, Downloads, Exporte und Aktionen gesperrt."""
    if not (path == PRAEFIX or path.startswith(PRAEFIX + "/")):
        return False
    return not bga.mandant_passt(unternehmen_id)


def _kein_zugriff():
    return "<div class='error box narrow'><p>Für diesen Bereich fehlt die Berechtigung.</p><p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>"


# ---------------------------------------------------------------- Kopf, Auswahl

REITER = [
    ("uebersicht", "Übersicht", PRAEFIX),
    ("auszuege", "Kontoauszüge", PRAEFIX + "/auszuege"),
    ("bank", "Bankbewegungen", PRAEFIX + "/bank"),
    ("belege", "Belege", PRAEFIX + "/belege"),
    ("vorschlaege", "Zuordnungsvorschläge", PRAEFIX + "/vorschlaege"),
    ("fehlend", "Fehlende Belege", PRAEFIX + "/fehlend"),
    ("ablage", "Belegablage", PRAEFIX + "/ablage"),
    ("export", "Steuerberaterexport", PRAEFIX + "/export"),
    ("quellen", "Postfächer und Belegquellen", PRAEFIX + "/einstellungen"),
]


def _kopf(aktiv, unter=""):
    return H["admin_kopf"]("Buchhaltung", unter, "", reiter=REITER, aktiv=aktiv)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _monat_wahl(query):
    monat = _p(query, "monat")
    if re.match(r"^\d{4}-\d{2}$", monat):
        return monat
    con = bh.db()
    try:
        z = con.execute("SELECT MAX(substr(datum,1,7)) FROM buchungen").fetchone()[0]
    finally:
        con.close()
    return z or datetime.now().strftime("%Y-%m")


def _monate():
    con = bh.db()
    try:
        return [r[0] for r in con.execute("SELECT DISTINCT substr(datum,1,7) FROM buchungen WHERE datum != '' ORDER BY 1 DESC")]
    finally:
        con.close()


def _monat_auswahl(aktuell, ziel, extra=""):
    optionen = "".join(f'<option value="{esc(m)}"{" selected" if m == aktuell else ""}>{esc(m[5:])}/{esc(m[:4])}</option>' for m in (_monate() or [aktuell]))
    return (f'<form method="get" action="{esc(ziel)}" class="vw-inline-form"><label>Monat <select name="monat" onchange="this.form.submit()">{optionen}</select></label>{extra}'
            '<noscript><button class="button" type="submit">Anzeigen</button></noscript></form>')


def _zeilen(paare):
    return "<div style='margin:10px 0'>" + "".join(
        f"<div style='display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--op-border)'><span>{esc(t)}</span><span{' style=\"font-weight:700\"' if fett else ''}>{esc(w)}</span></div>"
        for t, w, fett in paare) + "</div>"


def _raster(*karten):
    return "<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;align-items:start'>" + "".join(karten) + "</div>"


def _balken(prozent):
    p = max(0, min(100, int(prozent)))
    return (f'<div role="progressbar" aria-valuenow="{p}" aria-valuemin="0" aria-valuemax="100" style="background:var(--op-border);border-radius:6px;height:14px;overflow:hidden">'
            f'<div style="width:{p}%;background:var(--st-ok-fg);height:14px"></div></div>')


ZUSTAND = {"zugeordnet": ("zugeordnet", "gruen"), "ohne_beleg": ("braucht keinen Beleg", "grau"), "unvollstaendig": ("teilweise belegt", "honig"),
           "vorschlag": ("Vorschlag prüfen", "honig"), "offen": ("Beleg fehlt", "rot")}


def _kontoliste(konto_id=None):
    con = bh.db()
    try:
        return con.execute("SELECT id, name, iban FROM konten ORDER BY name").fetchall()
    finally:
        con.close()


def _konto_select(name="konto_id", aktuell="", leer="alle Konten"):
    opt = f'<option value="">{esc(leer)}</option>' + "".join(
        f'<option value="{k["id"]}"{" selected" if str(k["id"]) == str(aktuell) else ""}>{esc(k["name"])}</option>' for k in _kontoliste())
    return f'<select name="{name}">{opt}</select>'


def _zeile_bewegung(z):
    bu = z["bu"]
    text, art = ZUSTAND[z["zustand"]]
    rest = f'<br><small>offen: {euro(z["rest"])}</small>' if z["zustand"] == "unvollstaendig" else ""
    klasse = f'<br><small>{esc(bga.KLASSEN.get(bu["klasse"], ""))}</small>' if z["zustand"] in ("vorschlag",) and bu["klasse"] else ""
    nr = f'<br><small>Re.-Nr. {esc(bu["rechnungsnr_erkannt"])}</small>' if bu["rechnungsnr_erkannt"] else ""
    return (f'<tr><td>{_datum(bu["datum"])}</td><td>{esc(bu["konto_name"] or "")}</td><td><a href="{PRAEFIX}/buchung?id={bu["id"]}"><b>{esc(bu["gegenpartei"] or "ohne Partner")}</b></a>'
            f'<br><small>{esc((bu["zweck"] or "")[:110])}</small>{nr}</td><td class="zahl">{euro(bu["betrag"])}</td><td>{_marke(text, art)}{rest}{klasse}</td></tr>')


def _tabelle_bewegungen(zeilen, leer="Keine Bewegungen gefunden."):
    if not zeilen:
        return f'<p class="vw-leer">{esc(leer)}</p>'
    return ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Datum</th><th>Konto</th><th>Zahlungspartner und Zweck</th><th class="zahl">Betrag</th><th>Stand</th></tr>'
            + "".join(_zeile_bewegung(z) for z in zeilen) + "</table></div>")


# ================================================================== Übersicht

def seite_uebersicht(h, query):
    monat = _monat_wahl(query)
    st = bga.monat_status(monat)
    z = st["zahlen"]
    art = {"in_bearbeitung": "grau", "belege_fehlen": "honig", "vollstaendig": "gruen", "uebergeben": "gruen"}[st["status"]]
    karte = (f'<section class="vw-karte"><h3>Monat {esc(monat[5:])}/{esc(monat[:4])} {_marke(st["text"], art)}</h3>{_balken(z["fortschritt"])}'
             f'<p class="vw-klein"><b>{z["fortschritt"]} %</b> der Bankbewegungen sind erledigt (zugeordnet oder bewusst ohne Beleg).</p>'
             f'{_zeilen([("Bankbewegungen", z["gesamt"], True), ("mit Beleg zugeordnet", z["zugeordnet"], False), ("brauchen keinen Beleg (mit Grund)", z["ohne_beleg"], False), ("teilweise belegt", z["unvollstaendig"], False), ("Vorschlag wartet auf Sie", z["vorschlag"], False), ("Beleg fehlt", z["offen"], False)])}'
             + (f'<p class="vw-klein" style="color:var(--st-fehler-fg)">{esc(st["hinweis"])}</p>' if st["hinweis"] else "")
             + f'<div class="vw-knopfreihe"><a class="button" href="{PRAEFIX}/fehlend?monat={esc(monat)}">Fehlende Belege ({z["fehlend"]})</a> '
             f'<a class="button" href="{PRAEFIX}/vorschlaege?monat={esc(monat)}">Vorschläge prüfen</a> <a class="button primary" href="{PRAEFIX}/export?monat={esc(monat)}">Steuerberaterexport</a></div></section>')
    con = bh.db()
    try:
        belege_neu = con.execute("SELECT COUNT(*) FROM belege WHERE status='neu'").fetchone()[0]
        offene_bel = con.execute("SELECT COUNT(*) FROM belege WHERE status IN ('neu','geprueft') AND art IN ('ER','GS') AND bar=0 AND dauer=0 AND id NOT IN (SELECT beleg_id FROM zuordnung)").fetchone()[0]
    finally:
        con.close()
    belege = (f'<section class="vw-karte"><h3>Belege</h3><p><b>{belege_neu}</b> neue Belege warten auf Ihre Durchsicht, <b>{offene_bel}</b> Belege sind noch keiner Zahlung zugeordnet.</p>'
              f'<div class="vw-knopfreihe"><a class="button" href="{PRAEFIX}/belege">Belege ansehen</a></div></section>')
    hinweis = ('<p class="vw-klein">Dieser Bereich bereitet Belege für den Steuerberater vor. Er ersetzt keine Buchführung, kontiert nichts und wertet das Geschäft nicht aus.</p>')
    return f'{_meld(query)}{_kopf("uebersicht", "Belege den Bankbewegungen zuordnen und für den Steuerberater bereitstellen.")}<div class="vw-knopfreihe">{_monat_auswahl(monat, PRAEFIX)}</div>{_raster(karte, belege)}{hinweis}'


# ================================================================== Kontoauszüge

def seite_auszuege(h, query):
    liste = bga.kontoauszuege()
    zeilen = []
    for e in liste:
        d = e["d"]
        zeilen.append(f'<tr><td>{esc(d["importiert_am"][:16])}</td><td>{esc(d["dateiname"])}<br><small>{esc(d["format"].upper())}</small></td><td>{esc(e["konten"])}</td>'
                      f'<td>{_datum(d["von"])} – {_datum(d["bis"])}</td><td class="zahl">{d["neu"]}</td><td class="zahl">{d["doppelt"]}</td><td>{esc(d["importiert_von"])}</td>'
                      f'<td><a href="{PRAEFIX}/auszug?id={d["id"]}">Original</a></td></tr>')
    tabelle = ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Importiert</th><th>Datei</th><th>Konto</th><th>Zeitraum</th><th class="zahl">Neu</th><th class="zahl">Schon da</th><th>Von</th><th></th></tr>'
               + "".join(zeilen) + "</table></div>") if zeilen else '<p class="vw-leer">Noch kein Kontoauszug importiert.</p>'
    konten = _kontoliste()
    konto_auswahl = ('<option value="">(Konto aus der Datei / neu anlegen)</option>' + "".join(f'<option value="{esc(k["name"])}">{esc(k["name"])}{" · " + esc(k["iban"][-6:]) if k["iban"] else ""}</option>' for k in konten))
    upload = ('<section class="vw-karte"><h3>Kontoauszug hochladen</h3><form method="post" action="/admin/buchhaltung/konto/upload" enctype="multipart/form-data" class="vw-formular">'
              '<label>Datei (CSV oder CAMT.053, auch als ZIP)<input type="file" name="datei" accept=".csv,.txt,.xml,.zip" required></label>'
              f'<label>Bankkonto<select name="konto">{konto_auswahl}</select></label>'
              '<label>oder neues Konto benennen<input name="konto_neu" maxlength="60" placeholder="z. B. Sparkasse Geschäftskonto"></label>'
              '<div class="vw-knopfreihe"><button class="primary" type="submit">Importieren</button></div>'
              '<p class="vw-klein">Die Originaldatei wird unverändert aufbewahrt. Dieselbe Datei oder überlappende Zeiträume erzeugen keine doppelten Buchungen; '
              'zwei gleiche Zahlungen am selben Tag bleiben getrennt. PDF-Kontoauszüge lassen sich nicht zuverlässig lesen – bitte CSV oder CAMT aus dem Online-Banking verwenden. '
              'Es gibt keine Verbindung zur Bank.</p></form></section>')
    return f'{_meld(query)}{_kopf("auszuege", "Importierte Bankdateien – die Originale bleiben unverändert erhalten.")}{upload}{tabelle}'


# ================================================================== Bankbewegungen

def seite_bank(h, query):
    monat = _monat_wahl(query)
    alle = _p(query, "alle") == "1"
    konto = _p(query, "konto_id")
    partner = _p(query, "partner")
    zustand = _p(query, "zustand")
    suche = _p(query, "q")
    zeilen = bga.bewegungen("" if alle else monat, konto or None, partner, zustand, suche)
    zust_opt = '<option value="">alle Stände</option>' + "".join(f'<option value="{k}"{" selected" if k == zustand else ""}>{esc(v[0])}</option>' for k, v in ZUSTAND.items())
    filter_html = (f'<form method="get" action="{PRAEFIX}/bank" class="vw-werkzeug"><input type="hidden" name="monat" value="{esc(monat)}">'
                   f'<label>Suche<input type="search" name="q" value="{esc(suche)}" placeholder="Partner, Zweck, Betrag, Rechnungsnummer"></label>'
                   f'<label>Konto{_konto_select("konto_id", konto)}</label><label>Partner<input name="partner" value="{esc(partner)}"></label>'
                   f'<label>Stand<select name="zustand">{zust_opt}</select></label>'
                   f'<label><input type="checkbox" name="alle" value="1"{" checked" if alle else ""}> alle Monate</label><button class="button" type="submit">Filtern</button></form>')
    return (f'{_meld(query)}{_kopf("bank", "Alle Zahlungen aus den Kontoauszügen mit ihrem Belegstand.")}'
            f'<div class="vw-knopfreihe">{_monat_auswahl(monat, PRAEFIX + "/bank")}</div>{filter_html}{_tabelle_bewegungen(zeilen)}')


# ================================================================== Zahlungsdetail

def _gruende_html(gruende):
    sym = {"ja": ("✔", "var(--st-ok-fg)"), "nein": ("✖", "var(--st-fehler-fg)"), "hinweis": ("●", "var(--op-muted)")}
    return "<ul class='vw-klein' style='list-style:none;padding-left:0'>" + "".join(
        f'<li><span style="color:{sym.get(z, sym["hinweis"])[1]}">{sym.get(z, sym["hinweis"])[0]}</span> {esc(t)}</li>' for z, t in gruende) + "</ul>"


def _kandidaten_html(con, bu, suche):
    kand = bga.bewertete_kandidaten(con, bu, suche=suche, mit_vergebenen=False)[:12]
    if not kand:
        return '<p class="vw-leer">Kein passender Beleg gefunden. Sie können oben einen Beleg hochladen oder anders suchen.</p>'
    zeilen = []
    for k in kand:
        b = k["beleg"]
        offen = f'<br><small>noch offen: {euro(k["offen"])}</small>' if k["offen"] is not None and b["betrag"] is not None and k["offen"] != abs(b["betrag"]) else ""
        zeilen.append(f'<tr><td><input type="checkbox" name="beleg_{b["id"]}" value="1" aria-label="Beleg {b["id"]} wählen"></td>'
                      f'<td><a href="{PRAEFIX}/belegdetail?id={b["id"]}">{esc(b["lieferant"] or "unbekannt")}</a><br><small>{esc(b["rechnungsnr"] or "ohne Nr.")} · {_datum(b["datum"])} · {esc(b["art"])}</small></td>'
                      f'<td class="zahl">{euro(b["betrag"])}{offen}</td><td>{k["punkte"]}</td><td>{_gruende_html(k["gruende"])}</td></tr>')
    return ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th></th><th>Beleg</th><th class="zahl">Betrag</th><th>Punkte</th><th>Warum?</th></tr>' + "".join(zeilen) + "</table></div>")


def seite_buchung(h, query):
    bid = _p(query, "id")
    if not bid.isdigit():
        return f'{_kopf("bank")}<p class="vw-leer">Zahlung nicht gefunden.</p>'
    con = bh.db()
    try:
        bu = con.execute("SELECT bu.*, k.name AS konto_name FROM buchungen bu LEFT JOIN konten k ON k.id=bu.konto_id WHERE bu.id=?", (int(bid),)).fetchone()
        if not bu:
            return f'{_kopf("bank")}<p class="vw-leer">Zahlung nicht gefunden.</p>'
        zustand, rest = bga.buchung_zustand(con, bu)
        text, art = ZUSTAND[zustand]
        zu = con.execute("SELECT z.*, b.lieferant, b.rechnungsnr, b.betrag AS belegbetrag, b.datum AS belegdatum, b.art AS belegart, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=? ORDER BY z.beleg_id", (bu["id"],)).fetchall()
        suche = _p(query, "suche")
        kopfkarte = (f'<section class="vw-karte"><h3>{esc(bu["gegenpartei"] or "Zahlung")} · {euro(bu["betrag"])} {_marke(text, art)}</h3>'
                     f'<p class="vw-klein">{_datum(bu["datum"])}{" · Wertstellung " + _datum(bu["wertstellung"]) if bu["wertstellung"] and bu["wertstellung"] != bu["datum"] else ""} · Konto {esc(bu["konto_name"] or "")} · {esc(bu["waehrung"] or "EUR")}'
                     f'{" · Referenz " + esc(bu["referenz"]) if bu["referenz"] else ""}</p><p>{esc(bu["zweck"])}</p>'
                     + (f'<p class="vw-klein">Erkannte Rechnungsnummer: <b>{esc(bu["rechnungsnr_erkannt"])}</b></p>' if bu["rechnungsnr_erkannt"] else "")
                     + (f'<p class="vw-klein"><b>Grund „ohne Beleg“:</b> {esc(bu["ohne_beleg_grund"] or bu["notiz"])}</p>' if zustand == "ohne_beleg" else "")
                     + (f'<p class="vw-klein" style="color:var(--op-muted)">Noch nicht belegt: <b>{euro(rest)}</b></p>' if zustand == "unvollstaendig" else "") + "</section>")
        zugeordnet = ""
        if zu:
            zeilen = []
            for z in zu:
                diff = f'<br><small>Differenz/Skonto {euro(z["erlass"])}: {esc(z["grund"] or "ohne Begründung")}</small>' if z["erlass"] else ""
                zeilen.append(f'<tr><td><a href="{PRAEFIX}/belegdetail?id={z["beleg_id"]}">{esc(z["lieferant"] or "unbekannt")}</a><br><small>{esc(z["rechnungsnr"] or "ohne Nr.")} · {_datum(z["belegdatum"])}</small></td>'
                              f'<td class="zahl">{euro(z["belegbetrag"])}</td><td class="zahl"><b>{euro(z["betrag"])}</b>{diff}</td><td>{esc({"auto": "automatisch", "dauer": "Dauerbeleg", "hand": "von Hand", "bestaetigt": "bestätigt"}.get(z["art"], z["art"]))}'
                              f'{"<br><small>" + esc(z["bestaetigt_von"]) + "</small>" if z["bestaetigt_von"] else ""}</td>'
                              f'<td><form method="post" action="/admin/buchhaltung/buchung/loesen" class="vw-inline-form"><input type="hidden" name="buchung_id" value="{bu["id"]}"><input type="hidden" name="beleg_id" value="{z["beleg_id"]}">'
                              f'<input name="grund" placeholder="Grund (optional)" maxlength="200"><button class="vw-leise" type="submit">lösen</button></form></td></tr>')
            zugeordnet = ('<section class="vw-karte"><h3>Zugeordnete Belege</h3><div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Beleg</th><th class="zahl">Rechnung</th><th class="zahl">Zugeordnet</th><th>Art</th><th></th></tr>'
                          + "".join(zeilen) + "</table></div></section>")
        vorschlag = ""
        if bu["klasse_grund"] and zustand in ("vorschlag", "offen"):
            import json
            try:
                gr = [tuple(x) for x in json.loads(bu["klasse_grund"])]
            except ValueError:
                gr = []
            if gr:
                knoepfe = ""
                if zustand == "vorschlag" and bu["klasse"] == "wahrscheinlich":
                    knoepfe = (f'<form method="post" action="/admin/buchhaltung/buchung/bestaetigen" class="vw-knopfreihe"><input type="hidden" name="buchung_id" value="{bu["id"]}">'
                               '<button class="primary" type="submit">Vorschlag bestätigen</button><button class="button" name="skonto" value="1" type="submit">Bestätigen – Differenz ist Skonto</button>'
                               '<button class="button" formaction="/admin/buchhaltung/buchung/ablehnen" type="submit">Verwerfen</button></form>')
                vorschlag = f'<section class="vw-karte"><h3>{esc(bga.KLASSEN.get(bu["klasse"], "Einschätzung"))}</h3>{_gruende_html(gr)}{knoepfe}</section>'
        if zustand in ("offen", "vorschlag", "unvollstaendig"):
            suchform = (f'<form method="get" action="{PRAEFIX}/buchung" class="vw-inline-form"><input type="hidden" name="id" value="{bu["id"]}">'
                        f'<input type="search" name="suche" value="{esc(suche)}" placeholder="Beleg suchen: Lieferant, Nummer, Betrag"><button class="button" type="submit">Suchen</button></form>')
            kand = _kandidaten_html(con, bu, suche)
            zuordnenform = (f'<section class="vw-karte"><h3>Beleg zuordnen</h3>{suchform}'
                            f'<form method="post" action="/admin/buchhaltung/buchung/zuordnen" class="vw-formular"><input type="hidden" name="buchung_id" value="{bu["id"]}">{kand}'
                            '<label>Differenz/Skonto bewusst akzeptieren (Cent-Betrag, z. B. 2,38)<input name="erlass" inputmode="decimal" placeholder="leer = keine"></label>'
                            '<label>Begründung<input name="grund" maxlength="200" placeholder="nur nötig bei Differenz"></label>'
                            '<div class="vw-knopfreihe"><button class="primary" type="submit">Markierte Belege zuordnen</button></div>'
                            '<p class="vw-klein">Mehrere Belege ankreuzen = Sammelzahlung. Ist der Beleg größer als die Zahlung, bleibt der Rest offen (Teilzahlung).</p></form></section>')
            hochladen = (f'<section class="vw-karte"><h3>Beleg hochladen</h3><form method="post" action="/admin/buchhaltung/buchung/beleg-hochladen" enctype="multipart/form-data" class="vw-formular">'
                         f'<input type="hidden" name="buchung_id" value="{bu["id"]}"><label>PDF, XML oder Foto<input type="file" name="datei" accept=".pdf,.xml,.jpg,.jpeg,.png,.webp" required></label>'
                         '<div class="vw-knopfreihe"><button class="primary" type="submit">Hochladen und zuordnen</button></div></form></section>')
        else:
            zuordnenform = hochladen = ""
        if zustand != "ohne_beleg" and not zu:
            ohne = (f'<section class="vw-karte"><h3>Braucht keinen Beleg?</h3><form method="post" action="/admin/buchhaltung/buchung/kein-beleg" class="vw-formular"><input type="hidden" name="buchung_id" value="{bu["id"]}">'
                    '<label>Grund (Pflicht)<input name="grund" required minlength="3" maxlength="200" placeholder="z. B. Privatentnahme, Bankgebühr, Umbuchung"></label>'
                    f'<label><input type="checkbox" name="immer" value="1"> auch künftig bei „{esc(bu["gegenpartei"][:40])}“ so behandeln</label><input type="hidden" name="muster" value="{esc((bu["gegenpartei"] or "")[:60])}">'
                    '<div class="vw-knopfreihe"><button class="button" type="submit">Als „ohne Beleg“ markieren</button></div></form></section>')
        elif zustand == "ohne_beleg":
            ohne = (f'<section class="vw-karte"><form method="post" action="/admin/buchhaltung/buchung/ohne-beleg-aufheben" class="vw-knopfreihe"><input type="hidden" name="buchung_id" value="{bu["id"]}">'
                    '<button class="button" type="submit">Markierung „ohne Beleg“ aufheben</button></form></section>')
        else:
            ohne = ""
        notiz = (f'<section class="vw-karte"><h3>Interne Notiz</h3><form method="post" action="/admin/buchhaltung/buchung/notiz" class="vw-formular"><input type="hidden" name="buchung_id" value="{bu["id"]}">'
                 f'<label><textarea name="notiz" rows="2" maxlength="500">{esc(bu["notiz"])}</textarea></label><div class="vw-knopfreihe"><button class="button" type="submit">Speichern</button></div></form></section>')
        log = bga.log_zu_buchung(con, bu["id"])
        verlauf = ""
        if log:
            verlauf = ('<section class="vw-karte"><h3>Verlauf</h3><table class="vw-tabelle"><tr><th>Wann</th><th>Wer</th><th>Was</th><th>Hinweis</th></tr>' + "".join(
                f'<tr><td>{esc((r["zeit"] or "")[:16])}</td><td>{esc(r["benutzer"])}</td><td>{esc(r["aktion"])}{" · Beleg " + str(r["beleg_id"]) if r["beleg_id"] else ""}</td><td>{esc(r["grund"] or r["nachher"])}</td></tr>' for r in log) + "</table></section>")
        return f'{_meld(query)}{_kopf("bank")}<p><a href="{PRAEFIX}/bank?monat={esc((bu["datum"] or "")[:7])}">‹ zurück zu den Bankbewegungen</a></p>{kopfkarte}{vorschlag}{zugeordnet}{zuordnenform}{hochladen}{ohne}{notiz}{verlauf}'
    finally:
        con.close()


# ================================================================== Vorschläge, Fehlende Belege

def seite_vorschlaege(h, query):
    monat = _monat_wahl(query)
    zeilen = [z for z in bga.bewegungen("" if _p(query, "alle") == "1" else monat, None, "", "", limit=3000) if z["zustand"] == "vorschlag"]
    teile = []
    for z in zeilen:
        bu = z["bu"]
        import json
        try:
            gr = [tuple(x) for x in json.loads(bu["klasse_grund"] or "[]")]
        except ValueError:
            gr = []
        ids = json.loads(bu["vorschlag_ids"]) if bu["vorschlag_ids"] else ([bu["vorschlag_id"]] if bu["vorschlag_id"] else [])
        belege = ""
        con = bh.db()
        try:
            for i in ids[:5]:
                b = con.execute("SELECT * FROM belege WHERE id=?", (i,)).fetchone()
                if b:
                    belege += f'<li><a href="{PRAEFIX}/belegdetail?id={b["id"]}">{esc(b["lieferant"] or "unbekannt")} · {esc(b["rechnungsnr"] or "ohne Nr.")}</a> · {euro(b["betrag"])} · {_datum(b["datum"])}</li>'
        finally:
            con.close()
        aktion = ""
        if bu["klasse"] == "wahrscheinlich":
            aktion = (f'<form method="post" action="/admin/buchhaltung/buchung/bestaetigen" class="vw-knopfreihe"><input type="hidden" name="buchung_id" value="{bu["id"]}"><input type="hidden" name="zurueck" value="vorschlaege">'
                      '<button class="primary" type="submit">Bestätigen</button><button class="button" name="skonto" value="1" type="submit">Bestätigen (Skonto)</button>'
                      '<button class="button" formaction="/admin/buchhaltung/buchung/ablehnen" type="submit">Verwerfen</button></form>')
        else:
            aktion = f'<p><a class="button primary" href="{PRAEFIX}/buchung?id={bu["id"]}">Richtigen Beleg auswählen</a></p>'
        teile.append(f'<section class="vw-karte"><h3>{esc(bu["gegenpartei"])} · {euro(bu["betrag"])} <small>{_datum(bu["datum"])}</small> {_marke(bga.KLASSEN.get(bu["klasse"], ""), "honig")}</h3>'
                     f'<p class="vw-klein">{esc((bu["zweck"] or "")[:160])}</p><ul>{belege}</ul>{_gruende_html(gr)}{aktion}</section>')
    inhalt = "".join(teile) if teile else '<p class="vw-leer">Keine Vorschläge, die auf Sie warten.</p>'
    return (f'{_meld(query)}{_kopf("vorschlaege", "Unsichere Treffer werden nie von selbst zugeordnet – hier bestätigen oder verwerfen Sie sie.")}'
            f'<div class="vw-knopfreihe">{_monat_auswahl(monat, PRAEFIX + "/vorschlaege")} <a class="button" href="{PRAEFIX}/vorschlaege?alle=1">alle Monate</a></div>{inhalt}')


def seite_fehlend(h, query):
    monat = _monat_wahl(query)
    alle = _p(query, "alle") == "1"
    konto = _p(query, "konto_id")
    partner = _p(query, "partner")
    liste = bga.fehlende_belege("" if alle else monat, konto or None, partner, _p(query, "q"))
    zeilen = []
    for e in liste:
        bu = e["bu"]
        text, art = ZUSTAND[e["zustand"]]
        versuche = "; ".join(f'{(v["zeit"] or "")[5:10]} {v["aktion"]}' for v in e["versuche"][:3]) or "–"
        zeilen.append(f'<tr><td>{_datum(bu["datum"])}</td><td><a href="{PRAEFIX}/buchung?id={bu["id"]}"><b>{esc(bu["gegenpartei"] or "ohne Partner")}</b></a><br><small>{esc((bu["zweck"] or "")[:100])}</small></td>'
                      f'<td class="zahl">{euro(bu["betrag"])}</td><td class="zahl"><b>{euro(e["rest"])}</b><br>{_marke(text, art)}</td><td><small>{esc(versuche)}</small></td><td><small>{esc(bu["notiz"] or "")}</small></td>'
                      f'<td><a class="button" href="{PRAEFIX}/buchung?id={bu["id"]}">Bearbeiten</a></td></tr>')
    tabelle = ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Datum</th><th>Partner und Zweck</th><th class="zahl">Zahlung</th><th class="zahl">Offen</th><th>Frühere Versuche</th><th>Notiz</th><th></th></tr>'
               + "".join(zeilen) + "</table></div>") if zeilen else '<p class="vw-leer">Nichts fehlt – alle Zahlungen dieses Zeitraums haben einen Beleg oder einen Grund.</p>'
    filt = (f'<form method="get" action="{PRAEFIX}/fehlend" class="vw-werkzeug"><input type="hidden" name="monat" value="{esc(monat)}"><label>Suche<input type="search" name="q" value="{esc(_p(query, "q"))}"></label>'
            f'<label>Konto{_konto_select("konto_id", konto)}</label><label>Partner<input name="partner" value="{esc(partner)}"></label>'
            f'<label><input type="checkbox" name="alle" value="1"{" checked" if alle else ""}> alle Monate</label><button class="button" type="submit">Filtern</button></form>')
    return (f'{_meld(query)}{_kopf("fehlend", f"{len(liste)} Zahlung(en) ohne vollständigen Beleg, größte Beträge zuerst.")}<div class="vw-knopfreihe">{_monat_auswahl(monat, PRAEFIX + "/fehlend")}</div>{filt}{tabelle}')


# ================================================================== Belegdetail

def seite_belegdetail(h, query):
    bid = _p(query, "id")
    con = bh.db()
    try:
        b = con.execute("SELECT * FROM belege WHERE id=?", (int(bid),)).fetchone() if bid.isdigit() else None
        if not b:
            return f'{_kopf("belege")}<p class="vw-leer">Beleg nicht gefunden.</p>'
        zahlungen = con.execute("SELECT z.*, bu.datum, bu.gegenpartei, bu.betrag AS bbetrag FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=? ORDER BY bu.datum", (b["id"],)).fetchall()
        offen = bga.beleg_offen(con, b)
    finally:
        con.close()
    verw = bga.dokument_verwendung(b["doc_id"]) if b["doc_id"] else None
    z_html = ('<table class="vw-tabelle"><tr><th>Zahlung</th><th class="zahl">Zugeordnet</th><th>Art</th></tr>' + "".join(
        f'<tr><td><a href="{PRAEFIX}/buchung?id={z["buchung_id"]}">{_datum(z["datum"])} · {esc(z["gegenpartei"])}</a><br><small>Zahlung {euro(z["bbetrag"])}</small></td><td class="zahl">{euro(z["betrag"])}'
        f'{"<br><small>+ Differenz " + euro(z["erlass"]) + "</small>" if z["erlass"] else ""}</td><td>{esc(z["art"])}</td></tr>' for z in zahlungen) + "</table>") if zahlungen else '<p class="vw-klein">Noch keiner Zahlung zugeordnet.</p>'
    verwendung = ""
    if verw:
        punkte = [f"Beleg der Buchhaltung ({len(verw['belege'])}×)", f"zugeordnet zu {len(verw['zahlungen'])} Zahlung(en)"]
        if verw["rechnung"]:
            punkte.append(f'Lieferantenrechnung in der Preispflege: {esc(verw["rechnung"]["lieferant_name"] or "?")} {esc(verw["rechnung"]["rechnungsnummer"] or "")} (Status {esc(verw["rechnung"]["status"])}, {verw["preise"]} Preis(e) übernommen)')
        punkte.append(f"in {verw['exporte']} Steuerberater-Paket(en) enthalten")
        verwendung = "<h4>Verwendung desselben Dokuments</h4><ul>" + "".join(f"<li>{p}</li>" for p in punkte) + f'</ul><p class="vw-klein">Dokument-Nr. {b["doc_id"]} in der gemeinsamen Ablage · Prüfsumme {esc((b["sha256"] or "")[:16])}…</p>'
    else:
        verwendung = '<p class="vw-klein">Dieser Beleg liegt noch im alten Archiv. Unter „Belegablage“ kann es kontrolliert in die gemeinsame Ablage übernommen werden.</p>'
    offen_text = "" if offen is None else f'<p>Noch nicht zugeordnet: <b>{euro(max(offen, 0))}</b></p>'
    return (f'{_meld(query)}{_kopf("belege")}<p><a href="{PRAEFIX}/belege">‹ Belege</a></p><section class="vw-karte"><h3>{esc(b["lieferant"] or "unbekannt")} · {esc(b["rechnungsnr"] or "ohne Nummer")}</h3>'
            f'<p class="vw-klein">{esc(b["art"])} · {_datum(b["datum"])} · {euro(b["betrag"])} · Status {esc(b["status"])}</p>{offen_text}'
            f'<p><a class="button" href="{PRAEFIX}/datei?id={b["id"]}" target="_blank" rel="noopener">Original ansehen</a> <a class="button" href="{PRAEFIX}/beleg?id={b["id"]}">Prüfen/Bearbeiten</a></p>{z_html}{verwendung}</section>')


# ================================================================== Belegablage

def seite_ablage(h, query):
    lage = bga.archiv_lage()
    vorschau = bga.archiv_uebernehmen(nur_pruefen=True) if lage["alt_offen"] else None
    karte = (f'<section class="vw-karte"><h3>Altes Belegarchiv in die gemeinsame Ablage übernehmen</h3><p>Gemeinsame Ablage: <b>{lage["neu_in_ablage"]}</b> Belege · altes Archiv noch nicht übernommen: <b>{lage["alt_offen"]}</b> von {lage["alt_gesamt"]}.</p>'
             + (f'<p class="vw-klein">Vorprüfung: {vorschau["uebernommen"]} können übernommen werden, {len(vorschau["fehlt"])} Dateien fehlen, {len(vorschau["abweichend"])} stimmen nicht mit ihrer Prüfsumme überein (diese bleiben unverändert liegen).</p>' if vorschau else "")
             + '<form method="post" action="/admin/buchhaltung/ablage/uebernehmen" class="vw-knopfreihe"><button class="primary" type="submit"' + ("" if lage["alt_offen"] else " disabled") + '>Jetzt kontrolliert übernehmen</button></form>'
             '<p class="vw-klein">Jede Datei wird gelesen, gegen ihre gespeicherte Prüfsumme geprüft und dann in die gemeinsame Ablage gelegt. Die alten Dateien und alle bisherigen Zuordnungen bleiben unverändert; nichts wird gelöscht.</p></section>')
    sync = ('<section class="vw-karte"><h3>Rechnungen und Belege abgleichen</h3><p>Rechnungen aus der Preispflege werden hier als Belege sichtbar; Belege der Buchhaltung werden für die Preispflege eingelesen. Das Dokument liegt dabei nur einmal vor.</p>'
            '<form method="post" action="/admin/buchhaltung/ablage/abgleichen" class="vw-knopfreihe"><button class="button" type="submit">Jetzt abgleichen</button></form></section>')
    return f'{_meld(query)}{_kopf("ablage", "Eine gemeinsame Dokumentablage für Buchhaltung und Rechnungen – ohne doppelte Archive.")}{_raster(karte, sync)}'


# ================================================================== Steuerberaterexport

def seite_export(h, query):
    monat = _monat_wahl(query)
    st = bga.monat_status(monat)
    z = st["zahlen"]
    warn = ""
    if z["gesamt"] == 0:
        warn = '<div class="vw-meldung fehler">In diesem Monat gibt es keine Bankbewegungen – ein Paket wäre leer.</div>'
    elif z["fehlend"]:
        warn = (f'<div class="vw-meldung fehler">Dieser Monat ist <b>nicht vollständig</b>: {z["fehlend"]} Zahlung(en) ({euro(z["offen_betrag"])}) ohne vollständigen Beleg. '
                'Das Paket kann trotzdem erstellt werden, wird aber deutlich als UNVOLLSTÄNDIG gekennzeichnet.</div>')
    art = {"in_bearbeitung": "grau", "belege_fehlen": "honig", "vollstaendig": "gruen", "uebergeben": "gruen"}[st["status"]]
    status = (f'<section class="vw-karte"><h3>Status {esc(monat[5:])}/{esc(monat[:4])}: {_marke(st["text"], art)}</h3>{_balken(z["fortschritt"])}'
              + (f'<p class="vw-klein" style="color:var(--st-fehler-fg)">{esc(st["hinweis"])}</p>' if st["hinweis"] else "")
              + (f'<p class="vw-klein">Markiert am {esc(st["markiert_am"][:16])}</p>' if st["markiert_am"] else "")
              + f'<form method="post" action="/admin/buchhaltung/monat/markieren" class="vw-formular"><input type="hidden" name="monat" value="{esc(monat)}">'
              f'<label>Notiz<input name="notiz" maxlength="300" value="{esc(st["notiz"])}"></label><div class="vw-knopfreihe">'
              '<button class="button" name="wert" value="vollstaendig" type="submit">Als vollständig vorbereitet markieren</button>'
              '<button class="button" name="wert" value="uebergeben" type="submit">Als an Steuerberater übergeben markieren</button>'
              '<button class="button" name="wert" value="" type="submit">Markierung zurücknehmen</button></div>'
              '<p class="vw-klein">Der Status ist rein organisatorisch und sagt nichts über die steuerliche Richtigkeit. Spätere Änderungen werden festgehalten.</p></form></section>')
    erstellen = (f'<section class="vw-karte"><h3>Paket erstellen</h3><form method="post" action="/admin/buchhaltung/export/erstellen" class="vw-formular"><input type="hidden" name="monat" value="{esc(monat)}">'
                 '<p class="vw-klein">Ordner: 01_Kontoauszuege · 02_Bankbewegungen · 03_Zugeordnete_Belege · 04_Zuordnungsuebersicht · 05_Fehlende_Belege. Jedes Dokument liegt nur einmal darin, '
                 'jede Bewegung ist über die Übersicht bis zum Beleg nachvollziehbar. Teilzahlungen und Differenzen sind vermerkt.</p>'
                 '<div class="vw-knopfreihe"><button class="primary" type="submit">Neue Version erstellen</button></div></form></section>')
    staende = bga.export_staende(monat)
    versionen = ('<table class="vw-tabelle"><tr><th>Erstellt</th><th>Von</th><th>Stand</th><th>Prüfsumme</th><th></th></tr>' + "".join(
        f'<tr><td>{esc(s["erstellt_am"][:19])}</td><td>{esc(s["erstellt_von"])}</td><td>{_marke("vollständig", "gruen") if s["vollstaendig"] else _marke(str(s["offene"]) + " offen", "honig")}</td>'
        f'<td><small>{esc((s["sha256"] or "")[:12])}…</small></td><td><a href="{PRAEFIX}/export/version?id={s["id"]}">Herunterladen</a></td></tr>' for s in staende) + "</table>") if staende else '<p class="vw-klein">Für diesen Monat wurde noch kein Paket erstellt.</p>'
    return (f'{_meld(query)}{_kopf("export", "Monatspaket für den Steuerberater. Eine Vorbereitung der Belege, keine Buchführung; keine Aussage zu DATEV oder GoBD.")}'
            f'<div class="vw-knopfreihe">{_monat_auswahl(monat, PRAEFIX + "/export")}</div>{warn}{_raster(status, erstellen)}<section class="vw-karte"><h3>Erstellte Versionen</h3>{versionen}</section>')


# ================================================================== Seiten, Downloads, Aktionen

SEITEN = {
    PRAEFIX: seite_uebersicht, PRAEFIX + "/auszuege": seite_auszuege, PRAEFIX + "/bank": seite_bank, PRAEFIX + "/konten": seite_bank, PRAEFIX + "/buchung": seite_buchung,
    PRAEFIX + "/vorschlaege": seite_vorschlaege, PRAEFIX + "/fehlend": seite_fehlend, PRAEFIX + "/belegdetail": seite_belegdetail, PRAEFIX + "/ablage": seite_ablage, PRAEFIX + "/export": seite_export,
}
TITEL = {PRAEFIX: "Buchhaltung", PRAEFIX + "/auszuege": "Kontoauszüge", PRAEFIX + "/bank": "Bankbewegungen", PRAEFIX + "/konten": "Bankbewegungen", PRAEFIX + "/buchung": "Zahlung",
         PRAEFIX + "/vorschlaege": "Zuordnungsvorschläge", PRAEFIX + "/fehlend": "Fehlende Belege", PRAEFIX + "/belegdetail": "Beleg", PRAEFIX + "/ablage": "Belegablage", PRAEFIX + "/export": "Steuerberaterexport"}
DOWNLOADS = {PRAEFIX + "/auszug", PRAEFIX + "/export/version"}
AKTIONEN = {
    PRAEFIX + "/konto/upload", PRAEFIX + "/buchung/zuordnen", PRAEFIX + "/buchung/loesen", PRAEFIX + "/buchung/kein-beleg", PRAEFIX + "/buchung/sammel", PRAEFIX + "/buchung/bestaetigen",
    PRAEFIX + "/buchung/ablehnen", PRAEFIX + "/buchung/notiz", PRAEFIX + "/buchung/beleg-hochladen", PRAEFIX + "/buchung/ohne-beleg-aufheben", PRAEFIX + "/monat/abschliessen",
    PRAEFIX + "/monat/oeffnen", PRAEFIX + "/monat/markieren", PRAEFIX + "/leeren", PRAEFIX + "/ablage/uebernehmen", PRAEFIX + "/ablage/abgleichen", PRAEFIX + "/export/erstellen",
}
UMGELEITET_GET = {PRAEFIX + "/export.zip": PRAEFIX + "/export"}


def download(h, path, query):
    """-> (Bytes, Name, Typ)"""
    if not h.darf(RECHT):
        raise bga.AbgleichFehler("Kein Zugriff.")
    if path == PRAEFIX + "/auszug":
        i = _p(query, "id")
        if not i.isdigit():
            raise bga.AbgleichFehler("Bankdatei nicht gefunden.")
        daten, name = bga.auszug_datei(i)
        return daten, name, "application/octet-stream"
    i = _p(query, "id")
    if not i.isdigit():
        raise bga.AbgleichFehler("Version nicht gefunden.")
    daten, name = bga.export_datei(i)
    return daten, name, "application/zip"


def _betrag_cent(text):
    text = (text or "").strip().replace(".", "").replace(",", ".") if "," in (text or "") else (text or "").strip()
    if not text:
        return 0
    try:
        return int(round(float(text) * 100))
    except ValueError:
        raise bga.AbgleichFehler("Der Betrag der Differenz ist keine Zahl.")


def _zurueck_buchung(bid, form=None):
    if form is not None and _w(form, "zurueck") == "vorschlaege":
        return PRAEFIX + "/vorschlaege"
    return f"{PRAEFIX}/buchung?id={bid}"


def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    if not h.darf(RECHT):
        return ("/admin", "", "Dafür fehlt die Berechtigung.")
    bga.setze_benutzer(wer)
    a = path[len(PRAEFIX):]
    bid = _w(form, "buchung_id")
    bid = int(bid) if bid.isdigit() else 0
    try:
        if a == "/leeren":
            return (PRAEFIX + "/einstellungen", "", "Das vollständige Leeren ist abgeschaltet: Geschäftliche Dokumente werden nicht ungeprüft gelöscht. Einzelne Belege können unter „Belege“ ignoriert werden.")
        if a == "/konto/upload":
            datei = form.get("datei")
            if datei is None or not hasattr(datei, "content") or not datei.content:
                return (PRAEFIX + "/auszuege", "", "Bitte eine Datei auswählen.")
            konto = (_w(form, "konto_neu") or _w(form, "konto"))[:60]
            erg = bga.kontoauszug_importieren(datei.content, os.path.basename(datei.filename or "auszug"), konto, wer)
            if erg["schon_importiert"]:
                return (PRAEFIX + "/auszuege", "Diese Datei wurde schon importiert – es hat sich nichts geändert.", "")
            monat = (erg["bis"] or "")[:7]
            return (f"{PRAEFIX}/bank?monat={monat}", f"{erg['neu']} neue Bewegungen übernommen, {erg['doppelt']} waren schon da. Das Original ist aufbewahrt, der Abgleich ist gelaufen.", "")
        if a in ("/monat/abschliessen", "/monat/oeffnen", "/monat/markieren"):
            monat = _w(form, "monat")
            if not re.match(r"^\d{4}-\d{2}$", monat):
                return (PRAEFIX + "/export", "", "Bitte einen Monat wählen.")
            wert = {"/monat/abschliessen": "uebergeben", "/monat/oeffnen": ""}.get(a, _w(form, "wert"))
            bga.monat_markieren(monat, wert, wer, _w(form, "notiz"))
            return (f"{PRAEFIX}/export?monat={monat}", "Status gespeichert.", "")
        if a == "/export/erstellen":
            monat = _w(form, "monat")
            daten, name, info = bga.steuerberater_paket(monat, wer, H.get("firma", lambda: "")())
            bga.export_festhalten(monat, daten, name, info, wer)
            text = f"Paket {name} erstellt ({info['belege']} Belege)." + ("" if info["vollstaendig"] else f" ACHTUNG: unvollständig – {info['offene']} Zahlung(en) ohne vollständigen Beleg.")
            return (f"{PRAEFIX}/export?monat={monat}", text, "")
        if a == "/ablage/uebernehmen":
            b = bga.archiv_uebernehmen(wer)
            return (PRAEFIX + "/ablage", f"{b['uebernommen']} Belege übernommen, {b['schon']} waren schon verknüpft, {len(b['fehlt'])} Dateien fehlen, {len(b['abweichend'])} mit abweichender Prüfsumme blieben unverändert.", "")
        if a == "/ablage/abgleichen":
            zb, zr = bga.rechnungen_abgleichen(wer)
            return (PRAEFIX + "/ablage", f"{zb} Rechnung(en) als Beleg sichtbar gemacht, {zr} Beleg(e) für die Preispflege eingelesen.", "")
        if a == "/buchung/sammel":
            ids = [int(k[2:]) for k, v in form.items() if k.startswith("b_") and k[2:].isdigit() and v]
            if not ids:
                return (PRAEFIX + "/bank", "", "Bitte zuerst Zahlungen ankreuzen.")
            if _w(form, "aktion") == "offen":
                for i in ids:
                    bga.ohne_beleg_aufheben(i, wer)
                return (PRAEFIX + "/bank", f"{len(ids)} Zahlung(en) wieder als fehlend markiert.", "")
            grund = _w(form, "grund")
            for i in ids:
                bga.ohne_beleg(i, grund, benutzer=wer)
            return (PRAEFIX + "/bank", f"{len(ids)} Zahlung(en) als „ohne Beleg“ markiert.", "")
        if not bid:
            return (PRAEFIX + "/bank", "", "Bitte eine Zahlung auswählen.")
        ziel = _zurueck_buchung(bid, form)
        if a == "/buchung/zuordnen":
            belege = [int(k[6:]) for k, v in form.items() if k.startswith("beleg_") and k[6:].isdigit() and v]
            if not belege and _w(form, "beleg_id").isdigit():
                belege = [int(_w(form, "beleg_id"))]
            if not belege:
                return (ziel, "", "Bitte mindestens einen Beleg ankreuzen.")
            erlass = {}
            cent = _betrag_cent(_w(form, "erlass"))
            if cent and len(belege) == 1:
                erlass[belege[0]] = cent
            elif cent:
                return (ziel, "", "Eine Differenz kann nur bei genau einem Beleg angegeben werden.")
            erg = bga.zuordnen(bid, belege, art="hand", erlass=erlass, grund=_w(form, "grund"), benutzer=wer)
            hinweis = f" Noch offen: {euro(erg['rest'])}." if erg["rest"] else ""
            return (ziel, "Zugeordnet." + hinweis, "")
        if a == "/buchung/bestaetigen":
            bga.bestaetigen(bid, wer, skonto=_w(form, "skonto") == "1")
            return (ziel, "Vorschlag bestätigt.", "")
        if a == "/buchung/ablehnen":
            bga.ablehnen(bid, wer)
            return (ziel, "Vorschlag verworfen.", "")
        if a == "/buchung/loesen":
            beleg = _w(form, "beleg_id")
            bga.loesen(bid, int(beleg) if beleg.isdigit() else None, _w(form, "grund"), wer)
            return (ziel, "Zuordnung gelöst. Diese Kombination wird nicht mehr automatisch vorgeschlagen.", "")
        if a == "/buchung/kein-beleg":
            muster = _w(form, "muster") if _w(form, "immer") else ""
            bga.ohne_beleg(bid, _w(form, "grund"), muster, wer)
            return (ziel, "Als „braucht keinen Beleg“ markiert." + (f" Regel „{muster}“ angelegt." if muster else ""), "")
        if a == "/buchung/ohne-beleg-aufheben":
            bga.ohne_beleg_aufheben(bid, wer)
            return (ziel, "Markierung aufgehoben.", "")
        if a == "/buchung/notiz":
            bga.notiz_speichern(bid, _w(form, "notiz"), wer)
            return (ziel, "Notiz gespeichert.", "")
        if a == "/buchung/beleg-hochladen":
            datei = form.get("datei")
            if datei is None or not hasattr(datei, "content") or not datei.content:
                return (ziel, "", "Bitte eine Datei auswählen.")
            _b, _n, meldung = bga.beleg_hochladen_und_zuordnen(bid, datei.content, os.path.basename(datei.filename or "beleg"), wer)
            return (ziel, meldung, "")
    except bga.AbgleichFehler as fehler:
        return (_zurueck_fehler(a, bid, form), "", str(fehler))
    return (PRAEFIX, "", "Unbekannte Aktion.")


def _zurueck_fehler(a, bid, form):
    if a == "/konto/upload":
        return PRAEFIX + "/auszuege"
    if a.startswith("/export") or a.startswith("/monat"):
        return PRAEFIX + "/export" + (f"?monat={_w(form, 'monat')}" if re.match(r"^\d{4}-\d{2}$", _w(form, "monat")) else "")
    if a.startswith("/ablage"):
        return PRAEFIX + "/ablage"
    return _zurueck_buchung(bid, form) if bid else PRAEFIX + "/bank"
