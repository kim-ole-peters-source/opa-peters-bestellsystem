#!/usr/bin/env python3
"""Bereich „Rezepte“ (seit 29.12.2026 ein Bereich, vorher „Rezepte“ und „Kalkulation“ getrennt).

* ``/admin/rezepte``: eine Liste mit Zutaten, Kosten, Verkaufspreis und Zielmarge.
* ``/admin/kalkulation/rezept?id=neu``: Rezept samt Zutaten auf einer Seite anlegen; die Kosten stehen automatisch darunter.
* ``/admin/kalkulation/rezept/kosten``: rechnet das noch nicht gespeicherte Rezept nur durch und schreibt nichts.

Gerechnet wird ausschließlich mit ``kalkulation.rechnen_aus`` – es gibt keinen zweiten Rechenweg im Browser.
Die Rechte prüft ``app.py`` über ``verwaltung_ap09.rechte_fuer`` (alles unter /admin/kalkulation und /admin/rezepte).
"""
import datenbank as dbk
import kalkulation as kalk
import sammelbearbeitung as sb
import suchhilfe as such

H = {}
esc = such.esc
LEERE_ZEILEN = 3
MAX_ZUTATEN = 60
REITER = [("rezepte", "Rezepte", "/admin/rezepte"),
          ("preise", "Einkaufspreise", "/admin/kalkulation/preise"),
          ("auswirkungen", "Preisänderungen", "/admin/kalkulation/auswirkungen")]


def init(helfer):
    H.update(helfer)


def kopf(titel, unter="", aktionen="", aktiv="rezepte"):
    return H["admin_kopf"](titel, unter, aktionen, REITER, aktiv)


def _einheit(rezept):
    return {"l": "Liter"}.get(rezept["einheit"], H["BASIS_NAME"].get(rezept["einheit"], rezept["einheit"]))


# ================================================================== Kostenübersicht (neu und vorhanden gleich)

def kosten_uebersicht(rezept, k):
    """Die Kosten eines Rezepts auf einen Blick – steht immer direkt unter den Zutaten."""
    geld, faktor = H["geld"], H["faktor_text"]
    einheit = _einheit(rezept)

    def kachel(titel, wert, zusatz="", stark=False):
        return (f'<div class="rz-kosten{" stark" if stark else ""}"><span>{esc(titel)}</span><b>{wert}</b>'
                f'{f"<small>{esc(zusatz)}</small>" if zusatz else ""}</div>')

    def oder(wert, sonst="–"):
        return geld(wert) if wert is not None else sonst

    teile = [kachel("Wareneinsatz gesamt", geld(k["wareneinsatz"]), "netto" if k["vollstaendig"] else "unvollständig – es fehlen Preise", True),
             kachel(f"Kosten je {einheit}", oder(k["einsatz_je_einheit"]), "netto"),
             kachel("Kosten je Portion", oder(k["je_portion"]), "netto" if k["je_portion"] is not None else "Portionen eintragen"),
             kachel(f"Mindestpreis je {einheit}", oder(k["vk_einheit_brutto"]), f"brutto, Faktor {faktor(k['ziel_faktor'])}")]
    if k["je_portion"] is not None:
        teile.append(kachel("Empfohlener Preis je Portion", oder(k["empfohlen_brutto"]), "brutto" if k["empfohlen_brutto"] is not None else "erst wenn alle Preise da sind", True))
    return f'<div class="rz-kosten-raster">{"".join(teile)}</div>'


# ================================================================== Liste

def _marke(k):
    return {"unter_ziel": '<span class="vw-marke fehlt">unter Ziel</span>', "ok": '<span class="vw-marke da">ok</span>',
            "unvollstaendig": '<span class="vw-marke frage">Preise fehlen</span>'}.get(k["status"], '<span class="vw-marke grau">offen</span>')


