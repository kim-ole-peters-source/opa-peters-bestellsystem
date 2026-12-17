#!/usr/bin/env python3
"""AP07 – Seiten der Auftragsverwaltung (Verwaltung und Standorte).

Verwaltung (Recht ``kundenauftraege.verwalten``): Übersicht, Detail, Aufgaben, Mails, Vorlagen.
Standort (angemeldeter Standort, nur eigene Aufträge): heutige Abholungen, Suche, Detail, Abholung bestätigen, Änderung melden.
Nichts davon zeigt Einkaufspreise. Alle Texte aus Mails und Aufträgen werden maskiert ausgegeben.
"""
import html
import os
import re
from datetime import datetime
from urllib.parse import quote_plus

import auftraege as au
import mailbasis as mb

H = {}


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _w(form, name, standard=""):
    wert = form.get(name, standard)
    return str(wert if wert is not None and not hasattr(wert, "content") else standard).strip()


REITER = [("auftraege", "Aufträge", "/admin/auftraege"), ("aufgaben", "Offene Aufgaben", "/admin/offene-punkte"),
          ("mails", "E-Mails", "/admin/auftraege/mails"), ("vorlagen", "Vorlagen", "/admin/auftraege/vorlagen")]


def _kopf(titel, unter, aktiv, aktionen=""):
    return H["admin_kopf"](titel, unter, aktionen, reiter=REITER, aktiv=aktiv)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _geld(x):
    try:
        return f"{float(x):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return ""


def _datum(iso):
    iso = (iso or "")[:10]
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if len(iso) == 10 else ""


def _marke(text, art=""):
    farbe = {"offen": "var(--op-muted)", "abgeholt": "var(--st-ok-fg)", "erledigt": "var(--st-ok-fg)", "storniert": "var(--st-fehler-fg)"}.get(art, "#555")
    return f'<span class="vw-marke" style="color:{farbe};font-weight:700">{esc(text)}</span>'


def _optionen(paare, aktuell, leer="Alle"):
    teile = [f'<option value="">{esc(leer)}</option>'] if leer else []
    for k, n in paare:
        teile.append(f'<option value="{esc(k)}"{" selected" if k == aktuell else ""}>{esc(n)}</option>')
    return "".join(teile)


def _standorte():
    return [(l["name"], l["name"]) for l in H["get_locations"]() if l.get("name")]


# ================================================================== Verwaltung

