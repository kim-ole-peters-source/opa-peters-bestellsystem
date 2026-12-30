"""Startseite „Heute“ der Verwaltung (Aufbau „Heute zuerst“ vom 29.12.2026, Kalenderleiste: Auswahl des Betreibers vom 30.12.2026).

Oben zehn Tage mit der Zahl der Abholungen; darunter die Abholungen des gewählten Tages, daneben „Zu erledigen“ und was an dem Tag
hergestellt wird. Alles Weitere (Tagesstand, Kennzahlen, Systemhinweise) bleibt vollständig erreichbar, ist aber eingeklappt.
Dieses Modul liest nur; es ändert keine Daten.
Rechte prüft die aufrufende Seite (app.show_admin_overview): ohne Recht „Kundenaufträge“ kommen hier keine Aufträge an, ohne
Recht „Produktion“ keine Aufgaben.
"""
from datetime import date, datetime, timedelta
from html import escape as esc, unescape
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import auftraege as au
import kundenbestellungen as kb
import produktion as pr
import verwaltung_auftraege as vau
import verwaltung_produktion as vpr

MONATE = kb.MONATSNAMEN
NACHLAUF_MINUTEN = 60      # so lange nach ihrer Uhrzeit gilt eine Abholung noch nicht als „abzuhaken“
HOECHSTENS = 300
TAGE = 10                  # Länge der Kalenderleiste
AUFGABEN_ZEILEN = 6

# Art der offenen Punkte -> (Einzahl, Mehrzahl) für „Zu erledigen“. Störungen (vau.WARN_ARTEN) erscheinen als Warnung.
PUNKTE = {
    "aenderung": ("Änderungswunsch entscheiden", "Änderungswünsche entscheiden"),
    "rechnung": ("Rechnung schreiben", "Rechnungen schreiben"),
}


def _jetzt():
    return datetime.now(ZoneInfo("Europe/Berlin"))


def ort_name(wert, standorte):
    """Lesbarer Name eines Standorts (gespeichert ist je nach Herkunft Kennung oder Name)."""
    for l in standorte or []:
        if str(wert or "").lower() in (str(l["id"]).lower(), str(l["name"]).lower()):
            return l["name"]
    return str(wert or "")


def termine(ort=None):
    """Offene, nicht abgeholte und nicht stornierte Aufträge ab heute, nach Termin sortiert. ``ort`` = Standort oder None (alle).
    Ein Auftrag mit mehreren Abholtagen steht an jedem dieser Tage; ``letzter`` sagt, ob danach nichts mehr aussteht."""
    bed, arg = "", []
    if ort:
        bed = " AND lower(standort) IN (?,?)"
        arg = [str(ort["id"]).lower(), str(ort["name"]).lower()]
    heute = _jetzt().date().isoformat()
    con = kb._db()
    try:
        auftraege = [dict(z) for z in con.execute(
            "SELECT id, bestellnummer, kunde_name, abholdatum, abholzeit, standort, quelle FROM kb_bestellungen "
            "WHERE unternehmen_id=? AND status='offen' AND storniert=0 AND abholstatus!='abgeholt' AND " + kb.an_tag(">=?") + bed
            + " ORDER BY abholdatum, id LIMIT ?", [kb._u(), heute, heute] + arg + [HOECHSTENS]).fetchall()]
        posten = _posten([z["id"] for z in auftraege])
        zeilen = []
        for z in auftraege:
            alle = posten.get(z["id"], [])
            tage = kb.abholtage(z, alle)
            for tag in (x for x in tage if x >= heute):
                teil = [p for p in alle if kb.posten_tag(p, z) == tag] if len(tage) > 1 else alle
                if teil or len(tage) == 1:
                    zeilen.append(dict(z, abholdatum=tag, posten=teil, minuten=kb.zeit_minuten(z["abholzeit"]), letzter=tag == tage[-1]))
        zeilen.sort(key=lambda z: (z["abholdatum"], z["minuten"] is None, z["minuten"] or 0, z["id"]))
        return zeilen
    finally:
        con.close()


def _posten(ids):
    if not ids:
        return {}
    con = kb._db()
    try:
        erg = {}
        for p in con.execute(f"SELECT bestellung_id, produkt, variante, menge, abholdatum FROM kb_posten WHERE bestellung_id IN ({','.join('?' * len(ids))}) ORDER BY id", ids).fetchall():
            erg.setdefault(p["bestellung_id"], []).append(dict(p))
        return erg
    finally:
        con.close()