def liste(h, query):
    geld, zahl, faktor = H["geld"], H["zahl_kurz"], H["faktor_text"]
    standard = H["standardfaktor"]()
    daten = H["alle_rechnen"]()
    zeilen, unter_ziel, unvollstaendig = [], [], 0
    for rezept, k in daten:
        namen = [p["name"] for p in k["posten"]]
        zutaten = ", ".join(namen[:4]) + (f" … (+{len(namen) - 4})" if len(namen) > 4 else "")
        hinweis = ""
        if k["status"] == "unter_ziel" and k["luecke_brutto"]:
            unter_ziel.append((rezept, k))
            hinweis = f'<small class="vw-klein-block">{geld(k["luecke_brutto"])} zu günstig</small>'
        elif k["status"] == "unvollstaendig":
            unvollstaendig += 1
            hinweis = f'<small class="vw-klein-block">{esc(k["probleme"][0])}{" …" if len(k["probleme"]) > 1 else ""}</small>'
        einheit = esc(_einheit(rezept))
        zeilen.append(f"""
        <tr data-suche="{esc(' '.join([rezept['name'] or '', rezept['einheit'] or ''] + namen))}"{sb.zeile("rezepte", rezept["id"])}>
            <td><a href="/admin/kalkulation/rezept?id={rezept['id']}"><b>{esc(rezept['name'])}</b></a>
                <small class="vw-klein-block">{esc(zutaten) or 'noch keine Zutat'}</small></td>
            <td class="zahl">{zahl(k['menge'])} {esc(rezept['einheit'])}
                {f'<small class="vw-klein-block">{zahl(rezept["portionen"])} Portionen</small>' if rezept['portionen'] else ''}</td>
            <td class="zahl"><b>{geld(k['wareneinsatz'])}</b>
                <small class="vw-klein-block">{geld(k['einsatz_je_einheit']) if k['einsatz_je_einheit'] is not None else '–'} je {einheit}</small></td>
            <td class="zahl">{geld(k['je_portion']) if k['je_portion'] is not None else '–'}</td>
            <td class="zahl">{geld(k['vk_brutto']) if k['vk_brutto'] else '–'}
                <small class="vw-klein-block">Faktor {faktor(k['ist_faktor'])} von {faktor(k['ziel_faktor'])}</small></td>
            <td class="zahl">{geld(k['empfohlen_brutto']) if k['empfohlen_brutto'] is not None else '–'}</td>
            <td>{_marke(k)}{hinweis}</td>
            <td><a class="button" href="/admin/rezepte/blatt?id={rezept['id']}">Rezeptblatt</a></td>
        </tr>""")

    warnungen = ""
    if unter_ziel:
        punkte = "".join(f'<li><a href="/admin/kalkulation/rezept?id={r["id"]}">{esc(r["name"])}</a>: Faktor {faktor(k["ist_faktor"])} statt {faktor(k["ziel_faktor"])}, '
                         f'{geld(k["luecke_brutto"])} fehlen</li>' for r, k in unter_ziel)
        warnungen += (f'<section class="vw-karte vw-warnung"><h3>{len(unter_ziel)} {"Rezept liegt" if len(unter_ziel) == 1 else "Rezepte liegen"} unter der Zielmarge</h3>'
                      f'<ul class="vw-liste-punkte">{punkte}</ul></section>')
    con = H["db"]()
    try:
        offene = kalk.kennzahlen_offen(con, H["unternehmen"]())
    finally:
        con.close()
    if offene:
        warnungen = (f'<section class="vw-karte vw-warnung"><h3>{offene} {"Rezept hat" if offene == 1 else "Rezepte haben"} neue Kosten</h3>'
                     '<p>Einkaufspreise haben sich geändert. <a href="/admin/kalkulation/auswirkungen">Preisänderungen und Vorschläge ansehen ›</a></p></section>') + warnungen
    leer = '<tr><td colspan="8"><p class="vw-leer">Noch kein Rezept. Oben rechts auf „Neues Rezept“.</p></td></tr>'
    suche = H["suchfeld"]("rezeptSuche", "Rezept oder Zutat suchen", "#rezeptListe tr[data-suche]", einheit="Rezepte",
                          titel_wahl="td:first-child b, td b", unter_wahl="td small") if len(daten) > 5 else ""
    return f"""
    {H["admin_meldungen"](h.query_text(query, 'msg'), h.query_text(query, 'error'))}
    {kopf('Rezepte', 'Zutaten, Kosten und Verkaufspreise an einer Stelle.', '<a class="button primary" href="/admin/kalkulation/rezept?id=neu">+ Neues Rezept</a>')}
    {warnungen}
    <section class="vw-karte">
        {suche}
        <div class="vw-tabelle-wrap"><table class="vw-tabelle">
            <thead><tr><th>Rezept</th><th class="zahl">Menge</th><th class="zahl">Kosten (netto)</th><th class="zahl">Kosten je Portion</th>
            <th class="zahl">Verkauf (brutto)</th><th class="zahl">Empfohlen (brutto)</th><th>Stand</th><th></th></tr></thead>
            <tbody id="rezeptListe">{''.join(zeilen) or leer}</tbody>
        </table></div>
        {f'<p class="vw-klein">{unvollstaendig} Rezept(e) lassen sich noch nicht ganz rechnen, weil Einkaufspreise oder Gebindeangaben fehlen. Eintragen unter <a href="/admin/kalkulation/preise">Einkaufspreise</a>.</p>' if unvollstaendig else ''}
    </section>
    <section class="vw-karte vw-schmal">
        <h3>Zielmarge</h3>
        <form method="post" action="/admin/kalkulation/einstellungen" class="vw-inline-form">
            <label class="vw-wachsen">Standard-Aufschlagsfaktor
                <input name="faktor" inputmode="decimal" value="{zahl(standard)}" required></label>
            <button class="primary" type="submit">Speichern</button>
        </form>
        <p class="vw-klein">Wareneinsatz mal Faktor ergibt den Mindestpreis. Faktor 4 heißt: Der Nettoverkaufspreis soll mindestens
        das Vierfache des Wareneinsatzes betragen. Je Rezept lässt sich ein eigener Faktor eintragen.</p>
    </section>
    {sb.leiste(h, "rezepte")}"""


