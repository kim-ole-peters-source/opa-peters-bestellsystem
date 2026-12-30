#!/usr/bin/env python3
"""Verwaltungsseiten des Onlineshops (AP06): Produkte, Regeln, Geräte, Bestellungen.

Rechte: Produkte, Regeln, Geräte -> ``sortiment.verwalten``; Bestellungen und erneute Übergabe ->
``kundenauftraege.verwalten``. Die Rechte werden hier zusätzlich zur Prüfung in app.py kontrolliert.
Alle Preise hier sind Verkaufspreise. Einkaufspreise kommen in diesem Modul nicht vor.
"""

import re
import calendar
from datetime import date, timedelta

import auftraege as au
import onlineshop as op
import termine as term
import datenbank as dbk
import verwaltung_shopregeln as vsr
import sammelbearbeitung as sb

H = {}

REITER = [
    ("produkte", "Produkte", "/admin/shop"),
    ("regeln", "Regeln & Termine", "/admin/shop/regeln"),
    ("mengen", "Mengen & Bestellschluss", "/admin/shop/mengen"),
    ("aktionen", "Aktionen", "/admin/shop/aktionen"),
    ("erinnerung", "Abholerinnerung", "/admin/shop/erinnerung"),
    ("abgleich", "WordPress-Abgleich", "/admin/shop/abgleich"),
    ("geraete", "Mietgeräte", "/admin/shop/geraete"),
    ("bestellungen", "Shop-Bestellungen", "/admin/shop/bestellungen"),
]


def init(helfer):
    H.update(helfer)
    vsr.init(H, _kopf, _meldungen, _p, _skript)


def esc(w):
    return H["esc"](w)


def _uid():
    return H["unternehmen"]()


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _kopf(titel, unter, aktiv, aktionen=""):
    return H["admin_kopf"](titel, unter, aktionen, reiter=REITER, aktiv=aktiv)


