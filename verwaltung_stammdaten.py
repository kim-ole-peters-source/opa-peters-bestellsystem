#!/usr/bin/env python3
"""Verwaltungsseiten aus AP04: Artikel und Preise, Lieferanten, Prüfliste.

Liegt wie ``verwaltung_sicherheit.py`` in einer eigenen Datei. Die Rechenlogik
steht in ``stammdaten.py``; hier stehen nur Seiten und die Formularannahme.

Rechte
* ``sortiment.verwalten``  – die Seiten überhaupt sehen und Stammdaten ändern
* ``einkaufspreise.sehen`` – Einkaufspreise sehen und ändern. Ohne dieses Recht
  fehlen Preise im Text der Seite (nicht nur ausgeblendet) und werden von
  keiner Formularannahme akzeptiert.
"""

from urllib.parse import quote_plus

import stammdaten as stam
import datenbank as dbk
import sammelbearbeitung as sb

H = {}
SEITENGROESSE = 50


def init(helfer):
    H.update(helfer)


def esc(wert):
    return H["esc"](wert)


def _db():
    return H["db"]()


def _unternehmen():
    return H["unternehmen"]()


REITER = [
    ("produkte", "Produkte", "/admin/products"),
    ("artikel", "Artikel und Preise", "/admin/artikel"),
    ("lieferanten", "Lieferanten", "/admin/lieferanten"),
    ("pruefliste", "Prüfliste", "/admin/stammdaten/pruefliste"),
    ("preisliste", "Preisliste", "/admin/preisliste"),
    ("kategorien", "Warengruppen", "/admin/categories"),
    ("import", "Import", "/admin/import"),
]


def kopf(titel, unter="", aktionen="", aktiv=""):
    return H["admin_kopf"](titel, unter, aktionen, reiter=REITER, aktiv=aktiv)


def meldungen(query):
    msg = (query.get("msg", [""])[0] or "").strip()
    fehler = (query.get("error", [""])[0] or "").strip()
    teile = []
    if msg:
        teile.append(f'<div class="success box narrow">{esc(msg)}</div>')
    if fehler:
        teile.append(f'<div class="error box narrow">{esc(fehler)}</div>')
    return "".join(teile)


def _marke(text, farbe="grau"):
    return f'<span class="vw-marke {farbe}">{esc(text)}</span>'


def _zahl(wert, stellen=2):
    return esc(stam.als_kommazahl(wert, stellen))


def _je_text(zeile, basis, dichte):
    """'4,35 € / kg' oder ein Grund, warum es nicht geht."""
    if zeile["einkaufspreis"] is None:
        return "–"
    try:
        wert = stam.preis_je(zeile["einkaufspreis"], zeile["inhalt_menge"], zeile["inhalt_einheit"], basis, dichte=dichte)
    except (stam.EinheitenFehler, ValueError):
        return '<span class="vw-marke rot">nicht berechenbar</span>'
    return f"{_zahl(stam.runde(wert, 4), 2 if wert >= 1 else 4)} € / {esc(stam.einheit_text(basis))}"


def _eingabe(wert):
    """Zahl für ein Eingabefeld: ohne Tausenderpunkt, mit Komma, ohne überflüssige Nullen."""
    if wert is None or wert == "":
        return ""
    zahl = stam.dezimal(wert)
    return esc(format(zahl.normalize(), "f").replace(".", ","))


def _inhalt_text(zeile):
    if zeile["inhalt_menge"] is None or not zeile["inhalt_einheit"]:
        return "–"
    menge = stam.dezimal(zeile["inhalt_menge"]).normalize()
    return f"{esc(format(menge, 'f'))} {esc(stam.einheit_text(zeile['inhalt_einheit']))}"


def _zeilen_je_artikel(con, unternehmen, ids=None):
    sql = "SELECT * FROM produkt_haendler WHERE unternehmen_id=?"
    werte = [unternehmen]
    zeilen = {}
    for z in con.execute(sql + " ORDER BY haendler COLLATE NOCASE", werte):
        zeilen.setdefault(z["product_id"], []).append(z)
    return zeilen


# ================================================================ Artikelliste