# ================================================================== Neues Rezept

def _liste_von(form, name):
    werte = (getattr(form, "alle", None) or {}).get(name)
    if werte is None:
        werte = [form.get(name, "")] if name in form else []
    return [w.strip() if isinstance(w, str) else "" for w in werte]


def _text(form, name, standard=""):
    wert = form.get(name, standard)
    return wert.strip() if isinstance(wert, str) else standard


def _zahl_oder_none(text):
    """Leer -> None, unlesbar -> -1 (als Fehler erkennbar, nie still 0)."""
    if not (text or "").strip():
        return None
    wert = H["parse_decimal"](text, -1)
    return wert if 0 <= wert < 1e7 else -1


def eingaben(form):
    """-> (Kopfangaben, Zutatenzeilen) genau so, wie sie im Formular stehen. Ganz leere Zeilen fallen weg."""
    angaben = {n: _text(form, n) for n in ("name", "einheit", "portionen", "verkaufspreis", "mwst", "faktor", "menge_hand")}
    zutaten = []
    wahl, mengen, einheiten = (_liste_von(form, n) for n in ("z_artikel", "z_menge", "z_einheit"))
    for i in range(max(len(wahl), len(mengen))):
        a, m, e = (l[i] if i < len(l) else "" for l in (wahl, mengen, einheiten))
        if a or m:
            zutaten.append({"wahl": a, "menge": m, "einheit": e or "kg"})
    return angaben, zutaten


def _rezept_aus(angaben):
    menge = _zahl_oder_none(angaben["menge_hand"])
    mwst = _zahl_oder_none(angaben["mwst"])
    faktor = _zahl_oder_none(angaben["faktor"])
    einheit = angaben["einheit"] if angaben["einheit"] in H["EINHEITEN"] else "l"
    return {"id": 0, "name": angaben["name"], "menge": max(menge or 0, 0) or 1, "einheit": einheit,
            "portionen": max(_zahl_oder_none(angaben["portionen"]) or 0, 0), "verkaufspreis": max(_zahl_oder_none(angaben["verkaufspreis"]) or 0, 0),
            "mwst": 7.0 if mwst is None or mwst < 0 else mwst, "faktor": faktor if faktor and faktor >= 1 else None,
            "menge_auto": 0 if menge and menge > 0 else 1}