def _meldungen(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _db():
    return H["db"]()


def _standort_namen():
    return [l["name"] for l in H["get_locations"]() if l.get("name")]


def _abholort_feld(name, wert, eingabe):
    """Der Abholort ist fest: Statt einer Eingabe steht er nur da, der gespeicherte Wert bleibt erhalten."""
    ort = au.abholort_fest()
    return f'<input type="hidden" name="{name}" value="{esc(wert)}"><p class="vw-klein">Abholort: <b>{esc(ort)}</b> (fest, je Auftrag in der Verwaltung änderbar)</p>' if ort else eingabe


def _skript():
    return f'<script src="/static/verwaltung.js?v={H["ASSET_VERSION"]}" defer></script>'


def _warnung_uebergabe(con):
    n = con.execute("SELECT COUNT(*) FROM shop_bestellungen WHERE uebergabe!='uebergeben' AND unternehmen_id=?", (_uid(),)).fetchone()[0]
    if not n:
        return ""
    return (f'<div class="vw-meldung fehler"><b>{n} Shop-Bestellung(en) sind noch nicht in den Kundenbestellungen angekommen.</b> '
            'Sie sind gespeichert und gehen nicht verloren. <a href="/admin/shop/bestellungen">Jetzt prüfen und erneut übergeben</a></div>')


# ------------------------------------------------------------ Produkte

def seite_produkte(h, query):
    if not h.darf("sortiment.verwalten"):
        return _kopf("Onlineshop", "", "produkte") + '<div class="vw-meldung fehler">Für den Onlineshop fehlt die Berechtigung „Artikel, Kategorien, Preislisten“.</div>'
    con = _db()
    try:
        cfg = op.einstellungen(con, _uid())
        produkte = op.produkte_liste(con, _uid())
        warnung = _warnung_uebergabe(con)
    finally:
        con.close()
    heute = op.jetzt().date()
    zeilen = []
    for p in produkte:
        status = ('<span class="vw-marke gruen">sichtbar</span>' if op.ist_sichtbar(p, heute)
                  else ('<span class="vw-marke gelb">außerhalb der Saison</span>' if p["sichtbar"] else '<span class="vw-marke grau">versteckt</span>'))
        vorlauf = term.vorlauf_tage(p["art"], p["vorlauf_tage"], op.vorlauf_je_art(cfg))
        zeilen.append(f'<tr{sb.zeile("shop_produkte", p["id"])}><td><a href="/admin/shop/produkt?id={p["id"]}"><b>{esc(p["name"])}</b></a></td><td>{esc(term.ART_NAMEN.get(p["art"], p["art"]))}</td>'
                      f'<td>{op.euro(p["preis_cent"])}</td><td>{vorlauf} Tage</td><td>{status}</td></tr>')
    aktiv = ('<div class="vw-schaetzung"><b>Der Shop ist ausgeschaltet.</b> Kundinnen und Kunden sehen noch nichts. Einschalten unter „Regeln & Termine“, sobald alles geprüft ist.</div>'
             if cfg["shop_aktiv"] != "1" else '<div class="vw-schaetzung ok">Der Shop ist eingeschaltet und unter <b>/shop</b> erreichbar.</div>')
    return (_meldungen(query) + _kopf("Onlineshop", "Alle Produkte, Preise, Varianten und Rabatte für den öffentlichen Shop – an einer Stelle gepflegt.", "produkte",
                                      '<a class="button primary" href="/admin/shop/produkt">Neues Produkt</a>')
            + warnung + aktiv
            + '<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Produkt</th><th>Art</th><th>Preis ab</th><th>Vorlauf</th><th>Status</th></tr>'
            + ("".join(zeilen) or '<tr><td colspan="5">Noch kein Produkt. Mit „Neues Produkt“ beginnen.</td></tr>') + '</table></div>'
            + '<p class="vw-klein">Verkaufsprodukte sind getrennt von den internen Warenartikeln. Was hier steht, sehen Kundinnen und Kunden; '
              'Einkaufspreise gibt es in diesem Bereich nicht.</p>' + sb.leiste(h, "shop_produkte") + _skript())


def seite_produkt(h, query):
    if not h.darf("sortiment.verwalten"):
        return _kopf("Produkt", "", "produkte") + '<div class="vw-meldung fehler">Berechtigung fehlt.</div>'
    pid = _p(query, "id")
    con = _db()
    try:
        p = op.produkt_laden(con, _uid(), produkt_id=int(pid)) if pid.isdigit() else None
        rabatte = [r for r in op.rabatte_laden(con, _uid()) if p and r["produkt_id"] == p["id"]]
    finally:
        con.close()
    if pid and not p:
        return _kopf("Produkt", "", "produkte") + '<div class="vw-meldung fehler">Dieses Produkt gibt es nicht.</div>'
    p = p or {"id": "", "art": "torte", "name": "", "beschreibung": "", "preis_cent": 0, "einheit": "", "sichtbar": 0, "sichtbar_von": "", "sichtbar_bis": "",
              "vorlauf_tage": None, "standorte": [], "abholzeiten": "", "hinweis": "", "reihenfolge": 100, "artikel_id": None, "geraet_groesse": "",
              "min_menge": 1, "max_menge": 50, "gruppen": [], "bild": "", "bild_breite": 0, "bild_hoehe": 0, "bild_alt": "", "zutaten": "", "allergene": "[]",
              "spuren": "[]", "allergene_geprueft": "", "personen_von": None, "personen_bis": None, "stueck": 1, "wp_id": None, "wp_abgleich": 0}
    arten = "".join(f'<option value="{k}"{" selected" if k == p["art"] else ""}>{esc(v)}</option>' for k, v in term.ARTEN)
    standorte = ", ".join(p["standorte"])
    bild = (f'<img src="/shop-bild/{esc(p["bild"])}-480.webp" alt="" width="{p["bild_breite"] // 2 or 240}" style="height:auto;max-width:240px;display:block;margin:6px 0">'
            if p["bild"] else '<p class="vw-klein">Noch kein Bild.</p>')
    rabatt_zeilen = "".join(
        f'<tr{sb.zeile("shop_rabatte", r["id"])}><td>{esc(r["bezeichnung"] or "–")}</td><td>ab {r["ab_menge"]}</td><td>{(f"{r["prozent"]:g} %" if r["prozent"] else "")}{(" " + op.euro(r["cent_je_stueck"]) + " je Stück") if r["cent_je_stueck"] else ""}</td>'
        f'<td>{esc(r["von"] or "")} {("bis " + esc(r["bis"])) if r["bis"] else ""}</td>'
        f'<td><form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="rabatt_loeschen"><input type="hidden" name="rabatt_id" value="{r["id"]}">'
        f'<input type="hidden" name="zurueck" value="/admin/shop/produkt?id={p["id"]}"><button class="danger" type="submit" data-vw-confirm="Diesen Rabatt löschen?">löschen</button></form></td></tr>'
        for r in rabatte)
    formular = f"""
    <form method="post" action="/admin/shop/aktion" enctype="multipart/form-data" class="vw-formular">
      <input type="hidden" name="aktion" value="produkt_speichern"><input type="hidden" name="id" value="{p["id"]}">
      <div class="vw-raster">
        <label>Name<input name="name" required maxlength="120" value="{esc(p["name"])}"></label>
        <label>Art<select name="art">{arten}</select></label>
        <label>Preis ab (€)<input name="preis" required inputmode="decimal" value="{p["preis_cent"] / 100:.2f}".replace(".", ",")></label>
        <label>Einheit (zum Beispiel „Stück“, „Box“)<input name="einheit" maxlength="30" value="{esc(p["einheit"])}"></label>
        <label>Gerätegröße (nur Vitrinen, zum Beispiel 4)<input name="geraet_groesse" maxlength="20" value="{esc(p["geraet_groesse"])}"></label>
        <label>Vorlauf in Tagen (leer = Standard der Art)<input name="vorlauf_tage" inputmode="numeric" value="{"" if p["vorlauf_tage"] is None else p["vorlauf_tage"]}"></label>
        <label>Kleinste Menge<input name="min_menge" inputmode="numeric" value="{p["min_menge"]}"></label>
        <label>Größte Menge<input name="max_menge" inputmode="numeric" value="{p["max_menge"]}"></label>
        <label>Sichtbar ab (JJJJ-MM-TT, leer = immer)<input name="sichtbar_von" value="{esc(p["sichtbar_von"])}"></label>
        <label>Sichtbar bis (JJJJ-MM-TT)<input name="sichtbar_bis" value="{esc(p["sichtbar_bis"])}"></label>
        {_abholort_feld("standorte", standorte, f'<label>Abholorte (leer = alle, sonst Namen durch Komma)<input name="standorte" value="{esc(standorte)}" placeholder="{esc(", ".join(_standort_namen()))}"></label>')}
        <label>Abholzeiten (Text für Kundschaft)<input name="abholzeiten" maxlength="200" value="{esc(p["abholzeiten"])}"></label>
        <label>Reihenfolge (kleiner = weiter vorn)<input name="reihenfolge" inputmode="numeric" value="{p["reihenfolge"]}"></label>
        <label>Verknüpfter Warenartikel (Nummer, nur intern)<input name="artikel_id" inputmode="numeric" value="{"" if p["artikel_id"] is None else p["artikel_id"]}"></label>
        <label class="vw-schalter"><input type="checkbox" name="sichtbar" value="1"{" checked" if p["sichtbar"] else ""}><span>im Shop sichtbar</span></label>
      </div>
      <label>Beschreibung<textarea name="beschreibung" rows="4" maxlength="4000">{esc(p["beschreibung"])}</textarea></label>
      <label>Hinweis zum Produkt (zum Beispiel Allergene, Lagerung)<textarea name="hinweis" rows="2" maxlength="600">{esc(p["hinweis"])}</textarea></label>
      {vsr.produktfelder_html(p)}
      <label>Größen, Sorten und Extras<textarea name="optionen_text" rows="9" placeholder="[Größe] wahl pflicht&#10;Klein 16 cm | 0&#10;Groß 20 cm | 8,00&#10;[Extras] mehrfach optional&#10;Kerze | 1,50">{esc(op.optionen_als_text(p))}</textarea></label>
      <p class="vw-klein">So schreibst du es: Eine Zeile in eckigen Klammern beginnt eine Gruppe, danach <b>wahl</b> (eine Auswahl) oder <b>mehrfach</b>, und <b>pflicht</b> oder <b>optional</b>.
         Darunter steht je Zeile eine Möglichkeit mit Aufpreis in Euro, getrennt durch einen senkrechten Strich.
         Dahinter kannst du weitere Angaben anhängen: <b>| 8-12 Personen</b> für die Personenzahl einer Größe und <b>| 24 Stück</b> für den Inhalt einer Box. Bitte nur geprüfte Personenzahlen eintragen; ohne Angabe zeigt der Shop keine.</p>
      <label>Produktbild hochladen (JPG, PNG oder WebP; das Seitenverhältnis bleibt erhalten){bild}<input type="file" name="bild" accept="image/jpeg,image/png,image/webp"></label>
      <label>oder Bildadresse aus der Mediathek von opapeters.de<input name="bild_url" maxlength="300" value="{esc(p.get("bild_url", ""))}" placeholder="https://www.opapeters.de/wp-content/uploads/…"></label>
      <div class="vw-knopfreihe"><button class="primary" type="submit">Speichern</button> <a class="button" href="/admin/shop">Zurück</a></div>
    </form>"""
    rabatt_form = ""
    if p["id"]:
        rabatt_form = f"""
      <h3>Mengenrabatte für dieses Produkt</h3>
      <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Bezeichnung</th><th>Menge</th><th>Vorteil</th><th>Zeitraum</th><th></th></tr>{rabatt_zeilen or '<tr><td colspan="5">Noch kein Rabatt.</td></tr>'}</table></div>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="rabatt_neu"><input type="hidden" name="produkt_id" value="{p["id"]}">
        <input type="hidden" name="zurueck" value="/admin/shop/produkt?id={p["id"]}">
        <div class="vw-raster"><label>Bezeichnung<input name="bezeichnung" maxlength="80" placeholder="3 für 2"></label><label>ab Menge<input name="ab_menge" inputmode="numeric" value="3"></label>
        <label>Prozent<input name="prozent" inputmode="decimal" placeholder="10"></label><label>oder Euro je Stück<input name="cent_je_stueck" inputmode="decimal"></label>
        <label>Art<select name="art"><option value="staffel">Mengenstaffel (mit Hinweis)</option><option value="aktion">Aktion</option></select></label>
        <label>gültig ab<input name="von" placeholder="JJJJ-MM-TT"></label><label>gültig bis<input name="bis" placeholder="JJJJ-MM-TT"></label></div>
        <button class="primary" type="submit">Rabatt hinzufügen</button></form>
      <form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="produkt_loeschen"><input type="hidden" name="id" value="{p["id"]}">
        <button class="danger" type="submit" data-vw-confirm="Dieses Produkt aus dem Shop entfernen? Bereits gespeicherte Bestellungen bleiben unverändert.">Produkt entfernen</button></form>"""
    return _meldungen(query) + _kopf("Produkt bearbeiten" if p["id"] else "Neues Produkt", "", "produkte") + formular + rabatt_form + (sb.leiste(h, "shop_rabatte") if p["id"] else "") + _skript()


# ------------------------------------------------------------ Regeln

def _sperrkalender(query, intern, wordpress, stand, art_opt):
    heute = op.jetzt().date()
    monat = term.als_tag(_p(query, "sperrmonat") + "-01") or heute.replace(day=1)
    if not 2000 <= monat.year <= 2099:
        monat = heute.replace(day=1)
    monat = monat.replace(day=1)
    vorher = (monat - timedelta(days=1)).replace(day=1)
    nachher = (monat.replace(day=28) + timedelta(days=4)).replace(day=1)
    namen = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
    intern_map, wp_map = {}, {}
    for z in intern:
        intern_map.setdefault(z["datum"], set()).add(term.ART_NAMEN.get(z["art"], "alle Produkte"))
    for z in wordpress:
        wp_map.setdefault(z["datum"], set()).add(term.ART_NAMEN.get(z["art"], "alle Produkte"))
    zellen = []
    for woche in calendar.Calendar(firstweekday=0).monthdayscalendar(monat.year, monat.month):
        for nummer in woche:
            if not nummer:
                zellen.append('<div class="op-sperr-leer" aria-hidden="true"></div>')
                continue
            tag = monat.replace(day=nummer).isoformat()
            i, w = intern_map.get(tag), wp_map.get(tag)
            quelle = "beide" if i and w else "intern" if i else "wp" if w else "frei"
            marke = {"beide": "I+W", "intern": "I", "wp": "W", "frei": "–"}[quelle]
            titel = ", ".join(x for x in (("Intern: " + ", ".join(sorted(i))) if i else "", ("WordPress: " + ", ".join(sorted(w))) if w else "") if x) or "Keine eingetragene Sperre"
            zellen.append(f'<label class="op-sperrtag {quelle}" title="{esc(titel)}"><input type="checkbox" name="tage" value="{tag}" aria-label="{tag}: {esc(titel)}"><span class="op-sperrtag-zahl">{nummer}</span><span class="op-sperrtag-quelle" aria-hidden="true">{marke}</span></label>')
    sync = ('<p class="vw-meldung">WordPress-Sperren zuletzt übernommen: <b>' + esc(stand["empfangen_am"].replace("T", " ")) + '</b>. WordPress-Einträge hier nur zur Anzeige; Freigabe erfolgt in WordPress.</p>') if stand else '<p class="vw-meldung">WordPress-Sperren noch nicht synchronisiert. Die Anzeige enthält derzeit nur interne Sperren. Die Website-Anbindung muss eingerichtet werden.</p>'
    if stand:
        try:
            from datetime import datetime
            if (op.jetzt() - datetime.fromisoformat(stand["empfangen_am"])).total_seconds() > 900:
                sync += '<p class="vw-meldung fehler">WordPress-Abbild älter als 15 Minuten. Die letzte bekannte Sperre bleibt erhalten; bitte Verbindung prüfen.</p>'
        except ValueError:
            pass
    return f"""<link rel="stylesheet" href="/static/sperrkalender.css?v={esc(H['ASSET_VERSION'])}">
      <section id="sperrkalender" class="op-sperrkalender"><h3>Sperrkalender</h3>
      <p class="vw-klein">Einzelne Abholtage, mehrere Tage oder einen Zeitraum sperren. Bestehende Bestellungen bleiben unverändert. „–“ bedeutet keine eingetragene Sperre, nicht zwingend buchbar (Vorlauf, Produktion und Gerätebelegung gelten weiter).</p>{sync}
      <div class="op-sperr-monat"><a class="button" href="/admin/shop/regeln?sperrmonat={vorher:%Y-%m}#sperrkalender" aria-label="Vorheriger Monat">‹</a><strong>{namen[monat.month-1]} {monat.year}</strong><a class="button" href="/admin/shop/regeln?sperrmonat={nachher:%Y-%m}#sperrkalender" aria-label="Nächster Monat">›</a></div>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="sperren_mehrfach"><input type="hidden" name="sperrmonat" value="{monat:%Y-%m}">
      <div class="op-sperr-grid">{''.join(f'<div class="op-sperr-wtag">{n}</div>' for n in ('Mo','Di','Mi','Do','Fr','Sa','So'))}{''.join(zellen)}</div>
      <div class="op-sperr-legende"><span><b>I</b> Intern</span><span><b>W</b> WordPress</span><span><b>I+W</b> Beide Quellen</span></div>
      <div class="vw-raster"><label>Gilt für<select name="art">{art_opt}</select></label><label>Grund<input name="grund" maxlength="120" placeholder="z. B. Feiertag"></label></div>
      <button class="primary" type="submit">Ausgewählte Tage sperren</button></form>
      <h3>Zeitraum sperren</h3><form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="sperren_zeitraum"><input type="hidden" name="sperrmonat" value="{monat:%Y-%m}"><div class="vw-raster"><label>Von (einschließlich)<input type="date" name="von" required></label><label>Bis (einschließlich)<input type="date" name="bis" required></label><label>Gilt für<select name="art">{art_opt}</select></label><label>Grund<input name="grund" maxlength="120" placeholder="z. B. Betriebsferien"></label></div><button class="primary" type="submit">Zeitraum sperren</button></form>
      </section>"""


def seite_regeln(h, query):
    if not h.darf("sortiment.verwalten"):
        return _kopf("Regeln", "", "regeln") + '<div class="vw-meldung fehler">Berechtigung fehlt.</div>'
    con = _db()
    try:
        cfg = op.einstellungen(con, _uid())
        sperren, wp_sperren, wp_stand = op.sperrtage_quellen(con, _uid())
        globale = [r for r in op.rabatte_laden(con, _uid()) if r["produkt_id"] is None and r["zaehlweise"] != "gruppe"]
        zeitregeln = op.zeitregeln(con, _uid())
        produkte = op.produkte_liste(con, _uid())
    finally:
        con.close()
    prod = set(op.produktionstage(cfg))
    tage = "".join(f'<label class="vw-schalter"><input type="checkbox" name="pt" value="{i}"{" checked" if i in prod else ""}><span>{esc(n)}</span></label>' for i, n in enumerate(term.WOCHENTAGE))
    vorlauf = "".join(f'<label>{esc(n)} (Tage)<input name="vorlauf_{a}" inputmode="numeric" value="{esc(cfg["vorlauf_" + a])}"></label>' for a, n in term.ARTEN)
    sperr_zeilen = "".join(
        f'<tr{sb.zeile("shop_sperrtage", s["id"])}><td>{esc(s["datum"])}</td><td>{esc(term.ART_NAMEN.get(s["art"], "alle Produkte"))}</td><td>{esc(s["grund"])}</td><td>Intern</td>'
        f'<td><form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="sperre_loeschen"><input type="hidden" name="sperr_id" value="{s["id"]}"><button class="danger" type="submit">löschen</button></form></td></tr>'
        for s in sperren)
    sperr_zeilen += "".join(f'<tr><td>{esc(z["datum"])}</td><td>{esc(term.ART_NAMEN.get(z["art"], "alle Produkte"))}</td><td>–</td><td>WordPress</td><td>In WordPress verwalten</td></tr>' for z in wp_sperren)
    art_opt = '<option value="">alle Produkte</option>' + "".join(f'<option value="{a}">{esc(n)}</option>' for a, n in term.ARTEN)
    glob = "".join(
        f'<tr{sb.zeile("shop_rabatte", r["id"])}><td>{esc(r["bezeichnung"] or "–")}</td><td>ab {r["ab_menge"]}</td><td>{(f"{r["prozent"]:g} %" if r["prozent"] else "")}</td><td>{esc(r["von"])} {esc(r["bis"])}</td>'
        f'<td><form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="rabatt_loeschen"><input type="hidden" name="rabatt_id" value="{r["id"]}"><input type="hidden" name="zurueck" value="/admin/shop/regeln">'
        f'<button class="danger" type="submit">löschen</button></form></td></tr>' for r in globale)
    standorte = _standort_namen()
    st_opt = '<option value="">alle Standorte</option>' + "".join(f'<option>{esc(n)}</option>' for n in standorte)
    prod_opt = '<option value="">alle Produkte dieser Art</option>' + "".join(f'<option value="{p["id"]}">{esc(p["name"])}</option>' for p in produkte)
    wt = {str(i): n for i, n in enumerate(term.WOCHENTAGE)}
    zeit_zeilen = "".join(
        f'<tr{sb.zeile("shop_abholzeiten", r["id"])}><td>{esc(r["standort"] or "alle")}</td><td>{esc(term.ART_NAMEN.get(r["art"], "alle Arten"))}</td>'
        f'<td>{esc(next((p["name"] for p in produkte if p["id"] == r["produkt_id"]), "alle") if r["produkt_id"] else "alle")}</td>'
        f'<td>{esc(", ".join(wt[t] for t in r["wochentage"].split(",") if t in wt) or "alle")}</td><td>{esc(r["zeiten"].replace(",", ", "))}</td>'
        f'<td><form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="abholzeit_loeschen"><input type="hidden" name="regel_id" value="{r["id"]}">'
        f'<button class="danger" type="submit">löschen</button></form></td></tr>' for r in zeitregeln)
    wt_boxen = "".join(f'<label class="vw-schalter"><input type="checkbox" name="wt" value="{i}"><span>{esc(n)}</span></label>' for i, n in enumerate(term.WOCHENTAGE))
    zeiten_abschnitt = f"""<h3>Abholzeiten</h3>
      <p class="vw-klein">Wenn für ein Produkt keine Regel gilt, wählt die Kundschaft nur den Tag. Mit einer Regel wählt sie aus den hier genannten Uhrzeiten. Die genaueste Regel gewinnt: Produkt vor Produktart vor allgemein, Standort vor allgemein. Vitrinen: immer 12:00 Uhr (Abholung) und 11:00 Uhr am Rückgabetag.</p>
      <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Standort</th><th>Art</th><th>Produkt</th><th>Wochentage</th><th>Uhrzeiten</th><th></th></tr>{zeit_zeilen or '<tr><td colspan="6">Noch keine Abholzeiten festgelegt.</td></tr>'}</table></div>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="abholzeit_neu"><div class="vw-raster">
        <label>Standort<select name="standort">{st_opt}</select></label><label>Produktart<select name="art">{art_opt}</select></label>
        <label>Einzelnes Produkt<select name="produkt_id">{prod_opt}</select></label>
        <label>Uhrzeiten (zum Beispiel 10:00, 10:30, 11:00)<input name="zeiten" required></label></div>
        <div class="vw-knopfreihe">{wt_boxen}</div><p class="vw-klein">Keine Wochentage angekreuzt = gilt an allen Tagen.</p>
        <button class="primary" type="submit">Abholzeiten hinzufügen</button></form>"""
    return (_meldungen(query) + _kopf("Regeln & Termine", "Vorlauf, Produktionstage, gesperrte Tage und Texte. Hier gilt alles zentral für den ganzen Shop.", "regeln")
            + f"""<form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="regeln_speichern">
      <h3>Produktionstage, Vorlauf und Ausnahmen</h3>
      <p>Diese Regeln gelten gemeinsam für den Shop und die Produktionsplanung und werden deshalb nur an einer Stelle gepflegt:
      <a href="/admin/produktion/regeln"><b>Produktion › Regeln</b></a>. Aktuell: Produktionstage {esc(", ".join(term.WOCHENTAGE[i][:2] for i in sorted(prod)))}.</p>
      <h3>Vitrinen-Miete</h3><div class="vw-raster"><label>Preis je weiteren Miettag (€)<input name="zusatztag" inputmode="decimal" value="{format(op.zusatztag_cent(cfg) / 100, ".2f").replace(".", ",")}"></label>
        {_abholort_feld("vitrine_standort", cfg["vitrine_standort"], f'<label>Abholort der Vitrinen<input name="vitrine_standort" value="{esc(cfg["vitrine_standort"])}"></label>')}
        <label>So weit im Voraus buchbar (Tage)<input name="max_tage_voraus" inputmode="numeric" value="{esc(cfg["max_tage_voraus"])}"></label></div>
      <p class="vw-klein">Abholung am Veranstaltungstag um 12:00, Rückgabe am Tag nach dem letzten Miettag bis 11:00. Zwischen Rückgabe und nächster Abholung liegt eine Stunde für Kontrolle und Reinigung. Buchbar sind 1, 2 oder 3 Miettage.</p>
      <h3>Texte im Bestellabschluss</h3>
      <label>Hinweis zur Zahlung<input name="hinweis_zahlung" maxlength="200" value="{esc(cfg["hinweis_zahlung"])}"></label>
      <label>Datenschutz-Zustimmung: Text neben dem Ankreuzfeld (leer = kein Feld)<input name="datenschutz_text" maxlength="300" value="{esc(cfg["datenschutz_text"])}"></label>
      <label>Datenschutz: Adresse der Seite<input name="datenschutz_link" maxlength="300" value="{esc(cfg["datenschutz_link"])}" placeholder="https://www.opapeters.de/datenschutz"></label>
      <p class="vw-klein">Rechtliche Texte werden hier nur eingetragen, nicht vorgegeben. Bitte nur geprüfte Formulierungen verwenden.</p>
      <label class="vw-schalter"><input type="checkbox" name="shop_aktiv" value="1"{" checked" if cfg["shop_aktiv"] == "1" else ""}><span>Shop ist für Kundschaft eingeschaltet</span></label>
      <button class="primary" type="submit">Speichern</button></form>
      {_sperrkalender(query, sperren, wp_sperren, wp_stand, art_opt)}
      <h3>Gesperrte Tage</h3>
      <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Tag</th><th>gilt für</th><th>Grund</th><th>Quelle</th><th></th></tr>{sperr_zeilen or '<tr><td colspan="5">Keine gesperrten Tage.</td></tr>'}</table></div>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="sperre_neu"><div class="vw-raster">
        <label>Einzelner Tag<input type="date" name="datum" required></label><label>gilt für<select name="art">{art_opt}</select></label><label>Grund<input name="grund" maxlength="120"></label></div>
        <button class="primary" type="submit">Tag sperren</button></form>
      """ + zeiten_abschnitt + f"""
      <h3>Rabatte für alle Produkte</h3>
      <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Bezeichnung</th><th>Menge</th><th>Prozent</th><th>Zeitraum</th><th></th></tr>{glob or '<tr><td colspan="5">Keine allgemeinen Rabatte.</td></tr>'}</table></div>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="rabatt_neu"><input type="hidden" name="zurueck" value="/admin/shop/regeln"><div class="vw-raster">
        <label>Bezeichnung<input name="bezeichnung" placeholder="Wintersale"></label><label>ab Menge<input name="ab_menge" value="1"></label><label>Prozent<input name="prozent" required></label>
        <label>Art<select name="art"><option value="aktion">Aktion</option><option value="staffel">Mengenstaffel</option></select></label><label>gültig ab<input name="von"></label><label>gültig bis<input name="bis"></label></div>
        <button class="primary" type="submit">Rabatt hinzufügen</button></form>""" + sb.leiste(h, "shop_sperrtage") + sb.leiste(h, "shop_abholzeiten") + sb.leiste(h, "shop_rabatte") + _skript())


# ------------------------------------------------------------ Geräte

def seite_geraete(h, query):
    if not h.darf("sortiment.verwalten"):
        return _kopf("Mietgeräte", "", "geraete") + '<div class="vw-meldung fehler">Berechtigung fehlt.</div>'
    con = _db()
    try:
        geraete = op.geraete_liste(con, _uid())
        belegung = [dict(z) for z in con.execute(
            "SELECT r.id, r.beginn, r.ende, r.status, r.notiz, g.name, g.groesse, b.bestellnummer FROM shop_reservierungen r JOIN shop_geraete g ON g.id=r.geraet_id "
            "LEFT JOIN shop_bestellungen b ON b.id=r.bestellung_id WHERE r.unternehmen_id=? AND r.status IN ('reserviert','blockiert') AND r.ende >= ? ORDER BY r.beginn LIMIT 200",
            (_uid(), op.jetzt().strftime("%Y-%m-%dT%H:%M")))]
    finally:
        con.close()
    z = "".join(f'<tr{sb.zeile("shop_geraete", g["id"])}><td>{esc(g["name"])}</td><td>{esc(g["groesse"])}</td><td>{"aktiv" if g["aktiv"] else "stillgelegt"}</td>'
                f'<td><form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="geraet_aktiv"><input type="hidden" name="geraet_id" value="{g["id"]}">'
                f'<input type="hidden" name="aktiv" value="{0 if g["aktiv"] else 1}"><button type="submit">{"stilllegen" if g["aktiv"] else "wieder aktivieren"}</button></form></td></tr>' for g in geraete)
    b = "".join(f'<tr{sb.zeile("shop_blockaden", x["id"]) if x["status"] == "blockiert" else ""}><td>{esc(x["name"])} ({esc(x["groesse"])})</td><td>{esc(x["beginn"].replace("T", " "))}</td><td>{esc(x["ende"].replace("T", " "))}</td>'
                f'<td>{esc(x["bestellnummer"] or ("gesperrt: " + x["notiz"]))}</td><td>'
                + (f'<form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="blockade_loeschen"><input type="hidden" name="res_id" value="{x["id"]}"><button class="danger" type="submit">aufheben</button></form>' if x["status"] == "blockiert" else "")
                + '</td></tr>' for x in belegung)
    gopt = "".join(f'<option value="{g["id"]}">{esc(g["name"])} ({esc(g["groesse"])})</option>' for g in geraete)
    return (_meldungen(query) + _kopf("Mietgeräte", "Der reale Bestand der Eisvitrinen. Der Shop vergibt nie mehr Geräte, als hier aktiv sind.", "geraete")
            + f"""<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Gerät</th><th>Größe</th><th>Stand</th><th></th></tr>{z or '<tr><td colspan="4">Noch kein Gerät.</td></tr>'}</table></div>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="geraet_neu"><div class="vw-raster">
        <label>Bezeichnung<input name="name" required placeholder="Vitrine 1"></label><label>Größe (wie beim Produkt, zum Beispiel 4)<input name="groesse" required></label></div>
        <button class="primary" type="submit">Gerät hinzufügen</button></form>
      <h3>Belegung</h3>
      <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Gerät</th><th>Abholung</th><th>Rückgabe</th><th>Bestellung</th><th></th></tr>{b or '<tr><td colspan="5">Keine kommenden Belegungen.</td></tr>'}</table></div>
      <h3>Gerät von Hand sperren</h3>
      <form method="post" action="/admin/shop/aktion" class="vw-formular"><input type="hidden" name="aktion" value="blockade_neu"><div class="vw-raster">
        <label>Gerät<select name="geraet_id">{gopt}</select></label><label>erster Miettag<input name="von" placeholder="JJJJ-MM-TT"></label><label>letzter Miettag<input name="bis" placeholder="JJJJ-MM-TT"></label>
        <label>Notiz<input name="notiz" maxlength="120" placeholder="zum Beispiel Buchung am Telefon"></label></div><button class="primary" type="submit">Sperren</button></form>
      <p class="vw-klein">Solange Buchungen noch an anderer Stelle (zum Beispiel auf der bisherigen Webseite) entstehen, hier jede dieser Buchungen als Sperre eintragen, damit nichts doppelt vergeben wird.</p>""" + sb.leiste(h, "shop_geraete") + sb.leiste(h, "shop_blockaden") + _skript())


# ------------------------------------------------------------ Bestellungen

def seite_bestellungen(h, query):
    if not h.darf("kundenauftraege.verwalten"):
        return _kopf("Shop-Bestellungen", "", "bestellungen") + '<div class="vw-meldung fehler">Für Kundenaufträge fehlt die Berechtigung.</div>'
    con = _db()
    try:
        liste = op.bestellungen_liste(con, _uid())
    finally:
        con.close()
    offen = [b for b in liste if b["uebergabe"] != "uebergeben"]

    def _marke(b):
        schluessel, text = op.uebergabe_status(b)
        farbe = {"uebergeben": "gruen", "offen": "gelb", "fehler": "gelb", "eingriff": "rot"}.get(schluessel, "gelb")
        extra = ""
        if schluessel != "uebergeben":
            extra = f' <span class="vw-klein">Versuche: {b["uebergabe_versuche"]}' + (f' · nächster: {esc(b["uebergabe_naechster"][:16])}' if b["uebergabe_naechster"] else "") + "</span>"
            if b["uebergabe_fehler"]:
                extra += f'<br><span class="vw-klein">{esc(b["uebergabe_fehler"])}</span>'
        return f'<span class="vw-marke {farbe}">{esc(text)}</span>{extra}'
    z = "".join(
        f'<tr><td>{esc(b["bestellnummer"])}</td><td>{esc(b["erstellt_am"][:16])}</td><td>{esc(b["kunde_name"])}</td><td>{esc(b["abholdatum"])} {esc(b["abholzeit"])} · {esc(b["standort"])}</td><td>{op.euro(b["summe_cent"])}</td>'
        f'<td>{_marke(b)}</td></tr>' for b in liste)
    knopf = ('<form method="post" action="/admin/shop/aktion"><input type="hidden" name="aktion" value="nachuebertragen"><button class="primary" type="submit">'
             f'{len(offen)} Bestellung(en) jetzt erneut übergeben</button></form>') if offen else ""
    hinweis = ('<div class="vw-meldung">Die Kundin sieht in jedem Fall „Bestellung erhalten": Die Bestellung ist bereits verbindlich gespeichert. '
               'Die Übergabe an die Kundenbestellungen wird automatisch wiederholt (nach 1, 2, 5, 10, 30, 60, 120 Minuten, danach alle 3 Stunden).</div>') if offen else ""
    return (_meldungen(query) + _kopf("Shop-Bestellungen", "Jede Bestellung aus dem Shop landet zuerst hier gesichert und wird dann an die Kundenbestellungen übergeben.", "bestellungen")
            + hinweis
            + knopf + '<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Nummer</th><th>Eingang</th><th>Kunde</th><th>Abholung</th><th>Summe</th><th>Übergabe</th></tr>'
            + (z or '<tr><td colspan="6">Noch keine Bestellung.</td></tr>') + '</table></div>'
            + '<p class="vw-klein">Die Bestellungen selbst bearbeitest du wie bisher unter Kundenbestellungen.</p>' + _skript())


# ------------------------------------------------------------ Aktionen

AKTIONEN = {"/admin/shop/aktion"}


def _mehrfach(form, name):
    """Alle Werte eines Ankreuzfeldes als Liste, auch bei keinem oder einem Kreuz."""
    werte = getattr(form, "alle", {}).get(name, form.get(name))
    return [werte] if isinstance(werte, str) else [str(x) for x in (werte or [])]


def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    def w(name, standard=""):
        wert = form.get(name, standard)
        return str(wert if wert is not None and not hasattr(wert, "content") else standard).strip()

    art = w("aktion")
    if art in vsr.AKTIONEN:
        return vsr.aktion(h, art, w, lambda name: _mehrfach(form, name), wer)
    ziel = w("zurueck") if w("zurueck").startswith("/admin/shop") else "/admin/shop"
    brauche = "kundenauftraege.verwalten" if art == "nachuebertragen" else "sortiment.verwalten"
    if not h.darf(brauche):
        return ("/admin/shop", "", "Dafür fehlt die Berechtigung.")
    uid = _uid()
    con = _db()
    try:
        if art == "produkt_speichern":
            daten = {k: w(k) for k in ("name", "art", "preis", "einheit", "geraet_groesse", "vorlauf_tage", "min_menge", "max_menge", "sichtbar_von", "sichtbar_bis",
                                       "standorte", "abholzeiten", "reihenfolge", "artikel_id", "beschreibung", "hinweis", "optionen_text", "sichtbar", "bild_url", "zutaten", "bild_alt", "personen_von", "personen_bis", "stueck", "wp_id", "wp_abgleich", "allergene_geprueft")}
            daten["allergene"], daten["spuren"] = _mehrfach(form, "allergene"), _mehrfach(form, "spuren")
            pid = int(w("id")) if w("id").isdigit() else None
            try:
                pid = op.produkt_speichern(con, uid, daten, pid)
                datei = form.get("bild")
                if datei is not None and hasattr(datei, "content") and datei.content:
                    op.bild_speichern(con, uid, pid, datei.content)
            except op.Fehler as f:
                return ("/admin/shop/produkt" + (f"?id={pid}" if pid else ""), "", str(f))
            H["sich"].protokollieren(wer, "Onlineshop", f"Produkt {pid}", f"Produkt „{daten['name']}“ gespeichert", unternehmen_id=uid, quelle="AP06")
            return (f"/admin/shop/produkt?id={pid}", "Gespeichert.", "")
        if art == "produkt_loeschen":
            op.produkt_loeschen(con, uid, int(w("id") or 0))
            H["sich"].protokollieren(wer, "Onlineshop", f"Produkt {w('id')}", "Produkt entfernt", unternehmen_id=uid, quelle="AP06")
            return ("/admin/shop", "Produkt entfernt.", "")
        if art == "produkt_sichtbar":
            an = w("sichtbar") == "1"
            op.produkt_sichtbar(con, uid, int(w("id") or 0), an)
            H["sich"].protokollieren(wer, "Onlineshop", f"Produkt {w('id')}", "Produkt im Shop eingeschaltet" if an else "Produkt versteckt", unternehmen_id=uid, quelle="Shop")
            return ("/admin/shop", "Gespeichert.", "")
        if art == "rabatt_neu":
            op.rabatt_speichern(con, uid, {k: w(k) for k in ("produkt_id", "ab_menge", "prozent", "cent_je_stueck", "von", "bis", "bezeichnung", "art")})
            return (ziel, "Rabatt hinzugefügt.", "")
        if art == "rabatt_loeschen":
            op.rabatt_loeschen(con, uid, int(w("rabatt_id") or 0))
            return (ziel, "Rabatt gelöscht.", "")
        if art in ("sperre_neu", "sperren_mehrfach", "sperren_zeitraum"):
            monat = w("sperrmonat")
            ziel = "/admin/shop/regeln" + ("?sperrmonat=" + monat if re.fullmatch(r"[0-9]{4}-[0-9]{2}", monat) else "")
            if art == "sperre_neu":
                tage = [w("datum")]
            elif art == "sperren_zeitraum":
                tage = op.sperrzeitraum(w("von"), w("bis"))
            else:
                tage = getattr(form, "alle", {}).get("tage", form.get("tage"))
                tage = [tage] if isinstance(tage, str) else (tage or [])
            n = op.sperrtage_setzen(con, uid, tage, w("art"), w("grund"))
            H["sich"].protokollieren(wer, "Onlineshop", "Sperrtage", f"{n} interne Sperrtage ergänzt", unternehmen_id=uid, quelle="AP06")
            return (ziel, f"{n} neue Sperre(n) gespeichert." if n else "Alle ausgewählten Tage sind bereits intern gesperrt.", "")
        if art == "sperre_loeschen":
            op.sperrtag_loeschen(con, uid, int(w("sperr_id") or 0))
            H["sich"].protokollieren(wer, "Onlineshop", "Sperrtage", "Interne Sperre aufgehoben", unternehmen_id=uid, quelle="AP06")
            return ("/admin/shop/regeln", "Interne Sperre aufgehoben; WordPress-Sperren bleiben bestehen.", "")
        if art == "regeln_speichern":
            zusatz = op.cent_aus_text(w("zusatztag"))
            if zusatz is None:
                return ("/admin/shop/regeln", "", "Der Preis je Miettag ist keine gültige Zahl.")
            if not w("max_tage_voraus").isdigit() or not (1 <= int(w("max_tage_voraus")) <= 730):
                return ("/admin/shop/regeln", "", "„So weit im Voraus buchbar“ muss zwischen 1 und 730 Tagen liegen.")
            with dbk.transaktion(con):
                op.einstellung_setzen(con, uid, "zusatztag_cent", str(zusatz))
                for k in ("vitrine_standort", "max_tage_voraus", "hinweis_zahlung", "datenschutz_text", "datenschutz_link"):
                    op.einstellung_setzen(con, uid, k, w(k))
                op.einstellung_setzen(con, uid, "shop_aktiv", "1" if w("shop_aktiv") == "1" else "0")
            H["sich"].protokollieren(wer, "Onlineshop", "Regeln", "Shop-Regeln gespeichert", unternehmen_id=uid, quelle="AP06")
            return ("/admin/shop/regeln", "Gespeichert.", "")
        if art == "abholzeit_neu":
            tage = form.get("wt")
            tage = [tage] if isinstance(tage, str) else (tage or [])
            op.abholzeit_speichern(con, uid, w("standort"), w("art"), w("produkt_id"), ",".join(str(t) for t in tage), w("zeiten"))
            return ("/admin/shop/regeln", "Abholzeiten gespeichert.", "")
        if art == "abholzeit_loeschen":
            op.abholzeit_loeschen(con, uid, int(w("regel_id") or 0))
            return ("/admin/shop/regeln", "Abholzeiten gelöscht.", "")
        if art == "geraet_neu":
            op.geraet_anlegen(con, uid, w("name"), w("groesse"))
            return ("/admin/shop/geraete", "Gerät hinzugefügt.", "")
        if art == "geraet_aktiv":
            op.geraet_aktiv(con, uid, int(w("geraet_id") or 0), w("aktiv") == "1")
            return ("/admin/shop/geraete", "Gespeichert.", "")
        if art == "blockade_neu":
            op.geraet_blockieren(con, uid, int(w("geraet_id") or 0), w("von"), w("bis"), w("notiz"))
            return ("/admin/shop/geraete", "Gerät gesperrt.", "")
        if art == "blockade_loeschen":
            op.blockade_loeschen(con, uid, int(w("res_id") or 0))
            return ("/admin/shop/geraete", "Sperre aufgehoben.", "")
        if art == "nachuebertragen":
            ok, offen = op.nachuebertragen(uid)
            return ("/admin/shop/bestellungen", f"{ok} übergeben." if not offen else "", f"{offen} konnten noch nicht übergeben werden." if offen else "")
    except op.Fehler as f:
        return (ziel, "", str(f))
    finally:
        con.close()
    return ("/admin/shop", "", "Unbekannte Aktion.")


SEITEN = {"/admin/shop": seite_produkte, "/admin/shop/produkt": seite_produkt, "/admin/shop/regeln": seite_regeln,
          "/admin/shop/geraete": seite_geraete, "/admin/shop/bestellungen": seite_bestellungen, **vsr.SEITEN}
TITEL = {"/admin/shop": "Onlineshop", "/admin/shop/produkt": "Produkt", "/admin/shop/regeln": "Regeln & Termine",
         "/admin/shop/geraete": "Mietgeräte", "/admin/shop/bestellungen": "Shop-Bestellungen", **vsr.TITEL}