def seite_artikel(handler, query):
    sehen = handler.darf("einkaufspreise.sehen")
    unternehmen = _unternehmen()
    q = (query.get("q", [""])[0] or "").strip()
    kat = (query.get("kat", [""])[0] or "").strip()
    lief = (query.get("lief", [""])[0] or "").strip()
    standort = (query.get("standort", [""])[0] or "").strip()
    status = (query.get("status", ["aktiv"])[0] or "aktiv")
    warn = (query.get("warn", [""])[0] or "") == "1"
    try:
        seite = max(1, int(query.get("seite", ["1"])[0] or 1))
    except ValueError:
        seite = 1

    con = _db()
    try:
        bedingungen = ["p.unternehmen_id=?", "p.deleted_at IS NULL"]
        werte = [unternehmen]
        if status == "aktiv":
            bedingungen.append("p.active=1")
        elif status == "inaktiv":
            bedingungen.append("p.active=0")
        if q:
            muster = f"%{q}%"
            bedingungen.append(
                "(p.name LIKE ? OR p.artikelnummer LIKE ? OR p.package_size LIKE ? OR p.source LIKE ? OR EXISTS "
                "(SELECT 1 FROM produkt_haendler h WHERE h.product_id=p.id AND h.unternehmen_id=p.unternehmen_id "
                "AND (h.artikelnummer LIKE ? OR h.haendler LIKE ?)))")
            werte += [muster] * 6
        if lief.isdigit():
            bedingungen.append("EXISTS (SELECT 1 FROM produkt_haendler h WHERE h.product_id=p.id AND "
                               "h.unternehmen_id=p.unternehmen_id AND h.lieferant_id=?)")
            werte.append(int(lief))
        produkte = con.execute(
            "SELECT p.* FROM products p WHERE " + " AND ".join(bedingungen) + " ORDER BY p.name COLLATE NOCASE",
            werte).fetchall()
        # Filter, die sich nicht in einer Abfrage ausdrücken lassen (Kategorienliste, Standorte)
        if kat:
            produkte = [p for p in produkte if H["product_has_category"](p["category"], kat)]
        if standort:
            produkte = [p for p in produkte if standort in H["product_visible_location_keys"](p["visible_to"])]
        zeilen = _zeilen_je_artikel(con, unternehmen)
        if warn:
            produkte = [p for p in produkte if stam.warnungen(p, zeilen.get(p["id"], []))]
        gesamt = len(produkte)
        seiten = max(1, (gesamt + SEITENGROESSE - 1) // SEITENGROESSE)
        seite = min(seite, seiten)
        sicht = produkte[(seite - 1) * SEITENGROESSE: seite * SEITENGROESSE]
        kategorien = [c["name"] for c in H["get_all_categories"](True)]
        lieferanten = con.execute(
            "SELECT id, name FROM stamm_lieferanten WHERE unternehmen_id=? ORDER BY name COLLATE NOCASE",
            (unternehmen,)).fetchall()
        offene = con.execute(
            "SELECT COUNT(*) FROM stamm_vorschlaege WHERE unternehmen_id=? AND status='offen'", (unternehmen,)
        ).fetchone()[0]
        reihen = []
        for p in sicht:
            zs = zeilen.get(p["id"], [])
            aktive = [z for z in zs if z["aktiv"]]
            namen = ", ".join(esc(z["haendler"]) for z in aktive) or '<span class="vw-klein">keiner</span>'
            warnungen = stam.warnungen(p, zs)
            fehler = sum(1 for s, _ in warnungen if s == "fehler")
            hinweis = ""
            if fehler:
                hinweis = _marke(f"{fehler} Fehler", "rot")
            elif warnungen:
                hinweis = _marke(f"{len(warnungen)} Hinweis" + ("e" if len(warnungen) > 1 else ""), "honig")
            preis = "<td class='zahl'>–</td>"
            if sehen:
                basis = stam._kalk_basis(None, None, p, aktive)
                preis = f"<td class='zahl'>{_je_text(p, basis, p['dichte'])}</td>" if p["einkaufspreis"] is not None \
                    else "<td class='zahl'>–</td>"
            orte = H["product_visible_location_keys"](p["visible_to"])
            alle = [l["id"] for l in H["get_locations"]()]
            if set(orte) >= set(alle):
                ort_text = "alle"
            else:
                ort_text = ", ".join(l["name"] for l in H["get_locations"]() if l["id"] in orte) or "keiner"
            reihen.append(
                f"<tr{sb.zeile('artikel', p['id'])}><td><a href='/admin/artikel/detail?id={p['id']}'><b>{esc(p['name'])}</b></a>"
                f"<small class='vw-klein-block'>{esc(p['package_size'])} · Nr. {esc(p['artikelnummer'] or '–')}</small></td>"
                f"<td>{esc(p['category'])}</td><td>{namen}</td>{preis}<td>{esc(ort_text)}</td>"
                f"<td>{_marke('aktiv', 'gruen') if p['active'] else _marke('inaktiv', 'grau')} {hinweis}</td></tr>")
        if not reihen:
            reihen.append("<tr><td colspan='6'>Keine Artikel zu diesen Filtern.</td></tr>")

        def optionen(paare, aktuell):
            return "".join(f'<option value="{esc(w)}" {"selected" if str(w) == str(aktuell) else ""}>{esc(t)}</option>'
                           for w, t in paare)

        filter_form = f"""
        <form method="get" action="/admin/artikel" class="vw-formular stamm-filter">
          <div class="vw-raster">
            <label>Suche<input name="q" value="{esc(q)}" placeholder="Name, Nummer, Lieferant …" autocomplete="off"></label>
            <label>Warengruppe<select name="kat"><option value="">alle</option>{optionen([(k, k) for k in kategorien], kat)}</select></label>
            <label>Lieferant<select name="lief"><option value="">alle</option>{optionen([(l['id'], l['name']) for l in lieferanten], lief)}</select></label>
            <label>Standort<select name="standort"><option value="">alle</option>{optionen([(l['id'], l['name']) for l in H['get_locations']()], standort)}</select></label>
            <label>Status<select name="status">{optionen([('aktiv', 'aktiv'), ('inaktiv', 'inaktiv'), ('alle', 'alle')], status)}</select></label>
            <label class="vw-schalter"><input type="checkbox" name="warn" value="1" {"checked" if warn else ""}> nur mit Hinweisen</label>
          </div>
          <button class="primary" type="submit">Filtern</button> <a class="button" href="/admin/artikel">Zurücksetzen</a>
        </form>"""

        def seitenlink(n, text):
            teile = [f"{k}={quote_plus(v)}" for k, v in
                     (("q", q), ("kat", kat), ("lief", lief), ("standort", standort), ("status", status),
                      ("warn", "1" if warn else "")) if v]
            return f'<a class="button" href="/admin/artikel?{"&".join(teile + [f"seite={n}"])}">{text}</a>'

        blaettern = ""
        if seiten > 1:
            blaettern = (f"<p>Seite {seite} von {seiten} · {gesamt} Artikel "
                         + (seitenlink(seite - 1, "‹ zurück") if seite > 1 else "")
                         + (" " + seitenlink(seite + 1, "weiter ›") if seite < seiten else "") + "</p>")
        pruef = (f'<a class="button" href="/admin/stammdaten/pruefliste">Prüfliste ({offene})</a>' if offene
                 else '<a class="button" href="/admin/stammdaten/pruefliste">Prüfliste</a>')
        kopfzeile = kopf("Artikel und Preise", f"{gesamt} Artikel · ein Artikel, überall derselbe", pruef, "artikel")
        preisspalte = "Preis je Einheit" if sehen else "Preis"
        hinweis_preis = "" if sehen else ("<p class='vw-klein'>Einkaufspreise sind nur für Benutzer mit dem Recht "
                                          "„Einkaufspreise sehen“ sichtbar.</p>")
        return f"""
        {kopfzeile}{meldungen(query)}{filter_form}{hinweis_preis}
        <div class="vw-tabelle-wrap"><table class="vw-tabelle">
          <thead><tr><th>Artikel</th><th>Warengruppe</th><th>Lieferanten</th><th class="zahl">{preisspalte}</th><th>Standorte</th><th>Status</th></tr></thead>
          <tbody>{''.join(reihen)}</tbody></table></div>
        {blaettern}{sb.leiste(handler, "artikel")}"""
    finally:
        con.close()


# ================================================================ Artikel-Detail

def seite_artikel_detail(handler, query):
    sehen = handler.darf("einkaufspreise.sehen")
    unternehmen = _unternehmen()
    pid = (query.get("id", [""])[0] or "")
    con = _db()
    try:
        p = con.execute("SELECT * FROM products WHERE id=? AND unternehmen_id=?",
                        (pid if pid.isdigit() else 0, unternehmen)).fetchone()
        if not p:
            return kopf("Artikel", "", "", "artikel") + "<div class='error box narrow'>Der Artikel wurde nicht gefunden.</div>"
        zs = con.execute("SELECT * FROM produkt_haendler WHERE product_id=? AND unternehmen_id=? ORDER BY aktiv DESC, haendler COLLATE NOCASE",
                         (p["id"], unternehmen)).fetchall()
        aktive = [z for z in zs if z["aktiv"]]
        basis = stam._kalk_basis(None, None, p, aktive)
        warn = stam.warnungen(p, zs)
        nutz = stam.verwendung(con, unternehmen, p["id"])
        lieferanten = con.execute(
            "SELECT id, name FROM stamm_lieferanten WHERE unternehmen_id=? AND aktiv=1 ORDER BY name COLLATE NOCASE",
            (unternehmen,)).fetchall()

        warnbox = ""
        if warn:
            punkte = "".join(f"<li>{'⛔' if s == 'fehler' else '⚠️'} {esc(t)}</li>" for s, t in warn)
            warnbox = f"<div class='box narrow'><b>Hinweise zu diesem Artikel</b><ul>{punkte}</ul></div>"

        def einheit_optionen(aktuell):
            info = stam.einheit_info(aktuell or "")
            kanon = info[2] if info else ""
            return "".join(f'<option value="{k}" {"selected" if k == kanon else ""}>{t}</option>'
                           for k, t in stam.EINHEIT_AUSWAHL)

        def bestell_optionen(aktuell):
            return "".join(f'<option value="{k}" {"selected" if (aktuell or "") == k else ""}>{t}</option>'
                           for k, t in stam.BESTELLEINHEIT_AUSWAHL)

        def lieferant_optionen(aktuell):
            return "".join(f'<option value="{l["id"]}" {"selected" if l["id"] == aktuell else ""}>{esc(l["name"])}</option>'
                           for l in lieferanten)

        if sehen:
            reihen = []
            for z in zs:
                geprueft = _marke("geprüft", "gruen") if z["gebinde_geprueft"] else _marke("ungeprüft", "honig")
                reihen.append(f"""
                <tr class="{'' if z['aktiv'] else 'vw-leise'}">
                  <td><b>{esc(z['haendler'])}</b>{' ' + _marke('★ bevorzugt', 'gruen') if z['id'] == p['bevorzugt_bezug_id'] else ''}<small class="vw-klein-block">Art.-Nr. {esc(z['artikelnummer'] or '–')}</small></td>
                  <td>{_inhalt_text(z)}{'<small class="vw-klein-block">Bestelleinheit: ' + esc(stam.einheit_text(z['bestelleinheit'])) + '</small>' if z['bestelleinheit'] else ''}</td>
                  <td class="zahl">{_zahl(z['einkaufspreis']) + ' €' if z['einkaufspreis'] is not None else '–'}<small class="vw-klein-block">je Gebinde</small></td>
                  <td class="zahl">{_je_text(z, basis, p['dichte'])}<small class="vw-klein-block">je Kalkulationseinheit</small></td>
                  <td>{esc(z['preis_stand'] or '–')}</td><td>{geprueft} {'' if z['aktiv'] else _marke('inaktiv')}</td>
                  <td><details class="vw-aufklapp"><summary>Ändern</summary>
                    <form method="post" action="/admin/artikel/bezug" class="vw-formular">
                      <input type="hidden" name="product_id" value="{p['id']}"><input type="hidden" name="zeile_id" value="{z['id']}">
                      <input type="hidden" name="stand" value="{z['revision']}">
                      <label>Lieferant<select name="lieferant_id">{lieferant_optionen(z['lieferant_id'])}</select></label>
                      <label>Lieferantenartikelnummer<input name="artikelnummer" value="{esc(z['artikelnummer'] or '')}"></label>
                      <label>Gebindepreis netto (€)<input name="preis" inputmode="decimal" value="{_eingabe(z['einkaufspreis'])}"></label>
                      <div class="vw-zwei">
                        <label>Inhalt je Gebinde<input name="inhalt_menge" inputmode="decimal" value="{_eingabe(z['inhalt_menge'])}"></label>
                        <label>Einheit<select name="inhalt_einheit">{einheit_optionen(z['inhalt_einheit'])}</select></label>
                      </div>
                      <label>Bestelleinheit<select name="bestelleinheit">{bestell_optionen(z['bestelleinheit'])}</select></label>
                      <label class="vw-schalter"><input type="checkbox" name="bestaetigt" value="1" {'checked' if z['gebinde_geprueft'] else ''}> Gebindegröße geprüft</label>
                      <label class="vw-schalter"><input type="checkbox" name="aktiv" value="1" {'checked' if z['aktiv'] else ''}> Bezugsquelle aktiv</label>
                      <label>Bemerkung zur Änderung<input name="bemerkung" placeholder="optional"></label>
                      <button class="primary" type="submit">Speichern</button>
                    </form></details></td></tr>""")
            if not reihen:
                reihen.append("<tr><td colspan='7'>Noch keine Bezugsquelle.</td></tr>")
            neu = f"""
            <details class="vw-aufklapp"><summary>+ Neue Bezugsquelle (Lieferant oder Produktionsstelle)</summary>
              <form method="post" action="/admin/artikel/bezug" class="vw-formular">
                <input type="hidden" name="product_id" value="{p['id']}">
                <label>Lieferant<select name="lieferant_id" required>{lieferant_optionen(None)}</select></label>
                <p class="vw-klein">Der Lieferant fehlt? Erst unter <a href="/admin/lieferanten">Lieferanten</a> anlegen.</p>
                <label>Lieferantenartikelnummer<input name="artikelnummer"></label>
                <label>Gebindepreis netto (€)<input name="preis" inputmode="decimal"></label>
                <div class="vw-zwei">
                  <label>Inhalt je Gebinde<input name="inhalt_menge" inputmode="decimal" required></label>
                  <label>Einheit<select name="inhalt_einheit">{einheit_optionen(basis)}</select></label>
                </div>
                <label>Bestelleinheit<select name="bestelleinheit">{bestell_optionen('')}</select></label>
                <button class="primary" type="submit">Bezugsquelle anlegen</button>
              </form></details>"""
            einkauf = f"""
            <h3>Lieferanten und Einkaufspreise</h3>
            <p class="vw-klein">Jede Änderung wird im Preisverlauf festgehalten. Welcher Preis kalkuliert wird, steht im Kasten „Kalkulationspreis“.</p>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle">
              <thead><tr><th>Lieferant</th><th>Gebinde</th><th class="zahl">Gebindepreis</th><th class="zahl">Preis je Einheit</th><th>Stand</th><th>Gebinde</th><th></th></tr></thead>
              <tbody>{''.join(reihen)}</tbody></table></div>{neu}"""
            hist = stam.historie(con, unternehmen, p["id"], 100)
            hz = "".join(
                f"<tr><td>{esc(h['zeitpunkt'].replace('T', ' ')[:16])}</td><td>{esc(h['lieferant_name'])}</td>"
                f"<td class='zahl'>{_zahl(h['alter_preis']) if h['alter_preis'] is not None else '–'}</td>"
                f"<td class='zahl'>{_zahl(h['neuer_preis']) if h['neuer_preis'] is not None else '–'}</td>"
                f"<td>{_inhalt_text(h)}</td><td>{esc(h['benutzer'])}</td>"
                f"<td>{esc(stam.HERKUENFTE.get(h['herkunft'], h['herkunft']))}{(' · ' + esc(h['bemerkung'])) if h['bemerkung'] else ''}</td></tr>"
                for h in hist) or "<tr><td colspan='7'>Noch keine Änderungen aufgezeichnet.</td></tr>"
            verlauf = f"""
            <h3>Preisverlauf</h3>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle">
              <thead><tr><th>Zeitpunkt</th><th>Lieferant</th><th class="zahl">bisher (€)</th><th class="zahl">neu (€)</th><th>Gebinde</th><th>Benutzer</th><th>Herkunft</th></tr></thead>
              <tbody>{hz}</tbody></table></div>"""
        else:
            namen = ", ".join(esc(z["haendler"]) for z in aktive) or "keiner"
            einkauf = f"<h3>Lieferanten</h3><p>{namen}</p><p class='vw-klein'>Einkaufspreise sind nur für Benutzer mit dem Recht „Einkaufspreise sehen“ sichtbar.</p>"
            verlauf = ""

        kalkulation = ""
        if sehen:
            alt = stam.alternativen(p, zs)
            methode = p["kalk_methode"] or "bevorzugt"
            if p["kalk_status"] == "fehlt":
                aktuell = (f"<p><b>⛔ Kein gültiger Kalkulationspreis.</b> {esc(p['kalk_grund'] or '')} "
                           "Rezepte mit diesem Artikel sind als unvollständig gekennzeichnet.</p>")
            elif p["einkaufspreis"] is not None:
                aktuell = (f"<p><b>Verwendet wird: {_je_text(p, basis, p['dichte'])}</b></p>"
                           f"<p class='vw-klein'>Warum: {esc(p['kalk_grund'] or stam.KALK_METHODEN.get(methode, ''))}</p>")
            else:
                aktuell = "<p><b>Noch kein Kalkulationspreis.</b></p>"
            if alt:
                namen = ", ".join(f"{esc(n)} ({_zahl(w)} € je {esc(stam.einheit_text(b))})" for n, w, b in alt)
                aktuell += (f"<p class='vw-klein'>💡 Günstiger wäre: {namen}. Das ändert die Kalkulation nicht von selbst – "
                            "Methode unten bewusst wählen.</p>")
            bez_opt = "".join(f'<option value="{z["id"]}" {"selected" if z["id"] == p["bevorzugt_bezug_id"] else ""}>'
                              f'{esc(z["haendler"])} · {esc(z["artikelnummer"] or "ohne Nr.")} · {_inhalt_text(z)}</option>'
                              for z in zs if z["aktiv"])
            meth_opt = "".join(f'<option value="{k}" {"selected" if k == methode else ""}>{t}</option>'
                               for k, t in stam.KALK_METHODEN.items() if k != "uebernommen")
            kalkulation = f"""
            <h3>Kalkulationspreis</h3>
            <div class="box narrow">{aktuell}</div>
            <form method="post" action="/admin/artikel/kalkulation" class="vw-formular">
              <input type="hidden" name="product_id" value="{p['id']}">
              <label>Methode<select name="methode">{meth_opt}</select></label>
              <label>Bevorzugte Bezugsquelle<select name="bezug_id"><option value="">– keine –</option>{bez_opt}</select></label>
              <label>Manueller Preis je {esc(stam.einheit_text(basis))} (nur bei „manuell“)<input name="manuell" inputmode="decimal" value="{esc(_eingabe(stam.dezimal(p['kalk_preis_manuell'])) if p['kalk_preis_manuell'] else '')}"></label>
              <button class="primary" type="submit">Kalkulationsmethode speichern</button>
            </form>"""
        kalk_info = (p["kalk_einheit"] or "").lower()
        einstellungen = f"""
        <h3>Einheiten</h3>
        <form method="post" action="/admin/artikel/einstellungen" class="vw-formular">
          <input type="hidden" name="product_id" value="{p['id']}">
          <div class="vw-raster">
            <label>Kalkulationseinheit<select name="kalk_einheit">
              <option value="">automatisch ({esc(stam.einheit_text(basis))})</option>
              {''.join(f'<option value="{k}" {"selected" if k == kalk_info else ""}>{t}</option>' for k, t in (('kg', 'kg'), ('l', 'l'), ('st', 'Stück')))}
            </select></label>
            <label>Dichte (kg je Liter)<input name="dichte" inputmode="decimal" value="{esc(p['dichte'] or '')}" placeholder="nur wenn nötig, z. B. 1,03"></label>
          </div>
          <p class="vw-klein">Kilogramm und Liter werden nie einfach gleichgesetzt. Rezepte in Litern bei einem Artikel in kg
          rechnen nur mit einer hier eingetragenen Dichte.</p>
          <button class="button" type="submit">Einheiten speichern</button>
        </form>"""

        orte = H["product_visible_location_keys"](p["visible_to"])
        ort_namen = [l["name"] for l in H["get_locations"]() if l["id"] in orte]
        verw = (f"<ul><li>Interne Bestellungen: <b>{nutz['bestellungen']}</b> Posten</li>"
                f"<li>Rezepte: <b>{nutz['rezepte']}</b> Zutaten</li><li>Inventuren: <b>{nutz['inventuren']}</b></li></ul>")
        if sum(nutz.values()):
            verw += "<p class='vw-klein'>Dieser Artikel kommt in Vorgängen vor und kann deshalb nicht gelöscht, nur deaktiviert werden.</p>"
        stamm = f"""
        <h3>Stammdaten</h3>
        <p>{esc(p['category'])} · {esc(p['package_size'])} · Hausnummer {esc(p['artikelnummer'] or '–')} ·
           Standorte: {esc(', '.join(ort_namen) if ort_namen else 'keiner')}</p>
        <p><a class="button" href="/admin/edit-product?id={p['id']}">Name, Warengruppe, Standorte und Sichtbarkeit bearbeiten</a></p>
        <h3>Verwendung</h3>{verw}"""
        status = _marke("aktiv", "gruen") if p["active"] else _marke("inaktiv")
        if p["deleted_at"]:
            status = _marke("gelöscht" + (f" (zusammengeführt in Nr. {p['zusammengefuehrt_in']})" if p["zusammengefuehrt_in"] else ""), "rot")
        return (kopf(p["name"], f"{esc(p['package_size'])} · {status}",
                     '<a class="button" href="/admin/artikel">‹ Zurück zur Liste</a>', "artikel")
                + meldungen(query) + warnbox + einkauf + kalkulation + einstellungen + stamm + verlauf)
    finally:
        con.close()


# ================================================================ Lieferanten

def seite_lieferanten(handler, query):
    sehen = handler.darf("einkaufspreise.sehen")
    unternehmen = _unternehmen()
    con = _db()
    try:
        liste = con.execute(
            "SELECT l.*, (SELECT COUNT(DISTINCT h.product_id) FROM produkt_haendler h WHERE h.lieferant_id=l.id "
            "AND h.unternehmen_id=l.unternehmen_id AND h.aktiv=1) AS artikel FROM stamm_lieferanten l "
            "WHERE l.unternehmen_id=? ORDER BY l.aktiv DESC, l.name COLLATE NOCASE", (unternehmen,)).fetchall()
    finally:
        con.close()
    arten = dict(stam.ARTEN)
    reihen = "".join(
        f"<tr class='{'' if l['aktiv'] else 'vw-leise'}'{sb.zeile('lieferanten', l['id'])}><td><a href='/admin/lieferanten/detail?id={l['id']}'><b>{esc(l['name'])}</b></a></td>"
        f"<td>{esc(arten.get(l['art'], l['art']))}</td><td>{esc(l['ansprechpartner'])}</td>"
        f"<td>{esc(l['telefon'])}{'<br>' if l['telefon'] and l['email'] else ''}{esc(l['email'])}</td>"
        f"<td class='zahl'>{l['artikel']}</td><td>{'' if l['aktiv'] else _marke('inaktiv')}</td></tr>" for l in liste
    ) or "<tr><td colspan='6'>Noch keine Lieferanten.</td></tr>"
    return f"""
    {kopf('Lieferanten', f'{len(liste)} Lieferanten und Bezugsquellen', '', 'lieferanten')}{meldungen(query)}{_preis_hinweis(handler)}
    <div class="vw-tabelle-wrap"><table class="vw-tabelle">
      <thead><tr><th>Firma</th><th>Art</th><th>Ansprechpartner</th><th>Kontakt</th><th class="zahl">Artikel</th><th></th></tr></thead>
      <tbody>{reihen}</tbody></table></div>{sb.leiste(handler, "lieferanten")}
    <details class="vw-aufklapp"><summary>+ Neuen Lieferanten anlegen</summary>{_lieferant_formular(None)}</details>"""


def _preis_hinweis(handler):
    if not (handler.darf("buchhaltung.verwalten") and handler.darf("einkaufspreise.sehen")):
        return ""
    return ('<p class="vw-klein">Hier stehen die Kontaktdaten. Neue Preise übernehmen, Rechnungen hochladen und festlegen, von wem Rechnungen gesucht werden: '
            '<a href="/admin/rechnungen">Lieferantenpreise</a>.</p>')


def _lieferant_formular(l):
    wert = (lambda k: esc(l[k]) if l else "")
    art_opt = "".join(f'<option value="{k}" {"selected" if l and l["art"] == k else ""}>{t}</option>' for k, t in stam.ARTEN)
    return f"""
    <form method="post" action="/admin/lieferanten/speichern" class="vw-formular">
      <input type="hidden" name="id" value="{l['id'] if l else ''}">
      <div class="vw-raster">
        <label>Firmenname *<input name="name" required value="{wert('name')}"></label>
        <label>Art<select name="art">{art_opt}</select></label>
        <label>Ansprechpartner<input name="ansprechpartner" value="{wert('ansprechpartner')}"></label>
        <label>Telefon<input name="telefon" value="{wert('telefon')}"></label>
        <label>E-Mail<input name="email" type="email" value="{wert('email')}"></label>
        <label>Kundennummer<input name="kundennummer" value="{wert('kundennummer')}"></label>
      </div>
      <label>Adresse<input name="adresse" value="{wert('adresse')}"></label>
      <label>Bestellinformationen (Bestellweg, Lieferzeiten, Mindestbestellwert …)<textarea name="bestellinfo" rows="3">{wert('bestellinfo')}</textarea></label>
      <label class="vw-schalter"><input type="checkbox" name="aktiv" value="1" {'checked' if (not l or l['aktiv']) else ''}> aktiv</label>
      <button class="primary" type="submit">Speichern</button>
    </form>"""


def seite_lieferant_detail(handler, query):
    sehen = handler.darf("einkaufspreise.sehen")
    unternehmen = _unternehmen()
    lid = (query.get("id", [""])[0] or "")
    con = _db()
    try:
        l = con.execute("SELECT * FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?",
                        (lid if lid.isdigit() else 0, unternehmen)).fetchone()
        if not l:
            return kopf("Lieferant", "", "", "lieferanten") + "<div class='error box narrow'>Der Lieferant wurde nicht gefunden.</div>"
        zeilen = con.execute(
            "SELECT h.*, p.name AS artikel, p.package_size AS gebinde_text, p.dichte AS dichte, p.kalk_einheit AS kalk "
            "FROM produkt_haendler h JOIN products p ON p.id=h.product_id AND p.unternehmen_id=h.unternehmen_id "
            "WHERE h.lieferant_id=? AND h.unternehmen_id=? AND p.deleted_at IS NULL ORDER BY p.name COLLATE NOCASE",
            (l["id"], unternehmen)).fetchall()
    finally:
        con.close()
    reihen = []
    for z in zeilen:
        preis = ""
        if sehen:
            preis = (f"<td class='zahl'>{_zahl(z['einkaufspreis']) + ' €' if z['einkaufspreis'] is not None else '–'}</td>")
        reihen.append(
            f"<tr class='{'' if z['aktiv'] else 'vw-leise'}'><td><a href='/admin/artikel/detail?id={z['product_id']}'>{esc(z['artikel'])}</a></td>"
            f"<td>{esc(z['artikelnummer'] or '–')}</td><td>{_inhalt_text(z)}</td>"
            f"<td>{esc(stam.einheit_text(z['bestelleinheit'])) if z['bestelleinheit'] else '–'}</td>{preis}</tr>")
    preiskopf = "<th class='zahl'>Gebindepreis</th>" if sehen else ""
    tabelle = "".join(reihen) or "<tr><td colspan='5'>Diesem Lieferanten sind noch keine Artikel zugeordnet.</td></tr>"
    return f"""
    {kopf(l['name'], esc(dict(stam.ARTEN).get(l['art'], '')), '<a class="button" href="/admin/lieferanten">‹ Zurück zur Liste</a>', 'lieferanten')}
    {meldungen(query)}
    {_lieferant_formular(l)}
    <h3>Zugeordnete Artikel</h3>
    <div class="vw-tabelle-wrap"><table class="vw-tabelle">
      <thead><tr><th>Artikel</th><th>Lieferantenartikelnummer</th><th>Gebinde</th><th>Bestelleinheit</th>{preiskopf}</tr></thead>
      <tbody>{tabelle}</tbody></table></div>
    {'' if sehen else "<p class='vw-klein'>Einkaufspreise sind nur für Benutzer mit dem Recht „Einkaufspreise sehen“ sichtbar.</p>"}"""


# ================================================================ Prüfliste

def seite_pruefliste(handler, query):
    unternehmen = _unternehmen()
    con = _db()
    try:
        offen = con.execute(
            "SELECT v.*, p.name AS pname FROM stamm_vorschlaege v LEFT JOIN products p ON p.id=v.product_id "
            "WHERE v.unternehmen_id=? AND v.status='offen' ORDER BY v.art, v.id LIMIT 500", (unternehmen,)).fetchall()
        zeilen = {z["id"]: z for z in con.execute(
            "SELECT * FROM produkt_haendler WHERE unternehmen_id=? AND gebinde_geprueft=0", (unternehmen,))}
        produkte = {p["id"]: p for p in con.execute(
            "SELECT * FROM products WHERE unternehmen_id=?", (unternehmen,))}
    finally:
        con.close()
    gruppen = {"gebinde_geraten": [], "artikel_dublette": [], "lieferant_aehnlich": [], "kalk_quelle": []}
    for v in offen:
        gruppen.setdefault(v["art"], []).append(v)

    def einheit_opt(aktuell):
        info = stam.einheit_info(aktuell or "")
        return "".join(f'<option value="{k}" {"selected" if info and info[2] == k else ""}>{t}</option>' for k, t in stam.EINHEIT_AUSWAHL)

    def _kanon(einheit):
        info = stam.einheit_info(einheit or "")
        return info[2] if info else ""

    g = []
    for v in gruppen["gebinde_geraten"]:
        z = zeilen.get(v["bezug_id"])
        if not z:
            continue
        menge = _eingabe(z["inhalt_menge"])
        g.append(f"""<li><div{sb.zeile("gebinde", v["id"], z["id"], menge, _kanon(z["inhalt_einheit"])) if menge and _kanon(z["inhalt_einheit"]) else ""}>{esc(v['text'])}
          <form method="post" action="/admin/stammdaten/gebinde-bestaetigen" class="vw-formular">
            <input type="hidden" name="vorschlag_id" value="{v['id']}"><input type="hidden" name="zeile_id" value="{z['id']}">
            <div class="vw-zwei"><label>Inhalt je Gebinde<input name="inhalt_menge" inputmode="decimal" value="{menge}" required></label>
            <label>Einheit<select name="inhalt_einheit">{einheit_opt(z['inhalt_einheit'])}</select></label></div>
            <button class="primary" type="submit">Richtig – bestätigen</button>
            <a class="button" href="/admin/artikel/detail?id={z['product_id']}">Artikel öffnen</a></form></div></li>""")
    d = []
    for v in gruppen["artikel_dublette"]:
        a, b = produkte.get(v["product_id"]), produkte.get(v["bezug_id"])
        if not a or not b or a["deleted_at"] or b["deleted_at"]:
            continue
        gleich = (stam.schluessel(a["package_size"]) == stam.schluessel(b["package_size"])
                  and stam.schluessel(a["category"]) == stam.schluessel(b["category"]))
        knopf = ""
        if gleich:
            knopf = f"""<form method="post" action="/admin/stammdaten/zusammenfuehren" class="vw-formular"
               data-confirm="Nr. {b['id']} in Nr. {a['id']} zusammenführen? Bezugsquellen und Rezepte wandern zu Nr. {a['id']}, alte Bestellungen bleiben unverändert.">
               <input type="hidden" name="vorschlag_id" value="{v['id']}"><input type="hidden" name="behalten" value="{a['id']}">
               <input type="hidden" name="entfernen" value="{b['id']}">
               <button class="primary" type="submit">Nr. {b['id']} in Nr. {a['id']} zusammenführen</button></form>"""
        d.append(f"<li><div{sb.zeile('hinweise', v['id'])}>{esc(v['text'])} <a href='/admin/artikel/detail?id={a['id']}'>Nr. {a['id']}</a> · "
                 f"<a href='/admin/artikel/detail?id={b['id']}'>Nr. {b['id']}</a>{knopf}"
                 f"{_ablehnen(v['id'], 'Kein Duplikat / ignorieren')}</div></li>")
    k = [f"<li>{esc(v['text'])} <a class='button' href='/admin/artikel/detail?id={v['product_id']}'>Artikel öffnen</a></li>"
         for v in gruppen["kalk_quelle"]]
    s = [f"<li><div{sb.zeile('hinweise', v['id'])}>{esc(v['text'])}{_ablehnen(v['id'], 'Verschiedene Lieferanten – ignorieren')}</div></li>"
         for v in gruppen["lieferant_aehnlich"]]

    def block(titel, erklaerung, punkte):
        inhalt = f"<ul>{''.join(punkte)}</ul>" if punkte else "<p>✅ Nichts offen.</p>"
        return f"<h3>{titel} ({len(punkte)})</h3><p class='vw-klein'>{erklaerung}</p>{inhalt}"

    return f"""
    {kopf('Prüfliste Stammdaten', 'Hier steht, was das System nicht allein entscheiden darf.', '', 'pruefliste')}{meldungen(query)}
    {block('Gebindegrößen prüfen', 'Früher wurde der Inhalt aus dem Gebindetext geraten („EI 13 KG“). Bitte den echten Inhalt je Gebinde bestätigen oder korrigieren – erst dann gilt der Preis je Einheit als verlässlich.', g)}
    {block('Mögliche doppelte Artikel', 'Nur Artikel mit gleichem Namen, Gebinde und Warengruppe lassen sich per Klick zusammenführen. Bei Abweichungen bitte von Hand prüfen.', d)}
    {block('Kalkulationspreis ohne klare Quelle', 'Der bisherige Preis wurde unverändert übernommen und nicht überschrieben. Sobald dort die bevorzugte Bezugsquelle gewählt ist, verschwindet der Eintrag.', k)}
    {block('Ähnliche Lieferantennamen', 'Wurden nicht automatisch zusammengelegt. Ist es derselbe Lieferant, benennt man einen um und ordnet die Artikel zu.', s)}{sb.leiste(handler, "gebinde")}{sb.leiste(handler, "hinweise")}"""


def _ablehnen(vorschlag_id, text):
    return (f'<form method="post" action="/admin/stammdaten/vorschlag" class="vw-formular">'
            f'<input type="hidden" name="vorschlag_id" value="{vorschlag_id}">'
            f'<button class="button" type="submit">{esc(text)}</button></form>')


# ================================================================ Formularannahme

def aktion(handler, path, form, wer):
    """Nimmt ein Formular an. -> (Zieladresse, Meldung, Fehler)."""
    unternehmen = _unternehmen()

    def wert(name, standard=""):
        return str(form.get(name, standard) or "").strip()

    def zurueck_artikel(pid, msg="", fehler=""):
        return (f"/admin/artikel/detail?id={pid}", msg, fehler)

    con = _db()
    try:
        if path == "/admin/artikel/bezug":
            if not handler.darf("einkaufspreise.sehen"):
                return ("/admin/artikel", "", "Für Einkaufspreise fehlt die Berechtigung.")
            pid = int(wert("product_id") or 0)
            zeile_id = int(wert("zeile_id") or 0) or None
            try:
                if zeile_id:
                    aktuell = con.execute("SELECT revision FROM produkt_haendler WHERE id=? AND unternehmen_id=?",
                                          (zeile_id, unternehmen)).fetchone()
                    if aktuell and str(aktuell["revision"]) != wert("stand"):
                        return zurueck_artikel(pid, "", "Diese Bezugszeile wurde inzwischen von jemand anderem geändert. "
                                                        "Bitte die Seite neu laden und die Änderung noch einmal eintragen.")
                with dbk.transaktion(con):
                    _, geaendert = stam.bezugszeile_speichern(
                        con, unternehmen, pid, "", artikelnummer=wert("artikelnummer") or None,
                        preis=wert("preis") or None, inhalt_menge=wert("inhalt_menge") or None,
                        inhalt_einheit=wert("inhalt_einheit") or None,
                        bestelleinheit=wert("bestelleinheit"), benutzer=wer, herkunft="manuell",
                        bemerkung=wert("bemerkung"), zeile_id=zeile_id,
                        aktiv=(wert("aktiv") == "1") if zeile_id else True,
                        gebinde_bestaetigt=(wert("bestaetigt") == "1") if zeile_id else False,
                        lieferant_id=int(wert("lieferant_id") or 0) or None, neue_zeile=not zeile_id)
                return zurueck_artikel(pid, "Gespeichert." if geaendert else "Keine Änderung.")
            except ValueError as fehler:
                return zurueck_artikel(pid, "", str(fehler))
        if path == "/admin/artikel/kalkulation":
            if not handler.darf("einkaufspreise.sehen"):
                return ("/admin/artikel", "", "Für Einkaufspreise fehlt die Berechtigung.")
            pid = int(wert("product_id") or 0)
            try:
                with dbk.transaktion(con):
                    stam.kalk_einstellen(con, unternehmen, pid, wert("methode"),
                                         bezug_id=int(wert("bezug_id") or 0) or None,
                                         manuell=wert("manuell") or None, benutzer=wer)
                return zurueck_artikel(pid, "Kalkulationsmethode gespeichert.")
            except ValueError as fehler:
                return zurueck_artikel(pid, "", str(fehler))
        if path == "/admin/artikel/einstellungen":
            pid = int(wert("product_id") or 0)
            kalk = wert("kalk_einheit").lower()
            try:
                if kalk and (not stam.einheit_info(kalk) or stam.einheit_info(kalk)[0] == stam.GEBINDE):
                    raise ValueError("Die Kalkulationseinheit muss kg, l oder Stück sein.")
                dichte = stam.dezimal(wert("dichte")) if wert("dichte") else None
                if dichte is not None and dichte <= 0:
                    raise ValueError("Die Dichte muss größer als null sein.")
            except ValueError as fehler:
                return zurueck_artikel(pid, "", str(fehler))
            with dbk.transaktion(con):
                if not con.execute("SELECT 1 FROM products WHERE id=? AND unternehmen_id=?", (pid, unternehmen)).fetchone():
                    return ("/admin/artikel", "", "Der Artikel wurde nicht gefunden.")
                con.execute("UPDATE products SET kalk_einheit=?, dichte=? WHERE id=? AND unternehmen_id=?",
                            (stam.einheit_info(kalk)[2] if kalk else None,
                             format(dichte.normalize(), "f") if dichte is not None else None, pid, unternehmen))
                stam.wirksamen_preis_neu(con, unternehmen, pid)
            return zurueck_artikel(pid, "Einheiten gespeichert.")
        if path == "/admin/lieferanten/speichern":
            lid = int(wert("id") or 0) or None
            felder = {k: wert(k) for k in ("name", "art", "ansprechpartner", "telefon", "email", "adresse",
                                           "bestellinfo", "kundennummer")}
            felder["aktiv"] = "1" if wert("aktiv") == "1" else "0"
            try:
                with dbk.transaktion(con):
                    neu_id = stam.lieferant_speichern(con, unternehmen, lid, felder)
                return (f"/admin/lieferanten/detail?id={neu_id}", "Lieferant gespeichert.", "")
            except ValueError as fehler:
                return ("/admin/lieferanten" + (f"/detail?id={lid}" if lid else ""), "", str(fehler))
        if path == "/admin/lieferanten/aktiv":      # nur der Stand ändert sich, alle anderen Angaben bleiben
            lid = int(wert("id") or 0)
            try:
                with dbk.transaktion(con):
                    alt = con.execute("SELECT * FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?", (lid, unternehmen)).fetchone()
                    if not alt:
                        raise ValueError("Der Lieferant wurde nicht gefunden.")
                    stam.lieferant_speichern(con, unternehmen, lid, {**{k: str(alt[k] or "") for k in (
                        "name", "art", "ansprechpartner", "telefon", "email", "adresse", "bestellinfo", "kundennummer")}, "aktiv": "1" if wert("aktiv") == "1" else "0"})
                return ("/admin/lieferanten", "Lieferant gespeichert.", "")
            except ValueError as fehler:
                return ("/admin/lieferanten", "", str(fehler))
        if path == "/admin/stammdaten/gebinde-bestaetigen":
            try:
                with dbk.transaktion(con):
                    stam.gebinde_bestaetigen(con, unternehmen, int(wert("zeile_id") or 0),
                                             wert("inhalt_menge"), wert("inhalt_einheit"), wer)
                return ("/admin/stammdaten/pruefliste", "Gebindegröße bestätigt.", "")
            except ValueError as fehler:
                return ("/admin/stammdaten/pruefliste", "", str(fehler))
        if path == "/admin/stammdaten/vorschlag":
            with dbk.transaktion(con):
                stam.vorschlag_entscheiden(con, unternehmen, int(wert("vorschlag_id") or 0), "abgelehnt", wer)
            return ("/admin/stammdaten/pruefliste", "Vermerkt – der Hinweis erscheint nicht mehr.", "")
        if path == "/admin/stammdaten/zusammenfuehren":
            try:
                stam.artikel_zusammenfuehren(con, unternehmen, int(wert("behalten") or 0), int(wert("entfernen") or 0), wer)
                return ("/admin/stammdaten/pruefliste", "Artikel zusammengeführt.", "")
            except ValueError as fehler:
                return ("/admin/stammdaten/pruefliste", "", str(fehler))
    finally:
        con.close()
    return ("/admin/artikel", "", "Unbekannte Aktion.")


SEITEN = {
    "/admin/artikel": seite_artikel,
    "/admin/artikel/detail": seite_artikel_detail,
    "/admin/lieferanten": seite_lieferanten,
    "/admin/lieferanten/detail": seite_lieferant_detail,
    "/admin/stammdaten/pruefliste": seite_pruefliste,
}