def _zerlegen(wahl):
    """'a:12' -> (12, None), 'r:5' -> (None, 5)"""
    art, _, nr = (wahl or "").partition(":")
    if not nr.isdigit() or art not in ("a", "r"):
        return None, None
    return (int(nr), None) if art == "a" else (None, int(nr))


def _zutaten_virtuell(con, uid, zutaten):
    """Noch nicht gespeicherte Zutaten in derselben Form wie ``kalk.zutaten_holen`` – nur Artikel und Rezepte dieses Unternehmens."""
    ergebnis = []
    for i, z in enumerate(zutaten):
        artikel, unter = _zerlegen(z["wahl"])
        menge = _zahl_oder_none(z["menge"])
        if not (artikel or unter) or not menge or menge < 0:
            continue
        p = con.execute("SELECT name, package_size, source, einkaufspreis, inhalt_menge, inhalt_einheit, kalk_status, kalk_grund, dichte, preis_stand, kalk_methode "
                        "FROM products WHERE id=? AND unternehmen_id=? AND deleted_at IS NULL", (artikel, uid)).fetchone() if artikel else None
        r = kalk.rezept_holen(con, uid, unter) if unter else None
        ergebnis.append({"id": i, "product_id": artikel, "unterrezept_id": unter, "menge": menge, "einheit": z["einheit"],
                         "produkt_name": p["name"] if p else None, "unterrezept_name": r["name"] if r else None,
                         **{f: (p[f] if p else None) for f in ("package_size", "source", "einkaufspreis", "inhalt_menge", "inhalt_einheit",
                                                               "kalk_status", "kalk_grund", "dichte", "preis_stand", "kalk_methode")}})
    return ergebnis


def kosten_html(angaben, zutaten):
    """Kosten des noch nicht gespeicherten Rezepts. Liest nur."""
    geld, zahl = H["geld"], H["zahl_kurz"]
    con = H["db"]()
    try:
        uid = H["unternehmen"]()
        rezept = _rezept_aus(angaben)
        virtuell = _zutaten_virtuell(con, uid, zutaten)
        if not virtuell:
            return '<p class="vw-leer">Sobald eine Zutat mit Menge eingetragen ist, stehen hier die Kosten.</p>'
        k = kalk.rechnen_aus(con, uid, rezept, virtuell, H["standardfaktor"]())
    finally:
        con.close()
    zeilen = "".join(
        f'<tr><td><b>{esc(p["name"])}</b>{f"""<small class="vw-klein-block vw-rot">{esc(p["hinweis"])}</small>""" if p["hinweis"] else ""}</td>'
        f'<td class="zahl">{zahl(p["menge"])} {esc(H["einheit_text"](p["einheit"]))}</td>'
        f'<td class="zahl">{geld(p["kosten"]) if p["kosten"] is not None else """<span class="vw-rot">Preis fehlt</span>"""}</td></tr>' for p in k["posten"])
    marge = ""
    if k["ist_faktor"] is not None and k["vollstaendig"]:
        gut = k["status"] == "ok"
        marge = (f'<p class="{"" if gut else "vw-rot"}"><b>{"Zielmarge erreicht" if gut else "Unter der Zielmarge"}:</b> Faktor {H["faktor_text"](k["ist_faktor"])} '
                 f'bei Ziel {H["faktor_text"](k["ziel_faktor"])}.</p>')
    return (f'{kosten_uebersicht(rezept, k)}{marge}'
            f'<table class="vw-tabelle rz-kostenliste" data-fest><thead><tr><th>Zutat</th><th class="zahl">Menge</th><th class="zahl">Kosten (netto)</th></tr></thead><tbody>{zeilen}</tbody>'
            f'<tfoot><tr><td><b>Hergestellte Menge</b></td><td class="zahl"><b>{zahl(k["menge"])} {esc(H["einheit_text"](rezept["einheit"]))}</b></td><td class="zahl"><b>{geld(k["wareneinsatz"])}</b></td></tr></tfoot></table>')