def gewaehlter_tag(wert, heute):
    """Tag aus der Adresse (?tag=JJJJ-MM-TT). Alles außerhalb der Leiste oder Unlesbares bedeutet heute."""
    try:
        tag = date.fromisoformat(str(wert or ""))
    except ValueError:
        return heute
    return tag if heute <= tag < heute + timedelta(days=TAGE) else heute


def herstellen(tag, mit_kunde):
    """Offene Produktionsaufgaben eines Tages -> [(Nummer, Marke, Titel, Unterzeile)]. Kundennamen nur mit Auftragsrecht."""
    return [(t["id"],) + tuple(x for i, x in enumerate(vpr._karte_text(t, mit_kunde)) if i != 1)
            for t in pr.aufgaben({"status": "aktiv", "von": tag.isoformat(), "bis": tag.isoformat()})]


def _einziger(gruppe):
    """Worum es geht, wenn es nur einen Punkt gibt (Nummer und Name)."""
    return gruppe[0]["titel"] if len(gruppe) == 1 else ""


def auftragspunkte():
    """-> (Zeilen für „Zu erledigen“, HTML der Störungen). Bezieht sich immer auf alle Standorte, die das Konto sehen darf."""
    try:
        offen = au.aufgaben_offen()
        werte = kb.kennzahlen()
    except Exception:
        return [], vau.auftragshinweise([]) or '<p class="vw-meldung fehler" role="alert">Aufträge konnten nicht geprüft werden. Bitte System prüfen.</p>'
    je_art, stoerungen = {}, []
    for a in offen:
        if a["art"] == "neue_bestellung" or a["art"] in PUNKTE:
            je_art.setdefault(a["art"], []).append(a)
        else:
            stoerungen.append(a)
    zeilen = []
    neue = je_art.get("neue_bestellung", [])
    zeilen.append((len(neue), ("neuen Auftrag ansehen", "neue Aufträge ansehen"), neue[0]["ziel"] if len(neue) == 1 else "/admin/kundenbestellungen", False, _einziger(neue)))
    zeilen.append((werte["ueberfaellig"], ("Auftrag mit vergangenem Termin abhaken", "Aufträge mit vergangenem Termin abhaken"), "/admin/kundenbestellungen", False))
    zeilen.append((werte["ohne_termin"], ("Auftrag ohne Abholdatum", "Aufträge ohne Abholdatum"), "/admin/kundenbestellungen", False))
    for art, texte in PUNKTE.items():
        gruppe = je_art.get(art, [])
        zeilen.append((len(gruppe), texte, gruppe[0]["ziel"] if gruppe else "", False, _einziger(gruppe)))
    return zeilen, vau.auftragshinweise(stoerungen) if stoerungen else ""


def _tag(iso):
    d, heute = date.fromisoformat(iso), _jetzt().date()
    if d == heute:
        return "Heute"
    if d == heute + timedelta(days=1):
        return "Morgen"
    return f"{kb.WOCHENTAGE[d.weekday()]}, {d.strftime('%d.%m.')}"


def _uhr(t):
    m = t["minuten"]
    return kb.zeit_text(m) if m is not None else ""


def _beschreibung(t, orte):
    ort = ort_name(t["standort"], orte)
    return kb._posten_kurz(t["posten"], 2) + (f", {esc(ort)}" if ort else "")


def _link(t):
    return f'/admin/kundenbestellung?id={int(t["id"])}'


def _name(t):
    return esc(t["kunde_name"] or t["bestellnummer"] or f"Auftrag {t['id']}")


def _lang(tag, heute):
    """„heute“, „morgen“ oder „Do, 7. Januar“ für Überschriften."""
    n = (tag - heute).days
    return "heute" if n == 0 else "morgen" if n == 1 else f"{kb.WOCHENTAGE[tag.weekday()]}, {tag.day}. {MONATE[tag.month - 1]}"


def _zeit_feld(t):
    if t["minuten"] is not None:
        return f'<span class="heute-zeit">{_uhr(t)}</span>'
    if str(t["abholzeit"] or "").strip():           # Angabe ohne Uhrzeit, zum Beispiel „nachmittags“
        return f'<span class="heute-zeit heute-zeit-text">{esc(str(t["abholzeit"]).strip()[:30])}</span>'
    return '<span class="heute-zeit heute-zeit-fehlt">Uhrzeit fehlt</span>'