def seite_uebersicht(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Aufträge", "", "auftraege") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung „Kundenaufträge bearbeiten“.</div>'
    f = {k: _p(query, k) for k in ("bestellt_von", "bestellt_bis", "abhol_von", "abhol_bis", "standort_filter", "produktart", "status", "zahlung", "herkunft", "suche")}
    liste = au.uebersicht(f, mit_kontakt=True)
    zeilen = []
    for e in liste:
        st = au.status_von(e)
        zeilen.append(
            f'<tr><td><a href="{AKTE}?id={e["id"]}"><b>{esc(e["bestellnummer"])}</b></a><br><span class="vw-klein">{esc(au.herkunft_name(e))}</span></td>'
            f'<td>{esc(e["kunde_name"])}<br><span class="vw-klein">{esc(e["kunde_telefon"])}</span></td>'
            f'<td>{esc(_datum(e["abholdatum"]))} {esc(e["abholzeit"])}<br><span class="vw-klein">{esc(e["standort"] or "– kein Standort –")}</span></td>'
            f'<td>{esc(dict(au.PRODUKTARTEN).get(e["produktart"], e["produktart"] or ""))}</td>'
            f'<td>{_marke(au.STATUS_NAMEN[st], st)}<br><span class="vw-klein">{esc(au.ZAHL_NAMEN.get(e["zahl_bestaetigt"], ""))}{" · Rechnung gewünscht" if e["rechnung_noetig"] else ""}</span></td>'
            f'<td style="text-align:right">{esc(_geld(e["summe"]))}</td></tr>')
    tabelle = ('<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Auftrag</th><th>Kundschaft</th><th>Abholung</th><th>Art</th><th>Stand</th><th>Summe</th></tr></thead><tbody>'
               + "".join(zeilen) + "</tbody></table></div>") if zeilen else '<p class="muted">Keine Aufträge für diese Auswahl.</p>'
    formular = f"""<form method="get" action="/admin/auftraege" class="vw-filter">
      <label>Suche (Name, Nummer, Telefon, E-Mail)<input name="suche" value="{esc(f['suche'])}"></label>
      <label>Bestellt von<input type="date" name="bestellt_von" value="{esc(f['bestellt_von'])}"></label>
      <label>Bestellt bis<input type="date" name="bestellt_bis" value="{esc(f['bestellt_bis'])}"></label>
      <label>Abholung von<input type="date" name="abhol_von" value="{esc(f['abhol_von'])}"></label>
      <label>Abholung bis<input type="date" name="abhol_bis" value="{esc(f['abhol_bis'])}"></label>
      <label>Standort<select name="standort_filter">{_optionen(_standorte(), f['standort_filter'])}</select></label>
      <label>Produktart<select name="produktart">{_optionen(au.PRODUKTARTEN, f['produktart'])}</select></label>
      <label>Bearbeitung<select name="status">{_optionen(au.STATUS_NAMEN.items(), f['status'])}</select></label>
      <label>Zahlung<select name="zahlung">{_optionen(au.ZAHL_NAMEN.items(), f['zahlung'])}</select></label>
      <label>Herkunft<select name="herkunft">{_optionen(au.HERKUENFTE, f['herkunft'])}</select></label>
      <button class="button primary" type="submit">Filtern</button> <a class="button" href="/admin/auftraege">Zurücksetzen</a></form>"""
    neu = """<details class="vw-box"><summary><b>Auftrag von Hand erfassen</b> (Telefon, Laden)</summary>
      <form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="manuell">
      <label>Name<input name="kunde_name" required></label><label>Telefon<input name="kunde_telefon"></label><label>E-Mail<input name="kunde_email" type="email"></label>
      <label>Abholdatum<input type="date" name="abholdatum"></label><label>Uhrzeit<input name="abholzeit" placeholder="10:00"></label>
      <label>Standort<select name="standort">""" + _optionen(_standorte(), "", "– wählen –") + """</select></label>
      <label>Produktart<select name="produktart">""" + _optionen(au.PRODUKTARTEN, "torte", "") + """</select></label>
      <label>Was wird bestellt?<input name="produkt" required></label><label>Sonderwunsch<textarea name="kundennotiz"></textarea></label>
      <button class="button primary" type="submit">Auftrag anlegen</button></form></details>"""
    return (_kopf("Aufträge", f"{len(liste)} Aufträge – alle Herkünfte in einer Liste (WordPress, neuer Shop, Vitrine, Eistonne, manuell)", "auftraege")
            + _meld(query) + formular + tabelle + neu)


def seite_aufgaben(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Aufgaben", "", "aufgaben") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung.</div>'
    liste = au.aufgaben_offen()
    if not liste:
        return _kopf("Offene Aufgaben", "", "aufgaben") + _meld(query) + '<p class="muted">Alles erledigt – keine offenen Aufgaben.</p>'
    zeilen = "".join(f'<tr><td><b>{esc(a["name"])}</b></td><td>{esc(a["titel"])}</td><td>{esc(a["seit"][:16])}</td><td><a class="button" href="{esc(a["ziel"])}">Öffnen</a></td></tr>' for a in liste)
    return (_kopf("Offene Aufgaben", f"{len(liste)} offen – bleiben sichtbar, bis sie wirklich erledigt sind", "aufgaben") + _meld(query)
            + f'<div class="vw-tabelle-hülle"><table class="vw-tabelle"><thead><tr><th>Art</th><th>Worum</th><th>Seit</th><th></th></tr></thead><tbody>{zeilen}</tbody></table></div>')


def karte_aufgaben():
    """Kachel für das Dashboard der Verwaltung."""
    liste = au.aufgaben_offen()
    zaehl = {}
    for a in liste:
        zaehl[a["name"]] = zaehl.get(a["name"], 0) + int(a.get("anzahl") or 1)
    inhalt = "".join(f"<li><b>{n}</b> × {esc(k)}</li>" for k, n in zaehl.items()) or "<li>Keine offenen Aufgaben.</li>"
    return (f'<section class="vw-karte"><h3>Offene Aufgaben <span class="vw-zahl">{len(liste)}</span></h3><ul>{inhalt}</ul>'
            '<a class="button primary" href="/admin/kundenbestellungen#offen">Alle ansehen</a></section>')


def _wert_zeile(name, wert):
    return f"<tr><th>{esc(name)}</th><td>{esc(wert)}</td></tr>"


AKTE = "/admin/kundenbestellung"      # die eine Auftragsakte (Kundenaufträge): Bestellung, Bearbeiten, Mailverlauf, Änderungswünsche, Rechnung, Verlauf


def _knopf_form(aktion, bid, text, klasse="button", extra=""):
    return (f'<form method="post" action="/admin/auftraege/aktion" style="display:inline"><input type="hidden" name="aktion" value="{aktion}">'
            f'<input type="hidden" name="id" value="{bid}">{extra}<button class="{klasse}">{text}</button></form>')


def akte_zusatz(h, bid, query):
    """Alles, was zur Auftragsakte gehört und über die Grunddaten (Posten, Kundschaft, Produktionsauftrag) hinausgeht."""
    e = au.laden(bid)
    if not e:
        return ""
    st = au.status_von(e)
    status = (f'<p>{_marke(au.STATUS_NAMEN[st], st)} · Zahlung: <b>{esc(au.ZAHL_NAMEN.get(e["zahl_bestaetigt"]))}</b> · '
              f'Produktion: <b>{esc(e["produktionsstatus"])}</b>'
              + (f' · abgeholt {esc(e["abgeholt_am"][:16])} von {esc(e["abgeholt_von"])} ({esc(e["abgeholt_standort"])})' if e["abholstatus"] == "abgeholt" else "")
              + (' · <b>Rechnung gewünscht</b>' + (f' (erledigt {esc(e["rechnung_erledigt_am"][:10])})' if e["rechnung_erledigt_am"] else " (noch offen)") if e["rechnung_noetig"] else " · Keine Rechnung gewünscht") + "</p>")
    knoepfe = []
    if e["rechnung_noetig"] and not e["rechnung_erledigt_am"]:
        knoepfe.append(_knopf_form("rechnung_erledigt", bid, "Rechnung ist erstellt", "button primary"))
    if any(a["art"] == "neue_bestellung" and a["ziel"].endswith(f"id={bid}") for a in au.aufgaben_offen()):
        knoepfe.append(_knopf_form("uebernommen", bid, "Neuen Auftrag übernommen", "button primary"))
    if e["storniert"]:
        knoepfe.append(_knopf_form("wiederherstellen", bid, "Stornierung zurücknehmen"))
    else:
        knoepfe.append(_knopf_form("stornieren", bid, "Stornieren", extra='<input name="grund" placeholder="Grund">'))
    standort_form = (f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="standort"><input type="hidden" name="id" value="{bid}">'
                     f'<label>Abholort festlegen<select name="standort">{_optionen(_standorte(), e["standort"] or "", "– wählen –")}</select></label><button class="button">Speichern</button></form>')
    drucken = f'<a class="button" href="{AKTE}/druck?id={bid}" target="_blank" rel="noopener">Bestellung drucken</a>'

    # ---- Bearbeiten
    felder_form = "".join(f'<label>{esc(n)}<input name="f_{k}" value="{esc(e.get(k) or "")}"{" type=date" if k == "abholdatum" else ""}></label>' for k, n in au.AENDERBARE_FELDER)
    posten_zeilen = "".join(
        f'<tr><td><input name="p_{p["id"]}_produkt" value="{esc(p["produkt"])}" aria-label="Produkt"></td>'
        f'<td><input name="p_{p["id"]}_variante" value="{esc(p["variante"] or "")}" placeholder="z. B. Größe" aria-label="Größe oder Variante"></td>'
        f'<td><input name="p_{p["id"]}_menge" value="{esc(f"{p["menge"]:g}")}" inputmode="decimal" size="4" aria-label="Menge"></td>'
        f'<td><input name="p_{p["id"]}_hinweis" value="{esc(p["hinweis"] or "")}" placeholder="Dekowunsch, Hinweis" aria-label="Dekowunsch oder Hinweis"></td>'
        f'<td class="vw-klein">{esc(_geld(p["gesamtpreis"]))}</td>'
        f'<td><label class="vw-haken-zeile"><input type="checkbox" name="p_{p["id"]}_weg" value="1"> entfernen</label></td></tr>' for p in e["posten"])
    bearbeiten = ""
    if not e["storniert"]:
        bearbeiten = (
            '<details class="vw-box" id="bearbeiten"><summary><b>Auftrag bearbeiten</b> (Termin, Kontakt, Größen, Dekowünsche, Posten)</summary>'
            f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="direkt"><input type="hidden" name="id" value="{bid}">'
            f'<h4>Termin und Kontakt</h4>{felder_form}<button class="button primary">Änderung speichern</button></form>'
            f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="posten"><input type="hidden" name="id" value="{bid}">'
            '<h4>Posten: Größe, Menge, Dekowunsch</h4><div class="vw-tabelle-wrap"><table class="vw-tabelle"><thead><tr><th>Produkt</th><th>Größe / Variante</th><th>Menge</th><th>Dekowunsch / Hinweis</th><th>Preis</th><th></th></tr></thead>'
            f'<tbody>{posten_zeilen}</tbody></table></div>'
            '<h4>Posten hinzufügen</h4><label>Produkt<input name="neu_produkt"></label><label>Größe / Variante<input name="neu_variante"></label>'
            '<label>Menge<input name="neu_menge" value="1" inputmode="decimal"></label><label>Preis gesamt (€)<input name="neu_preis" value="0" inputmode="decimal"></label>'
            '<label>Dekowunsch / Hinweis<input name="neu_hinweis"></label>'
            f'<h4>Summe</h4><label>Summe (€), nur ausfüllen, wenn sie sich bewusst ändern soll<input name="summe" placeholder="{esc(_geld(e["summe"]))}" inputmode="decimal"></label>'
            '<p class="vw-klein">Preise ändern sich nie von allein: Größe, Menge oder Dekowunsch zu ändern lässt Summe und Preise stehen. Die Produktionsaufgaben passen sich an, jede Änderung steht im Verlauf.</p>'
            '<button class="button primary">Posten speichern</button></form></details>')

    # ---- Änderungswünsche
    wl = au.wuensche(None, bid)
    wunsch_html = []
    for w in wl:
        felder = "".join(f'<li>{esc(au.AENDERBARE_NAMEN.get(k, k))}: <s>{esc(w["original"].get(k, ""))}</s> → <b>{esc(v)}</b></li>' for k, v in w["wunsch"].items())
        kopf = f'<b>{esc(w["mitarbeiter"])}</b> ({esc(w["standort"])}), {esc(w["erfasst_am"][:16])} – {esc(w["status"])}'
        if w["status"] == "offen":
            felder_form2 = "".join(f'<label>{esc(n)}<input name="f_{k}" value="{esc(w["wunsch"].get(k, w["original"].get(k, "")))}"></label>' for k, n in au.AENDERBARE_FELDER)
            aktionen = (f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="entscheiden"><input type="hidden" name="id" value="{bid}"><input type="hidden" name="wunsch" value="{w["id"]}">'
                        f'{felder_form2}<label>Interner Kommentar<input name="kommentar"></label>'
                        '<button class="button primary" name="entscheidung" value="genehmigt">Genehmigen (mit obigen Werten)</button> '
                        '<button class="button" name="entscheidung" value="abgelehnt">Ablehnen</button></form>')
        else:
            aktionen = f'<span class="vw-klein">Entschieden von {esc(w["entschieden_von"])} am {esc((w["entschieden_am"] or "")[:16])}. {esc(w["kommentar"])}</span>'
        wunsch_html.append(f'<div class="vw-box">{kopf}<p>{esc(w["wunsch_text"])}</p><ul>{felder}</ul><p class="vw-klein">{esc(w["bemerkung"])}</p>{aktionen}</div>')

    # ---- Verlauf
    namen = {"angelegt": "Angelegt", "abholung": "Abholung/Zahlung", "aenderungswunsch": "Änderungswunsch erfasst", "aenderung_genehmigt": "Änderung übernommen",
             "aenderung_abgelehnt": "Änderung abgelehnt", "storniert": "Storniert", "wiederhergestellt": "Stornierung zurückgenommen", "rechnung_erledigt": "Rechnung erstellt",
             "standort": "Abholort geändert", "uebernommen": "Auftrag übernommen", "posten_geaendert": "Posten geändert"}
    vl = "".join(f'<tr><td>{esc(v["zeit"][:16])}</td><td>{esc(namen.get(v["art"], v["art"]))}</td><td>{esc(v["wer"])} {esc(v["standort"])}</td><td class="vw-klein">{esc(v["vorher"] or "")} → {esc(v["nachher"] or "")} {esc(v["bemerkung"])}</td></tr>' for v in au.verlauf(bid))

    # ---- Mailverlauf wie ein Gespräch: ältestes oben, eigene Mails rechts eingerückt
    mails = []
    for m in mb.mails_zum_auftrag(bid):
        aus = m["richtung"] == "aus"
        an = "".join(f' <a href="/admin/auftrag/anhang?id={a["id"]}">📎 {esc(a["dateiname"])}</a>' for a in m["anhaenge"])
        rand = "margin-left:2.5rem" if aus else "margin-right:2.5rem"
        mails.append(f'<div class="vw-box" style="{rand}"><b>{"→ Von uns gesendet" if aus else "← Antwort der Kundschaft"}</b> · {esc((m["datum"] or "")[:16])} · {esc(m["absender"])}<br>'
                     f'<b>{esc(m["betreff"])}</b><pre style="white-space:pre-wrap">{esc(mb.lesbar(m["text"])[:4000])}</pre>{an}</div>')
    vorl = mb.vorlagen()
    vorl_opt = "".join(f'<option value="{v["id"]}">{esc(v["name"])}</option>' for v in vorl)
    vorsch = _p(query, "vorlage")
    betreff, text = "", ""
    for v in vorl:
        if vorsch == str(v["id"]):
            betreff, text = mb.vorlage_fuellen(v, e)
    antwort = ((f'<form method="get" action="{AKTE}"><input type="hidden" name="id" value="{bid}"><label>Vorlage laden<select name="vorlage"><option value="">–</option>{vorl_opt}</select></label><button class="button">Laden</button></form>'
                f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="antworten"><input type="hidden" name="id" value="{bid}">'
                f'<label>Betreff<input name="betreff" value="{esc(betreff)}"></label><label>Text<textarea name="text" rows="8">{esc(text)}</textarea></label>'
                f'<button class="button primary">An {esc(e["kunde_email"])} senden</button></form>') if e["kunde_email"] else '<p class="muted">Keine E-Mail-Adresse hinterlegt. Unter „Auftrag bearbeiten“ eintragen.</p>')
    versand = []
    for v in mb.versandliste(bid):
        knopf = lambda a, t, cls="button": _knopf_form(a, bid, t, cls, extra=f'<input type="hidden" name="versand" value="{v["id"]}">')
        akt = ""
        if v["wirksam"] == "unklar":
            akt = knopf("versand_pruefen", "Im Gesendet-Ordner nachsehen") + knopf("versand_gesendet", "Ist angekommen") + knopf("versand_nicht_gesendet", "Wurde nicht gesendet (erneutes Senden erlauben)")
        elif v["wirksam"] in ("fehlgeschlagen", "ausstehend"):
            akt = knopf("versand_wiederholen", "Erneut senden", "button primary")
        elif v["nacharbeit"]:
            akt = knopf("versand_nacharbeit", "Ablage nachholen")
        versand.append(f'<div class="vw-box"><b>{esc(v["text"])}</b> · {esc(v["erstellt_am"][:16])} · {esc(v["betreff"])}'
                       f'{(" · Gesendet-Ordner: " + ("ok" if v["archiv_status"] == "erledigt" else "fehlt noch")) if v["wirksam"] == "gesendet" else ""}'
                       f'{("<br><span class=vw-klein>" + esc(v["fehler"]) + "</span>") if v["fehler"] and v["wirksam"] != "gesendet" else ""}<br>{akt}</div>')
    abrufen = _knopf_form("mail_abrufen_akte", bid, "Postfach jetzt abrufen")
    return (f'<style>.vw-akte h3{{margin-top:1.4rem}}</style><div class="vw-akte">'
            f'<h3>Stand und Aktionen</h3>{status}<p>{drucken} {" ".join(knoepfe)}</p>{standort_form}'
            f'{bearbeiten}'
            f'<h3 id="aenderungen">Änderungswünsche der Standorte</h3>{"".join(wunsch_html) or "<p class=muted>Keine.</p>"}'
            f'<h3 id="mails">E-Mail-Verlauf mit der Kundschaft</h3>{"".join(versand)}{"".join(mails) or "<p class=muted>Noch keine E-Mails zu diesem Auftrag.</p>"}'
            f'<h4>Antworten</h4>{antwort}<p>{abrufen}</p>'
            f'<h3>Verlauf</h3><table class="vw-tabelle"><thead><tr><th>Zeit</th><th>Was</th><th>Wer</th><th>Einzelheiten</th></tr></thead><tbody>{vl}</tbody></table></div>')


def offene_vorgaenge_box():
    """Ersetzt die frühere Seite „Änderungswünsche und Rechnungen“: offene Vorgänge stehen oben in den Kundenaufträgen und führen in die Akte."""
    liste = au.aufgaben_offen()
    try:
        ungeklaert = mb.ungeklaerte_anzahl()
    except Exception:
        ungeklaert = 0
    links = ('<p><a class="button" href="/admin/auftraege">Auftragsliste mit Filtern</a> '
             f'<a class="button" href="/admin/auftraege/mails">E-Mails ohne Zuordnung{f" ({ungeklaert})" if ungeklaert else ""}</a> '
             '<a class="button" href="/admin/auftraege/vorlagen">Mailvorlagen</a></p>')
    if not liste:
        return f'<section class="vw-karte" id="offen"><h3>Offene Vorgänge</h3><p class="muted">Keine offenen Änderungswünsche, Rechnungen oder Mails.</p>{links}</section>'
    zeilen = "".join(f'<li><b>{esc(a["name"])}</b>: {esc(a["titel"])} <span class="vw-klein">seit {esc(a["seit"][:10])}</span> <a class="button" href="{esc(a["ziel"])}">Öffnen</a></li>' for a in liste[:30])
    mehr = f'<li class="vw-klein">… und {len(liste) - 30} weitere</li>' if len(liste) > 30 else ""
    return f'<section class="vw-karte" id="offen"><h3>Offene Vorgänge <span class="vw-zahl">{len(liste)}</span></h3><ul>{zeilen}{mehr}</ul>{links}</section>'


def druck_html(h, bid):
    """Komplette Bestellung als Druckseite (Papier/PDF über den Druckdialog). Nur mit Recht; enthält Preise und Kontaktdaten."""
    e = au.laden(bid)
    if not e:
        return None
    posten = "".join(f'<tr><td>{esc(p["produkt"])}</td><td>{esc(p["variante"] or "")}</td><td class="r">{esc(f"{p["menge"]:g}")}</td><td class="r">{esc(_geld(p["einzelpreis"]))}</td>'
                     f'<td class="r">{esc(_geld(p["gesamtpreis"]))}</td><td>{esc(p["hinweis"] or "")}</td></tr>' for p in e["posten"])
    zeile = lambda n, w: f'<tr><th>{esc(n)}</th><td>{esc(w)}</td></tr>' if str(w or "").strip() else ""
    stamm = "".join([zeile("Kundschaft", e["kunde_name"]), zeile("Telefon", e["kunde_telefon"]), zeile("E-Mail", e["kunde_email"]), zeile("Adresse", e.get("kunde_adresse")),
                     zeile("Abholung", f"{_datum(e['abholdatum'])} {e['abholzeit'] or ''}".strip()), zeile("Abholort", e["standort"]), zeile("Rückgabe (Miete)", e["rueckgabe"]),
                     zeile("Zahlart", e["zahlart"]), zeile("Zahlung", au.ZAHL_NAMEN.get(e["zahl_bestaetigt"], "")), zeile("Rechnung", "gewünscht" if e["rechnung_noetig"] else ""),
                     zeile("Herkunft", au.herkunft_name(e)), zeile("Bestellt am", (e["bestellt_am"] or e["eingegangen_am"] or "")[:16])])
    sonder = (f'<h2>Sonderwunsch der Kundschaft</h2><p class="box">{esc(e["kundennotiz"])}</p>' if e["kundennotiz"] else "")
    storno = '<p class="storno">STORNIERT</p>' if e["storniert"] else ""
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Bestellung {esc(e["bestellnummer"])}</title><meta name="robots" content="noindex">'
            '<style>body{font-family:system-ui,Arial,sans-serif;margin:2rem;color:#222}h1{margin:0 0 .2rem}h2{margin:1.4rem 0 .4rem;font-size:1.1rem}'
            'table{border-collapse:collapse;width:100%}th,td{border:1px solid #bbb;padding:.35rem .5rem;text-align:left;vertical-align:top}th{background:#f3f3f3}'
            '.r{text-align:right}.box{border:1px solid #bbb;padding:.6rem;white-space:pre-wrap}.storno{color:#b00;font-weight:700;font-size:1.4rem}'
            '.klein{color:#555;font-size:.85rem}.nodruck{margin-bottom:1rem}@media print{.nodruck{display:none}body{margin:0}}</style></head><body>'
            '<div class="nodruck"><button onclick="window.print()">Drucken</button> <a href="' + AKTE + f'?id={bid}">Zurück zum Auftrag</a></div>'
            f'<h1>OPA PETERS · Bestellung {esc(e["bestellnummer"])}</h1><p class="klein">Ausgedruckt am {esc(datetime.now().strftime("%d.%m.%Y %H:%M"))}</p>{storno}'
            f'<h2>Angaben</h2><table>{stamm}</table><h2>Bestellte Posten</h2>'
            '<table><thead><tr><th>Produkt</th><th>Größe / Variante</th><th class="r">Menge</th><th class="r">Einzel</th><th class="r">Gesamt</th><th>Dekowunsch / Hinweis</th></tr></thead>'
            f'<tbody>{posten}<tr><th colspan="4">Summe</th><th class="r">{esc(_geld(e["summe"]))}</th><td></td></tr></tbody></table>{sonder}</body></html>')


def seite_detail(h, query):
    """Die frühere Einzelseite gibt es nicht mehr; die Verwaltung leitet auf die Auftragsakte um (Adresse bleibt für alte Links gültig)."""
    return _kopf("Auftrag", "", "auftraege") + f'<p><a class="button" href="{AKTE}?id={esc(_p(query, "id"))}">Zum Auftrag</a></p>'


MAILS_JE_SEITE = 50


def seite_mails(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("E-Mails", "", "mails") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung.</div>'
    anzahl = mb.ungeklaerte_anzahl()
    liste = mb.ungeklaerte_mails(MAILS_JE_SEITE)
    teile = []
    for m in liste:
        vorschl = "".join(f'<form method="post" action="/admin/auftraege/aktion" style="display:inline"><input type="hidden" name="aktion" value="mail_zuordnen"><input type="hidden" name="mail" value="{m["id"]}"><input type="hidden" name="id" value="{b}"><button class="button">Zu Auftrag {b} zuordnen</button></form>' for b in m["vorschlag"])
        text = mb.lesbar(m["text"])
        hinweis = f' · {esc(m["zuordnung_grund"])}' if m["zuordnung_grund"] else ""
        teile.append(f'<div class="vw-box mt-mail" id="m{m["id"]}"><b>{esc(m["betreff"] or "(ohne Betreff)")}</b><br><span class="vw-klein">{esc(m["absender"])} · {esc((_datum(m["datum"]) + " " + (m["datum"] or "")[11:16]).strip())}{hinweis}</span>'
                     f'<div class="mt-text">{esc(text[:1500])}{" …" if len(text) > 1500 else ""}</div>{("<p>Vorschlag (bitte prüfen): " + vorschl + "</p>") if vorschl else ""}'
                     f'<div class="mt-aktionen"><form method="post" action="/admin/auftraege/aktion" class="vw-inline-form"><input type="hidden" name="aktion" value="mail_zuordnen"><input type="hidden" name="mail" value="{m["id"]}">'
                     f'<label>Auftrags-Nr. (intern)<input name="id" inputmode="numeric" class="mt-nr"></label><button class="button primary">Zuordnen</button></form>'
                     f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="mail_ignorieren"><input type="hidden" name="mail" value="{m["id"]}"><button class="button">Kein Kundenauftrag</button></form></div></div>')
    abruf = ('<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="mail_abrufen"><button class="button primary">Postfach jetzt abrufen</button>'
             f' <span class="vw-klein muted">holt die Mails der letzten {mb.HAND_ABRUF_TAGE} Tage</span></form>')
    abruf += _automatik_hinweis()
    sammel = ""
    if anzahl:
        heute = datetime.now().strftime("%Y-%m-%d")
        sammel = ('<details class="vw-box"><summary><b>Viele alte Mails auf einmal abhaken</b></summary>'
                  '<p class="vw-klein">Markiert alle E-Mails dieser Liste, die bis zu dem Tag eingegangen sind, als „Kein Kundenauftrag“. '
                  'Gelöscht wird nichts – jede Mail steht danach unten unter „Aussortiert“ und lässt sich einzeln zurückholen.</p>'
                  '<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="mail_alle_ignorieren">'
                  f'<label>Eingegangen bis einschließlich <input type="date" name="bis" value="{heute}" max="{heute}" required class="mt-datum"></label> '
                  '<button class="button">Alle diese als „Kein Kundenauftrag“ markieren</button></form></details>')
    mehr = (f'<p class="vw-klein muted">Angezeigt werden die neuesten {MAILS_JE_SEITE} von {anzahl}. Wenn Sie diese erledigt haben, erscheinen die nächsten.</p>'
            if anzahl > len(liste) else "")
    weg = mb.aussortierte_mails(100)
    weg_zahl = mb.aussortiert_anzahl() if weg else 0
    aussortiert = ""
    if weg:
        zeilen = "".join(f'<li><b>{esc(w["betreff"] or "(ohne Betreff)")}</b> <span class="vw-klein">{esc(w["absender"])} · {esc(_datum(w["datum"]))} · '
                         f'{esc(w["zuordnung_grund"] if w["zuordnung_status"] == "aussortiert" else "Kein Kundenauftrag")}</span> '
                         f'<form method="post" action="/admin/auftraege/aktion" style="display:inline"><input type="hidden" name="aktion" value="mail_zurueckholen">'
                         f'<input type="hidden" name="mail" value="{w["id"]}"><button class="button">Zurückholen</button></form></li>' for w in weg)
        aussortiert = (f'<details class="vw-box"><summary><b>Aussortiert</b> ({weg_zahl}) – Newsletter, Werbung, automatische Mails und „Kein Kundenauftrag“</summary>'
                       f'<ul>{zeilen}</ul>{f"<p class=vw-klein>… die neuesten 100 von {weg_zahl}</p>" if weg_zahl > 100 else ""}</details>')
    return (_kopf("E-Mails ohne sichere Zuordnung", f"{anzahl} offen", "mails") + _meld(query) + abruf + sammel + mehr
            + ("".join(teile) or '<p class="muted">Alle E-Mails sind zugeordnet.</p>') + aussortiert)


def _automatik_hinweis():
    """Eine Zeile: ob und wann das Kundenpostfach zuletzt automatisch abgerufen wurde."""
    st = mb.AUTOMATIK
    if not st.get("minuten"):
        return '<p class="vw-klein muted">Automatischer Abruf: ausgeschaltet.</p>'
    zuletzt = f' Zuletzt: {esc(st["letzter_lauf"][:16])} – {esc(st["meldung"])}' if st.get("letzter_lauf") else f' ({esc(st.get("meldung", ""))})'
    return f'<p class="vw-klein{" fehler" if st.get("fehler") else " muted"}">Das Postfach wird alle {int(st["minuten"])} Minuten automatisch abgerufen.{zuletzt}</p>'


def seite_vorlagen(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Vorlagen", "", "vorlagen") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung.</div>'
    teile = []
    for v in mb.vorlagen() + [{"id": 0, "name": "", "betreff": "", "text": ""}]:
        loe = f'<button class="button" name="aktion" value="vorlage_loeschen">Löschen</button>' if v["id"] else ""
        teile.append(f'<form method="post" action="/admin/auftraege/aktion" class="vw-box"><input type="hidden" name="vid" value="{v["id"]}">'
                     f'<label>Name<input name="name" value="{esc(v["name"])}"></label><label>Betreff<input name="betreff" value="{esc(v["betreff"])}"></label>'
                     f'<label>Text<textarea name="text" rows="6">{esc(v["text"])}</textarea></label><button class="button primary" name="aktion" value="vorlage_speichern">{"Speichern" if v["id"] else "Neue Vorlage anlegen"}</button> {loe}</form>')
    return (_kopf("Antwortvorlagen", "Platzhalter: {kunde_name} {bestellnummer} {abholdatum} {abholzeit} {standort} {rueckgabe}", "vorlagen") + _meld(query) + "".join(teile)
            + '<p class="muted">KI-Entwürfe sind vorbereitet, aber ausgeschaltet: Es werden keine Kundendaten an externe Dienste übertragen und es entstehen keine Kosten.</p>')


def anhang_antwort(h, query):
    """-> (Bytes, Name) oder wirft mb.Fehler. Nur Verwaltung mit Recht; nur Auftragsbereich."""
    if not h.darf("kundenauftraege.verwalten"):
        raise mb.Fehler("Kein Zugriff.")
    return mb.anhang_holen(int(_p(query, "id") or 0), ("auftrag",))


# ------------------------------------------------------------------ Aktionen der Verwaltung

AKTIONEN = {"/admin/auftraege/aktion"}


def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    if not h.darf("kundenauftraege.verwalten"):
        return ("/admin", "", "Dafür fehlt die Berechtigung.")
    art = _w(form, "aktion")
    try:
        bid = int(_w(form, "id") or 0)
    except ValueError:
        bid = 0
    ziel = f"{AKTE}?id={bid}" if bid else "/admin/auftraege"
    try:
        if art == "manuell":
            daten = {k: _w(form, k) for k in ("kunde_name", "kunde_telefon", "kunde_email", "abholdatum", "abholzeit", "standort", "kundennotiz")}
            daten["posten"] = [{"produkt": _w(form, "produkt") or "Ohne Bezeichnung", "menge": 1, "produktart": _w(form, "produktart")}]
            ok, meldung, nid = au.manuell_anlegen(daten, wer)
            if not ok:
                return ("/admin/auftraege", "", meldung)
            return (f"{AKTE}?id={nid}", "Auftrag angelegt.", "")
        if art == "stornieren":
            return (ziel, au.stornieren(bid, wer, _w(form, "grund")), "")
        if art == "wiederherstellen":
            return (ziel, au.wiederherstellen(bid, wer), "")
        if art == "rechnung_erledigt":
            au.rechnung_erledigt(bid, wer)
            return (ziel, "Rechnung als erstellt vermerkt.", "")
        if art == "uebernommen":
            au.neue_bestellung_erledigen(bid, wer)
            return (ziel, "Aufgabe erledigt.", "")
        if art == "standort":
            au.standort_setzen(bid, _w(form, "standort"), wer)
            return (ziel, "Abholort gespeichert.", "")
        if art == "entscheiden":
            felder = {k: _w(form, "f_" + k) for k, _ in au.AENDERBARE_FELDER}
            wid = int(_w(form, "wunsch") or 0)
            ent = _w(form, "entscheidung")
            return (ziel, au.aenderung_entscheiden(wid, ent, wer, _w(form, "kommentar"), bearbeitet=felder if ent == "genehmigt" else None), "")
        if art == "direkt":
            felder = {k: _w(form, "f_" + k) for k, _ in au.AENDERBARE_FELDER if ("f_" + k) in form}
            return (ziel + "#bearbeiten", au.direkt_aendern(bid, felder, wer), "")
        if art == "posten":
            zeilen, weg = {}, set()
            for k in form:
                m = re.fullmatch(r"p_(\d+)_(produkt|variante|menge|hinweis|weg)", str(k))
                if not m:
                    continue
                pid, feld = int(m.group(1)), m.group(2)
                if feld == "weg":
                    if _w(form, k):
                        weg.add(pid)
                else:
                    zeilen.setdefault(pid, {})[feld] = _w(form, k)
            neu = {n: _w(form, "neu_" + n) for n in ("produkt", "variante", "menge", "preis", "hinweis")}
            return (ziel + "#bearbeiten", au.posten_aendern(bid, zeilen, neu, weg, _w(form, "summe"), wer), "")
        if art == "mail_abrufen_akte":
            pf, konto, _ = H["postfach"]("kunden_abruf")
            neu_m, dop = mb.abrufen(pf, konto, "auftrag", mb.hand_abruf_seit())
            nach = _nacharbeit_senden()
            return (ziel + "#mails", f"{neu_m} neue Nachrichten, {dop} schon bekannt." + (f" {nach} Versand-Einträge nachbearbeitet." if nach else ""), "")
        if art == "antworten":
            pf, konto, adresse = H["postfach"]("kunden_senden")
            return (ziel, mb.antworten(pf, konto, adresse, bid, _w(form, "betreff"), _w(form, "text"), wer), "")
        if art in ("versand_pruefen", "versand_gesendet", "versand_nicht_gesendet", "versand_wiederholen", "versand_nacharbeit"):
            pf, konto, _ = H["postfach"]("kunden_senden")
            vid = int(_w(form, "versand") or 0)
            if art == "versand_pruefen":
                return (ziel, mb.versand_pruefen(pf, vid), "")
            if art == "versand_gesendet":
                return (ziel, mb.versand_entscheiden(vid, "gesendet", wer), "")
            if art == "versand_nicht_gesendet":
                return (ziel, mb.versand_entscheiden(vid, "nicht_gesendet", wer), "")
            if art == "versand_wiederholen":
                return (ziel, mb.versand_wiederholen(pf, konto, vid, wer), "")
            return (ziel, f"{mb.nacharbeit(pf)} Einträge nachbearbeitet.", "")
        if art == "mail_zuordnen":
            mb.zuordnen(int(_w(form, "mail") or 0), bid, wer)
            return ("/admin/auftraege/mails", "Zugeordnet.", "")
        if art == "mail_ignorieren":
            mb.ignorieren(int(_w(form, "mail") or 0))
            return ("/admin/auftraege/mails", "Als „kein Kundenauftrag“ markiert.", "")
        if art == "mail_alle_ignorieren":
            n = mb.alle_ignorieren(_w(form, "bis"), wer)
            return ("/admin/auftraege/mails", f"{n} E-Mail{'s' if n != 1 else ''} als „kein Kundenauftrag“ markiert. Sie stehen unten unter „Aussortiert“ und lassen sich zurückholen.", "")
        if art == "mail_zurueckholen":
            mb.zurueckholen(int(_w(form, "mail") or 0))
            return ("/admin/auftraege/mails", "Zurück in der Liste „ohne Zuordnung“.", "")
        if art == "mail_abrufen":
            pf, konto, _ = H["postfach"]("kunden_abruf")
            neu, dop = mb.abrufen(pf, konto, "auftrag", mb.hand_abruf_seit())
            nach = _nacharbeit_senden()
            return ("/admin/auftraege/mails", f"{neu} neue Nachrichten, {dop} schon bekannt." + (f" {nach} Versand-Einträge nachbearbeitet." if nach else ""), "")
        if art == "vorlage_speichern":
            mb.vorlage_speichern(int(_w(form, "vid") or 0), _w(form, "name"), _w(form, "betreff"), str(form.get("text", "")))
            return ("/admin/auftraege/vorlagen", "Vorlage gespeichert.", "")
        if art == "vorlage_loeschen":
            mb.vorlage_loeschen(int(_w(form, "vid") or 0))
            return ("/admin/auftraege/vorlagen", "Vorlage gelöscht.", "")
    except (au.Fehler, mb.Fehler) as f:
        return (ziel, "", str(f))
    return ("/admin/auftraege", "", "Unbekannte Aktion.")


def postfach_aus_konfiguration(zweck="kunden_abruf"):
    """Echtes Postfach für einen Zweck (Einstellungen → Mailkonten; ohne Zuordnung wie bisher das erste Konto der Datei).
    Im Testbetrieb (TEST_MODUS=1) wird nie verbunden."""
    return mb.postfach_fuer(zweck)


def _nacharbeit_senden():
    """Versand-Nacharbeit über das Konto, das Antworten sendet (dort liegt der Gesendet-Ordner). Ohne Sendekonto: nichts zu tun."""
    try:
        pf, _, _ = H["postfach"]("kunden_senden")
    except mb.Fehler:
        return 0
    return mb.nacharbeit(pf)


# ================================================================== Standort

def standort_start(standort, query):
    """Heutige Abholungen und Suche. ``standort`` = (id, name). Gibt Textkörper zurück."""
    suche = _p(query, "suche")
    tag = _p(query, "tag")
    heute_liste = au.heutige_abholungen(standort)
    zeilen = "".join(_standort_zeile(e) for e in heute_liste)
    heute = f'<h3>Heute abzuholen ({len(heute_liste)})</h3>' + (f'<table class="vw-tabelle"><tbody>{zeilen}</tbody></table>' if zeilen else '<p class="muted">Heute stehen keine Abholungen an.</p>')
    ergebnis = ""
    if suche or tag:
        liste = au.uebersicht({"suche": suche, "abhol_von": tag, "abhol_bis": tag}, standort=standort, mit_kontakt=False)
        ergebnis = f'<h3>Suchergebnis ({len(liste)})</h3>' + (f'<table class="vw-tabelle"><tbody>{"".join(_standort_zeile(e) for e in liste)}</tbody></table>' if liste else '<p class="muted">Nichts gefunden.</p>')
    form = (f'<form method="get" action="/standort/auftraege" class="vw-filter"><label>Name oder Auftragsnummer<input name="suche" value="{esc(suche)}"></label>'
            f'<label>Tag<input type="date" name="tag" value="{esc(tag)}"></label><button class="button primary">Suchen</button></form>')
    msg = f'<p class="success">{esc(_p(query, "msg"))}</p>' if _p(query, "msg") else ""
    err = f'<p class="error">{esc(_p(query, "error"))}</p>' if _p(query, "error") else ""
    return f'<section class="box"><h2>Kundenaufträge – {esc(standort[1])}</h2>{msg}{err}{form}{heute}{ergebnis}</section>'


def _standort_zeile(e):
    st = au.status_von(e)
    return (f'<tr><td><b>{esc(e["abholzeit"] or "–")}</b></td><td><a href="/standort/auftrag?id={e["id"]}">{esc(e["kunde_name"])}</a><br><span class="vw-klein">{esc(e["bestellnummer"])} · {esc(_datum(e["abholdatum"]))}</span></td>'
            f'<td>{esc("; ".join(str(int(p["menge"])) + "× " + p["produkt"] for p in e["posten"][:3]))}</td><td>{_marke(au.STATUS_NAMEN[st], st)}<br><span class="vw-klein">{esc(au.ZAHL_NAMEN.get(e["zahl_bestaetigt"], ""))}</span></td></tr>')


def standort_detail(standort, query):
    try:
        bid = int(_p(query, "id"))
    except ValueError:
        bid = 0
    e = au.laden(bid, standort=standort, mit_kontakt=False)
    if not e:
        return '<section class="box narrow"><p class="error">Diesen Auftrag gibt es an Ihrem Standort nicht.</p><a class="button" href="/standort/auftraege">Zurück</a></section>'
    # Telefonnummer darf der Standort für die Abholung sehen (Rückfragen); E-Mail, Adresse, interne Notizen nicht
    voll = au.laden(bid, standort=standort, mit_kontakt=True)
    st = au.status_von(e)
    posten = "".join(f'<tr><td>{esc(p["menge"])}×</td><td>{esc(p["produkt"])} {esc(p["variante"])}<br><span class="vw-klein">{esc(p["hinweis"])}</span></td></tr>' for e_ in [e] for p in e_["posten"])
    msg = f'<p class="success">{esc(_p(query, "msg"))}</p>' if _p(query, "msg") else ""
    err = f'<p class="error">{esc(_p(query, "error"))}</p>' if _p(query, "error") else ""
    offene = [w for w in au.wuensche("offen", bid)]
    wunsch = "".join(f'<li>{esc(w["wunsch_text"])} <span class="vw-klein">({esc(w["mitarbeiter"])}, wartet auf Verwaltung)</span></li>' for w in offene)
    felder = "".join(f'<label>{esc(n)} (neu)<input name="f_{k}" placeholder="{esc(voll.get(k) or "") if k != "kunde_email" else "neue Adresse"}"></label>' for k, n in au.AENDERBARE_FELDER if k != "kundennotiz")
    aktionen = ""
    if not e["storniert"]:
        if e["abholstatus"] != "abgeholt":
            aktionen += f"""<form method="post" action="/standort/auftrag/abholung" class="box"><h3>Abholung bestätigen</h3><input type="hidden" name="id" value="{bid}">
              <label><input type="checkbox" name="abgeholt" value="1" checked> abgeholt</label>
              <label>Zahlung<select name="zahlung"><option value="bezahlt">bei Abholung bezahlt</option><option value="bereits_bezahlt">bereits bezahlt</option><option value="offen">noch offen</option></select></label>
              <label><input type="checkbox" name="rechnung" value="1"> Kundschaft möchte eine Rechnung</label>
              <label>Ihre persönliche PIN<input name="pin" type="password" inputmode="numeric" autocomplete="off" required></label><button class="button primary">Bestätigen</button></form>"""
        else:
            aktionen += f'<p>Abgeholt von {esc(e["abgeholt_von"])} am {esc((e["abgeholt_am"] or "")[:16])}.</p>'
        aktionen += f"""<form method="post" action="/standort/auftrag/aenderung" class="box"><h3>Änderung melden</h3><p class="muted">Sie ändern den Auftrag nicht selbst. Die Verwaltung prüft Ihre Meldung.</p><input type="hidden" name="id" value="{bid}">
              <label>Was soll geändert werden?<textarea name="text"></textarea></label>{felder}
              <label>Interne Bemerkung<input name="bemerkung"></label><label>Ihre persönliche PIN<input name="pin" type="password" inputmode="numeric" autocomplete="off" required></label><button class="button primary">Änderung melden</button></form>"""
    return (f'<section class="box"><p><a href="/standort/auftraege">← zurück</a></p><h2>{esc(e["bestellnummer"])} – {esc(e["kunde_name"])}</h2>{msg}{err}'
            f'<p>Abholung: <b>{esc(_datum(e["abholdatum"]))} {esc(e["abholzeit"])}</b>{(" · Rückgabe " + esc(e["rueckgabe"])) if e["rueckgabe"] else ""}<br>Telefon: {esc(voll["kunde_telefon"])}<br>Sonderwunsch: {esc(e["kundennotiz"] or "–")}</p>'
            f'<p>{_marke(au.STATUS_NAMEN[st], st)} · {esc(au.ZAHL_NAMEN.get(e["zahl_bestaetigt"]))} · Summe {esc(_geld(e["summe"]))}</p>'
            f'<table class="vw-tabelle"><tbody>{posten}</tbody></table>{("<h3>Offene Änderungswünsche</h3><ul>" + wunsch + "</ul>") if wunsch else ""}{aktionen}</section>')


def standort_aktion(standort, path, form):
    """-> (Ziel, Meldung, Fehler)"""
    try:
        bid = int(_w(form, "id") or 0)
    except ValueError:
        bid = 0
    ziel = f"/standort/auftrag?id={bid}"
    try:
        if path == "/standort/auftrag/abholung":
            m = au.abholung_bestaetigen(bid, standort, _w(form, "pin"), bool(_w(form, "abgeholt")), _w(form, "zahlung") or "offen", bool(_w(form, "rechnung")))
            return ziel, m, ""
        if path == "/standort/auftrag/aenderung":
            felder = {k: _w(form, "f_" + k) for k, _ in au.AENDERBARE_FELDER if k != "kundennotiz"}
            au.aenderung_erfassen(bid, standort, _w(form, "pin"), _w(form, "text"), felder, _w(form, "bemerkung"))
            return ziel, "Danke – die Änderung wurde an die Verwaltung gemeldet.", ""
    except au.Fehler as f:
        return ziel, "", str(f)
    return "/standort/auftraege", "", "Unbekannte Aktion."


SEITEN = {"/admin/auftraege": seite_uebersicht, "/admin/offene-punkte": seite_aufgaben, "/admin/auftrag": seite_detail,
          "/admin/auftraege/mails": seite_mails, "/admin/auftraege/vorlagen": seite_vorlagen}
TITEL = {"/admin/auftraege": "Aufträge", "/admin/offene-punkte": "Offene Aufgaben", "/admin/auftrag": "Auftrag",
         "/admin/auftraege/mails": "E-Mails", "/admin/auftraege/vorlagen": "Vorlagen"}