def neu(h, query, angaben=None, zutaten=None, fehler=""):
    angaben = angaben or {"name": "", "einheit": "l", "portionen": "", "verkaufspreis": "", "mwst": "", "faktor": "", "menge_hand": ""}
    zutaten = list(zutaten or [])
    con = H["db"]()
    try:
        uid = H["unternehmen"]()
        produkte = con.execute("SELECT id, name, package_size, einkaufspreis, artikelnummer, category, source FROM products "
                               "WHERE active=1 AND deleted_at IS NULL AND unternehmen_id=? ORDER BY name COLLATE NOCASE", (uid,)).fetchall()
        bezug = such.bezugsinfo(con, uid)
        rezepte = con.execute("SELECT id, name FROM rezepte WHERE unternehmen_id=? ORDER BY name COLLATE NOCASE", (uid,)).fetchall()
    finally:
        con.close()
    artikel = [(f"a:{p['id']}", such.artikel_option(p, bezug, mit_preis=True, geld=H["geld"], ohne_preis_hinweis=True, wert=f"a:{p['id']}")) for p in produkte]
    unter = [(f"r:{r['id']}", f'<option value="r:{r["id"]}">{esc(r["name"])}</option>') for r in rezepte]

    def optionen(gewaehlt=""):
        def o(paare):
            return "".join(t.replace("<option ", "<option selected ", 1) if w == gewaehlt else t for w, t in paare)
        return ('<option value="">Zutat wählen …</option>' + (f'<optgroup label="Artikel">{o(artikel)}</optgroup>' if artikel else "")
                + (f'<optgroup label="Eigene Rezepte als Zutat">{o(unter)}</optgroup>' if unter else ""))

    def zeile(z=None):
        z = z or {"wahl": "", "menge": "", "einheit": "kg"}
        return (f'<div class="rz-zutat"><label class="rz-artikel">Zutat<select name="z_artikel" data-suchwahl data-platzhalter="Zutat suchen …">{optionen(z["wahl"])}</select></label>'
                f'<label>Menge<input name="z_menge" inputmode="decimal" value="{esc(z["menge"])}" autocomplete="off"></label>'
                f'<label>Einheit{H["einheit_auswahl"]("z_einheit", z["einheit"])}</label>'
                '<button class="button rz-weg" type="button" aria-label="Zeile entfernen" hidden>×</button></div>')

    zeilen = zutaten + [None] * max(LEERE_ZEILEN - len(zutaten), 1 if zutaten else LEERE_ZEILEN)
    standard = H["standardfaktor"]()
    return f"""
    {H["admin_meldungen"](h.query_text(query, 'msg'), fehler or h.query_text(query, 'error'))}
    {kopf('Neues Rezept', 'Zutaten eintragen, die Kosten stehen automatisch darunter.', '<a class="button" href="/admin/rezepte">Zurück zu den Rezepten</a>')}
    <form method="post" action="/admin/kalkulation/rezept/neu" id="rezeptNeu" data-kosten="/admin/kalkulation/rezept/kosten">
        <section class="vw-karte">
            <div class="vw-formular">
                <label>Name des Rezepts<input name="name" required maxlength="120" value="{esc(angaben['name'])}" placeholder="z. B. Stracciatella"></label>
                <div class="vw-zwei">
                    <label>Hergestellt wird in{H["einheit_auswahl"]('einheit', angaben['einheit'] or 'l')}</label>
                    <label>Portionen je Ansatz<input name="portionen" inputmode="decimal" value="{esc(angaben['portionen'])}" placeholder="z. B. 45 Kugeln"></label>
                </div>
            </div>
        </section>
        <section class="vw-karte">
            <h3>Zutaten</h3>
            <div id="rezeptZutaten">{''.join(zeile(z) for z in zeilen)}</div>
            <template id="rezeptZeile">{zeile()}</template>
            <button class="button" type="button" id="rezeptMehr" hidden>+ Weitere Zutat</button>
            <p class="vw-klein">Fehlt eine Zutat in der Auswahl? Dann zuerst als Artikel anlegen: im <a href="/admin/products">Sortiment</a>
            oder über eine <a href="/admin/rechnungen">Lieferantenrechnung</a>.</p>
        </section>
        <section class="vw-karte" aria-live="polite">
            <h3>Kosten dieses Rezepts</h3>
            <div id="rezeptKosten">{kosten_html(angaben, zutaten)}</div>
        </section>
        <section class="vw-karte">
            <details class="vw-aufklapp"{' open' if any(angaben[n] for n in ('verkaufspreis', 'mwst', 'faktor', 'menge_hand')) else ''}><summary>Verkaufspreis und Zielmarge (kann später ergänzt werden)</summary>
            <div class="vw-formular">
                <div class="vw-zwei">
                    <label>Verkaufspreis je Portion (brutto)<input name="verkaufspreis" inputmode="decimal" value="{esc(angaben['verkaufspreis'])}"></label>
                    <label>Mehrwertsteuer %<input name="mwst" inputmode="decimal" value="{esc(angaben['mwst'])}" placeholder="7"></label>
                </div>
                <div class="vw-zwei">
                    <label>Zielfaktor<input name="faktor" inputmode="decimal" value="{esc(angaben['faktor'])}" placeholder="Standard {esc(H['zahl_kurz'](standard))}"></label>
                    <label>Hergestellte Menge von Hand<input name="menge_hand" inputmode="decimal" value="{esc(angaben['menge_hand'])}" placeholder="sonst aus den Zutaten"></label>
                </div>
            </div></details>
            <div class="vw-knopfreihe"><button class="primary" type="submit">Rezept speichern</button></div>
        </section>
    </form>
    <script src="/static/rezepte.js?v={esc(H['ASSET_VERSION'])}" defer></script>"""