def _zeile(t, orte):
    return (f'<a class="heute-zeile" href="{_link(t)}">{_zeit_feld(t)}'
            f'<span class="heute-text"><b>{_name(t)}</b><small>{_beschreibung(t, orte)}</small></span>'
            '<span class="vw-pfeil" aria-hidden="true">›</span></a>')


def _leiste(liste, heute, tag, ort):
    """Zehn Tage zum Antippen, je Tag die Zahl der Abholungen."""
    je_tag = {}
    for t in liste:
        je_tag[t["abholdatum"]] = je_tag.get(t["abholdatum"], 0) + 1
    felder = ""
    for i in range(TAGE):
        d = heute + timedelta(days=i)
        n = je_tag.get(d.isoformat(), 0)
        teile = ([f'standort={quote_plus(str(ort["id"]))}'] if ort else []) + ([f"tag={d.isoformat()}"] if i else [])
        ansage = f'{kb.WOCHENTAGE_LANG[d.weekday()]}, {d.day}. {MONATE[d.month - 1]}: {n} {"Abholung" if n == 1 else "Abholungen"}'
        felder += (f'<a href="/admin{"?" + "&amp;".join(teile) if teile else ""}" aria-label="{ansage}"{" aria-current=date" if d == tag else ""}>'
                   f'<span>{"Heute" if i == 0 else kb.WOCHENTAGE[d.weekday()]}</span><b>{d.day}.</b><i{"" if n else " class=heute-null"}>{n or "–"}</i></a>')
    return f'<div class="heute-leiste" role="navigation" aria-label="Tage">{felder}</div>'   # kein <nav>: dafür gelten am Handy ältere Regeln (untere Leiste)


def _abholungen(liste, heute, tag, orte):
    """Abholungen des gewählten Tages. Steht an dem Tag nichts an, folgt der nächste Tag mit Abholungen."""
    am_tag = [t for t in liste if t["abholdatum"] == tag.isoformat()]
    kopf = f'<h3>Abholungen {_lang(tag, heute)}</h3>'
    if am_tag:
        return kopf + f'<div class="heute-block">{"".join(_zeile(t, orte) for t in am_tag)}</div>'
    leer = "Heute wird nichts mehr abgeholt." if tag == heute else "An diesem Tag wird nichts abgeholt."
    html = kopf + f'<p class="heute-leer">{leer}</p>'
    naechster = next((t["abholdatum"] for t in liste if t["abholdatum"] > tag.isoformat()), None)
    if naechster:
        zeilen = "".join(_zeile(t, orte) for t in liste if t["abholdatum"] == naechster)
        html += f'<h3>Als Nächstes: {_lang(date.fromisoformat(naechster), heute)}</h3><div class="heute-block">{zeilen}</div>'
    return html


def _herstellen_html(aufgaben, heute, tag):
    kopf = f'<section class="heute-herstellen"><h3>{"Heute" if tag == heute else "Morgen" if (tag - heute).days == 1 else "Am " + _lang(tag, heute)} herstellen</h3>'
    if not aufgaben:
        return kopf + '<p class="heute-leer">Nichts geplant.</p></section>'
    zeilen = "".join(f'<a class="heute-zeile" href="/admin/produktion/aufgabe?id={int(nr)}"><span class="heute-text"><b>{esc(titel)}</b><small>{esc(marke)}{", " + esc(unter) if unter else ""}</small></span>'
                     '<span class="vw-pfeil" aria-hidden="true">›</span></a>' for nr, marke, titel, unter in aufgaben[:AUFGABEN_ZEILEN])
    rest = len(aufgaben) - AUFGABEN_ZEILEN
    if rest > 0:
        zeilen += f'<a class="heute-zeile" href="/admin/produktion?tag={tag.isoformat()}"><span class="heute-text"><b>{rest} weitere im Wochenplan</b></span><span class="vw-pfeil" aria-hidden="true">›</span></a>'
    return kopf + f'<div class="heute-block">{zeilen}</div></section>'


