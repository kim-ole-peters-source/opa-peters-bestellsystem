"""Startseite „Heute“ der Verwaltung (Aufbau „Heute zuerst“, Auswahl des Betreibers vom 29.12.2026).

Oben die nächste Abholung groß, daneben „Zu erledigen“, darunter der Rest des Tages. Alles Weitere (Tagesstand, Kennzahlen,
Systemhinweise) bleibt vollständig erreichbar, ist aber eingeklappt. Dieses Modul liest nur; es ändert keine Daten.
Rechte prüft die aufrufende Seite (app.show_admin_overview): ohne Recht „Kundenaufträge“ kommen hier keine Aufträge an.
"""
import re
from datetime import date, datetime, timedelta
from html import escape as esc
from zoneinfo import ZoneInfo

import auftraege as au
import kundenbestellungen as kb
import verwaltung_auftraege as vau

MONATE = kb.MONATSNAMEN
NACHLAUF_MINUTEN = 60      # so lange bleibt eine nicht abgehakte Abholung nach ihrer Uhrzeit noch oben stehen
HOECHSTENS = 300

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
                    zeilen.append(dict(z, abholdatum=tag, posten=teil, minuten=_minuten(z["abholzeit"]), letzter=tag == tage[-1]))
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


def _minuten(zeit):
    m = re.search(r"(\d{1,2})[:.](\d{2})", str(zeit or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _aufteilen(liste):
    """(nächste Abholung, übrige von heute, danach). Längst vergangene Uhrzeiten von heute verdrängen die nächste nicht."""
    jetzt = _jetzt()
    heute, grenze = jetzt.date().isoformat(), jetzt.hour * 60 + jetzt.minute - NACHLAUF_MINUTEN
    naechste = next((t for t in liste if t["abholdatum"] > heute or t["minuten"] is None or t["minuten"] >= grenze), None)
    rest = [t for t in liste if t is not naechste]
    return naechste, [t for t in rest if t["abholdatum"] == heute], [t for t in rest if t["abholdatum"] > heute]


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
    zeilen.append((len(neue), ("neuen Auftrag ansehen", "neue Aufträge ansehen"), neue[0]["ziel"] if len(neue) == 1 else "/admin/kundenbestellungen", False))
    zeilen.append((werte["ueberfaellig"], ("Auftrag mit vergangenem Termin abhaken", "Aufträge mit vergangenem Termin abhaken"), "/admin/kundenbestellungen", False))
    zeilen.append((werte["ohne_termin"], ("Auftrag ohne Abholdatum", "Aufträge ohne Abholdatum"), "/admin/kundenbestellungen", False))
    for art, texte in PUNKTE.items():
        gruppe = je_art.get(art, [])
        zeilen.append((len(gruppe), texte, gruppe[0]["ziel"] if gruppe else "", False))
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
    return f"{m // 60:02d}:{m % 60:02d}" if m is not None else ""


def _beschreibung(t, orte):
    ort = ort_name(t["standort"], orte)
    return kb._posten_kurz(t["posten"], 2) + (f", {esc(ort)}" if ort else "")


def _link(t):
    return f'/admin/kundenbestellung?id={int(t["id"])}'


def _name(t):
    return esc(t["kunde_name"] or t["bestellnummer"] or f"Auftrag {t['id']}")


def _art(t):
    return "Nächster Termin" if t["quelle"] in ("reservierung", "eistonne") else "Nächste Abholung"


def _zeile(t, orte):
    return (f'<a class="heute-zeile" href="{_link(t)}"><span class="heute-zeit"><b>{_uhr(t) or "–"}</b><small>{_tag(t["abholdatum"])}</small></span>'
            f'<span class="heute-text"><b>{_name(t)}</b><small>{_beschreibung(t, orte)}</small></span>'
            '<span class="vw-pfeil" aria-hidden="true">›</span></a>')


def _karte(naechste, orte, darf_auftraege, prod_k):
    if naechste:
        return (f'<section class="heute-karte" aria-label="{_art(naechste)}"><p class="heute-karte-tag">{_art(naechste)}: {_tag(naechste["abholdatum"])}</p>'
                f'<p class="heute-karte-zeit">{_uhr(naechste) or "Ohne Uhrzeit"}</p><p class="heute-karte-name">{_name(naechste)}</p>'
                f'<p class="heute-karte-was">{_beschreibung(naechste, orte)}</p><a class="heute-karte-knopf" href="{_link(naechste)}">Auftrag öffnen</a></section>')
    if darf_auftraege:
        return ('<section class="heute-karte"><p class="heute-karte-tag">Nächste Abholung</p><p class="heute-karte-name">Keine weitere Abholung geplant</p>'
                '<a class="heute-karte-knopf" href="/admin/kundenbestellungen">Aufträge ansehen</a></section>')
    if prod_k:
        n = int(prod_k.get("heute", 0)) + int(prod_k.get("dekoration_heute", 0))
        return (f'<section class="heute-karte"><p class="heute-karte-tag">Produktion heute</p><p class="heute-karte-zeit">{n}</p>'
                f'<p class="heute-karte-was">{"Aufgabe" if n == 1 else "Aufgaben"} zu erledigen</p><a class="heute-karte-knopf" href="/admin/produktion">Produktion öffnen</a></section>')
    return ""


def hinweise_html(warnungen, hinweise):
    """Systemhinweise: vollständig, aber eingeklappt. Kritisches (Sicherung, Schlüssel) steht offen da."""
    n = warnungen.count("<li>") + len(hinweise)
    if not n:
        return ""
    kritisch = any(x in warnungen for x in ("KRITISCH", "Sicherung nicht verschlüsselt", "Externe Sicherung fehlgeschlagen", "<b>Datensicherung:</b>"))
    zeilen = "".join(f'<div class="vw-hinweis"><span>{esc(t)}</span><a class="button" href="{esc(l)}">{esc(k)}</a></div>' for t, l, k in hinweise)
    return (f'<details class="heute-klapp{" kritisch" if kritisch else ""}"{" open" if kritisch else ""}><summary>{n} {"Hinweis" if n == 1 else "Hinweise"} zum System</summary>'
            f'<div>{warnungen}{zeilen}</div></details>')


def seite(heute, liste, zu_tun, ort, darf_auftraege, prod_k, filter_hinweis="", fehler_html="", hinweis_html="", tagesstand="", weitere=""):
    orte = au.H["get_locations"]() if au.H.get("get_locations") else ([ort] if ort else [])
    naechste, von_heute, spaeter = _aufteilen(liste)
    danach = von_heute or spaeter[:3]
    jetzt = _jetzt()
    grenze = jetzt.hour * 60 + jetzt.minute - NACHLAUF_MINUTEN
    vorbei = sum(1 for t in von_heute if t["letzter"] and t["minuten"] is not None and t["minuten"] < grenze)
    zu_tun = [(vorbei, ("Abholung von heute abhaken", "Abholungen von heute abhaken"), "/admin/kundenbestellungen?sicht=heute", True)] + zu_tun
    zeilen = []
    for zahl, (einzahl, mehrzahl), ziel, gefiltert in zu_tun:
        if zahl:
            alle = '<small class="kz-alle">alle Standorte</small>' if ort and not gefiltert else ""
            zeilen.append(f'<a class="heute-punkt" href="{esc(ziel)}"><b>{int(zahl)}</b><span>{esc(einzahl if zahl == 1 else mehrzahl)}{alle}</span><span class="vw-pfeil" aria-hidden="true">›</span></a>')
    punkte = "".join(zeilen) or '<p class="heute-fertig">Alles erledigt.</p>'
    karte = _karte(naechste, orte, darf_auftraege, prod_k)
    danach_html = ""
    if danach:
        danach_html = (f'<section class="heute-danach"><h3>{"Heute noch offen" if vorbei else "Danach heute" if von_heute else "Demnächst"}</h3>'
                       + "".join(_zeile(t, orte) for t in danach) + "</section>")
    weitere_html = f'<details class="heute-klapp"><summary>Weitere Kennzahlen</summary><div class="vw-raster-3">{weitere}</div></details>' if weitere else ""
    datum = f"{kb.WOCHENTAGE_LANG[heute.weekday()]}, {heute.day}. {MONATE[heute.month - 1]}"
    return f"""<header class="heute-kopf"><h2>Heute</h2><p>{datum}</p></header>{filter_hinweis}{fehler_html}
    <div class="heute-oben{'' if karte else ' ohne-karte'}">{karte}<section class="heute-tun"><h3>Zu erledigen</h3>{punkte}</section></div>
    {danach_html}
    <div class="heute-mehr">
      <details class="heute-klapp"><summary>Tagesstand: Produktion, Dienst, Bestellungen, Nachrichten</summary><div class="vw-raster-3">{tagesstand}</div></details>
      {weitere_html}{hinweis_html}
    </div>"""
