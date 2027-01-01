#!/usr/bin/env python3
"""AP07 – Seiten der Auftragsverwaltung (Verwaltung und Standorte).

Verwaltung (Recht ``kundenauftraege.verwalten``): Übersicht, Detail, Aufgaben, Mails, Vorlagen.
Standort (angemeldeter Standort, nur eigene Aufträge): heutige Abholungen, Suche, Detail, Abholung bestätigen, Änderung melden.
Nichts davon zeigt Einkaufspreise. Alle Texte aus Mails und Aufträgen werden maskiert ausgegeben.
"""
import html
import json
import os
import re
from datetime import datetime
from urllib.parse import quote_plus

import auftraege as au
import mailbasis as mb
import sammelbearbeitung as sb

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


REITER = [("auftraege", "Aufträge", "/admin/auftraege")]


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


def _standort_name(wert):
    """Gespeichert ist je nach Herkunft Kennung oder Name; in der Auswahl steht der Name."""
    for l in H["get_locations"]():
        if str(wert or "").lower() in (str(l["id"]).lower(), str(l["name"]).lower()):
            return l["name"]
    return ""


# ================================================================== Verwaltung

def seite_uebersicht(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Aufträge", "", "auftraege") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung „Kundenaufträge bearbeiten“.</div>'
    f = {k: _p(query, k) for k in ("bestellt_von", "bestellt_bis", "abhol_von", "abhol_bis", "standort_filter", "produktart", "status", "zahlung", "herkunft", "suche")}
    liste = au.uebersicht(f, mit_kontakt=True)
    zeilen = []
    for e in liste:
        zeilen.append(
            f'<tr{sb.zeile("auftraege", e["id"])}><td><a href="{AKTE}?id={e["id"]}"><b>{esc(e["bestellnummer"])}</b></a><br><span class="vw-klein">{esc(au.herkunft_name(e))}</span></td>'
            f'<td>{esc(e["kunde_name"])}<br><span class="vw-klein">{esc(e["kunde_telefon"])}</span></td>'
            f'<td>{esc(_datum(e["abholdatum"]))} {esc(au.KB.zeit_anzeige(e))}<br><span class="vw-klein">{esc(e["standort"] or "– kein Standort –")}</span></td>'
            f'<td>{esc(dict(au.PRODUKTARTEN).get(e["produktart"], e["produktart"] or ""))}</td>'
            f'<td>{au.KB.stand_marke(e)}<br><span class="vw-klein">{esc(au.ZAHL_NAMEN.get(e["zahl_bestaetigt"], ""))}{" · Rechnung gewünscht" if e["rechnung_noetig"] else ""}</span></td>'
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
      <label>Abholdatum<input type="date" name="abholdatum"></label><label>Uhrzeit<input name="abholzeit" placeholder="ab 12 Uhr"></label>
      <label>Abholort<select name="standort">""" + _optionen(_standorte(), au.abholort_fest(), "" if au.abholort_fest() else "– wählen –") + """</select></label>
      <label>Produktart<select name="produktart">""" + _optionen(au.PRODUKTARTEN, "torte", "") + """</select></label>
      <label>Was wird bestellt?<input name="produkt" required></label><label>Sonderwunsch<textarea name="kundennotiz"></textarea></label>
      <button class="button primary" type="submit">Auftrag anlegen</button></form></details>"""
    return (_kopf("Aufträge", f"{len(liste)} Aufträge – alle Herkünfte in einer Liste (WordPress, neuer Shop, Vitrine, Eistonne, manuell)", "auftraege")
            + _meld(query) + formular + tabelle + sb.leiste(h, "auftraege") + neu)


# Normale Neuaufträge bleiben in der Bestellübersicht. Alle anderen
# tatsächlichen Arbeitspunkte bleiben erhalten, aber nur bei Bedarf sichtbar.
WARN_ARTEN = {
    "uebergabe", "nacharbeit", "abgleich_fehler", "wunsch_haengt",
}


def auftragshinweise(liste=None):
    """Kompakte, einklappbare Hinweise. Keine Änderung an Aufträgen/Aufgaben."""
    try:
        aufgaben = au.aufgaben_offen() if liste is None else liste
    except Exception:
        return '<p id="offen" class="vw-meldung fehler" role="alert">Auftragswarnungen konnten nicht geprüft werden. Bitte System prüfen.</p>'
    gruppen = {}
    for a in aufgaben:
        if a["art"] in ("neue_bestellung", "mail_unklar", "mailversand"):
            continue
        gruppen.setdefault(a["art"], []).append(a)
    if not gruppen:
        return ""
    teile = []
    # Fehler zuerst; Rechnungswünsche und Änderungen bleiben erreichbar,
    # werden aber nicht als technische Fehler dargestellt.
    for art, gruppe in sorted(gruppen.items(), key=lambda item: (item[0] not in WARN_ARTEN, item[0])):
        kritisch = art in WARN_ARTEN or art not in ("rechnung", "aenderung")
        klasse = "kb-auftragswarnung kritisch" if kritisch else "kb-auftragswarnung"
        zeilen = "".join(
            f'<li><a href="{esc(a["ziel"])}">{esc(a["titel"] or a["name"])}</a>'
            f'<small>{esc((a["seit"] or "")[:10])}</small></li>'
            for a in gruppe
        )
        teile.append(f'<details class="{klasse}"><summary><b>{len(gruppe)} · {esc(gruppe[0]["name"])}</b>'
                     f'</summary><ul>{zeilen}</ul></details>')
    return '<section id="offen" class="kb-auftragshinweise" aria-label="Auftragshinweise">' + "".join(teile) + '</section>'


def auftragswerkzeuge():
    """Die bisherigen fachlichen Werkzeuge bleiben erreichbar, ohne Vorgangsliste."""
    return ('<details class="kb-werkzeuge"><summary>Weitere Auftragsfunktionen</summary>'
            '<div><a class="button" href="/admin/auftraege">Auftragsliste mit Filtern</a></div></details>')


def seite_aufgaben(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Aufträge", "", "auftraege") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung.</div>'
    return _kopf("Aufträge", "", "auftraege") + _meld(query) + auftragshinweise() + auftragswerkzeuge()


def _wert_zeile(name, wert):
    return f"<tr><th>{esc(name)}</th><td>{esc(wert)}</td></tr>"


AKTE = "/admin/kundenbestellung"      # die eine Auftragsakte (Kundenaufträge): Bestellung, Bearbeiten, Änderungswünsche, Rechnung, Verlauf


def _knopf_form(aktion, bid, text, klasse="button", extra=""):
    return (f'<form method="post" action="/admin/auftraege/aktion" style="display:inline"><input type="hidden" name="aktion" value="{aktion}">'
            f'<input type="hidden" name="id" value="{bid}">{extra}<button class="{klasse}">{text}</button></form>')


def neu_knoepfe(bid):
    """Drucken und Ablegen für einen neuen Auftrag (Auftragsliste und Auftragsakte). Gedruckt gilt er, sobald der Druckdialog aufgeht."""
    return (f'<a class="button primary" href="{AKTE}/druck?id={bid}&amp;sofort=1" target="_blank" rel="noopener" data-neu-druck>Drucken</a>'
            + _knopf_form("ablegen", bid, "Ablegen"))


# Der Druck läuft in einem eigenen Fenster: Wer zurückkommt, sieht den neuen Stand.
NEU_SKRIPT = ("<script>(function(){var w=false;document.addEventListener('click',function(e){if(e.target.closest&&e.target.closest('a[href*=\"/kundenbestellung/druck\"]'))w=true;});"
              "function z(){if(w&&document.visibilityState==='visible'){w=false;location.reload();}}"
              "document.addEventListener('visibilitychange',z);window.addEventListener('focus',function(){setTimeout(z,300);});})();</script>")


def neu_hinweis(bid):
    return ('<section class="kb-neu-hinweis"><p><span class="kb-neu-schild">NEU</span> Dieser Auftrag bleibt unter „Neu eingegangen“, bis er gedruckt oder abgelegt ist.</p>'
            f'<div class="kb-neu-knoepfe">{neu_knoepfe(bid)}</div></section>{NEU_SKRIPT}')


def akte_teile(h, bid, query):
    """Bausteine der Auftragsakte über die Grunddaten hinaus; kundenbestellungen.seite_detail setzt sie zusammen.

    dringend = offene Entscheidungen (immer sichtbar), aendern/wuensche/verlauf = eingeklappte Bereiche."""
    e = au.laden(bid)
    if not e:
        return {}
    status = (f'<p>{au.KB.stand_marke(e)} · Zahlung: <b>{esc(au.ZAHL_NAMEN.get(e["zahl_bestaetigt"]))}</b> · '
              f'Produktion: <b>{"abgeschlossen" if e["produziert"] else "nicht abgeschlossen"}</b>'
              + (f' · abgeholt {esc(e["abgeholt_am"][:16])} von {esc(e["abgeholt_von"])} ({esc(e["abgeholt_standort"])})' if e["abholstatus"] == "abgeholt" else "")
              + (' · <b>Rechnung gewünscht</b>' + (f' (erledigt {esc(e["rechnung_erledigt_am"][:10])})' if e["rechnung_erledigt_am"] else " (noch offen)") if e["rechnung_noetig"] else " · Keine Rechnung gewünscht") + "</p>")
    abholvermerk = (f'<p class="akte-hinweis ok">Abgeholt am {esc(_datum(e["abgeholt_am"]))} um {esc((e["abgeholt_am"] or "")[11:16])} Uhr in {esc(e["abgeholt_standort"])}, bestätigt von {esc(e["abgeholt_von"])}: '
                    f'<b>{esc(au.vermerk_text(e))}</b></p>' if e["abholstatus"] == "abgeholt" else "")
    knoepfe = []
    rechnung = ""
    if e["rechnung_noetig"] and not e["rechnung_erledigt_am"]:
        rechnung = f'<section class="akte-dringend"><p><b>Rechnung gewünscht</b>, noch nicht erstellt.</p>{_knopf_form("rechnung_erledigt", bid, "Rechnung ist erstellt")}</section>'
    if e["storniert"]:
        knoepfe.append(_knopf_form("wiederherstellen", bid, "Stornierung zurücknehmen"))
    else:
        knoepfe.append(_knopf_form("stornieren", bid, "Stornieren", extra='<input name="grund" placeholder="Grund">'))
    standort_form = (f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="standort"><input type="hidden" name="id" value="{bid}">'
                     f'<label>Abholort festlegen<select name="standort">{_optionen(_standorte(), _standort_name(e["standort"]), "– wählen –")}</select></label><button class="button">Speichern</button></form>')

    # ---- Bearbeiten
    feld_art = {"abholdatum": " type=date", "abholzeit": f' placeholder="{esc(au.KB.ZEIT_GENERELL)}"'}
    felder_form = "".join(f'<label>{esc(n)}<input name="f_{k}" value="{esc(e.get(k) or "")}"{feld_art.get(k, "")}></label>' for k, n in au.AENDERBARE_FELDER)
    posten_zeilen = "".join(
        f'<tr><td><input name="p_{p["id"]}_produkt" value="{esc(p["produkt"])}" aria-label="Produkt" style="min-width:11rem"></td>'
        f'<td><input name="p_{p["id"]}_variante" value="{esc(p["variante"] or "")}" placeholder="z. B. Größe" aria-label="Größe oder Variante"></td>'
        f'<td><input name="p_{p["id"]}_menge" value="{esc(f"{p["menge"]:g}")}" inputmode="decimal" size="4" aria-label="Menge"></td>'
        f'<td><input name="p_{p["id"]}_hinweis" value="{esc(p["hinweis"] or "")}" placeholder="Dekowunsch, Hinweis" aria-label="Dekowunsch oder Hinweis"></td>'
        f'<td><input type="date" name="p_{p["id"]}_abholdatum" value="{esc(p["abholdatum"] or "")}" aria-label="Abweichender Abholtag"></td>'
        f'<td class="vw-klein">{esc(_geld(p["gesamtpreis"]))}</td>'
        f'<td><label class="vw-haken-zeile"><input type="checkbox" name="p_{p["id"]}_weg" value="1"> entfernen</label></td></tr>' for p in e["posten"])
    bearbeiten = ""
    if not e["storniert"]:
        bearbeiten = (
            '<details class="vw-box" id="bearbeiten" open><summary><b>Auftrag bearbeiten</b> (Termin, Kontakt, Größen, Dekowünsche, Posten)</summary>'
            f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="direkt"><input type="hidden" name="id" value="{bid}">'
            f'<h4>Termin und Kontakt</h4>{felder_form}<button class="button primary">Änderung speichern</button></form>'
            f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="posten"><input type="hidden" name="id" value="{bid}">'
            '<h4>Posten: Größe, Menge, Dekowunsch</h4><div class="vw-tabelle-wrap"><table class="vw-tabelle"><thead><tr><th>Produkt</th><th>Größe / Variante</th><th>Menge</th><th>Dekowunsch / Hinweis</th><th>Abholtag, falls abweichend</th><th>Preis</th><th></th></tr></thead>'
            f'<tbody>{posten_zeilen}</tbody></table></div>'
            '<h4>Posten hinzufügen</h4><label>Produkt<input name="neu_produkt"></label><label>Größe / Variante<input name="neu_variante"></label>'
            '<label>Menge<input name="neu_menge" value="1" inputmode="decimal"></label><label>Preis gesamt (€)<input name="neu_preis" value="0" inputmode="decimal"></label>'
            '<label>Dekowunsch / Hinweis<input name="neu_hinweis"></label>'
            f'<h4>Summe</h4><label>Summe (€), nur ausfüllen, wenn sie sich bewusst ändern soll<input name="summe" placeholder="{esc(_geld(e["summe"]))}" inputmode="decimal"></label>'
            '<p class="vw-klein">Preise ändern sich nie von allein: Größe, Menge oder Dekowunsch zu ändern lässt Summe und Preise stehen. Die Produktionsaufgaben passen sich an, jede Änderung steht im Verlauf.</p>'
            '<button class="button primary">Posten speichern</button></form></details>')

    # ---- Änderungswünsche
    wl = au.wuensche(None, bid)
    wunsch_html, wunsch_offen = [], []
    for w in wl:
        felder = "".join(f'<li>{esc(au.AENDERBARE_NAMEN.get(k, k))}: <s>{esc(w["original"].get(k, ""))}</s> → <b>{esc(v)}</b></li>' for k, v in w["wunsch"].items())
        kopf = f'<b>{esc(w["mitarbeiter"])}</b> ({esc(w["standort"])}), {esc(w["erfasst_am"][:16])} – {esc(w["status"])}'
        if w["status"] == "offen":
            aus_text = au.zeit_aus_text(w)
            werte = {k: w["wunsch"].get(k, w["original"].get(k, "")) for k, _ in au.AENDERBARE_FELDER}
            hinweis = {}
            if aus_text:
                werte["abholzeit"] = aus_text
                hinweis["abholzeit"] = f' <b class="wunsch-pruefen">aus dem Text übernommen, bitte prüfen (bisher {esc(w["original"].get("abholzeit") or au.KB.ZEIT_GENERELL)})</b>'
            felder_form2 = "".join(f'<label>{esc(n)}{hinweis.get(k, "")}<input name="f_{k}" value="{esc(werte[k])}"{feld_art.get(k, "")}></label>' for k, n in au.AENDERBARE_FELDER)
            aktionen = (f'<form method="post" action="/admin/auftraege/aktion"><input type="hidden" name="aktion" value="entscheiden"><input type="hidden" name="id" value="{bid}"><input type="hidden" name="wunsch" value="{w["id"]}">'
                        f'{felder_form2}<label>Interner Kommentar<input name="kommentar"></label>'
                        '<label class="abhol-wahl"><input type="checkbox" name="ohne_feld" value="1"> Ohne Änderung der Felder abschließen (zum Beispiel, weil die Posten schon angepasst sind)</label>'
                        '<button class="button primary" name="entscheidung" value="genehmigt">Genehmigen (mit obigen Werten)</button> '
                        '<button class="button" name="entscheidung" value="abgelehnt">Ablehnen</button></form>')
        else:
            geaendert = json.loads(w["angewendet"] or "{}") if w["status"] == "genehmigt" else None
            ergebnis = "" if geaendert is None else f'<p>Im Auftrag geändert: <b>{esc(au.aenderung_text(geaendert))}</b></p>' if geaendert else "<p><b>Im Auftrag wurde nichts geändert.</b></p>"
            aktionen = f'{ergebnis}<span class="vw-klein">Entschieden von {esc(w["entschieden_von"])} am {esc((w["entschieden_am"] or "")[:16])}. {esc(w["kommentar"])}</span>'
        (wunsch_offen if w["status"] == "offen" else wunsch_html).append(f'<div class="vw-box">{kopf}<p class="wunsch-text">{esc(w["wunsch_text"])}</p><ul>{felder}</ul>{f'<p class="wunsch-text">{esc(w["bemerkung"])}</p>' if w["bemerkung"] else ""}{aktionen}</div>')

    # ---- Verlauf
    namen = {"angelegt": "Angelegt", "abholung": "Abholung/Zahlung", "aenderungswunsch": "Änderungswunsch erfasst", "aenderung_genehmigt": "Änderung übernommen",
             "aenderung_abgelehnt": "Änderung abgelehnt", "storniert": "Storniert", "wiederhergestellt": "Stornierung zurückgenommen", "rechnung_erledigt": "Rechnung erstellt",
             "gedruckt": "Ausgedruckt", "abgelegt": "Abgelegt", "standort": "Abholort geändert", "uebernommen": "Auftrag übernommen", "posten_geaendert": "Posten geändert"}
    vl = "".join(f'<tr><td>{esc(v["zeit"][:16])}</td><td>{esc(namen.get(v["art"], v["art"]))}</td><td>{esc(v["wer"])} {esc(v["standort"])}</td><td class="vw-klein">{esc(v["vorher"] or "")} → {esc(v["nachher"] or "")} {esc(v["bemerkung"])}</td></tr>' for v in au.verlauf(bid))

    neu = neu_hinweis(bid) if bid in au.neue_auftraege() else ""
    offen = (f'<section class="akte-dringend" id="aenderungen"><h3>Änderungswunsch entscheiden</h3>{"".join(wunsch_offen)}</section>' if wunsch_offen else "")
    aeltere = "".join(wunsch_html) or '<p class="muted">Keine.</p>'
    return {
        "storniert": bool(e["storniert"]), "standort": e["standort"] or "", "zahlung": au.vermerk_text(e),
        "abgeholt": e["abholstatus"] == "abgeholt", "abholvermerk": abholvermerk, "dringend": neu + rechnung + offen,
        "aendern": f'{status}{bearbeiten}{standort_form}<div class="akte-storno">{"".join(knoepfe)}</div>',
        "wuensche": f'<div{"" if wunsch_offen else " id=aenderungen"}>{aeltere}</div>',
        "verlauf": '<table class="vw-tabelle"><thead><tr><th>Zeit</th><th>Was</th><th>Wer</th><th>Einzelheiten</th></tr></thead><tbody>' + vl + '</tbody></table>',
    }


def druck_html(h, bid, sofort=False):
    """Komplette Bestellung als Druckseite (Papier/PDF über den Druckdialog). Nur mit Recht; enthält Preise und Kontaktdaten."""
    e = au.laden(bid)
    if not e:
        return None
    posten = "".join(f'<tr><td>{esc(p["produkt"])}{_eigener_tag(p)}</td><td>{esc(p["variante"] or "")}</td><td class="r">{esc(f"{p["menge"]:g}")}</td><td class="r">{esc(_geld(p["einzelpreis"]))}</td>'
                     f'<td class="r">{esc(_geld(p["gesamtpreis"]))}</td><td>{esc(p["hinweis"] or "")}</td></tr>' for p in e["posten"])
    zeile = lambda n, w: f'<tr><th>{esc(n)}</th><td>{esc(w)}</td></tr>' if str(w or "").strip() else ""
    stamm = "".join([zeile("Kundschaft", e["kunde_name"]), zeile("Telefon", e["kunde_telefon"]), zeile("E-Mail", e["kunde_email"]), zeile("Adresse", e.get("kunde_adresse")),
                     zeile("Abholung", f"{_datum(e['abholdatum'])} {au.KB.zeit_anzeige(e)}".strip()), zeile("Abholort", e["standort"]), zeile("Rückgabe (Miete)", e["rueckgabe"]),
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
            f'<tbody>{posten}<tr><th colspan="4">Summe</th><th class="r">{esc(_geld(e["summe"]))}</th><td></td></tr></tbody></table>{sonder}'
            # Erst der geöffnete Druckdialog zählt als gedruckt, nicht schon das Ansehen dieser Seite.
            f'<form id="gedruckt" method="post" action="/admin/auftraege/aktion" hidden><input type="hidden" name="aktion" value="gedruckt"><input type="hidden" name="id" value="{bid}"></form>'
            "<script>(function(){var f=document.getElementById('gedruckt'),schon=false;window.addEventListener('beforeprint',function(){if(schon)return;schon=true;"
            "fetch(f.action,{method:'POST',body:new URLSearchParams(new FormData(f)),credentials:'same-origin',redirect:'manual',keepalive:true}).catch(function(){schon=false;});});"
            + ("window.addEventListener('load',function(){window.print();});" if sofort else "") + "})();</script></body></html>")


def seite_detail(h, query):
    """Die frühere Einzelseite gibt es nicht mehr; die Verwaltung leitet auf die Auftragsakte um (Adresse bleibt für alte Links gültig)."""
    return _kopf("Auftrag", "", "auftraege") + f'<p><a class="button" href="{AKTE}?id={esc(_p(query, "id"))}">Zum Auftrag</a></p>'


def seite_mails(h, query):
    """Alte URLs bleiben gültig; keine Kundennachrichten mehr anzeigen."""
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Aufträge", "", "auftraege") + '<div class="vw-meldung fehler">Dafür fehlt die Berechtigung.</div>'
    return (_kopf("Aufträge", "", "auftraege")
            + '<p>Die Kundenkommunikation erfolgt im normalen Mailprogramm.</p>'
            + '<a class="button" href="/admin/kundenbestellungen">Zu den Bestellungen</a>')


seite_vorlagen = seite_mails


def anhang_antwort(h, query):
    """Alte Links können keine Kundenmail-Anhänge mehr abrufen."""
    raise mb.Fehler("Die Kundenmail-Funktion ist deaktiviert.")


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
        if art in ("gedruckt", "ablegen"):
            if not au.laden(bid):
                return ("/admin/kundenbestellungen", "", "Diesen Auftrag gibt es nicht.")
            war_neu = au.neue_bestellung_erledigen(bid, wer, "gedruckt" if art == "gedruckt" else "abgelegt")
            return ("/admin/kundenbestellungen", "Auftrag abgelegt. Er steht jetzt bei seinem Abholtag." if war_neu else "Der Auftrag war schon gedruckt oder abgelegt.", "")
        if art == "stornieren":
            return (ziel, au.stornieren(bid, wer, _w(form, "grund")), "")
        if art == "wiederherstellen":
            return (ziel, au.wiederherstellen(bid, wer), "")
        if art == "rechnung_erledigt":
            au.rechnung_erledigt(bid, wer)
            return (ziel, "Rechnung als erstellt vermerkt.", "")
        if art == "standort":
            au.standort_setzen(bid, _w(form, "standort"), wer)
            return (ziel, "Abholort gespeichert.", "")
        if art == "entscheiden":
            felder = {k: _w(form, "f_" + k) for k, _ in au.AENDERBARE_FELDER if ("f_" + k) in form}
            wid = int(_w(form, "wunsch") or 0)
            ent = _w(form, "entscheidung")
            return (ziel, au.aenderung_entscheiden(wid, ent, wer, _w(form, "kommentar"), bearbeitet=felder if ent == "genehmigt" else None,
                                                  ohne_feld=bool(_w(form, "ohne_feld"))), "")
        if art == "direkt":
            felder = {k: _w(form, "f_" + k) for k, _ in au.AENDERBARE_FELDER if ("f_" + k) in form}
            return (ziel + "#bearbeiten", au.direkt_aendern(bid, felder, wer), "")
        if art == "posten":
            zeilen, weg = {}, set()
            for k in form:
                m = re.fullmatch(r"p_(\d+)_(produkt|variante|menge|hinweis|abholdatum|weg)", str(k))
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
        if art in ("uebernommen", "mail_abrufen_akte", "antworten", "versand_pruefen",
                   "versand_gesendet", "versand_nicht_gesendet", "versand_wiederholen",
                   "versand_nacharbeit", "mail_zuordnen", "mail_ignorieren", "mail_abrufen",
                   "vorlage_speichern", "vorlage_loeschen"):
            return (ziel, "", "Diese Funktion ist deaktiviert. Onlinebestellungen werden direkt angelegt.")
    except (au.Fehler, mb.Fehler) as f:
        return (ziel, "", str(f))
    return ("/admin/auftraege", "", "Unbekannte Aktion.")


def postfach_aus_konfiguration(zweck="kunden_abruf"):
    """Echtes Postfach für einen Zweck (Einstellungen → Mailkonten; ohne Zuordnung wie bisher das erste Konto der Datei).
    Im Testbetrieb (TEST_MODUS=1) wird nie verbunden."""
    return mb.postfach_fuer(zweck)


# ================================================================== Standort

def standort_start(standort, query):
    """Heutige Abholungen und Suche. ``standort`` = (id, name). Gibt Textkörper zurück."""
    suche = _p(query, "suche")
    tag = _p(query, "tag")
    heute_liste = au.heutige_abholungen(standort)
    heute = f'<h3>Heute abzuholen ({len(heute_liste)})</h3>' + (_standort_liste(heute_liste) if heute_liste else '<p class="muted">Heute stehen keine Abholungen an.</p>')
    ergebnis = ""
    if suche or tag:
        liste = au.suche_standort(standort, suche, tag)
        ergebnis = f'<h3>Suchergebnis ({len(liste)})</h3>' + (_standort_liste(liste) if liste else f'<p class="muted">Nichts gefunden. Gesucht wird nur in den Aufträgen von {esc(standort[1])}. Bitte einen anderen Teil des Namens oder das Abholdatum versuchen.</p>')
    form = (f'<form method="get" action="/standort/auftraege" class="vw-filter"><label>Name, Teil des Namens oder Datum<input name="suche" type="search" value="{esc(suche)}" placeholder="z. B. Anna, Mül oder 24.12." autocomplete="off"></label>'
            f'<label>oder Abholtag auswählen<input type="date" name="tag" value="{esc(tag)}"></label><button class="button primary">Suchen</button></form>')
    msg = f'<p class="success">{esc(_p(query, "msg"))}</p>' if _p(query, "msg") else ""
    err = f'<p class="error">{esc(_p(query, "error"))}</p>' if _p(query, "error") else ""
    return f'<section class="box"><h2>Kundenauftrag suchen – {esc(standort[1])}</h2>{msg}{err}{form}{ergebnis}{heute}</section>'


def _eigener_tag(p):
    text = au.KB.eigener_tag_text(p)
    return f'<br><b>{text}</b>' if text else ""


def _standort_liste(liste):
    """Aufträge als antippbare Zeilen (am Handy lesbar): Tag, Uhrzeit, Name, Produkte, Stand."""
    zeilen = []
    for e in liste:
        st = au.status_von(e)
        was = "; ".join(f'{p["menge"]:g}× {p["produkt"]}' + au.KB.eigener_tag_text(p, " am ") for p in e["posten"][:3])
        warn = " warn" if st == "storniert" or e["rechnung_noetig"] else ""
        zeilen.append(f'<a class="abholung-zeile" href="/standort/auftrag?id={e["id"]}"><b class="abholung-zeit">{esc(_datum(e["abholdatum"])[:6] or "–")}<small>{esc(au.KB.zeit_anzeige(e))}</small></b>'
                      f'<span class="abholung-text"><b>{esc(e["kunde_name"])}</b><small>{esc(was)}</small><small>Abholung {esc(_datum(e["abholdatum"]) or "offen")} · {esc(e["bestellnummer"])}</small>'
                      f'<span class="abholung-marken"><span class="status-marke{warn}">{esc(au.STATUS_NAMEN[st])} · {esc(au.vermerk_text(e))}</span></span></span><span class="vw-pfeil" aria-hidden="true">›</span></a>')
    return f'<div class="abholung-liste">{"".join(zeilen)}</div>'


def abholformular(ziel, felder, gewaehlt="", nur=None, knopf="Abholung bestätigen"):
    """Pflichtangabe bei der Abholung: bezahlt oder Rechnung, bestätigt mit persönlicher PIN."""
    wahl = "".join(f'<label class="abhol-wahl"><input type="radio" name="vermerk" value="{k}" required{" checked" if k == gewaehlt else ""}> {esc(v[0])}</label>'
                   for k, v in au.VERMERKE.items() if nur is None or k in nur)
    return (f'<form method="post" action="{ziel}" class="abhol-formular" data-ohne-schutz>{felder}<fieldset><legend>Bezahlt oder Rechnung?</legend>{wahl}</fieldset>'
            '<label>Persönliche PIN<input class="pin-eingabe" name="pin" type="password" inputmode="numeric" autocomplete="off" required></label>'
            f'<button class="button primary">{esc(knopf)}</button></form>')


def _abhol_zeile(kennung, zeit, name, was, marken, inhalt, offen=False, fertig=False):
    return (f'<details class="abholung{" ist-abgeholt" if fertig else ""}" id="abholung-{esc(kennung)}"{" open" if offen else ""}><summary class="abholung-zeile"><b class="abholung-zeit">{esc(zeit or au.KB.ZEIT_GENERELL)}</b>'
            f'<span class="abholung-text"><b>{esc(name)}</b><small>{esc(was)}</small><span class="abholung-marken">{marken}</span></span>'
            f'<span class="vw-pfeil" aria-hidden="true">›</span></summary><div class="abholung-inhalt">{inhalt}</div></details>')


def abholungen_heute(standort, von_hand, query):
    """Der eine Bereich „Kundenbestellungen heute“ der Tagesübersicht: Kundenaufträge mit Abholung heute, keine internen Bestellungen.

    ``von_hand``: von der Verwaltung unter „Tagesaufgaben → Kundenaufträge“ hinterlegte Bestellungen [(Eintrag, Zustand)]."""
    offen_id, gewaehlt = _p(query, "offen"), _p(query, "vermerk")
    liste = au.heutige_abholungen(standort)
    zeilen = []
    for e in liste:
        fertig = e["abholstatus"] == "abgeholt"
        was = "; ".join(f'{p["menge"]:g}× {p["produkt"]}' + (f' {p["variante"]}' if p["variante"] else "") + au.KB.eigener_tag_text(p, " am ") for p in e["posten"])
        marken = '<span class="status-marke">Abgeholt</span>' if fertig else ""
        if fertig or au.vermerk_text(e) != au.ZAHL_NAMEN["offen"]:
            marken += f'<span class="status-marke{" warn" if e["rechnung_noetig"] else ""}">{esc(au.vermerk_text(e))}</span>'
        wunsch = f'<p><b>Sonderwunsch:</b> {esc(e["kundennotiz"])}</p>' if e["kundennotiz"] else ""
        mehr = f'<p><a href="/standort/auftrag?id={e["id"]}">Auftrag ansehen oder Änderung melden</a></p>'
        if fertig:
            inhalt = f'{wunsch}<p>Abgeholt um {esc((e["abgeholt_am"] or "")[11:16])} Uhr, bestätigt von {esc(e["abgeholt_von"])}.</p>{mehr}'
        else:
            tage = au.KB.abholtage(e, e["posten"])
            mehrere = f'<p><b>Mehrere Abholtage ({", ".join(esc(_datum(t)) for t in tage)}).</b> Bitte erst bestätigen, wenn alles abgeholt ist.</p>' if len(tage) > 1 else ""
            vor = gewaehlt if str(e["id"]) == offen_id else ("bereits_bezahlt" if e["zahl_bestaetigt"] != "offen" else "")
            inhalt = wunsch + mehrere + abholformular("/standort/auftrag/abholung", f'<input type="hidden" name="id" value="{e["id"]}"><input type="hidden" name="von" value="heute"><input type="hidden" name="abgeholt" value="1">',
                                                      vor, knopf="Kunde hat abgeholt") + mehr
        zeilen.append(_abhol_zeile(e["id"], e["abholzeit"], e["kunde_name"], was, marken, inhalt, str(e["id"]) == offen_id, fertig))
    for item, stand in von_hand:
        fertig = stand.get("state") in ("paid_picked", "picked_invoice")
        text = {"paid_picked": "Bezahlt", "picked_invoice": "Rechnung gewünscht"}.get(stand.get("state"), "")
        marken = (f'<span class="status-marke">Abgeholt</span><span class="status-marke{" warn" if stand["state"] == "picked_invoice" else ""}">{text}</span>' if fertig else "")
        if item.get("pickup_date") and item["pickup_date"] < au.heute() and not fertig:
            marken += f'<span class="status-marke warn">Abholung war am {esc(_datum(item["pickup_date"]))}</span>'
        bild = f'<img class="cockpit-thumb" src="/uploads/{esc(item["image_filename"])}" alt="">' if item.get("image_filename") else ""
        feld = f'<input type="hidden" name="order_id" value="{esc(item["id"])}">'
        if fertig:
            inhalt = (f'{bild}<p>Bestätigt{" von " + esc(stand["completed_by"]) if stand.get("completed_by") else ""}.</p><form method="post" action="/cockpit/order-state" class="abhol-formular" data-ohne-schutz>{feld}'
                      '<input type="hidden" name="vermerk" value="zuruecksetzen"><label>Persönliche PIN<input class="pin-eingabe" name="pin" type="password" inputmode="numeric" autocomplete="off" required></label>'
                      '<button class="button">Zurücksetzen</button></form>')
        else:
            inhalt = bild + abholformular("/cockpit/order-state", feld, gewaehlt if item["id"] == offen_id else "", ("bezahlt", "rechnung"), "Kunde hat abgeholt")
        zeilen.append(_abhol_zeile(item["id"], "", item["title"], item.get("note") or "", marken, inhalt, item["id"] == offen_id, fertig))
    return ('<section class="box cockpit-panel abholungen-heute" id="abholungen"><div class="section-head"><div><h2>Kundenbestellungen heute</h2>'
            f'<p class="muted">Bei Abholung antippen.</p></div><span class="pill">{len(zeilen)}</span></div>'
            f'<div class="abholung-liste">{"".join(zeilen) or "<p class=muted>Heute holt niemand eine Bestellung ab.</p>"}</div></section>')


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
    posten = "".join(f'<tr><td>{esc(p["menge"])}×</td><td>{esc(p["produkt"])} {esc(p["variante"])}<br><span class="vw-klein">{esc(p["hinweis"])}</span>{_eigener_tag(p)}</td></tr>' for e_ in [e] for p in e_["posten"])
    msg = f'<p class="success">{esc(_p(query, "msg"))}</p>' if _p(query, "msg") else ""
    err = f'<p class="error">{esc(_p(query, "error"))}</p>' if _p(query, "error") else ""
    offene = [w for w in au.wuensche("offen", bid)]
    wunsch = "".join(f'<li>{esc(w["wunsch_text"])} <span class="vw-klein">({esc(w["mitarbeiter"])}, wartet auf Verwaltung)</span></li>' for w in offene)
    bisher = {"abholdatum": _datum(e["abholdatum"]) or "ohne Datum", "abholzeit": e["abholzeit"] or au.KB.ZEIT_GENERELL}
    eingabe = {"abholdatum": "date", "abholzeit": "time"}
    felder = "".join(f'<label>{esc(n)} (neu){f' <span class="vw-klein">bisher {esc(bisher[k])}</span>' if k in bisher else ""}<input name="f_{k}" type="{eingabe.get(k, "text")}" '
                     f'placeholder="{esc(voll.get(k) or "") if k != "kunde_email" else "neue Adresse"}"></label>' for k, n in au.AENDERBARE_FELDER if k != "kundennotiz")
    aktionen = ""
    tage = au.KB.abholtage(e, e["posten"])
    mehrere = (f'<p><b>Dieser Auftrag hat mehrere Abholtage ({", ".join(esc(_datum(t)) for t in tage)}).</b> Bitte erst bestätigen, wenn alles abgeholt ist.</p>' if len(tage) > 1 else "")
    if not e["storniert"]:
        if e["abholstatus"] != "abgeholt":
            aktionen += (f'<div class="box"><h3>Abholung bestätigen</h3>{mehrere}'
                         + abholformular("/standort/auftrag/abholung", f'<input type="hidden" name="id" value="{bid}"><label class="abhol-wahl"><input type="checkbox" name="abgeholt" value="1" checked> Kunde hat abgeholt</label>',
                                         "bereits_bezahlt" if e["zahl_bestaetigt"] != "offen" else "") + "</div>")
        else:
            aktionen += f'<p>Abgeholt von {esc(e["abgeholt_von"])} am {esc((e["abgeholt_am"] or "")[:16])}. <b>{esc(au.vermerk_text(e))}</b></p>'
        aktionen += f"""<form method="post" action="/standort/auftrag/aenderung" class="box"><h3>Änderung melden</h3><p class="muted">Sie ändern den Auftrag nicht selbst. Die Verwaltung prüft Ihre Meldung. Ein neues Datum bitte unten eintragen, eine Uhrzeit nur, wenn eine andere als „ab 12 Uhr“ vereinbart ist.</p><input type="hidden" name="id" value="{bid}">
              <label>Was soll geändert werden?<textarea name="text"></textarea></label>{felder}
              <label>Interne Bemerkung<input name="bemerkung"></label><label>Ihre persönliche PIN<input name="pin" type="password" inputmode="numeric" autocomplete="off" required></label><button class="button primary">Änderung melden</button></form>"""
    return (f'<section class="box"><p><a href="/standort/auftraege">← zurück</a></p><h2>{esc(e["bestellnummer"])} – {esc(e["kunde_name"])}</h2>{msg}{err}'
            f'<p>Abholung: <b>{esc(_datum(e["abholdatum"]))} {esc(au.KB.zeit_anzeige(e))}</b>{(" · Rückgabe " + esc(e["rueckgabe"])) if e["rueckgabe"] else ""}<br>Telefon: {esc(voll["kunde_telefon"])}<br>Sonderwunsch: {esc(e["kundennotiz"] or "–")}</p>'
            f'<p>{_marke(au.STATUS_NAMEN[st], st)} · {esc(au.vermerk_text(e))} · Summe {esc(_geld(e["summe"]))}</p>'
            f'<table class="vw-tabelle"><thead><tr><th>Menge</th><th>Bestellt</th></tr></thead><tbody>{posten}</tbody></table>{("<h3>Offene Änderungswünsche</h3><ul>" + wunsch + "</ul>") if wunsch else ""}{aktionen}</section>')


def standort_aktion(standort, path, form):
    """-> (Ziel, Meldung, Fehler)"""
    try:
        bid = int(_w(form, "id") or 0)
    except ValueError:
        bid = 0
    ziel = f"/standort/auftrag?id={bid}"
    von_heute = _w(form, "von") == "heute"           # Bestätigung direkt auf der Tagesübersicht
    if von_heute:
        ziel = "/cockpit"
    try:
        if path == "/standort/auftrag/abholung":
            _name, zahlung, rechnung = au.VERMERKE.get(_w(form, "vermerk"), ("", _w(form, "zahlung") or "offen", bool(_w(form, "rechnung"))))
            m = au.abholung_bestaetigen(bid, standort, _w(form, "pin"), bool(_w(form, "abgeholt")), zahlung, rechnung)
            return ziel, m, ""
        if path == "/standort/auftrag/aenderung":
            felder = {k: _w(form, "f_" + k) for k, _ in au.AENDERBARE_FELDER if k != "kundennotiz"}
            au.aenderung_erfassen(bid, standort, _w(form, "pin"), _w(form, "text"), felder, _w(form, "bemerkung"))
            return ziel, "Danke – die Änderung wurde an die Verwaltung gemeldet.", ""
    except au.Fehler as f:
        if von_heute:        # die Zeile bleibt offen, die Auswahl erhalten – nur die PIN muss neu eingegeben werden
            ziel = f"/cockpit?offen={bid}" + (f"&vermerk={_w(form, 'vermerk')}" if _w(form, "vermerk") in au.VERMERKE else "") + "#abholungen"
        return ziel, "", str(f)
    return "/standort/auftraege", "", "Unbekannte Aktion."


SEITEN = {"/admin/auftraege": seite_uebersicht, "/admin/offene-punkte": seite_aufgaben, "/admin/auftrag": seite_detail,
          "/admin/auftraege/mails": seite_mails, "/admin/auftraege/vorlagen": seite_vorlagen}
TITEL = {"/admin/auftraege": "Aufträge", "/admin/offene-punkte": "Offene Aufgaben", "/admin/auftrag": "Auftrag",
         "/admin/auftraege/mails": "E-Mails", "/admin/auftraege/vorlagen": "Vorlagen"}