def hinweise_html(warnungen, hinweise):
    """Systemhinweise: vollständig, aber eingeklappt. Kritisches (Sicherung, Schlüssel) steht offen da."""
    n = warnungen.count("<li>") + len(hinweise)
    if not n:
        return ""
    kritisch = any(x in warnungen for x in ("KRITISCH", "Sicherung nicht verschlüsselt", "Externe Sicherung fehlgeschlagen", "<b>Datensicherung:</b>"))
    zeilen = "".join(f'<div class="vw-hinweis"><span>{esc(t)}</span><a class="button" href="{esc(l)}">{esc(k)}</a></div>' for t, l, k in hinweise)
    return (f'<details class="heute-klapp{" kritisch" if kritisch else ""}"{" open" if kritisch else ""}><summary>{n} {"Hinweis" if n == 1 else "Hinweise"} zum System</summary>'
            f'<div>{warnungen}{zeilen}</div></details>')


def seite(heute, liste, zu_tun, ort, darf_auftraege, aufgaben, tag=None, filter_hinweis="", fehler_html="", hinweis_html="", tagesstand="", weitere=""):
    """``liste`` = termine(), ``aufgaben`` = herstellen() des gewählten Tages oder None ohne Recht auf die Produktion."""
    orte = au.H["get_locations"]() if au.H.get("get_locations") else ([ort] if ort else [])
    heute = heute.date() if isinstance(heute, datetime) else heute
    tag = tag or heute
    jetzt = _jetzt()
    grenze = jetzt.hour * 60 + jetzt.minute - NACHLAUF_MINUTEN
    vorbei = sum(1 for t in liste if t["abholdatum"] == heute.isoformat() and t["letzter"] and t["minuten"] is not None and t["minuten"] < grenze)
    ohne_zeit = list({t["id"]: t for t in reversed(liste) if not str(t["abholzeit"] or "").strip()}.values())[::-1]
    erster = f'{"zuerst " if len(ohne_zeit) > 1 else ""}{_name(ohne_zeit[0])}, {_tag(ohne_zeit[0]["abholdatum"])}' if ohne_zeit else ""
    zu_tun = ([(vorbei, ("Abholung von heute abhaken", "Abholungen von heute abhaken"), "/admin/kundenbestellungen?sicht=heute", True)] + zu_tun
              + [(len(ohne_zeit), ("Uhrzeit nachtragen", "Uhrzeiten nachtragen"), _link(ohne_zeit[0]) if ohne_zeit else "", True, unescape(erster))])
    zeilen = []
    for zahl, (einzahl, mehrzahl), ziel, gefiltert, *mehr in zu_tun:
        if zahl:
            klein = " · ".join(x for x in (*mehr, "alle Standorte" if ort and not gefiltert else "") if x)
            zeilen.append(f'<a class="heute-punkt" href="{esc(ziel)}"><b>{int(zahl)}</b><span>{esc(einzahl if zahl == 1 else mehrzahl)}'
                          f'{f"<small>{esc(klein)}</small>" if klein else ""}</span><span class="vw-pfeil" aria-hidden="true">›</span></a>')
    punkte = f'<div class="heute-block">{"".join(zeilen)}</div>' if zeilen else '<p class="heute-fertig">Alles erledigt.</p>'
    leiste = _leiste(liste, heute, tag, ort) if darf_auftraege else ""
    links = f'<section class="heute-abholungen">{_abholungen(liste, heute, tag, orte)}</section>' if darf_auftraege else ""
    produktion = _herstellen_html(aufgaben, heute, tag) if aufgaben is not None else ""
    weitere_html = f'<details class="heute-klapp"><summary>Weitere Kennzahlen</summary><div class="vw-raster-3">{weitere}</div></details>' if weitere else ""
    datum = f"{kb.WOCHENTAGE_LANG[heute.weekday()]}, {heute.day}. {MONATE[heute.month - 1]}"
    return f"""<header class="heute-kopf"><h2>Heute</h2><p>{datum}</p></header>{filter_hinweis}{fehler_html}
    {leiste}<div class="heute-oben{'' if links else ' ohne-karte'}">{links}<div><section class="heute-tun"><h3>Zu erledigen</h3>{punkte}</section>{produktion}</div></div>
    <div class="heute-mehr">
      <details class="heute-klapp"><summary>Tagesstand: Produktion, Dienst, Bestellungen, Nachrichten</summary><div class="vw-raster-3">{tagesstand}</div></details>
      {weitere_html}{hinweis_html}
    </div>"""