def anlegen(form, wer):
    """Speichert Rezept und alle Zutaten zusammen – entweder alles oder nichts. -> Rezeptnummer. Wirft ``kalk.KalkFehler``."""
    angaben, zutaten = eingaben(form)
    if not angaben["name"]:
        raise kalk.KalkFehler("Bitte einen Namen für das Rezept eintragen.")
    for feld, titel in (("portionen", "Portionen"), ("verkaufspreis", "Verkaufspreis"), ("mwst", "Mehrwertsteuer"), ("faktor", "Zielfaktor"), ("menge_hand", "Menge")):
        wert = _zahl_oder_none(angaben[feld])
        if wert is not None and (wert < 0 or (feld == "faktor" and wert < 1) or (feld == "mwst" and wert > 100)):
            raise kalk.KalkFehler(f"{titel}: Bitte eine gültige Zahl eintragen (zum Beispiel 12,5).")
    if len(zutaten) > MAX_ZUTATEN:
        raise kalk.KalkFehler(f"Ein Rezept kann höchstens {MAX_ZUTATEN} Zutaten haben.")
    rezept = _rezept_aus(angaben)
    uid = H["unternehmen"]()
    con = H["db"]()
    try:
        with dbk.transaktion(con):
            rid = con.execute("INSERT INTO rezepte (name, menge, einheit, portionen, mwst, faktor, menge_auto, created_at, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?)",
                              (rezept["name"][:120], rezept["menge"], rezept["einheit"], rezept["portionen"], rezept["mwst"], rezept["faktor"], rezept["menge_auto"],
                               kalk.jetzt(), uid)).lastrowid
            for nr, z in enumerate(zutaten, 1):
                artikel, unter = _zerlegen(z["wahl"])
                menge = _zahl_oder_none(z["menge"])
                if not (artikel or unter):
                    raise kalk.KalkFehler(f"Zutat {nr}: Bitte einen Artikel aus der Liste wählen.")
                if not menge or menge < 0:
                    raise kalk.KalkFehler(f"Zutat {nr}: Bitte eine Menge größer als null eintragen.")
                kalk.zutat_pruefen(con, uid, rid, artikel, unter, z["einheit"])
                con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, unterrezept_id, menge, einheit, unternehmen_id) VALUES (?,?,?,?,?,?)",
                            (rid, artikel, unter, menge, z["einheit"], uid))
            if rezept["verkaufspreis"]:
                kalk.preis_uebernehmen(con, uid, rid, rezept["verkaufspreis"], wer, grund="beim Anlegen eingetragen")
            kalk.stand_aktualisieren(con, uid, rid)
        return rid
    finally:
        con.close()
